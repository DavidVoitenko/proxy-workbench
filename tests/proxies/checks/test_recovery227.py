"""A saved search goal can outlive a cancelled list reader and a failed seal."""
import asyncio
from contextlib import asynccontextmanager
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as fixture
from tests.support.workbench_support import add_candidate


class ResumeReachedGoal(unittest.TestCase):
    def interrupted(self, unit='endpoint'):
        case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.stall = True
        case.submit(want=1, count_what=unit, budget={'max_requests': 3, 'max_bytes': 512},
                    collect_budget={'max_requests': 3, 'max_bytes': 1024, 'max_items': 2})
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        self.assertTrue(case.slow_cancelled)
        self.assertEqual(case.checks, [fixture.A])
        self.assertCountEqual(case.reads, [fixture.FAST, fixture.SLOW])
        self.assertEqual((paused['checked'], paused['collect']['sources_done']), (1, 1))
        self.assertEqual(case.store.checkpoint(case.job, 'execution')['state']['found'], 1)
        case.conn.execute('DROP TRIGGER lose_seal')
        case.api = apiv1.ApiV1(api.WorkbenchService(case.home), fixture.FakeKeys([fixture.ADMIN]))
        case.addCleanup(case.api.service._progress_version.close)
        case.stall = False
        return case, paused

    def test_restart_revalidates_goal_before_reopening_cancelled_reader(self):
        for unit in ('endpoint', 'ip'):
            with self.subTest(unit=unit):
                case, paused = self.interrupted(unit)
                observation = case.store.item(case.job, db.endpoint_id(fixture.A)).observation_id
                case.post(case.path + '/resume')
                with patch.object(proxytool, 'resolve_collect_sources',
                                  side_effect=AssertionError('unexpected list resolution')) as sources:
                    final = case.execute()
                    sources.assert_not_called()
                self.assertEqual((final['stop_reason'], final['found'], final['pending']), ('want_reached', 1, 0))
                self.assertEqual(case.store.item(case.job, db.endpoint_id(fixture.A)).observation_id, observation)
                self.assertEqual(case.checks, [fixture.A])
                self.assertCountEqual(case.reads, [fixture.FAST, fixture.SLOW])
                for key in ('requests', 'bytes'):
                    self.assertEqual(final[key], paused[key])
                    self.assertEqual(final['budget_remaining'][key], paused['budget_remaining'][key])
                    self.assertEqual(final['collect'][key], paused['collect'][key])
                self.assertEqual(final['collect']['budget_remaining'], paused['collect']['budget_remaining'])
                self.assertTrue(case.store.checkpoint(case.job, 'collection')['state']['queue_ready'])

    def test_pause_while_closing_sibling_preserves_cost_of_both_readers(self):
        case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.stall = True
        case.submit(want=1, budget={'max_requests': 3}, collect_budget={'max_requests': 3})

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            try:
                async with case.feed(client, url, *args, **kwargs) as response:
                    yield response
            except asyncio.CancelledError:
                if url == fixture.SLOW:
                    case.post(case.path + '/pause')
                raise

        with patch.object(proxytool, '_source_stream', feed):
            paused = case.execute('paused')
        self.assertTrue(case.slow_cancelled)
        self.assertEqual((paused['requests'], paused['collect']['requests']), (1, 2))
        case.post(case.path + '/resume')
        final = case.execute()
        self.assertEqual(case.checks, [fixture.A])
        self.assertCountEqual(case.reads, [fixture.FAST, fixture.SLOW])
        self.assertEqual((final['goal_met'], final['found'], final['checked']), (True, 1, 1))
        self.assertEqual((final['requests'], final['collect']['requests']), (1, 2))
        self.assertEqual(final['collect']['budget_remaining']['requests'], 1)

    def test_expired_observation_resumes_missing_list_with_remaining_budget(self):
        case, paused = self.interrupted()
        case.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.valid_until', 1) WHERE job_id=?",
                          (case.job,))
        add_candidate(case.conn, fixture.C, collection_id=case.group)
        case.conn.commit()
        # The resumed feed and the new pending check each need the other
        # to start. Waiting for a whole batch in either direction deadlocks.
        case.first_check = asyncio.Event()
        case.slow_open = asyncio.Event()

        def client(proxy, config):
            async def answer(request):
                case.checks.append(proxy)
                if proxy == fixture.C:
                    await asyncio.wait_for(case.slow_open.wait(), 1)
                    case.first_check.set()
                    return httpx.Response(200, content=b'no')
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        case.post(case.path + '/resume')
        with patch.object(proxytool, 'proxy_client', client):
            final = case.execute()
        self.assertEqual(case.reads, [fixture.FAST, fixture.SLOW, fixture.SLOW])
        self.assertEqual(case.checks, [fixture.A, fixture.C, fixture.B])
        self.assertEqual((final['checked'], final['found'], final['requests']), (3, 1, 3))
        self.assertEqual(final['collect']['budget_remaining']['requests'], 0)
        self.assertEqual(final['collect']['bytes'], paused['collect']['bytes'] + len(fixture.B) + 1)
        self.assertEqual(final['budget_remaining']['requests'], 0)
