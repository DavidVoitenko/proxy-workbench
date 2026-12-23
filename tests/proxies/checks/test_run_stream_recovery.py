"""Restarts of one overlapped API run after several sources and checks were saved.

Neighbouring suites cover a single pause with two sources
(``test_api_run_overlap``) and per-batch target stops
(``test_run_stream_resilience``). These cases pause after three feeds were
committed while the checker also saved progress, restart the service and
finish with the remaining allowance, including a connection error and a
second pause after the last feed.
"""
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
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


COUNT = 4
ADDRESSES = [f'http://192.0.2.{i + 1}:8080' for i in range(COUNT)]
URLS = [f'https://list.invalid/private-{i}' for i in range(COUNT)]


class RunStreamRecovery(unittest.TestCase):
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
        self.stall_on = None
        self.outage = set()
        self.urls = list(URLS)
        # Feed i opens only after address i-1 reached its probe, so the
        # producer and the checker always overlap in the same order.
        self.gates = [asyncio.Event() for _ in range(COUNT)]
        self.gates[0].set()
        self.enterContext(patch.object(p, 'resolve_collect_sources', lambda _: list(self.urls)))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.restart()

    def restart(self):
        # A new service object, as after a worker or desktop restart.
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)

    def post(self, path, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': f'{path.rpartition("/")[2]}-{len(self.calls)}',
                     'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertIn(response.status_code, (200, 202), response.json())
        return response.json()

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        index = URLS.index(url)
        self.reads.append(index)
        await self.gates[index].wait()
        if index in self.outage:
            # One dropped connection; the collector's own retry succeeds.
            self.outage.discard(index)
            raise httpx.ConnectError('synthetic outage', request=httpx.Request('GET', url))
        body = (ADDRESSES[index] + '\n' + ADDRESSES[0] + '\n').encode()
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            index = ADDRESSES.index(proxy)
            self.calls.append(index)
            if index == self.stall_on:
                self.post(self.path + '/pause')
                await asyncio.Future()
            if index + 1 < COUNT:
                self.gates[index + 1].set()
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def submit(self, **options):
        reply = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture', workers=1,
                          check_as_collected=True, reuse_fresh=False, max_seconds=15, **options)
        self.job = reply['job_id']
        self.path = '/v1/jobs/' + self.job

    def execute(self, expected):
        report, = jobrunner.JobRunner(self.home).run_pending()
        reply = get(self.api, self.path, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200)
        detail = reply.json()
        self.assertEqual((report['state'], detail['state']), (expected, expected), (report, detail))
        for private in ('192.0.2.', '.invalid', 'private-', 'completed_feeds'):
            self.assertNotIn(private, json.dumps([report, detail]))
        # Every started read and probe is charged exactly once.
        self.assertEqual(detail['collect']['requests'], len(self.reads))
        self.assertEqual(detail['requests'], len(self.calls))
        self.assertEqual(detail['progress']['finished'], detail['checked'])
        return detail

    def resume(self):
        self.restart()
        self.stall_on = None
        for gate in self.gates:  # Events of the previous event loop.
            gate.set()
        self.post(self.path + '/resume')

    def pause_after_three_feeds(self, **options):
        self.submit(**options)
        self.stall_on = 2
        paused = self.execute('paused')
        # Feeds 0-2 are committed, feed 3 was in flight and the probe of
        # address 2 was cut off, so the checker saved two verdicts.
        self.assertEqual((self.reads, self.calls), ([0, 1, 2, 3], [0, 1, 2]))
        self.assertEqual((paused['checked'], paused['pending'], paused['requests']), (2, 1, 3))
        self.assertEqual((paused['collect']['added'], paused['collect']['sources_done']), (3, 3))
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual(len(saved['completed_feeds']), 3)
        self.verdicts = {ADDRESSES[i]: self.store.item(self.job, db.endpoint_id(ADDRESSES[i])).observation_id
                         for i in (0, 1)}
        return paused

    def assert_measured_once(self, final):
        self.assertEqual((final['checked'], final['passed'], final['pending']), (COUNT, COUNT, 0))
        self.assertEqual((final['progress']['total'], final['progress']['finished']), (COUNT, COUNT))
        self.assertEqual((final['collect']['added'], final['collect']['sources_done'],
                          final['collect']['sources_total']), (COUNT, COUNT, COUNT))
        observed = [row[0] for row in self.conn.execute(
            'SELECT endpoint_id FROM observations WHERE job_id=?', (self.job,))]
        self.assertCountEqual(observed, [db.endpoint_id(address) for address in ADDRESSES])
        for address, observation in self.verdicts.items():
            self.assertEqual(self.store.item(self.job, db.endpoint_id(address)).observation_id, observation)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_restart_reads_only_the_open_feed_through_an_outage_and_spends_the_rest(self):
        self.pause_after_three_feeds(budget={'max_requests': 6},
                                     collect_budget={'max_requests': 7, 'max_items': 6})
        self.outage = {3}
        self.resume()
        final = self.execute('succeeded')
        # The cut-off read, the dropped connection and its retry.
        self.assertEqual(self.reads, [0, 1, 2, 3, 3, 3])
        self.assertEqual(self.calls, [0, 1, 2, 2, 3])
        self.assert_measured_once(final)
        self.assertEqual(final['budget_remaining']['requests'], 6 - 5)
        collect = final['collect']
        self.assertEqual((collect['budget_remaining']['requests'], collect['budget_remaining']['items']),
                         (7 - 6, 6 - COUNT))
        self.assertNotIn('state', collect)

    def pause_after_the_last_feed(self):
        # Five reads and four new members use the whole collection allowance.
        self.pause_after_three_feeds(budget={'max_requests': 7},
                                     collect_budget={'max_requests': 5, 'max_items': COUNT})
        self.resume()
        self.stall_on = 3
        second = self.execute('paused')
        self.assertEqual((self.reads, self.calls), ([0, 1, 2, 3, 3], [0, 1, 2, 2, 3]))
        self.assertEqual((second['collect']['sources_done'], second['collect']['added']), (COUNT, COUNT))
        self.assertEqual(second['collect']['budget_remaining'], {'requests': 0, 'items': 0})
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual((len(saved['completed_feeds']), saved.get('queue_ready')), (COUNT, None))

    def test_second_pause_after_the_last_feed_keeps_an_exactly_spent_collection_complete(self):
        self.pause_after_the_last_feed()
        self.resume()
        final = self.execute('succeeded')
        self.assertEqual((self.reads, self.calls), ([0, 1, 2, 3, 3], [0, 1, 2, 2, 3, 3]))
        self.assert_measured_once(final)
        self.assertEqual(final['budget_remaining']['requests'], 7 - 6)
        collect = final['collect']
        self.assertEqual(collect['budget_remaining'], {'requests': 0, 'items': 0})
        # Nothing was refused: every feed had been read before the pause.
        self.assertNotIn('state', collect)
        self.assertNotIn('stop_reason', collect)

    def test_feed_selected_during_the_pause_is_refused_by_the_spent_collection(self):
        self.pause_after_the_last_feed()
        self.urls.append('https://list.invalid/private-new')
        self.resume()
        final = self.execute('succeeded')
        self.assertEqual((self.reads, self.calls), ([0, 1, 2, 3, 3], [0, 1, 2, 2, 3, 3]))
        self.assertEqual((final['checked'], final['pending']), (COUNT, 0))
        collect = final['collect']
        self.assertEqual((collect['state'], collect['stop_reason']), ('partial', 'E_LIMIT_BUDGET'))
        self.assertEqual(collect['budget_remaining'], {'requests': 0, 'items': 0})

    def test_spent_collection_with_an_unread_feed_still_reports_the_budget_stop(self):
        self.pause_after_three_feeds(budget={'max_requests': 6}, collect_budget={'max_requests': 4})
        self.resume()
        final = self.execute('succeeded')
        self.assertEqual((self.reads, self.calls), ([0, 1, 2, 3], [0, 1, 2, 2]))
        self.assertEqual((final['checked'], final['pending'], final['requests']), (3, 0, 4))
        collect = final['collect']
        self.assertEqual((collect['state'], collect['stop_reason']), ('partial', 'E_LIMIT_BUDGET'))
        self.assertEqual((collect['sources_done'], collect['budget_remaining']['requests']), (3, 0))


if __name__ == '__main__':
    unittest.main()
