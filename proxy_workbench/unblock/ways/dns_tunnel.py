"""TCP through DNS queries, for networks where only name resolution still works.

The person names a dnstt-client they built or trust (https://www.bamsoftware.com/software/dnstt/)
and its SHA-256. This module checks the file, keeps it running on 127.0.0.1 and turns its port into a `Node`.

dnstt authenticates the server, not the client: whoever knows the zone and the
public key reaches the service behind it. That service needs its own login.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from functools import partial
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import ssl
import stat
import statistics
import struct
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.network.dns import lab as dns_lab
from ..nodes.model import Node, UnblockError, host as validate_host, port as validate_port


TRANSPORTS = {'doh': 443, 'dot': 853, 'udp': 53}
TARGETS = {'socks': 8000, 'ssh': 22, 'node': 443}     # and the usual port on the server
DELAYS = (1, 2, 5, 10, 30, 60)
SERVER_PORT = 5300
# Repeating the launch cannot fix these.
_FATAL = frozenset({'binary_missing', 'binary_mismatch', 'binary_changed', 'binary_not_executable', 'unsafe_binary',
                    'invalid_binary', 'unsupported_binary', 'invalid_public_key', 'domain_too_long', 'invalid_utls'})
# dnstt-client keeps the port open and useless after its single session ends, after a failed DoT
# redial and after one UDP receive error, which is how Windows reports an ICMP refusal.
_BROKEN = (b'opening stream: ', b'dial tls: ', b'recvloop: read udp')
# Only these codes leave the module: a log line can contain the zone name.
_REASONS = {
    'port_in_use': (b'address already in use', b'only one usage of each socket'), 'domain_too_long': (b'leaves only',),
    'invalid_public_key': (b'cannot read pubkey', b'pubkey format'), 'invalid_utls': (b'parsing -utls',),
    'unsupported_binary': (b'flag provided but not defined',), 'resolver_certificate': (b'x509',),
    'resolver_unreachable': (b'no such host', b'dial tcp', b'read tcp', b'refused', b'timeout', b'deadline exceeded',
                             b'unreachable')}


# Settings -----------------------------------------------------------------
def payload_per_query(domain):
    """Bytes of tunnel data in one query. The same arithmetic as dnstt-client."""
    capacity = 255 - 1 - sum(len(label) + 1 for label in domain.split('.'))
    return capacity * 63 // 64 * 5 // 8 - 8 - 1 - 3 - 1


def _zone(value):
    name = validate_host(value).rstrip('.')
    if '.' not in name or name.rpartition('.')[2].isdigit():
        raise UnblockError('invalid_domain')
    if payload_per_query(name) < 80:    # dnstt-client refuses to start below this
        raise UnblockError('domain_too_long')
    return name


def _endpoint(text, default):
    """(host, port) from `name`, `name:port`, a bare address or `[v6]:port`."""
    match = re.fullmatch(r'\[(.+)\](?::(\d{1,5}))?|([^:\s]+)(?::(\d{1,5}))?', text)
    try:
        if not match:
            return str(ipaddress.ip_address(text)), default
        return validate_host(match[1] or match[3]), validate_port(match[2] or match[4] or default)
    except (ValueError, UnblockError):
        raise UnblockError('invalid_resolver') from None


def _bracketed(name):
    return f'[{name}]' if ':' in name else name


def _doh_url(text):
    # Public lists print RFC 8484 templates. The client takes a plain URL.
    text = text.removesuffix('{?dns}')
    try:
        parts = urlsplit(text)
        number = 443 if parts.port is None else validate_port(parts.port)
        if (re.search(r'[^!-~]|[\\"<>^`{|}#]', text) or len(text) > 512
                or parts.scheme != 'https' or '@' in parts.netloc):
            raise ValueError
        name = _bracketed(validate_host(parts.hostname))
    except (ValueError, UnblockError):
        raise UnblockError('invalid_resolver') from None
    return (f'https://{name}' + (f':{number}' if number != 443 else '') + (parts.path or '/dns-query')
            + (f'?{parts.query}' if parts.query else ''))


@dataclass(frozen=True)
class Resolver:
    """A recursive resolver in the exact form the tunnel client takes."""

    transport: str
    address: str = field(repr=False)    # a personal DoH URL can identify an account

    def __post_init__(self):
        if self.transport not in TRANSPORTS or type(self.address) is not str:
            raise UnblockError('invalid_resolver')
        text = self.address.strip()
        if self.transport == 'doh':
            text = _doh_url(text)
        else:
            name, number = _endpoint(text, TRANSPORTS[self.transport])
            text = f'{_bracketed(name)}:{number}'
        object.__setattr__(self, 'address', text)

    @property
    def endpoint(self):
        """(host, port) this computer actually connects to."""
        return _endpoint(self.address.split('/')[2] if self.transport == 'doh' else self.address, 443)


DEFAULT_RESOLVERS = tuple(Resolver(transport, address) for transport, names in (
    ('doh', ('https://1.1.1.1', 'https://8.8.8.8')),
    ('dot', ('1.1.1.1', '8.8.8.8', '9.9.9.9', 'common.dot.dns.yandex.net')),
    ('udp', ('8.8.8.8', '1.1.1.1', '9.9.9.9', '77.88.8.8'))) for address in names)


def _section(parent, name):
    """The nested object of a node, created where it is absent or null."""
    if type(parent.get(name)) is not dict:
        parent[name] = {}
    return parent[name]


def _check_upstream(target, node):
    """The account at the far end. The tunnel carries TCP streams only."""
    if node is None:
        if target != 'socks':
            raise UnblockError('account_required')
        return
    if not isinstance(node, Node) or node.kind != {'socks': 'socks5', 'ssh': 'ssh'}.get(target, node.kind):
        raise UnblockError('invalid_upstream')
    leg = _section(_section(node.outbound(), 'xhttp-opts'), 'download-settings') if node.transport == 'xhttp' else {}
    if (node.over_udp or node.transport in ('kcp', 'mkcp')
            or node.options.get('plugin') == 'kcptun'
            or node.transport == 'xhttp' and ['h3'] in (node.options.get('alpn'), leg.get('alpn'))):
        raise UnblockError('tcp_node_required')
    downloads = str(leg.get('server') or node.server).lower(), str(leg.get('port') or node.port)
    # The downloads would go around the tunnel. The certificate is checked against `server`, soon 127.0.0.1.
    if downloads != (node.server, str(node.port)) or node.kind == 'socks5' and node.options.get('tls'):
        raise UnblockError('invalid_upstream')


@dataclass(frozen=True)
class Settings:
    """One tunnel. `upstream` is the socks5, ssh or other TCP node behind the server."""

    domain: str = field(repr=False)
    public_key: str = field(repr=False)
    resolver: str = field(repr=False)
    transport: str
    target_kind: str
    binary: str = field(repr=False)
    sha256: str
    upstream: Node | None = field(default=None, repr=False)
    utls: str | None = None             # TLS shape for DoH and DoT: 'none', 'Firefox_120'

    def __post_init__(self):
        put = partial(object.__setattr__, self)
        if self.target_kind not in TARGETS:
            raise UnblockError('invalid_target')
        put('domain', _zone(self.domain))
        for name in ('public_key', 'sha256'):
            put(name, str(getattr(self, name)).strip().lower())
            if not re.fullmatch('[0-9a-f]{64}', getattr(self, name)):
                raise UnblockError(f'invalid_{name}')
        put('resolver', Resolver(self.transport, self.resolver).address)
        put('binary', str(self.binary) if isinstance(self.binary, (str, Path)) else '')
        if not Path(self.binary).is_absolute() or '\0' in self.binary:
            raise UnblockError('invalid_binary')
        if self.utls is not None and not re.fullmatch(r'[0-9A-Za-z_*,]{1,200}', str(self.utls)):
            raise UnblockError('invalid_utls')
        _check_upstream(self.target_kind, self.upstream)

    @property
    def endpoint(self):
        """(host, port) of the resolver. A profile that captures all traffic must send it directly."""
        return Resolver(self.transport, self.resolver).endpoint

    def public(self):
        """Safe for the interface. The zone and key together grant access, so neither is here."""
        return dict(transport=self.transport, resolver=self.endpoint[0], target=self.target_kind,
                    login=self.upstream is not None)


def to_node(local_port, settings, name=''):
    """The service behind the tunnel as a node on 127.0.0.1, ready to be a first hop."""
    number, upstream = validate_port(local_port), settings.upstream
    if upstream is None:
        return Node.build(dict(type='socks5', server='127.0.0.1', port=number, udp=False), name or 'DNS tunnel')
    options = {key: value for key, value in upstream.outbound().items()
               if key not in ('name', 'ip-version', 'tfo', 'mptcp')}
    # Mihomo derives the TLS name and the HTTP host from `server`. Keep the original ones.
    network, origin = options.get('network'), upstream.sni or upstream.server
    if network in ('http', 'ws'):
        headers = _section(_section(options, f'{network}-opts'), 'headers')
        given = next((value for key, value in headers.items() if key.lower() == 'host'), None)
        if given is None:
            headers['Host'] = [origin] if network == 'http' else origin
        elif network == 'ws' and upstream.kind != 'trojan':
            origin = upstream.sni or given
    elif network == 'xhttp':
        more = _section(options, 'xhttp-opts')
        more['host'] = more.get('host') or _bracketed(origin)
        for key in ('server', 'port') if more.get('download-settings') else ():
            _section(more, 'download-settings').pop(key, None)
    key = 'servername' if upstream.kind in ('vless', 'vmess') else 'sni'
    if (upstream.security != 'none' or network == 'grpc') and not options.get(key):
        options[key] = origin
    if upstream.kind in ('socks5', 'http', 'ssh', 'ss') and not options.get('udp-over-tcp'):
        options['udp'] = False          # these would need UDP datagrams to the server
    return Node.build(dict(options, server='127.0.0.1', port=number), name or upstream.name, upstream.source)


def estimate(domain=None, size=None):
    """What to expect. Rates are kbit/s towards the person, `seconds` is for `size` bytes.

    `measured_best` is the dnstt author's 2021 result on an open network (Google DoH, 134.6 KB/s
    of 1024 bytes). Other resolvers gave 1 to 113, and filters add loss.
    """
    result = dict(low=30, high=500, measured_best=1103, suits=('text', 'messengers', 'mail'),
                  unsuitable=('video', 'calls', 'large_downloads'))
    if domain is not None:
        result['payload_per_query'] = payload_per_query(_zone(domain))
    if size is not None:
        result['seconds'] = tuple(round(size * 8 / result[rate] / 1000, 1) for rate in ('high', 'low'))
    return result


# Client process -----------------------------------------------------------
def _inspect(path):
    try:
        path = Path(path).resolve(strict=True)
        with path.open('rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 256 * 1024 * 1024:
                raise UnblockError('invalid_binary')
            if os.name != 'nt' and (info.st_mode & 0o002 or info.st_uid not in (0, os.getuid())):
                raise UnblockError('unsafe_binary')
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    except (OSError, RuntimeError, ValueError):
        raise UnblockError('binary_missing') from None
    # Windows would hand a batch file to an interpreter that parses the arguments again.
    if os.name == 'nt' and path.suffix.lower() != '.exe' or not os.access(path, os.X_OK):
        raise UnblockError('binary_not_executable')
    return path, digest, info


def binary_sha256(path):
    """Digest of a chosen client, to show before the person confirms it."""
    return _inspect(path)[1]


def command(settings, binary, key_file, local_port):
    """Client arguments as documented by dnstt v1.20260501.0."""
    extra = ['-utls', settings.utls] if settings.utls else []
    return [str(binary), f'-{settings.transport}', settings.resolver, '-pubkey-file', str(key_file),
            *extra, settings.domain, f'127.0.0.1:{local_port}']


def _windows_job(process):
    """Put the client in a job that Windows ends when its last handle, ours, is gone. Returns the closer."""
    import ctypes
    from proxy_workbench.vpn.wireguard import port_job as native
    kernel, client = native._kernel(), process._transport.get_extra_info('subprocess')
    assign = kernel.AssignProcessToJobObject
    assign.argtypes, assign.restype = [ctypes.c_void_p] * 2, ctypes.c_int
    job, limits = kernel.CreateJobObjectW(None, None), native._Limits(flags=0x2000)     # KILL_ON_JOB_CLOSE
    if (job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            and assign(job, int(client._handle))):
        return partial(kernel.CloseHandle, job)
    if job and kernel.CloseHandle(job) and client.poll() is not None:
        return                          # it has already exited and its log says why
    raise UnblockError('tunnel_start_failed')


class _Child:
    """The running client and what its log says."""

    def __init__(self, process, folder):
        self.process, self.folder, self.reason = process, folder, None
        self.watchdog = self.close_job = None
        self.listening, self.broken = asyncio.Event(), asyncio.Event()
        self._reader = asyncio.create_task(self._read())

    async def bind(self):
        """Make the client end together with this process, even after a crash."""
        if os.name == 'nt':
            self.close_job = _windows_job(self.process)
        elif os.access('/bin/sh', os.X_OK):
            # Its stdin closes when we are gone. It never sees the client's arguments.
            self.watchdog = await asyncio.create_subprocess_exec(
                '/bin/sh', '-c', 'read -r _; kill -9 -"$1"', 'dns-tunnel-watchdog', str(self.process.pid),
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd='/', env={},
                start_new_session=True)

    async def _read(self):
        tail = b''
        while chunk := await self.process.stdout.read(4096):
            *lines, tail = (tail + chunk.lower()).split(b'\n')
            for line in lines:
                self._line(line)
            tail = tail[-2048:]
        self._line(tail)

    def _line(self, line):
        # What a working client logs later, such as one failed request, is not why it stopped.
        if not self.listening.is_set():
            found = (code for code, marks in _REASONS.items() if any(mark in line for mark in marks))
            self.reason = next(found, self.reason)
        if b'effective mtu' in line:    # logged right after a successful bind
            self.listening.set()
        if any(mark in line for mark in _BROKEN):
            self.broken.set()

    async def exit_code(self):
        """Why it stopped, as one of our codes."""
        await self.process.wait()
        await asyncio.wait([self._reader], timeout=1)
        return self.reason or 'tunnel_exited'

    def kill(self):
        """End the client and everything it started. Does not wait, so a cancelled stop still kills."""
        client = self.process.kill if os.name == 'nt' else partial(os.killpg, self.process.pid, signal.SIGKILL)
        # The watchdog goes first: once the client is gone, its number may be reused.
        for end in filter(None, (self.watchdog and self.watchdog.kill, client, self.close_job)):
            with suppress(ProcessLookupError, PermissionError):
                end()
        self.close_job = None

    async def stop(self):
        self.kill()
        try:
            with suppress(TimeoutError):
                async with asyncio.timeout(5):
                    for item in filter(None, (self.process, self.watchdog)):
                        await item.wait()
        finally:
            self._reader.cancel()
            shutil.rmtree(self.folder, ignore_errors=True)


def _reserve(number):
    """The port if a client could take it now. 0 picks a free one."""
    option = socket.SO_EXCLUSIVEADDRUSE if os.name == 'nt' else socket.SO_REUSEADDR
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, option, 1)
        try:
            probe.bind(('127.0.0.1', number))
        except OSError:
            raise UnblockError('port_in_use') from None
        return probe.getsockname()[1]


async def _first(*waits, timeout=None):
    """Which of the coroutines finished. None of them is left running."""
    tasks = [asyncio.create_task(item) for item in waits]
    try:
        done, _ = await asyncio.wait(tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        return [task in done for task in tasks]
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class Tunnel:
    """Keeps one verified client running until `close()`."""

    def __init__(self, settings, *, port=0, ready_timeout=40.0, delays=DELAYS, stable_after=60.0, settle=1.0):
        self.settings = settings
        self._wanted = validate_port(port) if port else 0
        self._ready_timeout, self._stable_after, self._settle = ready_timeout, stable_after, settle
        self._delays, self._kick = tuple(delays), asyncio.Event()
        self._task = self._port = self._error = None
        self._state, self._restarts = 'stopped', 0

    def state(self):
        """stopped, starting, ready, restarting or failed. Ready is an open local port, the server may be silent."""
        return dict(state=self._state, port=self._port, restarts=self._restarts, error=self._error)

    async def start(self):
        """Run the client and return its port on 127.0.0.1."""
        if self._task and not self._task.done():
            raise UnblockError('already_running')
        self._port = self._wanted or _reserve(0)
        self._state, self._error, self._restarts = 'starting', None, 0
        self._kick.clear()
        started = asyncio.get_running_loop().create_future()
        task = self._task = asyncio.create_task(self._run(started))
        # close() can come first, even before the task runs at all. Nobody may wait forever.
        task.add_done_callback(lambda _: started.done() or started.set_exception(UnblockError('tunnel_closed')))
        try:
            return await started
        except BaseException as exc:
            if self._task is task:      # otherwise close() has already ended it
                await self.close()
                if isinstance(exc, UnblockError) and exc.code != 'tunnel_closed':
                    self._state, self._error = 'failed', exc.code
            raise

    async def close(self):
        task = self._task
        if task:
            if not task.cancelling():   # a second cancellation would interrupt the cleanup
                task.cancel()
            await asyncio.wait([task])
        if self._task is task:          # a new start() may have come in between
            self._task, self._state = None, 'stopped'

    def restart(self):
        """Relaunch now, for example after a network change or a resume from sleep."""
        self._kick.set()

    async def _run(self, started):
        child, attempt = None, 0
        try:
            while True:                 # the port stays: a running profile already points to it
                begun = time.monotonic()
                try:
                    child = await self._spawn()
                    self._state, self._error = 'ready', None
                    if not started.done():
                        started.set_result(self._port)
                    code = await self._watch(child)
                except Exception as exc:
                    code = exc.code if isinstance(exc, UnblockError) else 'tunnel_start_failed'
                    if not started.done():
                        started.set_exception(UnblockError(code))
                        return
                self._state, self._error = 'failed' if code in _FATAL else 'restarting', code
                if child:
                    await child.stop()
                    child = None
                if code in _FATAL:
                    return
                self._restarts += 1
                if time.monotonic() - begun >= self._stable_after:
                    attempt = 0
                if code:                # not an explicit restart
                    await _first(self._kick.wait(), timeout=self._delays[min(attempt, len(self._delays) - 1)])
                attempt = attempt + 1 if code else 0
                self._kick.clear()
        finally:
            if child:
                await child.stop()

    async def _spawn(self):
        path, digest, info = await asyncio.to_thread(_inspect, self.settings.binary)
        if digest != self.settings.sha256:
            raise UnblockError('binary_mismatch')
        _reserve(self._port)
        child, folder = None, tempfile.mkdtemp(prefix='pwb-dns-')
        try:
            # In a file, because every user of the computer can read process arguments.
            key_file = os.path.join(folder, 'server.pub')
            with open(key_file, 'x', encoding='ascii', opener=partial(os.open, mode=0o600)) as stream:
                stream.write(self.settings.public_key)
            arguments = command(self.settings, path, key_file, self._port)
            # Nothing is inherited: Go reads several variables that change its behaviour.
            env = dict.fromkeys(('HOME', 'TMPDIR', 'TEMP', 'TMP'), folder)
            if os.name == 'nt':
                env['SystemRoot'] = os.environ.get('SystemRoot', r'C:\Windows')
            child = _Child(await asyncio.create_subprocess_exec(
                *arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=folder,
                env=env, start_new_session=True, creationflags=0x08000000 if os.name == 'nt' else 0), folder)
            await child.bind()
            await self._until_listening(child)
            with suppress(OSError):     # the client has read it
                patiently(lambda: os.unlink(key_file), BRIEF)
            now = os.stat(path)
            if not os.path.samestat(now, info) or now.st_mtime_ns != info.st_mtime_ns:
                raise UnblockError('binary_changed')
            return child
        except BaseException:
            if child:
                await child.stop()
            shutil.rmtree(folder, ignore_errors=True)
            raise

    async def _until_listening(self, child):
        """The port answers and our client holds it. One that lost a race for the port exits, so
        without the expected log line it has to stay alive for `settle` seconds."""
        deadline, connected = time.monotonic() + self._ready_timeout, None
        while (now := time.monotonic()) < deadline:
            if connected is None and await _accepts(self._port):
                connected = now
            sure = connected is not None and (child.listening.is_set() or now - connected >= self._settle)
            if (await _first(child.process.wait(), timeout=.05))[0]:
                raise UnblockError(await child.exit_code())
            if sure:
                return
        raise UnblockError(child.reason or 'tunnel_not_ready')

    async def _watch(self, child):
        """The reason to relaunch. None after an explicit `restart()`."""
        exited, broken, _ = await _first(child.process.wait(), child.broken.wait(), self._kick.wait())
        if exited:
            return await child.exit_code()
        return 'tunnel_session_lost' if broken else None


async def _accepts(number):
    with suppress(OSError, TimeoutError):
        async with asyncio.timeout(1):
            writer = (await asyncio.open_connection('127.0.0.1', number))[1]
        writer.close()
        # With no listener, TCP may connect a port of this range to itself.
        return writer.get_extra_info('sockname') != writer.get_extra_info('peername')


# Resolver probing ---------------------------------------------------------
@dataclass(frozen=True)
class Probe:
    """One resolver on this network. `tunnel` is True only if a dnstt server answered."""

    resolver: Resolver
    code: str                           # 'ok' or what stopped it
    alive: bool = False
    txt: bool = False
    long_names: bool = False
    tunnel: bool = False
    latency: float | None = None        # seconds, a complete round trip to the zone

    @property
    def usable(self):
        return self.txt and self.long_names

    def public(self):
        return dict(transport=self.resolver.transport, resolver=self.resolver.endpoint[0], code=self.code,
                    alive=self.alive, txt=self.txt, long_names=self.long_names, tunnel=self.tunnel,
                    usable=self.usable, ms=None if self.latency is None else round(self.latency * 1000))


class _NoReply(Exception):
    """The argument is the code for `Probe`."""


def _query(prefix, domain, kind=16):
    # As dnstt-client sends it: RD, one question, EDNS(0) with a 4096-byte buffer.
    name = '.'.join([*(prefix[at:at + 63] for at in range(0, len(prefix), 63)), domain])
    return (secrets.token_bytes(2) + struct.pack('!5H', 0x0100, 1, 0, 0, 1) + dns_lab.encode_name(name)
            + struct.pack('!HHBHHIH', kind, 1, 0, 41, 4096, 0, 0))


def _short_query(domain, kind=16):
    # Too short for a dnstt client ID, so its server answers NXDOMAIN at once.
    return _query(''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(8)), domain, kind)


def _poll_query(domain):
    """An empty dnstt poll in the longest name that fits: client ID, then only padding."""
    size, body = payload_per_query(domain) + 13, bytearray(secrets.token_bytes(8))
    while len(body) < size:
        count = min(31, size - len(body) - 1)
        body += bytes((224 + count,)) + secrets.token_bytes(count)
    return _query(base64.b32encode(body).decode().rstrip('=').lower(), domain)


def _reply(data, query):
    """(rcode, TXT payloads) of the answer to exactly this query. Raises ValueError otherwise."""
    sent, got = dns_lab.parse_message(query), dns_lab.parse_message(data)
    if got.id != sent.id or got.flags & 0xF800 != 0x8000 or got.question != sent.question:
        raise ValueError
    records = [row[3] for row in got.answers if row[1] == 16]
    if got.flags & 0x0200 and not records:
        # Some resolvers answer a part of the queries like this and never forward them.
        raise _NoReply('truncated')
    return got.flags & 15, records


@asynccontextmanager
async def _udp(resolver, context):
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(*resolver.endpoint, type=socket.SOCK_DGRAM)
    family, _, _, _, address = min(found, key=lambda row: row[0] != socket.AF_INET)     # as the client chooses
    with socket.socket(family, socket.SOCK_DGRAM) as link:
        link.setblocking(False)
        await loop.sock_connect(link, address)

        async def ask(query):
            await loop.sock_sendall(link, query)
            while True:
                data = await loop.sock_recv(link, 65535)
                with suppress(ValueError):  # a late or forged datagram is not our answer
                    return _reply(data, query)
        yield ask


@asynccontextmanager
async def _dot(resolver, context):
    name, number = resolver.endpoint
    link = []                           # the reader and the writer of the open connection

    def drop():
        for item in link[1:]:
            item.transport.abort()      # without waiting for the other side
            item.close()
        link.clear()

    async def ask(query):
        for fresh in (not link, True):
            try:
                if not link:
                    link[:] = await asyncio.open_connection(name, number, ssl=context, server_hostname=name)
                reader, writer = link
                writer.write(struct.pack('!H', len(query)) + query)
                while True:
                    data = await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big'))
                    if data[:2] == query[:2]:
                        return _reply(data, query)
            except BaseException as exc:    # a timeout may also have cut a message in half
                drop()
                # The server may close after any answer. The tunnel client redials as well.
                if fresh or not isinstance(exc, (OSError, EOFError)):
                    raise
    try:
        yield ask
    finally:
        drop()


@asynccontextmanager
async def _doh(resolver, context):
    import httpx
    media = 'application/dns-message'

    async def ask(query):
        try:
            async with client.stream('POST', resolver.address, content=query,
                                     headers={'Accept': media, 'Content-Type': media}) as response:
                if response.status_code != 200 or response.headers.get('content-type') != media:
                    raise _NoReply('http_refused')
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data += chunk
                    if len(data) > 65535:
                        raise ValueError
                return _reply(bytes(data), query)
        except httpx.HTTPError as exc:
            # Some resolvers hang up on HTTP/1.1. The tunnel client speaks HTTP/2 and may still work.
            cause, code = exc, 'http1_refused' if isinstance(exc, httpx.RemoteProtocolError) else 'unreachable'
            while cause and not isinstance(cause, ssl.SSLError):
                cause = cause.__cause__ or cause.__context__
            raise _NoReply('tls' if cause else code) from None
    # No system proxy: it may itself be the tunnel being set up.
    async with httpx.AsyncClient(verify=context, trust_env=False, timeout=None) as client:
        yield ask


async def _timed(ask, query, timeout, attempts=1):
    """(rcode, TXT payloads, seconds). Every other outcome is a _NoReply."""
    for left in reversed(range(attempts)):
        begun = time.perf_counter()     # monotonic() has steps of 16 ms on Windows before Python 3.13
        try:
            async with asyncio.timeout(timeout):
                return *await ask(query), time.perf_counter() - begun
        except _NoReply as exc:
            code = exc.args[0]
        except (OSError, EOFError, ValueError) as exc:
            code = ('timeout' if isinstance(exc, TimeoutError) else 'tls' if isinstance(exc, ssl.SSLError) else
                    'invalid_reply' if isinstance(exc, ValueError) else 'unreachable')
        if not left:
            raise _NoReply(code)


async def _measure(resolver, domain, ask, timeout, rounds):
    attempts = 2 if resolver.transport == 'udp' else 1
    try:
        code, _, latency = await _timed(ask, _short_query(domain), timeout, attempts)
    except _NoReply as exc:
        if exc.args == ('timeout',) and resolver.transport == 'udp':
            # A filter may drop TXT and let ordinary lookups through.
            await _timed(ask, _short_query(domain, kind=1), timeout)
            return Probe(resolver, 'txt_blocked', alive=True)
        return Probe(resolver, exc.args[0], alive=exc.args == ('truncated',))
    if code not in (0, 3):
        # SERVFAIL: the resolver works, but nobody it can reach serves this zone.
        return Probe(resolver, {2: 'zone_unreachable', 5: 'refused'}.get(code, 'dns_error'), alive=True)
    samples = []
    for _ in range(rounds - 1):         # the first query also paid for the connection
        with suppress(_NoReply):
            samples.append((await _timed(ask, _short_query(domain), timeout))[2])
    seen = partial(Probe, resolver, alive=True, txt=True, latency=statistics.median(samples or [latency]))
    try:
        code, records, _ = await _timed(ask, _poll_query(domain), timeout, attempts)
    except _NoReply:
        code = None
    if code not in (0, 3):
        return seen('long_names_blocked')
    # dnstt answers an idle poll with one empty string. A wildcard TXT record would not.
    tunnel = code == 0 and records == [b'\0']
    return seen('ok' if tunnel else 'no_tunnel_server', long_names=True, tunnel=tunnel)


def _windows_resolvers():
    import winreg
    root = r'SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces'
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as interfaces:
        for index in range(winreg.QueryInfoKey(interfaces)[0]):
            with winreg.OpenKey(interfaces, winreg.EnumKey(interfaces, index)) as key:
                for value in ('NameServer', 'DhcpNameServer'):
                    with suppress(OSError):
                        yield from re.split(r'[\s,]+', str(winreg.QueryValueEx(key, value)[0]))


def system_resolvers(files=('/run/systemd/resolve/resolv.conf', '/etc/resolv.conf')):
    """Resolvers this network handed out. Behind an allow-list they are often the only ones left."""
    found = list(_windows_resolvers()) if os.name == 'nt' else []
    for name in files if os.name != 'nt' else ():
        with suppress(OSError, UnicodeDecodeError):
            found += re.findall(r'(?m)^\s*nameserver\s+(\S+)', Path(name).read_text(encoding='utf-8'))
    result = []
    for text in dict.fromkeys(found):
        with suppress(ValueError):      # a scoped address names an interface, which clients do not take
            if not ipaddress.ip_address(text).is_link_local:
                result.append(Resolver('udp', text))
    return tuple(result[:8])


async def probe_resolvers(domain, candidates=None, *, timeout=4.0, rounds=3, parallel=8, context=None):
    """Try resolvers from this network and return a `Probe` for each, best first.

    `domain` is the tunnel zone. Any other existing zone also shows whether TXT and full-length
    names pass, before a server exists. `context` replaces the TLS settings of DoH and DoT.
    """
    domain = _zone(domain)
    candidates = system_resolvers() + DEFAULT_RESOLVERS if candidates is None else candidates
    wanted = list(dict.fromkeys(item if isinstance(item, Resolver) else Resolver(*item) for item in candidates))
    if len(wanted) > 256 or not 1 <= rounds <= 20 or not 1 <= parallel <= 64 or not timeout > 0:
        raise UnblockError('invalid_probe')
    contexts, gate = dict.fromkeys(TRANSPORTS, context), asyncio.Semaphore(parallel)
    for kind in {item.transport for item in wanted} - {'udp'} if context is None else ():
        import httpx
        # Not one for both: httpx writes the ALPN of HTTP into the context it gets.
        contexts[kind] = httpx.create_ssl_context(trust_env=False)

    async def one(resolver):
        channel = {'udp': _udp, 'dot': _dot, 'doh': _doh}[resolver.transport]
        try:
            async with (gate, asyncio.timeout(timeout * (rounds + 4)),
                        channel(resolver, contexts[resolver.transport]) as ask):
                return await _measure(resolver, domain, ask, timeout, rounds)
        except _NoReply as exc:
            return Probe(resolver, exc.args[0])
        except (OSError, ValueError) as exc:    # also: no address for the UDP socket
            return Probe(resolver, 'timeout' if isinstance(exc, TimeoutError) else 'unreachable')
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(one(item)) for item in wanted]
    return sorted((task.result() for task in tasks),
                  key=lambda r: (not r.tunnel, not r.usable, not r.alive, r.latency is None, r.latency))


# Server plan --------------------------------------------------------------
@dataclass(frozen=True)
class ServerPlan:
    """What to do on the server and at the domain registrar. Text only, nothing here runs."""

    domain: str
    records: tuple[tuple[str, str, str], ...]   # type, name, value
    build: tuple[str, ...]                      # on any computer with Go 1.21 or newer
    setup: tuple[str, ...]                      # as root, beside the uploaded dnstt-server-linux
    files: dict[str, str]                       # path on the server -> text
    enable: tuple[str, ...]                     # as root, after `files`
    remove: tuple[str, ...]                     # as root, undoes the plan and keeps the keys
    public_key_file: str
    target: str

    def text(self):
        records = [f'{name}. 3600 IN {kind} {value}' for kind, name, value in self.records]
        parts = [('DNS records', records), ('Build with Go 1.21 or newer', self.build), ('Server, as root', self.setup),
                 *((f'File {path}', [body.rstrip()]) for path, body in self.files.items()),
                 ('Start', self.enable), ('Remove', self.remove)]
        return '\n'.join('\n'.join([f'# {title}', *lines, '']) for title, lines in parts)


_UNIT = '''[Unit]
Description=DNS tunnel server ({name})
Wants=network-online.target
After=network-online.target {name}-redirect.service
Requires={name}-redirect.service

[Service]
User={name}
ExecStart={launch}
Restart=always
RestartSec=5
CapabilityBoundingSet=
ProtectSystem=strict
RestrictAddressFamilies=AF_INET AF_INET6
SystemCallArchitectures=native
''' + ''.join(f'{name}=yes\n' for name in (
    'NoNewPrivileges ProtectHome PrivateTmp PrivateDevices ProtectKernelTunables ProtectKernelModules '
    'ProtectControlGroups RestrictNamespaces LockPersonality').split()) + '''
[Install]
WantedBy=multi-user.target
'''
_REDIRECT = '''[Unit]
Description=Send 53/udp to the DNS tunnel server ({name})
After=nftables.service
# Its start and reload flush every table, this one included.
PartOf=nftables.service
ReloadPropagatedFrom=nftables.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f {folder}/redirect.nft
ExecReload=/usr/sbin/nft -f {folder}/redirect.nft
ExecStop=/usr/sbin/nft delete table inet {table}

[Install]
WantedBy=multi-user.target
'''
# `add` before `delete` makes a repeated load replace the table instead of failing.
_RULES = '''add table inet {table}
delete table inet {table}
table inet {table} {{
  chain prerouting {{
    type nat hook prerouting priority dstnat; policy accept;
    iifname != "lo" fib daddr type local udp dport 53 redirect to :{port}
  }}
}}
'''


def _records(domain, address):
    label, _, parent = domain.partition('.')
    if '.' not in parent:               # the server of a zone needs a name outside that zone
        raise UnblockError('subdomain_required')
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        raise UnblockError('invalid_address') from None
    if not parsed.is_global or parsed.is_multicast:
        raise UnblockError('invalid_address')
    server = f'{"tns" if label != "tns" else "tns1"}.{parent}'
    return ('A' if parsed.version == 4 else 'AAAA', server, str(parsed)), ('NS', domain, server + '.')


def server_plan(domain, address, *, target_kind='ssh', target_port=None, mtu=1232):
    """Records, commands and files for a Debian or Ubuntu server.

    The tunnel server runs as its own user on port 5300 and never needs root; nftables sends 53/udp
    there. With `target_kind='ssh'` the existing sshd is the exit. `socks` and `node` expect a listener
    on 127.0.0.1 with its own login. Lower `mtu` to 512 if resolvers cut long answers.
    """
    domain = _zone(domain)
    if target_kind not in TARGETS:
        raise UnblockError('invalid_target')
    if type(mtu) is not int or not 512 <= mtu <= 1452:
        raise UnblockError('invalid_mtu')
    target = f'127.0.0.1:{validate_port(target_port or TARGETS[target_kind])}'
    name, table = 'dnstt-server', 'pwb_dnstt'
    folder, binary, redirect = f'/etc/{name}', f'/usr/local/bin/{name}', f'{name}-redirect'
    key, public = f'{folder}/server.key', f'{folder}/server.pub'
    launch = f'{binary} -udp :{SERVER_PORT} -mtu {mtu} -privkey-file {key} {domain} {target}'
    # The filter sees the packet after the redirect, already with the new port.
    ufw = "if ufw status 2>/dev/null | grep -q '^Status: active'; then ufw {} %d/udp; fi" % SERVER_PORT
    return ServerPlan(
        domain, _records(domain, address),
        build=('git clone --branch v1.20260501.0 https://www.bamsoftware.com/git/dnstt.git', 'cd dnstt',
               'CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o dnstt-server-linux ./dnstt-server',
               'go build -o dnstt-client-local ./dnstt-client',
               'CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -o dnstt-client.exe ./dnstt-client'),
        setup=('command -v nft >/dev/null || { apt-get update && apt-get install -y nftables; }',
               f'install -m 0755 -o root -g root dnstt-server-linux {binary}',
               f'id -u {name} >/dev/null 2>&1 || useradd --system --user-group --no-create-home '
               f'--shell /usr/sbin/nologin {name}',
               f'install -d -m 0750 -o root -g {name} {folder}',
               # A new key would lock out every client, so an existing one stays.
               f'test -s {key} || {binary} -gen-key -privkey-file {key} -pubkey-file {public}',
               f'chown root:{name} {key} {public} && chmod 0640 {key} {public}',
               f'cat {public}'),
        files={f'{folder}/redirect.nft': _RULES.format(table=table, port=SERVER_PORT),
               f'/etc/systemd/system/{redirect}.service': _REDIRECT.format(name=name, folder=folder, table=table),
               f'/etc/systemd/system/{name}.service': _UNIT.format(name=name, launch=launch)},
        enable=(ufw.format('allow'), 'systemctl daemon-reload', f'systemctl enable {redirect} {name}',
                f'systemctl restart {redirect} {name}', f'systemctl is-active {name}'),
        remove=(f'systemctl disable --now {name} {redirect}',
                f'rm -f /etc/systemd/system/{redirect}.service /etc/systemd/system/{name}.service',
                'systemctl daemon-reload', ufw.format('delete allow')),
        public_key_file=public, target=target)
