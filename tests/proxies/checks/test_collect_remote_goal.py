"""Remote list refills stop on a new collection member, even with other streams open."""
import asyncio
from contextlib import asynccontextmanager, closing
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


KNOWN = 'http://192.0.2.1:8080'
NEW = 'http://192.0.2.2:8080'
BODY = (NEW + '\n').encode()
PREFIX = b'192.0.2.99:9090\n'


class CollectRemoteGoal(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Selected')
        self.plans = [p.SourcePlan(f'list-{i}', f'https://list{i}.invalid/input') for i in range(10)]

    def members(self):
        return [r[0] for r in p.collection_candidates(self.conn, self.group)]

    def assert_reached(self, report, *, members, requests, received):
        self.assertEqual(self.members(), members)
        self.assertEqual((report['collection_size'], report['added']), (len(members), 1))
        self.assertEqual((report['goal_met'], report['stop_reason']), (True, 'want_reached'))
        budget = report['budget']
        self.assertEqual((budget['requests'], budget['bytes'], budget['items']), (requests, received, 1))
        self.assertFalse(report['budget_exhausted'])
        self.assertEqual(budget['exhausted'], [])
        self.assertFalse([row.get('error') for row in report['sources'] if row.get('error')])
        self.assertEqual(self.conn.execute(
            "SELECT source_id FROM source_observation WHERE outcome='failed' OR error IS NOT NULL").fetchall(), [])
        self.assertEqual(self.conn.execute(
            'SELECT source_id FROM source_state WHERE consecutive_failures>0 OR last_error IS NOT NULL '
            'OR backoff_until>0 OR quarantine_until>0 OR retry_after>0').fetchall(), [])

    async def test_one_new_member_cancels_started_streams_and_leaves_waiting_sources_unopened(self):
        fast = self.plans[0].url
        occupied = asyncio.Event()
        sent = asyncio.Event()
        started, closed = [], []
        waiting, cancelled = set(), set()

        async def stalled(url):
            # One complete line has reached the parser, but this response
            # never ends. Its bytes count and its staged member must not.
            yield PREFIX
            waiting.add(url)
            if len(waiting) == 7:
                occupied.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cancelled.add(url)
                raise

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            started.append(url)
            try:
                if url == fast:
                    await occupied.wait()
                response = httpx.Response(200, request=httpx.Request('GET', url),
                                          content=BODY if url == fast else stalled(url))
                try:
                    yield response
                finally:
                    await response.aclose()
            finally:
                closed.append(url)
                if url == fast:
                    sent.set()

        with patch.object(p, '_source_stream', feed):
            task = asyncio.create_task(p.collect_to_size(
                self.conn, self.group, lambda: self.plans, [], want=1, quiet=True, timeout=30))
            try:
                await asyncio.wait_for(sent.wait(), 3)
                # No test signal releases a stalled stream. Only reaching
                # the goal can finish the run before the per-source timeout.
                done, _ = await asyncio.wait({task}, timeout=2)
                self.assertIn(task, done, f'collector still waiting with members={self.members()}')
                report = task.result()
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        self.assertCountEqual(started, [plan.url for plan in self.plans[:8]])
        self.assertCountEqual(closed, started)
        self.assertEqual(cancelled, set(started) - {fast})
        self.assert_reached(report, members=[NEW], requests=8, received=len(BODY) + 7 * len(PREFIX))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM source_generation_entry').fetchone()[0], 1)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM candidates').fetchone()[0], 1)

    async def test_known_member_and_denied_row_cannot_satisfy_the_goal(self):
        add_candidate(self.conn, KNOWN, collection_id=self.group)
        add_candidate(self.conn, NEW)  # Existing globally, new for this collection.
        self.conn.commit()
        first_done = asyncio.Event()
        first = (KNOWN + '\n192.0.2.33:8080\n').encode()
        plans = self.plans[:2]
        starts = []

        def progress(snapshot):
            if any(row.get('source_id') == plans[0].source_id for row in snapshot['sources']):
                first_done.set()

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            starts.append(url)
            if url == plans[0].url:
                content = first
            else:
                await first_done.wait()
                self.assertEqual(self.members(), [KNOWN])
                content = BODY
            yield httpx.Response(200, content=content, request=httpx.Request('GET', url))

        with patch.object(p, '_source_stream', feed):
            report = await asyncio.wait_for(p.collect_to_size(
                self.conn, self.group, lambda: plans, [], want=2, quiet=True,
                on_progress=progress, denylist=p.Denylist.from_text('192.0.2.32/28')), 3)
        self.assertCountEqual(starts, [plan.url for plan in plans])
        self.assertEqual((report['collection_before'], report['blocked']), (1, 1))
        self.assert_reached(report, members=[KNOWN, NEW], requests=2, received=len(first) + len(BODY))
