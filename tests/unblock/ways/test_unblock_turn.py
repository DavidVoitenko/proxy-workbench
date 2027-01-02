"""STUN vectors and the TURN relay against a small TURN server on 127.0.0.1."""
from __future__ import annotations

import asyncio
import base64
from collections import Counter
from dataclasses import replace
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
import httpx

from proxy_workbench.unblock.ways import stun, turn_relay
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.ways.turn_relay import Relay, Settings, Timers


# Short pauses, long deadlines: a busy computer must not look like a dead server.
FAST = Timers(rto=0.04, probe=3, farewell=3, doubt=0.04, backoff=(0.02, 0.1), busy=0.15, refused=0.15)
USER, PASSWORD, REALM = 'caller', 'correct horse', b'calls.test'
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')     # a data folder with the verified Mihomo


def packed(text):
    return bytes.fromhex(text)


# RFC 5769 sections 2.1 to 2.4 and RFC 8489 appendix B.1.
HEAD = '2112a442 b7e7a701 bc34d686 fa87dfae'
REQUEST = packed('00010058' + HEAD + '''80220010 5354554e 20746573 7420636c 69656e74 00240004 6e0001ff
    80290008 932ff9b1 51263b36 00060009 6576746a 3a683676 59202020 00080014 9aeaa70c bfd8cb56 781ef2b5
    b2d3f249 c1b571a2 80280004 e57a3bcf''')
RESPONSE4 = packed('0101003c' + HEAD + '''8022000b 74657374 20766563 746f7220 00200008 0001a147 e112a643
    00080014 2b91f599 fd9e90c3 8c7489f9 2af9ba53 f06be7d7 80280004 c07d4c96''')
RESPONSE6 = packed('01010048' + HEAD + '''8022000b 74657374 20766563 746f7220 00200014 0002a147 0113a9fa
    a5d3f179 bc25f4b5 bed2b9d9 00080014 a382954e 4be67bf1 1784c97c 8292c275 bfe3ed41 80280004 c8fb0b4c''')
LONG_TERM = packed('''00010060 2112a442 78ad3433 c6ad72c0 29da412e 00060012 e3839ee3 8388e383 aae38383
    e382afe3 82b90000 0015001c 662f2f34 39396b39 35346436 4f4c3334 6f4c3946 53547679 36347341
    0014000b 6578616d 706c652e 6f726700 00080014 f6702465 6dd64a3e 02b8e071 2e85c9a2 8ca89666''')
LONG_TERM_SHA256 = packed('''0001009c 2112a442 78ad3433 c6ad72c0 29da412e 001e0020 4a3cf38f ef6992bd a952c678
    0417da0f 24819415 569e60b2 05c46e41 407f1704 00150029 6f624d61 744a6f73 32414141 43662f2f 3439396b
    39353464 364f4c33 346f4c39 46535476 79363473 41000000 0014000b 6578616d 706c652e 6f726700
    001c0020 e4686c8f 0edeb590 13e07090 010a93ef ccbccc54 4c0a45d9 f830aa6d 6f735a01''')
SHORT_KEY = b'VOkJxbRl1RmTxUk/WvJxBt'
MATRIX = '\u30de\u30c8\u30ea\u30c3\u30af\u30b9'


class MessageTests(unittest.TestCase):
    def test_rfc_5769_messages_verify_and_break(self):
        for raw in (REQUEST, RESPONSE4, RESPONSE6):
            message = stun.decode(raw)
            self.assertIs(stun.verify(message, SHORT_KEY), True)
            self.assertIs(stun.verify(message, SHORT_KEY + b'x'), False)
            self.assertIsNone(stun.verify(message, SHORT_KEY, require_sha256=True))
            for position in (9, 25, 40, len(raw) - 1):          # any changed byte breaks FINGERPRINT
                changed = bytearray(raw)
                changed[position] ^= 1
                with self.assertRaises(stun.StunError):
                    stun.decode(changed)
        self.assertEqual(stun.decode(REQUEST).get(stun.ATTR_USERNAME), b'evtj:h6vY')
        self.assertNotIn('evtj', repr(stun.decode(REQUEST)))
        for raw, expected in ((RESPONSE4, ('192.0.2.1', 32853)),
                              (RESPONSE6, ('2001:db8:1234:5678:11:2233:4455:6677', 32853))):
            message = stun.decode(raw)
            value = message.get(stun.ATTR_MAPPED_ADDRESS)
            self.assertEqual(stun.decode_address(value, message.transaction), expected)
            self.assertEqual(stun.encode_address(*expected, message.transaction), value)

    def test_long_term_request_is_rebuilt_byte_for_byte(self):
        realm, nonce = b'example.org', b'f//499k954d6OL34oL9FSTvy64sA'
        key = stun.long_term_key(MATRIX, realm, 'TheMatrIX')
        built = stun.encode(stun.BINDING, stun.REQUEST,
                            [(stun.ATTR_USERNAME, MATRIX.encode()), (stun.ATTR_NONCE, nonce), (stun.ATTR_REALM, realm)],
                            transaction=LONG_TERM[8:20], key=key)
        self.assertEqual(built, LONG_TERM)
        self.assertIs(stun.verify(stun.decode(LONG_TERM), key), True)
        self.assertEqual(stun.long_term_key('user', b'realm', 'pass').hex(), '8493fbc53ba582fb4c044c456bdc40eb')

    def test_rfc_8489_sha256_request_with_a_user_hash(self):
        # The published header says 0x9c, the size with the 20-byte header itself, and its HMAC
        # covers that number. The rest is compared byte for byte and the HMAC with that length.
        realm, vector = b'example.org', LONG_TERM_SHA256
        key = stun.long_term_key(MATRIX, realm, 'TheMatrIX', stun.SHA256)
        self.assertEqual(hmac.new(key, vector[:120], 'sha256').digest(), vector[124:])
        built = stun.encode(stun.BINDING, stun.REQUEST,
                            [(stun.ATTR_USERHASH, stun.user_hash(MATRIX, realm)),
                             (stun.ATTR_NONCE, b'obMatJos2AAACf//499k954d6OL34oL9FSTvy64sA'), (stun.ATTR_REALM, realm)],
                            transaction=vector[8:20], key=key, sha256=True)
        self.assertEqual(built[:124], vector[:2] + b'\x00\x88' + vector[4:124])
        self.assertEqual(built[124:], hmac.new(key, built[:120], 'sha256').digest())
        self.assertIs(stun.verify(stun.decode(built), key, require_sha256=True), True)

    def test_message_types_of_rfc_8656(self):
        table = {(stun.ALLOCATE, stun.REQUEST): 0x0003, (stun.ALLOCATE, stun.SUCCESS): 0x0103,
                 (stun.ALLOCATE, stun.ERROR): 0x0113, (stun.REFRESH, stun.REQUEST): 0x0004,
                 (stun.SEND, stun.INDICATION): 0x0016, (stun.DATA, stun.INDICATION): 0x0017,
                 (stun.CREATE_PERMISSION, stun.SUCCESS): 0x0108, (stun.CHANNEL_BIND, stun.REQUEST): 0x0009}
        for pair, value in table.items():
            self.assertEqual(stun.message_type(*pair), value)
            self.assertEqual(stun.split_type(value), pair)
        for method in (0x080, 0xABC, 0xFFF):                    # all twelve method bits survive
            self.assertEqual(stun.split_type(stun.message_type(method, stun.ERROR)), (method, stun.ERROR))

    def test_attributes_after_the_signature_are_ignored(self):
        key = b'k' * 16
        raw = stun.encode(stun.REFRESH, stun.SUCCESS, [(stun.ATTR_LIFETIME, b'\0\0\x02\x58')], key=key)
        extra = struct.pack('!HHI', stun.ATTR_LIFETIME, 4, 1) + struct.pack('!HHI', 0x000C, 4, 7)
        raw = raw[:2] + struct.pack('!H', len(raw) - 20 + len(extra)) + raw[4:] + extra
        message = stun.decode(raw)
        self.assertIs(stun.verify(message, key), True)
        self.assertEqual(stun.number(message, stun.ATTR_LIFETIME), 600)
        self.assertIsNone(message.get(stun.ATTR_CHANNEL_NUMBER))

    def test_malformed_messages_are_refused(self):
        overrun = bytearray(LONG_TERM)
        overrun[22:24] = b'\xff\xff'
        for raw in (b'', REQUEST[:19], REQUEST[:-4], REQUEST + b'\0\0\0\0', b'\x40' + REQUEST[1:],
                    REQUEST[:4] + b'\0\0\0\0' + REQUEST[8:], overrun):
            with self.assertRaises(stun.StunError):
                stun.decode(raw)

    def test_channel_data_alignment(self):
        self.assertEqual(stun.channel_data(0x4000, b'abcde'), b'\x40\x00\x00\x05abcde')
        self.assertEqual(stun.channel_data(0x4000, b'abcde', stream=True), b'\x40\x00\x00\x05abcde\0\0\0')
        self.assertEqual(stun.channel_data(0x4000, b'abcd', stream=True), b'\x40\x00\x00\x04abcd')
        self.assertEqual(stun.split_channel_data(b'\x40\x00\x00\x05abcde\0\0\0'), (0x4000, b'abcde'))
        with self.assertRaises(stun.StunError):
            stun.split_channel_data(b'\x40\x00\x00\x05abcd')

    def test_a_stream_is_cut_at_any_boundary(self):
        frames = [REQUEST, stun.channel_data(0x4000, b'x', stream=True), stun.channel_data(0x4FFF, b'', stream=True),
                  RESPONSE6, stun.channel_data(0x4001, bytes(range(255)), stream=True)]
        joined = b''.join(frames)
        for step in (1, 3, 7, len(joined)):
            deframer, seen = stun.Deframer(), []
            for position in range(0, len(joined), step):
                seen += deframer.feed(joined[position:position + step])
            self.assertEqual(seen, frames)
        with self.assertRaises(stun.StunError):
            stun.Deframer().feed(b'\x50\x00\x00\x00')

    def test_challenge_rules(self):
        def challenge(*attributes):
            return stun.decode(stun.encode(stun.ALLOCATE, stun.ERROR, [(stun.ATTR_REALM, REALM), *attributes]))

        both = packed('00020000 00010000')
        cookie = b'obMatJos2' + base64.b64encode(b'\xc0\0\0')
        auth = stun.LongTerm.answer(challenge((stun.ATTR_NONCE, cookie + b'n'), (stun.ATTR_PASSWORD_ALGORITHMS, both)),
                                    USER, PASSWORD)
        self.assertEqual((auth.algorithm, auth.sha256, auth.anonymous), (stun.SHA256, True, True))
        sent = dict(auth.attributes())
        self.assertEqual(sent[stun.ATTR_PASSWORD_ALGORITHMS], both)
        self.assertEqual(sent[stun.ATTR_PASSWORD_ALGORITHM], packed('00020000'))
        self.assertNotIn(stun.ATTR_USERNAME, sent)
        unknown = [(stun.ATTR_NONCE, b'n'), (stun.ATTR_PASSWORD_ALGORITHMS, packed('00090000'))]
        for attributes, reason in (([(stun.ATTR_NONCE, cookie)], 'downgrade'), ([], 'invalid_challenge'),
                                   (unknown, 'unsupported_algorithm'),
                                   ([(stun.ATTR_NONCE, b'n' * 764)], 'invalid_challenge')):
            with self.assertRaisesRegex(stun.StunError, reason):
                stun.LongTerm.answer(challenge(*attributes), USER, PASSWORD)
        stun.LongTerm.answer(challenge((stun.ATTR_NONCE, b'n' * 763)), USER, PASSWORD)
        with self.assertRaisesRegex(stun.StunError, 'message_too_long'):        # with the signature, not before it
            stun.encode(stun.REFRESH, stun.REQUEST, [(stun.ATTR_NONCE, bytes(65520))], key=b'k')

    def test_network_errors_of_windows_have_no_errno(self):
        link, unreachable = mock.Mock(), OSError(22, 'WSARecv')
        unreachable.winerror = 1231
        for error, calls in ((OSError(errno.EMSGSIZE, 'long'), 0), (unreachable, 1), (ConnectionResetError(), 2)):
            stun._Datagram(link).error_received(error)
            self.assertEqual(link.trouble.call_count, calls)


class MiniTurn:
    """Enough of a TURN server to refuse everything RFC 8489 and RFC 8656 forbid."""

    secret, lifetime, permission, quota, channels, sha256 = None, 600, 300, 100, True, False
    listed = True                       # PASSWORD-ALGORITHMS of a sha256 server arrive
    forbidden = silent = unsigned = False       # unsigned: success answers without integrity
    lose = mismatch = 0                 # datagrams to drop, 437 answers to give first
    redirect, stale = None, 438         # (host, port, signed), the code for an old nonce

    def __init__(self, **options):
        assert all(hasattr(MiniTurn, name) for name in options)
        self.__dict__.update(options)
        self.allocations, self.clients, self.log, self.raw = {}, {}, [], []

    def client(self, key, write, stream):
        """The server side of one 5-tuple."""
        nonce = (b'obMatJos2' + base64.b64encode(b'\x80\0\0') if self.sha256 else b'') + os.urandom(8).hex().encode()
        return self.clients.setdefault(key, SimpleNamespace(
            key=key, write=write, stream=stream, nonce=nonce, answers={}))

    async def start(self, tls=None):
        loop, server = asyncio.get_running_loop(), self

        class Udp(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.transport = transport

            def datagram_received(self, data, address):
                server.raw.append(data)
                if server.lose:
                    server.lose -= 1
                elif not server.silent:
                    server.handle(server.client(
                        address, lambda raw: self.transport.sendto(raw, address), False), data)

        class Tcp(asyncio.Protocol):
            def connection_made(self, transport):
                self.transport, self.frames = transport, stun.Deframer()
                self.client = server.client(transport.get_extra_info('peername'), transport.write, True)

            def data_received(self, data):
                server.raw.append(data)
                for frame in self.frames.feed(data):
                    server.handle(self.client, frame)

            def connection_lost(self, _error):
                server.forget(self.client)
                server.clients.pop(self.client.key, None)

        while True:             # the same number must be free for both protocols
            self.udp, _ = await loop.create_datagram_endpoint(Udp, local_addr=('127.0.0.1', 0))
            self.port = self.udp.get_extra_info('sockname')[1]
            try:
                self.tcp = await loop.create_server(Tcp, '127.0.0.1', self.port, ssl=tls)
                return self
            except OSError:
                self.udp.close()

    async def stop(self):
        self.restart()
        self.udp.close()
        self.tcp.close()
        await asyncio.sleep(0)

    def count(self, method, status=200):
        return self.log.count((method, status))

    def forget(self, client):
        if client.key in self.allocations:
            self.allocations.pop(client.key).transport.close()

    def restart(self):
        """Lose all state, as a restarted server does. The port stays."""
        for client in list(self.clients.values()):
            self.forget(client)
        self.clients.clear()

    def password_of(self, name):
        if self.secret is None:
            return PASSWORD if name == USER else None
        if not name.split(':')[0].isdigit() or int(name.split(':')[0]) < time.time():
            return None
        return base64.b64encode(hmac.new(self.secret.encode(), name.encode(), 'sha1').digest()).decode()

    def live(self, client):
        allocation = self.allocations.get(client.key)
        if allocation and allocation.expires <= asyncio.get_running_loop().time():
            self.forget(client)
        return self.allocations.get(client.key)

    def handle(self, client, data):
        now, allocation = asyncio.get_running_loop().time(), self.live(client)
        if stun.is_channel_data(data):
            kind, (number, payload) = 'channel', stun.split_channel_data(data)
            peer, expires = allocation and allocation.channels.get(number) or (None, 0)
            peer = peer if expires > now else None
        else:
            message = stun.decode(data)
            if message.method != stun.SEND or message.kind != stun.INDICATION:
                if message.transaction not in client.answers:
                    client.answers[message.transaction] = None          # being prepared
                    asyncio.ensure_future(self.answer(client, message))
                elif client.answers[message.transaction]:
                    client.write(client.answers[message.transaction])   # RFC 8656 section 7.2
                return
            kind, payload = 'send', message.get(stun.ATTR_DATA)
            peer = stun.decode_address(message.get(stun.ATTR_PEER_ADDRESS), message.transaction)
        if allocation and peer and allocation.permissions.get(peer[0], 0) > now:
            self.log.append((kind, len(payload)))
            # The Windows loop takes two items for IPv4 and four for IPv6.
            allocation.transport.sendto(payload, (*peer, 0, 0) if ':' in peer[0] else peer)

    def respond(self, client, request, status, attributes=(), key=None):
        self.log.append((request.method, status))
        if status != 200:
            attributes = [(stun.ATTR_ERROR_CODE, stun.encode_error(status, 'no')), *attributes]
        raw = stun.encode(request.method, stun.SUCCESS if status == 200 else stun.ERROR, attributes,
                          transaction=request.transaction, key=key, sha256=self.sha256, fingerprint=True)
        client.answers[request.transaction] = raw
        client.write(raw)

    def challenge(self, client, request, status):
        attributes = [(stun.ATTR_REALM, REALM), (stun.ATTR_NONCE, client.nonce)]
        if self.sha256 and self.listed:
            attributes.append((stun.ATTR_PASSWORD_ALGORITHMS, packed('00020000 00010000')))
        self.respond(client, request, status, attributes)

    def authenticate(self, client, request):
        """The key, or None after the refusal has been sent."""
        if not {stun.ATTR_INTEGRITY, stun.ATTR_INTEGRITY_SHA256} & set(request.offsets):
            assert request.get(stun.ATTR_USERNAME) is None, 'the account was sent without a challenge'
            return self.challenge(client, request, 401)
        name = (request.get(stun.ATTR_USERNAME) or b'').decode()
        password = self.password_of(name)
        if request.get(stun.ATTR_NONCE) != client.nonce:
            return self.challenge(client, request, self.stale)
        if password is None or request.get(stun.ATTR_REALM) != REALM:
            return self.challenge(client, request, 401)
        text = b'%s:%s:%s' % (name.encode(), REALM, password.encode())
        key = hashlib.sha256(text).digest() if self.sha256 else hashlib.md5(text).digest()
        if stun.verify(request, key, require_sha256=self.sha256) is not True:
            return self.challenge(client, request, 401)
        return key

    async def answer(self, client, request):
        key = self.authenticate(client, request)
        if key is None:
            return
        now, allocation = asyncio.get_running_loop().time(), self.live(client)
        if request.method == stun.ALLOCATE:
            if allocation:
                self.respond(client, request, 437, key=key)
            elif self.redirect:
                target = stun.encode_plain_address(*self.redirect[:2])
                self.respond(client, request, 300, [(stun.ATTR_ALTERNATE_SERVER, target)],
                             key=key if self.redirect[2] else None)
            elif self.mismatch:
                self.mismatch -= 1
                self.respond(client, request, 437)
            elif len(self.allocations) >= self.quota:
                self.respond(client, request, 486, key=key)
            else:
                assert request.get(stun.ATTR_TRANSPORT) == b'\x11\0\0\0'
                allocation = self.allocations[client.key] = SimpleNamespace(
                    client=client, expires=now + self.lifetime, permissions={}, channels={})
                six = request.get(stun.ATTR_ADDRESS_FAMILY) == b'\x02\0\0\0'
                await self.relay(allocation, '::1' if six else '127.0.0.1')
                self.respond(client, request, 200, [
                    (stun.ATTR_RELAYED_ADDRESS, allocation.address), (stun.ATTR_MAPPED_ADDRESS, client.key[:2]),
                    (stun.ATTR_LIFETIME, struct.pack('!I', self.lifetime))], key=None if self.unsigned else key)
        elif allocation is None:
            self.respond(client, request, 437, key=key)
        elif request.method == stun.REFRESH:
            wanted = stun.number(request, stun.ATTR_LIFETIME)
            allocation.expires = now + self.lifetime
            self.respond(client, request, 200, [(stun.ATTR_LIFETIME, struct.pack('!I', wanted and self.lifetime))], key)
            if wanted == 0:
                self.log.append('deleted')
                self.forget(client)
        else:
            peer = stun.decode_address(request.get(stun.ATTR_PEER_ADDRESS), request.transaction)
            if self.forbidden:
                return self.respond(client, request, 403, key=key)
            if request.method == stun.CHANNEL_BIND:
                channel = struct.unpack('!HH', request.get(stun.ATTR_CHANNEL_NUMBER))
                if not self.channels or not 0x4000 <= channel[0] <= 0x4FFF or channel[1]:
                    return self.respond(client, request, 400, key=key)
                allocation.channels[channel[0]] = peer, now + 2 * self.permission
            allocation.permissions[peer[0]] = now + self.permission
            self.respond(client, request, 200, key=key)

    async def relay(self, allocation, host):
        server = self

        class Relayed(asyncio.DatagramProtocol):
            def datagram_received(self, data, address):
                now, address = asyncio.get_running_loop().time(), address[:2]
                if not server.live(allocation.client) or allocation.permissions.get(address[0], 0) <= now:
                    return
                for number, (peer, expires) in allocation.channels.items():
                    if peer == address and expires > now:
                        allocation.client.write(stun.channel_data(number, data, stream=allocation.client.stream))
                        return
                allocation.client.write(stun.encode(stun.DATA, stun.INDICATION, [
                    (stun.ATTR_PEER_ADDRESS, address), (stun.ATTR_DATA, data)]))

        allocation.transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            Relayed, local_addr=(host, 0))
        allocation.address = allocation.transport.get_extra_info('sockname')[:2]


class WireGuard(asyncio.DatagramProtocol):
    """The responder of the WireGuard paper, sections 5.4 and 6.5. It answers UDP inside the tunnel."""

    def __init__(self, types):
        self.types, self.sources, self.sent = [struct.pack('<I', item) for item in types], Counter(), 0
        self.secret = X25519PrivateKey.generate()
        self.public = self.secret.public_key().public_bytes_raw()

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, address):
        if data[:4] == self.types[0] and len(data) == 148:
            self.transport.sendto(self.handshake(data), address)
        elif data[:4] == self.types[2]:
            self.sources[address] += 1
            packet = ChaCha20Poly1305(self.keys[0]).decrypt(bytes(4) + data[8:16], data[16:], b'')
            if packet:                                          # back to the address of this very packet
                packet = packet[:struct.unpack_from('!H', packet, 2)[0]]
                packet = packet[:12] + packet[16:20] + packet[12:16] + packet[22:24] + packet[20:22] + packet[24:]
                nonce, self.sent = struct.pack('<Q', self.sent), self.sent + 1
                self.transport.sendto(self.types[2] + self.peer + nonce + ChaCha20Poly1305(self.keys[1]).encrypt(
                    bytes(4) + nonce, packet + bytes(-len(packet) % 16), b''), address)

    def handshake(self, data):
        def digest(*parts):
            return hashlib.blake2s(b''.join(parts)).digest()

        def derive(key, value, count):
            key, result = hmac.new(key, value, 'blake2s').digest(), [b'']
            for number in range(1, count + 1):
                result.append(hmac.new(key, result[-1] + bytes([number]), 'blake2s').digest())
            return result[1:]

        def shared(secret, public):
            return secret.exchange(X25519PublicKey.from_public_bytes(public))

        self.peer, ephemeral, own, self.sent = data[4:8], data[8:40], X25519PrivateKey.generate(), 0
        chain = digest(b'Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s')
        seen = digest(digest(chain, b'WireGuard v1 zx2c4 Jason@zx2c4.com'), self.public)
        chain, seen = derive(chain, ephemeral, 1)[0], digest(seen, ephemeral)
        chain, key = derive(chain, shared(self.secret, ephemeral), 2)
        client, seen = ChaCha20Poly1305(key).decrypt(bytes(12), data[40:88], seen), digest(seen, data[40:88])
        chain, key = derive(chain, shared(self.secret, client), 2)
        ChaCha20Poly1305(key).decrypt(bytes(12), data[88:116], seen)
        seen, public = digest(seen, data[88:116]), own.public_key().public_bytes_raw()
        for value in (public, shared(own, ephemeral), shared(own, client)):
            chain, = derive(chain, value, 1)
        chain, tag, key = derive(chain, bytes(32), 3)
        self.keys = derive(chain, b'', 2)
        body = (self.types[1] + b'here' + self.peer + public
                + ChaCha20Poly1305(key).encrypt(bytes(12), b'', digest(digest(seen, public), tag)))
        return body + hashlib.blake2s(body, key=digest(b'mac1----', client), digest_size=16).digest() + bytes(16)


class Endpoint(asyncio.DatagramProtocol):
    """A UDP socket that remembers packets. `echo` makes it the VPN server of the tests."""

    def __init__(self, echo=False):
        self.echo, self.seen, self.sources, self.arrived = echo, [], [], asyncio.Event()

    @classmethod
    async def open(cls, echo=False, host='127.0.0.1'):
        transport, self = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: cls(echo), local_addr=(host, 0))
        self.transport, self.port = transport, transport.get_extra_info('sockname')[1]
        return self

    def datagram_received(self, data, address):
        self.seen.append(data)
        self.sources.append(address[:2])
        self.arrived.set()
        if self.echo:
            self.transport.sendto(b'<' + data, address)

    def send(self, data, port):
        self.transport.sendto(data, ('127.0.0.1', port))

    async def ask(self, data, port):
        """Send and return the next answer."""
        count = len(self.seen) + 1
        self.send(data, port)
        return (await self.expect(count))[-1]

    async def expect(self, count, timeout=8):
        async with asyncio.timeout(timeout):
            while len(self.seen) < count:
                self.arrived.clear()
                await self.arrived.wait()
        return self.seen


async def until(check, timeout=40):
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)


class RelayCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.vpn, self.app = await Endpoint.open(echo=True), await self.client()
        self.addCleanup(self.vpn.transport.close)

    async def server(self, tls=None, **options):
        server = await MiniTurn(**options).start(tls)
        self.addAsyncCleanup(server.stop)
        return server

    async def client(self):
        client = await Endpoint.open()
        self.addCleanup(client.transport.close)
        return client

    def relay(self, server, timers=FAST, **options):
        account = {} if 'secret' in options else dict(username=USER, password=PASSWORD)
        relay = Relay(Settings('127.0.0.1', server.port, **{'timeout': 5, **account, **options}), timers=timers)
        self.addAsyncCleanup(relay.close)
        return relay

    async def up(self, turn=None, **options):
        """A TURN server, a started relay with every allocation connected, and its local port."""
        server = await self.server(**turn or {})
        relay = self.relay(server, **options)
        port = await relay.start('127.0.0.1', self.vpn.port)
        await until(lambda: relay.state()['connected'] == min(relay.settings.streams, server.quota))
        return server, relay, port

    async def refused(self, relay, code, running=False):
        with self.assertRaises(UnblockError) as caught:
            await relay.start('127.0.0.1', self.vpn.port)
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(PASSWORD, repr(caught.exception) + str(caught.exception.detail))
        self.assertEqual((relay.state()['running'], relay.state()['local_port'] is not None), (running, running))


class RelayTests(RelayCase):
    async def test_packets_travel_unchanged_and_the_allocation_is_deleted(self):
        for transport in ('udp', 'tcp'):
            with self.subTest(transport=transport):
                server, relay, port = await self.up(transport=transport)
                self.assertEqual(relay.state()['code'], 'connected')
                sent = [os.urandom(size) for size in (1, 2, 3, 4, 5, 148, 1199, 1400)]
                before = len(self.vpn.seen)
                self.assertEqual([await self.app.ask(data, port) for data in sent], [b'<' + data for data in sent])
                self.assertEqual(set(self.app.sources[before:]), {('127.0.0.1', port)})
                # The VPN server sees the relayed address, and the data went as ChannelData.
                allocation, = server.allocations.values()
                self.assertEqual(set(self.vpn.sources[before:]), {allocation.address})
                self.assertEqual([size for name, size in server.log if name == 'channel'], list(map(len, sent)))
                self.assertEqual(server.log[:2], [(stun.ALLOCATE, 401), (stun.ALLOCATE, 200)])
                stream, = relay.state()['streams']
                total = sum(map(len, sent))
                self.assertEqual((stream['sent'], stream['received']), (total, total + len(sent)))
                burst = [struct.pack('!I', number) + bytes(number % 7) for number in range(150)]
                for data in burst:
                    self.app.send(data, port)
                self.assertEqual((await self.app.expect(before + 158))[before + 8:], [b'<' + data for data in burst])
                self.assertEqual(server.count(stun.REFRESH), 0)         # nothing is renewed before its time
                await relay.close()
                self.assertEqual((server.allocations, server.log[-1]), ({}, 'deleted'))
                self.assertEqual(relay.state()['code'], 'stopped')

    async def test_a_new_nonce_does_not_cost_the_allocation(self):
        server, relay, port = await self.up(timers=replace(FAST, quiet=0.05))
        allocation, = server.allocations.values()
        for server.stale in (438, 401):         # some servers use the wrong code for an old nonce
            allocation.client.nonce = b'fresh-%d' % server.stale
            await until(lambda: server.count(stun.REFRESH, server.stale))
        refreshed = server.count(stun.REFRESH)
        await until(lambda: server.count(stun.REFRESH) > refreshed)
        self.assertEqual(await self.app.ask(b'still here', port), b'<still here')
        self.assertEqual(([*server.allocations.values()], server.count(stun.ALLOCATE)), ([allocation], 1))

    async def test_allocation_permission_and_channel_outlive_their_lifetimes(self):
        server, relay, port = await self.up(dict(lifetime=2, permission=1.2), timers=replace(FAST, bind=0.2))
        started, allocation = time.monotonic(), next(iter(server.allocations.values()))
        while time.monotonic() - started < 2.3:
            await self.app.ask(b'tick', port)
            await asyncio.sleep(0.1)
        self.assertEqual(([*server.allocations.values()], relay.state()['dropped']), ([allocation], 0))
        self.assertTrue(server.count(stun.REFRESH) >= 2 and server.count(stun.CHANNEL_BIND) >= 4, server.log)

    async def test_a_restarted_server_gets_a_new_allocation_behind_the_same_port(self):
        # Found by silence, by packets without an answer, or at once by check().
        for name, quiet, mute in (('quiet', 0.1, 20), ('mute', 20, 0.05), ('check', 20, 20)):
            with self.subTest(name):
                server = await self.server()
                relay = self.relay(server, timers=replace(FAST, quiet=quiet, mute=mute))
                port, before = await relay.start('127.0.0.1', self.vpn.port), len(self.vpn.sources)
                self.assertEqual(await self.app.ask(b'one', port), b'<one')
                server.restart()
                if name == 'check':
                    relay.check()

                def renewed():
                    if name == 'mute':
                        self.app.send(b'?', port)
                    return server.count(stun.ALLOCATE) == 2 and relay.state()['connected']

                await until(renewed)
                self.app.send(name.encode(), port)
                await until(lambda: b'<' + name.encode() in self.app.seen)
                self.assertEqual(len(set(self.vpn.sources[before:])), 2)
                self.assertEqual((relay.state()['local_port'], relay.state()['streams'][0]['restarts']), (port, 1))
                await relay.close()

    async def test_forged_answers_do_not_keep_a_dead_allocation(self):
        server, relay, _ = await self.up(timers=replace(FAST, quiet=0.05, probe=0.2, farewell=0.1))
        respond = server.respond
        server.respond = lambda client, request, status, attributes=(), key=None: respond(
            client, request, status, attributes, b'other key' if request.method == stun.REFRESH else key)
        await until(lambda: server.count(stun.ALLOCATE) == 2)
        self.assertGreaterEqual(relay.state()['streams'][0]['restarts'], 1)

    async def test_a_broken_tcp_connection_is_opened_again(self):
        server, relay, port = await self.up(transport='tcp')
        first, = server.clients.values()
        first.write.__self__.abort()
        await until(lambda: server.count(stun.ALLOCATE) == 2 and relay.state()['connected'])
        self.assertEqual(await self.app.ask(b'again', port), b'<again')

    async def test_no_server_a_silent_one_and_one_that_does_not_sign(self):
        closed = await Endpoint.open()
        closed.transport.close()
        await asyncio.sleep(0)
        for transport in ('udp', 'tcp'):
            await self.refused(self.relay(closed, transport=transport, timeout=0.6), 'turn_unreachable')
        silent = await self.server(silent=True)
        started = time.monotonic()
        await self.refused(self.relay(silent, timeout=0.6), 'turn_unreachable')
        self.assertLess(time.monotonic() - started, 4)
        self.assertGreaterEqual(len(silent.raw), 3)             # 0, 40, 120, 280, 600 ms
        unsigned = await self.server(unsigned=True)
        await self.refused(self.relay(unsigned, timeout=0.6), 'turn_integrity')
        await self.refused(self.relay(unsigned, transport='tcp'), 'turn_integrity')

    async def test_refusals_that_only_the_user_can_fix(self):
        server = await self.server()
        await self.refused(self.relay(server, password='wrong'), 'turn_auth_failed')
        self.assertEqual(server.log, [(stun.ALLOCATE, 401)] * 2)            # no hammering
        server = await self.server(forbidden=True)
        await self.refused(self.relay(server), 'turn_peer_forbidden')
        self.assertEqual((server.allocations, server.log[-1]), ({}, 'deleted'))
        await self.refused(self.relay(await self.server(quota=0)), 'turn_quota')

    async def test_lost_requests_and_a_taken_client_address(self):
        server, _, _ = await self.up(dict(lose=2))
        self.assertEqual(len(set(server.raw[:3])), 1)           # the same bytes until an answer comes
        self.assertNotIn(USER.encode(), server.raw[0])
        self.assertEqual(server.count(stun.ALLOCATE), 1)
        server, _, _ = await self.up(dict(mismatch=2))          # these refusals are not signed
        self.assertEqual((server.count(stun.ALLOCATE, 437), server.count(stun.ALLOCATE)), (2, 1))
        self.assertEqual(len(server.clients), 3)
        await self.refused(self.relay(await self.server(mismatch=9)), 'turn_lost')

    async def test_only_a_signed_redirect_is_followed(self):
        target = await self.server()
        first, _, port = await self.up(dict(redirect=('127.0.0.1', target.port, True)))
        self.assertEqual(await self.app.ask(b'moved', port), b'<moved')
        self.assertEqual((len(first.allocations), len(target.allocations)), (0, 1))
        other = await self.server()
        await self.refused(self.relay(await self.server(redirect=('127.0.0.1', other.port, False))), 'turn_redirect')
        self.assertEqual(other.raw, [])
        loop = await self.server()
        loop.redirect = ('127.0.0.1', loop.port, True)
        await self.refused(self.relay(loop), 'turn_redirect')

    async def test_server_without_channels_uses_indications(self):
        server, _, port = await self.up(dict(channels=False))
        self.assertEqual(await self.app.ask(b'plain', port), b'<plain')
        self.assertIn(('send', 5), server.log)
        # Another port of the same address has the permission but is not the VPN server.
        stranger, allocation = await self.client(), next(iter(server.allocations.values()))
        stranger.transport.sendto(b'foreign', allocation.address)
        self.app.send(b'next', port)
        self.assertEqual(await self.app.expect(2), [b'<plain', b'<next'])

    async def test_sha256_server_and_a_stripped_algorithm_list(self):
        server, _, port = await self.up(dict(sha256=True))
        self.assertEqual(await self.app.ask(b'strong', port), b'<strong')
        await self.refused(self.relay(await self.server(sha256=True, listed=False)), 'turn_downgrade')

    async def test_shared_secret_accounts(self):
        server, _, port = await self.up(dict(secret='north'), secret='north', username='me')
        self.assertEqual(await self.app.ask(b'rest', port), b'<rest')
        await self.refused(self.relay(server, secret='south'), 'turn_auth_failed')

    async def test_an_expiring_account_is_renewed_in_time(self):
        server = await self.server(secret='north')
        relay = self.relay(server, secret='north')
        create, names, ahead = relay.settings.credentials, [], [0]
        self.addCleanup(setattr, turn_relay, 'time', time)
        turn_relay.time = SimpleNamespace(time=lambda: time.time() + ahead[0])

        def credentials():
            account = create()
            names.append(account.username)
            ahead[0] = account.expires - 0.2 - time.time()  # as if the account were about to expire
            return account

        object.__setattr__(relay.settings, 'credentials', credentials)
        await relay.start('127.0.0.1', self.vpn.port)
        await until(lambda: len(names) >= 3 and relay.state()['connected'])
        self.assertEqual(len(set(names)), len(names))
        self.assertLessEqual(len(server.allocations), 1)        # the old one is deleted first
        self.assertIsNone(relay.state()['streams'][0]['code'])

    async def test_ipv6_vpn_server(self):
        try:
            vpn = await Endpoint.open(echo=True, host='::1')
        except OSError:
            self.skipTest('no ::1 on this host')
        self.addCleanup(vpn.transport.close)
        server = await self.server()
        port = await self.relay(server).start('::1', vpn.port)
        self.assertEqual(await self.app.ask(b'six', port), b'<six')
        self.assertEqual(vpn.sources[0][0], '::1')


class SpreadTests(RelayCase):
    async def test_packets_of_one_socket_use_all_allocations_evenly(self):
        server, relay, port = await self.up(streams=4)
        for number in range(40):
            self.app.send(b'%02d' % number, port)
        self.assertEqual(sorted(await self.app.expect(40)), [b'<%02d' % number for number in range(40)])
        self.assertEqual({source: self.vpn.sources.count(source) for source in self.vpn.sources},
                         {item.address: 10 for item in server.allocations.values()})
        await relay.close()
        self.assertEqual(server.allocations, {})

    async def test_a_full_queue_moves_packets_to_another_allocation(self):
        server, relay, port = await self.up(streams=2)
        slow = relay._slots[0].link
        slow.backlog = lambda: 5000
        for _ in range(6):
            await self.app.ask(b'x', port)
        self.assertEqual([slot['sent'] for slot in relay.state()['streams']], [0, 6])
        relay._slots[1].link.backlog = slow.backlog = lambda: 10 ** 9
        self.app.send(b'x', port)
        await until(lambda: relay.state()['dropped'] == 1)
        del relay._slots[1].link.backlog                        # the way back to the core is bounded as well
        relay._local.get_write_buffer_size = lambda: 10 ** 9
        self.app.send(b'x', port)
        await until(lambda: relay.state()['dropped'] == 2)
        self.assertEqual(len(self.app.seen), 6)

    async def test_each_quic_socket_keeps_one_allocation(self):
        _, relay, port = await self.up(streams=2, spread='flow')
        first, second, third = [await self.client() for _ in range(3)]
        for number in range(5):
            self.assertEqual(await first.ask(b'a%d' % number, port), b'<a%d' % number)
            self.assertEqual(await second.ask(b'b%d' % number, port), b'<b%d' % number)
        used = [{source for data, source in zip(self.vpn.seen, self.vpn.sources) if data[:1] == name}
                for name in (b'a', b'b')]
        self.assertEqual([len(used[0]), len(used[1]), len(used[0] | used[1])], [1, 1, 2])

    async def test_quic_sockets_share_an_allocation_and_survive_its_loss(self):
        # Mihomo opens one TUIC connection for TCP and one for UDP. An answer does not say whose it is.
        server, relay, port = await self.up(streams=2, spread='flow', timers=replace(FAST, backoff=(9, 9)))
        first, second, third = [await self.client() for _ in range(3)]
        for client, data in ((first, b'a'), (second, b'b'), (third, b'c'), (first, b'd')):
            client.send(data, port)
            await until(lambda: b'<' + data in client.seen)
        await until(lambda: b'<c' in first.seen and b'<d' in third.seen)
        self.assertEqual((second.seen, relay.state()['dropped']), ([b'<b'], 0))
        relay._flows[first.transport.get_extra_info('sockname')].seen -= FAST.flow + 1     # gone: no more copies
        count = len(first.seen)
        self.assertEqual(await third.ask(b'e', port), b'<e')
        self.assertEqual(len(first.seen), count)
        relay._slots[0].link.lost()
        await until(lambda: relay.state()['connected'] == 1)
        third.send(b'f', port)
        await until(lambda: b'<f' in third.seen)
        self.assertEqual(self.vpn.sources[-1], relay._slots[1].link.relayed)

    async def test_many_sockets_do_not_pile_up(self):
        _, relay, port = await self.up(spread='flow')
        for number in range(70):
            relay._outgoing(b'x', ('127.0.0.1', 20000 + number))
        self.assertEqual((len(relay._flows), len(relay._slots[0].flows)), (64, 64))
        self.assertEqual(relay._slots[0].flows, list(relay._flows.values()))

    async def test_quota_leaves_the_allowed_allocations_working(self):
        server, relay, port = await self.up(dict(quota=2), streams=4)
        await until(lambda: [slot['code'] for slot in relay.state()['streams']].count('turn_quota') == 2)
        self.assertEqual(relay.state()['code'], 'degraded')
        self.assertEqual([await self.app.ask(b'%d' % n, port) for n in range(4)], [b'<%d' % n for n in range(4)])
        server.quota = 4
        await until(lambda: relay.state()['code'] == 'connected')

    async def test_attach_chooses_the_spread_and_wraps_the_node(self):
        server = await self.server()
        for kind, extra, spread in (('wireguard', {}, 'packet'), ('hysteria2', {'password': 'p'}, 'flow')):
            relay = self.relay(server, streams=2)
            node = Node.build({'type': kind, 'server': '127.0.0.1', 'port': self.vpn.port, **extra}, 'home')
            wrapped = await relay.attach(node)
            self.assertEqual((wrapped.server, wrapped.port), ('127.0.0.1', relay.state()['local_port']))
            self.assertEqual(relay.state()['spread'], spread)
            await relay.close()
        with mock.patch.object(turn_relay, 'wrap', side_effect=UnblockError('invalid_field')), \
                self.assertRaisesRegex(UnblockError, 'invalid_field'):
            await relay.attach(node)
        self.assertFalse(relay.state()['running'])


class LifecycleTests(RelayCase):
    async def test_cancelled_start_leaves_nothing_behind(self):
        server = await self.server(silent=True)
        relay, before = self.relay(server), asyncio.all_tasks()
        task = asyncio.create_task(relay.start('127.0.0.1', self.vpn.port))
        await until(lambda: server.raw)
        port = relay.state()['local_port']
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(asyncio.all_tasks(), before)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
            free.bind(('127.0.0.1', port))

    async def test_close_while_starting_and_a_second_start(self):
        server = await self.server(silent=True)
        relay = self.relay(server)
        task = asyncio.create_task(relay.start('127.0.0.1', self.vpn.port))
        await until(lambda: server.raw)
        await self.refused(relay, 'relay_running', running=True)
        await relay.close()
        with self.assertRaisesRegex(UnblockError, 'relay_closed'):
            await task
        server.silent = False
        self.assertTrue(await relay.start('127.0.0.1', self.vpn.port))
        for _ in range(2):
            await relay.close()

    async def test_a_closed_start_does_not_touch_the_next_one(self):
        server, resolve = await self.server(), turn_relay._resolve
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
            free.bind(('127.0.0.1', 0))
            wanted = free.getsockname()[1]
        for outcome, code in (([('127.0.0.1', 9)], 'relay_closed'),
                              (UnblockError('peer_dns_failed'), 'peer_dns_failed')):
            gate, relay = asyncio.Event(), self.relay(server)

            async def slow(name, port, code):
                if name != 'slow.test':
                    return await resolve(name, port, code)
                await gate.wait()
                return await mock.AsyncMock(side_effect=[outcome])()

            with self.subTest(code), mock.patch.object(turn_relay, '_resolve', slow):
                closed = asyncio.create_task(relay.start('slow.test', 1, wanted))
                await asyncio.sleep(0)
                await relay.close()
                port = await relay.start('127.0.0.1', self.vpn.port, wanted)
                gate.set()
                with self.assertRaisesRegex(UnblockError, code):
                    await closed
                self.assertEqual((relay.state()['code'], relay.state()['local_port']), ('connected', port))
                self.assertEqual(await self.app.ask(b'mine', port), b'<mine')
                await relay.close()

    async def test_a_slow_close_does_not_stop_the_next_run(self):
        _, relay, port = await self.up()
        gate, link = asyncio.Event(), relay._slots[0].link
        finish = link.close

        async def slowly():
            await gate.wait()
            await finish()

        link.close = slowly
        closing = asyncio.create_task(relay.close())
        await asyncio.sleep(0)
        await relay.close()
        self.assertEqual(await relay.start('127.0.0.1', self.vpn.port, port), port)     # the port is free at once
        gate.set()
        await closing
        self.assertEqual((relay.state()['running'], await self.app.ask(b'on', port)), (True, b'<on'))

    async def test_close_ends_a_pause_that_check_has_just_cut_short(self):
        server, relay, _ = await self.up(dict(quota=1), streams=2, timers=replace(FAST, busy=60))
        await until(lambda: relay.state()['streams'][1]['code'] == 'turn_quota')
        server.quota = 9
        relay.check()
        await until(lambda: relay.state()['connected'] == 2)
        for steps in range(6):          # wait_for() of Python 3.11 loses the cancellation at one of them
            pause = asyncio.create_task(turn_relay._pause(event := asyncio.Event(), 60))
            await asyncio.sleep(0)
            event.set()
            for _ in range(steps):
                await asyncio.sleep(0)
            finished = pause.done()
            pause.cancel()
            await asyncio.wait({pause}, timeout=5)
            self.assertEqual((pause.done(), pause.cancelled()), (True, not finished), steps)

    async def test_local_port_state_and_names(self):
        server = await self.server()
        relay = self.relay(server)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busy:
            busy.bind(('127.0.0.1', 0))
            wanted = busy.getsockname()[1]
            with self.assertRaisesRegex(UnblockError, 'port_busy'):
                await relay.start('127.0.0.1', self.vpn.port, wanted)
        self.assertEqual((len(server.raw), await relay.start('localhost', self.vpn.port, wanted)), (0, wanted))
        self.assertEqual(relay._local.get_extra_info('sockname'), ('127.0.0.1', wanted))
        self.assertEqual(relay.state()['bypass'], ['127.0.0.1'])
        self.assertNotRegex(json.dumps(relay.state()), f'{USER}|{PASSWORD}')
        # A running fake-ip tunnel answers with addresses that only it can use, IPv6 included. Every
        # other address of the name must stay outside the tunnel before it is tried.
        fake, named = ['198.18.0.7', 'fdfe:dcba:9876::7', 'fdfe:dcba:9877::7', 'fc00::7'], []
        rows = mock.AsyncMock(side_effect=lambda *_, **__: [(0, 0, 0, '', (host, 1)) for host in fake + named])
        with mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', rows):
            with self.assertRaisesRegex(UnblockError, 'peer_dns_failed'):
                await self.relay(server).start('vpn.example.org', self.vpn.port)
            named += ['127.0.0.1', '192.0.2.77']
            relay = Relay(Settings('turn.example.org', server.port, username=USER, password=PASSWORD), timers=FAST)
            self.addAsyncCleanup(relay.close)
            await relay.start('127.0.0.1', self.vpn.port)
        self.assertEqual(relay.state()['bypass'], named)


@unittest.skipUnless(shutil.which('openssl'), 'openssl is needed for a local TLS certificate')
class TlsTests(RelayCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cert, cls.key = Path(folder.name, 'cert.pem'), Path(folder.name, 'key.pem')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-keyout',
                        str(cls.key), '-out', str(cls.cert), '-subj', '/CN=vpn.test', '-addext',
                        'subjectAltName=DNS:vpn.test'], check=True, capture_output=True, timeout=30)
        cls.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.tls.load_cert_chain(cls.cert, cls.key)
        cls.digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cls.cert.read_text())).hexdigest()
        if CORE:
            from proxy_workbench.vpn.distribution import resolve_pinned
            cls.binary = str(resolve_pinned(Path(CORE))[0])

    async def test_pinned_certificate_and_a_wrong_one(self):
        asyncio.get_running_loop().set_exception_handler(lambda *_: None)      # the refused handshakes
        colons = ':'.join(self.digest.upper()[i:i + 2] for i in range(0, 64, 2))
        _, _, port = await self.up(dict(tls=self.tls), transport='tls', fingerprint=colons)
        self.assertEqual(await self.app.ask(b'inside tls', port), b'<inside tls')
        other = await self.server(self.tls)
        for options in (dict(fingerprint='0' * 64), dict(), dict(sni='vpn.test')):
            await self.refused(self.relay(other, transport='tls', **options), 'turn_tls_failed')
        self.assertEqual(other.raw, [])
        with mock.patch.object(ssl, 'create_default_context', side_effect=ssl.SSLError('a damaged store')):
            context = turn_relay._tls_context(Settings('a.org', username='a', password='b', transport='tls'))
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))

    async def run_core(self, binary, config):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name, 'config.json')
        path.write_text(json.dumps({'log-level': 'silent', 'geo-auto-update': False, **config}))
        process = await asyncio.create_subprocess_exec(
            binary, '-d', folder.name, '-f', str(path), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        self.addAsyncCleanup(process.wait)
        self.addCleanup(process.kill)

    async def core_through(self, relay, node, to):
        """A core that uses the node through the relay. Its proxy port, and a UDP socket behind it."""
        wrapped = await relay.attach(node)
        with socket.socket() as free:
            free.bind(('127.0.0.1', 0))
            mixed = free.getsockname()[1]
        await self.run_core(self.binary, {'mixed-port': mixed, 'bind-address': '127.0.0.1', 'rules': ['MATCH,out'],
                                          'proxies': [wrapped.outbound('out')]})
        async with asyncio.timeout(10):
            while True:
                try:
                    reader, writer = await asyncio.open_connection('127.0.0.1', mixed)
                    break
                except OSError:
                    await asyncio.sleep(0.05)
            self.addCleanup(writer.close)
            writer.write(b'\5\1\0')
            await reader.readexactly(2)
            writer.write(b'\5\3\0\1' + bytes(6))
            port, app = struct.unpack('!H', (await reader.readexactly(10))[8:])[0], await self.client()
        head = b'\0\0\0\1' + socket.inet_aton(to[0]) + struct.pack('!H', to[1])

        async def answered(items):
            """Send each item until it has come back: the tunnel may still be starting."""
            async with asyncio.timeout(15):
                while missing := [item for item in items if not any(data.endswith(item) for data in app.seen)]:
                    for item in missing:
                        app.send(head + item, port)
                        await asyncio.sleep(0.001)
                    await asyncio.sleep(0.1)

        return mixed, answered

    @unittest.skipUnless(CORE, 'no data folder with a verified core')
    async def test_live_core_reaches_a_site_through_hysteria2_and_tuic(self):
        page = b'z' * 300000

        async def site(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % len(page) + page)
            await writer.drain()
            writer.close()

        web = await asyncio.start_server(site, '127.0.0.1', 0)
        self.addCleanup(web.close)
        url = 'http://127.0.0.1:%d/' % web.sockets[0].getsockname()[1]
        account, ports = '00000000-0000-4000-8000-000000000001', []
        for _ in range(2):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as free:
                free.bind(('127.0.0.1', 0))
                ports.append(free.getsockname()[1])
        common = {'listen': '127.0.0.1', 'certificate': self.cert.read_text(), 'private-key': self.key.read_text()}
        await self.run_core(self.binary, {'mode': 'direct', 'listeners': [
            {'name': 'h', 'type': 'hysteria2', 'port': ports[0], 'users': {'me': 'pass'}, **common},
            {'name': 't', 'type': 'tuic', 'port': ports[1], 'users': {account: 'pass'}, 'alpn': ['h3'], **common}]})
        server = await self.server()
        nodes = [Node.build({'type': 'hysteria2', 'server': '127.0.0.1', 'port': ports[0], 'password': 'pass',
                             'sni': 'vpn.test', 'fingerprint': self.digest}),
                 Node.build({'type': 'tuic', 'server': 'vpn.test', 'ip': '127.0.0.1', 'port': ports[1], 'uuid': account,
                             'password': 'pass', 'alpn': ['h3'], 'skip-cert-verify': True})]

        async def visit():
            async with asyncio.timeout(15), httpx.AsyncClient(proxy=f'http://127.0.0.1:{mixed}', timeout=3) as client:
                while True:
                    try:
                        answer = await client.get(url)
                        if answer.status_code == 200:
                            return answer.content
                    except httpx.TransportError:
                        await asyncio.sleep(0.1)

        for node, transport, streams in zip(nodes, ('udp', 'tcp'), (2, 1)):
            relay = self.relay(server, transport=transport, streams=streams)
            mixed, answered = await self.core_through(relay, node, ('127.0.0.1', self.vpn.port))
            self.assertEqual(await visit(), page)
            received = [slot['received'] for slot in relay.state()['streams']]
            self.assertGreater(max(received), len(page))
            self.assertEqual(min(received) == 0, streams == 2)  # one QUIC connection stays on one allocation
            # TUIC opens a second connection for UDP. Both work, also on the only allocation.
            await answered([b'%s-%d' % (node.kind.encode(), number) for number in range(5)])
            self.assertEqual((await visit(), relay.state()['dropped']), (page, 0))
            await relay.close()

    @unittest.skipUnless(CORE, 'no data folder with a verified core')
    async def test_live_core_spreads_wireguard_and_amneziawg_over_all_allocations(self):
        disguise = {'jc': 3, 'jmin': 40, 'jmax': 70, 's1': 0, 's2': 0,
                    'h1': '1001', 'h2': '1002', 'h3': '1003', 'h4': '1004'}
        for types, extra, transport in (((1, 2, 4), {}, 'udp'),
                                        ((1001, 1002, 1004), {'amnezia-wg-option': disguise}, 'tcp')):
            vpn = WireGuard(types)
            await asyncio.get_running_loop().create_datagram_endpoint(lambda: vpn, local_addr=('127.0.0.1', 0))
            self.addCleanup(vpn.transport.close)
            node = Node.build({
                'type': 'wireguard', 'server': '127.0.0.1', 'port': vpn.transport.get_extra_info('sockname')[1],
                'private-key': base64.b64encode(X25519PrivateKey.generate().private_bytes_raw()).decode(),
                'public-key': base64.b64encode(vpn.public).decode(), 'ip': '10.9.0.2/32', 'udp': True, **extra})
            server = await self.server()
            relay = self.relay(server, streams=4, transport=transport)
            _, answered = await self.core_through(relay, node, ('10.9.0.1', 7))
            await until(lambda: relay.state()['connected'] == 4)
            await answered([b'%03d' % number + os.urandom(1100) for number in range(100)])
            self.assertEqual(set(vpn.sources), {item.address for item in server.allocations.values()})
            self.assertGreaterEqual(min(vpn.sources.values()), 20)
            await relay.close()


class SettingsTests(unittest.TestCase):
    def test_urls_of_rfc_7065(self):
        for url, expected in (('turn:turn.example.org', ('turn.example.org', 3478, 'udp')),
                              ('turn:turn.example.org:80?transport=tcp', ('turn.example.org', 80, 'tcp')),
                              ('turns:turn.example.org', ('turn.example.org', 5349, 'tls')),
                              ('turns:[2001:db8::1]:443?transport=tcp', ('2001:db8::1', 443, 'tls'))):
            settings = Settings.from_url(url, USER, PASSWORD)
            self.assertEqual((settings.host, settings.port, settings.transport), expected)
        for url, code in (('stun:turn.example.org', 'unsupported_transport'), ('turn:', 'invalid_turn_url'),
                          ('turns:turn.example.org?transport=udp', 'unsupported_transport'),
                          ('turn:me:pw@turn.example.org', 'invalid_turn_url'), ('turn:a.org:x', 'invalid_turn_url'),
                          ('turn:a.org?colour=red', 'invalid_turn_url'), (None, 'invalid_turn_url')):
            with self.subTest(url=url), self.assertRaises(UnblockError) as caught:
                Settings.from_url(url, USER, PASSWORD)
            self.assertEqual(caught.exception.code, code)

    def test_values_are_checked_and_secrets_stay_hidden(self):
        for options, code in (
                (dict(secret='', username='a'), 'turn_credentials_required'),
                (dict(password='p'), 'invalid_turn_credentials'), (dict(username='a\n'), 'invalid_turn_credentials'),
                (dict(streams=9), 'invalid_streams'), (dict(streams=0), 'invalid_streams'),
                (dict(transport='dtls'), 'unsupported_transport'), (dict(fingerprint='12'), 'invalid_fingerprint'),
                (dict(port=70000), 'invalid_port'), (dict(ttl=1), 'invalid_field')):
            with self.subTest(options=options), self.assertRaises(UnblockError) as caught:
                Settings('turn.example.org', **{'secret': 's', **options})
            self.assertEqual(caught.exception.code, code)
        settings = Settings('turn.example.org', username=USER, password=PASSWORD)
        self.assertNotRegex(repr(settings) + json.dumps(settings.public()) + repr(settings.credentials()),
                            f'{USER}|{PASSWORD}')

    def test_rest_account_has_a_known_value(self):
        account = Settings('a.org', secret='north', username='ninefingers', ttl=3600).credentials(now=1_700_000_000)
        # printf '1700003600:ninefingers' | openssl dgst -sha1 -hmac north -binary | base64
        self.assertEqual((account.username, account.password, account.expires),
                         ('1700003600:ninefingers', '7Q9ozJ9UCjtSWrhkWa2eOYxCz4U=', 1700003600))
        self.assertEqual(Settings('a.org', secret='north').credentials(now=0).username, '86400')


class NodeTests(unittest.TestCase):
    def test_a_redirect_cannot_lead_into_a_local_network(self):
        for here, there, allowed in (('8.8.8.8', '1.1.1.1', True), ('8.8.8.8', '192.168.1.1', False),
                                     ('8.8.8.8', '127.0.0.1', False), ('192.168.1.2', '192.168.1.3', True),
                                     ('8.8.8.8', '2606:4700::1', False), ('2606:4700::1', 'fd00::1', False)):
            self.assertIs(turn_relay._may_redirect(here, there, 3478), allowed, there)
        self.assertFalse(turn_relay._may_redirect('8.8.8.8', '1.1.1.1', 0))

    def test_a_wrong_name_and_a_changed_answer_keep_their_reason(self):
        # They are handed on as arguments, so the test over all codes does not see them.
        from proxy_workbench.unblock.service import jobs
        for code in ('turn_dns_failed', 'turn_integrity'):
            self.assertEqual(jobs.code_of(UnblockError(code)), (code, None))

    def test_wrap_keeps_the_identity_of_the_server(self):
        node = Node.build({'type': 'hysteria2', 'server': 'vpn.example.org', 'port': 443, 'ports': '1000-2000',
                           'hop-interval': 30, 'password': 'p', 'ip-version': 'ipv6'}, 'home')
        copy = turn_relay.wrap(node, 5000)
        self.assertEqual(copy.options, {'type': 'hysteria2', 'server': '127.0.0.1', 'port': 5000, 'password': 'p',
                                        'sni': 'vpn.example.org'})
        self.assertEqual((copy.name, copy.source, node.server), ('home', 'personal', 'vpn.example.org'))
        tuic = Node.build({'type': 'tuic', 'server': 'vpn.example.org', 'ip': '192.0.2.9', 'port': 8443,
                           'uuid': 'u', 'password': 'p', 'sni': 'cover.example.org'}, 'home')
        self.assertEqual(turn_relay.endpoint(tuic), ('192.0.2.9', 8443))
        self.assertEqual(turn_relay.wrap(tuic, 5000).options, {
            'type': 'tuic', 'server': '127.0.0.1', 'port': 5000, 'uuid': 'u', 'password': 'p',
            'sni': 'cover.example.org'})

    def test_wrap_of_wireguard_and_of_a_tcp_node(self):
        awg = {'jc': 4, 'h1': '5'}
        node = Node.build({'type': 'wireguard', 'server': '192.0.2.9', 'port': 51820, 'ip': '10.0.0.2/32',
                           'private-key': 'k', 'public-key': 'q', 'mtu': 1420, 'amnezia-wg-option': awg})
        copy = turn_relay.wrap(node, 5000)
        self.assertEqual((copy.options['ip'], copy.options['mtu'], copy.options['persistent-keepalive'],
                          copy.options['amnezia-wg-option']), ('10.0.0.2/32', 1280, 25, awg))
        self.assertEqual(turn_relay.wrap(node.replace(mtu=1200, persistent_keepalive=10), 1).options['mtu'], 1200)
        self.assertEqual(turn_relay.wrap(node.replace(mtu='1420'), 1).options['mtu'], 1280)
        for call in (lambda item: turn_relay.wrap(item, 5000), turn_relay.endpoint):
            with self.assertRaisesRegex(UnblockError, 'turn_needs_udp_node'):
                call(Node.build({'type': 'trojan', 'server': 'a.org', 'port': 443, 'password': 'p'}))

    def test_server_notes_close_the_way_into_other_networks(self):
        config = turn_relay.server_notes()['config'].splitlines()
        self.assertLessEqual({'denied-peer-ip=10.0.0.0-10.255.255.255', 'denied-peer-ip=192.168.0.0-192.168.255.255',
                              'denied-peer-ip=169.254.0.0-169.254.255.255', 'no-tcp-relay', 'use-auth-secret',
                              'denied-peer-ip=::ffff:0:0-::ffff:ffff:ffff',
                              'user-quota=16', 'total-quota=128'}, set(config))
        self.assertNotIn('allowed-peer-ip', ' '.join(config))
        notes = turn_relay.server_notes('192.0.2.9', realm='turn.example.org', streams=2)
        config = notes['config'].splitlines()
        self.assertLessEqual({'denied-peer-ip=0.0.0.0-255.255.255.255', 'user-quota=4'}, set(config))
        self.assertEqual([line for line in config if line.startswith('allowed')], ['allowed-peer-ip=192.0.2.9'])
        self.assertIn({'protocol': 'udp', 'port': '49152-49407', 'purpose': 'relay'}, notes['ports'])
        for bad in (dict(peer='x\nallow-loopback-peers'), dict(realm='a\nno-auth')):
            with self.assertRaises(UnblockError):
                turn_relay.server_notes(**bad)


if __name__ == '__main__':
    unittest.main()
