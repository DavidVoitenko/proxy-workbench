"""Watch private unions over loopback using only the synthetic offline fixture."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs.watch import MatchUnion, WatchError, watch_match_union
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.web.api import test_watcher237 as watcher
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class WatchUnion(unittest.TestCase):
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    prepare = quota.QuotaWait.prepare
    record = watcher.CompactWait.record

    def setUp(self):
        prior.Snapshot.setUp(self)
        out = self.enterContext(redirect_stdout(StringIO()))
        err = self.enterContext(redirect_stderr(StringIO()))
        self.addCleanup(lambda: self.assertEqual((out.getvalue(), err.getvalue()), ('', '')))

    def stream(self, **options):
        return watch_match_union(self.ids, **{'until_unique': 2, 'api_port': self.port, **options})

    def test_304_then_count_change_then_early_success_on_same_ordered_group(self):
        send = httpx.AsyncClient.send

        async def advance(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if response.status_code == 304:
                self.complete(FIRST)
            return response

        async def collect():
            updates = []
            async for result in self.stream(wait_s=.02, max_requests=4):
                self.assertIsInstance(result, MatchUnion)
                updates.append((result.found, result.final, result.ready))
                if result.final:
                    self.assertFalse(result.all_terminal)
                    self.assertEqual([item.proxy for item in result.items], [FIRST, SECOND])
                else:
                    self.assertEqual(result.items, ())
                    if result.found:
                        self.complete(SECOND)
            return updates

        with patch.object(httpx.AsyncClient, 'send', advance), self.record() as calls:
            self.assertEqual(asyncio.run(collect()), [(0, False, False), (1, False, False), (2, True, True)])
        self.assertEqual([response.status_code for _, response in calls], [200, 304, 200, 200])
        for index, (request, _) in enumerate(calls):
            query = dict(ids=','.join(self.ids), matches='true', until_unique='2', match_limit='2')
            if index:
                query['wait_s'] = '0.02'
                self.assertEqual(request.headers['if-none-match'], calls[index-1][1].headers['etag'])
            else:
                self.assertNotIn('if-none-match', request.headers)
            self.assertEqual(dict(request.url.params), query)

    def test_untagged_progress_only_200_clears_validator_and_same_count_final_is_delivered(self):
        send = httpx.AsyncClient.send

        async def advance(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if 'if-none-match' in request.headers:
                self.assertEqual(response.status_code, 200)
                del response.headers['etag']
                self.store.start(self.ids[1])
                self.store.finish(self.ids[1])
            return response

        async def collect():
            stream = self.stream(max_requests=3, wait_s=.02)
            first = await anext(stream)
            self.assertFalse(first.final)
            self.store.finish(self.job)
            final, = [update async for update in stream]
            self.assertEqual((final.found, final.missing, final.items), (first.found, 2, ()))
            self.assertTrue(final.final and final.all_terminal)
            self.assertFalse(final.ready)

        with patch.object(httpx.AsyncClient, 'send', advance), self.record() as calls:
            asyncio.run(collect())
        self.assertEqual(len(calls), 3)
        last = calls[-1][0]
        self.assertNotIn('if-none-match', last.headers)
        self.assertNotIn('wait_s', last.url.params)

    def test_duplicates_and_quota_conflict_with_zero_missing(self):
        self.prepare((FIRST,), (FIRST,), (SECOND, quota.THIRD))
        timings(self.conn, [(3, FIRST), (2, SECOND), (1, quota.THIRD)])

        async def collect():
            options = dict(until_unique=3, sort='latency', max_latency_ms=5, min_valid_seconds=90, max_requests=1)
            full, = [update async for update in self.stream(**options)]
            self.assertTrue(full.final and full.ready and full.all_terminal)
            self.assertEqual([item.proxy for item in full.items], [quota.THIRD, SECOND, FIRST])
            short, = [update async for update in self.stream(min_per_job=1, **options)]
            self.assertTrue(short.final)
            self.assertEqual((short.ready, short.found, short.missing, short.items), (False, 3, 0, ()))

        with self.record() as calls:
            asyncio.run(collect())
        self.assertEqual(len(calls), 2)
        self.assertTrue(all('until_unique' in request.url.params for request, _ in calls))

    def test_lost_membership_and_new_address_never_combine_across_snapshots(self):
        self.complete(FIRST)

        async def collect():
            stream = self.stream(max_requests=3, wait_s=.02)
            first = await anext(stream)
            self.conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                              (self.group, db.endpoint_id(FIRST)))
            self.conn.commit()
            empty = await anext(stream)
            self.store.finish(self.job)
            self.done(1)
            last, = [update async for update in stream]
            self.assertEqual([update.found for update in (first, empty, last)], [1, 0, 1])
            self.assertTrue(last.final)
            self.assertEqual((last.ready, last.items), (False, ()))

        asyncio.run(collect())

    def test_cancelling_an_active_conditional_read_closes_the_connection(self):
        wait = self.server.wait_cancelled

        async def collect():
            loop = asyncio.get_running_loop()
            polling, disconnected = asyncio.Event(), asyncio.Event()

            def observe(connection, seconds):
                loop.call_soon_threadsafe(polling.set)
                closed = wait(connection, seconds)
                if closed:
                    loop.call_soon_threadsafe(disconnected.set)
                return closed

            stream = self.stream(wait_s=15)
            self.assertFalse((await anext(stream)).final)
            with patch.object(self.server, 'wait_cancelled', observe):
                task = asyncio.create_task(anext(stream))
                await asyncio.wait_for(polling.wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 1)
                await asyncio.wait_for(disconnected.wait(), 2)
            with self.assertRaises(StopAsyncIteration):
                await anext(stream)

        asyncio.run(collect())

    def test_deadline_covers_io_and_consumer_time_without_cancelling_consumer(self):
        async def collect():
            # Warm up lazy imports and httpx/TLS setup before enforcing deadlines.
            warm = self.stream(max_requests=1)
            await anext(warm)
            await warm.aclose()
            loop = asyncio.get_running_loop()
            clock = loop.time
            offset = 0.0
            expired = False

            def expire():
                nonlocal expired, offset
                if not expired:
                    expired = True
                    offset += 11.0

            wait = self.server.wait_cancelled

            def observe(connection, seconds):
                loop.call_soon_threadsafe(expire)
                return wait(connection, seconds)

            with patch.object(loop, 'time', lambda: clock() + offset):
                stream = self.stream(max_seconds=10, wait_s=15)
                self.assertFalse((await anext(stream)).final)
                with patch.object(self.server, 'wait_cancelled', observe), self.assertRaisesRegex(
                        WatchError, '^time_limit$'):
                    await asyncio.wait_for(anext(stream), 30)
                self.assertTrue(expired)
                stream = self.stream(max_seconds=10)
                self.assertFalse((await anext(stream)).final)
                offset += 11.0
                await asyncio.sleep(0.01)
                with self.assertRaisesRegex(WatchError, '^time_limit$'):
                    await anext(stream)

        asyncio.run(collect())

    def test_limits_and_explicit_close_never_start_an_extra_read(self):
        async def collect():
            for options in (dict(max_seconds=0), dict(max_seconds=float('nan')), dict(max_requests=True),
                            dict(max_requests=1001), dict(wait_s=16), dict(min_per_job=2)):
                with self.subTest(field=list(options)), self.assertRaisesRegex(WatchError, '^invalid_limit$'):
                    await anext(self.stream(**options))
            stream = self.stream(max_requests=1)
            await anext(stream)
            with self.assertRaisesRegex(WatchError, '^request_limit$'):
                await anext(stream)
            stream = self.stream()
            await anext(stream)
            await stream.aclose()
            with self.assertRaises(StopAsyncIteration):
                await anext(stream)

        with self.record() as calls:
            asyncio.run(collect())
        self.assertEqual(len(calls), 2)

    def test_key_change_or_revoked_grant_stops_before_delivering_more_results(self):
        async def collect():
            stream = self.stream()
            await anext(stream)
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY='foreign'), self.assertRaisesRegex(WatchError, '^access_denied$'):
                await anext(stream)
            stream = self.stream()
            await anext(stream)
            self.keys.principals[OWNER] = replace(self.keys.principals[OWNER], permissions=frozenset({'jobs.read'}))
            with self.assertRaisesRegex(WatchError, '^access_denied$'):
                await anext(stream)

        with self.record() as calls:
            asyncio.run(collect())
        self.assertEqual([response.status_code for _, response in calls], [200, 200, 403])
