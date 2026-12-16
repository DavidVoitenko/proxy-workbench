"""Prepare private profiles from one owner-reviewed Workbench device export, entirely offline."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import sys
from typing import NamedTuple

from . import corporate_bundle, device_bundle_check, device_policy_review, exportsvc, personal, route_policy
from . import vpn_core, vpn_devices, vpn_distribution
from .vpn_exits import Source, VpnError, from_personal


_STRUCTURED = ('clash', 'sing-box')
_URI = ('links', 'base64')
_MAX_CLIENTS = 16
_MAX_BYTES = device_policy_review._MAX_BYTES
_MAX_REQUIREMENTS = 4096


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def _parser():
    parser = _Parser(prog='proxy-workbench device-bundle', description=__doc__, allow_abbrev=False)
    parser.add_argument('--input', required=True, metavar='FILE', help='one private Workbench device file')
    parser.add_argument('--input-format', required=True, choices=tuple(vpn_devices.RENDERERS))
    parser.add_argument('--client', required=True, action='append', metavar='TARGET',
                        help='repeat for sing-box@VERSION, clash, links or base64')
    parser.add_argument('--check-client', nargs=3, action='append', metavar=('TARGET', 'PATH', 'SHA256'),
                        help='pin a local checker for each sing-box@VERSION and clash (Mihomo) target')
    parser.add_argument('--minimum-client', nargs=2, action='append', metavar=('TARGET', 'VERSION'),
                        help='require an approved X.Y.Z minimum for each pinned structured target')
    parser.add_argument('--server-requirements', action='append', metavar='FILE',
                        help='check a local minClientVer policy against each approved client')
    parser.add_argument('--confirm-client-check', action='store_true',
                        help='allow pinned local programs to check private profiles offline, even in preview')
    parser.add_argument('--output', required=True, metavar='DIRECTORY', help='new private directory')
    parser.add_argument('--confirm-owner', action='store_true', help='I reviewed and own all input accesses')
    parser.add_argument('--include-credentials', action='store_true', help='retain credentials in the selected files')
    parser.add_argument('--confirm-credentials', action='store_true', help='I accept writing plaintext credentials')
    parser.add_argument('--confirm', metavar='SHA256', help='write the exact plan returned by the preview')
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
    policy = None
    if restricted:
        rules = device_policy_review._clash(doc) if kind == 'clash' else device_policy_review._sing_box(doc)
        policy = dict(schema=1, rules=[dict(match=host, action=action) for host, action in rules])
        if not device_policy_review.verify(data, kind, policy):
            raise VpnError('invalid_policy')
    references = [_Tag(tag.removeprefix('exit-')) for tag in tags]
    records = vpn_devices._records(kind, data, references, policy)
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


def _target(value):
    if value in ('clash', 'links', 'base64'):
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
    pins = {}
    if args.check_client:
        required = {target for target in targets if target[0] in _STRUCTURED}
        for value, path, digest in args.check_client:
            target = _target(value)
            if target not in required or target in pins:
                raise VpnError('invalid_client_pin')
            pins[target] = device_bundle_check.Pin(path, digest.lower())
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
    return pins, minimums


def _server_requirements(paths, targets, minimums):
    if len(paths) != 1 or any(kind in _URI for kind, _ in targets):
        raise VpnError('invalid_server_requirements')
    if not minimums:
        raise VpnError('missing_client_minimum')
    try:
        path = corporate_bundle.local_path(paths[0])
        raw = _read(path, _MAX_REQUIREMENTS)
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (set(doc) != {'schema', 'serverVersion', 'minClientVer'}
                or type(doc['schema']) is not int or doc['schema'] != 1):
            raise ValueError
        device_bundle_check.release(doc['serverVersion'])
        limits = doc['minClientVer']
        programs = device_bundle_check.PROGRAMS
        if type(limits) is not dict or set(limits) - set(programs.values()):
            raise ValueError
        parsed = {name: device_bundle_check.release(text) for name, text in limits.items()}
        return path, raw, doc['serverVersion'], {kind: parsed[programs[kind]] for kind, _ in targets}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise VpnError('invalid_server_requirements') from None


def _keep_selector(data, kind, pool, tags):
    # Saved profiles may omit usernames. Recomputing exit IDs from the
    # remaining fields can change the default choice. Preserve every original
    # reference and its endpoint across the two manual selector formats.
    doc = json.loads(data)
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
        options['destination_policy'] = policy
    data = vpn_devices.RENDERERS[kind](pool, **options).to_bytes()
    if tags is not None:
        data = _keep_selector(data, kind, pool, tags)
    ordered = pool if tags is not None else sorted(pool, key=lambda x: x.id)
    expected = [vpn_devices._expected(kind, item, credentials) for item in ordered]
    if (len(data) > _MAX_BYTES or vpn_devices._records(kind, data, tags or ordered, policy) != expected
            or (version is not None and not exportsvc.check_singbox(json.loads(data), version)[0])):
        raise VpnError('render_mismatch')
    return data


def _client(kind, version, pool, tags, policy, credentials):
    result = vpn_devices._transfer(kind, pool, credentials, credentials, version, policy)
    rejected = {key: [i + 1 for i in result['positions'][key]] for key in result['reasons']}
    if kind in _URI and tags is not None and policy is None:
        # Even an unrestricted selector has an explicit UDP refusal.
        rejected['udp_policy_not_representable'] = list(range(1, len(pool) + 1))
    if kind in _STRUCTURED:
        remote = [i for i, item in enumerate(pool, 1) if item.entry.endpoint.scheme == 'socks5h']
        if remote:
            rejected['remote_dns_marker_not_representable'] = remote
    if result['refusal'] and not rejected:
        rejected[result['refusal']] = list(range(1, len(pool) + 1))
    data = None
    if not rejected:
        data = _render(kind, version, pool, tags, policy, credentials)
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
    name = f'sing-box-{version}.json' if version else vpn_devices.FILENAMES[kind]
    row.update(filename=name, bytes=len(data))
    return row, data


def _publish(target, parent_info, files, recheck):
    from . import workspace_transfer as transfer

    parent = target.parent
    with corporate_bundle._directory(parent) as fd:
        if fd is not None and not os.path.samestat(parent_info, os.fstat(fd)):
            raise VpnError('changed_directory')
        temp = '.pwb-device-' + os.urandom(16).hex()
        stage = parent / temp
        ref = stage if fd is None else temp
        os.mkdir(ref, 0o700, dir_fd=fd)
        made = os.stat(ref, dir_fd=fd, follow_symlinks=False)
        created = {}
        try:
            vpn_distribution._safe(made, directory=True)
            with corporate_bundle._directory(ref, fd) as stage_fd:
                if stage_fd is not None and not os.path.samestat(made, os.fstat(stage_fd)):
                    raise VpnError('changed_directory')
                for name, content in files.items():
                    transfer._write_exclusive(stage_fd, stage, name, content, created)
                if set(os.listdir(stage if stage_fd is None else stage_fd)) != set(files):
                    raise VpnError('changed_directory')
                for name, saved in created.items():
                    path = stage / name if stage_fd is None else name
                    current = os.stat(path, dir_fd=stage_fd, follow_symlinks=False)
                    vpn_distribution._safe(current)
                    if transfer._stat_stamp(saved) != transfer._stat_stamp(current):
                        raise VpnError('changed_file')
                if stage_fd is not None:
                    os.fsync(stage_fd)
            recheck()
            if (not os.path.samestat(parent_info, corporate_bundle.local_path(target).parent.lstat())
                    or not os.path.samestat(made, os.stat(ref, dir_fd=fd, follow_symlinks=False))):
                raise VpnError('changed_directory')
            corporate_bundle._publish(fd, ref, target if fd is None else target.name)
        except transfer.WorkspaceTransferError:
            transfer._cleanup_stage(fd, ref, stage, made, created)
            raise VpnError('output_unavailable') from None
        except BaseException:
            transfer._cleanup_stage(fd, ref, stage, made, created)
            raise


def _bundle(args):
    if not args.confirm_owner or args.include_credentials != args.confirm_credentials:
        raise VpnError('confirmation_required')
    if not 1 <= len(args.client) <= _MAX_CLIENTS:
        raise VpnError('invalid_client')
    targets = [_target(value) for value in args.client]
    if len(set(targets)) != len(targets):
        raise VpnError('duplicate_client')
    pins, minimums = _client_pins(args, targets)
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise VpnError('private_storage_unavailable')
    source = corporate_bundle.local_path(args.input)
    output = corporate_bundle.local_path(args.output)
    parent = output.parent.lstat()
    if os.path.lexists(output):
        raise VpnError('output_exists')
    if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
        raise VpnError('unsafe_permissions')
    original = _read(source)
    pool, tags, policy = _profile(original, args.input_format)
    plan = dict(schema='device-bundle/1', input_format=args.input_format, entries=len(pool),
                input_types=sorted({item.entry.endpoint.scheme for item in pool}),
                credentials_present=sum(item.entry.username is not None for item in pool),
                include_credentials=args.include_credentials, destination_restricted=policy is not None,
                client_import='unknown', clients=[])
    server_limits = {}
    if args.server_requirements:
        server_path, server_bytes, server_version, server_limits = _server_requirements(
            args.server_requirements, targets, minimums)
        plan['server_version'] = server_version
    files = {}
    for kind, version in targets:
        row, data = _client(kind, version, pool, tags, policy, args.include_credentials)
        if (kind, version) in pins:
            check = device_bundle_check.check(kind, version, pins[kind, version], data,
                                              approved=minimums.get((kind, version)),
                                              server=server_limits.get(kind))
            row['client_check'] = check
            if data is not None and check['status'] != 'passed':
                numbers = list(range(1, len(pool) + 1))
                row.update(ready=False, filename=None, supported_input_types=[], rejected_records=numbers,
                           rejected={check['status']: numbers})
                row.pop('bytes')
                data = None
        plan['clients'].append(row)
        if data is not None:
            files[row['filename']] = data
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode('ascii'))
    for value in (os.fsencode(source), os.fsencode(output), original, *files.values()):
        digest.update(hashlib.sha256(value).digest())
    if args.server_requirements:
        digest.update(hashlib.sha256(os.fsencode(server_path)).digest())
        digest.update(hashlib.sha256(server_bytes).digest())
    for target in targets:
        if target in pins:
            digest.update(hashlib.sha256(os.fsencode(pins[target].path)).digest())
            digest.update(bytes.fromhex(pins[target].sha256))
    fingerprint = digest.hexdigest()
    if args.confirm is None:
        return dict(plan, ok=True, written=False, confirmation=fingerprint if files else None)
    if not files:
        raise VpnError('no_compatible_clients')
    if not re.fullmatch('[0-9a-f]{64}', args.confirm) or not hmac.compare_digest(args.confirm, fingerprint):
        raise VpnError('plan_changed')

    def recheck():
        if (_read(source) != original or
                (args.server_requirements and _read(server_path, _MAX_REQUIREMENTS) != server_bytes)):
            raise VpnError('plan_changed')

    _publish(output, parent, files, recheck)
    return dict(plan, ok=True, written=True)


def _show(plan):
    if 'server_version' in plan:
        print('Server version', plan['server_version'])
    print('Client | Supported input types | Rejected records by reason | File')
    for row in plan['clients']:
        label = row['client'] + ('@' + row['version'] if row['version'] else '')
        if 'client_check' in row:
            check = row['client_check']
            if 'approved_minimum_version' in check:
                label += f" (approved min {check['approved_minimum_version']})"
            if 'server_minimum_version' in check:
                label += f" (server min {check['server_minimum_version']})"
            label += (f" ({check['program']} {check['installed_version'] or 'unknown'}, "
                      f"min {check['minimum_version']}, {check['status']})")
        issues = ' / '.join(reason + ' ' + ','.join(map(str, numbers))
                            for reason, numbers in sorted(row['rejected'].items()))
        print(' | '.join([label, ', '.join(row['supported_input_types']) or '-',
                          issues or '-', row['filename'] or 'refused']))
    print('Credentials present', plan['credentials_present'])
    print('Include credentials', plan['include_credentials'])
    print('Destination restrictions', plan['destination_restricted'])
    print('Client import unknown')
    if plan['written']:
        print('Bundle written')
    elif plan['confirmation']:
        print('Preview only. Repeat with --confirm', plan['confirmation'])
    else:
        print('No compatible clients')


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        result = _bundle(args)
        if args.table:
            _show(result)
            return 0
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except FileExistsError:
        result = dict(ok=False, code='output_exists')
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError,
            AttributeError, NotImplementedError, personal.PersonalError):
        result = dict(ok=False, code='bundle_failed')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
