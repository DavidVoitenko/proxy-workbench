"""Compare declared or locally identified core versions with every subscription in an offline owner snapshot."""
from __future__ import annotations

import hashlib
import json
import sys
import time

from proxy_workbench.base import local_files as corporate_bundle
from ..devices import (
    bundle as device_bundle, bundle_check as device_bundle_check, bundle_panel as device_bundle_panel,
)
from proxy_workbench.delivery import offline_kit
from proxy_workbench.base import route_policy
from .. import core as vpn_core, distribution as vpn_distribution
from . import grants as vpn_grants, server as vpn_subscription
from ..clients.sing_box_pins import SING, SING_VERSION
from ..exits import VpnError


def _devices(path):
    raw = device_bundle._read(path, 32768)
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    return _index_devices(doc)


def _index_devices(doc):
    if (type(doc) is not dict or set(doc) != {'schema', 'count', 'devices'}
            or doc['schema'] != vpn_subscription.REQUIREMENTS_SCHEMA or type(doc['count']) is not int
            or type(doc['devices']) is not list or not 1 <= len(doc['devices']) <= vpn_grants.MAX_ACTIVE
            or len(doc['devices']) != doc['count']):
        raise ValueError
    result = {}
    for row in doc['devices']:
        if (type(row) is not dict or set(row) != {'id', 'scope', 'format', 'revision', 'expires_at',
                                                 'client', 'pinned_version', 'dns_client_version'}
                or type(row['revision']) is not int or row['revision'] < 0
                or type(row['expires_at']) is not int or not 0 < row['expires_at'] <= 253402300799
                or row['scope'] not in ('local', 'claimed') or row['format'] not in vpn_subscription.KINDS):
            raise ValueError
        key = vpn_grants._grant_id(row['id'])
        if key in result:
            raise ValueError
        _check_policy(row)
        result[key] = row
    return result


def _check_policy(row):
    """Recompute profile limits and gate state. Never trust a saved 'compatible' flag."""
    kind, summary = row['format'], row['client']
    pinned, dns = row['pinned_version'], row['dns_client_version']
    client = None
    if summary is not None and summary['status'] != 'off':
        if row['scope'] != 'claimed':
            raise ValueError
        client = vpn_subscription.ClientVersion.parse(
            kind, {name: summary[name] for name in ('minimum', 'program', 'version')})
    if dns is not None:
        if row['scope'] != 'local' or kind != 'sing-box':
            raise ValueError
        if device_bundle_check.approved_minimum(kind, dns) < device_bundle_check.TYPED_DNS_FROM:
            raise ValueError
    if pinned is not None:
        if client is None:
            raise ValueError
        device_bundle_check.approved_minimum(kind, pinned)
        if client.status(kind) == 'compatible' and pinned != client.version:
            raise ValueError
    if summary != vpn_subscription.client_summary(kind, client, typed_dns=dns is not None):
        raise ValueError


def _compare(row, proposed, limits, now):
    proposed = proposed or {}
    program, version = proposed.get('program'), proposed.get('version')
    result = dict(row, proposed_program=program, proposed_version=version,
                  server_minimum_version=None, minimum_version=None, reasons=[])
    if 'platform' in proposed:
        result['proposed_platform'] = proposed['platform']
        result['proposed_file_kind'] = proposed['file_kind']
    reasons = result['reasons']
    if row['expires_at'] <= now:
        reasons.append('expired')
    client = row['client']
    if client is None:
        reasons.append('unversioned_format')
        return result
    floor = limits.get(client['program'])
    if floor is None:
        reasons.append('missing_server_minimum')
    else:
        result['server_minimum_version'] = floor
        result['minimum_version'] = max(floor, client['minimum'], client['profile_minimum_version'],
                                        key=device_bundle_check.release)
    if client['status'] not in ('off', 'compatible'):
        reasons.append('declaration_' + client['status'])
    if version is None:
        reasons.append('missing_client')
    elif program != client['program']:
        reasons.append('wrong_program')
    else:
        release = device_bundle_check.release(version)
        if floor is not None and release < device_bundle_check.release(result['minimum_version']):
            reasons.append('version_too_old')
        ceiling = client.get('maximum_verified_version')
        if ceiling and release > device_bundle_check.release(ceiling):
            reasons.append('version_unverified')
        if client['version'] is not None and version != client['version']:
            reasons.append('declaration_mismatch')
        if row['pinned_version'] is not None and version != row['pinned_version']:
            reasons.append('pin_mismatch')
        if row['dns_client_version'] is not None and version != row['dns_client_version']:
            reasons.append('dns_approval_mismatch')
    return result


def _report(devices, clients, server, now):
    rows = [_compare(row, clients.get(key), server['minClientVer'], now) for key, row in devices.items()]
    ok = all(not row['reasons'] for row in rows)
    return dict(ok=ok, code='versions_match' if ok else 'review_required',
                server_version=server['serverVersion'], import_verified=False, devices=rows)


def client_releases():
    """Only this offline comparison accepts whole archives in addition to executables."""
    mihomo = offline_kit._kit_pins()
    releases = {digest: dict(row, file_kind='binary')
                for digest, row in device_bundle_panel._releases(mihomo=mihomo).items()}

    def add_archive(pin, program, version, platform):
        digest = device_bundle_panel._digest(pin.archive_sha256)
        if (digest in releases or type(pin.archive_size) is not int
                or not 0 < pin.archive_size <= vpn_core._MAX_BINARY):
            raise VpnError('invalid_manifest')
        releases[digest] = dict(program=program, version=version, platform=platform,
                                file_kind='archive', size=pin.archive_size)

    for target, pin in mihomo.items():
        add_archive(pin, 'mihomo', pin.version[1:], target)
    for target, pin in SING.items():
        add_archive(pin, 'sing-box', SING_VERSION, target)
    return releases


def compare_active(requirements, server_json, proposals, now):
    """Pair positional version entries with a revalidated, server-owned list only."""
    if type(server_json) is not str or len(server_json) > device_bundle._MAX_REQUIREMENTS:
        raise VpnError('invalid_server_requirements')
    try:
        raw = server_json.encode('utf-8')
    except UnicodeError:
        raise VpnError('invalid_server_requirements') from None
    server = device_bundle.parse_server_requirements(raw)
    try:
        devices = _index_devices(requirements)
    except (ValueError, KeyError, TypeError):
        raise VpnError('invalid_subscription_requirements') from None
    if type(proposals) is not list or len(proposals) != len(devices):
        raise VpnError('invalid_client')
    clients = {}
    releases = None
    for key, item in zip(devices, proposals):
        if item is None:
            continue
        if type(item) is not dict or devices[key]['client'] is None:
            raise VpnError('invalid_client')
        if set(item) in ({'observed_sha256'}, {'observed_archive_sha256'}):
            # Browser reports a catalog digest, never evidence of installation.
            if releases is None:
                releases = client_releases()
            field, digest = next(iter(item.items()))
            kind = 'archive' if field == 'observed_archive_sha256' else 'binary'
            if type(digest) is not str or digest not in releases or releases[digest]['file_kind'] != kind:
                raise VpnError('invalid_client')
            clients[key] = releases[digest]
            continue
        if set(item) != {'program', 'version'} or item['program'] not in device_bundle_check.PROGRAMS.values():
            raise VpnError('invalid_client')
        try:
            device_bundle_check.release(item['version'])
        except VpnError:
            raise VpnError('invalid_client') from None
        clients[key] = item
    return _report(devices, clients, server, now)


def _client_file(path, releases):
    """Hash bounded bytes only. Never inspect members, extract or run the file."""
    with vpn_distribution._read(path, private=False) as (stream, info):
        remaining = info.st_size
        if not 0 < remaining <= vpn_core._MAX_BINARY:
            raise ValueError
        digest = hashlib.sha256()
        while remaining:
            block = stream.read(min(remaining, 1024 * 1024))
            if not block:
                raise ValueError
            remaining -= len(block)
            digest.update(block)
        if stream.read(1):
            raise ValueError
    release = releases[digest.hexdigest()]
    if release['file_kind'] == 'archive' and info.st_size != release['size']:
        raise ValueError
    return release


def _parser():
    parser = device_bundle._Parser(prog='proxy-workbench vpn-compat',
                                   description=__doc__, allow_abbrev=False)
    parser.add_argument('--devices', action='append', required=True, metavar='FILE',
                        help='private client_requirements object from owner status')
    parser.add_argument('--server-requirements', action='append', required=True, metavar='FILE',
                        help='reviewed device-bundle server.json')
    parser.add_argument('--client', action='append', nargs=3, metavar=('GRANT_ID', 'PROGRAM', 'VERSION'),
                        help='repeat for each grant, using mihomo or sing-box and an X.Y.Z release')
    parser.add_argument('--client-file', action='append', nargs=2, metavar=('GRANT_ID', 'FILE'),
                        help='identify an executable or official release archive by SHA-256 '
                             'without extracting or running it, instead of --client. '
                             'Mihomo platforms ending in -amd64-compatible use baseline x86-64 (v1).')
    parser.epilog = '--apps alone prints which published programs have opened a page with a key of ours, and when.'
    return parser


def applications():
    """The table of what was seen and not declared: an own server, published programs and a page behind that server."""
    from proxy_workbench.unblock.sharing import app_proof
    table = app_proof.table()
    return dict(ok=bool(table['programs']), code='applications_checked' if table['programs'] else 'not_checked',
                checked=table['checked'], programs=table['programs'])


def main(argv=None):
    if (sys.argv[1:] if argv is None else list(argv)) == ['--apps']:
        found = applications()
        print(json.dumps(found))
        return 0 if found['ok'] else 2
    error = 'invalid_arguments'
    try:
        args = _parser().parse_args(argv)
        if len(args.devices) != 1 or len(args.server_requirements) != 1:
            raise ValueError
        error = 'invalid_subscription_requirements'
        source = corporate_bundle.local_path(args.devices[0])
        stamp = device_bundle._stamp(source)
        devices = _devices(source)
        error = 'invalid_server_requirements'
        policy, _, server, policy_stamp = device_bundle._server_requirements(args.server_requirements[0])
        error = 'invalid_client'
        clients = {}
        for key, program, version in args.client or ():
            if key not in devices or key in clients or program not in device_bundle_check.PROGRAMS.values():
                raise ValueError
            device_bundle_check.release(version)
            clients[key] = dict(program=program, version=version)
        if args.client_file:
            files = dict(args.client_file)
            if len(files) != len(args.client_file) or any(
                    key not in devices or key in clients or devices[key]['client'] is None for key in files):
                raise ValueError
            error = 'invalid_client_file'
            releases = client_releases()
            paths = {key: corporate_bundle.local_path(name) for key, name in files.items()}
            stamps = {path: device_bundle._stamp(path) for path in paths.values()}
            identified = {path: _client_file(path, releases) for path in stamps}
            clients.update((key, identified[path]) for key, path in paths.items())
            # Hashing can take time. Invalidate the entire batch on replacement.
            error = 'selection_changed'
            for path, before in [*stamps.items(), (source, stamp), (policy, policy_stamp)]:
                if device_bundle._stamp(corporate_bundle.local_path(path)) != before:
                    raise ValueError
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        print(json.dumps(dict(ok=False, code=error)))
        return 2

    report = _report(devices, clients, server, time.time())
    print(json.dumps(report))
    return 0 if report['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
