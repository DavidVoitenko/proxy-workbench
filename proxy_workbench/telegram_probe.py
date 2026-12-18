"""One initial MTProto exchange with an explicitly selected, owner-operated MTProxy.

Only req_pq_multi is emitted. No key negotiation, login, user messages or
forwarding. The nonce correlates the response and does not authenticate Telegram.
See https://core.telegram.org/mtproto/{mtproto-transports,auth_key,description}.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import hashlib
import hmac
import os
import socket
import struct
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from . import personal_check


_TIMEOUT = 5
_DC = 2
_REQUEST = 0xbe7e8ef1
_RESPONSE = 0x05162463
_VECTOR = 0x1cb5c415


def _request(secret, nonce):
    # Fixed intermediate transport with a plain 16-byte MTProxy secret.
    while True:
        header = os.urandom(64)
        if (header[0] != 0xef and header[4:8] != bytes(4) and
                header[:4] not in (b'GET ', b'POST', b'HEAD', b'OPTI', b'PUT ', b'DELE', b'PATC',
                                   b'TRAC', b'CONN', b'\xdd'*4, b'\xee'*4)):
            break

    def stream(material):
        key = hashlib.sha256(material[8:40] + secret).digest()
        return Cipher(algorithms.AES(key), modes.CTR(material[40:56]))

    outgoing = stream(header).encryptor()
    incoming = stream(header[::-1]).decryptor()
    init = header[:56] + struct.pack('<Ih', 0xeeeeeeee, _DC) + header[62:]
    message_id = ((time.time_ns() << 32) // 1_000_000_000) & ~3
    frame = struct.pack('<IQQII16s', 40, 0, message_id, 20, _REQUEST, nonce)
    return init[:56] + outgoing.update(init + frame)[56:], incoming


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
    reader, writer = await asyncio.open_connection(address, port, limit=4096)
    try:
        connection["tcp_connected"] = True
        nonce = os.urandom(16)
        packet, incoming = _request(secret, nonce)
        writer.write(packet)
        await writer.drain()
        length = int.from_bytes(incoming.update(await reader.readexactly(4)), 'little')
        if length % 4 or not 4 <= length <= 512:
            return 'invalid_reply'
        return _response(incoming.update(await reader.readexactly(length)), nonce)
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
