"""One interpretation of folded Retry-After across the local readers."""
import asyncio
from contextlib import closing, suppress
from email.utils import formatdate
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench.base import local_network
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import desk as sourcedesk
from tests.sites import test_owner_fetch_pause131 as owner
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000


class RetryAfterContract(unittest.TestCase):
    def test_longest_absolute_time_from_each_field_and_alias(self):
        date = formatdate(NOW + 900, usegmt=True)
        for headers, delay in (
                ({'Retry-After': f'40, {date}, 800'}, 900),
                ({'Retry-After': f'{date}, 1000, -1200'}, 1000),
                ({'Retry-After': f'1000, {date}'}, 1000),
                ({'retry-after': '5', 'X-Retry-After': date, 'X-RateLimit-Retry-After': '15'}, 900),
                (httpx.Headers([('Retry-After', '60, 120'), ('Retry-After', date)]), 900),
                (httpx.Headers([('retry-after', date), ('RETRY-AFTER', '1200, 60')]), 1200),
                ({'Retry-After': '9' * 5000 + ', 240, 1.5'}, 240)):
            with self.subTest(delay=delay):
                self.assertEqual(sourcedesk.retry_after_from_response(headers, now=NOW), NOW + delay)
                self.assertEqual(sourcedesk.quota_from_response(headers, now=NOW).retry_after, NOW + delay)

    def test_unknown_zero_and_past_remain_distinct(self):
        for bad in (None, {}, {'Retry-After': '-5, +20, invalid'}, {'Retry-After': '9' * 5000},
                    {'Retry-After': 'Sun, 06 Nov 1994 08:49:37 broken'}):
            self.assertIsNone(sourcedesk.retry_after_from_response(bad, now=NOW))
        self.assertEqual(sourcedesk.retry_after_from_response({'retry-after': '0'}, now=NOW), NOW)
        for date in ('Sun Nov  6 08:49:37 1994', 'Sunday, 06-Nov-94 08:49:37 GMT'):
            self.assertEqual(sourcedesk.retry_after_from_response({'retry-after': date}, now=NOW), 784111777)

    def test_failed_feed_cannot_shorten_a_deadline_from_quota_or_pending_state(self):
        state = sourcedesk.FeedState('feed', 'group')
        quota = sourcedesk.quota_from_response({'Retry-After': '10, 7200'}, now=NOW)
        result = sourcedesk.FeedResult('rate_limited', NOW, quota=quota, retry_after=NOW + 90)
        first = sourcedesk.plan_refresh(state, result)
        self.assertEqual(first.next_attempt_at, NOW + 7200)
        second = sourcedesk.plan_refresh(first.next_state, sourcedesk.FeedResult('rate_limited', NOW + 30))
        self.assertEqual(second.next_attempt_at, first.next_attempt_at)
        # Once the old wait ends, preserve a reported zero and use local backoff.
        at = first.next_attempt_at
        final = sourcedesk.plan_refresh(second.next_state, sourcedesk.FeedResult('rate_limited', at, retry_after=at))
        self.assertEqual(final.next_state.retry_after, at)
        self.assertGreater(final.next_attempt_at, at)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class SignedFetchFoldedHeaders(unittest.TestCase):
    setUp = owner.OwnerFetchPause.setUp
    post = owner.OwnerFetchPause.post
    assert_visits = owner.OwnerFetchPause.assert_visits
    check_pause = owner.OwnerFetchPause.check_pause

    def test_truncated_429_with_combined_seconds_and_later_date(self):
        date = formatdate(self.clock.now + 180, usegmt=True)
        self.check_pause(429, [f'120, {date}, -30'], 180)

    def test_truncated_503_with_combined_date_and_later_seconds(self):
        date = formatdate(self.clock.now + 120, usegmt=True)
        self.check_pause(503, [f'{date}, 240', 'bad'], 240)


class SourceCooldown(unittest.IsolatedAsyncioTestCase):
    async def test_real_loopback_collection_waits_through_folded_and_repeated_fields(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db = self.enterContext(closing(proxytool.open_db(home / 'test.sqlite3')))
        hits = []
        now = NOW

        async def handler(reader, writer):
            try:
                await reader.readuntil(b'\r\n\r\n')
                hits.append(now)
                if len(hits) == 1:
                    date = formatdate(NOW + 600, usegmt=True)
                    writer.write(('HTTP/1.1 429 Too Many Requests\r\nRetry-After: 90\r\n'
                                  f'Retry-After: -2, {date}, 120\r\n'
                                  'Content-Length: 100\r\nConnection: close\r\n\r\npartial').encode())
                else:
                    writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
            finally:
                writer.close()
                with suppress(OSError):
                    await writer.wait_closed()

        async with await asyncio.start_server(handler, '127.0.0.1', 0) as server:
            url = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/list'

            async def collect():
                result = await proxytool.collect(db, [url], [], allow_private_sources=True, now=lambda: now, quiet=True)
                return result['sources'][0]

            self.assertEqual((await collect())['retry_after'], NOW + 600)
            now += 599
            self.assertEqual((await collect())['error'], 'SOURCE_BACKOFF')
            self.assertEqual(hits, [NOW])
            now += 1
            self.assertEqual((await collect())['attempts'], 1)
            self.assertEqual(hits, [NOW, NOW + 600])

    async def test_a_computer_without_network_does_not_pause_the_lists(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db = self.enterContext(closing(proxytool.open_db(home / 'test.sqlite3')))
        now, routes = NOW, ()

        async def nobody(*args, **kwargs):
            raise socket.gaierror(socket.EAI_NONAME, 'no such name')

        async def collect():
            with (patch.object(asyncio.get_running_loop(), 'getaddrinfo', nobody),
                  patch.object(local_network, 'route_addresses', return_value=routes)):
                result = await proxytool.collect(db, ['https://lists.example/a.txt'], [], now=lambda: now, quiet=True,
                                                 sleep=AsyncMock())
            return result['sources'][0]

        for _ in range(4):
            # Each attempt asks again: no backoff, no quarantine, and the reason is this computer.
            report = await collect()
            self.assertEqual((report['error'], report['outcome']), ('DEVICE_NETWORK_DOWN', 'unavailable'))
            now += 1000
        self.assertEqual(db.execute('SELECT count(*) FROM source_state').fetchone()[0], 0)
        routes = ('192.168.1.5',)       # With a network the same answer is about the list.
        self.assertEqual((await collect())['error'], 'SOURCE_DNS_ERROR')
        self.assertEqual((await collect())['error'], 'SOURCE_BACKOFF')

    async def test_a_pause_from_a_clock_that_was_ahead_does_not_last_until_that_day(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db = self.enterContext(closing(proxytool.open_db(home / 'test.sqlite3')))
        now = NOW + 365 * 86400
        answer = '404 Not Found'
        hits = []

        async def handler(reader, writer):
            try:
                await reader.readuntil(b'\r\n\r\n')
                hits.append(now)
                writer.write(f'HTTP/1.1 {answer}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'.encode())
                await writer.drain()
            finally:
                writer.close()
                with suppress(OSError):
                    await writer.wait_closed()

        async with await asyncio.start_server(handler, '127.0.0.1', 0) as server:
            url = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/list'

            async def collect():
                result = await proxytool.collect(db, [url], [], allow_private_sources=True, now=lambda: now, quiet=True)
                return result['sources'][0]

            for _ in range(3):
                await collect()
                now += 30000
            now -= 29000        # Within the pause of an hour after the third refusal.
            hits.clear()
            self.assertEqual((await collect())['error'], 'SOURCE_QUARANTINED')
            self.assertEqual(hits, [])
            now, answer = NOW, '200 OK'     # The clock of the computer is set right.
            self.assertEqual((await collect())['attempts'], 1)
            self.assertEqual(hits, [NOW])
            # That answer was empty: the pause by the right clock holds as before.
            now += 60
            self.assertEqual((await collect())['error'], 'SOURCE_QUARANTINED')
            self.assertEqual(hits, [NOW])
