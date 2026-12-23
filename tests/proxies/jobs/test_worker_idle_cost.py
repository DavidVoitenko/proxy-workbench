"""A live worker's committed results and actual request costs must agree."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate, store_profile


BODY = b'healthy'
PROXIES = [f'http://item{i}.invalid:8080' for i in range(3)]


class WorkerIdleCostTests(unittest.TestCase):
    def assert_cost(self, state, *, checked, sent):
        self.assertEqual((state['checked'], state['pending'], state['passed']),
                         (checked, len(PROXIES) - checked, checked))
        received = checked * len(BODY)
        self.assertEqual((state['requests'], state['bytes']), (sent, received))
        remaining = state['budget_remaining']
        self.assertEqual((remaining['requests'], remaining['bytes']), (5 - sent, 100 - received))

    def test_idle_commit_counts_outstanding_request_once_before_worker_finishes(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with p.Workbench(home) as wb:
            config = p.validate_targets([dict(url='https://service.invalid/health', contains='healthy')],
                                        SimpleNamespace(attempts=1, timeout=6, max_bytes=1024))
            store_profile(wb.conn, 'fixture', config)
            for proxy in PROXIES:
                add_candidate(wb.conn, proxy)
            wb.conn.commit()
            scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1,
                               budgets=dict(workers=1, max_requests=5, max_bytes=100))
            job = wb.jobs().submit('check', scope, jobrunner.queue_items(wb, scope.collection_id))

        calls = []
        waiting, release = threading.Event(), threading.Event()

        def client(proxy, config):
            async def answer(request):
                calls.append(proxy)
                if len(calls) == 2:
                    waiting.set()
                    # The worker loop must stay free to commit the first result.
                    while not release.is_set():
                        await asyncio.sleep(.01)
                return httpx.Response(200, content=BODY)

            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        reader = self.enterContext(closing(db.connect(home, read_only=True)))
        worker = jobrunner.JobRunner(home)
        with patch.object(p, 'proxy_client', client), patch.object(p, 'export', return_value={}), \
                ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(worker.run_pending)
            try:
                self.assertTrue(waiting.wait(3), 'second request never reached the transport')
                deadline = time.monotonic() + 2
                while True:
                    # Look for the result, not for the checkpoint. The first
                    # visible result must already carry its cost in this snapshot.
                    row = reader.execute("""
                        SELECT i.state, i.observation_id, r.observation_id, c.state_json
                        FROM results r JOIN job_item i ON i.job_id=r.job_id AND i.endpoint_id=r.endpoint_id
                        LEFT JOIN checkpoint c ON c.job_id=r.job_id AND c.name='execution'
                        WHERE r.job_id=? AND r.proxy=?
                    """, (job.id, calls[0])).fetchone()
                    if row is not None:
                        break
                    self.assertLess(time.monotonic(), deadline, 'first result did not become visible')
                    time.sleep(.01)
                self.assertFalse(future.done())
                self.assertEqual(len(calls), 2)
                self.assertEqual(row[0], 'done')
                self.assertIsNotNone(row[1])
                self.assertEqual(row[1], row[2])
                self.assertIsNotNone(row[3], 'result became visible without its execution checkpoint')
                self.assert_cost(json.loads(row[3]), checked=1, sent=2)
            finally:
                release.set()
                report, = future.result(timeout=6)

        self.assertEqual(report['state'], 'succeeded', report)
        self.assertCountEqual(calls, PROXIES)
        self.assert_cost(report['result'], checked=3, sent=3)
        self.assert_cost(jobs.JobStore(reader).checkpoint(job.id, 'execution')['state'], checked=3, sent=3)
