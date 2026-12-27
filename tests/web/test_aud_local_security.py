"""Security regression tests for aud-local audit findings."""
from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.desktop import control as desktop_control, profile as desktop_profile, tray as desktop_tray
from proxy_workbench.gateway import server as gateway
from proxy_workbench.gateway.rotation.automatic import Policy, Rotation
from proxy_workbench.web import app as gui
from proxy_workbench.web.api import server as api_server, v1 as apiv1
from proxy_workbench.web.api.v1_http import host_header_name, is_loopback_host
from tests.support import web_support as ws
from tests.support.gateway_support import shutdown, write_export


def _raw_http(port: int, payload: bytes) -> tuple[int, dict[str, str], bytes]:
    with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
        sock.sendall(payload)
        chunks = []
        while part := sock.recv(4096):
            chunks.append(part)
    head, _, body = b''.join(chunks).partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 0
    headers = {}
    for line in lines[1:]:
        key, _, val = line.partition(':')
        headers[key.lower()] = val.strip()
    return status, headers, body


def _start_http(case, server):
    """Shut down and close server resources before earlier TemporaryDirectory cleanups run."""
    case.addCleanup(server.server_close)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    case.addCleanup(lambda: (server.shutdown(), thread.join(timeout=2)))
    return thread


def _row(proxy: str) -> dict:
    now = time.time()
    return dict(
        proxy=proxy, reliability=1, min_target_reliability=1, latency_ms=50, jitter_ms=1, score=90,
        successes=3, requests=3, checked_at=now, valid_until=now + 3600, samples=[], country='DE',
    )


class GatewaySocksSmugglingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.received = []
        self.servers = []

        async def fake_http_upstream(reader, writer):
            try:
                head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2)
                self.received.append(head)
                writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
                await writer.drain()
            except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError):
                pass
            finally:
                await shutdown(writer)

        self.upstream_server = await asyncio.start_server(fake_http_upstream, '127.0.0.1', 0)
        self.servers.append(self.upstream_server)
        self.upstream_port = self.upstream_server.sockets[0].getsockname()[1]
        self.upstream_url = f'http://127.0.0.1:{self.upstream_port}'

        write_export(self.home, [self.upstream_url], country='DE')
        pool = gateway.Pool(self.home)
        pool.refresh()
        self.assertEqual(pool.matching(), [self.upstream_url])
        self.gw = gateway.Gateway(pool, allow_local_without_auth=True, bind=gateway.Bind(host='127.0.0.1', port=0))
        self.gw_server = await asyncio.start_server(self.gw.handle, '127.0.0.1', 0, limit=gateway.MAX_HEAD)
        self.servers.append(self.gw_server)
        self.gw_port = self.gw_server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        await self.gw.shutdown()
        for server in self.servers:
            server.close()
            await server.wait_closed()
        self.temp.cleanup()

    async def _socks5_connect_domain(self, domain: bytes, port: int = 443) -> bytes:
        reader, writer = await asyncio.open_connection('127.0.0.1', self.gw_port)
        try:
            writer.write(b'\x05\x01\x00')
            await writer.drain()
            greeting = await reader.readexactly(2)
            self.assertEqual(greeting, b'\x05\x00')
            writer.write(b'\x05\x01\x00\x03' + bytes([len(domain)]) + domain + struct.pack('>H', port))
            await writer.drain()
            return await reader.readexactly(10)
        finally:
            await shutdown(writer)

    async def test_socks5_atyp3_crlf_smuggling_rejected(self):
        smuggled = b'example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\nGET http://evil.example/ HTTP/1.1\r\nX: '
        reply = await self._socks5_connect_domain(smuggled, 443)
        self.assertEqual(reply[1], 7)
        self.assertEqual(self.received, [])

    async def test_open_tunnel_rejects_injected_host_before_send(self):
        with self.assertRaises(gateway.UpstreamError):
            await gateway.open_tunnel(self.upstream_url, 'example.com:443 HTTP/1.1\r\nX: y', 443)
        self.assertEqual(self.received, [])

    def test_split_target_rejects_crlf_and_userinfo(self):
        for bad in ('example.com\r\nX:1:443', 'user@example.com:443'):
            with self.subTest(target=bad):
                with self.assertRaises(ValueError):
                    gateway.split_target(bad, 443)

    async def test_socks5_valid_domain_still_connects(self):
        reply = await self._socks5_connect_domain(b'example.com', 443)
        self.assertEqual(reply[1], 0)
        self.assertEqual(len(self.received), 1)
        self.assertTrue(self.received[0].startswith(b'CONNECT example.com:443 HTTP/1.1\r\n'))


class GatewayDirectHttpSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        pool = gateway.Pool(self.home)
        self.gw = gateway.Gateway(
            pool,
            allow_local_without_auth=True,
            bind=gateway.Bind(host='127.0.0.1', port=0),
            rotation=Rotation(Policy()),
        )
        self.server = await asyncio.start_server(self.gw.handle, '127.0.0.1', 0, limit=gateway.MAX_HEAD)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        await self.gw.shutdown()
        self.server.close()
        await self.server.wait_closed()
        self.temp.cleanup()

    async def _raw(self, payload: bytes) -> tuple[int, dict[str, str], bytes]:
        reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
        try:
            writer.write(payload)
            await writer.drain()
            raw = await asyncio.wait_for(reader.read(), 3)
        finally:
            await shutdown(writer)
        head, _, body = raw.partition(b'\r\n\r\n')
        lines = head.decode('latin-1').split('\r\n')
        status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 0
        headers = {}
        for line in lines[1:]:
            key, _, val = line.partition(':')
            headers[key.lower()] = val.strip()
        return status, headers, body

    async def test_dns_rebinding_rejected(self):
        for req in (
            b'GET /status HTTP/1.1\r\nHost: evil.example:8899\r\nConnection: close\r\n\r\n',
            b'GET /metrics HTTP/1.1\r\nHost: evil.example:8899\r\nConnection: close\r\n\r\n',
            b'POST /rotate HTTP/1.1\r\nHost: evil.example:8899\r\nContent-Length: 0\r\nConnection: close\r\n\r\n',
        ):
            with self.subTest(req=req.split(b'\r\n', 1)[0]):
                status, _, _ = await self._raw(req)
                self.assertEqual(status, 403)

    async def test_rotate_csrf_headers_rejected(self):
        with mock.patch.object(self.gw.rotation, 'rotate', wraps=self.gw.rotation.rotate) as rotate:
            for extra in (
                b'Origin: https://evil.example\r\nOrigin: harmless\r\n',
                b'Origin: chrome-extension://abcdef\r\n',
                b'Sec-Fetch-Site: cross-site\r\n',
                b'Sec-Fetch-Site: same-origin\r\n',
            ):
                with self.subTest(extra=extra):
                    req = (
                        b'POST /rotate HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n%s'
                        b'Content-Length: 0\r\nConnection: close\r\n\r\n'
                    ) % (self.port, extra)
                    status, _, _ = await self._raw(req)
                    self.assertEqual(status, 403)
            rotate.assert_not_called()

    async def test_status_and_metrics_cross_origin_and_dup_host_rejected(self):
        for path in (b'/status', b'/metrics'):
            for extra in (
                b'Origin: https://evil.example\r\n',
                b'Sec-Fetch-Site: cross-site\r\n',
                b'Host: 127.0.0.1\r\n',
            ):
                with self.subTest(path=path, extra=extra):
                    req = (
                        b'GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n%sConnection: close\r\n\r\n'
                    ) % (path, self.port, extra)
                    status, _, _ = await self._raw(req)
                    self.assertEqual(status, 403)

    async def test_legitimate_direct_requests_succeed_with_security_headers(self):
        for req in (
            (b'GET /status HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n' % self.port),
            b'GET /status HTTP/1.1\r\nConnection: close\r\n\r\n',
            (b'GET /metrics HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n' % self.port),
            b'GET /metrics HTTP/1.1\r\nConnection: close\r\n\r\n',
            (b'POST /rotate HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: 0\r\nConnection: close\r\n\r\n' % self.port),
            b'POST /rotate HTTP/1.1\r\nContent-Length: 0\r\nConnection: close\r\n\r\n',
        ):
            with self.subTest(req=req.split(b'\r\n', 1)[0]):
                status, headers, _ = await self._raw(req)
                self.assertEqual(status, 200)
                self.assertEqual(headers.get('cross-origin-resource-policy'), 'same-origin')
                self.assertEqual(headers.get('x-content-type-options'), 'nosniff')


class TrayTokenTransportTests(unittest.TestCase):
    def test_tray_helper_receives_token_over_stdin_not_argv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = desktop_profile.Layout(
                data=root / 'data', cache=root / 'cache', logs=root / 'logs',
                mode='test', root=root, reason='test',
            )
            layout.data.mkdir()
            layout.logs.mkdir()
            token = 'secret-tray-token-123456'
            tray = desktop_tray.Tray(layout, f'unix://{root}/control.sock', token)
            captured = {}

            class FakeStdin:
                def __init__(self):
                    self.buf = io.BytesIO()
                    self.closed = False

                def write(self, data):
                    self.buf.write(data)
                    return len(data)

                def flush(self):
                    pass

                def close(self):
                    self.closed = True

            class FakeProc:
                pid = 4242
                returncode = 0

                def __init__(self):
                    self.stdin = FakeStdin()

                def poll(self):
                    return 0

            proc = FakeProc()
            if os.name == 'nt':
                # The macOS helper renames an open log. Windows cannot simulate that operation.
                self.enterContext(mock.patch.object(desktop_tray, 'os', mock.Mock(wraps=os, replace=mock.Mock())))

            def fake_popen(argv, **kwargs):
                captured['argv'] = list(argv)
                captured['kwargs'] = kwargs
                return proc

            with mock.patch('proxy_workbench.desktop.host.ensure_tray_helper',
                            return_value=(root / 'proxy-workbench-tray', 'ok')), \
                 mock.patch.object(desktop_tray.subprocess, 'Popen', side_effect=fake_popen):
                tray._bring_up(wait_s=0.1)

            self.assertNotIn(token, captured['argv'])
            self.assertNotIn('--token', captured['argv'])
            self.assertIs(captured['kwargs'].get('stdin'), desktop_tray.subprocess.PIPE)
            self.assertEqual(proc.stdin.buf.getvalue(), (token + '\n').encode('utf-8'))
            self.assertTrue(proc.stdin.closed)
            self.assertIn('FileHandle.standardInput', desktop_tray.TRAY_HELPER_SOURCE)
            self.assertIn('readToken()', desktop_tray.TRAY_HELPER_SOURCE)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class LiveFeedEscapingTests(unittest.TestCase):
    def _extract_fn(self, text: str, name: str) -> str:
        start = text.index(f'function {name}(')
        depth = 0
        opened = False
        for idx in range(start, len(text)):
            ch = text[idx]
            if ch == '{':
                depth += 1
                opened = True
            elif ch == '}':
                depth -= 1
                if opened and depth == 0:
                    return text[start:idx + 1]
        raise AssertionError(f'Function {name} not closed')

    def test_event_line_escapes_untrusted_fields(self):
        src_live = (gui.ROOT.parent / 'frontend/app/live-progress.js').read_text(encoding='utf-8')
        src_rows = (gui.ROOT / 'ui/result-rows.js').read_text(encoding='utf-8')
        src_built = (gui.ROOT / 'ui/app.js').read_text(encoding='utf-8')
        latency_fn = self._extract_fn(src_rows, 'latencyBadge')

        for label, source in (('frontend/app/live-progress.js', src_live), ('proxy_workbench/ui/app.js', src_built)):
            with self.subTest(source=label):
                event_fn = self._extract_fn(source, 'eventLine')
                ws.node_ok("""
const assert = require('node:assert/strict');
const esc = v => String(v ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const t = k => k === 'monitor.job' ? '<job>' : k;
const ms = v => `${v} ms`;
""" + latency_fn + '\n' + event_fn + """
const obs1 = eventLine({type:'item.observation', data:{proxy:'<img src=x onerror=alert(1)>', latency_ms:42}});
assert.match(obs1, /&lt;img/);
assert.doesNotMatch(obs1, /<img|<script|<svg|<b>/i);
assert.match(obs1, /<span class="latency-cell/);

const obs2 = eventLine({type:'item.observation', item_id:'<svg onload=1>', data:{}});
assert.match(obs2, /&lt;svg/);
assert.doesNotMatch(obs2, /<svg/i);

const job = eventLine({type:'job.state', data:{state:'<script>x</script>', exit_code:'<b>1</b>'}});
assert.match(job, /&lt;script&gt;/);
assert.match(job, /&lt;b&gt;1&lt;\\/b&gt;/);
assert.doesNotMatch(job, /<script|<b>/i);
""")


class HostHeaderParsingTests(unittest.TestCase):
    def test_host_header_name_and_is_loopback_host(self):
        bad_hosts = (
            '[127.0.0.1].evil.example',
            '[::1]evil.example',
            '[::1].evil.example',
            '[127.0.0.1]',
            '127.0.0.1:evil',
            'localhost:notaport',
            'localhost:0',
            'localhost:99999',
            '127.0.0.1:8080 extra',
            '127.0.0.1\r\n',
        )
        for bad in bad_hosts:
            with self.subTest(bad=bad):
                self.assertEqual(host_header_name(bad), '')
                self.assertFalse(is_loopback_host(bad))

        valid_hosts = (
            ('127.0.0.1', '127.0.0.1'),
            ('127.0.0.1:8766', '127.0.0.1'),
            ('localhost', 'localhost'),
            ('localhost:8766', 'localhost'),
            ('[::1]', '::1'),
            ('[::1]:8766', '::1'),
            ('::1', '::1'),
        )
        for raw, expected in valid_hosts:
            with self.subTest(valid=raw):
                self.assertEqual(host_header_name(raw), expected)
                self.assertTrue(is_loopback_host(raw))

    def test_servers_reject_malformed_loopback_hosts(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        legacy_server = api_server.make_api_server(data, '127.0.0.1', 0)
        _start_http(self, legacy_server)

        v1_server = apiv1.ApiV1(
            legacy_server.workbench_service,
            api_server.LegacyKeyStore(None, None),
            apiv1.ApiConfig(host='127.0.0.1', port=0),
        ).make_server()
        _start_http(self, v1_server)

        for port, path in ((legacy_server.server_port, '/status'), (v1_server.server_port, '/v1/health')):
            for bad_host in ('[127.0.0.1].evil.example', 'localhost:evil'):
                with self.subTest(port=port, path=path, host=bad_host):
                    status, _, _ = _raw_http(
                        port,
                        f'GET {path} HTTP/1.1\r\nHost: {bad_host}\r\nConnection: close\r\n\r\n'.encode(),
                    )
                    self.assertEqual(status, 403)


class DesktopControlSecurityTests(unittest.TestCase):
    def test_non_ascii_token_does_not_raise_type_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = desktop_profile.Layout(
                data=root / 'data', cache=root / 'cache', logs=root / 'logs',
                mode='test', root=root, reason='test',
            )
            server = desktop_control.ControlServer(layout, lambda req: {'ok': True}, token='ascii-token')
            reply = server.answer(json.dumps({'token': 'секрет'}).encode('utf-8'))
            self.assertEqual(reply, {'ok': False, 'error': 'the control token does not match'})

    def test_windows_control_socket_uses_exclusive_address_not_reuseaddr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = desktop_profile.Layout(
                data=root / 'data', cache=root / 'cache', logs=root / 'logs',
                mode='test', root=root, reason='test',
            )
            server = desktop_control.ControlServer(layout, lambda req: {'ok': True}, platform='win32', token='tok')
            sock_calls = []

            class FakeSocket:
                def setsockopt(self, level, optname, value):
                    sock_calls.append((level, optname, value))

                def bind(self, address):
                    pass

                def getsockname(self):
                    return ('127.0.0.1', 54321)

                def listen(self, backlog):
                    pass

                def settimeout(self, timeout):
                    pass

                def close(self):
                    pass

            class FakeThread:
                def __init__(self, *args, **kwargs):
                    pass

                def start(self):
                    pass

                def join(self, timeout=None):
                    pass

            exclusive_const = getattr(socket, 'SO_EXCLUSIVEADDRUSE', -5)
            with mock.patch.object(desktop_control.socket, 'socket', return_value=FakeSocket()), \
                 mock.patch.object(desktop_control.socket, 'SO_EXCLUSIVEADDRUSE', exclusive_const, create=True), \
                 mock.patch.object(desktop_control.threading, 'Thread', FakeThread):
                addr = server.start()
                self.addCleanup(server.stop)

            self.assertEqual(addr, 'tcp://127.0.0.1:54321')
            self.assertFalse(any(opt == socket.SO_REUSEADDR for _, opt, _ in sock_calls))
            self.assertIn((socket.SOL_SOCKET, exclusive_const, 1), sock_calls)


class EventsHeaderSecurityTests(unittest.TestCase):
    def test_stream_crlf_rejected_and_legacy_sse_sends_corp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = api_server.make_api_server(data, '127.0.0.1', 0)
        _start_http(self, server)
        port = server.server_port

        manager = api_server.key_manager(data)
        self.addCleanup(manager.conn.close)
        issued = manager.bootstrap_admin(local_trusted=True, name='audit', permissions=['jobs.read'])
        auth = f'Authorization: Bearer {issued.secret}\r\n'

        status, headers, body = _raw_http(
            port,
            (
                f'GET /v1/events?stream=system%0d%0aX-Injected:%201 HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{port}\r\n{auth}Connection: close\r\n\r\n'
            ).encode(),
        )
        self.assertEqual(status, 400)
        self.assertNotIn('x-injected', headers)
        self.assertEqual(json.loads(body)['error']['code'], 'E_VALIDATION_FIELD')

        status, headers, _ = _raw_http(
            port,
            (
                f'GET /v1/events?limit=1 HTTP/1.1\r\n'
                f'Host: 127.0.0.1:{port}\r\n{auth}Connection: close\r\n\r\n'
            ).encode(),
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('cross-origin-resource-policy'), 'same-origin')

    def test_server_close_releases_database_before_directory_removal(self):
        opened = []
        real_connect = sqlite3.connect

        def track_connect(database, *args, **kwargs):
            conn = real_connect(database, *args, **kwargs)
            if 'proxies.sqlite3' in str(database):
                opened.append(conn)
            return conn

        def is_open(conn):
            try:
                conn.execute('SELECT 1')
            except sqlite3.ProgrammingError:
                return False
            return True

        def windows_unlink(path):
            if Path(path).name == 'proxies.sqlite3' and any(is_open(conn) for conn in opened):
                raise PermissionError('database file is still open')
            Path(path).unlink()

        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            db_file = data / 'proxies.sqlite3'
            with mock.patch.object(sqlite3, 'connect', side_effect=track_connect):
                server = api_server.make_api_server(data, '127.0.0.1', 0)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    manager = api_server.key_manager(data)
                    try:
                        issued = manager.bootstrap_admin(local_trusted=True, name='cleanup', permissions=['jobs.read'])
                    finally:
                        manager.conn.close()
                    port = server.server_port
                    status, _, _ = _raw_http(port, f'GET /status HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n'.encode())
                    self.assertEqual(status, 200)
                    auth = f'Authorization: Bearer {issued.secret}\r\n'
                    status, _, _ = _raw_http(
                        port,
                        f'GET /v1/events?limit=1 HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{auth}Connection: close\r\n\r\n'.encode(),
                    )
                    self.assertEqual(status, 200)
                    self.assertTrue(any(is_open(conn) for conn in opened))
                    with self.assertRaises(PermissionError):
                        windows_unlink(db_file)
                finally:
                    server.shutdown()
                    thread.join(timeout=2)
                    server.server_close()
            self.assertTrue(opened)
            self.assertFalse(any(is_open(conn) for conn in opened))
            windows_unlink(db_file)


if __name__ == '__main__':
    unittest.main()
