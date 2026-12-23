#!/usr/bin/env python3
"""Personal SOCKS5 and HTTP CONNECT proxy that leaves from its own IPv6 prefix.

One standalone file for the owner's Linux server: standard library only, Python
3.8 or later, no root. `ipv6_prefix.plan()` copies it there together with the
unit that adds `ip -6 route ... local PREFIX dev lo`. That route makes the kernel
accept replies to every address of the prefix, IPV6_FREEBIND lets this process
use an address that is not assigned to an interface.

Login `USER` follows --mode. `USER-session-NAME` keeps one address for --ttl
seconds, `USER-session-NAME-ttl-60` for its own period. Sessions live in memory:
a restart gives them new addresses. An open connection never changes its address.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import errno
import hmac
import ipaddress
import json
import os
import re
import secrets
import signal
import socket
import ssl
import stat
import sys
import time


IPV6_FREEBIND = 78          # linux/in6.h, Linux 4.15. The socket module has no name for it.
IP_FREEBIND = 15            # linux/in.h, accepted on IPv6 sockets by older kernels.
RTF_LOCAL = 0x80000000      # linux/ipv6_route.h
RTF_GATEWAY = 0x0002

MODES = ('random', 'session', 'rotate')
IPV4 = ('off', 'direct')
MAX_HEADERS = 16 * 1024
MAX_TTL = 30 * 86400
CHUNK = 64 * 1024
CLOSE_TIMEOUT = 30
LOOKUPS = 64

_USER = re.compile(r'[A-Za-z0-9_.-]{1,64}')
_PASSWORD = re.compile(r'[!-~]{12,128}')
_SESSION = re.compile(r'-session-([A-Za-z0-9_.]{1,64})(?:-ttl-([0-9]{1,7}))?')
_HOST = re.compile(r'(?=.{1,253}$)[A-Za-z0-9_-]{1,63}(?:\.[A-Za-z0-9_-]{1,63})*\.?')

# Explicit lists: `is_global` differs between Python releases.
_UNICAST6 = ipaddress.ip_network('2000::/3')
_SPECIAL = [ipaddress.ip_network(text) for text in (
    # Teredo, ORCHID, benchmarking, documentation and 6to4, which embeds an IPv4 address.
    '2001::/23', '2001:db8::/32', '2002::/16', '3fff::/20',
    '0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12',
    '192.0.0.0/24', '192.0.2.0/24', '192.88.99.0/24', '192.168.0.0/16', '198.18.0.0/15',
    '198.51.100.0/24', '203.0.113.0/24', '224.0.0.0/4', '240.0.0.0/4')]

#: Closed codes: SOCKS5 reply (RFC 1928) and HTTP status.
REPLIES = {
    'blocked': (2, '403 Forbidden'),
    'ipv4_disabled': (8, '502 Bad Gateway'),
    'name_not_found': (4, '502 Bad Gateway'),
    'unreachable': (4, '502 Bad Gateway'),
    'refused': (5, '502 Bad Gateway'),
    'timeout': (6, '504 Gateway Timeout'),
    'busy': (1, '503 Service Unavailable'),
    'source_unavailable': (1, '500 Internal Server Error'),
    'invalid_target': (1, '400 Bad Request'),
    'unsupported_command': (7, '405 Method Not Allowed'),
    'unsupported_address': (8, '400 Bad Request'),
}


class StartError(Exception):
    """The server cannot start. Only a closed code, never a secret or file text."""


class Refused(Exception):
    """One request was refused with a code from REPLIES."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def public(address):
    """True for an address of the public internet, so the server's own network stays closed."""
    if address.version == 6 and address not in _UNICAST6:
        return False
    return not any(address in network for network in _SPECIAL if network.version == address.version)


def valid_user(value):
    return isinstance(value, str) and bool(_USER.fullmatch(value)) and '-session-' not in value


def valid_password(value):
    return isinstance(value, str) and bool(_PASSWORD.fullmatch(value))


def login(user, session=None, ttl=None):
    """The login that selects a session. Raises ValueError for a name the server would refuse."""
    if session is None:
        if ttl is not None:
            raise ValueError('session')
        return user
    text = f'{user}-session-{session}' + ('' if ttl is None else f'-ttl-{ttl}')
    if type(ttl) not in (int, type(None)) or read_login(text, user) is None:
        raise ValueError('session')
    return text


def read_login(value, user):
    """(session or None, ttl or None) for an accepted login, otherwise None."""
    rest = value[len(user):]
    if not hmac.compare_digest(value[:len(user)].encode(), user.encode()):
        return None
    if not rest:
        return None, None
    match = _SESSION.fullmatch(rest)
    if not match:
        return None
    ttl = None if match.group(2) is None else int(match.group(2))
    if ttl is not None and not 1 <= ttl <= MAX_TTL:
        return None
    return match.group(1), ttl


class Host:
    """What the kernel says about this server: its addresses, gateways and the local route."""

    def __init__(self, root='/proc/net', refresh=30, clock=time.monotonic):
        self.root, self.refresh, self.clock = root, refresh, clock
        self._read_at, self._own, self._gateways, self._local = None, frozenset(), frozenset(), ()

    def _lines(self, name):
        try:
            with open(os.path.join(self.root, name), encoding='ascii') as stream:
                return stream.read().splitlines()
        except (OSError, UnicodeError):
            raise StartError('host_unreadable') from None

    def _load(self):
        now = self.clock()
        if self._read_at is not None and now - self._read_at < self.refresh:
            return
        own, gateways, local, last = set(), set(), [], None
        try:
            for line in self._lines('if_inet6'):
                own.add(ipaddress.IPv6Address(int(line.split()[0], 16)))
            for line in self._lines('fib_trie'):
                text = line.strip()
                if text.startswith('|-- '):
                    last = text[4:]
                elif text == '/32 host LOCAL':
                    own.add(ipaddress.IPv4Address(last))
            for line in self._lines('ipv6_route'):
                field = line.split()
                flags = int(field[8], 16)
                if flags & RTF_GATEWAY:
                    gateways.add(ipaddress.IPv6Address(int(field[4], 16)))
                if flags & RTF_LOCAL and field[9] == 'lo':
                    local.append(ipaddress.IPv6Network((int(field[0], 16), int(field[1], 16))))
        except (IndexError, ValueError, TypeError):
            raise StartError('host_unreadable') from None
        self._read_at, self._own, self._gateways, self._local = now, own, gateways, local

    def own(self, address):
        self._load()
        return address in self._own

    def reserved(self, address):
        self._load()
        return address in self._own or address in self._gateways

    def routed(self, prefix):
        """True when replies to the whole prefix are delivered to this server."""
        self._load()
        return any(prefix.subnet_of(network) for network in self._local)


class Addresses:
    """Chooses the source address of a connection.

    random:  a new address for every connection
    session: one address for a login until the lifetime ends
    rotate:  a ring of `size` addresses used in turn, each replaced after the lifetime
    """

    def __init__(self, prefix, mode='random', size=16, ttl=600, exclude=(), reserved=None,
                 max_sessions=1024, clock=time.monotonic):
        self.prefix, self.mode, self.size, self.ttl = prefix, mode, size, ttl
        self.exclude, self.clock = tuple(exclude), clock
        # A small prefix must keep room for new addresses beside the held ones.
        self.max_sessions = max(1, min(max_sessions, prefix.num_addresses // 4))
        self.reserved = reserved or (lambda address: False)
        self.sessions, self.ring, self.turn = OrderedDict(), [], 0

    def usable(self, address):
        value = int(address)
        interface = value & (1 << 64) - 1
        # The zero identifier is the subnet-router anycast address (RFC 4291).
        # The last 128 identifiers are reserved for anycast in both formats (RFC 2526).
        if (not interface or address == self.prefix.network_address
                or 0xfdffffffffffff80 <= interface <= 0xfdffffffffffffff or interface >= 0xffffffffffffff80):
            return False
        return not any(address in network for network in self.exclude) and not self.reserved(address)

    def _fresh(self, busy=()):
        for _ in range(256):
            offset = secrets.randbits(128 - self.prefix.prefixlen)
            address = self.prefix.network_address + offset
            if address not in busy and self.usable(address):
                return address
        raise Refused('source_unavailable')

    def _held(self):
        return {address for address, _ in self.ring} | {address for address, _ in self.sessions.values()}

    def _deadline(self, ttl):
        ttl = self.ttl if ttl is None else ttl
        return self.clock() + ttl if ttl else float('inf')

    def pick(self, session=None, ttl=None):
        if session is None and self.mode == 'session':
            session = ''
        if session is not None:
            return self._session(session, ttl)
        if self.mode == 'rotate':
            return self._rotate()
        return self._fresh(self._held())

    def _session(self, name, ttl):
        address, until = self.sessions.get(name, (None, 0))
        if address is None or until <= self.clock():
            address, until = self._fresh(self._held()), self._deadline(ttl)
        self.sessions[name] = address, until
        self.sessions.move_to_end(name)
        if len(self.sessions) > self.max_sessions:
            self.sessions.popitem(last=False)
        return address

    def _rotate(self):
        index = self.turn
        if index == len(self.ring):
            self.ring.append((self._fresh(self._held()), self._deadline(None)))
        elif self.ring[index][1] <= self.clock():
            self.ring[index] = self._fresh(self._held()), self._deadline(None)
        self.turn = (index + 1) % self.size
        return self.ring[index][0]


class Guard:
    """Pauses a client after repeated wrong passwords. Loopback is an SSH tunnel of the owner."""

    def __init__(self, limit=10, window=60, size=4096, clock=time.monotonic):
        self.limit, self.window, self.size, self.clock = limit, window, size, clock
        self.failures = OrderedDict()

    @staticmethod
    def _key(peer):
        address = ipaddress.ip_address(peer.partition('%')[0])
        address = getattr(address, 'ipv4_mapped', None) or address
        if address.is_loopback:
            return None
        return address if address.version == 4 else ipaddress.ip_network((address, 64), strict=False)

    def locked(self, peer):
        count, since = self.failures.get(self._key(peer), (0, 0))
        return count >= self.limit and self.clock() - since < self.window

    def failed(self, peer):
        key = self._key(peer)
        if key is None:
            return
        count, since = self.failures.pop(key, (0, self.clock()))
        if self.clock() - since >= self.window:
            count, since = 0, self.clock()
        self.failures[key] = count + 1, since
        if len(self.failures) > self.size:
            self.failures.popitem(last=False)


def freebind(sock):
    """Allow a source address that no interface has. False leaves it to ip_nonlocal_bind."""
    for level, option in ((socket.IPPROTO_IPV6, IPV6_FREEBIND), (socket.IPPROTO_IP, IP_FREEBIND)):
        try:
            sock.setsockopt(level, option, 1)
            return True
        except OSError:
            continue
    return False


def outgoing(address, source):
    """A socket for `address`. `source` is None only for IPv4 through the ordinary address."""
    try:
        sock = socket.socket(socket.AF_INET if address.version == 4 else socket.AF_INET6, socket.SOCK_STREAM)
    except OSError:                                     # No free descriptors.
        raise Refused('busy') from None
    try:
        sock.setblocking(False)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if source is not None:
            freebind(sock)
            try:
                sock.bind((str(source), 0))
            except OSError:
                raise Refused('source_unavailable') from None
        return sock
    except BaseException:
        sock.close()
        raise


def _abort(writer):
    """Drop a connection with everything unsent."""
    try:
        writer.transport.abort()
    except AttributeError:                              # Closed after a delayed flush (CPython gh-156512).
        pass


def _refusal(error):
    """A closed code for a failed connection attempt."""
    if isinstance(error, (asyncio.TimeoutError, TimeoutError)):
        return 'timeout'
    return 'refused' if getattr(error, 'errno', None) == errno.ECONNREFUSED else 'unreachable'


class Request:
    """An authorized request. `kind` selects the dialect of the reply."""

    def __init__(self, kind, host, port, session, ttl):
        self.kind, self.host, self.port, self.session, self.ttl = kind, host, port, session, ttl


class Server:
    def __init__(self, addresses, user, password, *, host=None, ipv4='off', max_connections=256,
                 handshake_timeout=10, connect_timeout=10, idle_timeout=900, fail_delay=0.5):
        self.addresses, self.host, self.ipv4 = addresses, host or Host(), ipv4
        self._user, self._password = user, password
        self.max_connections, self.fail_delay = max_connections, fail_delay
        self.handshake_timeout, self.connect_timeout = handshake_timeout, connect_timeout
        self.idle_timeout, self.guard = idle_timeout, Guard()
        self.max_pending = max(16, max_connections // 4)
        self.pending = self.active = 0
        self.tasks = set()

    # Accepting

    async def handle(self, reader, writer):
        """One client connection, from the first byte to the end of the transfer."""
        task = asyncio.current_task()
        self.tasks.add(task)
        try:
            peer = (writer.get_extra_info('peername') or ('',))[0]
            if self.pending >= self.max_pending or self.guard.locked(peer):
                return _abort(writer)
            self.pending += 1
            try:
                request = await asyncio.wait_for(self._handshake(reader, writer, peer), self.handshake_timeout)
            finally:
                self.pending -= 1
            if request:
                await self._serve(request, reader, writer)
        except asyncio.CancelledError:
            _abort(writer)                              # Only stop() cancels this task.
        except (OSError, EOFError, asyncio.TimeoutError, asyncio.LimitOverrunError, ValueError):
            pass
        finally:
            self.tasks.discard(task)
            await self._close(writer)

    @staticmethod
    async def _close(writer):
        """Flush and close. A slow client gets the end of its data, a stuck one loses the socket."""
        try:
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), CLOSE_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            _abort(writer)

    async def stop(self):
        while self.tasks:                               # wait_for of Python 3.8-3.11 can lose one cancel.
            for task in list(self.tasks):
                task.cancel()
            await asyncio.wait(list(self.tasks), timeout=1)

    def _authorize(self, name, password):
        try:
            name, password = name.decode('ascii'), password.decode('ascii')
        except UnicodeError:
            return None
        same = hmac.compare_digest(password.encode(), self._password.encode())
        parsed = read_login(name, self._user)
        return parsed if same else None

    async def _handshake(self, reader, writer, peer):
        first = await reader.readexactly(1)
        try:
            if first == b'\x05':
                return await self._socks(reader, writer, peer)
            return await self._http(first, reader, writer, peer)
        except Refused as refusal:
            await self._refuse('socks' if first == b'\x05' else 'http', writer, refusal.code)
            return None

    async def _wrong_password(self, peer):
        self.guard.failed(peer)
        await asyncio.sleep(self.fail_delay)

    async def _socks(self, reader, writer, peer):
        methods = await reader.readexactly((await reader.readexactly(1))[0])
        if b'\x02' not in methods:                      # RFC 1929 is the only accepted method.
            writer.write(b'\x05\xff')
            await writer.drain()
            return None
        writer.write(b'\x05\x02')
        await writer.drain()
        version, size = await reader.readexactly(2)
        name = await reader.readexactly(size)
        password = await reader.readexactly((await reader.readexactly(1))[0])
        allowed = self._authorize(name, password) if version == 1 else None
        if allowed is None:
            await self._wrong_password(peer)
            writer.write(b'\x01\x01')
            await writer.drain()
            return None
        writer.write(b'\x01\x00')
        await writer.drain()
        version, command, _, kind = await reader.readexactly(4)
        if version != 5 or kind not in (1, 3, 4):
            raise Refused('unsupported_address')
        if kind == 3:
            host = (await reader.readexactly((await reader.readexactly(1))[0])).decode('latin-1')
        else:
            host = str(ipaddress.ip_address(await reader.readexactly(4 if kind == 1 else 16)))
        port = int.from_bytes(await reader.readexactly(2), 'big')
        if command != 1:
            raise Refused('unsupported_command')
        return Request('socks', host, port, *allowed)

    async def _http(self, first, reader, writer, peer):
        head = first + await reader.readuntil(b'\r\n\r\n')
        lines = head.decode('latin-1').split('\r\n')
        words = lines[0].split(' ')
        if len(words) != 3 or not words[2].startswith('HTTP/1.'):
            raise Refused('invalid_target')
        allowed = None
        for line in lines[1:]:
            name, _, value = line.partition(':')
            scheme, _, token = value.strip().partition(' ')
            if name.lower() != 'proxy-authorization' or scheme.lower() != 'basic':
                continue
            try:
                user, separator, password = base64.b64decode(token.strip(), validate=True).partition(b':')
            except (binascii.Error, ValueError):
                break
            allowed = self._authorize(user, password) if separator else None
            if allowed is None:
                await self._wrong_password(peer)
            break
        if allowed is None:
            writer.write(b'HTTP/1.1 407 Proxy Authentication Required\r\n'
                         b'Proxy-Authenticate: Basic realm="proxy"\r\n'
                         b'Content-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            return None
        if words[0] != 'CONNECT':
            raise Refused('unsupported_command')
        match = re.fullmatch(r'(?:\[([0-9A-Fa-f:.]+)\]|([^:\[\]]+)):([0-9]{1,5})', words[1])
        if not match:
            raise Refused('invalid_target')
        return Request('http', match.group(1) or match.group(2), int(match.group(3)), *allowed)

    # Replying

    async def _refuse(self, kind, writer, code):
        reply, status = REPLIES[code]
        if kind == 'socks':
            writer.write(bytes((5, reply, 0, 1)) + bytes(6))
        else:
            allow = 'Allow: CONNECT\r\n' if code == 'unsupported_command' else ''
            writer.write((f'HTTP/1.1 {status}\r\n{allow}X-Proxy-Error: {code}\r\n'
                          'Content-Length: 0\r\nConnection: close\r\n\r\n').encode('ascii'))
        await writer.drain()

    @staticmethod
    async def _accept(kind, writer, bound):
        """The SOCKS5 reply names the address the site sees."""
        if kind == 'socks':
            address = ipaddress.ip_address(bound[0])
            writer.write(b'\x05\x00\x00' + (b'\x01' if address.version == 4 else b'\x04')
                         + address.packed + bound[1].to_bytes(2, 'big'))
        else:
            writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
        await writer.drain()

    # Connecting

    def _allowed(self, address):
        # The whole prefix is delivered to this server, so a target inside it
        # would open the server's own local services.
        return public(address) and address not in self.addresses.prefix and not self.host.own(address)

    async def _targets(self, host, port):
        """Checked numeric addresses. The name is not resolved again before connecting."""
        if not 1 <= port <= 65535:
            raise Refused('invalid_target')
        try:
            found = [ipaddress.ip_address(host)]
        except ValueError:
            if not _HOST.fullmatch(host):
                raise Refused('invalid_target') from None
            try:
                rows = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
                found = [ipaddress.ip_address(row[4][0].partition('%')[0]) for row in rows]
            except (OSError, UnicodeError):
                raise Refused('name_not_found') from None
        allowed = [address for address in OrderedDict.fromkeys(found) if self._allowed(address)]
        six = [address for address in allowed if address.version == 6]
        if six:
            return six[:3]
        if not allowed:
            raise Refused('blocked')
        # The server's IPv4 address is one for all sessions. It is used only by an explicit
        # setting and only for a site without IPv6, never as a silent replacement.
        if self.ipv4 != 'direct':
            raise Refused('ipv4_disabled')
        return allowed[:3]

    async def _dial(self, targets, port, source):
        loop, code = asyncio.get_running_loop(), 'unreachable'
        share = self.connect_timeout / len(targets)     # A silent address leaves time for the next one.
        for address in targets:
            sock = outgoing(address, source if address.version == 6 else None)
            try:
                await asyncio.wait_for(loop.sock_connect(
                    sock, (str(address), port, 0, 0) if address.version == 6 else (str(address), port)), share)
                return sock
            except (OSError, asyncio.TimeoutError) as error:
                sock.close()
                code = _refusal(error)
            except BaseException:
                sock.close()
                raise
        raise Refused(code)

    async def _connect(self, request):
        targets = await self._targets(request.host, request.port)
        source = None
        if targets[0].version == 6:
            source = self.addresses.pick(request.session, request.ttl)
        return await self._dial(targets, request.port, source)

    async def _serve(self, request, reader, writer):
        if self.active >= self.max_connections:
            return await self._refuse(request.kind, writer, 'busy')
        self.active += 1
        remote = None
        try:
            try:
                sock = await asyncio.wait_for(self._connect(request), self.connect_timeout)
            except asyncio.TimeoutError:
                return await self._refuse(request.kind, writer, 'timeout')
            except Refused as refusal:
                return await self._refuse(request.kind, writer, refusal.code)
            except StartError:                          # /proc became unreadable: nothing can be checked.
                return await self._refuse(request.kind, writer, 'source_unavailable')
            bound = sock.getsockname()
            try:
                incoming, remote = await asyncio.open_connection(sock=sock, limit=CHUNK)
            except BaseException:
                sock.close()
                raise
            await self._accept(request.kind, writer, bound)
            await self._relay((reader, writer), (incoming, remote))
        except asyncio.CancelledError:
            for stream in (writer, remote):
                if stream:
                    _abort(stream)
            raise
        finally:
            try:
                if remote:                              # The slot is free when the socket is closed.
                    writer.close()                      # handle() waits for the client.
                    await self._close(remote)
            finally:
                self.active -= 1

    async def _relay(self, client, target):
        """Copy both directions. The end of one direction does not cut the other."""
        clock = asyncio.get_running_loop().time
        seen = clock()

        async def copy(reader, writer):
            nonlocal seen
            while True:
                data = await reader.read(CHUNK)
                if not data:
                    break
                seen = clock()
                writer.write(data)
                await writer.drain()
                seen = clock()
            if writer.can_write_eof():
                writer.write_eof()
            else:                                       # TLS has no half-closed state in asyncio.
                writer.close()

        pending = {asyncio.ensure_future(copy(client[0], target[1])),
                   asyncio.ensure_future(copy(target[0], client[1]))}
        everything = tuple(pending)
        try:
            while pending:
                left = self.idle_timeout - (clock() - seen)
                if left <= 0:
                    return
                done, pending = await asyncio.wait(pending, timeout=left, return_when=asyncio.FIRST_COMPLETED)
                if any(task.exception() for task in done):
                    return
        finally:
            for task in everything:
                task.cancel()
            await asyncio.gather(*everything, return_exceptions=True)


# Command line


def read_auth(path):
    """`user:password` from a file that other accounts cannot read."""
    try:
        with open(path, encoding='ascii') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o007:
                raise StartError('auth_file_exposed')
            user, separator, password = stream.read(512).strip('\r\n').partition(':')
    except (OSError, UnicodeError):
        raise StartError('auth_file_unreadable') from None
    if not separator or not valid_user(user) or not valid_password(password):
        raise StartError('auth_file_invalid')
    return user, password


def _listen(text):
    match = re.fullmatch(r'(?:\[([^\]]+)\]|([^:]+)):([0-9]{1,5})', text)
    if not match or int(match.group(3)) > 65535:
        raise argparse.ArgumentTypeError('use ADDRESS:PORT or [ADDRESS]:PORT')
    try:
        return str(ipaddress.ip_address(match.group(1) or match.group(2))), int(match.group(3))
    except ValueError:
        raise argparse.ArgumentTypeError('use a numeric address') from None


def _prefix(text):
    try:
        prefix = ipaddress.IPv6Network(text)
    except ValueError:
        raise argparse.ArgumentTypeError('use an IPv6 prefix without host bits') from None
    if not public(prefix.network_address) or not 16 <= prefix.prefixlen <= 120:
        raise argparse.ArgumentTypeError('use a public prefix from /16 to /120')
    return prefix


def _network(text):
    try:
        return ipaddress.IPv6Network(text)
    except ValueError:
        raise argparse.ArgumentTypeError('use an IPv6 address or prefix') from None


def _between(low, high):
    def read(text):
        if not (text.isascii() and text.isdigit() and low <= int(text) <= high):
            raise argparse.ArgumentTypeError(f'use a number from {low} to {high}')
        return int(text)
    return read


def parser():
    result = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add = result.add_argument
    add('--prefix', type=_prefix, required=True, help='addresses for outgoing connections')
    add('--auth-file', required=True, help='file with user:password, closed for other accounts')
    add('--listen', type=_listen, action='append', help='ADDRESS:PORT, repeatable (default 127.0.0.1:1080)')
    add('--mode', choices=MODES, default='random', help='address choice for a login without a session')
    add('--rotate-size', type=_between(1, 4096), default=16, help='addresses in the ring of --mode rotate')
    add('--ttl', type=_between(0, MAX_TTL), default=600,
        help='seconds an address is kept by a session or the ring, 0 keeps it until a restart')
    add('--ipv4', choices=IPV4, default='off',
        help='direct reaches sites without IPv6 from the ordinary IPv4 address of the server')
    add('--exclude', type=_network, action='append', default=[], help='address or prefix never used, repeatable')
    add('--max-connections', type=_between(1, 10000), default=256)
    add('--max-sessions', type=_between(1, 100000), default=1024)
    add('--connect-timeout', type=_between(1, 120), default=10)
    add('--idle-timeout', type=_between(1, 86400), default=900)
    add('--tls-cert', help='certificate chain in PEM, turns the listener into TLS')
    add('--tls-key', help='private key in PEM')
    add('--check', action='store_true', help='check the route, the address choice and the files, then exit')
    return result


def tls_context(cert, key):
    if not cert and not key:
        return None
    if not cert or not key:
        raise StartError('tls_files_incomplete')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(cert, key)
    except (OSError, ValueError):                       # ssl.SSLError is an OSError.
        raise StartError('tls_files_invalid') from None
    return context


def build(args):
    """A server ready to listen. Fails here instead of refusing every later connection."""
    user, password = read_auth(args.auth_file)
    if args.mode == 'rotate' and args.rotate_size > args.prefix.num_addresses // 4:
        raise StartError('prefix_too_small')
    host = Host()
    addresses = Addresses(args.prefix, args.mode, args.rotate_size, args.ttl, args.exclude, host.reserved,
                          args.max_sessions)
    if not host.routed(args.prefix):
        raise StartError('local_route_missing')
    try:
        outgoing(args.prefix.network_address, addresses._fresh()).close()
    except Refused as refusal:
        raise StartError(refusal.code) from None
    return Server(addresses, user, password, host=host, ipv4=args.ipv4, max_connections=args.max_connections,
                  connect_timeout=args.connect_timeout, idle_timeout=args.idle_timeout)


def notify_systemd():
    """Tell a Type=notify unit that the ports are open, so a failed start is visible at once."""
    path = os.environ.get('NOTIFY_SOCKET', '')
    if path[:1] not in ('/', '@'):
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(b'READY=1', path if path[0] == '/' else '\0' + path[1:])
    except OSError:
        pass


async def serve(server, listen, context=None, ready=None):
    """Listen until SIGTERM or cancellation. `ready` receives the bound (address, port) pairs."""
    loop, stopped = asyncio.get_running_loop(), asyncio.Event()
    # The default pool has five threads on a server with one processor: a few names
    # without an answer would stop every other connection.
    loop.set_default_executor(ThreadPoolExecutor(LOOKUPS))
    listeners = []
    try:
        for name in ('SIGINT', 'SIGTERM'):
            try:
                loop.add_signal_handler(getattr(signal, name), stopped.set)
            except (NotImplementedError, RuntimeError, ValueError):
                pass
        tls = dict(ssl=context, ssl_handshake_timeout=server.handshake_timeout) if context else {}
        for address, port in listen:
            try:
                listeners.append(await asyncio.start_server(
                    server.handle, address, port, limit=MAX_HEADERS, backlog=128, **tls))
            except OSError:
                raise StartError('listen_failed') from None
        if ready:
            ready([sock.getsockname()[:2] for listener in listeners for sock in listener.sockets])
        await stopped.wait()
    finally:
        for listener in listeners:
            listener.close()
        await server.stop()


def main(argv=None):
    args = parser().parse_args(argv)

    def report(status, **details):
        print(json.dumps(dict(status=status, prefix=str(args.prefix), mode=args.mode, ipv4=args.ipv4, **details)),
              flush=True)

    try:
        if not sys.platform.startswith('linux'):
            raise StartError('linux_required')
        context = tls_context(args.tls_cert, args.tls_key)
        server = build(args)
        if args.check:
            report('ok')
            return 0

        def ready(bound):
            report('ready', listen=[list(pair) for pair in bound])
            notify_systemd()

        asyncio.run(serve(server, args.listen or [('127.0.0.1', 1080)], context, ready))
    except StartError as error:
        print(f'ipv6-prefix: {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
