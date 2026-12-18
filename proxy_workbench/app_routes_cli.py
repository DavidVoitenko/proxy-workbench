"""Run one approved system client through a pinned Desktop application profile."""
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
    run = parser.add_subparsers(required=True).add_parser(
        'run-mac', allow_abbrev=False, help='one verified HTTPS GET on macOS',
        description='Read one personal loopback proxy URI from redirected stdin. '
                    'Use a reviewed, password-free Desktop profile without DIRECT rules.')
    run.add_argument('--profile', action=_Once, type=Path, required=True, help='private workbench-apps.yaml')
    run.add_argument('--sha256', action=_Once, required=True, help='profile digest recorded at approval')
    run.add_argument('--data', action=_Once, type=Path, required=True, help='directory with pinned Mihomo')
    run.add_argument('--app', action=_Once, choices=('curl', 'nc'), required=True)
    run.add_argument('--target', action=_Once, required=True, metavar='IPV4', help='HTTPS service address')
    run.add_argument('--port', action=_Once, type=int, help='HTTPS port (default 443)')
    run.add_argument('--path', action=_Once, help='public request path without query or fragment (default /)')
    run.add_argument('--ca-file', action=_Once, type=Path, help='trusted PEM for this request only')
    run.add_argument('--confirm-owner', required=True, action='store_true',
                     help='I control and approve this exit, profile and HTTPS destination')
    run.add_argument('--confirm-credentials', action='store_true',
                     help='allow proxy credentials from stdin in the temporary core configuration')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if sys.stdin is None or sys.stdin.isatty():
            raise VpnError('private_input_required')
        uri = sys.stdin.read(4099).removesuffix('\n').removesuffix('\r')
        exit_ = parse_exit(uri, source=Source.OWNER_APPROVED)
        status, body = mac.run_export(
            args.data, exit_, args.profile, args.app, args.target, 443 if args.port is None else args.port,
            '/' if args.path is None else args.path, sha256=args.sha256, ca_file=args.ca_file,
            confirm_credentials=args.confirm_credentials)
        report = dict(ok=True, app=args.app, status=status, bytes=len(body),
                      body_sha256=hashlib.sha256(body).hexdigest())
    except VpnError as exc:
        report = dict(ok=False, code=exc.code)
    except (OSError, UnicodeError):
        report = dict(ok=False, code='client_failed')
    print(json.dumps(report))
    return 0 if report['ok'] else 2
