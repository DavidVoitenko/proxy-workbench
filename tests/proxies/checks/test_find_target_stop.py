"""Reaching a scan goal stops new requests without inventing proxy verdicts."""
import asyncio
from contextlib import closing
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import pipeline, engine as p
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, tracked_job
from tests.proxies.checks.test_workbench import config
from tests.support.workbench_support import add_candidate


PROXIES = ('http://192.0.2.1:8080', 'http://192.0.2.2:8080')


class FindTargetStopTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.calls = []
        self.reached = asyncio.Event()
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        stop = pipeline.Pipeline._stop

        def observe(engine, *args, **kwargs):
            stop(engine, *args, **kwargs)
            if engine.progress().satisfied:
                self.reached.set()

        self.enterContext(patch.object(pipeline.Pipeline, '_stop', observe))

    def client(self, proxy, cfg):
        async def answer(request):
            self.calls.append((proxy, self.reached.is_set()))
            if self.delay:
                await self.delay(proxy)
            return httpx.Response(200, content=b'healthy')

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    async def scan(self, *, attempts, want=1, rate=0, delay=None, **options):
        self.delay = delay
        self.calls.clear()
        job = tracked_job(self.conn, PROXIES)
        state = {}
        cfg = dict(config(), attempts=attempts, timeout=3)
        await p.scan(self.conn, cfg, profile_id=PROFILE, workers=2, rate=rate, want=want, progress=False,
                     recheck=True, run_state=state, **job, **options)
        self.assertEqual((state['requests'], state['bytes']), (len(self.calls), len(self.calls) * len(b'healthy')))
        if want:
            self.assertTrue(self.reached.is_set(), state)
            self.assertFalse(any(late for _, late in self.calls), self.calls)
            self.assertEqual((state['state'], state['stop_reason']), ('partial', 'want_reached'))
            self.assertEqual((state['found'], state['passed'], state['checked'], state['pending']), (1, 1, 1, 1))
        return job['job_store'], job['job_id']

    async def check_waiter(self, **limits):
        both_started = asyncio.Event()

        async def screen(proxy, cfg):
            if self.calls:
                both_started.set()
            return {'status': 'clean'}

        async def delay(proxy):
            await both_started.wait()

        store, job_id = await self.scan(attempts=1, screen=screen, delay=delay, **limits)
        self.assertTrue(both_started.is_set())
        self.assertEqual(len(self.calls), 1)
        self.assertCountEqual([item.state for item in store.items(job_id)], ['done', 'pending'])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM results').fetchone()[0], 1)

    async def test_waiter_at_rate_limiter_does_not_send_after_goal(self):
        await self.check_waiter(rate=2)

    async def test_waiter_for_reserved_bytes_does_not_send_after_goal(self):
        await self.check_waiter(max_bytes=config()['max_bytes'])

    async def test_incomplete_recheck_keeps_previous_result_and_history(self):
        store, previous_job = await self.scan(attempts=3, want=0)
        self.assertEqual(store.finish(previous_job).state, 'succeeded')
        previous = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        history = dict(self.conn.execute('SELECT id,verdict FROM observations'))
        self.assertEqual((len(previous), len(history)), (2, 2))
        second_started = asyncio.Event()

        async def delay(proxy):
            # One request is in flight when the other worker finishes all three attempts.
            if proxy == self.calls[0][0]:
                await second_started.wait()
            else:
                second_started.set()
                await self.reached.wait()

        store, job_id = await self.scan(attempts=3, delay=delay)
        done, pending = self.calls[0][0], self.calls[1][0]
        self.assertNotEqual(done, pending)
        self.assertEqual([proxy for proxy, _ in self.calls], [done, pending, done, done])
        self.assertEqual(store.item(job_id, db.endpoint_id(done)).state, 'done')
        item = store.item(job_id, db.endpoint_id(pending))
        self.assertEqual((item.state, item.observation_id), ('pending', None))
        current = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        self.assertEqual(current[pending], previous[pending])
        self.assertEqual(json.loads(current[done])['history']['checks'], 2)
        observations = dict(self.conn.execute('SELECT id,verdict FROM observations'))
        self.assertEqual(len(observations), len(history) + 1)
        self.assertEqual({key: observations[key] for key in history}, history)
