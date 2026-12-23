"""Local job notifications preserve idle polling, schedules and the writer lock."""
from pathlib import Path
import json
import queue
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs, schedule_runtime
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.maintenance import exclusive_lock
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, CONFIG
from tests.support.workbench_support import add_candidate, store_profile


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.wb = self.enterContext(proxytool.Workbench(self.home))
        self.store = self.wb.jobs()
        store_profile(self.wb.conn, PROFILE, CONFIG)
        self.endpoint = add_candidate(self.wb.conn, 'http://192.0.2.1:8080')
        self.wb.conn.commit()
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1)
        self.worker = jobrunner.runner_for(self.home)
        self.worker.poll_seconds = 60
        self.client = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.polls = queue.Queue()
        self.calls = []
        original = self.worker.run_pending

        def observe(*args, **kwargs):
            reports = original(*args, **kwargs)
            self.polls.put([r['job_id'] for r in reports])
            return reports

        async def scan(conn, config, job_id, run_state, **options):
            self.calls.append(job_id)
            run_state.update(state='complete')

        self.enterContext(patch.object(self.worker, 'run_pending', observe))
        self.enterContext(patch.object(self.worker, 'scan', scan))
        self.tick = self.enterContext(patch.object(schedule_runtime.runtime_for(self.home), 'tick'))
        self.addCleanup(self.worker.stop)

    def start(self):
        self.worker.start()
        self.assertEqual(self.polls.get(timeout=4), [])

    def post(self, path, body=None):
        answer = self.client.handle(apiv1.Request(
            'POST', '/v1/' + path,
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': path, 'Authorization': 'Bearer ' + ADMIN.key_id},
            body=json.dumps(body or {}).encode()))
        self.assertIn(answer.status_code, (200, 202), answer.json())
        return answer.json()

    def test_idle_worker_observes_resume_and_retry_without_running_schedules_again(self):
        first = self.store.submit('recheck', self.scope, [jobs.QueueItem(self.endpoint)])
        self.store.pause(first.id)
        second = self.store.submit('recheck', self.scope, [jobs.QueueItem(self.endpoint)])
        self.store.cancel(second.id)
        self.start()
        for job, action in ((first, 'resume'), (second, 'retry')):
            result = self.post(f'jobs/{job.id}/{action}')
            actual = result['id']
            self.assertEqual(self.polls.get(timeout=4), [actual])
            self.assertEqual(self.polls.get(timeout=4), [])
            self.assertEqual(self.store.job(actual).state, 'succeeded')
        self.assertEqual(self.calls, [first.id, actual])
        self.assertNotEqual(second.id, actual)
        self.assertEqual(self.tick.call_count, 1)

    def test_desktop_resume_and_retry_reach_the_same_runner(self):
        app = gui.App(self.home)
        self.addCleanup(app.close)
        paused = self.store.submit('check', self.scope, [jobs.QueueItem(self.endpoint)])
        self.store.pause(paused.id)
        cancelled = self.store.submit('check', self.scope, [jobs.QueueItem(self.endpoint)])
        self.store.cancel(cancelled.id)
        self.start()
        for job, action in ((paused, 'resume'), (cancelled, 'retry')):
            answer = app.job_action(dict(id=job.id, action=action))
            self.assertEqual(self.polls.get(timeout=4), [answer['id']])
            self.assertEqual(self.polls.get(timeout=4), [])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.tick.call_count, 1)

    def test_collection_and_desktop_pool_submission_wake_the_registered_worker(self):
        async def collect(conn, urls, inputs, **options):
            return {'raw_rows': 1, 'unique': 1, 'sources': []}

        app = gui.App(self.home)
        self.addCleanup(app.close)
        pool = self.post('pools', dict(name='local', desired=1, profile_id=PROFILE,
                                       collection_id=db.PUBLIC_COLLECTION_ID))
        self.start()
        with patch.object(self.worker, 'collect', collect), \
                patch.object(proxytool, 'resolve_collect_sources', return_value=[]):
            result = self.post('checks/collect', dict(profile_id=PROFILE, collection_id=db.PUBLIC_COLLECTION_ID))
            self.assertEqual(self.polls.get(timeout=4), [result['job_id']])
            self.assertEqual(self.store.job(result['job_id']).state, 'succeeded')
            self.assertEqual(self.polls.get(timeout=4), [])
        result = app.pool_action(dict(action='recheck', id=pool['id']))
        self.assertEqual(self.polls.get(timeout=4), [result['job_id']])
        self.assertEqual(self.calls, [result['job_id']])
        self.assertEqual(self.tick.call_count, 1)

    def test_dispatch_reads_only_the_requested_newest_jobs(self):
        for _ in range(24):
            self.store.submit('recheck', self.scope, [jobs.QueueItem(self.endpoint)])
        expected = [job.id for job in self.store.jobs(state='queued', newest_first=True, limit=2)]
        original = jobs.JobStore._job_from_row
        with patch.object(self.worker, '_execute', side_effect=lambda wb, job: {'job_id': job.id}), \
                patch.object(jobs.JobStore, '_job_from_row', wraps=original) as decode:
            reports = self.worker.run_pending(limit=2)
        self.assertEqual([report['job_id'] for report in reports], expected)
        self.assertEqual(decode.call_count, 2)

    def test_an_occupied_writer_leaves_work_pending_and_idle_poll_remains_a_fallback(self):
        self.worker.poll_seconds = 0.25
        self.start()
        with exclusive_lock(self.home / 'workbench.lock'):
            job = self.post('checks/recheck', dict(profile_id=PROFILE, collection_id=db.PUBLIC_COLLECTION_ID))
            self.assertEqual(self.polls.get(timeout=4), [])
            self.assertEqual(self.store.job(job['job_id']).state, 'queued')
            self.assertEqual(self.calls, [])
        self.assertEqual(self.polls.get(timeout=4), [job['job_id']])
        self.assertEqual(self.calls, [job['job_id']])

    def test_signal_between_empty_read_and_wait_is_not_lost(self):
        idle = threading.Event()
        release = threading.Event()
        original = self.worker.run_pending

        def gate():
            result = original()
            if not idle.is_set():
                idle.set()
                release.wait(5)
            return result

        with patch.object(self.worker, 'run_pending', gate):
            self.worker.start()
            try:
                self.assertTrue(idle.wait(4))
                self.assertEqual(self.polls.get(timeout=4), [])
                job = self.post('checks/check', dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=PROFILE))
            finally:
                release.set()
            self.assertEqual(self.polls.get(timeout=4), [job['job_id']])
        self.assertEqual(self.calls, [job['job_id']])
        self.assertEqual(self.tick.call_count, 1)
