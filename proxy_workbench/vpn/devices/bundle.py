"""Prepare or recheck private device profiles offline or with explicit local server tests."""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sys
from typing import NamedTuple

from proxy_workbench.base.held import patiently
from proxy_workbench.base import local_files as corporate_bundle
from . import bundle_check as device_bundle_check, bundle_running as device_bundle_running
from ..clients import policy_review as device_policy_review
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from .. import core as vpn_core, distribution as vpn_distribution
from ..clients import devices as vpn_devices
from ..exits import Source, VpnError, from_personal


_STRUCTURED = ('clash', 'sing-box')
_URI = ('links', 'base64')
_REMOTE_DNS = 'remote_dns_marker_not_representable'
_PROTOCOL_LIMIT = 'excluded_by_client_protocols'
_CHECKED_PROTOCOLS = ('http', 'https', 'socks5')
_MAX_CLIENTS = 16
_MAX_BYTES = device_policy_review._MAX_BYTES
_MAX_REQUIREMENTS = 4096
_MAX_MANIFEST = 32768  # Up to 1,000 source protocols and positions, plus 16 target policies.
_BUNDLE_ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError,
                  AttributeError, NotImplementedError, personal.PersonalError)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def _parser():
    parser = _Parser(prog='proxy-workbench device-bundle', description=__doc__, allow_abbrev=False,
                     epilog='Export requires --input, --input-format, --client and --output. '
                            'Use --recheck with --manifest-sha256 instead to verify a saved bundle.')
    parser.add_argument('--input', metavar='FILE', help='one private Workbench device file for export')
    parser.add_argument('--input-format', choices=tuple(vpn_devices.RENDERERS))
    parser.add_argument('--client', action='append', metavar='TARGET',
                        help='repeat for sing-box@VERSION, clash, hiddify, links or base64')
    parser.add_argument('--check-client', nargs=3, action='append', metavar=('TARGET', 'PATH', 'SHA256'),
                        help='pin a checker for each sing-box@VERSION, clash (Mihomo) and hiddify target '
                             '(use bundle-01/TARGET for separate batch checks)')
    parser.add_argument('--minimum-client', nargs=2, action='append', metavar=('TARGET', 'VERSION'),
                        help='require an approved X.Y.Z minimum for each pinned target '
                             '(use bundle-01/TARGET for separate batch minima)')
    parser.add_argument('--server-requirements', action='append', metavar='FILE',
                        help='check a local minClientVer policy against each approved client')
    parser.add_argument('--server-data', action='append', metavar='DIRECTORY',
                        help='probe the installed server core offline and include server.json in the bundle')
    parser.add_argument('--running-server', nargs=2, action='append', metavar=('PID', 'CONFIG'),
                        help='with --server-data on Linux, also query the running Mihomo version on '
                             'loopback using its private JSON config, even in preview')
    parser.add_argument('--confirm-running-exchange', action='store_true',
                        help='with --running-server in loopback-only Linux, test every pinned client through '
                             'the existing direct-mode HTTP mixed listener, even in preview')
    parser.add_argument('--confirm-running-protocols', action='store_true',
                        help='with --confirm-running-exchange, also require each profile protocol on the same '
                             'mixed listener (HTTP and SOCKS5 over TCP only, even in preview)')
    parser.add_argument('--server-minimum', nargs=2, action='append', metavar=('PROGRAM', 'VERSION'),
                        help='with --server-data, specify the server minimum for each program (mihomo, sing-box or hiddify-core)')
    parser.add_argument('--confirm-client-check', action='store_true',
                        help='allow pinned local programs to check private profiles offline, even in preview')
    parser.add_argument('--client-cache-mib', action='append', metavar='MIB',
                        help='cap verified executable bytes for offline matrices and rechecks '
                             f'(0–{device_bundle_check.MAX_CACHE_MIB} MiB, 0 streams SHA-256, default automatic)')
    parser.add_argument('--require-client-matrix', action='store_true',
                        help='require at least two distinct pinned client releases against one server policy '
                             'and fail even preview if any client cannot pass')
    parser.add_argument('--approve-omission', nargs=2, action='append', metavar=('RECORD', 'SHA256'),
                        help='with --require-client-matrix, repeat for each incompatible URI record '
                             'and its approval digest from the refused preview')
    parser.add_argument('--per-client-subsets', action='store_true',
                        help='with --require-client-matrix and URI input, review omissions per client')
    parser.add_argument('--client-protocols', nargs=2, action='append', metavar=('TARGET', 'PROTOCOLS'),
                        help='for subsets or their reissue, restrict TARGET (bundle-01/TARGET in a batch) to a comma-separated '
                             'subset of http,https,socks5')
    parser.add_argument('--approve-client-omission', nargs=3, action='append', metavar=('TARGET', 'RECORD', 'SHA256'),
                        help='approve one subset omission from export or reissue preview')
    parser.add_argument('--confirm-loopback-check', action='store_true',
                        help='with --server-data, require every client and protocol to pass a synthetic '
                             'exchange (HTTP, HTTPS and SOCKS5 over TCP, macOS or Linux, even in preview)')
    parser.add_argument('--output', metavar='DIRECTORY', help='new private directory for export')
    parser.add_argument('--with-manifest', action='store_true',
                        help='include a manifest and server snapshot from --server-data or --server-requirements')
    parser.add_argument('--recheck', action='append', metavar='DIRECTORY',
                        help='check saved profiles with pinned clients and an installed core or reviewed snapshot')
    parser.add_argument('--recheck-bundle', nargs=2, action='append', metavar=('DIRECTORY', 'SHA256'),
                        help='repeat for 2–16 saved bundles with trusted manifest digests and one server policy '
                             '(16 profiles total). Optional --confirm-loopback-check with --server-data, '
                             'or --running-server and --confirm-running-exchange on isolated Linux')
    parser.add_argument('--verify-files', action='store_true',
                        help='with --recheck or --recheck-bundle, verify saved files against trusted '
                             'manifests without executing clients or probing a server')
    parser.add_argument('--reissue', action='append', metavar='DIRECTORY',
                        help='with --recheck, preview a new complete bundle and write only with --confirm')
    parser.add_argument('--reissue-batch', action='append', metavar='DIRECTORY',
                        help='with --recheck-bundle, preview numbered bundles in one new directory '
                             'and publish them together only with --confirm')
    parser.add_argument('--manifest-sha256', action='append', metavar='SHA256',
                        help='for --recheck, trusted manifest digest from the approved preview')
    parser.add_argument('--confirm-owner', action='store_true', help='I reviewed and own all input accesses')
    parser.add_argument('--include-credentials', action='store_true', help='retain credentials in the selected files')
    parser.add_argument('--confirm-credentials', action='store_true',
                        help='I accept plaintext credentials in exported or checked files')
    parser.add_argument('--confirm', action='append', metavar='SHA256', help='write the exact plan returned by the preview')
    parser.add_argument('--table', action='store_true', help='print a compact table instead of JSON')
    return parser


class _Tag(NamedTuple):
    # A tag is only a selector reference for the structural parser. Never
    # substitute it for an Exit identity or an ownership decision.
    id: str


def _read(source, limit=_MAX_BYTES):
    with vpn_distribution._read(corporate_bundle.local_path(source), private=True) as (stream, info):
        if not 0 < info.st_size <= limit:
            raise VpnError('invalid_profile_size')
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise VpnError('changed_file')
    return data


def _selector_shape(doc, kind):
    clash = kind == 'clash'
    if clash:
        if (set(doc) != {'mode', 'allow-lan', 'ipv6', 'proxies', 'proxy-groups', 'rules'}
                or doc['allow-lan'] is not False or doc['ipv6'] is not False):
            raise ValueError
        members = doc['proxies']
        restricted = doc['rules'] != ['NETWORK,UDP,REJECT', 'MATCH,Personal']
    else:
        if set(doc) != {'outbounds', 'route'} or type(doc['outbounds']) is not list:
            raise ValueError
        members = doc['outbounds'][1:]
        restricted = doc['route'] != dict(final='Personal', rules=[dict(network='udp', action='reject')])
    return device_policy_review._members(members, clash=clash), restricted


def _selector(data, kind):
    doc = json.loads(data.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    tags, restricted = _selector_shape(doc, kind)
    policy = device_policy_review.policy_options(doc, kind) if restricted else None
    references = [_Tag(tag.removeprefix('exit-')) for tag in tags]
    try:
        # _records also verifies the canonical policy against the original bytes.
        records = vpn_devices._records(kind, data, references, **(policy or {}))
    except ValueError:
        raise VpnError('invalid_policy' if restricted else 'invalid_profile') from None
    entries = []
    for scheme, host, port, user, password in records:
        name = f'[{host}]' if ':' in host else host
        endpoint = personal.parse_entry(f'{scheme}://{name}:{port}').endpoint
        entries.append(personal.Entry(endpoint, user, password))
    return entries, references, policy


def _profile(data, kind):
    try:
        if kind in _STRUCTURED:
            entries, tags, policy = _selector(data, kind)
        else:
            tags, policy = None, None
            if kind == 'base64':
                decoded = base64.b64decode(data.removesuffix(b'\n'), validate=True)
                if base64.b64encode(decoded) + b'\n' != data:
                    raise ValueError
                data = decoded
            if not data.endswith(b'\n') or not 1 <= data.count(b'\n') <= personal.MAX_ROWS:
                raise ValueError
            entries = []
            for line in data[:-1].decode('utf-8').split('\n'):
                entry = personal.parse_entry(line)
                if entry.endpoint.url(entry if entry.username is not None else None) != line:
                    raise ValueError
                entries.append(entry)
        # This is called only after the owner has confirmed the entire file.
        pool = tuple(from_personal(entry, source=Source.OWNER_APPROVED) for entry in entries)
        vpn_devices._selection(pool)
        return pool, tags, policy
    except VpnError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        raise VpnError('invalid_profile') from None


def _protocols(pool):
    return sorted({item.entry.endpoint.scheme for item in pool})


def _target(value):
    if value in ('clash', 'hiddify', 'links', 'base64'):
        return value, None
    match = re.fullmatch(r'sing-box@(latest|current|v?[0-9]{1,3}(?:\.[0-9]{1,3}){0,2})', value)
    if not match:
        raise VpnError('invalid_client')
    target = exportsvc.singbox_target(match[1])
    if target.numeric is None:
        raise VpnError('invalid_client')
    return 'sing-box', '.'.join(map(str, target.numeric))


def _client_pins(args, targets):
    if bool(args.check_client) != args.confirm_client_check:
        raise VpnError('client_confirmation_required')
    if ('hiddify', None) in targets:
        if not args.check_client:
            raise VpnError('missing_client_pin')
        if args.confirm_loopback_check or args.confirm_running_exchange:
            raise VpnError('hiddify_exchange_unsupported')
    pins = {}
    if args.check_client:
        required = {target for target in targets if target[0] in device_bundle_check.BUNDLE_PROGRAMS}
        for value, path, digest in args.check_client:
            target = _target(value)
            if target not in required or target in pins:
                raise VpnError('invalid_client_pin')
            pins[target] = device_bundle_check.Pin(path, digest.lower(), snapshots=args.snapshots)
        if pins.keys() != required:
            raise VpnError('missing_client_pin')
    minimums = {}
    if args.minimum_client:
        for value, text in args.minimum_client:
            target = _target(value)
            if target not in pins or target in minimums:
                raise VpnError('invalid_client_minimum')
            minimums[target] = device_bundle_check.approved_minimum(target[0], text)
        if minimums.keys() != pins.keys():
            raise VpnError('missing_client_minimum')
    if args.require_client_matrix:
        if len(targets) < 2:
            raise VpnError('multiple_clients_required')
        if len(pins) != len(targets):
            raise VpnError('missing_client_pin')
        if not (args.server_data or args.server_requirements):
            raise VpnError('server_probe_required')
    return pins, minimums


def _batch_checks(args, saved):
    # Each option must cover a saved profile exactly once. A shared option
    # expands before duplicate detection, so a typo cannot silently override it.
    options = [argparse.Namespace(**(vars(args) | dict(check_client=[], minimum_client=[]))) for _ in saved]
    for field, error in [('check_client', 'invalid_client_pin'), ('minimum_client', 'invalid_client_minimum')]:
        for value, *rest in getattr(args, field) or ():
            prefix, _, label = value.rpartition('/')
            target = _target(label)
            if '/' in value:
                kind, version = target
                canonical = _client_label(dict(client=kind, version=version))
                if label != canonical or not re.fullmatch(r'bundle-[0-9]{2}', prefix):
                    raise VpnError(error)
            matched = False
            for index, (item, opts) in enumerate(zip(saved, options, strict=True), 1):
                if target in item.profiles and (not prefix or prefix == f'bundle-{index:02d}'):
                    getattr(opts, field).append([label, *rest])
                    matched = True
            if not matched:
                raise VpnError(error)
    if any(not opts.check_client for opts in options):
        raise VpnError('missing_client_pin')
    return [_client_pins(opts, item.profiles) for opts, item in zip(options, saved, strict=True)]


def _stamp(path):
    from proxy_workbench.workspace.guard import _stat_stamp

    return _stat_stamp(path.lstat())


def _server_requirements(source):
    try:
        path = corporate_bundle.local_path(source)
        stamp = _stamp(path)
        raw = _read(path, _MAX_REQUIREMENTS)
        return path, raw, parse_server_requirements(raw), stamp
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise VpnError('invalid_server_requirements') from None


def parse_server_requirements(raw: bytes) -> dict:
    """Apply the same policy to a browser-selected file and a private CLI snapshot."""
    try:
        if type(raw) is not bytes or not 0 < len(raw) <= _MAX_REQUIREMENTS:
            raise ValueError
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) != {'schema', 'serverVersion', 'minClientVer'}
                or type(doc['schema']) is not int or doc['schema'] != 1):
            raise ValueError
        device_bundle_check.release(doc['serverVersion'])
        limits = doc['minClientVer']
        if type(limits) is not dict or set(limits) - set(device_bundle_check.BUNDLE_PROGRAMS.values()):
            raise ValueError
        for text in limits.values():
            device_bundle_check.release(text)
        return doc
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_server_requirements') from None


@dataclass(frozen=True, repr=False)
class _Server:
    snapshot: dict
    path: Path | None
    raw: bytes | None
    directory: Path | None
    pin: device_bundle_check.Pin | None
    stamp: tuple | None
    running: device_bundle_running.Running | None = None
    running_protocols: bool = False

    @property
    def source(self):
        if self.running:
            return 'running_core'
        return 'installed_core' if self.pin else 'snapshot'

    def minimum(self, kind):
        name = device_bundle_check.BUNDLE_PROGRAMS[kind]
        return device_bundle_check.release(self.snapshot['minClientVer'][name])

    def recheck_running(self):
        if self.running:
            result = device_bundle_running.probe(self.running.pid, self.running.config, self.pin,
                                                 self.snapshot['serverVersion'],
                                                 exchange=self.running.exchange_port is not None)
            if self.running != result:
                raise VpnError('plan_changed')

    def check_exchange(self, kind, pin, report, protocols):
        if not self.running or self.running.exchange_port is None:
            return
        from . import bundle_loopback as device_bundle_loopback

        report['running_exchange'] = 'not_run'
        # Never drop the original HTTP check, including for a saved bundle
        # that already required it. Give each additional protocol its own client.
        results = dict.fromkeys(('http', *protocols) if self.running_protocols else ('http',), 'not_run')
        if self.running_protocols:
            report['running_exchange_protocols'] = results
        if report['status'] != 'passed':
            return
        for protocol in results:
            try:
                status = device_bundle_loopback.running_exchange(
                    kind, pin, report['installed_version'], self, protocol=protocol)
            except VpnError as exc:
                results[protocol] = exc.code
                raise
            results[protocol] = status
            if status != 'passed':
                report.update(status=status, running_exchange=status, compatibility='unverified')
                return
        report['running_exchange'] = 'passed'

    def recheck(self):
        if self.pin:
            current = device_bundle_check.server_core(self.directory, snapshots=self.pin.snapshots)
            if current != (self.pin, self.snapshot['serverVersion']):
                raise VpnError('plan_changed')
        self.recheck_running()
        if self.path and (_read(self.path, _MAX_REQUIREMENTS) != self.raw or _stamp(self.path) != self.stamp):
            raise VpnError('plan_changed')


def _server(args, targets, has_minimums):
    if args.confirm_running_exchange and not args.running_server:
        raise VpnError('running_server_required')
    if args.running_server:
        if len(args.running_server) != 1 or not re.fullmatch('[1-9][0-9]{0,6}', args.running_server[0][0]):
            raise VpnError('invalid_running_server')
        if sys.platform != 'linux':
            raise VpnError('running_server_unavailable')
    if (args.confirm_loopback_check or args.running_server) and not args.server_data:
        raise VpnError('server_probe_required')
    if not (args.server_requirements or args.server_data or args.server_minimum):
        return None
    if (len(args.server_requirements or []) > 1 or len(args.server_data or []) > 1
            or bool(args.server_data) != bool(args.server_minimum)
            or any(kind in _URI for kind, _ in targets)):
        raise VpnError('invalid_server_requirements')
    if not has_minimums:
        raise VpnError('missing_client_minimum')
    programs = device_bundle_check.BUNDLE_PROGRAMS
    required = {programs[kind] for kind, _ in targets}
    path = raw = doc = directory = pin = stamp = None
    if args.server_requirements:
        path, raw, doc, stamp = _server_requirements(args.server_requirements[0])
        if not required.issubset(doc['minClientVer']):
            raise VpnError('invalid_server_requirements')
    if args.server_data:
        limits = {}
        for program, text in args.server_minimum:
            if program not in required or program in limits:
                raise VpnError('invalid_server_requirements')
            try:
                device_bundle_check.release(text)
            except VpnError:
                raise VpnError('invalid_server_requirements') from None
            limits[program] = text
        if limits.keys() != required:
            raise VpnError('invalid_server_requirements')
        directory = corporate_bundle.local_path(args.server_data[0])
        pin, version = device_bundle_check.server_core(directory, snapshots=args.snapshots)
        current = dict(schema=1, serverVersion=version, minClientVer=limits)
        if doc is not None and doc != current:
            raise VpnError('stale_server_requirements')
        doc = current
    running = None
    if args.running_server:
        pid, config = args.running_server[0]
        running = device_bundle_running.probe(int(pid), config, pin, version, exchange=args.confirm_running_exchange)
        if args.confirm_running_exchange and running.exchange_port is None:
            raise VpnError('running_exchange_unsafe')
    return _Server(doc, path, raw, directory, pin, stamp, running, args.confirm_running_protocols)


def _keep_selector(data, kind, pool, tags):
    # Saved profiles may omit usernames. Recomputing exit IDs from the
    # remaining fields can change the default choice. Preserve every original
    # reference and its endpoint across the two manual selector formats.
    doc = json.loads(data, object_pairs_hook=route_policy.unique_fields)
    clash = kind == 'clash'
    members = doc['proxies'] if clash else doc['outbounds'][1:]
    field = 'name' if clash else 'tag'
    by_id = {row[field]: row for row in members}
    ordered = [by_id['exit-' + item.id] for item in pool]
    labels = ['exit-' + tag.id for tag in tags]
    for member, label in zip(ordered, labels, strict=True):
        member[field] = label
    if clash:
        doc['proxies'] = ordered
        doc['proxy-groups'][0]['proxies'] = labels
    else:
        doc['outbounds'][1:] = ordered
        doc['outbounds'][0].update(outbounds=labels, default=labels[0])
    return vpn_core._encode(doc).to_bytes()


def _render(kind, version, pool, tags, policy, credentials):
    options = dict(include_credentials=credentials, confirm=credentials)
    if version is not None:
        options['version'] = version
    if policy is not None:
        # A renderer cannot change the approved rules used to check its output.
        options.update(policy)
        options['destination_policy'] = route_policy.Policy(policy['destination_policy']).document()
    data = vpn_devices.RENDERERS[kind](pool, **options).to_bytes()
    if tags is not None and any(tag.id != item.id for tag, item in zip(tags, pool, strict=True)):
        # Reject extra choices before relabeling can remove them.
        if policy is not None:
            vpn_devices.verify_restricted_profile(kind, data, pool, credentials, policy['destination_policy'],
                                                  allowed_ports=policy.get('allowed_ports'))
        data = _keep_selector(data, kind, pool, tags)
    if len(data) > _MAX_BYTES:
        raise VpnError('render_mismatch')
    ordered = pool if tags is not None else sorted(pool, key=lambda x: x.id)
    expected = [vpn_devices._expected(kind, item, credentials) for item in ordered]
    try:
        records = vpn_devices._records(kind, data, tags or ordered, **(policy or {}))
    except vpn_devices._PARSE_ERRORS:
        raise VpnError('render_mismatch') from None
    if (records != expected
            or (version is not None and not exportsvc.check_singbox(json.loads(data), version)[0])):
        raise VpnError('render_mismatch')
    return data


def _filename(kind, version):
    if kind == 'hiddify':
        return 'hiddify.txt'
    return f'sing-box-{version}.json' if version else vpn_devices.FILENAMES[kind]


def _remote_dns_rows(pool):
    return [i for i, item in enumerate(pool, 1) if item.entry.endpoint.scheme == 'socks5h']


def _client(kind, version, pool, tags, policy, credentials):
    # Hiddify Core's default parser discards route rules in structured
    # profiles. Only plain URI inputs have no policy to lose.
    renderer = 'links' if kind == 'hiddify' else kind
    result = vpn_devices._transfer(renderer, pool, credentials, credentials, version, **(policy or {}))
    rejected = {key: [i + 1 for i in result['positions'][key]] for key in result['reasons']}
    if renderer in _URI and tags is not None and policy is None:
        # Even an unrestricted selector has an explicit UDP refusal.
        rejected['udp_policy_not_representable'] = list(range(1, len(pool) + 1))
    if kind in device_bundle_check.BUNDLE_PROGRAMS:
        remote = _remote_dns_rows(pool)
        if remote:
            rejected[_REMOTE_DNS] = remote
    # A per-record DNS diagnostic must not hide a separate group failure.
    if result['refusal'] and not result['reasons']:
        rejected[result['refusal']] = list(range(1, len(pool) + 1))
    data = None
    if not rejected:
        if tags is not None and result['identical']:
            # Omitting logins must not make the saved selector impossible to reopen.
            raise VpnError('duplicate_exit')
        data = _render(renderer, version, pool, tags, policy, credentials)
        # Round-tripping endpoints alone cannot detect an extra option.
        # Apply the input field allowlist to the final candidate too.
        if kind in _STRUCTURED:
            try:
                _selector_shape(json.loads(data, object_pairs_hook=route_policy.unique_fields), kind)
            except (ValueError, KeyError, TypeError, IndexError, personal.PersonalError):
                rejected['unreviewed_profile_fields'] = list(range(1, len(pool) + 1))
    denied = {number for positions in rejected.values() for number in positions}
    supported = sorted({item.entry.endpoint.scheme for i, item in enumerate(pool, 1) if i not in denied})
    row = dict(client=kind, version=version, supported_input_types=supported, rejected=rejected,
               rejected_records=sorted(denied), ready=not denied, filename=None)
    if denied or data is None:
        return row, None
    name = _filename(kind, version)
    row.update(filename=name, bytes=len(data))
    return row, data


def _destination(path):
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise VpnError('private_storage_unavailable')
    output = corporate_bundle.local_path(path)
    parent = output.parent.lstat()
    if os.path.lexists(output):
        raise VpnError('output_exists')
    if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
        raise VpnError('unsafe_permissions')
    return output, parent


@contextmanager
def _stage_directory(parent_fd, path, files, children=()):
    """Keep the directory open and remove only our own entries on failure."""
    from proxy_workbench.workspace import transfer

    ref = path if parent_fd is None else path.name
    os.mkdir(ref, 0o700, dir_fd=parent_fd)
    made = os.stat(ref, dir_fd=parent_fd, follow_symlinks=False)
    created = {}
    try:
        vpn_distribution._safe(made, directory=True)
        with corporate_bundle._directory(ref, parent_fd) as fd:
            if fd is not None and not os.path.samestat(made, os.fstat(fd)):
                raise VpnError('changed_directory')
            for name, content in files.items():
                transfer._write_exclusive(fd, path, name, content, created)

            def verify():
                if set(os.listdir(path if fd is None else fd)) != set(files).union(children):
                    raise VpnError('changed_directory')
                for name, saved in created.items():
                    entry = path / name if fd is None else name
                    current = os.stat(entry, dir_fd=fd, follow_symlinks=False)
                    vpn_distribution._safe(current)
                    if transfer._stat_stamp(saved) != transfer._stat_stamp(current):
                        raise VpnError('changed_file')
                    # Two writes can share a timestamp on a coarse filesystem.
                    # Check the approved bytes again after staging all siblings.
                    flags = (os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                             | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
                    with os.fdopen(patiently(lambda: os.open(entry, flags, dir_fd=fd)), 'rb') as handle:
                        opened = os.fstat(handle.fileno())
                        vpn_distribution._safe(opened)
                        if (not os.path.samestat(saved, opened)
                                or handle.read(len(files[name]) + 1) != files[name]
                                or transfer._stat_stamp(saved) != transfer._stat_stamp(os.fstat(handle.fileno()))):
                            raise VpnError('changed_file')
                if fd is not None:
                    os.fsync(fd)
                current = os.stat(ref, dir_fd=parent_fd, follow_symlinks=False)
                vpn_distribution._safe(current, directory=True)
                if not os.path.samestat(made, current):
                    raise VpnError('changed_directory')

            yield fd, verify
    except BaseException:
        transfer._cleanup_stage(parent_fd, ref, path, made, created)
        raise


def _publish(target, parent_info, files, recheck, *, bundles=None):
    from proxy_workbench.workspace import transfer

    parent = target.parent
    with corporate_bundle._directory(parent) as fd:
        if fd is not None and not os.path.samestat(parent_info, os.fstat(fd)):
            raise VpnError('changed_directory')
        stage = parent / ('.pwb-device-' + os.urandom(16).hex())
        bundles = bundles or {}
        try:
            with ExitStack() as stack:
                root, verify_root = stack.enter_context(_stage_directory(fd, stage, files, bundles))
                checks = []
                for name, contents in bundles.items():
                    _, verify = stack.enter_context(_stage_directory(root, stage / name, contents))
                    checks.append(verify)
                recheck()
                for verify in checks:
                    verify()
                verify_root()
                if not os.path.samestat(parent_info, _destination(target)[1]):
                    raise VpnError('changed_directory')
                corporate_bundle._publish(fd, stage if fd is None else stage.name,
                                          target if fd is None else target.name)
        except transfer.WorkspaceTransferError:
            raise VpnError('output_unavailable') from None


def _manifest(plan, files):
    profiles = {}
    limits = {}
    for row in plan['clients']:
        if row['ready']:
            # A reissue may advance the original sing-box target. The new
            # approved floor and target must both match the tested release.
            target = row['client']
            if target == 'sing-box':
                target += '@' + row['client_check']['installed_version']
            if plan.get('per_client_subsets'):
                limits[target] = row['client_protocols']
            profiles[target] = dict(installed=row['client_check']['installed_version'],
                                    sha256=hashlib.sha256(files[row['filename']]).hexdigest())
    doc = dict(schema='device-bundle-check/1', profiles=profiles,
               server_sha256=hashlib.sha256(files['server.json']).hexdigest())
    if limits:
        doc.update(schema='device-bundle-check/2',
                   per_client_subsets=dict(record_protocols=plan['record_protocols'],
                                           record_order=plan['record_order'], client_protocols=limits))
    # Keep installed-core manifests byte-compatible. Older readers should
    # reject unfamiliar sources rather than silently weaken the next check.
    if plan['server_source'] != 'installed_core':
        doc['server_source'] = plan['server_source']
    if plan.get('client_matrix_required'):
        doc['client_matrix_required'] = True
    if plan.get('loopback_required'):
        doc['loopback_required'] = True
    if plan.get('running_exchange_required'):
        doc['running_exchange_required'] = True
    if plan.get('running_protocols_required'):
        doc['running_protocols_required'] = True
    return vpn_core._encode(doc).to_bytes()


def _validate_selections(selection, labels):
    if type(selection) is not dict or set(selection) != {'record_protocols', 'record_order', 'client_protocols'}:
        raise ValueError
    protocols = selection['record_protocols']
    order = selection['record_order']
    limits = selection['client_protocols']
    if (type(protocols) is not list or not 1 <= len(protocols) <= personal.MAX_ROWS
            or any(protocol not in (*_CHECKED_PROTOCOLS, 'socks5h') for protocol in protocols)
            or type(order) is not list or any(type(i) is not int for i in order)
            or sorted(order) != list(range(1, len(protocols) + 1))
            or type(limits) is not dict or limits.keys() != labels.keys()):
        raise ValueError
    for allowed in limits.values():
        if (type(allowed) is not list or allowed != sorted(set(allowed))
                or not set(allowed).issubset(_CHECKED_PROTOCOLS) or not set(allowed).intersection(protocols)):
            raise ValueError


def _approved_profiles(raw, digest):
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest):
        raise VpnError('manifest_mismatch')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        source = 'installed_core'
        if type(doc) is dict and doc.get('server_source') in ('snapshot', 'running_core'):
            source = doc.pop('server_source')
        matrix = type(doc) is dict and doc.get('client_matrix_required') is True
        if matrix:
            del doc['client_matrix_required']
        loopback = type(doc) is dict and doc.get('loopback_required') is True
        if loopback and source != 'snapshot':
            del doc['loopback_required']
        exchange = type(doc) is dict and doc.get('running_exchange_required') is True
        if exchange and source == 'running_core':
            del doc['running_exchange_required']
        running_protocols = exchange and doc.get('running_protocols_required') is True
        if running_protocols:
            del doc['running_protocols_required']
        selection = None
        if matrix and doc['schema'] == 'device-bundle-check/2':
            selection = doc.pop('per_client_subsets')
            _validate_selections(selection, doc['profiles'])
        elif doc['schema'] != 'device-bundle-check/1' or len(raw) > 8192:
            raise ValueError
        if (set(doc) != {'schema', 'profiles', 'server_sha256'}
                or not re.fullmatch('[a-f0-9]{64}', doc['server_sha256'])
                or type(doc['profiles']) is not dict or not 1 <= len(doc['profiles']) <= _MAX_CLIENTS):
            raise ValueError
        profiles = {}
        for label, item in doc['profiles'].items():
            kind, version = _target(label)
            if (kind not in device_bundle_check.BUNDLE_PROGRAMS or set(item) != {'installed', 'sha256'}
                    or not re.fullmatch('[a-f0-9]{64}', item['sha256'])
                    or version and (label != 'sing-box@' + version or item['installed'] != version)):
                raise ValueError
            previous = device_bundle_check.approved_minimum(kind, item['installed'])
            profiles[kind, version] = previous, item['sha256']
        if matrix and len(profiles) < 2:
            raise ValueError
        return profiles, doc['server_sha256'], source, loopback, exchange, running_protocols, matrix, selection
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
        raise VpnError('invalid_manifest') from None


def _scan(folder, names):
    from proxy_workbench.delivery import offline_kit
    from proxy_workbench.workspace import guard as workspace_guard

    info = corporate_bundle.local_path(folder).lstat()
    vpn_distribution._safe(info, directory=True)
    files, unexpected = offline_kit._inventory(folder, names)
    return workspace_guard._stat_stamp(info), files, unexpected


def _inventory(folder, names):
    stamp, files, unexpected = _scan(folder, names)
    if unexpected:
        raise VpnError('unexpected_file')
    if files.keys() != names:
        raise VpnError('missing_file')
    return stamp, files


def _client_outcome(rows, matrix):
    checks = [row['client_check'] for row in rows]
    if any(check['compatibility'] == 'incompatible' for check in checks):
        return 'client_incompatible'
    if any(check['status'] != 'passed' or check['compatibility'] != 'compatible' for check in checks):
        return 'client_unverified'
    # Two previously distinct sing-box labels can now refer to the same release.
    if matrix and len({(c['program'], c['installed_version']) for c in checks}) != len(checks):
        return 'duplicate_client'
    return 'ok'


def _verify_plan(groups, server, check_source, *, publishing=False):
    checked = [(row['client'], pins[row['client'], row['version']], row['client_check']['installed_version'])
               for rows, pins in groups for row in rows
               if 'client_check' in row and row['client_check']['status'] == 'passed']
    # Multiple bundles can share the exact same pin and observed release.
    with device_bundle_check.verified_versions(list(dict.fromkeys(checked))):
        if server:
            server.recheck()
        if publishing and checked:
            # Finish temporary file cleanup before the atomic directory rename.
            snapshots = checked[0][1].snapshots
            if snapshots:
                snapshots.resources.close()
        check_source()


def _check_saved_bytes(folder, raw, profiles, snapshot_hash):
    if (_read(folder / 'bundle.json', _MAX_MANIFEST) != raw
            or hashlib.sha256(_read(folder / 'server.json', _MAX_REQUIREMENTS)).hexdigest() != snapshot_hash):
        raise VpnError('changed_file')
    for target, (_, digest) in profiles.items():
        if hashlib.sha256(_read(folder / _filename(*target))).hexdigest() != digest:
            raise VpnError('changed_file')


@dataclass(frozen=True, repr=False)
class _SavedBundle:
    folder: Path
    raw: bytes
    before: tuple
    profiles: dict
    snapshot: dict
    snapshot_hash: str
    previous_source: str
    matrix: bool
    candidates: dict
    protocols: dict
    selection: dict | None
    changes: dict
    omissions: list

    def check_source(self):
        _check_saved_bytes(self.folder, self.raw, self.profiles, self.snapshot_hash)
        if _inventory(self.folder, self.before[1].keys()) != self.before:
            raise VpnError('changed_file')


def _saved_directory(directory, digest):
    if not re.fullmatch('[a-fA-F0-9]{64}', digest):
        raise VpnError('trusted_sha256_required')
    folder = corporate_bundle.local_path(directory)
    vpn_distribution._safe(folder.lstat(), directory=True)
    return folder


@dataclass(frozen=True, repr=False)
class _Manifest:
    raw: bytes
    profiles: dict
    snapshot_hash: str
    previous_source: str
    loopback: bool
    exchange: bool
    running_protocols: bool
    matrix: bool
    selection: dict | None

    @property
    def names(self):
        return {'bundle.json', 'server.json', *(_filename(*target) for target in self.profiles)}


def _saved_manifest(folder, digest, remaining):
    try:
        raw = _read(folder / 'bundle.json', _MAX_MANIFEST)
    except FileNotFoundError:
        raise VpnError('missing_manifest') from None
    return _manifest_bytes(raw, digest, remaining)


def _manifest_bytes(raw, digest, remaining):
    manifest = _Manifest(raw, *_approved_profiles(raw, digest.lower()))
    if len(manifest.profiles) > remaining:
        raise VpnError('too_many_profiles')
    return manifest


def _saved_snapshot(folder, snapshot_hash):
    _, saved, snapshot, _ = _server_requirements(folder / 'server.json')
    return _verified_snapshot(saved, snapshot, snapshot_hash)


def _verified_snapshot(saved, snapshot, snapshot_hash):
    if hashlib.sha256(saved).hexdigest() != snapshot_hash:
        raise VpnError('snapshot_mismatch')
    return snapshot


def _selection_order(selection, allowed):
    return [i for i in selection['record_order'] if selection['record_protocols'][i - 1] in allowed]


def _saved_profile(folder, target, approval, snapshot, confirm_credentials, selection, seen):
    return _verified_profile(lambda name: _read(folder / name), target, approval, snapshot, confirm_credentials,
                             selection, seen)


def _verified_profile(read, target, approval, snapshot, confirm_credentials, selection, seen):
    kind, version = target
    previous, expected = approval
    if snapshot is not None:
        program = device_bundle_check.BUNDLE_PROGRAMS[kind]
        old_limit = snapshot['minClientVer'].get(program)
        if not old_limit or previous < device_bundle_check.release(old_limit):
            raise VpnError('invalid_manifest')
    data = read(_filename(*target))
    if hashlib.sha256(data).hexdigest() != expected:
        raise VpnError('profile_mismatch')
    pool, _, policy = _profile(data, 'links' if kind == 'hiddify' else kind)
    if selection:
        label = _client_label(dict(client=kind, version=version))
        numbers = _selection_order(selection, selection['client_protocols'][label])
        if policy or len(numbers) != len(pool):
            raise VpnError('invalid_manifest')
        for i, item in zip(numbers, pool, strict=True):
            if (selection['record_protocols'][i - 1] != item.entry.endpoint.scheme
                    or seen.setdefault(i, item.entry) != item.entry):
                raise VpnError('invalid_manifest')
    if not confirm_credentials and any(item.entry.username is not None for item in pool):
        raise VpnError('credential_confirmation_required')
    if version and not exportsvc.check_singbox(json.loads(data), version)[0]:
        raise VpnError('incompatible_target')
    return data, _protocols(pool)


def _load_saved(args, folder, digest, remaining=_MAX_CLIENTS):
    manifest = _saved_manifest(folder, digest, remaining)
    if args.require_client_matrix and len(manifest.profiles) < 2:
        raise VpnError('multiple_clients_required')
    if manifest.matrix and manifest.previous_source == 'installed_core' and not args.server_data:
        raise VpnError('server_probe_required')
    if manifest.previous_source == 'running_core' and not args.running_server:
        raise VpnError('running_server_required')
    if manifest.exchange and not args.confirm_running_exchange:
        raise VpnError('running_exchange_confirmation_required')
    if manifest.running_protocols and not args.confirm_running_protocols:
        raise VpnError('running_protocols_confirmation_required')
    if manifest.loopback and not args.confirm_loopback_check:
        raise VpnError('loopback_confirmation_required')
    before = _inventory(folder, manifest.names)
    if _read(folder / 'bundle.json', _MAX_MANIFEST) != manifest.raw:
        raise VpnError('changed_file')
    snapshot = _saved_snapshot(folder, manifest.snapshot_hash)

    # Validate the whole approved set before running even the first checker.
    # Always pass the bytes we inspected, never reopen a profile for the client.
    candidates = {}
    protocols = {}
    seen = {}
    for target, approval in manifest.profiles.items():
        candidates[target], protocols[target] = _saved_profile(
            folder, target, approval, snapshot, args.confirm_credentials, manifest.selection, seen)
    return _SavedBundle(folder, manifest.raw, before, manifest.profiles, snapshot, manifest.snapshot_hash,
                        manifest.previous_source, manifest.matrix or args.require_client_matrix, candidates, protocols,
                        manifest.selection, {}, [])


def _saved_pairs(args):
    if args.recheck_bundle:
        if args.recheck or args.manifest_sha256 or not 2 <= len(args.recheck_bundle) <= _MAX_CLIENTS:
            raise VpnError('invalid_arguments')
        return args.recheck_bundle
    if len(args.recheck or []) != 1:
        raise VpnError('invalid_arguments')
    if len(args.manifest_sha256 or []) != 1:
        raise VpnError('trusted_sha256_required')
    return [(args.recheck[0], args.manifest_sha256[0])]


def _file_rows(row, folder, manifest, before, confirm_credentials):
    _, files, unexpected = before
    if 'bundle.json' not in files or _read(folder / 'bundle.json', _MAX_MANIFEST) != manifest.raw:
        raise VpnError('changed_file')
    _inspect_files(row, files, unexpected, manifest, confirm_credentials,
                   lambda digest: _saved_snapshot(folder, digest), lambda *args: _saved_profile(folder, *args))


def _inspect_files(row, files, unexpected, manifest, confirm_credentials, load_snapshot, load_profile):
    """Share the offline file verdicts with Desktop's in-memory selection."""
    snapshot = None
    try:
        if 'server.json' not in files:
            raise VpnError('missing_file')
        snapshot = load_snapshot(manifest.snapshot_hash)
        row['snapshot'] = 'ok'
    except _BUNDLE_ERRORS as exc:
        row['snapshot'] = exc.code if isinstance(exc, VpnError) else 'invalid_server_requirements'

    # Even without a usable snapshot, each profile has an independent
    # trusted digest and can still be checked for damage and bad structure.
    seen = {}
    code = 'unexpected_file' if unexpected else row['snapshot']
    for target, approval in manifest.profiles.items():
        kind, version = target
        status = 'ok'
        try:
            if _filename(*target) not in files:
                raise VpnError('missing_file')
            load_profile(target, approval, snapshot, confirm_credentials, manifest.selection, seen)
        except _BUNDLE_ERRORS as exc:
            status = exc.code if isinstance(exc, VpnError) else 'invalid_profile'
            if code == 'ok':
                code = status
        row['clients'].append(dict(client=kind, version=version, code=status))
    row.update(ok=code == 'ok', code=code)
    return snapshot


def _verify_files(args):
    allowed = {'verify_files', 'recheck', 'manifest_sha256', 'recheck_bundle',
               'confirm_owner', 'confirm_credentials', 'table'}
    if any(key not in allowed and value is not None and value is not False for key, value in vars(args).items()):
        raise VpnError('invalid_arguments')
    if not args.confirm_owner:
        raise VpnError('confirmation_required')
    bundles = []
    scans = {}
    remaining = _MAX_CLIENTS
    for index, (directory, digest) in enumerate(_saved_pairs(args), 1):
        row = dict(index=index, ok=False, clients=[])
        bundles.append(row)
        try:
            folder = _saved_directory(directory, digest)
            manifest = _saved_manifest(folder, digest, remaining)
            before = _scan(folder, manifest.names)
            identity = before[0][:2]
            if identity in scans:
                raise VpnError('duplicate_bundle')
            scans[identity] = row, folder, manifest, before
            remaining -= len(manifest.profiles)
            _file_rows(row, folder, manifest, before, args.confirm_credentials)
        except _BUNDLE_ERRORS as exc:
            row['code'] = exc.code if isinstance(exc, VpnError) else 'bundle_failed'

    # A later directory may have been checked after an earlier file changed.
    for row, folder, manifest, before in scans.values():
        try:
            if row['ok']:
                _check_saved_bytes(folder, manifest.raw, manifest.profiles, manifest.snapshot_hash)
            if _scan(folder, manifest.names) == before:
                continue
        except _BUNDLE_ERRORS:
            pass
        row.update(ok=False, code='changed_file', snapshot='changed_file')
        for client in row['clients']:
            if client['code'] == 'ok':
                client['code'] = 'changed_file'

    summary = {}
    for row in bundles:
        for client in row['clients']:
            target = _client_label(client)
            counts = summary.setdefault(target, dict(passed=0, failed=0))
            counts['passed' if client['code'] == 'ok' else 'failed'] += 1
    ok = all(row['ok'] for row in bundles)
    return dict(schema='device-bundle-files/1', ok=ok, code='ok' if ok else 'verification_failed',
                written=False, client_check='not_run', bundles=bundles, client_summary=summary)


def _narrow_profile(target, data, keep):
    # Slice this recipient's own checked bytes. Reconstruct only the manual
    # selector and keep existing tag identities even if logins were removed.
    kind, version = target
    if kind == 'hiddify':
        lines = data.splitlines(keepends=True)
        return b''.join(lines[i] for i in keep)
    pool, tags, policy = _profile(data, kind)
    return _render(kind, version, tuple(pool[i] for i in keep), [tags[i] for i in keep], policy, True)


def _prepare_selections(args, saved):
    requested = _protocol_limits(args)
    prepared = []
    for index, item in enumerate(saved, 1):
        if not item.selection:
            if args.per_client_subsets:
                raise VpnError('invalid_arguments')
            prepared.append(item)
            continue
        prefix = f'bundle-{index:02d}/' if args.recheck_bundle else ''
        selection = item.selection
        candidates, protocols = item.candidates.copy(), item.protocols.copy()
        changes, omissions = {}, []
        for label, old in selection['client_protocols'].items():
            target = _target(label)
            allowed = requested.pop(prefix + label, old)
            if not set(allowed).issubset(old):
                raise VpnError('invalid_client_protocols')
            original = _selection_order(selection, old)
            order = _selection_order(selection, allowed)
            if not order:
                raise VpnError('empty_client_subset')
            removed = sorted(set(original).difference(order))
            changes[target] = dict(previous_client_protocols=old, client_protocols=allowed,
                                   previous_included_records=sorted(original), included_records=sorted(order),
                                   omitted_records=removed, output_records=order)
            if removed:
                positions = {number: i for i, number in enumerate(original)}
                keep = [positions[i] for i in order]
                candidates[target] = _narrow_profile(target, item.candidates[target], keep)
                protocols[target] = sorted({selection['record_protocols'][i - 1] for i in order})
                for i in removed:
                    omissions.append(dict(target=prefix + label, record=i,
                                          protocol=selection['record_protocols'][i - 1], reason=_PROTOCOL_LIMIT))
        prepared.append(replace(item, candidates=candidates, protocols=protocols, changes=changes, omissions=omissions))
    if requested:
        raise VpnError('invalid_client_protocols')
    return prepared


def _pending_selections(args, saved, checks, server, output):
    omissions = [entry for item in saved for entry in item.omissions]
    if not omissions:
        if args.approve_client_omission:
            raise VpnError('invalid_omission_approval')
        return None
    # Every approval covers the full ordered request, including unchanged
    # bundles and pins. No candidate reaches a checker until all are approved.
    digest = hashlib.sha256(b'device-bundle-subset-reissue/1')
    plans = []
    for index, (item, (pins, minimums)) in enumerate(zip(saved, checks, strict=True), 1):
        plan = _check_saved(args, item, pins, minimums, server, preview_only=True)
        plan.update(credentials_confirmed=args.confirm_credentials, code='omission_approval_required')
        if args.recheck_bundle:
            plan['index'] = index
        token = _fingerprint(plan, item.candidates, item.folder, item.raw, output, server, pins)
        digest.update(bytes.fromhex(token))
        plans.append(plan)
    if not _client_approvals(omissions, digest.hexdigest(), args.approve_client_omission):
        server.recheck_running()
        return plans
    return None


def _exchange_requirements(args, plan):
    if args.confirm_loopback_check:
        plan['loopback_required'] = True
    if args.confirm_running_exchange:
        plan['running_exchange_required'] = True
    if args.confirm_running_protocols:
        plan['running_protocols_required'] = True


def _check_saved(args, saved, pins, minimums, server, *, preview_only=False):
    snapshot = saved.snapshot
    matrix = saved.matrix
    current_version = server.snapshot['serverVersion']
    if device_bundle_check.release(current_version) < device_bundle_check.release(snapshot['serverVersion']):
        raise VpnError('server_downgrade')

    saved.check_source()
    rows = []
    for target, data in saved.candidates.items():
        kind, version = target
        report = device_bundle_check.check(kind, version, pins[target], None if preview_only else data,
                                           previous=saved.profiles[target][0],
                                           approved=minimums[target], server=server.minimum(kind),
                                           protocols=saved.protocols[target],
                                           loopback_server=server if args.confirm_loopback_check else None)
        report['previous_server_minimum_version'] = snapshot['minClientVer'][report['program']]
        if report['status'] == 'version_too_old':
            installed = device_bundle_check.release(report['installed_version'])
            report['unmet_minimums'] = [
                name for name, value in [('profile', report['profile_minimum_version']),
                                         ('approved', report['approved_minimum_version']),
                                         ('server', report['server_minimum_version']),
                                         ('previous', report['previous_version'])]
                if installed < device_bundle_check.release(value)]
        try:
            server.check_exchange(kind, pins[target], report, saved.protocols[target])
        except VpnError as exc:
            if not args.recheck_bundle:
                raise
            # A failed live identity check must not erase earlier pair results.
            # Each subsequent exchange verifies the original server again.
            report.update(status=exc.code, running_exchange=exc.code, compatibility='unverified')
        rows.append(dict(client=kind, version=version, client_check=report, **saved.changes.get(target, {})))
    code = _client_outcome(rows, matrix)
    plan = dict(schema='device-bundle-recheck/1', ok=code == 'ok', code=code, written=False,
                previous_server_version=snapshot['serverVersion'], previous_server_source=saved.previous_source,
                server_version=current_version, server_source=server.source, clients=rows, client_import='unknown')
    _exchange_requirements(args, plan)
    if matrix:
        plan['client_matrix_required'] = True
    if saved.selection:
        plan.update(per_client_subsets=True, record_protocols=saved.selection['record_protocols'],
                    record_order=saved.selection['record_order'], omissions=saved.omissions)
    return plan


def _reissue_files(plan, saved, confirm_credentials):
    plan.update(reissue=True, credentials_confirmed=confirm_credentials)
    files = {}
    for row in plan['clients']:
        kind, version = row['client'], row['version']
        data = saved.candidates[kind, version]
        release = row['client_check']['installed_version'] if version else None
        if release and not exportsvc.check_singbox(json.loads(data), release)[0]:
            raise VpnError('incompatible_target')
        filename = _filename(kind, release)
        if filename in files:
            raise VpnError('duplicate_client')
        row.update(ready=True, filename=filename)
        files[filename] = data
    return files


def _batch(args, pairs):
    bundles = [dict(index=i, ok=False, code='not_run', clients=[]) for i in range(1, len(pairs) + 1)]
    result = dict(schema='device-bundle-batch/1', ok=False, code='batch_failed', written=False, bundles=bundles)
    saved = []
    identities = set()
    targets = set()
    remaining = _MAX_CLIENTS
    # Validate the whole request before a profile can reach any executable.
    # Bound retained bytes by the same profile budget as a single bundle.
    for row, (directory, digest) in zip(bundles, pairs, strict=True):
        try:
            folder = _saved_directory(directory, digest)
            item = _load_saved(args, folder, digest, remaining)
            identity = item.before[0][:2]  # Directory device and inode at inventory time.
            if identity in identities:
                raise VpnError('duplicate_bundle')
            identities.add(identity)
            remaining -= len(item.profiles)
            targets.update(item.profiles)
            saved.append(item)
        except _BUNDLE_ERRORS as exc:
            row['code'] = exc.code if isinstance(exc, VpnError) else 'bundle_failed'
    if len(saved) != len(bundles):
        return result
    if args.reissue_batch:
        output, parent = _destination(args.reissue_batch[0])
        if (parent.st_dev, parent.st_ino) in identities:
            raise VpnError('invalid_arguments')

    saved = _prepare_selections(args, saved)
    try:
        checks = _batch_checks(args, saved)
        server = _server(args, targets, all(minimums for _, minimums in checks))
    except _BUNDLE_ERRORS as exc:
        result['code'] = exc.code if isinstance(exc, VpnError) else 'bundle_failed'
        return result
    result.update(server_version=server.snapshot['serverVersion'], server_source=server.source)
    _exchange_requirements(args, result)
    if args.reissue_batch:
        pending = _pending_selections(args, saved, checks, server, output)
        if pending:
            return dict(result, code='omission_approval_required', bundles=pending, confirmation=None)
    for row, item, (pins, minimums) in zip(bundles, saved, checks, strict=True):
        try:
            row.update(_check_saved(args, item, pins, minimums, server))
        except _BUNDLE_ERRORS as exc:
            row['code'] = exc.code if isinstance(exc, VpnError) else 'bundle_failed'

    # A later check can race an edit to an earlier directory. Revisit all
    # of them while the final version checks still guard the pinned files.
    def check_sources():
        for row, item in zip(bundles, saved, strict=True):
            try:
                item.check_source()
            except _BUNDLE_ERRORS as exc:
                row.update(ok=False, code=exc.code if isinstance(exc, VpnError) else 'changed_file')

    groups = [(row['clients'], pins) for row, (pins, _) in zip(bundles, checks, strict=True)]
    try:
        _verify_plan(groups, server, check_sources)
    except _BUNDLE_ERRORS as exc:
        result['code'] = exc.code if isinstance(exc, VpnError) else 'plan_changed'
        for row in bundles:
            if row['ok']:
                row.update(ok=False, code=result['code'])
        return result
    if not all(row['ok'] for row in bundles):
        return result
    result.update(ok=True, code='ok')
    if not args.reissue_batch:
        return result

    # Bind each complete single-bundle plan in command order. Even identical
    # client labels in different directories must retain separate candidates.
    digest = hashlib.sha256(b'device-bundle-reissue-batch/1')
    directories = {}
    for row, item, (pins, _) in zip(bundles, saved, checks, strict=True):
        name = f"bundle-{row['index']:02d}"
        row['directory'] = name
        files = _reissue_files(row, item, args.confirm_credentials)
        _add_snapshot(row, files, server, manifest=True)
        token = _fingerprint(row, files, item.folder, item.raw, output / name, server, pins)
        digest.update(bytes.fromhex(token))
        directories[name] = files
    result['reissue_batch'] = True
    if args.confirm is None:
        return dict(result, confirmation=digest.hexdigest())
    if not re.fullmatch('[0-9a-f]{64}', args.confirm) or not hmac.compare_digest(args.confirm, digest.hexdigest()):
        raise VpnError('plan_changed')

    def final_check():
        # The reporting callback above records individual failures. During
        # publication every failure must instead abort the entire rename.
        for item in saved:
            item.check_source()

    _publish(output, parent, {}, lambda: _verify_plan(groups, server, final_check, publishing=True),
             bundles=directories)
    for row in bundles:
        row['written'] = True
    result['written'] = True
    return result


def _recheck(args):
    if (args.with_manifest or args.input is not None or args.input_format
            or args.client or args.output is not None or args.include_credentials
            or len(args.reissue or []) > 1 or args.confirm is not None and not (args.reissue or args.reissue_batch)):
        raise VpnError('invalid_arguments')
    if not args.confirm_owner:
        raise VpnError('confirmation_required')
    if not args.confirm_client_check or not args.check_client:
        raise VpnError('client_confirmation_required')
    if not (args.server_data or args.server_requirements):
        raise VpnError('server_probe_required')
    pairs = _saved_pairs(args)
    if args.recheck_bundle:
        # A batch uses one exchange mode throughout. Never substitute a
        # temporary pair for a required exchange through an existing PID.
        if (args.reissue or bool(args.running_server) != args.confirm_running_exchange
                or args.confirm_loopback_check and (not args.server_data or args.running_server)):
            raise VpnError('invalid_arguments')
        return _batch(args, pairs)
    directory, digest = pairs[0]
    folder = _saved_directory(directory, digest)
    if args.reissue:
        output, parent = _destination(args.reissue[0])
        if os.path.samestat(parent, folder.lstat()):
            raise VpnError('invalid_arguments')
    saved, = _prepare_selections(args, [_load_saved(args, folder, digest)])
    pins, minimums = _client_pins(args, saved.profiles)
    server = _server(args, saved.profiles, bool(minimums))
    if args.reissue:
        pending = _pending_selections(args, [saved], [(pins, minimums)], server, output)
        if pending:
            return dict(pending[0], confirmation=None)
    plan = _check_saved(args, saved, pins, minimums, server)
    rows = plan['clients']
    if not args.reissue or not plan['ok']:
        if saved.matrix and plan['ok']:
            _verify_plan([(rows, pins)], server, saved.check_source)
        else:
            server.recheck()
            saved.check_source()
        return plan
    if args.confirm is None and not saved.matrix:
        server.recheck()
        saved.check_source()

    files = _reissue_files(plan, saved, args.confirm_credentials)
    # The trusted manifest binds the source files. The plan also binds
    # every checked candidate, including any approved narrower selection.
    return _finish(plan, files, folder, saved.raw, output, parent, server, pins, saved.check_source,
                   manifest=True, confirm=args.confirm)


def _check_candidate(args, target, pins, minimums, server, pool, data):
    kind, version = target
    protocols = _protocols(pool)
    check = device_bundle_check.check(kind, version, pins[target], data,
                                      approved=minimums.get(target),
                                      server=server.minimum(kind) if server else None,
                                      protocols=protocols,
                                      loopback_server=server if args.confirm_loopback_check else None)
    if server:
        server.check_exchange(kind, pins[target], check, protocols)
    return check


def _export_clients(args, plan, targets, pins, minimums, server, source_pool, tags, policy):
    files = {}
    reviews = plan['clients']
    plan['clients'] = []
    for index, target in enumerate(targets):
        review = reviews[index] if reviews else None
        included = (review or plan).get('included_records')
        pool = tuple(source_pool[i - 1] for i in included) if included is not None else source_pool
        row, data = _client(*target, pool, tags, policy, args.include_credentials)
        if target in pins:
            check = _check_candidate(args, target, pins, minimums, server, pool, data)
            row['client_check'] = check
            if data is not None and check['status'] != 'passed':
                numbers = list(range(1, len(pool) + 1))
                row.update(ready=False, filename=None, supported_input_types=[], rejected_records=numbers,
                           rejected={check['status']: numbers})
                row.pop('bytes')
                data = None
        if included:
            # Renderer and checker diagnostics use positions in the filtered pool.
            row['rejected_records'] = [included[i - 1] for i in row['rejected_records']]
            row['rejected'] = {reason: [included[i - 1] for i in positions]
                               for reason, positions in row['rejected'].items()}
        if review:
            row.update(included_records=included, client_protocols=review['client_protocols'])
            if data is not None:
                # URI renderers and selectors both sort by the original exit identity.
                row['output_records'] = sorted(included, key=lambda i: source_pool[i - 1].id)
        plan['clients'].append(row)
        if data is not None:
            files[row['filename']] = data
    return files


def _protocol_limits(args, targets=None):
    # Export resolves version aliases. During reissue the exact saved
    # label, including the bundle number in a batch, must match once.
    limits = {}
    for label, value in args.client_protocols or ():
        target = _target(label) if targets is not None else label
        names = value.split(',')
        if ((targets is not None and target not in targets) or target in limits or len(set(names)) != len(names)
                or not set(names).issubset(_CHECKED_PROTOCOLS)):
            raise VpnError('invalid_client_protocols')
        limits[target] = sorted(names)
    return limits


def _review_subsets(args, plan, targets, pins, minimums, server, pool, limits):
    # Check the full source structurally before offering any narrower selection.
    # No client receives a candidate until every omission has been approved.
    omissions = []
    blocked = False
    for target in targets:
        row, _ = _client(*target, pool, None, None, args.include_credentials)
        rejected = row['rejected']
        if set(rejected) - {_REMOTE_DNS}:
            blocked = True
        allowed = limits.get(target, list(_CHECKED_PROTOCOLS))
        included = []
        for i, item in enumerate(pool, 1):
            protocol = item.entry.endpoint.scheme
            if protocol == 'socks5h':
                reason = _REMOTE_DNS
            elif protocol not in allowed:
                reason = _PROTOCOL_LIMIT
                rejected.setdefault(reason, []).append(i)
            else:
                included.append(i)
                continue
            omissions.append(dict(target=_client_label(row), record=i, protocol=protocol, reason=reason))
        if not included:
            blocked = True
        # Dropping distinct logins can collapse multiple accesses into one.
        # Such a file could not pass the saved-profile identity check.
        if (not args.include_credentials
                and len({pool[i - 1].entry.endpoint.canonical for i in included}) != len(included)):
            raise VpnError('duplicate_exit')
        denied = {i for numbers in rejected.values() for i in numbers}
        row.update(ready=False, filename=None, included_records=included, client_protocols=allowed,
                   rejected_records=sorted(denied),
                   supported_input_types=sorted(set(row['supported_input_types']).intersection(allowed)),
                   client_check=_check_candidate(args, target, pins, minimums, server, pool, None))
        row.pop('bytes', None)
        plan['clients'].append(row)
    if blocked:
        if args.approve_client_omission:
            raise VpnError('invalid_omission_approval')
        return None
    return omissions


def _client_approvals(omissions, fingerprint, approvals):
    pending = {}
    for item in omissions:
        key = item['target'], str(item['record'])
        material = f'client-omission:{fingerprint}:{key[0]}:{key[1]}'
        item.update(approved=False, approval_sha256=hashlib.sha256(material.encode('ascii')).hexdigest())
        pending[key] = item
    for label, number, token in approvals or ():
        item = pending.pop((label, number), None)
        if (item is None or not re.fullmatch('[0-9a-f]{64}', token)
                or not hmac.compare_digest(token, item['approval_sha256'])):
            raise VpnError('invalid_omission_approval')
        item['approved'] = True
    return not pending


def _omission_report(numbers, fingerprint, approvals):
    # Bind each approval to the complete refused plan, not just a position
    # that could identify a different access after the input is edited.
    tokens = {str(i): hashlib.sha256(f'omission:{fingerprint}:{i}'.encode('ascii')).hexdigest()
              for i in numbers}
    approved = set()
    for number, token in approvals or ():
        if (number not in tokens or number in approved or not re.fullmatch('[0-9a-f]{64}', token)
                or not hmac.compare_digest(token, tokens[number])):
            raise VpnError('invalid_omission_approval')
        approved.add(number)
    return [dict(record=i, reason=_REMOTE_DNS, protocol='socks5h', approved=str(i) in approved,
                 approval_sha256=tokens[str(i)]) for i in numbers]


def _bundle(args):
    if args.confirm_running_protocols and not args.confirm_running_exchange:
        raise VpnError('running_exchange_confirmation_required')
    if args.confirm is not None:
        if len(args.confirm) != 1:
            raise VpnError('invalid_arguments')
        args.confirm = args.confirm[0]
    if args.reissue_batch and (not args.recheck_bundle or len(args.reissue_batch) != 1):
        raise VpnError('invalid_arguments')
    reissuing = bool(args.recheck and args.reissue or args.recheck_bundle and args.reissue_batch)
    if (args.client_protocols or args.approve_client_omission) and not (args.per_client_subsets or reissuing):
        raise VpnError('invalid_arguments')
    if args.per_client_subsets and args.approve_omission:
        raise VpnError('invalid_arguments')
    if (args.approve_omission or args.per_client_subsets and not reissuing) and (
            not args.require_client_matrix or args.input_format not in _URI
            or args.verify_files or args.recheck or args.recheck_bundle):
        raise VpnError('invalid_arguments')
    if args.verify_files:
        return _verify_files(args)
    with ExitStack() as resources:
        args.snapshots = None
        # Saved manifests can require the matrix even without the CLI flag.
        offline = ((args.require_client_matrix or args.recheck or args.recheck_bundle)
                   and not (args.confirm_loopback_check or args.running_server))
        limit = device_bundle_check.MAX_CACHE_MIB
        if args.client_cache_mib is not None:
            values = args.client_cache_mib
            if (not offline or len(values) != 1 or not re.fullmatch('[0-9]{1,3}', values[0])
                    or int(values[0]) > limit):
                raise VpnError('invalid_arguments')
            limit = int(values[0])
        if offline and limit:
            args.snapshots = device_bundle_check.BinarySnapshots(resources, limit)
        return _run_bundle(args)


def _run_bundle(args):
    if args.recheck or args.recheck_bundle:
        return _recheck(args)
    if (args.reissue or args.manifest_sha256 or not args.input or not args.input_format or not args.output or not args.client
            or args.with_manifest and not (args.server_data or args.server_requirements)):
        raise VpnError('invalid_arguments')
    if not args.confirm_owner or args.include_credentials != args.confirm_credentials:
        raise VpnError('confirmation_required')
    if not 1 <= len(args.client) <= _MAX_CLIENTS:
        raise VpnError('invalid_client')
    targets = [_target(value) for value in args.client]
    if len(set(targets)) != len(targets):
        raise VpnError('duplicate_client')
    limits = _protocol_limits(args, targets)
    pins, minimums = _client_pins(args, targets)
    source = corporate_bundle.local_path(args.input)
    output, parent = _destination(args.output)
    source_stamp = _stamp(source)
    original = _read(source)
    pool, tags, policy = _profile(original, args.input_format)
    plan = dict(schema='device-bundle/1', input_format=args.input_format, entries=len(pool),
                input_types=_protocols(pool),
                credentials_present=sum(item.entry.username is not None for item in pool),
                include_credentials=args.include_credentials, destination_restricted=policy is not None,
                client_import='unknown', clients=[])
    if policy is not None:
        if 'allowed_ports' in policy:
            plan['allowed_tcp_port_count'] = len(policy['allowed_ports'])
        elif not any(rule['action'] == 'allow' for rule in policy['destination_policy']['rules']):
            plan['allowed_tcp_port_count'] = 0
    common = args.require_client_matrix and args.input_format in _URI and not args.per_client_subsets
    remote = _remote_dns_rows(pool) if common else []
    if args.approve_omission and (not remote or len(remote) == len(pool)):
        raise VpnError('invalid_omission_approval')
    server = _server(args, targets, bool(minimums))
    if server:
        plan['server_version'] = server.snapshot['serverVersion']
        plan['server_source'] = server.source
    _exchange_requirements(args, plan)
    if args.require_client_matrix:
        plan['client_matrix_required'] = True
    if args.per_client_subsets:
        plan.update(per_client_subsets=True, record_protocols=[item.entry.endpoint.scheme for item in pool],
                    record_order=sorted(range(1, len(pool) + 1), key=lambda i: pool[i - 1].id))
        omissions = _review_subsets(args, plan, targets, pins, minimums, server, pool, limits)
        if omissions is None:
            server.recheck_running()
            empty = any(not row['included_records'] for row in plan['clients'])
            return dict(plan, ok=False, written=False, confirmation=None,
                        code='empty_client_subset' if empty else 'client_unverified')
        plan['omissions'] = omissions
        refused = _fingerprint(dict(plan, with_manifest=args.with_manifest), {},
                               source, original, output, server, pins)
        if not _client_approvals(omissions, refused, args.approve_client_omission):
            server.recheck_running()
            return dict(plan, ok=False, written=False, confirmation=None, code='omission_approval_required')
    files = _export_clients(args, plan, targets, pins, minimums, server, pool, tags, policy)
    if server and args.confirm is None and not args.require_client_matrix:
        server.recheck_running()
    if args.require_client_matrix:
        # Only this precise structural refusal is recoverable. Never trim a
        # selector, a policy, a malformed file or a failed client check.
        if (remote and len(remote) < len(pool)
                and all(row['rejected'] == {_REMOTE_DNS: remote} for row in plan['clients'])):
            refused = _fingerprint(dict(plan, with_manifest=args.with_manifest), files,
                                   source, original, output, server, pins)
            plan['omissions'] = _omission_report(remote, refused, args.approve_omission)
            if not all(item['approved'] for item in plan['omissions']):
                server.recheck_running()
                return dict(plan, ok=False, written=False, confirmation=None, code='omission_approval_required')
            omitted = set(remote)
            included = [i for i in range(1, len(pool) + 1) if i not in omitted]
            plan.update(included_records=included, clients=[])
            files = _export_clients(args, plan, targets, pins, minimums, server, pool, None, None)
        elif args.approve_omission:
            raise VpnError('invalid_omission_approval')
        code = _client_outcome(plan['clients'], True)
        if code != 'ok':
            server.recheck_running()
            return dict(plan, ok=False, written=False, confirmation=None, code=code)
    if args.confirm_loopback_check or args.confirm_running_exchange:
        if any(not row['ready'] for row in plan['clients']):
            # Keep each row's own diagnosis, but never offer partial approval.
            code = 'running_exchange_incomplete' if args.confirm_running_exchange else 'loopback_incomplete'
            if args.confirm_running_protocols:
                return dict(plan, ok=False, written=False, confirmation=None, code=code)
            if args.confirm is not None:
                raise VpnError(code)
            return dict(plan, ok=True, written=False, confirmation=None, code=code)

    def check_source():
        if _read(source) != original or _stamp(source) != source_stamp:
            raise VpnError('plan_changed')

    return _finish(plan, files, source, original, output, parent, server, pins, check_source,
                   manifest=args.with_manifest, confirm=args.confirm)


def _add_snapshot(plan, files, server, manifest):
    if server and (server.pin or manifest) and files:
        plan['server_snapshot'] = 'server.json'
        files[plan['server_snapshot']] = vpn_core._encode(server.snapshot).to_bytes() if server.pin else server.raw
        if manifest:
            files['bundle.json'] = _manifest(plan, files)
            plan['manifest_sha256'] = hashlib.sha256(files['bundle.json']).hexdigest()


def _fingerprint(plan, files, source, original, output, server, pins):
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode('ascii'))
    for value in (os.fsencode(source), os.fsencode(output), original, *files.values()):
        digest.update(hashlib.sha256(value).digest())
    if server and server.running:
        digest.update(server.running.fingerprint)
    if server and server.path:
        digest.update(hashlib.sha256(os.fsencode(server.path)).digest())
        digest.update(hashlib.sha256(server.raw).digest())
    bound_pins = [pins[row['client'], row['version']] for row in plan['clients'] if 'client_check' in row]
    if server and server.pin:
        bound_pins.append(server.pin)
    for pin in bound_pins:
        digest.update(hashlib.sha256(os.fsencode(pin.path)).digest())
        digest.update(bytes.fromhex(pin.sha256))
    return digest.hexdigest()


def _finish(plan, files, source, original, output, parent, server, pins, check_source, *, manifest, confirm):
    _add_snapshot(plan, files, server, manifest)
    fingerprint = _fingerprint(plan, files, source, original, output, server, pins)
    if confirm is None:
        if plan.get('client_matrix_required'):
            _verify_plan([(plan['clients'], pins)], server, check_source)
        return dict(plan, ok=True, written=False, confirmation=fingerprint if files else None)
    if not files:
        if all(row.get('client_check', {}).get('compatibility') == 'unverified' for row in plan['clients']):
            raise VpnError('client_unverified')
        raise VpnError('no_compatible_clients')
    if not re.fullmatch('[0-9a-f]{64}', confirm) or not hmac.compare_digest(confirm, fingerprint):
        raise VpnError('plan_changed')

    def recheck():
        _verify_plan([(plan['clients'], pins)], server, check_source, publishing=True)

    _publish(output, parent, files, recheck)
    return dict(plan, ok=True, written=True)


def _exchange_label(check, *, running=False):
    key = 'running_exchange' if running else 'loopback_status'
    results = check.get('running_exchange_protocols' if running else 'loopback_protocols')
    if results is None:
        return check[key]
    details = ', '.join(f'{name}={status}' for name, status in results.items())
    return f"{check[key]} [{details}]"


def _client_label(row):
    return row['client'] + ('@' + row['version'] if row['version'] else '')


def _show_omissions(plan):
    for item in plan.get('omissions', ()):
        option = ['--approve-client-omission', item['target']] if 'target' in item else ['--approve-omission']
        print('Record', item['record'], item['protocol'], item['reason'],
              'approved' if item['approved'] else 'pending',
              *option, item['record'], item['approval_sha256'])


def _show(plan):
    if 'client_summary' in plan:
        for row in plan['bundles']:
            print('Bundle', row['index'], row['code'])
            if 'snapshot' in row:
                print('  server.json', row['snapshot'])
            for client in row['clients']:
                print(' ', _client_label(client), client['code'])
        print('Client | Files passed | Files failed')
        for label, counts in sorted(plan['client_summary'].items()):
            print(label, counts['passed'], counts['failed'], sep=' | ')
        print('Files', plan['code'], '| Clients and server not run')
        return
    if 'bundles' in plan:
        for row in plan['bundles']:
            print('Bundle', row['index'], row['code'])
            if 'previous_server_version' in row:
                _show(row)
        print('Batch', plan['code'])
        if plan.get('reissue_batch'):
            if plan['written']:
                print('Batch written. Client import unknown.')
            else:
                print('Preview only. Repeat with --confirm', plan['confirmation'])
        return
    if plan.get('client_matrix_required'):
        print('Client matrix', 'passed' if plan['ok'] else plan['code'])
    if 'previous_server_version' in plan:
        print('Server version', plan['previous_server_version'], '->', plan['server_version'])
        print('Server source', plan['previous_server_source'], '->', plan['server_source'])
        loopback = any('loopback_status' in row['client_check'] for row in plan['clients'])
        exchange = plan.get('running_exchange_required')
        title = 'Running protocols' if plan.get('running_protocols_required') else 'Running HTTP CONNECT'
        print('Client | Previous | Installed | Minimum | Status | Compatibility' +
              (' | Loopback' if loopback else '') + (' | ' + title if exchange else ''))
        for row in plan['clients']:
            check = row['client_check']
            label = _client_label(row)
            print(' | '.join([label, check['previous_version'], check['installed_version'] or 'unknown',
                              check['minimum_version'], check['status'], check['compatibility']]) +
                  (' | ' + _exchange_label(check) if loopback else '') +
                  (' | ' + _exchange_label(check, running=True) if exchange else ''))
            if check['previous_server_minimum_version'] != check['server_minimum_version'] or 'unmet_minimums' in check:
                print('  Server minimum', check['previous_server_minimum_version'], '->', check['server_minimum_version'],
                      '| Approved minimum', check['approved_minimum_version'])
            if 'unmet_minimums' in check:
                print('  Unmet minimums', ','.join(check['unmet_minimums']))
            if 'included_records' in row:
                print('  Client protocols', ','.join(row['previous_client_protocols']), '->',
                      ','.join(row['client_protocols']), '| Included records',
                      ','.join(map(str, row['previous_included_records'])), '->',
                      ','.join(map(str, row['included_records'])))
                print('  Records in file order', ','.join(map(str, row['output_records'])))
        _show_omissions(plan)
        if plan.get('reissue'):
            if 'directory' in plan:
                print('Directory', plan['directory'])
            for row in plan['clients']:
                print('Profile', row['filename'])
            print('Manifest SHA-256', plan['manifest_sha256'])
            if 'directory' not in plan:
                if plan['written']:
                    print('Bundle written. Client import unknown.')
                else:
                    print('Preview only. Repeat with --confirm', plan['confirmation'])
        else:
            print('No files written. Client import unknown.')
        return
    if 'manifest_sha256' in plan:
        print('Manifest SHA-256', plan['manifest_sha256'])
    if 'server_version' in plan:
        print('Server version', plan['server_version'], plan['server_source'])
    if 'server_snapshot' in plan:
        print('Server snapshot', plan['server_snapshot'])
    print('Client | Supported input types | Rejected records by reason | File')
    for row in plan['clients']:
        label = _client_label(row)
        if 'client_check' in row:
            check = row['client_check']
            if 'approved_minimum_version' in check:
                label += f" (approved min {check['approved_minimum_version']})"
            if 'server_minimum_version' in check:
                label += f" (server min {check['server_minimum_version']})"
            label += (f" ({check['program']} {check['installed_version'] or 'unknown'}, "
                      f"min {check['minimum_version']}, {check['status']}, {check['compatibility']})")
            if 'loopback_status' in check:
                label += f" (loopback {_exchange_label(check)})"
            if 'running_exchange' in check:
                title = 'running protocols' if plan.get('running_protocols_required') else 'running HTTP CONNECT'
                label += f" ({title} {_exchange_label(check, running=True)})"
        issues = ' / '.join(reason + ' ' + ','.join(map(str, numbers))
                            for reason, numbers in sorted(row['rejected'].items()))
        print(' | '.join([label, ', '.join(row['supported_input_types']) or '-',
                          issues or '-', row['filename'] or 'refused']))
        if 'included_records' in row:
            print('  Client protocols', ','.join(row['client_protocols']),
                  '| Included records', ','.join(map(str, row['included_records'])) or '-')
            if 'output_records' in row:
                print('  Records in file order', ','.join(map(str, row['output_records'])))
    _show_omissions(plan)
    if 'included_records' in plan:
        print('Included records', ','.join(map(str, plan['included_records'])))
    print('Credentials present', plan['credentials_present'])
    print('Include credentials', plan['include_credentials'])
    print('Destination restrictions', plan['destination_restricted'])
    if 'allowed_tcp_port_count' in plan:
        print('Allowed TCP destination ports (count)', plan['allowed_tcp_port_count'])
    print('Client import unknown')
    if plan['written']:
        print('Bundle written')
    elif plan['confirmation']:
        print('Preview only. Repeat with --confirm', plan['confirmation'])
    elif plan.get('client_matrix_required'):
        print('Bundle withheld. Every client must pass.')
    elif plan.get('code') == 'running_exchange_incomplete':
        print('Bundle withheld. Every client must pass the running server check.')
    elif plan.get('code') == 'loopback_incomplete':
        print('Bundle withheld. Every client and protocol must pass.')
    else:
        print('No profiles ready to write')


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        result = _bundle(args)
        if args.table:
            _show(result)
            return 0 if result['ok'] else 2
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except FileExistsError:
        result = dict(ok=False, code='output_exists')
    except _BUNDLE_ERRORS:
        result = dict(ok=False, code='bundle_failed')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
