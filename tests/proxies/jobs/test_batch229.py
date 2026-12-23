"""Multi-job private watches against the loopback control API with synthetic data."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_readwatch213 as fixture
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class BatchWatch(unittest.TestCase):
    def setUp(self):
        fixture.PrivateWatch.setUp(self)
        self.ids = [self.job, self.another()]
        self.port = self.server.server_port
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_KEY=OWNER))

    def another(self):
        item = jobs.QueueItem(db.endpoint_id(SECOND), access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)
        return self.store.submit('run', self.store.job(self.job).scope, [item]).id

    def done(self, n):
        with patch.object(self, 'job', self.ids[n]):
            self.store.start(self.job)
            fixture.PrivateWatch.complete(self, (FIRST, SECOND)[n])
            self.store.finish(self.job)

    def cli(self, *args, expected=0, key=OWNER):
        output, errors = StringIO(), StringIO()
        ids = [part for job in self.ids for part in ('--job', job)]
        with (patch.dict(os.environ, PROXY_WORKBENCH_KEY=key),
              redirect_stdout(output), redirect_stderr(errors)):
            status = __main__.main(['watch-jobs', '--api-port', str(self.port), '--max-seconds', '4',
                                    '--wait-s', '1', *ids, *args])
        self.assertEqual(status, expected, errors.getvalue())
        for marker in (OWNER, 'private-note', 'service.invalid', 'find_request', 'W/"'):
            self.assertNotIn(marker, output.getvalue() + errors.getvalue())
        self.assertNotIn('192.0.2.', errors.getvalue())
        self.error = json.loads(errors.getvalue())['error'] if status else None
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_opt_in_filters_and_resume_keep_addresses_out_of_events_and_cursor(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(9, FIRST), (12, SECOND)])
        rows = self.cli()
        self.assertNotIn('192.0.2.', json.dumps(rows))
        cursor = self.home / 'batch.cursor'
        args = ('--format', 'jsonl', '--resume', str(cursor))
        rows = self.cli('--batch-matches', '--sort', 'latency', '--max-latency-ms', '10',
                        '--min-valid-seconds', '60', '--max-events', '2', '--max-requests', '4', *args)
        snapshots = {r['job_id']: r['items'] for r in rows if r['type'] == 'matches'}
        first, = snapshots[self.ids[0]]
        self.assertEqual((first['proxy'], first['latency_ms']), (FIRST, 9))
        self.assertEqual(snapshots[self.ids[1]], [])
        events = [r for r in rows if r['type'] == 'check.result']
        self.assertCountEqual([r['job_id'] for r in events], self.ids)
        for marker in ('192.0.2.', 'matches', 'W/"', OWNER):
            self.assertNotIn(marker, cursor.read_text() + json.dumps(events))
        saved = cursor.read_bytes()
        self.assertEqual(self.cli(*args), [])
        self.assertEqual([r['type'] for r in self.cli('--batch-matches', *args)], ['matches'] * 2)
        self.assertEqual(cursor.read_bytes(), saved)

    def test_distinct_validators_and_one_blocked_wait_do_not_delay_peer(self):
        send = httpx.AsyncClient.send
        tags = {}
        running, queued = self.ids
        delivered = asyncio.Event()
        output = StringIO()

        async def intercept(client, request, **kwargs):
            if request.url.path == '/v1/jobs/' + running + '/results':
                delivered.set()
            job = request.url.path.split('/')[-1]
            if job not in self.ids:
                return await send(client, request, **kwargs)
            if job in tags:
                self.assertEqual(request.headers['if-none-match'], tags[job])
                self.assertEqual(request.url.params['wait_s'], '1')
                if job == queued:
                    await delivered.wait()
                    self.assertIn(FIRST, output.getvalue())
                    self.done(1)
                else:
                    self.done(0)
            reply = await send(client, request, **kwargs)
            if job not in tags:
                self.assertNotIn('if-none-match', request.headers)
                tags[job] = reply.headers['etag']
            return reply

        with patch.object(httpx.AsyncClient, 'send', intercept):
            result = asyncio.run(watch_jobs.watch_jobs([queued, running], batch_matches=True, output=output,
                                                       api_port=self.port, wait_s=1, max_seconds=4, max_requests=6))
        self.assertIsNone(result)
        snapshots = [json.loads(line) for line in output.getvalue().splitlines()]
        for job, address in zip(self.ids, (FIRST, SECOND)):
            rows = [r for r in snapshots if r['job_id'] == job]
            self.assertEqual([r['type'] for r in rows], ['matches', 'progress', 'matches', 'progress', 'results'])
            self.assertEqual(rows[0]['items'], [])
            self.assertEqual(rows[2]['items'][0]['proxy'], address)

    def test_shared_limits_and_event_resume(self):
        self.done(0)
        self.done(1)
        for flag, code in (('--max-bytes', 'byte_limit'), ('--max-requests', 'request_limit')):
            self.cli('--batch-matches', flag, '1', expected=3)
            self.assertEqual(self.error, code)
        args = ('--batch-matches', '--format', 'jsonl', '--resume', str(self.home / 'limited.cursor'))
        one = self.cli(*args, '--max-events', '1', expected=3)
        self.assertEqual(self.error, 'event_limit')
        two = self.cli(*args)
        self.assertEqual(sum(r['type'] == 'check.result' for r in one), 1)
        self.assertCountEqual([r['job_id'] for r in one + two if r['type'] == 'check.result'], self.ids)

    def test_access_failure_and_bad_combinations_do_not_print_private_data(self):
        self.done(0)
        for key in ('limited', 'foreign'):
            self.assertEqual(self.cli('--batch-matches', key=key, expected=2), [])
        with patch.object(watch_jobs._Reader, 'get', side_effect=AssertionError):
            for args in (('--matches',), ('--matches', '--batch-matches'), ('--batch-matches', '--until-matches', '1'),
                         ('--batch-matches', '--match-checkpoint', 'new'),
                         ('--batch-matches', '--resume-matches', 'old')):
                self.assertEqual(self.cli(*args, expected=2), [])
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_jobs'):
                asyncio.run(watch_jobs.watch_jobs(self.ids, batch_matches=1))
            self.ids.pop()
            self.assertEqual(self.cli('--batch-matches', expected=2), [])

    def test_expiry_on_304_forces_live_read_without_replaying_the_old_address(self):
        fixture.PrivateWatch.complete(self, FIRST, lifetime=180)
        self.store.cancel(self.ids[1])
        get = watch_jobs._Reader.get
        statuses = []

        async def read(reader, path, params, **kwargs):
            if path != 'jobs/' + self.job:
                return await get(reader, path, params, **kwargs)
            if len(statuses) == 2:
                self.assertIsNone(kwargs['etag'])
                self.store.finish(self.job)
            raw, tag = await get(reader, path, params, **kwargs)
            statuses.append(304 if raw is None else 200)
            if raw is None:
                clock.time.return_value = self.now + 120
            return raw, tag

        with patch.object(watch_jobs, 'time') as clock, patch.object(watch_jobs._Reader, 'get', read):
            clock.time.return_value = self.now
            rows = self.cli('--batch-matches', '--min-valid-seconds', '60')
        self.assertEqual(statuses, [200, 304, 200])
        snapshots = [r for r in rows if r['type'] == 'matches' and r['job_id'] == self.job]
        self.assertEqual([r['found'] for r in snapshots], [1, 0])
        self.assertEqual(snapshots[-1]['missing'], 2)
        self.assertEqual(json.dumps(rows).count(FIRST), 1)

    def test_expiry_while_serializing_never_prints_the_stale_item(self):
        self.done(0)
        self.done(1)
        encode = watch_jobs._line

        def delay(row):
            line = encode(row)
            if row['type'] == 'matches':
                clock.time.return_value = self.now + 540
            return line

        with patch.object(watch_jobs, 'time') as clock, patch.object(watch_jobs, '_line', delay):
            clock.time.return_value = self.now
            rows = self.cli('--batch-matches', '--min-valid-seconds', '60')
        self.assertEqual([r['found'] for r in rows if r['type'] == 'matches'], [0, 0])
        self.assertNotIn('192.0.2.', json.dumps(rows))

    def test_revocation_cancels_a_waiting_peer(self):
        fixture.PrivateWatch.complete(self, FIRST)
        send = httpx.AsyncClient.send
        waiting = asyncio.Event()
        cancelled = []

        async def intercept(client, request, **kwargs):
            if 'if-none-match' in request.headers:
                if request.url.path.endswith(self.ids[1]):
                    waiting.set()
                    try:
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        cancelled.append(True)
                        raise
                await waiting.wait()
                del self.keys.principals[OWNER]
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', intercept):
            rows = self.cli('--batch-matches', expected=2)
        self.assertEqual(self.error, 'access_denied')
        self.assertEqual(cancelled, [True])
        self.assertEqual(json.dumps(rows).count(FIRST), 1)

    def test_many_jobs_get_a_turn_before_repeat_reads_and_share_attempts(self):
        self.ids.extend(self.another() for _ in range(5))
        send = httpx.AsyncClient.send
        active, peak = 0, 0
        requests = []

        async def intercept(client, request, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                self.assertNotIn('wait_s', request.url.params)
                requests.append(request.url.path.split('/')[-1])
                await asyncio.sleep(.01)
                return await send(client, request, **kwargs)
            finally:
                active -= 1

        with patch.object(httpx.AsyncClient, 'send', intercept):
            rows = self.cli('--batch-matches', '--max-requests', str(len(self.ids) * 2), expected=3)
        self.assertEqual(self.error, 'request_limit')
        self.assertEqual(peak, 4)
        self.assertCountEqual(requests[:len(self.ids)], self.ids)
        self.assertCountEqual(requests[len(self.ids):], self.ids)
        self.assertCountEqual([r['job_id'] for r in rows if r['type'] == 'matches'], self.ids)

    def test_retry_budget_is_shared_across_jobs(self):
        paths = []

        async def broken(client, request, **kwargs):
            paths.append(request.url.path)
            raise httpx.ReadTimeout('private-note')

        with patch.object(httpx.AsyncClient, 'send', broken):
            self.assertEqual(self.cli('--batch-matches', '--retries', '1', expected=2), [])
        self.assertEqual(self.error, 'retry_limit')
        self.assertCountEqual(paths, ['/v1/jobs/' + job for job in self.ids])

    def test_deadline_cancels_outstanding_reads(self):
        stopped = []

        async def blocked(client, request, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                stopped.append(request.url.path)

        with patch.object(httpx.AsyncClient, 'send', blocked):
            self.assertEqual(self.cli('--batch-matches', '--max-seconds', '1', expected=3), [])
        self.assertEqual(self.error, 'time_limit')
        self.assertCountEqual(stopped, ['/v1/jobs/' + job for job in self.ids])
