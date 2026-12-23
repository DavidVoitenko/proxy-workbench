"""Encrypted DNS: catalog, wire format, choice by country and reversible system changes. Loopback only."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import datetime
import io
import ipaddress
import itertools
import json
import os
from pathlib import Path
import plistlib
import random
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.network.dns import lab as dns_lab, system as dns, system_apply as apply
from proxy_workbench.unblock.nodes.model import UnblockError


ROOT = Path(__file__).resolve().parents[3]
CATALOG = dns.load()
CLOUDFLARE, QUAD9 = CATALOG.resolvers['cloudflare'], CATALOG.resolvers['quad9']
HONEST = {'one.one.one.one': ['1.1.1.1'], 'dns.google': ['8.8.4.4', '8.8.8.8'], 'www.wikipedia.org': ['185.15.59.224'],
          'www.youtube.com': ['142.250.1.1'], 'www.facebook.com': ['157.240.1.35'], 'telegram.org': ['149.154.167.99']}
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
POSIX = os.name == 'posix'

FAKE_CORE = textwrap.dedent('''
    import json, os, select, signal, socket, struct, sys
    config = json.load(sys.stdin)
    if sys.argv[2] == 'stubborn':
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    with open(sys.argv[1], 'a') as log:
        log.write(json.dumps(dict(pid=os.getpid(), argv=sys.argv[2:], cwd=os.getcwd(), config=config)) + '\\n')
    if len(sys.argv) > 2 and sys.argv[2] == 'exit':
        raise SystemExit(1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    host, port = config['dns']['listen'].split(':')
    sock.bind((host, int(port)))
    socks = [sock]
    if 'tunnels' in config and sys.argv[2] != 'four':
        socks.append(socket.socket(socket.AF_INET6, socket.SOCK_DGRAM))
        socks[1].bind(('::1', int(port)))
    while True:
        sock = select.select(socks, [], [])[0][0]
        data, peer = sock.recvfrom(4096)
        if sys.argv[2] == 'mute':
            continue
        address = b'\\x01\\x01\\x01\\x01' if sys.argv[2] in ('honest', 'four', 'stubborn') else b'\\x0a\\x0a\\x22\\x22'
        head = data[:2] + struct.pack('!5H', 0x8180, 1, 1, 0, 0)
        sock.sendto(head + data[12:] + b'\\xc0\\x0c' + struct.pack('!HHIH', 1, 1, 30, 4) + address, peer)
''')


def loopback_six():
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
            sock.bind(('::1', 0))
    except OSError:
        return False
    return True


def running(pid):
    if not POSIX:
        return f'"{pid}"' in subprocess.run(['tasklist', '/fi', f'pid eq {pid}', '/fo', 'csv'], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def code_of(call, *args, **options):
    try:
        call(*args, **options)
    except UnblockError as error:
        return error.code
    return None


def reply(data, table=HONEST, *, ident=None):
    """A plain recursive answer built independently of the module under test."""
    name, end = dns_lab._read_name(data, 12)
    found = table.get(name)
    head = struct.pack('!6H', struct.unpack('!H', data[:2])[0] if ident is None else ident,
                       0x8183 if found is None else 0x8180, 1, len(found or ()), 0, 0)
    records = b''.join(b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + ipaddress.ip_address(ip).packed
                       for ip in found or ())
    return head + data[12:end + 4] + records


def certificate(folder, name):
    """One short-lived self-signed certificate that a client can trust by itself."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key, now = ec.generate_private_key(ec.SECP256R1()), datetime.datetime.now(datetime.timezone.utc)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    leaf = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(hours=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256()))
    path = Path(folder) / (name + '.pem')
    path.write_bytes(leaf.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


def contexts(path, alpn=None):
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(path)
    client = ssl.create_default_context(cafile=path)
    for context in (server, client):
        if alpn:
            context.set_alpn_protocols([alpn])
    return server, client


class H2:
    """A strict one-connection HTTP/2 peer. It records the client's frames."""

    def __init__(self, table=HONEST, status=b'\x88'):
        self.table, self.status, self.frames = table, status, []

    async def __call__(self, reader, writer):
        with contextlib.suppress(asyncio.IncompleteReadError, OSError):
            self.preface = await reader.readexactly(24)
            writer.write(dns._frame(4, 0, 0) + dns._frame(6, 0, 0, b'pingpong'))
            answers = []
            while True:
                head = await reader.readexactly(9)
                body = await reader.readexactly(int.from_bytes(head[:3], 'big'))
                kind, flags, stream = head[3], head[4], int.from_bytes(head[5:], 'big')
                self.frames.append((kind, flags, stream, body))
                if {(4, 1, 0, b''), (6, 1, 0, b'pingpong')} <= set(self.frames):
                    writer.write(b''.join(answers))         # Nothing is answered before both acknowledgements.
                    answers.clear()
                if kind != 0:
                    continue
                data = reply(body, self.table)
                # Padding, priority, a table size update and a split body are all legal.
                block = b'\x20' + self.status
                answers.append(dns._frame(1, 4 | 8 | 0x20, stream, b'\x03' + b'\0\0\0\0\x10' + block + bytes(3))
                               + dns._frame(0, 0, stream, data[:7]) + dns._frame(8, 0, 0, b'\0\0\0\x01')
                               + dns._frame(0, 1 | 8, stream, b'\x02' + data[7:] + bytes(2)))


class CatalogTest(unittest.TestCase):
    def test_the_bundled_catalog_covers_the_ordered_countries(self):
        self.assertEqual(set(CATALOG.regions), {'default', 'RU', 'BY', 'IR', 'CN', 'TR', 'KZ', 'UA'})
        for region, order in CATALOG.regions.items():
            self.assertEqual(set(order), set(CATALOG.resolvers), region)
        for item in CATALOG.resolvers.values():
            self.assertTrue(item.doh and item.dot, item.id)
            self.assertEqual({ipaddress.ip_address(value).version for value in item.addresses}, {4, 6}, item.id)
        # AdGuard's network was unreachable in most Russian measurements.
        self.assertEqual(CATALOG.ordered('ru')[0].id, 'google')
        self.assertEqual(CATALOG.ordered('RU')[-1].id, 'adguard-unfiltered')
        self.assertEqual(CATALOG.ordered('ZZ'), CATALOG.ordered())
        self.assertNotIn('quad9', [item.id for item in CATALOG.ordered('BY')])
        self.assertIn('quad9', [item.id for item in CATALOG.ordered('BY', filtering=('malware',))])

    def test_a_damaged_catalog_is_refused_as_a_whole(self):
        good = json.loads(dns.CATALOG.read_text('utf-8'))
        with tempfile.TemporaryDirectory() as folder:
            first = ('resolvers', 0)
            for number, (path, value) in enumerate((
                    ((*first, 'ipv4'), ['192.168.1.1']), ((*first, 'doh'), 'http://cloudflare-dns.com/q'),
                    ((*first, 'doh'), 'https://u:p@cloudflare-dns.com/q'), ((*first, 'dot'), '1.1.1.1#x\n'),
                    ((*first, 'extra'), 1), (('resolvers', 1, 'id'), 'cloudflare'), (('regions', 'RU'), ['nobody']),
                    (('regions', 'RU'), ['google', 'google']), (('version',), 2), (('known',), {}))):
                bad = json.loads(json.dumps(good))
                target = bad
                for part in path[:-1]:
                    target = target[part]
                target[path[-1]] = value
                file = Path(folder) / f'{number}.json'
                file.write_text(json.dumps(bad), 'utf-8')
                self.assertEqual(code_of(dns.load, file), 'invalid_dns_catalog', path)
            self.assertEqual(code_of(dns.load, Path(folder) / 'absent'), 'invalid_dns_catalog')


class MessageTest(unittest.TestCase):
    def test_the_query_and_the_answer_are_exact(self):
        self.assertEqual(dns.query('dns.google', 7), bytes.fromhex(
            '0007 0100 0001 0000 0000 0000 03646e73 06676f6f676c65 00 0001 0001'))
        sent = dns.query('dns.google', 7)
        self.assertEqual(dns.answer(reply(sent), 'dns.google', 7), dns.Answer(0, ('8.8.4.4', '8.8.8.8')))
        truncated = bytearray(reply(sent))
        truncated[2] |= 2
        for data in (reply(sent, ident=8), reply(dns.query('dns.goofle', 7)), bytes(truncated), sent, b''):
            with self.assertRaises(dns_lab.Malformed):
                dns.answer(data, 'dns.google', 7)

    def test_dishonest_answers_have_their_own_codes(self):
        questions = CATALOG.questions()
        honest = [dns.Answer(3) if item.kind == 'missing' else dns.Answer(0, tuple(HONEST[item.name]))
                  for item in questions]
        self.assertEqual(dns.judge(questions, honest), 'ok')

        def changed(name, value):
            return dns.judge(questions, [value if item.name == name or item.kind == name else old
                                         for item, old in zip(questions, honest)])
        self.assertEqual(changed('dns.google', dns.Answer(0, ('8.8.8.8', '10.0.0.1'))), 'forged')
        self.assertEqual(changed('dns.google', dns.Answer(2)), 'bad_response')
        self.assertEqual(changed('missing', dns.Answer(0, ('203.0.113.9',))), 'invents_names')
        self.assertEqual(changed('missing', dns.Answer(2)), 'bad_response')
        self.assertEqual(changed('telegram.org', dns.Answer(3)), 'censored')
        self.assertEqual(changed('telegram.org', dns.Answer(0, ('127.0.0.1',))), 'censored')
        self.assertEqual(changed('telegram.org', dns.Answer(0, ('157.240.1.35',))), 'censored')     # Shared block page.
        self.assertEqual(changed('telegram.org', dns.Answer(0, ('149.154.167.99', '149.154.167.99'))), 'ok')

    def test_only_status_200_passes_after_table_updates(self):
        for block, expected in ((b'\x88', True), (b'\x20\x88', True), (b'\x3f\xe1\x1f\x88\x5f', True), (b'\x8d', False),
                                (b'\x48\x03503', False), (b'', False), (b'\x3f\xff', False)):
            self.assertEqual(dns._status_ok(block), expected, block)


class NetworkTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.pem = {name: certificate(cls.folder.name, name) for name in ('cloudflare-dns.com', 'one.one.one.one')}
        cls.questions = CATALOG.questions()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    async def ask(self, handler, protocol, *, name=None, alpn='h2', trust=True, timeout=5, quiet=0.15):
        host = CLOUDFLARE.host(protocol)
        server_context, client = contexts(self.pem[name or host], alpn if protocol == 'doh' else None)
        if not trust:
            client = dns._context('h2' if protocol == 'doh' else None)

        async def serve(reader, writer):
            await handler(reader, writer)
            with contextlib.suppress(asyncio.IncompleteReadError, OSError):
                await writer.drain()
                await reader.read()
            writer.transport.abort()
        # The client drops connections on purpose. The peer's complaints are noise.
        asyncio.get_running_loop().set_exception_handler(lambda *_: None)
        server = await asyncio.start_server(serve, '127.0.0.1', 0, ssl=server_context)
        port = server.sockets[0].getsockname()[1]
        endpoint = dns.Endpoint(CLOUDFLARE, protocol, '127.0.0.1')

        async def probe(item, questions):
            return await dns.ask(item, questions, context=client, port=port, quiet=quiet)
        try:
            return await dns.check(endpoint, self.questions, probe, timeout)
        finally:
            server.close()

    async def test_doh_sends_exact_http2_and_accepts_a_legal_reply(self):
        peer = H2()
        result = await self.ask(peer, 'doh')
        self.assertEqual(result.code, 'ok')
        self.assertIsInstance(result.latency_ms, int)
        self.assertEqual(peer.preface, b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n')
        self.assertEqual(peer.frames[0], (4, 0, 0, bytes.fromhex('000100000000 000200000000')))
        kind, flags, stream, block = peer.frames[1]
        self.assertEqual((kind, flags, stream), (1, 4, 1))
        media = b'\x17application/dns-message'
        self.assertEqual(block, b'\x83\x87\x01\x12cloudflare-dns.com\x04\x0a/dns-query\x0f\x04' + media
                         + b'\x0f\x10' + media + b'\x0f\x0d\x0233')
        self.assertEqual(peer.frames[2], (0, 1, 1, dns.query('one.one.one.one')))
        self.assertEqual([item[2] for item in peer.frames if item[0] == 0],
                         [1 + 2 * index for index in range(len(self.questions))])
        self.assertIn((4, 1, 0, b''), peer.frames)
        self.assertIn((6, 1, 0, b'pingpong'), peer.frames)

    async def test_doh_failures_are_told_apart(self):
        self.assertEqual((await self.ask(H2(status=b'\x8e'), 'doh')).code, 'http_refused')
        self.assertEqual((await self.ask(H2(), 'doh', alpn='http/1.1')).code, 'http_refused')
        self.assertEqual((await self.ask(H2(), 'doh', name='one.one.one.one')).code, 'untrusted_certificate')
        self.assertEqual((await self.ask(H2(), 'doh', trust=False)).code, 'untrusted_certificate')
        self.assertEqual((await self.ask(H2(dict(HONEST, **{'dns.google': ['93.184.216.34']})), 'doh')).code, 'forged')

        async def goaway(reader, writer):
            writer.write(dns._frame(4, 0, 0) + dns._frame(7, 0, 0, bytes(8)))
        self.assertEqual((await self.ask(goaway, 'doh')).code, 'reset')

        async def huge(reader, writer):
            writer.write(b'\xff\xff\xff\0\0\0\0\0\x01')
        self.assertEqual((await self.ask(huge, 'doh')).code, 'bad_response')

    async def test_dot_asks_only_the_unanswered_questions_again(self):
        connections = []

        async def handler(reader, writer):
            seen = []
            connections.append(seen)
            with contextlib.suppress(asyncio.IncompleteReadError, OSError):
                while True:
                    data = await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big'))
                    seen.append(data)
                    if len(seen) == len(self.questions):        # Answer five out of order, then hang up.
                        for item in reversed(seen[-5:]):
                            body = reply(item)
                            writer.write(struct.pack('!H', len(body)) + body)
                        await writer.drain()
                        writer.close()
                    elif len(connections) == 2:
                        body = reply(data)
                        writer.write(struct.pack('!H', len(body)) + body)
        self.assertEqual((await self.ask(handler, 'dot')).code, 'ok')
        names = [[dns_lab._read_name(data, 12)[0] for data in seen] for seen in connections]
        every = [item.name for item in self.questions]
        self.assertEqual(names, [every, every[:-5]])

    async def test_a_silent_or_hostile_dot_server_ends_in_time(self):
        opened = []

        async def silent(reader, writer):
            opened.append(1)
            with contextlib.suppress(OSError):
                await reader.read()

        async def wrong(reader, writer):
            data = await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big'))
            body = reply(data, ident=(int.from_bytes(data[:2], 'big') + 1) & 0xffff)
            writer.write(struct.pack('!H', len(body)) + body)
        self.assertEqual((await self.ask(silent, 'dot')).code, 'reset')
        self.assertEqual(len(opened), 3)
        started = time.monotonic()
        self.assertEqual((await self.ask(silent, 'dot', quiet=9, timeout=0.3)).code, 'timeout')
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual((await self.ask(wrong, 'dot')).code, 'bad_response')

    async def test_a_closed_port_is_refused(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        endpoint = dns.Endpoint(CLOUDFLARE, 'dot', '127.0.0.1')
        result = await dns.check(endpoint, self.questions, lambda *args: dns.ask(*args, port=port), 5)
        self.assertEqual((result.code, result.latency_ms), ('refused', None))


class PickTest(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def honest(questions):
        return [dns.Answer(3) if item.kind == 'missing' else dns.Answer(0, tuple(HONEST[item.name]))
                for item in questions]

    async def test_the_country_order_decides_among_working_resolvers(self):
        active, peak = [], []

        async def probe(endpoint, questions):
            active.append(endpoint)
            peak.append(len(active))
            await asyncio.sleep(0.03 if endpoint.resolver.id == 'nextdns' else 0)
            active.remove(endpoint)
            if endpoint.address == '45.90.28.0' or endpoint.protocol == 'dot' and endpoint.resolver.id == 'nextdns':
                raise TimeoutError
            if endpoint.resolver.id == 'cloudflare':
                raise ssl.SSLCertVerificationError('state root')
            return self.honest(questions)
        picked = await dns.pick('TR', probe, ipv6=False, parallel=3)
        self.assertEqual(max(peak), 3)
        best = picked.best()
        self.assertEqual((best.resolver.id, best.protocol, best.addresses), ('nextdns', 'doh', ('45.90.30.0',)))
        self.assertEqual(picked.best('dot').resolver.id, 'google')
        codes = {(item.endpoint.resolver.id, item.endpoint.protocol, item.endpoint.address): item.code
                 for item in picked.results}
        self.assertEqual(codes['nextdns', 'doh', '45.90.28.0'], 'timeout')
        self.assertEqual(codes['cloudflare', 'doh', '1.1.1.1'], 'untrusted_certificate')
        self.assertFalse([item for item in codes if ':' in item[2]])
        self.assertNotIn('adguard', {item[0] for item in codes})
        self.assertNotIn('nextdns.io', json.dumps(picked.public()['best']))

    async def test_nothing_works_and_bad_options(self):
        async def probe(endpoint, questions):
            raise ConnectionResetError
        picked = await dns.pick('CN', probe, ipv6=True, protocols=('doh',), filtering=('ads',))
        self.assertIsNone(picked.best())
        self.assertEqual({item.code for item in picked.results}, {'reset'})
        self.assertEqual(len(picked.results), len(CATALOG.resolvers['adguard'].addresses))
        for options in (dict(protocols=()), dict(protocols=('udp',)), dict(filtering=('some',))):
            with self.assertRaisesRegex(UnblockError, 'invalid_dns_options'):
                await dns.pick('RU', probe, **options)
        with self.assertRaisesRegex(UnblockError, 'core_required'):
            await dns.Prober()(dns.Endpoint(QUAD9, 'doq', '9.9.9.9'), ())

    async def test_cancelling_stops_every_probe(self):
        running = set()

        async def probe(endpoint, questions):
            running.add(endpoint)
            try:
                await asyncio.sleep(30)
            finally:
                running.discard(endpoint)
        task = asyncio.create_task(dns.pick('RU', probe, ipv6=False, parallel=4))
        while len(running) < 4:
            await asyncio.sleep(0.005)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(running, set())


class LocalResolverTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / 'log'
        self.script = Path(folder.name) / 'core.py'
        self.script.write_text(FAKE_CORE, 'utf-8')
        self.choice = dns.Choice.of(QUAD9, 'doq')

    def core(self, mode, log=None):
        return [sys.executable, str(self.script), str(log or self.log), mode]

    def test_the_core_gets_a_pinned_loopback_configuration_and_leaves_nothing(self):
        with dns.LocalResolver(self.choice, None, core=self.core('honest')) as local:
            self.assertTrue(local.alive)
            self.assertEqual(dns.ask_local(local.port, 'dns.google').addresses, ('1.1.1.1',))
            entry = json.loads(self.log.read_text('utf-8'))
            folder = entry['argv'][2]
            self.assertEqual(entry['argv'][1:], ['-d', folder, '-f', '-'])
            self.assertTrue(os.path.samefile(entry['cwd'], folder))
            config = entry['config']
            self.assertEqual(config['dns']['listen'], f'127.0.0.1:{local.port}')
            self.assertEqual(config['dns']['nameserver'], ['quic://dns.quad9.net:853'])
            self.assertEqual(config['hosts'], {'dns.quad9.net': list(QUAD9.addresses)})
            self.assertFalse(config['allow-lan'] or config['dns']['use-system-hosts'] or config['dns']['use-hosts'])
            self.assertFalse({'external-controller', 'mixed-port', 'tun'} & config.keys())
            self.assertEqual(code_of(local.start), 'already_running')
            child = local._child
        self.assertIsNotNone(child.poll())
        self.assertFalse(Path(folder).exists() or local.alive)

    def test_a_resolver_that_cannot_answer_honestly_is_not_ready(self):
        for mode, code in (('exit', 'resolver_failed'), ('mute', 'resolver_no_answer'), ('forged', 'resolver_no_answer')):
            local = dns.LocalResolver(self.choice, None, core=self.core(mode), ready=40 if mode == 'exit' else 0.6)
            self.assertEqual(code_of(local.start), code, mode)
            self.assertFalse(local.alive)
        with tempfile.TemporaryDirectory() as empty:
            self.assertIn(code_of(dns.LocalResolver(self.choice, Path(empty).resolve()).start),
                          ('core_not_installed', 'core_storage_error', 'core_private_storage_unavailable'))

    def test_a_taken_port_is_reported_before_the_core_starts(self):
        for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
            with socket.socket(socket.AF_INET, kind) as sock:
                sock.bind(('127.0.0.1', 0))
                if kind == socket.SOCK_STREAM:
                    sock.listen()
                local = dns.LocalResolver(self.choice, None, port=sock.getsockname()[1], core=self.core('honest'))
                self.assertEqual(code_of(local.start), 'port_busy')
        self.assertFalse(self.log.exists())
        with mock.patch.object(socket.socket, 'bind', side_effect=PermissionError(13, 'no')):
            self.assertEqual(code_of(dns.check_port, 53), 'port_requires_admin' if POSIX else 'port_busy')

    @unittest.skipUnless(loopback_six(), 'needs the IPv6 loopback address')
    def test_windows_gets_an_answer_on_the_ipv6_loopback_too(self):
        with dns.LocalResolver(self.choice, None, core=self.core('honest'), six=True) as local:
            self.assertEqual(dns._ask_six(local.port, 'dns.google', 2).addresses, ('1.1.1.1',))
            tunnel, = json.loads(self.log.read_text('utf-8'))['config']['tunnels']
            self.assertEqual((tunnel['address'], tunnel['target']), (f'[::1]:{local.port}', f'127.0.0.1:{local.port}'))
        # A core that serves only 127.0.0.1 would delay every name on Windows.
        local = dns.LocalResolver(self.choice, None, core=self.core('four'), six=True, ready=0.6)
        self.assertEqual(code_of(local.start), 'resolver_no_answer')
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock:
            sock.bind(('::1', 0))
            sock.listen()
            self.assertEqual(code_of(dns.check_port, sock.getsockname()[1], True), 'port_busy')
        self.assertEqual(dns.loopback_six(), not POSIX)

    def test_a_start_can_be_stopped_early(self):
        stop = threading.Event()
        timer = threading.Timer(0.1, stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        started = time.monotonic()
        local = dns.LocalResolver(self.choice, None, core=self.core('mute'), ready=30, stop=stop)
        self.assertEqual(code_of(local.start), 'cancelled')
        self.assertLess(time.monotonic() - started, 8)
        self.assertFalse(local.alive)

    def test_a_cancelled_doq_probe_stops_its_core(self):
        real, numbers = dns.LocalResolver, itertools.count()

        def resolver(*args, **options):
            # Several cores start at once, and Windows appends in two steps: in one file a line overwrites another.
            return real(*args, core=self.core('mute', self.log.with_name(f'log{next(numbers)}')), **options)
        with mock.patch.object(dns, 'LocalResolver', resolver):
            catalog = dns.Catalog('', {'quad9': QUAD9}, {'default': ('quad9',)}, CATALOG.known, CATALOG.sensitive)
            started = time.monotonic()
            picked = asyncio.run(dns.pick(probe=dns.Prober('data'), protocols=('doq',), catalog=catalog, ipv6=False,
                                          timeout=0.6))
        self.assertEqual({item.code for item in picked.results}, {'timeout'})
        self.assertLess(time.monotonic() - started, 12)            # Without a stop, each start takes 15 seconds.
        self.assertGreater(next(numbers), 1)
        for log in self.log.parent.glob('log*'):
            for line in log.read_text('utf-8').splitlines():
                self.assertFalse(running(json.loads(line)['pid']))

    def test_an_endless_answer_is_a_bad_answer(self):
        with (mock.patch.object(dns_lab, '_exchange_udp', side_effect=dns_lab._Oversized),
              mock.patch.object(dns_lab, '_exchange_tcp', side_effect=dns_lab._Oversized)):
            self.assertRaises(dns_lab.Malformed, dns.ask_local, 1, 'dns.google')

    def test_a_core_without_its_helper_is_found_by_its_folder(self):
        folder = self.log.parent / 'state folder' / 'resolver'
        locals_ = [dns.LocalResolver(self.choice, None, core=self.core(mode), folder=item)
                   for item, mode in ((folder, 'stubborn'), (folder.with_name('resolver2'), 'honest'))]
        try:
            for local in locals_:
                local.start()
            dns.end_leftover(folder, wait=0.2)
            locals_[0]._child.wait(40)
            self.assertEqual([local.alive for local in locals_], [False, True])
        finally:
            for local in locals_:
                local.close()
        self.assertFalse(folder.exists())

    @unittest.skipIf(POSIX, 'Windows only')
    def test_powershell_never_loads_modules_of_the_user(self):
        out = dns.run([sys.executable, '-c', 'import os; print(os.environ["PSModulePath"])']).out
        self.assertEqual(out.strip().lower(), (dns.system32() + r'\WindowsPowerShell\v1.0\Modules').lower())

    @unittest.skipUnless(CORE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to test the pinned core')
    def test_the_pinned_core_resolves_through_the_pinned_address_only(self):
        """The host name exists nowhere, so an answer proves the core used the address table."""
        with tempfile.TemporaryDirectory() as folder:
            context, _ = contexts(certificate(folder, 'resolver.test'))
            ready, loop, original = threading.Event(), asyncio.new_event_loop(), dns.core_config

            async def peer(reader, writer):
                with contextlib.suppress(asyncio.IncompleteReadError, OSError):
                    while True:
                        body = reply(await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big')))
                        writer.write(struct.pack('!H', len(body)) + body)
                writer.transport.abort()

            async def serve():
                loop.set_exception_handler(lambda *_: None)
                self.server = await asyncio.start_server(peer, '127.0.0.1', 0, ssl=context)
                self.port = self.server.sockets[0].getsockname()[1]
                ready.set()

            def config(choice, port, six):
                document = original(choice, port, six)
                self.assertEqual(document['dns']['nameserver'], ['tls://dns.quad9.net:853'])
                document['hosts'] = {'resolver.test': ['127.0.0.1']}
                url = f'tls://resolver.test:{self.port}#skip-cert-verify=true'
                document['dns'].update({'nameserver': [url], 'default-nameserver': ['127.0.0.1:9']})
                return document
            thread = threading.Thread(target=lambda: (loop.create_task(serve()), loop.run_forever()), daemon=True)
            thread.start()
            try:
                self.assertTrue(ready.wait(5))
                with (mock.patch.object(dns, 'core_config', config),
                      dns.LocalResolver(dns.Choice.of(QUAD9, 'dot'), CORE, six=loopback_six()) as local):
                    self.assertEqual(set(dns.ask_local(local.port, 'dns.google').addresses), {'8.8.8.8', '8.8.4.4'})
                    self.assertEqual(dns.ask_local(local.port, 'absent.invalid').rcode, 3)
                    data = dns_lab._exchange_tcp(local.port, dns.query('telegram.org', 9), time.monotonic() + 3)
                    self.assertEqual(dns.answer(data, 'telegram.org', 9).addresses, ('149.154.167.99',))
                    child = local._child
                self.assertIsNotNone(child.poll())
            finally:
                asyncio.run_coroutine_threadsafe(self.stop(), loop).result(5)
                loop.call_soon_threadsafe(loop.stop)
                thread.join(5)
                loop.close()

    async def stop(self):
        self.server.close()
        await asyncio.sleep(0.05)


def done(out='', code=0, err=''):
    return dns.Done(code, out, err)


class FakeMac:
    """networksetup as macOS 27 prints it."""

    def __init__(self):
        self.servers, self.calls, self.deny, self.profile = {'Wi-Fi': [], 'USB LAN': ['192.0.2.53', 'fe80::1']}, [], '', False

    def __call__(self, argv, timeout=40):
        self.calls.append(argv)
        if argv[0].endswith('system_profiler'):
            return done(json.dumps({'SPConfigurationProfileDataType': [{'x': dns.PROFILE_ID}] if self.profile else []}))
        if argv[0].endswith('open'):
            return done(code=self.deny == 'open')
        verb, *rest = argv[1:]
        if verb == '-listnetworkserviceorder':
            return done('An asterisk (*) denotes that a network service is disabled.\n(1) Wi-Fi\n(Hardware Port: Wi-Fi, '
                        'Device: en0)\n\n(*) Old (1)\n(Hardware Port: Ethernet, Device: en4)\n\n(2) USB LAN\n(Hardware Port: '
                        'USB 10/100, Device: en7)\n\n(3) Some VPN\n(Hardware Port: com.example.vpn, Device: )\n\n')
        name = rest[0]
        if name not in self.servers:
            return done(f'{name} is not a recognized network service.\n** Error: The parameters were not valid.\n', 4)
        if verb == '-getdnsservers':
            return done('\n'.join(self.servers[name]) + '\n' if self.servers[name]
                        else f"There aren't any DNS Servers set on {name}.\n")
        if self.deny == name:
            return done('** Error: Command requires admin privileges.\n', 14)
        self.servers[name] = [] if rest[1:] == ['Empty'] else rest[1:]
        return done()


class FakeResolved:
    """Runs the file commands for real inside a temporary root."""

    def __init__(self):
        self.calls, self.fail = [], {}

    def __call__(self, argv, timeout=40):
        self.calls.append(argv)
        argv = argv[1:] if argv[0].endswith('pkexec') else argv
        name = os.path.basename(argv[0])
        if name in self.fail:
            return done(code=self.fail[name])
        if name == 'rm':
            Path(argv[-1]).unlink(missing_ok=True)
        elif name == 'install':
            Path(argv[-1]).parent.mkdir(parents=True, exist_ok=True)
            Path(argv[-1]).write_bytes(Path(argv[-2]).read_bytes())
        return done()


class FakeNM:
    def __init__(self):
        self.calls, self.applied = [], []
        self.data = {'11-aa': {'ipv4.dns': '192.0.2.1, 192.0.2.2', 'ipv4.ignore-auto-dns': 'yes', 'ipv6.dns': '',
                               'ipv6.ignore-auto-dns': 'no', 'connection.dns-over-tls': '-1 (default)',
                               'ipv4.method': 'auto', 'ipv6.method': 'auto'},
                     '22-bb': {'ipv4.dns': '', 'ipv4.ignore-auto-dns': 'no', 'ipv6.dns': '', 'ipv6.ignore-auto-dns': 'no',
                               'connection.dns-over-tls': 'opportunistic', 'ipv4.method': 'auto',
                               'ipv6.method': 'disabled'}}

    def __call__(self, argv, timeout=40):
        self.calls.append(argv)
        rest = argv[4:]
        if rest[:2] == ['-f', 'UUID,TYPE,DEVICE']:
            return done('11-aa:802-11-wireless:wlan0\n22-bb:802-3-ethernet:eth0\n33-cc:vpn:wlan0\n44-dd:802-3-ethernet:\n')
        if rest[0] == '-g':
            item = self.data.get(rest[-1])
            return done(code=10) if item is None else done(item[rest[1]] + '\n')
        if rest[:2] == ['device', 'reapply']:
            self.applied.append(rest[2])
            return done()
        assert rest[:3] == ['connection', 'modify', 'uuid']
        values = rest[4:]
        self.data[rest[3]].update(zip(values[::2], values[1::2]))
        return done()


class FakeWindows:
    """Answers the two scripts from a small model of adapters and the DoH table."""
    NIC = '{11111111-1111-1111-1111-111111111111}'

    def __init__(self):
        self.nics = {self.NIC: dict(name='Wi-Fi', v4='192.0.2.1 192.0.2.2', v6='', used=['192.0.2.1', 'fe80::1', 'fec0:0:0:ffff::1'])}
        self.doh = {'1.1.1.1': dict(template='https://cloudflare-dns.com/dns-query', fallback=True, upgrade=False)}
        self.native, self.policy, self.managed, self.sticky, self.orders = True, 0, False, None, []

    def __call__(self, argv, timeout=40):
        assert argv[0].endswith(r'\WindowsPowerShell\v1.0\powershell.exe') and argv[-2] == '-EncodedCommand'
        script = base64.b64decode(argv[-1]).decode('utf-16-le')
        want = json.loads(base64.b64decode(script.partition("FromBase64String('")[2].partition("'")[0]))
        if 'Set-Servers' not in script:
            return done(json.dumps(dict(
                native=self.native, policy=self.policy, managed=self.managed,
                interfaces=[dict(self.nics[item], id=item) for item in want['interfaces'] or self.nics],
                doh=[dict(self.doh[item], address=item) for item in want['doh'] if item in self.doh])) + '\r\n')
        assert 'if ($want.restoring) { Set-Servers; Set-Table } else { Set-Table; Set-Servers }' in script
        self.orders.append(want['restoring'])
        for item in want['doh']:
            self.doh.pop(item['address'], None)
            if item['entry']:
                self.doh[item['address']] = item['entry']
        for item in want['interfaces']:
            used = [ip for ip in (item['v4'] + ',' + item['v6']).split(',') if ip]
            self.nics[item['id']] = dict(name='Wi-Fi', v4=item['v4'], v6=item['v6'], used=self.sticky or used or ['192.0.2.9'])
        return done('{}\r\n')


class SwitchCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for name in ('is_admin', 'check_port'):
            patch = mock.patch.object(dns, name, return_value=False)
            patch.start()
            self.addCleanup(patch.stop)

    def switch(self, method, backend, check=lambda: True, **options):
        return apply.Switch(self.folder / 'state', {method: backend}, check=check, tick=0.01, **options)


class MacTest(SwitchCase):
    def test_the_profile_is_what_apple_documents(self):
        body = plistlib.loads(dns.profile(dns.Choice.of(CLOUDFLARE, 'doh')))
        inner, = body['PayloadContent']
        self.assertEqual(inner['PayloadType'], 'com.apple.dnsSettings.managed')
        self.assertEqual(inner['DNSSettings'], {'DNSProtocol': 'HTTPS', 'ServerAddresses': list(CLOUDFLARE.addresses),
                                                'ServerURL': 'https://cloudflare-dns.com/dns-query'})
        self.assertEqual(plistlib.loads(dns.profile(dns.Choice.of(CLOUDFLARE, 'dot')))['PayloadContent'][0]['DNSSettings'],
                         {'DNSProtocol': 'TLS', 'ServerAddresses': list(CLOUDFLARE.addresses), 'ServerName': 'one.one.one.one'})
        self.assertFalse(body['PayloadRemovalDisallowed'])
        self.assertNotEqual(body['PayloadUUID'], inner['PayloadUUID'])
        self.assertEqual(dns.profile(dns.Choice.of(CLOUDFLARE, 'doh')), dns.profile(dns.Choice.of(CLOUDFLARE, 'doh')))
        self.assertEqual(code_of(dns.profile, dns.Choice.of(QUAD9, 'doq')), 'protocol_not_offered')

    def test_a_profile_waits_for_the_user_and_is_never_reported_early(self):
        system = FakeMac()
        switch = self.switch('profile', apply.MacProfile(system))
        plan = switch.preview(dns.Choice.of(CLOUDFLARE, 'doh'), 'profile')
        self.assertEqual(system.calls, [])
        self.assertEqual(switch.status()['state'], 'off')
        system.deny = 'open'
        self.assertEqual(code_of(switch.apply, plan, confirmed=True), 'write_failed')
        self.assertEqual(switch.status()['state'], 'off')           # Nothing was shown, so nothing is waiting.
        system.deny = ''
        self.assertEqual(switch.apply(plan, confirmed=True), 'waiting_for_user')
        opened = Path(system.calls[-1][1])
        self.assertEqual(plistlib.loads(opened.read_bytes())['PayloadIdentifier'], dns.PROFILE_ID)
        self.assertEqual(switch.status()['state'], 'waiting_for_user')
        self.assertEqual(switch.apply(plan, confirmed=True), 'waiting_for_user')     # The dialog was closed. Open it again.
        system.profile = True
        self.assertEqual(switch.status()['state'], 'on')
        self.assertEqual(code_of(switch.apply, plan, confirmed=True), 'already_on')
        self.assertEqual(switch.restore(confirmed=True)['state'], 'waiting_for_user')
        self.assertTrue(system.calls[-1][1].startswith('x-apple.systempreferences:'))
        self.assertTrue(switch.journal.exists())
        system.profile = False
        self.assertEqual(switch.restore(confirmed=True)['state'], 'off')
        self.assertFalse(switch.journal.exists() or opened.exists())

    def test_a_requested_removal_is_remembered_until_the_profile_is_gone(self):
        system = FakeMac()
        switch = self.switch('profile', apply.MacProfile(system))
        plan = switch.preview(dns.Choice.of(CLOUDFLARE, 'doh'), 'profile')
        switch.apply(plan, confirmed=True)
        self.assertIs(switch.status()['removing'], False)
        system.profile = True
        switch.restore(confirmed=True)
        again = self.switch('profile', apply.MacProfile(system))        # The application was started again.
        again.directory, again.journal = switch.directory, switch.journal
        for found in (switch.status(), again.status()):
            self.assertEqual((found['state'], found['removing']), ('waiting_for_user', True))
        self.assertEqual(switch.apply(plan, confirmed=True), 'on')      # A change of mind needs no new profile.
        self.assertEqual((switch.status()['state'], switch.status()['removing']), ('on', False))
        other = switch.preview(dns.Choice.of(QUAD9, 'doh'), 'profile')
        switch.restore(confirmed=True)
        self.assertEqual(code_of(switch.apply, other, confirmed=True), 'already_on')
        system.profile = False
        self.assertEqual(again.status(), dict(state='off', method=None, choice=None))
        self.assertEqual([path.name for path in switch.directory.iterdir() if path.suffix != '.lock'], [])

    def test_services_with_hardware_are_read_and_changed(self):
        system = FakeMac()
        backend = apply.MacServices(system)
        before = backend.read()
        self.assertEqual(before, {'Wi-Fi': [], 'USB LAN': ['192.0.2.53', 'fe80::1']})
        after = backend.target(before, dns.Choice.of(CLOUDFLARE), 53)
        self.assertEqual(backend.commands(before, after)[1],
                         '/usr/sbin/networksetup -setdnsservers "USB LAN" 127.0.0.1')
        backend.write(before, after)
        self.assertEqual(system.servers, {'Wi-Fi': ['127.0.0.1'], 'USB LAN': ['127.0.0.1']})
        backend.write(after, before)
        self.assertEqual(system.calls[-2:], [['/usr/sbin/networksetup', '-setdnsservers', 'Wi-Fi', 'Empty'],
                                             ['/usr/sbin/networksetup', '-setdnsservers', 'USB LAN', '192.0.2.53', 'fe80::1']])
        del system.servers['USB LAN']
        self.assertEqual(backend.read(['Wi-Fi', 'USB LAN']), {'Wi-Fi': []})
        system.deny = 'Wi-Fi'
        self.assertEqual(code_of(backend.write, {'Wi-Fi': []}, {'Wi-Fi': ['127.0.0.1']}), 'admin_required')


class LinuxTest(SwitchCase):
    @staticmethod
    def tool(name):
        return '/usr/bin/' + name

    def test_resolved_gets_one_strict_drop_in(self):
        system = FakeResolved()
        backend = apply.Resolved(system, root=self.folder, tool=self.tool)
        switch = self.switch('native', backend)
        choice = dns.Choice(CLOUDFLARE, 'dot', ('1.1.1.1', '2606:4700:4700::1111'))
        self.assertEqual(code_of(switch.preview, dns.Choice.of(CLOUDFLARE, 'doh'), 'native'), 'protocol_not_offered')
        plan = switch.preview(choice, 'native')
        self.assertTrue(plan.admin)
        self.assertEqual(system.calls, [])
        self.assertEqual(switch.apply(plan, confirmed=True), 'on')
        path = self.folder / 'etc/systemd/resolved.conf.d/90-proxy-workbench.conf'
        self.assertEqual(path.read_text('utf-8').splitlines()[1:], [
            '[Resolve]', 'DNS=', 'DNS=1.1.1.1#one.one.one.one 2606:4700:4700::1111#one.one.one.one', 'FallbackDNS=',
            'Domains=~.', 'DNSOverTLS=yes'])
        first, *rest = system.calls
        self.assertEqual(first[:9], ['/usr/bin/pkexec', '/usr/bin/install', '-D', '-m', '0644', '-o', 'root', '-g', 'root'])
        # Without the reset, systemd refuses a sixth start in ten seconds, and the service stays dead.
        self.assertEqual(rest, [['/usr/bin/systemctl', verb, 'systemd-resolved'] for verb in ('reset-failed', 'restart')])
        self.assertEqual(switch.status()['state'], 'on')
        self.assertEqual(switch.restore(confirmed=True), dict(state='off', restored=['file'], kept=[]))
        self.assertFalse(path.exists())
        self.assertEqual([call[-1] for call in system.calls[3:]], [str(path), 'systemd-resolved', 'systemd-resolved'])

    def test_a_local_session_lives_in_run_and_uses_its_own_port(self):
        backend = apply.Resolved(FakeResolved(), local=True, root=self.folder, tool=self.tool)
        text = backend.target({'file': None}, dns.Choice.of(QUAD9, 'doq'), 5399)['file']
        self.assertIn('\nDNS=127.0.0.1:5399\n', text)
        self.assertIn('\nDNSOverTLS=no\n', text)
        self.assertEqual(backend.path, self.folder / 'run/systemd/resolved.conf.d/90-proxy-workbench.conf')
        plan = self.switch('local', backend).preview(dns.Choice.of(QUAD9, 'doq'), 'local')
        self.assertGreater(plan.port, 1023)

    def test_a_declined_password_prompt_changes_nothing(self):
        for exit_code, code in ((126, 'cancelled_by_user'), (127, 'admin_required'), (1, 'write_failed')):
            system = FakeResolved()
            system.fail['install'] = exit_code
            switch = self.switch('native', apply.Resolved(system, root=self.folder, tool=self.tool))
            plan = switch.preview(dns.Choice.of(CLOUDFLARE, 'dot'), 'native')
            self.assertEqual(code_of(switch.apply, plan, confirmed=True), code)
            self.assertEqual(switch.status()['state'], 'off')
        backend = apply.Resolved(FakeResolved(), root=self.folder, tool=lambda name: None if name == 'pkexec' else name)
        self.assertEqual(code_of(backend.write, {'file': None}, {'file': 'x'}), 'admin_required')

    def test_networkmanager_connections_are_restored_value_by_value(self):
        system = FakeNM()
        backend = apply.NetworkManager(system, tool=self.tool)
        saved = json.loads(json.dumps(system.data))
        switch = self.switch('connection', backend)
        plan = switch.preview(dns.Choice(CLOUDFLARE, 'dot', ('1.0.0.1',)), 'connection')
        self.assertFalse([key for key in plan.before if key.startswith(('22-bb/ipv6', '33-cc', '44-dd'))])
        self.assertEqual(switch.apply(plan, confirmed=True), 'on')
        wifi = system.data['11-aa']
        self.assertEqual(wifi['ipv4.dns'], '1.0.0.1#one.one.one.one')
        self.assertIn('2606:4700:4700::1111#one.one.one.one', wifi['ipv6.dns'])      # Never leave a plain IPv6 server.
        self.assertEqual((wifi['ipv6.ignore-auto-dns'], wifi['connection.dns-over-tls']), ('yes', '2'))
        self.assertEqual(system.applied, ['wlan0', 'eth0'])
        switch.restore(confirmed=True)
        self.assertEqual(system.data['11-aa'] | {'ipv4.dns': '', 'connection.dns-over-tls': ''},
                         saved['11-aa'] | {'ipv4.dns': '', 'connection.dns-over-tls': ''})
        self.assertEqual((system.data['11-aa']['ipv4.dns'], system.data['11-aa']['connection.dns-over-tls']),
                         ('192.0.2.1,192.0.2.2', '-1'))
        self.assertEqual(system.data['22-bb']['connection.dns-over-tls'], '1')

    def test_dns_is_set_only_where_networkmanager_allows_it(self):
        for method, allowed in (('auto', True), ('dhcp', True), ('manual', True), ('link-local', False), ('shared', False),
                                ('ignore', False), ('disabled', False)):
            system = FakeNM()
            system.data['11-aa']['ipv6.method'] = method
            keys = apply.NetworkManager(system, tool=self.tool).read()
            self.assertEqual([name in keys for name in ('11-aa/ipv6.dns', '11-aa/ipv6.ignore-auto-dns', '11-aa/ipv4.dns')],
                             [allowed, allowed, True], method)

    def test_a_connection_that_came_later_is_reported(self):
        system = FakeNM()
        switch = self.switch('connection', apply.NetworkManager(system, tool=self.tool))
        late = system.data.pop('22-bb')
        with mock.patch.object(apply.NetworkManager, '_active', return_value={'11-aa': 'wlan0'}):
            switch.apply(switch.preview(dns.Choice.of(CLOUDFLARE, 'dot'), 'connection'), confirmed=True)
            self.assertEqual(switch.status()['state'], 'on')
        system.data['22-bb'] = late
        self.assertEqual(switch.status()['state'], 'partial')

    def test_a_deleted_connection_does_not_block_the_rest(self):
        system = FakeNM()
        switch = self.switch('connection', apply.NetworkManager(system, tool=self.tool))
        switch.apply(switch.preview(dns.Choice.of(CLOUDFLARE, 'dot'), 'connection'), confirmed=True)
        del system.data['22-bb']
        self.assertEqual(switch.restore(confirmed=True)['state'], 'off')
        self.assertEqual(system.data['11-aa']['ipv4.dns'], '192.0.2.1,192.0.2.2')

    def test_methods_follow_the_running_services(self):
        def runner(argv, timeout=40):
            return done(code=0 if os.path.basename(argv[0]) in alive else 3)
        etc = self.folder / 'resolv.conf'

        def found():
            return [(name, item.kind) for name, item in apply.native('linux', runner, self.tool, etc).items()]
        etc.write_text('# stub\nnameserver 127.0.0.53\noptions edns0 trust-ad\nsearch .\n')
        alive = {'systemctl', 'nmcli'}
        self.assertEqual(found(), [('native', 'resolved'), ('local', 'resolved-local'), ('connection', 'networkmanager')])
        # In these files programs find the servers themselves and ask them in plain text.
        for text in ('nameserver 1.1.1.1\n', 'nameserver 127.0.0.53\nnameserver 192.0.2.1\n', ''):
            etc.write_text(text)
            self.assertEqual(found(), [('local', 'networkmanager-local')], text)
        etc.write_text('nameserver 127.0.0.53\n')
        alive = {'nmcli'}
        self.assertEqual(found(), [('local', 'networkmanager-local')])
        alive = set()
        self.assertEqual(found(), [])
        self.assertEqual(list(apply.native('darwin', runner)), ['profile', 'local'])
        self.assertEqual(list(apply.native('win32', runner)), ['native', 'local'])

    def test_a_record_is_restored_after_the_preferred_method_changed(self):
        record = dict(method='local', kind='resolved-local')
        with mock.patch.object(sys, 'platform', 'linux'):
            self.assertEqual(apply._saved(record, {'local': apply.NetworkManager(local=True)}).path,
                             Path('/run/systemd/resolved.conf.d/90-proxy-workbench.conf'))
        with mock.patch.object(sys, 'platform', 'darwin'):
            self.assertEqual(code_of(apply._saved, record, {}), 'invalid_recovery_journal')


class WindowsTest(SwitchCase):
    def setUp(self):
        super().setUp()
        dns.is_admin.return_value = True
        self.system = FakeWindows()

    def test_native_doh_covers_both_families_and_restores_the_table(self):
        switch = self.switch('native', apply.Windows(self.system))
        plan = switch.preview(dns.Choice(CLOUDFLARE, 'doh', ('1.1.1.1',)), 'native')
        self.assertNotIn('doh:1.0.0.1', plan.after)
        self.assertEqual((plan.commands[0].split()[:3], plan.commands[-1]), (
            ['Set-DnsClientDohServerAddress', '-ServerAddress', '1.1.1.1'], 'Set-DnsClientServerAddress -InterfaceAlias '
            '"Wi-Fi" -ServerAddresses 1.1.1.1,2606:4700:4700::1111,2606:4700:4700::1001'))
        self.assertEqual(switch.apply(plan, confirmed=True), 'on')
        nic = self.system.nics[FakeWindows.NIC]
        self.assertEqual((nic['v4'], nic['v6']), ('1.1.1.1', '2606:4700:4700::1111,2606:4700:4700::1001'))
        self.assertEqual(self.system.doh['1.1.1.1'],
                         dict(template='https://cloudflare-dns.com/dns-query', fallback=False, upgrade=True))
        self.assertEqual(switch.status()['state'], 'on')
        switch.restore(confirmed=True)
        self.assertEqual((self.system.nics[FakeWindows.NIC]['v4'], self.system.nics[FakeWindows.NIC]['v6']),
                         ('192.0.2.1,192.0.2.2', ''))
        self.assertEqual(self.system.doh, {'1.1.1.1': dict(template='https://cloudflare-dns.com/dns-query',
                                                          fallback=True, upgrade=False)})
        self.assertEqual(self.system.orders, [False, True])         # Addresses go first on the way back.

    def test_an_adapter_that_came_later_is_reported(self):
        switch = self.switch('native', apply.Windows(self.system))
        switch.apply(switch.preview(dns.Choice.of(CLOUDFLARE, 'doh'), 'native'), confirmed=True)
        self.assertEqual(switch.status()['state'], 'on')
        self.system.nics['{2}'] = dict(name='Ethernet', v4='', v6='', used=['192.0.2.1'])
        self.assertEqual(switch.status()['state'], 'partial')

    def test_an_adapter_without_ipv6_dns_stays_that_way(self):
        self.system.nics[FakeWindows.NIC]['used'] = ['192.0.2.1', 'fec0:0:0:ffff::1']
        backend = apply.Windows(self.system, local=True)
        before = backend.read()
        self.assertEqual(backend.target(before, dns.Choice.of(CLOUDFLARE), 53),
                         {'v4:' + FakeWindows.NIC: '127.0.0.1', 'v6:' + FakeWindows.NIC: ''})
        self.system.nics[FakeWindows.NIC]['used'].append('2001:db8::1')
        backend.read()
        self.assertEqual(backend.target(before, dns.Choice.of(CLOUDFLARE), 53)['v6:' + FakeWindows.NIC], '::1')

    def test_a_per_network_setting_that_wins_is_noticed_and_undone(self):
        self.system.sticky = ['192.0.2.77']
        switch = self.switch('native', apply.Windows(self.system))
        plan = switch.preview(dns.Choice.of(CLOUDFLARE, 'doh'), 'native')
        self.assertEqual(code_of(switch.apply, plan, confirmed=True), 'not_applied')
        self.assertEqual(self.system.nics[FakeWindows.NIC]['v4'], '192.0.2.1,192.0.2.2')
        self.assertNotIn('1.0.0.1', self.system.doh)
        self.assertFalse(switch.journal.exists())

    def test_policies_old_systems_and_missing_rights_have_codes(self):
        self.system.native = False
        native, local = apply.Windows(self.system), apply.Windows(self.system, local=True)
        self.assertEqual((native.problem(), local.problem()), ('doh_unsupported', None))
        self.system.native, self.system.policy = True, 1
        self.assertEqual((native.problem(), local.problem()), ('managed_settings', None))
        self.system.managed = True
        self.assertEqual(local.problem(), 'managed_settings')
        dns.is_admin.return_value = False
        self.assertEqual(code_of(native.write, {}, {}), 'admin_required')
        self.assertEqual(code_of(apply.Windows(lambda *a, **k: done(code=1)).read), 'read_failed')

    def test_values_cannot_leave_the_quoted_string(self):
        scripts = []

        def runner(argv, timeout=40):
            scripts.append(base64.b64decode(argv[-1]).decode('utf-16-le'))
            return done('{}')
        apply.Windows(runner)._shell(apply._PS_WRITE, {'interfaces': ["'; Remove-Item C:\\ #"]})
        self.assertNotIn('Remove-Item', scripts[0])
        self.assertNotIn('@WANT@', scripts[0])


class SessionTest(SwitchCase):
    def setUp(self):
        super().setUp()
        self.system = FakeMac()
        self.backend = apply.MacServices(self.system)
        self.choice = dns.Choice.of(CLOUDFLARE, 'doh')
        self.original = json.loads(json.dumps(self.system.servers))

    def session(self, stop, guard=None, **options):
        self.guards = []
        limit = threading.Timer(8, stop.set)            # A missing error must fail the test, not hang it.
        limit.daemon = True
        limit.start()
        self.addCleanup(limit.cancel)

        def start(directory, choice, data, port):
            item = guard or mock.Mock(alive=True)
            self.guards.append((choice, data, port, dict(self.system.servers)))
            self.guard = item
            return item
        switch = self.switch('local', self.backend, guard=start, **options)
        return switch, lambda **more: switch.run(switch.preview(self.choice, 'local'), 'data', stop, confirmed=True, **more)

    def test_the_resolver_starts_first_and_the_settings_come_back_before_it_stops(self):
        stop, seen = threading.Event(), {}
        switch, run = self.session(stop)

        def active():
            seen.update(servers=dict(self.system.servers), state=switch.status()['state'],
                        mode=switch.journal.stat().st_mode & 0o777, busy=code_of(switch.restore, confirmed=True))
            stop.set()
        order = []
        guard = mock.Mock(alive=True)
        guard.close.side_effect = lambda restored: order.append(dict(self.system.servers)) or restored
        switch._start_guard = lambda *args: (order.append(dict(self.system.servers)), guard)[1]
        run(on_active=active)
        self.assertEqual(seen['servers'], {'Wi-Fi': ['127.0.0.1'], 'USB LAN': ['127.0.0.1']})
        self.assertEqual((seen['state'], seen['busy']), ('on', 'in_use'))
        if POSIX:
            self.assertEqual(seen['mode'], 0o600)
        self.assertEqual(order, [self.original, self.original])
        self.assertEqual(self.system.servers, self.original)
        self.assertEqual(switch.status()['state'], 'off')

    def test_a_dead_resolver_or_no_answers_restore_at_once(self):
        _, run = self.session(threading.Event(), guard=mock.Mock(alive=False))
        self.assertEqual(code_of(run), 'resolver_failed')
        self.assertEqual(self.system.servers, self.original)
        self.guard.close.assert_called_once_with(restored=True)
        switch, run = self.session(threading.Event(), check=lambda: False)
        self.assertEqual(code_of(run), 'no_answers')
        self.assertEqual(self.system.servers, self.original)
        self.assertFalse(switch.journal.exists())

    def test_a_change_by_someone_else_ends_the_session_and_stays(self):
        self.backend.watch = 1
        switch, run = self.session(threading.Event())
        self.assertEqual(code_of(run, on_active=lambda: self.system.servers.update({'Wi-Fi': ['192.0.2.200']})),
                         'settings_changed')
        self.assertEqual(self.system.servers, dict(self.original, **{'Wi-Fi': ['192.0.2.200']}))
        self.assertFalse(switch.journal.exists())

    def test_a_service_that_came_later_is_reported(self):
        stop, seen = threading.Event(), []
        switch, run = self.session(stop)

        def active():
            seen.append(switch.status()['state'])
            with mock.patch.object(self.backend, '_services', return_value=['Wi-Fi', 'USB LAN', 'iPhone USB']):
                seen.append(switch.status()['state'])
            stop.set()
        run(on_active=active)
        self.assertEqual(seen, ['on', 'partial'])

    def test_a_session_cancelled_before_it_starts_touches_nothing(self):
        stop = threading.Event()
        stop.set()
        switch, run = self.session(stop)
        run()
        self.assertEqual(self.guards, [])
        self.assertFalse(switch.journal.exists() or [call for call in self.system.calls if call[1] == '-setdnsservers'])

    def test_the_resolver_outlives_a_failed_restore_and_a_killed_helper_leaves_no_core(self):
        stop, guard = threading.Event(), mock.Mock(alive=True)
        guard.close.side_effect = lambda restored: not restored           # The helper was killed.
        switch, run = self.session(stop, guard=guard)

        def active():
            self.system.deny = 'Wi-Fi'
            stop.set()
        with mock.patch.object(dns, 'end_leftover') as end:
            self.assertEqual(code_of(run, on_active=active), 'admin_required')
            guard.close.assert_called_once_with(restored=False)         # The settings still need its resolver.
            end.assert_not_called()
            self.system.deny = ''
            self.assertEqual(switch.status()['state'], 'recovery')
            switch.restore(confirmed=True)
            end.assert_called_once_with(switch.directory / 'resolver')
            self.assertEqual(self.system.servers, self.original)
            stop.clear()
            guard.alive = False
            self.assertEqual(code_of(switch.run, switch.preview(self.choice, 'local'), 'data', stop, confirmed=True),
                             'resolver_failed')
            self.assertEqual(end.call_count, 2)

    @unittest.skipUnless(POSIX, 'POSIX permissions')
    def test_the_folder_of_root_lets_others_see_that_a_record_exists(self):
        switch, _ = self.session(threading.Event())
        switch.directory.mkdir(mode=0o700)
        with switch._locked():
            self.assertEqual(switch.directory.stat().st_mode & 0o777, 0o700)
        dns.is_admin.return_value = True
        with switch._locked():
            self.assertEqual(switch.directory.stat().st_mode & 0o777, 0o755)

    def test_a_failure_in_the_middle_of_writing_undoes_the_first_part(self):
        self.system.deny = 'USB LAN'
        _, run = self.session(threading.Event())
        self.assertEqual(code_of(run), 'admin_required')
        self.assertEqual(self.system.servers, self.original)

    def crash(self, state='active'):
        """Leave the record and the changed settings behind, as a killed process does."""
        switch, _ = self.session(threading.Event())
        plan = switch.preview(self.choice, 'local')
        with switch._locked():
            backend, record = switch._begin(plan, True)
            switch._save(dict(record, state=state))
            backend.write(plan.before, plan.after)
        return switch, plan

    def test_a_crash_is_visible_and_recoverable_once(self):
        switch, plan = self.crash()
        self.assertEqual(switch.status()['state'], 'recovery')
        self.assertEqual(code_of(switch.run, plan, 'data', threading.Event(), confirmed=True), 'already_on')
        self.assertEqual(code_of(switch.restore), 'confirmation_required')
        result = switch.restore(confirmed=True)
        self.assertEqual((sorted(result['restored']), result['kept']), (['USB LAN', 'Wi-Fi'], []))
        self.assertEqual(self.system.servers, self.original)
        self.assertEqual(code_of(switch.restore, confirmed=True), 'nothing_to_restore')

    def test_a_later_choice_of_the_user_stays(self):
        switch, _ = self.crash()
        self.system.servers['Wi-Fi'] = ['192.0.2.200']
        self.assertEqual(switch.restore(confirmed=True)['kept'], ['Wi-Fi'])
        self.assertEqual(self.system.servers, dict(self.original, **{'Wi-Fi': ['192.0.2.200']}))
        switch, _ = self.crash()
        self.system.servers['Wi-Fi'] = ['192.0.2.201']
        self.assertEqual(switch.restore(confirmed=True, force=True)['kept'], [])
        self.assertEqual(self.system.servers['Wi-Fi'], ['192.0.2.200'])

    def test_a_half_written_state_is_fully_restored(self):
        switch, _ = self.crash('applying')
        self.system.servers['Wi-Fi'] = ['198.51.100.1']
        self.assertEqual(switch.restore(confirmed=True)['kept'], [])
        self.assertEqual(self.system.servers, self.original)

    def test_a_failed_restore_keeps_the_record_for_another_try(self):
        switch, _ = self.crash()
        self.system.deny = 'Wi-Fi'
        self.assertEqual(code_of(switch.restore, confirmed=True), 'admin_required')
        self.assertTrue(switch.journal.exists())
        self.system.deny = ''
        switch.restore(confirmed=True)
        self.assertEqual(self.system.servers, self.original)

    def test_consent_and_a_fresh_preview_are_required(self):
        switch, _ = self.session(threading.Event())
        plan = switch.preview(self.choice, 'local')
        self.assertEqual(code_of(switch.run, plan, 'data', threading.Event()), 'confirmation_required')
        self.assertEqual(code_of(switch.apply, plan, confirmed=True), 'session_required')
        self.system.servers['Wi-Fi'] = ['192.0.2.7']
        stop = threading.Event()
        stop.set()
        self.assertEqual(code_of(switch.run, plan, 'data', stop, confirmed=True), 'stale_preview')
        self.assertEqual(self.guards, [])
        self.assertFalse([call for call in self.system.calls if call[1] == '-setdnsservers'])
        self.assertEqual(plan.public()['notes'], ['lasts_while_running'])

    def test_a_damaged_or_foreign_record_is_never_followed(self):
        switch, _ = self.crash()
        raw = switch.journal.read_bytes()
        switch.journal.write_bytes(raw.replace(b'192.0.2.53', b'192.0.2.66'))
        self.assertEqual(code_of(switch.restore, confirmed=True), 'invalid_recovery_journal')
        switch.journal.write_bytes(raw)
        if POSIX:
            switch.journal.chmod(0o644)
            self.assertEqual(code_of(switch.status), 'invalid_recovery_journal')
            switch.journal.chmod(0o600)
            target = switch.journal.with_name('elsewhere')
            switch.journal.rename(target)
            switch.journal.symlink_to(target)
            self.assertEqual(code_of(switch.restore, confirmed=True), 'unsafe_storage')

    def test_the_best_available_method_is_suggested(self):
        dot = dns.Result(dns.Endpoint(QUAD9, 'dot', '9.9.9.9'), 'timeout')
        doh = dns.Result(dns.Endpoint(QUAD9, 'doh', '9.9.9.9'), 'ok', 5)
        backends = {'native': apply.Resolved(None), 'local': apply.Resolved(None, local=True)}
        method, choice = apply.suggest(dns.Picked('RU', (dot, doh)), backends)
        self.assertEqual((method, choice.protocol), ('local', 'doh'))
        self.assertEqual(code_of(apply.suggest, dns.Picked('RU', (dot,)), backends), 'no_working_resolver')
        self.assertEqual(code_of(apply.suggest, dns.Picked('RU', (doh,)), {}), 'dns_method_unavailable')

    def test_the_system_check_needs_every_documented_answer(self):
        self.assertTrue(dns.system_answers(2, lambda name: HONEST[name]))
        self.assertFalse(dns.system_answers(0.3, lambda name: ['10.0.0.1']))
        started = time.monotonic()
        self.assertFalse(dns.system_answers(0.1, lambda name: (time.sleep(1.5), [])[1]))
        self.assertLess(time.monotonic() - started, 1.2)


def quiet_port():
    """A free port that no system hands out by itself: the helper binds it late, and the tests beside it take such ports."""
    return next(port for port in random.sample(range(20_000, 32_000), 100) if code_of(dns.check_port, port) is None)


class GuardTest(unittest.TestCase):
    """The helper as a real process, with a fake core and a marker instead of a restore."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        (self.folder / 'core.py').write_text(FAKE_CORE, 'utf-8')
        self.helper = self.folder / 'helper.py'
        self.helper.write_text(textwrap.dedent(f'''
            import functools, sys
            sys.path.insert(0, {str(ROOT)!r})
            from pathlib import Path
            from proxy_workbench.network.dns import system as dns
            here = Path({str(self.folder)!r})
            core = [sys.executable, str(here / 'core.py'), str(here / 'log'), 'honest']
            def recover(path):
                (path / 'restored').write_text('yes')
                if not (path / 'refuse').exists():
                    (path / dns.JOURNAL).unlink(missing_ok=True)
                else:
                    raise dns.UnblockError('cancelled_by_user')
            raise SystemExit(dns.guard_main(recover, patience=float((here / 'patience').read_text()),
                                            resolver=functools.partial(dns.LocalResolver, core=core)))
        '''), 'utf-8')
        (self.folder / 'patience').write_text('0.3')
        self.command = [sys.executable, str(self.helper)]
        self.choice = dns.Choice(QUAD9, 'doh', ('9.9.9.9',))

    def pids(self):
        return [json.loads(line)['pid'] for line in (self.folder / 'log').read_text('utf-8').splitlines()]

    def until(self, condition, timeout=40):         # Only a failure takes long. A busy computer is not one.
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(condition())

    def test_a_normal_end_restores_nothing_and_a_core_crash_is_repaired(self):
        port = quiet_port()
        guard = dns.Guard(self.folder, self.choice, self.folder, port, self.command)
        try:
            self.assertEqual(dns.ask_local(port, 'dns.google').addresses, ('1.1.1.1',))
            os.kill(self.pids()[0], signal.SIGTERM)
            self.until(lambda: len(self.pids()) == 2)
            self.until(lambda: code_of(self.answered, port) is None and self.answered(port))
            self.assertTrue(guard.alive)
        finally:
            self.assertTrue(guard.close())
        self.assertFalse(guard.alive or (self.folder / 'restored').exists() or (self.folder / 'resolver').exists())
        if POSIX:
            self.assertFalse(any(running(pid) for pid in self.pids()))

    @staticmethod
    def answered(port):
        try:
            return dns.ask_local(port, 'dns.google', 0.2).addresses == ('1.1.1.1',)
        except OSError:
            return False

    def test_the_death_of_the_owner_restores_and_stops_the_core(self):
        port = quiet_port()
        owner = subprocess.run([sys.executable, '-c', textwrap.dedent(f'''
            import os, sys
            sys.path.insert(0, {str(ROOT)!r})
            from proxy_workbench.network.dns import system as dns
            choice = dns.Choice(dns.load().resolvers['quad9'], 'doh', ('9.9.9.9',))
            dns.Guard({str(self.folder)!r}, choice, {str(self.folder)!r}, {port}, {self.command!r})
            os._exit(9)
        ''')], timeout=60)
        self.assertEqual(owner.returncode, 9)
        self.until((self.folder / 'restored').exists)
        self.until(lambda: not self.answered(port))
        if POSIX:
            self.until(lambda: not any(running(pid) for pid in self.pids()))

    def test_a_declined_restore_leaves_the_resolver_until_the_record_is_gone(self):
        port, journal = quiet_port(), self.folder / dns.JOURNAL
        journal.write_text('{}')
        (self.folder / 'refuse').write_text('')
        guard = dns.Guard(self.folder, self.choice, self.folder, port, self.command)

        def end():                              # The helper first, or it starts its core again.
            if guard._child.poll() is None:
                guard._child.kill()
            if guard._child.wait(40):           # After a normal end nothing is left to search for.
                dns.end_leftover(self.folder / 'resolver')
        self.addCleanup(end)
        started = time.monotonic()
        self.assertTrue(guard.close(restored=False))
        self.assertLess(time.monotonic() - started, 2)
        self.until((self.folder / 'restored').exists)
        os.kill(self.pids()[0], signal.SIGTERM)             # It is repaired in this state too.
        self.until(lambda: len(self.pids()) == 2 and self.answered(port))
        self.assertTrue(guard.alive)
        journal.unlink()
        self.assertEqual(guard._child.wait(40), 0)
        self.assertFalse(self.answered(port))

    @unittest.skipUnless(POSIX, 'POSIX signals')
    def test_a_logout_waits_for_the_owner_and_restores_when_it_is_gone(self):
        for owner_dies in (False, True):
            (self.folder / 'patience').write_text('5' if owner_dies else '0.3')
            guard = dns.Guard(self.folder, self.choice, self.folder, quiet_port(), self.command)
            guard._child.send_signal(signal.SIGTERM)
            if owner_dies:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    guard._child.wait(0.4)                      # It must not leave before the owner does.
                guard._child.stdin.close()
            self.assertEqual(guard._child.wait(40), 0 if owner_dies else 1)
            self.assertEqual((self.folder / 'restored').exists(), owner_dies)
            self.assertFalse(any(running(pid) for pid in self.pids()))
            guard.close()

    @unittest.skipUnless(POSIX, 'POSIX signals')
    def test_a_killed_helper_is_noticed_and_its_core_can_be_ended(self):
        guard = dns.Guard(self.folder, self.choice, self.folder, quiet_port(), self.command)
        guard._child.kill()
        self.until(lambda: not guard.alive)
        self.assertFalse(guard.close())
        pid, = self.pids()
        self.assertTrue(running(pid))
        dns.end_leftover(self.folder / 'resolver')
        self.assertFalse(running(pid))

    def test_a_start_failure_keeps_its_code(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1', 0))
            self.assertEqual(code_of(dns.Guard, self.folder, self.choice, self.folder, sock.getsockname()[1], self.command),
                             'port_busy')
        foreign = dns.Choice(QUAD9, 'doh', ('203.0.113.1',))
        self.assertEqual(code_of(dns.Guard, self.folder, foreign, self.folder, 0, self.command), 'invalid_dns_options')
        self.assertEqual(code_of(dns.Guard, self.folder, self.choice, self.folder, 0, [sys.executable, '-c', 'print(1)']),
                         'guard_failed')


class CommandTest(SwitchCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with (contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
              mock.patch.object(apply, 'default_dir', return_value=self.folder / 'state'),
              mock.patch.object(apply, 'admin_dir', return_value=self.folder / 'admin')):
            return apply.main(list(argv)), out.getvalue(), err.getvalue()

    def test_one_command_previews_asks_and_applies(self):
        system = FakeResolved()
        backends = {'native': apply.Resolved(system, root=self.folder, tool=LinuxTest.tool)}

        async def probe(self, endpoint, questions):
            return PickTest.honest(questions)
        with (mock.patch.object(apply, 'native', return_value=backends), mock.patch.object(dns.Prober, '__call__', probe),
              mock.patch.object(dns, 'has_ipv6', return_value=False),
              mock.patch.object(apply.Switch.__init__, '__kwdefaults__',
                                dict(apply.Switch.__init__.__kwdefaults__, check=lambda: True))):
            code, out, _ = self.call('preview', '--region', 'RU', '--json')
            self.assertEqual((code, json.loads(out)['choice']['id']), (0, 'google'))
            self.assertEqual(system.calls, [])
            with mock.patch('builtins.input', return_value='n'):
                self.assertEqual(self.call('on', '--region', 'RU')[::2], (1, 'confirmation_required\n'))
            self.assertEqual(system.calls, [])
            code, out, _ = self.call('on', '--resolver', 'quad9', '--yes', '--json')
            self.assertEqual((code, json.loads(out)), (0, {'state': 'on'}))
            self.assertIn('9.9.9.9#dns.quad9.net', backends['native'].path.read_text('utf-8'))
            self.assertEqual(json.loads(self.call('status', '--json')[1])['choice']['id'], 'quad9')
            self.assertEqual(self.call('off', '--yes')[:2], (0, 'off\n'))
            self.assertEqual(json.loads(self.call('off', '--yes', '--json')[1]), {'ok': False, 'code': 'nothing_to_restore'})
            self.assertEqual(self.call('on', '--resolver', 'nobody')[2], 'unknown_resolver\n')
            self.assertEqual(self.call('on', '--method', 'profile')[2], 'dns_method_unavailable\n')
            target = self.folder / 'phone.mobileconfig'
            self.assertEqual(self.call('profile', '--region', 'TR', '--output', str(target))[0], 0)
            self.assertEqual(plistlib.loads(target.read_bytes())['PayloadContent'][0]['DNSSettings']['ServerURL'],
                             'https://dns.nextdns.io/dns-query')

    @unittest.skipUnless(POSIX and threading.current_thread() is threading.main_thread(), 'POSIX signals')
    def test_a_session_ends_on_a_signal_and_prints_json_only(self):
        names = [signal.SIGINT, signal.SIGTERM, signal.SIGHUP]
        for name in names:
            self.addCleanup(signal.signal, name, signal.getsignal(name))

        def run(plan, data, stop, *, confirmed, on_active):
            on_active()
            for name in names:
                stop.clear()
                os.kill(os.getpid(), name)
                self.assertTrue(stop.wait(5), name)
        for as_json, shown in ((True, '{"state": "on"}\n'), (False, 'Encrypted DNS is on. Press Ctrl+C to turn it off.\n')):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                apply._session(mock.Mock(run=run), None, mock.Mock(json=as_json, data='data'))
            self.assertEqual(out.getvalue(), shown)

    def test_a_file_that_cannot_be_written_has_a_code(self):
        choice = dns.Choice.of(CLOUDFLARE, 'doh')
        with (mock.patch.object(apply, '_choose', mock.AsyncMock(return_value=('profile', choice))),
              mock.patch.object(apply, 'native', return_value={})):
            self.assertEqual(self.call('profile', '--json', '--output', str(self.folder / 'no' / 'x'))[:2],
                             (1, '{"ok": false, "code": "storage_error"}\n'))

    def test_a_session_started_with_sudo_is_not_reported_as_off(self):
        with mock.patch.object(apply, 'native', return_value={}):
            self.assertEqual(self.call('status')[1], 'off\n')
            if POSIX:
                (self.folder / 'admin').mkdir()
                (self.folder / 'admin' / 'system-dns-recovery.json').write_text('')
                self.assertEqual(self.call('status')[1], 'admin_required\n')
            self.assertEqual(len(json.loads(self.call('list', '--region', 'KZ', '--json')[1])), len(CATALOG.resolvers))


if __name__ == '__main__':
    unittest.main()
