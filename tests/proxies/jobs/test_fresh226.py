"""Restart an interrupted private match wait against the loopback Workbench API."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.jobs import test_readwatch213 as fixture
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class RestartWait(unittest.TestCase):
    complete = fixture.PrivateWatch.complete

    def setUp(self):
        fixture.PrivateWatch.setUp(self)
        self.path = self.home / 'wait.json'
        self.options = {'--job': self.job, '--api-port': str(self.server.server_port),
                        '--until-matches': '2', '--sort': 'latency', '--max-latency-ms': '40.5',
                        '--min-valid-seconds': '60', '--max-requests': '2', '--wait-s': '1',
                        '--retries': '0', '--max-seconds': '120', '--max-bytes': '100000'}

    def cli(self, *extra, start=False, interrupt=False, key=OWNER, error=None, status=0, changes=None,
            expected_reads=1, busy=False, broken=False):
        out, err = StringIO(), StringIO()
        if broken:
            out.write = lambda text: 0
        options = dict(self.options, **(changes or {}))
        args = ['watch-jobs', '--matches', '--match-checkpoint' if start else '--resume-matches', str(self.path)]
        for name, value in options.items():
            if value is not None:
                args.extend([name, value])
        send = httpx.AsyncClient.send
        polls = []
        deliver = watch_jobs._deliver_matches

        async def record(client, request, **kwargs):
            polls.append(request)
            self.assertEqual(request.url.path, '/v1/jobs/' + self.job)
            self.assertEqual(request.method, 'GET')
            self.assertNotIn('if-none-match', request.headers)
            self.assertEqual(dict(request.url.params), dict(progress='true', matches='true',
                                                            sort='latency', max_latency_ms='40.5',
                                                            min_valid_seconds='60'))
            if busy:
                return httpx.Response(503, headers={'Retry-After': '7'}, request=request)
            return await send(client, request, **kwargs)

        def stop_after_snapshot(*args, **kwargs):
            self.assertIsNone(deliver(*args, **kwargs))
            raise KeyboardInterrupt

        with (patch.dict(os.environ, PROXY_WORKBENCH_KEY=key), patch.object(httpx.AsyncClient, 'send', record),
              patch.object(watch_jobs, '_deliver_matches', stop_after_snapshot if interrupt else deliver),
              redirect_stdout(out), redirect_stderr(err)):
            code = __main__.main([*args, *extra])
        self.assertEqual(code, status, err.getvalue())
        self.assertEqual(len(polls), expected_reads)
        if error is None:
            self.assertEqual(err.getvalue(), '')
        else:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
        if status:
            self.assertEqual(out.getvalue(), '')
        else:
            return json.loads(out.getvalue())

    def pause(self):
        self.complete(FIRST)
        timings(self.conn, [(40.5, FIRST)])
        self.cli(start=True, interrupt=True, status=130)
        saved = self.path.read_text()
        for value in (FIRST, SECOND, OWNER, self.job, 'service.invalid', 'private-note', 'W/"', 'valid_until'):
            self.assertNotIn(value, saved)
        if os.name != 'nt':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        state = json.loads(saved)
        self.assertEqual(state['schema'], 'workbench-match-wait/1')
        self.assertEqual(state['requests'], int(self.options['--max-requests']) - 1)
        self.assertLess(state['budget'], int(self.options['--max-bytes']))
        self.assertTrue(state['scope'])
        return state

    def test_restart_reranks_new_snapshot_and_closes_only_after_output(self):
        self.pause()
        self.complete(SECOND)
        timings(self.conn, [(3, SECOND)])
        answer = self.cli()
        self.assertEqual(answer['type'], 'matches')
        self.assertEqual([(i['proxy'], i['latency_ms']) for i in answer['items']], [(SECOND, 3), (FIRST, 40.5)])
        self.assertEqual(self.store.job(self.job).state, 'running')
        self.cli(status=2, error='checkpoint_closed', expected_reads=0)
        self.assertNotIn('192.0.2.', self.path.read_text())

    def test_expiry_while_stopped_never_combines_snapshots(self):
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now
            self.complete(FIRST, lifetime=70)
            timings(self.conn, [(5, FIRST)])
            self.cli(start=True, interrupt=True, status=130)
            self.now += 10
            clock.time.return_value = self.now
            self.complete(SECOND)
            timings(self.conn, [(6, SECOND)])
            self.store.finish(self.job)
            self.cli(status=4, error='match_shortfall')

    def test_changed_options_and_key_refused_before_io(self):
        self.pause()
        before = self.path.read_bytes()
        self.cli(start=True, status=2, error='checkpoint_exists', expected_reads=0)
        self.cli(key='foreign', status=2, error='checkpoint_mismatch', expected_reads=0)
        for name, value in (('--job', 'job-other'), ('--api-port', '1'), ('--until-matches', '1'),
                            ('--sort', None), ('--max-latency-ms', '41'), ('--min-valid-seconds', '59'),
                            ('--max-bytes', '100001'), ('--max-seconds', '121'), ('--max-requests', '3'),
                            ('--retries', '1'), ('--wait-s', '2'), ('--format', 'jsonl'), ('--max-events', '2')):
            with self.subTest(name=name):
                self.cli(changes={name: value}, status=2, error='checkpoint_mismatch', expected_reads=0)
        self.assertEqual(self.path.read_bytes(), before)
        del self.keys.principals[OWNER]
        self.cli(status=2, error='access_denied')

    def test_scope_replaced_under_same_job_id(self):
        self.pause()
        self.complete(SECOND)
        timings(self.conn, [(8, SECOND)])
        self.conn.execute("UPDATE job SET created_at=created_at+1 WHERE id=?", (self.job,))
        self.conn.commit()
        self.cli(status=2, error='checkpoint_mismatch')

    def test_schema_tamper_lock_and_private_permissions(self):
        self.cli(status=2, error='checkpoint_missing', expected_reads=0)
        saved = self.pause()
        for changes, error in (({'schema': 'workbench-match-wait/2'}, 'invalid_checkpoint'),
                               ({'extra': False}, 'invalid_checkpoint'), ({'budget': 99999}, 'checkpoint_mismatch')):
            self.path.write_text(json.dumps(dict(saved, **changes)))
            self.cli(status=2, error=error, expected_reads=0)
        self.path.write_text(json.dumps(saved))
        with maintenance.exclusive_lock(self.home / 'wait.json.lock'):
            self.cli(status=2, error='resume_unavailable', expected_reads=0)
        if os.name != 'nt':
            self.path.chmod(0o644)
            self.cli(status=2, error='invalid_resume', expected_reads=0)
            self.path.rename(self.home / 'private')
            self.path.symlink_to(self.home / 'private')
            self.cli(status=2, error='invalid_resume', expected_reads=0)

    def test_request_deadline_and_byte_limits_survive(self):
        self.options['--max-requests'] = '1'
        saved = self.pause()
        self.cli(status=3, error='request_limit', expected_reads=0)
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = saved['deadline']
            self.cli(status=3, error='time_limit', expected_reads=0)
            clock.time.return_value = saved['updated'] - 1
            self.cli(status=2, error='clock_rollback', expected_reads=0)
        self.path = self.home / 'bytes'
        self.options.update({'--max-requests': '3', '--max-bytes': '1'})
        self.cli(start=True, status=3, error='byte_limit')
        self.cli(status=3, error='byte_limit', expected_reads=0)

    def test_retry_wait_and_count_survive_an_interruption(self):
        self.options['--retries'] = '1'
        with (patch.object(watch_jobs, 'time') as clock,
              patch.object(watch_jobs.asyncio, 'sleep', side_effect=KeyboardInterrupt) as sleep):
            clock.time.return_value = self.now
            self.cli(start=True, status=130, busy=True)
            sleep.assert_awaited_once_with(7)
            sleep.reset_mock()
            clock.time.return_value += 3
            self.cli(status=130, expected_reads=0)
            sleep.assert_awaited_once_with(4)
            clock.time.return_value += 4
            self.cli(status=2, error='retry_limit', busy=True)
            self.cli(status=2, error='checkpoint_closed', expected_reads=0)

    def test_no_acknowledgment_on_output_failure(self):
        self.complete(FIRST)
        self.complete(SECOND)
        timings(self.conn, [(20, FIRST), (30, SECOND)])
        self.cli(start=True, status=2, broken=True, error='output_failed')
        timings(self.conn, [(10, SECOND)])
        self.assertEqual(self.cli()['items'][0]['proxy'], SECOND)

    def test_explicit_single_file_and_target_required(self):
        self.cli('--resume', str(self.home / 'cursor'), status=2, error='invalid_arguments', expected_reads=0)
        self.cli('--match-checkpoint', str(self.path), status=2, error='invalid_arguments', expected_reads=0)
        self.cli(start=True, changes={'--until-matches': None, '--min-valid-seconds': None},
                 status=2, error='invalid_arguments', expected_reads=0)
        self.assertFalse(self.path.exists())
