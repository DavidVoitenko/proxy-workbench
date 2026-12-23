"""CLI run forecasts use one root summary even when each batch owns a queue."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import sqlite3
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_cli_resume_collection as fixture


class CliRunEta(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.store = jobs.JobStore(case.conn)

    def root(self):
        return self.store.jobs(kind='run', newest_first=True, limit=1)[0].id

    def forecast(self, root):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = __main__.main(['run-eta', '--job', root, '--data', str(self.case.home)])
        self.assertEqual(rc, 0)
        self.assertNotIn('.invalid', out.getvalue())
        self.assertNotIn('192.0.2.', out.getvalue())
        return json.loads(out.getvalue())

    def test_child_pause_then_resume_keeps_one_durable_total(self):
        case = self.case
        options = ('--check-as-collected', '--want', '2', '--max-requests', '4')
        case.cli(*options, wait_for=fixture.A, interrupt=fixture.B)
        root = self.root()
        self.assertEqual(self.store.job(root).state, 'succeeded')
        paused = self.forecast(root)
        self.assertEqual((paused['state'], paused['eta_queue_reason']), ('paused', 'paused'))
        self.assertEqual((paused['checked'], paused['pending'], paused['remaining']), (1, 1, 1))
        self.assertEqual((paused['new_checks'], paused['reused_checks']), (1, 0))
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], [fixture.B]))
        self.assertEqual(result['requests'], 3)
        final = self.forecast(root)
        self.assertEqual((final['checked'], final['new_checks'], final['reused_checks']), (2, 2, 0))
        self.assertEqual((final['state'], final['eta_goal_s'], final['eta_queue_s']), ('succeeded', 0, 0))
        self.assertGreater(final['active_s'], paused['active_s'])
        self.assertAlmostEqual(final['checks_per_s'], 2 / final['active_s'])
        self.assertIsNone(self.store.checkpoint(root, 'cli_resume'))

        def guard(action, table, *args):
            if action == sqlite3.SQLITE_READ and table in ('job_item', 'observations', 'membership', 'endpoints'):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        case.conn.set_authorizer(guard)
        try:
            self.assertEqual(self.store.run_eta(root), final)
        finally:
            case.conn.set_authorizer(None)

    def test_unbudgeted_cli_publishes_a_live_forecast_in_a_later_batch(self):
        case = self.case
        case.rows[fixture.SLOW] = [fixture.B, fixture.C]
        samples = []

        def client(proxy, config):
            async def answer(request):
                case.hits.append(proxy)
                if proxy == fixture.A:
                    case.inflight.set()
                if len(case.hits) == 3:
                    async with asyncio.timeout(3):
                        while True:
                            current = self.store.run_eta(self.root())
                            if current['eta_goal_s'] is not None:
                                samples.append(current)
                                break
                            await asyncio.sleep(.01)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', client):
            case.cli('--check-as-collected', '--want', '3', wait_for=fixture.A)
        sample, = samples
        self.assertEqual((sample['state'], sample['new_checks'], sample['remaining']), ('running', 2, 1))
        self.assertEqual(sample['eta_goal_s'], sample['eta_queue_s'])
        self.assertGreater(sample['eta_goal_s'], 0)

    def test_reuse_in_sequential_cli_counts_only_new_measurements_for_speed(self):
        case = self.case
        case.cli()
        case.rows[fixture.SLOW].append(fixture.C)
        case.hits.clear()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = __main__.main(['run', '--data', str(case.home), '--url', 'https://service.invalid/health',
                                '--attempts', '1', '--workers', '1', '--prefilter', '0', '--rate', '0'])
        self.assertEqual(rc, 0)
        self.assertEqual(case.hits, [fixture.C])
        current = self.forecast(self.root())
        self.assertEqual((current['checked'], current['new_checks'], current['reused_checks']), (3, 1, 2))
        self.assertAlmostEqual(current['checks_per_s'], 1 / current['active_s'])

    def test_legacy_untimed_marker_does_not_invent_a_rate(self):
        case = self.case
        case.cli(interrupt=fixture.B)
        root = self.root()
        case.conn.execute("DELETE FROM checkpoint WHERE name IN ('cli_progress','run_counts')")
        case.conn.commit()
        self.assertEqual(self.forecast(root)['eta_queue_reason'], 'cli_batch_journal')
        case.cli()
        current = self.forecast(root)
        self.assertEqual((current['checked'], current['pending']), (2, 0))
        self.assertIsNone(current['active_s'])
        self.assertIsNone(current['checks_per_s'])
