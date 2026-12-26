"""Questions from a TV and the first, unmodified flight of its HTTPS connection."""
from __future__ import annotations

import asyncio
import ipaddress
import secrets
import socket
import struct
import time

from proxy_workbench.base.route_policy import _host
from proxy_workbench.base.socket_address import socket_address
from proxy_workbench.network.dns import lab
from proxy_workbench.unblock.nodes.profile import _under
from proxy_workbench.unblock.sharing.share_home import lent
from proxy_workbench.unblock.ways import tls_hello


TTL, MAX_NAMES, MAX_SITES = 30, 512, 64
MAX_QUERY = 1232
_HEADER = struct.Struct('!6H')


def site(value):
    name = _host(value)
    if type(name) is not str or not lent(name, 443) or name.endswith('.arpa'):
        raise ValueError
    return name


def _question(data):
    if type(data) is not bytes or not 17 <= len(data) <= MAX_QUERY:
        raise ValueError
    ident, flags, questions, answers, authority, extra = _HEADER.unpack_from(data)
    if (questions, answers, authority) != (1, 0, 0) or extra > 1 or flags & ~0x130:
        raise ValueError
    name, kind, family = lab.parse_message(data).question
    name = site(name)
    wire = lab.encode_name(name)
    end = 16 + len(wire)
    # No compressed questions, embedded dots or extra records smuggled past the filter.
    if data[12:end - 4].lower() != wire or family != 1 or kind in (0, 41, 249, 250, 251, 252, 255):
        raise ValueError
    if extra:
        if len(data) < end + 11 or data[end:end + 3] != b'\0\0)' or (
                int.from_bytes(data[end + 9:end + 11], 'big') != len(data) - end - 11):
            raise ValueError
    elif end != len(data):
        raise ValueError
    return ident, flags & 0x100, name, kind, data[12:end]


def frame(data):
    return len(data).to_bytes(2, 'big') + data


async def read_frame(reader, limit):
    length = int.from_bytes(await reader.readexactly(2), 'big')
    if not 12 <= length <= limit:
        raise ValueError
    return await reader.readexactly(length)


async def _router(address, data, tcp):
    if tcp:
        reader, writer = await asyncio.open_connection(address, 53, limit=lab.TCP_LIMIT)
        try:
            writer.write(frame(data))
            await writer.drain()
            return await read_frame(reader, lab.TCP_LIMIT)
        finally:
            writer.close()
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        await loop.sock_connect(sock, socket_address(address, 53))
        await loop.sock_sendall(sock, data)
        return await loop.sock_recv(sock, lab.TCP_LIMIT + 1)


class Questions:
    """A ticket is short-lived and belongs to one device and one name, never to the entire LAN."""

    def __init__(self, host, devices, *, sites=(), router=None, clock=time.monotonic):
        self.host = ipaddress.IPv4Address(host).packed
        self.devices = frozenset(devices)
        if (type(sites) not in (tuple, list) or len(sites) > MAX_SITES or bool(sites) != (router is not None)):
            raise ValueError
        self.sites = tuple(dict.fromkeys(map(site, sites)))
        self.router = str(ipaddress.IPv4Address(router)) if router is not None else None
        self.clock, self.tickets = clock, {}

    def expire(self):
        now = self.clock()
        while self.tickets and next(iter(self.tickets.values())) <= now:
            del self.tickets[next(iter(self.tickets))]

    def permits(self, peer, name):
        self.expire()
        return (peer, name) in self.tickets

    async def answer(self, peer, data, *, tcp=False):
        if peer not in self.devices:
            return None
        ident, rd, name, kind, question = _question(data)

        def reply(flags=0, record=b''):
            return _HEADER.pack(ident, 0x8080 | rd | flags, 1, bool(record), 0, 0) + question + record

        if not self.sites or _under(name, self.sites):
            # Neither IPv6 nor HTTPS/SVCB hints may give the device a second way to this site.
            if kind != 1:
                return reply()
            self.expire()
            self.tickets.pop((peer, name), None)
            if len(self.tickets) >= MAX_NAMES:
                del self.tickets[next(iter(self.tickets))]
            self.tickets[peer, name] = self.clock() + TTL + 5
            return reply(record=struct.pack('!HHHIH', 0xc00c, 1, 1, TTL, 4) + self.host)

        # Only TV mode has an ordinary resolver. Do not copy client options or its transaction ID.
        qid = secrets.randbits(16)
        query = _HEADER.pack(qid, rd, 1, 0, 0, 0) + question
        try:
            async with asyncio.timeout(4):
                raw = await _router(self.router, query, tcp)
            if not 12 <= len(raw) <= lab.TCP_LIMIT:
                raise ValueError
            rid, flags, count, *_ = _HEADER.unpack_from(raw)
            if (rid != qid or flags & 0xf800 != 0x8000 or count != 1
                    or raw[12:12 + len(question)].lower() != question.lower()):
                raise ValueError
            if not tcp and (len(raw) > lab.UDP_LIMIT or flags & 0x200):
                return reply(0x200)
            message = lab.parse_message(raw)
            if message.question != (name, kind, 1) or any(
                    _under(owner, self.sites) for owner, *_ in message.answers):
                raise ValueError
            return data[:2] + raw[2:]
        except (OSError, EOFError, ValueError):
            return reply(2)                    # SERVFAIL, never try another resolver.


async def hello(reader):
    """Read bounded TLS records, including a ClientHello split across several of them."""
    flight = bytearray()
    for _ in range(16):
        header = await reader.readexactly(5)
        size = int.from_bytes(header[3:], 'big')
        if (header[:3] not in (b'\x16\x03\x01', b'\x16\x03\x03') or not 1 <= size <= tls_hello.MAX_RECORD
                or len(flight) + size + 5 > tls_hello.MAX_HELLO):
            raise ValueError
        flight.extend(header)
        flight.extend(await reader.readexactly(size))
        try:
            parsed = tls_hello.parse(flight)
        except tls_hello.Incomplete:
            continue
        name = site(parsed.sni)
        # parse() reports the last SNI. Require a single unambiguous name and no encrypted hello.
        raw = parsed.message
        if int.from_bytes(raw[1:4], 'big') != len(raw) - 4:
            raise ValueError
        fields = tls_hello._Reader(raw, 38, len(raw))
        fields.block(1)
        fields.block(2)
        fields.block(1)
        extensions = fields.block(2)
        if fields:
            raise ValueError
        seen = set()
        while extensions:
            kind, body = extensions.number(2), extensions.block(2)
            if kind in seen or kind == 0xfe0d:
                raise ValueError
            seen.add(kind)
            if kind == 0 and raw[body.pos:body.end] != frame(b'\0' + frame(parsed.sni.encode('ascii'))):
                raise ValueError
        return name, bytes(flight)
    raise ValueError
