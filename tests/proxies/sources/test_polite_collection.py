"""Tests for polite collection: robots.txt, Crawl-delay, Retry-After and per-host spacing."""
from __future__ import annotations

import asyncio
from email.utils import formatdate
import http.server
from pathlib import Path
import socketserver
import tempfile
import threading
import unittest

from proxy_workbench.base.storage import db as schema
from proxy_workbench.proxies.sources import collection_run, polite
from proxy_workbench.proxies.sources.http import SourceFetchError


class _Clock:
    def __init__(self, start: float = 100.0):
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def wall(self) -> float:
        return 1_800_000_000.0 + (self.now - 100.0)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class _PoliteServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        self.hits: list[str] = []
        self.robots_body = b'User-agent: *\nDisallow: /blocked.txt\nAllow: /allowed.txt\n'
        self.robots_status = 200
        self.list_status = 200
        self.list_body = b'198.51.100.10:8080\n'
        self.retry_after: str | None = None
        super().__init__(('127.0.0.1', 0), self.Handler)

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            req = self.request.recv(4096).decode('latin-1', errors='replace')
            path = req.split(' ')[1] if ' ' in req else '/'
            self.server.hits.append(path)
            if path == '/robots.txt':
                status, body, extra = self.server.robots_status, self.server.robots_body, ''
            else:
                status, body = self.server.list_status, self.server.list_body
                extra = f'Retry-After: {self.server.retry_after}\r\n' if self.server.retry_after else ''
            self.request.sendall(
                f'HTTP/1.1 {status} OK\r\nContent-Length: {len(body)}\r\n{extra}Connection: close\r\n\r\n'.encode('latin-1')
                + body
            )


class PoliteUnitTests(unittest.TestCase):
    def test_repeated_agent_lines_do_not_multiply_rules(self):
        body = 'User-agent: *\n' * 40 + ''.join(f'Disallow: /{i}\n' for i in range(25))
        rules = polite.parse_robots_txt(body)
        self.assertEqual(len(rules.rules), 25)
        self.assertFalse(rules.allowed('/7'))

    def test_concurrent_waiters_start_in_different_intervals(self):
        async def run():
            clock = _Clock()
            starts = []

            async def sleep(seconds):
                wake = clock.now + seconds
                await asyncio.sleep(0)
                clock.now = max(wake, clock.now)

            policy = polite.PolitePolicy(min_interval_s=2, max_concurrent_per_host=3,
                                         respect_robots=False, clock=clock.monotonic, sleep=sleep)

            async def one():
                async with policy.request('https://example.org/a'):
                    starts.append(clock.now)

            await asyncio.gather(one(), one(), one())
            self.assertEqual(starts, [100, 102, 104])

        asyncio.run(run())

    def test_robots_match_the_path_httpx_sends_and_cooldown_covers_trailing_dot(self):
        async def run():
            async def robots(url):
                return 200, {}, b'User-agent: *\nDisallow: /blocked\n'

            policy = polite.PolitePolicy(min_interval_s=0)
            with self.subTest('path'), self.assertRaises(SourceFetchError):
                async with policy.request('https://example.org/start/../blocked', fetch_robots=robots):
                    pass
            policy.observe_response('https://example.org/a', 429, {'Retry-After': '60'})
            self.assertGreater(policy.retry_wait_remaining('https://example.org./b'), 0)

        asyncio.run(run())

    def test_robots_parser_rules_specificity_and_wildcards(self):
        text = (
            '\ufeff# comment\n'
            'User-agent: *\n'
            'Disallow: /private/\n'
            'Allow: /private/public.txt\n'
            'Disallow: /*.secret$\n'
            'Crawl-delay: 2.5\n'
            'User-agent: proxy-workbench\n'
            'Disallow: /only-bot/\n'
            'Allow: /private/\n'
            'Crawl-delay: 4\n'
        )
        rules = polite.parse_robots_txt(text, 'proxy-workbench/4.3.1')
        self.assertTrue(rules.allowed('/private/anything.txt'))
        self.assertFalse(rules.allowed('/only-bot/list.txt'))
        self.assertEqual(rules.crawl_delay_s, 4.0)

        fallback = polite.parse_robots_txt(text, 'other-agent')
        self.assertFalse(fallback.allowed('/private/x'))
        self.assertTrue(fallback.allowed('/private/public.txt'))
        self.assertFalse(fallback.allowed('/list.secret'))
        self.assertTrue(fallback.allowed('/list.secret.txt'))
        self.assertEqual(fallback.crawl_delay_s, 2.5)

    def test_robots_parser_rejects_oversized_text(self):
        with self.assertRaises(ValueError):
            polite.parse_robots_txt('a' * (polite.MAX_ROBOTS_BYTES + 1))

    def test_pacing_crawl_delay_and_retry_after_are_deterministic(self):
        async def run():
            clock = _Clock()
            policy = polite.PolitePolicy(
                min_interval_s=1.0, max_concurrent_per_host=1,
                clock=clock.monotonic, wall=clock.wall, sleep=clock.sleep,
            )

            async def fetch_robots(url):
                return 200, {}, b'User-agent: *\nCrawl-delay: 3\nDisallow: /deny\n'

            async with policy.request('https://example.org/a.txt', fetch_robots=fetch_robots):
                pass
            async with policy.request('https://example.org/b.txt', fetch_robots=fetch_robots):
                pass
            self.assertEqual(clock.sleeps, [3.0])

            with self.assertRaises(SourceFetchError) as denied:
                async with policy.request('https://example.org/deny', fetch_robots=fetch_robots):
                    pass
            self.assertEqual(denied.exception.code, 'SOURCE_ROBOTS_DISALLOWED')

            # Integer Retry-After blocks immediately.
            policy.observe_response('https://example.org/b.txt', 429, {'Retry-After': '15'})
            self.assertAlmostEqual(policy.retry_wait_remaining('https://example.org/c.txt'), 15.0)
            with self.assertRaises(SourceFetchError) as limited:
                async with policy.request('https://example.org/c.txt', fetch_robots=fetch_robots):
                    pass
            self.assertEqual(limited.exception.code, 'SOURCE_RATE_LIMITED')

            # HTTP-date Retry-After on another host works too.
            future = formatdate(clock.wall() + 20, usegmt=True)
            policy.observe_response('https://other.example/list.txt', 503, {'Retry-After': future})
            self.assertGreater(policy.retry_wait_remaining('https://other.example/list.txt'), 18.0)

        asyncio.run(run())

    def test_robots_404_allows_and_403_denies_without_bypass(self):
        async def run():
            policy = polite.PolitePolicy()

            async def not_found(url):
                return 404, {}, b''

            async with policy.request('https://open.example/list.txt', fetch_robots=not_found):
                pass

            async def forbidden(url):
                return 403, {}, b''

            with self.assertRaises(SourceFetchError) as exc:
                async with policy.request('https://closed.example/list.txt', fetch_robots=forbidden):
                    pass
            self.assertEqual(exc.exception.code, 'SOURCE_ROBOTS_DISALLOWED')

        asyncio.run(run())


class PoliteCollectIntegrationTests(unittest.TestCase):
    def test_robots_spends_collection_bytes_before_the_list_request(self):
        server = _PoliteServer()
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = schema.open_db(home / schema.DB_FILENAME)
        self.addCleanup(conn.close)
        url = f'http://127.0.0.1:{server.server_address[1]}/allowed.txt'
        result = asyncio.run(collection_run.collect(
            conn, [url], [], allow_private_sources=True, allow_private_endpoints=True,
            polite=polite.PolitePolicy(min_interval_s=0), max_bytes=len(server.robots_body),
        ))
        self.assertEqual(server.hits, ['/robots.txt'])
        self.assertEqual(result['budget']['bytes'], len(server.robots_body))
        self.assertEqual(result['sources'][0]['error'], 'SOURCE_BYTE_BUDGET')

    def test_collect_respects_robots_and_default_keeps_original_behavior(self):
        server = _PoliteServer()
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_address[1]}'

        with tempfile.TemporaryDirectory() as tmp:
            conn, _ = schema.open_db(Path(tmp) / schema.DB_FILENAME)
            self.addCleanup(conn.close)

            # With polite policy: /blocked.txt is never fetched.
            policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=True)
            res_blocked = asyncio.run(collection_run.collect(
                conn, [f'{base}/blocked.txt'], [], allow_private_sources=True,
                allow_private_endpoints=True, polite=policy,
            ))
            self.assertNotIn('/blocked.txt', server.hits)
            self.assertIn('/robots.txt', server.hits)
            self.assertEqual(res_blocked['sources'][0]['error'], 'SOURCE_ROBOTS_DISALLOWED')
            self.assertEqual(collection_run.source_outcome(res_blocked['sources'][0]), 'robots_disallowed')

            # Allowed path is fetched and parsed.
            res_ok = asyncio.run(collection_run.collect(
                conn, [f'{base}/allowed.txt'], [], allow_private_sources=True,
                allow_private_endpoints=True, polite=policy,
            ))
            self.assertIn('/allowed.txt', server.hits)
            self.assertIsNone(res_ok['sources'][0]['error'])

            # Without polite (default): original behavior ignores robots.txt.
            # Use a separate path so the prior failure backoff for /blocked.txt does not skip it.
            server.hits.clear()
            res_default = asyncio.run(collection_run.collect(
                conn, [f'{base}/blocked-default.txt'], [], allow_private_sources=True,
                allow_private_endpoints=True,
            ))
            self.assertNotIn('/robots.txt', server.hits)
            self.assertIn('/blocked-default.txt', server.hits)
            self.assertIsNone(res_default['sources'][0]['error'])

    def test_robots_parser_keeps_query_and_double_star_disallow_rules(self):
        text = (
            'User-agent: *\n'
            'Disallow: /api?token=\n'
            'Disallow: /a+b:c\n'
            'Disallow: /**.txt\n'
        )
        rules = polite.parse_robots_txt(text)
        self.assertFalse(rules.allowed('/api?token=abc'))
        self.assertFalse(rules.allowed('/a+b:c/list'))
        self.assertFalse(rules.allowed('/dir/list.txt'))

    def test_host_table_evicts_idle_hosts_when_oldest_is_inflight(self):
        policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=False)
        first = policy._host_state('busy.example')
        first.inflight = 1
        for i in range(polite.MAX_HOSTS + 10):
            policy._host_state(f'idle-{i}.example')
        self.assertLessEqual(len(policy._hosts), polite.MAX_HOSTS + 1)

    def test_pacing_works_when_clock_starts_at_zero(self):
        async def run():
            clock = _Clock(start=0.0)
            policy = polite.PolitePolicy(
                min_interval_s=1.0, respect_robots=False,
                clock=clock.monotonic, wall=clock.wall, sleep=clock.sleep,
            )
            async with policy.request('https://zero.example/a'):
                pass
            async with policy.request('https://zero.example/b'):
                pass
            self.assertEqual(clock.sleeps, [1.0])

        asyncio.run(run())

    def test_collect_does_not_charge_cached_robots_disallowed_request(self):
        server = _PoliteServer()
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_address[1]}'

        with tempfile.TemporaryDirectory() as tmp:
            conn, _ = schema.open_db(Path(tmp) / schema.DB_FILENAME)
            self.addCleanup(conn.close)
            policy = polite.PolitePolicy(min_interval_s=0.0, respect_robots=True)
            res1 = asyncio.run(collection_run.collect(
                conn, [f'{base}/blocked.txt'], [], allow_private_sources=True,
                allow_private_endpoints=True, polite=policy,
            ))
            self.assertEqual(res1['budget']['requests'], 1)
            res2 = asyncio.run(collection_run.collect(
                conn, [f'{base}/blocked.txt?two=1'], [], allow_private_sources=True,
                allow_private_endpoints=True, polite=policy,
            ))
            self.assertEqual(res2['budget']['requests'], 0)


if __name__ == '__main__':
    unittest.main()
