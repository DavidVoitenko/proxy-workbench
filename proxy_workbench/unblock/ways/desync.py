"""Open sites that a network blocks by name, without a server and without administrator rights.

`Proxy` is a local HTTP and SOCKS5 proxy on one port. It connects to the site
directly and changes only how the first bytes are sent (`desync_strategy`).
`Resolver` asks encrypted DNS at pinned addresses. `find` picks the lightest
strategy that works for one site on the current network.

Nothing here helps when the network blocks the address of the site itself.
No visited name is logged or returned by `Proxy.state()`.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache, partial
import hmac
import ipaddress
import re
import socket
import struct
import time
from urllib.parse import urlsplit

import h11
import httpx

from . import desync_strategy
from .desync_strategy import (DEFAULTS, SAMPLE, Strategy, TlsLink, capabilities, connect, failure, needs_more,
                              network_key, plan, race, sample, supported, transmit)
from ..nodes.model import UnblockError, host as valid_host, port as valid_port


CHUNK = 64 * 1024
_GREETING_TIME = 15
_FLIGHT_TIME = 2
_HALF_OPEN_TIME = 120
_SECOND_OPINION = 1             # seconds the other resolvers get after one says that a name does not exist
_STAGGER = .7                   # seconds before the next resolver is asked beside the silent ones
_CLOSED, _DEAF = 6, 120         # seconds for all of them where the network can be asked instead, and how long it is then
_OWN_CARD = tuple(map(ipaddress.ip_network, ('198.18.0.0/15', 'fdfe:dcba:9876::/47')))
_LOCAL_SUFFIXES = ('.local', '.lan', '.internal', '.home.arpa', '.onion')


@lru_cache(maxsize=None)
def _trust(protocol='http/1.1'):
    """The bundled public roots. A root installed by a provider or a state does not count.

    One context per ALPN protocol: httpx writes its own list into the context it uses.
    """
    context = httpx.create_ssl_context(trust_env=False)
    context.set_alpn_protocols([protocol])
    return context


# Encrypted DNS

@dataclass(frozen=True)
class DnsServer:
    """A resolver at a pinned address. An empty `name` checks the certificate against the address."""

    address: str
    name: str = ''
    kind: str = 'doh'           # 'doh' (RFC 8484 over HTTP/1.1) or 'dot' (RFC 7858)
    port: int | None = None

    def __post_init__(self):
        # A host name here would have to be asked from the system DNS.
        try:
            ipaddress.ip_address(self.address)
        except ValueError:
            raise UnblockError('invalid_server') from None
        if self.kind not in ('doh', 'dot'):
            raise UnblockError('invalid_server')
        valid_port(self.port or 443)


#: Quad9 stopped DoH over HTTP/1.1 on 15.12.2025 and recommends DoT to such clients. Independent unfiltered
#: operators follow within the first stagger window so networks that block the first three still have encrypted DNS.
DNS_SERVERS = (
    DnsServer('1.1.1.1'),
    DnsServer('8.8.8.8'),
    DnsServer('9.9.9.9', kind='dot'),
    DnsServer('94.140.14.140', 'unfiltered.adguard-dns.com'),
    DnsServer('185.222.222.222', 'doh.dns.sb'),
    DnsServer('2606:4700:4700::1111'),
    DnsServer('2a10:50c0::1:ff', 'unfiltered.adguard-dns.com'),
    DnsServer('1.0.0.1'),
    DnsServer('8.8.4.4'),
    DnsServer('149.112.112.112', kind='dot'),
    DnsServer('94.140.14.141', 'unfiltered.adguard-dns.com'),
    DnsServer('45.11.45.11', 'doh.dns.sb'),
    DnsServer('2001:4860:4860::8888'),
    DnsServer('2a09::', 'doh.dns.sb'),
)
_SINKHOLES = frozenset(ipaddress.ip_address(ip) for ip in (
    '10.10.34.34', '10.10.34.35', '10.10.34.36', 'd0::11',
))


def _question(name, kind):
    labels = b''.join(bytes([len(label)]) + label.encode('ascii') for label in name.rstrip('.').split('.'))
    return labels + b'\0' + struct.pack('!HH', kind, 1)


def _skip_name(data, pos):
    while data[pos]:
        if data[pos] & 0xC0:
            return pos + 2
        pos += data[pos] + 1
    return pos + 1


def _records(data, question, kind):
    """Addresses and the lowest TTL of an answer to exactly this question."""
    try:
        _, flags, questions, count = struct.unpack_from('!4H', data)
        pos = 12 + len(question)
        if not flags & 0x8000 or questions != 1 or data[12:pos].lower() != question.lower():
            raise ValueError('dns')
        if flags & 15 == 3:
            raise UnblockError('dns_not_found')
        if flags & 15:
            raise ValueError('dns')
        result, lowest = [], 3600
        for _ in range(count):
            pos = _skip_name(data, pos)
            rtype, rclass, ttl, size = struct.unpack_from('!HHIH', data, pos)
            pos += 10 + size
            if pos > len(data):
                raise ValueError('dns')
            lowest = min(lowest, ttl)
            if (rtype, rclass, size) == (kind, 1, 4 if kind == 1 else 16):
                result.append(str(ipaddress.ip_address(data[pos - size:pos])))
        return result, lowest
    except (IndexError, struct.error):
        raise ValueError('dns') from None


class Resolver:
    """Names to addresses through encrypted DNS, with a cache. Never uses the system DNS unless `system`.

    Answers that point to private addresses are ignored: censors return them as
    a stub, and a public site has no reason to. `system=True` is a fallback for
    networks where every encrypted resolver is closed and for local names.
    `system='closed'` is the first half of it: public names and public addresses only,
    and the network is asked only while no encrypted resolver answers. Whoever uses it checks
    the certificate of the site, so a false address leads nowhere.
    Without `mixed` one private address among the answers makes all of them useless, see `pins`.
    """

    def __init__(self, servers=DNS_SERVERS, *, system=False, timeout=5, context=None, mixed=True):
        self._servers, self._system, self._timeout, self._mixed = tuple(servers), system, timeout, mixed
        self._context, self._client, self._deaf = context, None, 0.0
        self._cache, self._pending = OrderedDict(), {}

    async def resolve(self, name):
        """Addresses of a host. Raises UnblockError('dns_not_found') or UnblockError('dns_failed')."""
        name = valid_host(name).rstrip('.')
        try:
            return (str(ipaddress.ip_address(name)),)
        except ValueError:
            pass
        if name == 'localhost' or name.endswith('.localhost'):
            return ('127.0.0.1', '::1')
        until, addresses = self._cache.get(name, (0, ()))
        if until <= time.monotonic():
            task = self._pending.get(name)
            if task is None:
                task = self._pending[name] = asyncio.ensure_future(self._refresh(name))
                task.add_done_callback(lambda done: self._finish(name, done))
            try:                # one caller leaving must not cancel the lookup for the others
                addresses = await asyncio.shield(task)
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
                raise UnblockError('dns_failed') from None      # the resolver was closed
        if not addresses:
            raise UnblockError('dns_not_found')
        return addresses

    async def close(self):
        pending = tuple(self._pending.values())
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        client, self._client = self._client, None
        if client is not None:
            await client.aclose()

    def _finish(self, name, task):
        self._pending.pop(name, None)
        if not task.cancelled():
            task.exception()    # every waiting caller may be gone

    async def _refresh(self, name):
        addresses, ttl, failure = (), 15, None
        if '.' in name and not name.endswith(_LOCAL_SUFFIXES):
            closed = self._system == 'closed'
            if closed and self._deaf > time.monotonic():
                raw = await self._ask_system(name)
                addresses, ttl = self._public(raw), 30
                if raw and not addresses:
                    self._deaf = 0.0
            if not addresses:
                try:
                    addresses, ttl = await self._ask_all(name, _CLOSED if closed else None)
                    self._deaf = 0.0
                except (UnblockError, OSError, EOFError, ValueError, httpx.HTTPError) as exc:
                    if not isinstance(exc, UnblockError) or exc.code != 'dns_not_found':
                        failure = UnblockError('dns_failed')        # Nobody gave a valid answer.
                if failure and closed:
                    self._deaf = time.monotonic() + _DEAF
                    addresses, ttl = await self._ask_network(name), 30
        if not addresses and self._system is True:
            addresses, ttl = await self._ask_system(name), 30
        if not addresses and failure:
            raise failure
        self._cache[name] = (time.monotonic() + min(max(ttl, 15), 3600), addresses)
        self._cache.move_to_end(name)
        while len(self._cache) > 1024:
            self._cache.popitem(last=False)
        return addresses

    async def _ask_all(self, name, seconds):
        """The encrypted resolvers, one joining after the other. `dns_not_found` when one of them says so."""
        missing, limit = [], asyncio.timeout(seconds)

        async def ask(server):
            try:
                return await self._ask(server, name)
            except UnblockError as exc:
                if not missing:
                    missing.append(exc)
                    end = asyncio.get_running_loop().time() + _SECOND_OPINION
                    limit.reschedule(end if limit.when() is None else min(end, limit.when()))
                raise
        try:
            async with limit:
                return await race([partial(ask, item) for item in self._servers], _STAGGER)
        except (UnblockError, OSError, EOFError, ValueError, httpx.HTTPError):
            if missing:
                raise UnblockError('dns_not_found') from None
            raise

    async def _ask_network(self, name):
        """The resolver of the network, for a public name. Its answers inside this network are stubs."""
        return self._public(await self._ask_system(name))

    def _public(self, found):
        from ..connection.pins import public as is_public
        def usable(item):
            addr = ipaddress.ip_address(item)
            mapped = getattr(addr, 'ipv4_mapped', None)
            return is_public(item) and addr not in _SINKHOLES and (mapped is None or mapped not in _SINKHOLES)
        public = tuple(item for item in found if usable(item))
        return public if self._mixed or len(public) == len(tuple(found)) else ()

    async def _ask_system(self, name):
        try:
            async with asyncio.timeout(self._timeout):
                rows = await asyncio.get_running_loop().getaddrinfo(name, None, type=socket.SOCK_STREAM)
        except OSError:
            return ()
        found = dict.fromkeys(row[4][0] for row in rows if '%' not in row[4][0])
        if desync_strategy.outside is not None:
            # Our own virtual card answers now, with addresses that lead back into it and from there to this proxy.
            found = [item for item in found if not any(ipaddress.ip_address(item) in network for network in _OWN_CARD)]
        return tuple(found)

    async def _ask(self, server, name):
        questions = [(_question(name, kind), kind) for kind in (1, 28)]
        async with asyncio.timeout(self._timeout):
            replies = await (self._dot if server.kind == 'dot' else self._doh)(server, questions)
        addresses, ttl, errors = [], 3600, []
        for reply, (question, kind) in zip(replies, questions):
            try:
                if isinstance(reply, BaseException):
                    raise reply
                found, lowest = _records(reply, question, kind)
            except (UnblockError, OSError, ValueError, httpx.HTTPError) as error:
                errors.append(error)
                continue
            addresses += found
            ttl = min(ttl, lowest)
        addresses = self._public(addresses)
        if not addresses:
            raise errors[0] if errors else UnblockError('dns_not_found')
        return tuple(dict.fromkeys(addresses)), ttl

    async def _doh(self, server, questions):
        if self._client is None:
            self._client = httpx.AsyncClient(verify=self._context or _trust(), trust_env=False,
                                             follow_redirects=False, timeout=self._timeout)
        host = f'[{server.address}]' if ':' in server.address else server.address
        url = f'https://{host}:{server.port or 443}/dns-query'
        headers = {'Accept': 'application/dns-message', 'Content-Type': 'application/dns-message',
                   'Accept-Encoding': 'identity'}
        extensions = {}
        if server.name:
            headers['Host'], extensions = server.name, {'sni_hostname': server.name}

        async def ask(question):
            # RFC 8484 section 4.1 recommends ID 0. Flags ask for recursion.
            body = struct.pack('!6H', 0, 0x0100, 1, 0, 0, 0) + question
            data = b''
            async with self._client.stream('POST', url, content=body, headers=headers, extensions=extensions) as reply:
                async for part in reply.aiter_raw():
                    data += part
                    if len(data) > 65535:
                        break
            if reply.status_code != 200 or len(data) > 65535:
                raise ValueError('dns')
            return data

        return await asyncio.gather(*(ask(question) for question, _ in questions), return_exceptions=True)

    async def _dot(self, server, questions):
        reader, writer = await asyncio.open_connection(
            server.address, server.port or 853, ssl=self._context or _trust('dot'),
            server_hostname=server.name or server.address)
        try:
            for ident, (question, _) in enumerate(questions, 1):
                body = struct.pack('!6H', ident, 0x0100, 1, 0, 0, 0) + question
                writer.write(struct.pack('!H', len(body)) + body)
            replies = [ValueError('dns')] * len(questions)
            for _ in questions:                 # answers may come in any order
                size, = struct.unpack('!H', await reader.readexactly(2))
                reply = await reader.readexactly(size)
                ident = int.from_bytes(reply[:2], 'big')
                if 1 <= ident <= len(questions):
                    replies[ident - 1] = reply
            return replies
        finally:
            writer.transport.abort()


# Local proxy

_SOCKS_CODES = {'not_allowed': 2, 'connect_refused': 5, 'connect_timeout': 6, 'unsupported_command': 7}
_HTTP_CODES = {'bad_request': '400 Bad Request', 'not_allowed': '403 Forbidden',
               'connect_timeout': '504 Gateway Timeout',
               'password_required': '407 Proxy Authentication Required\r\n'
                                    'Proxy-Authenticate: Basic realm="proxy", charset="UTF-8"'}
_HOP_HEADERS = (b'host', b'proxy-authorization', b'proxy-connection', b'connection', b'keep-alive', b'upgrade',
                b'http2-settings')


def _socks_reply(code):
    number = 0 if code is None else _SOCKS_CODES.get(code, 4)
    return b'\x05' + bytes([number]) + b'\0\x01' + bytes(6)


def _http_reply(code):
    if code is None:
        return b'HTTP/1.1 200 Connection established\r\n\r\n'
    status = _HTTP_CODES.get(code, '502 Bad Gateway')
    return (f'HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {len(code)}\r\n'
            f'Connection: close\r\n\r\n{code}').encode()


class _SiteClosed(Exception):
    """The site takes no more bytes. Its answer may still be on the way."""


class _Refused(Exception):
    """A request that gets `reply` and no connection."""

    def __init__(self, reply):
        super().__init__()
        self.reply = reply


@dataclass(frozen=True)
class _Request:
    host: str = field(repr=False)
    port: int
    reply: object
    head: bytes = field(default=b'', repr=False)     # rewritten head of a plain HTTP request
    body: object = 0                                 # length, 'chunked' or 'upgrade'


def _target(host, port, reply):
    try:
        return valid_host(host), valid_port(port)
    except UnblockError:
        raise _Refused(reply('bad_request')) from None


def _headers(lines):
    result = []
    for line in lines:
        name, colon, value = line.partition(b':')
        if not colon or not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name):
            raise ValueError
        result.append((name, value.strip(b' \t')))
    return result


def _values(headers, wanted):
    return [value for name, value in headers if name.lower() == wanted]


def _body(headers):
    """How long the request body is. Ambiguous framing is refused (RFC 9112 section 6.3)."""
    coding, lengths = _values(headers, b'transfer-encoding'), set(_values(headers, b'content-length'))
    if coding:
        if lengths or [item.lower() for item in coding] != [b'chunked']:
            raise ValueError
        return 'chunked'
    if not lengths:
        return 0
    length, = lengths
    if not re.fullmatch(rb'[0-9]{1,18}', length):
        raise ValueError
    return int(length)


def _forward(method, target, version, headers):
    """A plain request in origin form. One request per connection keeps the destination certain."""
    text = target.decode('ascii')
    url = urlsplit(text)
    if url.scheme.lower() != 'http' or not url.hostname:
        raise ValueError
    authority = url.netloc.rpartition('@')[2].encode()
    path = text.partition('://')[2][len(url.netloc):].partition('#')[0]
    path = path if path.startswith('/') else '/' + path
    upgrade = any(value.lower() == b'websocket' for value in _values(headers, b'upgrade'))
    kept = [(name, value) for name, value in headers if name.lower() not in _HOP_HEADERS]
    kept = [(b'Host', authority), *kept, (b'Connection', b'Upgrade' if upgrade else b'close')]
    if upgrade:
        kept.append((b'Upgrade', b'websocket'))
    head = b' '.join((method, path.encode(), version)) + b'\r\n'
    head += b''.join(name + b': ' + value + b'\r\n' for name, value in kept) + b'\r\n'
    host, port = _target(url.hostname, url.port or 80, _http_reply)
    return _Request(host, port, _http_reply, head, 'upgrade' if upgrade else _body(headers))


def _same_computer(sock):
    """The site is another interface of this computer: both ends of the connection have one address."""
    try:
        return sock.getsockname()[0] == sock.getpeername()[0]
    except OSError:             # already reset
        return False


class Proxy:
    """A local HTTP CONNECT, plain HTTP and SOCKS5 proxy on one port.

    `strategy` applies to every site, `rules` maps a domain with its subdomains
    to another strategy or to None (send unchanged). A resolver passed in stays
    open when the proxy closes. Its own one asks the network only where every encrypted one is closed.
    """

    def __init__(self, strategy=DEFAULTS[0], *, rules=None, resolver=None, connect_timeout=10,
                 limit=512, password=None):
        self._own_resolver = resolver is None
        self._resolver = Resolver(system='closed') if resolver is None else resolver
        self._connect_timeout, self._limit = connect_timeout, limit
        self._password = str(password).encode() if password else None
        self._rules, self._sessions, self._moved, self._server, self._local = {}, set(), {}, None, None
        self._switch = asyncio.Lock()
        self._count = dict.fromkeys(('total', 'changed', 'degraded', 'failed', 'rejected', 'up', 'down'), 0)
        self.use(strategy)
        for domain, item in (rules or {}).items():
            self.use(item, domain)

    async def start(self, port=0, host='127.0.0.1'):
        """Listen and return the port. Any address other than loopback needs a password."""
        port, host = valid_port(port) if port != 0 else 0, '127.0.0.1' if host == 'localhost' else host
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            raise UnblockError('invalid_server') from None
        if not loopback and not self._password:
            raise UnblockError('password_required')
        async with self._switch:
            if self._server is not None:
                raise UnblockError('already_running')
            server = None
            try:
                server = await asyncio.start_server(self._serve, host, port, limit=CHUNK, start_serving=False)
                self._server, self._local = server, (host, server.sockets[0].getsockname()[1], loopback)
                await server.start_serving()
            except BaseException as error:
                self._server = self._local = None
                if server is not None:
                    server.close()
                if isinstance(error, OSError):
                    raise UnblockError('port_busy') from None
                raise
            return self.port

    @property
    def port(self):
        return self._local[1] if self._local else None

    async def close(self):
        """Stop listening and end every connection."""
        async with self._switch:
            server, self._server, self._local = self._server, None, None
            if server is not None:
                server.close()
            sessions = tuple(self._sessions)
            for task in sessions:
                task.cancel()
            await asyncio.gather(*sessions, return_exceptions=True)
            if server is not None:
                await server.wait_closed()
            if self._own_resolver:
                await self._resolver.close()

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *_):
        await self.close()

    def use(self, strategy, domain=None):
        """Change the common strategy or the rule of one domain for new connections."""
        if strategy is not None and not isinstance(strategy, Strategy):
            raise UnblockError('invalid_strategy')
        if domain is None:
            self._strategy = strategy
        else:
            self._rules[valid_host(domain).rstrip('.')] = strategy

    def forget(self, domain):
        self._rules.pop(valid_host(domain).rstrip('.'), None)

    def strategy_for(self, name):
        name = name.rstrip('.').lower()
        while name:
            if name in self._rules:
                return self._rules[name]
            name = name.partition('.')[2]
        return self._strategy

    def state(self):
        """Counters and settings. Never a visited name or address."""
        count = self._count
        return dict(running=self._server is not None, port=self.port,
                    strategy=self._strategy.to_dict() if self._strategy else None, rules=len(self._rules),
                    active=len(self._sessions), total=count['total'], changed=count['changed'],
                    degraded=count['degraded'], failed=count['failed'], rejected=count['rejected'],
                    bytes_up=count['up'], bytes_down=count['down'])

    # Accepting a request

    async def _serve(self, reader, writer):
        if len(self._sessions) >= self._limit or self._server is None:
            self._count['rejected'] += 1
            writer.transport.abort()
            return
        task = asyncio.current_task()
        self._sessions.add(task)
        self._count['total'] += 1
        try:
            await self._session(reader, writer)
            writer.close()
            await writer.wait_closed()
        except (OSError, EOFError, asyncio.LimitOverrunError):
            writer.transport.abort()
        except asyncio.CancelledError:
            writer.transport.abort()
            raise
        finally:
            self._sessions.discard(task)

    async def _session(self, reader, writer):
        try:
            async with asyncio.timeout(_GREETING_TIME):
                first = await reader.readexactly(1)
                accept = self._accept_socks if first == b'\x05' else self._accept_http
                request = await accept(first, reader, writer)
            sock = await self._open(request, writer)
        except _Refused as refused:
            await self._refuse(reader, writer, refused.reply)
            return
        with sock:
            if not request.head:
                writer.write(request.reply(None))
            await self._relay(reader, writer, sock, request)

    async def _refuse(self, reader, writer, reply):
        writer.write(reply)
        await writer.drain()
        writer.write_eof()
        try:                    # unread input would turn the close into a reset and lose the reply
            async with asyncio.timeout(.5):
                while await reader.read(CHUNK):
                    pass
        except TimeoutError:
            pass

    def _allowed(self, given):
        return self._password is None or hmac.compare_digest(given, self._password)

    async def _accept_socks(self, _, reader, writer):
        """RFC 1928 and RFC 1929."""
        methods = await reader.readexactly((await reader.readexactly(1))[0])
        method = 2 if 2 in methods and (self._password is not None or 0 not in methods) else 0
        if method not in methods or (method == 0 and self._password is not None):
            raise _Refused(b'\x05\xff')
        writer.write(bytes([5, method]))
        if method == 2:
            await reader.readexactly(1)
            await reader.readexactly((await reader.readexactly(1))[0])
            given = await reader.readexactly((await reader.readexactly(1))[0])
            if not self._allowed(given):
                raise _Refused(b'\x01\x01')
            writer.write(b'\x01\0')
        _, command, _, kind = await reader.readexactly(4)
        if kind == 3:
            host = (await reader.readexactly((await reader.readexactly(1))[0])).decode('utf-8', 'replace')
        elif kind in (1, 4):
            host = str(ipaddress.ip_address(await reader.readexactly(4 if kind == 1 else 16)))
        else:
            raise _Refused(b'\x05\x08\0\x01' + bytes(6))
        port = int.from_bytes(await reader.readexactly(2), 'big')
        if command != 1:
            raise _Refused(_socks_reply('unsupported_command'))
        return _Request(*_target(host, port, _socks_reply), _socks_reply)

    async def _accept_http(self, first, reader, _):
        head = first + await reader.readuntil(b'\r\n\r\n')
        try:
            line, *rest = head[:-4].split(b'\r\n')
            method, target, version = line.split(b' ')
            headers = _headers(rest)
            if version not in (b'HTTP/1.1', b'HTTP/1.0'):
                raise ValueError
            self._check_basic(headers)
            if method != b'CONNECT':
                return _forward(method, target, version, headers)
            host, _, port = target.decode('ascii').rpartition(':')
            return _Request(*_target(host, port, _http_reply), _http_reply)
        except ValueError:
            raise _Refused(_http_reply('bad_request')) from None

    def _check_basic(self, headers):
        given = b''
        for value in _values(headers, b'proxy-authorization')[:1]:
            scheme, _, token = value.partition(b' ')
            try:
                given = base64.b64decode(token, validate=True).partition(b':')[2] if scheme.lower() == b'basic' else b''
            except binascii.Error:
                pass
        if not self._allowed(given):
            raise _Refused(_http_reply('password_required'))

    # Reaching the site

    def _forbidden(self, address, port, writer):
        """Never connect to this proxy itself. Other computers must not reach services of this one."""
        host, own_port, loopback = self._local or ('127.0.0.1', None, True)
        ip = ipaddress.ip_address(address)
        ip = getattr(ip, 'ipv4_mapped', None) or ip
        mine = ip.is_loopback or ip.is_unspecified or str(ip) in (host, writer.get_extra_info('sockname')[0])
        return mine and (port == own_port or not loopback)

    async def _open(self, request, writer):
        try:
            addresses = await self._resolver.resolve(request.host)
            if any(self._forbidden(item, request.port, writer) for item in addresses):
                raise UnblockError('not_allowed')
            sock = await connect(addresses, request.port, self._connect_timeout)
            if self._local and not self._local[2] and _same_computer(sock):
                sock.close()
                raise UnblockError('not_allowed')
            return sock
        except UnblockError as error:
            code = error.code
        except TimeoutError:
            code = 'connect_timeout'
        except ConnectionRefusedError:
            code = 'connect_refused'
        except OSError:
            code = 'connect_failed'
        self._count['failed'] += 1
        raise _Refused(request.reply(code))

    # Moving bytes

    async def _relay(self, reader, writer, sock, request):
        """Both directions until both end. After one ends, silence in the other is limited."""
        tasks = {asyncio.ensure_future(self._upload(reader, sock, request)),
                 asyncio.ensure_future(self._download(sock, writer))}
        pending, timeout = tasks, None
        try:
            while pending:
                moved = self._moved.get(sock)
                done, pending = await asyncio.wait(pending, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
                if pending and not done and moved == self._moved.get(sock):
                    raise TimeoutError
                timeout = _HALF_OPEN_TIME
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self._moved.pop(sock, None)

    def _passed(self, sock, way, size):
        self._count[way] += size
        self._moved[sock] = self._moved.get(sock, 0) + size

    async def _upload(self, reader, sock, request):
        try:
            await self._upload_all(reader, sock, request, self.strategy_for(request.host))
        except _SiteClosed:
            pass

    async def _upload_all(self, reader, sock, request, strategy):
        if request.head:
            await self._first(sock, request.head, strategy)
            if request.body != 'upgrade':
                await self._send_body(reader, sock, request.body)
                # A second request could be for another site, so nothing more is forwarded.
                if not await reader.read(1):
                    self._finish(sock)
                return
        elif strategy is not None:
            # After a HelloRetryRequest the client sends the name a second time.
            for index in range(2):
                data = await self._flight(reader)
                if data and (index == 0 or data[0] in (0x14, 0x16)):
                    await self._first(sock, data, strategy)
                elif data:
                    await self._send(sock, data)
        while data := await reader.read(CHUNK):
            await self._send(sock, data)
        self._finish(sock)

    async def _flight(self, reader):
        """The next bytes of the client, completed while they look like a TLS or HTTP beginning."""
        data = await reader.read(CHUNK)
        try:
            async with asyncio.timeout(_FLIGHT_TIME):
                while data and needs_more(data):
                    more = await reader.read(CHUNK)
                    if not more:
                        break
                    data += more
        except TimeoutError:
            pass
        return data

    async def _first(self, sock, data, strategy):
        steps = plan(data, strategy)
        try:
            applied = await transmit(sock, steps)
        except OSError:
            raise _SiteClosed from None
        self._passed(sock, 'up', len(data))
        self._count['changed'] += len(steps) > 1 or steps[0].data != data
        self._count['degraded'] += not applied

    async def _send(self, sock, data):
        try:
            await asyncio.get_running_loop().sock_sendall(sock, data)
        except OSError:
            raise _SiteClosed from None
        self._passed(sock, 'up', len(data))

    @staticmethod
    def _finish(sock):
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    async def _send_body(self, reader, sock, length):
        while length != 'chunked' and length:
            data = await reader.read(min(CHUNK, length))
            if not data:
                raise EOFError
            await self._send(sock, data)
            length -= len(data)
        while length == 'chunked':
            line = await reader.readuntil(b'\r\n')
            size = line.split(b';')[0].strip()
            if not re.fullmatch(rb'[0-9a-fA-F]{1,15}', size):
                raise EOFError
            await self._send(sock, line)
            if int(size, 16):
                await self._send_body(reader, sock, int(size, 16) + 2)
                continue
            while line != b'\r\n':              # trailers end with an empty line
                line = await reader.readuntil(b'\r\n')
                await self._send(sock, line)
            return

    async def _download(self, sock, writer):
        loop = asyncio.get_running_loop()
        while data := await loop.sock_recv(sock, CHUNK):
            writer.write(data)
            self._passed(sock, 'down', len(data))
            await writer.drain()
        writer.write_eof()


# Finding a strategy

@dataclass(frozen=True)
class Trial:
    """One strategy against one site.

    code: 'ok', 'timeout', 'reset', 'closed', 'refused', 'network', 'certificate', 'tls',
        'invalid_http', 'truncated' or 'unsupported' (this system cannot perform the strategy).
    stage: where the last attempt ended: 'connect', 'tls', 'http' or 'body'.
    """

    strategy: Strategy | None
    ok: bool
    code: str
    stage: str
    bytes: int = 0              # response body bytes, up to SAMPLE
    received: int = 0           # all TCP bytes from the site, shows where a cut happened
    ms: int = 0                 # time to a finished TLS handshake

    def to_dict(self):
        return dict(strategy=self.strategy.to_dict() if self.strategy else None, ok=self.ok, code=self.code,
                    stage=self.stage, bytes=self.bytes, received=self.received, ms=self.ms)


@dataclass(frozen=True)
class Result:
    """`code`: 'direct' (opens without help), 'found', 'failed' or 'unreachable' (no TCP connection)."""

    strategy: Strategy | None
    trials: tuple[Trial, ...]
    code: str

    @property
    def full_sample(self):
        """The accepted trial received at least 32 KiB. Otherwise a cut after 16-20 KiB is not excluded."""
        return any(trial.ok and trial.bytes >= SAMPLE for trial in self.trials)

    def to_dict(self):
        return dict(code=self.code, strategy=self.strategy.to_dict() if self.strategy else None,
                    full_sample=self.full_sample, trials=[trial.to_dict() for trial in self.trials])


async def _attempt(addresses, host, port, strategy, timeout, context):
    """A real connection: TCP, TLS with a certificate check, HTTP and the body sample."""
    progress, link, ms = dict(stage='connect', bytes=0), None, 0
    code, begin = 'ok', time.perf_counter()
    try:
        async with asyncio.timeout(3 * timeout):
            with await connect(addresses, port, timeout) as sock:
                progress['stage'] = 'tls'
                link = TlsLink(sock, context, host, strategy)
                async with asyncio.timeout(timeout):
                    await link.handshake()
                ms = round((time.perf_counter() - begin) * 1000)
                progress['stage'] = 'http'
                authority = f'[{host}]' if ':' in host else host
                if not await sample(link, authority if port == 443 else f'{authority}:{port}', timeout, progress):
                    code = 'truncated'
    except (OSError, EOFError, h11.RemoteProtocolError) as error:
        code = failure(error, progress['stage'])
    return Trial(strategy, code == 'ok', code, progress['stage'], min(progress['bytes'], SAMPLE),
                 link.received if link else 0, ms)


_RESULTS = OrderedDict()


class Finder:
    """Picks a strategy per site and network. Results stay in memory only, for `ttl` seconds."""

    def __init__(self, *, resolver=None, context=None, network=network_key, ttl=6 * 3600, parallel=3, cache=None):
        self._own_resolver = resolver is None
        self._resolver = Resolver(system='closed') if resolver is None else resolver
        self._context, self._network, self._ttl, self._parallel = context, network, ttl, max(1, parallel)
        self._cache = OrderedDict() if cache is None else cache
        self._running = set()

    async def find(self, host, *, port=443, strategies=DEFAULTS, attempts=2, timeout=5, refresh=False):
        """Try the site unchanged, then each strategy from the lightest. Every attempt must succeed."""
        host, port, strategies = valid_host(host).rstrip('.'), valid_port(port), tuple(strategies)
        if not all(isinstance(item, Strategy) for item in strategies):
            raise UnblockError('invalid_strategy')
        key = (host, port, self._network() if callable(self._network) else self._network, strategies)
        until, result = self._cache.get(key, (0, None))
        if result is not None and until > time.monotonic() and not refresh:
            return result
        task = asyncio.ensure_future(self._search(host, port, strategies, max(1, attempts), timeout))
        self._running.add(task)
        try:
            result = await task
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            raise UnblockError('cancelled') from None
        finally:
            self._running.discard(task)
        if result.code in ('direct', 'found'):
            self._cache[key] = (time.monotonic() + self._ttl, result)
            self._cache.move_to_end(key)
            while len(self._cache) > 512:
                self._cache.popitem(last=False)
        return result

    def cancel(self):
        """Stop every running search. Its caller gets UnblockError('cancelled')."""
        for task in self._running:
            task.cancel()

    def forget(self):
        self._cache.clear()

    async def close(self):
        running = tuple(self._running)
        self.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        if self._own_resolver:
            await self._resolver.close()

    async def _search(self, host, port, strategies, attempts, timeout):
        addresses = await self._resolver.resolve(host)
        context = self._context or _trust()

        async def attempt(strategy):
            for _ in range(attempts):
                trial = await _attempt(addresses, host, port, strategy, timeout, context)
                if not trial.ok:
                    break
            return trial

        trials = [await attempt(None)]
        if trials[0].ok:
            return Result(None, tuple(trials), 'direct')
        if trials[0].stage == 'connect':
            return Result(None, tuple(trials), 'unreachable')
        able = await asyncio.to_thread(capabilities)
        trials += [Trial(item, False, 'unsupported', 'connect') for item in strategies if not supported(item, able)]
        ready = [item for item in strategies if supported(item, able)]
        for start in range(0, len(ready), self._parallel):
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(attempt(item)) for item in ready[start:start + self._parallel]]
                for task in tasks:
                    trials.append(await task)
                    if trials[-1].ok:
                        for other in tasks:
                            other.cancel()
                        return Result(trials[-1].strategy, tuple(trials), 'found')
        return Result(None, tuple(trials), 'failed')


async def find(host, *, port=443, strategies=DEFAULTS, attempts=2, timeout=5):
    """`Finder.find` with encrypted DNS, public roots and one cache per process."""
    finder = Finder(cache=_RESULTS)
    try:
        return await finder.find(host, port=port, strategies=strategies, attempts=attempts, timeout=timeout)
    finally:
        await finder.close()
