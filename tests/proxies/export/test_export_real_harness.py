"""Loopback protocol checks for the real-program export harness."""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / 'packaging' / 'verify_export_real.py'
spec = importlib.util.spec_from_file_location('verify_export_real', SCRIPT)
real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)
END, HOST, FakeProxy, FakeTarget, request = real.END, real.HOST, real.FakeProxy, real.FakeTarget, real.request


class LoopbackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.target = await self.enterAsyncContext(FakeTarget())
        self.first = await self.enterAsyncContext(FakeProxy('p1'))
        self.second = await self.enterAsyncContext(FakeProxy('p2'))

    async def connect(self):
        reader, writer = await asyncio.wait_for(asyncio.open_connection(HOST, self.first.port), 2)
        self.addCleanup(writer.close)
        return reader, writer

    async def test_forward_direct_and_chain(self):
        for proxy in (self.first, self.second):
            response = await request(proxy.port, self.target)
            self.assertEqual(json.loads(response.split(END)[1]), {'via': proxy.name})
            self.assertEqual(proxy.destinations, [(HOST, self.target.port)])
            self.assertEqual(proxy.connections, 1)
        self.assertEqual(self.target.direct, 0)
        self.assertEqual(self.target.via_proxy, {'p1': 1, 'p2': 1})
        direct = await request(self.target.port, self.target)
        self.assertEqual(json.loads(direct.split(END)[1]), {'via': None})
        self.assertEqual(self.target.direct, 1)
        refused = await request(self.first.port, self.second)
        self.assertIn(b'403 Forbidden', refused)
        self.assertEqual(self.first.chaining_attempts, 1)
        self.assertEqual(self.second.connections, 1)
        self.assertEqual(self.target.requests, 3)

    async def test_socks5_addresses_and_no_auth(self):
        for host, address in [(HOST, b'\x01' + socket.inet_aton(HOST)), ('localhost', b'\x03\x09localhost'),
                              ('::1', b'\x04' + socket.inet_pton(socket.AF_INET6, '::1'))]:
            with self.subTest(host=host):
                async with asyncio.timeout(3):
                    reader, writer = await self.connect()
                    writer.write(b'\x05\x01\x00')
                    self.assertEqual(await reader.readexactly(2), b'\x05\x00')
                    writer.write(b'\x05\x01\x00' + address + struct.pack('!H', self.target.port))
                    self.assertEqual((await reader.readexactly(10))[:2], b'\x05\x00')
                    writer.write(b'GET / HTTP/1.1\r\nHost: localhost' + END)
                    response = await reader.read()
                    self.assertIn(b'200 OK', response)
                    self.assertEqual(json.loads(response.split(END)[1]), {'via': None})
                    self.assertEqual(self.first.destinations[-1], (host, self.target.port))
        self.assertEqual(self.first.connections, 3)
        self.assertEqual(self.target.direct, 3)  # Raw tunnels preserve the bytes, including absent headers.

    async def test_connect_socks4_and_tunnel_chaining(self):
        async with asyncio.timeout(4):
            reader, writer = await self.connect()
            writer.write(f'CONNECT {HOST}:{self.target.port} HTTP/1.1'.encode() + END)
            self.assertIn(b'200 Connection Established', await reader.readuntil(END))
            writer.write(b'GET / HTTP/1.1\r\nHost: localhost' + END)
            self.assertIn(b'200 OK', await reader.read())
            reader, writer = await self.connect()
            writer.write(b'\x04\x01' + struct.pack('!H', self.target.port) + socket.inet_aton(HOST) + b'\0')
            self.assertEqual((await reader.readexactly(8))[:2], b'\x00Z')
            writer.write(b'GET / HTTP/1.1\r\nHost: localhost' + END)
            self.assertIn(b'200 OK', await reader.read())
            reader, writer = await self.connect()
            writer.write(f'CONNECT {HOST}:{self.second.port} HTTP/1.1'.encode() + END)
            self.assertIn(b'403 Forbidden', await reader.read())
            self.assertFalse(await request(self.first.port, self.second, socks=True))
        self.assertEqual(self.first.chaining_attempts, 2)
        self.assertEqual(self.second.connections, 0)
        self.assertEqual(self.target.requests, 2)

    async def test_every_way_of_asking_is_counted_once(self):
        async with FakeProxy('every', tag_http_tunnels=True) as proxy:
            for way in (dict(), dict(tunnel=True), dict(socks=4), dict(socks=5)):
                with self.subTest(way=way):
                    response = await request(proxy.port, self.target, **way)
                    self.assertEqual(json.loads(response.split(END)[1]), {'via': 'every'})
        self.assertEqual(self.target.requests, 4)
        self.assertEqual(self.target.direct, 0)
        # The same questions without a proxy are seen as such, and a proxy that refuses gives no page.
        refused = await request(self.first.port, self.second, tunnel=True)
        self.assertTrue(refused.startswith(b'HTTP/1.1 403'))
        with self.assertRaises(AssertionError):
            await request(self.target.port, self.target)
            real.verify_routes('test', self.target, [proxy])

    async def test_tunnel_probe_tags_only_proxy_traffic(self):
        async with FakeProxy('tunnel', tag_http_tunnels=True) as proxy:
            response = await request(proxy.port, self.target, socks=True)
            self.assertEqual(json.loads(response.split(END)[1]), {'via': 'tunnel'})
            self.assertEqual(self.target.direct, 0)
            await request(self.target.port, self.target)
            self.assertEqual(self.target.direct, 1)


class HarnessCliTests(unittest.TestCase):
    def run_harness(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, timeout=20)

    def test_forms(self):
        result = self.run_harness('--forms')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Surge and Quantumult X: checked by form only (no Linux binary exists).', result.stdout)

    def test_missing_extension_fails_only_in_required_mode(self):
        self.assertEqual(self.run_harness('--zeroomega').returncode, 0)
        result = self.run_harness('--zeroomega', '--require-all')
        self.assertEqual(result.returncode, 1)
        self.assertIn('missing dependency: unpacked ZeroOmega', result.stderr)
