"""Tests for hotel Wi-Fi sign-in gate and isolated browser helper (service/sign_in.py)."""
from __future__ import annotations

import asyncio
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from proxy_workbench.gateway import launch_browser
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import sign_in
from proxy_workbench.unblock.service.service import Service


async def _start_server(handler):
    server = await asyncio.start_server(handler, '127.0.0.1', 0)
    port = server.sockets[0].getsockname()[1]
    return server, port


async def _proxy_request(proxy_port: int, raw: bytes) -> bytes:
    reader, writer = await asyncio.open_connection('127.0.0.1', proxy_port)
    try:
        writer.write(raw)
        await writer.drain()
        return await asyncio.wait_for(reader.read(8192), timeout=5.0)
    finally:
        writer.close()


class BlockedHostTests(unittest.TestCase):
    def test_blocks_dangerous_hosts_and_schemes(self):
        for bad in (
            '',
            'localhost',
            'sub.localhost',
            '127.0.0.1',
            '127.1',
            '0177.0.0.1',
            '0x7f.0.0.1',
            '2130706433',
            '0.0.0.0',
            '169.254.169.254',
            '198.18.0.1',
            '198.19.255.254',
            '[::1]',
            '::',
            'fe80::1',
            'fc00::1',
            'fdfe:dcba::1',
            '[::ffff:127.0.0.1]',
            'a' * 256 + '.example.com',
        ):
            self.assertTrue(sign_in.blocked_host(bad), bad)

        for good in ('connectivitycheck.gstatic.com', 'portal.hotel.example', '8.8.8.8'):
            self.assertFalse(sign_in.blocked_host(good), good)

        self.assertTrue(sign_in.blocked_url('file:///etc/passwd'))
        self.assertTrue(sign_in.blocked_url('javascript:alert(1)'))
        self.assertTrue(sign_in.blocked_url('http://127.0.0.1/admin'))
        self.assertFalse(sign_in.blocked_url('https://portal.hotel.example/login'))


class FakeHotelGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_check_and_portal_pass_and_auto_resumes(self):
        logged_in = False
        spy_hits = []
        resumed = []

        # Fake check / portal server
        async def hotel_handler(reader, writer):
            nonlocal logged_in
            head = await reader.readuntil(b'\r\n\r\n')
            first = head.decode('latin-1').split('\r\n', 1)[0]
            path = first.split(' ')[1]
            if path == '/generate_204':
                if logged_in:
                    writer.write(b'HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n')
                else:
                    loc = f'http://portal.fake:{hotel_port}/login'
                    writer.write(f'HTTP/1.1 302 Found\r\nLocation: {loc}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'.encode())
            elif path == '/login':
                body = b'<html>Hotel Sign-In</html>'
                writer.write(
                    b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: '
                    + str(len(body)).encode()
                    + b'\r\nConnection: close\r\n\r\n'
                    + body
                )
            elif path == '/accept':
                logged_in = True
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
            else:
                writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()

        # Independent unrelated external server (must NEVER be reached through gate)
        async def spy_handler(reader, writer):
            spy_hits.append(True)
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 3\r\nConnection: close\r\n\r\nspy')
            await writer.drain()
            writer.close()

        hotel_server, hotel_port = await _start_server(hotel_handler)
        spy_server, spy_port = await _start_server(spy_handler)
        tmp = tempfile.TemporaryDirectory()
        service = Service(Path(tmp.name))
        service.open()
        try:
            async def dial_fake(host, port):
                if host in ('check.fake', 'portal.fake') and port == hotel_port:
                    return await asyncio.open_connection('127.0.0.1', hotel_port)
                if host == 'outside.fake' and port == spy_port:
                    return await asyncio.open_connection('127.0.0.1', spy_port)
                raise OSError('unexpected host')

            sess = sign_in.get_session(service)
            state = await sess.start(
                check_url=f'http://check.fake:{hotel_port}/generate_204',
                poll_seconds=0.1,
                max_seconds=5.0,
                launch_browser=False,
                gate_kwargs=dict(
                    allow_host_filter=lambda h: h in ('check.fake', 'portal.fake', 'outside.fake'),
                    upstream_connect=dial_fake,
                    use_outside=False,
                ),
                on_resume=lambda: resumed.append(True),
            )
            self.assertTrue(state['active'])
            self.assertTrue(state['portal_seen'])
            proxy_port = state['port']

            # 1) Portal page learned from 302 redirect IS allowed
            resp = await _proxy_request(
                proxy_port,
                f'GET http://portal.fake:{hotel_port}/login HTTP/1.1\r\nHost: portal.fake:{hotel_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            self.assertIn(b'200 OK', resp)
            self.assertIn(b'Hotel Sign-In', resp)

            # 2) Unrelated external host MUST be blocked with 403 and spy_hits stays empty
            resp_spy = await _proxy_request(
                proxy_port,
                f'GET http://outside.fake:{spy_port}/secret HTTP/1.1\r\nHost: outside.fake:{spy_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            self.assertIn(b'403 Forbidden', resp_spy)
            self.assertEqual(spy_hits, [])

            # 3) CONNECT to unrelated host MUST be blocked with 403
            resp_conn = await _proxy_request(
                proxy_port,
                f'CONNECT outside.fake:{spy_port} HTTP/1.1\r\nHost: outside.fake:{spy_port}\r\n\r\n'.encode(),
            )
            self.assertIn(b'403 Forbidden', resp_conn)
            self.assertEqual(spy_hits, [])

            # 4) Completing sign-in triggers 204 auto-detection, gate shutdown and VPN resume
            resp_ok = await _proxy_request(
                proxy_port,
                f'GET http://portal.fake:{hotel_port}/accept HTTP/1.1\r\nHost: portal.fake:{hotel_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            self.assertIn(b'200 OK', resp_ok)

            for _ in range(30):
                if sess.state == 'signed_in':
                    break
                await asyncio.sleep(0.05)

            self.assertEqual(sess.state, 'signed_in')
            self.assertFalse(sess.view()['active'])
            self.assertEqual(resumed, [True])
            self.assertEqual(spy_hits, [])
        finally:
            await sign_in.get_session(service).stop()
            service.close()
            hotel_server.close()
            spy_server.close()
            tmp.cleanup()

    async def test_timeout_closes_gate_automatically(self):
        async def never_done(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nhi')
            await writer.drain()
            writer.close()

        server, port = await _start_server(never_done)
        tmp = tempfile.TemporaryDirectory()
        service = Service(Path(tmp.name))
        service.open()
        try:
            async def dial(host, p):
                return await asyncio.open_connection('127.0.0.1', port)

            sess = sign_in.get_session(service)
            await sess.start(
                check_url=f'http://check.fake:{port}/generate_204',
                max_seconds=0.15,
                poll_seconds=0.05,
                launch_browser=False,
                gate_kwargs=dict(
                    allow_host_filter=lambda h: h == 'check.fake',
                    upstream_connect=dial,
                    use_outside=False,
                ),
            )
            for _ in range(25):
                if sess.state == 'timeout':
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(sess.state, 'timeout')
            self.assertFalse(sess.view()['active'])
        finally:
            await sign_in.get_session(service).stop()
            service.close()
            server.close()
            tmp.cleanup()

    async def test_hidden_address_requires_consent(self):
        tmp = tempfile.TemporaryDirectory()
        service = Service(Path(tmp.name))
        service.open()
        try:
            service.save_options({'hide_address': True})
            service.promise.press({'hide_address': True})
            reply = service.act({'action': 'sign_in.start', 'agree': False})
            self.assertFalse(reply['ok'])
            self.assertEqual(reply['code'], 'shows_address')
        finally:
            service.close()
            tmp.cleanup()

    async def test_dial_blocks_dns_rebinding_to_loopback_and_link_local(self):
        gate = sign_in.SignInGate('http://check.example/generate_204')
        loop = asyncio.get_running_loop()
        for ip_addr in ('127.0.0.1', '169.254.169.254', '198.18.0.5', '::1'):
            family = socket.AF_INET6 if ':' in ip_addr else socket.AF_INET
            sockaddr = (ip_addr, 80, 0, 0) if family == socket.AF_INET6 else (ip_addr, 80)
            fake_infos = [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', sockaddr)]
            with patch.object(loop, 'getaddrinfo', return_value=fake_infos):
                with self.assertRaises(OSError) as ctx:
                    await gate._dial('rebind.example', 80)
                self.assertIn('blocked', str(ctx.exception))

    async def test_close_terminates_active_connect_tunnel(self):
        tunnel_closed = asyncio.Event()

        async def hold_open(reader, writer):
            try:
                await reader.read(1024)
            finally:
                tunnel_closed.set()
                writer.close()

        upstream, up_port = await _start_server(hold_open)
        try:
            async def dial_up(_host, _port):
                return await asyncio.open_connection('127.0.0.1', up_port)

            gate = sign_in.SignInGate(
                f'http://check.fake:{up_port}/generate_204',
                allow_host_filter=lambda h: h == 'check.fake',
                upstream_connect=dial_up,
            )
            port = await gate.start()
            client_r, client_w = await asyncio.open_connection('127.0.0.1', port)
            client_w.write(f'CONNECT check.fake:{up_port} HTTP/1.1\r\nHost: check.fake:{up_port}\r\n\r\n'.encode())
            await client_w.drain()
            established = await asyncio.wait_for(client_r.readuntil(b'\r\n\r\n'), timeout=3.0)
            self.assertIn(b'200 Connection Established', established)
            await gate.close()
            await asyncio.wait_for(tunnel_closed.wait(), timeout=3.0)
            tail = await asyncio.wait_for(client_r.read(1024), timeout=3.0)
            self.assertEqual(tail, b'')
            client_w.close()
        finally:
            upstream.close()

    async def test_chunked_post_body_passes_and_bad_cl_rejected(self):
        received = []

        async def echo_post(reader, writer):
            head = await reader.readuntil(b'\r\n\r\n')
            text = head.decode('latin-1')
            length = 0
            for line in text.split('\r\n')[1:]:
                if line.lower().startswith('content-length:'):
                    length = int(line.split(':', 1)[1].strip())
            body = await reader.readexactly(length) if length else b''
            received.append(body)
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
            await writer.drain()
            writer.close()

        upstream, up_port = await _start_server(echo_post)
        try:
            async def dial_up(_host, _port):
                return await asyncio.open_connection('127.0.0.1', up_port)

            gate = sign_in.SignInGate(
                f'http://check.fake:{up_port}/generate_204',
                allow_host_filter=lambda h: h == 'check.fake',
                upstream_connect=dial_up,
            )
            port = await gate.start()
            try:
                raw_chunked = (
                    f'POST http://check.fake:{up_port}/login HTTP/1.1\r\n'
                    f'Host: check.fake:{up_port}\r\n'
                    'Transfer-Encoding: chunked\r\n'
                    'Connection: close\r\n\r\n'
                    '5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n'
                ).encode()
                resp = await _proxy_request(port, raw_chunked)
                self.assertIn(b'200 OK', resp)
                self.assertEqual(received, [b'hello world'])

                bad_cl = (
                    f'POST http://check.fake:{up_port}/login HTTP/1.1\r\n'
                    f'Host: check.fake:{up_port}\r\n'
                    'Content-Length: abc\r\n\r\n'
                ).encode()
                resp_bad = await _proxy_request(port, bad_cl)
                self.assertIn(b'400 Bad Request', resp_bad)
            finally:
                await gate.close()
        finally:
            upstream.close()


class LaunchBrowserIsolatedTests(unittest.TestCase):
    def test_launch_and_cleanup_disposable_profile(self):
        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        captured = {}

        def fake_popen(cmd, **kwargs):
            captured['cmd'] = cmd
            captured['env'] = kwargs.get('env')
            return fake_proc

        with patch.dict(launch_browser.os.environ, {'HTTP_PROXY': 'http://1.2.3.4:8080', 'NO_PROXY': '*'}, clear=False), \
             patch.object(launch_browser.subprocess, 'Popen', side_effect=fake_popen):
            proc, profile = launch_browser.launch_isolated('/usr/bin/chromium', 'http://127.0.0.1:44444', 'http://connectivitycheck.gstatic.com/generate_204')
            profile_path = Path(profile.name)
            self.assertTrue(profile_path.exists())
            self.assertIn('--proxy-server=http://127.0.0.1:44444', captured['cmd'])
            self.assertIn('--proxy-bypass-list=<-loopback>', captured['cmd'])
            self.assertIn('--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', captured['cmd'])
            self.assertIn('--disable-quic', captured['cmd'])
            self.assertIn('--dns-prefetch-disable', captured['cmd'])
            self.assertIn('--incognito', captured['cmd'])
            self.assertNotIn('HTTP_PROXY', captured['env'])
            self.assertNotIn('NO_PROXY', captured['env'])
            launch_browser.close_isolated(proc, profile)
            fake_proc.terminate.assert_called_once()
            self.assertFalse(profile_path.exists())


if __name__ == '__main__':
    unittest.main()
