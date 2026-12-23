"""Read and re-cut the first TLS flight without a TLS library.

Layouts: RFC 8446 sections 4.1.2 (ClientHello) and 5.1 (records), RFC 6066
section 3 (server_name), RFC 7301 (ALPN). A post-quantum key share makes the
message larger than one TCP segment, so every function accepts a flight that
arrived in several records.
"""
from __future__ import annotations

from dataclasses import dataclass, field


MAX_HELLO = 64 * 1024
MAX_RECORD = 16 * 1024          # RFC 8446 section 5.1: the plaintext limit of one record
_HANDSHAKE, _CHANGE_CIPHER_SPEC, _CLIENT_HELLO = 22, 20, 1
_SERVER_NAME, _ALPN = 0, 16


class NotHello(ValueError):
    """The bytes are not a well-formed ClientHello."""


class Incomplete(NotHello):
    """A valid beginning of a ClientHello. More bytes are needed."""


@dataclass(frozen=True)
class Hello:
    """Positions inside one flight. `message` offsets start at the handshake type byte."""

    message: bytes = field(repr=False)          # handshake payload of the records, joined
    records: tuple[tuple[int, int], ...]        # (raw offset of the payload, its length)
    end: int                                    # raw offset after the last record of the message
    sni: str | None = field(default=None, repr=False)
    sni_at: int | None = None                   # message offset of the first byte of the name
    alpn: tuple[str, ...] = ()

    def raw(self, offset):
        """The position in the flight of a message offset. A boundary belongs to the later record."""
        for start, size in self.records:
            if offset < size:
                return start + offset
            offset -= size
        return self.end


class _Reader:
    def __init__(self, data, pos, end):
        self.data, self.pos, self.end = data, pos, end

    def take(self, size):
        start, self.pos = self.pos, self.pos + size
        if self.pos > self.end:
            raise NotHello('length')
        return start

    def number(self, size):
        start = self.take(size)
        return int.from_bytes(self.data[start:start + size], 'big')

    def block(self, size):
        """A nested reader for a vector with a `size`-byte length prefix."""
        length = self.number(size)
        start = self.take(length)
        return _Reader(self.data, start, start + length)

    def __bool__(self):
        return self.pos < self.end


def _join(data):
    """Handshake payload, its records and the raw end. Rejects foreign bytes as early as possible."""
    pos, payload, records, need = 0, bytearray(), [], None
    # The second ClientHello after a HelloRetryRequest follows a dummy change_cipher_spec record.
    if data[:1] == bytes([_CHANGE_CIPHER_SPEC]):
        if data[1:2] not in (b'', b'\3') or not b'\0\1\1'.startswith(data[3:6]):
            raise NotHello('record')
        if len(data) < 6:
            raise Incomplete
        pos = 6
    while need is None or len(payload) < need:
        header = data[pos:pos + 5]
        if (header and header[0] != _HANDSHAKE) or (len(header) > 1 and header[1] != 3):
            raise NotHello('record')
        if len(header) < 5:
            raise Incomplete
        size = int.from_bytes(header[3:], 'big')
        if not 0 < size <= MAX_RECORD:
            raise NotHello('record')
        chunk = data[pos + 5:pos + 5 + size]
        payload += chunk
        if payload and payload[0] != _CLIENT_HELLO:
            raise NotHello('handshake')
        if len(payload) >= 4:
            need = 4 + int.from_bytes(payload[1:4], 'big')
            if need > MAX_HELLO:
                raise NotHello('length')
        if len(chunk) < size:
            raise Incomplete
        records.append((pos + 5, size))
        pos += 5 + size
    return bytes(payload), tuple(records), pos, need


def _names(reader):
    """The host_name entry of a server_name extension and its position."""
    entries = reader.block(2)
    while entries:
        kind, name = entries.number(1), entries.block(2)
        if kind == 0:
            text = entries.data[name.pos:name.end]
            if not text or not text.isascii():
                raise NotHello('server_name')
            return text.decode('ascii'), name.pos
    return None, None


def _protocols(reader):
    items, result = reader.block(2), []
    while items:
        item = items.block(1)
        result.append(items.data[item.pos:item.end].decode('latin-1'))
    return tuple(result)


def parse(data):
    """The ClientHello at the start of `data`. Raises Incomplete or NotHello."""
    message, records, end, size = _join(bytes(data))
    reader = _Reader(message, 4, size)
    reader.take(2 + 32)                         # legacy_version, random
    reader.block(1)                             # legacy_session_id
    reader.block(2)                             # cipher_suites
    reader.block(1)                             # legacy_compression_methods
    sni, sni_at, alpn = None, None, ()
    extensions = reader.block(2) if reader else ()
    while extensions:
        kind, body = extensions.number(2), extensions.block(2)
        if kind == _SERVER_NAME:
            sni, sni_at = _names(body)
        elif kind == _ALPN:
            alpn = _protocols(body)
    return Hello(message, records, end, sni, sni_at, alpn)


def missing(data):
    """True while `data` can still become a complete ClientHello."""
    try:
        _join(bytes(data))
    except Incomplete:
        return True
    except NotHello:
        pass
    return False


def fragment(data, cuts):
    """Re-cut the ClientHello into more TLS records at the given message offsets.

    The handshake message stays byte for byte the same, so the transcript hash
    of the connection does not change. Existing record boundaries are kept, and
    so are the bytes around the message (change_cipher_spec, early data).
    """
    data = bytes(data)
    message, records, end, _ = _join(data)
    edges, offset = {0, len(message)}, 0
    for _, size in records:
        offset += size
        edges.add(offset)
    edges = sorted(edges | {cut for cut in cuts if 0 < cut < len(message)})
    head = records[0][0] - 5
    prefix = data[head:head + 3]                # content type and legacy_record_version
    body = b''.join(prefix + (stop - start).to_bytes(2, 'big') + message[start:stop]
                    for start, stop in zip(edges, edges[1:]))
    return data[:head] + body + data[end:]
