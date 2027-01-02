"""Tests for the simulated break leak check (service/check.py)."""
from __future__ import annotations

import asyncio
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes.model import CLOSED, Node, UnblockError
from proxy_workbench.unblock.service import check
from proxy_workbench.unblock.service.service import Service


class FakeSession:
    def __init__(self):
        self.reloaded = []
        self.selected = []

    def live(self):
        return ()

    def reload(self, nodes, options):
        self.reloaded.append(nodes)

    def select(self, ident):
        self.selected.append(ident)


class BreakCheckTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.tmp.name))
        self.service.open()

    def tearDown(self):
        self.service.close()
        self.tmp.cleanup()

    def _connect_stub(self, *, device=True, kill_switch=True):
        self.service.connection.session = FakeSession()
        self.service.connection.settings.update(device=device, kill_switch=kill_switch)
        return patch.object(self.service.connection, 'view', return_value=dict(phase='connected', way='server', device=device))

    async def test_requires_warning_confirmation(self):
        with self._connect_stub():
            with self.assertRaises(UnblockError) as ctx:
                await check.run_break_check(self.service, confirm=False)
            self.assertEqual(ctx.exception.code, 'confirmation_required')

    async def test_refuses_when_disconnected(self):
        with self.assertRaises(UnblockError) as ctx:
            await check.run_break_check(self.service, confirm=True)
        self.assertEqual(ctx.exception.code, 'not_running')

    async def test_protected_break_reports_nothing_went_out_and_restores(self):
        events = []

        def fake_break(_service):
            events.append('broken')
            self.assertTrue((self.service.folder / check.BREAK_MARKER).exists())
            return lambda: events.append('restored')

        async def fake_probe():
            events.append('probed')
            return dict(ipv4='closed', ipv6='closed', dns='closed')

        with self._connect_stub(device=True, kill_switch=True):
            result = await check.run_break_check(
                self.service,
                confirm=True,
                duration=0.1,
                break_route=fake_break,
                probe_fn=fake_probe,
            )

        self.assertEqual(events, ['broken', 'probed', 'restored'])
        self.assertEqual(result['status'], 'closed')
        self.assertEqual(result['leaked'], [])
        self.assertEqual(result['fixes'], [])
        self.assertTrue(result['restored'])
        self.assertFalse((self.service.folder / check.BREAK_MARKER).exists())

    async def test_unprotected_break_detects_real_leak_with_counter(self):
        hits = []
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', 0))
        listener.listen(4)
        port = listener.getsockname()[1]

        async def accept_once():
            loop = asyncio.get_running_loop()
            listener.setblocking(False)
            conn, _ = await asyncio.wait_for(loop.sock_accept(listener), timeout=3.0)
            hits.append(True)
            await loop.sock_sendall(conn, b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
            conn.close()

        restored = []
        try:
            server_task = asyncio.create_task(accept_once())
            with self._connect_stub(device=False, kill_switch=False):
                result = await check.run_break_check(
                    self.service,
                    confirm=True,
                    duration=1.0,
                    ipv4_target=('127.0.0.1', port),
                    ipv6_target=('::1', port + 1),  # nothing listens there
                    dns_host='invalid',
                    break_route=lambda _s: (lambda: restored.append(True)),
                )
            await server_task
        finally:
            listener.close()

        self.assertEqual(hits, [True])
        self.assertEqual(result['status'], 'leaked')
        self.assertIn('ipv4', result['leaked'])
        self.assertIn('device', result['fixes'])
        self.assertIn('kill_switch', result['fixes'])
        self.assertEqual(restored, [True])
        self.assertFalse((self.service.folder / check.BREAK_MARKER).exists())

    async def test_restores_after_exception_and_crash_marker(self):
        restored = []

        async def boom():
            raise RuntimeError('simulated crash')

        with self._connect_stub(device=True, kill_switch=True):
            with self.assertRaises(RuntimeError):
                await check.run_break_check(
                    self.service,
                    confirm=True,
                    break_route=lambda _s: (lambda: restored.append(True)),
                    probe_fn=boom,
                )
        self.assertEqual(restored, [True])
        self.assertFalse((self.service.folder / check.BREAK_MARKER).exists())

        # Simulate leftover marker from killed process
        check._write_break_marker(self.service, dict(at=1, was_connected=True, selected='node1234567890ab'))
        status_before = self.service.act({'action': 'check.break_status'})
        self.assertTrue(status_before['pending_recovery'])
        self.service.connection.session = FakeSession()
        self.assertTrue(check.recover_break(self.service))
        self.assertEqual(self.service.connection.session.selected, ['node1234567890ab'])
        self.assertFalse((self.service.folder / check.BREAK_MARKER).exists())

        # check.break_recover action clears marker too.
        check._write_break_marker(self.service, dict(at=1, was_connected=True, selected=None))
        reply = self.service.act({'action': 'check.break_recover'})
        self.assertTrue(reply['ok'])
        self.assertTrue(reply['recovered'])
        self.assertFalse((self.service.folder / check.BREAK_MARKER).exists())

    async def test_real_udp_dns_leak_detection_and_no_global_timeout_mutation(self):
        dns_hits = []
        udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_srv.bind(('127.0.0.1', 0))
        udp_srv.settimeout(3.0)
        udp_port = udp_srv.getsockname()[1]

        def serve_one():
            try:
                query, addr = udp_srv.recvfrom(1500)
                dns_hits.append(query[:2])
                pos = 12
                while pos < len(query) and query[pos] != 0:
                    pos += 1 + query[pos]
                question = query[12:min(len(query), pos + 5)]
                reply = query[:2] + struct.pack('!5H', 0x8180, 1, 1, 0, 0) + question
                reply += b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + b'\x5d\xb8\xd8\x22'
                udp_srv.sendto(reply, addr)
            except OSError:
                pass

        old_global = socket.getdefaulttimeout()
        socket.setdefaulttimeout(17.5)
        t = threading.Thread(target=serve_one, daemon=True)
        t.start()
        try:
            verdict = check._probe_dns_direct('example.com', timeout=1.5, dns_target=('127.0.0.1', udp_port))
            self.assertEqual(socket.getdefaulttimeout(), 17.5)
        finally:
            socket.setdefaulttimeout(old_global)
            udp_srv.close()
            t.join(timeout=2.0)

        self.assertEqual(verdict, 'leaked')
        self.assertEqual(len(dns_hits), 1)

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as closed:
            closed.bind(('127.0.0.1', 0))
            dead_port = closed.getsockname()[1]
        self.assertEqual(check._probe_dns_direct('example.com', timeout=0.3, dns_target=('127.0.0.1', dead_port)), 'closed')

    async def test_default_break_route_reloads_closed_and_restores(self):
        sample_node = Node('One', {'type': 'socks5', 'server': 'example.net', 'port': 1080})
        opts = object()

        class RealStub:
            def __init__(self):
                self.loaded = opts
                self.reloads = []
                self.selected = []

            def live(self):
                return (sample_node,)

            def reload(self, nodes, options):
                self.reloads.append((tuple(n.key for n in nodes), options))

            def select(self, ident):
                self.selected.append(ident)

        stub = RealStub()
        self.service.connection.session = stub
        self.service.private.set(selected='one-id')
        restore = check._default_break_route(self.service)
        self.assertEqual(stub.reloads[0], ((CLOSED.key,), opts))
        restore()
        self.assertEqual(stub.reloads[1], ((sample_node.key,), opts))
        self.assertEqual(stub.selected, ['one-id'])

    def test_recommended_fixes_never_mentions_fake_block_ipv6(self):
        fixes = check._recommended_fixes(['ipv6'], device=True, kill_switch=True)
        self.assertNotIn('block_ipv6', fixes)
        self.assertEqual(fixes, ['ipv6_system'])


if __name__ == '__main__':
    unittest.main()
