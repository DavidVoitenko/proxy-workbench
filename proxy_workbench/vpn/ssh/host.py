"""One temporary pair of encrypted inputs on the owner's SSH host."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
from contextlib import nullcontext, suppress
import html
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import threading
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

from ..devices import bundle as device_bundle
from proxy_workbench.base import paths
from proxy_workbench.proxies.checks import engine as proxytool
from . import host_worker as ssh_host_worker, port as ssh_port, port_saved as ssh_port_saved
from .. import distribution as vpn_distribution
from ..clients import nodes as vpn_nodes
from .port import _require
from ..exits import VpnError
from ..wireguard.nm import _stamp


class _HostParser(ssh_port._Parser):
    def parse_args(self, *args, **kwargs):
        options = super().parse_args(*args, **kwargs)
        required = (options.server, options.user, options.identity, options.server_key, options.allow)
        if options.saved:
            _require(len(options.saved) == 1 and ssh_port_saved.NAME.fullmatch(options.saved[0]))
            _require(all(value is None for value in (*required, options.ssh_port, options.seconds)))
            options.saved = options.saved[0]
        else:
            _require(all(required))
            if options.ssh_port is None:
                options.ssh_port = 22
            if options.seconds is None:
                options.seconds = 600
        launch = (options.core_archive, options.tls_name, options.output, options.port, options.https_port)
        for name in ('check_closure', 'check_closures', 'retry_unconfirmed', 'journal_name', 'check_journal'):
            values = getattr(options, name)
            if values is not None:
                _require(len(values) == 1)
                setattr(options, name, values[0])
        if options.check_closures is not None:
            _require(options.saved and options.check_closure is None)
        else:
            _require(options.retry_unconfirmed is None)
        options.checking_closure = options.check_closure is not None or options.check_closures is not None
        if options.journal_name is not None or options.check_journal is not None:
            _require(options.saved and not options.checking_closure
                     and (options.journal_name is None or options.check_journal is None))
            _require(ssh_port_saved.NAME.fullmatch(options.journal_name or options.check_journal or ''))
            _require(sys.platform in ('darwin', 'linux', 'win32'), 'private_storage_unavailable')
            options.checking_closure = options.check_journal is not None
        if options.require_all_nodes:
            _require(options.check_nodes and not options.checking_closure)
        if options.check_subscription is not None:
            _require(len(options.check_subscription) == 1 and not options.checking_closure
                     and options.subscription_format in ('sing-box', 'mihomo'))
            options.check_subscription = options.check_subscription[0]
        if options.confirm_client_check:
            _require(options.check_subscription and options.confirm is not None)
        if options.checking_closure:
            _require(all(v is None for v in launch))
            _require(options.subscription_format == 'base64' and not (
                options.check_nodes or options.confirm_credentials or options.confirm_deploy))
            options.port = 0
        else:
            _require(all(launch) and not options.confirm_check)
        return options


def parser():
    result = _HostParser(prog='proxy-workbench ssh-port host', allow_abbrev=False, description=__doc__)
    result.add_argument('--saved', action='append', metavar='NAME',
                        help='use one My SSH servers bookmark instead of all manual SSH profile options')
    manual = result.add_argument_group('Manual SSH profile (omit all with --saved)')
    for name, label in (('server', 'IPV4'), ('user', 'LOGIN'), ('server-key', 'HOST_KEY'),
                        ('identity', 'PRIVATE_KEY'), ('allow', 'SERVICE=IPV4:443')):
        manual.add_argument('--' + name, metavar=label, help='required without --saved')
    manual.add_argument('--ssh-port', type=int, help='default 22')
    manual.add_argument('--seconds', type=int, help='30–3600, default 600')
    result.add_argument('--check-closure', action='append', metavar='RECEIPT',
                        help='check only one prior session with the same SSH profile, without hosting')
    result.add_argument('--check-closures', action='append', metavar='FILE',
                        help='review 1–8 receipts in a private file, one per line, with --saved')
    result.add_argument('--retry-unconfirmed', action='append', metavar='RETRY',
                        help='use the last retry value with --check-closures to skip confirmed rows')
    result.add_argument('--journal', dest='journal_name', action='append', metavar='NAME',
                        help='save up to 8 launch receipts with --saved')
    result.add_argument('--check-journal', action='append', metavar='NAME',
                        help='review unresolved receipts with --saved')
    result.add_argument('--confirm-check', action='store_true', help='approve the read-only closure check')
    launch = result.add_argument_group('Required for hosting (omit for closure checks)')
    for name, label in (('core-archive', 'TAR_GZ'), ('tls-name', 'HOSTNAME'), ('output', 'NEW_DIR')):
        launch.add_argument('--' + name, metavar=label)
    launch.add_argument('--port', type=int, help='same port for UDP and TCP on the Linux host')
    launch.add_argument('--https-port', type=int, help='separate HTTPS subscription port')
    formats = result.add_mutually_exclusive_group()
    formats.add_argument('--sing-box', action='store_const', dest='subscription_format', const='sing-box',
                         default='base64', help='serve a restricted sing-box JSON profile and Android import QR')
    formats.add_argument('--mihomo', action='store_const', dest='subscription_format', const='mihomo',
                         help='serve restricted Mihomo JSON and save mihomo.json for manual import')
    result.add_argument('--check-subscription', nargs=2, action='append', metavar=('CLIENT', 'REQUIREMENTS'),
                        help='check minClientVer and profile offline before SSH. Use an absolute executable path '
                             'with --sing-box or the word installed with --mihomo')
    result.add_argument('--confirm-client-check', action='store_true',
                        help='allow local execution of the pinned, network-isolated client validator')
    result.add_argument('--require-all-nodes', action='store_true',
                        help='with --check-nodes, withhold all client files unless both approved paths pass')
    result.add_argument('--check-nodes', action='store_true',
                        help='also authorize one HTTPS HEAD / per node through installed Mihomo before export')
    result.add_argument('--data', type=Path)
    result.add_argument('--confirm-owner', action='store_true', help='approve the reviewed account and requested action')
    result.add_argument('--confirm-deploy', action='store_true', help='transfer and run the verified core over SSH')
    result.add_argument('--confirm-credentials', action='store_true', help='publish credentials in private client files')
    result.add_argument('--confirm', metavar='REVIEW')
    return result


def _archive(value):
    path = vpn_distribution._local(value)
    with vpn_distribution._read(path, private=False) as (stream, info):
        for arch, (size, digest) in ssh_host_worker.ARCHIVES.items():
            if info.st_size == size:
                raw = stream.read(size + 1)
                if len(raw) == size and hashlib.sha256(raw).hexdigest() == digest:
                    # _same rechecks by pathname. Windows can report different
                    # change times for lstat(path) and fstat(handle).
                    named = path.lstat()
                    _require(os.path.samestat(info, named), 'review_changed')
                    return path, arch, digest, raw, _stamp(named)
    raise VpnError('archive_mismatch')


def _review_clients(args):
    """Match the server release and each requested program to a local minClientVer policy."""
    from ..devices import bundle_check as check
    from ..clients.sing_box_pins import SING, SING_VERSION, VALIDATOR_TARGETS

    program, requirements = args.check_subscription
    target = vpn_distribution._target()
    _require(target in VALIDATOR_TARGETS, 'check_unavailable')
    mihomo = args.subscription_format == 'mihomo'
    if mihomo:
        _require(program == 'installed', 'invalid_client_pin')
        binary, digest, tag = args.client_pin or vpn_distribution.resolve_pinned(args.data)
        name, kind, version = 'mihomo', 'clash', tag.removeprefix('v')
    else:
        _require(Path(program).is_absolute(), 'invalid_client_pin')
        binary = vpn_distribution._local(program)
        name, kind, version = 'sing-box', 'sing-box', SING_VERSION
        digest = SING[target].sha256
    source = vpn_distribution._local(requirements)
    inputs = (source, binary, binary.parent / 'active.json') if mihomo else (source, binary)
    stamps = tuple((str(path), _stamp(path.lstat())) for path in inputs)
    _, raw, policy, _ = device_bundle._server_requirements(source)
    _require(policy['serverVersion'] == ssh_host_worker.VERSION, 'server_version_mismatch')
    limits = policy['minClientVer']

    def require_minimum(kind, name, actual):
        _require(name in limits, 'invalid_server_requirements')
        minimum = check.approved_minimum(kind, limits[name])
        check.require_release(kind, check.release(actual), minimum)
        return minimum

    require_minimum(kind, name, version)
    summary = dict(program=name, platform=target, version=version, sha256=digest,
                   minimum=limits[name], policy_sha256=hashlib.sha256(raw).hexdigest(),
                   status='pending', network_access=False)
    if not mihomo:
        if args.client_pin is not None:
            require_minimum('clash', 'mihomo', args.client_pin[2].removeprefix('v'))
            summary['mihomo_minimum'] = limits['mihomo']
        _require(os.access(binary, os.X_OK), 'invalid_binary')
        with vpn_distribution._read(binary, private=False) as (stream, info):
            _require(info.st_size == SING[target].size, 'invalid_binary')
            vpn_distribution._verify(stream, info.st_size, digest, 'wrong_hash')
    _require(all(_stamp(Path(name).lstat()) == stamp for name, stamp in stamps), 'review_changed')
    return summary, stamps


def _check_profile(args, settings):
    from ..devices import bundle_check as check

    review = args.subscription_client
    pin = check.Pin(args.subscription_stamps[1][0], review['sha256'])
    kind = 'clash' if review['program'] == 'mihomo' else 'sing-box'
    result = check.check(kind, review['version'], pin, settings['body'].encode('ascii'),
                         server=check.approved_minimum(kind, review['minimum']))
    _require(result['status'] == 'passed', result['status'])
    if kind == 'clash':
        _require(result['installed_version'] == review['version'], 'version_mismatch')
        _require(vpn_distribution.resolve_pinned(args.data) ==
                 (Path(pin.path), pin.sha256, 'v' + review['version']), 'review_changed')
    return dict(review, status='passed')


def _policy(args):
    deny = proxytool.load_local_denylist(args.data)
    peers = [(args.server, args.ssh_port)]
    if not args.checking_closure:
        host, _, target = args.allow.partition('=')
        peers += [(host, 443), (target.partition(':')[0], 443)]
        peers += [(name, port) for name in (args.tls_name, args.server) for port in (args.port, args.https_port)]
    _require(not deny.error and not deny.invalid and not any(
        deny.match(f'https://{name}:{port}') for name, port in peers), 'local_policy')
    return deny.digest


def _sing_box(nodes, service):
    """Two manual choices, no incoming listener or automatic tests."""
    quic, tcp = nodes
    inputs = [
        dict(type='hysteria2', tag='Hysteria 2', server=quic.server, server_port=quic.port, network='tcp',
             password=quic.credential, tls=dict(enabled=True, server_name=quic.sni, insecure=False, alpn=['h3'])),
        dict(type='shadowsocks', tag='Shadowsocks 2022', server=tcp.server, server_port=tcp.port, network='tcp',
             password=tcp.credential, method=tcp.method),
    ]
    _require(vpn_nodes.parse(json.dumps(dict(outbounds=inputs)).encode()) == nodes, 'invalid_node_list')
    choices = [item['tag'] for item in inputs]
    selector = dict(type='selector', tag='Personal', outbounds=choices, default=choices[0])
    rules = [dict(domain=[service], network='tcp', port=443, action='route', outbound=selector['tag']),
             dict(action='reject')]
    return json.dumps(dict(log=dict(disabled=True), outbounds=[selector, *inputs], route=dict(rules=rules)),
                      separators=(',', ':'))


def _mihomo(nodes, service):
    """Reuse the reviewed node fields and restrict the manual group to one TCP service."""
    choices = ['Hysteria 2', 'Shadowsocks 2022']
    proxies = [dict(node.outbound(), name=name) for node, name in zip(nodes, choices, strict=True)]
    _require(vpn_nodes.parse(json.dumps(dict(proxies=proxies)).encode()) == nodes, 'invalid_node_list')
    return json.dumps({
        'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'silent',
        'find-process-mode': 'off', 'geo-auto-update': False, 'profile': {'store-selected': False},
        'proxies': proxies, 'proxy-groups': [dict(name='Personal', type='select', proxies=choices)],
        'rules': ['NETWORK,UDP,REJECT', f'AND,((NETWORK,TCP),(DOMAIN,{service}),(DST-PORT,443)),Personal',
                  'MATCH,REJECT'],
    }, separators=(',', ':'))


def _settings(args, plan, arch):
    secret = secrets.token_urlsafe(32)
    psk = base64.b64encode(secrets.token_bytes(32)).decode('ascii')
    token = secrets.token_urlsafe(32)
    method = '2022-blake3-aes-256-gcm'
    authority = f'{args.tls_name}:{args.https_port}'
    route = '/profiles/' + token
    lines = (f'hysteria2://{secret}@{args.server}:{args.port}/?sni={args.tls_name}&alpn=h3',
             f'ss://{method}:{quote(psk, safe="")}@{args.server}:{args.port}')
    raw = ('\n'.join(lines) + '\n').encode('ascii')
    nodes = vpn_nodes.parse(raw)
    _require([entry.kind for entry in nodes] == ['hysteria2', 'ss']
             and nodes[0].credential == secret and nodes[1].credential == psk, 'invalid_node_list')
    if args.subscription_format == 'sing-box':
        body = _sing_box(nodes, plan['label'])
    elif args.subscription_format == 'mihomo':
        body = _mihomo(nodes, plan['label'])
    else:
        body = base64.b64encode(raw).decode('ascii')
        _require(vpn_nodes.parse(body.encode('ascii')) == nodes, 'invalid_node_list')
    return dict(arch=arch, seconds=args.seconds, server=args.server, port=args.port,
                https_port=args.https_port, authority=authority, path=route, body=body,
                subscription_format=args.subscription_format,
                site=plan['label'], destination=plan['address'], quic=secret, tcp=psk), raw


def _invite_link(url, subscription_format):
    if subscription_format == 'sing-box':
        url = 'sing-box://import-remote-profile?url=' + quote(url, safe='') + '#Proxy%20Workbench'
    _require(len(url) <= 210, 'qr_too_long')
    return url


def _files(settings, raw):
    from proxy_workbench.integrations.telegram.profile import qr_script
    url = 'https://' + settings['authority'] + settings['path']
    link = _invite_link(url, settings['subscription_format'])
    script, integrity = qr_script('telegram-batch')
    notice = ''
    if settings['subscription_format'] == 'sing-box':
        notice = ('<p>Open only in the official sing-box for Android. Check the server name and port, '
                  'turn off Auto Update and confirm Create. This profile has no VPN or local listener.</p>')
    elif settings['subscription_format'] == 'mihomo':
        notice = ('<p>Manually import mihomo.json as a local profile in a Mihomo client. '
                  'The QR links to the same JSON over HTTPS. Keep automatic updates and tests off. '
                  'Use Rule mode and choose one entry in Personal. No VPN or listener is included.</p>')
    section = (f'<section><a href="{html.escape(link, quote=True)}">{html.escape(settings["authority"])}</a>'
               '<div>Open locally with JavaScript enabled to view the QR code.</div></section>')
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{integrity}'; base-uri 'none'; form-action 'none'">
<title>Private service subscription</title></head><body>
<h1>Temporary private subscription</h1>
<p>The QR code contains a private access link. Only scan it on your own device.
The session can end early. Remove the imported profile when finished.</p>
<p>Approved HTTPS destination <strong>{html.escape(settings['site'])}</strong>.
Use the first entry for UDP transport or choose the second for TCP transport.</p>
{notice}{section}<script>{script}</script></body></html>"""
    files = {'nodes.conf': raw, 'subscription.conf': (url + '\n').encode('ascii'),
             'invite.html': page.encode('utf-8')}
    if settings['subscription_format'] == 'mihomo':
        files['mihomo.json'] = settings['body'].encode('ascii')
    return files


def _command(args, plan, folder):
    if plan['windows']:
        command = plan['windows'].host_command(args, ssh_port._ssh_options)
    else:
        name = args.server if args.ssh_port == 22 else f'[{args.server}]:{args.ssh_port}'
        hosts = folder / 'known_hosts'
        with hosts.open('x', encoding='ascii') as stream:
            stream.write(f'{name} ssh-ed25519 {plan["key"]}\n')
        options = ssh_port._ssh_options(args, args.identity, '/dev/null', hosts, session=True)
        command = [ssh_port._SSH, '-F', '/dev/null', *options, args.server]
    # Only the fixed program enters the remote command. No paths, service
    # names, credentials or options supplied by the user are shell fragments.
    if args.checking_closure:
        return [*command, 'exec /usr/bin/python3 -I -B -u -c ' + shlex.quote(ssh_host_worker.CHECK_CLOSURE)]
    return [*command, 'exec /usr/bin/python3 -I -u -c ' + shlex.quote(ssh_host_worker.PROGRAM)]


async def _check_subscription(settings, name):
    # Pin the numeric server used for SSH, but require normal certificate
    # validation and the published hostname for SNI and the HTTP authority.
    from proxy_workbench.reports.doctor_connectivity import _context
    async with asyncio.timeout(12):
        reader, writer = await asyncio.open_connection(settings['server'], settings['https_port'],
                                                      server_hostname=name, ssl=_context(),
                                                      limit=8192)
        try:
            writer.write((f'GET {settings["path"]} HTTP/1.1\r\nHost: {settings["authority"]}\r\n'
                          'Connection: close\r\n\r\n').encode('ascii'))
            await writer.drain()
            expected = settings['body'].encode('ascii')
            reply = await reader.readuntil(b'\r\n\r\n')
            media = b'application/json' if settings['subscription_format'] in ('sing-box', 'mihomo') else b'text/plain'
            _require(reply == (b'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nContent-Type: ' + media + b'\r\n'
                               b'Connection: close\r\nContent-Length: ' + str(len(expected)).encode()
                               + b'\r\n\r\n'), 'subscription_failed')
            _require(hmac.compare_digest(await reader.readexactly(len(expected)), expected)
                     and not await reader.read(1), 'subscription_failed')
        finally:
            writer.close()


def _check_nodes(data, folder, raw, site, expected, stop):
    """Use the same policy, one-shot approval and TCP-only tests as node-port."""
    from ..clients import node_port

    path = folder / 'check.conf'
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600),
                   'wb') as stream:
        stream.write(raw)
    options = node_port._parser().parse_args(['--data', str(data), '--conf', str(path), '--target', site])
    events = []

    def capture(**values):
        events.append(values)

    _require(vpn_distribution.resolve_pinned(data) == expected, 'review_changed')
    node_port._execute(options, emit=capture, cancelled=stop.is_set)
    review, = events
    _require(review['state'] == 'preview' and review['requests'] == 2, 'invalid_node_list')
    options.confirm, options.confirm_owner = review['confirm'], True
    events.clear()
    node_port._execute(options, emit=capture, cancelled=stop.is_set)
    _require(vpn_distribution.resolve_pinned(data) == expected, 'review_changed')
    answer, = events
    rows = answer['rows']
    _require(answer['state'] == 'checked' and len(rows) == 2
             and all(row['result'] != 'target_refused' for row in rows)
             and any(row['result'] == 'passed' for row in rows), 'service_check_failed')
    return dict(checks=rows, preferred_row=next(row['row'] for row in rows if row['result'] == 'passed'))


def _receipt(args, plan, session):
    # The receipt identifies one execution. It cannot authorize SSH or be
    # reused as a launch/inspection review, even for this same profile.
    scope = [session, args.server, args.ssh_port, args.user, plan['fingerprint'],
             args.saved, args.allow, args.seconds]
    tag = hmac.digest(plan['receipt_key'], json.dumps(scope).encode(), 'sha256').hex()
    return f'hc1.{session}.{tag}'


def _validate(args, plan, policy):
    _require(ssh_port._same(plan) and _policy(args) == policy, 'review_changed')
    if args.journal:
        args.journal.check()


async def _spawn(args, plan, folder, policy):
    command = _command(args, plan, folder)
    windows = plan['windows']
    _validate(args, plan, policy)
    options = (dict(cwd=str(windows.exe.parent), creationflags=0x08000000,
                    env=windows.environment()) if windows else
               dict(cwd=folder, env={'HOME': str(folder), 'PATH': '/usr/bin:/bin'}, start_new_session=True))
    return await asyncio.create_subprocess_exec(*command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                 stderr=subprocess.DEVNULL, close_fds=True, limit=4096, **options)


async def _kill(proc):
    try:
        if proc.returncode is None:
            # Let a worker that has just exited report its status. On Python
            # 3.11 and 3.12 an early kill() takes it away from the asyncio
            # thread, which then logs a warning to the JSON-only stderr.
            with suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), .25)
    finally:
        # A second interrupt can cancel the wait. Never leave SSH behind.
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
    if proc.returncode is None:
        with suppress(TimeoutError):
            await asyncio.wait_for(proc.wait(), 2)


async def _inspect(args, plan, folder, policy, session):
    proc = await _spawn(args, plan, folder, policy)
    try:
        async with asyncio.timeout(18):
            _validate(args, plan, policy)
            proc.stdin.write(session.encode('ascii'))
            await proc.stdin.drain()
            proc.stdin.close()
            expected = f'closed {session}\n'.encode('ascii')
            _require(await proc.stdout.readline() == expected and not await proc.stdout.read(1)
                     and await proc.wait() == 0, 'cleanup_unconfirmed')
            _validate(args, plan, policy)
    except VpnError:
        raise
    except (OSError, ValueError):
        raise VpnError('cleanup_unconfirmed') from None
    finally:
        await _kill(proc)


def _receipt_file(raw_path, windows):
    # Reuse the private-file checks (regular owner-only file, no links,
    # bounded read). On Windows _profile_plan pins the actual identity next.
    path = raw_path if windows else str(vpn_distribution._local(raw_path))
    try:
        raw, stamp = (windows.read if windows else ssh_port._input)(path, private=True)
    except (OSError, VpnError):
        raise VpnError('private_receipt_file_required') from None
    lines = raw.replace(b'\r\n', b'\n').removesuffix(b'\n').split(b'\n')
    _require(1 <= len(lines) <= 8 and raw.isascii(), 'invalid_receipt')
    return tuple(line.decode('ascii') for line in lines), (path, stamp)


def _retry_token(plan, receipts, states):
    # A previous result can only narrow a new review of the identical list.
    scope = ['host-closure-results-v1', receipts, states]
    tag = hmac.digest(plan['receipt_key'], json.dumps(scope).encode(), 'sha256').hex()
    return f'hr1.{states}.{tag}'


def _closure_rows(plan, receipts, sessions, retry):
    states = 'u' * len(receipts)
    if retry is not None:
        match = re.fullmatch(r'hr1\.([cu]{1,8})\.[a-f0-9]{64}', retry)
        _require(match and len(match[1]) == len(receipts) and 'u' in match[1]
                 and hmac.compare_digest(retry, _retry_token(plan, receipts, match[1])), 'invalid_retry')
        states = match[1]
    return [dict(row=i, session=session, state='closed' if state == 'c' else 'unconfirmed')
            for i, (session, state) in enumerate(zip(sessions, states), 1)]


async def _inspect_rows(args, plan, policy, rows):
    issued = int(ssh_port._TICKET.fullmatch(plan['review'])[1])
    for row in rows:
        if row['state'] == 'closed':
            continue
        _require(0 <= int(time.time()) - issued < 300, 'review_expired')
        with tempfile.TemporaryDirectory(prefix='pwb-ssh-host-') as temp:
            try:
                await _inspect(args, plan, Path(temp).resolve(), policy, row['session'])
            except VpnError as exc:
                if exc.code != 'cleanup_unconfirmed':
                    raise
                # A missing acknowledgement applies to just this receipt.
                _validate(args, plan, policy)
            else:
                if args.journal:
                    args.journal.close_row(row['row'])
                row['state'] = 'closed'


def _check_closures(args, plan, policy, receipts, rows):
    interrupted = False
    try:
        with args.journal.exclusive() if args.journal else nullcontext():
            if args.journal:
                # Even an unanswered check consumes this exact reviewed snapshot.
                args.journal.save()
            asyncio.run(_inspect_rows(args, plan, policy, rows))
    except KeyboardInterrupt:
        interrupted = True
    finally:
        # Keep good evidence even on interruption, revocation or a local error.
        states = ''.join('c' if row['state'] == 'closed' else 'u' for row in rows)
        closed = 'u' not in states
        state = 'closed' if closed else 'cleanup_unconfirmed'
        extra = {}
        if args.journal:
            extra['journal'] = args.journal.name
        elif not closed:
            extra['retry'] = _retry_token(plan, receipts, states)
        print(json.dumps(dict(state='interrupted' if interrupted else state, rows=rows,
                              cleanup_confirmed=closed, read_only=True, system_routes=False, **extra)), flush=True)
    if interrupted:
        return 130
    return 0 if closed else 2


def _check_closure(args, windows, saved_profile):
    if args.check_journal:
        receipts, source = (), None
        action = 'check_journal'
        scope = ('check-journal-v1',)
    elif args.check_closures is not None:
        receipts, source = _receipt_file(args.check_closures, windows)
        action = 'check_closures'
        scope = ('check-closures-v1', receipts, source, args.retry_unconfirmed)
    else:
        receipts, source = (args.check_closure,), None
        action = 'check_closure'
        scope = ('check-closure-v1', args.check_closure)
    sessions = []
    for receipt in receipts:
        match = re.fullmatch(r'hc1\.([a-f0-9]{32})\.[a-f0-9]{64}', receipt)
        _require(match and match[1] not in sessions, 'invalid_receipt')
        sessions.append(match[1])
    policy = _policy(args)
    args.host_review = (*scope, args.saved, str(args.data.resolve()), policy,
                        saved_profile[1:] if args.saved else None,
                        hashlib.sha256(ssh_host_worker.CHECK_CLOSURE.encode()).hexdigest())
    plan = _profile_plan(args, windows, saved_profile)
    for session, receipt in zip(sessions, receipts):
        _require(hmac.compare_digest(_receipt(args, plan, session), receipt), 'invalid_receipt')
    if source:
        plan['stamps'] += (source,)
    if source or args.journal:
        _validate(args, plan, policy)
        rows = args.journal.rows() if args.journal else _closure_rows(plan, receipts, sessions, args.retry_unconfirmed)
        details = dict(rows=rows, check_rows=[row['row'] for row in rows if row['state'] == 'unconfirmed'])
        if args.journal:
            details['journal'] = args.journal.name
            if not details['check_rows']:
                _require(args.confirm is None and not (args.confirm_check or args.confirm_owner))
                print(json.dumps(dict(state='closed', action=action, profile=args.saved, **details,
                                      read_only=True, cleanup_confirmed=True, system_routes=False)))
                return 0
    else:
        session, = sessions
        details = dict(session=session)
    if args.confirm is None:
        _require(not (args.confirm_check or args.confirm_owner))
        print(json.dumps(dict(state='preview', action=action, **details,
                              host_fingerprint=plan['fingerprint'], server=args.server, user=args.user,
                              ssh_port=args.ssh_port, **({'profile': args.saved} if args.saved else {}),
                              read_only=True, confirm=plan['review'], system_routes=False)))
        return 0
    _require(args.confirm_owner and args.confirm_check, 'confirmation_required')
    if source or args.journal:
        return _check_closures(args, plan, policy, receipts, rows)
    try:
        with tempfile.TemporaryDirectory(prefix='pwb-ssh-host-') as temp:
            asyncio.run(_inspect(args, plan, Path(temp).resolve(), policy, session))
    except KeyboardInterrupt:
        print(json.dumps(dict(state='interrupted', cleanup_confirmed=False, system_routes=False)))
        return 130
    print(json.dumps(dict(state='closed', session=session, cleanup_confirmed=True,
                          read_only=True, system_routes=False)))
    return 0


async def _session(args, plan, arch, blob, output, parent, folder, policy):
    settings, raw = _settings(args, plan, arch)
    session = settings['session'] = secrets.token_hex(16)
    receipt = _receipt(args, plan, session)
    files = _files(settings, raw)

    def validate():
        _validate(args, plan, policy)

    checks = {}
    if args.check_subscription:
        # Keep new credentials local until the exact subscription is accepted.
        # Check the selection before and after the isolated process. A failure
        # consumes no journal slot and starts no remote session.
        validate()
        checks['subscription_client'] = _check_profile(args, settings)
        validate()
    if args.journal:
        validate()
        args.journal.reserve(receipt)
    proc = await _spawn(args, plan, folder, policy)
    transferred = False
    closed = None
    try:
        async with asyncio.timeout(120):
            validate()
            proc.stdin.write(json.dumps(settings, separators=(',', ':')).encode('ascii') + b'\n')
            for start in range(0, len(blob), 256 * 1024):
                # The remote worker cannot launch the core with a partial archive.
                if args.saved and start:
                    _require(ssh_port._same(plan), 'review_changed')
                last = start + 256 * 1024 >= len(blob)
                if args.journal and last:
                    args.journal.check()
                transferred = last
                proc.stdin.write(blob[start:start + 256 * 1024])
                await proc.stdin.drain()
            line = await proc.stdout.readline()
            if line != b'ready\n':
                closed = line == b'closed\n'
                raise VpnError('host_start_failed')
        start = time.monotonic()
        validate()
        try:
            await _check_subscription(settings, args.tls_name)
        except (OSError, EOFError, ValueError, asyncio.LimitOverrunError):
            raise VpnError('subscription_failed') from None

        def live():
            validate()
            _require(proc.returncode is None and time.monotonic() - start < args.seconds, 'host_closed')

        if args.check_nodes:
            live()
            stop = threading.Event()
            try:
                checks.update(await asyncio.to_thread(_check_nodes, args.data, folder, raw, plan['label'],
                                                      args.client_pin, stop))
            finally:
                stop.set()
            if args.require_all_nodes:
                rows = checks['checks']
                _require(len(rows) == 2 and {row['row'] for row in rows} == {1, 2}
                         and all(row['result'] == 'passed' for row in rows), 'not_all_nodes_passed')
                checks['all_nodes_required'] = True
        live()
        device_bundle._publish(output, parent, files, live)
        print(json.dumps(dict(state='serving', nodes=2, seconds=args.seconds, receipt=receipt, **checks,
                              subscription_format=args.subscription_format,
                              subscription_sha256=hashlib.sha256(settings['body'].encode('ascii')).hexdigest(),
                              system_routes=False)), flush=True)
        async with asyncio.timeout(args.seconds + 12):
            while True:
                try:
                    line = await asyncio.wait_for(proc.stdout.readline(), 1)
                except TimeoutError:
                    validate()
                    continue
                closed = line == b'closed\n'
                break
    finally:
        try:
            proc.stdin.close()
            async with asyncio.timeout(8):
                if transferred and closed is None:
                    closed = await proc.stdout.readline() == b'closed\n'
                if closed:
                    closed = len(await proc.stdout.read(1)) == 0
                status = await proc.wait()
        except (OSError, ValueError):
            await _kill(proc)
            status = -1
        if transferred and (not closed or status):
            print(json.dumps(dict(state='cleanup_unconfirmed', receipt=receipt, cleanup_confirmed=False,
                                  system_routes=False)), flush=True)
            raise VpnError('cleanup_unconfirmed')
        if transferred:
            args.closed_session = session
            if args.journal:
                args.journal.close_row(len(args.journal.entries))
    print(json.dumps(dict(state='closed', session=session, cleanup_confirmed=True,
                          system_routes=False)), flush=True)


def _saved_profile(args, windows):
    from . import port_panel as ssh_port_panel

    bookmarks = ssh_port_saved.Bookmarks(args.data)
    try:
        stamp = _stamp(bookmarks.path.lstat())
    except FileNotFoundError:
        raise VpnError('profile_not_saved') from None
    saved = bookmarks.read().get(args.saved)
    _require(saved is not None, 'profile_not_saved')
    spec, stamps = ssh_port_panel._profile(args.saved, windows)
    vars(args).update(spec)
    return saved, stamps, (str(bookmarks.path), stamp)


def _profile_plan(args, windows, saved_profile):
    if args.journal:
        args.host_review += (args.journal.review,)
    plan = ssh_port._plan(args, windows)
    if saved_profile:
        saved, stamps, bookmark = saved_profile
        plan['stamps'] += stamps
        _require(saved == dict(ssh_port_saved.binding(args, plan), https=saved['https']), 'review_changed')
        plan['stamps'] += (bookmark,)
        _require(ssh_port._same(plan), 'review_changed')
    if args.journal:
        args.journal.load(plan['receipt_key'], lambda s: _receipt(args, plan, s), args.checking_closure)
    return plan


def _run(args, windows=None):
    name = args.journal_name or args.check_journal
    if name and sys.platform == 'win32' and args.data is None:
        # The default layout resolves an environment override, which can
        # follow a junction or contact a remote share before the drive check.
        from proxy_workbench.desktop.profile import DATA_ENV

        if override := os.environ.get(DATA_ENV):
            args.data = Path(override)
    args.data = args.data or paths.default_data()
    args.journal = None
    if name:
        if sys.platform == 'win32':
            from .host_journal_windows import WindowsJournal

            args.journal = WindowsJournal(args.data, name, args.saved, windows)
        else:
            from .host_journal import Journal

            args.journal = Journal(args.data, name, args.saved)
    saved_profile = _saved_profile(args, windows) if args.saved else None
    if args.checking_closure:
        return _check_closure(args, windows, saved_profile)
    _require(30 <= args.seconds <= 3600 and 1024 <= args.port <= 65535 and 1024 <= args.https_port <= 65535
             and len({args.ssh_port, args.port, args.https_port}) == 3)
    _require(len(args.tls_name) <= 140 and vpn_nodes.hostname(args.tls_name) == args.tls_name)
    # token_urlsafe(32) always emits 43 URL-safe ASCII characters.
    _invite_link(f'https://{args.tls_name}:{args.https_port}/profiles/' + 'x' * 43, args.subscription_format)
    _require(args.allow.endswith(':443') and '=' in args.allow
             and vpn_nodes.hostname(args.allow.partition('=')[0]) != args.tls_name)
    path, arch, pin, blob, archive_stamp = _archive(args.core_archive)
    output, parent = device_bundle._destination(args.output)
    policy = _policy(args)
    args.client_pin = vpn_distribution.resolve_pinned(args.data) if args.check_nodes else None
    service_check = [str(part) for part in args.client_pin] if args.client_pin else None
    args.host_review = (str(path), arch, pin, str(output), parent.st_dev, parent.st_ino, policy,
                        str(args.data.resolve()), service_check, args.tls_name, args.https_port, args.subscription_format,
                        hashlib.sha256(ssh_host_worker.PROGRAM.encode()).hexdigest())
    if args.saved:
        args.host_review += ('saved-host-v1', args.saved, *saved_profile[1:], archive_stamp)
    if args.require_all_nodes:
        args.host_review += ('require-all-nodes-v1',)
    if args.check_subscription:
        args.subscription_client, args.subscription_stamps = _review_clients(args)
        args.host_review += ('subscription-validator-v1', args.subscription_client, args.subscription_stamps)
    plan = _profile_plan(args, windows, saved_profile)
    if args.check_subscription:
        plan['stamps'] += args.subscription_stamps
        _require(ssh_port._same(plan), 'review_changed')
    if args.saved:
        plan['stamps'] += ((str(path), archive_stamp),)
        _require(ssh_port._same(plan), 'review_changed')
    _require(plan['address'] != args.server and plan['service'] == 443, 'invalid_destination')
    if args.confirm is None:
        _require(not any((args.confirm_owner, args.confirm_credentials, args.confirm_deploy)))
        print(json.dumps(dict(state='preview', host_fingerprint=plan['fingerprint'], server=args.server,
                              **({'profile': args.saved} if args.saved else {}),
                              **(dict(journal=args.journal.name, journal_row=len(args.journal.entries) + 1)
                                 if args.journal else {}),
                              user=args.user, ssh_port=args.ssh_port, destination=args.allow, tls_name=args.tls_name,
                              tcp_port=args.port, udp_port=args.port, subscription_port=args.https_port,
                              subscription_format=args.subscription_format,
                              linux_arch=arch, core_version=ssh_host_worker.VERSION, core_sha256=pin,
                              seconds=args.seconds, output=str(output), confirm=plan['review'], system_routes=False,
                              service_requests=2 if args.check_nodes else 0,
                              **(dict(all_nodes_required=True) if args.require_all_nodes else {}),
                              client_version=args.client_pin[2] if args.client_pin else None,
                              **(dict(subscription_client=args.subscription_client)
                                 if args.check_subscription else {}))))
        return 0
    _require(args.confirm_owner and args.confirm_credentials and args.confirm_deploy and
             (not args.check_subscription or args.confirm_client_check), 'confirmation_required')
    try:
        with (args.journal.exclusive() if args.journal else nullcontext(),
              tempfile.TemporaryDirectory(prefix='pwb-ssh-host-') as temp):
            asyncio.run(_session(args, plan, arch, blob, output, parent, Path(temp).resolve(), policy))
    except KeyboardInterrupt:
        session = getattr(args, 'closed_session', None)
        print(json.dumps(dict(state='interrupted', cleanup_confirmed=session is not None,
                              session=session, system_routes=False)), flush=True)
        return 130
    return 0


def run(argv):
    args = parser().parse_args(argv)
    if sys.platform == 'win32':
        from .port_windows import session
        with session() as windows:
            return _run(args, windows)
    return _run(args)
