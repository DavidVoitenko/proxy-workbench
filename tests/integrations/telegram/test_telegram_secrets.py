"""MTProxy dd and ee secrets: forms, fake TLS and tolerant lists. Loopback and synthetic data only."""
import asyncio
import base64
from contextlib import redirect_stderr, redirect_stdout, suppress
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import shutil
import socketserver
import ssl
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.integrations.telegram import probe, profile
from proxy_workbench.integrations.telegram import receive as telegram_receive
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.integrations.telegram.test_telegram_profile139 import Page


KEY = bytes.fromhex('00112233445566778899aabbccddeeff')
DOMAIN = b'Mask.Example.org'
PLAIN, DD, EE = KEY, b'\xdd' + KEY, b'\xee' + KEY + DOMAIN
CHANGE_CIPHER = b'\x14\x03\x03\x00\x01\x01'

# A ClientHello recorded from a Telegram app, without its final zero padding (517 bytes in all).
# https://github.com/9seconds/mtg, mtglib/internal/tls/fake/testdata/client-hello-ok-19dfe38384b9884b.json (MIT)
RECORDED = base64.b64decode(
    'FgMBAgABAAH8AwNe8I9zdoBsduFEu/SRSbLoF89k4a+y6x53n8c2wpcQ+yBK3YFna4cwWfcHa2sPWN922mOgk46DokF4uEVzIIwK'
    'rgA0EwMTARMCwCzAK8AkwCPACsAJzKnAMMAvwCjAJ8AUwBPMqACdAJwAPQA8ADUAL8AIwBIACgEAAX//AQABAAAAABsAGQAAFnN0'
    'b3JhZ2UuZ29vZ2xlYXBpcy5jb20AFwAAAA0AGAAWBAMIBAQBBQMCAwgFCAUFAQgGBgECAQAFAAUBAAAAADN0AAAAEgAAABAAMAAu'
    'AmgyBWgyLTE2BWgyLTE1BWgyLTE0CHNwZHkvMy4xBnNwZHkvMwhodHRwLzEuMQALAAIBAAAzACYAJAAdACAH/ugvH0kSUgAuwslL'
    '3UfZA3JTUfSiwrAhR6VWd2wvIgAtAAIBAQArAAkIAwQDAwMCAwEACgAKAAgAHQAXABgAGQAVAKE=').ljust(517, b'\0')
RECORDED_SECRET = 'ee367a189aee18fa31c190054efd4a8e9573746f726167652e676f6f676c65617069732e636f6d'
RECORDED_TIME = 1617181365


def record(kind, data):
    return kind + struct.pack('>H', len(data)) + data


def accept_hello(hello, key, domain, now):
    """The checks of tcp_rpcs_compact_parse_execute in TelegramMessenger/MTProxy, step by step.

    Returns the client random, or None when that server would relay to the website.
    """
    if hello[:3] != b'\x16\x03\x01' or hello[3] < 2 or len(hello) != 5 + int.from_bytes(hello[3:5], 'big'):
        return None
    if len(hello) > 4096 or hello[43] != 32:
        return None
    pos = 76
    ciphers = hello[78:78 + int.from_bytes(hello[76:78], 'big')]
    pos += 2 + len(ciphers) + 4
    names = []
    while pos < len(hello):
        kind, size = struct.unpack_from('>HH', hello, pos)
        data = hello[pos + 4:pos + 4 + size]
        pos += 4 + size
        if kind == 0:
            if struct.unpack_from('>HBH', data) != (size - 2, 0, size - 5):
                return None
            names.append(data[5:])
    if pos != len(hello) or names != [domain]:
        return None
    client_random = hello[11:43]
    digest = hmac.digest(key, hello[:11] + bytes(32) + hello[43:], hashlib.sha256)
    if digest[:28] != client_random[:28]:
        return None
    sent = int.from_bytes(digest[28:], 'little') ^ int.from_bytes(client_random[28:], 'little')
    if not now - 600 < sent <= now + 3:
        return None
    while ciphers and ciphers[0] & 15 == ciphers[1] & 15 == 10:
        ciphers = ciphers[2:]
    return client_random if ciphers[:1] == b'\x13' and 1 <= ciphers[1] <= 3 else None


def server_hello(hello, client_random, key, size=3000):
    """Three records signed together, as written by the same server."""
    body = (b'\x02\0\0\x76\x03\x03' + bytes(32) + b'\x20' + hello[44:76] + b'\x13\x01\0\0\x2e'
            + b'\0\x33\0\x24\0\x1d\0\x20' + os.urandom(32) + b'\0\x2b\0\x02\x03\x04')
    reply = record(b'\x16\x03\x03', body) + CHANGE_CIPHER + record(b'\x17\x03\x03', os.urandom(size))
    digest = hmac.digest(key, client_random + reply, hashlib.sha256)
    return reply[:11] + digest + reply[43:]


class Reply(socketserver.StreamRequestHandler):
    """An independent MTProxy with one response mode per connection."""

    def fake_tls(self):
        server = self.server
        head = self.rfile.read(5)
        hello = head + self.rfile.read(int.from_bytes(head[3:], 'big'))
        client_random = accept_hello(hello, KEY, DOMAIN, int(time.time()))
        server.hellos.append((hello, client_random is not None))
        mode = server.mode
        if mode == 'drop hello':
            return False
        if mode == 'silent':
            server.closed.append(self.rfile.read(1))
            return False
        if mode == 'alert':
            self.wfile.write(record(b'\x15\x03\x03', b'\x02\x28'))
            return False
        reply = server_hello(hello, client_random or bytes(32), KEY if client_random else os.urandom(16))
        if mode == 'other random':
            reply = server_hello(hello, bytes(32), KEY)
        if mode == 'changed tail':
            reply = reply[:-1] + bytes([reply[-1] ^ 1])
        if mode in ('largest record', 'oversized record'):
            reply = server_hello(hello, client_random, KEY, 16640 + (mode == 'oversized record'))
        if mode == 'huge record':
            reply = b'\x16\x03\x03\xff\xff' + reply[5:]
        for start in range(0, len(reply), 700):
            self.wfile.write(reply[start:start + 700])
        prefix = self.rfile.read(9)
        if prefix != CHANGE_CIPHER + b'\x17\x03\x03':
            return False
        self.data = self.rfile.read(int.from_bytes(self.rfile.read(2), 'big'))
        return True

    def read(self, count):
        if self.data is None:
            return self.rfile.read(count)
        result, self.data = self.data[:count], self.data[count:]
        return result

    def write(self, data):
        mode = self.server.mode
        if self.data is None:
            self.wfile.write(data)
        elif mode == 'plain bytes':
            self.wfile.write(record(b'\x15\x03\x03', data))
        else:
            # The borders of TLS records do not match those of MTProto messages.
            sizes = [1, 2, 0, 3, 31, 64, 512]
            while data:
                size = sizes.pop(0)
                self.wfile.write(record(b'\x17\x03\x03', data[:size]))
                data = data[size:]

    def handle(self):
        # A client that rejects the answer may close before reading all of it.
        with suppress(ConnectionError):
            self.serve()

    def serve(self):
        self.connection.settimeout(3)
        self.data = None
        server, mode = self.server, self.server.mode
        if server.kind == 'ee' and not self.fake_tls():
            return
        init = self.read(64)
        if len(init) != 64:
            return

        def cipher(seed):
            return Cipher(algorithms.AES(hashlib.sha256(seed[:32] + KEY).digest()), modes.CTR(seed[32:]))

        seed = init[8:56]
        incoming, outgoing = cipher(seed).decryptor(), cipher(seed[::-1]).encryptor()
        tag, dc = struct.unpack('<Ih', incoming.update(init)[56:62])
        length, = struct.unpack('<I', incoming.update(self.read(4)))
        body = incoming.update(self.read(length))
        auth, message_id, size, op, nonce = struct.unpack('<QQII16s', body[:40])
        server.calls.append((tag, dc, length - 40, len(self.data or b'')))
        if (auth, message_id % 4, size, op, len(body)) != (0, 0, 20, 0xbe7e8ef1, length) or mode == 'drop':
            return
        if mode == 'stale':
            nonce = bytes(16)
        answer = struct.pack('<I16s16s', 0x05162463, nonce, os.urandom(16))
        answer += b'\x08abcdefgh\0\0\0' + struct.pack('<IIQ', 0x1cb5c415, 1, 123)
        payload = struct.pack('<QQI', 0, int(time.time()) * 2**32 + 1, len(answer)) + answer
        if mode == 'rate':
            payload = struct.pack('<i', -429)
        payload += os.urandom(server.padding)
        self.write(outgoing.update(struct.pack('<I', len(payload)) + payload))


class SecretForms(unittest.TestCase):
    def test_hex_and_base64_give_the_same_bytes(self):
        for raw, kind, domain in ((PLAIN, 'plain', b''), (DD, 'dd', b''), (EE, 'ee', DOMAIN),
                                  # Sixteen bytes are a key, even when it starts like a prefix.
                                  (b'\xdd' * 16, 'plain', b''), (b'\xee' * 16, 'plain', b''),
                                  (b'\xee' + KEY + b'a' * 63 + b'.' + b'b' * 63 + b'.' + b'c' * 54, 'ee', None)):
            url = base64.urlsafe_b64encode(raw).decode()
            for text in (raw.hex(), raw.hex().upper(), url, url.rstrip('='), base64.b64encode(raw).decode()):
                self.assertEqual(probe.decode_secret(text), raw)
            secret = probe.split_secret(raw)
            self.assertEqual((secret.kind, secret.key), (kind, raw if kind == 'plain' else raw[1:17]))
            if domain is not None:
                self.assertEqual(secret.domain, domain)
            self.assertEqual(probe.decode_secret(probe.encode_secret(raw)), raw)
            self.assertEqual(repr(secret), f"Secret(kind='{kind}')")
        self.assertEqual(probe.encode_secret(DD), 'dd' + KEY.hex())
        self.assertEqual(probe.encode_secret(EE), '7gARIjNEVWZ3iJmqu8zd7v9NYXNrLkV4YW1wbGUub3Jn')
        self.assertEqual(probe.split_secret(bytes.fromhex(RECORDED_SECRET)).domain, b'storage.googleapis.com')

    def test_reject_truncated_unknown_and_unsafe_secrets(self):
        for raw in (KEY[:15], KEY + b'\0', b'\xdd' + KEY + b'\0', b'\xee' + KEY, b'\xef' + KEY + DOMAIN,
                    b'\xdd' + KEY + DOMAIN, *(b'\xee' + KEY + name for name in (
                        b'a' * 64, b'.org', b'a..org', b'a.org.', b'-a.org', b'a.org\0', b'a.org\n', b'a b',
                        b'\xff.org', b'a.org/x', b'a:443', b'a' * 61 + (b'.' + b'b' * 60) * 2))):
            with self.assertRaises(ValueError) as caught:
                probe.split_secret(raw)
            self.assertEqual(str(caught.exception), 'invalid_secret')
            for text in (raw.hex(), base64.urlsafe_b64encode(raw).decode()):
                with self.assertRaisesRegex(ValueError, '^invalid_secret$'):
                    probe.decode_secret(text)
        url = base64.urlsafe_b64encode(DD).decode()
        self.assertTrue(url.endswith('8='))
        for text in (None, 12, b'', '', url[:-2] + '9=', url + '=', url[:-1] + '==', ' ' + url, url + '\n',
                     DD.hex() + ' ', '0x' + DD.hex(), DD.hex()[:-1], url[:-3],
                     # Truncated hex is not Base64 of 16 other bytes, although the alphabet and the length fit.
                     'AB' * 10 + 'CA', KEY.hex()[:21] + 'A', DD.hex()[:24]):
            with self.assertRaisesRegex(ValueError, '^invalid_secret$'):
                probe.decode_secret(text)


class ClientHello(unittest.TestCase):
    def test_test_server_agrees_with_a_recorded_telegram_hello(self):
        secret = probe.split_secret(bytes.fromhex(RECORDED_SECRET))
        checked = accept_hello(RECORDED, secret.key, secret.domain, RECORDED_TIME)
        self.assertEqual(checked, RECORDED[11:43])
        for hello, key, now in ((RECORDED[:-1] + b'\1', secret.key, RECORDED_TIME), (RECORDED, KEY, RECORDED_TIME),
                                (RECORDED, secret.key, RECORDED_TIME + 601), (RECORDED, secret.key, RECORDED_TIME - 4)):
            self.assertIsNone(accept_hello(hello, key, secret.domain, now))

    def test_hello_is_signed_for_one_key_domain_and_moment(self):
        longest = b'.'.join((b'a' * 60, b'b' * 60, b'c' * 60))
        self.assertEqual(len(longest), 182)
        for domain in (DOMAIN, b'a', longest):
            secret = probe.split_secret(b'\xee' + KEY + domain)
            hello, client_random = probe._client_hello(secret, RECORDED_TIME)
            self.assertEqual(accept_hello(hello, KEY, domain, RECORDED_TIME), client_random)
            for key, name, now in ((PLAIN[::-1], domain, RECORDED_TIME), (KEY, domain + b'x', RECORDED_TIME),
                                   (KEY, domain, RECORDED_TIME + 601), (KEY, domain, RECORDED_TIME - 4)):
                self.assertIsNone(accept_hello(hello, key, name, now))

    def test_hello_has_no_constant_fingerprint_and_valid_key_shares(self):
        secret, orders, randoms = probe.split_secret(EE), set(), set()
        for _ in range(8):
            hello, client_random = probe._client_hello(secret, 0xfffffffff)
            randoms.add(client_random)
            pos, order, share = 78 + 32 + 4, [], None
            while pos < len(hello):
                kind, size = struct.unpack_from('>HH', hello, pos)
                order.append(kind)
                if kind == 0x33:
                    share = hello[pos + 4:pos + 4 + size]
                pos += 4 + size
            self.assertEqual(len(set(order)), 18)
            self.assertEqual([i for i, kind in enumerate(order) if kind & 0x0f0f == 0x0a0a], [0, 17])
            orders.add(tuple(order[1:-1]))
            # GREASE, X25519MLKEM768 and X25519. Every ML-KEM coefficient is reduced.
            self.assertEqual((len(share), share[7:11].hex(), share[-36:-32].hex()), (1263, '11ec04c0', '001d0020'))
            packed = share[11:11 + 1152]
            for i in range(0, 1152, 3):
                value = int.from_bytes(packed[i:i + 3], 'little')
                self.assertTrue(value & 4095 < 3329 and value >> 12 < 3329)
        self.assertEqual(len(randoms), 8)
        self.assertGreater(len(orders), 1)


    def test_an_ordinary_tls_library_answers_the_hello(self):
        # A filter or the masked website parses these bytes too, so every length and extension must be valid.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([])
        now = datetime.now(timezone.utc)
        certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                       .serial_number(1).not_valid_before(now - timedelta(1)).not_valid_after(now + timedelta(1))
                       .sign(key, hashes.SHA256()))
        (folder / 'cert').write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        (folder / 'key').write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        context, names = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), []
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(folder / 'cert', folder / 'key')
        context.sni_callback = lambda _, server_name, __: names.append(server_name)
        for _ in range(4):
            incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
            server = context.wrap_bio(incoming, outgoing, server_side=True)
            hello, _ = probe._client_hello(probe.split_secret(EE), RECORDED_TIME)
            incoming.write(hello)
            with self.assertRaises(ssl.SSLWantReadError):
                server.do_handshake()
            answer = outgoing.read()
            self.assertEqual((answer[:3], answer[5], answer[44:76]), (b'\x16\x03\x03', 2, hello[44:76]))
        self.assertEqual([n.lower() for n in names], [DOMAIN.decode().lower()] * 4)


class Exchange(unittest.TestCase):
    def serve(self, raw, mode='ok', padding=0):
        server = self.enterContext(socketserver.ThreadingTCPServer(('127.0.0.1', 0), Reply))
        server.kind, server.mode, server.padding = probe.split_secret(raw).kind, mode, padding
        server.calls, server.hellos, server.closed = [], [], []
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def exchange(self, server, raw):
        connection = {}

        async def run():
            async with asyncio.timeout(3):
                return await probe._exchange('127.0.0.1', server.server_address[1], raw, connection)

        return asyncio.run(run()), connection

    def test_padded_transport_for_both_secret_kinds(self):
        for raw in (DD, EE):
            server, sent = self.serve(raw), set()
            accepted = dict(tcp_connected=True) | (dict(fake_tls_accepted=True) if raw is EE else {})
            for server.padding in (*range(16), 0, 3):
                self.assertEqual(self.exchange(server, raw), ('response_received', accepted))
            for tag, dc, padding, rest in server.calls:
                self.assertEqual((tag, dc, rest), (0xdddddddd, 2, 0))
                self.assertIn(padding, range(16))
                sent.add(padding)
            self.assertGreater(len(sent), 3)
            server.padding = 16
            self.assertEqual(self.exchange(server, raw)[0], 'invalid_reply')

    def test_plain_transport_is_unchanged(self):
        server = self.serve(PLAIN)
        self.assertEqual(self.exchange(server, PLAIN), ('response_received', dict(tcp_connected=True)))
        self.assertEqual(server.calls, [(0xeeeeeeee, 2, 0, 0)])
        # Padding belongs to the dd and ee transports only.
        server.padding = 4
        self.assertEqual(self.exchange(server, PLAIN)[0], 'invalid_reply')

    def test_server_errors_and_wrong_nonce(self):
        for raw in (DD, EE):
            for mode, code in (('rate', 'rate_limited'), ('stale', 'invalid_reply')):
                server = self.serve(raw, mode)
                for server.padding in (0, 1, 15):
                    self.assertEqual(self.exchange(server, raw)[0], code)
            with self.assertRaises(asyncio.IncompleteReadError):
                self.exchange(self.serve(raw, 'drop'), raw)

    def test_only_the_owner_of_the_key_can_answer_the_hello(self):
        for mode in ('other random', 'changed tail', 'huge record', 'alert'):
            server = self.serve(EE, mode)
            self.assertEqual(self.exchange(server, EE), (
                'fake_tls_rejected', dict(tcp_connected=True, fake_tls_accepted=False)))
            self.assertEqual([ok for _, ok in server.hellos], [True])
            self.assertEqual(server.calls, [])
        server = self.serve(EE)
        for raw in (b'\xee' + KEY[::-1] + DOMAIN, EE.lower(), b'\xee' + KEY + b'other.example'):
            # Such a server relays the website, whose answer is not signed.
            self.assertEqual(self.exchange(server, raw)[0], 'fake_tls_rejected')
        self.assertEqual([ok for _, ok in server.hellos], [False] * 3)
        self.assertEqual(server.calls, [])
        with self.assertRaises(asyncio.IncompleteReadError):
            self.exchange(self.serve(EE, 'drop hello'), EE)

    def test_size_limit_of_a_record(self):
        # RFC 8446, section 5.2. The official server copies the size of the website's certificate.
        for mode, code in (('largest record', 'response_received'), ('oversized record', 'fake_tls_rejected')):
            self.assertEqual(self.exchange(self.serve(EE, mode), EE)[0], code)

    def test_data_outside_application_records_is_not_a_reply(self):
        self.assertEqual(self.exchange(self.serve(EE, 'plain bytes'), EE), (
            'invalid_reply', dict(tcp_connected=True, fake_tls_accepted=True)))

    def test_deadline_and_cancellation_close_a_silent_fake_tls_connection(self):
        async def cancelled(entry):
            task = asyncio.create_task(probe.check([entry], lambda: None))
            async with asyncio.timeout(2):
                while not server.hellos:
                    await asyncio.sleep(.01)
            task.cancel()
            await task

        for cancel in (False, True):
            server = self.serve(EE, 'silent')
            endpoint = profile.Endpoint('mtproto', 'owned.invalid', server.server_address[1], None)
            entry = profile._MTProto(1, endpoint, EE, '')
            with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
                if cancel:
                    with self.assertRaises(asyncio.CancelledError):
                        asyncio.run(cancelled(entry))
                else:
                    with patch.object(probe, '_TIMEOUT', .1):
                        (_, code, latency, connection), = asyncio.run(probe.check([entry], lambda: None))
                    self.assertEqual((code, latency, connection['fake_tls_accepted']), ('timeout', None, False))
            deadline = time.monotonic() + 2
            while not server.closed and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(server.closed, [b''])


class AnyList(unittest.TestCase):
    serve = Exchange.serve

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source, self.target = self.home / 'PRIVATE.txt', self.home / 'PRIVATE.html'

    def save(self, data):
        self.source.write_bytes(data if type(data) is bytes else data.encode())
        self.source.chmod(0o600)

    def run_cli(self, *args, option='--mtproto-any', code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = __main__.main(['telegram-profile', option, str(self.source), *map(str, args)])
        text = out.getvalue() + err.getvalue()
        self.assertEqual(result, code, text)
        for marker in ('PRIVATE', '.invalid', '192.0.2.', '2001:', 'tg:', KEY.hex(), DOMAIN.decode(),
                       DOMAIN.hex(), probe.encode_secret(EE), 'Example'):
            self.assertNotIn(marker, text)
        return json.loads(err.getvalue() if code == 2 else out.getvalue())

    def write(self, *tokens, **options):
        return self.run_cli('--select', *tokens, '--output', self.target,
                            '--confirm', '--confirm-credentials', **options)

    LINES = (
        'tg://proxy?server=plain.invalid&port=443&secret=' + PLAIN.hex(),
        'https://t.me/proxy?server=dd.invalid&port=443&secret=' + DD.hex().upper(),
        'tg://proxy?server=PRIVATE&port=443&secret=',
        '',
        'http://telegram.me/proxy?port=8443&bot=@PRIVATE&secret=' + EE.hex() + '&server=EE.Invalid.#PRIVATE',
        't.me/proxy?server=%5B2001:db8:0::1%5D&port=443&secret=' + base64.b64encode(EE).decode(),
        'tg:proxy?server=192.0.2.1&port=443&secret=' + base64.urlsafe_b64encode(DD).decode().replace('=', '%3D'),
        'https://t.dog/proxy?server=192.0.2.2&port=443&secret=' + EE.hex(),
        'tg://proxy?server=192.0.2.2&port=70000&secret=' + EE.hex(),
        'tg://proxy?server=127.1&port=443&secret=' + EE.hex(),
        'tg://proxy?server=192.0.2.2&port=443&secret=' + (b'\xee' + KEY).hex(),
        'tg://proxy?server=dd.invalid&port=443&secret=' + PLAIN.hex(),
        'tg://proxy?server=192.0.2.2&port=443&port=444&secret=' + DD.hex(),
        'tg://proxy?server=192.0.2.2&port=443&secret=' + (b'\xee' + KEY + b'.'.join([b'a' * 60] * 3)).hex(),
        '# PRIVATE',
    )
    SKIPPED = [(3, 'invalid_server'), (8, 'invalid_link'), (9, 'invalid_port'), (10, 'invalid_server'),
               (11, 'invalid_secret'), (12, 'duplicate_endpoint'), (13, 'invalid_link'), (14, 'qr_too_long'),
               (15, 'invalid_link')]
    LINKS = [
        'tg://proxy?server=plain.invalid&port=443&secret=' + PLAIN.hex(),
        'tg://proxy?server=dd.invalid&port=443&secret=' + DD.hex(),
        'tg://proxy?server=ee.invalid&port=8443&secret=' + probe.encode_secret(EE),
        'tg://proxy?server=2001%3Adb8%3A%3A1&port=443&secret=' + probe.encode_secret(EE),
        'tg://proxy?server=192.0.2.1&port=443&secret=' + DD.hex(),
    ]

    def test_bad_lines_are_reported_and_good_ones_exported(self):
        text = '\n'.join(self.LINES)
        for raw in (text, text.replace('\n', '\r\n') + '\r\n\r\n', b'\xef\xbb\xbf' + text.encode(),
                    text.encode().replace(b'# PRIVATE', b'\xff\xfe')):
            self.save(raw)
            preview = self.run_cli()
            self.assertEqual([(r['file_row'], r['reason']) for r in preview['skipped']], self.SKIPPED)
            self.assertEqual([(r['file_row'], r['secret_kind']) for r in preview['rows']],
                             [(1, 'plain'), (2, 'dd'), (5, 'ee'), (6, 'ee'), (7, 'dd')])
        result = self.write(*(row['token'] for row in preview['rows']))
        self.assertEqual((result['count'], len(result['skipped'])), (5, len(self.SKIPPED)))
        if os.name == 'posix':
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        page = Page(self.target)
        self.assertEqual(page.links, self.LINKS)
        self.assertNotIn('PRIVATE', self.target.read_text(encoding='utf-8'))
        # Every link of the page is a valid input again.
        self.save('\n'.join(page.links))
        self.assertEqual([len(self.run_cli()[key]) for key in ('rows', 'skipped')], [5, 0])

    def test_json_entries_and_links_in_one_list(self):
        rows = [dict(server='ee.invalid', port=443, secret=EE.hex()), self.LINES[1],
                dict(server='ee.invalid', port='444', secret=EE.hex()), dict(server='a.invalid', port=443),
                dict(server=1, port=443, secret=EE.hex()), dict(server='b.invalid', port=True, secret=EE.hex()),
                dict(server='c.invalid', port=443, secret=EE.hex() + '0'), None, 12,
                dict(server='[2001:db8::2]', port=443, secret=probe.encode_secret(EE))]
        repeated = '{"server":"PRIVATE","server":"d.invalid","port":1,"secret":"%s"}' % DD.hex()
        self.save(json.dumps(rows)[:-1] + f', {repeated}]')
        preview = self.run_cli()
        self.assertEqual([r['file_row'] for r in preview['rows']], [1, 2, 10])
        self.assertEqual([(r['file_row'], r['reason']) for r in preview['skipped']], [
            (3, 'invalid_port'), (4, 'invalid_entry'), (5, 'invalid_server'), (6, 'invalid_port'),
            (7, 'invalid_secret'), (8, 'invalid_entry'), (9, 'invalid_entry'), (11, 'invalid_entry')])
        for bad, code in (('[', 'invalid_mtproto'), ('[]', 'invalid_batch_size'), ('', 'invalid_batch_size'),
                          ('\n'.join([self.LINES[0]] * 33), 'invalid_batch_size')):
            self.save(bad)
            self.assertEqual(self.run_cli(code=2), dict(error=code))
        self.save('PRIVATE')
        self.assertEqual(self.run_cli()['skipped'], [dict(file_row=1, reason='invalid_link')])

    def test_a_first_line_like_json_spoils_only_itself(self):
        for first in ('[PRIVATE list]', '[', '{PRIVATE}', '[PRIVATE](https://t.me/proxy?server=PRIVATE)'):
            self.save('\n'.join((first, *self.LINES[:2])))
            preview = self.run_cli()
            self.assertEqual(preview['skipped'], [dict(file_row=1, reason='invalid_link')])
            self.assertEqual([row['file_row'] for row in preview['rows']], [2, 3])
        # One object is not a list of lines.
        self.save(json.dumps(dict(server='ee.invalid', port=443, secret=EE.hex()), indent=1))
        self.assertEqual(self.run_cli(code=2), dict(error='invalid_batch_size'))

    def test_brackets_enclose_ipv6_only(self):
        rows = [dict(server=server, port=443, secret=EE.hex())
                for server in ('[2001:db8::2]', '[ab.cd]', '[192.0.2.1]', '[]', '[2001:db8::3', '[[2001:db8::3]]')]
        self.save(json.dumps(rows))
        preview = self.run_cli()
        self.assertEqual([row['file_row'] for row in preview['rows']], [1])
        self.assertEqual(preview['skipped'], [dict(file_row=i, reason='invalid_server') for i in range(2, 7)])

    def test_original_options_still_refuse_the_whole_file(self):
        self.save('\n'.join(self.LINKS[:2]))
        self.assertEqual(self.run_cli(option='--mtproto-links', code=2), dict(error='invalid_mtproto_link'))
        # Truncated hex, which also spells the Base64 of 16 other bytes.
        self.save('tg://proxy?server=plain.invalid&port=443&secret=' + 'AB' * 10 + 'CA')
        self.assertEqual(self.run_cli(option='--mtproto-links', code=2), dict(error='invalid_mtproto_link'))
        self.save(json.dumps([dict(server='ee.invalid', port=443, secret=EE.hex())]))
        self.assertEqual(self.run_cli(option='--mtproto', code=2), dict(error='invalid_mtproto'))
        self.assertEqual(self.run_cli('--mtproto', 'x', code=2), dict(error='invalid_arguments'))

    def test_edit_of_a_skipped_line_voids_the_selection(self):
        self.save('\n'.join(self.LINES))
        token = self.run_cli()['rows'][2]['token']
        self.save('\n'.join((*self.LINES[:-1], '# other')))
        self.assertEqual(self.write(token, code=2), dict(error='selection_changed'))
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(shutil.which('node'), 'requires Node for the bundled QR script')
    def test_decode_the_qr_code_of_each_secret_kind(self):
        # 213 bytes is the capacity of the bundled encoder.
        long = b'\xee' + KEY + b'.'.join((b'a' * 60, b'b' * 28))
        links = [f'tg://proxy?server={"n" * size}.invalid&port=443&secret={long.hex()}' for size in (28, 29)]
        self.save('\n'.join((*self.LINKS[:3], *links)))
        preview = self.run_cli()
        self.assertEqual(preview['skipped'], [dict(file_row=5, reason='qr_too_long')])
        self.write(*(row['token'] for row in preview['rows']))
        page = Page(self.target)
        self.assertEqual((len(page.links), len(page.links[-1])), (4, 213))
        script = 'const links = ' + json.dumps(page.links) + ';' + """
          const sections = links.map(href => ({
            qr: {}, querySelector(tag) { return tag === 'div' ? this.qr : {getAttribute: () => href}; }
          }));
          const document = {querySelectorAll: () => sections};
        """ + page.script + "\nprocess.stdout.write(JSON.stringify(sections.map(s => s.qr.innerHTML)));"
        self.assertEqual([web.decode_qr(svg) for svg in json.loads(web.node_ok(script))], page.links)

    def test_page_with_every_kind_can_be_read_back(self):
        self.save('\n'.join(self.LINKS))
        self.write(*(row['token'] for row in self.run_cli()['rows']))
        text = self.target.read_text(encoding='utf-8')
        self.assertEqual([item.secret for item in telegram_receive._parse(text)], [PLAIN, DD, EE, EE, DD])
        desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        plan = desk.handle('telegram-read', dict(page=text))
        content = desk.handle('telegram-import', dict(
            page=text, select=[row['token'] for row in plan['rows']], storage=None,
            confirm=True, confirm_credentials=True))['content']
        self.assertEqual(json.loads(content)[2], dict(server='ee.invalid', port=8443, secret=EE.hex()))
        self.save(content)
        self.assertEqual([row['secret_kind'] for row in self.run_cli()['rows']], ['plain', 'dd', 'ee', 'ee', 'dd'])
        for old, new in ((probe.encode_secret(EE), EE.hex()), (DD.hex(), 'ef' + KEY.hex())):
            with self.assertRaises(ValueError):
                telegram_receive._parse(text.replace(old, new, 1))

    def test_check_save_and_refresh_with_a_bad_line_in_the_file(self):
        servers = [self.serve(raw) for raw in (DD, EE, EE, PLAIN)]
        servers[2].mode = 'changed tail'
        lines = [f'tg://proxy?server=s{i}.invalid&port={server.server_address[1]}&secret={raw.hex()}'
                 for i, (server, raw) in enumerate(zip(servers, (DD, EE, EE, PLAIN)))]
        self.save('\n'.join((lines[0], 'broken', *lines[1:])))
        checks = self.home / 'PRIVATE-checks.json'
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            tokens = [row['token'] for row in self.run_cli()['rows']]
            approve = ('--check-mtproto', '--confirm', '--confirm-network', '--select', *tokens)
            report = self.run_cli(*approve, '--output', self.target, '--confirm-credentials', code=1)
            saved = self.run_cli(*approve, '--save-checks', checks, '--recheck-passed', code=1)
        self.assertEqual((report['passed'], report['count'], saved['count'], saved['rechecked']), (3, 3, 3, 3))
        self.assertEqual(report['skipped'], [dict(file_row=2, reason='invalid_link')])
        self.assertEqual({row['file_row']: (row['result'], row.get('fake_tls_accepted')) for row in report['rows']}, {
            1: ('response_received', None), 3: ('response_received', True), 4: ('fake_tls_rejected', False),
            5: ('response_received', None)})
        self.assertEqual({len(server.calls) for server in servers}, {0, 3})
        with patch.object(probe, 'check', side_effect=AssertionError):
            for option in ('--mtproto-any', '--mtproto-links'):
                refreshed = self.run_cli('--mtproto-checks', checks, '--refresh-page', self.target, option=option)
                self.assertEqual([row['status'] for row in refreshed['rows']], ['current'] * 3)
                self.assertEqual({row['file_row'] for row in refreshed['rows']}, {1, 3, 5})
            # The desktop reads the same files with its two original forms.
            _, results = profile._checked_mtproto(str(self.source), str(checks), links=True)
            self.assertEqual(sorted(results), [1, 3, 5])
        self.assertIn('Initial MTProto reply', self.target.read_text(encoding='utf-8'))
        # The same evidence on one page with SOCKS5. That page can be refreshed and read back.
        now, fresh, mixed = int(time.time()), self.home / 'PRIVATE-fresh.json', self.home / 'PRIVATE-mixed.html'
        fresh.write_text(json.dumps([dict(proxy='socks5://192.0.2.9:1080', checked_at=now - 20, latency_ms=40,
                                          valid_until=now + 600, country=None, min_target_reliability=1)]))
        inputs = ('--file', fresh, '--mtproto-checks', checks)
        with patch.object(probe, 'check', side_effect=AssertionError):
            rows = self.run_cli(*inputs)['rows']
            self.assertEqual({(row['protocol'], row['file_row']) for row in rows},
                             {('socks5', 1), ('mtproto', 1), ('mtproto', 3), ('mtproto', 5)})
            result = self.run_cli(*inputs, '--select', *(row['token'] for row in rows), '--output', mixed,
                                  '--confirm', '--confirm-credentials')
            self.assertEqual((result['socks5'], result['mtproto']), (1, 3))
            refreshed = self.run_cli(*inputs, '--refresh-page', mixed)
        self.assertEqual([row['status'] for row in refreshed['rows']], ['current'] * 4)
        entries = telegram_receive._parse(mixed.read_text(encoding='utf-8'))
        self.assertCountEqual([item.secret for item in entries[1:]], [DD, EE, PLAIN])


if __name__ == '__main__':
    unittest.main()
