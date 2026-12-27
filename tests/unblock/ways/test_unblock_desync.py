"""Desync proxy against a local censor. Real sockets and real TLS, only on 127.0.0.1."""
import asyncio
import base64
from collections import defaultdict
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import ipaddress
import json
import logging
import os
from pathlib import Path
import random
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.unblock.ways import desync, desync_strategy as ds, tls_hello
from proxy_workbench.unblock.ways.desync import DnsServer, Finder, Proxy, Resolver
from proxy_workbench.unblock.ways.desync_strategy import DEFAULTS, Strategy, plan
from proxy_workbench.unblock.nodes.model import UnblockError


SITE = 'www.blocked.test'
NAME = SITE.encode()
BODY = bytes(range(256)) * 256                      # 64 KiB
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
BY_NAME = {item.name: item for item in DEFAULTS}


@lru_cache(maxsize=None)
def certificates():
    """A CA and one leaf for the site and 127.0.0.1. Returns (CA PEM, leaf PEM with its key)."""
    now, root = datetime.now(timezone.utc), ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'desync test CA')])

    def sign(name, key, ca, names=()):
        builder = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key())
                   .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                   .not_valid_after(now + timedelta(days=1))
                   .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
                   .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                   .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()),
                                  critical=False))
        if names:
            builder = builder.add_extension(x509.SubjectAlternativeName(names), critical=False)
        else:
            builder = builder.add_extension(x509.KeyUsage(*[False] * 5, True, True, False, False), critical=True)
        return builder.sign(root, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    key = ec.generate_private_key(ec.SECP256R1())
    leaf = sign(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, SITE)]), key, False,
                [x509.DNSName(SITE), x509.IPAddress(ipaddress.ip_address('127.0.0.1'))])
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    return sign(issuer, root, True), leaf + private


def client_context():
    return ssl.create_default_context(cadata=certificates()[0].decode())


def server_context(curve=None):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, 'leaf.pem')
        path.touch(0o600)
        path.write_bytes(certificates()[1])
        context.load_cert_chain(path)
    if curve:
        context.set_ecdh_curve(curve)
    return context


def client_hello(name=SITE, alpn=('h2', 'http/1.1')):
    context = ssl.create_default_context()
    context.set_alpn_protocols(alpn)
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = context.wrap_bio(incoming, outgoing, server_hostname=name)
    try:
        tls.do_handshake()
    except ssl.SSLWantReadError:
        pass
    return outgoing.read()


def record(payload, kind=22):
    return bytes([kind, 3, 1]) + len(payload).to_bytes(2, 'big') + payload


def handshake(stream):
    """Joined handshake payload of the leading records. Independent of the module under test."""
    result, pos = b'', 0
    while stream[pos:pos + 1] == b'\x16':
        size = int.from_bytes(stream[pos + 3:pos + 5], 'big')
        result += stream[pos + 5:pos + 5 + size]
        pos += 5 + size
    return result


def setUpModule():
    # A reset handshake is an expected event here. Asyncio reports it as an error of the test server.
    logger = logging.getLogger('asyncio')
    unittest.addModuleCleanup(logger.setLevel, logger.level)
    logger.setLevel(logging.CRITICAL + 1)


class Resolve:
    """A resolver stub: names to loopback, everything else is unknown."""

    def __init__(self, **names):
        self.names, self.asked, self.closed = {SITE: ('127.0.0.1',), **names}, [], False

    async def resolve(self, name):
        self.asked.append(name)
        if name in self.names or name == '127.0.0.1':
            return self.names.get(name, (name,))
        raise UnblockError('dns_not_found')

    async def close(self):
        self.closed = True


class Censor:
    """A middlebox in front of the site.

    'segment' looks at every client segment alone, 'record' joins segments and
    looks at the first TLS record. A complete forbidden name resets the connection.
    `limit(chunks)` returns how many bytes of the site may pass before the end, or None.
    """

    def __init__(self, port, mode='segment', limit=lambda chunks: None):
        self.upstream, self.mode, self.limit = port, mode, limit
        self.received, self.flights, self.blocked, self.tasks = defaultdict(int), [], 0, set()

    async def __aenter__(self):
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        self.tasks.add(asyncio.ensure_future(self.accept()))
        return self

    async def __aexit__(self, *_):
        for task in tuple(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.sock.close()

    async def accept(self):
        while True:
            client, address = await asyncio.get_running_loop().sock_accept(self.sock)
            client.setblocking(False)
            self.tasks.add(asyncio.ensure_future(self.serve(client, address[1])))

    def forbidden(self, chunks):
        if self.mode == 'segment':
            return NAME in chunks[-1]
        stream = b''.join(chunks)
        size = 5 + int.from_bytes(stream[3:5], 'big')
        return stream[:1] == b'\x16' and len(stream) >= size and NAME in stream[:size]

    async def serve(self, client, port):
        chunks = []
        self.flights.append(chunks)
        with client, socket.socket() as site:
            site.setblocking(False)
            await asyncio.get_running_loop().sock_connect(site, ('127.0.0.1', self.upstream))
            ways = [asyncio.ensure_future(self.up(client, site, port, chunks)),
                    asyncio.ensure_future(self.down(client, site, chunks))]
            try:
                await asyncio.wait(ways, return_when=asyncio.FIRST_EXCEPTION)
            finally:
                for way in ways:
                    way.cancel()
                results = await asyncio.gather(*ways, return_exceptions=True)
            if any(isinstance(item, PermissionError) for item in results):
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))     # RST

    async def up(self, client, site, port, chunks):
        loop = asyncio.get_running_loop()
        while data := await loop.sock_recv(client, 65536):
            chunks.append(data)
            self.received[port] += len(data)
            if self.forbidden(chunks):
                self.blocked += 1
                raise PermissionError
            await loop.sock_sendall(site, data)
        site.shutdown(socket.SHUT_WR)

    async def down(self, client, site, chunks):
        loop, passed = asyncio.get_running_loop(), 0
        while data := await loop.sock_recv(site, 4096):
            allowed = self.limit(chunks)
            if allowed is not None and passed + len(data) > allowed:
                raise EOFError                      # a quiet end: the received part stays readable
            passed += len(data)
            await loop.sock_sendall(client, data)
        client.shutdown(socket.SHUT_WR)


class Loopback(unittest.IsolatedAsyncioTestCase):
    @contextmanager
    def pace(self, censor):
        """Each send waits until the censor has read the previous one, as if it were its own packet."""
        send, sent, last = ds._send_now, defaultdict(int), {}

        def send_now(sock, data, flags=0):
            count, port = send(sock, data, flags), sock.getsockname()[1]
            sent[port] += count - bool(flags and count)
            last[asyncio.current_task()] = port
            return count

        async def gap(_):
            port = last[asyncio.current_task()]
            async with asyncio.timeout(5):
                while censor.received[port] < sent[port]:
                    await asyncio.sleep(.001)

        with patch.object(ds, '_send_now', send_now), patch.object(ds, '_gap', gap):
            yield

    async def listen(self, handler, **options):
        """Serve `handler(reader, writer)` and return the port."""
        async def run(reader, writer):
            try:
                await handler(reader, writer)
            except (OSError, EOFError):
                pass
            finally:
                writer.transport.abort()
        server = await asyncio.start_server(run, '127.0.0.1', 0, **options)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1]

    async def site(self, body=BODY, length=True, curve=None):
        self.served = []

        async def answer(reader, writer):
            self.served.append(await reader.readuntil(b'\r\n\r\n'))
            size = f'Content-Length: {len(body)}\r\n' if length else ''
            writer.write(f'HTTP/1.1 200 OK\r\n{size}Connection: close\r\n\r\n'.encode() + body)
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        return await self.listen(answer, ssl=server_context(curve))

    @asynccontextmanager
    async def proxy(self, strategy=DEFAULTS[0], **options):
        options.setdefault('resolver', Resolve())
        async with Proxy(strategy, **options) as proxy:
            yield proxy

    async def open(self, proxy):
        reader, writer = await asyncio.open_connection('127.0.0.1', proxy.port)
        self.addCleanup(lambda: writer.transport.abort())       # holds the writer until the test ends
        return reader, writer

    async def ask(self, proxy, data, half_close=False):
        """Send raw bytes and return everything until the proxy closes."""
        reader, writer = await self.open(proxy)
        writer.write(data)
        if half_close:
            writer.write_eof()
        async with asyncio.timeout(5):
            return await reader.read()

    async def fetch(self, proxy, port):
        """GET over CONNECT with full certificate checks. Returns the body."""
        reader, writer = await self.open(proxy)
        writer.write(f'CONNECT {SITE}:{port} HTTP/1.1\r\nHost: {SITE}:{port}\r\n\r\n'.encode())
        async with asyncio.timeout(5):
            head = await reader.readuntil(b'\r\n\r\n')
            self.assertTrue(head.startswith(b'HTTP/1.1 200 '), head)
            await writer.start_tls(client_context(), server_hostname=SITE)
            writer.write(f'GET / HTTP/1.1\r\nHost: {SITE}\r\n\r\n'.encode())
            return (await reader.read()).partition(b'\r\n\r\n')[2]


class HelloTests(unittest.TestCase):
    def test_positions_point_at_the_name_and_protocols_are_read(self):
        data = client_hello()
        hello = tls_hello.parse(data)
        self.assertEqual((hello.sni, hello.alpn, hello.end), (SITE, ('h2', 'http/1.1'), len(data)))
        self.assertEqual(hello.raw(hello.sni_at), data.index(NAME))
        self.assertEqual(hello.message, data[5:])
        self.assertNotIn(SITE, repr(hello))

    def test_every_prefix_is_incomplete_and_foreign_bytes_are_not(self):
        data = tls_hello.fragment(client_hello(), (3, 700))
        self.assertTrue(all(tls_hello.missing(data[:size]) for size in range(len(data))))
        self.assertFalse(tls_hello.missing(data))
        with self.assertRaises(tls_hello.Incomplete):
            tls_hello.parse(data[:-1])
        for foreign in (b'SSH-2.0-x\r\n', b'\x16\x05\x01\0\x05', b'\x16\x03\x01\0\0', b'\x16\x03\x01\xff\xff',
                        record(b'\x02\0\0\x01\0'), record(b'\x01\xff\xff\xff'), b'\x14\x03\x03\0\x01\x02'):
            with self.subTest(foreign=foreign):
                self.assertFalse(tls_hello.missing(foreign))
                with self.assertRaises(tls_hello.NotHello):
                    tls_hello.parse(foreign)

    def test_fragment_keeps_the_message_and_the_surrounding_bytes(self):
        data, ccs, early = client_hello(), b'\x14\x03\x03\0\x01\x01', b'\x17\x03\x03\0\x02ok'
        middle = tls_hello.parse(data).sni_at + 6
        cut = tls_hello.fragment(ccs + data + early, (middle, 1, 0, 10 ** 6))
        self.assertTrue(cut.startswith(ccs + record(b'\x01') + b'\x16\x03\x01'))
        self.assertTrue(cut.endswith(early))
        self.assertEqual(handshake(cut[6:]), data[5:])
        hello = tls_hello.parse(cut)
        self.assertEqual([size for _, size in hello.records], [1, middle - 1, len(data) - 5 - middle])
        self.assertEqual((hello.sni, cut[hello.end:]), (SITE, early))
        self.assertNotIn(NAME, cut)
        for index in range(len(NAME)):
            self.assertEqual(cut[hello.raw(hello.sni_at + index)], NAME[index])
        # A second cut keeps the borders that are already there.
        again = tls_hello.parse(tls_hello.fragment(cut, (5,)))
        self.assertEqual([size for _, size in again.records], [1, 4, middle - 5, len(data) - 5 - middle])

    def test_damaged_input_only_raises_the_declared_error(self):
        data, rng = client_hello(), random.Random(7)
        for _ in range(1000):
            broken = bytearray(data)
            for _ in range(rng.randint(1, 4)):
                broken[rng.randrange(len(broken))] = rng.randrange(256)
            try:
                hello = tls_hello.parse(broken)
            except tls_hello.NotHello:
                continue
            for strategy in (BY_NAME['records-segments'], BY_NAME['records-oob']):
                self.assertEqual(handshake(b''.join(step.data for step in plan(broken, strategy))), hello.message)


class StrategyTests(unittest.TestCase):
    def test_defaults_survive_json_and_bad_values_are_refused(self):
        for strategy in DEFAULTS:
            self.assertEqual(Strategy.from_dict(json.loads(json.dumps(strategy.to_dict()))), strategy)
        self.assertEqual(len({item.name for item in DEFAULTS}), len(DEFAULTS))
        # The urgent byte breaks some connections at random, so every other strategy is tried before it.
        self.assertEqual([item.oob for item in DEFAULTS], [False] * 8 + [True] * 2)
        self.assertEqual(Strategy(split_at='sni').split_at, ('sni',))
        for bad in ({'split_at': ['host']}, {'split_at': [0]}, {'split_at': [True]}, {'split_at': None},
                    {'delay_ms': 51}, {'delay_ms': -1}, {'segments': 17}, {'segments': 2.0}, {'disorder': 1},
                    {'tls_records': 'middle'}, {'name': 'a\nb'}, {'unknown': 1}, [], None):
            with self.subTest(bad=bad), self.assertRaises(UnblockError) as caught:
                Strategy.from_dict(bad)
            self.assertEqual(caught.exception.code, 'invalid_strategy')

    def test_positions_cut_exactly_where_they_say(self):
        data = client_hello()
        at = data.index(NAME)
        for places, cuts in ((('sni',), [at]), (('host_end',), [at + len(NAME)]), (('sni_middle',), [at + 7]),
                             ((5, 'sni', 1), [1, 5, at]), ((65535,), [])):
            with self.subTest(places=places):
                steps = plan(data, Strategy(split_at=places, delay_ms=7))
                edges = [0, *cuts, len(data)]
                self.assertEqual([step.data for step in steps], [data[a:b] for a, b in zip(edges, edges[1:])])
                self.assertEqual([step.wait for step in steps], [0] + [7] * len(cuts))

    def test_the_middle_is_inside_the_label_of_the_owner(self):
        for name, first in (('www.youtube.com', b'www.you'), ('example.co.uk', b'exa'), ('a.example.com.', b'a.exa'),
                            ('x.com', b'x'), ('co.uk', b'c'), ('one.co.com', b'one.c')):
            data = f'GET / HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode()
            self.assertEqual(plan(data, BY_NAME['split'])[0].data, b'GET / HTTP/1.1\r\nHost: ' + first, name)

    def test_no_default_leaves_the_domain_whole_in_any_segment(self):
        for name, domain in (('www.youtube.com', b'youtube.com'), ('x.com', b'x.com'), ('t.me', b't.me'),
                             ('a-very-long-service-name.region.example.co.uk', b'example.co.uk')):
            hello = client_hello(name)
            http = f'GET / HTTP/1.1\r\nHost: {name}\r\nAccept: */*\r\n\r\n'.encode()
            for strategy in DEFAULTS:
                with self.subTest(name=name, strategy=strategy.name):
                    steps = plan(hello, strategy)
                    self.assertFalse([step for step in steps if domain in step.data])
                    joined = b''.join(step.data for step in steps)
                    self.assertEqual(handshake(joined), hello[5:])
                    if not strategy.tls_records:
                        self.assertEqual(joined, hello)
                    sent = [step.data for step in plan(http, strategy)]
                    self.assertFalse([data for data in sent if domain in data])
                    self.assertEqual(b''.join(sent).replace(b'\r\nhoSt:', b'\r\nHost:'), http)

    def test_lost_segments_stay_apart_and_a_full_resend_has_no_whole_name(self):
        for strategy in [item for item in DEFAULTS if item.disorder] + [Strategy(split_at=(1,), disorder=True),
                                                                       Strategy(segments=6, disorder=True)]:
            steps = plan(client_hello(), strategy)
            lost = [index for index, step in enumerate(steps) if step.lost]
            self.assertTrue(lost)
            self.assertNotIn(0, lost)
            self.assertNotIn(len(steps) - 1, lost)
            self.assertTrue(all(b - a > 1 for a, b in zip(lost, lost[1:])))
        # Windows and BSD resend everything after the last confirmed byte.
        for strategy in (BY_NAME['disorder'], BY_NAME['records-disorder']):
            steps = plan(client_hello(), strategy)
            self.assertNotIn(b'blocked.test', b''.join(step.data for step in steps[1:]))

    def test_the_urgent_byte_is_never_added_to_plain_http(self):
        # Cloudflare and others read it as a part of the Host header: the request hangs or gets another site.
        http = f'GET / HTTP/1.1\r\nHost: {SITE}\r\n\r\n'.encode()
        for strategy in (BY_NAME['oob'], BY_NAME['records-oob'], Strategy(oob=True)):
            self.assertEqual([step.urgent for step in plan(client_hello(), strategy)], [True, False])
            steps = plan(http, strategy)
            self.assertEqual([step.urgent for step in steps], [False, False])
            self.assertFalse([step for step in steps if b'blocked.test' in step.data])

    def test_other_bytes_and_missing_names_go_out_unchanged(self):
        for data in (b'SSH-2.0-client\r\n', b'\x00\x01\x02', b'GET / HTTP/1.0\r\n\r\n',
                     b'POST / HTTP/1.0\r\n\r\n\r\nHost: body.test\r\n'):
            for strategy in (*DEFAULTS, None):
                self.assertEqual([step.data for step in plan(data, strategy)], [data])
        nameless = client_hello('127.0.0.1')
        for strategy in DEFAULTS:
            self.assertEqual(b''.join(step.data for step in plan(nameless, strategy)), nameless)

    def test_beginning_of_a_flight_is_recognized(self):
        for data, more in ((b'G', True), (b'GET / HTTP/1.1\r\nHost: a', True), (b'GET / HTTP/1.1\r\n\r\n', False),
                           (b'EHLO x\r\n', False), (client_hello()[:9], True), (client_hello(), False),
                           (b'GET /' + b'a' * ds.MAX_HEAD, False)):
            self.assertIs(ds.needs_more(data), more, data[:20])

    def test_unsupported_tricks_are_filtered(self):
        both = Strategy(split_at=(1,), disorder=True, oob=True)
        self.assertFalse(ds.supported(BY_NAME['disorder'], frozenset({'oob'})))
        self.assertFalse(ds.supported(BY_NAME['oob'], frozenset({'disorder'})))
        self.assertFalse(ds.supported(both, frozenset({'disorder', 'oob'})))
        self.assertTrue(ds.supported(both, frozenset({'disorder', 'oob', 'disorder_oob'})))
        self.assertTrue(ds.supported(BY_NAME['split'], frozenset()))
        with patch.object(ds, 'capabilities', lambda: frozenset({'oob'})):
            self.assertEqual(ds.usable(), tuple(item for item in DEFAULTS if not item.disorder))
        ds._measure.cache_clear()
        with patch.object(ds.sys, 'platform', 'darwin'):
            self.assertNotIn('disorder_oob', ds.capabilities())
        ds._measure.cache_clear()

    def test_a_failed_measurement_is_not_remembered(self):
        ds._measure.cache_clear()
        with patch.object(ds, '_pair', side_effect=OSError(24, 'Too many open files')):
            self.assertEqual(ds.capabilities(), frozenset())
        self.assertIn('disorder', ds.capabilities())


def segments_sent(sock):
    """Data segments of this connection according to the kernel, or None."""
    if sys.platform == 'darwin':                    # struct tcp_connection_info, tcpi_txpackets
        return struct.unpack_from('=Q', sock.getsockopt(socket.IPPROTO_TCP, 0x106, 256), 56)[0]
    if sys.platform.startswith('linux'):            # struct tcp_info, tcpi_data_segs_out since 4.6
        info = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
        return struct.unpack_from('=I', info, 156)[0] if len(info) >= 160 else None
    return None


class LoggedSocket(socket.socket):
    """A connected TCP socket that records what the strategy asks of the system."""

    refuse_ttl = False
    accept = None               # upper bound of one send call
    queue = None                # bytes that Linux reports as not sent yet, one item per look. None asks the system

    def send(self, data, flags=0):
        self.log.append(('oob' if flags else 'send', bytes(data)))
        if self.accept is not None:
            data, self.accept = data[:self.accept], None
            if not data:
                raise BlockingIOError
        return super().send(data, flags)

    def setsockopt(self, level, option, value):
        if self.refuse_ttl:
            raise OSError('refused')
        self.log.append(('ttl', value))
        return super().setsockopt(level, option, value)

    def getsockopt(self, level, option, *size):
        if size != (148,) or self.queue is None:
            return super().getsockopt(level, option, *size)
        self.log.append(('queue', left := next(self.queue)))
        return bytes(144) + left.to_bytes(4, sys.byteorder)


class TransmitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        left, self.peer = self.pair()
        self.sock = LoggedSocket(fileno=left.detach())
        self.sock.setblocking(False)
        self.sock.log = []
        self.addCleanup(self.peer.close)
        self.addCleanup(self.sock.close)

    @staticmethod
    def pair():
        left, right = ds._pair()
        left.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)      # as `connect` does and `transmit` expects
        return left, right

    def receive(self, size, peer=None):
        data = b''
        while len(data) < size:
            data += (peer or self.peer).recv(size + 8 - len(data))
        return data

    async def test_every_step_leaves_as_its_own_segment(self):
        with socket.create_server(('127.0.0.1', 0)) as server:
            for strategy in ds.usable():
                with await ds.connect(('127.0.0.1',), server.getsockname()[1], 5) as sock, server.accept()[0] as peer:
                    self.assertTrue(sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
                    before = segments_sent(sock)
                    if before is None:
                        self.skipTest('no segment counter on this system')
                    steps = plan(client_hello(), strategy)
                    self.assertTrue(await ds.transmit(sock, steps))
                    peer.settimeout(5)
                    size = 0
                    while size < sum(len(step.data) for step in steps):
                        size += len(peer.recv(65536))
                    self.assertEqual(segments_sent(sock) - before, len(steps), strategy.name)

    async def test_only_the_lost_segment_has_one_hop(self):
        normal = self.sock.getsockopt(socket.IPPROTO_IP, socket.IP_TTL)
        self.assertTrue(await ds.transmit(self.sock, [ds.Step(b'aa'), ds.Step(b'bb', lost=True), ds.Step(b'cc')]))
        self.assertEqual(self.sock.log,
                         [('send', b'aa'), ('ttl', 1), ('send', b'bb'), ('ttl', normal), ('send', b'cc')])
        self.assertEqual(self.receive(6), b'aabbcc')

    async def test_a_refused_hop_limit_falls_back_to_a_plain_send(self):
        self.sock.refuse_ttl = True
        self.assertFalse(await ds.transmit(self.sock, [ds.Step(b'aa'), ds.Step(b'bb', lost=True), ds.Step(b'cc')]))
        self.assertEqual(self.receive(6), b'aabbcc')

    async def test_on_linux_the_next_step_and_the_ttl_wait_for_an_empty_queue(self):
        # tcp_autocorking keeps a small write in the queue while the network card holds the previous one.
        normal = self.sock.getsockopt(socket.IPPROTO_IP, socket.IP_TTL)
        self.enterContext(patch.object(ds.sys, 'platform', 'linux'))
        self.enterContext(patch.object(ds.socket, 'TCP_INFO', 11, create=True))
        steps = [ds.Step(b'aa'), ds.Step(b'bb', lost=True), ds.Step(b'cc')]
        self.sock.queue = iter((2, 0, 2, 2, 0, 0))
        self.assertTrue(await ds.transmit(self.sock, steps))
        self.assertEqual(self.sock.log, [
            ('send', b'aa'), ('queue', 2), ('queue', 0),
            ('ttl', 1), ('send', b'bb'), ('queue', 2), ('queue', 2), ('queue', 0), ('ttl', normal), ('queue', 0),
            ('send', b'cc')])
        self.assertEqual(self.receive(6), b'aabbcc')
        # A queue that stays full is reported, limited in time and loses nothing.
        with patch.object(ds, '_QUEUE_TIME', 3):
            for stuck in (iter(lambda: 2, None), iter((0, 2, 2, 2, 2, 0))):
                self.sock.queue = stuck
                self.assertFalse(await asyncio.wait_for(ds.transmit(self.sock, steps), 5))
                self.assertEqual(self.receive(6), b'aabbcc')
        self.assertEqual(self.sock.getsockopt(socket.IPPROTO_IP, socket.IP_TTL), normal)

    async def test_partial_and_blocked_sends_lose_nothing(self):
        for limit in (0, 1):
            self.sock.accept = limit
            self.assertTrue(await ds.transmit(self.sock, [ds.Step(b'abc'), ds.Step(b'def')]))
            self.assertEqual(self.receive(6), b'abcdef')
        self.sock.accept = 1
        self.assertFalse(await ds.transmit(self.sock, [ds.Step(b'abc', lost=True), ds.Step(b'def')]))
        self.assertEqual(self.receive(6), b'abcdef')

    async def test_partial_urgent_write_ends_the_connection(self):
        self.sock.accept = 2
        with self.assertRaises(ConnectionError):
            await ds.transmit(self.sock, [ds.Step(b'abc', urgent=True), ds.Step(b'def')])

    @unittest.skipUnless('oob' in ds.capabilities(), 'no urgent data on this system')
    async def test_urgent_byte_is_visible_to_a_naive_inspector_but_not_to_the_application(self):
        hello = client_hello()
        steps = plan(hello, BY_NAME['oob'])
        self.assertTrue(await ds.transmit(self.sock, steps))
        self.assertEqual(self.receive(len(hello)), hello)
        # A new connection for the inspector: Windows also returns the unread urgent byte of the first one.
        left, peer = self.pair()
        with left, peer:
            peer.setsockopt(socket.SOL_SOCKET, socket.SO_OOBINLINE, 1)
            left.setblocking(False)
            self.assertTrue(await ds.transmit(left, steps))
            self.assertEqual(self.receive(len(hello) + 1, peer), steps[0].data + b'a' + steps[1].data)


class ProxyTests(Loopback):
    async def test_censor_blocks_the_plain_connection_and_every_strategy_passes(self):
        async with Censor(await self.site()) as censor:
            self.enterContext(self.pace(censor))
            async with self.proxy(None) as proxy:
                with self.assertRaises((OSError, EOFError)):
                    await self.fetch(proxy, censor.port)
                self.assertEqual((censor.blocked, self.served), (1, []))
                self.assertEqual(proxy.state()['changed'], 0)
                for strategy in ds.usable():
                    with self.subTest(strategy=strategy.name):
                        proxy.use(strategy)
                        self.assertEqual(await self.fetch(proxy, censor.port), BODY)
                        flight = censor.flights[-1]
                        # A finished TLS 1.3 handshake also proves that both ends hashed the same ClientHello.
                        self.assertIn(NAME, handshake(b''.join(flight)))
                        if strategy.split_at or strategy.segments:
                            self.assertNotIn(b'blocked.test', flight[0])
                            self.assertNotIn(b'blocked.test', flight[1])
                self.assertEqual(censor.blocked, 1)
                state = proxy.state()
                self.assertEqual((state['changed'], state['degraded']), (len(ds.usable()), 0))

    async def test_a_censor_that_joins_segments_is_passed_only_by_record_cutting(self):
        async with Censor(await self.site(b'ok'), 'record') as censor, self.proxy() as proxy:
            self.enterContext(self.pace(censor))
            for strategy in (BY_NAME['split'], BY_NAME['segments'], BY_NAME['records'], BY_NAME['records-split']):
                proxy.use(strategy)
                if strategy.tls_records:
                    self.assertEqual(await self.fetch(proxy, censor.port), b'ok')
                else:
                    with self.assertRaises((OSError, EOFError)):
                        await self.fetch(proxy, censor.port)
            self.assertEqual(censor.blocked, 2)

    async def test_second_hello_after_a_retry_request_is_cut_too(self):
        async with Censor(await self.site(b'ok', curve='secp521r1')) as censor, self.proxy() as proxy:
            self.enterContext(self.pace(censor))
            self.assertEqual(await self.fetch(proxy, censor.port), b'ok')
            self.assertEqual(proxy.state()['changed'], 2)
            self.assertEqual(b''.join(censor.flights[-1]).count(b'blocked.test'), 2)

    async def test_hello_arriving_in_pieces_is_collected_before_cutting(self):
        got = asyncio.get_running_loop().create_future()
        hello = client_hello()

        async def site(reader, writer):
            got.set_result(await reader.readexactly(len(hello)))
        port = await self.listen(site)
        plans = []
        self.enterContext(patch.object(desync, 'plan', lambda data, item: plans.append(data) or plan(data, item)))
        async with self.proxy(BY_NAME['split-first']) as proxy:
            reader, writer = await self.open(proxy)
            writer.write(f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n'.encode())
            await reader.readuntil(b'\r\n\r\n')
            for piece in (hello[:3], hello[3:900], hello[900:]):
                writer.write(piece)
                await asyncio.sleep(.02)
            self.assertEqual(await asyncio.wait_for(got, 5), hello)
        self.assertEqual(plans, [hello])

    async def test_unfinished_hello_and_server_first_protocols_are_not_held_back(self):
        self.enterContext(patch.object(desync, '_FLIGHT_TIME', .05))

        async def banner(reader, writer):
            writer.write(b'220 ready\r\n')
            writer.write(b'<' + await reader.readexactly(5) + b'>')
            await writer.drain()
            writer.write_eof()
        port = await self.listen(banner)
        async with self.proxy() as proxy:
            reader, writer = await self.open(proxy)
            writer.write(f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n'.encode())
            async with asyncio.timeout(5):
                await reader.readuntil(b'\r\n\r\n')
                self.assertEqual(await reader.readexactly(11), b'220 ready\r\n')
                writer.write(client_hello()[:5])
                self.assertEqual(await reader.readexactly(7), b'<' + client_hello()[:5] + b'>')

    async def test_half_close_passes_in_both_directions(self):
        async def digest(reader, writer):
            data = await reader.read()              # answers only after the client has finished
            writer.write(hashlib.sha256(data).digest())
            await writer.drain()
            writer.write_eof()
        port, data = await self.listen(digest), random.Random(1).randbytes(300_000)
        async with self.proxy() as proxy:
            request = b'\x05\x01\0' + b'\x05\x01\0\x03' + bytes([len(NAME)]) + NAME + port.to_bytes(2, 'big')
            reply = await self.ask(proxy, request + data, half_close=True)
            self.assertEqual(reply, b'\x05\0' + b'\x05\0\0\x01' + bytes(6) + hashlib.sha256(data).digest())
            self.assertEqual(proxy.state()['bytes_up'], len(data))

    async def test_silence_after_a_half_close_ends_even_when_other_connections_are_busy(self):
        self.enterContext(patch.object(desync, '_HALF_OPEN_TIME', .4))

        async def chat(reader, writer):
            while await reader.read(1):
                writer.write(b'.')
            await asyncio.sleep(60)
        port = await self.listen(chat)
        request = f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n'.encode()
        async with self.proxy(None) as proxy:
            busy, busy_writer = await self.open(proxy)
            busy_writer.write(request)
            await busy.readuntil(b'\r\n\r\n')

            async def talk():
                while True:
                    busy_writer.write(b'x')
                    await busy.readexactly(1)
                    await asyncio.sleep(.01)
            talking = asyncio.ensure_future(talk())
            self.addCleanup(talking.cancel)
            reply = await self.ask(proxy, request + b'x', half_close=True)
            self.assertTrue(reply.endswith(b'\r\n\r\n.'), reply)
            self.assertFalse(talking.done())
            self.assertEqual(proxy.state()['active'], 1)
            talking.cancel()

    async def test_an_early_answer_survives_a_refused_upload(self):
        async def refuse(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 413 Too Large\r\n\r\n')
            await writer.drain()
            writer.write_eof()
            await reader.read(1000)
        port = await self.listen(refuse)

        async def broken(*_):
            raise ConnectionResetError
        async with self.proxy() as proxy:
            with patch.object(asyncio.get_running_loop(), 'sock_sendall', broken):
                reply = await self.ask(proxy, f'POST http://{SITE}:{port}/ HTTP/1.1\r\nContent-Length: 9\r\n\r\n'
                                              'body body'.encode())
        self.assertEqual(reply, b'HTTP/1.1 413 Too Large\r\n\r\n')

    async def test_a_slow_reader_limits_what_the_proxy_takes(self):
        total = 48 << 20
        block = bytes(1 << 20)

        async def flood(reader, writer):
            for _ in range(total >> 20):
                writer.write(block)
                await writer.drain()
            writer.write_eof()
            await reader.read()
        port = await self.listen(flood)
        async with self.proxy(None) as proxy:
            reader, writer = await self.open(proxy)
            writer.write(f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n'.encode())
            await reader.readuntil(b'\r\n\r\n')
            taken = -1
            while taken != proxy.state()['bytes_down']:
                taken = proxy.state()['bytes_down']
                await asyncio.sleep(.15)
            self.assertLess(taken, total // 2)
            size = 0
            async with asyncio.timeout(10):
                while data := await reader.read(1 << 20):
                    size += len(data)
            self.assertEqual(size, total)

    async def test_plain_http_is_rewritten_and_its_body_passes_unchanged(self):
        async def echo(reader, writer):
            writer.write(await reader.read())
            await writer.drain()
        port = await self.listen(echo)
        head = (f'POST http://user:pw@{SITE}:{port}/a?b=1#c HTTP/1.1\r\nHost: other.test\r\n'
                f'Proxy-Connection: keep-alive\r\nConnection: keep-alive\r\nUpgrade: h2c\r\nX-Keep: Yes\r\n').encode()
        sent = (f'POST /a?b=1 HTTP/1.1\r\nhoSt: {SITE}:{port}\r\nX-Keep: Yes\r\n').encode()
        async with self.proxy(BY_NAME['split-first']) as proxy:
            for framing, body in ((b'Content-Length: 5\r\n', b'body!'), (b'', b''),
                                  (b'Transfer-Encoding: chunked\r\n', b'4;x=1\r\nbody\r\n0\r\nT: 1\r\n\r\n')):
                with self.subTest(framing=framing):
                    reader, writer = await self.open(proxy)
                    writer.write(head + framing + b'\r\n' + body)
                    writer.write_eof()
                    self.assertEqual(await asyncio.wait_for(reader.read(), 5),
                                     sent + framing + b'Connection: close\r\n\r\n' + body)

    async def test_pipelined_request_for_another_site_is_dropped(self):
        seen = asyncio.get_running_loop().create_future()

        async def site(reader, writer):
            data = await reader.readuntil(b'\r\n\r\n')
            try:
                data += await asyncio.wait_for(reader.read(1000), .15)
            except TimeoutError:
                pass
            seen.set_result(data)
            writer.write(b'HTTP/1.1 204 No Content\r\n\r\n')
            await writer.drain()
        port = await self.listen(site)
        async with self.proxy() as proxy:
            reader, writer = await self.open(proxy)
            writer.write(f'GET http://{SITE}:{port} HTTP/1.1\r\n\r\nGET http://second.test/ HTTP/1.1\r\n\r\n'.encode())
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'HTTP/1.1 204 No Content\r\n\r\n')
        self.assertEqual(await seen, f'GET / HTTP/1.1\r\nHost: {SITE}:{port}\r\nConnection: close\r\n\r\n'.encode())

    async def test_bad_requests_and_unreachable_sites_get_exact_answers(self):
        with socket.create_server(('127.0.0.1', 0)) as closed:
            port = closed.getsockname()[1]
        socks = b'\x05\x01\0\x05%c\0'
        async with self.proxy() as proxy:
            for request, status in (('GET / HTTP/1.1\r\n\r\n', 400), ('CONNECT nohost HTTP/1.1\r\n\r\n', 400),
                                    ('GET https://a.test/ HTTP/1.1\r\n\r\n', 400), ('\x16\x03\r\n\r\n', 400),
                                    ('GET http://a.test/ HTTP/1.1\r\nA : b\r\n\r\n', 400),
                                    ('POST http://a.test/ HTTP/1.1\r\nContent-Length: 1\r\n'
                                     'Transfer-Encoding: chunked\r\n\r\n', 400),
                                    ('CONNECT unknown.test:443 HTTP/1.1\r\n\r\n', 502),
                                    (f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n', 502),
                                    (f'CONNECT 127.0.0.1:{proxy.port} HTTP/1.1\r\n\r\n', 403)):
                with self.subTest(request=request):
                    reply = await self.ask(proxy, request.encode('latin-1'))
                    self.assertEqual(reply.split(b' ')[1], str(status).encode())
                    self.assertNotIn(b'.test', reply)
            address = b'\x01\x7f\0\0\x01'
            for request, reply in ((socks % 1 + address + port.to_bytes(2, 'big'), 5),
                                   (socks % 3 + address + port.to_bytes(2, 'big'), 7),
                                   (socks % 1 + address + proxy.port.to_bytes(2, 'big'), 2),
                                   (socks % 1 + b'\x03\x06a.test\x01\xbb', 4), (socks % 1 + b'\x09', 8)):
                self.assertEqual((await self.ask(proxy, request))[2:4], bytes([5, reply]))
            self.assertEqual(proxy.state()['failed'], 6)

    async def test_password_is_needed_on_every_protocol(self):
        async def hi(_, writer):
            writer.write(b'hi')
            await writer.drain()
        port = await self.listen(hi)
        address = b'\x05\x01\0\x01\x7f\0\0\x01' + port.to_bytes(2, 'big')
        async with self.proxy(password='s3cret') as proxy:
            for given, status in ((None, b'407'), ('user:wrong', b'407'), ('any:s3cret', b'200')):
                line = f'Proxy-Authorization: Basic {base64.b64encode(given.encode()).decode()}\r\n' if given else ''
                reply = await self.ask(proxy, f'CONNECT 127.0.0.1:{port} HTTP/1.1\r\n{line}\r\n'.encode())
                self.assertEqual(reply.split(b' ')[1], status)
                self.assertEqual(b'Proxy-Authenticate: Basic' in reply, status == b'407')
            self.assertEqual(await self.ask(proxy, b'\x05\x01\0' + address), b'\x05\xff')
            self.assertEqual(await self.ask(proxy, b'\x05\x01\x02\x01\x01u\x05wrong' + address), b'\x05\x02\x01\x01')
            reply = await self.ask(proxy, b'\x05\x02\0\x02\x01\x01u\x06s3cret' + address)
            self.assertEqual(reply, b'\x05\x02\x01\0\x05\0\0\x01' + bytes(6) + b'hi')
            self.assertNotIn('s3cret', repr(proxy) + str(proxy.state()))

    async def test_listening_rules(self):
        async with self.proxy() as proxy:
            with self.assertRaisesRegex(UnblockError, 'already_running'):
                await proxy.start()
            for options, code in (((proxy.port,), 'port_busy'), ((0, '0.0.0.0'), 'password_required'),
                                  ((0, 'example.org'), 'invalid_server'), ((65536,), 'invalid_port'),
                                  ((-1,), 'invalid_port'), ((None,), 'invalid_port')):
                other = Proxy(resolver=Resolve())
                with self.assertRaisesRegex(UnblockError, code):
                    await other.start(*options)
                self.assertFalse(other.state()['running'])
        self.assertFalse(proxy.state()['running'])
        self.assertIsNone(proxy.port)
        await proxy.start()                         # a closed proxy can start again
        self.assertTrue(proxy.state()['running'])
        await proxy.close()

    async def test_overlapping_start_and_close_leave_no_listener(self):
        async def refused(port):
            with self.assertRaises(OSError):
                await asyncio.open_connection('127.0.0.1', port)
        proxy = Proxy(resolver=Resolve())
        port, error = await asyncio.gather(proxy.start(), proxy.start(), return_exceptions=True)
        self.assertEqual((port, error.code), (proxy.port, 'already_running'))
        await proxy.close()
        await refused(port)
        starting = asyncio.ensure_future(proxy.start())
        await asyncio.sleep(0)
        await proxy.close()
        port = await starting
        self.assertFalse(proxy.state()['running'])
        await refused(port)
        cancelled = 0
        for turns in range(8):                      # stop the start at each of its waiting points
            starting = asyncio.ensure_future(proxy.start(port))
            for _ in range(turns):
                await asyncio.sleep(0)
            starting.cancel()
            await asyncio.gather(starting, return_exceptions=True)
            if starting.cancelled():
                cancelled += 1
                self.assertFalse(proxy.state()['running'])
                await refused(port)
            await proxy.close()
        self.assertTrue(1 < cancelled < 8, cancelled)

    async def test_other_computers_cannot_reach_another_interface_of_this_one(self):
        got = []

        async def service(reader, _):
            got.append(await reader.read())
        port = await self.listen(service)
        proxy = Proxy(resolver=Resolve(), password='x')
        await proxy.start(0, '0.0.0.0')
        self.addAsyncCleanup(proxy.close)
        # The address is not known as an own one before the connection, like the address of a second network card.
        self.enterContext(patch.object(Proxy, '_forbidden', lambda *_: False))
        reply = await self.ask(proxy, f'CONNECT 127.0.0.1:{port} HTTP/1.1\r\nProxy-Authorization: Basic Ong=\r\n\r\n'
                                      'hello'.encode())
        self.assertIn(b' 403 ', reply)
        self.assertEqual(got, [b''])
        self.assertFalse(desync._same_computer(SimpleNamespace(getsockname=lambda: ('192.168.1.5', 50000),
                                                               getpeername=lambda: ('203.0.113.7', 443))))
        with socket.socket() as unconnected:
            self.assertFalse(desync._same_computer(unconnected))

    async def test_other_computers_cannot_reach_local_services(self):
        proxy = Proxy(resolver=Resolve(), password='x')
        await proxy.start(0, '0.0.0.0')
        self.addAsyncCleanup(proxy.close)
        token = base64.b64encode(b':x').decode()
        reply = await self.ask(proxy, f'CONNECT {SITE}:22 HTTP/1.1\r\n'
                                      f'Proxy-Authorization: Basic {token}\r\n\r\n'.encode())
        self.assertIn(b' 403 ', reply)

    async def test_the_closest_rule_wins(self):
        special, common = BY_NAME['records'], BY_NAME['split']
        proxy = Proxy(common, rules={'Example.org': None, 'video.example.org': special}, resolver=Resolve())
        for name, expected in (('example.org', None), ('www.example.org', None), ('a.video.example.org', special),
                               ('notexample.org', common), ('org', common), ('Video.Example.org.', special)):
            self.assertIs(proxy.strategy_for(name), expected, name)
        proxy.forget('example.org')
        self.assertIs(proxy.strategy_for('www.example.org'), common)
        self.assertNotIn('example', str(proxy.state()))
        with self.assertRaisesRegex(UnblockError, 'invalid_strategy'):
            proxy.use('split')

    async def test_limit_and_close(self):
        ended = asyncio.Event()

        async def wait(reader, _):
            try:
                await reader.read()
            finally:
                ended.set()
        port = await self.listen(wait)
        before = len(asyncio.all_tasks())
        async with self.proxy(limit=1) as proxy:
            reader, writer = await self.open(proxy)
            writer.write(f'CONNECT {SITE}:{port} HTTP/1.1\r\n\r\n'.encode())
            await reader.readuntil(b'\r\n\r\n')
            with self.assertRaises((OSError, EOFError)):
                extra, extra_writer = await self.open(proxy)
                extra_writer.write(b'\x05\x01\0')
                await asyncio.wait_for(extra.readexactly(1), 5)
            state = proxy.state()
            self.assertEqual((state['active'], state['total'], state['rejected']), (1, 1, 1))
            self.assertNotIn('blocked', str(state))
            await proxy.close()
            await asyncio.wait_for(ended.wait(), 5)
            self.assertEqual(proxy.state()['active'], 0)
            with self.assertRaises(OSError):
                await asyncio.open_connection('127.0.0.1', port=writer.get_extra_info('peername')[1])
        await asyncio.sleep(.05)
        self.assertLessEqual(len(asyncio.all_tasks()), before)

    async def test_connect_timeout_is_reported(self):
        async def never(*_):
            await asyncio.sleep(60)
        self.enterContext(patch.object(ds, '_dial', never))
        async with self.proxy(connect_timeout=.05) as proxy:
            self.assertIn(b' 504 ', await self.ask(proxy, b'CONNECT 127.0.0.1:9 HTTP/1.1\r\n\r\n'))


class RaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_success_wins_and_the_rest_is_released(self):
        events = []

        async def run(name, delay, error=None):
            events.append('start ' + name)
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                events.append('cancel ' + name)
                raise
            if error:
                raise error
            return name

        def job(*args):
            return lambda: run(*args)
        self.assertEqual(await ds.race([job('a', 0, OSError()), job('b', 9), job('c', .01), job('d', 0)], .05), 'c')
        self.assertEqual(events, ['start a', 'start b', 'start c', 'cancel b'])
        with self.assertRaisesRegex(OSError, 'last'):
            await ds.race([job('a', 0, OSError('one')), job('b', 0, OSError('last'))], 5)
        with self.assertRaises(OSError):
            await ds.race([], 1)

    async def test_simultaneous_winners_are_discarded(self):
        async def instant(name):
            return name

        async def pair(tasks, **_):
            return await wait(tasks, return_when=asyncio.ALL_COMPLETED)
        wait, dropped = asyncio.wait, []
        gate = asyncio.Event()

        async def slow():
            await gate.wait()
            return 'slow'

        async def opener():
            gate.set()
            return 'opener'
        with patch.object(ds.asyncio, 'wait', lambda tasks, timeout, return_when: wait(
                tasks, timeout=timeout, return_when=asyncio.ALL_COMPLETED if len(tasks) > 1 else return_when)):
            winner = await ds.race([slow, opener], .02, dropped.append)
        self.assertEqual({winner, *dropped}, {'slow', 'opener'})
        self.assertEqual(await ds.race([lambda: instant('x')], 1), 'x')


def dns_answer(query, records=(), flags=0x8180, question=None):
    """A wire answer. A record is (type, ttl, data) for the asked name through a pointer."""
    body = b''.join(b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, ttl, len(data)) + data for kind, ttl, data in records)
    return query[:2] + struct.pack('!5H', flags, 1, len(records), 0, 0) + (question or query[12:]) + body


def packed(address):
    return ipaddress.ip_address(address).packed


class ResolverTests(Loopback):
    def setUp(self):
        self.queries = []
        self.reply = lambda query, kind: dns_answer(query, [(1, 60, packed('93.184.216.34'))] if kind == 1 else [])

    def answer(self, query):
        self.queries.append(query)
        return self.reply(query, int.from_bytes(query[-4:-2], 'big'))

    async def doh(self):
        async def serve(reader, writer):
            while head := await reader.readuntil(b'\r\n\r\n'):
                self.head = head
                size = int(head.lower().split(b'content-length: ')[1].split(b'\r\n')[0])
                data = self.answer(await reader.readexactly(size))
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
                             b'Content-Length: %d\r\n\r\n' % len(data) + data)
        return DnsServer('127.0.0.1', port=await self.listen(serve, ssl=server_context()))

    async def dot(self):
        async def serve(reader, writer):
            answers = []
            for _ in range(2):
                size, = struct.unpack('!H', await reader.readexactly(2))
                answers.append(self.answer(await reader.readexactly(size)))
            for data in reversed(answers):          # RFC 7858 allows any order
                writer.write(struct.pack('!H', len(data)) + data)
            await reader.read()
        return DnsServer('127.0.0.1', kind='dot', port=await self.listen(serve, ssl=server_context()))

    def resolver(self, *servers, **options):
        options.setdefault('context', client_context())
        resolver = Resolver(servers, timeout=options.pop('timeout', 5), **options)
        self.addAsyncCleanup(resolver.close)
        return resolver

    async def test_doh_question_answer_and_cache(self):
        resolver = self.resolver(await self.doh())
        for name in ('Example.org', 'example.org.'):
            self.assertEqual(await resolver.resolve(name), ('93.184.216.34',))
        self.assertEqual(sorted(self.queries), [struct.pack('!6H', 0, 0x100, 1, 0, 0, 0) + b'\x07example\x03org\0'
                                                + struct.pack('!HH', kind, 1) for kind in (1, 28)])
        self.assertTrue(self.head.startswith(b'POST /dns-query HTTP/1.1\r\n'))
        now = desync.time.monotonic()
        with patch.object(desync.time, 'monotonic', lambda: now + 61):
            await resolver.resolve('example.org')
        self.assertEqual(len(self.queries), 4)

    async def test_dot_matches_answers_by_identifier(self):
        six = '2606:2800:220:1::1'
        self.reply = lambda query, kind: dns_answer(
            query, [(5, 60, b'\x01x\0'), (1, 60, packed('93.184.216.34'))] if kind == 1 else [(28, 60, packed(six))])
        resolver = self.resolver(await self.dot())
        self.assertEqual(await resolver.resolve('example.org'), ('93.184.216.34', six))

    async def test_stub_addresses_unknown_names_and_foreign_answers_fail(self):
        cases = ((lambda query, kind: dns_answer(query, [(1, 60, packed('10.10.34.34')), (1, 60, packed('127.0.0.1'))]),
                  'dns_not_found'),
                 (lambda query, kind: dns_answer(query, flags=0x8183), 'dns_not_found'),
                 (lambda query, kind: dns_answer(query, flags=0x8182), 'dns_failed'),
                 (lambda query, kind: dns_answer(query, [(1, 60, packed('93.184.216.34'))],
                                                 question=b'\x07another' + query[20:]), 'dns_failed'),
                 (lambda query, kind: dns_answer(query, [(1, 60, packed('93.184.216.34'))])[:-2], 'dns_failed'),
                 (lambda query, kind: b'', 'dns_failed'))
        server = await self.doh()
        for reply, code in cases:
            self.reply = reply
            with self.subTest(code=code), self.assertRaises(UnblockError) as caught:
                await self.resolver(server).resolve('example.org')
            self.assertEqual(caught.exception.code, code)

    async def test_certificate_is_checked_and_system_dns_is_only_used_on_request(self):
        server, asked = await self.doh(), []

        async def system(name, *_, **__):
            asked.append(name)
            return [(2, 1, 6, '', ('192.168.7.7', 0))]
        with patch.object(asyncio.get_running_loop(), 'getaddrinfo', system):
            strict = self.resolver(server, context=ssl.create_default_context())
            with self.assertRaisesRegex(UnblockError, 'dns_failed'):
                await strict.resolve('example.org')
            self.assertEqual((asked, self.queries), ([], []))
            relaxed = self.resolver(server, context=ssl.create_default_context(), system=True)
            self.assertEqual(await relaxed.resolve('example.org'), ('192.168.7.7',))
            self.assertEqual(asked, ['example.org'])

    async def test_an_answer_of_our_own_card_is_not_an_address(self):
        async def system(name, *_, **__):
            return [(2, 1, 6, '', ('198.18.0.7', 0)), (30, 1, 6, '', ('fdfe:dcba:9877::7', 0, 0, 0))]
        with patch.object(asyncio.get_running_loop(), 'getaddrinfo', system):
            resolver = self.resolver(await self.doh(), context=ssl.create_default_context(), system=True)
            with patch.object(desync.desync_strategy, 'outside', lambda sock: None):
                with self.assertRaisesRegex(UnblockError, 'dns_failed'):    # Or the proxy would call itself for ever.
                    await resolver.resolve('example.org')
            # The card of another program does lead somewhere.
            with patch.object(desync.desync_strategy, 'outside', None):
                self.assertEqual(await resolver.resolve('example.net'), ('198.18.0.7', 'fdfe:dcba:9877::7'))

    async def test_local_names_never_leave_the_network(self):
        resolver = self.resolver(await self.doh())
        self.assertEqual(await resolver.resolve('localhost'), ('127.0.0.1', '::1'))
        self.assertEqual(await resolver.resolve('192.0.2.5'), ('192.0.2.5',))
        for name in ('router', 'nas.local', 'hidden.onion'):
            with self.assertRaisesRegex(UnblockError, 'dns_not_found'):
                await resolver.resolve(name)
        self.assertEqual(self.queries, [])

    async def test_a_missing_name_does_not_wait_for_a_blocked_server(self):
        async def silent(reader, _):
            await reader.read()
        blocked = DnsServer('127.0.0.1', kind='dot', port=await self.listen(silent, ssl=server_context()))
        self.enterContext(patch.object(desync, '_SECOND_OPINION', .1))
        self.reply = lambda query, kind: dns_answer(query, flags=0x8183)
        resolver = self.resolver(await self.doh(), blocked, timeout=60)
        for _ in range(2):
            with self.assertRaisesRegex(UnblockError, 'dns_not_found'):
                await asyncio.wait_for(resolver.resolve('example.org'), 5)
        self.assertEqual(len(self.queries), 2)      # the second answer came from the cache

    async def test_another_server_can_still_know_a_missing_name(self):
        self.reply = lambda query, kind: (
            dns_answer(query, flags=0x8183) if len(self.queries) < 3
            else dns_answer(query, [(1, 60, packed('93.184.216.34'))] if kind == 1 else []))
        resolver = self.resolver(await self.doh(), await self.dot())
        self.assertEqual(await resolver.resolve('example.org'), ('93.184.216.34',))

    async def test_next_server_answers_and_one_lookup_serves_everyone(self):
        with socket.create_server(('127.0.0.1', 0)) as closed:
            port = closed.getsockname()[1]
        resolver = self.resolver(DnsServer('127.0.0.1', port=port), await self.dot())
        callers = [asyncio.ensure_future(resolver.resolve('example.org')) for _ in range(5)]
        await asyncio.sleep(0)
        callers[0].cancel()
        results = await asyncio.gather(*callers, return_exceptions=True)
        self.assertIsInstance(results[0], asyncio.CancelledError)
        self.assertEqual(results[1:], [('93.184.216.34',)] * 4)
        self.assertEqual(len(self.queries), 2)

    async def test_close_ends_the_lookup_and_its_connection(self):
        asked, ended = asyncio.Event(), asyncio.Event()

        async def silent(reader, _):
            await reader.readexactly(2)
            asked.set()
            try:
                await reader.read()
            finally:
                ended.set()
        port = await self.listen(silent, ssl=server_context())
        resolver = self.resolver(DnsServer('127.0.0.1', kind='dot', port=port), timeout=60)
        caller = asyncio.ensure_future(resolver.resolve('example.org'))
        await asyncio.wait_for(asked.wait(), 5)
        await resolver.close()
        self.assertEqual([task for task in asyncio.all_tasks() if 'Resolver.' in repr(task.get_coro())
                          and task is not caller and not task.done()], [])
        with self.assertRaisesRegex(UnblockError, 'dns_failed'):        # the caller itself was not cancelled
            await caller
        await asyncio.wait_for(ended.wait(), 5)

    async def test_an_endless_answer_is_cut_early(self):
        sent = []

        async def flood(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n\r\n')
            while len(sent) < 256:                  # 16 MiB, more than the socket buffers hold
                writer.write(bytes(65536))
                await writer.drain()
                sent.append(1)
        server = DnsServer('127.0.0.1', port=await self.listen(flood, ssl=server_context()))
        resolver = self.resolver(server, timeout=60)
        with self.assertRaisesRegex(UnblockError, 'dns_failed'):
            await resolver.resolve('example.org')
        self.assertLess(len(sent), 256)

    async def test_each_encrypted_protocol_names_itself(self):
        chosen, start = [], asyncio.start_server

        async def listen(handler, *args, ssl=None, **options):
            ssl.set_alpn_protocols(['dot', 'http/1.1'])

            async def run(reader, writer):
                chosen.append(writer.get_extra_info('ssl_object').selected_alpn_protocol())
                await handler(reader, writer)
            return await start(run, *args, ssl=ssl, **options)
        with patch.object(asyncio, 'start_server', listen):
            servers = await self.doh(), await self.dot()
        # The first server answers SERVFAIL to both questions, so the second is asked after it.
        self.reply = lambda query, kind: dns_answer(query, *(
            ([], 0x8182) if len(self.queries) < 3 else ([(kind, 60, packed('93.184.216.34'))][:kind == 1],)))
        self.enterContext(patch.object(desync.httpx, 'create_ssl_context', lambda **_: client_context()))
        desync._trust.cache_clear()
        self.addCleanup(desync._trust.cache_clear)
        self.assertEqual(await self.resolver(*servers, context=None).resolve('example.org'), ('93.184.216.34',))
        self.assertEqual((set(chosen[:-1]), chosen[-1]), ({'http/1.1'}, 'dot'))

    def test_a_server_must_be_an_address(self):
        # A host name would be looked up through the system DNS, a typo in the kind would change the protocol.
        for options in (dict(address='dns.example'), dict(address=''), dict(address='9.9.9.9', kind='DoT')):
            with self.subTest(options=options), self.assertRaisesRegex(UnblockError, 'invalid_server'):
                DnsServer(**options)
        with self.assertRaisesRegex(UnblockError, 'invalid_port'):
            DnsServer('9.9.9.9', port=70000)
        self.assertEqual(DnsServer('2620:fe::fe', port=853).port, 853)

    def test_default_servers_are_pinned_addresses(self):
        for server in desync.DNS_SERVERS:
            self.assertTrue(ipaddress.ip_address(server.address).is_global)
        self.assertEqual({item.kind for item in desync.DNS_SERVERS if item.address == '9.9.9.9'}, {'dot'})


class FinderTests(Loopback):
    def finder(self, **options):
        options = dict(resolver=Resolve(), context=client_context(), network=lambda: 'home', parallel=1) | options
        finder = Finder(**options)
        self.addAsyncCleanup(finder.close)
        return finder

    async def test_open_site_needs_nothing_and_the_answer_is_cached_per_network(self):
        network = ['home']
        port, finder = await self.site(), self.finder(network=lambda: network[0])
        result = await finder.find(SITE, port=port)
        self.assertEqual((result.code, result.strategy, result.full_sample), ('direct', None, True))
        self.assertEqual([(item.ok, item.stage, item.bytes) for item in result.trials], [(True, 'body', 32768)])
        self.assertEqual(len(self.served), 2)
        self.assertIs(await finder.find(SITE, port=port), result)
        self.assertEqual(len(self.served), 2)
        network[0] = 'office'
        self.assertIsNot(await finder.find(SITE, port=port), result)
        await finder.find(SITE, port=port, refresh=True)
        self.assertEqual(len(self.served), 6)

    async def test_lightest_working_strategy_is_found(self):
        async with Censor(await self.site(), 'record') as censor:
            result = await self.finder().find(SITE, port=censor.port)
        self.assertEqual((result.code, result.strategy), ('found', BY_NAME['records']))
        self.assertEqual([item.strategy and item.strategy.name for item in result.trials],
                         [None, *[item.name for item in ds.usable() if not item.tls_records]][:len(result.trials) - 1]
                         + ['records'])
        self.assertEqual({(item.ok, item.code, item.stage) for item in result.trials[:-1]}, {(False, 'reset', 'tls')})
        json.dumps(result.to_dict())

    async def test_parallel_search_prefers_the_lighter_strategy(self):
        async with Censor(await self.site(), 'record') as censor:
            chosen = (BY_NAME['split'], BY_NAME['records'], BY_NAME['records-split'])
            result = await self.finder(parallel=3).find(SITE, port=censor.port, strategies=chosen)
        self.assertEqual((result.strategy, len(result.trials)), (BY_NAME['records'], 3))

    async def test_a_found_strategy_stops_the_slower_attempts_beside_it(self):
        started, stopped = [], []

        async def attempt(addresses, host, port, strategy, timeout, context):
            started.append(strategy)
            if strategy is BY_NAME['oob']:
                try:
                    await asyncio.sleep(60)
                finally:
                    stopped.append(strategy)
            ok = strategy is BY_NAME['records']
            return desync.Trial(strategy, ok, 'ok' if ok else 'reset', 'body' if ok else 'tls')
        chosen = (BY_NAME['split'], BY_NAME['records'], BY_NAME['oob'], BY_NAME['records-split'])
        with patch.object(desync, '_attempt', attempt), \
                patch.object(desync, 'capabilities', lambda: frozenset({'oob'})):
            result = await asyncio.wait_for(self.finder(parallel=3).find(SITE, strategies=chosen), 5)
        self.assertEqual((result.strategy, stopped), (BY_NAME['records'], [BY_NAME['oob']]))
        self.assertEqual(started, [None, chosen[0], chosen[1], chosen[1], chosen[2]])       # two attempts, one batch

    async def test_a_cut_after_sixteen_kilobytes_is_a_failure(self):
        # The censor cuts the download unless the first segment has one byte.
        for length in (True, False):
            async with Censor(await self.site(length=length),
                              limit=lambda chunks: None if len(chunks[0]) == 1 else 30_000) as censor:
                with self.subTest(length=length), self.pace(censor):
                    result = await self.finder().find(SITE, port=censor.port)
            self.assertEqual(result.strategy, BY_NAME['split-first'])
            cut = result.trials[1]
            self.assertEqual((cut.strategy, cut.ok, cut.stage), (BY_NAME['split'], False, 'body'))
            self.assertEqual(cut.code, 'truncated')
            self.assertTrue(12_000 < cut.bytes < cut.received <= 30_000 + 4096, cut)

    async def test_short_answers_pass_but_say_that_the_sample_was_small(self):
        result = await self.finder().find(SITE, port=await self.site(b'short'))
        self.assertEqual((result.code, result.full_sample, result.trials[0].bytes), ('direct', False, 5))

    async def test_foreign_certificate_stall_and_garbage_are_not_success(self):
        async def stall(reader, _):
            await reader.read()

        async def garbage(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'hello\r\n\r\n')
            writer.close()                  # Sends the rest first. `abort` drops what Windows has not sent yet.
            await writer.wait_closed()
        one = dict(strategies=(BY_NAME['split'],), timeout=1, attempts=1)
        port = await self.site()
        result = await self.finder(context=ssl.create_default_context()).find(SITE, port=port, **dict(one, timeout=5))
        self.assertEqual({(item.code, item.stage) for item in result.trials}, {('certificate', 'tls')})
        result = await self.finder().find(SITE, port=await self.listen(stall), **one)
        self.assertEqual((result.code, [(item.code, item.stage) for item in result.trials]),
                         ('failed', [('timeout', 'tls')] * 2))
        result = await self.finder().find(SITE, port=await self.listen(garbage, ssl=server_context()),
                                          **dict(one, timeout=5))
        self.assertEqual({(item.code, item.stage) for item in result.trials}, {('invalid_http', 'http')})

    async def test_blocked_address_ends_early_and_missing_tricks_are_named(self):
        with socket.create_server(('127.0.0.1', 0)) as closed:
            port = closed.getsockname()[1]
        result = await self.finder().find(SITE, port=port)
        self.assertEqual((result.code, len(result.trials), result.trials[0].code), ('unreachable', 1, 'refused'))
        with patch.object(desync, 'capabilities', lambda: frozenset()):
            async with Censor(await self.site(), 'record') as censor:
                result = await self.finder().find(SITE, port=censor.port, strategies=(BY_NAME['oob'],))
        self.assertEqual((result.code, result.trials[1].code), ('failed', 'unsupported'))
        with self.assertRaisesRegex(UnblockError, 'dns_not_found'):
            await self.finder().find('unknown.test')
        with self.assertRaisesRegex(UnblockError, 'invalid_strategy'):
            await self.finder().find(SITE, strategies=(None,))

    async def test_search_can_be_cancelled_from_both_sides(self):
        connected, ended = asyncio.Event(), asyncio.Event()

        async def stall(reader, _):
            connected.set()
            try:
                while await reader.read(65536):
                    pass
            finally:
                ended.set()
        port, finder = await self.listen(stall), self.finder()
        for stop, expected in ((lambda task: finder.cancel(), UnblockError), (lambda task: task.cancel(),
                                                                              asyncio.CancelledError)):
            connected.clear()
            ended.clear()
            task = asyncio.ensure_future(finder.find(SITE, port=port, timeout=30))
            await asyncio.wait_for(connected.wait(), 5)
            stop(task)
            with self.assertRaises(expected):
                await task
            await asyncio.wait_for(ended.wait(), 5)     # the socket is closed, nothing keeps running
            self.assertFalse(finder._running)

    async def test_module_function_shares_results_and_closes_its_resolver(self):
        resolvers = []

        def make(**options):
            resolvers.append(Resolve())
            return resolvers[-1]
        self.enterContext(patch.object(desync, 'Resolver', make))
        self.enterContext(patch.object(desync, '_trust', client_context))
        self.enterContext(patch.dict(desync._RESULTS, clear=True))
        self.enterContext(patch.object(desync, 'network_key', lambda: 'home'))
        port = await self.site(b'x')
        with patch.object(Finder.__init__, '__kwdefaults__', dict(Finder.__init__.__kwdefaults__, network='home')):
            first = await desync.find(SITE, port=port)
            self.assertIs(await desync.find(SITE, port=port), first)
        self.assertEqual([(len(item.asked), item.closed) for item in resolvers], [(1, True), (0, True)])

    def test_network_label_has_no_rotating_part(self):
        class Probe:
            def __init__(self, family, _):
                self.family = family

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def connect(self, address):
                pass

            def getsockname(self):
                return ('192.168.1.5', 1) if self.family == socket.AF_INET else ('2a00:1:2:3:4:5:6:7', 1, 0, 0)
        with patch.object(desync.socket, 'socket', Probe):
            self.assertEqual(desync.network_key(), '192.168.1.5 2a00:1:2:3::/64')


@unittest.skipUnless(CORE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class CoreTests(Loopback):
    async def test_mihomo_reaches_a_blocked_site_through_the_proxy(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        async with Censor(await self.site()) as censor, self.proxy(password='pw') as proxy:
            self.enterContext(self.pace(censor))
            config = {'mixed-port': port, 'bind-address': '127.0.0.1', 'allow-lan': False, 'mode': 'rule',
                      'log-level': 'warning', 'ipv6': False,
                      'proxies': [{'name': 'Desync', 'type': 'socks5', 'server': '127.0.0.1', 'port': proxy.port,
                                   'username': 'user', 'password': 'pw'}],
                      'rules': ['MATCH,Desync']}
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder, 'config.yaml')
                path.write_text(json.dumps(config))
                core = subprocess.Popen([str(resolve_pinned(Path(CORE))[0]), '-d', folder, '-f', str(path)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    async with asyncio.timeout(10):
                        while True:
                            try:
                                _, writer = await asyncio.open_connection('127.0.0.1', port)
                                writer.close()
                                break
                            except OSError:
                                self.assertIsNone(core.poll())
                                await asyncio.sleep(.05)

                    self.assertEqual(await self.fetch(SimpleNamespace(port=port), censor.port), BODY)
                finally:
                    core.terminate()
                    core.wait(10)
            self.assertEqual((censor.blocked, proxy.state()['changed']), (0, 1))


if __name__ == '__main__':
    unittest.main()
