"""Public encrypted DNS resolvers by country, and which of them work on this network.

The catalog in `data/dns-regions.json` lists only addresses that an operator
publishes itself. `pick` asks each of them the same questions over DoH or DoT:
names whose answers are documented, a name that cannot exist and names that
governments often block. Certificates are checked against the bundled public
authorities, never the system store: a root certificate installed by a state or
an employer would otherwise make a forged resolver look genuine.

`LocalResolver` turns one choice into a plain DNS server on 127.0.0.1. It runs
the pinned Mihomo core, whose DNS server already speaks DoH, DoT and DoQ.
Nothing in this module changes system settings: `system_dns_apply` does.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
from dataclasses import dataclass
from functools import lru_cache
import errno
import ipaddress
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import NamedTuple
from urllib.parse import urlsplit
import uuid

import certifi

from . import lab as dns_lab
from proxy_workbench.base import paths
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.vpn.exits import VpnError


PROFILE_ID = 'org.proxyworkbench.encrypted-dns'
JOURNAL = 'system-dns-recovery.json'
FOLDER = 'resolver'                            # Of the core, inside the folder with the recovery record.
CATALOG = Path(__file__).parents[2].joinpath('data') / 'dns-regions.json'
PROTOCOLS = ('doh', 'dot', 'doq')
FILTERING = ('none', 'malware', 'ads')
_PORTS = {'doh': 443, 'dot': 853, 'doq': 853}
_MEDIA = b'application/dns-message'
_MAX_MESSAGE = 65535
_ID = re.compile(r'[a-z0-9][a-z0-9-]{1,31}')
_REGION = re.compile(r'[A-Z]{2}|default')
_NAME = re.compile(r'(?=.{4,253}\Z)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+')


@dataclass(frozen=True)
class Resolver:
    """One published service. `addresses` pins it, so its own name is never looked up."""
    id: str
    name: str
    country: str
    filtering: str
    doh: str | None
    dot: str | None
    doq: str | None
    addresses: tuple[str, ...]
    source: str
    checked: str

    def host(self, protocol):
        return urlsplit(self.doh).hostname if protocol == 'doh' and self.doh else getattr(self, protocol)

    def public(self):
        return dict(id=self.id, name=self.name, country=self.country, filtering=self.filtering,
                    protocols=[item for item in PROTOCOLS if getattr(self, item)],
                    addresses=list(self.addresses), source=self.source, checked=self.checked)


@dataclass(frozen=True)
class Question:
    name: str
    kind: str                                   # 'known', 'missing' or 'sensitive'
    expected: frozenset = frozenset()


@dataclass(frozen=True)
class Catalog:
    checked: str
    resolvers: dict[str, Resolver]
    regions: dict[str, tuple[str, ...]]
    known: dict[str, frozenset]
    sensitive: tuple[str, ...]

    def ordered(self, region='default', *, filtering=('none',)):
        """Resolvers in the order to try in this country. An unknown country gets the common order."""
        order = self.regions.get(str(region).upper(), self.regions['default'])
        return tuple(self.resolvers[item] for item in order if self.resolvers[item].filtering in filtering)

    def questions(self):
        missing = secrets.token_hex(8) + '.invalid'          # RFC 6761: must be NXDOMAIN
        return (*(Question(name, 'known', want) for name, want in self.known.items()),
                Question(missing, 'missing'), *(Question(name, 'sensitive') for name in self.sensitive))


@dataclass(frozen=True)
class Endpoint:
    resolver: Resolver
    protocol: str
    address: str


@dataclass(frozen=True)
class Answer:
    rcode: int
    addresses: tuple[str, ...] = ()


@dataclass(frozen=True)
class Result:
    endpoint: Endpoint
    code: str
    latency_ms: int | None = None

    @property
    def ok(self):
        return self.code == 'ok'

    def public(self):
        item = self.endpoint
        return dict(id=item.resolver.id, name=item.resolver.name, protocol=item.protocol,
                    address=item.address, code=self.code, latency_ms=self.latency_ms)


@dataclass(frozen=True)
class Choice:
    """One operator over one protocol, with the addresses to use."""
    resolver: Resolver
    protocol: str
    addresses: tuple[str, ...]

    @classmethod
    def of(cls, resolver, protocol='doh'):
        """Take every published address without testing it."""
        if protocol not in PROTOCOLS or not getattr(resolver, protocol):
            raise UnblockError('protocol_not_offered')
        return cls(resolver, protocol, resolver.addresses)

    @property
    def host(self):
        return self.resolver.host(self.protocol)

    @property
    def url(self):
        """The upstream in Mihomo's spelling. The host name keeps SNI and certificate checks."""
        return {'doh': self.resolver.doh, 'dot': f'tls://{self.host}:853',
                'doq': f'quic://{self.host}:853'}[self.protocol]

    def family(self, version):
        return tuple(item for item in self.addresses if ipaddress.ip_address(item).version == version)

    def public(self):
        return dict(id=self.resolver.id, name=self.resolver.name, protocol=self.protocol,
                    addresses=list(self.addresses), filtering=self.resolver.filtering)


@dataclass(frozen=True)
class Picked:
    region: str
    results: tuple[Result, ...]

    def choices(self, *protocols):
        """Working options in the order for this country. Pass protocols to narrow them."""
        found = {}
        for result in self.results:
            item = result.endpoint
            if result.ok and item.protocol in (protocols or PROTOCOLS):
                found.setdefault((item.resolver.id, item.protocol), []).append(item)
        return tuple(Choice(items[0].resolver, items[0].protocol, tuple(item.address for item in items))
                     for items in found.values())

    def best(self, *protocols):
        return next(iter(self.choices(*protocols)), None)

    def public(self):
        best = self.best()
        return dict(region=self.region, best=best and best.public(), results=[item.public() for item in self.results])


# Catalog --------------------------------------------------------------------

def _addresses(values):
    result = tuple(str(ipaddress.ip_address(item)) for item in values)
    if not result or list(result) != values or not all(ipaddress.ip_address(item).is_global for item in result):
        raise ValueError
    return result


def _resolver(entry, checked):
    allowed = {'id', 'name', 'country', 'filtering', 'doh', 'dot', 'doq', 'ipv4', 'ipv6', 'source', 'checked'}
    if type(entry) is not dict or entry.keys() - allowed:
        raise ValueError
    url = entry.get('doh')
    if url is not None:
        parts = urlsplit(url)
        if parts.scheme != 'https' or parts.netloc != parts.hostname or parts.query or parts.fragment or not parts.path:
            raise ValueError
    hosts = [urlsplit(url).hostname] if url else []
    hosts += [entry[item] for item in ('dot', 'doq') if entry.get(item)]
    if (not _ID.fullmatch(entry['id']) or entry['filtering'] not in FILTERING or not hosts
            or not all(_NAME.fullmatch(item) for item in hosts) or not re.fullmatch('[A-Z]{2}', entry['country'])
            or not entry['source'].startswith('https://')):
        raise ValueError
    return Resolver(entry['id'], entry['name'], entry['country'], entry['filtering'], url, entry.get('dot'),
                    entry.get('doq'), _addresses(entry['ipv4'] + entry.get('ipv6', [])), entry['source'],
                    entry.get('checked', checked))


@lru_cache(maxsize=4)
def load(path=CATALOG):
    """Read and validate the bundled catalog."""
    try:
        with open(path, 'rb') as stream:
            data = json.loads(stream.read(256 * 1024))
        if data['version'] != 1:
            raise ValueError
        resolvers = [_resolver(item, data['checked']) for item in data['resolvers']]
        table = {item.id: item for item in resolvers}
        regions = {key: tuple(value) for key, value in data['regions'].items()}
        if (len(table) != len(resolvers) or 'default' not in regions
                or any(not _REGION.fullmatch(key) or not value or len(set(value)) != len(value)
                       or set(value) - table.keys() for key, value in regions.items())):
            raise ValueError
        known = {name: frozenset(_addresses(value)) for name, value in data['known'].items()}
        sensitive = tuple(data['sensitive'])
        if len(known) < 2 or not all(_NAME.fullmatch(item) for item in (*known, *sensitive)):
            raise ValueError
        return Catalog(data['checked'], table, regions, known, sensitive)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise UnblockError('invalid_dns_catalog') from None


# Profile for Apple systems ---------------------------------------------------

def profile(choice):
    """An unsigned configuration profile for macOS, iPhone and iPad."""
    if choice.protocol not in ('doh', 'dot'):
        raise UnblockError('protocol_not_offered')
    settings = {'ServerAddresses': list(choice.addresses)}
    if choice.protocol == 'doh':
        settings.update(DNSProtocol='HTTPS', ServerURL=choice.resolver.doh)
    else:
        settings.update(DNSProtocol='TLS', ServerName=choice.host)
    # A stable identifier makes a second installation replace the first.
    unique = uuid.uuid5(uuid.NAMESPACE_URL, PROFILE_ID + json.dumps(settings, sort_keys=True))
    label = f'{choice.resolver.name}: encrypted DNS'
    inner = {'PayloadType': 'com.apple.dnsSettings.managed', 'PayloadVersion': 1, 'PayloadDisplayName': label,
             'PayloadIdentifier': PROFILE_ID + '.settings', 'PayloadUUID': str(uuid.uuid5(unique, 'dns')).upper(),
             'DNSSettings': settings}
    return plistlib.dumps({
        'PayloadType': 'Configuration', 'PayloadVersion': 1, 'PayloadScope': 'System', 'PayloadDisplayName': label,
        'PayloadIdentifier': PROFILE_ID, 'PayloadUUID': str(unique).upper(), 'PayloadRemovalDisallowed': False,
        'PayloadDescription': 'Created by Proxy Workbench. Remove this profile to return to the DNS of your network.',
        'PayloadContent': [inner]})


# DNS messages ---------------------------------------------------------------

def query(name, ident=0):
    """An A question with recursion desired. RFC 8484 asks for ID zero over HTTPS."""
    return (struct.pack('!6H', ident, 0x0100, 1, 0, 0, 0) + dns_lab.encode_name(name)
            + struct.pack('!HH', 1, 1))


def answer(data, name, ident=0):
    """Accept only a complete response to exactly this question."""
    message = dns_lab.parse_message(data)
    if message.id != ident or message.flags & 0xfa00 != 0x8000 or message.question != (name, 1, 1):
        raise dns_lab.Malformed('mismatch')
    found = [str(ipaddress.IPv4Address(raw)) for _, kind, klass, raw in message.answers
             if (kind, klass) == (1, 1) and len(raw) == 4]
    return Answer(message.flags & 15, tuple(dict.fromkeys(found)))


def judge(questions, answers):
    """'ok', or how this resolver's answers differ from the honest ones."""
    seen = {}
    for question, item in zip(questions, answers, strict=True):
        if question.kind == 'missing':
            if item.rcode != 3 or item.addresses:
                return 'invents_names' if item.addresses else 'bad_response'
        elif question.kind == 'known':
            if item.rcode or not item.addresses:
                return 'bad_response'
            if not set(item.addresses) <= question.expected:
                return 'forged'
        else:
            # A block page is one address for unrelated sites, a private
            # address or an empty answer. Real sites here share no servers.
            if (item.rcode or not item.addresses
                    or not all(ipaddress.ip_address(value).is_global for value in item.addresses)
                    or any(seen.setdefault(value, question.name) != question.name for value in item.addresses)):
                return 'censored'
    return 'ok'


# Network --------------------------------------------------------------------

@lru_cache(maxsize=2)
def _context(alpn=None):
    context = ssl.create_default_context(cafile=certifi.where())
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if alpn:
        context.set_alpn_protocols([alpn])
    return context


async def _dot(reader, writer, questions, found):
    """Ask on one connection. `found` keeps the answers that arrived before it closed."""
    waiting = {}
    for index, question in enumerate(questions):
        if index not in found:
            ident = secrets.randbits(16)
            body = query(question.name, ident)
            writer.write(struct.pack('!H', len(body)) + body)
            waiting[ident, question.name] = index
    await writer.drain()
    # RFC 7858: answers may arrive in any order, so match them by ID and name.
    while waiting:
        size, = struct.unpack('!H', await reader.readexactly(2))
        data = await reader.readexactly(size)
        message = dns_lab.parse_message(data)
        index = waiting.pop((message.id, message.question and message.question[0]), None)
        if index is None:
            raise dns_lab.Malformed('unexpected')
        found[index] = answer(data, questions[index].name, message.id)


def _frame(kind, flags, stream, body=b''):
    return struct.pack('!I', len(body))[1:] + bytes((kind, flags)) + struct.pack('!I', stream) + body


def _field(index, value):
    """HPACK literal without indexing, with a name from the static table (RFC 7541 section 6.2.2)."""
    head = bytes((index,)) if index < 15 else bytes((15, index - 15))
    if len(value) > 126:
        raise UnblockError('invalid_dns_catalog')
    return head + bytes((len(value),)) + value


def _status_ok(block):
    # Skip dynamic table size updates, then expect ':status 200', static index 8.
    offset = 0
    while offset < len(block) and block[offset] & 0xe0 == 0x20:
        more = block[offset] & 0x1f == 0x1f
        offset += 1
        while more and offset < len(block):
            more = bool(block[offset] & 0x80)
            offset += 1
    return block[offset:offset + 1] == b'\x88'


async def _doh(reader, writer, questions, host, path):
    """The few HTTP/2 frames one POST needs. Quad9 and DNS4EU no longer answer HTTP/1.1."""
    out = [b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n', _frame(4, 0, 0, struct.pack('!HIHI', 1, 0, 2, 0))]
    streams = {}
    for index, question in enumerate(questions):
        body, stream = query(question.name), 2 * index + 1
        head = (b'\x83\x87' + _field(1, host.encode()) + _field(4, path.encode()) + _field(19, _MEDIA)
                + _field(31, _MEDIA) + _field(28, str(len(body)).encode()))
        out += [_frame(1, 4, stream, head), _frame(0, 1, stream, body)]
        streams[stream] = [index, None, bytearray()]
    writer.write(b''.join(out))
    await writer.drain()
    found = {}
    while streams:
        header = await reader.readexactly(9)
        size, kind, flags = int.from_bytes(header[:3], 'big'), header[3], header[4]
        stream = int.from_bytes(header[5:], 'big') & 0x7fffffff
        if size > 16384:
            raise dns_lab.Malformed('frame')
        body = await reader.readexactly(size)
        if kind == 4 and not flags & 1:
            writer.write(_frame(4, 1, 0))
        elif kind == 6 and not flags & 1:
            writer.write(_frame(6, 1, 0, body))
        elif kind == 7 or kind == 3 and stream in streams:
            raise ConnectionResetError
        if kind not in (0, 1) or stream not in streams:
            continue
        item = streams[stream]
        if flags & 8:
            body = body[1:len(body) - body[0]]
        if kind == 1 and item[1] is None:
            item[1] = _status_ok(body[5:] if flags & 0x20 else body)
        elif kind == 0:
            item[2] += body
        if item[1] is False or len(item[2]) > _MAX_MESSAGE:
            raise UnblockError('http_refused')
        if flags & 1:
            found[item[0]] = answer(bytes(item[2]), questions[item[0]].name)
            del streams[stream]
    return [found[index] for index in range(len(questions))]


async def ask(endpoint, questions, *, context=None, port=None, quiet=2.0):
    """All questions to one pinned address, with its certificate and name verified."""
    protocol, host = endpoint.protocol, endpoint.resolver.host(endpoint.protocol)
    context, found = context or _context('h2' if protocol == 'doh' else None), {}
    # RFC 7766 lets a DoT server close at any time and leaves the unanswered
    # questions to a new connection. Quad9 does so after some of them.
    for attempt in range(1 if protocol == 'doh' else 3):
        reader, writer = await asyncio.open_connection(
            endpoint.address, port or _PORTS[protocol], ssl=context, server_hostname=host)
        try:
            if protocol == 'doh':
                if writer.get_extra_info('ssl_object').selected_alpn_protocol() != 'h2':
                    raise UnblockError('http_refused')
                return await _doh(reader, writer, questions, host, urlsplit(endpoint.resolver.doh).path)
            with contextlib.suppress(asyncio.IncompleteReadError, TimeoutError):
                async with asyncio.timeout(quiet):
                    await _dot(reader, writer, questions, found)
            if len(found) == len(questions):
                return [found[index] for index in range(len(questions))]
        finally:
            writer.transport.abort()      # No close handshake: a silent peer must not hold the probe.
    raise ConnectionResetError


class Prober:
    """The default probe. DoQ needs the installed core, so give it the application's data folder."""

    def __init__(self, data=None):
        self.data = data

    async def __call__(self, endpoint, questions):
        if endpoint.protocol != 'doq':
            return await ask(endpoint, questions)
        if self.data is None:
            raise UnblockError('core_required')
        choice, stop = Choice(endpoint.resolver, 'doq', (endpoint.address,)), threading.Event()
        try:
            return await asyncio.to_thread(self._through_core, choice, questions, stop)
        finally:
            stop.set()                  # A thread cannot be cancelled. It leaves at its next step.

    def _through_core(self, choice, questions, stop):
        answers = []
        with LocalResolver(choice, self.data, stop=stop, six=False) as local:
            for question in questions:
                if stop.is_set():
                    raise UnblockError('cancelled')
                answers.append(ask_local(local.port, question.name, 2.0))
        return answers


def has_ipv6():
    """Whether this computer has an IPv6 route. Connecting a datagram socket sends nothing."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
            sock.connect(('2001:4860:4860::8888', 443))
            return ipaddress.ip_address(sock.getsockname()[0].partition('%')[0]).is_global
    except OSError:
        return False


def _failure(error):
    if isinstance(error, UnblockError):
        return error.code
    if isinstance(error, TimeoutError):
        return 'timeout'
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'untrusted_certificate'
    if isinstance(error, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError,
                          ssl.SSLError, asyncio.IncompleteReadError)):
        return 'reset'
    if isinstance(error, ConnectionRefusedError):
        return 'refused'
    if isinstance(error, OSError):
        return 'unreachable'
    return 'bad_response'


async def check(endpoint, questions, probe, timeout):
    started = time.monotonic()
    try:
        async with asyncio.timeout(timeout):
            answers = await probe(endpoint, questions)
        code = judge(questions, answers)
    except (UnblockError, OSError, EOFError, ValueError, struct.error, IndexError) as error:
        code = _failure(error)
    return Result(endpoint, code, round((time.monotonic() - started) * 1000) if code == 'ok' else None)


async def pick(region='default', probe=None, *, protocols=('doh', 'dot'), filtering=('none', 'malware'),
               catalog=None, ipv6=None, timeout=6.0, parallel=6):
    """Test this country's list here and now. Order is by country, not by one latency sample."""
    if not protocols or set(protocols) - set(PROTOCOLS) or set(filtering) - set(FILTERING):
        raise UnblockError('invalid_dns_options')
    catalog = catalog or load()
    probe = probe or Prober()
    versions = (4, 6) if (has_ipv6() if ipv6 is None else ipv6) else (4,)
    questions, gate = catalog.questions(), asyncio.Semaphore(parallel)

    async def one(endpoint):
        async with gate:
            return await check(endpoint, questions, probe, timeout)

    endpoints = [Endpoint(resolver, protocol, address)
                 for resolver in catalog.ordered(region, filtering=filtering)
                 for protocol in protocols if getattr(resolver, protocol)
                 for address in resolver.addresses if ipaddress.ip_address(address).version in versions]
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(one(item)) for item in endpoints]
    return Picked(str(region), tuple(task.result() for task in tasks))


# Local resolver -------------------------------------------------------------

def core_config(choice, port, six=False):
    """A Mihomo document with a DNS server and no proxy listener, rules lookup or control port."""
    # The DNS server listens on one address. For ::1 a listener passes the
    # queries to the same server inside the core, without another socket.
    extra = {} if not six else {
        'proxies': [{'name': 'dns-out', 'type': 'dns'}],
        'tunnels': [{'network': ['tcp', 'udp'], 'address': f'[::1]:{port}', 'target': f'127.0.0.1:{port}',
                     'proxy': 'dns-out'}]}
    return {
        'mode': 'direct', 'log-level': 'silent', 'allow-lan': False, 'ipv6': True, 'tcp-concurrent': True,
        'geo-auto-update': False, 'profile': {'store-selected': False, 'store-fake-ip': False},
        # The core consults this table before any resolver, so the operator's
        # own name is never sent to the DNS server that is being replaced.
        'hosts': {choice.host: list(choice.addresses)},
        'dns': {'enable': True, 'listen': f'127.0.0.1:{port}', 'ipv6': True, 'enhanced-mode': 'normal',
                'use-hosts': False, 'use-system-hosts': False, 'respect-rules': False,
                'nameserver': [choice.url], 'default-nameserver': [f'tls://{choice.addresses[0]}'
                                                                   if ':' not in choice.addresses[0]
                                                                   else f'tls://[{choice.addresses[0]}]']},
        'proxies': [], 'rules': ['MATCH,DIRECT'], **extra,
    }


def ask_local(port, name, timeout=3.0):
    """One plain question to a resolver on 127.0.0.1, with TCP when the answer is long."""
    ident, deadline = secrets.randbits(16), time.monotonic() + timeout
    try:
        try:
            data = dns_lab._exchange_udp(port, query(name, ident), deadline)
            long = len(data) > 3 and data[2] & 2
        except dns_lab._Oversized:
            long = True
        if long:
            data = dns_lab._exchange_tcp(port, query(name, ident), deadline)
    except dns_lab._Oversized:
        raise dns_lab.Malformed('oversized') from None
    return answer(data, name, ident)


def _ask_six(port, name, timeout):
    ident = secrets.randbits(16)
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect(('::1', port))
        sock.send(query(name, ident))
        return answer(sock.recv(_MAX_MESSAGE), name, ident)


def loopback_six():
    """Windows asks the IPv6 servers of an adapter first, so ::1 must answer there too."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
            sock.bind(('::1', 0))
            return os.name == 'nt'
    except OSError:
        return False


def free_port():
    """A loopback port that is free for both UDP and TCP."""
    try:
        udp, tcp = dns_lab.loopback_pair()
    except OSError:
        raise UnblockError('port_busy') from None
    with udp, tcp:
        return udp.getsockname()[1]


def check_port(port, six=False):
    """The core only logs a failed listener and keeps running, so ask the system first."""
    places = [(socket.AF_INET, '127.0.0.1')] + [(socket.AF_INET6, '::1')] * six
    try:
        for family, host in places:
            for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
                with socket.socket(family, kind) as sock:
                    if kind == socket.SOCK_STREAM and os.name == 'posix':
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind((host, port))
    except OSError as error:
        denied = error.errno in (errno.EACCES, errno.EPERM) and os.name == 'posix'
        raise UnblockError('port_requires_admin' if denied else 'port_busy') from None


class LocalResolver:
    """A plain DNS server on 127.0.0.1 that forwards to one encrypted resolver.

    `stop` is an event that ends a start early. `folder` gives the core a fixed
    working folder, by which `end_leftover` finds it after its owner was killed.
    """

    def __init__(self, choice, data, *, port=None, core=None, ready=15.0, stop=None, folder=None, six=None):
        self.choice, self.data, self.core, self.ready = choice, data, core, ready
        self.port, self.stop, self.folder = port, stop or threading.Event(), folder
        self.six = loopback_six() if six is None else six
        self._child = self._temporary = None

    @property
    def alive(self):
        return self._child is not None and self._child.poll() is None

    def _command(self, folder):
        if self.core is not None:
            return [*self.core, '-d', folder, '-f', '-']
        try:
            # Resolving verifies the size and SHA-256 of the installed release.
            return [str(vpn_distribution.resolve_pinned(Path(self.data))[0]), '-d', folder, '-f', '-']
        except VpnError as error:
            raise UnblockError('core_' + str(error)) from None

    def start(self):
        if self._child is not None:
            raise UnblockError('already_running')
        # Without a given port, take a free one only now: under load it does not stay free for long.
        given, self.port = self.port, self.port or free_port()
        if given or self.six:
            check_port(self.port, self.six)
        try:
            folder = self._temporary = str(self.folder or tempfile.mkdtemp(prefix='pwb-dns-'))
            os.makedirs(folder, mode=0o700, exist_ok=True)
            command = self._command(folder)
            env = {name: folder for name in ('HOME', 'USERPROFILE', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
            env.update((name, os.environ[name]) for name in ('SystemRoot', 'PATH') if name in os.environ)
            options = (dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == 'nt'
                       else dict(start_new_session=True, umask=0o077))
            self._child = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.PIPE, close_fds=True,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
            with self._child.stdin as stream:
                stream.write(json.dumps(core_config(self.choice, self.port, self.six)).encode())
            self._wait()
        except OSError:
            self.close()
            raise UnblockError('resolver_failed') from None
        except BaseException:
            self.close()
            raise
        return self.port

    def _wait(self):
        """Ready means a real answer came back through the encrypted connection."""
        name, expected = next(iter(load().known.items()))
        deadline = time.monotonic() + self.ready
        checks = [ask_local] + [_ask_six] * self.six
        while time.monotonic() < deadline:
            if not self.alive:
                raise UnblockError('resolver_failed')
            with contextlib.suppress(OSError, ValueError):
                item = checks[0](self.port, name, min(2.0, max(0.05, deadline - time.monotonic())))
                if item.addresses and set(item.addresses) <= expected:
                    del checks[0]
                    if not checks:
                        return
                    continue
            if self.stop.wait(0.05):
                raise UnblockError('cancelled')
        raise UnblockError('resolver_no_answer')

    def close(self):
        child, self._child = self._child, None
        if child is not None and child.poll() is None:
            child.send_signal(signal.SIGTERM)
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(3)
        folder, self._temporary = self._temporary, None
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.close()


_PS_END = r'''
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.TrimEnd().EndsWith($want.tail) } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
'''


def end_leftover(folder, runner=None, wait=1.5):
    """Stop a core that outlived its killed helper. Its working folder on the command line identifies it."""
    runner, tail = runner or run, ['-d', str(folder), '-f', '-']
    if os.name == 'nt':
        powershell(runner, _PS_END, {'tail': subprocess.list2cmdline(tail)})
        return

    def left():
        rows = runner(['/bin/ps', '-axww', '-o', 'pid=,command=']).out.splitlines()
        return [int(row.split(None, 1)[0]) for row in rows if row.rstrip().endswith(' ' + ' '.join(tail))]
    for number in (signal.SIGTERM,) * 2 + (signal.SIGKILL,) * 2:
        found, deadline = left(), time.monotonic() + wait
        for pid in found:
            with contextlib.suppress(OSError):
                os.kill(pid, number)
        while found and time.monotonic() < deadline:
            time.sleep(0.05)
            found = left()
        if not found:
            return


def system_answers(timeout=10.0, lookup=None):
    """Whether this computer now resolves two documented names correctly."""
    lookup = lookup or (lambda name: {row[4][0] for row in socket.getaddrinfo(name, 443, socket.AF_INET,
                                                                             socket.SOCK_STREAM)})
    left, done = dict(load().known), threading.Event()

    def work():
        while left and not done.is_set():
            for name, expected in list(left.items()):
                with contextlib.suppress(OSError):
                    if set(lookup(name)) & expected:
                        del left[name]
            done.wait(0.2)

    # A system lookup cannot be cancelled, so it must not hold the process.
    thread = threading.Thread(target=work, name='dns-check', daemon=True)
    thread.start()
    thread.join(timeout)
    done.set()
    return not left


# Helper process ---------------------------------------------------------------

class Guard:
    """A helper that runs the resolver. If this process dies, it restores the settings and exits."""

    # A one-file application unpacks itself first, which a slow disk or an antivirus stretches.
    def __init__(self, directory, choice, data, port, command, *, timeout=60.0):
        order = dict(directory=str(directory), data=str(Path(data).resolve()), port=port, id=choice.resolver.id,
                     protocol=choice.protocol, addresses=list(choice.addresses))
        options = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
                   if os.name == 'nt' else dict(start_new_session=True))
        if paths.FROZEN:
            options['env'] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
        folder = os.path.dirname(sys.executable) if paths.FROZEN else paths.PACKAGE.parent
        try:
            self._child = subprocess.Popen(command, cwd=folder, stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                                           close_fds=True, **options)
        except OSError:
            raise UnblockError('guard_failed') from None
        try:
            code = self._handshake(json.dumps(order).encode() + b'\n', timeout)
        except BaseException:
            self.close()
            raise
        if code is not None:
            self.close()
            raise UnblockError(code)

    def _handshake(self, packet, timeout):
        reply = []

        def receive():
            with contextlib.suppress(OSError, ValueError):
                reply.append(self._child.stdout.readline(256))

        thread = threading.Thread(target=receive, name='dns-guard', daemon=True)
        try:
            self._child.stdin.write(packet)
            thread.start()
            thread.join(timeout)
            code = json.loads(reply[0])['code']
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return 'guard_failed'
        return None if code == 'ready' else code if re.fullmatch('[a-z_]{1,40}', str(code)) else 'guard_failed'

    @property
    def alive(self):
        return self._child.poll() is None

    def close(self, *, restored=True):
        """End the helper and return whether it stopped the resolver itself.

        Without `restored` it takes over instead: the settings still point to
        its resolver, so it must not stop before they are back.
        """
        # A byte means a normal end. End of file without it means a crash.
        if restored:
            with contextlib.suppress(OSError, ValueError):
                self._child.stdin.write(b'D')
        with contextlib.suppress(OSError, ValueError):
            self._child.stdin.close()
        if restored:
            try:
                self._child.wait(15)
            except subprocess.TimeoutExpired:
                self._child.kill()
                self._child.wait(3)
        self._child.stdout.close()
        return not restored or self._child.returncode == 0


def guard_main(recover, *, resolver=LocalResolver, patience=5.0):
    """Entry point of the helper. All input comes from the pipe of the process that started it."""
    from ..system_proxy_watch import _pipe
    reader, writer = _pipe(0), _pipe(1)
    line = bytearray()
    while not line.endswith(b'\n'):
        part = os.read(reader, 1)
        if not part or len(line) > 4096:
            return 1
        line += part
    order, ended = json.loads(line), threading.Event()
    last, leaving, directory = [], [], Path(order['directory'])

    def reply(code):
        with contextlib.suppress(OSError):
            os.write(writer, json.dumps({'code': code}).encode() + b'\n')

    def wait():
        with contextlib.suppress(OSError):
            last.append(os.read(reader, 1))
        ended.set()

    # Logging out and shutting down end this process and its owner together.
    for name in ('SIGTERM', 'SIGINT', 'SIGHUP', 'SIGBREAK'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: leaving.append(True))
    threading.Thread(target=wait, name='dns-owner', daemon=True).start()
    try:
        entry = load().resolvers[order['id']]
        if not set(order['addresses']) <= set(entry.addresses):
            raise UnblockError('invalid_dns_options')
        local = resolver(Choice(entry, order['protocol'], tuple(order['addresses'])), order['data'],
                         port=order['port'], stop=ended, folder=directory / FOLDER)
        local.start()
    except (UnblockError, KeyError) as error:
        reply(getattr(error, 'code', 'invalid_dns_options'))
        return 1
    restarts = 3
    try:
        reply('ready')
        while not ended.wait(0.25):
            if leaving and not ended.wait(patience):
                return 1                # The owner is alive. It restores the settings when this process is gone.
            if not local.alive:
                local.close()
                restarts -= 1
                if restarts < 0:
                    return 3
                with contextlib.suppress(UnblockError):
                    local.start()
        if not last or not last[0]:
            _take_over(recover, directory, local, leaving)
    finally:
        local.close()
    return 0


def _take_over(recover, directory, local, leaving):
    """The owner is gone. Restore the settings, or keep answering for as long as they point here."""
    local.stop = threading.Event()
    with contextlib.suppress(Exception):
        recover(directory)
    # A declined password must not leave the computer without DNS. `off`
    # removes the record later, and that ends this process too.
    with contextlib.suppress(UnblockError):
        while (directory / JOURNAL).exists() and not leaving:
            if not local.alive:
                local.close()
                local.start()
            time.sleep(0.25)


# System tools -----------------------------------------------------------------

class Done(NamedTuple):
    code: int
    out: str
    err: str


def run(argv, timeout=40):
    """Run one system tool from a fixed path, without a shell."""
    env = {'LC_ALL': 'C', 'LANG': 'C', 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'SYSTEMD_COLORS': '0'}
    names = ('HOME', 'DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_SESSION_ID')
    options = {}
    if os.name == 'nt':
        root, temporary = system32(), tempfile.gettempdir()
        # An elevated PowerShell must not load modules from the user's documents.
        env = {'SystemRoot': str(Path(root).parent), 'PATH': root, 'TEMP': temporary, 'TMP': temporary,
               'PSModulePath': root + r'\WindowsPowerShell\v1.0\Modules'}
        options = dict(creationflags=subprocess.CREATE_NO_WINDOW)
    env.update((name, os.environ[name]) for name in names if name in os.environ)
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, env=env,
                              close_fds=True, **options)
    except subprocess.TimeoutExpired:
        raise UnblockError('system_timeout') from None
    except OSError:
        raise UnblockError('system_tool_missing') from None
    return Done(done.returncode, done.stdout.decode('utf-8', 'replace'), done.stderr[:8192].decode('utf-8', 'replace'))


_PS_HEAD = r'''
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$want = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('@WANT@')) | ConvertFrom-Json
'''


def powershell(runner, script, body):
    """Run a fixed script. It reads `body` as $want: Base64 cannot end the quoted string, so no value is a command."""
    root = system32() if os.name == 'nt' else r'C:\Windows\System32'
    text = _PS_HEAD.replace('@WANT@', base64.b64encode(json.dumps(body).encode()).decode()) + script
    return runner([root + r'\WindowsPowerShell\v1.0\powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive',
                   '-EncodedCommand', base64.b64encode(text.encode('utf-16-le')).decode()], timeout=90)


def system32():
    import ctypes
    buffer = ctypes.create_unicode_buffer(260)
    size = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < size < len(buffer):
        raise UnblockError('system_tool_missing')
    return buffer.value


def tool(name):
    """A root-owned Linux program that nobody else can replace."""
    for folder in ('/usr/bin', '/bin', '/usr/sbin', '/sbin'):
        with contextlib.suppress(OSError):
            info = os.stat(f'{folder}/{name}')
            if stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022:
                return f'{folder}/{name}'
    return None


def is_admin():
    if os.name == 'nt':
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    return os.geteuid() == 0
