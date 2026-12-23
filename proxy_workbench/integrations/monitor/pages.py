"""Check a personal listener, prepare changedetection.io or monitor owned pages with Crawl4AI or Firecrawl."""
from __future__ import annotations

import argparse
from contextlib import closing, ExitStack, suppress
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys
import time

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.gateway import server as gateway


_HOST = '127.0.0.1'
_LIMIT = 16384
_STATE = 'markdown.sha256'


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


def _compose_settings(root, parent, target, ui_port, pages, proxy_payload):
    # Publish the launch settings last. A failed setup is never reused.
    with corporate_bundle._directory(root) as fd:
        if not os.path.samestat(parent, os.fstat(fd)):
            raise MonitorError('unsafe_output')
        os.mkdir('datastore', 0o700, dir_fd=fd)
        data = os.stat('datastore', dir_fd=fd, follow_symlinks=False)
    settings = (f"COMPOSE_PROJECT_NAME=pwb-monitor-{os.urandom(8).hex()}\n"
                f"MONITOR_DATA='{root}/datastore'\nMONITOR_PROXIES='{target}'\n"
                f"MONITOR_UID={os.geteuid()}\nMONITOR_GID={os.getegid()}\n"
                f"MONITOR_UI_PORT={ui_port}\n")
    digest = None
    if pages:
        seed = (json.dumps(pages) + '\n').encode('ascii')
        corporate_bundle.publish_private_file(root / 'datastore' / 'workbench-pages.json', seed,
                                              expected_parent=data)
        digest = hashlib.sha256(proxy_payload + seed).hexdigest()
        settings += 'MONITOR_WATCH_SHA256=' + digest + '\n'
    corporate_bundle.publish_private_file(root / 'monitor.env', settings.encode('utf-8'),
                                          expected_parent=parent)
    return digest


class _Route:
    """Pin one approval across readiness, the HTTPS fetch and offline work."""

    def __init__(self, port, confirmed, desktop, owner):
        if confirmed is not True:
            raise MonitorError('personal_confirmation_required')
        self.meter = None
        self.desktop = desktop
        self.owner = owner
        if desktop is not None:
            from .desktop import AssignedMeter, DesktopSession, TrustedSession
            if port is not None or not isinstance(desktop, DesktopSession):
                raise MonitorError('invalid_arguments')
            port, self.limits = desktop.approved_route(owner)
            self.binding = ['desktop', desktop.access_id, port, self.limits]
            if isinstance(desktop, TrustedSession):
                self.meter = AssignedMeter(desktop, owner, f'http://{_HOST}:{port}', self.limits['device_budget'])
                # Between commands the grant and balance may change. The
                # owner's approved assignment and port must stay the same.
                self.binding = ['trusted-port', port, desktop.assignment, self.meter.mapping]
        else:
            if type(port) is not int or not 1024 <= port <= 65535:
                raise MonitorError('invalid_port')
            self.binding = port
        self.port = port
        self.url = f'http://{_HOST}:{port}'

    def verify(self):
        if self.desktop is not None and self.desktop.approved_route(self.owner) != (self.port, self.limits):
            raise MonitorError('personal_route_changed')
        if self.meter:
            self.meter.verify()

    def report(self):
        return self.meter.report() if self.meter else {}

    def ready(self):
        _check(self.port)
        self.verify()


def prepare(port: int | None = None, *, confirmed=False, output=None, reuse_seconds=300, compose_dir=None,
            desktop=None, owner=None, pages=(), marker=None, checks=None, confirm_periodic=False, compose_worker=None):
    """Check readiness and optionally prepare a file or a local Compose project."""
    if pages:
        from .crawl4ai import checked_html, validate_pages
        if desktop is None or compose_dir is None or not isinstance(pages, (tuple, list)) or len(pages) > 5:
            raise MonitorError('invalid_arguments')
        validate_pages(pages, owner, marker)
        # add_watch treats these as a remote configuration import, even while paused.
        if any(page.startswith('https://changedetection.io/share/') for page in pages):
            raise MonitorError('owned_page_required')
    elif marker is not None:
        raise MonitorError('invalid_arguments')
    if desktop is None and owner is not None:
        raise MonitorError('invalid_arguments')
    if type(reuse_seconds) is not int or not 60 <= reuse_seconds <= 86400:
        raise MonitorError('invalid_interval')
    if compose_dir is not None and output is not None:
        raise MonitorError('invalid_arguments')
    periodic = checks is not None
    if periodic or confirm_periodic or compose_worker is not None:
        if (type(checks) is not int or not 2 <= checks <= 12 or confirm_periodic is not True
                or len(pages) != 1 or compose_worker is None or not 300 <= reuse_seconds <= 3600):
            raise MonitorError('invalid_arguments')
        if sys.platform != 'linux':
            raise MonitorError('linux_non_root_required')
    stack = ExitStack()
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
        if periodic:
            from .compose import worker
            snapshot = stack.enter_context(worker('changedetection', 'dgtlmoon/changedetection.io:0.71.3',
                                                  compose_worker, monitor_dir=root))
        route = _Route(port, confirmed, desktop, owner)
        if pages:
            for index, page in enumerate(pages):
                body = checked_html(route, page, marker, delay=index > 0)
        else:
            route.ready()
        result = dict(ok=True, url=route.url, written=output is not None, identity_verified=desktop is not None)
        if compose_dir is not None:
            with socket.socket() as probe:
                probe.bind((_HOST, 0))
                ui_port = probe.getsockname()[1]
            result['monitor_url'] = f'http://{_HOST}:{ui_port}'
        if output is not None:
            document = {'workbench-personal': {'label': 'Workbench personal', 'url': route.url,
                                                'reuse_time_minimum': reuse_seconds}}
            payload = (json.dumps(document, indent=2) + '\n').encode('ascii')
            corporate_bundle.publish_private_file(target, payload, expected_parent=parent)
        if compose_dir is not None:
            if pages:
                route.verify()
                result['watches'] = len(pages)
            digest = _compose_settings(root, parent, target, ui_port, pages, payload)
            if periodic:
                previous = None
                changes = 0
                for index in range(checks):
                    if index:
                        time.sleep(reuse_seconds)
                        route.verify()
                        body = checked_html(route, page, marker, delay=False)
                    route.verify()
                    header = json.dumps([digest, previous]).encode('ascii') + b'\n'
                    current = snapshot(header + body)
                    route.verify()
                    changes += int(previous is not None and current != previous)
                    previous = current
                result.update(checks=checks, changes=changes, paused=True)
        if output is not None and not periodic:
            route.verify()
        result.update(route.report())
        return result
    except MonitorError:
        raise
    except FileExistsError:
        raise MonitorError('output_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise MonitorError('unsafe_output') from None
    finally:
        stack.close()


def _record(config, digest):
    # Bind the fingerprint to the exact check without writing the settings.
    raw = json.dumps(['monitor-v1', config, digest], separators=(',', ':')).encode('ascii')
    return f'{digest} {hashlib.sha256(raw).hexdigest()}\n'.encode('ascii')


def _previous(directory, root, configs):
    current = os.fstat(directory)
    if (current.st_uid != os.geteuid() or stat.S_IMODE(current.st_mode) != 0o700
            or not os.path.samestat(current, corporate_bundle.local_path(root).lstat())):
        raise MonitorError('unsafe_state')
    with os.scandir(directory) as entries:
        if any(entry.name != _STATE for entry in entries):
            raise MonitorError('dedicated_state_directory_required')
    try:
        info = os.stat(_STATE, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise MonitorError('unsafe_state')
    fd = os.open(_STATE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        if not os.path.samestat(info, os.fstat(fd)):
            raise MonitorError('unsafe_state')
        raw = stream.read(130 * len(configs) + 1)
    records = raw.splitlines(keepends=True)
    if not records or any(not re.fullmatch(rb'[a-f0-9]{64} [a-f0-9]{64}\n', row) for row in records):
        raise MonitorError('invalid_state')
    if len(records) != len(configs):
        raise MonitorError('state_mismatch')
    previous = {}
    for url, record in zip(sorted(configs), records):
        digest = record[:64].decode('ascii')
        if not hmac.compare_digest(_record(configs[url], digest), record):
            raise MonitorError('state_mismatch')
        previous[url] = digest
    return previous


def _save(directory, content, *, initial):
    stage = '.monitor-' + os.urandom(16).hex()
    created = {}
    try:
        corporate_bundle._write(directory, stage, content, created)
        info = os.stat(stage, dir_fd=directory, follow_symlinks=False)
        if (not os.path.samestat(info, created[stage]) or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != len(content)):
            raise MonitorError('unsafe_state')
        if initial:
            corporate_bundle._publish(directory, stage, _STATE)
        else:
            os.replace(stage, _STATE, src_dir_fd=directory, dst_dir_fd=directory)
    finally:
        if stage in created:
            with suppress(OSError):
                if os.path.samestat(created[stage], os.stat(stage, dir_fd=directory, follow_symlinks=False)):
                    os.unlink(stage, dir_fd=directory)


def watch(state_dir, configs, measure):
    """Check in command order, but persist in URL order in one atomic replacement."""
    if os.name != 'posix':
        raise MonitorError('state_unavailable')
    import fcntl
    try:
        root = corporate_bundle.local_path(state_dir)
        with corporate_bundle._directory(root) as directory:
            try:
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise MonitorError('state_busy') from None
            previous = _previous(directory, root, configs)
            digests = measure()
            if digests.keys() != configs.keys():
                raise MonitorError('incomplete_result')
            if _previous(directory, root, configs) != previous:
                raise MonitorError('state_conflict')
            if digests != previous:
                content = b''.join(_record(configs[url], digests[url]) for url in sorted(configs))
                _save(directory, content, initial=previous is None)
            return digests, previous
    except MonitorError:
        raise
    except (OSError, ValueError, NotImplementedError):
        raise MonitorError('state_unavailable') from None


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
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--personal-port', type=int, action=_Once, help='Current port from My proxies')
    source.add_argument('--desktop-stdin', action='store_true',
                        help='Read trusted Desktop session JSON from a private pipe. Requires --confirm-owner')
    parser.add_argument('--trusted-port', action='store_true',
                        help='Pin a reviewed two-exit Desktop assignment. Include port and assignment on stdin')
    parser.add_argument('--confirm-personal', required=True, action='store_true',
                        help='I approve using my selected dedicated personal gateway')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--output', type=Path, help='New proxies.json. Omit all destinations to check only.')
    destination.add_argument('--compose-dir', type=Path, action=_Once,
                             help='Prepare the Linux Compose example in an empty private directory')
    destination.add_argument('--client-settings', action=_Once, choices=('crawl4ai', 'firecrawl'),
                             help='Return the confirmed loopback proxy setting for a local client. Requires Desktop')
    destination.add_argument('--crawl4ai', action=_Once, metavar='HTTPS_URL',
                             help='Check one owned page with a local offline Crawl4AI worker on Linux')
    destination.add_argument('--firecrawl', action=_Once, metavar='HTTPS_URL',
                             help='Check one owned page with the offline Firecrawl Markdown converter on Linux')
    parser.add_argument('--changedetection', action=_Once, metavar='HTTPS_URL',
                        help='Prepare paused watches with --compose-dir, --desktop-stdin and --owner-meta')
    parser.add_argument('--checks', action=_Once, type=int,
                        help='Run 2 to 12 checks of one --changedetection page with --compose-worker')
    parser.add_argument('--confirm-periodic', action='store_true',
                        help='I approve repeated GETs and saving text history in this new private project')
    parser.add_argument('--compose-server', action='store_true',
                        help='Use the pinned self-hosted HTTP API in isolated Docker Compose. See server-images --help')
    parser.add_argument('--compose-worker', action=_Once, metavar='IMAGE_ID',
                        help='Use local Docker Compose instead of Podman, with a reviewed sha256: image ID')
    parser.add_argument('--also-page', action='append', metavar='HTTPS_URL',
                        help='Check another page on the same host in sequence (up to 4 more, use --state-dir or --changedetection)')
    parser.add_argument('--confirm-owner', action=_Once, metavar='HOST', help='Repeat the hostname you operate')
    parser.add_argument('--owner-meta', action=_Once, help='Expected public proxy-workbench-owner meta value')
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument('--baseline', action=_Once, metavar='SHA256',
                            help='Previous Markdown fingerprint from the same worker')
    comparison.add_argument('--state-dir', action=_Once, metavar='DIR',
                            help='Private directory for this watch. Save the last success and exit 3 on change')
    parser.add_argument('--reuse-seconds', type=int, help='Minimum reuse delay (60 to 86400, default 300)')
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['server-images']:
        from . import servers as change_monitor_servers
        return change_monitor_servers.manifest(argv[1:])
    args = _parser().parse_args(argv)
    try:
        if args.compose_server and (args.compose_worker is not None or not args.desktop_stdin
                                    or args.changedetection is not None
                                    or (args.firecrawl is None and args.crawl4ai is None)):
            raise MonitorError('invalid_arguments')
        desktop = None
        if args.trusted_port and not args.desktop_stdin:
            raise MonitorError('invalid_arguments')
        if args.desktop_stdin:
            from .desktop import DesktopSession, TrustedSession
            desktop = (TrustedSession if args.trusted_port else DesktopSession).from_stdin()
        if args.changedetection is None and (args.checks is not None or args.confirm_periodic):
            raise MonitorError('invalid_arguments')
        if args.changedetection is not None:
            if (args.compose_dir is None or desktop is None or args.state_dir is not None
                    or args.baseline is not None):
                raise MonitorError('invalid_arguments')
            result = prepare(confirmed=args.confirm_personal, compose_dir=args.compose_dir, desktop=desktop,
                             owner=args.confirm_owner, marker=args.owner_meta,
                             checks=args.checks, confirm_periodic=args.confirm_periodic,
                             compose_worker=args.compose_worker,
                             pages=(args.changedetection, *(args.also_page or ())),
                             reuse_seconds=300 if args.reuse_seconds is None else args.reuse_seconds)
        elif args.client_settings is not None:
            if (desktop is None or any(value is not None for value in (
                    args.reuse_seconds, args.owner_meta, args.also_page, args.compose_worker, args.baseline, args.state_dir))):
                raise MonitorError('invalid_arguments')
            route = _Route(None, args.confirm_personal, desktop, args.confirm_owner)
            route.ready()
            settings = ({'PROXY_SERVER': route.url} if args.client_settings == 'firecrawl'
                        else {'proxy_config': {'server': route.url}})
            result = dict(ok=True, identity_verified=True, client=args.client_settings, settings=settings,
                          **route.report())
        elif args.crawl4ai is not None or args.firecrawl is not None:
            from .crawl4ai import monitor
            if args.reuse_seconds is not None:
                raise MonitorError('invalid_arguments')
            engine, url = ('firecrawl', args.firecrawl) if args.firecrawl is not None else ('crawl4ai', args.crawl4ai)
            result = monitor(url, engine=engine, port=args.personal_port, confirmed=args.confirm_personal,
                             owner=args.confirm_owner, marker=args.owner_meta, baseline=args.baseline,
                             state_dir=args.state_dir, desktop=desktop, also_pages=args.also_page or (),
                             compose_worker=args.compose_worker, compose_server=args.compose_server)
        else:
            if any(value is not None for value in (args.owner_meta, args.baseline, args.state_dir, args.also_page,
                                                   args.compose_worker)):
                raise MonitorError('invalid_arguments')
            result = prepare(args.personal_port, confirmed=args.confirm_personal, output=args.output,
                             reuse_seconds=300 if args.reuse_seconds is None else args.reuse_seconds,
                             compose_dir=args.compose_dir, desktop=desktop, owner=args.confirm_owner)
    except MonitorError as exc:
        print(json.dumps(dict(ok=False, code=str(exc))), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 3 if args.state_dir is not None and result['changed'] else 0


if __name__ == '__main__':
    # Use the same MonitorError class as the optional page monitor.
    from .pages import main as cli_main
    raise SystemExit(cli_main())
