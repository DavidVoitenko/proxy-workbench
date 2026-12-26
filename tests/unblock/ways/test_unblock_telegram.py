from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from proxy_workbench.integrations.telegram import probe as telegram_probe
from proxy_workbench.unblock.ways import _aes_ctr, telegram_ws
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.ways.telegram_ws import (
    ABRIDGED, INTERMEDIATE, PADDED, PacketCutter, TelegramProxy, WebSocket, WebSocketError,
    accept_init, make_init, parse_upstream, through_socks,
)


# --- an independent MTProto side: nothing here uses the module under test ---

def aes(block, secret):
    key = hashlib.sha256(block[8:40] + secret).digest() if secret else block[8:40]
    return Cipher(algorithms.AES(key), modes.CTR(block[40:56])).encryptor()


def client_init(tag, dc, secret=b'', first=b'\x11'):
    block = first + os.urandom(64 - len(first))
    block = block[:56] + tag + struct.pack('<h', dc) + block[62:]
    up, down = aes(block, secret), aes(block[::-1], secret)
    return block[:56] + up.update(block)[56:], up, down


def packet(tag, payload, quick=False):
    if tag == ABRIDGED:
        size = len(payload) // 4
        if size < 127:
            return bytes([size | quick << 7]) + payload
        return bytes([127 | quick << 7]) + size.to_bytes(3, 'little') + payload
    return struct.pack('<I', len(payload) | quick << 31) + payload


def first_packet(tag, data):
    """(payload, size with header) of the first packet, or None while it is incomplete."""
    if tag == ABRIDGED:
        head = 4 if data[:1] in (b'\x7f', b'\xff') else 1
        if len(data) < head:
            return None
        size = 4 * (int.from_bytes(data[1:4], 'little') if head == 4 else data[0] & 0x7f)
    else:
        head = 4
        if len(data) < head:
            return None
        size = int.from_bytes(data[:4], 'little') & 0x7fffffff
    return (data[head:head + size], head + size) if len(data) >= head + size else None


def answer(payload):
    """resPQ for req_pq_multi, otherwise the same payload."""
    if len(payload) == 40 and payload[20:24] == struct.pack('<I', 0xbe7e8ef1):
        body = (struct.pack('<I', 0x05162463) + payload[24:40] + b'\x22' * 16 + b'\x08' + b'\x17' * 8 + bytes(3)
                + struct.pack('<IIQ', 0x1cb5c415, 1, 7))
        return struct.pack('<QQI', 0, (int(time.time()) << 32) | 1, len(body)) + body
    return payload


def certificate(folder, name):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(key, hashes.SHA256()))
    path = Path(folder) / 'entry.pem'
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(path)
    return server, ssl.create_default_context(cafile=str(path))


def handshake_reply(request, **changes):
    key = next(line for line in request.split(b'\r\n') if line.lower().startswith(b'sec-websocket-key'))
    digest = hashlib.sha1(key.split(b':')[1].strip() + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest()
    fields = {'Upgrade': 'websocket', 'Connection': 'upgrade', 'Sec-WebSocket-Protocol': 'binary',
              'Sec-WebSocket-Accept': base64.b64encode(digest).decode(), **changes}
    status = fields.pop('status', '101 Switching Protocols')
    return (f'HTTP/1.1 {status}\r\n' + ''.join(f'{k}: {v}\r\n' for k, v in fields.items() if v) + '\r\n').encode()


def frame(payload, opcode=2, final=True):
    size = len(payload)
    head = bytes([final << 7 | opcode])
    head += bytes([size]) if size < 126 else struct.pack('>BH', 126, size) if size < 65536 else struct.pack(
        '>BQ', 127, size)
    return head + payload


async def read_frame(reader):
    first, second = await reader.readexactly(2)
    assert second & 0x80, 'a client frame must be masked'
    size = second & 0x7f
    if size >= 126:
        size = int.from_bytes(await reader.readexactly(2 if size == 126 else 8), 'big')
    mask, data = await reader.readexactly(4), await reader.readexactly(size)
    pad = (mask * (size // 4 + 1))[:size]
    return first, (int.from_bytes(data, 'big') ^ int.from_bytes(pad, 'big')).to_bytes(size, 'big')


class Telegram:
    """The web entry and a plain data center, with the behavior of the live service.

    As measured on 2026-12-22, a WebSocket message is searched for one packet
    only. The rest of the same message is lost.
    """

    def __init__(self):
        self.requests, self.starts, self.packets, self.sizes = [], [], [], []
        self.silent = False

    async def web(self, reader, writer):
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            request = await reader.readuntil(b'\r\n\r\n')
            self.requests.append(request.decode())
            writer.write(handshake_reply(request))
            _, block = await read_frame(reader)
            tag, up, down = self._start(block)
            data = b''
            while True:
                first, message = await read_frame(reader)
                if first & 0x0f == 8:
                    writer.write(frame(message, 8))
                    break
                if first & 0x0f == 10:          # the answer to the ping in _parts
                    continue
                self.sizes.append(len(message))
                data += up.update(message)
                if found := first_packet(tag, data):
                    data = b''
                    self.packets.append(found[0])
                    for part in self._parts(down.update(packet(tag, answer(found[0])))):
                        writer.write(part)
                    await writer.drain()
        writer.close()

    @staticmethod
    def _parts(data):
        """One answer as fragments with a ping between them."""
        third = len(data) // 3
        return (frame(data[:third], 2, False), frame(b'still here', 9), frame(data[third:], 0))

    async def plain(self, reader, writer):
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            tag, up, down = self._start(await reader.readexactly(64))
            data = b''
            while chunk := await reader.read(65536):
                data += up.update(chunk)
                while not self.silent and (found := first_packet(tag, data)):
                    data = data[found[1]:]
                    self.packets.append(found[0])
                    writer.write(down.update(packet(tag, answer(found[0]))))
        writer.close()

    def _start(self, block):
        up, down = aes(block, b''), aes(block[::-1], b'')
        plain = up.update(block)
        self.starts.append((plain[56:60], *struct.unpack('<h', plain[60:62])))
        return plain[56:60], up, down


class AesTest(unittest.TestCase):
    # NIST SP 800-38A, F.5.5 CTR-AES256.Encrypt
    KEY = bytes.fromhex('603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4')
    COUNTER = bytes.fromhex('f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff')
    PLAIN = bytes.fromhex('6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51'
                          '30c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710')
    SEALED = bytes.fromhex('601ec313775789a5b7a7f504bbf3d228f443e3ca4d62b59aca84e990cacaf5c5'
                           '2b0930daa23de94ce87017ba2d84988ddfc9c58db67aada613c2dd08457941a6')

    def backends(self):
        names = [name for name in _aes_ctr.BACKENDS if _aes_ctr.works(name)]
        self.assertIn('python', names)
        if sys.platform in ('darwin', 'win32'):
            self.assertIn('system', names)
        return names

    def test_nist_vector_whole_and_byte_by_byte(self):
        for name in self.backends():
            with self.subTest(name):
                self.assertEqual(_aes_ctr.stream(self.KEY, self.COUNTER, name).update(self.PLAIN), self.SEALED)
                stream = _aes_ctr.stream(self.KEY, self.COUNTER, name)
                self.assertEqual(b''.join(stream.update(bytes([b])) for b in self.PLAIN), self.SEALED)

    def test_state_continues_across_uneven_updates_and_counter_overflow(self):
        data, key = os.urandom(20000), os.urandom(32)
        for counter in (os.urandom(16), b'\xff' * 16, bytes(8) + b'\xff' * 8):
            expected = Cipher(algorithms.AES(key), modes.CTR(counter)).encryptor().update(data)
            for name in self.backends():
                with self.subTest(name, counter=counter.hex()):
                    stream, position, result = _aes_ctr.stream(key, counter, name), 0, b''
                    for size in (1, 0, 15, 17, 31, 64, 1000, 1024, 4097, len(data)):
                        result += stream.update(data[position:position + size])
                        position += size
                    self.assertEqual(result, expected)

    def test_a_missing_library_falls_back(self):
        def missing(key, iv):
            raise ImportError

        broken = dict(_aes_ctr.BACKENDS, cryptography=missing, system=missing)
        _aes_ctr.works.cache_clear()
        self.addCleanup(_aes_ctr.works.cache_clear)
        with patch.object(_aes_ctr, 'BACKENDS', broken):
            self.assertEqual(_aes_ctr.stream(self.KEY, self.COUNTER).update(self.PLAIN), self.SEALED)

    def test_other_key_sizes_are_refused(self):
        for key, iv in ((bytes(16), bytes(16)), (bytes(32), bytes(12))):
            with self.assertRaises(ValueError):
                _aes_ctr.stream(key, iv)


class ObfuscationTest(unittest.TestCase):
    def test_client_block_gives_transport_dc_and_both_streams(self):
        secret = os.urandom(16)
        for tag in (ABRIDGED, INTERMEDIATE, PADDED):
            for dc in (2, -4, 10003, -10001, 203):
                block, up, down = client_init(tag, dc, secret)
                side = accept_init(block, secret)
                self.assertEqual((side.tag, side.dc), (tag, dc))
                self.assertEqual(side.incoming.update(up.update(b'to telegram')), b'to telegram')
                self.assertEqual(down.update(side.outgoing.update(b'to client')), b'to client')
                self.assertIsNone(accept_init(block, bytes(16)))
                self.assertIsNone(accept_init(block))

    def test_new_block_is_readable_by_the_other_side_and_never_looks_like_another_protocol(self):
        block, side = make_init(PADDED, -2)
        up, down = aes(block, b''), aes(block[::-1], b'')
        self.assertEqual(up.update(block)[56:62], PADDED + struct.pack('<h', -2))
        self.assertEqual(up.update(side.outgoing.update(b'x' * 40)), b'x' * 40)
        self.assertEqual(side.incoming.update(down.update(b'y' * 40)), b'y' * 40)
        bad = [b'\xef' + bytes([1]) * 63, b'GET ' + b'\1' * 60, b'\xee' * 4 + b'\1' * 60, b'\xdd' * 4 + b'\1' * 60,
               b'\1' * 4 + bytes(4) + b'\1' * 56]
        good = b'\x21' * 64
        with patch.object(telegram_ws.os, 'urandom', side_effect=[*bad, good]):
            self.assertEqual(make_init(PADDED, 1)[0][:56], good[:56])

    def test_packets_are_cut_at_their_ends_for_any_chunk_borders(self):
        payloads = [b'a' * n for n in (0, 4, 40, 504, 508, 512, 5000, 8)]
        for tag in (ABRIDGED, INTERMEDIATE, PADDED):
            packets = [packet(tag, p, quick=i % 2 == 1) for i, p in enumerate(payloads)]
            stream, ends = b''.join(packets), set()
            for item in packets:
                ends.add(max(ends, default=0) + len(item))
            for step in (1, 3, 5, 64, 1000, len(stream)):
                cutter, seen = PacketCutter(tag), []
                for offset in range(0, len(stream), step):
                    chunk = stream[offset:offset + step]
                    ranges = cutter.cut(chunk)
                    self.assertEqual([ranges[0][0], ranges[-1][1]], [0, len(chunk)])
                    self.assertEqual([a for a, _ in ranges[1:]], [b for _, b in ranges[:-1]])
                    seen += [(offset + a, offset + b) for a, b in ranges]
                self.assertLessEqual(ends, {b for _, b in seen}, (tag, step))
                self.assertFalse([1 for a, b in seen for end in ends if a < end < b], (tag, step))


class WebSocketTest(unittest.IsolatedAsyncioTestCase):
    async def link(self, service):
        done = asyncio.get_running_loop().create_future()

        async def handle(reader, writer):
            try:
                result = await service(reader, writer)
                done.done() or done.set_result(result)
            except Exception as error:
                done.done() or done.set_exception(error)
            finally:
                writer.close()

        server = await asyncio.start_server(handle, '127.0.0.1', 0)
        self.addAsyncCleanup(self.stop, server)
        reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
        self.addCleanup(writer.close)
        return done, lambda: WebSocket.open(reader, writer, 'kws2.web.telegram.org', '/apiws')

    @staticmethod
    async def stop(server):
        server.close()

    async def test_handshake_must_be_a_matching_websocket_answer(self):
        cases = [{'Sec-WebSocket-Accept': 'AAAAAAAAAAAAAAAAAAAAAAAAAAA='}, {'status': '302 Found'},
                 {'status': '200 OK'}, {'Upgrade': 'h2c'}, {'Connection': 'close'},
                 {'Sec-WebSocket-Protocol': 'chat'}, {'Sec-WebSocket-Extensions': 'permessage-deflate'}]
        for changes in cases:
            async def service(reader, writer, changes=changes):
                writer.write(handshake_reply(await reader.readuntil(b'\r\n\r\n'), **changes))
                await writer.drain()

            with self.subTest(changes):
                _, connect = await self.link(service)
                with self.assertRaises(WebSocketError):
                    await connect()

    async def test_request_names_the_host_path_and_subprotocol(self):
        async def service(reader, writer):
            request = await reader.readuntil(b'\r\n\r\n')
            writer.write(handshake_reply(request, **{'Sec-WebSocket-Protocol': ''}))
            return request.decode()

        done, connect = await self.link(service)
        await connect()
        request = await done
        self.assertTrue(request.startswith('GET /apiws HTTP/1.1\r\nHost: kws2.web.telegram.org\r\n'))
        self.assertIn('\r\nSec-WebSocket-Protocol: binary\r\n', request)
        self.assertIn('\r\nSec-WebSocket-Version: 13\r\n', request)

    async def test_every_length_form_keeps_message_borders(self):
        chunks = [os.urandom(size) for size in (1, 125, 126, 65535, 65536, 65541)]

        async def service(reader, writer):
            writer.write(handshake_reply(await reader.readuntil(b'\r\n\r\n')))
            received = [await read_frame(reader) for _ in chunks]
            writer.write(b''.join(frame(chunk) for chunk in chunks) + frame(b'\x03\xe8', 8))
            return received, await read_frame(reader)

        done, connect = await self.link(service)
        web = await connect()
        await web.send(chunks)
        received = b''
        while data := await web.receive():
            received += data
        self.assertEqual(received, b''.join(chunks))
        frames, closing = await done
        self.assertEqual(frames, [(0x82, chunk) for chunk in chunks])
        self.assertEqual(closing, (0x88, b'\x03\xe8'))
        with self.assertRaises(WebSocketError):
            await web.send([b'after close'])

    async def test_ping_between_fragments_is_answered_with_its_payload(self):
        async def service(reader, writer):
            writer.write(handshake_reply(await reader.readuntil(b'\r\n\r\n')))
            writer.write(frame(b'one', 2, False) + frame(b'ping!', 9) + frame(b'', 0, False)
                         + frame(b'', 10) + frame(b'two', 0))
            return await read_frame(reader)

        done, connect = await self.link(service)
        web = await connect()
        self.assertEqual([await web.receive(), await web.receive()], [b'one', b'two'])
        self.assertEqual(await done, (0x8a, b'ping!'))

    async def test_protocol_violations_end_the_connection(self):
        masked = b'\x82\x81' + bytes(4) + b'x'
        cases = [masked, b'\xc2\x01x', frame(b'text', 1), frame(b'stray', 0), frame(b'x' * 126, 9),
                 frame(b'part', 9, False), frame(b'a', 2, False) + frame(b'new', 2), b'\x82\x05abc',
                 frame(b'', 3), frame(b'', 11), b'\x82\x7e\x01']
        for data in cases:
            async def service(reader, writer, data=data):
                writer.write(handshake_reply(await reader.readuntil(b'\r\n\r\n')) + data)
                await writer.drain()

            with self.subTest(data[:8]):
                _, connect = await self.link(service)
                web = await connect()
                with self.assertRaises(WebSocketError):
                    while await web.receive():
                        pass


class ProxyTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.server_tls, cls.client_tls = certificate(folder.name, '*.web.telegram.org')
        other = Path(folder.name) / 'other'
        other.mkdir()
        cls.wrong_tls, _ = certificate(other, 'example.org')

    async def asyncSetUp(self):
        self.defects = []
        asyncio.get_running_loop().set_exception_handler(self.unexpected)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / 'telegram'
        self.telegram = Telegram()
        self.log, self.refuse, self.hang, self.exits = [], set(), set(), []
        self.web_port = await self.listen(self.telegram.web, ssl=self.server_tls)
        self.plain_port = await self.listen(self.telegram.plain)

    async def asyncTearDown(self):
        self.assertEqual(self.defects, [])

    def unexpected(self, loop, context):
        # The local TLS server reports a handshake that the proxy gave up on purpose.
        if context['message'] != 'Error on transport creation for incoming connection':
            self.defects.append(context)

    async def listen(self, service, **options):
        server = await asyncio.start_server(service, '127.0.0.1', 0, **options)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1]

    async def open(self, kind, port, host, number):
        self.log.append((kind, host, number))
        if self.hang & {kind, host}:
            await asyncio.Event().wait()
        if self.refuse & {kind, host}:
            raise ConnectionRefusedError
        return await asyncio.open_connection('127.0.0.1', port, limit=telegram_ws.LIMIT)

    async def exit(self, reader, writer):
        """A SOCKS5 proxy whose Internet consists of the web entry and plain data centers."""
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            await reader.readexactly((await reader.readexactly(2))[1])
            writer.write(b'\x05\x00')
            kind = (await reader.readexactly(4))[3]
            size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
            host, port = await reader.readexactly(size), int.from_bytes(await reader.readexactly(2), 'big')
            host = host.decode() if kind == 3 else str(ipaddress.ip_address(host))
            self.exits.append((host, port))
            writer.write(b'\x05\x00\x00\x01' + bytes(6))
            if not host.endswith('.web.telegram.org'):
                return await self.telegram.plain(reader, writer)
            inner = await asyncio.open_connection('127.0.0.1', self.web_port)

            async def pipe(source, target):
                with suppress(ConnectionError):
                    while data := await source.read(65536):
                        target.write(data)
                        await target.drain()
                target.close()

            await asyncio.gather(pipe(reader, inner[1]), pipe(inner[0], writer))
        writer.close()

    async def proxy(self, **options):
        options.setdefault('connect', lambda host, port: self.open('web', self.web_port, host, port))
        proxy = TelegramProxy(self.folder, ssl_context=self.client_tls, **options)
        real = proxy._open

        async def tcp(host, port):
            if host == '127.0.0.1':             # a SOCKS5 server or target of the test itself
                self.log.append(('local', host, port))
                return await real(host, port)
            return await self.open('direct', self.plain_port, host, port)

        proxy._open = tcp
        self.addAsyncCleanup(proxy.close)
        await proxy.start()
        await asyncio.sleep(.03)                # The clock of Windows moves in steps of 16 ms.
        return proxy

    async def raw(self, proxy):
        reader, writer = await asyncio.open_connection('127.0.0.1', proxy.port)
        self.addCleanup(writer.close)
        return reader, writer

    async def client(self, proxy, tag=PADDED, dc=2, first=b'\x11'):
        reader, writer = await self.raw(proxy)
        secret = bytes.fromhex(parse_qs(urlsplit(proxy.link()).query)['secret'][0])[1:]
        block, up, down = client_init(tag, dc, secret, first)
        writer.write(block)
        return reader, writer, up, down

    async def exchange(self, client, tag, *payloads):
        """Send all packets in one write and read as many answers."""
        reader, writer, up, down = client
        writer.write(up.update(b''.join(packet(tag, p) for p in payloads)))
        data, answers = b'', []
        async with asyncio.timeout(5):
            while len(answers) < len(payloads):
                chunk = await reader.read(65536)
                self.assertTrue(chunk, 'the proxy closed the connection')
                data += down.update(chunk)
                while found := first_packet(tag, data):
                    answers.append(found[0])
                    data = data[found[1]:]
        return answers

    async def ended(self, reader):
        async with asyncio.timeout(3):
            with suppress(ConnectionError):
                self.assertEqual(await reader.read(), b'')

    async def until(self, condition):
        async with asyncio.timeout(3):
            while not condition():
                await asyncio.sleep(0.005)

    async def test_packets_sent_together_arrive_whole_for_every_transport(self):
        proxy = await self.proxy()
        payloads = [os.urandom(size) for size in (40, 508, 200000, 4)]
        for tag in (ABRIDGED, INTERMEDIATE, PADDED):
            with self.subTest(tag):
                self.telegram.packets.clear()
                client = await self.client(proxy, tag, 4)
                self.assertEqual(await self.exchange(client, tag, *payloads), payloads)
                self.assertEqual(self.telegram.packets, payloads)
                self.assertEqual(self.telegram.starts[-1], (tag, 4))
        self.assertLessEqual(max(self.telegram.sizes), telegram_ws.CHUNK)
        self.assertEqual(proxy.state()['routes'], dict(web=3, direct=0, upstream=0))
        self.assertEqual(self.log, [('web', 'kws4.web.telegram.org', 443)] * 3)

    async def test_an_independent_mtproto_client_reaches_telegram_through_the_link(self):
        proxy = await self.proxy()
        link = urlsplit(proxy.link())
        query = parse_qs(link.query)
        self.assertEqual((link.scheme, link.netloc, query['server']), ('tg', 'proxy', ['127.0.0.1']))
        self.assertRegex(query['secret'][0], r'\Add[0-9a-f]{32}\Z')
        async with asyncio.timeout(5):
            result = await telegram_probe._exchange('127.0.0.1', int(query['port'][0]),
                                                    bytes.fromhex(query['secret'][0])[1:], {})
        self.assertEqual(result, 'response_received')

    async def test_data_center_selects_name_path_and_order(self):
        proxy = await self.proxy()
        cases = {1: ('kws1.', '/apiws'), 5: ('kws5.', '/apiws'), -2: ('kws2-1.', '/apiws'),
                 -4: ('kws4-1.', '/apiws'), 10002: ('kws2.', '/apiws_test'), -10003: ('kws3-1.', '/apiws_test')}
        for dc, (name, path) in cases.items():
            with self.subTest(dc):
                await self.exchange(await self.client(proxy, dc=dc), PADDED, b'ping')
                request = self.telegram.requests[-1]
                self.assertTrue(request.startswith(f'GET {path} HTTP/1.1\r\nHost: {name}web.telegram.org\r\n'))
                self.assertEqual(self.telegram.starts[-1], (PADDED, dc))
        self.log.clear()
        await self.exchange(await self.client(proxy, dc=203), PADDED, b'ping')
        self.assertEqual(self.log, [('direct', '91.105.192.100', 443)])
        self.log.clear()
        reader, *_ = await self.client(proxy, dc=9)
        await self.ended(reader)
        self.assertEqual((self.log, proxy.state()['last_error']), ([], 'unknown_data_center'))

    async def test_a_wrong_secret_or_another_protocol_opens_nothing(self):
        proxy = await self.proxy()
        for data in (client_init(PADDED, 2, bytes(16))[0], b'POST / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n' + b'x' * 64):
            reader, writer = await self.raw(proxy)
            writer.write(data)
            await self.ended(reader)
        self.assertEqual(self.log, [])
        self.assertEqual(proxy.state()['rejected'], 2)

    async def test_start_block_that_begins_like_socks_is_still_mtproto(self):
        proxy = await self.proxy()
        client = await self.client(proxy, first=b'\x05\x01\x00')
        self.assertEqual(await self.exchange(client, PADDED, b'data'), [b'data'])

    async def test_routes_are_tried_in_order_and_a_failed_one_rests(self):
        accounts, targets = [], []

        async def socks(reader, writer):
            greeting = await reader.readexactly(3)
            writer.write(b'\x05\x02')
            size = (await reader.readexactly(2))[1]
            user = await reader.readexactly(size)
            password = await reader.readexactly((await reader.readexactly(1))[0])
            accounts.append((greeting, user, password))
            writer.write(b'\x01\x00')
            request = await reader.readexactly(10)
            targets.append(request)
            writer.write(b'\x05\x00\x00\x03\x04name\x00\x00')
            await self.telegram.plain(reader, writer)

        port = await self.listen(socks)
        self.refuse = {'web', 'direct'}
        proxy = await self.proxy(upstream=f'socks5://user:p%40ss@127.0.0.1:{port}')
        self.assertEqual(await self.exchange(await self.client(proxy), PADDED, b'data'), [b'data'])
        self.assertEqual(self.log, [
            ('web', 'kws2.web.telegram.org', 443), ('web', 'kws2-1.web.telegram.org', 443),
            ('web', '149.154.167.220', 443), ('web', '149.154.167.99', 443),
            ('direct', '149.154.167.51', 443), ('local', '127.0.0.1', port)])
        self.assertEqual(accounts, [(b'\x05\x01\x02', b'user', b'p@ss')])
        self.assertEqual(targets, [b'\x05\x01\x00\x01' + bytes([149, 154, 167, 51]) + b'\x01\xbb'])
        self.log.clear()
        self.refuse = set()
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log, [('local', '127.0.0.1', port)])
        state = proxy.state()
        self.assertEqual((state['routes'], state['last_route'], state['last_error']),
                         (dict(web=0, direct=0, upstream=2), 'upstream', 'unreachable'))
        later = SimpleNamespace(monotonic=lambda: time.monotonic() + 31)
        with patch.object(telegram_ws, 'time', later):
            self.log.clear()
            await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log, [('web', 'kws2.web.telegram.org', 443)])

    async def test_a_silent_web_address_does_not_hold_up_the_next_one(self):
        self.hang = {'kws2.web.telegram.org'}
        with patch.object(telegram_ws, 'NEXT_AFTER', 0.1):
            proxy = await self.proxy()
            started = time.monotonic()
            await self.exchange(await self.client(proxy), PADDED, b'data')
            self.assertLess(time.monotonic() - started, telegram_ws.WEB_TIMEOUT / 2)
            hosts = [host for _, host, _ in self.log]
            self.assertEqual(hosts[:2], ['kws2.web.telegram.org', 'kws2-1.web.telegram.org'])
            self.assertEqual(proxy.state()['last_error'], 'timeout')
            # The next connection does not wait for the silent address again.
            self.log.clear()
            await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertNotIn('kws2.web.telegram.org', [host for _, host, _ in self.log])

    async def test_silent_routes_overlap_on_the_way_to_the_last_one(self):
        self.hang = {'web', 'direct'}
        port = await self.listen(self.exit)
        with patch.object(telegram_ws, 'NEXT_AFTER', 0.05):
            proxy = await self.proxy(upstream=f'socks5://127.0.0.1:{port}')
            self.assertEqual(await self.exchange(await self.client(proxy), PADDED, b'data'), [b'data'])
        self.assertEqual([kind for kind, *_ in self.log], ['web'] * 4 + ['direct', 'local'])
        self.assertEqual(self.exits, [('149.154.167.51', 443)])

    async def test_resting_routes_are_used_when_all_others_fail(self):
        proxy = await self.proxy()
        self.refuse = {'web'}
        await self.exchange(await self.client(proxy), PADDED, b'data')
        gate, real = asyncio.Event(), self.open

        async def slow(kind, *address):
            if kind == 'direct':
                self.log.append((kind, 'started'))
                await gate.wait()
            return await real(kind, *address)

        self.refuse, self.open = {'direct'}, slow   # another network, where only the web entry is open
        self.log.clear()
        with patch.object(telegram_ws, 'NEXT_AFTER', 0.01):
            client = await self.client(proxy)
            await self.until(lambda: self.log)
            await asyncio.sleep(0.1)            # a route that is only slow is not replaced by a failed one
            self.assertEqual(self.log, [('direct', 'started')])
        gate.set()
        self.assertEqual(await self.exchange(client, PADDED, b'data'), [b'data'])
        self.assertEqual(self.log[1:3], [('direct', '149.154.167.51', 443), ('web', 'kws2.web.telegram.org', 443)])
        self.assertEqual(await self.exchange(await self.client(proxy), PADDED, b'data'), [b'data'])

    async def test_one_outage_seen_by_many_connections_is_one_failure(self):
        gate, real, waiting = asyncio.Event(), self.open, []

        async def slow(kind, *address):
            if kind == 'web':
                waiting.append(address)
                await gate.wait()
            return await real(kind, *address)

        self.refuse, self.open = {'web'}, slow
        later = SimpleNamespace(monotonic=lambda: time.monotonic() + 31)
        with patch.object(telegram_ws, 'NEXT_AFTER', 60):
            proxy = await self.proxy()
            clients = [await self.client(proxy) for _ in range(6)]
            await self.until(lambda: len(waiting) == 6)
            gate.set()
            for client in clients:
                await self.exchange(client, PADDED, b'data')
            # After the first pause one connection tries the web entry, the others keep the working route.
            for item in (self.log, waiting, gate):
                item.clear()
            with patch.object(telegram_ws, 'time', later):
                first = await self.client(proxy)
                await self.until(lambda: waiting)
                await self.exchange(await self.client(proxy), PADDED, b'data')
                self.assertEqual(self.log, [('direct', '149.154.167.51', 443)])
                self.refuse = set()
                gate.set()
                await self.exchange(first, PADDED, b'data')
                await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log[1:], [('web', 'kws2.web.telegram.org', 443)] * 2)

    async def test_a_route_rests_longer_after_each_failure_in_a_row(self):
        self.refuse, tried = {'web'}, []
        proxy = await self.proxy()
        for offset in (0, 31, 62, 93, 154, 215):
            self.log.clear()
            with patch.object(telegram_ws, 'time', SimpleNamespace(monotonic=lambda: time.monotonic() + offset)):
                await self.exchange(await self.client(proxy), PADDED, b'data')
            tried.append(self.log[0][0] == 'web')
        self.assertEqual(tried, [True, True, False, True, False, True])

    async def test_a_web_entry_through_a_socks_proxy(self):
        port = await self.listen(self.exit)
        proxy = await self.proxy(connect=through_socks(f'socks5://127.0.0.1:{port}'))
        self.assertEqual(await self.exchange(await self.client(proxy), PADDED, b'data'), [b'data'])
        self.assertEqual((self.exits, self.log), ([('kws2.web.telegram.org', 443)], []))
        self.assertEqual(proxy.state()['last_route'], 'web')
        for url in (None, 'http://127.0.0.1:1'):
            with self.assertRaisesRegex(UnblockError, 'invalid_upstream'):
                through_socks(url)

        async def refusing(reader, writer):
            await reader.readexactly(3)
            writer.write(b'\x05\x00')
            await reader.readexactly(5)
            writer.write(b'\x05\x05\x00\x01' + bytes(6))
            await reader.read()
            writer.close()

        async def recorded(host, number):
            opened.append(await asyncio.open_connection(host, number))
            return opened[-1]

        opened = []
        for number, host in ((await self.listen(refusing), 'kws2.web.telegram.org'), (port, 'a' * 70 + '.org')):
            with self.assertRaises(ConnectionError):
                await through_socks(f'socks5://127.0.0.1:{number}')(host, 443)
            with self.assertRaises(ConnectionError):
                await telegram_ws._open_through(('127.0.0.1', number, b'', b''), host, 443, recorded)
        self.assertEqual([writer.transport.is_closing() for _, writer in opened], [True, True])

    async def test_a_new_way_to_the_web_entry_is_tried_at_once(self):
        proxy = await self.proxy()
        self.refuse = {'web'}
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(proxy.state()['last_route'], 'direct')
        port = await self.listen(self.exit)
        proxy.connect = through_socks(f'socks5://127.0.0.1:{port}')     # The failed routes would rest for 30 s.
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual((self.exits, proxy.state()['last_route']), ([('kws2.web.telegram.org', 443)], 'web'))
        self.log.clear()
        proxy.connect, self.refuse = None, {'kws2.web.telegram.org', 'kws2-1.web.telegram.org', *telegram_ws.PINNED[2]}
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual((len(self.exits), self.log[0]), (1, ('direct', 'kws2.web.telegram.org', 443)))

    async def test_an_attempt_on_the_old_way_says_nothing_about_the_new_one(self):
        # Telegram dials all the time, so some attempts are always in progress when the bypass starts.
        gate, real = asyncio.Event(), self.open

        async def slow(kind, *address):
            if kind == 'direct':
                self.log.append((kind, 'started'))
                await gate.wait()
            return await real(kind, *address)

        self.refuse, self.open = {'web'}, slow
        proxy = await self.proxy()
        old = await self.client(proxy)
        await self.until(lambda: ('direct', 'started') in self.log)
        proxy.connect = through_socks(f'socks5://127.0.0.1:{await self.listen(self.exit)}')
        gate.set()
        await self.exchange(old, PADDED, b'data')
        self.assertEqual((self.exits, proxy.state()['last_route']), ([], 'direct'))
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual((self.exits, proxy.state()['last_route']), ([('kws2.web.telegram.org', 443)], 'web'))

    async def test_an_upstream_that_is_this_proxy_is_refused(self):
        proxy = await self.proxy()
        for host in ('127.0.0.1', 'localhost', 'LOCALHOST.', '0.0.0.0', '[::ffff:127.0.0.1]'):
            with self.subTest(host), self.assertRaisesRegex(UnblockError, 'invalid_upstream'):
                proxy.upstream = f'socks5://{host}:{proxy.port}'
        self.assertFalse(proxy.upstream)
        for other in (f'socks5://127.0.0.1:{proxy.port % 65535 + 1}', f'socks5://192.0.2.1:{proxy.port}'):
            proxy.upstream = other
        # A name is recognized by its connection. One is enough, and then the route rests.
        self.refuse, port = {'web', 'direct'}, proxy.port
        real = telegram_ws._open

        async def lookup(host, number):
            self.log.append((host, number))
            if host == 'my-computer.example':
                return await real('127.0.0.1', number)
            raise ConnectionRefusedError

        proxy._open, proxy.upstream = lookup, f'socks5://my-computer.example:{port}'
        before = proxy.state()['total']
        await self.ended((await self.client(proxy))[0])
        await self.until(lambda: not proxy.state()['active'])
        self.assertEqual(self.log.count(('my-computer.example', port)), 1)
        self.assertLessEqual(proxy.state()['total'] - before, 2)
        await proxy.close()
        # The port of the last start is remembered. It must not be taken from an upstream that is off now.
        again = TelegramProxy(self.folder, ssl_context=self.client_tls, upstream=f'socks5://127.0.0.1:{port}')
        self.addAsyncCleanup(again.close)
        with self.assertRaisesRegex(UnblockError, 'invalid_upstream'):
            await again.start(port)
        self.assertNotEqual(await again.start(), port)

    async def test_an_upstream_at_an_address_of_this_computer(self):
        # Listening everywhere, the proxy is reached by each address of the computer.
        open_ = TelegramProxy(self.folder, ssl_context=self.client_tls, host='0.0.0.0')
        for host, own in (('127.0.0.1', True), ('::1', True), ('0.0.0.0', True), ('192.0.2.1', False)):
            self.assertIs(open_._own(host, 5, 5), own, host)
        near = TelegramProxy(self.folder, ssl_context=self.client_tls, host='192.0.2.1')
        for host, own in (('127.0.0.1', False), ('localhost', False), ('192.0.2.1', True)):
            self.assertIs(near._own(host, 5, 5), own, host)

    async def test_without_dns_a_known_address_serves_the_right_name(self):
        self.refuse = {'kws2.web.telegram.org', 'kws2-1.web.telegram.org'}
        proxy = await self.proxy()
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log[-1], ('web', '149.154.167.220', 443))
        self.assertIn('\r\nHost: kws2.web.telegram.org\r\n', self.telegram.requests[-1])
        self.assertEqual(proxy.state()['last_route'], 'web')

    async def test_messages_with_different_web_addresses_blocked_at_each_data_center(self):
        self.refuse = {'direct', 'kws1.web.telegram.org', 'kws2.web.telegram.org', 'kws2-1.web.telegram.org',
                       '149.154.167.220', 'kws3.web.telegram.org', 'kws3-1.web.telegram.org', '149.154.174.100'}
        proxy = await self.proxy()
        # Refusals are immediate. Keep the result independent of the TLS handshake time.
        with patch.object(telegram_ws, 'NEXT_AFTER', None):
            for dc, address, name in ((1, 'kws1-1.web.telegram.org', 'kws1-1.web.telegram.org'),
                                      (2, '149.154.167.99', 'kws2.web.telegram.org'),
                                      (4, 'kws4.web.telegram.org', 'kws4.web.telegram.org')):
                with self.subTest(dc=dc):
                    client = await self.client(proxy, dc=dc)
                    messages = [b'ping', b'pong', b'next']
                    self.assertEqual(await self.exchange(client, PADDED, *messages), messages)
                    self.assertEqual(self.log[-1], ('web', address, 443))
                    self.assertIn(f'\r\nHost: {name}\r\n', self.telegram.requests[-1])
                    self.assertEqual(await self.exchange(client, PADDED, b'more'), [b'more'])
            reader, *_ = await self.client(proxy, dc=3)
            await self.ended(reader)
            self.assertEqual(proxy.state()['failed'], 1)
            self.refuse.remove('149.154.174.100')
            self.assertEqual(await self.exchange(await self.client(proxy, dc=3), PADDED, b'back'), [b'back'])
            self.assertEqual(self.log[-1], ('web', '149.154.174.100', 443))
            self.assertEqual(proxy.state()['routes'], dict(web=4, direct=0, upstream=0))

    async def test_a_web_entry_with_another_certificate_is_never_used(self):
        self.web_port = await self.listen(self.telegram.web, ssl=self.wrong_tls)
        proxy = await self.proxy()
        self.assertEqual(await self.exchange(await self.client(proxy), PADDED, b'data'), [b'data'])
        self.assertEqual(self.telegram.requests, [])
        state = proxy.state()
        self.assertEqual((state['last_route'], state['last_error']), ('direct', 'certificate_invalid'))

    async def test_a_route_that_connects_but_never_answers_is_left_for_the_next(self):
        self.refuse, self.telegram.silent = {'web'}, True
        with patch.object(telegram_ws, 'SILENT_AFTER', 0):
            proxy = await self.proxy()
            reader, writer, up, _ = await self.client(proxy)
            writer.write(up.update(packet(PADDED, b'data')))
            await self.until(lambda: proxy.state()['sent'])
            writer.close()
            await self.until(lambda: not proxy.state()['active'])
        self.assertEqual(proxy.state()['last_error'], 'no_answer')
        self.refuse, self.telegram.silent = set(), False
        self.log.clear()
        # Every route has failed now, so all of them are tried again in the normal order.
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log, [('web', 'kws2.web.telegram.org', 443)])

    async def test_a_dead_network_blames_no_route(self):
        self.refuse = {'web', 'direct'}
        proxy = await self.proxy()
        reader, *_ = await self.client(proxy)
        await self.ended(reader)
        self.assertEqual((proxy.state()['failed'], proxy.state()['last_error']), (1, 'unreachable'))
        self.refuse = set()
        self.log.clear()
        await self.exchange(await self.client(proxy), PADDED, b'data')
        self.assertEqual(self.log, [('web', 'kws2.web.telegram.org', 443)])

    async def socks(self, proxy, request, greeting=b'\x05\x02\x00\x02'):
        reader, writer = await self.raw(proxy)
        writer.write(greeting)
        self.assertEqual(await reader.readexactly(2), b'\x05\x00')
        writer.write(request)
        reply = await reader.readexactly(10)
        return reply[1], reader, writer

    async def test_socks_client_for_a_data_center_address_uses_the_web_entry(self):
        proxy = await self.proxy()
        for dc, address, name in ((4, '149.154.167.91', 'kws4.'), (-4, '149.154.166.120', 'kws4-1.'),
                                  (1234, '149.154.167.91', 'kws4.'), (2, '95.161.76.100', 'kws2.')):
            with self.subTest(dc):
                request = b'\x05\x01\x00\x01' + bytes(map(int, address.split('.'))) + b'\x01\xbb'
                code, reader, writer = await self.socks(proxy, request)
                self.assertEqual(code, 0)
                block, up, down = client_init(INTERMEDIATE, dc)
                writer.write(block)
                answers = await self.exchange((reader, writer, up, down), INTERMEDIATE, b'data', b'more')
                self.assertEqual(answers, [b'data', b'more'])
                self.assertEqual(self.log[-1], ('web', f'{name}web.telegram.org', 443))

    async def test_socks_passes_other_traffic_unchanged_with_half_close(self):
        async def target(reader, writer):
            data = await reader.read()
            writer.write(data[::-1])
            await writer.drain()
            writer.close()

        port = await self.listen(target)
        proxy = await self.proxy()
        name = b'\x05\x01\x00\x03\x09127.0.0.1' + struct.pack('>H', port)
        code, reader, writer = await self.socks(proxy, name)
        self.assertEqual(code, 0)
        data = os.urandom(300000)
        writer.write(data)
        writer.write_eof()
        self.assertEqual(await reader.read(), data[::-1])
        self.assertNotIn('web', [kind for kind, *_ in self.log])

    async def test_the_end_of_a_transfer_reaches_slow_readers(self):
        proxy, inside, gate = await self.proxy(), {}, asyncio.Event()
        result = asyncio.get_running_loop().create_future()

        async def fill(writer, count, side):
            """Send until the proxy itself has to hold a part of the data, then end the stream."""
            total = 0
            while side not in inside or not inside[side].transport.get_write_buffer_size():
                total += 20000
                writer.write(bytes(20000))
                await self.until(lambda: proxy.state()[count] >= total)
            writer.write_eof()
            return total

        async def target(reader, writer):
            total = await fill(writer, 'received', 'client')
            await gate.wait()
            result.set_result((total, len(await reader.read())))
            writer.close()

        async def serve(source, writer, real=proxy._serve):
            inside['client'] = writer
            await real(source, writer)

        async def dial(host, port, real=proxy._open):
            streams = await real(host, port)
            inside['target'] = streams[1]
            return streams

        proxy._serve, proxy._open = serve, dial
        address = b'\x7f\0\0\1' + struct.pack('>H', await self.listen(target))
        _, reader, writer = await self.socks(proxy, b'\x05\x01\x00\x01' + address)
        writer.transport.pause_reading()
        sent = await fill(writer, 'sent', 'target')
        await asyncio.sleep(0.1)                # both directions have ended, their last bytes have not left
        gate.set()
        async with asyncio.timeout(5):
            total, received = await result
            self.assertEqual(received, sent)
            await asyncio.sleep(0.05)
            writer.transport.resume_reading()
            self.assertEqual(len(await reader.read()), total)

    async def test_plain_http_to_a_telegram_address_is_not_wrapped(self):
        async def page(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            writer.close()

        self.plain_port = await self.listen(page)
        proxy = await self.proxy()
        code, reader, writer = await self.socks(proxy, b'\x05\x01\x00\x01' + bytes([149, 154, 167, 51]) + b'\x00\x50')
        writer.write(b'POST /api HTTP/1.1\r\nHost: 149.154.167.51\r\nContent-Length: 0\r\n\r\n')
        async with asyncio.timeout(5):          # the end of the answer is passed on without the relay's linger
            self.assertEqual(await reader.read(), b'HTTP/1.1 200 OK\r\n\r\n')
        self.assertEqual(self.log, [('direct', '149.154.167.51', 80)])

    async def test_socks_refusals(self):
        proxy = await self.proxy()
        self.refuse = {'direct'}
        code, reader, _ = await self.socks(proxy, b'\x05\x01\x00\x01\x08\x08\x08\x08\x00\x50')
        self.assertEqual(code, 5)
        await self.ended(reader)
        code, reader, _ = await self.socks(proxy, b'\x05\x03\x00\x01\x08\x08\x08\x08\x00\x50')
        self.assertEqual(code, 7)
        reader, writer = await self.raw(proxy)
        writer.write(b'\x05\x01\x02')
        self.assertEqual(await reader.read(), b'\x05\xff')

    async def test_socks_is_not_offered_outside_loopback(self):
        proxy = TelegramProxy(self.folder, host='0.0.0.0', ssl_context=self.client_tls)
        proxy.host = '127.0.0.1'                # the test itself must not listen on the network
        self.addAsyncCleanup(proxy.close)
        await proxy.start()
        reader, writer = await self.raw(proxy)
        writer.write(b'\x05\x01\x00' + b'\x05\x01\x00\x01\x08\x08\x08\x08\x00\x50' + bytes(64))
        await self.ended(reader)
        self.assertEqual(proxy.state()['rejected'], 1)
        with self.assertRaisesRegex(UnblockError, 'socks_local_only'):
            proxy.socks_link()
        proxy.host = '0.0.0.0'
        with self.assertRaisesRegex(UnblockError, 'link_address_required'):
            proxy.link()
        self.assertIn('server=192.168.1.5&', proxy.link('192.168.1.5'))

    async def test_close_ends_dialing_and_a_client_that_does_not_read(self):
        proxy = await self.proxy()
        busy = await self.client(proxy)
        await self.exchange(busy, PADDED, b'data')
        total, before = 16 * 1000000, -1
        for _ in range(16):                     # the test reads none of the answers
            busy[1].write(busy[2].update(packet(PADDED, bytes(1000000))))
        while proxy.state()['received'] != before:
            before = proxy.state()['received']
            await asyncio.sleep(0.1)
        self.assertGreater(before, 4)
        self.assertLess(before, total / 2, 'the proxy keeps data that the client does not read')
        self.hang = {'web'}
        waiting, *_ = await self.client(proxy)
        await self.until(lambda: len(self.log) == 2)
        async with asyncio.timeout(2):
            await proxy.close()
        await self.ended(waiting)
        self.assertEqual((proxy.state()['active'], proxy.state()['running']), (0, False))
        names = [task.get_coro().__qualname__ for task in asyncio.all_tasks()]
        self.assertFalse([name for name in names if 'TelegramProxy' in name], names)
        with self.assertRaises(OSError):
            await asyncio.open_connection('127.0.0.1', proxy.port)
        self.hang = set()
        await proxy.start()
        await self.exchange(await self.client(proxy), PADDED, b'data')

    async def finished(self, proxy):
        """A client that sent everything, reads nothing, and whose answer fills the buffers."""
        async def target(reader, writer):
            with suppress(ConnectionError):
                writer.write(bytes(8000000))
                await writer.drain()
            writer.close()

        port = await self.listen(target)
        _, reader, writer = await self.socks(proxy, b'\x05\x01\x00\x01\x7f\0\0\1' + struct.pack('>H', port))
        writer.transport.pause_reading()
        writer.write_eof()
        return reader, writer

    async def test_close_does_not_wait_for_a_client_with_unread_data(self):
        with patch.object(telegram_ws, 'LINGER', 0.1):
            proxy = await self.proxy()
            _, writer = await self.finished(proxy)
            before = -1
            while proxy.state()['received'] != before:
                before = proxy.state()['received']
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.15)           # the relay is over, its data still waits for the client
            try:
                async with asyncio.timeout(3):
                    await proxy.close()
            finally:
                writer.transport.abort()

    async def test_a_client_that_stopped_reading_does_not_keep_its_socket(self):
        with patch.object(telegram_ws, 'LINGER', 0.1):
            proxy = await self.proxy()
            reader, writer = await self.finished(proxy)
            await self.until(lambda: not proxy.state()['active'])
        writer.transport.resume_reading()
        async with asyncio.timeout(3):
            self.assertLess(len(await reader.read()), 8000000)

    async def test_close_during_a_start_and_two_starts_leave_no_listener(self):
        proxy = TelegramProxy(self.folder, ssl_context=self.client_tls)
        starting = asyncio.create_task(proxy.start())
        await asyncio.sleep(0)
        await proxy.close()
        port = await starting
        self.assertFalse(proxy.state()['running'])
        with self.assertRaises(OSError):
            await asyncio.open_connection('127.0.0.1', port)
        self.addAsyncCleanup(proxy.close)
        first, second = await asyncio.gather(proxy.start(), proxy.start(), return_exceptions=True)
        self.assertEqual((first, str(second)), (proxy.port, 'already_running'))

    async def test_close_drops_a_new_connection_while_a_slower_one_is_ending(self):
        opened = []

        async def connect(host, port):
            if host == 'kws2.web.telegram.org':
                try:
                    await asyncio.Event().wait()
                finally:
                    await asyncio.sleep(0.2)    # it needs a moment to end
            streams = await asyncio.open_connection('127.0.0.1', self.web_port, limit=telegram_ws.LIMIT)
            opened.append(streams[1])
            return streams

        with patch.object(telegram_ws, 'NEXT_AFTER', 0.02):
            proxy = await self.proxy(connect=connect)
            await self.client(proxy)
            await self.until(lambda: self.telegram.requests)
            await asyncio.sleep(0.02)
            await proxy.close()
        await self.until(lambda: opened and all(writer.transport.is_closing() for writer in opened))

    async def test_connection_limit(self):
        proxy = await self.proxy()
        with patch.object(telegram_ws, 'MAX_CLIENTS', 1):
            await self.exchange(await self.client(proxy), PADDED, b'data')
            reader, *_ = await self.client(proxy)
            await self.ended(reader)
        self.assertEqual((proxy.state()['active'], proxy.state()['rejected']), (1, 1))

    async def test_secret_and_port_survive_a_restart_in_a_private_file(self):
        proxy = await self.proxy()
        link, path = proxy.link(), self.folder / 'telegram-proxy.json'
        await proxy.close()
        with self.assertRaisesRegex(UnblockError, 'not_running'):
            proxy.link()
        self.assertEqual([item.name for item in self.folder.iterdir()], [path.name])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            path.chmod(0o644)
        again = await self.proxy()
        self.assertEqual(again.link(), link)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        again.renew()
        self.assertNotEqual(again.link(), link)
        self.assertEqual(json.loads(path.read_text())['secret'], again.link()[-32:])
        await self.exchange(await self.client(again), PADDED, b'data')

    async def test_damaged_settings_are_replaced_and_a_taken_port_is_reported(self):
        self.folder.mkdir()
        path = self.folder / 'telegram-proxy.json'
        for text in ('', '[]', '{"secret": "00", "port": 1}', '{"secret": "zz", "port": "x"}', '\udcff'):
            path.write_bytes(text.encode('utf-8', 'surrogateescape'))
            proxy = await self.proxy()
            self.assertEqual(len(json.loads(path.read_text())['secret']), 32)
            await proxy.close()
        proxy = await self.proxy()
        with self.assertRaisesRegex(UnblockError, 'already_running'):
            await proxy.start()
        other = TelegramProxy(self.folder / 'other', ssl_context=self.client_tls)
        with self.assertRaisesRegex(UnblockError, 'port_unavailable'):
            await other.start(proxy.port)
        # The remembered port is only a preference: with it taken, another one is used.
        second = TelegramProxy(self.folder, ssl_context=self.client_tls)
        self.addAsyncCleanup(second.close)
        self.assertNotEqual(await second.start(), proxy.port)

    async def test_secrets_stay_out_of_state_repr_and_errors(self):
        proxy = await self.proxy(upstream='socks5://person:hunter2@127.0.0.1:1')
        await self.exchange(await self.client(proxy), PADDED, b'data')
        text = repr(proxy) + repr(proxy.state()) + repr(proxy.upstream) + repr(accept_init(client_init(PADDED, 2)[0]))
        for value in (proxy.link()[-32:], 'hunter2', 'person'):
            self.assertNotIn(value, text)
        for url in ('http://a:1', 'socks5://u:hunter2@host', 'socks5://host:99999', 'socks5://h:1/path', 5):
            with self.subTest(url), self.assertRaises(UnblockError) as caught:
                parse_upstream(url)
            self.assertEqual((str(caught.exception), caught.exception.detail), ('invalid_upstream', None))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA'), 'needs an installed core')
class CoreTest(ProxyTest):
    """The pinned Mihomo on both sides of the proxy, with local servers behind it."""

    async def core(self, telegram_port, exit_port):
        """Mihomo sends the user `app` to the Telegram proxy and the user `way` to the exit."""
        from proxy_workbench.vpn.distribution import resolve_pinned
        with socket.socket() as free:
            free.bind(('127.0.0.1', 0))
            port = free.getsockname()[1]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / 'config.json'
        config.write_text(json.dumps({
            'mixed-port': port, 'bind-address': '127.0.0.1', 'mode': 'rule', 'log-level': 'silent',
            'authentication': ['app:first', 'way:p@ss'],
            'proxies': [{'name': 'telegram', 'type': 'socks5', 'server': '127.0.0.1', 'port': telegram_port},
                        {'name': 'exit', 'type': 'socks5', 'server': '127.0.0.1', 'port': exit_port}],
            'rules': ['IN-USER,app,telegram', 'IN-USER,way,exit', 'MATCH,REJECT']}))
        process = subprocess.Popen([str(resolve_pinned(Path(os.environ['PROXY_WORKBENCH_TEST_CORE_DATA']))[0]),
                                    '-d', folder.name, '-f', str(config)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        ready = through_socks(f'socks5://way:p%40ss@127.0.0.1:{port}')
        async with asyncio.timeout(15):
            while not self.exits:               # a core that is still starting drops the connections it accepts
                with suppress(OSError):
                    _, writer = await ready('192.0.2.1', 443)
                    self.addCleanup(writer.close)
                await asyncio.sleep(0.05)
        self.exits.clear()
        return port

    async def test_core_before_and_behind_the_proxy(self):
        proxy = await self.proxy()
        port = await self.core(proxy.port, await self.listen(self.exit))
        way = f'socks5://way:p%40ss@127.0.0.1:{port}'
        payloads = [os.urandom(size) for size in (40, 200000, 4)]

        async def through_core():
            reader, writer = await through_socks(f'socks5://app:first@127.0.0.1:{port}')('149.154.167.91', 443)
            self.addCleanup(writer.close)
            block, up, down = client_init(PADDED, 4)
            writer.write(block)
            self.assertEqual(await self.exchange((reader, writer, up, down), PADDED, *payloads), payloads)
            return proxy.state()['last_route']

        self.assertEqual((await through_core(), self.exits), ('web', []))
        proxy._connect = through_socks(way)
        self.assertEqual((await through_core(), self.exits), ('web', [('kws4.web.telegram.org', 443)]))
        self.assertIn('\r\nHost: kws4.web.telegram.org\r\n', self.telegram.requests[-1])
        self.exits.clear()
        proxy._connect = lambda host, port: self.open('web', self.web_port, host, port)
        self.refuse, proxy.upstream = {'web', 'direct'}, way
        self.assertEqual((await through_core(), self.exits), ('upstream', [('149.154.167.91', 443)]))
        proxy.upstream = way.replace('p%40ss', 'wrong')
        with self.assertRaises((AssertionError, ConnectionError)):
            await through_core()
        self.assertEqual(len(self.exits), 1)


for _name in [name for name in vars(ProxyTest) if name.startswith('test_')]:
    setattr(CoreTest, _name, None)              # only its own test runs with the core


if __name__ == '__main__':
    unittest.main()
