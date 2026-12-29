"""The personal IPv6 prefix proxy: address choice, wire protocols, limits and the server plan.

packaging/native_checks/ipv6_prefix_linux.py checks real source addresses and the installation.
Here the outgoing socket is a loopback one and the chosen source address is recorded.
"""
from __future__ import annotations

import ast
import asyncio
import base64
import contextlib
import errno
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from proxy_workbench.network import ipv6_prefix, ipv6_prefix_server as server
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.unblock.nodes.model import UnblockError


PREFIX = ipaddress.ip_network('2d00:5057:2::/64')       # 2d00::/8 is not allocated to anyone.
SITE6, SITE4 = ipaddress.ip_address('2d00:5057:beef::80'), ipaddress.ip_address('192.31.196.80')
USER, PASSWORD = 'pwb', 'correct-horse-battery'
CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')

# Copied from Linux 6.12, only the interface names and the hardware address are changed.
_ZERO = '0' * 32
IF_INET6 = """00000000000000000000000000000001 01 80 10 80       lo
2d005057000100000000000000000002 02 40 00 82       d0
fe800000000000001c2e1ffffe5a0a11 02 40 20 80       d0
"""
FIB_TRIE = """Local:
  +-- 0.0.0.0/1 2 0 2
     +-- 10.99.0.0/24 2 0 2
        +-- 10.99.0.0/30 2 0 1
           |-- 10.99.0.2
              /32 host LOCAL
           |-- 10.99.0.3
              /32 host LOCAL
        |-- 10.99.0.255
           /32 link BROADCAST
        |-- 127.0.0.1
           /32 host LOCAL
"""
IPV6_ROUTE = f"""2d005057000200000000000000000000 30 {_ZERO} 00 {_ZERO} 00000400 00000002 00000000 80000001       lo
2d005057000100000000000000000000 40 {_ZERO} 00 {_ZERO} 00000100 00000001 00000000 00000001       d0
{_ZERO} 00 {_ZERO} 00 2d005057000100000000000000000001 00000400 00000001 00000000 00000003       d0
2d005057000900000000000000000000 40 {_ZERO} 00 {_ZERO} 00000000 00000002 00000000 80200001       d0
"""


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def fake_host(own=(), routed=True):
    known = {ipaddress.ip_address(item) for item in own}
    return mock.Mock(own=known.__contains__, reserved=known.__contains__, routed=lambda prefix: routed)


class AddressTest(unittest.TestCase):
    def test_a_new_connection_gets_a_new_address_of_the_prefix(self):
        for text in ('2d00:5057:2::/48', '2d00:5057:2:100::/56', '2d00:5057:2::/64'):
            prefix = ipaddress.ip_network(text)
            picked = [server.Addresses(prefix).pick() for _ in range(50)]
            self.assertEqual(len(set(picked)), 50)
            self.assertTrue(all(address in prefix for address in picked))
            if prefix.prefixlen < 64:           # The subnet part is random too.
                self.assertGreater(len({int(address) >> 64 for address in picked}), 20)

    def test_a_session_holds_its_address_until_its_lifetime_ends_and_zero_never_ends(self):
        clock = Clock()
        choice = server.Addresses(PREFIX, ttl=60, clock=clock)
        one, short = choice.pick('one'), choice.pick('short', 5)
        self.assertNotEqual(one, short)
        clock.now += 4.9
        self.assertEqual((choice.pick('one'), choice.pick('short', 5)), (one, short))
        clock.now += 0.2
        self.assertEqual(choice.pick('one'), one)
        self.assertNotEqual(choice.pick('short', 5), short)
        clock.now += 55                         # Use did not extend it.
        self.assertNotEqual(choice.pick('one'), one)
        endless = server.Addresses(PREFIX, 'session', ttl=0, clock=clock)
        first = endless.pick()
        clock.now += 10 ** 9
        self.assertEqual(endless.pick(), first)

    def test_rotation_repeats_its_ring_and_replaces_only_expired_slots(self):
        clock = Clock()
        choice = server.Addresses(PREFIX, 'rotate', size=3, ttl=10, clock=clock)
        ring = [choice.pick(), choice.pick()]
        clock.now += 6
        ring.append(choice.pick())
        self.assertEqual(len(set(ring)), 3)
        self.assertEqual([choice.pick() for _ in range(3)], ring)
        clock.now += 5
        second = [choice.pick() for _ in range(3)]
        self.assertFalse(set(second[:2]) & set(ring))
        self.assertEqual(second[2], ring[2])

    def test_reserved_and_anycast_addresses_are_never_used(self):
        gateway, own, excluded = 1, 2, 0x5000
        guarded = server.Addresses(PREFIX, exclude=[ipaddress.ip_network('2d00:5057:2::5000/120')],
                                   reserved=lambda address: int(address) & 0xffff in (gateway, own))
        for choice, offsets in (
                (guarded, (0, gateway, own, excluded, excluded + 255, 0xfdffffffffffff80, 0xffffffffffffffff, 0x77)),
                (server.Addresses(ipaddress.ip_network('2d00::/48')), (1 << 64, 0x77)),
                (server.Addresses(ipaddress.ip_network('2d00::ab:0/112')), (0, 0x77))):
            with mock.patch.object(server.secrets, 'randbits', side_effect=offsets) as bits:
                self.assertEqual(choice.pick(), choice.prefix.network_address + 0x77)
                self.assertEqual({call.args for call in bits.call_args_list}, {(128 - choice.prefix.prefixlen,)})

    def test_an_exhausted_prefix_is_an_error_and_does_not_break_the_ring(self):
        closed = [True]
        choice = server.Addresses(ipaddress.ip_network('2d00:5057:2::ab00/120'), 'rotate', size=2,
                                  reserved=lambda address: closed[0])
        self.assertRaisesRegex(server.Refused, 'source_unavailable', choice.pick)
        closed[0] = False
        self.assertNotEqual(choice.pick(), choice.pick())

    def test_the_oldest_session_leaves_first_and_a_small_prefix_keeps_room(self):
        choice = server.Addresses(PREFIX, max_sessions=2)
        a, b = choice.pick('a'), choice.pick('b')
        choice.pick('a')
        choice.pick('c')
        self.assertEqual(choice.pick('a'), a)
        self.assertNotEqual(choice.pick('b'), b)
        self.assertEqual(len(choice.sessions), 2)
        self.assertEqual(server.Addresses(ipaddress.ip_network('2d00::ab00/120')).max_sessions, 64)


class LoginTest(unittest.TestCase):
    def test_a_login_selects_a_session_and_its_lifetime(self):
        self.assertEqual(server.read_login('pwb', 'pwb'), (None, None))
        self.assertEqual(server.read_login('pwb-session-XYZ', 'pwb'), ('XYZ', None))
        self.assertEqual(server.read_login('pwb-session-XYZ-ttl-60', 'pwb'), ('XYZ', 60))
        self.assertEqual(server.read_login('my-name-session-a', 'my-name'), ('a', None))
        for bad in ('pw', 'pwbx', 'pwb-session-', 'pwb-session-a b', 'pwb-session-a-ttl-0', 'pwb-session-a-ttl-',
                    'pwb-session-a-ttl-9999999', 'xpwb-session-a', 'pwb-session-' + 'a' * 65, ''):
            self.assertIsNone(server.read_login(bad, 'pwb'), bad)
        self.assertEqual(server.login('pwb'), 'pwb')
        self.assertEqual(server.login('pwb', 'shop_1', 90), 'pwb-session-shop_1-ttl-90')
        for session, ttl in (('a b', None), ('', None), (None, 5), ('a', 0), ('a', '5')):
            self.assertRaises(ValueError, server.login, 'pwb', session, ttl)

    def test_repeated_wrong_passwords_pause_the_network_but_not_a_tunnel(self):
        clock = Clock()
        guard = server.Guard(limit=3, window=60, size=2, clock=clock)
        for _ in range(3):
            self.assertFalse(guard.locked('2d00:1::1'))
            for peer in ('2d00:1::1', '127.0.0.1', '::ffff:127.0.0.1'):
                guard.failed(peer)
        self.assertTrue(guard.locked('2d00:1::ffff'))           # The same /64.
        self.assertFalse(guard.locked('2d00:1:0:1::1'))
        self.assertFalse(guard.locked('127.0.0.1') or guard.locked('::ffff:127.0.0.1'))
        clock.now += 60
        self.assertFalse(guard.locked('2d00:1::1'))
        self.assertEqual([guard.failed(peer) for peer in ('1.1.1.1', '1.1.1.2', '1.1.1.3')], [None] * 3)
        self.assertEqual(len(guard.failures), 2)


class NetworkRulesTest(unittest.TestCase):
    def test_only_the_public_internet_is_reachable(self):
        for text in ('::1', '::', 'fe80::1', 'fd00:ec2::254', 'ff02::1', '::ffff:10.0.0.1', '::ffff:8.8.8.8',
                     '64:ff9b::a00:1', '2002:a00:1::1', '2001::1', '2001:db8::1', '10.1.2.3', '100.64.0.1',
                     '127.0.0.1', '169.254.169.254', '172.31.0.1', '192.168.1.1', '224.0.0.1', '255.255.255.255',
                     '0.0.0.0'):
            self.assertFalse(server.public(ipaddress.ip_address(text)), text)
        for text in ('2a00:1450:4001::1', '2001:4860:4860::8888', '2606:4700::1111', '8.8.8.8', '172.32.0.1'):
            self.assertTrue(server.public(ipaddress.ip_address(text)), text)

    def test_the_kernel_tables_name_own_addresses_gateways_and_the_route(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (('if_inet6', IF_INET6), ('fib_trie', FIB_TRIE), ('ipv6_route', IPV6_ROUTE)):
                Path(folder, name).write_text(text, encoding='ascii')
            clock = Clock()
            host = server.Host(folder, clock=clock)
            for own in ('::1', '2d00:5057:1::2', 'fe80::1c2e:1fff:fe5a:a11', '10.99.0.2', '10.99.0.3', '127.0.0.1'):
                self.assertTrue(host.own(ipaddress.ip_address(own)), own)
            gateway = ipaddress.ip_address('2d00:5057:1::1')
            self.assertFalse(host.own(gateway))
            self.assertTrue(host.reserved(gateway))
            self.assertFalse(host.own(ipaddress.ip_address('10.99.0.255')))
            self.assertTrue(host.routed(ipaddress.ip_network('2d00:5057:2::/48')))
            self.assertTrue(host.routed(ipaddress.ip_network('2d00:5057:2:8000::/65')))
            self.assertFalse(host.routed(ipaddress.ip_network('2d00:5057::/40')))
            self.assertFalse(host.routed(ipaddress.ip_network('2d00:5057:1::/64')))     # On-link, not local.
            self.assertFalse(host.routed(ipaddress.ip_network('2d00:5057:9::/64')))     # Another interface.
            # A changed table is read after the refresh period. A broken one closes the server.
            Path(folder, 'if_inet6').write_text('', encoding='ascii')
            self.assertTrue(host.own(ipaddress.ip_address('2d00:5057:1::2')))
            clock.now += 31
            self.assertFalse(host.own(ipaddress.ip_address('2d00:5057:1::2')))
            Path(folder, 'fib_trie').unlink()
            clock.now += 31
            self.assertRaisesRegex(server.StartError, 'host_unreadable', host.own, gateway)


class SourceSocketTest(unittest.TestCase):
    NEW, OLD = mock.call.setsockopt(socket.IPPROTO_IPV6, 78, 1), mock.call.setsockopt(socket.IPPROTO_IP, 15, 1)
    BIND = mock.call.bind(('2d00:5057:2::77', 0))

    def outgoing(self, address, source, refuse=()):
        """(family, calls of the socket in order, refusal)."""
        fake, code = mock.Mock(), None
        for name in ('setsockopt', 'bind'):
            def answer(*args, call=getattr(mock.call, name)):
                if call(*args) in refuse:
                    raise OSError(errno.ENOPROTOOPT, 'no')
            getattr(fake, name).side_effect = answer
        with mock.patch.object(server.socket, 'socket', return_value=fake) as factory:
            try:
                self.assertIs(server.outgoing(address, source), fake)
            except server.Refused as refusal:
                code = refusal.code
        return factory.call_args.args[0], fake.mock_calls, code

    def test_freebind_comes_before_the_bind_and_a_failed_bind_closes_the_socket(self):
        source = ipaddress.ip_address('2d00:5057:2::77')
        family, calls, code = self.outgoing(SITE6, source)
        self.assertEqual((family, code, calls[0], calls[-2:]),
                         (socket.AF_INET6, None, mock.call.setblocking(False), [self.NEW, self.BIND]))
        _, calls, code = self.outgoing(SITE6, source, refuse=[self.NEW])
        self.assertEqual((code, calls[-3:]), (None, [self.NEW, self.OLD, self.BIND]))
        _, calls, code = self.outgoing(SITE6, source, refuse=[self.BIND])
        self.assertEqual((code, calls[-1]), ('source_unavailable', mock.call.close()))
        family, calls, code = self.outgoing(SITE4, None)        # IPv4 leaves from the ordinary address.
        self.assertEqual((family, code), (socket.AF_INET, None))
        self.assertFalse([call for call in calls if call[0] == 'bind' or call in (self.NEW, self.OLD)])

    def test_a_server_without_free_descriptors_answers_busy(self):
        with mock.patch.object(server.socket, 'socket', side_effect=OSError(errno.EMFILE, 'no')), \
                self.assertRaises(server.Refused) as caught:
            server.outgoing(SITE4, None)
        self.assertEqual(caught.exception.code, 'busy')


async def echo(reader, writer):
    """Echo, and one last line only after the end of the client's data."""
    with contextlib.suppress(OSError):
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
        writer.write(b'end')
        await writer.drain()
    writer.close()


def socks_login(login=USER, password=PASSWORD):
    return b'\x01' + bytes([len(login)]) + login.encode() + bytes([len(password)]) + password.encode()


def socks_target(host, port=443, command=1):
    try:
        address = ipaddress.ip_address(host)
        body = (b'\x01' if address.version == 4 else b'\x04') + address.packed
    except ValueError:
        body = b'\x03' + bytes([len(host)]) + host.encode()
    return bytes((5, command, 0)) + body + port.to_bytes(2, 'big')


def connect_head(target='site.example:443', login=USER, password=PASSWORD, method='CONNECT'):
    token = base64.b64encode(f'{login}:{password}'.encode()).decode()
    return f'{method} {target} HTTP/1.1\r\nHost: {target}\r\nProxy-Authorization: Basic {token}\r\n\r\n'.encode()


class WireTest(unittest.IsolatedAsyncioTestCase):
    """Bytes on real loopback sockets. Names resolve to `self.names`, dials go to the echo server."""

    async def asyncSetUp(self):
        site = '2d00:5057:beef::80'
        self.names = {'site.example': [site], 'old.example': ['192.31.196.80'], 'mixed.example': ['fd00::1', site],
                      'both.example': ['192.31.196.80', site], 'home.example': ['192.168.1.1', 'fd00::1']}
        self.dialled, self.listeners = [], []
        self.echo = await self.listen(echo)
        self.failures, self.sockets, self.send_buffer = [], [], None

        def outgoing(address, source):
            self.dialled.append((str(address), source))
            sock = socket.socket()
            sock.setblocking(False)
            if self.send_buffer:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, self.send_buffer)
            self.sockets.append(sock)
            return sock

        loop, self.crashes = asyncio.get_running_loop(), []
        loop.set_exception_handler(lambda _, context: self.crashes.append(context.get('exception') or context))
        real_connect = loop.sock_connect

        async def sock_connect(sock, address):
            if sock not in self.sockets:        # The test client.
                return await real_connect(sock, address)
            if self.failures:
                failure = self.failures.pop(0)
                if failure is None:
                    await asyncio.sleep(30)
                raise failure
            await real_connect(sock, ('127.0.0.1', self.echo))

        async def getaddrinfo(host, port, **options):
            if host not in self.names:
                raise socket.gaierror(socket.EAI_NONAME, 'unknown')
            return [(0, 0, 0, '', (address, port)) for address in self.names[host]]

        for target, name, value in ((server, 'outgoing', outgoing), (loop, 'sock_connect', sock_connect),
                                    (loop, 'getaddrinfo', getaddrinfo)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    async def asyncTearDown(self):
        for listener in self.listeners:
            listener.close()
        await self.proxy.stop()
        # A refused TLS handshake is an OSError. Anything else is a handler that broke.
        self.assertEqual([crash for crash in self.crashes if not isinstance(crash, OSError)], [])

    async def listen(self, handler, **options):
        listener = await asyncio.start_server(handler, '127.0.0.1', 0, **options)
        self.listeners.append(listener)
        return listener.sockets[0].getsockname()[1]

    async def start(self, *, mode='random', own=(), context=None, **options):
        options = dict(dict(fail_delay=0, handshake_timeout=5, connect_timeout=5, idle_timeout=5), **options)
        self.proxy = server.Server(server.Addresses(PREFIX, mode), USER, PASSWORD, host=fake_host(own), **options)
        self.port = await self.listen(self.proxy.handle, limit=server.MAX_HEADERS, ssl=context)

    async def client(self):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
        self.addCleanup(writer.close)
        return reader, writer

    async def socks(self, host='site.example', port=443, login=USER, command=1):
        """The code and bound bytes of a complete SOCKS5 request."""
        reader, writer = await self.client()
        writer.write(b'\x05\x02\x00\x02')
        self.assertEqual(await reader.readexactly(2), b'\x05\x02')
        writer.write(socks_login(login))
        self.assertEqual(await reader.readexactly(2), b'\x01\x00')
        writer.write(socks_target(host, port, command))
        head = await reader.readexactly(4)
        self.assertEqual((head[0], head[2]), (5, 0))
        await reader.readexactly((4 if head[3] == 1 else 16) + 2)
        return head[1], reader, writer

    async def until(self, condition):
        for _ in range(500):
            if condition():
                return
            await asyncio.sleep(0.01)
        self.fail('the state did not change')

    async def exchange(self, data):
        reader, writer = await self.client()
        writer.write(data)
        return await asyncio.wait_for(reader.read(), 5)

    async def assert_closed(self, reader):
        with contextlib.suppress(ConnectionError):
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')

    async def http(self, data):
        reader, writer = await self.client()
        writer.write(data)
        head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)
        return head.decode(), reader, writer

    async def test_socks_moves_every_byte_and_keeps_a_half_closed_direction(self):
        await self.start()
        code, reader, writer = await self.socks()
        body = os.urandom(700_000)
        writer.write(body)
        writer.write_eof()
        self.assertEqual((code, await reader.read()), (0, body + b'end'))
        (address, source), = self.dialled
        self.assertTrue(address == '2d00:5057:beef::80' and source in PREFIX)

    async def test_the_socks_dialogue_survives_single_bytes_and_early_data(self):
        await self.start()
        reader, writer = await self.client()
        for byte in b'\x05\x01\x02' + socks_login():
            writer.write(bytes([byte]))
            await writer.drain()
            await asyncio.sleep(0)
        writer.write(socks_target('site.example') + b'early')
        # The test socket is IPv4, so is the address in the reply.
        self.assertEqual(await reader.readexactly(8), b'\x05\x02\x01\x00\x05\x00\x00\x01')
        await reader.readexactly(6)
        self.assertEqual(await reader.readexactly(5), b'early')

    async def test_http_connect_passes_early_data(self):
        await self.start()
        head, reader, writer = await self.http(connect_head() + b'\x16\x03\x01')
        self.assertEqual(head, 'HTTP/1.1 200 Connection established\r\n\r\n')
        writer.write_eof()
        self.assertEqual(await reader.read(), b'\x16\x03\x01end')
        head, *_ = await self.http(connect_head('[2d00:5057:beef::81]:8443'))
        self.assertIn(' 200 ', head)
        self.assertEqual(self.dialled[-1][0], '2d00:5057:beef::81')

    async def test_a_session_login_holds_the_address_and_a_plain_login_does_not(self):
        await self.start()
        for login in (USER, USER, 'pwb-session-a', 'pwb-session-b', 'pwb-session-a'):
            self.assertEqual((await self.socks(login=login))[0], 0)
        head, *_ = await self.http(connect_head(login='pwb-session-a-ttl-60'))
        self.assertIn(' 200 ', head)
        plain, again, a, b, a2, a3 = [source for _, source in self.dialled]
        self.assertEqual(a, a2)
        self.assertEqual(a, a3)
        self.assertEqual(len({plain, again, a, b}), 4)

    async def test_nothing_is_dialled_without_the_password(self):
        await self.start()
        self.assertEqual(await self.exchange(b'\x05\x01\x00'), b'\x05\xff')
        for login, password in ((USER, 'wrong-password-1'), ('other', PASSWORD), ('pwb-session-', PASSWORD),
                                ('pwb-other-a', PASSWORD)):
            answer = await self.exchange(b'\x05\x01\x02' + socks_login(login, password) + socks_target('site.example'))
            self.assertEqual(answer, b'\x05\x02\x01\x01')
            head, reader, _ = await self.http(connect_head(login=login, password=password))
            self.assertIn(' 407 ', head)
            self.assertIn('Proxy-Authenticate: Basic', head)
            self.assertEqual(await reader.read(), b'')
        for raw in (b'CONNECT site.example:443 HTTP/1.1\r\n\r\n',
                    b'CONNECT site.example:443 HTTP/1.1\r\nProxy-Authorization: Basic !!!\r\n\r\n',
                    b'GET http://site.example/ HTTP/1.1\r\nAuthorization: Basic cHdiOng=\r\n\r\n'):
            self.assertIn(' 407 ', (await self.http(raw))[0])
        self.assertEqual(self.dialled, [])

    async def test_repeated_wrong_passwords_close_the_door(self):
        await self.start()
        with mock.patch.object(server.Guard, '_key', staticmethod(lambda peer: peer)):
            for _ in range(self.proxy.guard.limit):
                self.assertIn(' 407 ', (await self.http(connect_head(password='wrong-password-1')))[0])
            with contextlib.suppress(ConnectionError):
                self.assertEqual(await self.exchange(connect_head()), b'')
        self.assertEqual(self.dialled, [])

    async def test_private_and_own_targets_are_refused(self):
        await self.start(own=['2d00:5057:1::2', '192.31.196.9'], ipv4='direct')
        for host in ('home.example', '127.0.0.1', '::1', '169.254.169.254', '2d00:5057:1::2', '192.31.196.9',
                     '2d00:5057:2::1234'):
            self.assertEqual((await self.socks(host))[0], 2, host)
        head, *_ = await self.http(connect_head('home.example:80'))
        self.assertIn(' 403 Forbidden\r\nX-Proxy-Error: blocked\r\n', head)
        self.assertEqual(self.dialled, [])
        # A private record beside a public one is skipped, the public one is used.
        self.assertEqual((await self.socks('mixed.example'))[0], 0)
        self.assertEqual([address for address, _ in self.dialled], ['2d00:5057:beef::80'])

    async def test_ipv4_needs_permission_and_never_replaces_ipv6(self):
        await self.start()
        for host in ('old.example', '192.31.196.80'):
            self.assertEqual((await self.socks(host))[0], 8)
        self.assertEqual((await self.socks('both.example'))[0], 0)
        self.assertEqual([address for address, _ in self.dialled], ['2d00:5057:beef::80'])
        self.proxy.ipv4 = 'direct'
        self.assertEqual((await self.socks('old.example'))[0], 0)
        self.failures = [ConnectionRefusedError(errno.ECONNREFUSED, 'no')]
        self.assertEqual((await self.socks('both.example'))[0], 5)
        self.assertEqual(self.dialled[1], ('192.31.196.80', None))
        self.assertEqual([address for address, _ in self.dialled[2:]], ['2d00:5057:beef::80'])

    async def test_failures_have_their_own_codes(self):
        await self.start()
        self.assertEqual((await self.socks('unknown.example'))[0], 4)
        self.assertEqual((await self.socks(command=3))[0], 7)
        self.assertEqual((await self.socks(port=0))[0], 1)
        for failure, code, status in ((ConnectionRefusedError(errno.ECONNREFUSED, 'no'), 5, 502),
                                      (OSError(errno.ENETUNREACH, 'no'), 4, 502), (None, 6, 504)):
            self.proxy.connect_timeout = 5 if failure else 0.1
            self.failures = [failure]
            self.assertEqual((await self.socks())[0], code)
            self.failures = [failure]
            self.assertIn(f' {status} ', (await self.http(connect_head()))[0])
        for raw, status in ((connect_head(method='GET'), 405), (connect_head('site.example'), 400),
                            (connect_head('bad host:443'), 400), (connect_head('site.example:70000'), 400),
                            (connect_head('a/b:443'), 400)):
            self.assertIn(f' {status} ', (await self.http(raw))[0])

    async def test_the_next_address_of_a_site_is_tried_from_the_same_source(self):
        self.names['two.example'] = ['2d00:5057:beef::1', '2d00:5057:beef::2']
        await self.start()
        self.failures = [OSError(errno.EHOSTUNREACH, 'no')]
        self.assertEqual((await self.socks('two.example'))[0], 0)
        self.assertEqual([address for address, _ in self.dialled], ['2d00:5057:beef::1', '2d00:5057:beef::2'])
        self.assertEqual(len({source for _, source in self.dialled}), 1)
        self.assertEqual(self.sockets[0].fileno(), -1)      # The failed socket is closed.

    async def test_a_silent_address_leaves_time_for_the_next_one(self):
        self.names['two.example'] = ['2d00:5057:beef::1', '2d00:5057:beef::2']
        await self.start(connect_timeout=1)
        self.failures = [None]
        self.assertEqual((await self.socks('two.example'))[0], 0)
        self.assertEqual([address for address, _ in self.dialled], ['2d00:5057:beef::1', '2d00:5057:beef::2'])
        self.assertEqual(self.sockets[0].fileno(), -1)

    async def test_connection_limit_is_released_when_a_transfer_ends(self):
        await self.start(max_connections=1)
        _, reader, writer = await self.socks()
        self.assertEqual((await self.socks())[0], 1)
        self.assertIn(' 503 ', (await self.http(connect_head()))[0])
        writer.write_eof()
        self.assertEqual(await reader.read(), b'end')
        writer.close()
        await self.until(lambda: not self.proxy.active)
        self.assertEqual((await self.socks())[0], 0)

    async def test_silent_and_idle_connections_are_closed(self):
        await self.start(handshake_timeout=0.1, idle_timeout=1)
        reader, writer = await self.client()
        writer.write(b'\x05')
        await self.assert_closed(reader)
        await self.until(lambda: not self.proxy.pending)
        self.proxy.handshake_timeout = 5
        _, reader, writer = await self.socks()
        for _ in range(8):                      # Traffic keeps it open longer than one idle period.
            await asyncio.sleep(0.15)
            writer.write(b'x')
            self.assertEqual(await reader.readexactly(1), b'x')
        await self.assert_closed(reader)
        await self.until(lambda: not self.proxy.active)

    async def test_too_many_unfinished_logins_are_dropped(self):
        await self.start(max_connections=1)
        held = [await self.client() for _ in range(self.proxy.max_pending)]
        await self.until(lambda: self.proxy.pending == self.proxy.max_pending)
        await self.assert_closed((await self.client())[0])
        held[0][1].write(b'\x05\x01\x02')
        self.assertEqual(await held[0][0].readexactly(2), b'\x05\x02')

    async def test_stop_ends_open_transfers(self):
        await self.start()
        _, reader, _ = await self.socks()
        await asyncio.wait_for(self.proxy.stop(), 5)
        await self.assert_closed(reader)
        self.assertEqual((self.proxy.active, self.proxy.tasks), (0, set()))

    async def stuck(self):
        """A transfer to a site that never reads, with bytes that cannot be delivered."""
        async def silent(reader, writer):
            self.addCleanup(writer.transport.abort)
            await asyncio.sleep(30)

        self.echo, self.send_buffer = await self.listen(silent), 65536
        self.listeners[-1].sockets[0].setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
        relay, outgoing = self.proxy._relay, []

        async def watched(client, target):
            outgoing.append(target[1].transport)
            await relay(client, target)

        self.proxy._relay = watched
        _, reader, writer = await self.socks()
        writer.write(bytes(8_000_000))
        await self.until(lambda: outgoing)
        sizes = [0]
        while not sizes[-1] or len(set(sizes[-8:])) > 1:    # Until the kernel takes nothing more.
            await asyncio.sleep(0.05)
            sizes.append(outgoing[0].get_write_buffer_size())
        self.assertEqual((self.proxy.active, self.sockets[0].fileno() >= 0), (1, True))
        return reader

    async def test_a_site_that_stopped_reading_does_not_keep_its_socket(self):
        await self.start(idle_timeout=1)
        close, looked = self.proxy._close, asyncio.Event()

        async def held(writer):                             # However slow the computer is, the look below comes first.
            if writer.get_extra_info('peername')[1] == self.echo:
                await looked.wait()
            await close(writer)

        self.proxy._close = held
        with mock.patch.object(server, 'CLOSE_TIMEOUT', .5):
            reader = await self.stuck()
            await self.assert_closed(reader)                # The client does not wait for the site.
            self.assertEqual((self.proxy.active, self.sockets[0].fileno() >= 0), (1, True))
            looked.set()
            await self.until(lambda: not self.proxy.active)
            await self.until(lambda: self.sockets[0].fileno() < 0)

    async def test_stop_does_not_wait_for_a_stuck_site(self):
        await self.start()
        await self.stuck()
        with mock.patch.object(asyncio, 'wait', wraps=asyncio.wait) as rounds:
            await asyncio.wait_for(self.proxy.stop(), 5)
        self.assertEqual(rounds.call_count, 1)              # The first cancellation was enough.
        await self.until(lambda: self.sockets[0].fileno() < 0)

    async def test_closing_delivers_the_last_bytes_to_a_slow_client_and_drops_a_stuck_one(self):
        await self.start()
        accepted = asyncio.Queue()
        port = await self.listen(lambda reader, writer: accepted.put_nowait(writer))
        body = os.urandom(1_000_000) * 12
        for timeout, reads in ((10, True), (0.1, False)):
            with mock.patch.object(server, 'CLOSE_TIMEOUT', timeout), \
                    socket.create_connection(('127.0.0.1', port)) as slow:
                writer = await accepted.get()
                # Windows copies one write whole, whatever the size of the send buffer, and calls it sent
                # (KB 214397). Only without that buffer a write there waits for the client, as elsewhere.
                writer.get_extra_info('socket').setsockopt(
                    socket.SOL_SOCKET, socket.SO_SNDBUF, 0 if os.name == 'nt' else 65536)
                writer.write(body)
                closing = asyncio.ensure_future(self.proxy._close(writer))
                await asyncio.sleep(0.05)
                self.assertFalse(closing.done())
                if reads:
                    with slow.makefile('rb') as stream:
                        self.assertEqual(await asyncio.get_running_loop().run_in_executor(None, stream.read), body)
                await asyncio.wait_for(closing, 5)
                await self.until(lambda: writer.get_extra_info('socket').fileno() < 0)
                server._abort(writer)                       # Python 3.9 to 3.13 raise here by themselves.

    async def test_an_oversized_header_ends_the_connection(self):
        await self.start()
        with contextlib.suppress(ConnectionError):
            head = b'CONNECT site.example:443 HTTP/1.1\r\nX: ' + b'a' * (server.MAX_HEADERS * 3)
            self.assertEqual(await self.exchange(head), b'')
        self.assertEqual(self.dialled, [])

    @unittest.skipUnless(shutil.which('openssl') and os.name == 'posix', 'openssl and a POSIX shell')
    async def test_tls_listener_with_the_plan_command_and_a_pinned_client(self):
        with tempfile.TemporaryDirectory() as folder:
            context, digest = certificate(folder)
            await self.start(context=context)
            pinned = ssl.create_default_context(cafile=str(Path(folder, 'tls.crt')))
            pinned.check_hostname = False
            reader, writer = await asyncio.open_connection('127.0.0.1', self.port, ssl=pinned)
            seen = hashlib.sha256(writer.get_extra_info('ssl_object').getpeercert(True)).hexdigest()
            self.assertEqual(seen, digest.replace(':', '').lower())
            writer.write(connect_head() + b'early')
            await reader.readuntil(b'\r\n\r\n')
            body = os.urandom(300_000)
            writer.write(body)
            self.assertEqual(await reader.readexactly(5 + len(body)), b'early' + body)
            writer.close()
            with contextlib.suppress(ConnectionError):          # No clear text without TLS.
                self.assertNotIn(b'HTTP/1.1', await self.exchange(connect_head()))
            if CORE_DATA:
                await self.through_core(digest)

    async def through_core(self, digest):
        """The pinned Mihomo reaches the site through both node kinds, and not with another certificate."""
        from proxy_workbench.vpn import distribution as vpn_distribution
        core = vpn_distribution.resolve_pinned(Path(CORE_DATA))[0]
        plan = ipv6_prefix.plan('2d00:5057:2::/64', 'eth0', user=USER, password=PASSWORD, tls=True, port=self.port)
        rows = (('a.example', 'http', digest), ('b.example', 'socks5', digest), ('bad.example', 'http', '0' * 64))
        self.names.update((name, ['2d00:5057:beef::80']) for name, *_ in rows)
        with socket.create_server(('127.0.0.1', 0)) as spare:
            port = spare.getsockname()[1]
        config = {'mixed-port': port, 'bind-address': '127.0.0.1', 'log-level': 'silent', 'geo-auto-update': False,
                  'proxies': [ipv6_prefix.client_node(plan, '127.0.0.1', kind=kind, fingerprint=pin, session='core')
                              .outbound(name) for name, kind, pin in rows],
                  'rules': [f'DOMAIN,{name},{name}' for name, *_ in rows]}

        async def ask(name):
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            writer.write(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}:443\r\n\r\n'.encode())
            try:
                await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)
                writer.write(b'through the core')
                return await asyncio.wait_for(reader.readexactly(16), 5)
            except (OSError, EOFError):
                return None
            finally:
                writer.close()

        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'config.yaml').write_text(json.dumps(config), encoding='utf-8')
            process = await asyncio.create_subprocess_exec(str(core), '-d', folder)
            try:
                for _ in range(100):                # The port opens a moment before the core serves it.
                    with contextlib.suppress(OSError):
                        if await ask('a.example'):
                            break
                    await asyncio.sleep(0.1)
                self.dialled.clear()
                self.assertEqual([await ask(name) for name, *_ in rows], [b'through the core'] * 2 + [None])
                self.assertEqual([address for address, _ in self.dialled], ['2d00:5057:beef::80'] * 2)
                self.assertEqual(len({source for _, source in self.dialled}), 1)
            finally:
                process.kill()
                await process.wait()


def certificate(folder):
    """(server context, fingerprint as openssl prints it), made by the commands of the install script."""
    script = ipv6_prefix.plan('2d00:5057:2::/64', 'eth0', tls=True).install_script
    start = script.index('  openssl req')
    command = script[start:script.index('\nfi', start)] + script[script.rindex('\nopenssl x509'):]
    shown = subprocess.run(['sh', '-ec', command.replace(ipv6_prefix.CONFIG, folder)], check=True, timeout=60,
                           capture_output=True, text=True).stdout
    context = server.tls_context(str(Path(folder, 'tls.crt')), str(Path(folder, 'tls.key')))
    return context, shown.rpartition('=')[2].strip()


class CommandTest(unittest.TestCase):
    def test_the_file_is_standalone_and_runs_on_python_3_8(self):
        tree = ast.parse(Path(server.__file__).read_text(encoding='utf-8'), feature_version=(3, 8))
        used = {name.name.partition('.')[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                for name in node.names}
        used |= {(node.module or '').partition('.')[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertFalse([node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level])
        self.assertLessEqual(used, sys.stdlib_module_names)

    @unittest.skipUnless(os.name == 'posix', 'file modes of the Linux server')
    def test_the_password_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, 'auth')
            path.write_text('pwb:colon:and-more-text\n', encoding='ascii')
            path.chmod(0o640)
            self.assertEqual(server.read_auth(path), ('pwb', 'colon:and-more-text'))
            for text in ('pwb\n', 'pwb:short\n', 'p w:long-enough-password\n', 'a-session-b:long-enough-password\n'):
                path.write_text(text, encoding='ascii')
                with self.assertRaisesRegex(server.StartError, 'auth_file_invalid'):
                    server.read_auth(path)
            with self.assertRaisesRegex(server.StartError, 'auth_file_unreadable'):
                server.read_auth(Path(folder, 'missing'))
            path.chmod(0o644)
            with self.assertRaisesRegex(server.StartError, 'auth_file_exposed'):
                server.read_auth(path)

    @unittest.skipUnless(os.name == 'posix', 'file modes of the Linux server')
    def test_start_checks_name_the_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            auth = Path(folder, 'auth')
            auth.write_text(f'{USER}:{PASSWORD}\n', encoding='ascii')
            auth.chmod(0o600)

            def start(*extra, routed=True, sock=None):
                args = server.parser().parse_args(['--prefix', '2d00:5057:2::/64', '--auth-file', str(auth), *extra])
                with mock.patch.object(server, 'Host', return_value=fake_host(routed=routed)), \
                        mock.patch.object(server.socket, 'socket', return_value=sock or mock.Mock()):
                    return server.build(args)

            self.assertEqual(start('--ipv4', 'direct').ipv4, 'direct')
            for wrong, options in (('local_route_missing', dict(routed=False)),
                                   ('source_unavailable', dict(sock=mock.Mock(bind=mock.Mock(side_effect=OSError))))):
                with self.assertRaisesRegex(server.StartError, wrong):
                    start(**options)
            with self.assertRaisesRegex(server.StartError, 'prefix_too_small'):
                start('--prefix', '2d00:5057:2::ab00/120', '--mode', 'rotate', '--rotate-size', '100')
            output = io.StringIO()
            with mock.patch.object(server.sys, 'platform', 'darwin'), contextlib.redirect_stderr(output):
                self.assertEqual(server.main(['--prefix', '2d00:5057:2::/64', '--auth-file', str(auth)]), 1)
            self.assertIn('linux_required', output.getvalue())
        for cert, key, wrong in ((None, 'x', 'incomplete'), ('/missing', '/missing', 'invalid')):
            with self.assertRaisesRegex(server.StartError, wrong):
                server.tls_context(cert, key)

    def test_options_are_checked(self):
        for extra in (['--prefix', '2d00::1/64'], ['--prefix', 'fd00::/64'], ['--prefix', '2d00::/126'],
                      ['--listen', 'localhost:80'], ['--listen', '127.0.0.1:70000'], ['--ttl', '-1'],
                      ['--rotate-size', '0'], ['--exclude', 'x'], ['--mode', 'other']):
            with self.subTest(extra), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                server.parser().parse_args(['--prefix', '2d00::/64', '--auth-file', 'a', *extra])

    @unittest.skipUnless(os.name == 'posix', 'Unix sockets and SIGTERM')
    def test_systemd_hears_about_the_open_port_and_sigterm_ends_the_server(self):
        heard, output, running = [], io.StringIO(), threading.Event()
        running.set()
        with tempfile.TemporaryDirectory(dir='/tmp') as folder, \
                socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify, contextlib.redirect_stdout(output), \
                mock.patch.object(server.sys, 'platform', 'linux'), mock.patch.object(server, 'outgoing'), \
                mock.patch.object(server, 'Host', return_value=fake_host()), \
                mock.patch.dict(os.environ, NOTIFY_SOCKET=folder + '/n'):
            notify.bind(folder + '/n')
            notify.settimeout(10)
            auth = Path(folder, 'auth')
            auth.write_text(f'{USER}:{PASSWORD}', encoding='ascii')
            auth.chmod(0o600)

            def client():
                try:
                    heard.append(notify.recv(100))
                    with socket.create_connection(json.loads(output.getvalue())['listen'][0], timeout=10) as stream:
                        running.clear()
                        os.kill(os.getpid(), signal.SIGTERM)
                        heard.append(stream.recv(1))
                except (OSError, ValueError) as error:
                    heard.append(type(error))
                    if running.is_set():                # Never leave main() waiting.
                        os.kill(os.getpid(), signal.SIGTERM)

            thread = threading.Thread(target=client)
            thread.start()
            code = server.main(['--prefix', str(PREFIX), '--auth-file', str(auth), '--listen', '127.0.0.1:0'])
            running.clear()
            thread.join()
        self.assertEqual((code, heard[0]), (0, b'READY=1'))
        self.assertIn(heard[1:], ([b''], [ConnectionResetError]))
        self.assertNotIn(PASSWORD, output.getvalue())

    def test_a_taken_port_is_a_start_error(self):
        proxy = server.Server(server.Addresses(PREFIX), USER, PASSWORD, host=fake_host())
        with socket.create_server(('127.0.0.1', 0)) as taken, \
                self.assertRaisesRegex(server.StartError, 'listen_failed'):
            asyncio.run(server.serve(proxy, [taken.getsockname()]))

    def test_names_without_an_answer_do_not_stop_the_others(self):
        # More lookups at once than the default pool of asyncio has threads, on any machine.
        together = threading.Barrier(server.LOOKUPS)

        def lookup(*_, **__):
            together.wait(10)
            return [(0, 0, 0, '', (str(SITE6), 443))]

        async def run():
            proxy = server.Server(server.Addresses(PREFIX), USER, PASSWORD, host=fake_host())
            ready = asyncio.get_running_loop().create_future()
            running = asyncio.ensure_future(server.serve(proxy, [('127.0.0.1', 0)], ready=ready.set_result))
            await ready
            with mock.patch.object(socket, 'getaddrinfo', lookup):
                found = await asyncio.gather(*(proxy._targets(f's{number}.example', 443)
                                               for number in range(server.LOOKUPS)))
            running.cancel()
            await asyncio.wait([running])
            return found

        self.assertGreater(server.LOOKUPS, 32)
        self.assertEqual(asyncio.run(run()), [[SITE6]] * server.LOOKUPS)


class PlanTest(unittest.TestCase):
    def plan(self, prefix='2d00:5057:3::2/64', interface='eth0', **options):
        return ipv6_prefix.plan(prefix, interface, **options)

    @staticmethod
    def file(plan, path):
        return next(item for item in plan.files if item.path == path)

    def command(self, plan):
        unit = self.file(plan, f'{ipv6_prefix.UNITS}/{ipv6_prefix.SERVICE}').text
        line = next(line for line in unit.splitlines() if line.startswith('ExecStart='))
        words = shlex.split(line.partition('=')[2])
        self.assertEqual(words[:5], ['/usr/bin/python3', '-I', '-S', '-B', ipv6_prefix.PROGRAM])
        return unit, server.parser().parse_args(words[5:])

    def test_a_link_prefix_leaves_the_router_and_the_server_alone(self):
        plan = self.plan(gateway='2d00:5057:3::1')
        self.assertTrue(plan.on_link)
        self.assertEqual(str(plan.pool), '2d00:5057:3:0:8000::/65')
        conf = self.file(plan, f'{ipv6_prefix.CONFIG}/ndppd.conf').text
        self.assertIn('proxy eth0 {', conf)
        # Started together, but a restart of ndppd must not restart the proxy with its sessions.
        unit = self.command(plan)[0]
        self.assertIn(f'Wants={ipv6_prefix.NDP_SERVICE}\nAfter={ipv6_prefix.NDP_SERVICE}\n', unit)
        self.assertNotRegex(unit, '(?m)^(Requires|BindsTo|PartOf)=')
        self.assertEqual([line.split()[1] for line in conf.splitlines() if 'rule ' in line], [str(plan.pool)])
        # An address made from the hardware address may lie in the upper half.
        plan = self.plan('2d00:5057:3::/64', address='2d00:5057:3:0:a8bb:ccff:fe00:1', gateway='2d00:5057:3::1')
        self.assertEqual(plan.pool.prefixlen, 66)
        for address in (plan.prefix.network_address, '2d00:5057:3:0:a8bb:ccff:fe00:1', '2d00:5057:3::1'):
            self.assertNotIn(ipaddress.ip_address(address), plan.pool)
        self.assertEqual(str(self.plan('2d00:5057:3::/64').pool), '2d00:5057:3:0:8000::/65')    # Nothing is known.

    def test_a_routed_prefix_is_used_whole_without_neighbour_discovery(self):
        for prefix, on_link in (('2d00:5057:2::/48', None), ('2d00:5057:2::/56', None), ('2d00:5057:2::/64', False)):
            plan = self.plan(prefix, on_link=on_link)
            self.assertEqual((plan.pool, plan.on_link), (ipaddress.ip_network(prefix), False))
            self.assertFalse([item for item in plan.files if 'ndp' in item.path])
            self.assertNotIn('ndp', self.command(plan)[0])
        # The server's address inside a routed prefix is excluded by the proxy itself.
        plan = self.plan('2d00:5057:2::1/48')
        self.assertEqual(self.command(plan)[1].exclude, [ipaddress.ip_network('2d00:5057:2::1/128')])

    def test_the_unit_starts_the_server_exactly_as_planned(self):
        plan = self.plan('2d00:5057:2::/48', mode='rotate', rotate_size=5, ttl=30, ipv4='direct', max_connections=9,
                         listen=('0.0.0.0', '::'), port=443, tls=True)
        unit, args = self.command(plan)
        self.assertEqual((args.prefix, args.mode, args.rotate_size, args.ttl, args.ipv4, args.max_connections),
                         (plan.pool, 'rotate', 5, 30, 'direct', 9))
        self.assertEqual(args.listen, [('0.0.0.0', 443), ('::', 443)])
        self.assertEqual((args.tls_cert, args.tls_key), (ipv6_prefix.CERTIFICATE, ipv6_prefix.KEY))
        self.assertIn('AmbientCapabilities=CAP_NET_BIND_SERVICE\n', unit)
        self.assertIn(f'User={ipv6_prefix.ACCOUNT}\n', unit)
        self.assertIn('ExecStartPre=+/sbin/ip -6 route replace local 2d00:5057:2::/48 dev lo\n', unit)
        self.assertIn('ExecStopPost=-+/sbin/ip -6 route del local 2d00:5057:2::/48 dev lo\n', unit)
        unit, args = self.command(self.plan())
        self.assertIn('CapabilityBoundingSet=\n', unit)
        self.assertNotIn('AmbientCapabilities', unit)
        self.assertEqual(args.listen, [('127.0.0.1', 1080)])
        # Warnings name what the owner opens.
        self.assertEqual(self.plan('2d00:5057:2::/48').warnings, ())
        self.assertEqual(self.plan(listen='0.0.0.0', ipv4='direct').warnings,
                         ('open_firewall_port', 'cleartext_password', 'own_link_prefix_only', 'server_ipv4_visible'))
        self.assertEqual(self.plan('2d00:5057:2::/48', listen='::', tls=True).warnings, ('open_firewall_port',))

    def test_the_scripts_carry_every_file_and_take_every_file_away(self):
        for options in ({}, dict(tls=True, nonlocal_bind=True), dict(on_link=False)):
            plan = self.plan(**options)
            for item in plan.files:
                self.assertIn(f"put {item.path} {item.mode} {item.owner} <<'PWB_END_OF_FILE'\n{item.text}"
                              'PWB_END_OF_FILE\n', plan.install_script)
                self.assertIn(item.path, plan.rollback_script)
            self.assertTrue(all(item in plan.rollback_script for item in plan.undo_network))
            self.assertEqual(self.file(plan, ipv6_prefix.PROGRAM).text,
                             Path(server.__file__).read_text(encoding='utf-8'))
            # The old service stops, with its old route, before its unit is replaced.
            script = plan.install_script
            self.assertLess(script.index('systemctl stop'), script.index('put /'))
            for text in (script, plan.rollback_script) if os.name == 'posix' else ():
                subprocess.run(['sh', '-n'], input=text, text=True, check=True, timeout=60)
        self.assertIn(ipv6_prefix.SYSCTL, self.plan().rollback_script)
        # The checked interpreter is the one of the unit, not another one from PATH.
        self.assertIn("\n/usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' ||", script)

    @staticmethod
    def shell(text, folder=None, **options):
        return subprocess.run(['sh', '-eu'], input=text, text=True, timeout=60, capture_output=True, cwd=folder,
                              **options)

    @unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
    def test_a_router_inside_the_block_stops_the_installation_before_any_change(self):
        script = self.plan().install_script             # The gateway was not named.
        start = script.index('for router in')
        end = script.index('\ndone\n', start) + 6
        self.assertLess(end, script.index('systemctl stop'))
        guard = script[start:end].replace('/usr/bin/python3', shlex.quote(sys.executable))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'ip').write_text('#!/bin/sh\n[ "$*" = "-6 route show default" ] && printf "$ROUTES"\n')
            Path(folder, 'ip').chmod(0o755)
            for routes, code in (
                    ('', 0), ('default dev ppp0 metric 1024 pref medium\n', 0),
                    ('default via fe80::1 dev eth0 proto ra metric 100 expires 1700sec pref medium\n', 0),
                    ('default via 2d00:5057:3::1 dev eth0 metric 1024 onlink pref medium\n', 0),
                    ('default via 2d00:5057:3:0:ffff:ffff:ffff:ffff dev eth0 metric 1024 pref medium\n', 65),
                    ('default proto static metric 1024 pref medium\n\tnexthop via fe80::1 dev eth0 weight 1 \n'
                     '\tnexthop via 2d00:5057:3:0:8000::1 dev eth0 weight 1 \n', 65)):
                done = self.shell(guard, env=dict(os.environ, ROUTES=routes, PATH=folder + ':' + os.environ['PATH']))
                self.assertEqual((done.returncode, bool(done.stderr)), (code, bool(code)), routes + done.stderr)
        self.assertNotIn('for router in', self.plan(on_link=False).install_script)

    @unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
    def test_the_multicast_flag_returns_to_its_first_value(self):
        """A small `ip` keeps the flag of each interface in a file. ndppd always leaves it on."""
        def install(plan):
            script = plan.install_script
            start = script.index('if [ -s ' + ipv6_prefix.CONFIG + '/allmulticast.before')
            self.assertLess(script.index('systemctl stop'), start)
            return script[start:script.index('put() {')] + ('echo ALLMULTI > eth0\n' if plan.on_link else '')

        rollback = self.plan().rollback_script
        start, end = (rollback.index(f'if [ -s {ipv6_prefix.CONFIG}/{name}.before')
                      for name in ('allmulticast', 'nonlocal_bind'))
        self.assertLess(rollback.index('systemctl stop'), start)
        rollback = rollback[start:end]
        linked, routed = install(self.plan()), install(self.plan(on_link=False))
        for first in ('ALLMULTI', 'x'):
            for steps in ((linked, linked, rollback), (linked, routed), (routed, rollback)):
                with tempfile.TemporaryDirectory() as folder:
                    Path(folder, 'ip').write_text(
                        '#!/bin/sh\ncase "$2" in show) echo "2: $4: <BROADCAST,$(cat "$4"),UP>";;\n'
                        'set) [ "$6" = on ] && echo ALLMULTI > "$4" || echo x > "$4";; esac\n')
                    Path(folder, 'ip').chmod(0o755)
                    Path(folder, 'eth0').write_text(first + '\n')
                    for text in steps:
                        done = self.shell(text.replace(ipv6_prefix.CONFIG, folder), folder,
                                          env=dict(os.environ, PATH=folder + ':' + os.environ['PATH']))
                        self.assertEqual((done.returncode, done.stderr), (0, ''))
                    self.assertEqual(Path(folder, 'eth0').read_text(), first + '\n')
                    self.assertFalse(Path(folder, 'allmulticast.before').exists())

    @unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
    def test_the_kernel_setting_returns_to_its_first_value(self):
        def step(plan):
            script = plan.install_script
            text = script[script.rindex('PWB_END_OF_FILE\n') + 16:script.index('\nsystemctl daemon-reload')]
            return text.replace(f'sysctl -q -p {ipv6_prefix.SYSCTL}', f'echo 1 > {ipv6_prefix.NONLOCAL_BIND}')

        rollback = self.plan().rollback_script
        start = rollback.index('if [ -s ' + ipv6_prefix.CONFIG + '/nonlocal_bind.before')
        rollback = rollback[start:rollback.index('\nrm -f ' + ipv6_prefix.UNITS, start)]
        wanted, other = step(self.plan(nonlocal_bind=True)), step(self.plan())
        for steps in ((wanted, wanted, other), (wanted, wanted, rollback), (other, rollback)):
            with tempfile.TemporaryDirectory() as folder:
                kernel, saved = Path(folder, 'kernel'), Path(folder, 'nonlocal_bind.before')
                kernel.write_text('0\n')
                for number, text in enumerate(steps):
                    Path(folder, 'sysctl').write_text('')
                    for old, new in ((ipv6_prefix.NONLOCAL_BIND, kernel), (ipv6_prefix.CONFIG, folder),
                                     (ipv6_prefix.SYSCTL, Path(folder, 'sysctl'))):
                        text = text.replace(str(old), str(new))
                    self.assertEqual(self.shell(text).returncode, 0)
                    last = number == len(steps) - 1
                    self.assertEqual((kernel.read_text(), saved.exists(), Path(folder, 'sysctl').exists()),
                                     ('0\n', False, False) if last or steps[0] is other else ('1\n', True, True))

    @unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
    def test_the_script_writes_the_exact_bytes_with_the_right_mode(self):
        plan = self.plan(tls=True)
        script = plan.install_script
        with tempfile.TemporaryDirectory() as folder:
            block = script[script.index('put() {'):script.index('if [ ! -s')].replace('  chown "$3" "$1.new"\n', '')
            for item in plan.files:
                target = Path(folder + item.path)
                target.parent.mkdir(parents=True, exist_ok=True)
                block = block.replace(f'put {item.path} ', f'put {target} ')
            subprocess.run(['sh', '-eu'], input='umask 077\n' + block, text=True, check=True, timeout=60)
            for item in plan.files:
                target = Path(folder + item.path)
                self.assertEqual(target.read_text(encoding='utf-8'), item.text)
                self.assertEqual(target.stat().st_mode & 0o777, int(item.mode, 8))
                self.assertFalse(Path(str(target) + '.new').exists())
            self.assertEqual(server.read_auth(folder + ipv6_prefix.CONFIG + '/auth'), (plan.user, plan.password))

    def test_the_password_stays_in_one_file(self):
        plan = self.plan()
        self.assertNotEqual(plan.password, self.plan().password)
        self.assertEqual([item.path for item in plan.files if plan.password in item.text],
                         [f'{ipv6_prefix.CONFIG}/auth'])
        for text in (repr(plan), str(plan.public()), repr(plan.files), plan.rollback_script):
            self.assertNotIn(plan.password, text)

    def test_wrong_input_has_closed_codes(self):
        for code, name, values in (
                ('invalid_prefix', 'prefix', ('10.0.0.0/8', 'text', None)),
                ('invalid_prefix_length', 'prefix', ('2d00::1', '2d00::/8', '2d00::/113')),
                ('prefix_not_public', 'prefix', ('fd00::/64', '2001:db8::/64', '64:ff9b::/96')),
                ('invalid_interface', 'interface', ('eth0; reboot', 'lo', '', 'x' * 16, 'a\nb', None)),
                ('invalid_address', 'address', ('10.0.0.1',)), ('invalid_gateway', 'gateway', ('x',)),
                ('invalid_listen', 'listen', ('example.org', (), ['127.0.0.1'] + ['x'], None, 5, (1,), 'fe80::1%eth0',
                                              'ff02::1', '::ffff:1.2.3.4', ['127.0.0.1'] * 9)),
                ('invalid_port', 'port', (0, 65536)), ('invalid_user', 'user', ('a:b', 'a-session-b', '')),
                ('weak_password', 'password', ('short', 'line-one\nline-two', 'space in password')),
                ('invalid_mode', 'mode', ('x',)), ('invalid_mode', 'ipv4', ('on',)),
                ('invalid_limit', 'ttl', (-1, '5')), ('invalid_limit', 'rotate_size', (0,)),
                ('invalid_limit', 'max_connections', (True, 10001))):
            for value in values:
                with self.subTest(code=code, value=value), self.assertRaises(UnblockError) as caught:
                    ipv6_prefix.plan(**{'prefix': '2d00::/64', 'interface': 'eth0', name: value})
                self.assertEqual(caught.exception.code, code)

    def test_save_replaces_private_files_atomically(self):
        plan = self.plan()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, 'server')
            for _ in range(2):
                install, rollback = ipv6_prefix.save(plan, target)
            self.assertEqual((install.read_bytes(), rollback.read_bytes()),
                             (plan.install_script.encode(), plan.rollback_script.encode()))
            self.assertEqual(sorted(path.name for path in target.iterdir()), ['install.sh', 'rollback.sh'])
            if os.name == 'posix':
                self.assertEqual(install.stat().st_mode & 0o777, 0o600)
            with mock.patch.object(ipv6_prefix.os, 'replace', side_effect=PermissionError), \
                    self.assertRaises(UnblockError):
                ipv6_prefix.save(self.plan(), target)
            self.assertEqual(install.read_bytes(), plan.install_script.encode())
            self.assertEqual(len(list(target.iterdir())), 2)


class ClientTest(unittest.TestCase):
    def test_the_line_is_accepted_by_my_proxies_and_by_the_server(self):
        plan = ipv6_prefix.plan('2d00:5057:2::/48', 'eth0', password='p@ss:w/ord%20x!')
        line = ipv6_prefix.client_entry(plan, '2d00:5057:1::2', session='shop', ttl=60)
        self.assertTrue(line.startswith('socks5h://pwb-session-shop-ttl-60:'))
        entry = personal.parse_entry(line)
        self.assertEqual((entry.username, entry.password), ('pwb-session-shop-ttl-60', plan.password))
        self.assertEqual(server.read_login(entry.username, plan.user), ('shop', 60))
        self.assertIn('[2d00:5057:1::2]:1080', entry.endpoint.canonical)
        entry = personal.parse_entry(ipv6_prefix.client_entry(plan, '127.0.0.1', port=2080, scheme='http'))
        self.assertEqual((entry.username, entry.endpoint.canonical), ('pwb', 'http://127.0.0.1:2080'))

    def test_the_node_pins_the_printed_certificate(self):
        plan = ipv6_prefix.plan('2d00:5057:2::/48', 'eth0', tls=True, port=443)
        printed = 'sha256 Fingerprint=' + ':'.join(['AB'] * 32)
        node = ipv6_prefix.client_node(plan, 'proxy.example', kind='http', session='a', fingerprint=printed)
        self.assertEqual(node.options, dict(type='http', server='proxy.example', port=443, username='pwb-session-a',
                                            password=plan.password, tls=True, fingerprint='ab' * 32))
        self.assertNotIn(plan.password, str(node.public()) + repr(node))
        plain = ipv6_prefix.client_node(ipv6_prefix.plan('2d00:5057:2::/48', 'eth0'), '127.0.0.1')
        self.assertNotIn('tls', plain.options)

    def test_wrong_use_is_refused(self):
        tls = ipv6_prefix.plan('2d00:5057:2::/48', 'eth0', tls=True)
        plain = ipv6_prefix.plan('2d00:5057:2::/48', 'eth0')
        for code, call in (
                ('invalid_scheme', lambda: ipv6_prefix.client_entry(tls, 'a.example')),
                ('invalid_scheme', lambda: ipv6_prefix.client_entry(plain, 'a.example', scheme='https')),
                ('invalid_session', lambda: ipv6_prefix.client_entry(plain, 'a.example', session='a b')),
                ('invalid_session', lambda: ipv6_prefix.client_entry(plain, 'a.example', ttl=5)),
                ('invalid_server', lambda: ipv6_prefix.client_entry(plain, 'a b')),
                ('invalid_scheme', lambda: ipv6_prefix.client_node(plain, 'a.example', kind='vless')),
                ('invalid_fingerprint', lambda: ipv6_prefix.client_node(tls, 'a.example', fingerprint='chrome'))):
            with self.assertRaises(UnblockError) as caught:
                call()
            self.assertEqual(caught.exception.code, code)
        self.assertTrue(ipv6_prefix.client_entry(tls, 'a.example', scheme='https').startswith('https://pwb:'))
