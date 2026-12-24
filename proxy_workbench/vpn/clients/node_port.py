"""Check personal encrypted nodes against owned HTTPS services or open a checked local port."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import base64
import errno
from functools import cache, lru_cache
import getpass
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException, RemoteDisconnected
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
from types import SimpleNamespace
import warnings

from . import android_pool, nodes as vpn_nodes
from proxy_workbench.base.held import patiently
from proxy_workbench.base import local_files as corporate_bundle
from ..devices import bundle as device_bundle
from proxy_workbench.proxies.checks import engine as proxytool
from .. import distribution as vpn_distribution
from proxy_workbench.proxies.checks import reputation
from ..wireguard import nm as wireguard_nm, port as wireguard_port, profile as wireguard_profile
from proxy_workbench.reports.doctor_connectivity import _context
from ..exits import VpnError


_REVIEW = re.compile(r'(?:np1|ng1)\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_LOCAL = '127.0.0.1'
_QUIC = ('hysteria2', 'tuic')


def _serve_rows(value):
    if not re.fullmatch(r'[1-8](?:,[1-8]){0,7}', value):
        raise VpnError('invalid_row')
    rows = tuple(map(int, value.split(',')))
    if len(set(rows)) != len(rows):
        raise VpnError('invalid_row')
    return rows[0] if len(rows) == 1 else rows


def _parser():
    parser = wireguard_profile._Parser(prog='proxy-workbench node-port', description=__doc__, allow_abbrev=False)
    add = parser.add_argument
    once = wireguard_profile._Once
    add('--data', required=True, action=once, help='Data directory with an installed pinned Mihomo')
    add('--conf', required=True, action=once, help='Private .conf with up to eight encrypted nodes (links or Clash/Mihomo JSON or YAML proxies) or one approved HTTPS source URL')
    # One destination preserves the order of interleaved files and subscriptions.
    add('--add-conf', dest='additional', action='append', metavar='PATH',
        help='Append a private local .conf for checks, --serve or exports. Repeat for up to eight input rows total')
    add('--target', required=True, action=once, help='One to eight comma-separated HTTPS hostnames you operate, port 443')
    add('--prepare-next', action='store_true',
        help='Check one local file only. Prepare up to two private cores together, keeping HTTPS checks in order')
    add('--resumable', action='store_true', help='Issue a receipt to continue a check or select one passed row')
    add('--checkpoint', action=once, metavar='NAME',
        help='Save signed progress under --data after each service for --resume NAME')
    add('--resume', action=once, metavar='RECEIPT_OR_NAME',
        help='Review unfinished services and rows, or read the results of a completed named check')
    add('--from-check', action=once, metavar='RECEIPT_OR_NAME',
        help='Use a fresh checked_receipt with --serve N, a subscription --tun N or a mixed-source --android-pool')
    add('--serve', metavar='ROWS', action=once,
        help='Serve one checked row, or for one host try TCP nodes in order (2,1) before a single HTTPS check')
    add('--android-pool', action=once, metavar='ROWS',
        help='Recheck each selected Trojan/TLS row in order, e.g. 2,1. Default pool.txt contains plaintext passwords')
    add('--encrypt-android-pool', action='store_true',
        help='With --android-pool, prompt twice for a transfer passphrase and save only encrypted pool.pwb')
    add('--confirm-device-pool', action='store_true',
        help='Approve exporting device VPN credentials without the desktop destination restrictions')
    add('--export-port', metavar='ROW', type=int, action=once, help='Check one node and export a private loopback client profile')
    add('--client', choices=('mihomo', 'sing-box'), action=once, help='External core for --export-port')
    add('--tun', metavar='ROW', type=int, action=once, help='Check one node and export a split TUN for the approved IPv4 addresses')
    add('--route-ip', action=once, help='One public IPv4 per name in --target order, separated by commas')
    add('--platform', choices=('linux','macos','windows'), action=once, help='External client platform for --tun')
    add('--output', action=once, help='New private directory for --android-pool, --export-port, --tun or --fetch-sha256')
    add('--fetch-sha256', action=once, metavar='HEX',
        help='Fetch one owner-hosted HTTPS list, matching the independently approved SHA-256')
    add('--subscription-host', action=once, metavar='HOST',
        help='Use an HTTPS list in memory with --fetch-sha256 and --resumable, --resume, --serve or a checked export')
    add('--add-subscription', dest='additional', action='append', nargs=3, metavar=('PATH', 'HOST', 'SHA256'),
        help='Append a private HTTPS URL .conf, exact hostname and response SHA-256 (up to four subscriptions). '
             'With local files use --resumable, --resume or --from-check with --serve N, --tun N or --android-pool')
    add('--confirm-route', action='store_true', help='Authorize the exact /32 routes in the exported file')
    add('--confirm-credentials', action='store_true', help='Allow private node credentials in the selected subscription or export')
    add('--port', type=int, action=once, help='Required local port for --export-port, optional for --serve')
    add('--seconds', type=int, action=once, help='Lifetime of the checked local port, default 600')
    add('--confirm-owner', action='store_true', help='I control these nodes, all targets and any subscription host and authorize this operation')
    add('--confirm', action=once, help='Five-minute preview approval')
    add('--password-stdin', action='store_true', help='Read a new loopback password from a private pipe for --serve')
    return parser


def _private(path):
    if sys.platform == 'win32':
        from ..wireguard.port_windows import read
        return read(path)
    return wireguard_nm._read(path)


def _collection(conf, add_conf):
    """Pin all ordered inputs, including files that contribute only duplicates."""
    files, manifest, identities = [], [], set()
    key = hashlib.sha256(b'pwb-local-node-files-v1')
    for value in (conf, *add_conf):
        path = corporate_bundle.local_path(value)
        raw, stamp = _private(path)
        # Both private readers start their stamp with device and inode.
        if stamp[:2] in identities:
            raise VpnError('duplicate_node_file')
        identities.add(stamp[:2])
        digest = hashlib.sha256(raw).digest()
        key.update(digest)
        manifest.append((str(path), stamp, digest.hex()))
        files.append(raw)
    return key.digest(), manifest, files


def _source_stamp(path, add_conf):
    if not add_conf:
        return _private(path)[1]
    try:
        return _collection(path, add_conf)[1]
    except (OSError, ValueError):
        raise VpnError('profile_changed') from None


def _with_origins(args, emit):
    """Reconstruct public row locations from the authenticated list, never from receipt fields."""
    def located(row):
        return dict(row, **args.origins[row['row'] - 1])

    def report(**event):
        # An offline subscription preview can show a signed measurement,
        # but source locations are known only after all pinned GETs.
        if event.get('state') == 'subscription_preview':
            return emit(**event)
        for name in ('rows', 'completed'):
            if name in event:
                event[name] = [located(row) for row in event[name]]
        for name in ('selected_check', 'measurement', 'partial'):
            if name in event:
                event[name] = located(event[name])
        emit(**event)

    return report


def _policy(data, selected, target, address, publishers=(), *, parse_rules=None):
    if parse_rules is None:
        deny = proxytool.load_local_denylist(Path(data))
    else:
        # Match Denylist.from_file: read the actual contents at every
        # boundary. Neither size nor mtime can prove rules are unchanged.
        try:
            rules = patiently(lambda: (Path(data) / 'denylist.txt').read_text(encoding='utf-8'))
        except FileNotFoundError:
            rules = ''
        except (OSError, UnicodeError):
            raise VpnError('local_policy') from None
        deny = parse_rules(rules)
    peers = [(n.server, n.port) for _, n in selected] + [(n.sni, n.port) for _, n in selected if n.sni]
    peers.extend((name, 443) for name in vpn_nodes.hostnames(target))
    peers.extend(_publisher(host) for host in publishers)
    if address:
        peers.extend((ip, 443) for ip in address.split(','))
    if deny.error or deny.invalid or any(deny.match(f'https://{host}:{port}') for host, port in peers):
        raise VpnError('local_policy')
    return deny.digest


def _token(raw, scope, issued, nonce, prefix='np1'):
    binding = json.dumps([issued, nonce, scope]).encode()
    mac = hmac.digest(hashlib.sha256(raw).digest(), binding, 'sha256')
    return f'{prefix}.{issued}.{nonce}.{mac.hex()}'


def _approval(args, raw, scope, prefix='np1'):
    now = int(time.time())
    if args.confirm is None:
        issued, nonce = now, secrets.token_hex(16)
    else:
        match = _REVIEW.fullmatch(args.confirm)
        if not match or not 0 <= now - int(match[1]) < 300:
            raise VpnError('review_expired')
        issued, nonce = int(match[1]), match[2]
    token = _token(raw, scope, issued, nonce, prefix)
    if args.confirm is not None and not hmac.compare_digest(token, args.confirm):
        raise VpnError('review_changed')
    return token


def _destination(args):
    if sys.platform == 'win32':
        from ..wireguard.port_windows import _local_paths
        _local_paths(args.data, args.output)
    return device_bundle._destination(args.output)


def _android_details(args):
    encrypted = getattr(args, 'encrypt_android_pool', False)
    return dict(client='android', filename=android_pool.ENCRYPTED_FILENAME if encrypted else android_pool.FILENAME,
                encrypted=encrypted, contains_credentials=True, destination_rules_included=False,
                system_routes_changed=False)


def _android_passphrase():
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('New Android transfer passphrase (16-128 printable characters): ')
            if password != getpass.getpass('Repeat transfer passphrase: '):
                raise VpnError('passphrase_mismatch')
            return password
    except (OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise VpnError('passphrase_unavailable') from None


def _publisher(authority):
    """An explicit nonstandard port is only for a temporary Workbench subscription."""
    name, sep, raw = authority.partition(':')
    vpn_nodes.hostname(name)
    if not sep:
        return name, 443
    if not re.fullmatch(r'[1-9][0-9]{3,4}', raw) or not 1024 <= int(raw) <= 65535:
        raise ValueError
    return name, int(raw)


def _resource(raw, target):
    url = raw.decode('ascii').removesuffix('\n').removesuffix('\r')
    base = 'https://' + target
    resource = url.removeprefix(base)
    if (':' in target and not re.fullmatch(r'/profiles/[A-Za-z0-9_-]{43}', resource)
            or not url.startswith(base) or len(resource) > 1024 or not re.fullmatch(r'(/[a-zA-Z0-9_.~-]+)+', resource)
            or any(part in ('.','..') for part in resource.split('/'))):
        raise VpnError('invalid_subscription')
    return resource


def _download(target, resource, expected, limit=wireguard_profile.MAX_CONF_BYTES):
    from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
    try:
        host, port = _publisher(target)
        if port == 443:
            body = corporate_pac_fetch.download(host, resource, limit)
        else:
            body = corporate_pac_fetch.host_subscription(host, port, resource, limit)
    except corporate_pac_fetch.DownloadError:
        raise VpnError('subscription_failed') from None
    if not hmac.compare_digest(hashlib.sha256(body).hexdigest(), expected):
        raise VpnError('subscription_changed')
    return body


def _fetch(args, emit):
    """Provision a new snapshot without authorizing or starting any of the downloaded nodes."""

    if (args.output is None or any(x is not None for x in (args.serve, args.tun, args.port, args.seconds,
                                                          args.route_ip, args.platform))
            or args.password_stdin or args.confirm_route or not re.fullmatch('[a-f0-9]{64}', args.fetch_sha256)):
        raise VpnError('invalid_subscription')
    try:
        target = args.target
        host, _ = _publisher(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    path = corporate_bundle.local_path(args.conf)
    raw, stamp = _private(path)
    resource = _resource(raw, target)
    output, parent = _destination(args)
    policy = _policy(args.data, [], host, None, (target,))
    token = _approval(args, raw, ['pwb-node-subscription-v1', str(path), stamp, args.fetch_sha256, target,
                                  str(output), parent.st_dev, parent.st_ino, policy])
    if args.confirm is None:
        emit(ok=True, state='preview', target=target, requests=1, credentials=True, direct=True, confirm=token)
        return 0
    if not args.confirm_owner or not args.confirm_credentials:
        raise VpnError('confirmation_required')
    body = _download(target, resource, args.fetch_sha256)
    nodes = vpn_nodes.parse(body)

    def recheck():
        if _private(path)[1] != stamp or _policy(args.data, list(enumerate(nodes)), host, None, (target,)) != policy:
            raise VpnError('review_changed')

    device_bundle._publish(output, parent, {'nodes.conf':body}, recheck)
    emit(ok=True, state='saved', count=len(nodes), connections_to_nodes=0)
    return 0


def _ordered_nodes(rows, nodes, names):
    if max(rows) > len(nodes):
        raise VpnError('invalid_row')
    if len(names) != 1:
        raise VpnError('single_target_required')
    selected = [(i, nodes[i - 1]) for i in rows]
    if any(node.kind in _QUIC for _, node in selected[:-1]):
        raise VpnError('quic_last_required')
    return selected


def _check_lifetime(args):
    if ((args.port is not None and not 1024 <= args.port <= 65535)
            or (args.seconds is not None and not 1 <= args.seconds <= 86400)):
        raise VpnError('invalid_ports_or_lifetime')


def _sources(args):
    """Each ordered entry is a private path and, for subscriptions, its explicit host and pin."""
    primary = (args.conf, getattr(args, 'subscription_host', None), args.fetch_sha256)
    if hasattr(args, 'additional'):
        extra = args.additional or ()
    else:
        # Older Desktop requests supply one kind of additional source.
        extra = getattr(args, 'add_conf', None) or getattr(args, 'add_subscription', None) or ()
    if len(extra) >= vpn_nodes.MAX_NODES or (extra and primary[1] is None and primary[2] is not None):
        raise VpnError('invalid_node_sources')
    sources = [primary]
    for item in extra:
        sources.append((item, None, None) if isinstance(item, str) else tuple(item))
    subscriptions = sum(host is not None for _, host, _ in sources)
    if subscriptions > 4:
        raise VpnError('invalid_node_sources')
    if args.tun is not None and bool(subscriptions) != (args.from_check is not None):
        raise VpnError('invalid_tun_selection')
    if getattr(args, 'android_pool', None) is not None and (subscriptions or args.from_check is not None):
        if not 0 < subscriptions < len(sources) or args.from_check is None:
            raise VpnError('invalid_android_selection')
    if 0 < subscriptions < len(sources):
        if not getattr(args, 'resumable', False) and args.resume is None and args.from_check is None:
            raise VpnError('full_check_required')
        if args.serve is not None and (args.from_check is None or type(args.serve) is not int):
            raise VpnError('single_checked_row_required')
    return sources


def _tun_addresses(args, names):
    desktop = hasattr(args, 'panel_source')
    if (args.serve is not None or args.platform not in ('linux', 'macos', 'windows')
            or not args.route_ip or desktop and (not args.panel_source or args.output is not None)
            or not desktop and not args.output):
        raise VpnError('invalid_tun_selection')
    try:
        return vpn_nodes.route_addresses(args.route_ip, names)
    except ValueError:
        raise VpnError('invalid_destination') from None


def _tun_preview(args, addresses):
    return dict(route=','.join(ip + '/32' for ip in addresses), platform=args.platform,
                contains_credentials=True, system_routes_changed=False)


def _subscription(args, sources, emit, cancelled):
    """Review pinned lists in memory, then re-fetch them under separate node consent."""
    from .node_port_resume import Continuation

    serving = args.serve is not None
    android = getattr(args, 'android_pool', None)
    tun = args.tun is not None
    review = args.confirm is None or args.confirm.startswith('ng1.')
    extra_files = tuple(path for path, _, _ in sources[1:])
    remote = [(host, digest) for _, host, digest in sources if host is not None]
    publishers, digests = zip(*remote, strict=True)
    mixed = len(remote) != len(sources)
    if ((args.output is not None and android is None and not tun)
            or any(not re.fullmatch('[a-f0-9]{64}', digest or '') for digest in digests)
            or args.password_stdin and (review or not serving)
            or args.confirm_route and (not tun or review)
            or not tun and (args.route_ip is not None or args.platform is not None)
            or not serving and (args.port is not None or args.seconds is not None)):
        raise VpnError('invalid_subscription')
    _check_lifetime(args)
    try:
        target = args.target
        names = vpn_nodes.hostnames(target)
        for host in publishers:
            _publisher(host)
    except ValueError:
        raise VpnError('invalid_target') from None
    if tun:
        addresses = _tun_addresses(args, names)
    path = corporate_bundle.local_path(args.conf)
    if extra_files:
        raw, stamp, files = _collection(path, extra_files)
    else:
        raw, stamp = _private(path)
        files = [raw]
    locations = {}
    local_nodes = []
    budget = wireguard_profile.MAX_CONF_BYTES
    # Validate every local list, including those after the last URL, before
    # granting any GET a share of the remaining byte and row budgets.
    for index, ((_, host, _), file) in enumerate(zip(sources, files, strict=True)):
        if host is None:
            budget -= len(file)
            local_nodes.extend(vpn_nodes.parse(file))
        else:
            if mixed and index == 0 and not file.startswith(b'https://'):
                raise VpnError('invalid_node_sources')
            locations[index] = (host, _resource(file, host))
    if len(set(locations.values())) != len(locations):
        raise VpnError('invalid_subscription')
    if budget < len(remote) or len(local_nodes) + len(remote) > vpn_nodes.MAX_NODES:
        raise VpnError('invalid_node_list')
    pin = vpn_distribution.resolve_pinned(Path(args.data))
    policy = _policy(args.data, list(enumerate(local_nodes)), target, args.route_ip, publishers)
    # Preserve existing one-source receipts. A set binds ordered URL file
    # identities and contents, publishers and the matching response pins.
    if mixed:
        binding = ('mixed-v1', [(host, digest) for _, host, digest in sources])
    else:
        binding = (publishers, digests) if extra_files else (args.subscription_host, args.fetch_sha256)
    source = ['subscription-v1', str(pin[0]), pin[1], pin[2], str(path), stamp, *binding, target, policy]
    selecting = getattr(args, 'from_check', None) is not None
    if serving and not selecting:
        if len(names) != 1:
            raise VpnError('single_target_required')
        source.extend(['serve-v1', args.serve, args.port, args.seconds])
    export = None
    if android is not None or tun:
        # Continuation authenticates a checked receipt for one row. Check the
        # remaining choices against the same signed measurements before any GET.
        order = (args.tun,) if tun else android_pool.numbers(android)
        selection = SimpleNamespace(target=target, data=args.data, from_check=args.from_check, serve=order[0])
        series = Continuation(selection, raw, source)
        for row in order[1:]:
            series.require_passed(row)
        if not hasattr(args, 'panel_source'):
            export = _destination(args)
    else:
        series = Continuation(args, raw, source)
    scope = [series.scope, series.receipt]
    if tun:
        scope.extend(['split-tun-v1', args.tun, args.route_ip, args.platform,
                      [str(export[0]), export[1].st_dev, export[1].st_ino] if export else 'desktop'])
    elif android is not None:
        if export:
            output, parent = export
            scope.extend(['android-device-pool-v1', android, str(output), parent.st_dev, parent.st_ino])
        else:
            scope.extend(['android-device-pool-v1', android, 'desktop'])
        if args.encrypt_android_pool:
            scope.append('encrypted-v1')
    elif selecting:
        # The receipt covers the original full check. Both new approvals
        # must additionally cover the exact port action.
        scope.extend(['serve-checked-v1', args.serve, args.port, args.seconds])
    if getattr(args, 'verify_port', False):
        scope.append('verify-application-port-v1')
    token = (_approval(args, raw, ['fetch', scope], 'ng1') if review
             else _approval(args, raw, ['check', scope]))
    series.bind(token, expected=getattr(args, 'panel_saved', None))
    details = dict(core=pin[2], target=target, direct=True, credentials=True, expires_at=series.issued + 300)
    if extra_files:
        details.update(subscription_hosts=list(publishers))
    else:
        details.update(subscription_host=args.subscription_host)
    if mixed:
        details['sources'] = [
            dict(source=i, kind='file') if host is None else dict(source=i, kind='subscription', host=host)
            for i, (_, host, _) in enumerate(sources, 1)]
    if android is not None:
        details.update(pool_rows=list(order), **_android_details(args))
    if tun:
        details.update(selected_check=series.selected_check, **_tun_preview(args, addresses))
    if serving:
        order = args.serve if isinstance(args.serve, tuple) else (args.serve,)
        details.update(serve_rows=list(order), host=_LOCAL, port=args.port or 0, seconds=args.seconds or 600,
                       protocols=['http-connect', 'socks5'])
        if selecting:
            details.update(selection='checked_row', selected_check=series.selected_check)
    if args.confirm is None:
        if hasattr(args, 'panel_source'):
            args.panel_source = (str(path), stamp)
        emit(ok=True, state='subscription_preview', requests=len(locations), connections_to_nodes=0,
             confirm=token, **details)
        return None
    if (not args.confirm_owner or not args.confirm_credentials
            or tun and not review and not args.confirm_route
            or android is not None and not review and not args.confirm_device_pool):
        raise VpnError('confirmation_required')

    def current(selected):
        if cancelled():
            raise VpnError('interrupted')
        series.check()
        changed = (_source_stamp(path, extra_files) != stamp if extra_files
                   else _private(path) != (raw, stamp))
        if changed or _policy(args.data, selected, target, args.route_ip, publishers) != policy:
            raise VpnError('profile_changed')

    def responses():
        remaining = budget
        for index, file in enumerate(files):
            if index not in locations:
                yield file
                continue
            current([])
            if remaining <= 0:
                raise VpnError('invalid_node_list')
            host, resource = locations[index]
            digest = sources[index][2]
            body = _download(host, resource, digest, remaining)
            remaining -= len(body)
            if remaining < 0:
                raise VpnError('invalid_node_list')
            yield body

    current([])
    # Mixed continuations and split exports spend the receipt at the first
    # new probe. Each GET approval is still single-use before any traffic.
    series.claim(value=token if review or ((mixed or tun) and series.receipt) else None)
    if extra_files:
        nodes, args.origins = vpn_nodes.combine(responses())
    else:
        nodes = vpn_nodes.parse(next(responses()))
    series.load_nodes(nodes)
    if android is not None:
        selected = android_pool.select(android, nodes)
    elif selecting:
        row = series.selected_check['row']
        selected = [(row, nodes[row - 1])]
        if tun and selected[0][1].server in addresses:
            raise VpnError('route_conflict')
    else:
        selected = _ordered_nodes(order, nodes, names) if serving else list(enumerate(nodes, 1))
    current(list(enumerate(nodes, 1)) if extra_files else selected)
    if serving and isinstance(args.serve, tuple):
        details.update(selection='first_reachable',
                       max_tcp_checks=sum(node.kind not in _QUIC for _, node in selected))
    pending = selected[len(series.previous):]
    if review:
        if getattr(args, 'panel_restore', False):
            args.series = series
        if series.restore_complete:
            emit(**series.restored(), target=target, core=pin[2], direct_gets=len(locations))
            return None
        # Keep the first preview's clock. A GET approval must never start a node.
        _, issued, nonce, _ = token.split('.')
        confirm = _token(raw, ['check', scope], int(issued), nonce)
        requests = len(names) if serving else len(pending) * len(names) - len(series.prefix)
        emit(ok=True, state='preview', requests=requests, **series.preview(),
             direct_gets=len(locations),
             completed=series.previous, rows=[dict(row=i, protocol=n.kind) for i, n in pending],
             confirm=confirm, **details)
        return None
    args.series = series
    return path, stamp, pin, pending, token, export, policy, nodes


def _review(args, *, claimed=None):
    try:
        target = args.target
        names = vpn_nodes.hostnames(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    client_row = getattr(args, 'export_port', None)
    android = getattr(args, 'android_pool', None)
    if args.serve is None and client_row is None and (args.port is not None or args.seconds is not None or args.password_stdin):
        raise VpnError('serve_required')
    _check_lifetime(args)
    if getattr(args, 'add_conf', None):
        raw, stamp, files = _collection(args.conf, args.add_conf)
        path = Path(stamp[0][0])
        nodes, args.origins = vpn_nodes.combine(files)
    else:
        path = corporate_bundle.local_path(args.conf)
        raw, stamp = _private(path)
        nodes = vpn_nodes.parse(raw)
    if args.tun is not None:
        addresses = _tun_addresses(args, names)
    elif client_row is None and android is None and (any(x is not None for x in (args.platform, args.output, args.route_ip))
                                 or args.confirm_route or args.confirm_credentials):
        raise VpnError('tun_required')
    row = args.tun if args.tun is not None else args.serve
    if client_row is not None:
        row = client_row
    if android is not None:
        selected = android_pool.select(android, nodes)
    elif isinstance(row, tuple):
        selected = _ordered_nodes(row, nodes, names)
    else:
        if row is not None and not 1 <= row <= len(nodes):
            raise VpnError('invalid_row')
        selected = list(enumerate(nodes, 1)) if row is None else [(row, nodes[row - 1])]
    core = vpn_distribution.resolve_pinned(Path(args.data))
    binary, digest, version = core
    policy = _policy(args.data, selected, target, args.route_ip)
    export = _destination(args) if client_row is not None or android is not None and args.output else None
    if args.tun is not None:
        if selected[0][1].server in addresses:
            raise VpnError('route_conflict')
        # The Desktop can only return one profile to the initiating request.
        # Its reviewed batch supplies the source. It never accepts a file destination.
        if not hasattr(args, 'panel_source'):
            export = _destination(args)
    # Both interfaces derive the prefix from verified results, never a user offset.
    series = claimed
    if claimed:
        # Revalidate a Desktop export after its one-use claim. The original
        # approval below still binds the source, selection and destination.
        claimed.check()
    elif (getattr(args, 'resumable', False) or getattr(args, 'resume', None) is not None
          or getattr(args, 'from_check', None) is not None or getattr(args, 'panel_export', None)):
        from .node_port_resume import Continuation
        source = [str(binary), version, digest, str(path), stamp, target, policy]
        if getattr(args, 'panel_export', None):
            # A named local TUN or Android export shares the port's single
            # claim and must authenticate every choice before the first HEAD.
            choice = SimpleNamespace(target=target, data=args.data, from_check=args.panel_export, serve=selected[0][0])
            series = Continuation(choice, raw, source, nodes)
            for number, _ in selected[1:]:
                series.require_passed(number)
        else:
            series = Continuation(args, raw, source, nodes)
        args.series = series
        args.resume_after = len(series.previous)
    after = getattr(args, 'resume_after', 0)
    if after:
        restoring = series and series.restore_complete
        if row is not None or after > len(selected) or (after == len(selected) and not restoring):
            raise VpnError('stale_review')
        selected = selected[after:]
    if hasattr(args, 'panel_source'):
        source = (str(path), stamp, hashlib.sha256(raw).digest(), target, (str(binary), digest, version), policy)
        if args.panel_source is not None and source != args.panel_source:
            raise VpnError('review_changed')
        args.panel_source = source
    scope = ['pwb-personal-node-v1', str(binary), version, digest, str(path), stamp,
             target, after, args.serve, args.port, args.seconds, args.tun, args.route_ip, args.platform,
             [str(export[0]), export[1].st_dev, export[1].st_ino] if export else None, policy]
    if android is not None:
        scope.extend(['android-device-pool-v1', android, 'file' if export else 'desktop'])
        if getattr(args, 'encrypt_android_pool', False):
            scope.append('encrypted-v1')
    if client_row is not None:
        scope.extend(['export-port', client_row, args.client])
    if series:
        scope.extend([series.scope, series.receipt])
    if getattr(args, 'verify_port', False):
        scope.append('verify-application-port-v1')
    if getattr(args, 'prepare_next', False):
        scope.append('prepare-next-v1')
    token = _approval(args, raw, scope)
    if series and not claimed:
        series.bind(token, expected=getattr(args, 'panel_saved', None))
    return path, stamp, core, selected, token, export, policy, nodes


@contextmanager
def _reserve(number):
    with socket.socket() as reservation:
        try:
            reservation.bind((_LOCAL, number or 0))
        except OSError:
            raise VpnError('port_unavailable') from None
        yield reservation


@contextmanager
def _listener(runtime, core, node, target, number, password, address):
    with _reserve(number) as reservation:
        port = reservation.getsockname()[1]
        config = vpn_nodes.render(node, target, port, password, address=address)
        options = dict(password=password) if sys.platform == 'win32' else {}
        # Retain the reservation across validation and guard startup. The
        # runtime releases it just before handing the profile to the core.
        with runtime.start(core, port, config, reservation, **options) as member:
            yield member, port


def _first_reachable(selected, rows, current):
    """Choose before CONNECT. An ambiguous failure inside a tunnel must never trigger another attempt."""
    for index, node in selected:
        current()
        if node.kind in _QUIC:
            # Only the last candidate may use QUIC. The TLS probe decides its fate.
            return [(index, node)]
        with socket.socket() as sock:
            sock.settimeout(3)
            try:
                # Empty TCP handshake to an approved literal IPv4 only. No credentials or target bytes.
                sock.connect((node.server, node.port))
            except (ConnectionRefusedError, TimeoutError):
                pass
            except OSError as exc:
                if exc.errno not in (errno.EHOSTUNREACH, errno.ENETUNREACH):
                    raise
            else:
                return [(index, node)]
        rows.append(dict(row=index, protocol=node.kind, result='node_unavailable'))
    current()
    return []


class _ProbeConnection(HTTPConnection):
    # connect() opens the loopback socket and then performs CONNECT. Keep
    # http.client's wire protocol and never parse an exception's reason text.
    stage = 'open'

    def _tunnel(self):
        self.stage = 'connect'
        return super()._tunnel()


def _probe(target, port, password, tls_context, address=None):
    """One CONNECT, one TLS session, no retries, redirects or direct fallback."""
    started = time.monotonic()
    conn = _ProbeConnection(_LOCAL, port, timeout=8)
    token = base64.b64encode(('workbench:' + password).encode('ascii')).decode('ascii')
    conn.set_tunnel(address or target, 443, headers={'Proxy-Authorization':'Basic ' + token})
    try:
        conn.connect()
        conn.auto_open = False
        conn.stage = 'tls_setup'
        context = tls_context()
        conn.stage = 'tls'
        conn.sock = context.wrap_socket(conn.sock, server_hostname=target)
        conn.stage = 'send_head'
        conn.request('HEAD', '/', headers={'Host':target, 'Accept-Encoding':'identity', 'Connection':'close'})
        conn.stage = 'read_http'
        with conn.getresponse() as response:
            status = response.status
    except TimeoutError:
        return dict(result='timeout', stage=conn.stage)
    except (OSError, HTTPException) as exc:
        failure = dict(result='path_unconfirmed', stage=conn.stage)
        if conn.stage == 'tls' and isinstance(exc, ssl.SSLCertVerificationError):
            failure['reason'] = 'certificate_unverified'
        elif conn.stage == 'read_http':
            if isinstance(exc, (RemoteDisconnected, ConnectionResetError, ssl.SSLEOFError)):
                failure['reason'] = 'connection_closed'
            elif isinstance(exc, HTTPException):
                failure['reason'] = 'invalid_http'
        return failure
    finally:
        conn.close()
    elapsed = round((time.monotonic() - started) * 1000)
    if type(status) is not int or not 100 <= status <= 599:
        # http.client accepts codes up to 999. Still stop the series, but
        # never present an invalid code as a verified HTTP service status.
        return dict(result='target_refused', stage='read_http', reason='invalid_http', elapsed_ms=elapsed)
    result = 'passed' if 200 <= status < 300 else 'target_refused'
    return dict(result=result, stage='response', http_status=status, elapsed_ms=elapsed)


def _interrupted_check(args, code):
    return (code in ('interrupted', 'core_stopped', 'core_start_failed', 'core_timeout')
            or getattr(args, 'prepare_next', False) and code == 'listener_unverified')


def _execute(args, *, emit=wireguard_port._output, cancelled=None, password=None):
    if sys.platform == 'win32':
        from ..wireguard import port_windows as runtime
        try:
            names = vpn_nodes.hostnames(args.target)
        except ValueError:
            raise VpnError('invalid_target') from None
        options = SimpleNamespace(conf=[args.conf], data=args.data, allow=names, group=None, at=None)
        platform = runtime.supported(options) if len(names) == 1 else runtime.supported(
            options, node_services=True)
    elif sys.platform in ('darwin', 'linux'):
        from ..wireguard import port_runtime as runtime
        if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        platform = nullcontext()
    else:
        raise VpnError('unsupported_platform')
    with platform:
        sources = _sources(args)
        if getattr(args, 'prepare_next', False) and (
                len(sources) != 1 or sources[0][1:] != (None, None)
                or any(getattr(args, field, None) is not None for field in
                       ('serve', 'tun', 'export_port', 'android_pool', 'from_check'))):
            raise VpnError('invalid_arguments')
        if len(sources) > 1:
            if sys.platform == 'win32':
                for value, _, _ in sources[1:]:
                    runtime._local_paths(args.data, value)
            emit = _with_origins(args, emit)
        if args.fetch_sha256 is not None and getattr(args, 'subscription_host', None) is None:
            return _fetch(args, emit)
        if cancelled is not None:
            has_lists = any(host is not None for _, host, _ in sources)
            reviewing_list = has_lists and (args.confirm or '').startswith('ng1.')
            if cancelled() or (args.serve and args.confirm and not password and not reviewing_list):
                raise VpnError('interrupted')
            rows = []
            try:
                return _run(args, runtime, emit, cancelled, password, rows, sources)
            except VpnError as exc:
                series = getattr(args, 'series', None)
                if (series and (rows or series.partial) and not args.serve and not args.tun
                        and getattr(args, 'android_pool', None) is None
                        and _interrupted_check(args, exc.code)):
                    emit(state='interrupted', **series.report(rows))
                raise
        with wireguard_port._signals() as stop:
            rows = []
            try:
                return _run(args, runtime, emit, lambda: bool(stop), None, rows, sources)
            except VpnError as exc:
                series = getattr(args, 'series', None)
                if getattr(args, 'prepare_next', False) and rows and exc.code == 'cleanup_unconfirmed':
                    # Preserve known outcomes, especially a refusal, but do
                    # not offer a continuation after uncertain shutdown.
                    emit(ok=False, code=exc.code, rows=rows)
                    return 2
                if (not (rows or series and series.partial) or args.serve or args.tun or args.export_port
                        or args.android_pool or not _interrupted_check(args, exc.code)):
                    raise
                emit(ok=False, state='interrupted', code=exc.code, rows=rows,
                     **(series.report(rows) if series else {}))
                return 2


def _run(args, runtime, emit, cancelled, supplied, rows, sources):
    from ..wireguard.port_runtime import launcher_alive
    publishers = tuple(host for _, host, _ in sources if host is not None)
    extra_files = tuple(path for path, _, _ in sources[1:])
    if publishers:
        still_running = launcher_alive()
        review = _subscription(args, sources, emit, lambda: cancelled() or not still_running())
    else:
        args.add_conf = extra_files
        review = _review(args)
    if review is None:
        return 0
    path, stamp, pin, selected, token, export, policy, nodes = review
    series = getattr(args, 'series', None)
    exporting_port = getattr(args, 'export_port', None) is not None
    android = getattr(args, 'android_pool', None)
    seconds = (args.seconds or 600) if args.serve else 0
    ordered = isinstance(args.serve, tuple)
    port_info = dict(selection='first_reachable', protocols=['http-connect', 'socks5']) if ordered else {}
    selecting = bool(args.serve) and series is not None and series.selected_check is not None
    if selecting:
        port_info = dict(selection='checked_row', protocols=['http-connect', 'socks5'])
    names = vpn_nodes.hostnames(args.target)
    addresses = vpn_nodes.route_addresses(args.route_ip, names) if args.route_ip else (None,) * len(names)
    prepare_next = getattr(args, 'prepare_next', False)
    if args.confirm is None:
        if args.password_stdin:
            raise VpnError('review_required')
        if series and series.restore_complete:
            emit(**series.restored(), target=args.target, core=pin[2])
            return 0
        requests = 1 if ordered else len(selected) * len(names) - (len(series.prefix) if series else 0)
        emit(ok=True, state='preview', core=pin[2], target=args.target, requests=requests,
             **(dict(prepare_next=True) if prepare_next else {}),
             **(series.preview() if series else {}),
             rows=[dict(row=i, protocol=n.kind) for i, n in selected],
             port=args.port or 0, seconds=seconds, confirm=token, **port_info,
             **(dict(host=_LOCAL, max_tcp_checks=sum(n.kind not in _QUIC for _, n in selected))
                if ordered else {}),
             **(dict(host=_LOCAL, selected_check=series.selected_check) if selecting else {}),
             **(dict(completed=series.previous, expires_at=series.issued + 300) if series else {}),
             **(_android_details(args) if android is not None else {}),
             **(dict(client=args.client, host=_LOCAL, contains_credentials=True, system_routes_changed=False)
                if exporting_port else {}),
             **(_tun_preview(args, addresses) if args.tun is not None else {}))
        return 0
    if (not args.confirm_owner or (args.tun is not None and not (args.confirm_route and args.confirm_credentials))
            or (android is not None and not (args.confirm_credentials and args.confirm_device_pool))
            or (exporting_port and not args.confirm_credentials)):
        raise VpnError('confirmation_required')
    secret = (supplied or wireguard_port._password(args.password_stdin)) if args.serve else None
    if android is not None:
        # Prepare the exact reviewed rows in memory before starting a node.
        # A failed encryption must never fall back to publishing the TXT.
        pool_details = _android_details(args)
        pool_profile = android_pool.render(android, nodes)
        if pool_details['encrypted']:
            pool_profile = android_pool.encrypt(pool_profile, supplied if export is None else _android_passphrase())
    if not 0 <= int(time.time()) - int(token.split('.')[1]) < 300:
        raise VpnError('review_expired')
    # Load trusted roots once per approved run, only after the first CONNECT.
    # Each row still gets a new connection and a verified TLS handshake.
    tls_context = cache(_context)
    if not publishers:
        still_running = launcher_alive()

    @lru_cache(maxsize=1)
    def parse_rules(text):
        # One parsed copy per execution, never shared across approvals.
        return reputation.Denylist.from_text(text, normalizer=proxytool.normalize_custom)

    def verify_inputs(*, listening=False):
        if series:
            # The five-minute approval window bounds opening the port. The
            # approved port lifetime and network binding govern it once open.
            if listening:
                series.check_network()
            else:
                series.check()
        current_stamp = _source_stamp(path, extra_files)
        if (current_stamp != stamp
                or _policy(args.data, selected, args.target, args.route_ip, publishers, parse_rules=parse_rules) != policy):
            raise VpnError('profile_changed')

    def stopped():
        return cancelled() or not still_running()

    def current(*, listening=False):
        if stopped():
            raise VpnError('interrupted')
        verify_inputs(listening=listening)

    # A graceful stop may arrive while HEAD is in flight. Verify the result
    # against the same inputs before saving, even if cancellation is pending.
    checking = series and not args.serve and args.tun is None and android is None
    saving = checking and series.checkpoint

    def hold(child, port):
        wall = time.time() + seconds
        end = time.monotonic() + seconds
        emit(ok=True, state='listening', host=_LOCAL, ports=[port],
             username='workbench', seconds=seconds, rows=rows, **port_info,
             **(dict(active_row=rows[-1]['row'], skipped=len(selected) - len(rows)) if ordered or selecting else {}))
        next_review = 0.
        while not cancelled() and time.monotonic() < end and time.time() < wall:
            if child.poll() is not None:
                raise VpnError('core_stopped')
            if time.monotonic() >= next_review:
                current(listening=True)
                next_review = time.monotonic() + 1
            time.sleep(.25)

    current()
    verify_port = getattr(args, 'verify_port', False)
    reserve_port = ordered or selecting or verify_port or bool(publishers and extra_files and secret)
    preflight = bool(secret) and (len(names) > 1 or reserve_port)

    @contextmanager
    def open_one(tool, node):
        password = secret if secret and not preflight else secrets.token_urlsafe(32)
        listen_port = args.port if args.serve and not preflight else None
        with _listener(runtime, tool, node, args.target, listen_port, password, args.route_ip) as (child, port):
            yield child, port, password

    from .node_port_pipeline import prepare_listeners
    with (runtime.verified_core(*pin) as core,
          (_reserve(args.port) if reserve_port else nullcontext()) as reserved,
          (prepare_listeners(runtime, pin, core, selected, open_one, stopped)
           if prepare_next and len(selected) > 1 else nullcontext()) as prepared):
        attempts = _first_reachable(selected, rows, current) if ordered else selected
        for position, (index, node) in enumerate(attempts):
            current()
            with (prepared(position) if prepared else open_one(core, node)) as (child, port, password):
                current()
                if series and not rows:
                    if not publishers:
                        series.claim()
                        if getattr(args, 'panel_export', None):
                            emit(state='claimed')
                    current()
                    rows.extend(series.previous)
                    if publishers and series.receipt and (len(publishers) < len(sources) or args.tun is not None):
                        series.claim()
                        if hasattr(args, 'panel_source'):
                            emit(state='claimed')
                # A verified prefix belongs only to the first pending row.
                # Port and export actions always start with an empty prefix.
                checks = []
                if series and series.partial:
                    if series.partial['row'] != index or secret or android is not None:
                        raise VpnError('resume_changed')
                    checks.extend(series.prefix)
                offset = len(checks)
                for name, address in zip(names[offset:], addresses[offset:], strict=True):
                    if checks:
                        current()
                        if child.poll() is not None:
                            raise VpnError('core_stopped')
                    if saving:
                        series.before_probe()
                        current()
                    if prepare_next and stopped():
                        raise VpnError('interrupted')
                    checks.append(_probe(name, port, password, tls_context, address))
                    if checks[-1]['result'] != 'passed':
                        break
                    if checking and len(checks) < len(names):
                        series.save_prefix(index, checks)
                        if saving:
                            verify_inputs()
                            series.save_progress(rows)
                if series:
                    series.partial = None
                if len(names) == 1:
                    measurement = checks[0]
                else:
                    from .node_port_resume import summarize
                    measurement = summarize(checks)
                # Record the completed attempt before testing liveness. A core
                # exit after HEAD must never turn a refusal into a retry.
                rows.append(dict(row=index, protocol=node.kind, **measurement))
                if saving and measurement['result'] != 'target_refused':
                    verify_inputs()
                    series.save_progress(rows)
                if hasattr(args, 'panel_source'):
                    emit(state='progress', measurement=rows[-1])
                if child.poll() is not None:
                    raise VpnError('core_stopped')
                current()
                if measurement['result'] == 'target_refused':
                    break
                if secret and measurement['result'] == 'passed' and not preflight:
                    hold(child, port)
            if preflight and measurement['result'] == 'passed':
                # Keep the application password and port separate from the private probe.
                current()
                number = args.port
                if reserved is not None:
                    number = reserved.getsockname()[1]
                    reserved.close()
                with _listener(runtime, core, node, args.target, number, secret, None) as (child, port):
                    current()
                    if verify_port:
                        # The approved final check uses the application's own
                        # listener and credentials. Do not hand out either on
                        # a failure, cancellation or change during the request.
                        if child.poll() is not None:
                            raise VpnError('core_stopped')
                        check = _probe(names[0], port, secret, tls_context)
                        current()
                        if child.poll() is not None:
                            raise VpnError('core_stopped')
                        if check['result'] != 'passed':
                            emit(ok=False, state='checked', rows=rows, skipped=0, port_check=check)
                            return 1
                        port_info['port_check'] = check
                    hold(child, port)
    if checking:
        # Listener shutdown can outlast the remaining approval window.
        current()
    total = series.total if checking else len(selected)
    success = (rows[-1]['result'] == 'passed' if ordered else
               len(rows) == total and all(row['result'] == 'passed' for row in rows))

    def recheck():
        # Bind the final handoff to every input file, the pinned core,
        # destination, policy and ordered selection approved before probing.
        current()
        if publishers:
            # Both GET rounds checked the exact response hashes. Revalidate
            # the approved local inputs and core without an unapproved third GET.
            expected = ([(args.tun, nodes[args.tun - 1])] if args.tun is not None
                        else android_pool.select(android, nodes))
            if vpn_distribution.resolve_pinned(Path(args.data)) != pin or expected != selected:
                raise VpnError('review_changed')
        elif _review(args, claimed=series)[3] != selected:
            raise VpnError('review_changed')
        current()

    if android is not None and success:
        current()
        if export is None:
            recheck()
            return pool_profile
        device_bundle._publish(*export, {pool_details['filename']: pool_profile.to_bytes()}, recheck)
        emit(ok=True, state='exported', rows=rows, **pool_details)
        return 0
    if exporting_port and success:
        current()
        profile = vpn_nodes.client_profile(selected[0][1], args.target, args.port, args.client,
                                           secrets.token_urlsafe(32))
        filename = 'personal-node.json' if args.client == 'sing-box' else 'personal-node.yaml'
        device_bundle._publish(*export, {filename: profile.to_bytes()}, recheck)
        emit(ok=True, state='exported', rows=rows, client=args.client, filename=filename,
             host=_LOCAL, port=args.port, username='workbench', system_routes_changed=False)
        return 0
    if args.tun is not None and success:
        current()
        profile = vpn_nodes.render(selected[0][1], args.target, None, None, address=args.route_ip,
                                   platform=args.platform)
        if export is None:
            recheck()
            return profile
        device_bundle._publish(*export, {'personal-node.yaml':profile.to_bytes()}, recheck)
        emit(ok=True, state='exported', rows=rows, platform=args.platform, system_routes_changed=False)
        return 0
    if secret and success:
        emit(ok=True, state='closed')
    else:
        emit(ok=success, state='checked', rows=rows, skipped=total - len(rows),
             **(series.report(rows) if checking else {}))
    return 0 if success else 1


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.serve is not None:
            args.serve = _serve_rows(args.serve)
        if args.checkpoint is not None:
            from .node_port_resume import CHECKPOINT_NAME
            if args.resumable or not CHECKPOINT_NAME.fullmatch(args.checkpoint):
                raise VpnError('invalid_arguments')
            args.resumable = True
        continuing = args.resumable or args.resume is not None
        # Only a preview (possibly including an approved list download)
        # can restore finished rows. Never accept a node execution token.
        args.restore_completed = args.resume is not None and (args.confirm is None or args.confirm.startswith('ng1.'))
        if (args.from_check is not None and args.android_pool is None and args.tun is None
                and (continuing or type(args.serve) is not int or args.output is not None)):
            raise VpnError('single_checked_row_required')
        if args.android_pool is not None:
            if (not args.output or continuing or args.confirm_route or args.password_stdin
                    or (args.subscription_host is None and args.fetch_sha256 is not None)
                    or any(x is not None for x in (args.serve, args.seconds, args.port, args.tun,
                                                   args.route_ip, args.platform, args.export_port, args.client))):
                raise VpnError('invalid_android_selection')
        elif args.confirm_device_pool or args.encrypt_android_pool:
            raise VpnError('invalid_android_selection')
        if args.export_port is not None or args.client is not None:
            if (args.export_port is None or not args.client or not args.output or args.port is None
                    or continuing or args.confirm_route or args.password_stdin
                    or any(x is not None for x in (args.serve, args.seconds, args.tun, args.route_ip,
                                                   args.platform, args.fetch_sha256, args.subscription_host))):
                raise VpnError('invalid_client_selection')
        if (args.subscription_host is not None and not continuing and args.serve is None
                and args.android_pool is None and args.tun is None):
            raise VpnError('full_check_required')
        if continuing and ((args.resumable and args.resume is not None) or args.serve is not None
                           or args.tun is not None
                           or (args.fetch_sha256 is not None and args.subscription_host is None)):
            raise VpnError('full_check_required')
        return _execute(args)
    except (VpnError, wireguard_profile.WireGuardProfileError) as exc:
        wireguard_port._output(ok=False, code=exc.code)
    except (OSError, ValueError, RuntimeError, EOFError, subprocess.SubprocessError):
        wireguard_port._output(ok=False, code='local_runtime_error')
    return 2
