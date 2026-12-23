"""A durable run forecast reads only the aggregate journal."""
import asyncio
import json
import sqlite3
import unittest

from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as overlap
from tests.proxies.checks import test_api_combined_run as combined, test_run_stream_resilience as streams


class RunForecast(unittest.TestCase):
    def fixture(self, case):
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def test_running_estimates_use_confirmed_units_and_do_not_scan_items(self):
        case = self.fixture(streams.StreamResilience())
        store = case.store
        scope = jobs.Scope(case.group, 'fixture', 1, filters={
            'want': 6, 'count_what': 'ip', 'reuse_fresh': False, 'check_as_collected': True})
        key = store.start(store.submit('run', scope).id).id
        store.save_checkpoint(key, 'collection', {'sources_done': 1, 'sources_total': 2}, emit=False)
        counters = dict(checked=10, pending=20, passed=9, found=4, seconds=5, queue_seq=store.last_seq(key))
        store.save_checkpoint(key, 'execution', counters, emit=False)
        self.assertEqual(store.run_eta(key)['eta_queue_reason'], 'collecting')
        store.save_checkpoint(key, 'collection', {'sources_done': 2, 'sources_total': 2,
                                                  'completed_feeds': ['private-marker']}, emit=False)

        def guard(action, table, *args):
            if action == sqlite3.SQLITE_READ and table in ('job_item', 'observations', 'membership', 'endpoints'):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        case.conn.set_authorizer(guard)
        try:
            view = store.run_eta(key)
            self.assertEqual(view, store.run_eta(key))
        finally:
            case.conn.set_authorizer(None)
        self.assertEqual((view['new_checks'], view['reused_checks'], view['checks_per_s']), (10, 0, 2))
        self.assertEqual((view['count_what'], view['remaining']), ('ip', 2))
        self.assertEqual((view['eta_goal_s'], view['eta_queue_s']), (2.5, 10))
        self.assertNotIn('private-marker', json.dumps(view))
        for updates, reason in (({'checked': 1, 'found': 1}, 'insufficient_samples'),
                                ({'found': 0}, 'no_matches'),
                                ({'pending': 1}, 'target_unreachable'),
                                ({'queue_seq': 0}, 'awaiting_checkpoint')):
            store.save_checkpoint(key, 'execution', counters | updates, emit=False)
            view = store.run_eta(key)
            self.assertIsNone(view['eta_goal_s'])
            self.assertEqual(view['eta_goal_reason'], reason)

    def test_waiting_for_the_last_reply_exposes_a_live_forecast(self):
        case = self.fixture(overlap.ApiRunOverlapTests())
        case.rows = {overlap.FAST: [overlap.A, overlap.B, overlap.C], overlap.SLOW: [overlap.A]}
        case.submit(want=3)
        samples = []

        def client(proxy, config):
            async def answer(request):
                case.checks.append(proxy)
                case.first_check.set()
                if len(case.checks) == 3:
                    async with asyncio.timeout(2):
                        while True:
                            view = case.store.run_eta(case.job)
                            if view['eta_goal_s'] is not None:
                                samples.append(view)
                                break
                            await asyncio.sleep(.01)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', client):
            case.execute()
        sample, = samples
        self.assertEqual((sample['state'], sample['new_checks'], sample['remaining']), ('running', 2, 1))
        self.assertEqual(sample['eta_goal_s'], sample['eta_queue_s'])
        self.assertGreater(sample['eta_goal_s'], 0)

    def test_pause_resume_and_restart_use_active_segment_seconds_only(self):
        case = self.fixture(streams.StreamResilience())
        case.submit([200] * 6, max_requests=8)
        case.stall_on = 3
        case.execute('paused')
        before = case.store.run_eta(case.job)
        self.assertEqual((before['new_checks'], before['pending']), (3, 1))
        self.assertEqual((before['eta_queue_s'], before['eta_queue_reason']), (None, 'paused'))
        self.assertEqual(before['eta_goal_reason'], 'no_goal')
        later = jobs.JobStore(case.conn, clock=lambda: 10**11)
        self.assertEqual(before, later.run_eta(case.job))
        case.resume()
        case.execute('succeeded')
        final = later.run_eta(case.job)
        self.assertEqual((final['new_checks'], final['reused_checks'], final['eta_queue_s']), (6, 0, 0))
        self.assertGreater(final['active_s'], before['active_s'])
        self.assertAlmostEqual(final['checks_per_s'], 6 / final['active_s'])

    def test_reused_observations_do_not_inflate_measurement_rate(self):
        case = self.fixture(combined.CombinedRun())
        case.submit('first', want=2)
        case.execute('succeeded')
        case.sources.return_value = [combined.FIRST, combined.SECOND]
        case.submit('second', want=3)
        final = case.execute('succeeded')
        self.assertEqual(final['requests'], 1)
        view = jobs.JobStore(case.conn).run_eta(case.job_id)
        self.assertEqual((view['new_checks'], view['reused_checks']), (1, 2))
        self.assertEqual((view['new_share'], view['reused_share']), (1/3, 2/3))
        self.assertEqual((view['eta_goal_s'], view['remaining'], view['eta_queue_s']), (0, 0, 0))
        self.assertAlmostEqual(view['checks_per_s'], 1 / view['active_s'])
        self.assertNotIn('.invalid', json.dumps(view))


class PublicRunForecast(unittest.TestCase):
    def test_api_and_cli_return_the_same_committed_counts(self):
        import subprocess
        import sys
        case = overlap.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.submit(want=2)
        case.execute()
        base = overlap.get(case.api, case.path, key=overlap.ADMIN.key_id)
        self.assertNotIn('eta', base.json())
        response = overlap.get(case.api, case.path, key=overlap.ADMIN.key_id, query='eta=true')
        self.assertEqual(response.status_code, 200)
        result = response.json()['eta']
        self.assertEqual(result['state'], 'succeeded')
        self.assertEqual(result['remaining'], 0)
        self.assertEqual(result['eta_goal_s'], 0)
        def run(job):
            return subprocess.run([sys.executable, '-m', 'proxy_workbench', 'run-eta',
                                   '--data', str(case.home), '--job', job],
                                  capture_output=True, timeout=20, text=True)
        reply = run(case.job)
        self.assertEqual(reply.returncode, 0)
        self.assertEqual(json.loads(reply.stdout), result)
        denied = run('private-marker')
        self.assertEqual(denied.returncode, 2)
        self.assertNotIn('private-marker', denied.stdout + denied.stderr)
