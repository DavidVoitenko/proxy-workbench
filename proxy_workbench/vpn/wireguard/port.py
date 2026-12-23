"""Authenticated local TCP ports for reviewed, private userspace WireGuard profiles."""
from __future__ import annotations

from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import stat
import sys
import time
import warnings

from proxy_workbench.base import local_files as corporate_bundle
from .. import core as vpn_core, distribution as vpn_distribution
from . import nm as wireguard_nm, profile as wg
from . import schedule
from ..exits import VpnError


_LOCAL = '127.0.0.1'
_REVIEW = re.compile(r'wp1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_PASSWORD = re.compile(r'[A-Za-z0-9_-]{20,128}')


@dataclass(frozen=True)
class Port:
    source: Path = field(repr=False)
    stamp: tuple = field(repr=False)
    profile: wg.WireGuardProfile = field(repr=False)
    address: str = field(repr=False)
    port: int

    def unchanged(self):
        try:
            if sys.platform == 'win32':
                from .port_windows import read
                return read(self.source)[1] == self.stamp
            return wireguard_nm._stamp(self.source.lstat()) == self.stamp
        except OSError:
            return False


def _destinations(values):
    if not 1 <= len(values) <= 64:
        raise VpnError('invalid_destinations')
    result = []
    hosts = {}
    for value in values:
        label, sep, endpoint = value.rpartition('=')
        if sep:
            if (not label or '.' not in label or not wg._hostname(label) or label.endswith('.')
                    or label.lower() != label or label.endswith(('.localhost', '.local', '.home.arpa'))):
                raise VpnError('invalid_destination')
        text, _, raw = endpoint.rpartition(':')
        try:
            ip = ipaddress.IPv4Address(text)
        except ValueError:
            raise VpnError('invalid_destination') from None
        if (str(ip) != text or ip.is_loopback or ip.is_multicast or ip.is_unspecified or ip.is_reserved
                or ip.is_link_local or int(ip) < 1 << 24 or text == '168.63.129.16'
                or not re.fullmatch('[1-9][0-9]{0,4}', raw) or int(raw) > 65535):
            raise VpnError('invalid_destination')
        if label and hosts.setdefault(label, ip) != ip:
            raise VpnError('conflicting_address')
        result.append((ip, int(raw), label))
    if len(set(result)) != len(result):
        raise VpnError('duplicate_destination')
    return tuple(sorted(result))


def _read(source, port, targets):
    path = corporate_bundle.local_path(source)
    if sys.platform == 'win32':
        from .port_windows import read
        raw, stamp = read(path)
    else:
        raw, stamp = wireguard_nm._read(path)
    profile = wg.parse(raw)
    try:
        # A named peer must never trigger a lookup outside the tunnel.
        peer = ipaddress.IPv4Address(profile.endpoint_host)
    except ValueError:
        raise VpnError('numeric_peer_required') from None
    if peer.is_link_local or peer.is_reserved or str(peer) == '168.63.129.16':
        raise VpnError('invalid_peer')
    addresses = [ipaddress.ip_interface(a).ip for a in profile.addresses]
    v4 = [a for a in addresses if a.version == 4]
    if len(v4) != 1 or profile.listen_port:
        raise VpnError('unsupported_interface')
    nets = [ipaddress.ip_network(n) for n in profile.allowed_ips]
    for ip, _, _ in targets:
        if ip == v4[0] or ip == peer or not any(ip in net for net in nets):
            raise VpnError('destination_outside_profile')
    return Port(path, stamp, profile, str(v4[0]), port), hashlib.sha256(raw).digest()


def _config(record, targets, port, password):
    """Use one process per member. No controller, public listener or DIRECT rule."""
    profile = record.profile
    peer = {'server': profile.endpoint_host, 'port': profile.endpoint_port,
            'public-key': profile.public_key,
            'allowed-ips': [str(ip) + '/32' for ip in sorted({ip for ip, _, _ in targets})]}
    if profile.preshared_key:
        peer['pre-shared-key'] = profile.preshared_key
    proxy = {'name': 'own-wg', 'type': 'wireguard', 'ip': record.address,
             'private-key': profile.private_key, 'peers': [peer], 'udp': False}
    if profile.mtu:
        proxy['mtu'] = profile.mtu
    if profile.persistent_keepalive:
        proxy['persistent-keepalive'] = profile.persistent_keepalive
    rules = ['NETWORK,UDP,REJECT']
    hosts = {}
    for ip, number, name in targets:
        if name:
            hosts[name] = str(ip)
            rule = f'DOMAIN,{name}'
        else:
            rule = f'IP-CIDR,{ip}/32,no-resolve'
        rules.append(f'AND,(({rule}),(DST-PORT,{number})),Personal')
    rules.append('MATCH,REJECT')
    return vpn_core._encode({
        'allow-lan': False, 'bind-address': _LOCAL, 'mixed-port': port,
        'mode': 'rule', 'authentication': ['workbench:' + password],
        'ipv6': False, 'log-level': 'silent', 'profile': {'store-selected': False},
        'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        'hosts': hosts, 'proxies': [proxy], 'proxy-groups': [dict(name='Personal', type='select', proxies=['own-wg'])],
        'rules': rules,
    })


@contextmanager
def _groups(args):
    """Borrow only the port of a stopped dedicated group under the same owner lock."""
    if not args.group:
        yield None
        return
    from proxy_workbench.gateway import group_plan, group_ports
    from proxy_workbench.base.maintenance import exclusive_lock

    if (args.port or len(args.group) != (1 if args.at else len(args.conf))
            or any(not re.fullmatch('[a-f0-9]{16}', key) for key in args.group)):
        raise VpnError('invalid_group')
    data = group_plan._check_folder(corporate_bundle.local_path(args.data))
    lock = data / group_plan.LOCK
    if os.path.lexists(lock):
        info = lock.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise VpnError('unsafe_lock')
    with ExitStack() as stack:
        if args.confirm:
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise VpnError('group_busy') from None
        manager = stack.enter_context(closing(group_ports.GroupPorts(data)))
        try:
            yield manager
        except group_ports.GroupPortError as exc:
            raise VpnError('group_changed') from exc


def _group_ports(manager, keys, targets):
    from proxy_workbench.base.route_policy import Policy

    numbers = []
    for key in keys:
        group = manager.resolve_group(key)
        # A core-owned port cannot implement Workbench account quotas or
        # substitute WireGuard for a filtered selection of measured proxies.
        if (group['id'] != key or key in manager._held or group['limit_bytes'] is not None
                or group['protocol'] != 'all' or group.get('spent_until')
                or any(group.get(k) for k in ('country', 'max_latency', 'tag', 'pool_id',
                                              'selection', 'target_id'))):
            raise VpnError('dedicated_group_required')
        if 'route_policy' in group:
            policy = Policy(group['route_policy'])
            for ip, number, name in targets:
                if not policy.allows(str(ip), number) or name and not policy.allows(name, number):
                    raise VpnError('group_destination_refused')
        numbers.append(group['port'])
    return numbers


def _review(args, groups=None):
    targets = _destinations(args.allow)
    starts = schedule.slots(args.at, len(args.conf))
    listeners = 1 if starts else len(args.conf)
    ports = (_group_ports(groups, args.group, targets) if groups is not None
             else args.port or [0] * listeners)
    fixed = [p for p in ports if p]
    if (not 1 <= len(args.conf) <= 8 or len(ports) != listeners
            or len(fixed) != len(set(fixed)) or any(not 1024 <= p <= 65535 for p in fixed)
            or not 1 <= args.seconds <= 86400):
        raise VpnError('invalid_ports_or_lifetime')
    binary, digest, version = vpn_distribution.resolve_pinned(Path(args.data))
    records = []
    key = hashlib.sha256()
    for source, number in zip(args.conf, ports*len(args.conf) if starts else ports):
        record, fingerprint = _read(source, number, targets)
        if any(old.profile.private_key == record.profile.private_key for old in records):
            raise VpnError('duplicate_profile')
        records.append(record)
        key.update(fingerprint)
    now = int(time.time())
    if args.confirm is None:
        issued, nonce = now, secrets.token_hex(16)
    else:
        match = _REVIEW.fullmatch(args.confirm)
        if not match or not 0 <= now - int(match[1]) < 300:
            raise VpnError('review_expired')
        issued, nonce = int(match[1]), match[2]
    group_binding = [args.group, groups._config_stamp] if groups is not None else None
    # The Windows stamp already includes the verified owner SID and ACL.
    identity = 'win32' if sys.platform == 'win32' else os.geteuid()
    scope = ['workbench-wireguard-port-v1', issued, nonce, identity, digest, version, group_binding,
             [(str(row.source), row.stamp, row.port) for row in records],
             [(str(ip), number, name) for ip, number, name in targets], args.seconds]
    if starts:
        scope.append(starts)
    mac = hmac.new(key.digest(), json.dumps(scope, separators=(',', ':')).encode(), hashlib.sha256)
    approval = f'wp1.{issued}.{nonce}.{mac.hexdigest()}'
    if args.confirm is not None and not hmac.compare_digest(args.confirm, approval):
        raise VpnError('review_changed')
    return records, targets, binary, digest, version, approval


def _password(piped):
    try:
        if piped:
            if sys.stdin.isatty():
                raise VpnError('private_pipe_required')
            value = sys.stdin.read(131)
            value = value.removesuffix('\n').removesuffix('\r')
        else:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                value = getpass.getpass('New temporary loopback password (20-128 URL-safe characters): ')
    except (OSError, EOFError, getpass.GetPassWarning):
        raise VpnError('password_unavailable') from None
    if not _PASSWORD.fullmatch(value):
        raise VpnError('invalid_password')
    return value


@contextmanager
def _signals():
    stop = []
    with ExitStack() as stack:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous = signal.signal(sig, lambda *_: stop.append(True))
            stack.callback(signal.signal, sig, previous)
        yield stop


def _output(**kwargs):
    print(json.dumps(kwargs, separators=(',', ':')), flush=True)


def _run(args):
    if sys.platform == 'win32':
        from .port_windows import supported
        with supported(args):
            return _serve(args, None)
    if sys.platform not in ('darwin', 'linux'):
        raise VpnError('unsupported_platform')
    if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        raise VpnError('ordinary_user_required')
    with _groups(args) as groups:
        _serve(args, groups)


def _serve(args, groups):
    records, targets, binary, digest, version, review = _review(args, groups)
    starts = schedule.slots(args.at, len(records))
    listeners = records[:1] if starts else records
    if args.confirm is None:
        if args.password_stdin:
            raise VpnError('review_required')
        _output(ok=True, state='preview', core=version, ports=[r.port for r in listeners],
                seconds=args.seconds, allowed_destinations=len(targets),
                ignores_profile_dns=any(r.profile.dns_servers or r.profile.search_domains for r in records),
                group_ports=groups is not None, system_routes=False, tcp_only=True, confirm=review,
                **({'starts_utc':args.at, 'current':schedule.active(starts,time.time())+1} if starts else {}))
        return
    password = _password(args.password_stdin)
    if int(time.time()) - int(review.split('.')[1]) not in range(300):
        raise VpnError('review_expired')
    from .port_runtime import launcher_alive
    if sys.platform == 'win32':
        from .port_windows import start, verified_core
    else:
        from .port_runtime import start, verified_core

    with _signals() as stop, ExitStack() as stack:
        still_running = launcher_alive()
        options = {'scheduled': True} if starts else {}
        core = stack.enter_context(verified_core(binary, digest, version, **options))
        reservations = []
        # Hold all requested slots while choosing automatic ports.
        for record in listeners:
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            try:
                sock.bind((_LOCAL, record.port))
            except OSError:
                raise VpnError('port_unavailable') from None
            reservations.append((sock, sock.getsockname()[1]))
        children = []
        for record, (sock, port) in zip(listeners, reservations):
            if stop or not still_running() or not record.unchanged():
                raise VpnError('review_changed')
            if groups is not None:
                groups._check_config()
            if starts:
                if not all(r.unchanged() for r in records):
                    raise VpnError('review_changed')
                current = schedule.active(starts, time.time())
                configs = [_config(r, targets, port, password) for r in records]
                config = schedule.configure(configs, current)
            else:
                config = _config(record, targets, port, password)
            sock.close()
            credentials = {'password': password} if sys.platform == 'win32' else {}
            children.append(stack.enter_context(start(core, port, config, **credentials)))
            if starts:
                schedule.verify(children[0], len(starts), current, initial=True)
                desired = schedule.active(starts, time.time())
                if desired != current:
                    schedule.switch(children[0], len(starts), current, desired)
                    current = desired
        if stop or not still_running() or not all(r.unchanged() for r in records):
            raise VpnError('review_changed')
        if groups is not None:
            groups._check_config()
        if any(child.poll() is not None for child in children):
            raise VpnError('core_stopped')
        next_check = time.monotonic() + 1
        end = time.monotonic() + args.seconds
        wall = time.time() + args.seconds
        _output(ok=True, state='listening', host=_LOCAL, ports=[port for _, port in reservations],
                username='workbench', seconds=args.seconds, delivery='unverified',
                **({'current':current+1} if starts else {}))
        while not stop and still_running() and time.monotonic() < end and time.time() < wall:
            if any(child.poll() is not None for child in children):
                raise VpnError('core_stopped')
            if groups is not None:
                groups._check_config()
            if not all(r.unchanged() for r in records):
                raise VpnError('profile_changed')
            if starts:
                desired = schedule.active(starts, time.time())
                if desired != current:
                    schedule.switch(children[0], len(starts), current, desired)
                    current = desired
                    _output(ok=True, state='switched', current=current+1, delivery='unverified')
                    next_check = time.monotonic() + 1
                elif time.monotonic() >= next_check:
                    # Detect a changed selector or socket owner between shifts too.
                    schedule.verify(children[0], len(starts), current)
                    next_check = time.monotonic() + 1
            time.sleep(.25)
    _output(ok=True, state='closed')


def _parser():
    parser = wg._Parser(prog='proxy-workbench wireguard-port', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, action=wg._Once, help='Data directory with an installed pinned Mihomo')
    parser.add_argument('--conf', required=True, action='append', help='Private .conf file, one per local port')
    parser.add_argument('--port', action='append', type=int, help='One port per file, 0 to choose a free port')
    parser.add_argument('--at', action='append', metavar='HH:MM[:SS]',
                        help='One daily UTC start per profile, in time order, on a single shared port')
    parser.add_argument('--group', action='append', metavar='ID',
                        help='Reuse one stopped, unmetered group per file instead of --port')
    parser.add_argument('--allow', metavar='[HOST=]IP:PORT', required=True, action='append',
                        help='Exact authorized IPv4 TCP service inside all selected profiles')
    parser.add_argument('--seconds', type=int, default=3600, help='Lifetime of the local ports (1-86400)')
    parser.add_argument('--confirm', action=wg._Once, help='Review token for the exact selection')
    parser.add_argument('--password-stdin', action='store_true', help='Read a new loopback password from a private pipe')
    return parser


def main(argv=None):
    try:
        _run(_parser().parse_args(argv))
    except (VpnError, wg.WireGuardProfileError) as exc:
        _output(ok=False, code=exc.code)
        return 2
    except (OSError, ValueError, RuntimeError, EOFError):
        _output(ok=False, code='local_runtime_error')
        return 2
    return 0
