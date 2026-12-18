"""Check macOS app routing or run one approved client on Windows or macOS with a pinned Desktop profile."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from . import vpn_app_routes_macos as mac
from .vpn_exits import Source, VpnError, parse_exit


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
    _add_run(commands, 'run-mac', 'macOS', ('curl', 'nc'))
    _add_run(commands, 'run-windows', 'Windows with a child python.exe', ())
    return parser


def _add_run(commands, name, platform, apps):
    run = commands.add_parser(
        name, allow_abbrev=False, help=f'one verified HTTPS GET on {platform}',
        description='Read one personal loopback proxy URI from redirected stdin. '
                    'Use a reviewed, password-free Desktop profile without DIRECT rules.')
    run.add_argument('--profile', action=_Once, type=Path, required=True, help='private workbench-apps.yaml')
    run.add_argument('--sha256', action=_Once, required=True, help='profile digest recorded at approval')
    run.add_argument('--data', action=_Once, type=Path, required=True, help='directory with pinned Mihomo')
    if apps:
        run.add_argument('--app', action=_Once, choices=apps, required=True)
    else:
        run.set_defaults(app='python.exe')
    run.add_argument('--target', action=_Once, required=True, metavar='IPV4', help='HTTPS service address')
    run.add_argument('--port', action=_Once, type=int, help='HTTPS port (default 443)')
    run.add_argument('--path', action=_Once, help='public request path without query or fragment (default /)')
    run.add_argument('--ca-file', action=_Once, type=Path, help='trusted PEM for this request only')
    run.add_argument('--confirm-owner', required=True, action='store_true',
                     help='I control and approve this exit, profile and HTTPS destination')
    run.add_argument('--confirm-credentials', action='store_true',
                     help='allow proxy credentials from stdin in the temporary core configuration')


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.command == 'check-mac':
            from .vpn_app_routes_probe import check_macos
            report = check_macos(args.data)
            print(json.dumps(report))
            return 0 if report['ok'] else 1
        if sys.stdin is None or sys.stdin.isatty():
            raise VpnError('private_input_required')
        uri = sys.stdin.read(4099).removesuffix('\n').removesuffix('\r')
        exit_ = parse_exit(uri, source=Source.OWNER_APPROVED)
        port = 443 if args.port is None else args.port
        path = '/' if args.path is None else args.path
        options = dict(sha256=args.sha256, ca_file=args.ca_file, confirm_credentials=args.confirm_credentials)
        if args.command == 'run-windows':
            from . import vpn_app_routes_windows as windows
            status, size, digest = windows.run_export(
                args.data, exit_, args.profile, args.target, port, path, **options)
        else:
            status, body = mac.run_export(
                args.data, exit_, args.profile, args.app, args.target, port, path, **options)
            size, digest = len(body), hashlib.sha256(body).hexdigest()
        report = dict(ok=True, app=args.app, status=status, bytes=size, body_sha256=digest)
    except VpnError as exc:
        report = dict(ok=False, code=exc.code)
    except (OSError, UnicodeError):
        report = dict(ok=False, code='client_failed')
    print(json.dumps(report))
    return 0 if report['ok'] else 2
