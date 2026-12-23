"""Check macOS app routing or run approved HTTPS requests with a pinned Desktop profile."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from proxy_workbench.base import route_policy
from ..macos import app_routes as mac
from .. import distribution as vpn_distribution
from .app_routes_transport import _check_path, _check_target
from ..exits import Source, VpnError, parse_exit


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench app-routes', allow_abbrev=False, description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser(
        'check-mac', allow_abbrev=False, help='test PROCESS-NAME and run-mac on loopback',
        description='Test system curl and nc with synthetic profiles and the installed core. '
                    'No personal profile, proxy credentials or network access outside loopback.')
    check.add_argument('--data', action=_Once, type=Path, required=True, help='directory with pinned Mihomo')
    _add_run(commands, 'run-mac', 'macOS', mac.SYSTEM_APPS)
    plan = _client_parser(commands, 'run-mac-plan', 'run selected, pre-approved macOS HTTPS GETs in order')
    plan.add_argument('--plan', action=_Once, type=Path, required=True, help='private JSON request list')
    plan.add_argument('--plan-sha256', action=_Once, required=True, help='plan digest recorded at approval')
    plan.add_argument('--select', action='append', metavar='NAME', required=True,
                      help='one request name from the plan, repeat for each additional request')
    _add_run(commands, 'run-windows', 'Windows with a child python.exe', ())
    return parser


def _client_parser(commands, name, summary):
    run = commands.add_parser(
        name, allow_abbrev=False, help=summary,
        description=f'{summary}. Read one personal loopback proxy URI from redirected stdin. '
                    'Use a reviewed, password-free Desktop profile without DIRECT rules.')
    run.add_argument('--profile', action=_Once, type=Path, required=True, help='private workbench-apps.yaml')
    run.add_argument('--sha256', action=_Once, required=True, help='profile digest recorded at approval')
    run.add_argument('--data', action=_Once, type=Path, required=True, help='directory with pinned Mihomo')
    run.add_argument('--ca-file', action=_Once, type=Path, help='trusted PEM for this invocation only')
    run.add_argument('--confirm-owner', required=True, action='store_true',
                     help='I control and approve this exit, profile and all selected HTTPS destinations')
    run.add_argument('--confirm-credentials', action='store_true',
                     help='allow proxy credentials from stdin in the temporary core configuration')
    return run


def _add_run(commands, name, platform, apps):
    run = _client_parser(commands, name, f'one verified HTTPS GET on {platform}')
    if apps:
        run.add_argument('--app', action=_Once, choices=apps, required=True)
    else:
        run.set_defaults(app='python.exe')
    run.add_argument('--target', action=_Once, required=True, metavar='IPV4', help='HTTPS service address')
    run.add_argument('--port', action=_Once, type=int, help='HTTPS port (default 443)')
    run.add_argument('--path', action=_Once, help='public request path without query or fragment (default /)')


def _read_plan(path, digest):
    with vpn_distribution._read(vpn_distribution._local(path)) as (stream, info):
        if not 0 < info.st_size <= 64 * 1024:
            raise VpnError('invalid_plan')
        raw = stream.read(info.st_size + 1)
    if len(raw) != info.st_size or hashlib.sha256(raw).hexdigest() != digest.lower():
        raise VpnError('plan_mismatch')
    return raw


def _requests(args, exit_):
    """Validate the entire plan and selection before launching the first child."""
    mac._require_macos_user()
    raw = _read_plan(args.plan, args.plan_sha256)
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (ValueError, RecursionError):
        raise VpnError('invalid_plan') from None
    fields = {'profile_sha256', 'requests'}
    if args.ca_file is not None:
        fields.add('ca_sha256')
    if type(doc) is not dict or set(doc) != fields:
        raise VpnError('invalid_plan')
    for key in fields - {'requests'}:
        if type(doc[key]) is not str or not re.fullmatch('[a-fA-F0-9]{64}', doc[key]):
            raise VpnError('invalid_plan')
    if doc['profile_sha256'].lower() != args.sha256.lower():
        raise VpnError('profile_mismatch')
    requests = doc['requests']
    if type(requests) is not dict or not 1 <= len(requests) <= 16:
        raise VpnError('invalid_plan')
    for name, item in requests.items():
        if (not re.fullmatch('[a-z][a-z0-9_-]{0,31}', name)
                or type(item) is not dict or set(item) != {'app', 'target', 'port', 'path'}):
            raise VpnError('invalid_plan')
        _check_target(item['target'], item['port'])
        _check_path(item['path'])
        # curl can normalize dot segments before sending the GET.
        if '//' in item['path'] or {'.', '..'}.intersection(item['path'].split('/')):
            raise VpnError('invalid_target')
    selected = set(args.select)
    if len(args.select) != len(selected) or not selected.issubset(requests):
        raise VpnError('invalid_selection')
    apps = [item['app'] for item in requests.values()]
    mac._approve_clients(args.profile, args.sha256, exit_, apps, args.confirm_credentials)
    return [requests[name] for name in args.select], doc.get('ca_sha256')


def _mac_get(args, exit_, app, target, port, path, **options):
    status, body = mac.run_export(args.data, exit_, args.profile, app, target, port, path, **options)
    return dict(app=app, status=status, bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest())


def _run_plan(args, exit_, options):
    requests, ca_sha256 = _requests(args, exit_)
    results = []
    for item in requests:
        try:
            # Use only the validated snapshot. Stop if the approved file has
            # changed between launches. Each run also rechecks profile and CA.
            if results:
                _read_plan(args.plan, args.plan_sha256)
            results.append(_mac_get(args, exit_, **item, ca_sha256=ca_sha256, **options))
        except (VpnError, OSError, UnicodeError) as exc:
            code = exc.code if isinstance(exc, VpnError) else 'client_failed'
            return dict(ok=False, code=code, failed_index=len(results) + 1, results=results)
    return dict(ok=True, results=results)


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.command == 'check-mac':
            from .app_routes_probe import check_macos
            report = check_macos(args.data)
            print(json.dumps(report))
            return 0 if report['ok'] else 1
        if sys.stdin is None or sys.stdin.isatty():
            raise VpnError('private_input_required')
        uri = sys.stdin.read(4099).removesuffix('\n').removesuffix('\r')
        exit_ = parse_exit(uri, source=Source.OWNER_APPROVED)
        options = dict(sha256=args.sha256, ca_file=args.ca_file, confirm_credentials=args.confirm_credentials)
        if args.command == 'run-mac-plan':
            report = _run_plan(args, exit_, options)
        else:
            port = 443 if args.port is None else args.port
            path = '/' if args.path is None else args.path
            if args.command == 'run-windows':
                from ..windows import app_routes as windows
                status, size, digest = windows.run_export(
                    args.data, exit_, args.profile, args.target, port, path, **options)
                report = dict(ok=True, app=args.app, status=status, bytes=size, body_sha256=digest)
            else:
                report = dict(ok=True, **_mac_get(args, exit_, args.app, args.target, port, path, **options))
    except VpnError as exc:
        report = dict(ok=False, code=exc.code)
    except (OSError, UnicodeError):
        report = dict(ok=False, code='client_failed')
    print(json.dumps(report))
    return 0 if report['ok'] else 2
