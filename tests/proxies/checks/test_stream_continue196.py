"""Recovery between CLI batches and across event loops in the local pipeline."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_cli_resume_collection as cli
from tests.proxies.checks import test_pipeline_support as support
from tests.support.offline_guard import offline_network


class ContinueRun(unittest.TestCase):
    def setUp(self):
        self.case = cli.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def observations(self):
        return list(self.case.conn.execute('SELECT id FROM observations ORDER BY id'))

    def test_interrupted_source_report_preserves_both_batches_without_deadline(self):
        case = self.case
        options = ('--check-as-collected', '--collect-max-requests', '5', '--max-requests', '5')
        atomic = cli.p.atomic

        def stop(path, content):
            if Path(path).name == 'sources-report.json':
                raise asyncio.CancelledError
            return atomic(path, content)

        with patch.object(cli.p, 'atomic', stop):
            case.cli(*options, interrupt='report', wait_for=cli.A)
        self.assertEqual((case.feeds, case.hits), ([cli.FAST, cli.SLOW], [cli.A, cli.B]))
        before = self.observations()
        self.assertEqual(len(before), 2)
        report = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((report['checked'], report['pending'], report['requests']), (2, 0, 2))
        self.assertEqual(self.observations(), before)
        self.assertTrue((case.home / 'sources-report.json').exists())
        self.assertEqual(case.conn.execute('SELECT count(*) FROM job').fetchone()[0], 2)
        case.cli(*options)
        self.assertCountEqual(case.feeds, [cli.FAST, cli.SLOW])
        self.assertCountEqual(case.hits, [cli.A, cli.B])

    def test_write_error_rechecks_only_a_changed_plan_and_charges_the_original_budget(self):
        case = self.case
        argv = ['run', '--data', str(case.home), '--url', 'https://service.invalid/health',
                '--attempts', '1', '--workers', '1', '--prefilter', '0', '--rate', '0', '--recheck',
                '--check-as-collected', '--collect-max-requests', '3', '--max-requests', '3',
                '--progress-file', str(case.progress)]
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            # A directory at the destination makes atomic replacement fail.
            report = case.home / 'sources-report.json'
            report.mkdir()
            self.assertEqual(cli.__main__.main(argv), 2, output.getvalue())
            self.assertCountEqual(case.hits, [cli.A, cli.B])
            case.feeds.clear()
            case.hits.clear()
            report.rmdir()
            case.first = cli.REPLACED
            self.assertEqual(cli.__main__.main(argv), 0, output.getvalue())
        self.assertEqual((case.feeds, case.hits), ([cli.REPLACED], [cli.C]))
        self.assertEqual(len(self.observations()), 3)
        progress = json.loads(case.progress.read_bytes())
        self.assertEqual((progress['requests'], progress['checked'], progress['pending']), (3, 3, 0))
        collected, = case.conn.execute("SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()
        self.assertEqual(json.loads(collected)['requests'], 3)


class RestartPipeline(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def test_slow_source_after_disconnect_gets_a_worker_on_the_new_loop(self):
        first, second = pl.synthetic_endpoints(2)
        reads, attempts, checks = [], [], []

        async def slow():
            attempts.append(True)
            await asyncio.sleep(.01)
            if len(attempts) == 1:
                raise OSError()
            yield (second + '\n').encode()

        engine = pl.Pipeline(support.config(
            [support.chunk_source('done', [first], calls=reads), pl.SourceSpec('slow', slow)],
            pl.Runners(basic=support.recording_runner(calls=checks)), budgets=pl.Budgets(max_inflight=1)))
        paused = asyncio.run(engine.run())
        self.assertEqual((paused.state, paused.metrics.measured), ('partial', 1))
        final = asyncio.run(engine.run())
        self.assertEqual((final.state, final.remaining), ('complete', ()))
        self.assertEqual((len(reads), len(attempts)), (1, 2))
        self.assertEqual([endpoint for _, endpoint, _ in checks], [first, second])

    def test_workers_wait_for_target_after_resume_with_new_event_loop(self):
        endpoints = pl.synthetic_endpoints(4)
        checks = []

        async def target(item, *, stage, limit):
            checks.append(item.endpoint)
            await asyncio.sleep(0)
            if len(checks) == 1:
                engine.control.pause()
            return pl.StageOutcome(stage, True, requests=1)

        engine = pl.Pipeline(support.config(
            [pl.fixture_source('list', endpoints)], pl.Runners(basic=support.recording_runner(), expensive=target),
            limits=pl.Limits(targets=(pl.TargetPolicy('judge', max_inflight=1),)),
            budgets=pl.Budgets(max_inflight=2)))
        paused = asyncio.run(engine.run())
        self.assertEqual((paused.state, paused.metrics.measured), ('paused', 2))
        engine.control.resume()
        final = asyncio.run(engine.run())
        self.assertEqual((final.state, final.remaining), ('complete', ()))
        self.assertEqual((final.counters.sources_read, final.counters.passed_endpoints), (1, 4))
        self.assertEqual(checks, list(endpoints))

    def test_saturated_host_is_retried_after_pause_on_new_loop(self):
        endpoints = [f'http://192.0.2.1:{port}' for port in range(8000, 8008)]
        checks = []
        active = 0
        peak = 0

        async def basic(item, *, stage, limit):
            nonlocal active, peak
            checks.append(item.endpoint)
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(.005)
            active -= 1
            if len(checks) == 1:
                engine.control.pause()
            return pl.StageOutcome(stage, True, requests=1)

        engine = pl.Pipeline(support.config(
            [pl.fixture_source('list', endpoints)], pl.Runners(basic=basic),
            budgets=pl.Budgets(max_inflight=3, max_queue_items=1)))
        paused = asyncio.run(engine.run())
        self.assertEqual((paused.state, paused.metrics.measured), ('paused', 1))
        engine.control.resume()
        final = asyncio.run(engine.run())
        self.assertEqual((final.state, final.remaining), ('complete', ()))
        self.assertEqual(final.counters.passed_endpoints, len(endpoints))
        self.assertCountEqual(checks, endpoints)
        self.assertEqual(peak, 1)

    def test_control_only_releases_current_host_timers_on_stop(self):
        control = pl.PipelineControl()

        async def run(stop):
            timers = [asyncio.create_task(control.wait_interval(60, asyncio.Event())) for _ in range(2)]
            await asyncio.sleep(.01)
            self.assertFalse(any(task.done() for task in timers))
            stop()
            await asyncio.wait_for(asyncio.gather(*timers), 1)

        asyncio.run(run(control.pause))
        control.resume()
        asyncio.run(run(control.cancel))
