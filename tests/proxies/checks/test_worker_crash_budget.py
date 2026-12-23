"""Reopening an interrupted worker cannot grant a second request allowance."""
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate, store_profile


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]
BODY = b'healthy'


class WorkerInterrupted(BaseException):
    """Stop only this invocation, bypassing normal worker exception handling."""


class WorkerCrashBudget(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.export = self.enterContext(patch.object(p, 'export', return_value={}))

    def client(self, proxy, config):
        def answer(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=BODY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def submit(self, max_requests):
        with p.Workbench(self.home) as wb:
            config = p.validate_targets([dict(url='https://service.invalid/health', contains='healthy')],
                                        SimpleNamespace(attempts=1, timeout=1, max_bytes=64))
            store_profile(wb.conn, 'fixture', config)
            for proxy in PROXIES:
                add_candidate(wb.conn, proxy)
            wb.conn.commit()
            scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1,
                               budgets=dict(workers=1, max_requests=max_requests, max_bytes=100, max_seconds=3))
            return wb.jobs().submit('check', scope, jobrunner.queue_items(wb, scope.collection_id)).id

    def measurements(self, wb, job_id):
        return [tuple(row) for row in wb.conn.execute(
            'SELECT r.proxy, r.payload, o.id, o.verdict FROM results r JOIN observations o '
            'ON o.id=r.observation_id AND o.endpoint_id=r.endpoint_id AND o.job_id=r.job_id '
            'WHERE r.job_id=? ORDER BY r.proxy', (job_id,))]

    def assert_cost(self, report, saved, completed, remaining):
        for state in (report['result'], saved):
            self.assertEqual((state['checked'], state['passed'], state['pending']),
                             (completed, completed, len(PROXIES) - completed))
            self.assertEqual((state['requests'], state['bytes']), (completed, completed * len(BODY)))
            self.assertEqual(state['budget_remaining']['requests'], remaining)
            self.assertEqual(state['budget_remaining']['bytes'], 100 - completed * len(BODY))

    def test_crash_after_scan_commit_does_not_restore_spent_request_on_resume(self):
        job_id = self.submit(max_requests=1)
        self.export.side_effect = WorkerInterrupted
        with self.assertRaises(WorkerInterrupted):
            jobrunner.JobRunner(self.home).run_pending()
        self.export.assert_called_once()
        self.export.side_effect = None
        self.assertEqual(len(self.calls), 1)
        first = self.calls[0]

        # No connection to the original runner survives. Advance only the
        # recovery check, without sleeping or changing the machine clock.
        with p.Workbench(self.home) as wb:
            store = wb.jobs()
            self.assertEqual(store.job(job_id).state, 'running')
            prior = self.measurements(wb, job_id)
            (proxy, payload, observation, verdict), = prior
            self.assertEqual(proxy, first)
            self.assertEqual(json.loads(payload)['successes'], 1)
            self.assertEqual(json.loads(verdict)['requests'], 1)
            self.assertEqual(store.item(job_id, db.endpoint_id(first)).observation_id, observation)
            heartbeat = store.checkpoint(job_id, 'heartbeat')['at']
            recovery = store.recover(heartbeat_timeout_s=60, now=heartbeat + 61)
            self.assertEqual((recovery.jobs, recovery.observations_kept), ((job_id,), 1))
            self.assertEqual(store.job(job_id).state, 'paused')
            store.resume(job_id)

        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(self.calls, [first], 'the only allowed request was already spent')
        self.assertEqual((report['job_id'], report['state'], report['result']['stop_reason']),
                         (job_id, 'partial', 'E_LIMIT_BUDGET'))
        with p.Workbench(self.home) as wb:
            store = wb.jobs()
            self.assertEqual(self.measurements(wb, job_id), prior)
            self.assertEqual(wb.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
            self.assertEqual(store.item(job_id, db.endpoint_id(first)).observation_id, observation)
            progress = store.progress(job_id)
            self.assertEqual((progress.finished, progress.unfinished), (1, 2))
            self.assert_cost(report, store.checkpoint(job_id, 'execution')['state'], completed=1, remaining=0)

    def test_normal_completion_charges_each_response_once(self):
        job_id = self.submit(max_requests=5)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'succeeded'))
        self.assertCountEqual(self.calls, PROXIES)
        with p.Workbench(self.home) as wb:
            self.assertEqual(len(self.measurements(wb, job_id)), len(PROXIES))
            saved = wb.jobs().checkpoint(job_id, 'execution')['state']
            self.assert_cost(report, saved, completed=3, remaining=2)

    def test_existing_segment_cost_is_included_once_in_the_recovery_save(self):
        job_id = self.submit(max_requests=2)
        with p.Workbench(self.home) as wb:
            # A request interrupted before its response still cost one
            # request but produced neither a result nor a completed item.
            wb.jobs().save_checkpoint(job_id, 'execution', dict(requests=1, bytes=2, seconds=.1))
        self.export.side_effect = WorkerInterrupted
        with self.assertRaises(WorkerInterrupted):
            jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(len(self.calls), 1)
        with p.Workbench(self.home) as wb:
            saved = wb.jobs().checkpoint(job_id, 'execution')['state']
            self.assertEqual((saved['requests'], saved['bytes'], saved['checked']), (2, 2 + len(BODY), 1))
            self.assertEqual(saved['budget_remaining']['requests'], 0)
            self.assertGreaterEqual(saved['seconds'], .1)
            self.assertNotIn('service.invalid', json.dumps(saved))

    def test_interruption_before_the_cost_save_rolls_back_the_whole_pending_batch(self):
        job_id = self.submit(max_requests=1)
        original = jobs.JobStore.save_checkpoint

        def stop_before_save(store, ident, name, state, **kwargs):
            if name == 'execution' and kwargs.get('emit') is False:
                raise WorkerInterrupted
            return original(store, ident, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', stop_before_save), self.assertRaises(WorkerInterrupted):
            jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(len(self.calls), 1)
        self.export.assert_not_called()
        with p.Workbench(self.home) as wb:
            store = wb.jobs()
            self.assertIsNone(store.checkpoint(job_id, 'execution'))
            self.assertEqual(self.measurements(wb, job_id), [])
            self.assertEqual(wb.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)
            self.assertEqual(store.progress(job_id).finished, 0)
            self.assertFalse(store.events(job_id, types=('item.verdict',)))
