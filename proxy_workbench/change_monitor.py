"""Check a personal listener, prepare changedetection.io or monitor one owned page with Crawl4AI or Firecrawl."""
from __future__ import annotations

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import socket
import sys

from . import corporate_bundle, gateway, route_policy


_HOST = '127.0.0.1'
_LIMIT = 16384


class MonitorError(ValueError):
    """Fixed codes only. No local paths, upstream identities or response bodies."""


def _check(port):
    # The personal listener never loads a public generation or lists a top
    # upstream. These counters are a compatibility check, not proof of identity.
    try:
        with closing(HTTPConnection(_HOST, port, timeout=2)) as conn:
            conn.request('GET', '/status', headers={'Connection': 'close'})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise MonitorError('gateway_unavailable')
                payload = response.read(_LIMIT + 1)
        if len(payload) > _LIMIT:
            raise MonitorError('invalid_status')
        state = json.loads(payload.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (not isinstance(state, dict)
                or any(type(state.get(k)) is not int or state[k] != 1 for k in ('available', 'proxies'))
                or state.get('generation', False) is not None
                or state.get('binding') != gateway.Binding().as_dict()
                or state.get('quarantine_state') != 'not_applicable'
                or state.get('top') != []):
            raise MonitorError('personal_listener_required')
    except MonitorError:
        raise
    except (OSError, HTTPException):
        raise MonitorError('gateway_unavailable') from None
    except (ValueError, RecursionError):
        raise MonitorError('invalid_status') from None


def _compose_settings(root, parent, target, ui_port):
    # Publish the launch settings last. A failed setup is never reused.
    with corporate_bundle._directory(root) as fd:
        if not os.path.samestat(parent, os.fstat(fd)):
            raise MonitorError('unsafe_output')
        os.mkdir('datastore', 0o700, dir_fd=fd)
    settings = (f"COMPOSE_PROJECT_NAME=pwb-monitor-{os.urandom(8).hex()}\n"
                f"MONITOR_DATA='{root}/datastore'\nMONITOR_PROXIES='{target}'\n"
                f"MONITOR_UID={os.geteuid()}\nMONITOR_GID={os.getegid()}\n"
                f"MONITOR_UI_PORT={ui_port}\n")
    corporate_bundle.publish_private_file(root / 'monitor.env', settings.encode('utf-8'),
                                          expected_parent=parent)


def prepare(port: int, *, confirmed=False, output=None, reuse_seconds=300, compose_dir=None):
    """Check readiness and optionally prepare a file or a local Compose project."""
    if confirmed is not True:
        raise MonitorError('personal_confirmation_required')
    if type(port) is not int or not 1024 <= port <= 65535:
        raise MonitorError('invalid_port')
    if type(reuse_seconds) is not int or not 60 <= reuse_seconds <= 86400:
        raise MonitorError('invalid_interval')
    if compose_dir is not None and output is not None:
        raise MonitorError('invalid_arguments')
    try:
        if compose_dir is not None:
            if os.name != 'posix' or os.geteuid() == 0:
                raise MonitorError('non_root_user_required')
            # Compose reads single-quoted literal paths from the private env file.
            root = corporate_bundle.local_path(compose_dir)
            if "'" in str(root) or '\\' in str(root):
                raise MonitorError('unsafe_output')
            output = root / 'proxies.json'
        if output is not None:
            target = corporate_bundle.local_path(output)
            parent = target.parent.lstat()
            if (target.name != 'proxies.json' or
                    (os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022))):
                raise MonitorError('unsafe_output')
            if compose_dir is not None and (parent.st_mode & 0o077 or any(root.iterdir())):
                raise MonitorError('empty_private_directory_required')
            if os.path.lexists(target):
                raise MonitorError('output_exists')
        _check(port)
        url = f'http://{_HOST}:{port}'
        result = dict(ok=True, url=url, written=output is not None, identity_verified=False)
        if compose_dir is not None:
            with socket.socket() as probe:
                probe.bind((_HOST, 0))
                ui_port = probe.getsockname()[1]
            result['monitor_url'] = f'http://{_HOST}:{ui_port}'
        if output is not None:
            document = {'workbench-personal': {'label': 'Workbench personal', 'url': url,
                                                'reuse_time_minimum': reuse_seconds}}
            payload = (json.dumps(document, indent=2) + '\n').encode('ascii')
            corporate_bundle.publish_private_file(target, payload, expected_parent=parent)
        if compose_dir is not None:
            _compose_settings(root, parent, target, ui_port)
        return result
    except MonitorError:
        raise
    except FileExistsError:
        raise MonitorError('output_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise MonitorError('unsafe_output') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"ok":false,"code":"invalid_arguments"}\n')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench change-monitor', description=__doc__, allow_abbrev=False)
    parser.add_argument('--personal-port', type=int, action=_Once, required=True, help='Current port from My proxies')
    parser.add_argument('--confirm-personal', required=True, action='store_true',
                        help='I verified this port belongs to my dedicated personal gateway')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--output', type=Path, help='New proxies.json. Omit all destinations to check only.')
    destination.add_argument('--compose-dir', type=Path,
                             help='Prepare the Linux Compose example in an empty private directory')
    destination.add_argument('--crawl4ai', action=_Once, metavar='HTTPS_URL',
                             help='Check one owned page with a local offline Crawl4AI worker on Linux')
    destination.add_argument('--firecrawl', action=_Once, metavar='HTTPS_URL',
                             help='Check one owned page with the offline Firecrawl Markdown converter on Linux')
    parser.add_argument('--confirm-owner', action=_Once, metavar='HOST', help='Repeat the hostname you operate')
    parser.add_argument('--owner-meta', action=_Once, help='Expected public proxy-workbench-owner meta value')
    parser.add_argument('--baseline', action=_Once, metavar='SHA256',
                        help='Previous Markdown fingerprint from the same worker')
    parser.add_argument('--reuse-seconds', type=int, help='Minimum reuse delay (60 to 86400, default 300)')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.crawl4ai is not None or args.firecrawl is not None:
            from .change_monitor_crawl4ai import monitor
            if args.reuse_seconds is not None:
                raise MonitorError('invalid_arguments')
            engine, url = ('firecrawl', args.firecrawl) if args.firecrawl is not None else ('crawl4ai', args.crawl4ai)
            result = monitor(url, engine=engine, port=args.personal_port, confirmed=args.confirm_personal,
                             owner=args.confirm_owner, marker=args.owner_meta, baseline=args.baseline)
        else:
            if any(value is not None for value in (args.confirm_owner, args.owner_meta, args.baseline)):
                raise MonitorError('invalid_arguments')
            result = prepare(args.personal_port, confirmed=args.confirm_personal, output=args.output,
                             reuse_seconds=300 if args.reuse_seconds is None else args.reuse_seconds,
                             compose_dir=args.compose_dir)
    except MonitorError as exc:
        print(json.dumps(dict(ok=False, code=str(exc))), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    # Use the same MonitorError class as the optional page monitor.
    from .change_monitor import main as cli_main
    raise SystemExit(cli_main())
