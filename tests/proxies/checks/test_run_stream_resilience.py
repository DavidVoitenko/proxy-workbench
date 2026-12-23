"""One API run across many commits, target stops and concurrent pauses."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


class StreamResilience(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        config = p.validate_targets([dict(url='https://service.invalid/fixture', statuses=[200])],
                                    SimpleNamespace(attempts=1, timeout=3, max_bytes=128))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.reads, self.calls = [], []
        self.pause_on = self.stall_on = None
        self.retry_after = False
        self.wait_for_commit = False
        self.enterContext(patch.object(p, 'resolve_collect_sources', lambda _: self.urls))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.restart()

    def restart(self):
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)

    def post(self, path, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': path.split('/')[-1], 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertIn(response.status_code, (200, 202), response.json())
        return response.json()

    def submit(self, statuses, *, max_requests=None, collect_budget=None):
        self.statuses = statuses
        count = len(statuses)
        self.addresses = [f'http://192.0.2.{i+1}:8080' for i in range(count)]
        self.urls = [f'https://list.invalid/{i}' for i in range(count)]
        self.gates = [asyncio.Event() for _ in statuses]
        self.gates[0].set()
        reply = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture',
                          workers=1, check_as_collected=True, reuse_fresh=False, max_seconds=15,
                          collect_budget=collect_budget or {},
                          budget={'max_requests': max_requests or count + 1})
        self.job = reply['job_id']
        self.path = '/v1/jobs/' + self.job

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        index = int(url.rpartition('/')[2])
        self.reads.append(index)
        await self.gates[index].wait()
        if self.wait_for_commit and index == 1:
            async with asyncio.timeout(3):
                while not self.store.progress(self.job).finished:
                    await asyncio.sleep(.01)
        # One new member per committed response, plus a repeated endpoint.
        body = (self.addresses[index] + '\n' + self.addresses[0] + '\n').encode()
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            index = self.addresses.index(proxy)
            self.calls.append(index)
            if index in (self.pause_on, self.stall_on):
                self.post(self.path + '/pause')
                if index == self.stall_on:
                    await asyncio.Future()
            if index + 1 < len(self.gates):
                self.gates[index + 1].set()
            status = self.statuses[index]
            headers = {'Retry-After': '120'} if self.retry_after and status != 200 else {}
            return httpx.Response(status, content=b'ok', headers=headers)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def execute(self, expected):
        report, = jobrunner.JobRunner(self.home).run_pending()
        reply = get(self.api, self.path, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200)
        detail = reply.json()
        self.assertEqual((report['state'], detail['state']), (expected, expected), (report, detail))
        self.assertEqual(detail['requests'], len(self.calls))
        self.assertEqual(detail['collect']['requests'], len(self.reads))
        self.assertEqual(detail['progress']['finished'], detail['checked'])
        return detail

    def resume(self):
        self.restart()
        self.pause_on = self.stall_on = None
        for gate in self.gates:
            gate.set()
        self.post(self.path + '/resume')

    def test_many_small_batches_cover_every_committed_member_once(self):
        count = 105
        self.submit([200] * count)
        detail = self.execute('succeeded')
        self.assertEqual(self.calls, list(range(count)))
        saved = self.store.checkpoint(self.job, 'execution')['state']
        self.assertEqual((saved['check_batches'], detail['checked'], detail['passed']), (count, count, count))
        self.assertEqual(detail['budget_remaining']['requests'], 1)
        self.assertEqual(detail['collect']['added'], count)
        self.assertEqual(detail['collect']['raw_rows'], 2 * count)
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertCountEqual([row[0] for row in self.conn.execute('SELECT endpoint_id FROM observations')],
                              [db.endpoint_id(address) for address in self.addresses])

    def test_late_429_stops_new_batches(self):
        self.submit([200, 200, 429, 200, 200])
        self.retry_after = True
        detail = self.execute('partial')
        self.assertEqual(self.calls, [0, 1, 2])
        self.assertEqual((detail['stop_reason'], detail['target_status'], detail['checked']), ('RATE_LIMITED', 429, 2))
        self.assertGreater(detail['next_attempt_at'], detail['started_at'])

    def test_request_ceiling_stops_on_a_batch_boundary(self):
        self.submit([200] * 8, max_requests=4)
        final = self.execute('partial')
        self.assertEqual(self.calls, [0, 1, 2, 3])
        self.assertEqual((final['stop_reason'], final['budget_remaining']['requests']), ('E_LIMIT_BUDGET', 0))
        self.assertEqual(final['progress']['unfinished'], final['pending'])

    def test_three_late_503s_across_batches_leave_the_outage_unmeasured(self):
        self.submit([200, 503, 503, 503, 200])
        detail = self.execute('partial')
        self.assertEqual(self.calls, [0, 1, 2, 3])
        self.assertEqual((detail['stop_reason'], detail['target_status']), ('TARGET_UNAVAILABLE', 503))
        self.assertEqual((detail['checked'], detail['passed']), (1, 1))

    def test_pause_during_response_and_collection_retains_costs_after_restart(self):
        self.submit([200] * 3, max_requests=5)
        self.stall_on = 1
        paused = self.execute('paused')
        self.assertEqual((self.calls, paused['checked'], paused['requests']), ([0, 1], 1, 2))
        self.resume()
        final = self.execute('succeeded')
        self.assertEqual(self.calls.count(0), 1)
        self.assertEqual(self.calls.count(1), 2)
        self.assertEqual((final['passed'], final['budget_remaining']['requests']), (3, 1))

    def test_partial_checkpoint_does_not_restore_already_spent_attempts(self):
        self.submit([200] * 3, max_requests=3)
        self.stall_on = 1
        self.execute('paused')
        saved = self.store.checkpoint(self.job, 'execution')['state']
        self.assertEqual(saved['budget_remaining']['requests'], 1)
        del saved['requests']
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.resume()
        detail = self.execute('partial')
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.calls.count(0), 1)
        self.assertEqual(detail['budget_remaining']['requests'], 0)

    def test_service_delay_received_during_pause_survives_restart(self):
        self.submit([200, 429, 200])
        self.pause_on = 1
        self.retry_after = True
        self.execute('paused')
        self.assertEqual(self.calls, [0, 1])
        self.resume()
        detail = self.execute('partial')
        self.assertEqual(self.calls, [0, 1])
        self.assertEqual((detail['stop_reason'], detail['target_status']), ('RATE_LIMITED', 429))

    def test_explicit_503_delay_survives_simultaneous_pause(self):
        self.submit([200, 503, 200])
        self.pause_on = 1
        self.retry_after = True
        self.execute('paused')
        before = list(self.reads)
        self.resume()
        detail = self.execute('partial')
        self.assertEqual((self.calls, self.reads), ([0, 1], before))
        self.assertEqual((detail['stop_reason'], detail['target_status']), ('TARGET_UNAVAILABLE', 503))

    def test_repeated_502_across_batches_stops_before_publishing_failures(self):
        self.submit([200, 502, 502, 502, 200])
        detail = self.execute('partial')
        self.assertEqual(self.calls, [0, 1, 2, 3])
        self.assertEqual((detail['stop_reason'], detail['target_status']), ('TARGET_UNAVAILABLE', 502))
        self.assertEqual((detail['checked'], detail['passed']), (1, 1))

    def test_504_with_retry_after_keeps_its_status_across_pause_and_resume(self):
        self.submit([200, 504, 200])
        self.pause_on = 1
        self.retry_after = True
        self.execute('paused')
        before = list(self.reads)
        self.resume()
        detail = self.execute('partial')
        self.assertEqual((self.calls, self.reads), ([0, 1], before))
        self.assertEqual((detail['stop_reason'], detail['target_status']), ('TARGET_UNAVAILABLE', 504))

    def test_isolated_503s_settle_on_success_and_end_of_input(self):
        self.submit([200, 503, 503, 200, 503])
        final = self.execute('succeeded')
        self.assertEqual((final['checked'], final['passed'], final['pending']), (5, 2, 0))
        self.assertEqual(len(self.store.events(self.job, types=('item.verdict',))), 5)

    def test_source_balance_survives_missing_counters(self):
        self.submit([200] * 3, max_requests=5, collect_budget={'max_requests': 3, 'max_items': 3})
        self.stall_on = 1
        self.execute('paused')
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual(saved['budget_remaining']['requests'], 0)
        for field in ('requests', 'added'):
            del saved[field]
        self.store.save_checkpoint(self.job, 'collection', saved, emit=False)
        self.resume()
        detail = self.execute('succeeded')
        self.assertEqual(len(self.reads), 3)
        self.assertEqual((detail['checked'], detail['collect']['added']), (2, 2))

    def test_worker_stop_after_source_rollback_cannot_seal_a_lost_batch(self):
        class WorkerStopped(BaseException):
            pass

        self.submit([200] * 2)
        self.wait_for_commit = True
        save = jobs.JobStore.save_checkpoint
        stopped = False

        def interrupt(store, job, name, state, **kwargs):
            nonlocal stopped
            if not stopped and name == 'collection' and state.get('added') == 2:
                stopped = True
                store._conn.rollback()
                raise WorkerStopped
            return save(store, job, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', interrupt), self.assertRaises(WorkerStopped):
            jobrunner.JobRunner(self.home).run_pending()
        self.assertTrue(stopped)
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual((saved['added'], len(saved['completed_feeds'])), (1, 1))
        beat = self.store.checkpoint(self.job, 'heartbeat')['at']
        self.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.resume()
        final = self.execute('succeeded')
        self.assertEqual((self.calls, self.reads), ([0, 1], [0, 1, 1]))
        self.assertEqual((final['checked'], final['collect']['added']), (2, 2))
