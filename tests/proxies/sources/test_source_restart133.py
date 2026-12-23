"""Subscription recovery on the actual Workbench connection and schema."""
from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import desk as sd
from tests.support.offline_guard import offline_network
from tests.proxies.sources.test_sourcedesk_store import A, B, C, T0, feed_document


class SourceRestartTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = sd.user_source(binding_id='test', url='https://sub.invalid/fixture', source_format='clash')
        self.collection = db.PUBLIC_COLLECTION_ID
        self.open()
        self.desk.bind(self.source, collection_id=self.collection, mode='replace')
        self.load(A, B, at=T0)

    def open(self):
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.desk = self.workbench.sources()

    def state(self):
        return self.desk.get(self.source.id, self.collection)

    def load(self, *addresses, at):
        return self.desk.apply_import(sd.import_subscription(feed_document(*addresses), 'clash'),
                                      source_id=self.source.id, collection_id=self.collection, now=at, mode='replace')

    def limit(self, at, seconds):
        quota = sd.quota_from_response({'Retry-After': f'5, {seconds}'}, now=at)
        return sd.plan_refresh(self.state(), sd.FeedResult('rate_limited', at, status=429, quota=quota))

    def refuse_write(self):
        self.workbench.conn.execute("""CREATE TEMP TRIGGER fail_feed_write BEFORE UPDATE ON source_feed
            BEGIN SELECT RAISE(ABORT, 'fixture failed late'); END""")

    def test_replaying_failed_save_after_restart_cannot_reduce_newer_wait(self):
        stale = self.limit(T0 + 1, 180)
        self.refuse_write()
        with self.assertRaises(sd.SourceDeskError):
            self.desk.apply_plan(stale)
        self.workbench.close()
        self.open()
        latest = self.desk.apply_plan(self.limit(T0 + 2, 7200))
        retried = self.desk.apply_plan(stale, now=T0 + 3)
        self.workbench.close()
        self.open()
        for state in (retried, self.state()):
            self.assertEqual(state.retry_after, latest.retry_after)
            self.assertEqual(state.next_attempt_at, latest.next_attempt_at)

    def test_late_write_failure_rolls_back_replacement_and_keeps_pause(self):
        before = self.desk.apply_plan(self.limit(T0 + 1, 7200))
        self.refuse_write()
        with self.assertRaises(sd.SourceDeskError):
            self.load(B, C, at=T0 + 2)
        self.workbench.close()
        self.open()
        self.assertEqual(self.state(), before)
        self.assertEqual(self.desk.membership(self.source.id, self.collection), before.active)

    def test_import_and_304_preserve_server_wait_until_its_boundary(self):
        before = self.desk.apply_plan(self.limit(T0 + 1, 7200))
        until = before.retry_after
        for outcome in ('not_modified', 'partial', 'empty', 'ok'):
            with self.subTest(outcome=outcome):
                entries = before.active if outcome in ('ok', 'partial') else ()
                plan = sd.plan_refresh(before, sd.FeedResult(outcome, T0 + 2, entries=entries))
                self.assertEqual((plan.next_attempt_at, plan.next_state.retry_after), (until, until))
        self.load(B, C, at=T0 + 2)
        self.workbench.close()
        self.open()
        self.assertEqual(self.state().retry_after, until)
        self.assertEqual(self.state().active, tuple(sorted((B, C))))
        self.load(C, at=until)
        self.assertIsNone(self.state().retry_after)
        self.assertIsNone(self.state().next_attempt_at)

    def test_caller_can_roll_back_a_nested_refresh(self):
        self.workbench.conn.execute('BEGIN')
        self.load(B, C, at=T0 + 1)
        self.workbench.conn.rollback()
        self.assertEqual(self.state().active, (A, B))
        self.assertEqual(self.desk.membership(self.source.id, self.collection), (A, B))


class CollectRestartTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_refusal_survives_failed_state_insert(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        url = 'https://feed.invalid/list'
        now = T0
        requests = []

        @asynccontextmanager
        async def stream(client, address, *args, **kwargs):
            requests.append(now)
            headers = {'Retry-After': '60, 7200'} if len(requests) == 1 else {}
            yield httpx.Response(429, headers=headers, request=httpx.Request('GET', address))

        async def run(wb):
            return await proxytool.collect(wb.conn, [url], [], now=lambda: now, quiet=True)

        async def fail_sync(wb):
            wb.conn.execute("""CREATE TEMP TRIGGER fail_sync BEFORE INSERT ON source_state
                BEGIN SELECT RAISE(ABORT, 'fixture state write failed'); END""")
            with self.assertRaises(ExceptionGroup) as caught:
                await run(wb)
            self.assertIsInstance(caught.exception.exceptions[0], sqlite3.IntegrityError)

        with patch.object(proxytool, '_source_stream', stream):
            with proxytool.Workbench(home) as wb:
                await fail_sync(wb)
            with proxytool.Workbench(home) as wb:
                self.assertEqual(wb.conn.execute('SELECT retry_after FROM source_observation').fetchone()[0], T0 + 7200)
                now += 7199
                paused = (await run(wb))['sources'][0]
                self.assertEqual(requests, [T0])
                self.assertEqual((paused['attempts'], paused['next_attempt_at']), (0, T0 + 7200))
                now += 1
                await fail_sync(wb)
            with proxytool.Workbench(home) as wb:
                # The second refusal had no header. Its ordinary local
                # backoff is five minutes, even across a second restart.
                now += 299
                self.assertEqual((await run(wb))['sources'][0]['attempts'], 0)
                self.assertEqual(requests, [T0, T0 + 7200])
                now += 1
                await run(wb)
                self.assertEqual(requests, [T0, T0 + 7200, T0 + 7500])
                self.assertEqual(wb.conn.execute('SELECT consecutive_failures FROM source_state').fetchone()[0], 3)
