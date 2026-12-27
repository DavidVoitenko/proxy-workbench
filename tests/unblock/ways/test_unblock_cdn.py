"""The CDN address search against local servers: request bytes, verdicts, limits and closing."""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import datetime
import errno
import gc
import ipaddress
import json
import logging
import os
from pathlib import Path
import random
import re
import socket
import ssl
import subprocess
import tempfile
import time
import unittest
from unittest import mock
import warnings

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.unblock.ways import cdn
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.vpn.distribution import VpnError, resolve_pinned


UUID = '9d0cb9d0-964f-4ef6-897d-6c6b3ccf9e68'
DOMAIN = 'node.example.com'


def node(kind='vless', network='ws', server=DOMAIN, port=443, **options):
    account = {'password': 'secret-password'} if kind == 'trojan' else {'uuid': UUID, 'tls': True}
    if kind == 'vmess':
        account |= {'alterId': 0, 'cipher': 'auto'}
    options = {key.replace('_', '-'): value for key, value in options.items()}
    return Node.build({'type': kind, 'server': server, 'port': port, 'network': network,
                       **account, **options}, 'mine')


def certificate(folder, name, issuer=None):
    """(certificate path, key path, (certificate, key)) for one name, or a CA without an issuer."""
    key, now = ec.generate_private_key(ec.SECP256R1()), datetime.datetime.now(datetime.timezone.utc)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    (parent, signer), hour = issuer or (None, key), datetime.timedelta(hours=1)
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(parent.subject if parent else subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - hour).not_valid_after(now + 24 * hour)
               .add_extension(x509.BasicConstraints(ca=parent is None, path_length=None), True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
               .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False))
    cert = builder.add_extension(
        x509.SubjectAlternativeName([x509.DNSName(name)]) if parent else
        x509.KeyUsage(*[False] * 5, True, True, False, False), parent is None).sign(signer, hashes.SHA256())
    chain, private = Path(folder, f'{name}.crt'), Path(folder, f'{name}.key')
    chain.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    return chain, private, (cert, key)


class RequestHpack(cdn._Hpack):
    """The client side of the static table, for reading requests."""

    ROWS = {1: (':authority', ''), 2: (':method', 'GET'), 3: (':method', 'POST'), 4: (':path', '/'),
            5: (':path', '/index.html'), 7: (':scheme', 'https'), 16: ('accept-encoding', 'gzip, deflate'),
            31: ('content-type', ''), 58: ('user-agent', '')}

    def _entry(self, index):
        return self.ROWS.get(index, ('', '')) if index <= 61 else super()._entry(index)


def block(*fields):
    return b''.join(b'\0' + cdn._literal(name) + cdn._literal(value) for name, value in fields)


async def mute(reader, writer):
    """A peer that accepts a connection and never answers."""
    with contextlib.suppress(OSError):
        while await reader.read(4096):
            pass
    writer.transport.abort()


class FakeEdge:
    """A TLS server that records requests. `reply(request)` gives the bytes to send back."""

    def __init__(self, reply, chain, key, alpn=('h2', 'http/1.1')):
        self.reply, self.requests, self.closed, self.names, self.tasks = reply, [], 0, {}, {}
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(chain, key)
        self.context.set_alpn_protocols(list(alpn))
        self.context.sni_callback = lambda tls, name, _context: self.names.__setitem__(tls, name)

    async def start(self, host='127.0.0.1'):
        self.server = await asyncio.start_server(self.accept, host, 0, ssl=self.context)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    def accept(self, reader, writer):
        self.tasks[asyncio.create_task(self.serve(reader, writer))] = writer.transport

    async def serve(self, reader, writer):
        tls = writer.get_extra_info('ssl_object')
        request = dict(sni=self.names.get(tls), alpn=tls.selected_alpn_protocol())
        try:
            read = self.read_http2 if request['alpn'] == 'h2' else self.read_http1
            if request['alpn'] == 'h2':
                writer.write(cdn._frame(4, 0, 0))
            request.update(await read(reader))
            self.requests.append(request)
            answer = self.reply(request)
            if answer:
                writer.write(answer)
                await writer.drain()
            while await reader.read(4096):
                pass
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            self.closed += 1
            writer.transport.abort()

    @staticmethod
    async def read_http1(reader):
        raw = await reader.readuntil(b'\r\n\r\n')
        first, *lines = raw.decode().split('\r\n')
        method, path, _ = first.split(' ')
        headers = dict(line.split(': ', 1) for line in lines if line)
        return dict(raw=raw, method=method, path=path, host=headers['Host'],
                    headers={k.lower(): v for k, v in headers.items()})

    @staticmethod
    async def read_http2(reader):
        if await reader.readexactly(24) != b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n':
            raise AssertionError('no HTTP/2 preface')
        while True:
            head = await reader.readexactly(9)
            body = await reader.readexactly(int.from_bytes(head[:3], 'big'))
            if head[3] == 1:
                start = 5 if head[4] & 32 else 0
                headers = dict(RequestHpack().decode(body[start:]))
                return dict(flags=head[4], method=headers[':method'], path=headers[':path'],
                            host=headers[':authority'], headers=headers)

    async def stop(self):
        self.server.close()
        for task, transport in self.tasks.items():
            task.cancel()
            transport.abort()
        for error in filter(None, await asyncio.gather(*self.tasks, return_exceptions=True)):
            if isinstance(error, Exception):
                raise error


def upgrade(request, **changes):
    key = request['headers'].get('sec-websocket-key', '')
    accept = cdn.base64.b64encode(cdn.hashlib.sha1(
        (key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
    headers = {'Connection': 'Upgrade', 'Upgrade': 'websocket',
               **({'Sec-WebSocket-Accept': accept} if key else {}), **changes}
    return b'HTTP/1.1 101 Switching Protocols\r\n' + ''.join(
        f'{k}: {v}\r\n' for k, v in headers.items() if v).encode() + b'\r\n'


def status(code, **headers):
    lines = ''.join(f'{k.replace("_", "-")}: {v}\r\n' for k, v in headers.items())
    return lambda _request: f'HTTP/1.1 {code} Text\r\n{lines}Content-Length: 0\r\n\r\n'.encode()


def http2(*fields, trailers=None, before=b''):
    """A server's first frames: settings, a ping, then the answer on stream 1."""
    frames = cdn._frame(4, 0, 0) + cdn._frame(6, 0, 0, b'12345678') + before
    frames += cdn._frame(1, 4 if trailers is not None else 5, 1, block(*fields))
    if trailers is not None:
        frames += cdn._frame(0, 0, 1, b'data') + cdn._frame(1, 5, 1, block(*trailers))
    return lambda _request: frames


GRPC_OK = ((':status', '200'), ('content-type', 'application/grpc'))


class RangeTests(unittest.IsolatedAsyncioTestCase):
    def test_builtin_lists_are_public_networks_with_a_date(self):
        for name, ranges in cdn.BUILTIN.items():
            self.assertEqual(ranges.provider, name)
            datetime.date.fromisoformat(ranges.checked)
            self.assertEqual(cdn.parse_ranges(ranges.networks), ranges.networks)
            self.assertEqual(ranges.v4 + ranges.v6, ranges.networks)
            self.assertTrue(all(ipaddress.ip_network(item).is_global for item in ranges.networks))
        self.assertEqual((len(cdn.BUILTIN['cloudflare'].v4), len(cdn.BUILTIN['cloudflare'].v6)), (15, 7))
        self.assertIn('104.16.0.0/13', cdn.BUILTIN['cloudflare'].v4)

    def test_pasted_ranges(self):
        text = '104.16.5.9/24, 203.0.113.7  # mine\n\n2606:4700::/32;104.16.5.0/24'
        self.assertEqual(cdn.parse_ranges(text), ('104.16.5.0/24', '203.0.113.7/32', '2606:4700::/32'))
        for code, values in [('cdn_no_ranges', ('', '# only a note')), ('cdn_invalid_range', (
                '0.0.0.0/0', '10.0.0.0/7', '2000::/3', '224.0.0.0/24', 'example.com', '1.2.3.4/33'))]:
            for text in values:
                with self.subTest(text), self.assertRaises(UnblockError) as caught:
                    cdn.parse_ranges(text)
                self.assertEqual(caught.exception.code, code)
        with self.assertRaises(UnblockError) as caught:
            cdn.parse_ranges(str(ipaddress.ip_address(0x01000000 + n)) for n in range(cdn.MAX_RANGES + 1))
        self.assertEqual(caught.exception.code, 'cdn_too_many_ranges')

    async def test_refresh_reads_each_official_format(self):
        bodies = {
            'https://www.cloudflare.com/ips-v4': b'104.16.0.0/13\n172.64.0.0/13',
            'https://www.cloudflare.com/ips-v6': '2606:4700::/32\n',
            'https://api.fastly.com/public-ip-list': json.dumps(
                {'addresses': ['151.101.0.0/16'], 'ipv6_addresses': ['2a04:4e40::/32']}),
            'https://api.gcore.com/cdn/public-ip-list': json.dumps(
                {'addresses': ['92.223.40.16/32'], 'addresses_v6': ['2a03:90c0:31:2801::208/128']}).encode()}
        asked = []

        async def fetch(url):
            asked.append(url)
            return bodies[url]
        expected = {'cloudflare': ('104.16.0.0/13', '172.64.0.0/13', '2606:4700::/32'),
                    'fastly': ('151.101.0.0/16', '2a04:4e40::/32'),
                    'gcore': ('92.223.40.16/32', '2a03:90c0:31:2801::208/128')}
        for provider, networks in expected.items():
            ranges = await cdn.refresh(fetch, provider)
            self.assertEqual((ranges.provider, ranges.networks), (provider, networks))
            self.assertEqual(cdn.Ranges.restore(json.loads(json.dumps(ranges.record()))), ranges)
        self.assertEqual(asked, list(bodies))

    async def test_refresh_rejects_a_wrong_list(self):
        good = {'addresses': ['151.101.0.0/16'], 'ipv6_addresses': ['2a04:4e40::/32']}
        for body in ('<html>Sign in to Wi-Fi</html>', '[]', '{}', b'\xff\xfe', 7, '[' * 500_000,
                     'x' * (cdn._LIST_BYTES + 1),
                     json.dumps(dict(good, addresses=['192.168.0.0/16'])),
                     json.dumps(dict(good, addresses=['0.0.0.0/0'])),
                     json.dumps(dict(good, ipv6_addresses=[]))):
            with self.subTest(str(body)[:40]), self.assertRaises(UnblockError) as caught:
                await cdn.refresh(mock.AsyncMock(return_value=body), 'fastly')
            self.assertEqual(caught.exception.code, 'cdn_list_invalid')
        with self.assertRaises(UnblockError) as caught:
            await cdn.refresh(mock.AsyncMock(side_effect=OSError('proxy password')), 'fastly')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('cdn_list_unavailable', None))
        for record in ({}, None, dict(provider=[], checked='2026-12-22', networks=[]),
                       dict(provider='fastly', checked='today', networks=[]),
                       dict(provider='fastly', checked='2026-12-22', networks=['10.0.0.0/8', 'fd00::/32'])):
            with self.subTest(record=record), self.assertRaises(UnblockError):
                cdn.Ranges.restore(record)

    def test_sample_spreads_over_blocks_without_repeats(self):
        ranges = cdn.BUILTIN['cloudflare']
        networks = [ipaddress.ip_network(item) for item in ranges.networks]
        picked = [ipaddress.ip_address(item) for item in cdn.sample(ranges.v4, 1000, seed=5)]
        self.assertEqual(len({int(item) >> 8 for item in picked}), 1000)
        self.assertTrue(all(any(item in net for net in networks) for item in picked))
        self.assertFalse({int(item) & 255 for item in picked} & {0, 255})
        self.assertGreater(len({int(item) & 255 for item in picked}), 200)
        both = [ipaddress.ip_address(item) for item in cdn.sample(ranges, 101, seed=5)]
        six = [item for item in both if item.version == 6]
        self.assertEqual((len(both), len(six)), (101, 50))
        self.assertEqual(len({int(item) >> 80 for item in six}), 50)
        self.assertEqual(cdn.sample(ranges, 50, seed=1), cdn.sample(ranges, 50, seed=1))
        self.assertNotEqual(cdn.sample(ranges, 50, seed=1), cdn.sample(ranges, 50, seed=2))

    def test_sample_is_uniform_over_blocks_not_over_ranges(self):
        picked = [item for seed in range(40)
                  for item in cdn.sample(['104.16.0.0/16', '172.64.0.0/18', '172.64.64.0/20',
                                          '172.65.0.0/20', '172.66.0.0/19', '172.67.0.0/24'], 90, seed)]
        share = sum(item.startswith('104.16.') for item in picked) / len(picked)
        self.assertAlmostEqual(share, 256 / (256 + 64 + 16 + 16 + 32 + 1), delta=0.04)

    def test_small_ranges_are_used_up_and_not_exceeded(self):
        self.assertEqual(sorted(cdn.sample('203.0.113.8/30 203.0.113.10 198.51.100.7', 50)),
                         ['198.51.100.7', '203.0.113.10', '203.0.113.11', '203.0.113.8', '203.0.113.9'])
        self.assertEqual(sorted(int(item.rsplit('.', 1)[1]) for item in cdn.sample(['203.0.113.0/24'], 1000)),
                         list(range(1, 255)))
        self.assertEqual(len(cdn.sample('203.0.113.8/31 2606:4700::/32', 100)), 100)
        for count in (0, 1001, True, 2.0):
            with self.subTest(count), self.assertRaises(UnblockError):
                cdn.sample(['203.0.113.0/24'], count)


class NodeTests(unittest.TestCase):
    def test_eligible(self):
        yes = [node(), node('vmess'), node('trojan'), node(network='grpc'), node('trojan', 'grpc'),
               node(network='xhttp'), node(ws_opts={'v2ray-http-upgrade': True}),
               node(server='104.16.1.1', servername=DOMAIN),
               node(server='104.16.1.1', ws_opts={'headers': {'host': DOMAIN}}),
               node('trojan', server='104.16.1.1', sni=DOMAIN), node(skip_cert_verify=True)]
        with self.assertRaisesRegex(UnblockError, 'invalid_field'):
            node(ws_opts={'path': '/a\r\nX: y'})
        base = node()
        injected = dataclasses.replace(base, options={**base.options, 'ws-opts': {'path': '/a\r\nX: y'}})
        with self.assertRaisesRegex(UnblockError, 'invalid_field'):
            Node.build(injected.options)
        no = [node(network='tcp'), node(network='h2'), node(network='http'), node(tls=False),
              node(reality_opts={'public-key': 'x'}), node(server='104.16.1.1'), node(server='localhost'),
              node('vmess', 'xhttp'), node(network='xhttp', alpn=['h3']), node(ws_opts='text'),
              injected,
              node(ws_opts={'headers': {'A b': 'c'}}),
              node(servername='104.16.1.1'), node(ws_opts={'headers': {'Host': '104.16.1.1'}}),
              node('trojan', alpn='h2'), node('trojan', alpn=['x' * 256]),
              Node.build({'type': 'ss', 'server': DOMAIN, 'port': 443, 'cipher': 'rc4', 'password': 'p'})]
        for item in yes:
            self.assertTrue(cdn.eligible(item), item.options)
        for item in no:
            self.assertFalse(cdn.eligible(item), item.options)
        self.assertEqual([cdn.reveals_name(node(ech_opts=ech)) for ech in (None, {}, {'enable': True})],
                         [False, False, True])

    def test_apply_changes_the_server_and_pins_derived_names(self):
        edge = cdn.Edge('104.16.9.9', 20.0, 0.0, True)
        cases = [
            (node(), {'servername': DOMAIN, 'ws-opts': {'headers': {'Host': DOMAIN}}}),
            (node(servername='tls.example.com', ws_opts={'path': '/p'}),
             {'ws-opts': {'path': '/p', 'headers': {'Host': DOMAIN}}}),
            (node('trojan', sni='tls.example.com'), {'ws-opts': {'headers': {'Host': 'tls.example.com'}}}),
            (node(ws_opts={'path': '/p', 'headers': {'host': 'cdn.example.com'}}),
             {'servername': 'cdn.example.com'}),
            (node(servername=DOMAIN, ws_opts={'headers': {'Host': 'cdn.example.com'}}), {}),
            (node(network='grpc', grpc_opts={'grpc-service-name': 's'}), {'servername': DOMAIN}),
            (node('trojan', 'grpc'), {'sni': DOMAIN}),
            (node(network='xhttp', xhttp_opts={'path': '/x'}), {'servername': DOMAIN}),
            (node(server='104.16.1.1', servername=DOMAIN), {'ws-opts': {'headers': {'Host': DOMAIN}}}),
        ]
        for before, added in cases:
            with self.subTest(before.options):
                original = json.dumps(before.options)
                after = cdn.apply(before, edge)
                self.assertEqual(after.options, {**before.options, 'server': '104.16.9.9', **added})
                self.assertEqual((after.name, after.source), ('mine', 'personal'))
                self.assertEqual(json.dumps(before.options), original)
                self.assertTrue(cdn.eligible(after))
                self.assertEqual(cdn._names(after), cdn._names(before))
                self.assertEqual(cdn.apply(after, edge), after)

    def test_apply_moves_an_xhttp_download_through_the_same_server(self):
        edge = cdn.Edge('104.16.9.9', 20.0, 0.0, True)

        def download(**settings):
            before = node(network='xhttp', xhttp_opts={'path': '/x', 'download-settings': settings})
            return cdn.apply(before, edge).options['xhttp-opts']
        self.assertEqual(download(server=DOMAIN), {'path': '/x', 'download-settings': {'server': '104.16.9.9'}})
        # Without its own name this server would inherit the pinned one.
        self.assertEqual(download(server='down.example.org')['download-settings'],
                         {'server': 'down.example.org', 'servername': 'down.example.org'})
        self.assertEqual(download(path='/d')['download-settings'], {'path': '/d'})

    def test_apply_refuses_unverified_addresses_and_wrong_nodes(self):
        bad = cdn.Edge('104.16.9.9', None, 1.0, False, 'tls')
        with self.assertRaises(UnblockError) as caught:
            cdn.apply(node(), bad)
        self.assertEqual(caught.exception.code, 'cdn_edge_not_verified')
        for item, address, code in [(node(network='tcp'), '104.16.9.9', 'cdn_not_eligible'),
                                    (node(), 'other.example.org', 'cdn_invalid_address')]:
            with self.assertRaises(UnblockError) as caught:
                cdn.apply(item, cdn.Edge(address, 1.0, 0.0, True))
            self.assertEqual(caught.exception.code, code)

    def test_apply_removes_only_an_ip_version_that_forbids_the_address(self):
        both = four, six = [cdn.Edge(ip, 1.0, 0.0, True) for ip in ('104.16.9.9', '2606:4700::1')]
        for version, kept in [('ipv4', [four]), ('ipv6', [six]), ('dual', both), ('ipv4-prefer', both)]:
            for edge in (four, six):
                after = cdn.apply(node(ip_version=version), edge)
                self.assertEqual(after.options.get('ip-version'), version if edge in kept else None)

    def test_paths_follow_the_core(self):
        def path(**options):
            return cdn._target(node(**options)).path
        self.assertEqual(path(), '/')
        self.assertEqual(path(ws_opts={'path': 'ws?z=1&ed=2048&a=b'}), '/ws?a=b&z=1')
        self.assertEqual(path(ws_opts={'path': '/ws?z=1&a=b'}), '/ws?z=1&a=b')
        self.assertEqual(path(ws_opts={'path': '/ws?ed=2048'}), '/ws')
        self.assertEqual(path(ws_opts={'path': '/a b/%20ы#x'}), '/a%20b/%20%D1%8B')
        self.assertEqual(path(network='grpc'), '/GunService/Tun')
        self.assertEqual(path(network='grpc', grpc_opts={'grpc-service-name': 'svc'}), '/svc/Tun')
        self.assertEqual(path(network='grpc', grpc_opts={'grpc-service-name': '/a/b'}), '/a/b')
        self.assertEqual(path(network='xhttp', xhttp_opts={'path': '/x'}), '/x/')
        self.assertEqual(path(network='xhttp', xhttp_opts={
            'path': '/x', 'session-placement': 'query', 'seq-placement': 'query'}), '/x')
        self.assertNotIn('secret-path', repr(cdn._target(node(ws_opts={'path': '/secret-path'}))))

    def test_hpack_decodes_the_rfc_examples(self):
        # RFC 7541 C.6.1 and C.6.2: Huffman strings, then references into the dynamic table.
        decoder, date = cdn._Hpack(), 'Mon, 21 Oct 2013 20:13:21 GMT'
        first = decoder.decode(bytes.fromhex(
            '488264025885aec3771a4b6196d07abe941054d444a8200595040b8166e082a62d1bff'
            '6e919d29ad171863c78f0b97c8e9ae82ae43d3'))
        self.assertEqual([value for _, value in first], ['302', 'private', date, 'https://www.example.com'])
        second = decoder.decode(bytes.fromhex('4883640effc1c0bf'))
        self.assertEqual([value for _, value in second], ['307', 'private', date, 'https://www.example.com'])
        self.assertEqual(second[0][0], ':status')
        # C.1.2: 1337 does not fit a 5-bit prefix. Here it is a table size update.
        self.assertEqual(cdn._Hpack().decode(bytes.fromhex('3f9a0a88')), [(':status', '200')])
        decoder.decode(b'\x40\x01a\x01b' * 300)
        self.assertEqual(len(decoder.dynamic), 128)
        for broken in ('ff', '80', '4882', 'fe', '3fffffffffffffff01'):
            with self.subTest(broken), self.assertRaises((ValueError, IndexError)):
                cdn._Hpack().decode(bytes.fromhex(broken))
        # The probe's own long header values, on both sides of the 7-bit prefix.
        for size in (0, 126, 127, 128, 254, 255, 5000):
            text = 'x' * size
            self.assertEqual(cdn._Hpack().decode(b'\0' + cdn._literal('a') + cdn._literal(text)), [('a', text)])


class NetworkCase(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # The servers here see broken handshakes on purpose, and asyncio logs each of them.
        logger = logging.getLogger('asyncio')
        cls.addClassCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.CRITICAL)
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = folder.name
        cls.ca, _, issuer = certificate(cls.folder, 'Test CA')
        cls.chain, cls.key, (cls.cert, _) = certificate(cls.folder, DOMAIN, issuer)
        cls.other = certificate(cls.folder, 'other.example.com', issuer)[:2]

    def trust(self):
        return ssl.create_default_context(cafile=str(self.ca))

    async def edge(self, reply, *, files=None, alpn=('h2', 'http/1.1'), host='127.0.0.1'):
        edge = await FakeEdge(reply, *(files or (self.chain, self.key)), alpn).start(host)
        self.addAsyncCleanup(edge.stop)
        return edge

    def route(self, addresses, default=None):
        """Send connections for other addresses to local ports, and record them."""
        loop, real = asyncio.get_running_loop(), asyncio.get_running_loop().sock_connect
        self.dialed, self.sockets = [], []

        async def connect(sock, address):
            self.dialed.append(address)
            self.sockets.append(sock)
            port = addresses.get(address[0], default)
            if port is None:
                raise ConnectionRefusedError
            if port == 'drop':
                await asyncio.sleep(60)
            await real(sock, ('127.0.0.1', port))
        loop.sock_connect = connect

    async def one(self, item, reply, **options):
        """Scan 127.0.0.1 with one attempt; returns the edge record and the recorded server."""
        server = await self.edge(reply, **{k: options.pop(k) for k in ('files', 'alpn') if k in options})
        edge, = await cdn.scan(item.replace(port=server.port), ['127.0.0.1'], context=self.trust(),
                               **{'attempts': 1, 'timeout': 2, **options})
        return edge, server


class ProbeTests(NetworkCase):
    async def test_websocket_request_bytes_and_success(self):
        item = node(servername=DOMAIN, ws_opts={
            'path': '/ws?ed=2048',
            'headers': {'Host': 'cdn.example.com', 'Origin': 'https://example.com', 'Upgrade': 'no'}})
        edge, server = await self.one(item, upgrade)
        self.assertGreater(edge.latency_ms, 0)
        self.assertEqual(edge, cdn.Edge('127.0.0.1', edge.latency_ms, 0.0, True, 'ok', 101))
        request = server.requests[0]
        self.assertEqual((request['sni'], request['alpn']), (DOMAIN, 'http/1.1'))
        key = request['headers']['sec-websocket-key']
        self.assertEqual(len(cdn.base64.b64decode(key)), 16)
        self.assertEqual(request['raw'], (
            f'GET /ws HTTP/1.1\r\nHost: cdn.example.com\r\norigin: https://example.com\r\n'
            f'user-agent: Go-http-client/1.1\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n'
            f'Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n').encode())

    async def test_websocket_verdicts(self):
        for reply, code, ok, answer in [
                (lambda r: upgrade(r, **{'Sec-WebSocket-Accept': 'AAAA'}), 'answer', False, 101),
                (lambda r: upgrade(r, Upgrade='h2c'), 'answer', False, 101),
                (lambda r: upgrade(r, Connection='keep-alive, Upgrade'), 'answer', False, 101),
                (lambda r: b'HTTP/1.1 103 Early Hints\r\n\r\n' + upgrade(r), 'ok', True, 101),
                (status(404, Server='nginx'), 'refused', True, 404), (status(400), 'refused', True, 400),
                (status(404, cf_mitigated='challenge'), 'answer', False, 404),
                (status(403), 'answer', False, 403), (status(409), 'answer', False, 409),
                (status(200), 'answer', False, 200), (status(522), 'answer', False, 522),
                (lambda r: b'SSH-2.0-OpenSSH\r\n\r\n', 'answer', False, None)]:
            edge, _ = await self.one(node(), reply)
            with self.subTest(code=code, status=answer):
                self.assertEqual((edge.code, edge.ok, edge.status), (code, ok, answer))

    async def test_trojan_over_websocket_offers_its_own_alpn_list(self):
        # A CDN takes h2 from the list, and then the core's HTTP/1.1 upgrade cannot work.
        cases = ('trojan', None, 'alpn'), ('trojan', 'none', 'alpn'), ('trojan', 'chrome', 'ok'), ('vless', None, 'ok')
        for kind, browser, code in cases:
            item = node(kind, alpn=['h2', 'http/1.1'], client_fingerprint=browser)
            edge, server = await self.one(item, upgrade)
            self.assertEqual((edge.code, len(server.requests)), (code, int(code == 'ok')))

    async def test_httpupgrade_needs_no_websocket_key(self):
        item = node('trojan', ws_opts={'path': '/up', 'v2ray-http-upgrade': True})
        edge, server = await self.one(item, upgrade)
        request, = server.requests
        self.assertEqual((edge.code, edge.status, request['path'], request['host']), ('ok', 101, '/up', DOMAIN))
        self.assertNotIn('sec-websocket-key', request['headers'])

    async def test_grpc_request_and_verdicts(self):
        item = node(network='grpc', grpc_opts={'grpc-service-name': 'svc', 'grpc-user-agent': 'agent/1'})
        edge, server = await self.one(item, http2(*GRPC_OK, ('grpc-status', '0')))
        self.assertEqual((edge.code, edge.ok, edge.status), ('ok', True, 200))
        request = server.requests[0]
        self.assertEqual(request['headers'], {
            ':method': 'POST', ':scheme': 'https', ':authority': DOMAIN, ':path': '/svc/Tun',
            'user-agent': 'agent/1', 'content-type': 'application/grpc', 'te': 'trailers'})
        self.assertEqual((request['sni'], request['alpn'], request['flags']), (DOMAIN, 'h2', 5))
        for reply, code, answer in [
                (http2(*GRPC_OK, trailers=()), 'ok', 200),
                (http2(*GRPC_OK, trailers=(('grpc-status', '0'),)), 'ok', 200),
                (http2(*GRPC_OK, trailers=(('grpc-status', '12'),)), 'refused', 200),
                (http2(*GRPC_OK, trailers=(('grpc-status', '14'),)), 'answer', 200),
                (http2((':status', '200'), ('content-type', 'text/html')), 'answer', 200),
                (http2((':status', '404')), 'refused', 404), (http2((':status', '502')), 'answer', 502),
                (http2(*GRPC_OK, before=cdn._frame(1, 4, 1, block((':status', '103')))), 'ok', 200),
                (http2((':status', 'x')), 'answer', None),
                (lambda _: cdn._frame(4, 0, 0) + cdn._frame(3, 0, 1, bytes(4)), 'silent', None),
                (lambda _: cdn._frame(7, 0, 0, bytes(8)), 'silent', None),
                (lambda _: cdn._frame(6, 0, 0, bytes(8)) * 2000, 'answer', None),
                (lambda _: b'\xff\xff\xff' + bytes(6), 'answer', None)]:
            edge, _ = await self.one(item, reply)
            with self.subTest(code=code, status=answer):
                self.assertEqual((edge.code, edge.ok, edge.status), (code, code in ('ok', 'refused'), answer))

    async def test_grpc_header_block_in_padded_and_continued_frames(self):
        raw = block(*GRPC_OK, ('grpc-status', '0'))
        frames = (cdn._frame(1, 1 | 8 | 32, 1, b'\x03' + bytes(5) + raw[:20] + bytes(3))
                  + cdn._frame(9, 0, 1, raw[20:30]) + cdn._frame(9, 4, 1, raw[30:]))
        gc.collect()                        # What other tests have left behind is not of this one.
        with warnings.catch_warnings(record=True, action='always') as caught:
            edge, _ = await self.one(node(network='grpc'), lambda _: frames)
            await asyncio.sleep(0)
            gc.collect()
        unclosed = [str(item.message) for item in caught if 'unclosed' in str(item.message)]
        self.assertEqual((edge.code, unclosed), ('ok', []))

    async def test_grpc_open_stream_without_trailers_is_not_a_timeout(self):
        # The trailers never come: the answer that did arrive decides, before the deadline. It also decides
        # when every timer of the last moment fires at once: a clock with steps of 15.6 ms, a busy computer.
        frames = cdn._frame(4, 0, 0) + cdn._frame(1, 4, 1, block(*GRPC_OK))
        loop = asyncio.get_running_loop()
        for pause in (0, 0.9):
            def reply(_request, pause=pause):
                loop.call_later(0.1, time.sleep, pause)
                return frames
            edge, _ = await self.one(node(network='grpc'), reply, timeout=0.9)
            with self.subTest(pause=pause):
                self.assertEqual((edge.code, edge.status), ('ok', 200))
                self.assertLess(edge.latency_ms, 800)

    async def test_latency_is_finer_than_the_clock_of_the_loop(self):
        # On Windows before Python 3.13 that clock stands still for 15.6 ms, and good edges differ by less.
        loop, began = asyncio.get_running_loop(), time.perf_counter()
        for kind, reply in (('ws', upgrade), ('grpc', http2(*GRPC_OK, ('grpc-status', '0')))):
            with mock.patch.object(loop, 'time', return_value=loop.time()):
                edge, _ = await self.one(node(network=kind), reply)
            self.assertEqual(edge.code, 'ok')
            self.assertTrue(0 < edge.latency_ms < (time.perf_counter() - began) * 1000, edge)

    async def test_grpc_needs_http2(self):
        edge, server = await self.one(node(network='grpc'), upgrade, alpn=('http/1.1',))
        self.assertIn(edge.code, ('alpn', 'tls'))
        self.assertEqual((edge.ok, server.requests), (False, []))

    async def test_xhttp_preflight_over_both_protocols(self):
        options = dict(network='xhttp', xhttp_opts={'path': '/x', 'host': 'cdn.example.com', 'headers': {
            'X-Extra': '1', 'Origin': 'https://example.com', 'User-Agent': 'golang'}})
        edge, server = await self.one(node(**options), http2(
            (':status', '200'), ('access-control-allow-methods', 'POST')))
        request = server.requests[0]
        self.assertEqual((edge.code, edge.status, request['method'], request['path'], request['host'],
                          request['alpn']), ('ok', 200, 'OPTIONS', '/x/', 'cdn.example.com', 'h2'))
        fields = 'access-control-request-method', 'origin', 'user-agent'
        self.assertEqual([request['headers'][name] for name in fields],
                         ['POST', 'https://example.com', 'Go-http-client/2.0'])
        edge, server = await self.one(node(alpn=['http/1.1'], **options), status(200, X_Padding='XXX'))
        self.assertEqual((edge.code, server.requests[0]['alpn']), ('ok', 'http/1.1'))
        self.assertTrue(server.requests[0]['raw'].startswith(
            b'OPTIONS /x/ HTTP/1.1\r\nHost: cdn.example.com\r\nx-extra: 1\r\norigin: https://example.com\r\n'
            b'user-agent: Go-http-client/1.1\r\naccess-control-request-method: POST\r\n\r\n'))
        edge, server = await self.one(node(network='xhttp'), http2((':status', '200')))
        self.assertEqual([edge.code, *(server.requests[0]['headers'][name] for name in fields)],
                         ['answer', 'POST', f'https://{DOMAIN}', cdn._BROWSER])

    async def test_certificate_is_checked_even_when_the_node_skips_it(self):
        edge, server = await self.one(node(skip_cert_verify=True), upgrade, files=self.other)
        self.assertEqual((edge.code, edge.ok, edge.latency_ms, edge.loss), ('certificate', False, None, 1.0))
        self.assertEqual(server.requests, [])
        weak = self.trust()
        weak.check_hostname = False
        with self.assertRaises(ValueError):
            await cdn.scan(node(), ['127.0.0.1'], context=weak)

    async def test_where_a_connection_stops(self):
        async def reset(_reader, writer):
            writer.transport.abort()
        ports, quiet = [], await self.edge(lambda _: None)
        for handler in (reset, mute):
            server = await asyncio.start_server(handler, '127.0.0.1', 0)
            self.addCleanup(server.close)
            ports.append(server.sockets[0].getsockname()[1])
        with socket.create_server(('127.0.0.1', 0)) as free:
            closed = free.getsockname()[1]
        for port, code in zip((closed, *ports, quiet.port), ('unreachable', 'tls', 'tls', 'silent')):
            edge, = await cdn.scan(node(port=port), ['127.0.0.1'], timeout=0.6, context=self.trust())
            self.assertEqual((edge.code, edge.ok, edge.status), (code, False, None))

    async def test_ipv6_edge(self):
        try:
            server = await self.edge(upgrade, host='::1')
        except OSError:
            self.skipTest('no IPv6 loopback')
        loop = asyncio.get_running_loop()
        real = loop.sock_connect

        async def connect(sock, address):
            # As parse_address() in _overlapped.c of CPython: on Windows two items are always IPv4.
            if len(address) != (4 if sock.family == socket.AF_INET6 else 2):
                raise OSError(errno.EINVAL, 'WSAStringToAddressW')
            await real(sock, address)
        loop.sock_connect = connect
        edge, = await cdn.scan(node(port=server.port), ['::1'], attempts=1, context=self.trust())
        self.assertEqual((edge.address, edge.code), ('::1', 'ok'))
        self.assertEqual(cdn.apply(node(), edge).server, '::1')


class ScanTests(NetworkCase):
    async def scripted(self, script, addresses, **options):
        """Scan with `_attempt` replaced by `script(address, number of this attempt)`."""
        made = {}

        async def attempt(_target, address, _context, _timeout):
            made[address] = made.get(address, 0) + 1
            return await script(address, made[address])
        with mock.patch.object(cdn, '_attempt', attempt):
            return await cdn.scan(node(), addresses, **{'rate': 50, 'context': self.trust(), **options}), made

    @staticmethod
    async def fine(_address, _number):
        return 'ok', 101, 1.0

    async def test_attempts_loss_latency_and_order(self):
        async def script(address, number):
            return {'1.1.1.1': [('ok', 101, 30.0), ('silent', None, None), ('ok', 101, 50.0)],
                    '1.1.1.2': [('ok', 101, 90.0), ('ok', 101, 70.0), ('ok', 101, 80.0)],
                    '1.1.1.3': [('refused', 404, 5.0)] * 3,
                    '1.1.1.4': [('ok', 101, 9.0), ('tls', None, None), ('tls', None, None)],
                    '1.1.1.5': [('tls', None, None)], '1.1.1.6': [('answer', 403, 7.0)]}[address][number - 1]

        edges, made = await self.scripted(script, [f'1.1.1.{n}' for n in range(1, 7)])
        self.assertEqual([edge.record() for edge in edges[:4]], [
            dict(address='1.1.1.2', latency_ms=80.0, loss=0.0, ok=True, code='ok', status=101),
            dict(address='1.1.1.1', latency_ms=40.0, loss=0.333, ok=True, code='ok', status=101),
            dict(address='1.1.1.3', latency_ms=5.0, loss=0.0, ok=True, code='refused', status=404),
            dict(address='1.1.1.4', latency_ms=9.0, loss=0.667, ok=False, code='tls', status=None)])
        self.assertEqual({edge.address: (edge.code, edge.status, edge.loss) for edge in edges[4:]},
                         {'1.1.1.5': ('tls', None, 1.0), '1.1.1.6': ('answer', 403, 1.0)})
        self.assertEqual([made[f'1.1.1.{n}'] for n in range(1, 7)], [3, 3, 3, 3, 1, 1])

    async def test_stops_at_want_and_reports_progress(self):
        server = await self.edge(upgrade)
        self.route({'10.0.0.1': None, '10.0.0.2': 'drop'}, default=server.port)
        progress = []
        edges = await cdn.scan(     # one worker stays at the second address, so the other works alone
            node(), ['10.0.0.1', '10.0.0.2', *(f'10.0.1.{n}' for n in range(200))], want=3, attempts=2,
            concurrency=2, rate=50, timeout=30, context=self.trust(),
            on_progress=lambda *numbers: progress.append(numbers))
        self.assertEqual([edge.code for edge in edges], ['ok', 'ok', 'ok', 'unreachable'])
        self.assertEqual(progress, [(1, 202, 0), (2, 202, 1), (3, 202, 2), (4, 202, 3)])
        self.assertEqual(len(self.dialed), 8)
        self.assertEqual({port for _, port in self.dialed}, {443})
        self.assertTrue(all(sock.fileno() == -1 for sock in self.sockets))

    async def test_concurrency_and_rate(self):
        active, peak, starts = 0, 0, []

        async def script(_address, _number):
            nonlocal active, peak
            starts.append(time.monotonic())
            active, peak = active + 1, max(peak, active + 1)
            await asyncio.sleep(0.15)
            active -= 1
            return 'unreachable', None, None

        addresses = [f'1.1.{n}.1' for n in range(14)]
        edges, _ = await self.scripted(script, addresses, concurrency=4)
        self.assertEqual((len(edges), peak), (14, 4))
        starts.clear()
        began = time.monotonic()
        await self.scripted(script, addresses, concurrency=32)
        # 14 connections at 50 per second take 13 gaps of 20 ms; workers alone would start at once.
        # asyncio runs a timer up to one step of its clock early, and Windows had steps of 15.6 ms.
        self.assertGreater(starts[-1] - began, 13 / 50 - time.get_clock_info('monotonic').resolution - 1e-6)

    async def test_cancelling_closes_every_connection(self):
        held = []
        async def hold(reader, writer):
            held.append('open')
            await mute(reader, writer)
            held.append('closed')
        plain = await asyncio.start_server(hold, '127.0.0.1', 0)    # stays in the TLS handshake
        self.addCleanup(plain.close)
        quiet = await self.edge(lambda _: None)                     # stays without an HTTP answer
        self.route({'10.0.0.1': plain.sockets[0].getsockname()[1], '10.0.0.2': quiet.port, '10.0.0.3': 'drop'})
        task = asyncio.create_task(cdn.scan(node(), ['10.0.0.1', '10.0.0.2', '10.0.0.3'], rate=50, timeout=30,
                                            context=self.trust()))
        async with asyncio.timeout(3):
            while not (held and quiet.requests and len(self.dialed) == 3):
                await asyncio.sleep(0.01)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(all(sock.fileno() == -1 for sock in self.sockets))
        async with asyncio.timeout(3):
            while not (held == ['open', 'closed'] and quiet.closed == 1):
                await asyncio.sleep(0.01)
        self.assertEqual({item for item in asyncio.all_tasks() if 'worker' in repr(item)}, set())

    async def test_a_failing_callback_ends_the_scan(self):
        with self.assertRaises(ZeroDivisionError):
            await self.scripted(self.fine, ['1.1.1.1', '1.1.1.2'], on_progress=lambda *_: 1 / 0)
        self.assertEqual({item for item in asyncio.all_tasks() if 'worker' in repr(item)}, set())

    async def test_limits(self):
        async def script(_address, _number):
            raise AssertionError('no connection is allowed')
        for name, values in dict(concurrency=(0, 33, True, 1.5), rate=(0, 51, float('nan'), '9'),
                                 attempts=(0, 11), timeout=(0, 31), want=(0, 1001)).items():
            for value in values:
                with self.subTest(name, value=value), self.assertRaises(UnblockError) as caught:
                    await self.scripted(script, ['1.1.1.1'], **{name: value})
                self.assertEqual(caught.exception.code, 'cdn_invalid_limits')
        many = [str(ipaddress.ip_address(0x01000000 + n)) for n in range(1001)]
        for addresses, code in [(many, 'cdn_too_many_addresses'), (['example.com'], 'cdn_invalid_address'),
                                (['224.0.0.1'], 'cdn_invalid_address'), (['0.0.0.0'], 'cdn_invalid_address')]:
            with self.assertRaises(UnblockError) as caught:
                await self.scripted(script, addresses)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaisesRegex(UnblockError, 'cdn_not_eligible'):
            await cdn.scan(node(network='tcp'), ['1.1.1.1'])
        self.assertEqual(await cdn.scan(node(), []), [])

    async def test_repeated_addresses_are_checked_once(self):
        edges, made = await self.scripted(self.fine, ['1.1.1.1', '1.1.1.1', '::ffff', '0:0::ffff'], attempts=1)
        self.assertEqual((len(edges), made), (2, {'1.1.1.1': 1, '::ffff': 1}))

    async def keep(self, script, saved, addresses, **options):
        made = []

        async def attempt(_target, address, _context, _timeout):
            made.append(address)
            return script(address, made.count(address))
        with mock.patch.object(cdn, '_attempt', attempt):
            edges = await cdn.keep_best(node(), saved, addresses, rate=50, context=self.trust(), **options)
        return [edge.address for edge in edges], made

    async def test_saved_addresses_come_before_a_new_search(self):
        dead = {'1.1.1.3'}
        def script(address, number):
            # The second saved address loses only its first attempt.
            if address in dead or (address == '1.1.1.2' and number == 1):
                return 'unreachable', None, None
            return 'ok', 101, 10.0 * int(address[-1])

        search = mock.Mock(return_value=['1.1.1.1', '1.1.1.7', '1.1.1.8', '1.1.1.9'])
        saved = [cdn.Edge('1.1.1.1', 5.0, 0.0, True), '1.1.1.2', '1.1.1.3']
        found, made = await self.keep(script, saved, search, enough=2)
        search.assert_not_called()
        self.assertEqual((found, sorted(made)), (['1.1.1.1', '1.1.1.2'],
                                                 [f'1.1.1.{n}' for n in (1, 1, 1, 2, 2, 2, 3, 3, 3)]))
        found, made = await self.keep(script, saved, search, enough=3, want=4, concurrency=1)
        search.assert_called_once_with()
        self.assertEqual(found, ['1.1.1.1', '1.1.1.7', '1.1.1.8', '1.1.1.2'])
        self.assertEqual((made.count('1.1.1.1'), made.count('1.1.1.9')), (3, 0))
        dead.update(f'1.1.1.{n}' for n in range(10))
        self.assertEqual((await self.keep(script, saved, search))[0], [])
        dead.clear()
        self.assertEqual(await self.keep(script, ['1.1.1.4'], search, want=1), (['1.1.1.4'], ['1.1.1.4'] * 3))


def installed_core():
    data = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
    try:
        return resolve_pinned(Path(data))[0] if data else None
    except VpnError:
        return None


CORE = installed_core()


def free_ports():
    """Choose distinct ports below the ephemeral range before the core binds any of them."""
    candidates = range(20000, 32000)
    for port in random.sample(candidates, len(candidates)):
        try:
            socket.create_server(('127.0.0.1', port)).close()
        except OSError:
            continue
        yield port


@unittest.skipUnless(CORE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with a verified core')
class CoreTests(NetworkCase):
    """The same nodes through a real Mihomo, on 127.0.0.1 only."""

    async def core(self, config):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path, self.log = Path(folder.name, 'config.yaml'), Path(folder.name, 'core.log')
        path.write_text(json.dumps({'log-level': 'warning', 'ipv6': False, 'mode': 'rule',
                                    'rules': ['MATCH,REJECT'], **config}))
        with self.log.open('wb') as output:
            process = subprocess.Popen([str(CORE), '-d', folder.name, '-f', str(path)],
                                       stdout=output, stderr=subprocess.STDOUT)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        waiting, deadline = [item['port'] for item in config['listeners']], time.monotonic() + 8
        while waiting:
            try:
                _, writer = await asyncio.open_connection('127.0.0.1', waiting[0])
                writer.close()
                waiting.pop(0)
            except OSError:
                if process.poll() is not None or time.monotonic() > deadline:
                    self.fail(self.log.read_text(errors='replace')[-3000:])
                await asyncio.sleep(0.05)

    async def through(self, port, target):
        """GET the target through a local proxy port of the core; '' when it fails."""
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        try:
            writer.write(f'GET http://127.0.0.1:{target}/ HTTP/1.1\r\nHost: 127.0.0.1:{target}\r\n'
                         f'Connection: close\r\n\r\n'.encode())
            async with asyncio.timeout(4):
                return (await reader.read()).decode(errors='replace')
        except OSError:
            return ''
        finally:
            writer.close()

    async def test_scan_and_apply_with_real_servers(self):
        async def site(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 9\r\nConnection: close\r\n\r\nreached-1')
            await writer.drain()
            writer.close()

        target = await asyncio.start_server(site, '127.0.0.1', 0)
        self.addCleanup(target.close)
        users = {'vless': {'uuid': UUID}, 'vmess': {'uuid': UUID, 'alterId': 0},
                 'trojan': {'password': 'secret-password'}}
        tls = {'certificate': self.chain.read_text(), 'private-key': self.key.read_text()}
        cases = {
            'vless-ws': ({'path': '/ws?ed=2048'}, {'ws-path': '/ws'}),
            'vless-up': ({'path': '/up', 'v2ray-http-upgrade': True}, {'ws-path': '/up'}),
            'vless-grpc': ({'grpc-service-name': 'svc'}, {'grpc-service-name': 'svc'}),
            'vless-xhttp': ({'path': '/x'}, {'xhttp-config': {'path': '/x', 'host': DOMAIN}}),
            'vmess-ws': ({'path': '/vm'}, {'ws-path': '/vm'}),
            'trojan-grpc': ({'grpc-service-name': 'tr'}, {'grpc-service-name': 'tr'})}
        listeners, nodes, wrong, local = [], {}, {}, {}
        ports = free_ports()
        for name, (settings, inbound) in cases.items():
            kind, network = name.replace('up', 'ws').split('-')
            port, field = next(ports), f'{network}-opts'
            listeners.append({'name': f'in-{name}', 'type': kind, 'listen': '127.0.0.1', 'port': port,
                              'users': [dict(users[kind], username='u')], 'proxy': 'DIRECT', **tls, **inbound})
            # `ip-version` asks for IPv6 only, and the new address is IPv4.
            nodes[name] = node(kind, network, port=port, ip_version='ipv6', **{field: settings},
                               fingerprint=self.cert.fingerprint(hashes.SHA256()).hex())
            bad = {'path': '/nothing', 'grpc-service-name': 'nothing'}
            wrong[name] = nodes[name].replace(**{field: {k: bad.get(k, v) for k, v in settings.items()}})
            local[name] = next(ports)
            listeners.append({'name': f'use-{name}', 'type': 'mixed', 'listen': '127.0.0.1',
                              'port': local[name], 'proxy': name})
        edge = cdn.Edge('127.0.0.1', 1.0, 0.0, True)
        await self.core({'listeners': listeners, 'proxies': [
            cdn.apply(item, edge).outbound(name) for name, item in nodes.items()]})
        scans = await asyncio.gather(*(cdn.scan(item, ['127.0.0.1'], attempts=2, context=self.trust())
                                       for item in (*nodes.values(), *wrong.values())))
        for name, (good,), (bad,) in zip(nodes, scans, scans[len(nodes):]):
            with self.subTest(name):
                self.assertEqual((good.code, good.ok, good.loss), ('ok', True, 0.0))
                self.assertEqual((bad.code, bad.status), ('refused', 404))
        port = target.sockets[0].getsockname()[1]
        answers = await asyncio.gather(*(self.through(local[name], port) for name in nodes))
        self.assertEqual({name: answer[-9:] for name, answer in zip(nodes, answers)},
                         dict.fromkeys(nodes, 'reached-1'))

    async def test_the_core_sends_the_same_names_and_paths(self):
        """The original node, the node after `apply` and the probe must ask for the same thing."""
        def shown(headers):
            agent = 'browser' if 'Mozilla' in headers['user-agent'] else headers['user-agent']
            return headers.get('origin'), re.sub(r'curl/8\.\d+', 'curl', agent)
        server = await self.edge(lambda _: None)
        names = [(None, None, None), ('tls.example.com', None, 'golang'), (None, 'cdn.example.com', 'curl'),
                 ('tls.example.com', 'cdn.example.com', 'firefox')]
        cases = []
        for kind, network in [('vless', 'ws'), ('vmess', 'ws'), ('trojan', 'ws'), ('vless', 'grpc'),
                              ('vmess', 'grpc'), ('trojan', 'grpc'), ('vless', 'xhttp')]:
            for name, host, agent in names[:2] if network == 'grpc' else names:
                headers = {'User-Agent': agent, 'Origin': 'https://a.example'} if agent else {}
                mark, host = f'c{len(cases)}', host or ''
                settings = {
                    'grpc': {'grpc-service-name': mark},
                    'ws': {'path': f'/{mark} a?z=1&ed=0&b=1', 'headers': {**headers, 'Host': host}},
                    'xhttp': {'path': f'/{mark} a?b', 'mode': 'stream-one', 'host': host, 'headers': headers}}
                cases.append(node(kind, network, port=server.port, skip_cert_verify=True, **{
                    'sni' if kind == 'trojan' else 'servername': name, f'{network}-opts': settings[network]}))
        edge, proxies, listeners = cdn.Edge('127.0.0.1', 1.0, 0.0, True), [], []
        ports = free_ports()
        for index, item in enumerate(cases):
            for stage, value in (('before', item), ('after', cdn.apply(item, edge))):
                name = f'{index}-{stage}'
                proxies.append(value.outbound(name))
                listeners.append({'name': f'in-{name}', 'type': 'mixed', 'listen': '127.0.0.1',
                                  'port': next(ports), 'proxy': name})
        await self.core({'hosts': {DOMAIN: '127.0.0.1'}, 'proxies': proxies, 'listeners': listeners})
        for index, item in enumerate(cases):
            stages = []
            for listener in listeners[index * 2:index * 2 + 2]:
                _, writer = await asyncio.open_connection('127.0.0.1', listener['port'])
                writer.write(b'CONNECT 127.0.0.1:9 HTTP/1.1\r\nHost: 127.0.0.1:9\r\n\r\nhello')
                deadline = time.monotonic() + 10
                # The core asks for some of the others by itself, so only the request with the own mark counts.
                while not (own := [row for row in server.requests if re.match(rf'/c{index}(?!\d)', row['path'])]):
                    if time.monotonic() > deadline:
                        self.fail(self.log.read_text(errors='replace')[-3000:])
                    await asyncio.sleep(0.005)
                writer.transport.abort()
                seen = own[-1]
                stages.append((seen['sni'], seen['host'].removesuffix(f':{server.port}'), seen['path'],
                               seen['alpn'], *shown(seen['headers'])))
                server.requests.clear()
            target = cdn._target(item)
            probe = (target.sni, target.host, target.path, *target.alpn, *shown(dict(target.headers)))
            with self.subTest(item.kind, network=item.transport, options=item.options):
                self.assertEqual(stages, [probe, probe])


if __name__ == '__main__':
    unittest.main()
