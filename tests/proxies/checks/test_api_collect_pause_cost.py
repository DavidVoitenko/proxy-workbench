"""One completed source and one in flight retain their costs across API controls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, closing
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


FIRST = 'https://first.invalid/private-fixture'
SLOW = 'https://second.invalid/private-fixture'
EXISTING = 'http://192.0.2.1:8080'
ADDED = 'http://192.0.2.2:8080'
BODY = (ADDED + '\n').encode()
COST = dict(requests=2, bytes=len(BODY), added=1, collection_size=2)
BUDGET = dict(max_requests=5, max_bytes=1024, max_items=4)


class CollectPauseCost(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Selected')
        add_candidate(self.conn, EXISTING, collection_id=self.group)
        add_candidate(self.conn, 'http://192.0.2.3:8080')  # unrelated public member
        store_profile(self.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
        self.conn.commit()
        other = apiv1.Principal('other', collections=(db.PUBLIC_COLLECTION_ID,), permissions=ADMIN.permissions)
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN, other]))
        self.addCleanup(self.api.service._progress_version.close)
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[FIRST, SLOW]))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.calls = []
        self.waiting = threading.Event()
        self.release = threading.Event()
        self.interrupted = threading.Event()

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.calls.append(url)
        if url == SLOW:
            self.waiting.set()
            try:
                while not self.release.is_set():
                    await asyncio.sleep(.02)
            except asyncio.CancelledError:
                self.interrupted.set()
                raise
            body = b''
        else:
            # The first commit must already account for the unfinished request.
            if not await asyncio.to_thread(self.waiting.wait, 5):
                raise TimeoutError('second source did not start')
            body = BODY
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def post(self, path, key, **body):
        return self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))

    def details(self, path, *, live):
        query = 'progress=true' if live else ''
        self.assertEqual(get(self.api, path, key='other', query=query).status_code, 404)
        reply = get(self.api, path, key=ADMIN.key_id, query=query)
        self.assertEqual(reply.status_code, 200, reply.json())
        data = reply.json()
        for marker in ('.invalid', 'private-fixture', '192.0.2.'):
            self.assertNotIn(marker, json.dumps(data))
        return data

    def live_snapshot(self, path):
        deadline = time.monotonic() + 6
        while True:
            data = self.details(path, live=True)
            self.assertEqual(data['state'], 'running')
            members = [r[0] for r in p.collection_candidates(self.conn, self.group)]
            ready = ADDED in members and data.get('added') == 1 and data.get('requests') == 2
            if ready or time.monotonic() >= deadline:
                self.assertCountEqual(members, [EXISTING, ADDED])
                return data
            time.sleep(.1)

    def assert_cost(self, data):
        self.assertEqual({name: data.get(name) for name in COST}, COST)
        for name in COST:
            self.assertIs(type(data[name]), int)
        remaining = data['budget_remaining']
        for field, spent in (('requests', 2), ('bytes', len(BODY)), ('items', 1)):
            self.assertEqual(remaining[field], BUDGET['max_' + field] - spent)

    def exercise(self, action, expected_state):
        start = time.time()
        reply = self.post('/v1/checks/collect', 'collect', collection_id=self.group,
                          profile_id='fixture', budget=BUDGET, max_seconds=30)
        self.assertEqual(reply.status_code, 202, reply.json())
        path = '/v1/jobs/' + reply.json()['job_id']
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(jobrunner.JobRunner(self.home).run_pending)
            try:
                self.assertTrue(self.waiting.wait(5))
                running = self.live_snapshot(path)
                self.assertCountEqual(self.calls, [FIRST, SLOW])
                self.assertFalse(future.done())
                response = self.post(path + '/' + action, action)
                self.assertEqual(response.status_code, 200, response.json())
                self.assertTrue(self.interrupted.wait(5))
            finally:
                self.release.set()
            report, = future.result(timeout=5)
        self.assertEqual(report['state'], expected_state)
        final = self.details(path, live=False)
        self.assertEqual(final['state'], expected_state)
        self.assertNotIn('progress', final)
        self.assertCountEqual([r[0] for r in p.collection_candidates(self.conn, self.group)], [EXISTING, ADDED])
        with self.subTest(phase='running'):
            self.assert_cost(running)
            self.assertEqual((running['active_requests'], running['sources_done'], running['sources_total']),
                             (1, 1, 2))
            self.assertNotIn('unique', running)
            self.assertTrue(start - 1 <= running['sampled_at'] <= time.time() + 1)
        with self.subTest(phase=expected_state):
            self.assert_cost(final)
            self.assertNotIn('active_requests', final)

    def test_pause_keeps_cost_of_both_sources_and_one_committed_member(self):
        self.exercise('pause', 'paused')

    def test_cancel_keeps_cost_of_both_sources_and_one_committed_member(self):
        self.exercise('cancel', 'cancelled')

    def test_deadline_keeps_only_the_finished_source_and_its_budget(self):
        response = self.post('/v1/checks/collect', 'deadline', collection_id=self.group, profile_id='fixture',
                             budget=BUDGET, want=5, max_seconds=1)
        path = '/v1/jobs/' + response.json()['job_id']
        try:
            report, = jobrunner.JobRunner(self.home).run_pending()
        finally:
            self.release.set()
        self.assertTrue(self.interrupted.is_set())
        self.assertEqual(report['state'], 'partial')
        detail = self.details(path, live=False)
        self.assert_cost(detail)
        self.assertEqual((detail['stop_reason'], detail['budget_remaining']['seconds']), ('DEADLINE_EXCEEDED', 0))
        self.assertEqual((detail['requested'], detail['goal_met'], detail['sources_done']), (5, False, 1))
        self.assertEqual(len(self.calls), 2)

    def test_deadline_early_tick_consumes_allowed_seconds(self):
        real_timeout = asyncio.timeout
        timer = None
        loop = None

        def early_timeout(delay):
            nonlocal timer, loop
            current = real_timeout(delay)
            if delay == 30:
                timer = current
                loop = asyncio.get_running_loop()
            return current

        with patch.object(p, 'resolve_collect_sources', return_value=[SLOW]):
            response = self.post('/v1/checks/collect', 'deadline-early', collection_id=self.group,
                                 profile_id='fixture', budget=BUDGET, max_seconds=30)
            self.assertEqual(response.status_code, 202, response.json())
            path = '/v1/jobs/' + response.json()['job_id']
            worker = jobrunner.JobRunner(self.home)
            with ThreadPoolExecutor(max_workers=1) as pool:
                with patch.object(jobrunner.asyncio, 'timeout', side_effect=early_timeout):
                    future = pool.submit(worker.run_pending)
                    try:
                        self.assertTrue(self.waiting.wait(5))
                        deadline = time.monotonic() + 5
                        while True:
                            live = self.details(path, live=True)
                            if live.get('active_requests') == 1:
                                break
                            self.assertLess(time.monotonic(), deadline)
                            time.sleep(.025)
                        self.assertIsNotNone(timer)
                        loop.call_soon_threadsafe(lambda: timer.reschedule(loop.time()))
                        self.assertTrue(self.interrupted.wait(5))
                    finally:
                        self.release.set()
                    report, = future.result(timeout=5)
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['result']['seconds'], 30)
        detail = self.details(path, live=False)
        self.assertEqual((detail['stop_reason'], detail['budget_remaining']['seconds']), ('DEADLINE_EXCEEDED', 0))
        self.assertEqual((detail['requests'], detail['bytes'], detail['added']), (1, 0, 0))
        self.assertEqual(detail['budget_remaining']['requests'], BUDGET['max_requests'] - 1)
        self.assertEqual(detail['budget_remaining']['bytes'], BUDGET['max_bytes'])
        self.assertEqual(detail['budget_remaining']['items'], BUDGET['max_items'])
        self.assertEqual(self.calls, [SLOW])

    def test_waiting_for_the_first_body_already_charges_a_request(self):
        with patch.object(p, 'resolve_collect_sources', return_value=[SLOW]):
            response = self.post('/v1/checks/collect', 'waiting', collection_id=self.group, profile_id='fixture',
                                 budget={'max_requests': 1}, max_seconds=20)
            path = '/v1/jobs/' + response.json()['job_id']
            worker = jobrunner.JobRunner(self.home)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(worker.run_pending)
                try:
                    self.assertTrue(self.waiting.wait(3))
                    deadline = time.monotonic() + 3
                    while True:
                        live = self.details(path, live=True)
                        if live.get('active_requests') == 1:
                            break
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.025)
                    self.assertEqual((live['requests'], live['bytes'], live['added'], live['sources_done']), (1, 0, 0, 0))
                    self.assertNotIn('requests', self.details(path, live=False))
                    self.assertEqual(self.post(path + '/pause', 'pause').status_code, 200)
                    self.assertTrue(self.interrupted.wait(3))
                finally:
                    self.release.set()
                paused, = future.result(timeout=5)
            self.assertEqual(paused['state'], 'paused')
            self.assertEqual(self.post(path + '/resume', 'resume').status_code, 200)
            resumed, = worker.run_pending()
            self.assertEqual(resumed['state'], 'partial')
            final = self.details(path, live=False)
            self.assertEqual((final['stop_reason'], final['requests'], final['budget_remaining']['requests']),
                             ('E_LIMIT_BUDGET', 1, 0))
            self.assertEqual(self.calls, [SLOW])
