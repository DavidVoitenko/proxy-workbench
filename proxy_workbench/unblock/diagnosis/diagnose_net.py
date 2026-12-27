"""One-shot network measurements for `diagnose`.

Every method returns a closed outcome and raises nothing except cancellation, so
the reasoning can be tested without a network. Connections are always direct:
environment proxies are ignored. A redirect is reported and not followed here, and
there are no cookies or saved bodies.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import errno
from functools import lru_cache
import hashlib
import hmac
import http.client
import io
import ipaddress
import math
import re
import secrets
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base.socket_address import socket_address
from proxy_workbench.network.dns import lab as dns_lab
from proxy_workbench.base.http_outcomes import verification_form
from ..nodes.model import UnblockError, host as validate_host, port as validate_port


#: Public DNS-over-HTTPS services. Both certificates cover the literal address, so
#: neither service depends on the DNS under test. The name is only the QUIC SNI.
RESOLVERS = (('1.1.1.1', 'one.one.one.one'), ('8.8.8.8', 'dns.google'))
#: The same services for a network that has only IPv6.
RESOLVERS6 = (('2606:4700:4700::1111', 'one.one.one.one'), ('2001:4860:4860::8888', 'dns.google'))
#: Bytes in both directions that show a connection outlived the 16-20 KiB freeze
#: (net4people/bbs#490 reports 14 to 34 KiB depending on the operator).
SAMPLE = 40 * 1024
#: The other side finished or refused a TLS handshake itself, so the network let it through.
ANSWERED = frozenset({'ok', 'untrusted', 'expired', 'mismatch', 'alert'})

_HEADER = 64 * 1024             # the page of gemini.google.com comes with 27 KiB of headers
_PADDING = 4096
_MEDIA = 'application/dns-message'
_RESERVED = b'\x0a\x1a\x2a\x3a'
_V1 = b'\x00\x00\x00\x01'
_SALT = bytes.fromhex('38762cf7f55934b34d179ae6a4c80cadccbb7f0a')   # RFC 9001 section 5.2

#: Published block pages: OONI blocking-fingerprints, fingerprints_http.csv.
_BLOCK_HOSTS = (
    'warning.rt.ru', 'block.rt.ru', 'block.ip.center.rt.ru', 'blocked.mts.ru', 'unblock.mts.ru',
    'blackhole.beeline.ru', 'm.megafonpro.ru', 'forbidden.yota.ru', 't2blocked.com', 'blocked.tinkoff.ru',
    'lawfilter.ertelecom.ru', 'fz139.ttk.ru', 'blocked.mgts.ru', 'block.mgts.ru', 'blocked.netbynet.ru',
    'blocked.akado.ru', 'site-blocked.ru', 'erblock.crimea.com', 'reestr.mitc.uz', 'internetpositif.uzone.id',
    'internet-positif.org', 'mercusuar.uzone.id', 'lamanlabuh.aduankonten.id', 'blockpage.xl.co.id',
    'lighthouse.du.ae',
)
_BLOCK_PATHS = ('vk.com/blank.php?rkn=', 'internet.mts.by/blocked', 'www.a1.by/mininfo',
                'www.ufanet.ru/blocking.html', 'internetbaik.telkomsel.com/block')
_BLOCK_TEXT = (
    'eais.rkn.gov.ru', 'subblock.mts.ru', 'данный ресурс включен в единый реестр',
    'доступ к запрашиваемому ресурсу закрыт', 'доступ к сайту ограничен в соответствии с федеральными законами',
    'доступ к ресурсу ограничен', 'доступ к данному ресурсу закрыт', 'доступ к данному ресурсу ограничен',
    'доступ к ресурсу заблокирован', 'доступ к сайту заблокирован', 'iframe src="http://10.10', 'peyvandha.ir/1-2',
    'internet.ir/1-2', 'trustpositif.kominfo.go.id', 'internetpositif.uzone.id', 'proxy.etisalat.ae/',
    'administration measure has been taken', 'bu siteye erişim engellenmiştir',
    'access to this website has been blocked', 'blocked by your internet service provider',
    'this site has been blocked by order', 'blocked by your network administrator',
)


@dataclass(frozen=True)
class DNS:
    outcome: str
    addresses: tuple[str, ...] = ()

    @property
    def answered(self):
        """A complete DNS answer, including a negative one."""
        return self.outcome in ('ok', 'nxdomain', 'no_data')


@dataclass(frozen=True)
class HTTP:
    """`size` counts raw bytes in both directions, TLS included. Status zero: no response head."""

    status: int = 0
    size: int = 0
    outcome: str = 'complete'       # complete, sample, truncated, stalled, slow, reset, invalid
    block_page: bool = False
    captcha: bool = False
    h3: bool = False
    retry_after: int | None = None
    padded: bool = False            # stopped while small requests were filling the connection
    target: tuple[str, int] | None = None       # host and port of an absolute redirect, the rest is not kept
    found: str | None = None        # what `Ask.find` matched in the redirect or the page, the rest is not kept


@dataclass(frozen=True)
class Ask:
    """One small request to a known address of a service instead of its front page.

    `find` is a pattern for the redirect and the page. It keeps the group that matched, or the whole match.
    """

    path: str = '/'
    method: str = 'GET'
    find: re.Pattern | None = None
    deadline: float | None = None  # Loop time. Preserve a partial response before a caller's outer timeout.


@dataclass(frozen=True)
class Visit:
    """One connection. A stage that was not reached is None."""

    tcp: str
    tls: str | None = None
    http: HTTP | None = None
    early: bool = field(default=False, compare=False)   # the TLS alert was the first thing that came back


@dataclass(frozen=True)
class Certificate:
    issuer: str
    leaf: str
    covers: bool


class _Stop(Exception):
    def __init__(self, outcome):
        super().__init__(outcome)
        self.outcome = outcome


_UNREACHABLE = frozenset(getattr(errno, name) for name in (
    'ENETUNREACH', 'EHOSTUNREACH', 'ENETDOWN', 'EADDRNOTAVAIL', 'EAFNOSUPPORT') if hasattr(errno, name))
#: Raw codes that the Windows event loop does not turn into a specific exception.
_WINDOWS = {64: 'reset', 121: 'timeout', 1225: 'refused', 1231: 'unreachable', 1232: 'unreachable', 1234: 'refused'}


def _socket_outcome(exc):
    if isinstance(exc, TimeoutError):
        return 'timeout'
    if isinstance(exc, ConnectionRefusedError):
        return 'refused'
    if isinstance(exc, ConnectionError):
        return 'reset'
    if exc.errno in _UNREACHABLE:
        return 'unreachable'
    return _WINDOWS.get(getattr(exc, 'winerror', None), 'error')


def _tls_outcome(exc, first=b''):
    """`first` is how the reply began. An alert or a handshake record comes from a TLS server."""
    if isinstance(exc, ssl.SSLCertVerificationError):
        # OpenSSL X509_V_ERR: 9 not yet valid, 10 expired, 62 host name, 64 address.
        return {9: 'expired', 10: 'expired', 62: 'mismatch', 64: 'mismatch'}.get(exc.verify_code, 'untrusted')
    if isinstance(exc, (ssl.SSLEOFError, ssl.SSLZeroReturnError)):
        return 'reset'
    if isinstance(exc, ssl.SSLError):
        return 'alert' if first in (b'\x15\x03', b'\x16\x03') else 'not_tls'    # refused, or no common version
    return _socket_outcome(exc)


# DNS wire format ------------------------------------------------------------

def _dns_packet(host, kind):
    # RFC 8484 section 4.1. ID zero, recursion desired, one IN question.
    return (struct.pack('!6H', 0, 0x0100, 1, 0, 0, 0) + dns_lab.encode_name(host)
            + struct.pack('!HH', kind, 1))


def _dns_result(data, host, kind):
    """Match the question and follow only its CNAME chain, ignoring unrelated RRs."""
    try:
        ident, flags, questions, count, _, _ = struct.unpack_from('!6H', data)
        if ident or flags & 0xfa00 != 0x8000 or questions != 1 or count > 128:
            return DNS('invalid')
        name, pos = dns_lab._read_name(data, 12)
        if name != host or struct.unpack_from('!HH', data, pos) != (kind, 1):
            return DNS('invalid')
        if flags & 15:
            return DNS('nxdomain' if flags & 15 == 3 else 'dns_error')
        pos += 4
        aliases, records = {}, {}
        for _ in range(count):
            owner, pos = dns_lab._read_name(data, pos)
            rtype, rclass, _, size = struct.unpack_from('!HHIH', data, pos)
            pos += 10
            if pos + size > len(data):
                return DNS('invalid')
            if rclass == 1 and rtype == 5:
                aliases[owner], end = dns_lab._read_name(data, pos)
                if end != pos + size:
                    return DNS('invalid')
            if rclass == 1 and rtype == kind:
                if size != (4 if kind == 1 else 16):
                    return DNS('invalid')
                records.setdefault(owner, []).append(str(ipaddress.ip_address(data[pos:pos + size])))
            pos += size
    except (ValueError, struct.error):
        return DNS('invalid')
    for _ in range(len(aliases) + 1):
        if name not in aliases:
            addresses = tuple(dict.fromkeys(records.get(name, ())))
            return DNS('ok' if addresses else 'no_data', addresses)
        name = aliases[name]
    return DNS('invalid')       # a CNAME loop


# QUIC -----------------------------------------------------------------------

def _version_probe():
    # RFC 9000 sections 6, 14.1 and 15. A reserved version asks for Version
    # Negotiation without a ClientHello. Only the invariant header is meaningful.
    dcid, scid = secrets.token_bytes(8), secrets.token_bytes(8)
    header = b'\xc0' + _RESERVED + b'\x08' + dcid + b'\x08' + scid + b'\x00'
    size = 1200 - len(header) - 2
    return header + struct.pack('!H', 0x4000 | size) + secrets.token_bytes(size), dcid, scid


def _negotiation(data, dcid, scid):
    # RFC 8999 section 6. Ignore the seven unused bits. Match both echoed IDs.
    prefix = b'\0' * 4 + bytes([len(scid)]) + scid + bytes([len(dcid)]) + dcid
    if not data or not data[0] & 0x80 or not data.startswith(prefix, 1):
        return False
    versions = data[1 + len(prefix):]
    return bool(versions) and len(versions) % 4 == 0


def _expand(secret, label, size):
    # HKDF-Expand-Label, RFC 8446 section 7.1. One SHA-256 block is enough here.
    label = b'tls13 ' + label
    info = struct.pack('!HB', size, len(label)) + label + b'\0'
    return hmac.digest(secret, info + b'\x01', 'sha256')[:size]


def _seal(dcid, scid, payload, number=0):
    """Protect one 1200-byte client Initial, RFC 9001 sections 5.2 to 5.4."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    secret = _expand(hmac.digest(_SALT, dcid, 'sha256'), b'client in', 32)
    key, iv = _expand(secret, b'quic key', 16), _expand(secret, b'quic iv', 12)
    mask_key = _expand(secret, b'quic hp', 16)
    header = b'\xc3' + _V1 + bytes([len(dcid)]) + dcid + bytes([len(scid)]) + scid + b'\0'
    size = 1200 - len(header) - 2
    header += struct.pack('!HI', 0x4000 | size, number)
    nonce = (int.from_bytes(iv) ^ number).to_bytes(12)
    sealed = AESGCM(key).encrypt(nonce, payload.ljust(size - 20, b'\0'), header)
    encryptor = Cipher(algorithms.AES(mask_key), modes.ECB()).encryptor()
    mask = encryptor.update(sealed[:16])
    number_field = bytes(a ^ b for a, b in zip(header[-4:], mask[1:5]))
    return bytes([header[0] ^ mask[0] & 0x0f]) + header[1:-4] + number_field + sealed


def _client_hello(name, scid):
    """A TLS 1.3 ClientHello for HTTP/3, RFC 8446 section 4.1.2 and RFC 9001 section 8."""
    def block(data, size=2):
        return len(data).to_bytes(size) + data

    def extension(kind, data):
        return struct.pack('!H', kind) + block(data)

    # Transport parameters, RFC 9000 section 18.2: idle 30 s, flow-control windows, source connection ID.
    limits = b'\x01\x04\x80\x00\x75\x30\x04\x04\x80\x10\x00\x00\x05\x04\x80\x04\x00\x00\x08\x01\x10'
    extensions = (
        extension(0, block(b'\0' + block(name.encode('ascii')))) if name else b'') + b''.join((
            extension(10, block(b'\x00\x1d\x00\x17')),
            extension(13, block(b'\x04\x03\x08\x04\x04\x01\x05\x03\x08\x05\x05\x01\x08\x06\x06\x01')),
            extension(16, block(block(b'h3', 1))),
            extension(43, b'\x02\x03\x04'),
            extension(45, b'\x01\x01'),
            # Any 32 bytes are an X25519 public key. The handshake is never finished.
            extension(51, block(b'\x00\x1d' + block(secrets.token_bytes(32)))),
            extension(57, limits + b'\x0f' + block(scid, 1)),
        ))
    body = (b'\x03\x03' + secrets.token_bytes(32) + b'\0' + block(b'\x13\x01\x13\x02\x13\x03') + b'\x01\0'
            + block(extensions))
    return b'\x01' + block(body, 3)


def _initial(name):
    dcid, scid = secrets.token_bytes(8), secrets.token_bytes(8)
    try:
        ipaddress.ip_address(name)
        name = ''                       # an address is never sent as SNI
    except ValueError:
        pass
    hello = _client_hello(name, scid)
    return _seal(dcid, scid, b'\x06\x00' + struct.pack('!H', 0x4000 | len(hello)) + hello), dcid, scid


def _reply(data, dcid, scid):
    """Any long-header packet addressed to our connection ID: Initial, Handshake, Retry or VN."""
    return (len(data) > 6 and data[0] & 0x80 != 0 and data[1:5] in (_V1, b'\0' * 4)
            and data.startswith(bytes([len(scid)]) + scid, 5))


# HTTP -----------------------------------------------------------------------

def _retry_after(value):
    value = value.strip()
    if value.isascii() and value.isdigit() and len(value) <= 10:
        return int(value)
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0, math.ceil((date - datetime.now(timezone.utc)).total_seconds()))
    except (TypeError, ValueError, OverflowError, IndexError):
        return None


def _block_page(location, text):
    location = location.strip().lower().partition('://')[2]
    name = re.split(r'[:/?#]', location, maxsplit=1)[0]
    return name in _BLOCK_HOSTS or location.startswith(_BLOCK_PATHS) or any(mark in text for mark in _BLOCK_TEXT)


def _target(status, location, secure):
    """Where an absolute redirect leads. Only TLS, or plain HTTP on its own port, can be measured there."""
    if status not in (301, 302, 303, 307, 308):
        return None
    try:
        parts = urlsplit(location.strip().encode('latin-1').decode())       # Header text is raw bytes here.
        scheme = parts.scheme.lower() or ('https' if secure else 'http')
        port = validate_port(parts.port or {'https': 443, 'http': 80}[scheme])
        if not parts.hostname or (scheme == 'http') != (port == 80):
            return None
        return validate_host(parts.hostname).rstrip('.'), port
    except (KeyError, ValueError, UnblockError):
        return None


def _found(pattern, location, body):
    match = pattern and pattern.search(location + '\n' + body.decode('utf-8', 'replace'))
    return match and (match[match.lastindex or 0])


def _inspect(status, headers, body, outcome, size, padded, secure, find=None):
    media = headers.get('Content-Type', '').split(';')[0].strip().lower()
    text = ''
    if media in ('', 'text/html', 'text/plain', 'application/xhtml+xml'):
        text = body.decode('utf-8', 'replace')
        if '\ufffd' in text:            # providers still serve block pages in the old Windows encodings
            text = ' '.join((text, body.decode('cp1251', 'replace'), body.decode('cp1254', 'replace')))
        text = ' '.join(text.casefold().replace('ё', 'е').split())
    captcha = (headers.get('cf-mitigated', '').lower() == 'challenge'
               or verification_form(bytes(body), media)
               or any(marker in text for marker in (
                   '<title>captcha', '<title>verify you are human', 'id="challenge-form"',
                   '<title>just a moment...</title>', 'подтвердите, что вы не робот')))
    h3 = any(re.match(r'\s*h3(?:-\d+)?\s*=\s*":443"', item)
             and not re.search(r';\s*ma\s*=\s*0(?:\s*;|\s*$)', item)
             for value in headers.get_all('Alt-Svc', []) for item in value.split(','))
    location = headers.get('Location', '')
    return HTTP(status, size, outcome, _block_page(location, text), captcha, h3,
                _retry_after(headers.get('Retry-After', '')), padded, _target(status, location, secure),
                _found(find, location, body))


class _Stream:
    """A direct connection with optional TLS that counts raw bytes in both directions.

    asyncio hides that count. It matters because a freeze usually lands inside a TLS
    record of up to 16 KiB, when the application has not received a single byte of it.
    """

    def __init__(self, reader, writer):
        self.reader, self.writer, self.tls, self.total, self.first = reader, writer, None, 0, b''
        self._buffer, self._idle, self._deadline = bytearray(), None, None
        self._incoming = self._outgoing = None

    def close(self):
        # Never let a peer that withholds close_notify delay a deadline or a cancellation.
        self.writer.transport.abort()

    async def handshake(self, context, name, timeout):
        self._incoming, self._outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = context.wrap_bio(self._incoming, self._outgoing, server_hostname=name)
        async with asyncio.timeout(timeout):
            while True:
                try:
                    tls.do_handshake()
                    break
                except ssl.SSLWantReadError:
                    await self._flush()
                    if not await self._receive():
                        raise ConnectionResetError from None
            await self._flush()
        self.tls = tls

    def expect(self, idle, deadline=None):
        """From now on silence for `idle` seconds is a stall and three times that is the end."""
        self._idle, self._deadline = idle, asyncio.get_running_loop().time() + 3 * idle
        if deadline is not None:
            self._deadline = min(self._deadline, deadline)

    async def _flush(self):
        if data := self._outgoing.read():
            await self._write(data)

    async def _write(self, data):
        self.writer.write(data)
        self.total += len(data)
        await self._wait(self.writer.drain())

    async def _receive(self):
        data = await self._wait(self.reader.read(65536))
        self.total += len(data)
        if self._incoming is None:
            self._buffer += data
        elif data:
            self.first = (self.first + data[:2])[:2]
            self._incoming.write(data)
        return bool(data)

    async def _wait(self, operation):
        if self._idle is None:
            return await operation
        now = asyncio.get_running_loop().time()
        limit = min(now + self._idle, self._deadline)
        try:
            async with asyncio.timeout_at(limit):
                return await operation
        except TimeoutError:
            raise _Stop('stalled' if limit < self._deadline else 'slow') from None
        except OSError:
            raise _Stop('reset') from None

    async def _more(self):
        """Extend the buffer. False at the end of the stream, with or without close_notify."""
        if self.tls is None:
            return await self._receive()
        while True:
            try:
                data = self.tls.read(65536)
                self._buffer += data
                return bool(data)
            except ssl.SSLWantReadError:
                await self._flush()
                if not await self._receive():
                    return False
            except ssl.SSLError:
                raise _Stop('reset') from None

    async def send(self, data):
        if self.tls is None:
            return await self._write(data)
        try:
            self.tls.write(data)
        except ssl.SSLError:
            raise _Stop('reset') from None
        await self._flush()

    def _take(self, size):
        data = bytes(self._buffer[:size])
        del self._buffer[:size]
        return data

    async def until(self, mark):
        while (index := self._buffer.find(mark)) < 0:
            if len(self._buffer) > _HEADER:
                raise _Stop('invalid')
            if not await self._more():
                raise _Stop('truncated')
        if index > _HEADER:
            raise _Stop('invalid')
        return self._take(index + len(mark))

    async def some(self, size):
        if not self._buffer:
            await self._more()
        return self._take(size)

    async def exactly(self, size):
        while len(self._buffer) < size:
            if not await self._more():
                raise _Stop('truncated')
        return self._take(size)


async def _headers(stream):
    for _ in range(4):
        raw = await stream.until(b'\r\n\r\n')
        line, _, rest = raw.partition(b'\r\n')
        match = re.fullmatch(rb'HTTP/1\.([01]) ([1-5]\d\d)(?: [^\r\n]*)?', line)
        if not match:
            raise _Stop('invalid')
        if int(match[2]) >= 200:
            try:
                headers = http.client.parse_headers(io.BytesIO(rest))
            except http.client.HTTPException:
                raise _Stop('invalid') from None
            return int(match[2]), headers, match[1] == b'1'
    raise _Stop('invalid')


async def _exact(stream, body, remaining, limit):
    while remaining:
        if stream.total >= limit:
            return 'sample'
        chunk = await stream.some(min(8192, remaining))
        if not chunk:
            raise _Stop('truncated')
        body.extend(chunk)
        remaining -= len(chunk)
    return 'complete'


async def _body(stream, headers, body, limit):
    """Return ('complete' or 'sample', framed). An unframed body ends with the connection."""
    encoding = headers.get('Transfer-Encoding', '').strip().lower()
    lengths = headers.get_all('Content-Length', [])
    if encoding:
        if encoding != 'chunked':
            raise _Stop('invalid')
        while True:
            raw = (await stream.until(b'\r\n'))[:-2].partition(b';')[0].strip()
            if not re.fullmatch(rb'[a-fA-F0-9]{1,16}', raw):
                raise _Stop('invalid')
            if not int(raw, 16):
                while await stream.until(b'\r\n') != b'\r\n':
                    pass
                return 'complete', True
            if await _exact(stream, body, int(raw, 16), limit) == 'sample':
                return 'sample', True
            if await stream.exactly(2) != b'\r\n':
                raise _Stop('invalid')
    if lengths:
        if len(set(lengths)) != 1 or not re.fullmatch(r'\d{1,19}', lengths[0].strip()):
            raise _Stop('invalid')
        return await _exact(stream, body, int(lengths[0]), limit), True
    while stream.total < limit:
        chunk = await stream.some(8192)
        if not chunk:
            return 'complete', False
        body.extend(chunk)
    return 'sample', False


#: Wikimedia asks programs for their name and a contact, and refuses nameless ones: https://w.wiki/4wJS
_NAMED = {'wikipedia.org': 'ProxyWorkbench (https://github.com/DavidVoitenko/proxy-workbench)'}


def _request(method, authority, extra='', path='/'):
    agent = _NAMED.get('.'.join(authority.split('.')[-2:]), 'Mozilla/5.0')
    return (f'{method} {path} HTTP/1.1\r\nHost: {authority}\r\nUser-Agent: {agent}\r\nAccept: */*\r\n'
            f'Accept-Encoding: identity\r\n{extra}\r\n').encode('ascii')


async def _fill(stream, authority):
    """Bring a short response up to SAMPLE, since a freeze counts bytes in both directions."""
    padding = _request('HEAD', authority, f'X-Padding: {secrets.token_hex(_PADDING // 2)}\r\n')
    while stream.total < SAMPLE:
        await stream.send(padding)
        _, headers, persistent = await _headers(stream)
        if not persistent or 'close' in headers.get('Connection', '').lower():
            return


async def _fetch(stream, authority, fill, ask=Ask()):
    body, status, headers, padded = bytearray(), 0, http.client.HTTPMessage(), False
    try:
        await stream.send(_request(ask.method, authority, path=ask.path))
        status, headers, persistent = await _headers(stream)
        outcome = 'complete'
        framed = True
        if status not in (204, 304) and ask.method != 'HEAD':
            outcome, framed = await _body(stream, headers, body, SAMPLE)
        if (fill and outcome == 'complete' and framed and persistent and (status < 400 or status == 404)
                and 'close' not in headers.get('Connection', '').lower()):
            try:
                await _fill(stream, authority)
            except _Stop as stop:       # a server may refuse extra requests: only silence is evidence
                if stop.outcome == 'stalled':
                    outcome, padded = 'stalled', True
    except _Stop as stop:
        outcome = stop.outcome
    return _inspect(status, headers, body, outcome, stream.total, padded, stream.tls is not None, ask.find)


@lru_cache(maxsize=3)
def _context(trust):
    if trust == 'none':
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    elif trust == 'system':
        context = ssl.create_default_context()
    else:
        context = httpx.create_ssl_context(trust_env=False)
    # Linux distributions replace Python's own list by a longer one. Sites tell the two apart, and Wikipedia refused
    # every request of an Ubuntu: https://phabricator.wikimedia.org/T400119
    context.set_ciphers('@SECLEVEL=2:ECDH+AESGCM:ECDH+CHACHA20:ECDH+AES:DHE+AES:!aNULL:!eNULL:!aDSS:!SHA1:!AESCCM')
    context.set_alpn_protocols(['http/1.1'])
    return context


def _covers(certificate, name):
    from cryptography import x509
    try:
        names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (x509.ExtensionNotFound, x509.DuplicateExtension, x509.UnsupportedGeneralNameType, ValueError):
        return False                    # a middlebox may well present a malformed certificate
    wild = '*.' + name.partition('.')[2]
    return any(item.lower() in (name, wild) for item in names.get_values_for_type(x509.DNSName))


def _routed(ip):
    """Whether this computer has a route to the address. Connecting a UDP socket sends nothing."""
    try:
        with socket.socket(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((ip, 443))
    except OSError:
        return False
    return True


class Network:
    """Stateless. A stage (TCP, TLS, HTTP idle time) may take up to `timeout` seconds."""

    # Two seams: a local test stand maps public addresses to loopback ports and brings its own roots.
    def _address(self, ip, port):
        return ip, port

    def _context(self, trust):
        return _context(trust)

    def _route(self, ip):
        return _routed(ip)

    def resolvers(self):
        """The public encrypted DNS at addresses this computer has a route to."""
        if self._route(RESOLVERS[0][0]) or not self._route(RESOLVERS6[0][0]):
            return RESOLVERS
        return RESOLVERS6

    async def system_dns(self, host, *, timeout=5.0) -> DNS:
        """The answer applications get. A stuck resolver never delays program exit."""
        loop = asyncio.get_running_loop()
        future = loop.create_future()

        def deliver(result):
            if not future.done():
                future.set_result(result)

        def work():
            try:
                rows = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
                addresses = tuple(dict.fromkeys(row[4][0].partition('%')[0] for row in rows))
                # Applications skip a family without a route, such as IPv4 in an IPv6-only network.
                addresses = tuple(filter(_routed, addresses)) or addresses
                result = DNS('ok' if addresses else 'no_data', addresses)
            except socket.gaierror as exc:
                # Some systems also use NONAME without any network, so this is not a proven NXDOMAIN.
                missing = (socket.EAI_NONAME, getattr(socket, 'EAI_NODATA', socket.EAI_NONAME))
                result = DNS('not_found' if exc.errno in missing else 'dns_error')
            except (OSError, UnicodeError):
                result = DNS('dns_error')
            with suppress(RuntimeError):        # the loop has already closed
                loop.call_soon_threadsafe(deliver, result)

        threading.Thread(target=work, name='unblock-dns', daemon=True).start()
        try:
            async with asyncio.timeout(timeout):
                return await future
        except TimeoutError:
            return DNS('timeout')

    async def _open(self, ip, port, timeout):
        """Return (outcome, stream)."""
        try:
            async with asyncio.timeout(timeout):
                return 'ok', _Stream(*await asyncio.open_connection(*self._address(ip, port)))
        except OSError as exc:
            return _socket_outcome(exc), None

    async def _handshake(self, stream, name, trust, timeout):
        try:
            await stream.handshake(self._context(trust), name, timeout)
            return 'ok'
        except OSError as exc:
            return _tls_outcome(exc, stream.first)

    async def doh(self, host, resolver=RESOLVERS[0][0], *, timeout=5.0) -> DNS:
        """A, then AAAA only when there is no A record, over one verified connection.

        A resolver with an IPv6 address means a network without IPv4, so AAAA is asked first there.
        """
        six = ':' in resolver
        outcome, stream = await self._open(resolver, 443, timeout)
        if stream is None:
            return DNS(outcome)
        try:
            outcome = await self._handshake(stream, resolver, 'public', timeout)
            if outcome != 'ok':
                return DNS(outcome)
            stream.expect(timeout)
            answer = DNS('invalid')
            for kind in (28, 1) if six else (1, 28):
                query, body = _dns_packet(host, kind), bytearray()
                name = f'[{resolver}]' if six else resolver
                head = (f'POST /dns-query HTTP/1.1\r\nHost: {name}\r\nAccept: {_MEDIA}\r\n'
                        f'Content-Type: {_MEDIA}\r\nContent-Length: {len(query)}\r\n\r\n')
                await stream.send(head.encode('ascii') + query)
                status, headers, _ = await _headers(stream)
                media = headers.get('Content-Type', '').split(';')[0].strip().lower()
                if status != 200 or media != _MEDIA:
                    return DNS('http_error')
                if (await _body(stream, headers, body, stream.total + 65535))[0] != 'complete':
                    return DNS('invalid')
                answer = _dns_result(bytes(body), host, kind)
                if answer.outcome != 'no_data':
                    break
            return answer
        except _Stop as stop:
            return DNS({'stalled': 'timeout', 'slow': 'timeout', 'truncated': 'reset'}.get(stop.outcome, stop.outcome))
        finally:
            stream.close()

    async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout=5.0, ask=None) -> Visit:
        """Connect to `ip`, present `name` in SNI and Host, and stop at the first failing stage.

        `ask` is one small request. Its answer is not filled up to `SAMPLE` with more requests.
        """
        name = validate_host(name)
        tcp, stream = await self._open(ip, port, timeout)
        if stream is None:
            return Visit(tcp)
        try:
            tls = await self._handshake(stream, name, trust, timeout) if secure else None
            if not fetch or secure and tls != 'ok':
                return Visit('ok', tls, early=tls == 'alert' and stream.first == b'\x15\x03')
            authority = f'[{name}]' if ':' in name else name
            if port != (443 if secure else 80):
                authority += f':{port}'
            stream.expect(timeout, ask.deadline if ask is not None else None)
            return Visit('ok', tls, await _fetch(stream, authority, secure and ask is None, ask or Ask()))
        finally:
            stream.close()

    async def certificate(self, ip, port, name, *, timeout=5.0) -> Certificate | None:
        """Describe an unverified certificate. Nothing is sent after the handshake."""
        from cryptography import x509
        _, stream = await self._open(ip, port, timeout)
        if stream is None:
            return None
        try:
            if await self._handshake(stream, name, 'none', timeout) != 'ok':
                return None
            raw = stream.tls.getpeercert(True)
            parsed = x509.load_der_x509_certificate(raw)
            issuer = ''.join(c if c.isprintable() else ' ' for c in parsed.issuer.rfc4514_string())[:160]
            return Certificate(issuer, hashlib.sha256(raw).hexdigest(), _covers(parsed, name))
        except (x509.InvalidVersion, ValueError):
            return None
        finally:
            stream.close()

    async def quic(self, ip, port=443, name=None, *, timeout=5.0) -> str:
        """Send a QUIC v1 Initial for `name`, or only a version probe without it.

        Some filters drop version 1 and let other versions through, so silence to
        one probe and an answer to the other are two different facts.
        Returns answered, silent, refused, unreachable or error.
        """
        ip, port = self._address(ip, port)
        if name is None:
            (packet, dcid, scid), match = _version_probe(), _negotiation
        else:
            (packet, dcid, scid), match = _initial(name), _reply
        loop = asyncio.get_running_loop()
        try:
            with socket.socket(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setblocking(False)
                await loop.sock_connect(sock, socket_address(ip, port))
                for _ in range(3):      # one lost datagram must not look like a filter
                    await loop.sock_sendall(sock, packet)
                    with suppress(TimeoutError):
                        async with asyncio.timeout(timeout / 3):
                            while True:
                                if match(await loop.sock_recv(sock, 65535), dcid, scid):
                                    return 'answered'
                return 'silent'
        except OSError as exc:
            outcome = _socket_outcome(exc)
            return 'refused' if outcome == 'reset' else outcome     # Windows reports ICMP as a reset
