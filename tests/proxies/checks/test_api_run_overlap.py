"""One durable API run can check committed inputs while another list is in flight."""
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
from tests.support.workbench_support import add_candidate, store_profile


FAST, SLOW = ('https://lists.invalid/private-' + name for name in ('fast', 'slow'))
A, B, C = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]


class ApiRunOverlapTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        config = p.validate_targets([dict(url='https://service.invalid/check', contains='ok')],
                                    SimpleNamespace(attempts=1, timeout=3, max_bytes=128))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.rows = {FAST: [A], SLOW: [B]}
        self.reads, self.checks = [], []
        self.first_check, self.slow_open = asyncio.Event(), asyncio.Event()
        self.slow_released = self.slow_cancelled = False
        self.stall = self.pause_after_commit = False
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[FAST, SLOW]))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        if url == SLOW:
            self.slow_open.set()
            # This response cannot produce a candidate until a real probe
            # has reached its transport. Timeouts only guard against deadlock.
            async with asyncio.timeout(5) as guard:
                await self.first_check.wait()
                if self.pause_after_commit:
                    # Observe the commit from a separate SQLite connection.
                    while not self.store.progress(self.job).finished:
                        await asyncio.sleep(.01)
                    self.post(self.path + '/pause')
                if self.stall or self.pause_after_commit:
                    try:
                        await asyncio.Future()
                    except asyncio.CancelledError:
                        self.slow_cancelled = not guard.expired()
                        raise
            self.slow_released = True
        body = ('\n'.join(self.rows[url]) + '\n').encode()
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            self.checks.append(proxy)
            if self.stall:
                # The goal can only be reached with an outstanding reader.
                await self.slow_open.wait()
            self.first_check.set()
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def post(self, path, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': path.split('/')[-1], 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, 202 if path.endswith('/run') else 200, response.json())
        return response.json()

    def submit(self, **options):
        data = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture',
                         workers=1, max_seconds=10, check_as_collected=True, reuse_fresh=False, **options)
        self.job = data['job_id']
        self.path = '/v1/jobs/' + self.job

    def execute(self, expected='succeeded'):
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (self.job, expected), report)
        reply = get(self.api, self.path, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200, reply.json())
        detail = reply.json()
        self.assertEqual((detail['id'], detail['state']), (self.job, expected))
        self.assertEqual([job.id for job in self.store.jobs()], [self.job])
        for private in ('192.0.2.', '.invalid', 'private-', 'completed_feeds'):
            self.assertNotIn(private, json.dumps([report, detail]))
        return detail

    def assert_checked(self, detail, *proxies):
        self.assertTrue(self.slow_released)
        self.assertCountEqual(self.checks, proxies)
        items = self.store.items(self.job)
        endpoints = [db.endpoint_id(proxy) for proxy in proxies]
        self.assertCountEqual([item.endpoint_id for item in items], endpoints)
        observed = self.conn.execute('SELECT job_id, endpoint_id FROM observations')
        self.assertCountEqual(list(map(tuple, observed)), [(self.job, endpoint) for endpoint in endpoints])
        count = len(proxies)
        self.assertEqual((detail['checked'], detail['passed'], detail['requests']), (count, count, count))
        self.assertEqual((detail['progress']['finished'], detail['progress']['total']), (count, count))

    def test_interrupted_seal_recovers_without_reissuing_completed_probes(self):
        self.submit()
        self.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = self.execute('paused')
        self.assertEqual(paused['progress']['finished'],2)
        self.assertEqual(paused['requests'],2)
        self.assertEqual(paused['collect']['requests'],2)
        self.assertFalse(self.store.checkpoint(self.job,'collection')['state'].get('queue_ready'))
        self.conn.execute('DROP TRIGGER lose_seal')
        self.post(self.path+'/resume')
        final = self.execute()
        self.assert_checked(final,A,B)
        self.assertCountEqual(self.reads,[FAST,SLOW])
        self.assertEqual(final['collect']['requests'],2)

    def test_rollback_of_later_feed_charges_io_and_keeps_only_committed_members(self):
        self.submit(collect_budget={'max_requests':3,'max_items':2})
        self.conn.execute("""CREATE TRIGGER lose_source BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.added')=2
            BEGIN SELECT RAISE(ROLLBACK, 'lost batch'); END""")
        paused = self.execute('paused')
        self.assertEqual(paused['collect']['requests'],2)
        self.assertEqual(paused['collect']['added'],1)
        self.assertEqual(paused['collect']['budget_remaining']['items'],1)
        self.assertEqual([row[0] for row in p.collection_candidates(self.conn,self.group)],[A])
        self.assertEqual(paused['requests'],len(self.checks))
        done = paused['progress']['finished']
        self.conn.execute('DROP TRIGGER lose_source')
        self.post(self.path+'/resume')
        final = self.execute()
        self.assertEqual(final['collect']['added'],2)
        self.assertCountEqual(self.reads,[FAST,SLOW,SLOW])
        self.assertEqual(final['requests'],len(self.checks))
        self.assertEqual(self.checks.count(A),1 if done else 2)
        self.assertEqual(self.checks.count(B),1)
        self.assertEqual(final['progress']['finished'],2)

    def test_first_probe_unlocks_late_source_and_duplicates_share_one_queue(self):
        self.rows = {FAST: [A, A], SLOW: [A, B, B]}
        self.submit()
        final = self.execute()
        self.assertEqual(self.checks, [A, B])
        self.assert_checked(final, A, B)
        self.assertCountEqual(self.reads, [FAST, SLOW])
        self.assertEqual((final['collect']['added'], final['collect']['requests']), (2, 2))

    def test_collection_and_protocol_constrain_both_batches(self):
        add_candidate(self.conn, C)  # Only in the public collection.
        self.conn.commit()
        self.rows = {FAST: ['socks5://192.0.2.4:1080', A], SLOW: [B, 'socks5://192.0.2.5:1080']}
        self.submit(protocol='http')
        final = self.execute()
        self.assertEqual(final['collect']['added'], 4)
        self.assert_checked(final, A, B)

    def test_item_limit_counts_already_queued_addresses_and_skips_duplicate_prefix(self):
        self.rows[SLOW] = [A, B, C]
        self.submit(budget={'max_items': 2})
        final = self.execute()
        self.assertEqual(final['collect']['added'], 3)
        self.assert_checked(final, A, B)

    def test_last_permitted_request_can_finish_the_entire_run_without_a_search_goal(self):
        self.submit(budget={'max_requests': 2})
        final = self.execute()
        self.assert_checked(final, A, B)
        self.assertEqual(final['pending'], 0)
        self.assertEqual(final['budget_remaining']['requests'], 0)
        self.assertNotEqual(final.get('stop_reason'), 'E_LIMIT_BUDGET')

    def test_full_check_queue_does_not_hide_an_interrupted_source(self):
        self.stall = True
        self.submit(budget={'max_requests': 1})
        final = self.execute('partial')
        self.assertTrue(self.slow_cancelled)
        self.assertEqual(final['pending'], 0)
        self.assertEqual(final['stop_reason'], 'E_LIMIT_BUDGET')

    def test_check_request_limit_is_shared_and_distinct_from_collection_requests(self):
        self.rows[SLOW] = [B, C]
        self.submit(budget={'max_requests': 2}, collect_budget={'max_requests': 2})
        final = self.execute('partial')
        self.assertTrue(self.slow_released)
        self.assertEqual((final['collect']['requests'], final['collect']['added']), (2, 3))
        self.assertEqual((final['stop_reason'], final['budget_remaining']['requests']), ('E_LIMIT_BUDGET', 0))
        self.assertEqual((final['requests'], final['checked'], final['pending']), (2, 2, 1))
        self.assertEqual((final['progress']['total'], final['progress']['finished']), (3, 2))
        self.assertEqual(len(self.checks), 2)
        self.assertEqual(self.checks[0], A)
        self.assertIn(self.checks[1], (B, C))

    def test_want_cancels_the_blocked_reader_without_waiting_for_a_deadline(self):
        self.stall = True
        self.submit(want=1)
        final = self.execute()
        self.assertTrue(self.slow_cancelled)
        self.assertFalse(self.slow_released)
        self.assertEqual(self.checks, [A])
        self.assertEqual((final['goal_met'], final['found'], final['stop_reason']), (True, 1, 'want_reached'))
        self.assertEqual((final['collect']['requests'], final['requests']), (2, 1))

    def test_ip_goal_does_not_count_another_port_in_a_later_batch_twice(self):
        other_port = 'http://192.0.2.1:8081'
        self.rows[SLOW] = [other_port]
        self.submit(want=2, count_what='ip')
        final = self.execute()
        self.assert_checked(final, A, other_port)
        self.assertEqual((final['goal_met'], final['found'], final['stop_reason']), (False, 1, 'want_short_ip'))

    def test_resume_retries_only_the_unfinished_source_and_keeps_the_committed_probe(self):
        self.pause_after_commit = True
        self.submit(want=2, budget={'max_requests': 2}, collect_budget={'max_requests': 3})
        paused = self.execute('paused')
        self.assertEqual((self.checks, paused['progress']['finished']), ([A], 1))
        self.assertEqual((paused['collect']['requests'], paused['requests']), (2, 1))
        first = self.store.item(self.job, db.endpoint_id(A)).observation_id
        self.assertIsNotNone(first)
        self.pause_after_commit = False
        self.post(self.path + '/resume')
        final = self.execute()
        self.assert_checked(final, A, B)
        self.assertEqual(self.store.item(self.job, db.endpoint_id(A)).observation_id, first)
        self.assertCountEqual(self.reads, [FAST, SLOW, SLOW])
        self.assertEqual((final['collect']['requests'], final['collect']['added']), (3, 2))
        self.assertEqual((final['goal_met'], final['found']), (True, 2))
