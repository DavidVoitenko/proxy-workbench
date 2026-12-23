"""Read-only comparison of selected device-bundle bytes in the local owner window."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
from functools import partial

from . import bundle, bundle_check as check
from proxy_workbench.delivery import offline_kit
from ..clients.sing_box_pins import SING, SING_VERSION
from ..exits import VpnError


_FILES = re.compile(r'bundle\.json|server\.json|personal-device\.yaml|hiddify\.txt|sing-box-[0-9]{1,3}(?:\.[0-9]{1,3}){2}\.json')
_LIMITS = {'bundle.json': bundle._MAX_MANIFEST, 'server.json': bundle._MAX_REQUIREMENTS}
_MAX_SELECTION = 20 * 1024 * 1024


def _fields(obj, *names):
    if type(obj) is not dict or set(obj) != set(names):
        raise VpnError('invalid_request')


def _digest(text):
    if type(text) is not str or not re.fullmatch('[a-fA-F0-9]{64}', text):
        raise VpnError('trusted_sha256_required')
    return text.lower()


def _decode(text, limit):
    if type(text) is not str or len(text) > 4 * ((limit + 2) // 3):
        raise VpnError('invalid_request')
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError:
        raise VpnError('invalid_request') from None
    if len(raw) > limit or base64.b64encode(raw).decode('ascii') != text:
        raise VpnError('invalid_request')
    return raw


def _releases(*, mihomo=None):
    """Only the current packaged executable pins. Archive digests cannot identify a client."""
    releases = {}

    def add(sha256, program, version, platform):
        check.release(version)
        digest = _digest(sha256)
        if digest in releases:
            raise VpnError('invalid_manifest')
        releases[digest] = dict(program=program, version=version, platform=platform)

    if mihomo is None:
        mihomo = offline_kit._kit_pins()
    for target, pin in mihomo.items():
        add(pin.sha256, 'mihomo', pin.version[1:], target)
    for target, pin in SING.items():
        add(pin.sha256, 'sing-box', SING_VERSION, target)
    return releases


def _client(client):
    _fields(client, 'program', 'version', 'minimum', 'sha256', 'observed_sha256')
    kind = next((k for k, program in check.BUNDLE_PROGRAMS.items() if program == client['program']), None)
    if not kind:
        raise VpnError('invalid_request')
    # A browser-reported digest identifies a release, never an installation or a test run.
    observed = _digest(client['observed_sha256'])
    if not hmac.compare_digest(_digest(client['sha256']), observed):
        raise VpnError('client_mismatch')
    known = _releases().get(observed)
    if known and (known['program'] != client['program'] or known['version'] != client['version']):
        raise VpnError('client_release_mismatch')
    try:
        version = check.release(client['version'])
    except VpnError:
        raise VpnError('invalid_version') from None
    return (kind, version, check.approved_minimum(kind, client['minimum'])), known


def _compare(row, manifest, current, server_digest, snapshot, client):
    kind, declared, approved = client
    program = check.BUNDLE_PROGRAMS[kind]
    limit = current['minClientVer'].get(program)
    row['same_snapshot'] = manifest.snapshot_hash == server_digest
    row['previous_server_version'] = snapshot['serverVersion'] if snapshot else None
    downgrade = snapshot and check.release(current['serverVersion']) < check.release(snapshot['serverVersion'])
    row['additional_checks'] = manifest.matrix or manifest.loopback or manifest.previous_source == 'running_core'
    for item in row['clients']:
        target = item['client'], item['version']
        item['filename'] = bundle._filename(*target)
        if item['client'] != kind:
            item['status'] = 'wrong_program'
            continue
        if not limit:
            item['status'] = 'missing_server_minimum'
            continue
        # The CLI's no-data preview derives the same effective floor without launching a checker.
        report = check.check(kind, target[1], None, None, approved=approved, server=check.release(limit),
                             previous=manifest.profiles[target][0])
        item.update(previous_version=report['previous_version'], minimum_version=report['minimum_version'],
                    profile_minimum_version=report['profile_minimum_version'],
                    previous_server_minimum_version=snapshot['minClientVer'].get(program) if snapshot else None,
                    maximum_verified_version=report.get('maximum_verified_version'))
        if not row['ok']:
            item['status'] = 'files_unverified'
        elif downgrade:
            item['status'] = 'server_downgrade'
        else:
            try:
                check.require_release(kind, declared, check.release(report['minimum_version']))
            except VpnError as exc:
                item['status'] = exc.code
            else:
                item['status'] = 'within_limits'


def handler(app, payload):
    """No paths, persistence, execution, client imports, network checks or reissue approvals."""
    if payload == {'action': 'client_releases'}:
        return dict(releases=_releases())
    _fields(payload, 'confirm_owner', 'confirm_credentials', 'client', 'server', 'bundles')
    if payload['confirm_owner'] is not True or type(payload['confirm_credentials']) is not bool:
        raise VpnError('confirmation_required')
    client, known = _client(payload['client'])
    server = payload['server']
    _fields(server, 'sha256', 'content')
    raw = _decode(server['content'], bundle._MAX_REQUIREMENTS)
    server_digest = _digest(server['sha256'])
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), server_digest):
        raise VpnError('server_mismatch')
    current = bundle.parse_server_requirements(raw)
    selections = payload['bundles']
    if type(selections) is not list or not 1 <= len(selections) <= bundle._MAX_CLIENTS:
        raise VpnError('invalid_request')
    rows = []
    remaining = bundle._MAX_CLIENTS
    budget = _MAX_SELECTION
    for index, selection in enumerate(selections, 1):
        _fields(selection, 'sha256', 'files', 'unexpected')
        files = selection['files']
        if (type(files) is not dict or len(files) > bundle._MAX_CLIENTS + 2
                or type(selection['unexpected']) is not bool or not all(_FILES.fullmatch(n) for n in files)):
            raise VpnError('invalid_request')
        data = {n: _decode(v, _LIMITS.get(n, bundle._MAX_BYTES)) for n, v in files.items()}
        budget -= sum(map(len, data.values()))
        if budget < 0:
            raise VpnError('invalid_request')
        row = dict(index=index, ok=False, clients=[])
        rows.append(row)
        try:
            if 'bundle.json' not in data:
                raise VpnError('missing_manifest')
            manifest = bundle._manifest_bytes(data['bundle.json'], _digest(selection['sha256']), remaining)
        except VpnError as exc:
            row['code'] = exc.code
            continue
        remaining -= len(manifest.profiles)

        def snapshot(digest):
            saved = data['server.json']
            return bundle._verified_snapshot(saved, bundle.parse_server_requirements(saved), digest)

        saved = bundle._inspect_files(row, data, selection['unexpected'] or bool(data.keys() - manifest.names),
                                      manifest, payload['confirm_credentials'], snapshot,
                                      partial(bundle._verified_profile, data.__getitem__))
        _compare(row, manifest, current, server_digest, saved, client)
    program = payload['client']['program']
    return dict(schema='device-bundle-selection/1', bundles=rows, files_ok=all(row['ok'] for row in rows),
                server_version=current['serverVersion'], server_minimum=current['minClientVer'].get(program),
                client_platform=known['platform'] if known else None,
                program=program, declared_version=payload['client']['version'], approved_minimum=payload['client']['minimum'],
                within_limits=sum(c['status'] == 'within_limits' for row in rows for c in row['clients']),
                client_check='not_run', compatibility='unverified', written=False)
