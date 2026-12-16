import asyncio
import contextlib
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proxy_workbench import gateway
from proxy_workbench.http_asset_cache import HttpAssetCache
from tests.offline_guard import offline_network


async def _close(writer):
    writer.close()
    with contextlib.suppress(OSError, RuntimeError):
        await writer.wait_closed()


async def _raw_via_proxy(port, payload: bytes) -> bytes:
    reader, writer = await asyncio.open_connection('127.0.0.1', port)
    try:
        writer.write(payload)
        await writer.drain()
        return await asyncio.wait_for(reader.read(), timeout=3.0)
    finally:
        await _close(writer)


class GatewayReplayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.servers, self.upstream_requests, self.origin_requests = [], [], []
        self.now, self.wall = [1000.0], [1_700_000_000.0]

        async def origin(reader, writer):
            with contextlib.suppress(asyncio.IncompleteReadError, OSError):
                req_line = (await reader.readuntil(b'\r\n\r\n')).split(b'\r\n', 1)[0].decode('ascii', 'replace')
                self.origin_requests.append(req_line)
                path = req_line.split(' ')[1]
                ctype, body, max_age = {'/css/app.css': (b'text/css', b'/*app*/', 60), '/img/logo.png': (b'image/png', b'PNGDATA', 300)}.get(
                    path, (b'text/css', b'default:' + path.encode(), 60))
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: %s\r\nCache-Control: public, max-age=%d\r\n'
                             b'Content-Length: %d\r\nConnection: close\r\n\r\n' % (ctype, max_age, len(body)) + body)
                await writer.drain()
            await _close(writer)

        self.origin_port = await self._listen(origin)
        self.origin_url = f'http://127.0.0.1:{self.origin_port}'

        async def upstream_proxy(reader, writer):
            with contextlib.suppress(asyncio.IncompleteReadError, OSError):
                first, rest_hdrs = (await reader.readuntil(b'\r\n\r\n')).split(b'\r\n', 1)
                method, target, version = first.decode('ascii', 'replace').split(' ', 2)
                self.upstream_requests.append((method, target))
                if method == 'CONNECT':
                    host, _, port = target.rpartition(':')
                    up_r, up_w = await asyncio.open_connection(host, int(port))
                    writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                    await writer.drain()
                else:
                    up_r, up_w = await asyncio.open_connection('127.0.0.1', self.origin_port)
                    up_w.write(f'{method} /{target[7:].partition("/")[2]} {version}\r\n'.encode('ascii') + rest_hdrs)
                    await up_w.drain()
                return await self._splice(reader, writer, up_r, up_w)
            await _close(writer)

        self.upstream_port = await self._listen(upstream_proxy)
        self.upstream_url = f'http://127.0.0.1:{self.upstream_port}'
        now = time.time()
        (self.home / 'exports').mkdir(exist_ok=True)
        (self.home / 'exports' / 'ranked.json').write_text(json.dumps([{'proxy': self.upstream_url, 'reliability': 1, 'min_target_reliability': 1, 'latency_ms': 50, 'jitter_ms': 1, 'score': 95, 'successes': 3, 'requests': 3, 'checked_at': now, 'valid_until': now + 3600, 'samples': [], 'country': 'DE'}]))

    async def asyncTearDown(self):
        for server in self.servers:
            if (gw := getattr(server, 'gateway', None)) is not None:
                await gw.shutdown(grace=0)
            server.close()
            await server.wait_closed()

    async def _listen(self, handler):
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        self.servers.append(server)
        return server.sockets[0].getsockname()[1]

    async def _splice(self, a_r, a_w, b_r, b_w):
        async def pipe(r, w):
            with contextlib.suppress(OSError, RuntimeError):
                while chunk := await r.read(65536):
                    w.write(chunk); await w.drain()
                if w.can_write_eof(): w.write_eof()

        await asyncio.gather(pipe(a_r, b_w), pipe(b_r, a_w))
        await asyncio.gather(_close(a_w), _close(b_w))

    def _make_cache(self, enabled=True):
        return HttpAssetCache(enabled=enabled, allowed_origins=[self.origin_url], pinned_upstream=self.upstream_url,
                              max_ttl_seconds=600, clock=lambda: self.now[0], wall_clock=lambda: self.wall[0])

    async def _start_gw(self, **options):
        server = await gateway.start(self.home, port=0, **options)
        self.servers.append(server)
        return server.gateway, server.sockets[0].getsockname()[1]

    def _http_req(self, path, method='GET', extra='', url=None, host=None):
        return f'{method} {url or f"{self.origin_url}{path}"} HTTP/1.1\r\nHost: {host or f"127.0.0.1:{self.origin_port}"}\r\n{extra}Connection: close\r\n\r\n'.encode('ascii')

    @contextlib.contextmanager
    def _track_outbound(self, gw_port):
        connects, dns = [], []
        loop = asyncio.get_running_loop()
        orig = (loop.create_connection, socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo, gateway.resolve)

        async def w_create(factory, host=None, port=None, *a, **kw):
            if (host, port) != ('127.0.0.1', gw_port):
                connects.append(('create_connection', host, port))
            return await orig[0](factory, host, port, *a, **kw)

        def w_sock(fn, label):
            return lambda sock, addr: (connects.append((label, addr[0], addr[1])) if sock.family in (socket.AF_INET, socket.AF_INET6) and addr[:2] != ('127.0.0.1', gw_port) else None, fn(sock, addr))[1]

        def w_gai(host, port, *a, **kw):
            if host not in (None, '127.0.0.1', '::1') or port not in (gw_port, str(gw_port), None, 0):
                dns.append(('getaddrinfo', host, port))
            return orig[3](host, port, *a, **kw)

        async def w_res(host, port, *a, **kw):
            dns.append(('gateway.resolve', host, port))
            return await orig[4](host, port, *a, **kw)

        with contextlib.ExitStack() as stack:
            for obj, name, repl in ((loop, 'create_connection', w_create), (socket.socket, 'connect', w_sock(orig[1], 'connect')), (socket.socket, 'connect_ex', w_sock(orig[2], 'connect_ex')), (socket, 'getaddrinfo', w_gai), (gateway, 'resolve', w_res)):
                stack.enter_context(patch.object(obj, name, repl))
            yield connects, dns

    async def test_enter_asset_replay_preconditions_and_normal_traffic(self):
        self.assertIs((await self._start_gw())[0].enter_asset_replay(), False)
        self.assertIs((await self._start_gw(asset_cache=self._make_cache(enabled=False)))[0].enter_asset_replay(), False)
        gw, gw_port = await self._start_gw(asset_cache=self._make_cache())
        for _ in range(2):
            self.assertIn(b'/*app*/', await _raw_via_proxy(gw_port, self._http_req('/css/app.css')))
        self.assertEqual(len(self.upstream_requests), 1)
        socks_ok = b'\x05\x01\x00\x05\x01\x00\x01' + socket.inet_aton('127.0.0.1') + struct.pack('>H', self.origin_port) + b'GET /s.css HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n'
        socks_reply = await _raw_via_proxy(gw_port, socks_ok)
        self.assertTrue(socks_reply.startswith(b'\x05\x00\x05\x00') and b'default:/s.css' in socks_reply)
        r, w = await asyncio.open_connection('127.0.0.1', gw_port)
        w.write(f'CONNECT 127.0.0.1:{self.origin_port} HTTP/1.1\r\n\r\n'.encode())
        self.assertIn(b' 200 ', await r.readuntil(b'\r\n\r\n'))
        self.assertIs(gw.enter_asset_replay(), False)
        w.write(b'GET /tunnel.css HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n')
        self.assertIn(b'default:/tunnel.css', await asyncio.wait_for(r.read(), 3.0))
        await _close(w)
        for _ in range(100):
            if not gw.tasks:
                break
            await asyncio.sleep(.005)
        self.assertIs(gw.enter_asset_replay(), True)

    async def test_replay_hits_refusals_socks5_and_invalidation(self):
        cache = self._make_cache()
        gw, gw_port = await self._start_gw(asset_cache=cache)
        for path in ('/css/app.css', '/img/logo.png'):
            self.assertIn(b'200 OK', await _raw_via_proxy(gw_port, self._http_req(path)))
        self.assertIs(gw.enter_asset_replay(), True)
        self.upstream_requests.clear()
        self.origin_requests.clear()
        def assert_refused(raw, msg):
            self.assertRegex(raw, rb'^HTTP/1\.[01] [45]\d\d\b', msg)
        with self._track_outbound(gw_port) as (connects, dns):
            self.now[0] += 4.0
            hit = await _raw_via_proxy(gw_port, self._http_req('/css/app.css'))
            self.assertTrue(b'200 OK' in hit and b'\r\nAge: 4\r\n' in hit and hit.endswith(b'/*app*/'))
            for req in (self._http_req('/missing.css'), self._http_req('/css/app.css', extra='Authorization: Bearer x\r\n'), self._http_req('/css/app.css', extra='Cookie: a=1\r\n'), self._http_req('/css/app.css', extra='Cache-Control: no-cache\r\n'), self._http_req('/css/app.css', method='POST', extra='Content-Length: 0\r\n'), f'CONNECT 127.0.0.1:{self.origin_port} HTTP/1.1\r\n\r\n'.encode(), b'CONNECT nonexist.invalid:443 HTTP/1.1\r\n\r\n', self._http_req('', url='http://other.invalid/css/app.css', host='other.invalid'), self._http_req('', url=f'http://127.0.0.1:{self.origin_port + 1}/css/app.css', host=f'127.0.0.1:{self.origin_port + 1}')):
                assert_refused(await _raw_via_proxy(gw_port, req), req)
            self.now[0] += 65.0
            assert_refused(await _raw_via_proxy(gw_port, self._http_req('/css/app.css')), 'expired')
            self.assertTrue((await _raw_via_proxy(gw_port, self._http_req('/img/logo.png'))).endswith(b'PNGDATA'))
            for socks_req in (b'\x05\x01\x00\x05\x01\x00\x01' + socket.inet_aton('127.0.0.1') + struct.pack('>H', self.origin_port), b'\x05\x01\x00\x05\x01\x00\x03\x10nonexist.invalid\x00\x50'):
                self.assertEqual(await _raw_via_proxy(gw_port, socks_req), b'\x05\xff')
            cache.invalidate()
            self.assertEqual(cache.snapshot()['entries'], 0)
            assert_refused(await _raw_via_proxy(gw_port, self._http_req('/img/logo.png')), 'invalidated')
        self.assertEqual((self.upstream_requests, self.origin_requests, connects, dns), ([], [], [], []))


if __name__ == '__main__':
    unittest.main()
