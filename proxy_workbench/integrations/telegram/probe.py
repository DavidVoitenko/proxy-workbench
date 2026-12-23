"""MTProxy secrets and one initial MTProto exchange with an owner-operated MTProxy.

A secret is a 16-byte key, a key after 0xdd (random padding), or a key after 0xee
with the domain of a fake TLS connection.

Only req_pq_multi is emitted. No key negotiation, login, user messages or
forwarding. The nonce correlates the response and does not authenticate Telegram.
See https://core.telegram.org/mtproto/{mtproto-transports,auth_key,description}.
Fake TLS has no specification. It follows the server in TelegramMessenger/MTProxy
(net/net-tcp-rpc-ext-server.c) and the client in tdlib/td (td/mtproto/TlsInit.cpp).
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import hmac
import os
import re
from secrets import SystemRandom
import socket
import struct
import time

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from proxy_workbench.proxies.own import check as personal_check


_TIMEOUT = 5
_DC = 2
_REQUEST = 0xbe7e8ef1
_RESPONSE = 0x05162463
_VECTOR = 0x1cb5c415
_INTERMEDIATE = 0xeeeeeeee
_PADDED = 0xdddddddd
_MAX_PADDING = 15
_MAX_DOMAIN = 182                       # The limit of official clients.
_MAX_RECORD = 16384 + 256               # RFC 8446, section 5.2
_CHANGE_CIPHER = b'\x14\x03\x03\x00\x01\x01'
_APPLICATION = b'\x17\x03\x03'
_LABEL = rb'[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?'
_DOMAIN = re.compile(_LABEL + rb'(?:\.' + _LABEL + rb')*')
_random = SystemRandom()


@dataclass(frozen=True)
class Secret:
    kind: str                           # 'plain', 'dd' or 'ee'
    key: bytes = field(repr=False)
    domain: bytes = field(default=b'', repr=False)


def split_secret(raw):
    """Never shorten or complete a secret. The domain keeps its case, servers compare bytes."""
    if len(raw) == 16:
        return Secret('plain', raw)
    if len(raw) == 17 and raw[0] == 0xdd:
        return Secret('dd', raw[1:])
    domain = raw[17:]
    if raw[:1] == b'\xee' and len(domain) <= _MAX_DOMAIN and _DOMAIN.fullmatch(domain):
        return Secret('ee', raw[1:17], domain)
    raise ValueError('invalid_secret')


def decode_secret(text):
    """Validated bytes from hex or Base64. Hex of any length wins, as in TDLib.

    Otherwise a truncated hex secret of 22 digits could pass as Base64 of another key.
    """
    if type(text) is not str:
        raise ValueError('invalid_secret')
    if re.fullmatch('(?:[0-9a-fA-F]{2})+', text):
        raw = bytes.fromhex(text)
    else:
        body = text.rstrip('=').replace('+', '-').replace('/', '_')
        padded = body + '=' * (-len(body) % 4)
        if not re.fullmatch('[A-Za-z0-9_-]{22,}', body) or len(text) not in (len(body), len(padded)):
            raise ValueError('invalid_secret')
        # A valid length does not imply a canonical encoding of these bytes.
        raw = base64.urlsafe_b64decode(padded) if len(body) % 4 != 1 else b''
        if base64.urlsafe_b64encode(raw).decode('ascii') != padded:
            raise ValueError('invalid_secret')
    split_secret(raw)
    return raw


def encode_secret(raw):
    """The form that official clients share: Base64URL for fake TLS, otherwise hex."""
    if split_secret(raw).kind == 'ee':
        return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')
    return raw.hex()


def _block(*parts):
    data = b''.join(parts)
    return struct.pack('>H', len(data)) + data


def _public_key():
    return X25519PrivateKey.generate().public_key().public_bytes_raw()


def _mlkem_key():
    # The shape of an ML-KEM-768 encapsulation key: 768 packed coefficients and a seed.
    pairs = ((_random.randrange(3329), _random.randrange(3329)) for _ in range(384))
    return b''.join((a | b << 12).to_bytes(3, 'little') for a, b in pairs) + os.urandom(32)


def _client_hello(secret, timestamp):
    """The ClientHello of TDLib, so a check meets the same filters on the way as the app.

    The random is an HMAC-SHA256 of the entire record with a zero random. Its last
    four bytes are XORed with the clock. Everything else is ordinary TLS 1.3.
    """
    first, last = (bytes([n << 4 | 10]) * 2 for n in _random.sample(range(16), 2))
    cipher, group, version = (bytes([_random.randrange(16) << 4 | 10]) * 2 for _ in range(3))
    extensions = [struct.pack('>H', number) + _block(*parts) for number, *parts in (
        (0x0000, _block(b'\0', _block(secret.domain))),
        (0x0005, b'\x01\0\0\0\0'),
        (0x000a, _block(group, bytes.fromhex('11ec001d00170018'))),
        (0x000b, b'\x01\0'),
        (0x000d, _block(bytes.fromhex('09040905090604030804040105030805050108060601'))),
        (0x0010, _block(b'\x02h2\x08http/1.1')),
        (0x0012,),
        (0x0017,),
        (0x001b, b'\x02\0\x02'),
        (0x0023,),
        (0x002b, b'\x06', version, b'\x03\x04\x03\x03'),
        (0x002d, b'\x01\x01'),
        (0x0033, _block(group, _block(b'\0'), b'\x11\xec', _block(_mlkem_key(), _public_key()),
                        b'\0\x1d', _block(_public_key()))),
        (0x44cd, _block(b'\x02h2')),
        (0xfe0d, b'\0\0\x01\0\x01', os.urandom(1), _block(_public_key()),
                 _block(os.urandom(144 + 32 * _random.randrange(4)))),
        (0xff01, b'\0'),
    )]
    _random.shuffle(extensions)
    ciphers = bytes.fromhex('130113021303c02bc02fc02cc030cca9cca8c013c014009c009d002f0035')
    body = _block(b'\x03\x03', bytes(32), b'\x20', os.urandom(32), _block(cipher, ciphers), b'\x01\0',
                  _block(first, _block(), *extensions, last, _block(b'\0')))
    record = b'\x16\x03\x01' + _block(b'\x01\0', body)
    digest = hmac.digest(secret.key, record, 'sha256')
    clock = int.from_bytes(digest[28:], 'little') ^ timestamp & 0xffffffff
    client_random = digest[:28] + clock.to_bytes(4, 'little')
    return record[:11] + client_random + record[43:], client_random


async def _read_record(reader, kind):
    head = await reader.readexactly(5)
    size = int.from_bytes(head[3:], 'big')
    if head[:3] != kind or size > _MAX_RECORD:
        raise ValueError('unexpected_record')
    return head + await reader.readexactly(size)


async def _fake_tls(reader, writer, secret):
    """Whether the server proved the key. One that does not know it relays its real website."""
    hello, client_random = _client_hello(secret, int(time.time()))
    writer.write(hello)
    await writer.drain()
    try:
        # The digest covers exactly three records. More would belong to the data stream.
        reply = [await _read_record(reader, kind) for kind in (b'\x16\x03\x03', _CHANGE_CIPHER[:3], _APPLICATION)]
    except ValueError:
        return False
    if len(reply[0]) < 43 or reply[1] != _CHANGE_CIPHER:
        return False
    signed = client_random + reply[0][:11] + bytes(32) + reply[0][43:] + reply[1] + reply[2]
    return hmac.compare_digest(hmac.digest(secret.key, signed, 'sha256'), reply[0][11:43])


class _Records:
    """The data of consecutive TLS records. Their borders have no meaning."""

    def __init__(self, reader):
        self._reader = reader
        self._data = b''

    async def readexactly(self, count):
        while len(self._data) < count:
            self._data += (await _read_record(self._reader, _APPLICATION))[5:]
        data, self._data = self._data[:count], self._data[count:]
        return data


def _request(secret, nonce, padded=False):
    # Intermediate transport, or its padded version for the dd and ee secrets.
    while True:
        header = os.urandom(64)
        if (header[0] != 0xef and header[4:8] != bytes(4) and
                header[:4] not in (b'GET ', b'POST', b'HEAD', b'OPTI', b'PUT ', b'DELE', b'PATC',
                                   b'TRAC', b'CONN', b'\x16\x03\x01\x02', b'\xdd'*4, b'\xee'*4)):
            break

    def stream(material):
        key = hashlib.sha256(material[8:40] + secret).digest()
        return Cipher(algorithms.AES(key), modes.CTR(material[40:56]))

    outgoing = stream(header).encryptor()
    incoming = stream(header[::-1]).decryptor()
    init = header[:56] + struct.pack('<Ih', _PADDED if padded else _INTERMEDIATE, _DC) + header[62:]
    message_id = ((time.time_ns() << 32) // 1_000_000_000) & ~3
    padding = os.urandom(_random.randrange(_MAX_PADDING + 1)) if padded else b''
    frame = struct.pack('<IQQII16s', 40 + len(padding), 0, message_id, 20, _REQUEST, nonce) + padding
    return init[:56] + outgoing.update(init + frame)[56:], incoming


def _unpad(raw):
    """Drop the random tail after a plain message or after a 4-byte transport error."""
    size = 4 if len(raw) < 20 else 20 + int.from_bytes(raw[16:20], 'little')
    return raw[:size] if size <= len(raw) <= size + _MAX_PADDING else b''


def _response(raw, nonce):
    if len(raw) == 4:
        return {-429: 'rate_limited', -403: 'refused', -444: 'dc_unavailable'}.get(
            int.from_bytes(raw, 'little', signed=True), 'transport_error')
    if len(raw) < 76:
        return 'invalid_reply'
    auth, msg, size, kind = struct.unpack_from('<QQII', raw)
    if (auth or msg % 4 != 1 or size != len(raw) - 20 or kind != _RESPONSE
            or not hmac.compare_digest(nonce, raw[24:40]) or raw[40:56] == bytes(16)):
        return 'invalid_reply'
    # Short TL byte string followed by a vector of 64-bit fingerprints.
    length = raw[56]
    offset = (57 + length + 3) & ~3
    if (not 1 <= length <= 8 or not raw[57] or any(raw[57 + length:offset])
            or offset + 8 > len(raw)):
        return 'invalid_reply'
    marker, count = struct.unpack_from('<II', raw, offset)
    if (marker != _VECTOR or not 1 <= count <= 32 or offset + 8 + count*8 != len(raw)
            or not any(raw[offset+8:])):
        return 'invalid_reply'
    return 'response_received'


async def _exchange(address, port, secret, connection):
    secret = split_secret(secret)
    padded = secret.kind != 'plain'
    reader, writer = await asyncio.open_connection(address, port, limit=4096)
    try:
        connection["tcp_connected"] = True
        nonce = os.urandom(16)
        packet, incoming = _request(secret.key, nonce, padded)
        stream = reader
        if secret.kind == 'ee':
            connection["fake_tls_accepted"] = False
            if not await _fake_tls(reader, writer, secret):
                return 'fake_tls_rejected'
            connection["fake_tls_accepted"] = True
            packet = _CHANGE_CIPHER + _APPLICATION + _block(packet)
            stream = _Records(reader)
        writer.write(packet)
        await writer.drain()
        try:
            length = int.from_bytes(incoming.update(await stream.readexactly(4)), 'little')
            if length % 4 and not padded or not 4 <= length <= 512:
                return 'invalid_reply'
            raw = incoming.update(await stream.readexactly(length))
        except ValueError:
            return 'invalid_reply'
        return _response(_unpad(raw) if padded else raw, nonce)
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


async def check(entries, current):
    """Bound both concurrent probes and queued work. Never retry a refusal."""
    results = []
    limited = asyncio.Event()
    queue = iter(entries)

    async def worker():
        for entry in queue:
            connection = dict(tcp_connected=False)
            if limited.is_set():
                results.append((entry, 'not_started', None, connection))
                continue
            current()
            start = time.monotonic()
            try:
                async with asyncio.timeout(_TIMEOUT):
                    ip = await personal_check.resolve_address(entry.endpoint)
                    current()
                    if limited.is_set():
                        results.append((entry, 'not_started', None, connection))
                        continue
                    result = await _exchange(ip, entry.endpoint.port, entry.secret, connection)
            except TimeoutError:
                result = 'timeout'
            except socket.gaierror:
                result = 'dns_error'
            except ConnectionRefusedError:
                result = 'tcp_refused'
            except asyncio.IncompleteReadError:
                result = 'incomplete'
            except (OSError, ValueError):
                result = 'unavailable'
            if result == 'rate_limited':
                limited.set()
            latency = round((time.monotonic() - start)*1000, 2) if result == 'response_received' else None
            connection["checked_at"] = int(time.time())
            results.append((entry, result, latency, connection))

    workers = [asyncio.create_task(worker()) for _ in range(min(2, len(entries)))]
    try:
        await asyncio.gather(*workers)
    finally:
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
    current()
    results.sort(key=lambda item: (item[2] is None, item[2] or 0, item[0].number))
    return results
