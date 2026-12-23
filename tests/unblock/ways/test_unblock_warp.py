import asyncio
import base64
from contextlib import suppress
import hashlib
import hmac
import http.server
import ipaddress
import json
import logging
import os
from pathlib import Path
import random
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from proxy_workbench.unblock.ways import psiphon, warp
from proxy_workbench.unblock.nodes.model import UnblockError


def raw(text):
    return base64.b64decode(text)


def b64(data):
    return base64.b64encode(data).decode()


CLIENT, SERVER = X25519PrivateKey.from_private_bytes(b'\x11' * 32), X25519PrivateKey.from_private_bytes(b'\x22' * 32)
CLIENT_KEY, SERVER_KEY = b64(CLIENT.private_bytes_raw()), b64(SERVER.public_key().public_bytes_raw())
RESERVED = (201, 7, 66)


def account(**changes):
    values = dict(device_id='device-secret', token='token-secret', private_key=CLIENT_KEY, peer_key=SERVER_KEY,
                  ipv4='172.16.0.2', ipv6='2606:4700:110:8a36::2', reserved=RESERVED, license='license-secret',
                  servers=('162.159.192.7', '2606:4700:d0::a29f:c007'), accepted='2026-12-22T00:00:00Z')
    return warp.Account(**{**values, **changes})


class Responder:
    """The server side of WireGuard, written from the protocol paper and not from the module under test.

    `test_the_responder_reads_an_initiation_of_the_real_core` and the live test tie it to Mihomo.
    """

    def __init__(self, private=SERVER):
        self.private, self.public = private, private.public_key().public_bytes_raw()

    @staticmethod
    def h(*parts):
        return hashlib.blake2s(b''.join(parts)).digest()

    @staticmethod
    def kdf(key, value, count):
        prk = hmac.digest(key, value, 'blake2s')
        first = hmac.digest(prk, b'\x01', 'blake2s')
        second = hmac.digest(prk, first + b'\x02', 'blake2s')
        return (first, second, hmac.digest(prk, second + b'\x03', 'blake2s'))[:count]

    def mac(self, public, body):
        return hashlib.blake2s(body, key=self.h(b'mac1----', public), digest_size=16).digest()

    def read(self, packet):
        """Client key and timestamp of a valid initiation. Raises for anything else."""
        body = packet[:1] + bytes(3) + packet[4:]
        if len(body) != 148 or body[0] != 1 or body[116:132] != self.mac(self.public, body[:116]) or any(body[132:]):
            raise ValueError('not an initiation')
        ephemeral, sealed, stamp = body[8:40], body[40:88], body[88:116]
        chain = self.h(b'Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s')
        digest = self.h(self.h(self.h(chain, b'WireGuard v1 zx2c4 Jason@zx2c4.com'), self.public), ephemeral)
        chain, = self.kdf(chain, ephemeral, 1)
        chain, key = self.kdf(chain, self.private.exchange(X25519PublicKey.from_public_bytes(ephemeral)), 2)
        static = ChaCha20Poly1305(key).decrypt(bytes(12), sealed, digest)
        digest = self.h(digest, sealed)
        chain, key = self.kdf(chain, self.private.exchange(X25519PublicKey.from_public_bytes(static)), 2)
        clock = ChaCha20Poly1305(key).decrypt(bytes(12), stamp, digest)
        self.state = chain, self.h(digest, stamp), ephemeral, static, body[4:8]
        return static, clock

    def answer(self, reserved=(0, 0, 0)):
        chain, digest, ephemeral, static, index = self.state
        own = X25519PrivateKey.generate()
        public = own.public_key().public_bytes_raw()
        chain, = self.kdf(chain, public, 1)
        for peer in (ephemeral, static):
            chain, = self.kdf(chain, own.exchange(X25519PublicKey.from_public_bytes(peer)), 1)
        chain, extra, key = self.kdf(chain, bytes(32), 3)
        digest = self.h(self.h(digest, public), extra)
        body = b'\x02\0\0\0' + b'SRVR' + index + public + ChaCha20Poly1305(key).encrypt(bytes(12), b'', digest)
        body += self.mac(static, body) + bytes(16)
        self.receive_key, _ = self.kdf(chain, b'', 2)
        return body[:1] + bytes(reserved) + body[4:]

    def open(self, packet):
        """The IP packet inside the first transport message."""
        if packet[0] != 4 or packet[4:8] != b'SRVR':
            raise ValueError('not a transport message')
        return ChaCha20Poly1305(self.receive_key).decrypt(bytes(4) + packet[8:16], packet[16:], b'')


class Relay(asyncio.DatagramProtocol):
    """A local WARP address. `reply` changes or withholds the answer."""

    def __init__(self, reply=lambda data: data, private=SERVER):
        self.responder, self.reply, self.seen, self.times = Responder(private), reply, [], []

    def connection_made(self, transport):
        self.transport = transport
        self.port = transport.get_extra_info('sockname')[1]

    def datagram_received(self, data, addr):
        self.seen.append(data)
        self.times.append(time.monotonic())
        with suppress(Exception):
            self.responder.read(data)
            answer = self.reply(self.responder.answer(RESERVED))
            if answer:
                self.transport.sendto(answer, addr)


async def relay(case, **options):
    transport, protocol = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: Relay(**options), local_addr=('127.0.0.1', 0))
    case.addCleanup(transport.close)
    return protocol


def closed_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


REPLY = {
    'id': 'aa0b1c2d-0000-4000-8000-000000000001', 'token': 'token-secret', 'key_type': 'curve25519',
    'tunnel_type': 'wireguard', 'account': {'id': 'account-id', 'account_type': 'free', 'license': 'license-secret'},
    'config': {'client_id': b64(bytes(RESERVED)), 'services': {'http_proxy': '172.16.0.1:2480'},
               'interface': {'addresses': {'v4': '172.16.0.2', 'v6': '2606:4700:110:8a36::2'}},
               'peers': [{'public_key': SERVER_KEY, 'endpoint': {
                   'v4': '162.159.192.7:0', 'v6': '[2606:4700:d0::a29f:c007]:0',
                   'host': 'engage.cloudflareclient.com:2408', 'ports': [2408, 500, 1701, 4500]}}]}}


class API:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    async def __call__(self, method, url, headers, content):
        self.calls.append((method, url, headers, content))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        status, body = reply
        return status, body if isinstance(body, bytes) else json.dumps(body).encode()


class Registration(unittest.IsolatedAsyncioTestCase):
    async def test_nothing_is_sent_before_the_terms_are_accepted(self):
        for answer in ({}, {'accept_terms': False}, {'accept_terms': 'yes'}, {'accept_terms': 1}):
            api = API((200, REPLY))
            with self.subTest(answer), self.assertRaises(UnblockError) as caught:
                await warp.register(api, **answer)
            self.assertEqual((caught.exception.code, caught.exception.detail), ('terms_required', warp.TERMS_URL))
            self.assertEqual(api.calls, [])

    async def test_registration_sends_the_public_key_and_keeps_the_private_one(self):
        api = API((200, REPLY))
        result = await warp.register(api, accept_terms=True)
        (method, url, headers, content), = api.calls
        body = json.loads(content)
        self.assertEqual((method, url), ('POST', 'https://api.cloudflareclient.com/v0a5641/reg'))
        self.assertEqual(headers, {'User-Agent': '1.1.1.1/6.38.9-5641 (Android 16.0.0)',
                                   'CF-Client-Version': 'a-6.38.9-5641',
                                   'Content-Type': 'application/json; charset=UTF-8'})
        own = X25519PrivateKey.from_private_bytes(raw(result.private_key)).public_key().public_bytes_raw()
        self.assertEqual(raw(body.pop('key')), own)
        self.assertNotIn(result.private_key.encode(), content)
        self.assertEqual(body.pop('tos'), result.accepted)
        self.assertRegex(result.accepted, r'^20\d\d-\d\d-\d\dT[\d:.]+Z$')
        self.assertEqual(body, {'fcm_token': '', 'install_id': '', 'locale': 'en_US', 'model': 'PC',
                                'serial_number': '', 'os_version': '16.0.0', 'key_type': 'curve25519',
                                'tunnel_type': 'wireguard'})
        self.assertEqual((result.reserved, result.servers, result.ports, str(result.endpoint)),
                         (RESERVED, ('162.159.192.7', '2606:4700:d0::a29f:c007'), (2408, 500, 1701, 4500),
                          '162.159.192.7:2408'))
        for secret in ('token-secret', 'license-secret', result.private_key, REPLY['id']):
            self.assertNotIn(secret, repr(result) + json.dumps(result.public()))

    async def test_an_existing_key_is_reused_and_every_registration_is_new_without_one(self):
        self.assertEqual((await warp.register(API((200, REPLY)), accept_terms=True, private_key=CLIENT_KEY))
                         .private_key, CLIENT_KEY)
        made = {(await warp.register(API((200, REPLY)), accept_terms=True)).private_key for _ in range(3)}
        self.assertEqual(len(made), 3)
        api = API()
        with self.assertRaises(UnblockError) as caught:
            await warp.register(api, accept_terms=True, private_key='short')
        self.assertEqual((caught.exception.code, api.calls), ('invalid_credentials', []))

    async def test_a_wrapped_reply_and_a_reply_without_config_are_read(self):
        wrapped = {'result': REPLY, 'success': True, 'errors': [], 'messages': []}
        self.assertEqual((await warp.register(API((200, wrapped)), accept_terms=True)).reserved, RESERVED)
        short = {name: value for name, value in REPLY.items() if name != 'config'}
        api = API((200, short), (200, {name: value for name, value in REPLY.items() if name != 'token'}))
        result = await warp.register(api, accept_terms=True)
        self.assertEqual(api.calls[1][:2], ('GET', warp.API + '/reg/' + REPLY['id']))
        self.assertEqual(api.calls[1][2]['Authorization'], 'Bearer token-secret')
        self.assertEqual((result.token, result.reserved), ('token-secret', RESERVED))

    async def test_failures_have_closed_codes_without_account_data(self):
        cases = [((429, b''), 'warp_rate_limited'), ((403, b'error code: 1020'), 'warp_rejected'),
                 ((503, b''), 'warp_unavailable'), ((200, b'<html>'), 'warp_invalid_response'),
                 ((200, []), 'warp_invalid_response'), ((200, {}), 'warp_invalid_response'),
                 ((200, dict(REPLY, token='a\r\nX: b')), 'warp_invalid_response'),
                 ((200, dict(REPLY, id='../account')), 'warp_invalid_response'),
                 ((200, dict(REPLY, config={'client_id': 'AAAA'})), 'warp_invalid_response'),
                 (ConnectionResetError('https://host/reg/device-secret'), 'warp_unreachable'),
                 (warp.httpx.ConnectTimeout('device-secret'), 'warp_unreachable')]
        for reply, code in cases:
            with self.subTest(code=code, reply=str(reply)[:40]), self.assertRaises(UnblockError) as caught:
                await warp.register(API(reply, (204, b'')), accept_terms=True)
            self.assertEqual(caught.exception.code, code)
            self.assertIsNone(caught.exception.__cause__)
            self.assertNotIn('secret', repr(caught.exception) + str(caught.exception.detail))

    async def test_a_registration_that_cannot_be_used_is_deleted(self):
        short = {name: value for name, value in REPLY.items() if name != 'config'}
        for replies, code in (((dict(REPLY, config={'client_id': 'AAAA'}),), 'warp_invalid_response'),
                              ((short, ConnectionResetError()), 'warp_unreachable')):
            for answer in ((204, b''), (503, b''), ConnectionResetError()):
                api = API(*(reply if isinstance(reply, Exception) else (200, reply) for reply in replies), answer)
                with self.subTest(code=code, answer=str(answer)), self.assertRaises(UnblockError) as caught:
                    await warp.register(api, accept_terms=True)
                self.assertEqual(caught.exception.code, code)       # not the failure of the clean-up
                method, url, headers, _ = api.calls[-1]
                self.assertEqual((method, url, headers['Authorization']),
                                 ('DELETE', warp.API + '/reg/' + REPLY['id'], 'Bearer token-secret'))
        api = API((200, {}))                                        # nothing was created, nothing to delete
        with self.assertRaises(UnblockError):
            await warp.register(api, accept_terms=True)
        self.assertEqual(len(api.calls), 1)

    async def test_refresh_keeps_the_keys_and_remove_accepts_a_missing_registration(self):
        moved = json.loads(json.dumps(REPLY))
        moved['config']['peers'][0]['endpoint']['v4'] = '162.159.193.9:0'
        old = account()
        new = await warp.refresh(old, API((200, moved)))
        self.assertEqual(new.servers[0], '162.159.193.9')
        self.assertEqual((new.private_key, new.token, new.accepted), (old.private_key, old.token, old.accepted))
        for status in (204, 404):
            api = API((status, b''))
            await warp.remove(old, api)
            self.assertEqual(api.calls[0][:2], ('DELETE', warp.API + '/reg/device-secret'))
        with self.assertRaises(UnblockError):
            await warp.remove(old, API((500, b'')))

    async def test_the_default_client_sends_only_the_given_headers_and_limits_the_reply(self):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                seen.append(({name.lower() for name in self.headers}, self.headers['User-Agent'], body))
                answer = b'x' * (warp._MAX_REPLY + 1) if self.path == '/large' else b'{"ok": 1}'
                self.send_response(201)
                self.send_header('Content-Length', str(len(answer)))
                self.end_headers()
                with suppress(OSError):
                    self.wfile.write(answer)

            def log_message(self, *args):
                pass

        with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'
            with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:1', 'ALL_PROXY': 'http://127.0.0.1:1'}):
                reply = await warp.http_fetch('POST', base + '/reg', {'User-Agent': 'app'}, b'{}')
            self.assertEqual(reply, (201, b'{"ok": 1}'))
            self.assertEqual(seen[0], ({'host', 'user-agent', 'content-length'}, 'app', b'{}'))
            with self.assertRaises(UnblockError) as caught:
                await warp.http_fetch('POST', base + '/large', {}, b'')
            self.assertEqual(caught.exception.code, 'warp_invalid_response')
            records = []
            sink = logging.Handler(logging.DEBUG)
            sink.emit = lambda record: records.append(record.getMessage())
            names = ['httpx', *(f'httpcore.{part}' for part in ('connection', 'http11', 'proxy', 'socks'))]
            for logger in map(logging.getLogger, names):
                self.addCleanup(logger.setLevel, logger.level)
                self.addCleanup(logger.removeHandler, sink)
                logger.setLevel(logging.DEBUG)
                logger.addHandler(sink)
            await warp.http_fetch('POST', base + '/reg/device-secret', {'Authorization': 'Bearer token-secret'}, b'')
            self.assertEqual(records, [])
            async with warp.httpx.AsyncClient(trust_env=False) as other:    # other requests stay in the log
                await other.post(base + '/visible')
            self.assertIn('/visible', ' '.join(records))
            server.shutdown()
        with self.assertRaises(UnblockError) as caught:
            await warp.http_fetch('GET', warp.API, {}, proxy='ftp://user:secret@host')
        self.assertEqual(caught.exception.code, 'invalid_proxy')

    async def test_the_default_client_verifies_the_server_with_the_bundled_certificates(self):
        seen = []

        def client(**options):
            seen.append(options['verify'])
            raise ValueError

        # A frozen build looks for certificates at a path of the machine that built it.
        nowhere = {'SSL_CERT_FILE': '/nonexistent', 'SSL_CERT_DIR': '/nonexistent'}
        with mock.patch.dict(os.environ, nowhere), mock.patch.object(warp.httpx, 'AsyncClient', client):
            with self.assertRaises(UnblockError):
                await warp.http_fetch('GET', warp.API, {})
        context, = seen
        self.assertGreater(context.cert_store_stats()['x509_ca'], 50)
        self.assertEqual((context.verify_mode, context.check_hostname, context.maximum_version),
                         (ssl.CERT_REQUIRED, True, ssl.TLSVersion.TLSv1_2))


class Storage(unittest.TestCase):
    def test_the_file_is_private_and_returns_the_same_account(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'nested' / 'warp.json'
            self.assertIsNone(warp.load(path))
            warp.save(account(), path)
            warp.save(account(kind='limited'), path)
            self.assertEqual(warp.load(path), account(kind='limited'))
            self.assertEqual([item.name for item in path.parent.iterdir()], ['warp.json'])
            if os.name != 'nt':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                path.chmod(0o644)
                with self.assertRaises(UnblockError):
                    warp.load(path)

    def test_a_damaged_file_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'warp.json'
            warp.save(account(), path)
            good = json.loads(path.read_text())
            for change in ({'version': 2}, {'private_key': 'AA=='}, {'ipv4': 'x'}, {'reserved': [1, 2]},
                           {'reserved': [1, 2, 300]}, {'servers': ['a b']}, {'token': 'a\nb'}, {'extra': 1},
                           {'ports': []}, {'device_id': 5}):
                path.write_text(json.dumps({**good, **change}))
                with self.subTest(change), self.assertRaises(UnblockError) as caught:
                    warp.load(path)
                self.assertEqual(caught.exception.code, 'warp_invalid_account')

    def test_two_account_slots_pick_load_and_delete(self):
        other_key = b64(X25519PrivateKey.from_private_bytes(b'\x33' * 32).private_bytes_raw())
        first = account(device_id='dev-one', private_key=CLIENT_KEY)
        second = account(device_id='dev-two', private_key=other_key)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            p1, p2 = warp.account_paths(base)
            self.assertEqual((p1.name, p2.name), ('warp.json', 'warp2.json'))
            self.assertEqual(warp.load_accounts(base), [])
            self.assertEqual(warp.pick_account(base), (None, p1))
            self.assertEqual(warp.pick_account(base, exclude_key=CLIENT_KEY), (None, p1))

            warp.save(first, p1)
            self.assertEqual(warp.pick_account(base), (first, p1))
            self.assertEqual(warp.pick_account(base, exclude_key=CLIENT_KEY), (None, p2))
            self.assertEqual(warp.pick_account(base, exclude_key=other_key), (first, p1))

            warp.save(second, p2)
            self.assertEqual(warp.load_accounts(base), [(p1, first), (p2, second)])
            self.assertEqual(warp.pick_account(base), (first, p1))
            self.assertEqual(warp.pick_account(base, exclude_key=CLIENT_KEY), (second, p2))
            self.assertEqual(warp.pick_account(base, exclude_key=other_key), (first, p1))

            # Corrupt slot is skipped rather than crashing selection.
            p2.write_text('{bad json', encoding='utf-8')
            p2.chmod(0o600)
            self.assertEqual(warp.load_accounts(base), [(p1, first)])
            self.assertEqual(warp.pick_account(base, exclude_key=CLIENT_KEY), (None, p2))

            # Old file without via_server loads cleanly alongside second slot.
            old_data = json.loads(p1.read_text(encoding='utf-8'))
            old_data.pop('via_server', None)
            p1.write_text(json.dumps(old_data), encoding='utf-8')
            p1.chmod(0o600)
            warp.save(second, p2)
            loaded = warp.load_accounts(base)
            self.assertEqual([a.device_id for _, a in loaded], ['dev-one', 'dev-two'])
            self.assertFalse(loaded[0][1].via_server)

            # Both slots holding exclude_key falls back to slot 2.
            warp.save(first, p2)
            self.assertEqual(warp.pick_account(base, exclude_key=CLIENT_KEY), (None, p2))

            self.assertEqual(warp.delete_accounts(base), 2)
            self.assertEqual(warp.delete_accounts(base), 0)
            self.assertFalse(p1.exists() or p2.exists())


class Nodes(unittest.TestCase):
    def test_a_plain_node_carries_the_reserved_bytes(self):
        node = warp.node(account())
        self.assertEqual(node.options, {
            'type': 'wireguard', 'server': '162.159.192.7', 'port': 2408, 'udp': True, 'ip': '172.16.0.2',
            'ipv6': '2606:4700:110:8a36::2', 'private-key': CLIENT_KEY, 'public-key': SERVER_KEY, 'mtu': 1280,
            'reserved': list(RESERVED), 'remote-dns-resolve': True, 'dns': ['1.1.1.1', '1.0.0.1']})
        self.assertNotIn(CLIENT_KEY, repr(node) + json.dumps(node.public()))
        self.assertNotIn('reserved', warp.node(account(reserved=(0, 0, 0))).options)
        self.assertNotIn('ipv6', warp.node(account(ipv6=''), dns=()).options)
        self.assertNotIn('dns', warp.node(account(), dns=()).options)

    def test_every_endpoint_spelling(self):
        for value, server, port in (('162.159.193.5', '162.159.193.5', 2408),
                                    ('162.159.193.5:500', '162.159.193.5', 500),
                                    ('[2606:4700:d0::1]:1701', '2606:4700:d0::1', 1701),
                                    ('[2606:4700:d0::1]', '2606:4700:d0::1', 2408),
                                    ('2606:4700:d0::1', '2606:4700:d0::1', 2408),
                                    ('engage.cloudflareclient.com:4500', 'engage.cloudflareclient.com', 4500),
                                    (('162.159.193.5', 854), '162.159.193.5', 854),
                                    (warp.Endpoint('162.159.193.5', 500, 0.1), '162.159.193.5', 500)):
            with self.subTest(value):
                node = warp.node(account(), value)
                self.assertEqual((node.server, node.port), (server, port))
        self.assertEqual(str(warp.Endpoint.parse('2606:4700:d0::1')), '[2606:4700:d0::1]:2408')
        for value in ('162.159.193.5:', '[::1', '[::1]x', '1.2.3.4:0', '1.2.3.4:99999', '', 7, ('a',)):
            with self.subTest(value), self.assertRaises(UnblockError):
                warp.Endpoint.parse(value)

    def test_amnezia_options_stay_compatible_with_an_ordinary_server(self):
        node = warp.node(account(), amnezia=True)
        self.assertEqual(node.options['amnezia-wg-option'], {
            'jc': 4, 'jmin': 40, 'jmax': 70, 's1': 0, 's2': 0, 'h1': 1, 'h2': 2, 'h3': 3, 'h4': 4})
        # The core skips `reserved` in this mode, so the node must not claim it.
        self.assertNotIn('reserved', node.options)
        custom = warp.amnezia_options(jc=8, jmin=10, jmax=50, s1=0, h1='1', i1='<b 0xc3> <r 20>')
        self.assertEqual((custom['jc'], custom['i1'], custom['h1']), (8, '<b 0xc3> <r 20>', 1))
        for change, code in (({'s1': 15}, 'warp_amnezia_incompatible'), ({'h2': 77}, 'warp_amnezia_incompatible'),
                             ({'s4': 1}, 'warp_amnezia_incompatible'), ({'jc': 129}, 'invalid_field'),
                             ({'jc': True}, 'invalid_field'), ({'jmin': 70}, 'invalid_field'),
                             ({'jmax': 1281}, 'invalid_field'), ({'jc': 0}, 'invalid_field'),
                             ({'itime': 5}, 'unsupported_field'), ({'i2': '<r 5>'}, 'invalid_field'),
                             ({'i1': '<r 1001>'}, 'invalid_field'), ({'i1': '<b 0xabc>'}, 'invalid_field'),
                             ({'i1': '<wt 5000>'}, 'invalid_field'), ({'i1': 'text'}, 'invalid_field'),
                             ({'i1': '<t><t>'}, 'invalid_field'), ({'i1': '<r 900><r 900>'}, 'invalid_field')):
            with self.subTest(change), self.assertRaises(UnblockError) as caught:
                warp.node(account(), amnezia=change)
            self.assertEqual(caught.exception.code, code)

    def test_junk_goes_in_the_order_and_sizes_of_the_core(self):
        options = warp.amnezia_options(jc=50, jmin=10, jmax=13, i1='<b 0xC300><rd 4><rc 3><t><c><r 2>', i2='<b 0x01>')
        first, second, *rest = warp._junk(options)
        self.assertEqual((first[:2], len(first), second), (b'\xc3\0', 2 + 4 + 3 + 8 + 8 + 2, b'\x01'))
        self.assertTrue(first[2:6].isdigit() and first[6:9].isalnum())
        self.assertAlmostEqual(int.from_bytes(first[9:17]), time.time(), delta=5)
        self.assertEqual({len(packet) for packet in rest}, {10, 11, 12})
        self.assertEqual(len(rest), 50)


#: Sent by Mihomo v1.19.35 for `warp.node(account(), ...)` with the test keys above.
CORE_INITIATION = bytes.fromhex(
    '01c9074259da8b019683e79494f0712845785503853ac307721625307427783bdaf5d470d133861bf90e1c3bd94deedcafab0268'
    '2037e5b13c0180fdbae50ebe8f3456bea1cc677b804081482b451415650b355b36b6ee210e563cf34d8461d13c0a132ad949ff31'
    '1118f81fbebdd2204672ec67d9cbf0e7d2951ba96969f654b5de2b0800000000000000000000000000000000')


class Handshakes(unittest.TestCase):
    def test_the_responder_reads_an_initiation_of_the_real_core(self):
        static, clock = Responder().read(CORE_INITIATION)
        self.assertEqual((static, clock.hex()), (CLIENT.public_key().public_bytes_raw(), '400000006b2a5a8327000000'))
        self.assertEqual(tuple(CORE_INITIATION[1:4]), RESERVED)

    def test_the_initiation_is_valid_fresh_and_carries_a_tai64n_time(self):
        one, two = (warp.Handshake(CLIENT_KEY, SERVER_KEY, RESERVED) for _ in range(2))
        server = Responder()
        static, clock = server.read(one.packet)
        self.assertEqual(static, CLIENT.public_key().public_bytes_raw())
        seconds, nanos = struct.unpack('>QI', clock)
        self.assertAlmostEqual(seconds - 0x400000000000000a, time.time(), delta=5)
        self.assertTrue(nanos < 10 ** 9 and nanos & 0xffffff == 0)
        self.assertEqual((len(one.packet), tuple(one.packet[1:4])), (148, RESERVED))
        self.assertNotEqual(one.packet[4:40], two.packet[4:40])
        for position in (4, 20, 50, 100, 120, 140):
            broken = bytearray(one.packet)
            broken[position] ^= 1
            with self.subTest(position), self.assertRaises(Exception):
                Responder().read(bytes(broken))

    def test_only_the_answer_of_the_right_server_to_this_initiation_counts(self):
        server, handshake = Responder(), warp.Handshake(CLIENT_KEY, SERVER_KEY)
        server.read(handshake.packet)
        answer = server.answer(RESERVED)
        self.assertTrue(handshake.accepts(answer))
        self.assertTrue(handshake.accepts(server.answer()))
        self.assertFalse(warp.Handshake(CLIENT_KEY, SERVER_KEY).accepts(answer))
        for position in (0, 5, 9, 20, 50, 65):
            broken = bytearray(answer)
            broken[position] ^= 1
            with self.subTest(position):
                self.assertFalse(handshake.accepts(bytes(broken)))
        # A valid MAC is easy to forge: it needs public keys only. The sealed field is not.
        forged = bytearray(answer[:60])
        forged[1:4], forged[50] = bytes(3), forged[50] ^ 1
        forged += server.mac(CLIENT.public_key().public_bytes_raw(), bytes(forged)) + bytes(16)
        self.assertFalse(handshake.accepts(bytes(forged)))
        for junk in (b'', answer[:91], answer + b'\0', bytes(92), b'\x03' + answer[1:64]):
            self.assertFalse(handshake.accepts(junk))

    def test_bad_keys_are_a_closed_error(self):
        for private, public in (('', SERVER_KEY), (None, SERVER_KEY), (CLIENT_KEY, 'AAAA'),
                                (CLIENT_KEY, b64(bytes(32)))):
            with self.subTest(public), self.assertRaises(UnblockError) as caught:
                warp.Handshake(private, public)
            self.assertEqual(caught.exception.code, 'invalid_credentials')


class Search(unittest.IsolatedAsyncioTestCase):
    async def test_a_probe_measures_a_real_answer_only(self):
        good = await relay(self)
        latency = await warp.probe(account(), ('127.0.0.1', good.port), timeout=3)
        self.assertTrue(latency is not None and 0 <= latency < 3)
        self.assertEqual(tuple(good.seen[0][1:4]), RESERVED)
        self.assertEqual(len(good.seen), 1)
        for options in (dict(reply=lambda data: None), dict(reply=lambda data: data[:-40] + bytes(40)),
                        dict(reply=lambda data: b'\x03' + data[1:64]),
                        dict(private=X25519PrivateKey.from_private_bytes(b'\x33' * 32))):
            silent = await relay(self, **options)
            with self.subTest(list(options)):
                self.assertIsNone(await warp.probe(account(), ('127.0.0.1', silent.port), timeout=0.15))
                self.assertEqual(len(silent.seen), 1)

    async def test_a_forged_packet_before_the_answer_does_not_end_the_probe(self):
        server = await relay(self)
        server.reply = lambda data: server.transport.sendto(b'forged' * 9, server.client) or data
        original = server.datagram_received

        def receive(data, addr):
            server.client = addr
            original(data, addr)

        server.datagram_received = receive
        self.assertIsNotNone(await warp.probe(account(), ('127.0.0.1', server.port), timeout=3))

    async def test_an_amnezia_probe_refuses_what_the_core_would_drop(self):
        # In this mode the core reads the reserved bytes as a part of the message type.
        server = await relay(self)
        address = ('127.0.0.1', server.port)
        self.assertIsNone(await warp.probe(account(), address, amnezia=True, timeout=0.2))
        self.assertIsNotNone(await warp.probe(account(), address, timeout=3))

    async def test_an_amnezia_probe_sends_what_the_tunnel_would_send(self):
        server = await relay(self, reply=lambda data: data[:1] + bytes(3) + data[4:])
        shape = dict(jc=3, jmin=20, jmax=30, i1='<b 0xc3ff>')
        self.assertIsNotNone(await warp.probe(account(), ('127.0.0.1', server.port), amnezia=shape, timeout=3))
        first, *junk, initiation = server.seen
        self.assertEqual((first, len(junk)), (b'\xc3\xff', 3))
        self.assertTrue(all(20 <= len(packet) < 30 for packet in junk))
        self.assertEqual((len(initiation), initiation[:4]), (148, b'\x01\0\0\0'))

    async def test_the_search_skips_silent_addresses_keeps_the_pace_and_stops_early(self):
        silent = [await relay(self, reply=lambda data: None) for _ in range(3)]
        good, unused = await relay(self), await relay(self)
        ports = [server.port for server in (*silent, good, unused)] + [closed_port()]
        progress = []
        started = time.monotonic()
        found = await warp.find_endpoint(account(), endpoints=[('127.0.0.1', port) for port in ports], rate=5,
                                         timeout=5, progress=lambda *values: progress.append(values))
        self.assertLess(time.monotonic() - started, 4)          # silent probes are cancelled, not awaited
        self.assertEqual((found.host, found.port), ('127.0.0.1', good.port))
        self.assertIsNotNone(found.latency)
        self.assertEqual((unused.seen, progress[-1]), ([], (1, 1)))
        times = [server.times[0] for server in (*silent, good)]
        self.assertGreaterEqual(times[-1] - times[0], 0.55)     # four probes at five per second
        self.assertEqual([len(server.seen) for server in silent], [1, 1, 1])

    async def test_several_results_are_sorted_and_no_result_is_an_error(self):
        servers = [await relay(self) for _ in range(3)]
        found = await warp.find_endpoints(account(), wanted=2, rate=20, timeout=3,
                                          endpoints=[f'127.0.0.1:{server.port}' for server in servers])
        self.assertEqual(len(found), 2)
        self.assertEqual(found, sorted(found, key=lambda item: item.latency))
        started = time.monotonic()
        with self.assertRaises(UnblockError) as caught:
            await warp.find_endpoints(account(), endpoints=[f'127.0.0.1:{closed_port()}'] * 2, timeout=0.2)
        self.assertEqual(caught.exception.code, 'warp_no_endpoint')
        self.assertLess(time.monotonic() - started, 3)

    async def test_cancellation_ends_every_probe(self):
        silent = [await relay(self, reply=lambda data: None) for _ in range(3)]
        before = asyncio.all_tasks()
        search = asyncio.create_task(warp.find_endpoints(
            account(), endpoints=[('127.0.0.1', server.port) for server in silent], rate=20, timeout=10))
        while not silent[1].seen:
            await asyncio.sleep(0.01)
        search.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await search
        self.assertEqual(asyncio.all_tasks() - before, set())

    async def test_unsafe_limits_are_refused(self):
        for options in (dict(rate=21), dict(rate=0), dict(wanted=0), dict(timeout=11), dict(limit=257), dict(limit=0),
                        dict(endpoints=[]), dict(endpoints=[f'127.0.0.1:{p}' for p in range(1, 300)])):
            with self.subTest(list(options)), self.assertRaises(UnblockError) as caught:
                await warp.find_endpoints(account(), **options)
            self.assertEqual(caught.exception.code, 'invalid_field')

    def test_candidates_stay_inside_the_warp_ranges(self):
        v4 = [ipaddress.ip_network(name) for name in ('162.159.192.0/24', '162.159.193.0/24')]
        v6 = [ipaddress.ip_network(name) for name in ('2606:4700:d0::/48', '2606:4700:100::/48')]
        plain = warp.candidates(account(), limit=200, rng=random.Random(1))
        self.assertEqual([str(item) for item in plain[:4]],
                         [f'162.159.192.7:{port}' for port in (2408, 500, 1701, 4500)])
        self.assertEqual(len(set(plain)), 200)
        self.assertEqual({item.port for item in plain}, set(warp.PORTS))
        for network in v4:
            self.assertTrue(any(ipaddress.ip_address(item.host) in network for item in plain[4:]))
        self.assertTrue(all(any(ipaddress.ip_address(item.host) in network for network in v4) for item in plain))
        mixed = warp.candidates(account(), limit=200, ipv6=True, extended=True, rng=random.Random(1))
        self.assertTrue(all(any(ipaddress.ip_address(item.host) in network for network in v4 + v6) for item in mixed))
        self.assertTrue(any(':' in item.host for item in mixed[8:]))
        self.assertTrue({item.port for item in mixed} & set(warp.EXTRA_PORTS))
        self.assertEqual(warp.candidates(account(), limit=2)[1].port, 500)
        self.assertEqual({item.port for item in warp.candidates(account(), ports=[443])}, {443})


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA'), 'needs an installed core')
class LiveCore(unittest.TestCase):
    """The pinned Mihomo opens a tunnel to the responder with the node built here."""

    def tunnel(self, amnezia):
        from proxy_workbench.vpn.distribution import resolve_pinned
        core = resolve_pinned(Path(os.environ['PROXY_WORKBENCH_TEST_CORE_DATA']))[0]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, tempfile.TemporaryDirectory() as folder:
            server.bind(('127.0.0.1', 0))
            server.settimeout(0.3)
            with socket.socket() as free:
                free.bind(('127.0.0.1', 0))
                port = free.getsockname()[1]
            node = warp.node(account(), server.getsockname(), amnezia=amnezia)
            config = Path(folder) / 'config.json'
            config.write_text(json.dumps({'mixed-port': port, 'bind-address': '127.0.0.1', 'mode': 'rule', 'ipv6': True,
                                          'proxies': [node.outbound('WARP')], 'rules': ['MATCH,WARP']}))
            process = subprocess.Popen([str(core), '-d', folder, '-f', str(config)], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            responder, before, initiation, clients = Responder(), [], None, []
            try:
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    if initiation is None:                  # the core drops requests until it has fully started
                        with suppress(OSError):
                            clients.append(socket.create_connection(('127.0.0.1', port), 0.3))
                            clients[-1].sendall(b'CONNECT 192.0.2.10:80 HTTP/1.1\r\nHost: 192.0.2.10:80\r\n\r\n')
                    try:
                        data, address = server.recvfrom(2048)
                    except TimeoutError:
                        continue
                    if initiation is not None and data[0] == 4:
                        inner = responder.open(data)
                        if inner:
                            return before, initiation, inner
                        continue
                    try:
                        responder.read(data)
                    except ValueError:
                        before.append(data)
                    else:
                        initiation = data
                        server.sendto(responder.answer(RESERVED if not amnezia else (0, 0, 0)), address)
                self.fail('no traffic through the tunnel')
            finally:
                for client in clients:
                    client.close()
                process.terminate()
                process.wait(10)

    def test_plain_and_amnezia_nodes_carry_traffic(self):
        for amnezia, junk, reserved in ((None, 0, RESERVED), (dict(jc=3, i1='<b 0xc3><r 9>'), 4, (0, 0, 0)),
                                        (dict(jc=0, i1='<b 0xc3> <r 9>'), 1, (0, 0, 0))):
            with self.subTest(amnezia=amnezia):
                before, initiation, inner = self.tunnel(amnezia)
                self.assertEqual((len(before), tuple(initiation[1:4])), (junk, reserved))
                if junk:
                    self.assertEqual((len(before[0]), before[0][:1]), (10, b'\xc3'))
                    self.assertTrue(all(40 <= len(packet) < 70 for packet in before[1:]))
                self.assertEqual((inner[0] >> 4, inner[12:16], inner[16:20]),
                                 (4, bytes([172, 16, 0, 2]), bytes([192, 0, 2, 10])))


FAKE_CLIENT = '''
import json, os, signal, socket, sys, time
from pathlib import Path

path = Path(sys.argv[sys.argv.index('-config') + 1])
config = json.loads(path.read_text())
state = Path(config['DataRootDirectory'])
(state / 'seen.json').write_text(json.dumps(dict(config=config, mode=path.stat().st_mode & 0o777, argv=sys.argv[1:],
                                                 pid=os.getpid(), env=dict(os.environ))))
scenario = config.get('Scenario', 'normal')

def say(kind, end='\\n', **data):
    sys.stderr.write(json.dumps({'data': data, 'noticeType': kind, 'timestamp': '2026-01-01T00:00:00.000Z'}) + end)
    sys.stderr.flush()

if scenario == 'stubborn' and os.name != 'nt':
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
if scenario == 'exit':
    say('Error', message='server 203.0.113.9 refused')
    sys.exit(1)
if scenario == 'taken':
    say('SocksProxyPortInUse', port=config['LocalSocksProxyPort'])
    time.sleep(20)
listener = socket.create_server(('127.0.0.1', config['LocalSocksProxyPort']))
sys.stderr.write('not a notice\\n[1, 2]\\n{"noticeType": 5}\\n')
say('Info', message='x' * 70000)
say('ListeningSocksProxyPort', port=listener.getsockname()[1])
say('ListeningHttpProxyPort', port=8118)
say('Tunnels', count=0)
if scenario == 'silent':
    time.sleep(20)
time.sleep(0.05)
sys.stderr.write('{"data": {"serverRegion": "DE"}, "noticeType": ')
sys.stderr.flush()
time.sleep(0.05)
sys.stderr.write('"ConnectedServerRegion"}\\n')
say('Tunnels', count=1)
if scenario == 'brief':
    sys.exit(0)
if scenario == 'drops':
    time.sleep(0.1)
    say('Tunnels', count=0)
    (state / 'dropped').write_text('')
if scenario == 'dies':
    time.sleep(0.1)
    sys.exit(3)
if scenario == 'helper':
    import subprocess
    helper = subprocess.Popen([sys.executable, '-c', 'import signal, time; '
                               'signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(20)'])
    time.sleep(0.2)
    (state / 'helped.new').write_text(str(helper.pid))
    (state / 'helped.new').rename(state / 'helped')
time.sleep(20)
'''

PSIPHON = {'PropagationChannelId': 'channel-secret', 'SponsorId': 'sponsor-secret'}


class PsiphonConfig(unittest.TestCase):
    def test_the_identifiers_must_come_from_the_person(self):
        for name in PSIPHON:
            for value in (None, '', '  ', 5):
                config = {**PSIPHON, name: value}
                with self.subTest(name=name, value=value), self.assertRaises(UnblockError) as caught:
                    psiphon.prepare(config)
                self.assertEqual((caught.exception.code, caught.exception.detail), ('psiphon_config_incomplete', name))

    def test_a_file_bytes_and_a_dictionary_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'client.config'
            path.write_bytes(b'\xef\xbb\xbf' + json.dumps(PSIPHON).encode())
            for source in (path, str(path), path.read_bytes(), PSIPHON):
                self.assertEqual(psiphon.read_config(source), PSIPHON)
            for source in (Path(folder) / 'missing', b'[]', b'{', b'\xff', None, 5, dict(PSIPHON, Custom=path),
                           dict(PSIPHON, Custom=float('nan'))):
                with self.subTest(source), self.assertRaises(UnblockError) as caught:
                    psiphon.read_config(source)
                self.assertEqual(caught.exception.code, 'psiphon_config_invalid')

    def test_the_run_stays_local_and_inside_its_directory(self):
        original = dict(PSIPHON, ListenInterface='any', UseUnixDomainSockets=True, DisableLocalSocksProxy=True,
                        MigrateDataStoreDirectory='/home/person', UseNoticeFiles={'RotatingFileSize': 1},
                        PacketTunnelTunFileDescriptor=3, EmitDiagnosticNotices=True, EnableUpgradeDownload=True,
                        EnableFeedbackUpload=True, LocalSocksProxyPort=1080, EgressRegion='US', Custom=[1])
        before = json.dumps(original)
        self.assertEqual(psiphon.prepare(original), dict(
            PSIPHON, LocalSocksProxyPort=0, LocalHttpProxyPort=0, DisableLocalHTTPProxy=False,
            EmitDiagnosticNotices=False, EnableUpgradeDownload=False, EnableFeedbackUpload=False,
            EmitBytesTransferred=False, EgressRegion='US', Custom=[1]))
        self.assertEqual(json.dumps(original), before)
        chosen = psiphon.prepare(original, socks_port=1081, http_port=None, region='de', allow_lan=True,
                                 upstream='socks5://user:pass@127.0.0.1:9050')
        self.assertEqual({name: chosen[name] for name in (
            'LocalSocksProxyPort', 'DisableLocalHTTPProxy', 'EgressRegion', 'ListenInterface', 'UpstreamProxyURL')},
            {'LocalSocksProxyPort': 1081, 'DisableLocalHTTPProxy': True, 'EgressRegion': 'DE',
             'ListenInterface': 'any', 'UpstreamProxyURL': 'socks5://user:pass@127.0.0.1:9050'})
        for options, code in (({'region': 'DEU'}, 'invalid_region'), ({'socks_port': 70000}, 'invalid_port'),
                              ({'upstream': 'ftp://127.0.0.1:1'}, 'invalid_proxy'),
                              ({'upstream': 'socks5://127.0.0.1'}, 'invalid_proxy'),
                              ({'upstream': 'socks5://127.0.0.1:x'}, 'invalid_proxy')):
            with self.subTest(options), self.assertRaises(UnblockError) as caught:
                psiphon.prepare(original, **options)
            self.assertEqual(caught.exception.code, code)

    def test_no_other_spelling_or_field_reaches_a_controlled_option(self):
        # Go matches the names without regard to case, and folds two letters outside ASCII as well.
        hostile = {'listeninterface': 'any', 'LISTENINTERFACE': 'any', 'Li\u017ftenInterface': 'any',
                   'localsocksproxyport': 1, 'enableupgradedownload': True, 'emitDiagnosticNotices': True,
                   'datarootdirectory': '/home/person', 'DataRootDirectory': '/home/person',
                   'migrateDataStoreDirectory': '/home/person', 'usenoticefiles': {},
                   'DataStoreDirectory': '/home/person', 'RemoteServerListDownloadFilename': '/home/person/a',
                   'ObfuscatedServerListDownloadDirectory': '/home/person/b', 'UpgradeDownloadFilename': '/home/c',
                   'AdditionalParameters': 'c2VhbGVk', 'InproxyEnableProxy': True, 'DisableTunnels': True}
        self.assertEqual(psiphon.prepare({**PSIPHON, **hostile}), psiphon.prepare(PSIPHON))
        chosen = psiphon.prepare({**PSIPHON, 'egressregion': 'US', 'upstreamproxyurl': 'http://10.0.0.1:1'},
                                 region='de', upstream='socks5://127.0.0.1:9050', allow_lan=True)
        self.assertEqual({name for name in chosen if name.casefold() in ('egressregion', 'upstreamproxyurl')},
                         {'EgressRegion', 'UpstreamProxyURL'})
        self.assertEqual((chosen['EgressRegion'], chosen['ListenInterface']), ('DE', 'any'))

    def test_notices_survive_any_split_and_an_endless_line(self):
        lines = (b'{"noticeType":"Tunnels","data":{"count":1}}\nnoise\n{"noticeType":"Exiting","data":null}\n')
        for size in (1, 7, len(lines)):
            reader, result = psiphon.Notices(), []
            for start in range(0, len(lines), size):
                result += reader.feed(lines[start:start + size])
            self.assertEqual(result, [('Tunnels', {'count': 1}), ('Exiting', {})])
        reader = psiphon.Notices()
        self.assertEqual(reader.feed(b'x' * (psiphon.MAX_NOTICE + 1)), [])
        self.assertEqual(reader._tail, b'')
        self.assertEqual(reader.feed(b'{"noticeType":"A"}\n{"noticeType":"B"}\n'), [('B', {})])


class PsiphonClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.program = self.folder / 'client.py'
        self.program.write_text(FAKE_CLIENT)
        start, self.launched, program = asyncio.create_subprocess_exec, [], str(self.program.resolve())
        self.slow = False                   # the second process appears only after the client has exited

        async def launch(*args, **options):
            if self.slow and self.launched:
                await self.launched[0].wait()
                await asyncio.sleep(0.05)
            process = await start(*([sys.executable] if args[0] == program else []), *args, **options)
            self.launched.append(process)
            return process

        patch = mock.patch.object(psiphon.asyncio, 'create_subprocess_exec', launch)
        patch.start()
        self.addCleanup(patch.stop)

    def client(self, scenario='normal', **options):
        client = psiphon.Client(self.program, psiphon.fingerprint(self.program), dict(PSIPHON, Scenario=scenario),
                                self.folder / 'run', **options)
        self.addAsyncCleanup(client.stop)
        return client

    def seen(self):
        return json.loads((self.folder / 'run' / 'state' / 'seen.json').read_text())

    async def test_a_started_client_becomes_a_node_and_stops(self):
        client = self.client()
        with self.assertRaises(UnblockError):
            client.to_node()
        with mock.patch.dict(os.environ, PROXY_WORKBENCH_SECRET='value'):
            await client.start(20)
        status = client.status()
        self.assertEqual({**status, 'socks_port': None}, dict(
            running=True, connected=True, tunnels=1, socks_port=None, http_port=8118, region='DE', code=None))
        node = client.to_node()
        self.assertEqual(node.options, {'type': 'socks5', 'server': '127.0.0.1', 'port': status['socks_port'],
                                        'udp': False})
        socket.create_connection(('127.0.0.1', node.port), 2).close()
        seen = self.seen()
        self.assertEqual(seen['config']['DataRootDirectory'], str((self.folder / 'run' / 'state').resolve()))
        self.assertEqual(seen['argv'][0], '-config')
        self.assertNotIn('secret', ' '.join(seen['argv']) + json.dumps(status) + repr(node))
        if os.name != 'nt':
            self.assertEqual(seen['mode'], 0o600)
        self.assertEqual([item.name for item in (self.folder / 'run').iterdir()], ['state'])
        self.assertNotIn('PROXY_WORKBENCH_SECRET', seen['env'])
        self.assertEqual(seen['env']['HOME'], str((self.folder / 'run').resolve()))
        with self.assertRaises(UnblockError) as caught:
            await client.start()
        self.assertEqual(caught.exception.code, 'already_running')
        waiting = asyncio.create_task(client.wait())
        await asyncio.sleep(0)
        await client.stop()
        await client.stop()
        self.assertIsNone(await waiting)
        self.assertEqual((client.running, client.status()['socks_port'], client.code), (False, None, None))
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', node.port), 1).close()
        await client.start(20)
        self.assertTrue(client.connected)

    async def test_a_changed_program_is_not_started(self):
        client = self.client()
        self.program.write_text(FAKE_CLIENT + '\n')
        with self.assertRaises(UnblockError) as caught:
            await client.start(20)
        self.assertEqual((caught.exception.code, client.code), ('psiphon_program_changed', 'psiphon_program_changed'))
        self.assertFalse((self.folder / 'run').exists())
        self.program.unlink()
        with self.assertRaises(UnblockError) as caught:
            await client.start(20)
        self.assertEqual(caught.exception.code, 'psiphon_program_missing')

    async def test_a_failed_start_has_a_reason_and_leaves_nothing(self):
        for scenario, timeout, code in (('exit', 20, 'psiphon_exited'), ('taken', 20, 'port_in_use'),
                                        ('silent', 1.5, 'psiphon_timeout')):
            client = self.client(scenario)
            with self.subTest(scenario), self.assertRaises(UnblockError) as caught:
                await client.start(timeout)
            self.assertEqual((caught.exception.code, client.code, client.running), (code, code, False))
            self.assertTrue(self.launched and all(process.returncode is not None for process in self.launched))
            self.assertEqual([item.name for item in (self.folder / 'run').iterdir()], ['state'])

    async def test_cancelling_the_start_ends_the_process(self):
        client = self.client('silent')
        start = asyncio.create_task(client.start(20))
        while client.socks_port is None and not start.done():
            await asyncio.sleep(0.01)
        start.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await start
        self.assertTrue(all(process.returncode is not None for process in self.launched))
        self.assertFalse((self.folder / 'run' / 'run.json').exists())

    async def test_a_stop_during_the_start_is_not_lost(self):
        hashing, real = threading.Event(), psiphon.fingerprint

        def fingerprint(program):
            hashing.wait(10)
            return real(program)

        async def checking(client, start):                      # the file is still being hashed
            hashing.clear()
            await asyncio.sleep(0)

        async def launching(client, start):                     # the process is being created
            while not (self.folder / 'run' / 'run.json').exists() and not start.done():
                await asyncio.sleep(0)

        async def waiting(client, start):                       # there is no tunnel yet
            while client.socks_port is None and not start.done():
                await asyncio.sleep(0.01)

        patch = mock.patch.object(psiphon, 'fingerprint', fingerprint)
        patch.start()
        self.addCleanup(patch.stop)
        for moment in (checking, launching, waiting):
            hashing.set()
            self.launched.clear()
            client = self.client('silent')
            start = asyncio.create_task(client.start(20))
            await moment(client, start)
            with self.subTest(moment.__name__):
                self.assertFalse(start.done())
                stops = asyncio.gather(client.stop(), client.stop())
                await asyncio.sleep(0)
                hashing.set()
                await stops
                ended = list(self.launched)
                self.assertEqual(bool(ended), moment is not checking)
                self.assertTrue(all(process.returncode is not None for process in ended))
                with self.assertRaises(UnblockError) as caught:
                    async with asyncio.timeout(5):
                        await start
                self.assertEqual(caught.exception.code, 'psiphon_exited')
                self.assertEqual(self.launched, ended)          # nothing appears after the stop
                self.assertEqual((client.running, client.code), (False, None))      # the person asked for it
                self.assertFalse((self.folder / 'run' / 'run.json').exists())

    @unittest.skipIf(os.name == 'nt', 'needs the second process that Windows does not use')
    async def test_a_client_that_exits_while_it_is_being_started_is_not_a_success(self):
        self.slow = True
        client = self.client('brief')
        with self.assertRaises(UnblockError) as caught:
            await client.start(20)
        self.assertEqual((caught.exception.code, client.code), ('psiphon_exited', 'psiphon_exited'))
        self.assertEqual(len(self.launched), 2)
        self.assertTrue(all(process.returncode is not None for process in self.launched))

    async def test_two_starts_at_once_run_one_client(self):
        client = self.client()
        results = await asyncio.gather(client.start(20), client.start(20), return_exceptions=True)
        self.assertEqual([getattr(result, 'code', None) for result in results], [None, 'already_running'])
        self.assertTrue(client.connected)

    async def test_the_client_dies_with_a_crashed_application(self):
        code = ('import asyncio, json, os, sys\n'
                'from pathlib import Path\n'
                'from proxy_workbench.unblock.ways import psiphon\n'
                'program, folder, config = Path(sys.argv[1]).resolve(), sys.argv[2], json.loads(sys.argv[3])\n'
                'start = asyncio.create_subprocess_exec\n'
                'def launch(*args, **options):\n'
                '    return start(*([sys.executable] if args[0] == str(program) else []), *args, **options)\n'
                'asyncio.create_subprocess_exec = launch\n'
                'async def main():\n'
                '    client = psiphon.Client(program, psiphon.fingerprint(program), config, folder)\n'
                '    await client.start(20)\n'
                '    print(client.socks_port, flush=True)\n'
                '    sys.stdin.readline()\n'
                '    os._exit(1)\n'
                'asyncio.run(main())\n')
        root = Path(psiphon.__file__).resolve().parents[3]
        with subprocess.Popen([sys.executable, '-c', code, str(self.program), str(self.folder / 'run'),
                               json.dumps(PSIPHON)], cwd=root, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as owner:
            port = int(await asyncio.to_thread(owner.stdout.readline))
            socket.create_connection(('127.0.0.1', port), 2).close()
            owner.stdin.write(b'\n')
            owner.stdin.flush()
            await asyncio.to_thread(owner.wait, 10)
        # It is idle and writes nothing, so a closed pipe alone would not end it. Silence does not
        # count as an end: the client accepts nobody, and its queue may be full.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                socket.create_connection(('127.0.0.1', port), 5).close()
            except ConnectionError:
                return
            await asyncio.sleep(0.2)
        os.kill(self.seen()['pid'], signal.SIGTERM)             # do not leave it behind a failed test
        self.fail('orphaned client')

    async def test_a_lost_tunnel_and_an_exit_are_visible(self):
        client = self.client('drops')
        await client.start(20)
        while not (self.folder / 'run' / 'state' / 'dropped').exists() or client.tunnels:
            await asyncio.sleep(0.01)
        self.assertEqual((client.running, client.connected), (True, False))
        await client.stop()
        client = self.client('dies')
        await client.start(20)
        self.assertEqual(await client.wait(), 'psiphon_exited')
        self.assertEqual((client.running, client.status()['tunnels'], client.status()['code']),
                         (False, 0, 'psiphon_exited'))
        with self.assertRaises(UnblockError):
            client.to_node()

    @unittest.skipIf(os.name == 'nt', 'Windows has no signal to ignore')
    async def test_a_client_that_ignores_the_request_is_killed(self):
        client = self.client('stubborn')
        await client.start(20)
        process, *rest = self.launched
        with mock.patch.object(psiphon, 'STOP_SECONDS', 0.1):
            await client.stop()
        self.assertEqual(process.returncode, -9)
        self.assertTrue(all(other.returncode is not None for other in rest))

    @unittest.skipIf(os.name == 'nt', 'Windows has no signal to ignore')
    async def test_a_program_started_by_the_client_ends_with_it(self):
        client, note = self.client('helper'), self.folder / 'run' / 'state' / 'helped'
        await client.start(20)
        while not note.exists():
            await asyncio.sleep(0.01)
        with mock.patch.object(psiphon, 'STOP_SECONDS', 0.3):
            await client.stop()
        self.assertFalse(client.running)
        with self.assertRaises(ProcessLookupError):
            for _ in range(200):
                os.kill(int(note.read_text()), 0)
                await asyncio.sleep(0.02)


if __name__ == '__main__':
    unittest.main()
