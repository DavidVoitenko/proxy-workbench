"""One temporary pair of encrypted inputs on the owner's SSH host."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
from contextlib import suppress
import html
import json
import os
from pathlib import Path
import secrets
import shlex
import threading
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

from . import device_bundle, paths, proxytool, ssh_host_worker, ssh_port, ssh_port_saved, vpn_distribution, vpn_nodes
from .ssh_port import _require
from .vpn_exits import VpnError
from .wireguard_nm import _stamp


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
    for name, label in (('core-archive', 'TAR_GZ'), ('tls-name', 'HOSTNAME'), ('output', 'NEW_DIR')):
        result.add_argument('--' + name, metavar=label, required=True)
    result.add_argument('--port', required=True, type=int, help='same port for UDP and TCP on the Linux host')
    result.add_argument('--https-port', required=True, type=int, help='separate HTTPS subscription port')
    result.add_argument('--check-nodes', action='store_true',
                        help='also authorize one HTTPS HEAD / per node through installed Mihomo before export')
    result.add_argument('--data', type=Path)
    result.add_argument('--confirm-owner', action='store_true', help='approve this host and the one HTTPS service')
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
                    return path, arch, digest, raw, _stamp(info)
    raise VpnError('archive_mismatch')


def _policy(args):
    deny = proxytool.load_local_denylist(args.data)
    host, _, target = args.allow.partition('=')
    peers = [(args.server, args.ssh_port), (host, 443), (target.partition(':')[0], 443)]
    peers += [(name, port) for name in (args.tls_name, args.server) for port in (args.port, args.https_port)]
    _require(not deny.error and not deny.invalid and not any(
        deny.match(f'https://{name}:{port}') for name, port in peers), 'local_policy')
    return deny.digest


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
    body = base64.b64encode(raw).decode('ascii')
    # Require both import paths to agree before contacting the server.
    for value in (raw, body.encode('ascii')):
        parsed = vpn_nodes.parse(value)
        _require([entry.kind for entry in parsed] == ['hysteria2', 'ss']
                 and parsed[0].credential == secret and parsed[1].credential == psk, 'invalid_node_list')
    return dict(arch=arch, seconds=args.seconds, server=args.server, port=args.port,
                https_port=args.https_port, authority=authority, path=route, body=body,
                site=plan['label'], destination=plan['address'], quic=secret, tcp=psk), raw


def _files(settings, raw):
    from .telegram_profile import qr_script
    url = 'https://' + settings['authority'] + settings['path']
    _require(len(url) <= 210, 'qr_too_long')
    script, integrity = qr_script('telegram-batch')
    section = (f'<section><a href="{html.escape(url, quote=True)}">{html.escape(settings["authority"])}</a>'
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
{section}<script>{script}</script></body></html>"""
    return {'nodes.conf': raw, 'subscription.conf': (url + '\n').encode('ascii'),
            'invite.html': page.encode('utf-8')}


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
    return [*command, 'exec /usr/bin/python3 -I -u -c ' + shlex.quote(ssh_host_worker.PROGRAM)]


async def _check_subscription(settings, name):
    # Pin the numeric server used for SSH, but require normal certificate
    # validation and the published hostname for SNI and the HTTP authority.
    from .doctor_connectivity import _context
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
            _require(reply == (b'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nContent-Type: text/plain\r\n'
                               b'Connection: close\r\nContent-Length: ' + str(len(expected)).encode()
                               + b'\r\n\r\n'), 'subscription_failed')
            _require(hmac.compare_digest(await reader.readexactly(len(expected)), expected)
                     and not await reader.read(1), 'subscription_failed')
        finally:
            writer.close()


def _check_nodes(data, folder, raw, site, expected, stop):
    """Use the same policy, one-shot approval and TCP-only tests as node-port."""
    from . import node_port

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


async def _session(args, plan, arch, blob, output, parent, folder, policy):
    settings, raw = _settings(args, plan, arch)
    files = _files(settings, raw)
    command = _command(args, plan, folder)
    windows = plan['windows']

    def validate():
        _require(ssh_port._same(plan) and _policy(args) == policy, 'review_changed')

    validate()
    options = (dict(cwd=str(windows.exe.parent), creationflags=0x08000000,
                    env={'SystemRoot': str(windows.exe.parents[2])}) if windows else
               dict(cwd=folder, env={'HOME': str(folder), 'PATH': '/usr/bin:/bin'}, start_new_session=True))
    proc = await asyncio.create_subprocess_exec(*command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                stderr=subprocess.DEVNULL, close_fds=True, limit=4096, **options)
    ready = closed = False
    try:
        async with asyncio.timeout(120):
            validate()
            proc.stdin.write(json.dumps(settings, separators=(',', ':')).encode('ascii') + b'\n')
            for start in range(0, len(blob), 256 * 1024):
                # The remote worker cannot launch the core with a partial archive.
                if args.saved and start:
                    _require(ssh_port._same(plan), 'review_changed')
                proc.stdin.write(blob[start:start + 256 * 1024])
                await proc.stdin.drain()
            _require(await proc.stdout.readline() == b'ready\n', 'host_start_failed')
        ready = True
        start = time.monotonic()
        validate()
        try:
            await _check_subscription(settings, args.tls_name)
        except (OSError, EOFError, ValueError, asyncio.LimitOverrunError):
            raise VpnError('subscription_failed') from None

        def live():
            validate()
            _require(proc.returncode is None and time.monotonic() - start < args.seconds, 'host_closed')

        checks = {}
        if args.check_nodes:
            live()
            stop = threading.Event()
            try:
                checks = await asyncio.to_thread(_check_nodes, args.data, folder, raw, plan['label'],
                                                 args.client_pin, stop)
            finally:
                stop.set()
        live()
        device_bundle._publish(output, parent, files, live)
        print(json.dumps(dict(state='serving', nodes=2, seconds=args.seconds, **checks,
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
                _require(closed and await proc.wait() == 0, 'host_disconnected')
                break
        print(json.dumps(dict(state='closed', system_routes=False)), flush=True)
    finally:
        proc.stdin.close()
        try:
            async with asyncio.timeout(8):
                if ready and not closed:
                    closed = await proc.stdout.readline() == b'closed\n'
                status = await proc.wait()
        except (OSError, TimeoutError, ValueError):
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                with suppress(TimeoutError):
                    await asyncio.wait_for(proc.wait(), 2)
            raise VpnError('cleanup_unconfirmed') from None
        if ready and (not closed or status):
            raise VpnError('cleanup_unconfirmed')


def _saved_profile(args, windows):
    from . import ssh_port_panel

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


def _run(args, windows=None):
    args.data = args.data or paths.default_data()
    if args.saved:
        saved, stamps, bookmark = _saved_profile(args, windows)
    _require(30 <= args.seconds <= 3600 and 1024 <= args.port <= 65535 and 1024 <= args.https_port <= 65535
             and len({args.ssh_port, args.port, args.https_port}) == 3)
    _require(len(args.tls_name) <= 140 and vpn_nodes.hostname(args.tls_name) == args.tls_name)
    _require(args.allow.endswith(':443') and '=' in args.allow
             and vpn_nodes.hostname(args.allow.partition('=')[0]) != args.tls_name)
    path, arch, pin, blob, archive_stamp = _archive(args.core_archive)
    output, parent = device_bundle._destination(args.output)
    policy = _policy(args)
    args.client_pin = vpn_distribution.resolve_pinned(args.data) if args.check_nodes else None
    service_check = [str(part) for part in args.client_pin] if args.client_pin else None
    args.host_review = (str(path), arch, pin, str(output), parent.st_dev, parent.st_ino, policy,
                        str(args.data.resolve()), service_check, args.tls_name, args.https_port,
                        hashlib.sha256(ssh_host_worker.PROGRAM.encode()).hexdigest())
    if args.saved:
        args.host_review += ('saved-host-v1', args.saved, stamps, bookmark, archive_stamp)
    plan = ssh_port._plan(args, windows)
    if args.saved:
        plan['stamps'] += stamps
        _require(saved == dict(ssh_port_saved.binding(args, plan), https=saved['https']), 'review_changed')
        plan['stamps'] += (bookmark, (str(path), archive_stamp))
        _require(ssh_port._same(plan), 'review_changed')
    _require(plan['address'] != args.server and plan['service'] == 443, 'invalid_destination')
    if args.confirm is None:
        _require(not any((args.confirm_owner, args.confirm_credentials, args.confirm_deploy)))
        print(json.dumps(dict(state='preview', host_fingerprint=plan['fingerprint'], server=args.server,
                              **({'profile': args.saved} if args.saved else {}),
                              user=args.user, ssh_port=args.ssh_port, destination=args.allow, tls_name=args.tls_name,
                              tcp_port=args.port, udp_port=args.port, subscription_port=args.https_port,
                              linux_arch=arch, core_version=ssh_host_worker.VERSION, core_sha256=pin,
                              seconds=args.seconds, output=str(output), confirm=plan['review'], system_routes=False,
                              service_requests=2 if args.check_nodes else 0,
                              client_version=args.client_pin[2] if args.client_pin else None)))
        return 0
    _require(args.confirm_owner and args.confirm_credentials and args.confirm_deploy, 'confirmation_required')
    try:
        with tempfile.TemporaryDirectory(prefix='pwb-ssh-host-') as temp:
            asyncio.run(_session(args, plan, arch, blob, output, parent, Path(temp).resolve(), policy))
    except KeyboardInterrupt:
        print(json.dumps(dict(state='interrupted', system_routes=False)), flush=True)
        return 130
    return 0


def run(argv):
    args = parser().parse_args(argv)
    if sys.platform == 'win32':
        from .ssh_port_windows import session
        with session() as windows:
            return _run(args, windows)
    return _run(args)
