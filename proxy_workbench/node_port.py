"""Check personal encrypted nodes against owned HTTPS services or open a checked local port."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import base64
from functools import cache
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

from . import android_pool, corporate_bundle, device_bundle, proxytool, vpn_distribution, vpn_nodes
from . import wireguard_nm, wireguard_port, wireguard_profile
from .doctor_connectivity import _context
from .vpn_exits import VpnError


_REVIEW = re.compile(r'(?:np1|ng1)\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_LOCAL = '127.0.0.1'


def _parser():
    parser = wireguard_profile._Parser(prog='proxy-workbench node-port', description=__doc__, allow_abbrev=False)
    add = parser.add_argument
    once = wireguard_profile._Once
    add('--data', required=True, action=once, help='Data directory with an installed pinned Mihomo')
    add('--conf', required=True, action=once, help='Private .conf with up to eight encrypted nodes (links or Clash/Mihomo JSON proxies) or one approved HTTPS source URL')
    add('--target', required=True, action=once, help='One to eight comma-separated HTTPS hostnames you operate, port 443')
    add('--resumable', action='store_true', help='Enable one-use continuation for an interrupted full check')
    add('--resume', action=once, metavar='RECEIPT', help='Review only unfinished rows of an interrupted check')
    add('--serve', metavar='ROW', type=int, action=once, help='Check this row and keep the port for the approved services')
    add('--android-pool', action=once, metavar='ROWS',
        help='Recheck the numbered private Trojan/TLS rows in the given order and save pool.txt, e.g. 2,1')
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
        help='Review a pinned private list in memory for --resumable or --resume with --fetch-sha256')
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
        from .wireguard_port_windows import read
        return read(path)
    return wireguard_nm._read(path)


def _policy(data, selected, target, address, subscription=None):
    deny = proxytool.load_local_denylist(Path(data))
    peers = [(n.server, n.port) for _, n in selected] + [(n.sni, n.port) for _, n in selected if n.sni]
    peers.extend((name, 443) for name in vpn_nodes.hostnames(target))
    if subscription:
        peers.append((subscription, 443))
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
        from .wireguard_port_windows import _local_paths
        _local_paths(args.data, args.output)
    return device_bundle._destination(args.output)


def _resource(raw, target):
    url = raw.decode('ascii').removesuffix('\n').removesuffix('\r')
    base = 'https://' + target
    resource = url.removeprefix(base)
    if (not url.startswith(base) or len(resource) > 1024 or not re.fullmatch(r'(/[a-zA-Z0-9_.~-]+)+', resource)
            or any(part in ('.','..') for part in resource.split('/'))):
        raise VpnError('invalid_subscription')
    return resource


def _download(target, resource, expected):
    from . import corporate_pac_fetch
    try:
        body = corporate_pac_fetch.download(target, resource, wireguard_profile.MAX_CONF_BYTES)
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
        target = vpn_nodes.hostname(args.target)
    except ValueError:
        raise VpnError('invalid_target') from None
    path = corporate_bundle.local_path(args.conf)
    raw, stamp = _private(path)
    resource = _resource(raw, target)
    output, parent = _destination(args)
    policy = _policy(args.data, [], target, None)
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
        if _private(path)[1] != stamp or _policy(args.data, list(enumerate(nodes)), target, None) != policy:
            raise VpnError('review_changed')

    device_bundle._publish(output, parent, {'nodes.conf':body}, recheck)
    emit(ok=True, state='saved', count=len(nodes), connections_to_nodes=0)
    return 0


def _subscription(args, emit, cancelled):
    """Review a pinned in-memory list, then re-fetch it under separate node consent."""
    from .node_port_resume import Continuation

    if (args.output is not None or not re.fullmatch('[a-f0-9]{64}', args.fetch_sha256 or '')
            or args.password_stdin or args.confirm_route
            or any(x is not None for x in (args.port, args.seconds, args.route_ip, args.platform))):
        raise VpnError('invalid_subscription')
    try:
        target = args.target
        names = vpn_nodes.hostnames(target)
        host = vpn_nodes.hostname(args.subscription_host)
    except ValueError:
        raise VpnError('invalid_target') from None
    path = corporate_bundle.local_path(args.conf)
    raw, stamp = _private(path)
    resource = _resource(raw, host)
    pin = vpn_distribution.resolve_pinned(Path(args.data))
    policy = _policy(args.data, [], target, None, host)
    source = ['subscription-v1', str(pin[0]), pin[1], pin[2], str(path), stamp, host,
              args.fetch_sha256, target, policy]
    series = Continuation(args, raw, source)
    scope = [series.scope, series.receipt]
    review = args.confirm is None or args.confirm.startswith('ng1.')
    token = (_approval(args, raw, ['fetch', scope], 'ng1') if review
             else _approval(args, raw, ['check', scope]))
    series.bind(token)
    details = dict(core=pin[2], target=target, subscription_host=host, direct=True,
                   credentials=True, expires_at=series.issued + 300)
    if args.confirm is None:
        emit(ok=True, state='subscription_preview', requests=1, connections_to_nodes=0,
             confirm=token, **details)
        return None
    if not args.confirm_owner or not args.confirm_credentials:
        raise VpnError('confirmation_required')

    def current(selected):
        if cancelled():
            raise VpnError('interrupted')
        series.check()
        if (_private(path) != (raw, stamp)
                or _policy(args.data, selected, target, None, host) != policy):
            raise VpnError('profile_changed')

    current([])
    # Claim before direct traffic, including a failed or changed download.
    series.claim(fetch_review=token if review else None)
    current([])
    nodes = vpn_nodes.parse(_download(host, resource, args.fetch_sha256))
    series.load_nodes(nodes)
    selected = list(enumerate(nodes, 1))
    current(selected)
    pending = selected[len(series.previous):]
    if review:
        # Keep the first preview's clock. A GET approval must never start a node.
        _, issued, nonce, _ = token.split('.')
        confirm = _token(raw, ['check', scope], int(issued), nonce)
        emit(ok=True, state='preview', requests=len(pending) * len(names), direct_gets=1,
             completed=series.previous, rows=[dict(row=i, protocol=n.kind) for i, n in pending],
             confirm=confirm, **details)
        return None
    args.series = series
    return path, stamp, pin, pending, token, None, policy


def _review(args):
    try:
        target = args.target
        names = vpn_nodes.hostnames(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    client_row = getattr(args, 'export_port', None)
    android = getattr(args, 'android_pool', None)
    if args.serve is None and client_row is None and (args.port is not None or args.seconds is not None or args.password_stdin):
        raise VpnError('serve_required')
    if ((args.port is not None and not 1024 <= args.port <= 65535)
            or (args.seconds is not None and not 1 <= args.seconds <= 86400)):
        raise VpnError('invalid_ports_or_lifetime')
    path = corporate_bundle.local_path(args.conf)
    raw, stamp = _private(path)
    nodes = vpn_nodes.parse(raw)
    if args.tun is not None:
        if (args.serve is not None or args.platform not in ('linux', 'macos', 'windows')
                or not args.route_ip or (not args.output and not getattr(args, 'panel_source', None))):
            raise VpnError('invalid_tun_selection')
        try:
            addresses = vpn_nodes.route_addresses(args.route_ip, names)
        except ValueError:
            raise VpnError('invalid_destination') from None
    elif client_row is None and android is None and (any(x is not None for x in (args.platform, args.output, args.route_ip))
                                 or args.confirm_route or args.confirm_credentials):
        raise VpnError('tun_required')
    row = args.tun if args.tun is not None else args.serve
    if client_row is not None:
        row = client_row
    if row is not None and not 1 <= row <= len(nodes):
        raise VpnError('invalid_row')
    core = vpn_distribution.resolve_pinned(Path(args.data))
    binary, digest, version = core
    if android is not None:
        selected = android_pool.select(android, nodes)
    else:
        selected = list(enumerate(nodes, 1)) if row is None else [(row, nodes[row - 1])]
    policy = _policy(args.data, selected, target, args.route_ip)
    export = _destination(args) if client_row is not None or android is not None and args.output else None
    if args.tun is not None:
        if selected[0][1].server in addresses:
            raise VpnError('route_conflict')
        # The Desktop can only return one profile to the initiating request.
        # Its reviewed batch supplies the source. It never accepts a file destination.
        if not hasattr(args, 'panel_source'):
            export = _destination(args)
        elif args.output is not None:
            raise VpnError('invalid_tun_selection')
    # Both interfaces derive the prefix from verified results, never a user offset.
    series = None
    if getattr(args, 'resumable', False) or getattr(args, 'resume', None) is not None:
        from .node_port_resume import Continuation
        source = [str(binary), version, digest, str(path), stamp, target, policy]
        series = Continuation(args, raw, source, nodes)
        args.series = series
        args.resume_after = len(series.previous)
    after = getattr(args, 'resume_after', 0)
    if after:
        if row is not None or not 0 < after < len(selected):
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
    if client_row is not None:
        scope.extend(['export-port', client_row, args.client])
    if series:
        scope.extend([series.scope, series.receipt])
    token = _approval(args, raw, scope)
    if series:
        series.bind(token)
    return path, stamp, core, selected, token, export, policy


@contextmanager
def _listener(runtime, core, node, target, number, password, address):
    with socket.socket() as reservation:
        try:
            reservation.bind((_LOCAL, number or 0))
        except OSError:
            raise VpnError('port_unavailable') from None
        port = reservation.getsockname()[1]
        config = vpn_nodes.render(node, target, port, password, address=address)
    options = dict(password=password) if sys.platform == 'win32' else {}
    with runtime.start(core, port, config, **options) as member:
        yield member, port


def _probe(target, port, password, tls_context, address=None):
    """One CONNECT, one TLS session, no retries, redirects or direct fallback."""
    started = time.monotonic()
    conn = HTTPConnection(_LOCAL, port, timeout=8)
    token = base64.b64encode(('workbench:' + password).encode('ascii')).decode('ascii')
    conn.set_tunnel(address or target, 443, headers={'Proxy-Authorization':'Basic ' + token})
    try:
        conn.connect()
        conn.auto_open = False
        conn.sock = tls_context().wrap_socket(conn.sock, server_hostname=target)
        conn.request('HEAD', '/', headers={'Host':target, 'Accept-Encoding':'identity', 'Connection':'close'})
        with conn.getresponse() as response:
            status = response.status
    except TimeoutError:
        return dict(result='timeout')
    except (OSError, HTTPException):
        return dict(result='path_unconfirmed')
    finally:
        conn.close()
    result = 'passed' if 200 <= status < 300 else 'target_refused'
    return dict(result=result, http_status=status, elapsed_ms=round((time.monotonic() - started) * 1000))


def _execute(args, *, emit=wireguard_port._output, cancelled=None, password=None):
    if sys.platform == 'win32':
        from . import wireguard_port_windows as runtime
        try:
            names = vpn_nodes.hostnames(args.target)
        except ValueError:
            raise VpnError('invalid_target') from None
        options = SimpleNamespace(conf=[args.conf], data=args.data, allow=names, group=None, at=None)
        platform = runtime.supported(options) if len(names) == 1 else runtime.supported(
            options, node_services=True)
    elif sys.platform in ('darwin', 'linux'):
        from . import wireguard_port_runtime as runtime
        if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        platform = nullcontext()
    else:
        raise VpnError('unsupported_platform')
    with platform:
        if args.fetch_sha256 is not None and getattr(args, 'subscription_host', None) is None:
            return _fetch(args, emit)
        if cancelled is not None:
            if cancelled() or (args.serve and args.confirm and not password):
                raise VpnError('interrupted')
            return _run(args, runtime, emit, cancelled, password, [])
        with wireguard_port._signals() as stop:
            rows = []
            try:
                return _run(args, runtime, emit, lambda: bool(stop), None, rows)
            except VpnError as exc:
                if (not rows or args.serve or args.tun or args.export_port or args.android_pool or exc.code not in
                        ('interrupted', 'core_stopped', 'core_start_failed', 'core_timeout')):
                    raise
                series = getattr(args, 'series', None)
                emit(ok=False, state='interrupted', code=exc.code, rows=rows,
                     **(series.interrupted(rows) if series else {}))
                return 2


def _run(args, runtime, emit, cancelled, supplied, rows):
    from .wireguard_port_runtime import launcher_alive
    subscription = getattr(args, 'subscription_host', None)
    if subscription is not None:
        still_running = launcher_alive()
        review = _subscription(args, emit, lambda: cancelled() or not still_running())
    else:
        review = _review(args)
    if review is None:
        return 0
    path, stamp, pin, selected, token, export, policy = review
    series = getattr(args, 'series', None)
    exporting_port = getattr(args, 'export_port', None) is not None
    android = getattr(args, 'android_pool', None)
    seconds = (args.seconds or 600) if args.serve else 0
    names = vpn_nodes.hostnames(args.target)
    addresses = vpn_nodes.route_addresses(args.route_ip, names) if args.route_ip else (None,) * len(names)
    if args.confirm is None:
        if args.password_stdin:
            raise VpnError('review_required')
        emit(ok=True, state='preview', core=pin[2], target=args.target, requests=len(selected) * len(names),
             rows=[dict(row=i, protocol=n.kind) for i, n in selected],
             port=args.port or 0, seconds=seconds, confirm=token,
             **(dict(completed=series.previous, expires_at=series.issued + 300) if series else {}),
             **(dict(client='android', filename=android_pool.FILENAME, contains_credentials=True,
                     destination_rules_included=False, system_routes_changed=False) if android is not None else {}),
             **(dict(client=args.client, host=_LOCAL, contains_credentials=True, system_routes_changed=False)
                if exporting_port else {}),
             **(dict(route=','.join(ip + '/32' for ip in addresses), platform=args.platform, contains_credentials=True,
                     system_routes_changed=False) if args.tun is not None else {}))
        return 0
    if (not args.confirm_owner or (args.tun is not None and not (args.confirm_route and args.confirm_credentials))
            or (android is not None and not (args.confirm_credentials and args.confirm_device_pool))
            or (exporting_port and not args.confirm_credentials)):
        raise VpnError('confirmation_required')
    secret = (supplied or wireguard_port._password(args.password_stdin)) if args.serve else None
    if not 0 <= int(time.time()) - int(token.split('.')[1]) < 300:
        raise VpnError('review_expired')
    # Load trusted roots once per approved run, only after the first CONNECT.
    # Each row still gets a new connection and a verified TLS handshake.
    tls_context = cache(_context)
    if subscription is None:
        still_running = launcher_alive()

    def current():
        if cancelled() or not still_running():
            raise VpnError('interrupted')
        if series:
            series.check()
        if (_private(path)[1] != stamp
                or _policy(args.data, selected, args.target, args.route_ip, subscription) != policy):
            raise VpnError('profile_changed')

    def hold(child, port):
        wall = time.time() + seconds
        end = time.monotonic() + seconds
        emit(ok=True, state='listening', host=_LOCAL, ports=[port],
             username='workbench', seconds=seconds, rows=rows)
        next_review = 0.
        while not cancelled() and time.monotonic() < end and time.time() < wall:
            if child.poll() is not None:
                raise VpnError('core_stopped')
            if time.monotonic() >= next_review:
                current()
                next_review = time.monotonic() + 1
            time.sleep(.25)

    current()
    preflight = bool(secret) and len(names) > 1
    with runtime.verified_core(*pin) as core:
        for index, node in selected:
            current()
            password = secret if secret and not preflight else secrets.token_urlsafe(32)
            listen_port = args.port if args.serve and not preflight else None
            with _listener(runtime, core, node, args.target, listen_port, password, args.route_ip) as (child, port):
                current()
                if series and not rows:
                    if subscription is None:
                        series.claim()
                    current()
                    rows.extend(series.previous)
                checks = []
                for name, address in zip(names, addresses, strict=True):
                    if checks:
                        current()
                        if child.poll() is not None:
                            raise VpnError('core_stopped')
                    checks.append(_probe(name, port, password, tls_context, address))
                    if checks[-1]['result'] != 'passed':
                        break
                if len(names) == 1:
                    measurement = checks[0]
                else:
                    from .node_port_resume import summarize
                    measurement = summarize(checks)
                # Record the completed attempt before testing liveness. A core
                # exit after HEAD must never turn a refusal into a retry.
                rows.append(dict(row=index, protocol=node.kind, **measurement))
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
                # The owner's known secret must not work while the remaining
                # services are still being checked. Bind a clean listener now.
                current()
                with _listener(runtime, core, node, args.target, args.port, secret, None) as (child, port):
                    current()
                    hold(child, port)
    total = series.total if series else len(selected)
    success = len(rows) == total and all(row['result'] == 'passed' for row in rows)
    if android is not None and success:
        # Revalidate the exact source, order, platform and destination at
        # handoff. No untested row or earlier partial result can be exported.
        def recheck():
            current()
            if _review(args)[3] != selected:
                raise VpnError('review_changed')

        recheck()
        raw, reviewed = _private(path)
        if reviewed != stamp:
            raise VpnError('profile_changed')
        profile = android_pool.render(android, vpn_nodes.parse(raw))
        if export is None:
            recheck()
            return profile
        device_bundle._publish(*export, {android_pool.FILENAME: profile.to_bytes()}, recheck)
        emit(ok=True, state='exported', rows=rows, client='android', filename=android_pool.FILENAME,
             contains_credentials=True, destination_rules_included=False, system_routes_changed=False)
        return 0
    if exporting_port and success:
        current()
        profile = vpn_nodes.client_profile(selected[0][1], args.target, args.port, args.client,
                                           secrets.token_urlsafe(32))
        filename = 'personal-node.json' if args.client == 'sing-box' else 'personal-node.yaml'
        device_bundle._publish(*export, {filename: profile.to_bytes()}, current)
        emit(ok=True, state='exported', rows=rows, client=args.client, filename=filename,
             host=_LOCAL, port=args.port, username='workbench', system_routes_changed=False)
        return 0
    if args.tun is not None and success:
        current()
        profile = vpn_nodes.render(selected[0][1], args.target, None, None, address=args.route_ip,
                                   platform=args.platform)
        if export is None:
            # Reopen the private source, policy and pinned core after the
            # numeric check. Never include the profile in a progress event.
            _review(args)
            current()
            return profile
        device_bundle._publish(*export, {'personal-node.yaml':profile.to_bytes()}, current)
        emit(ok=True, state='exported', rows=rows, platform=args.platform, system_routes_changed=False)
        return 0
    if secret and success:
        emit(ok=True, state='closed')
    else:
        emit(ok=success, state='checked', rows=rows, skipped=total - len(rows))
    return 0 if success else 1


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        continuing = args.resumable or args.resume is not None
        if args.android_pool is not None:
            if (not args.output or continuing or args.confirm_route or args.password_stdin
                    or any(x is not None for x in (args.serve, args.seconds, args.port, args.tun,
                                                   args.route_ip, args.platform, args.export_port, args.client,
                                                   args.fetch_sha256, args.subscription_host))):
                raise VpnError('invalid_android_selection')
        elif args.confirm_device_pool:
            raise VpnError('invalid_android_selection')
        if args.export_port is not None or args.client is not None:
            if (args.export_port is None or not args.client or not args.output or args.port is None
                    or continuing or args.confirm_route or args.password_stdin
                    or any(x is not None for x in (args.serve, args.seconds, args.tun, args.route_ip,
                                                   args.platform, args.fetch_sha256, args.subscription_host))):
                raise VpnError('invalid_client_selection')
        if args.subscription_host is not None and not continuing:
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
