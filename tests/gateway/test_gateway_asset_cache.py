import asyncio
import base64
import contextlib
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import blocklist as personal_blocklist, gateway as personal_gateway
from proxy_workbench.base import route_policy
from proxy_workbench.gateway.http_asset_cache import (
    HttpAssetCache,
    HttpAssetCacheConfig,
    normalize_http_origin,
    normalize_pinned_upstream,
)
from proxy_workbench.base.traffic_budget import TrafficBudget


def _row(proxy, *, country=None, access_id=None, access_revision=None, endpoint_id=None, valid_until=None):
    now = time.time()
    item = {
        'proxy': proxy,
        'reliability': 1,
        'min_target_reliability': 1,
        'latency_ms': 50,
        'jitter_ms': 1,
        'score': 95,
        'successes': 3,
        'requests': 3,
        'checked_at': now,
        'valid_until': (now + 3600) if valid_until is None else valid_until,
        'samples': [],
        'country': country,
    }
    if access_id is not None:
        item['access_id'] = access_id
    if access_revision is not None:
        item['access_revision'] = access_revision
    if endpoint_id is not None:
        item['endpoint_id'] = endpoint_id
    return item


async def _close(writer):
    writer.close()
    with contextlib.suppress(OSError, RuntimeError):
        await writer.wait_closed()


async def _raw_http_via_proxy(proxy_port, raw_request: bytes) -> bytes:
    reader, writer = await asyncio.open_connection('127.0.0.1', proxy_port)
    try:
        writer.write(raw_request)
        await writer.drain()
        return await asyncio.wait_for(reader.read(), timeout=5.0)
    finally:
        await _close(writer)


class FakeClock:
    def __init__(self, initial=1000.0):
        self.now = float(initial)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += float(seconds)


class AssetCacheUnitTests(unittest.TestCase):
    def test_origin_and_upstream_normalization_and_validation(self):
        self.assertEqual(normalize_http_origin('http://Example.COM:80'), 'http://example.com')
        self.assertEqual(normalize_http_origin('http://127.0.0.1:8080'), 'http://127.0.0.1:8080')
        self.assertEqual(normalize_http_origin('http://[::1]:9000'), 'http://[::1]:9000')
        for bad in (
            'https://example.com',
            'http://*.example.com',
            'http://example.com/path',
            'http://example.com?a=1',
            'http://example.com#frag',
            'http://user@example.com',
            'http://0.0.0.0:8080',
            'example.com',
        ):
            with self.assertRaises(ValueError, msg=bad):
                normalize_http_origin(bad)

        self.assertEqual(normalize_pinned_upstream('http://127.0.0.1:9001'), 'http://127.0.0.1:9001')
        self.assertEqual(normalize_pinned_upstream('SOCKS5://[::1]:1080'), 'socks5://[::1]:1080')
        for bad in (
            'http://127.0.0.1',
            'ftp://127.0.0.1:21',
            'http://user:pass@127.0.0.1:8080',
            'http://127.0.0.1:8080/path',
            'http://0.0.0.0:8080',
        ):
            with self.assertRaises(ValueError, msg=bad):
                normalize_pinned_upstream(bad)

    def test_config_validation_and_roundtrip(self):
        default_cfg = HttpAssetCacheConfig()
        self.assertFalse(default_cfg.enabled)

        with self.assertRaises(ValueError):
            HttpAssetCacheConfig(enabled=True, allowed_origins=(), pinned_upstream='http://127.0.0.1:9000')
        with self.assertRaises(ValueError):
            HttpAssetCacheConfig(enabled=True, allowed_origins=('http://127.0.0.1:8080',), pinned_upstream='')
        with self.assertRaises(ValueError):
            HttpAssetCacheConfig(max_object_bytes=True)
        with self.assertRaises(ValueError):
            HttpAssetCacheConfig(max_object_bytes=2048, max_total_bytes=1024)
        with self.assertRaises(ValueError):
            HttpAssetCacheConfig(exit_country='USA')
        with self.assertRaises(ValueError):
            HttpAssetCacheConfig.from_dict({'enabled': False, 'unknown_field': 1})

        cfg = HttpAssetCacheConfig.from_dict({
            'enabled': True,
            'allowed_origins': ['http://127.0.0.1:8080'],
            'pinned_upstream': 'http://127.0.0.1:9000',
            'exit_country': 'de',
            'owner_id': 'acc-1',
            'owner_session': 'sess-1',
            'max_object_bytes': 4096,
            'max_entries': 10,
            'max_total_bytes': 8192,
            'max_ttl_seconds': 120,
            'max_waiters_per_key': 4,
            'coalesce_wait_timeout': 2.5,
        })
        self.assertEqual(cfg.exit_country, 'DE')
        self.assertEqual(HttpAssetCacheConfig.from_dict(cfg.as_dict()), cfg)


class GatewayAssetCacheE2ETests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.servers = []
        self.upstream_requests = []
        self.origin_requests = []
        self.clock = FakeClock(1000.0)
        self.wall = FakeClock(1_700_000_000.0)
        self.origin_handler = None
        self.one_shot_upstream = False
        self.upstream_used = 0

        async def origin(reader, writer):
            try:
                head = await reader.readuntil(b'\r\n\r\n')
                # Closing with an unread body resets the connection and can
                # destroy the reply on its way to the client.
                length = re.search(rb'(?im)^content-length: *(\d+)', head)
                if length:
                    await reader.readexactly(int(length[1]))
            except (asyncio.IncompleteReadError, OSError):
                await _close(writer)
                return
            req_line = head.split(b'\r\n', 1)[0].decode('ascii', 'replace')
            self.origin_requests.append(req_line)
            if self.origin_handler is not None:
                res = await self.origin_handler(head, reader, writer)
                if res is not None:
                    writer.write(res)
                    await writer.drain()
            else:
                path = req_line.split(' ')[1]
                body = b'default:' + path.encode()
                writer.write(
                    b'HTTP/1.1 200 OK\r\n'
                    b'Content-Type: text/css\r\n'
                    b'Cache-Control: public, max-age=60\r\n'
                    b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body)
                    + body
                )
                await writer.drain()
            await _close(writer)

        self.origin_port = await self.listen(origin)
        self.origin_url = f'http://127.0.0.1:{self.origin_port}'

        async def upstream_proxy(reader, writer):
            try:
                head = await reader.readuntil(b'\r\n\r\n')
            except (asyncio.IncompleteReadError, OSError):
                await _close(writer)
                return
            first_line = head.split(b'\r\n', 1)[0].decode('ascii', 'replace')
            method, target, version = first_line.split(' ', 2)
            self.upstream_requests.append((method, target))
            self.upstream_used += 1
            if self.one_shot_upstream and self.upstream_used > 1:
                await _close(writer)
                return

            if method == 'CONNECT':
                host, _, port = target.rpartition(':')
                up_r, up_w = await asyncio.open_connection(host, int(port))
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                await writer.drain()
                await self._splice(reader, writer, up_r, up_w)
                return

            url = httpx.URL(target)
            up_r, up_w = await asyncio.open_connection(url.host, url.port or 80)
            lines = head.split(b'\r\n')
            lines[0] = f'{method} {url.raw_path.decode("ascii")} {version}'.encode('ascii')
            up_w.write(b'\r\n'.join(lines))
            await up_w.drain()
            await self._splice(reader, writer, up_r, up_w)

        self.upstream_port = await self.listen(upstream_proxy)
        self.upstream_url = f'http://127.0.0.1:{self.upstream_port}'
        self.publish([_row(self.upstream_url, country='DE', access_id='acc-1')])

    async def asyncTearDown(self):
        for server in self.servers:
            gateway_obj = getattr(server, 'gateway', None)
            if gateway_obj is not None:
                await gateway_obj.shutdown(grace=0)
            server.close()
            await server.wait_closed()
        self.temp.cleanup()

    async def _splice(self, a_reader, a_writer, b_reader, b_writer):
        async def pipe_one(r, w):
            try:
                while chunk := await r.read(65536):
                    w.write(chunk)
                    await w.drain()
                if w.can_write_eof():
                    w.write_eof()
            except (OSError, RuntimeError):
                # One broken side ends the tunnel. A socket left open here
                # would keep the other side waiting for an end that never comes.
                a_writer.close()
                b_writer.close()

        await asyncio.gather(pipe_one(a_reader, b_writer), pipe_one(b_reader, a_writer))
        await _close(a_writer)
        await _close(b_writer)

    async def listen(self, handler):
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        self.servers.append(server)
        return server.sockets[0].getsockname()[1]

    def publish(self, rows):
        (self.home / 'exports').mkdir(exist_ok=True)
        (self.home / 'exports' / 'ranked.json').write_text(json.dumps(rows))

    def make_cache(self, **overrides):
        params = dict(
            enabled=True,
            allowed_origins=[self.origin_url],
            pinned_upstream=self.upstream_url,
            clock=self.clock,
            wall_clock=self.wall,
        )
        params.update(overrides)
        return HttpAssetCache(**params)

    async def start_gateway(self, **options):
        server = await gateway.start(self.home, port=0, **options)
        self.servers.append(server)
        return server, server.sockets[0].getsockname()[1]

    async def test_default_off_and_lan_opt_in_refused(self):
        server_plain, port_plain = await self.start_gateway()
        self.assertIsNone(server_plain.gateway.asset_cache)
        self.assertEqual(server_plain.gateway.state()['asset_cache'], {'enabled': False})
        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{port_plain}', trust_env=False) as client:
            r1 = await client.get(f'{self.origin_url}/style.css')
            r2 = await client.get(f'{self.origin_url}/style.css')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(self.upstream_requests), 2)

        disabled_cache = self.make_cache(enabled=False)
        server_off, port_off = await self.start_gateway(asset_cache=disabled_cache)
        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{port_off}', trust_env=False) as client:
            await client.get(f'{self.origin_url}/style.css')
            await client.get(f'{self.origin_url}/style.css')
        self.assertEqual(len(self.upstream_requests), 4)
        self.assertFalse(server_off.gateway.state()['asset_cache']['enabled'])

        with self.assertRaises(ValueError):
            await self.start_gateway(lan=True, asset_cache=self.make_cache())

    async def test_hot_path_loopback_one_shot_upstream_assets_age_and_expiry(self):
        assets = {
            '/img/logo.png': (b'image/png', b'\x89PNG\r\n\x1a\nPAYLOAD'),
            '/css/app.css': (b'text/css; charset=utf-8', b'body{color:#111;}'),
            '/js/app.js': (b'application/javascript; charset=utf-8', b'console.log(1);'),
            '/fonts/ui.woff2': (b'font/woff2', b'wOF2FONTDATA'),
        }

        async def handler(head, reader, writer):
            path = head.split(b' ')[1].decode('ascii')
            ctype, body = assets[path]
            return (
                b'HTTP/1.1 200 OK\r\n'
                b'Content-Type: ' + ctype + b'\r\n'
                b'Cache-Control: public, max-age=10\r\n'
                b'ETag: "v1"\r\n'
                b'X-Content-Type-Options: nosniff\r\n'
                b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body)
                + body
            )

        self.origin_handler = handler
        cache = self.make_cache()
        server, gw_port = await self.start_gateway(asset_cache=cache)

        # Verify hot path using a true one-shot mock upstream for /img/logo.png.
        self.one_shot_upstream = True
        req = (
            f'GET {self.origin_url}/img/logo.png HTTP/1.1\r\n'
            f'Host: 127.0.0.1:{self.origin_port}\r\n'
            'Connection: close\r\n\r\n'
        ).encode('ascii')
        first_raw = await _raw_http_via_proxy(gw_port, req)
        self.assertIn(b'200 OK', first_raw)
        self.assertTrue(first_raw.endswith(assets['/img/logo.png'][1]))

        self.clock.advance(4.0)
        second_raw = await _raw_http_via_proxy(gw_port, req)
        self.assertIn(b'200 OK', second_raw)
        self.assertIn(b'\r\nAge: 4\r\n', second_raw)
        self.assertTrue(second_raw.endswith(assets['/img/logo.png'][1]))
        self.assertEqual(self.upstream_used, 1)

        # Turn off one-shot and test remaining asset types + expiration.
        self.one_shot_upstream = False
        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{gw_port}', trust_env=False) as client:
            for path, (_, expected_body) in assets.items():
                if path == '/img/logo.png':
                    continue
                r1 = await client.get(f'{self.origin_url}{path}')
                r2 = await client.get(f'{self.origin_url}{path}')
                self.assertEqual(r1.content, expected_body)
                self.assertEqual(r2.content, expected_body)
                self.assertEqual(r2.headers.get('age'), '0')

        self.assertEqual(self.upstream_used, 4)
        snap = cache.snapshot()
        self.assertEqual(snap['hits'], 4)
        self.assertEqual(snap['misses'], 4)

        # Advance past max-age=10 -> expired entries must re-fetch from upstream.
        self.clock.advance(7.0)
        r_expired = await _raw_http_via_proxy(gw_port, req)
        self.assertTrue(r_expired.endswith(assets['/img/logo.png'][1]))
        self.assertEqual(self.upstream_used, 5)

    async def test_upstream_age_and_max_ttl_cap(self):
        async def handler(head, reader, writer):
            path = head.split(b' ')[1]
            if path == b'/aged.css':
                body = b'a{color:red}'
                return (
                    b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                    b'Cache-Control: public, max-age=10\r\nAge: 6\r\n'
                    b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
                )
            if path == b'/stale.css':
                body = b'a{color:blue}'
                return (
                    b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                    b'Cache-Control: public, max-age=10\r\nAge: 10\r\n'
                    b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
                )
            body = b'a{color:green}'
            return (
                b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                b'Cache-Control: public, max-age=9999\r\n'
                b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
            )

        self.origin_handler = handler
        cache = self.make_cache(max_ttl_seconds=15)
        _, gw_port = await self.start_gateway(asset_cache=cache)

        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{gw_port}', trust_env=False) as client:
            r1 = await client.get(f'{self.origin_url}/aged.css')
            self.assertEqual(r1.status_code, 200)
            self.clock.advance(2.0)
            r2 = await client.get(f'{self.origin_url}/aged.css')
            self.assertEqual(r2.headers.get('age'), '8')
            self.clock.advance(2.0)
            await client.get(f'{self.origin_url}/aged.css')  # Age reaches 10 -> expired, re-fetch
            self.assertEqual(len(self.upstream_requests), 2)

            await client.get(f'{self.origin_url}/stale.css')
            await client.get(f'{self.origin_url}/stale.css')
            self.assertEqual(len(self.upstream_requests), 4)

            await client.get(f'{self.origin_url}/capped.css')
            self.clock.advance(14.0)
            await client.get(f'{self.origin_url}/capped.css')
            self.assertEqual(len(self.upstream_requests), 5)
            self.clock.advance(1.0)
            await client.get(f'{self.origin_url}/capped.css')  # Past max_ttl_seconds=15
            self.assertEqual(len(self.upstream_requests), 6)

    async def test_coalescing_success_failure_non_cacheable_and_waiter_cap(self):
        release = asyncio.Event()
        mode = {'kind': 'ok'}

        async def handler(head, reader, writer):
            await release.wait()
            if mode['kind'] == 'ok':
                body = b'/* shared css */'
                return (
                    b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                    b'Cache-Control: public, max-age=60\r\n'
                    b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
                )
            if mode['kind'] == 'private':
                body = b'/* private css */'
                return (
                    b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                    b'Cache-Control: private, max-age=60\r\n'
                    b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
                )
            return None  # abrupt close

        self.origin_handler = handler
        cache = self.make_cache(max_waiters_per_key=2, coalesce_wait_timeout=5.0)
        _, gw_port = await self.start_gateway(asset_cache=cache)

        async def fetch(path):
            req = (
                f'GET {self.origin_url}{path} HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n'
            ).encode('ascii')
            return await _raw_http_via_proxy(gw_port, req)

        async def together(path, count, *, waiting, upstream):
            # A fixed pause cannot show that a busy machine has already
            # accepted every request. Answer once each has taken its place.
            tasks = [asyncio.create_task(fetch(path)) for _ in range(count)]
            async with asyncio.timeout(4):
                while (sum(item.waiters for item in cache._inflight.values()),
                       len(self.upstream_requests)) != (waiting, upstream):
                    await asyncio.sleep(0.005)
            release.set()
            return await asyncio.gather(*tasks)

        # 5 concurrent requests with max_waiters_per_key=2: 1 leader + 2 waiters, 2 bypassers -> 3 upstream requests max.
        # First test 3 concurrent requests -> strictly 1 upstream request, 2 coalesced hits.
        results = await together('/bundle.css', 3, waiting=2, upstream=1)
        self.assertEqual(len(self.upstream_requests), 1)
        for raw in results:
            self.assertTrue(raw.endswith(b'/* shared css */'))
        self.assertEqual(cache.snapshot()['coalesced_hits'], 2)

        # Non-cacheable leader wakes waiters immediately and falls back safely.
        self.upstream_requests.clear()
        release.clear()
        mode['kind'] = 'private'
        results = await together('/priv.css', 3, waiting=2, upstream=1)
        self.assertEqual(len(self.upstream_requests), 3)
        for raw in results:
            self.assertTrue(raw.endswith(b'/* private css */'))

        # Waiter cap: 4 concurrent requests with max_waiters_per_key=2 -> 1 leader + 2 waiters + 1 bypass.
        self.upstream_requests.clear()
        release.clear()
        mode['kind'] = 'ok'
        results = await together('/capped_waiters.css', 4, waiting=2, upstream=2)
        self.assertEqual(len(self.upstream_requests), 2)
        for raw in results:
            self.assertTrue(raw.endswith(b'/* shared css */'))

        # Leader abrupt failure wakes waiters without hanging (and puts upstream into cooldown after 2 failures).
        self.upstream_requests.clear()
        release.clear()
        mode['kind'] = 'drop'
        results = await together('/drop.css', 2, waiting=1, upstream=1)
        self.assertEqual(len(self.upstream_requests), 2)
        for raw in results:
            self.assertIn(b'502 Bad Gateway', raw)

        # While the pinned upstream is resting in cooldown, requests bypass caching.
        self.upstream_requests.clear()
        mode['kind'] = 'ok'
        release.set()
        raw_resting = await fetch('/after_cooldown.css')
        self.assertTrue(raw_resting.endswith(b'/* shared css */'))
        self.assertEqual(len(self.upstream_requests), 1)
        self.assertNotIn(('/after_cooldown.css',), [(r[1],) for r in self.upstream_requests[:-1]])
        self.assertEqual(cache.snapshot()['entries'], 2)  # only /bundle.css and /capped_waiters.css

    async def test_conservative_request_and_response_exclusions(self):
        cache = self.make_cache()
        _, gw_port = await self.start_gateway(asset_cache=cache)

        bad_requests = [
            f'POST {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n',
            f'HEAD {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js?v=1 HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nContent-Length: 4\r\nConnection: close\r\n\r\nbody',
            f'GET {self.origin_url}/index.html HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/a/../app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/a%2fapp.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nAuthorization: Bearer secret\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nCookie: sid=1\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nRange: bytes=0-1\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nIf-None-Match: "v1"\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nOrigin: http://other.test\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nReferer: http://127.0.0.1/page\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nX-Session: 1\r\nConnection: close\r\n\r\n',
            f'GET {self.origin_url}/app.js HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nAccept-Encoding: gzip, identity;q=0\r\nConnection: close\r\n\r\n',
        ]
        for raw_req in bad_requests:
            raw = await _raw_http_via_proxy(gw_port, raw_req.encode('ascii'))
            self.assertTrue(raw.startswith(b'HTTP/1.1 200 OK\r\n'), raw_req)
        self.assertEqual(len(self.origin_requests), len(bad_requests))
        self.assertEqual(cache.snapshot()['entries'], 0)
        self.assertEqual(cache.snapshot()['misses'], 0)

        # CONNECT tunnel never cached.
        reader, writer = await asyncio.open_connection('127.0.0.1', gw_port)
        writer.write(f'CONNECT 127.0.0.1:{self.origin_port} HTTP/1.1\r\n\r\n'.encode())
        self.assertIn(b' 200 ', await reader.readuntil(b'\r\n\r\n'))
        writer.write(b'GET /t.css HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n')
        self.assertIn(b'default:/t.css', await reader.read())
        await _close(writer)
        self.assertEqual(cache.snapshot()['entries'], 0)

        # Non-cacheable responses delivered as normal, never cached.
        bad_responses = [
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: private, max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: no-store, public, max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=0\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nSet-Cookie: a=1\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nVary: Accept-Encoding\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nContent-Encoding: gzip\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n2\r\nok\r\n0\r\n\r\n',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: public, max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nX-User: alice\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 201 Created\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nContent-Length: 10\r\nConnection: close\r\n\r\nshort',
            b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\nCache-Control: public, max-age=60\r\nContent-Length: 2\r\nConnection: close\r\n\r\nextra_bytes',
        ]
        idx = 0

        async def bad_resp_handler(head, reader, writer):
            return bad_responses[idx]

        self.origin_handler = bad_resp_handler
        for idx in range(len(bad_responses)):
            raw = await _raw_http_via_proxy(
                gw_port,
                f'GET {self.origin_url}/r{idx}.css HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n'.encode('ascii'),
            )
            self.assertTrue(raw.startswith(b'HTTP/1.1 20'))
            self.assertEqual(cache.snapshot()['entries'], 0)

    async def test_limits_eviction_and_ram_only(self):
        bodies = {
            '/big.css': b'x' * 300,
            '/a.css': b'a' * 80,
            '/b.css': b'b' * 80,
            '/c.css': b'c' * 80,
        }

        async def handler(head, reader, writer):
            path = head.split(b' ')[1].decode('ascii')
            body = bodies[path]
            return (
                b'HTTP/1.1 200 OK\r\nContent-Type: text/css\r\n'
                b'Cache-Control: public, max-age=60\r\n'
                b'Content-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body
            )

        self.origin_handler = handler
        cache = self.make_cache(max_object_bytes=200, max_entries=2, max_total_bytes=400)
        _, gw_port = await self.start_gateway(asset_cache=cache)
        before_files = sorted(p.relative_to(self.home) for p in self.home.rglob('*'))

        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{gw_port}', trust_env=False) as client:
            r_big = await client.get(f'{self.origin_url}/big.css')
            self.assertEqual(r_big.content, bodies['/big.css'])
            self.assertEqual(cache.snapshot()['entries'], 0)
            self.assertEqual(cache.snapshot()['bytes'], 0)

            await client.get(f'{self.origin_url}/a.css')
            await client.get(f'{self.origin_url}/b.css')
            self.assertEqual(cache.snapshot()['entries'], 2)
            # Touch /a.css so /b.css becomes LRU.
            await client.get(f'{self.origin_url}/a.css')
            await client.get(f'{self.origin_url}/c.css')
            self.assertEqual(cache.snapshot()['entries'], 2)
            self.assertEqual(cache.snapshot()['evictions'], 1)

            self.upstream_requests.clear()
            await client.get(f'{self.origin_url}/a.css')
            self.assertEqual(len(self.upstream_requests), 0)  # /a.css still cached
            await client.get(f'{self.origin_url}/b.css')
            self.assertEqual(len(self.upstream_requests), 1)  # /b.css was evicted

        after_files = sorted(p.relative_to(self.home) for p in self.home.rglob('*'))
        self.assertEqual(before_files, after_files)

    async def test_auth_policies_denylist_binding_budget_isolation_and_shutdown(self):
        cache = self.make_cache(exit_country='DE', owner_id='acc-1', owner_session='os-1')
        budget = TrafficBudget(100_000)
        server, gw_port = await self.start_gateway(
            token='secret-gw-token',
            asset_cache=cache,
            traffic_budget=budget,
        )
        gw = server.gateway

        # Warm the cache with valid auth.
        auth = base64.b64encode(b'session-alpha:secret-gw-token').decode('ascii')
        async with httpx.AsyncClient(
            proxy=f'http://session-alpha:secret-gw-token@127.0.0.1:{gw_port}',
            trust_env=False,
        ) as client:
            r1 = await client.get(f'{self.origin_url}/theme.css')
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(cache.snapshot()['entries'], 1)

        # Wrong password must still return 407 even with warm cache.
        raw_407 = await _raw_http_via_proxy(
            gw_port,
            f'GET {self.origin_url}/theme.css HTTP/1.1\r\nHost: 127.0.0.1:{self.origin_port}\r\nConnection: close\r\n\r\n'.encode('ascii'),
        )
        self.assertIn(b'407 Proxy Authentication Required', raw_407)

        # Different client session is isolated from session-alpha.
        async with httpx.AsyncClient(
            proxy=f'http://session-beta:secret-gw-token@127.0.0.1:{gw_port}',
            trust_env=False,
        ) as client_beta:
            await client_beta.get(f'{self.origin_url}/theme.css')
        self.assertEqual(len(self.upstream_requests), 2)

        # Route policy / blocklist / media filter refuse even when warm, and changing policy invalidates.
        gw.pool.route_policy = route_policy.Policy({'schema': 1, 'rules': [{'match': '127.0.0.1', 'action': 'block'}]})
        raw_403 = await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertIn(b'403 Forbidden', raw_403)
        gw.pool.route_policy = None

        gw._domain_blocklist = personal_blocklist.DomainBlocklistFilter(
            domain_blocklist.Blocklist(block=['blocked.example.test'])
        )
        gw._media_filter = personal_gateway.MediaFilter(['blocked.example.test'])
        raw_hit_again = await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertIn(b'200 OK', raw_hit_again)
        # Because route_policy/blocklist/media_filter changed twice, cache invalidated cleanly and re-fetched.
        self.assertEqual(len(self.upstream_requests), 3)
        gw._domain_blocklist = None
        gw._media_filter = None

        # set_denylist and set_binding invalidate cache immediately.
        gw.set_binding(gateway.Binding(pool_id='default'))
        self.assertEqual(cache.snapshot()['entries'], 0)

        # Warm again, then test exhausted traffic_budget returns 429.
        await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertEqual(cache.snapshot()['entries'], 1)
        budget._used = budget._limit
        raw_429 = await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertIn(b'429 Too Many Requests', raw_429)
        budget._used = 0

        # Multi-proxy rotating pool refuses caching.
        self.publish([
            _row(self.upstream_url, country='DE', access_id='acc-1'),
            _row('http://127.0.0.1:65501', country='DE', access_id='acc-1'),
        ])
        await gw.pool.arefresh()
        self.upstream_requests.clear()
        await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertEqual(cache.snapshot()['entries'], 0)

        # Restore single pinned upstream, warm, verify state() leaks no origin/path/upstream, then shutdown clears.
        self.publish([_row(self.upstream_url, country='DE', access_id='acc-1')])
        await gw.pool.arefresh()
        await _raw_http_via_proxy(
            gw_port,
            (
                f'GET {self.origin_url}/theme.css HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{self.origin_port}\r\n'
                f'Proxy-Authorization: Basic {auth}\r\nConnection: close\r\n\r\n'
            ).encode('ascii'),
        )
        self.assertEqual(cache.snapshot()['entries'], 1)
        state_json = json.dumps(gw.state()['asset_cache'])
        self.assertNotIn(self.origin_url, state_json)
        self.assertNotIn('/theme.css', state_json)
        self.assertNotIn(self.upstream_url, state_json)
        self.assertNotIn('secret-gw-token', state_json)

        await gw.shutdown(grace=0)
        self.assertEqual(cache.snapshot()['entries'], 0)

    async def test_admission_check_and_policy_version_invalidation(self):
        state = {'admitted': True, 'version': 1}
        cache = self.make_cache(
            policy_version=lambda: state['version'],
            admission_check=lambda: state['admitted'],
        )
        _, gw_port = await self.start_gateway(asset_cache=cache)
        async with httpx.AsyncClient(proxy=f'http://127.0.0.1:{gw_port}', trust_env=False) as client:
            await client.get(f'{self.origin_url}/v.css')
            self.assertEqual(cache.snapshot()['entries'], 1)
            state['version'] = 2
            await client.get(f'{self.origin_url}/v.css')
            self.assertEqual(len(self.upstream_requests), 2)
            state['admitted'] = False
            await client.get(f'{self.origin_url}/v.css')
            self.assertEqual(len(self.upstream_requests), 3)
            self.assertEqual(cache.snapshot()['entries'], 0)


if __name__ == '__main__':
    unittest.main()
