"""Run only explicitly pinned client validators on a private device-bundle candidate."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import count
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time

from proxy_workbench.base import local_files as corporate_bundle, memory_limits
from proxy_workbench.proxies.export import service as exportsvc
from .. import core as vpn_core, distribution as vpn_distribution
from ..exits import VpnError


# Workbench support floors. Mihomo's baseline is the release in vpn-cores.json.
_HIDDIFY = (6, 1, 0)
_MINIMUM = {'sing-box': exportsvc.SINGBOX_RULE_ACTIONS_FROM, 'clash': (1, 19, 35), 'hiddify': _HIDDIFY}
_MAXIMUM = {'sing-box': exportsvc.SINGBOX_MAX_VERIFIED, 'hiddify': _HIDDIFY}
TYPED_DNS_FROM = (1, 12, 0)
PROGRAMS = {'sing-box': 'sing-box', 'clash': 'mihomo'}
# PROGRAMS is also the subscription allowlist. Plain URI verification is bundle-only.
BUNDLE_PROGRAMS = {**PROGRAMS, 'hiddify': 'hiddify-core'}
_FIELDS = {'sing-box': ['route.rules[].action'], 'clash': ['proxy-groups', 'rules'],
           'hiddify': ['outbounds[].type', 'outbounds[].version', 'outbounds[].tls']}
_BANNERS = {
    'hiddify': re.compile(rb'hiddify-core version v([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(?=\s|$)'),
    'sing-box': re.compile(rb'sing-box version v?([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(?=\s|$)'),
    'clash': re.compile(rb'Mihomo(?: Meta)? v([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(?=\s|$)', re.I),
}
_TIMEOUT = 5


@dataclass(frozen=True, repr=False)
class Pin:
    path: str
    sha256: str
    snapshots: BinarySnapshots | None = field(default=None, compare=False, kw_only=True)

    def __post_init__(self):
        if (not Path(self.path).is_absolute() or self.path.startswith(('//', '\\\\'))
                or '..' in Path(self.path).parts or not self.path.isprintable()
                or not re.fullmatch('[a-f0-9]{64}', self.sha256)):
            raise VpnError('invalid_client_pin')


def release(text):
    """Only accept explicit X.Y.Z releases, never aliases or version ranges."""
    if type(text) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}', text):
        raise VpnError('invalid_client_minimum')
    return tuple(map(int, text.split('.')))


def approved_minimum(kind, text):
    version = release(text)
    if version < _MINIMUM[kind] or (kind in _MAXIMUM and version > _MAXIMUM[kind]):
        raise VpnError('invalid_client_minimum')
    return version


def _isolation():
    if sys.platform == 'darwin':
        return ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)']
    if sys.platform == 'linux':
        # BusyBox lacks --map-current-user. Use the same user/network
        # namespace mapping directly, still leaving loopback down.
        if Path('/usr/bin/unshare').resolve().name == 'busybox' and not getattr(sys, 'frozen', False):
            return [sys.executable, '-I', '-S', '-B', str(Path(__file__).with_name('bundle_linux.py')), '--net']
        return ['/usr/bin/unshare', '--user', '--map-current-user', '--net', '--']
    raise VpnError('check_unavailable')


def _banner(stream, deadline):
    # A configured executable can be the wrong program. Bound both time and bytes.
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while len(data) <= 4096:
            if not selector.select(max(0, deadline - time.monotonic())):
                raise subprocess.TimeoutExpired('version', _TIMEOUT)
            block = os.read(stream.fileno(), 4097 - len(data))
            if not block:
                return bytes(data)
            data.extend(block)
    raise VpnError('invalid_version')


def _invoke(command, directory, *, version):
    env = {key: str(directory) for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
    deadline = time.monotonic() + _TIMEOUT
    with subprocess.Popen(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE if version else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True, umask=0o077) as child:
        try:
            output = _banner(child.stdout, deadline) if version else None
            status = child.wait(timeout=max(0, deadline - time.monotonic()))
            if status:
                # A crash or launch failure is not a rejection of the profile.
                raise VpnError('invalid_config' if not version and status == 1 else 'check_unavailable')
            return output
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    # Darwin can return EPERM for a group whose last member
                    # exited between poll and killpg. Preserve the probe error
                    # only when the child is confirmed to have exited.
                    if child.poll() is None:
                        raise


# Bound the total retained bytes even for a batch of 16 different validators.
# Larger binaries still use the ordinary streaming copy and hash checks.
MAX_CACHE_MIB = 144
_SNAPSHOT_BUDGET = MAX_CACHE_MIB * 1024**2


class _Blocks(list):
    """Retain exactly the immutable bytes hashed by vpn_distribution._verify."""
    write = list.append


def _compare(stream, blocks):
    if any(stream.read(len(block)) != block for block in blocks) or stream.read(1):
        raise VpnError('wrong_hash')


def _check_bytes(stream, info, pin, blocks, budget=0):
    try:
        if blocks:
            _compare(stream, blocks)
        else:
            blocks = _Blocks() if 0 < info.st_size <= budget else None
            vpn_distribution._verify(stream, info.st_size, pin.sha256, 'wrong_hash', output=blocks)
        return blocks
    except MemoryError:
        # Release partial captures and all retained binaries. Keep their
        # paths so a changed original or private copy still fails.
        if pin.snapshots is None or not (budget or blocks or pin.snapshots.saved):
            raise VpnError('check_unavailable') from None
        if blocks is not None:
            blocks.clear()
        pin.snapshots.drop_blocks()
    # Retry from byte zero on the same guarded descriptor. Never retry
    # a mismatch or run the validator again.
    stream.seek(0)
    try:
        vpn_distribution._verify(stream, info.st_size, pin.sha256, 'wrong_hash')
    except MemoryError:
        raise VpnError('check_unavailable') from None
    return None


def _verify(binary, pin, blocks=None, *, budget=0):
    with vpn_distribution._read(binary) as (stream, info):
        if not 0 < info.st_size <= vpn_core._MAX_BINARY:
            raise VpnError('invalid_binary')
        return _check_bytes(stream, info, pin, blocks, budget)


class BinarySnapshots:
    """One CLI operation. Only the executable moves between fresh working directories."""

    def __init__(self, resources, limit_mib=MAX_CACHE_MIB):
        self.resources = resources
        self.limit = min(_SNAPSHOT_BUDGET, limit_mib * 1024**2)
        self.remaining = None
        self.saved = {}
        self.names = count()
        self.directory = None
        resources.callback(self.saved.clear)

    def budget(self):
        # Probe only after arguments and permissions pass, once per command.
        if self.remaining is None:
            try:
                available = memory_limits.available_memory_bytes()
            except (MemoryError, OSError, ValueError):
                available = None
            self.remaining = min(self.limit, (available or 0) // 4)
        return self.remaining

    def drop_blocks(self):
        self.remaining = 0
        for _, blocks, _ in self.saved.values():
            blocks.clear()

    def save(self, pin, executable, blocks, original):
        if self.directory is None:
            self.directory = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix='pwb-binaries-')))
            vpn_distribution._safe(self.directory.stat(), directory=True)
        path = self.directory / str(next(self.names))
        executable.rename(path)
        self.saved[pin] = path, blocks, original
        self.remaining -= sum(map(len, blocks))

    def restore(self, pin, source, executable):
        from proxy_workbench.workspace.guard import _stat_stamp

        if pin not in self.saved:
            return None
        path, blocks, original = self.saved[pin]
        with vpn_distribution._read(source, private=False) as (stream, info):
            if not info.st_mode & 0o111 or info.st_mode & (stat.S_ISUID | stat.S_ISGID):
                raise VpnError('invalid_binary')
            if info.st_size != original.st_size:
                raise VpnError('wrong_hash')
            _check_bytes(stream, info, pin, blocks)
            if _stat_stamp(info) != _stat_stamp(original):
                raise VpnError('changed_file')
        path.rename(executable)
        # A failed check discards its working directory. Never retain a
        # reference to that file for another row in the same batch.
        del self.saved[pin]
        self.remaining += sum(map(len, blocks))
        return blocks


@contextmanager
def _versioned_binary(kind, pin):
    prefix = _isolation()
    with tempfile.TemporaryDirectory(prefix='pwb-client-') as name:
        work = Path(name)
        vpn_distribution._safe(work.stat(), directory=True)
        executable = work / 'client'
        source = corporate_bundle.local_path(pin.path)
        snapshots = pin.snapshots
        original = source.lstat() if snapshots else None
        blocks = snapshots.restore(pin, source, executable) if snapshots else None
        # _stage also accepts hard-linked originals. Retain the streaming
        # path for these, since _read requires a single link on reuse.
        if original and original.st_nlink != 1:
            snapshots = None
        if blocks is None and not vpn_core._stage(source, executable):
            raise VpnError('invalid_binary')
        blocks = _verify(executable, pin, blocks, budget=snapshots.budget() if snapshots else 0)
        executable.chmod(0o500)
        command = [*prefix, str(executable)]
        banner = _invoke([*command, '-v' if kind == 'clash' else 'version'], work, version=True)
        match = _BANNERS[kind].match(banner)
        if not match:
            raise VpnError('invalid_version')
        _verify(executable, pin, blocks)
        try:
            version = release(match[1].decode('ascii'))
        except VpnError:
            raise VpnError('invalid_version') from None
        yield work, command, version
        if snapshots and blocks:
            snapshots.save(pin, executable, blocks, original)


@contextmanager
def verified_versions(clients):
    """Repeat the pinned version probes and catch changes during later probes."""
    from proxy_workbench.workspace.guard import _stat_stamp

    def stamp(pin):
        return _stat_stamp(corporate_bundle.local_path(pin.path).lstat())

    try:
        before = {pin: stamp(pin) for _, pin, _ in clients}
        for kind, pin, expected in clients:
            with _versioned_binary(kind, pin) as (_, _, version):
                if version != release(expected):
                    raise VpnError('plan_changed')
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError):
        raise VpnError('plan_changed') from None
    yield
    try:
        if any(stamp(pin) != original for pin, original in before.items()):
            raise VpnError('plan_changed')
    except (OSError, ValueError):
        raise VpnError('plan_changed') from None


def server_core(directory, *, snapshots=None):
    """Check only the active Workbench installation. Never pass it a profile."""
    binary, digest, tag = vpn_distribution.resolve_pinned(directory)
    pin = Pin(str(binary), digest, snapshots=snapshots)
    try:
        with _versioned_binary('clash', pin) as (_, _, version):
            if 'v' + '.'.join(map(str, version)) != tag:
                raise VpnError('server_version_mismatch')
    except VpnError:
        raise
    except subprocess.TimeoutExpired:
        raise VpnError('timeout') from None
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError):
        raise VpnError('check_unavailable') from None
    if vpn_distribution.resolve_pinned(directory) != (binary, digest, tag):
        raise VpnError('plan_changed')
    return pin, tag[1:]


def _verify_hiddify(path, data):
    """Compare every consumed field. A successful parse can silently drop records or options."""
    from ..clients import policy_review as device_policy_review, devices as vpn_devices
    from proxy_workbench.base import route_policy

    try:
        with vpn_distribution._read(path) as (stream, info):
            if not 0 < info.st_size <= device_policy_review._MAX_BYTES:
                raise ValueError
            parsed = json.loads(stream.read(info.st_size).decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        expected = vpn_devices._records('links', data, ())
        if set(parsed) != {'outbounds'} or type(parsed['outbounds']) is not list:
            raise ValueError
        tags = set()
        for row, (scheme, host, port, user, password) in zip(parsed['outbounds'], expected, strict=True):
            tag = row.pop('tag')
            if type(tag) is not str or not tag or tag in tags or type(row['server_port']) is not int:
                raise ValueError
            tags.add(tag)
            wanted = dict(type='http', server=host, server_port=port)
            if scheme == 'https':
                if row['tls']['enabled'] is not True:
                    raise ValueError
                wanted['tls'] = {'enabled': True}
            elif scheme == 'socks5':
                wanted.update(type='socks', version='5')
            elif scheme != 'http':
                raise ValueError
            if user is not None:
                wanted.update(username=user, password=password)
            if row != wanted:
                raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
        raise VpnError('import_mismatch') from None


def require_release(kind, version, minimum):
    if version < minimum:
        raise VpnError('version_too_old')
    if kind in _MAXIMUM and version > _MAXIMUM[kind]:
        raise VpnError('version_unverified')


def _check(kind, requested, pin, data, report, minimum, *, recheck):
    sing = kind == 'sing-box'
    with _versioned_binary(kind, pin) as (work, command, version):
        report['installed_version'] = '.'.join(map(str, version))
        require_release(kind, version, minimum)
        if sing and not recheck and report['installed_version'] != requested:
            raise VpnError('version_mismatch')
        filename = {'sing-box': 'config.json', 'clash': 'config.yaml', 'hiddify': 'config.txt'}[kind]
        with vpn_core._new_file(work / filename) as config:
            config.write(data)
        args = {'sing-box': ['check', '-c', filename], 'clash': ['-t', '-d', '.', '-f', filename],
                'hiddify': ['parse', filename, '-o', 'imported.json']}[kind]
        _invoke([*command, *args], work, version=False)
        if kind == 'hiddify':
            _verify_hiddify(work / 'imported.json', data)
        with vpn_distribution._read(work / filename) as (config, info):
            if info.st_size != len(data) or config.read(len(data) + 1) != data:
                raise VpnError('changed_file')


def _profile_minimum(kind, typed_dns):
    return TYPED_DNS_FROM if kind == 'sing-box' and typed_dns else _MINIMUM[kind]


def profile_limits(kind, *, typed_dns=False):
    minimum = _profile_minimum(kind, typed_dns)
    limits = dict(program=BUNDLE_PROGRAMS[kind], profile_minimum_version='.'.join(map(str, minimum)))
    if kind in _MAXIMUM:
        limits['maximum_verified_version'] = '.'.join(map(str, _MAXIMUM[kind]))
    return limits


def check(kind, requested, pin, data, *, approved=None, server=None, previous=None, typed_dns=False,
          loopback_server=None, protocols=()):
    minimum = max(_profile_minimum(kind, typed_dns), approved or (), server or (), previous or ())
    report = dict(profile_limits(kind, typed_dns=typed_dns), minimum_version='.'.join(map(str, minimum)),
                  versioned_fields=list(_FIELDS[kind]), installed_version=None, status='not_run',
                  compatibility='unverified')
    if kind == 'sing-box' and typed_dns:
        report['versioned_fields'].extend(['dns.servers[].type', 'route.default_domain_resolver'])
    if approved is not None:
        report['approved_minimum_version'] = '.'.join(map(str, approved))
    if server is not None:
        report['server_minimum_version'] = '.'.join(map(str, server))
    if previous is not None:
        report['previous_version'] = '.'.join(map(str, previous))
    if loopback_server is not None:
        report['loopback_status'] = 'not_run'
        report['loopback_protocols'] = dict.fromkeys(protocols, 'not_run')
    if data is None:
        return report
    try:
        _check(kind, requested, pin, data, report, minimum, recheck=previous is not None)
        if loopback_server is not None:
            from . import bundle_loopback as device_bundle_loopback

            results = report['loopback_protocols']
            for protocol in results:
                results[protocol] = device_bundle_loopback.check(
                    kind, pin, loopback_server, protocol, client_version=report['installed_version'])
            report['loopback_status'] = next((v for v in results.values() if v != 'passed'),
                                              'passed' if results else 'loopback_unsupported')
            if report['loopback_status'] != 'passed':
                raise VpnError(report['loopback_status'])
        report['status'] = 'passed'
        report['compatibility'] = 'compatible'
    except VpnError as exc:
        report['status'] = exc.code
        if exc.code in ('version_too_old', 'invalid_config', 'import_mismatch'):
            report['compatibility'] = 'incompatible'
    except subprocess.TimeoutExpired:
        report['status'] = 'timeout'
    except (OSError, ValueError, subprocess.SubprocessError, NotImplementedError):
        report['status'] = 'check_unavailable'
    return report
