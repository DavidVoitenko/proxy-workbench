"""Saved private HTTPS digests via the real loopback API and synthetic worker."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import json
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.health import test_api_digest170 as api


class WatchDigest(unittest.TestCase):
    client = api.JobDigest.client
    start = api.JobDigest.start
    complete = api.JobDigest.complete
    segment = api.JobDigest.segment
    send = api.JobDigest.send
    find = api.JobDigest.find
    hide = api.JobDigest.hide

    def setUp(self):
        # Includes offline_network, a disposable workspace and in-memory grants.
        api.JobDigest.setUp(self)
        self.port = self.http.base_url.port
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_KEY='reader'))

    def cli(self, ids, *options, status=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['watch-jobs', '--api-port', str(self.port),
                                  *(arg for job in ids for arg in ('--job', job)), *options])
        self.assertEqual(code, status, err.getvalue())
        for marker in ('reader', '192.0.2.', '.invalid', 'fixture', 'PRIVATE', self.group,
                       'profile_id', 'resume_seq', '://', 'recommendation', 'summary"'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if status:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_cli_mixed_twenty_in_one_read_repeated_service_and_recovery(self):
        hidden = self.complete()
        self.hide(hidden)
        for _ in range(2):
            repeated = self.start(protect=False)
            self.segment(lambda i, s: 500 if i < 4 and s == 2 else 200, 'succeeded')
        recovered = self.complete()
        ids = [recovered, hidden, repeated, *(f'missing-{i}' for i in range(17))]
        before = list(self.conn.iterdump())
        self.calls.clear()
        report = self.cli(ids, '--snapshot-digest', '--max-requests', '1')
        self.assertEqual((report['type'], report['requested'], report['visible']), ('digest.snapshot', 20, 2))
        self.assertEqual(report['totals'], dict(total=12, finished=12, unfinished=0))
        self.assertEqual([row['job_id'] for row in report['jobs']], ids)
        latest, missing, earlier = report['jobs'][:3]
        self.assertEqual(missing, dict(job_id=hidden, status=404, code='E_STATE_NOT_FOUND'))
        self.assertEqual(earlier['digest']['services'][1]['history'],
                         dict(finding='repeated_service', failed_paths=[4, 4], consecutive=2, http_status=500))
        self.assertEqual(latest['digest']['services'][1]['history'],
                         dict(finding='paths_recovered', failed_paths=[4, 4, 0], consecutive=1))
        self.assertFalse(latest['digest']['history']['direct_confirmed'])
        self.assertEqual(self.calls, [])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_watch_uses_scoped_tag_and_replaces_expired_then_hidden_results(self):
        key = self.complete()
        until, = self.conn.execute('SELECT max(valid_until) FROM results').fetchone()
        sent, out = [], StringIO()
        send = httpx.AsyncClient.send

        async def watch(client, request, **kwargs):
            self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/progress'))
            self.assertEqual(request.url.params.multi_items(), [('ids', key), ('digest', 'true')])
            self.assertEqual(request.headers.get('if-none-match'), sent[-1].headers['etag'] if sent else None)
            reply = await send(client, request, **kwargs)
            sent.append(reply)
            if len(sent) == 2:
                self.service.clock = lambda: until
            if len(sent) == 3:
                self.hide(key)
            return reply

        with (patch.object(httpx.AsyncClient, 'send', watch),
              self.assertRaisesRegex(watch_jobs.WatchError, '^request_limit$')):
            asyncio.run(watch_jobs.watch_jobs([key], digest=True, api_port=self.port, wait_s=1,
                                              output=out, max_requests=4))
        self.assertEqual([r.status_code for r in sent], [200, 304, 200, 200])
        before, expired, hidden = (json.loads(line)['jobs'][0] for line in out.getvalue().splitlines())
        self.assertEqual(before['last_seq'], expired['last_seq'])
        self.assertEqual(before['digest']['queue']['confirmed'], 6)
        self.assertEqual(expired['digest']['queue']['confirmed'], 0)
        self.assertEqual(expired['digest']['history']['fresh_jobs'], 0)
        self.assertEqual(expired['digest']['services'][0]['observations'], {'expired': 6})
        self.assertEqual(hidden, dict(job_id=key, status=404, code='E_STATE_NOT_FOUND'))

    def test_python_snapshot_of_paused_and_reused_search(self):
        self.find(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.find()
        self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        out = StringIO()
        report = asyncio.run(watch_jobs.watch_jobs([key], api_port=self.port, snapshot_digest=True,
                                                   max_requests=1, output=out))
        self.assertEqual(report, json.loads(out.getvalue()))
        row, = report['jobs']
        data = row['digest']
        self.assertEqual((row['state'], data['finding'], data['http_status']), ('paused', 'service_pause', 503))
        self.assertEqual((data['search']['reused'], data['search']['reused_confirmed']), (1, 1))
        self.assertEqual(data['queue']['pending'], 4)
        self.assertGreater(data['wait_until'], time.time())
        self.assertEqual(data['services'][0]['runs']['event'], 'incident')
        self.assertEqual(data['services'][0]['attempts'], {})

    def test_last_run_recovery_is_separate_from_cross_job_history(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'succeeded')
        data = self.cli([key], '--snapshot-digest')['jobs'][0]['digest']
        self.assertEqual(data['runs'], 2)
        for service in data['services']:
            runs = service['runs']
            self.assertEqual((runs['event'], runs['incidents'], runs['recoveries']), ('recovery', 1, 1))
            self.assertEqual(service['history'], {'finding': 'unknown'})
            self.assertEqual(service['attempts'], {'passed': 6})

    def test_partial_rate_limit_retains_wait_but_does_not_authorize_a_retry(self):
        key = self.start()
        self.segment(lambda i, s: httpx.Response(429, headers={'Retry-After': '60'}), 'partial')
        data = self.cli([key], '--snapshot-digest')['jobs'][0]['digest']
        self.assertEqual(data['pause'], dict(service=1, http_status=429, delay='active'))
        self.assertEqual(data['services'][0]['runs']['last_refusals'], {'429': 1})
        self.service.clock = lambda: data['wait_until']
        expired = self.cli([key], '--snapshot-digest')['jobs'][0]['digest']
        self.assertEqual(expired['pause']['delay'], 'expired')
        self.assertNotIn('wait_until', expired)
        self.assertEqual(self.store.job(key).state, 'partial')

    def test_refuses_untrusted_group_validator_and_expired_grant(self):
        key = self.complete()
        send = httpx.AsyncClient.send

        async def change(client, request, **kwargs):
            reply = await send(client, request, **kwargs)
            reply.headers['etag'] = 'W/"PRIVATE"'
            return reply

        with patch.object(httpx.AsyncClient, 'send', change):
            self.assertEqual(self.cli([key], '--snapshot-digest', status=2), 'invalid_response')
        self.grants['reader'] = replace(self.reader, expires_at=time.time() - 1)
        self.assertEqual(self.cli([key], '--snapshot-digest', status=2), 'access_denied')

    def test_denial_and_inflight_key_change_never_print(self):
        key = self.complete()
        for permission in self.reader.permissions:
            self.grants['reader'] = replace(self.reader, permissions=self.reader.permissions - {permission})
            self.assertEqual(self.cli([key], '--snapshot-digest', status=2), 'access_denied')
        self.grants['reader'] = self.reader
        send = httpx.AsyncClient.send

        async def change(client, request, **kwargs):
            reply = await send(client, request, **kwargs)
            os.environ['PROXY_WORKBENCH_KEY'] = 'another-test-key'
            return reply

        with patch.object(httpx.AsyncClient, 'send', change):
            self.assertEqual(self.cli([key], '--snapshot-digest', status=2), 'access_denied')

    def test_invalid_page_cannot_print_partial_or_untrusted_data(self):
        for _ in range(2):
            key = self.start(protect=False)
            self.segment(lambda i, s: 200 if i != 3 else httpx.ConnectTimeout('PRIVATE'), 'succeeded')
        ids = ['missing', key]
        data = self.http.get('progress?ids=missing,' + key + '&digest=true',
                             headers={'Authorization': 'Bearer reader'}).json()
        row = data['items'][1]['digest']['services'][0]
        self.assertEqual(row['history']['failed_item'], 4)
        row['url'] = row['history']['summary'] = 'PRIVATE'
        page = watch_jobs._digest_page(json.dumps(data).encode(), ids)
        self.assertNotIn('PRIVATE', json.dumps(page))
        self.assertEqual(page['jobs'][1]['digest']['services'][0]['history']['finding'], 'repeated_path')

        for path, invalid in ((('requested',), True), (('totals', 'finished'), -1), (('visible',), 2),
                              (('items', 0, 'digest'), {}), (('items', 1, 'id'), 'PRIVATE'),
                              (('items', 1, 'status'), 200.0), (('items', 1, 'digest', 'version'), True),
                              (('items', 1, 'digest', 'finding'), 'PRIVATE'),
                              (('items', 1, 'digest', 'wait_until'), float('nan')),
                              (('items', 1, 'digest', 'queue', 'confirmed'), 7),
                              (('items', 1, 'digest', 'services', 0, 'attempts'), {'PRIVATE': 1}),
                              (('items', 1, 'digest', 'services', 1, 'service'), 1),
                              (('items', 1, 'digest', 'services', 1, 'history', 'failed_paths'), [0, 0]),
                              (('items', 1, 'digest', 'services', 1, 'history', 'failed_item'), False)):
            changed = deepcopy(data)
            part = changed
            for field in path[:-1]:
                part = part[field]
            part[path[-1]] = invalid
            with self.subTest(path=path), patch.object(watch_jobs._Reader, 'get',
                                                        return_value=(json.dumps(changed).encode(), 'tag')):
                self.assertEqual(self.cli(ids, '--snapshot-digest', status=2), 'invalid_response')

    def test_local_limits_and_cancellation(self):
        key = self.complete()
        self.assertEqual(self.cli([key], '--snapshot-digest', '--max-bytes', '1', status=3), 'byte_limit')
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for ids in ([key, key], [str(i) for i in range(21)]):
                self.assertEqual(self.cli(ids, '--snapshot-digest', status=2), 'invalid_jobs')
            for option in (dict(snapshot_digest=True), dict(eta=True), dict(matches=True), dict(resume='cursor'),
                           dict(stable_only=True), dict(recovery=True), dict(format='jsonl')):
                with self.assertRaisesRegex(watch_jobs.WatchError, '^invalid_arguments$'):
                    asyncio.run(watch_jobs.watch_jobs([key], digest=True, **option))

        async def cancel():
            received = asyncio.Event()

            class Output(StringIO):
                def flush(self):
                    received.set()

            output = Output()
            task = asyncio.create_task(watch_jobs.watch_jobs([key], api_port=self.port, digest=True, output=output))
            await asyncio.wait_for(received.wait(), timeout=5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(len(output.getvalue().splitlines()), 1)

        asyncio.run(cancel())
