"""Telegram without a server of one's own, for networks that block its data centers.

A local proxy accepts Telegram clients as an MTProto proxy or as SOCKS5, on one
port, and carries each connection inside a WebSocket over TLS to the official
web entry of Telegram, `kwsN.web.telegram.org/apiws`. That is the address the
web client uses. The payload stays encrypted by the client: only the outer
obfuscation layer, which holds no account keys, is replaced here.

When every web address fails, the proxy tries plain TCP to the data center and
then an optional SOCKS5 proxy, for example the port of a running VPN. The web
entry itself can be reached through a SOCKS5 proxy too, see `through_socks`.

Formats: https://core.telegram.org/mtproto/mtproto-transports and
https://core.telegram.org/mtproto/transports. Checked against the live entry on
2026-12-22: one WebSocket message may hold a part of one MTProto packet, but the
server ignores everything after the end of the first packet in a message.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import ssl
import struct
import time
from urllib.parse import unquote, urlsplit

from proxy_workbench.base import tls
from proxy_workbench.base.held import BRIEF, patiently
from . import _aes_ctr
from ..nodes.model import UnblockError, host as valid_host


CHUNK = 64 * 1024
LIMIT = 256 * 1024                          # stream buffer of one direction
MAX_CLIENTS = 512
CLIENT_TIMEOUT = 30                         # a client that connects and stays silent
WEB_TIMEOUT = 8
TCP_TIMEOUT = 6
NEXT_AFTER = 2                              # a silent route gets the next one as a parallel competitor
SILENT_AFTER = 3                            # connected, but nothing came back: the route is not usable
LINGER = 10                                 # the second direction after the first one has ended
COOLDOWN = 30, 600
RETRY = 20                                  # one connection tries a rested route again, the others do not wait for it

ABRIDGED, INTERMEDIATE, PADDED = b'\xef' * 4, b'\xee' * 4, b'\xdd' * 4
_FORBIDDEN = {ABRIDGED, INTERMEDIATE, PADDED, b'GET ', b'POST', b'HEAD', b'OPTI', b'PUT ', b'DELE',
              b'PATC', b'TRAC', b'CONN', b'\x16\x03\x01\x02'}
_TEST = 10000                               # added to the number of a test data center

#: Data centers with plain TCP. 203 is a CDN data center and has no web entry.
DIRECT = {1: '149.154.175.50', 2: '149.154.167.51', 3: '149.154.175.100', 4: '149.154.167.91',
          5: '149.154.171.5', 203: '91.105.192.100',
          _TEST + 1: '149.154.175.10', _TEST + 2: '149.154.167.40', _TEST + 3: '149.154.175.117'}
#: Web entry addresses for a network whose DNS does not answer for telegram.org.
#: 149.154.170.100 accepts the names of all data centers, but its response time
#: shows that data center 5 answers, so it is not a substitute for the others.
_AMSTERDAM, _MIAMI = ('149.154.167.220', '149.154.167.99'), ('149.154.174.100',)
PINNED = {1: _MIAMI, 2: _AMSTERDAM, 3: _MIAMI, 4: _AMSTERDAM, 5: ('149.154.170.100',)}
#: https://core.telegram.org/resources/cidr.txt and one more address of data center 2
#: that Telegram Desktop and TDLib carry in their source.
NETWORKS = tuple(map(ipaddress.ip_network, (
    '95.161.76.100/32',
    '91.108.56.0/22', '91.108.4.0/22', '91.108.8.0/22', '91.108.16.0/22', '91.108.12.0/22',
    '149.154.160.0/20', '91.105.192.0/23', '91.108.20.0/22', '185.76.151.0/24', '2001:b28:f23d::/48',
    '2001:b28:f23f::/48', '2001:67c:4e8::/48', '2001:b28:f23c::/48', '2a0a:f280::/32')))


# --- MTProto obfuscation ---------------------------------------------------

@dataclass(frozen=True, repr=False)
class Obfuscated:
    """Both cipher streams of one side, already moved past the 64-byte start block."""

    tag: bytes
    dc: int                                 # negative for media, 10000 is added for test
    incoming: object
    outgoing: object


def _cipher(block, secret):
    key = block[8:40]
    return _aes_ctr.stream(hashlib.sha256(key + secret).digest() if secret else key, block[40:56])


def accept_init(block, secret=b''):
    """The client side of a connection, or None when the block is not valid for this secret."""
    incoming = _cipher(block, secret)
    plain = incoming.update(block)
    if plain[56:60] not in (ABRIDGED, INTERMEDIATE, PADDED):
        return None
    return Obfuscated(plain[56:60], *struct.unpack('<h', plain[60:62]), incoming, _cipher(block[::-1], secret))


def make_init(tag, dc, secret=b''):
    """A new start block and the ciphers that follow it, as a client creates them."""
    while True:
        block = os.urandom(64)
        if block[0] != 0xef and block[:4] not in _FORBIDDEN and block[4:8] != bytes(4):
            break
    block = block[:56] + tag + struct.pack('<h', dc) + block[62:]
    outgoing = _cipher(block, secret)
    sealed = block[:56] + outgoing.update(block)[56:]
    return sealed, Obfuscated(tag, dc, _cipher(block[::-1], secret), outgoing)


class PacketCutter:
    """Finds where MTProto packets end in a decrypted stream, across any chunk borders."""

    def __init__(self, tag):
        self._abridged = tag == ABRIDGED
        self._head, self._left = b'', 0

    def cut(self, data):
        """Ranges that cover `data`. None of them continues past the end of a packet."""
        result, start, position = [], 0, 0
        while position < len(data):
            if not self._left:
                self._head += data[position:position + 1]
                position += 1
                size = self._size()
                if size is None:
                    continue
                self._head, self._left = b'', size
            step = min(self._left, len(data) - position)
            position += step
            self._left -= step
            if not self._left:
                result.append((start, position))
                start = position
        if start < len(data):
            result.append((start, len(data)))
        return result

    def _size(self):
        """The packet length after its header, or None while the header is incomplete."""
        head = self._head
        if not self._abridged:              # the top bit asks for a quick acknowledgement
            return int.from_bytes(head, 'little') & 0x7fffffff if len(head) == 4 else None
        if head[0] & 0x7f != 0x7f:
            return (head[0] & 0x7f) * 4
        return int.from_bytes(head[1:], 'little') * 4 if len(head) == 4 else None


# --- the two kinds of connection -------------------------------------------

class Input:
    """A stream reader with bytes that were already taken from it."""

    def __init__(self, reader, data=b''):
        self._reader, self._data = reader, data

    async def more(self):
        """Add one chunk to the kept bytes and return all of them. Empty at the end of input."""
        chunk = await self._reader.read(CHUNK)
        self._data += chunk
        return self._data if chunk else b''

    def drop(self, size):
        data, self._data = self._data[:size], self._data[size:]
        return data

    async def exactly(self, size):
        while len(self._data) < size:
            if not await self.more():
                raise EOFError
        return self.drop(size)

    async def read(self, size):
        return self.drop(size) if self._data else await self._reader.read(size)


class Tcp:
    """One side of a relay: `receive`, `send`, `finish` for the end of sending, `close` and `abort`."""

    def __init__(self, reader, writer):
        self._reader, self._writer = reader, writer

    async def receive(self):
        """The next bytes, empty at the end of the stream."""
        return await self._reader.read(CHUNK)

    async def send(self, chunks):
        self._writer.write(b''.join(chunks))
        await self._writer.drain()

    async def finish(self):
        if self._writer.can_write_eof():
            self._writer.write_eof()

    async def close(self):
        """Let the last bytes out, but do not keep the socket for a peer that stopped reading."""
        try:
            self._writer.close()
            async with asyncio.timeout(LINGER):
                await self._writer.wait_closed()
        except OSError:
            pass                            # includes the timeout
        finally:
            self.abort()

    def abort(self):
        with suppress(AttributeError):      # before Python 3.14 a transport that has already closed has no loop
            self._writer.transport.abort()


class WebSocketError(ConnectionError):
    pass


class WebSocket(Tcp):
    """The client side of RFC 6455 for binary messages, read as one byte stream."""

    def __init__(self, reader, writer):
        super().__init__(reader, writer)
        self._left, self._inside, self._closing = 0, False, False

    @classmethod
    async def open(cls, reader, writer, host, path):
        key = base64.b64encode(os.urandom(16)).decode()
        writer.write((f'GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n'
                      f'Origin: https://web.telegram.org\r\nSec-WebSocket-Version: 13\r\n'
                      f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Protocol: binary\r\n\r\n').encode())
        await writer.drain()
        try:
            head = await reader.readuntil(b'\r\n\r\n')
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            raise WebSocketError from None
        status, *lines = head.decode('latin-1').split('\r\n')
        fields = {name.strip().lower(): value.strip() for name, _, value in (line.partition(':') for line in lines)}
        accept = hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
        if (status.split(' ')[:2] != ['HTTP/1.1', '101']
                or fields.get('upgrade', '').lower() != 'websocket'
                or 'upgrade' not in [v.strip().lower() for v in fields.get('connection', '').split(',')]
                or fields.get('sec-websocket-accept') != base64.b64encode(accept).decode()
                or fields.get('sec-websocket-protocol', 'binary') != 'binary'
                or fields.get('sec-websocket-extensions')):
            raise WebSocketError
        return cls(reader, writer)

    def _frame(self, opcode, data):
        size, mask = len(data), os.urandom(4)
        if size < 126:
            head = struct.pack('>BB', 0x80 | opcode, 0x80 | size)
        elif size < 65536:
            head = struct.pack('>BBH', 0x80 | opcode, 0xfe, size)
        else:
            head = struct.pack('>BBQ', 0x80 | opcode, 0xff, size)
        self._writer.write(head + mask + _aes_ctr.xor(data, (mask * (size // 4 + 1))[:size]))

    async def send(self, chunks):
        """Every chunk becomes a message of its own."""
        if self._closing:
            raise WebSocketError
        for chunk in chunks:
            self._frame(2, chunk)
        await self._writer.drain()

    async def finish(self):
        if not self._closing:
            self._closing = True
            self._frame(8, struct.pack('>H', 1000))
            await self._writer.drain()

    async def receive(self):
        """The next payload bytes, empty after a close frame or the end of the connection."""
        while not self._left:
            try:
                first, second = await self._reader.readexactly(2)
            except asyncio.IncompleteReadError:
                return b''
            opcode, final, size = first & 0x0f, first & 0x80, second & 0x7f
            if first & 0x70 or second & 0x80:       # no extension was agreed, a server never masks
                raise WebSocketError
            if opcode >= 8:
                if not final or size > 125:
                    raise WebSocketError
                if await self._control(opcode, await self._exactly(size)):
                    return b''
                continue
            if opcode != (0 if self._inside else 2):
                raise WebSocketError
            self._inside = not final
            if size >= 126:
                size = int.from_bytes(await self._exactly(2 if size == 126 else 8), 'big')
            self._left = size
        data = await self._reader.read(min(self._left, CHUNK))
        if not data:
            raise WebSocketError
        self._left -= len(data)
        return data

    async def _exactly(self, size):
        try:
            return await self._reader.readexactly(size)
        except asyncio.IncompleteReadError:
            raise WebSocketError from None

    async def _control(self, opcode, payload):
        if opcode == 8:
            await self.finish()
            return True
        if opcode == 9 and not self._closing:
            self._frame(10, payload)
            await self._writer.drain()
        elif opcode not in (9, 10):
            raise WebSocketError
        return False


# --- SOCKS5 ----------------------------------------------------------------

def parse_upstream(url):
    """`socks5://[user:password@]host:port` as (host, port, user, password), or None."""
    if url is None:
        return None
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
        user, password = (unquote(v or '').encode() for v in (parts.username, parts.password))
    except (ValueError, AttributeError, TypeError):
        raise UnblockError('invalid_upstream') from None
    if (parts.scheme not in ('socks5', 'socks5h') or not host or not port or parts.path.strip('/')
            or max(len(user), len(password)) > 255):
        raise UnblockError('invalid_upstream')
    return host, port, user, password


def _address(host, port):
    try:
        ip = ipaddress.ip_address(host)
        return bytes([1 if ip.version == 4 else 4]) + ip.packed + struct.pack('>H', port)
    except ValueError:
        name = host.encode('idna')
        return b'\x03' + bytes([len(name)]) + name + struct.pack('>H', port)


async def _socks_connect(reader, writer, upstream, host, port):
    _, _, user, password = upstream
    method = 2 if user else 0
    writer.write(bytes([5, 1, method]))
    if await reader.readexactly(2) != bytes([5, method]):
        raise ConnectionError
    if user:
        writer.write(b'\x01' + bytes([len(user)]) + user + bytes([len(password)]) + password)
        if (await reader.readexactly(2))[1]:
            raise ConnectionError
    writer.write(b'\x05\x01\x00' + _address(host, port))
    version, status, _, kind = await reader.readexactly(4)
    if version != 5 or status:
        raise ConnectionError
    size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
    await reader.readexactly(size + 2)


async def _open(host, port):
    return await asyncio.open_connection(host, port, limit=LIMIT, happy_eyeballs_delay=0.25)


async def _open_through(upstream, host, port, open_=_open):
    reader, writer = await open_(*upstream[:2])
    try:
        await _socks_connect(reader, writer, upstream, host, port)
    except BaseException as error:
        writer.transport.abort()
        if isinstance(error, (EOFError, ValueError)):   # cut off, or a name that SOCKS5 cannot carry
            raise ConnectionError from None
        raise
    return reader, writer


def through_socks(url):
    """A `connect` function for `TelegramProxy` that goes through a SOCKS5 proxy.

    The web entry then passes the local proxy of `desync` or a VPN port, and the
    name is resolved there.
    """
    upstream = parse_upstream(url)
    if upstream is None:
        raise UnblockError('invalid_upstream')

    async def connect(host, port):
        return await _open_through(upstream, host, port)

    return connect


# --- the stored secret -----------------------------------------------------

class _Settings:
    """The proxy secret and the last port, so a link added to Telegram keeps working."""

    def __init__(self, folder):
        self._path = Path(folder) / 'telegram-proxy.json'
        self.secret, self.port = None, 0
        try:
            saved = json.loads(self._path.read_text(encoding='utf-8'))
            secret, port = binascii.unhexlify(saved['secret']), saved['port']
            if len(secret) == 16 and type(port) is int and 0 <= port <= 65535:
                self.secret, self.port = secret, port
                self._path.chmod(0o600)
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError):
            pass                            # a damaged file holds nothing to keep
        except OSError:
            raise UnblockError('telegram_storage_failed') from None
        if self.secret is None:
            self.save(secret=secrets.token_bytes(16))

    def save(self, secret=None, port=None):
        secret, port = secret or self.secret, self.port if port is None else port
        if (secret, port) == (self.secret, self.port):
            return
        temporary = self._path.with_name(f'.{self._path.name}.{secrets.token_hex(8)}')
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w', encoding='utf-8') as file:
                json.dump(dict(secret=secret.hex(), port=port), file)
                file.flush()
                os.fsync(file.fileno())
            patiently(lambda: os.replace(temporary, self._path), BRIEF)
        except OSError:
            with suppress(OSError):
                patiently(temporary.unlink, BRIEF)
            raise UnblockError('telegram_storage_failed') from None
        self.secret, self.port = secret, port


# --- the proxy -------------------------------------------------------------

@dataclass(frozen=True)
class Route:
    kind: str                               # 'web', 'direct' or 'upstream'
    host: str
    port: int
    name: str = ''                          # the TLS name of a web entry
    path: str = field(default='', compare=False)


def _reason(error):
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'certificate_invalid'        # somebody else answers for Telegram
    if isinstance(error, WebSocketError):
        return 'web_entry_refused'
    return 'timeout' if isinstance(error, TimeoutError) else 'unreachable'


class TelegramProxy:
    """A local MTProto and SOCKS5 proxy for Telegram clients.

    `folder` keeps the secret and the port. `connect(host, port)` may replace the
    way TCP connections to the web entry are opened and returns an asyncio stream
    pair; the TLS handshake starts after it. `through_socks` makes such a function.
    `upstream` is a SOCKS5 URL for the last attempt, and never this proxy itself. With
    a `host` outside loopback only MTProto is served, because SOCKS5 has no secret.
    """

    def __init__(self, folder, *, connect=None, upstream=None, host='127.0.0.1', ssl_context=None):
        try:
            self._local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            raise UnblockError('invalid_server') from None
        self.host, self.port = host, 0
        self._folder, self._settings = folder, None
        self._context = ssl_context
        self._server, self._tasks, self._changing = None, set(), asyncio.Lock()
        self._down = {}                     # route: (rests until, length of the rest, time of the failure)
        self._since = {}                    # kind of a route: when its way was set
        self.connect, self.upstream = connect, upstream
        self._count = dict(total=0, failed=0, rejected=0, sent=0, received=0)
        self._routes = dict(web=0, direct=0, upstream=0)
        self._last_route = self._last_error = None

    @property
    def upstream(self):
        """Whether a SOCKS5 proxy is set. The address may hold a password and is not returned."""
        return self._upstream is not None

    @upstream.setter
    def upstream(self, url):
        upstream = parse_upstream(url)
        if upstream and self._server is not None and self._own(*upstream[:2]):
            raise UnblockError('invalid_upstream', 'loop')
        self._upstream = upstream
        self._forget('upstream')

    @property
    def connect(self):
        """The function that opens TCP connections to the web entry. None restores the direct way."""
        return self._connect

    @connect.setter
    def connect(self, function):
        self._connect = function or self._open
        self._forget('web')                 # What failed on the old way says nothing about the new one.

    def _own(self, host, port, own=None):
        """Whether this address is the port of this proxy. Each connection through it would open the next one."""
        if port != (own or self.port):
            return False
        mine = ipaddress.ip_address(self.host)
        try:
            address = ipaddress.ip_address(host.partition('%')[0])
        except ValueError:
            name = host.rstrip('.').lower()
            return (mine.is_loopback or mine.is_unspecified) and (name == 'localhost' or name.endswith('.localhost'))
        address = getattr(address, 'ipv4_mapped', None) or address
        return address == mine or (address.is_unspecified or address.is_loopback if mine.is_unspecified else
                                   address.is_unspecified and mine.is_loopback)

    async def start(self, port=0):
        """Listen and return the port. Without a number the port of the last start is preferred."""
        if type(port) is not int or not 0 <= port <= 65535:
            raise UnblockError('invalid_port')
        async with self._changing:
            if self._server is not None:
                raise UnblockError('already_running')
            self._settings = self._settings or _Settings(self._folder)
            if self._context is None:
                self._context = tls.default_context()
                self._context.set_alpn_protocols(['http/1.1'])
            for number in dict.fromkeys([port] if port else [self._settings.port, 0]):
                if number and self._upstream and self._own(*self._upstream[:2], number):
                    if port:
                        raise UnblockError('invalid_upstream', 'loop')
                    continue                # The remembered port belongs to the upstream now, even if it is off.
                with suppress(OSError):
                    self._server = await asyncio.start_server(self._accept, self.host, number, limit=LIMIT)
                    break
            else:
                raise UnblockError('port_unavailable')
            self.port = self._server.sockets[0].getsockname()[1]
            try:
                self._settings.save(port=self.port)
            except UnblockError:
                await self._stop()
                raise
            return self.port

    async def close(self):
        """Stop listening and end every connection. A start in progress is finished first."""
        async with self._changing:
            await self._stop()

    async def _stop(self):
        server, self._server = self._server, None
        if server is None:
            return
        server.close()
        while self._tasks:                  # a client accepted during the wait is caught by the next round
            tasks = list(self._tasks)
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks)
        await server.wait_closed()

    def link(self, server=None):
        """The link that adds this proxy to Telegram. It contains the secret: show it, never log it."""
        server = valid_host(server or self.host)
        if server in ('0.0.0.0', '::'):
            raise UnblockError('link_address_required')
        return f'tg://proxy?server={server}&port={self._started()}&secret=dd{self._settings.secret.hex()}'

    def socks_link(self):
        if not self._local:
            raise UnblockError('socks_local_only')
        return f'tg://socks?server={self.host}&port={self._started()}'

    def _started(self):
        if self._server is None:
            raise UnblockError('not_running')
        return self.port

    def renew(self):
        """Replace the secret. Links given out before stop working for new connections."""
        self._settings = self._settings or _Settings(self._folder)
        self._settings.save(secret=secrets.token_bytes(16))

    def state(self):
        return dict(running=self._server is not None, host=self.host, port=self.port, active=len(self._tasks),
                    upstream=self.upstream, routes=dict(self._routes), last_route=self._last_route,
                    last_error=self._last_error, **self._count)

    # --- clients ---

    async def _accept(self, reader, writer):
        task = asyncio.current_task()
        if self._server is None or len(self._tasks) >= MAX_CLIENTS:
            self._count['rejected'] += 1
            writer.close()
            return
        client = Tcp(reader, writer)
        self._tasks.add(task)               # until the socket is gone, so close() can end it at any point
        self._count['total'] += 1
        try:
            await self._serve(Input(reader), writer)
            await client.close()
        except asyncio.CancelledError:
            if self._server is not None:    # close() is the only owner of these tasks
                raise
        except (OSError, EOFError):
            pass                            # either side went away
        finally:
            client.abort()
            self._tasks.discard(task)

    async def _serve(self, source, writer):
        async with asyncio.timeout(CLIENT_TIMEOUT):
            while True:
                data = await source.more()
                if not data:
                    return
                accepted = accept_init(data[:64], self._settings.secret) if len(data) >= 64 else None
                if accepted:
                    source.drop(64)
                    break
                # An MTProto start block may begin like a SOCKS5 greeting, so it is checked first.
                if self._local and data[0] == 5:
                    if len(data) >= 2 and len(data) >= 2 + data[1]:
                        break
                elif len(data) >= 64:
                    self._count['rejected'] += 1
                    return
            target = None if accepted else await self._socks_request(source, writer)
        client = Tcp(source, writer)
        if accepted:
            await self._telegram(client, accepted)
        elif target:
            await self._socks(client, source, writer, *target)

    async def _socks_request(self, source, writer):
        _, count = await source.exactly(2)
        if 0 not in await source.exactly(count):
            writer.write(b'\x05\xff')
            return None
        writer.write(b'\x05\x00')
        version, command, _, kind = await source.exactly(4)
        if version != 5 or command != 1 or kind not in (1, 3, 4):
            writer.write(self._reply(7 if command != 1 else 8))
            return None
        if kind == 3:
            try:
                host = (await source.exactly((await source.exactly(1))[0])).decode('ascii')
            except UnicodeDecodeError:
                writer.write(self._reply(8))
                return None
        else:
            host = str(ipaddress.ip_address(await source.exactly(4 if kind == 1 else 16)))
        return host, int.from_bytes(await source.exactly(2), 'big')

    @staticmethod
    def _reply(code):
        return bytes([5, code, 0, 1]) + bytes(6)

    async def _socks(self, client, source, writer, host, port):
        """Telegram addresses take the web entry. Everything else passes unchanged."""
        if _is_telegram(host):
            # The client speaks first, and only its start block names the data center.
            writer.write(self._reply(0))
            data = b''
            with suppress(TimeoutError):
                async with asyncio.timeout(1):
                    while len(data) < 64:
                        data = await source.more()
                        if not data:
                            return
            accepted = accept_init(data[:64]) if len(data) >= 64 else None
            known = next((dc for dc, address in DIRECT.items() if address == host), None)
            if accepted and known and abs(accepted.dc) != known:
                accepted = Obfuscated(accepted.tag, known, accepted.incoming, accepted.outgoing)
            if accepted and abs(accepted.dc) in DIRECT:
                source.drop(64)
                return await self._telegram(client, accepted, (host, port))
        route, remote = await self._dial([Route('direct', host, port), *self._via_upstream(host, port)])
        if not _is_telegram(host):
            writer.write(self._reply(0 if remote else 5))
        if remote:
            await self._relay(client, route, remote, lambda data: [data], lambda data: data)

    async def _telegram(self, client, accepted, target=None):
        route, remote = await self._dial(self._plan(accepted.dc, target))
        if remote is None:
            return
        try:
            block, fresh = make_init(accepted.tag, accepted.dc)
            await remote.send([block])
        except BaseException:
            remote.abort()
            raise
        cutter = PacketCutter(accepted.tag)

        def outgoing(data):
            plain = accepted.incoming.update(data)
            sealed = fresh.outgoing.update(plain)
            return [sealed[start:end] for start, end in cutter.cut(plain)]

        await self._relay(client, route, remote, outgoing,
                          lambda data: accepted.outgoing.update(fresh.incoming.update(data)))

    async def _relay(self, client, route, remote, outgoing, incoming):
        """Both directions until both end. Memory stays bounded by the stream buffers."""
        started, sent, received = time.monotonic(), 0, 0

        async def upload():
            nonlocal sent
            while data := await client.receive():
                sent += len(data)
                self._count['sent'] += len(data)
                await remote.send(outgoing(data))
            await remote.finish()

        async def download():
            nonlocal received
            while data := await remote.receive():
                if not received:
                    self._down.pop(route, None)
                received += len(data)
                self._count['received'] += len(data)
                await client.send([incoming(data)])
            await client.finish()

        up, down = pumps = [asyncio.create_task(upload()), asyncio.create_task(download())]
        try:
            await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
            dropped = down.done()           # the remote side ended first
            moved = None                    # the other direction may go on while it carries data
            while (moved != (sent, received) and not all(task.done() for task in pumps)
                   and not any(task.done() and task.exception() for task in pumps)):
                moved = sent, received
                await asyncio.wait(pumps, timeout=LINGER)
            if sent and not received and (dropped or time.monotonic() - started >= SILENT_AFTER):
                self._failed(route, 'no_answer', started)
            if all(task.done() and not task.exception() for task in pumps):
                await remote.close()
        finally:
            for task in pumps:
                task.cancel()
            remote.abort()                  # does nothing after a normal end
            results = await asyncio.gather(*pumps, return_exceptions=True)
        for error in results:               # a lost connection is normal, any other error is a defect
            if isinstance(error, Exception) and not isinstance(error, (OSError, EOFError)):
                raise error

    # --- routes ---

    def _plan(self, dc, target):
        """Routes in the order they are tried."""
        number, media = abs(dc), dc < 0
        test, site = number > _TEST, number - _TEST if number > _TEST else number
        web = []
        if 1 <= site <= (3 if test else 5):
            names = [f'kws{site}{suffix}.web.telegram.org' for suffix in (('-1', '') if media else ('', '-1'))]
            path = '/apiws_test' if test else '/apiws'
            web = [Route('web', host, 443, name, path)
                   for host, name in [*zip(names, names), *((ip, names[0]) for ip in PINNED[site])]]
        if target is None:
            if number not in DIRECT:
                self._count['rejected'] += 1
                self._last_error = 'unknown_data_center'
                return []
            target = DIRECT[number], 443
        return [*web, Route('direct', *target), *self._via_upstream(*target)]

    def _via_upstream(self, host, port):
        return [Route('upstream', host, port)] if self._upstream else []

    async def _dial(self, routes):
        """The first route that connects, as (route, connection), or (None, None)."""
        now, ready, resting, failures = time.monotonic(), [], [], {}
        for route in routes:
            until, pause, since = self._down.get(route, (0, 0, 0))
            (resting if until > now else ready).append(route)
            if pause and until <= now:
                self._down[route] = now + RETRY, pause, since
        for group in ready, resting:        # a resting route is still better than nothing
            route, remote = await self._first(group, failures)
            if remote is not None:
                for failed, reason in failures.items():
                    self._failed(failed, reason, now)
                self._routes[route.kind] += 1
                self._last_route = route.kind
                return route, remote
        if failures:
            # Nothing at all connected, so the network is down and no single route is to blame.
            self._last_error = next(iter(failures.values()))
            self._count['failed'] += 1
        return None, None

    async def _first(self, routes, failures):
        """Start routes one after another without waiting long for a silent one."""
        waiting, tasks, remote = list(routes), {}, None
        try:
            while waiting or tasks:
                if waiting:
                    route = waiting.pop(0)
                    tasks[asyncio.create_task(self._connect_route(route))] = route
                await asyncio.wait(tasks, timeout=NEXT_AFTER if waiting else None,
                                   return_when=asyncio.FIRST_COMPLETED)
                silent = []
                for task, route in list(tasks.items()):
                    if not task.done():
                        silent.append(route)
                    elif task.exception() is not None:
                        failures[tasks.pop(task)] = _reason(task.exception())
                    else:
                        # A later route was faster, so the silent ones would only delay the next connection.
                        failures.update(dict.fromkeys(silent, 'timeout'))
                        remote = task.result()
                        del tasks[task]
                        return route, remote
            return None, None
        finally:
            for task in tasks:
                task.add_done_callback(_abandon)
                task.cancel()
            try:
                if tasks:
                    await asyncio.wait(tasks)
            except asyncio.CancelledError:
                if remote is not None:
                    remote.abort()
                raise

    async def _connect_route(self, route):
        writer = None
        try:
            async with asyncio.timeout(WEB_TIMEOUT if route.kind == 'web' else TCP_TIMEOUT):
                if route.kind == 'web':
                    reader, writer = await self._connect(route.host, route.port)
                    await writer.start_tls(self._context, server_hostname=route.name)
                    return await WebSocket.open(reader, writer, route.name, route.path)
                if route.kind == 'direct':
                    return Tcp(*await self._open(route.host, route.port))
                if self._upstream is None:
                    raise ConnectionError
                return Tcp(*await _open_through(self._upstream, route.host, route.port, self._open_upstream))
        except BaseException as error:
            if writer is not None:
                writer.transport.abort()
            if isinstance(error, (EOFError, UnicodeError)):
                raise ConnectionError from None
            raise

    _open = staticmethod(_open)

    async def _open_upstream(self, host, port):
        reader, writer = await self._open(host, port)
        # A name or an address of the local network can lead back to this proxy too. Only the connection shows it.
        here, there = (writer.get_extra_info(name) for name in ('sockname', 'peername'))
        same = here and there and here[0] == there[0] and there[1] == self.port
        if same and (self._own(*there[:2]) or ipaddress.ip_address(self.host).is_unspecified):
            writer.transport.abort()
            raise ConnectionError
        return reader, writer

    def _failed(self, route, reason, started):
        """Rest a failed route, longer after each failure in a row. `started` is the time of the attempt."""
        self._last_error = reason
        if started <= self._since.get(route.kind, float('-inf')):
            return                          # The old way. Windows counts 16 ms at once, so the same moment is old too.
        _, pause, since = self._down.get(route, (0, 0, 0))
        if pause and since >= started:      # a parallel connection has reported the same failure
            return
        pause = min(max(COOLDOWN[0], pause * 2), COOLDOWN[1])
        if len(self._down) >= 1024:         # SOCKS5 targets are chosen by the client
            self._down.clear()
        now = time.monotonic()
        self._down[route] = now + pause, pause, now

    def _forget(self, kind):
        self._since[kind] = time.monotonic()
        for route in [route for route in self._down if route.kind == kind]:
            del self._down[route]


def _abandon(task):
    """A slower route may still connect in the moment it is cancelled."""
    if not task.cancelled() and task.exception() is None:
        task.result().abort()


def _is_telegram(host):
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in NETWORKS)
