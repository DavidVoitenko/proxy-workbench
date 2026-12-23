"""A named profile and its job each grant one budget across all resumptions."""
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import profiles, engine as p, service_catalog as servicecatalog
from tests.support.workbench_support import add_candidate


class WorkerProfileResumeBudgetTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                            (socket, 'getaddrinfo'), (p, 'export')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected I/O')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(home))
        self.store = self.wb.jobs()
        for i in range(9):
            add_candidate(self.wb.conn, f'http://item{i}.invalid:8080')
        self.wb.conn.commit()
        probe = servicecatalog.Probe('local', 'https://service.invalid/health', 'GET', (200,),
                                     'healthy', None, (), 'fixture', 'fixture')
        preset = SimpleNamespace(probes=(probe,), title_ru='local')
        catalog = SimpleNamespace(preset=lambda key: preset)
        self.enterContext(patch.object(servicecatalog, 'load_catalog', return_value=catalog))
        spec = profiles.create_spec(targets=[dict(id='local')], attempts=1,
                                    budget=dict(max_probes=7, max_duration_s=10))
        self.ref = self.wb.profiles().create('Local fixture', spec)
        self.elapsed = 100.0
        self.enterContext(patch.object(jobrunner, 'time', SimpleNamespace(monotonic=lambda: self.elapsed)))
        self.worker = jobrunner.JobRunner(home, scan=self.scan)

    def submit(self, **limits):
        self.calls = []
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, self.ref.profile_id, self.ref.revision, budgets=limits)
        queue = jobrunner.queue_items(self.wb, scope.collection_id)
        self.job = self.store.submit('check', scope, queue)

    async def scan(self, conn, config, *, job_store, job_id, run_state, max_requests, deadline_s, **kwargs):
        self.calls.append((max_requests, deadline_s))
        requests, seconds = self.cost
        for _ in range(requests):
            item = job_store.claim(job_id)
            job_store.finish_item(job_id, item.item_id, 'done', observation_id='fixture-' + item.item_id)
        progress = job_store.progress(job_id)
        # The scanner reports this segment's costs but the whole queue's progress.
        run_state.update(state='partial', stop_reason='stopped', requests=requests, bytes=100 * requests,
                         scope_candidates=progress.total, checked=progress.finished,
                         pending=progress.unfinished, passed=progress.finished - 1)
        self.elapsed += seconds
        job_store.pause(job_id)

    def segment(self, requests, seconds):
        self.cost = requests, seconds
        if self.calls:
            self.elapsed += 60  # Time spent paused cannot consume the next segment.
            self.store.resume(self.job.id)
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], self.job.id)
        return report

    def test_profile_only_limits_shrink_after_each_pause(self):
        self.submit()
        for cost, remaining in (((3, 2.5), (4, 7.5)), ((2, 1.25), (2, 6.25)), ((1, .5), (1, 5.75))):
            report = self.segment(*cost)
            self.assertEqual(report['state'], 'paused')
            self.assertEqual(report['result']['budget_remaining'],
                             dict(requests=remaining[0], seconds=remaining[1]))
        self.assertEqual(self.calls, [(7, 10), (4, 7.5), (2, 6.25)])

    def test_legacy_and_cli_time_limits_also_span_pauses(self):
        for name in ('deadline_s', 'timeout_s'):
            with self.subTest(field=name):
                self.submit(**{name: 4})
                first = self.segment(1, 2.5)
                self.assertEqual(first['result']['budget_remaining']['seconds'], 1.5)
                self.segment(1, 1.5)
                last = self.segment(0, 0)
                self.assertEqual(last['result']['budget_remaining'], {'requests': 5, 'seconds': 0})
                self.assertEqual(self.calls, [(7, 4), (6, 1.5)])

    def test_job_and_profile_can_each_be_stricter_in_one_dimension(self):
        for requests, seconds, expected in ((5, 30, [(5, 10), (2, 7.5)]), (50, 6, [(7, 6), (4, 3.5)])):
            with self.subTest(max_requests=requests, max_seconds=seconds):
                self.submit(max_requests=requests, max_seconds=seconds)
                self.assertEqual(self.segment(3, 2.5)['state'], 'paused')
                self.assertEqual(self.segment(1, 1)['state'], 'paused')
                self.assertEqual(self.calls, expected)

    def test_exhausted_budget_keeps_last_progress_and_does_not_restart_scan(self):
        cases = [
            ('profile requests', dict(max_requests=50, max_seconds=30), (4, 1.25)),
            ('profile duration', {}, (1, 7.5)),
            ('job requests', dict(max_requests=4), (1, 1.25)),
        ]
        for cause, limits, tail in cases:
            with self.subTest(cause=cause):
                self.submit(**limits)
                self.assertEqual(self.segment(3, 2.5)['state'], 'paused')
                self.assertEqual(self.segment(*tail)['state'], 'paused')
                exhausted = self.segment(0, 0)
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(exhausted['state'], 'partial')
                saved = self.store.checkpoint(self.job.id, 'execution')['state']
                checked = 3 + tail[0]
                self.assertEqual(saved['stop_reason'], 'E_LIMIT_BUDGET')
                self.assertIn(0, saved['budget_remaining'].values())
                self.assertEqual((saved['requests'], saved['bytes'], saved['seconds']),
                                 (checked, 100 * checked, 2.5 + tail[1]))
                self.assertEqual((saved.get('checked'), saved.get('pending'), saved.get('passed')),
                                 (checked, 9 - checked, checked - 1))
