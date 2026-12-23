"""Private configuration and two bounded offline checks of a pinned external core."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import socket
import stat
import subprocess
import tempfile
import time

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own import desk as personal
from .exits import Exit, Trust, VpnError
from .clients.tun_dns import TunDns


_LOOPBACK = '127.0.0.1'
_MAX_BINARY = 256 * 1024 * 1024
_VERSION = re.compile(rb'Mihomo(?: Meta)? (v[0-9]+\.[0-9]+\.[0-9]+)(?=\s|$)', re.I)


@dataclass(frozen=True, slots=True, repr=False)
class Bindings:
    mixed_port: int
    control_port: int
    secret: str = field(init=False, default_factory=lambda: secrets.token_urlsafe(32))
    password: str = field(init=False, default_factory=lambda: secrets.token_urlsafe(32))

    def __post_init__(self):
        if (self.mixed_port == self.control_port or
                any(type(p) is not int or not 1024 <= p <= 65535 for p in (self.mixed_port, self.control_port))):
            raise VpnError('invalid_ports')


@contextmanager
def reserve_ports():
    """Hold two distinct ephemeral TCP ports for check preparation, never listen."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as mixed, socket.socket(
            socket.AF_INET, socket.SOCK_STREAM) as control:
        for sock in (mixed, control):
            sock.bind((_LOOPBACK, 0))
        yield Bindings(mixed.getsockname()[1], control.getsockname()[1])


@dataclass(frozen=True, slots=True, repr=False)
class PrivateConfig:
    _content: bytes

    def to_bytes(self) -> bytes:
        """Includes credentials. Never hand this to a UI, event sink or logger."""
        return self._content


def _encode(data):
    return PrivateConfig((json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                                     separators=(',', ':')) + '\n').encode('utf-8'))


def _proxies(exits, *, include_credentials=True, tun_dns=None):
    if type(exits) not in (tuple, list) or not 1 <= len(exits) <= personal.MAX_ROWS:
        raise VpnError('invalid_pool')
    result = {}
    for item in exits:
        if type(item) is not Exit or item.trust is not Trust.OWN:
            raise VpnError('unapproved_exit')
        if item.id in result:
            raise VpnError('duplicate_exit')
        entry = item.entry
        endpoint = entry.endpoint
        proxy = dict(name='exit-' + item.id, server=endpoint.host, port=endpoint.port)
        if endpoint.scheme in ('http', 'https'):
            proxy.update(type='http', tls=endpoint.scheme == 'https')
            if proxy['tls']:
                proxy['skip-cert-verify'] = False
        elif endpoint.scheme in ('socks5', 'socks5h'):
            # No datagram or IPv6 forwarding in the initial TCP-only contract.
            proxy.update(type='socks5', udp=False)
        else:
            raise VpnError('invalid_exit')
        if include_credentials and entry.username is not None:
            proxy.update(username=entry.username, password=entry.password)
        result[item.id] = proxy
    proxies = [result[key] for key in sorted(result)]
    if tun_dns is not None:
        if type(tun_dns) is not TunDns:
            raise VpnError('invalid_tun_dns')
        tun_dns.validate_proxies(proxies)
    return proxies


def render_provider(exits, *, tun_dns: TunDns | None = None) -> PrivateConfig:
    """Serialize a private provider payload, without configuring any refresh URL."""
    return _encode({'proxies': _proxies(exits, tun_dns=tun_dns)})


def render_config(exits, bindings: Bindings, *, tun_dns: TunDns | None = None) -> PrivateConfig:
    """Pure JSON (valid YAML) for the same exits and the same session bindings."""
    if type(bindings) is not Bindings:
        raise VpnError('invalid_ports')
    config = _inline(exits, tun_dns)
    config.update({'mixed-port': bindings.mixed_port, 'authentication': ['workbench:' + bindings.password],
                   'external-controller': f'{_LOOPBACK}:{bindings.control_port}', 'secret': bindings.secret})
    if tun_dns is not None:
        tun_dns.apply(config)
    return _encode(config)


def _inline(exits, tun_dns):
    proxies = _proxies(exits, tun_dns=tun_dns)
    return {
        'mode': 'rule', 'allow-lan': False, 'bind-address': _LOOPBACK,
        'log-level': 'silent', 'ipv6': False, 'tun': {'enable': False}, 'dns': {'enable': False},
        'geo-auto-update': False, 'profile': {'store-selected': False},
        'proxies': proxies,
        'proxy-groups': [dict(name='Personal', type='select', proxies=[p['name'] for p in proxies])],
        'rules': ['NETWORK,UDP,REJECT', 'MATCH,Personal'],
    }


def _device_document(config, target, *, whole_device):
    if target == 'macos':
        # The pinned Darwin backend allocates the next free utun. Do not copy
        # a Linux name or choose a number by reading the exporter's devices.
        del config['tun']['device']
        config['tun']['dns-mode'] = 'native' if whole_device else 'disabled'
    elif target == 'windows':
        # The split case must not opt the whole device into resolver changes.
        # Both exports retain the same name used by the local route inspector.
        config['tun']['dns-mode'] = 'hijack' if whole_device else 'disabled'
        config['tun']['strict-route'] = whole_device
    elif target != 'linux':
        raise VpnError('invalid_target')
    return _encode(config)


def split_document(exits, tun_dns: TunDns, *, target='linux') -> PrivateConfig:
    """One external-client file. It must not expose any controller or proxy listener."""
    if type(tun_dns) is not TunDns or type(exits) not in (tuple, list) or len(exits) != 1:
        raise VpnError('invalid_tun_dns')
    config = _inline(exits, tun_dns)
    tun_dns.apply(config)
    return _device_document(config, target, whole_device=False)


def default_route_document(exits, resolver: str, *, target='linux', ipv6_tcp=False) -> PrivateConfig:
    """One trusted TLS exit. No direct path, local listeners, or controller in this file."""
    if type(ipv6_tcp) is not bool or (ipv6_tcp and (
            type(exits) not in (tuple, list) or len(exits) != 1
            or type(exits[0]) is not Exit or exits[0].ipv6 is not True)):
        raise VpnError('invalid_capability')
    return _default_bytes(exits, resolver, target=target, ipv6_tcp=ipv6_tcp)


def _default_bytes(exits, resolver: str, *, target, ipv6_tcp) -> PrivateConfig:
    """Canonical representation also used to compare a file without granting access."""
    from proxy_workbench.base.browser_origin import public_ipv4

    if type(exits) not in (tuple, list) or len(exits) != 1:
        raise VpnError('invalid_selection')
    config = _inline(exits, None)
    entry, = config['proxies']
    if entry['type'] != 'http' or entry.get('tls') is not True or entry.get('skip-cert-verify') is not False:
        raise VpnError('https_exit_required')
    try:
        if public_ipv4(entry['server']) == public_ipv4(resolver):
            raise ValueError
    except ValueError:
        raise VpnError('invalid_tun_dns') from None
    # Use a literal endpoint on both sides. No DNS is needed to reach the
    # exit or the resolver. Bind actual lookups to the only approved proxy.
    doh = f'https://{resolver}/dns-query#Personal'
    config['dns'] = {
        'enable': True, 'ipv6': False, 'prefer-h3': False,
        'use-hosts': False, 'use-system-hosts': False, 'fallback': [],
        'enhanced-mode': 'fake-ip', 'fake-ip-range': '198.19.0.1/16', 'fake-ip-filter': [],
        'nameserver': [doh], 'default-nameserver': [doh],
        'proxy-server-nameserver': [doh], 'direct-nameserver': [doh],
    }
    config['ipv6'] = True  # Capture IPv6 even when the profile rejects it.
    config['tun'] = {
        'enable': True, 'device': 'pwbtun0', 'stack': 'gvisor', 'strict-route': True,
        'auto-route': True, 'auto-detect-interface': True, 'auto-redirect': False,
        'inet6-address': ['fd00:7777::1/126'], 'dns-hijack': ['any:53', 'tcp://any:53'],
    }
    config['rules'] = [
        'NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve', 'DST-PORT,53,REJECT',
        'NETWORK,TCP,Personal', 'MATCH,REJECT',
    ]
    if ipv6_tcp:
        if ipv6_tcp is not True:
            raise VpnError('invalid_capability')
        config['dns'].update({'ipv6': True, 'fake-ip-range6': 'fdfe:dcba:9876::1/64'})
        config['rules'] = [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            'AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal',
            'IP-CIDR6,::/0,REJECT,no-resolve', 'NETWORK,TCP,Personal', 'MATCH,REJECT',
        ]
    return _device_document(config, target, whole_device=True)


def render_supervised(exits, bindings: Bindings, *, tun_dns: TunDns | None = None) -> tuple[PrivateConfig, PrivateConfig]:
    """Prepare a pinned file-backed private pool. Caller owns the approved.json lifetime."""
    config = json.loads(render_config(exits, bindings, tun_dns=tun_dns).to_bytes())
    # One snapshot, one set of credentials. Do not retain inline copies
    # after a failed member has been removed from the running provider.
    provider = _encode({'proxies': config.pop('proxies')})
    config['proxy-providers'] = {
        'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}}
    }
    config['proxy-groups'] = [dict(name='Personal', type='select', use=['Approved'])]
    return _encode(config), provider


class CheckStatus(Enum):
    """Closed event vocabulary. No process output or local identifiers."""
    OK = 'ok'
    INVALID_POOL = 'invalid_pool'
    INVALID_PIN = 'invalid_pin'
    WRONG_HASH = 'wrong_hash'
    INVALID_BINARY = 'invalid_binary'
    CHECK_UNAVAILABLE = 'check_unavailable'
    INVALID_VERSION = 'invalid_version'
    INVALID_CONFIG = 'invalid_config'
    TIMEOUT = 'timeout'

    @property
    def code(self):
        return self.value

    @property
    def ok(self):
        return self is CheckStatus.OK

    def public(self):
        return dict(operation='core_check', ok=self.ok, code=self.code, running=False)


def _new_file(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    return os.fdopen(fd, 'wb')


def _stage(path, target):
    """Copy one bounded regular file, without reopening the caller's path."""
    if not path.is_absolute() or str(path).startswith('//') or not stat.S_ISREG(path.lstat().st_mode):
        return False
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _MAX_BINARY
                or not info.st_mode & 0o111 or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):
            return False
        with _new_file(target) as copy:
            remaining = info.st_size
            while remaining:
                chunk = source.read(min(remaining, 1024 * 1024))
                if not chunk:
                    return False
                copy.write(chunk)
                remaining -= len(chunk)
        return not source.read(1)


def _version_line(process, deadline, expected):
    """Read at most 4 KiB, even if a misconfigured binary never closes stdout."""
    output = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while len(output) <= 4096:
            left = deadline - time.monotonic()
            if left <= 0 or not selector.select(left):
                raise subprocess.TimeoutExpired('version', 0)
            chunk = os.read(process.stdout.fileno(), 4097 - len(output))
            if not chunk:
                match = _VERSION.match(output)
                return bool(match and (expected is None or match[1].decode('ascii') == expected))
            output.extend(chunk)
    return False


def _invoke(binary, directory, timeout, *, config=None, expected=None):
    """Only these two argument lists can be executed. No inherited settings."""
    version = config is None
    args = [str(binary), '-v'] if version else [str(binary), '-t', '-d', str(directory), '-f', '-']
    env = {name: str(directory) for name in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
    deadline = time.monotonic() + timeout
    with subprocess.Popen(args, cwd=directory, env=env, stdin=subprocess.DEVNULL if version else subprocess.PIPE,
                          stdout=subprocess.PIPE if version else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, close_fds=True, umask=0o077) as child:
        try:
            if version and not _version_line(child, deadline, expected):
                return False
            if not version:
                # The pinned release accepts JSON on stdin. Even a forced
                # exit of the parent cannot leave account credentials on disk.
                child.communicate(input=config.to_bytes(), timeout=max(0, deadline - time.monotonic()))
            return child.wait(timeout=max(0, deadline - time.monotonic())) == 0
        finally:
            if child.poll() is None:
                child.kill()


@dataclass(frozen=True, slots=True, repr=False)
class Mihomo:
    """An unprivileged preflight, never a service launcher or downloader."""
    path: Path | str
    sha256: str
    expected_version: str | None = field(default=None, kw_only=True)
    timeout: float = field(default=5, kw_only=True)

    def check(self, exits, *, tun_dns: TunDns | None = None, split_file=False,
              default_resolver: str | None = None, target='linux', ipv6_tcp=False,
              reviewed_default: bytes | None = None) -> CheckStatus:
        """Check the selected inline profile. A syntax check does not exercise routes or TLS."""
        if type(self.sha256) is not str or not re.fullmatch('[a-fA-F0-9]{64}', self.sha256):
            return CheckStatus.INVALID_PIN
        if type(self.timeout) not in (int, float) or not 0 < self.timeout <= 30:
            return CheckStatus.CHECK_UNAVAILABLE
        windows = os.name == 'nt'
        if windows:
            from contextlib import nullcontext
            from .windows import core as vpn_core_windows
            if not vpn_core_windows.supported():
                return CheckStatus.CHECK_UNAVAILABLE
            # Syntax-only placeholders. Windows preflight never opens a socket.
            ports = nullcontext(Bindings(1080, 9090))
        elif os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'):
            ports = reserve_ports()
        else:
            return CheckStatus.CHECK_UNAVAILABLE
        pin = self.sha256.lower()
        try:
            with ports as bindings:
                if type(ipv6_tcp) is not bool or ipv6_tcp and default_resolver is None:
                    return CheckStatus.INVALID_POOL
                if reviewed_default is not None and (not ipv6_tcp or type(reviewed_default) is not bytes):
                    return CheckStatus.INVALID_POOL
                if default_resolver is not None:
                    if split_file or tun_dns is not None:
                        return CheckStatus.INVALID_POOL
                    if reviewed_default is not None:
                        # The handoff can check the syntax of an already reviewed file.
                        # Never give an imported exit a measured IPv6 capability.
                        config = _default_bytes(exits, default_resolver, target=target, ipv6_tcp=True)
                        if not hmac.compare_digest(config.to_bytes(), reviewed_default):
                            return CheckStatus.INVALID_POOL
                    else:
                        config = default_route_document(exits, default_resolver, target=target, ipv6_tcp=ipv6_tcp)
                elif split_file:
                    config = split_document(exits, tun_dns, target=target)
                elif target != 'linux':
                    return CheckStatus.INVALID_POOL
                else:
                    config = render_config(exits, bindings, tun_dns=tun_dns)
                if windows:
                    return vpn_core_windows._check(self, config)
                with tempfile.TemporaryDirectory(prefix='pwb-core-') as name:
                    base = Path(name)
                    if stat.S_IMODE(base.stat().st_mode) != 0o700:
                        return CheckStatus.CHECK_UNAVAILABLE
                    binary = base / 'core'
                    if not _stage(Path(self.path), binary):
                        return CheckStatus.INVALID_BINARY
                    if not hmac.compare_digest(db.sha256_file(binary), pin):
                        return CheckStatus.WRONG_HASH
                    binary.chmod(0o500)
                    if stat.S_IMODE(binary.stat().st_mode) != 0o500:
                        return CheckStatus.CHECK_UNAVAILABLE
                    if not _invoke(binary, base, self.timeout, expected=self.expected_version):
                        return CheckStatus.INVALID_VERSION
                    if not hmac.compare_digest(db.sha256_file(binary), pin):
                        return CheckStatus.WRONG_HASH
                    if not _invoke(binary, base, self.timeout, config=config):
                        return CheckStatus.INVALID_CONFIG
                    return CheckStatus.OK
        except VpnError:
            return CheckStatus.INVALID_POOL
        except subprocess.TimeoutExpired:
            return CheckStatus.TIMEOUT
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            return CheckStatus.CHECK_UNAVAILABLE
