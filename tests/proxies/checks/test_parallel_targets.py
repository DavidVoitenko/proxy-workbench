"""Offline concurrency, resource accounting and deterministic per-target evidence."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


def config(attempts=3, fail_fast=2 / 3):
    cfg = dict(attempts=attempts, timeout=1.0, connect_timeout=1.0, max_bytes=1024, reputation={},
               targets=[dict(name=f'service-{i}', url=f'http://service{i}.invalid/test', method='GET',
                             headers={}, statuses=[200], contains='verified', sha256=None) for i in range(4)])
    if fail_fast is not None:
        cfg['fail_fast'] = {'min_success': fail_fast}
    return cfg


class TargetTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.proxy = 'http://192.0.2.1:8080'
        add_candidate(self.conn, self.proxy)
        self.calls = []
        self.finished = []
        self.active = self.peak = 0
        self.delay = .002
        self.reply = lambda i, n: 200
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, cfg):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.response), trust_env=False)

    async def response(self, request):
        index = int(request.url.host[7])
        self.calls.append(index)
        attempt = self.calls.count(index)
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            # Complete the last target first.
            await asyncio.sleep(self.delay * (4 - index))
            self.finished.append(index)
            return httpx.Response(self.reply(index, attempt), content=b'verified')
        finally:
            self.active -= 1

    def scan(self, cfg, *, workers=4, max_per_host=4, **options):
        state = {}
        asyncio.run(p.scan(self.conn, cfg, workers=workers, rate=0, progress=False, recheck=True,
                           max_per_host=max_per_host, run_state=state, **options))
        self.assertEqual(self.active, 0)
        self.assertEqual(state['requests'], len(self.calls))
        self.assertGreaterEqual(state['peak_inflight'], self.peak)
        self.assertLessEqual(state['peak_inflight'], workers)
        self.assertLessEqual(self.peak, max_per_host)
        return state

    def row(self):
        return json.loads(self.conn.execute('SELECT payload FROM results WHERE proxy=?',
                                            (self.proxy,)).fetchone()[0])

    def test_independent_targets_overlap_but_samples_and_rounds_keep_their_order(self):
        state = self.scan(config())
        self.assertEqual(self.peak, 4)
        self.assertEqual((state['passed'], state['requests'], state['bytes']), (1, 12, 96))
        self.assertNotEqual(self.calls, self.finished)
        self.assertEqual([(s['attempt'], s['target']) for s in self.row()['samples']],
                         [(i, n) for i in range(1, 4) for n in range(4)])

    def test_strict_failure_does_not_send_later_requests_or_invent_attempts(self):
        self.reply = lambda i, n: 503
        state = self.scan(config(fail_fast=1))
        self.assertEqual((self.calls, state['passed']), ([0], 0))
        self.assertEqual([x['attempts'] for x in self.row()['probe_targets']], [1, 0, 0, 0])
        self.assertEqual([x['skipped'] for x in self.row()['probe_targets']], [False, True, True, True])
        self.assertIsNone(self.row()['probe_targets'][1]['reliability'])

    def test_recovery_keeps_the_failure_and_the_actual_fraction_per_service(self):
        self.reply = lambda i, n: 503 if i == 2 and n == 1 else 200
        state = self.scan(config())
        self.assertEqual(state['passed'], 1)
        row = self.row()
        failed = row['probe_targets'][2]
        self.assertEqual((failed['attempts'], failed['successes'], failed['code'], failed['status']),
                         (3, 2, 'HTTP_503', 503))
        self.assertAlmostEqual(failed['reliability'], 2 / 3)
        self.assertEqual([x['successes'] for x in row['probe_targets']], [3, 3, 2, 3])

    def test_a_failure_on_the_last_allowed_attempt_stops_before_the_next_target(self):
        self.reply = lambda i, n: 503 if i == 1 else 200
        self.scan(config())
        self.assertTrue(self.row()['aborted'])
        self.assertEqual(self.calls, [0, 1, 2, 3, 0, 1])
        self.assertEqual([x['attempts'] for x in self.row()['probe_targets']], [2, 2, 1, 1])

    def test_parallelism_never_bypasses_the_worker_or_host_budget(self):
        for workers, host, pause, peak in [(1, 4, 0, 1), (2, 4, 0, 2), (4, 1, 0, 1), (4, 4, .01, 1)]:
            with self.subTest(workers=workers, host=host, pause=pause):
                self.calls.clear()
                self.peak = 0
                state = self.scan(config(1, None), workers=workers, max_per_host=host, min_host_interval_s=pause)
                self.assertEqual((self.peak, state['requests']), (peak, 4))
        add_candidate(self.conn, 'http://192.0.2.1:8081')
        self.peak = 0
        self.calls.clear()
        state = self.scan(config(1, None), max_per_host=2)
        self.assertEqual((state['passed'], self.peak, state['requests']), (2, 2, 8))

    def test_budgets_leave_incomplete_measurement_pending_and_preserve_last_good_data(self):
        self.scan(config())
        original = self.row()
        for options in (dict(max_requests=2), dict(max_bytes=16)):
            with self.subTest(**options):
                self.calls.clear()
                self.peak = 0
                state = self.scan(config(), **options)
                self.assertEqual((state['requests'], state['bytes']), (2, 16))
                self.assertEqual((state['checked'], state['pending']), (0, 1))
                self.assertEqual(self.row(), original)

    def test_cancel_closes_all_siblings_and_does_not_invent_a_verdict(self):
        async def run():
            started = asyncio.Event()
            active = set()

            async def waiting(request):
                active.add(request.url.host)
                if len(active) == 4:
                    started.set()
                try:
                    await asyncio.Future()
                finally:
                    active.remove(request.url.host)

            with patch.object(self, 'response', waiting):
                task = asyncio.create_task(p.scan(self.conn, config(), workers=4, max_per_host=4,
                                                  rate=0, progress=False))
                try:
                    await asyncio.wait_for(started.wait(), 2)
                finally:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                self.assertEqual(active, set())

        asyncio.run(run())
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM results').fetchone()[0], 0)

    def test_cli_and_api_share_host_limit_and_profile_checks(self):
        cfg = config(1, None)
        cfg['targets'][1]['max_body_bytes'] = 512
        target_file = self.home / 'fixture.json'
        target_file.write_text(json.dumps(cfg))
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            status = p.main(['scan', '--data', str(self.home), '--config', str(target_file),
                             '--workers', '4', '--max-per-host', '3', '--rate', '0',
                             '--attempts', '1', '--no-fail-fast', '--prefilter', '0'])
        self.assertEqual(status, 0, output.getvalue())
        self.assertEqual(self.peak, 3)
        self.assertEqual(self.row()['probe_targets'][1]['body_limit'], 512)
        self.calls.clear()
        self.peak = 0
        # The worker spaces request starts by 10 ms at its default rate.
        self.delay = .025
        store_profile(self.conn, 'local', cfg)
        service = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))

        def submit(cap):
            return service.handle(apiv1.Request(
                'POST', '/v1/checks/quick-test', body=json.dumps(dict(endpoint=self.proxy,
                    collection_id=db.PUBLIC_COLLECTION_ID, profile_id='local', max_per_host=cap)).encode(),
                headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + ADMIN.key_id,
                         'Content-Type': 'application/json', 'Idempotency-Key': 'example-' + str(cap)}))

        for cap in (0, 21, True):
            self.assertEqual(submit(cap).status_code, 400)
        reply = submit(2)
        self.assertEqual(reply.status_code, 202, reply.json())
        job = jobs.JobStore(self.conn).job(reply.json()['job_id'])
        self.assertEqual(job.scope.filters['max_per_host'], 2)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['state'], report['result']['passed'], self.peak), ('succeeded', 1, 2))
        for code in ('CONTENT_TYPE', 'BODY_TOO_SMALL', 'JSON_ASSERT'):
            self.assertEqual(diagnostics.classification(code), ('assertion', code))
