"""STUN and TURN by RFC 8489 and RFC 8656: messages, credentials and transactions.

Functions work on bytes and parse strictly. `Session` is one connection to a
server with retransmission and authentication; `turn_relay` builds on it.
"""
from __future__ import annotations

import asyncio
import binascii
from dataclasses import dataclass, field
import errno
import hashlib
import hmac
import ipaddress
import os
import ssl
import struct
import unicodedata

from ..nodes.model import UnblockError


MAGIC = 0x2112A442
_MAGIC = struct.pack('!I', MAGIC)
_FINGERPRINT_XOR = 0x5354554E
_COOKIE = b'obMatJos2'          # RFC 8489 section 9.2: the nonce cookie of a server with security features

REQUEST, INDICATION, SUCCESS, ERROR = range(4)

BINDING = 0x001
ALLOCATE = 0x003
REFRESH = 0x004
SEND = 0x006
DATA = 0x007
CREATE_PERMISSION = 0x008
CHANNEL_BIND = 0x009

ATTR_USERNAME = 0x0006
ATTR_INTEGRITY = 0x0008
ATTR_ERROR_CODE = 0x0009
ATTR_CHANNEL_NUMBER = 0x000C
ATTR_LIFETIME = 0x000D
ATTR_PEER_ADDRESS = 0x0012
ATTR_DATA = 0x0013
ATTR_REALM = 0x0014
ATTR_NONCE = 0x0015
ATTR_RELAYED_ADDRESS = 0x0016
ATTR_ADDRESS_FAMILY = 0x0017
ATTR_TRANSPORT = 0x0019
ATTR_INTEGRITY_SHA256 = 0x001C
ATTR_PASSWORD_ALGORITHM = 0x001D
ATTR_USERHASH = 0x001E
ATTR_MAPPED_ADDRESS = 0x0020
ATTR_XOR_MAPPED_ADDRESS = 0x0020
ATTR_PLAIN_MAPPED_ADDRESS = 0x0001
ATTR_PASSWORD_ALGORITHMS = 0x8002
ATTR_ALTERNATE_DOMAIN = 0x8003
ATTR_ALTERNATE_SERVER = 0x8023
ATTR_FINGERPRINT = 0x8028

MD5, SHA256 = 1, 2              # RFC 8489 section 18.5, password algorithms
FIRST_CHANNEL, LAST_CHANNEL = 0x4000, 0x4FFF
UDP_PROTOCOL = 17
_LONGEST = 763                  # RFC 8489 sections 14.9 and 14.10: bytes of a realm or a nonce


class StunError(ValueError):
    """The bytes are not a valid STUN or ChannelData message."""


@dataclass(frozen=True)
class Message:
    """A parsed message. The representation leaves out attributes: they carry the account."""

    method: int
    kind: int
    transaction: bytes
    attributes: tuple = field(repr=False)
    raw: bytes = field(repr=False)
    offsets: dict = field(repr=False, default_factory=dict)

    def get(self, attribute):
        """The first value: RFC 8489 lets a receiver ignore duplicates."""
        return next((value for kind, value in self.attributes if kind == attribute), None)

    def get_all(self, attribute):
        return [value for kind, value in self.attributes if kind == attribute]


def message_type(method, kind):
    """RFC 8489 figure 3: the two class bits sit inside the twelve method bits."""
    return ((method & 0xF80) << 2 | (method & 0x070) << 1 | method & 0x00F
            | (kind & 2) << 7 | (kind & 1) << 4)


def split_type(value):
    method = (value & 0x3E00) >> 2 | (value & 0x00E0) >> 1 | value & 0x000F
    return method, (value & 0x0100) >> 7 | (value & 0x0010) >> 4


def _attribute(kind, value):
    if len(value) > 0xFFFF:
        raise StunError('attribute_too_long')
    return struct.pack('!HH', kind, len(value)) + value + bytes(-len(value) % 4)


def _digest(raw, end, size, key, name):
    """HMAC over the message before the attribute, with the length ending right after it."""
    head = raw[:2] + struct.pack('!H', end - 20 + 4 + size) + raw[4:end]
    return hmac.new(key, head, name).digest()


def encode(method, kind, attributes=(), *, transaction=None, key=None, sha256=False, fingerprint=False):
    """One message. `key` adds MESSAGE-INTEGRITY, or MESSAGE-INTEGRITY-SHA256 with `sha256`.

    A `(host, port)` value becomes an XOR address: for IPv6 it depends on the transaction.
    """
    transaction = os.urandom(12) if transaction is None else transaction
    if len(transaction) != 12:
        raise StunError('invalid_transaction')
    body = b''.join(_attribute(name, encode_address(*value, transaction) if type(value) is tuple else value)
                    for name, value in attributes)
    name, size, algorithm = (ATTR_INTEGRITY_SHA256, 32, 'sha256') if sha256 else (ATTR_INTEGRITY, 20, 'sha1')
    total = len(body) + (4 + size if key is not None else 0) + (8 if fingerprint else 0)
    if total > 0xFFFF:
        raise StunError('message_too_long')
    raw = struct.pack('!HH', message_type(method, kind), total) + _MAGIC + transaction + body
    if key is not None:
        raw += _attribute(name, _digest(raw, len(raw), size, key, algorithm))
    if fingerprint:
        raw += _attribute(ATTR_FINGERPRINT, struct.pack('!I', binascii.crc32(raw) ^ _FINGERPRINT_XOR))
    return raw


def decode(data):
    """Parse exactly one message. Trailing bytes, overruns and a wrong FINGERPRINT are errors."""
    raw = bytes(data)
    if len(raw) < 20 or raw[0] & 0xC0 or raw[4:8] != _MAGIC:
        raise StunError('not_stun')
    kind, length = struct.unpack_from('!HH', raw)
    if length % 4 or length != len(raw) - 20:
        raise StunError('invalid_length')
    attributes, offsets, position, allowed = [], {}, 20, None
    while position < len(raw):
        name, size = struct.unpack_from('!HH', raw, position)
        end = position + 4 + size
        if end > len(raw):
            raise StunError('invalid_attribute')
        # Attributes after an integrity attribute are not covered by it, so they are ignored.
        if allowed is None or name in allowed:
            attributes.append((name, raw[position + 4:end]))
            offsets.setdefault(name, position)
            if name == ATTR_INTEGRITY:
                allowed = {ATTR_INTEGRITY_SHA256, ATTR_FINGERPRINT}
            elif name == ATTR_INTEGRITY_SHA256:
                allowed = {ATTR_FINGERPRINT}
            elif name == ATTR_FINGERPRINT:
                allowed = set()
        position = end + -size % 4
    method, group = split_type(kind)
    message = Message(method, group, raw[8:20], tuple(attributes), raw, offsets)
    if ATTR_FINGERPRINT in offsets and not _fingerprint_matches(message):
        raise StunError('invalid_fingerprint')
    return message


def _fingerprint_matches(message):
    at = message.offsets[ATTR_FINGERPRINT]
    head = message.raw[:2] + struct.pack('!H', at - 20 + 8) + message.raw[4:at]
    return message.get(ATTR_FINGERPRINT) == struct.pack('!I', binascii.crc32(head) ^ _FINGERPRINT_XOR)


def verify(message, key, *, require_sha256=False):
    """True or False for the strongest integrity attribute present, None when there is none.

    TURN does not define a truncated SHA-256 value, so only the full 32 bytes are accepted.
    """
    for name, size, algorithm in ((ATTR_INTEGRITY_SHA256, 32, 'sha256'), (ATTR_INTEGRITY, 20, 'sha1')):
        if name in message.offsets:
            value = message.get(name)
            return len(value) == size and hmac.compare_digest(
                value, _digest(message.raw, message.offsets[name], size, key, algorithm))
        if require_sha256:
            return None
    return None


def opaque(text):
    """RFC 8265 OpaqueString: NFC, other spaces become ASCII spaces, no control characters."""
    text = ''.join(' ' if unicodedata.category(c) == 'Zs' else c for c in text)
    text = unicodedata.normalize('NFC', text)
    if not text or any(unicodedata.category(c) == 'Cc' for c in text):
        raise StunError('invalid_text')
    return text


def long_term_key(username, realm, password, algorithm=MD5):
    """RFC 8489 sections 9.2.2 and 18.5.1. `realm` is the raw attribute value."""
    text = opaque(username).encode() + b':' + bytes(realm) + b':' + opaque(password).encode()
    if algorithm == SHA256:
        return hashlib.sha256(text).digest()
    if algorithm == MD5:
        return hashlib.md5(text, usedforsecurity=False).digest()
    raise StunError('unsupported_algorithm')


def user_hash(username, realm):
    return hashlib.sha256(opaque(username).encode() + b':' + bytes(realm)).digest()


def security_features(nonce):
    """(password algorithms, username anonymity) as announced by the nonce cookie."""
    if not nonce.startswith(_COOKIE) or len(nonce) < 13:
        return False, False
    try:
        bits = binascii.a2b_base64(nonce[9:13], strict_mode=True)
    except binascii.Error:
        return False, False
    return bool(bits[0] & 0x80), bool(bits[0] & 0x40)


def password_algorithms(value):
    """Algorithm numbers in the server's order."""
    result, position = [], 0
    while position < len(value):
        if position + 4 > len(value):
            raise StunError('invalid_attribute')
        number, size = struct.unpack_from('!HH', value, position)
        position += 4 + size + -size % 4
        result.append(number)
    return result


@dataclass(frozen=True, repr=False)
class LongTerm:
    """Long-term credentials bound to the realm and nonce of the last challenge."""

    username: str
    realm: bytes
    nonce: bytes
    key: bytes
    algorithm: int
    algorithms: bytes | None        # the server's list, echoed so that nobody can shorten it
    anonymous: bool

    @classmethod
    def answer(cls, challenge, username, password, previous=None):
        """Credentials for a 401 or 438 response, RFC 8489 section 9.2.5."""
        realm = challenge.get(ATTR_REALM) or (previous.realm if previous else None)
        nonce = challenge.get(ATTR_NONCE)
        listed, algorithm = challenge.get(ATTR_PASSWORD_ALGORITHMS), MD5
        # All three are sent back, so an endless one would not fit into the next request.
        if not realm or not nonce or max(len(realm), len(nonce), len(listed or b'')) > _LONGEST:
            raise StunError('invalid_challenge')
        announced, anonymous = security_features(nonce)
        if announced and listed is None:
            raise StunError('downgrade')
        if listed is not None:
            algorithm = next((item for item in password_algorithms(listed) if item in (MD5, SHA256)), None)
        key = long_term_key(username, realm, password, algorithm)
        return cls(username, realm, nonce, key, algorithm, listed, anonymous)

    @property
    def sha256(self):
        """A server that lists algorithms gets MESSAGE-INTEGRITY-SHA256 only."""
        return self.algorithms is not None

    def attributes(self):
        who = ((ATTR_USERHASH, user_hash(self.username, self.realm)) if self.anonymous
               else (ATTR_USERNAME, opaque(self.username).encode()))
        result = [who, (ATTR_REALM, self.realm), (ATTR_NONCE, self.nonce)]
        if self.algorithms is not None:
            result += [(ATTR_PASSWORD_ALGORITHMS, self.algorithms),
                       (ATTR_PASSWORD_ALGORITHM, struct.pack('!HH', self.algorithm, 0))]
        return result


def _mask(transaction):
    return _MAGIC + transaction


def encode_address(host, port, transaction):
    """XOR-MAPPED-ADDRESS, XOR-PEER-ADDRESS and XOR-RELAYED-ADDRESS share this form."""
    packed = ipaddress.ip_address(host).packed
    return (struct.pack('!BBH', 0, 1 if len(packed) == 4 else 2, port ^ MAGIC >> 16)
            + bytes(a ^ b for a, b in zip(packed, _mask(transaction))))


def decode_address(value, transaction):
    host, port = _address(value)
    return (str(ipaddress.ip_address(bytes(a ^ b for a, b in zip(host, _mask(transaction))))),
            port ^ MAGIC >> 16)


def decode_plain_address(value):
    """ALTERNATE-SERVER is encoded like MAPPED-ADDRESS, without XOR."""
    host, port = _address(value)
    return str(ipaddress.ip_address(host)), port


def encode_plain_address(host, port):
    packed = ipaddress.ip_address(host).packed
    return struct.pack('!BBH', 0, 1 if len(packed) == 4 else 2, port) + packed


def mapped_address(message):
    """Return `(host, port)` from XOR-MAPPED-ADDRESS or plain MAPPED-ADDRESS, or None."""
    value = message.get(ATTR_XOR_MAPPED_ADDRESS)
    if value is not None:
        try:
            return decode_address(value, message.transaction)
        except StunError:
            pass
    value = message.get(ATTR_PLAIN_MAPPED_ADDRESS)
    if value is not None:
        try:
            return decode_plain_address(value)
        except StunError:
            pass
    return None


def _address(value):
    if len(value) not in (8, 20) or value[1] != (1 if len(value) == 8 else 2):
        raise StunError('invalid_address')
    return value[4:], struct.unpack_from('!H', value, 2)[0]


def encode_error(code, reason=''):
    return struct.pack('!HBB', 0, code // 100, code % 100) + reason.encode()


def error_code(message):
    """300 to 699, or None for a missing or malformed ERROR-CODE. The server's text is not used."""
    value = message.get(ATTR_ERROR_CODE)
    if value is None or len(value) < 4 or not 3 <= value[2] & 7 <= 6 or value[3] > 99:
        return None
    return (value[2] & 7) * 100 + value[3]


def alternates(message):
    """Servers and the certificate name of a 300 response. The caller checks its signature."""
    try:
        servers = [decode_plain_address(value) for value in message.get_all(ATTR_ALTERNATE_SERVER)]
        domain = message.get(ATTR_ALTERNATE_DOMAIN)
        return servers, domain.decode('ascii') if domain else None
    except (StunError, UnicodeError):
        return [], None


def number(message, attribute):
    """A 32-bit value such as LIFETIME, or None."""
    value = message.get(attribute)
    return struct.unpack('!I', value)[0] if value is not None and len(value) == 4 else None


def channel_data(channel, data, *, stream=False):
    """RFC 8656 section 12.5: padded to four bytes over TCP and TLS, the length stays unpadded."""
    if len(data) > 0xFFFF:
        raise StunError('message_too_long')
    return struct.pack('!HH', channel, len(data)) + data + (bytes(-len(data) % 4) if stream else b'')


def is_channel_data(data):
    return len(data) >= 4 and 0x40 <= data[0] <= 0x4F


def split_channel_data(data):
    """(channel, payload). A datagram may carry padding, never less than the claimed length."""
    if not is_channel_data(data):
        raise StunError('not_channel_data')
    channel, length = struct.unpack_from('!HH', data)
    if length > len(data) - 4:
        raise StunError('invalid_length')
    return channel, bytes(data[4:4 + length])


class Deframer:
    """Cut a TCP or TLS byte stream into STUN and ChannelData messages."""

    def __init__(self):
        self._buffer = bytearray()

    def feed(self, data):
        """Complete frames in order. Anything else in the stream cannot be resynchronised."""
        self._buffer += data
        frames, position = [], 0
        while len(self._buffer) - position >= 4:
            first, length = struct.unpack_from('!HH', self._buffer, position)
            if first < 0x4000:
                size = 20 + length
                if length % 4:
                    raise StunError('invalid_length')
            elif first <= LAST_CHANNEL:
                size = 4 + length + -length % 4
            else:
                raise StunError('not_stun')
            if len(self._buffer) - position < size:
                break
            frames.append(bytes(self._buffer[position:position + size]))
            position += size
        del self._buffer[:position]
        return frames


#: Error responses of RFC 8489 and RFC 8656 section 19 as closed codes.
_REFUSALS = {300: 'turn_redirect', 400: 'turn_bad_request', 403: 'turn_forbidden', 420: 'turn_bad_request',
             437: 'turn_lost', 440: 'turn_family_unsupported', 441: 'turn_auth_failed',
             442: 'turn_transport_unsupported', 443: 'turn_family_unsupported', 486: 'turn_quota',
             508: 'turn_capacity'}
_CHALLENGES = {'downgrade': 'turn_downgrade', 'unsupported_algorithm': 'turn_algorithm_unsupported'}
_NETWORK_ERRORS = frozenset({errno.ECONNREFUSED, errno.ECONNRESET, errno.ENETUNREACH, errno.EHOSTUNREACH,
                             errno.EADDRNOTAVAIL, errno.ENETDOWN})
# ERROR_NETWORK, HOST, PROTOCOL and PORT_UNREACHABLE: overlapped I/O reports them without an errno
# of their own, and asyncio on Windows stops reading a socket after such an error.
_WINDOWS_ERRORS = range(1231, 1235)


class Refusal(UnblockError):
    """An error response. Keeps the numbers the client acts on, not the server's text."""

    def __init__(self, reply, verified):
        self.status = error_code(reply)
        code = _REFUSALS.get(self.status, 'turn_server_error')
        if self.status == 403 and reply.method in (CREATE_PERMISSION, CHANNEL_BIND):
            code = 'turn_peer_forbidden'
        super().__init__(code)
        self.alternates, self.domain = [], None
        if self.status == 300 and verified:         # an unsigned redirect could point anywhere
            self.alternates, self.domain = alternates(reply)


class _Datagram(asyncio.DatagramProtocol):
    def __init__(self, link):
        self.link = link

    def datagram_received(self, data, _address):
        self.link.frame(data)

    def error_received(self, error):
        if (isinstance(error, ConnectionError) or getattr(error, 'errno', None) in _NETWORK_ERRORS
                or getattr(error, 'winerror', None) in _WINDOWS_ERRORS):
            self.link.trouble()

    def connection_lost(self, _error):
        self.link.lost()


class _Stream(asyncio.Protocol):
    def __init__(self, link):
        self.link, self.frames = link, Deframer()

    def data_received(self, data):
        try:
            for frame in self.frames.feed(data):
                self.link.frame(frame)
        except StunError:
            self.link.lost('turn_bad_response')

    def connection_lost(self, _error):
        self.link.lost()


@dataclass(frozen=True, repr=False)
class _Pending:
    method: int
    auth: LongTerm | None
    future: asyncio.Future

    def resolve(self, reply, verified):
        if not self.future.done():
            self.future.set_result((reply, verified))


class Session:
    """One connection to a server: transactions, retransmission and the long-term credential steps.

    A subclass receives relayed data in `channel_data` and `indication`.
    """

    def __init__(self, username, password, *, stream, rto=0.5, doubt=1.0):
        self.username, self.password, self.stream, self.rto, self.doubt = username, password, stream, rto, doubt
        self.transport = self.auth = self.error = None
        self.pending, self.seen, self.accepted, self.tampered = {}, 0.0, False, False

    def channel_data(self, channel, payload):
        """Data of a bound channel."""

    def indication(self, message):
        """A message without a transaction."""

    def trouble(self):
        """ICMP or a local network error on UDP."""
        self.lost('turn_unreachable')

    # Transport

    async def connect(self, address, *, tls=None, server_name=None, fingerprint=None):
        """UDP, or TCP with an optional TLS context. `fingerprint` is the SHA-256 of the certificate."""
        loop = asyncio.get_running_loop()
        try:
            if not self.stream:
                self.transport, _ = await loop.create_datagram_endpoint(lambda: _Datagram(self), remote_addr=address)
                return
            self.transport, _ = await loop.create_connection(
                lambda: _Stream(self), *address, ssl=tls, server_hostname=server_name if tls else None)
        except ssl.SSLError:
            raise UnblockError('turn_tls_failed') from None
        except OSError:
            raise UnblockError('turn_unreachable') from None
        if tls and fingerprint:
            shown = self.transport.get_extra_info('ssl_object').getpeercert(binary_form=True) or b''
            if not hmac.compare_digest(hashlib.sha256(shown).hexdigest(), fingerprint):
                raise UnblockError('turn_tls_failed')

    def write(self, packet):
        if self.error is None and not self.transport.is_closing():
            (self.transport.write if self.stream else self.transport.sendto)(packet)

    def lost(self, code='turn_lost'):
        """The connection ended. Every waiting request fails now."""
        if self.error is None:
            self.error = UnblockError(code)
        for waiter in self.pending.values():
            if not waiter.future.done():
                waiter.future.set_exception(UnblockError(self.error.code))

    def frame(self, data):
        """One message from the server. Malformed ones and unknown transactions are dropped."""
        try:
            if is_channel_data(data):
                self.channel_data(*split_channel_data(data))
                return
            message = decode(data)
            if message.kind in (SUCCESS, ERROR):
                self._reply(message)
            elif message.kind == INDICATION:
                self.indication(message)
        except StunError:
            return

    # Requests

    async def _exchange(self, method, attributes, timeout):
        """One transaction. Over UDP the same bytes are sent again, RFC 8489 section 6.2.1."""
        loop, auth, transaction = asyncio.get_running_loop(), self.auth, os.urandom(12)
        packet = encode(method, REQUEST, [*attributes, *(auth.attributes() if auth else ())],
                        transaction=transaction, key=auth.key if auth else None, sha256=bool(auth and auth.sha256))
        waiter = self.pending[transaction] = _Pending(method, auth, loop.create_future())
        deadline, interval = loop.time() + timeout, timeout if self.stream else self.rto
        try:
            while self.error is None:
                self.write(packet)
                await asyncio.wait({waiter.future}, timeout=max(0, min(interval, deadline - loop.time())))
                if waiter.future.done():
                    return waiter.future.result()
                if loop.time() >= deadline:
                    raise UnblockError(self.silence())
                interval *= 2
            raise UnblockError(self.error.code)
        finally:
            del self.pending[transaction]
            if waiter.future.done() and not waiter.future.cancelled():
                waiter.future.exception()       # a failure that nobody awaited is already handled

    def _reply(self, reply):
        waiter = self.pending.get(reply.transaction)
        if waiter is None or reply.method != waiter.method:
            return
        status = error_code(reply) if reply.kind == ERROR else None
        if reply.kind == ERROR and status is None:
            return
        checked = verify(reply, waiter.auth.key, require_sha256=waiter.auth.sha256) if waiter.auth else None
        if checked or waiter.auth is None or status in (401, 438):
            self.seen = asyncio.get_running_loop().time()       # a forged answer is no sign of life
            waiter.resolve(reply, bool(checked))
        elif checked is None and status is not None:
            # Real servers leave some refusals unsigned. RFC 8489 distrusts them, so an
            # authenticated answer still wins if it comes shortly after.
            if self.stream:
                waiter.resolve(reply, False)
            else:
                asyncio.get_running_loop().call_later(self.doubt, waiter.resolve, reply, False)
        elif self.stream:
            self.lost('turn_integrity')
        else:
            self.tampered = True

    def silence(self):
        """The code of a timeout: no answer at all, or only answers signed with another key."""
        return 'turn_integrity' if self.tampered else 'turn_unreachable'

    async def request(self, method, *attributes, timeout):
        """A transaction with the 401 and 438 steps of the long-term mechanism."""
        retried = False
        for _ in range(4):
            used = self.auth
            reply, verified = await self._exchange(method, attributes, timeout)
            if reply.kind == SUCCESS:
                self.accepted, self.tampered = True, False
                return reply
            status = error_code(reply)
            if status not in (401, 438):
                raise Refusal(reply, verified)
            fresh = self._answer(reply, used)
            if status == 401 and used is not None and used.realm == fresh.realm:
                # The same account again would be the same refusal, except for a server
                # that reports an old nonce as 401 on an account it already accepted.
                if retried or not self.accepted or used.nonce == fresh.nonce:
                    raise UnblockError('turn_auth_failed')
                retried = True
            self.auth = fresh
        raise UnblockError('turn_auth_failed')

    def _answer(self, challenge, previous):
        try:
            return LongTerm.answer(challenge, self.username, self.password, previous)
        except StunError as error:
            raise UnblockError(_CHALLENGES.get(str(error), 'turn_bad_response')) from None
