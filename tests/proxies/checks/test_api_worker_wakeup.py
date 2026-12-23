"""Loopback submissions should reach the durable worker before its next poll."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


class APIWorkerWakeupTests(unittest.TestCase):
    endpoint = 'http://192.0.2.15:8080'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        store_profile(wb.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
        add_candidate(wb.conn, self.endpoint)
        wb.conn.commit()
        self.store = wb.jobs()
        self.worker = jobrunner.runner_for(self.home)
        self.worker.poll_seconds = 60
        self.started = threading.Event()
        self.release = threading.Event()
        self.scans = []

        async def scan(conn, config, *, job_id, run_state, **kwargs):
            self.scans.append(job_id)
            if len(self.scans) == 1:
                self.started.set()
                if not self.release.wait(15):
                    raise TimeoutError('first scan was not released')
            run_state.update(state='complete')

        self.enterContext(patch.object(proxytool, 'scan', new=scan))

    @contextmanager
    def serving(self, *, execute_jobs):
        with patch.object(api, 'key_manager', return_value=None):
            server = api.make_api_server(self.home, host='127.0.0.1', port=0, execute_jobs=execute_jobs)
        with server:
            server.control_api.keys = FakeKeys([ADMIN])
            self.port = server.server_port
            thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            thread.start()
            try:
                yield
            finally:
                self.release.set()
                server.shutdown()
                thread.join(5)
                self.assertFalse(thread.is_alive(), 'server did not stop its worker')

    def submit(self, op, key):
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID)
        if op == 'quick-test':
            body['endpoint'] = self.endpoint
        headers = {'Authorization': 'Bearer ' + ADMIN.key_id, 'Content-Type': 'application/json',
                   'Idempotency-Key': key}
        with closing(HTTPConnection('127.0.0.1', self.port, timeout=5)) as client:
            client.request('POST', '/v1/checks/' + op, json.dumps(body), headers)
            response = client.getresponse()
            data = json.loads(response.read())
            self.assertEqual(response.status, 202, data)
            return data['job_id']

    def test_idle_worker_wakes_and_drains_submissions_received_during_a_scan(self):
        idle = threading.Event()
        drained = threading.Event()
        completed = []
        run_pending = self.worker.run_pending

        def observe(*args, **kwargs):
            reports = run_pending(*args, **kwargs)
            if not reports:
                idle.set()
            completed.extend(report['job_id'] for report in reports)
            if len(completed) >= 3:
                drained.set()
            return reports

        with patch.object(self.worker, 'run_pending', new=observe), self.serving(execute_jobs=True):
            self.assertTrue(idle.wait(5), 'worker never checked the empty queue')
            worker_thread = self.worker._thread
            first = self.submit('quick-test', 'first')
            self.assertTrue(self.started.wait(5), 'POST left the idle worker waiting for its next poll')
            second = self.submit('recheck', 'second')
            third = self.submit('recheck', 'third')
            self.assertEqual(self.submit('quick-test', 'first'), first)
            self.assertEqual(self.submit('recheck', 'second'), second)
            self.assertEqual(self.scans, [first])
            self.release.set()
            self.assertTrue(drained.wait(5), f'worker stopped after {completed}')

        self.assertFalse(worker_thread.is_alive(), 'last owner left the worker waiting for its next poll')
        expected = [first, second, third]
        self.assertCountEqual(self.scans, expected)
        self.assertCountEqual(completed, expected)
        self.assertCountEqual([(job.id, job.state) for job in self.store.jobs()],
                              [(job_id, 'succeeded') for job_id in expected])

    def test_server_without_worker_only_queues_submissions(self):
        with self.serving(execute_jobs=False):
            queued = self.submit('quick-test', 'queued')
            self.assertIsNone(self.worker._thread)
        self.assertEqual(self.scans, [])
        self.assertEqual(self.store.job(queued).state, 'queued')
