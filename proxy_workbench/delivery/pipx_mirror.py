"""Signed local pipx catalog. No network transport or execution of media contents."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import sys
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import delivery_signature as signing, offline_delivery as delivery, offline_kit as kit
from . import pipx_update as update, portable_wheels as wheels
from proxy_workbench.vpn import distribution as files
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.vpn.exits import VpnError


_DOMAIN = b'proxy-workbench/pipx-mirror/v1\x00'
_CATALOG = 'catalog.json'
_SIGNATURE = 'catalog.sig'
_LIMIT = 8
_DAY = 86400
_require = update._require


def _key(root, path):
    with kit._errors('public_key_missing'):
        raw = delivery._read_bounded(signing._external(root, path), 66, 'invalid_public_key')
        _require(signing._HEX.fullmatch(raw), 'invalid_public_key')
        return bytes.fromhex(raw.decode('ascii'))


def require_current(record):
    start, end = record['issued_at'], record['expires_at']
    _require(type(start) is int and type(end) is int and 0 < end - start <= 90 * _DAY,
             'invalid_catalog_lifetime')
    now = int(time.time())
    _require(start <= now, 'catalog_not_yet_valid')
    _require(now < end, 'catalog_expired')


def _names(folder, allowed):
    kit._folder(files._local(folder))
    with os.scandir(folder) as entries:
        remaining = set(allowed)
        for entry in entries:
            _require(entry.name in remaining, 'unexpected_mirror_file')
            remaining.remove(entry.name)
    _require(not remaining, 'incomplete_mirror')


def _stamps(root, count):
    """Include earlier slots while later releases are being authenticated."""
    snapshot = {}
    folders = [root]
    for index in range(count):
        slot = root / f'release-{index:02d}'
        folders.extend([slot, slot / 'delivery', slot / 'delivery/app',
                        slot / 'delivery/cores', slot / 'wheels'])
    for folder in folders:
        snapshot[folder] = delivery._file_stamp(kit._folder(files._local(folder)))
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                _require(index < 130 and not entry.is_symlink(), 'unexpected_mirror_file')
                snapshot[Path(entry.path)] = delivery._file_stamp(os.lstat(entry.path))
    return snapshot


def _whitelist(folder, digest):
    """Verify locked bytes for any target. The recipient checks active dependency markers too."""
    lock = wheels._read(folder / wheels.LOCK, wheels.MAX_TEXT)
    _require(update._sha(lock) == digest, 'wheel_lock_mismatch')
    lines = lock.decode('ascii').splitlines()
    _require(5 <= len(lines) <= 259 and len(lines) % 2 == 1
             and lines[0] == '# Proxy Workbench offline wheels 1'
             and re.fullmatch(r'# target [A-Za-z0-9_.-]{1,128}', lines[1]), 'invalid_wheel_lock')
    roots = wheels._read(folder / wheels.ROOTS, wheels.MAX_TEXT)
    _require(lines[2] == '# roots-sha256 ' + update._sha(roots), 'wheel_lock_mismatch')
    allowed = {wheels.LOCK, wheels.ROOTS}
    seen = set()
    total = 0
    _, _, _, utils, versions = wheels._pep()
    for label, pin in zip(lines[3::2], lines[4::2], strict=True):
        _require(re.fullmatch(r'# [a-zA-Z0-9._+-]{1,236}\.whl', label), 'invalid_wheel_lock')
        name = label[2:]
        match = re.fullmatch(r'([a-z0-9-]+)==([a-zA-Z0-9.+!_-]+) --hash=sha256:([a-f0-9]{64})', pin)
        package, version, _, _ = utils.parse_wheel_filename(name)
        _require(match and package == match[1] and version == versions.Version(match[2])
                 and package not in seen and package != update.APP, 'invalid_wheel_lock')
        seen.add(package)
        allowed.add(name)
        raw = wheels._read(folder / name, wheels.MAX_WHEEL)
        total += len(raw)
        _require(total <= wheels.MAX_TOTAL and update._sha(raw) == match[3], 'wheel_lock_mismatch')
        meta, _ = wheels._wheel_metadata(raw)
        _require(utils.canonicalize_name(meta['Name']) == package and versions.Version(meta['Version']) == version,
                 'invalid_wheel_metadata')
    _names(folder, allowed)
    return lines[1].removeprefix('# target '), allowed


def _inspect(inputs, publisher):
    proof, app_name, _, _, conditions = update._application(inputs)
    _require(proof['key_sha256'] == publisher, 'publisher_changed')
    target, wheel_names = _whitelist(inputs.wheelhouse, inputs.lock_sha256)
    record = dict(version=proof['app_version'], target=target, app_sha256=inputs.app_sha256,
                  manifest_sha256=proof['manifest_sha256'], lock_sha256=inputs.lock_sha256,
                  conditions=conditions)
    pins = kit._kit_pins()
    # Derive paths from known layouts and the already authenticated wheel
    # lock. No user-supplied path strings are carried in catalog records.
    core_names = {kit.LISTING} | {pins[key].archive for key in proof['platforms']}
    parts = {
        'delivery': (inputs.delivery, {delivery.MANIFEST, delivery.GUIDE_HTML, delivery.GUIDE_TEXT}),
        'delivery/app': (inputs.delivery / delivery.APP_DIR, {app_name}),
        'delivery/cores': (inputs.delivery / delivery.CORES_DIR, core_names),
        'wheels': (inputs.wheelhouse, wheel_names),
    }
    return record, parts


def _slot(root, number, item, public_key_file):
    folder = root / f'release-{number:02d}'
    _names(folder, {'delivery', 'wheels', 'delivery.sig'})
    return argparse.Namespace(delivery=folder / 'delivery', signature=folder / 'delivery.sig',
                              wheelhouse=folder / 'wheels', public_key_file=public_key_file,
                              app_sha256=item['app_sha256'], lock_sha256=item['lock_sha256'])


def _copy(path, target, stage):
    path = files._local(path)
    with files._read(path, private=False) as (stream, info):
        _require(0 < info.st_size <= wheels.MAX_WHEEL, 'invalid_artifact_size')
        digest = delivery._stream_digest(stream, info.st_size, 'changed_file')
    delivery._stream_copy_new(path, target, info.st_size, digest, delivery._file_stamp(info), stage)


def _inventory(root, key_path):
    """Authenticate the index before reading any referenced payload."""
    public = _key(root, key_path)
    raw = delivery._read_bounded(root / _CATALOG, 65536, 'invalid_catalog')
    signature = delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, _DOMAIN + raw)
    except InvalidSignature:
        raise VpnError('invalid_catalog_signature') from None
    doc = json.loads(raw.decode('ascii'), object_pairs_hook=files._unique)
    _require(type(doc) is dict and doc.keys() == {'format', 'product', 'publisher', 'issued_at',
                                                 'expires_at', 'releases'}
             and type(doc['format']) is int and doc['format'] == 1 and doc['product'] == update.APP
             and doc['publisher'] == update._sha(public) and update._json(doc) == raw,
             'invalid_catalog')
    require_current(doc)
    rows = doc['releases']
    _require(type(rows) is list and 1 <= len(rows) <= _LIMIT, 'invalid_catalog')
    _names(root, {_CATALOG, _SIGNATURE} | {f'release-{i:02d}' for i in range(len(rows))})
    before = _stamps(root, len(rows))
    seen = set()
    for index, row in enumerate(rows):
        args = _slot(root, index, row, key_path)
        actual, _ = _inspect(args, doc['publisher'])
        _require(update._json(actual) == update._json(row), 'release_changed')
        identity = row['version'], row['target']
        _require(identity not in seen, 'ambiguous_release')
        seen.add(identity)
    _require(raw == delivery._read_bounded(root / _CATALOG, 65536, 'invalid_catalog')
             and signature == delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
             and public == _key(root, key_path) and before == _stamps(root, len(rows)), 'mirror_changed')
    require_current(doc)
    return doc, update._sha(raw)


def create(args):
    """Publish a complete new mirror only after authenticating the staged copy."""
    _require(1 <= len(args.release) <= _LIMIT and 1 <= args.valid_days <= 90, 'invalid_catalog_options')
    target = files._local(args.mirror)
    parent = kit._folder(target.parent)
    _require(not os.path.lexists(target), 'mirror_exists')
    public = _key(target, args.public_key_file)
    publisher = update._sha(public)
    releases = []
    for source, signature, wheelhouse, app_sha, lock_sha in args.release:
        inputs = argparse.Namespace(delivery=files._local(source), signature=files._local(signature),
                                    wheelhouse=files._local(wheelhouse), public_key_file=args.public_key_file,
                                    app_sha256=app_sha, lock_sha256=lock_sha)
        _require(not any(target.is_relative_to(path) for path in (inputs.delivery, inputs.wheelhouse)),
                 'separate_mirror_required')
        releases.append(inputs)
    rows = []
    with kit._staged_folder(target, parent, 'mirror_exists') as (root, stage):
        for index, inputs in enumerate(releases):
            row, parts = _inspect(inputs, publisher)
            _require(all((row['version'], row['target']) != (r['version'], r['target']) for r in rows),
                     'ambiguous_release')
            slot = root / f'release-{index:02d}'
            stage.mkdir(slot)
            for name, (directory, entries) in parts.items():
                stage.mkdir(slot / name)
                for filename in sorted(entries):
                    _copy(directory / filename, slot / name / filename, stage)
            _copy(inputs.signature, slot / 'delivery.sig', stage)
            staged, _ = _inspect(_slot(root, index, row, args.public_key_file), publisher)
            _require(row == staged, 'release_changed')
            rows.append(row)
        now = int(time.time())
        doc = dict(format=1, product=update.APP, publisher=publisher, issued_at=now,
                   expires_at=now + args.valid_days * _DAY, releases=rows)
        raw = update._json(doc)
        signature = signing.sign_from_stdin(_DOMAIN + raw, public)
        kit._write_new(root / _CATALOG, raw, stage)
        kit._write_new(root / _SIGNATURE, signature, stage)
        stage.check()
        checked, digest = _inventory(root, args.public_key_file)
        _require(doc == checked, 'mirror_changed')
        return dict(ok=True, code='mirror_created', catalog_sha256=digest, publisher=publisher,
                    expires_at=doc['expires_at'], releases=len(rows))


def select(args):
    """Reject any corrupt entry. Only valid but incompatible releases may be skipped."""
    root = files._local(args.mirror)
    doc, digest = _inventory(root, args.public_key_file)
    target = f'{sys.implementation.cache_tag}-{sys.platform}-{platform.machine()}'
    version = wheels._pep()[4].Version
    current = version(PRODUCT_VERSION)
    choices = []
    for index, row in enumerate(doc['releases']):
        candidate = version(row['version'])
        if (row['target'] != target or candidate <= current
                or candidate.is_prerelease and not args.include_preview):
            continue
        try:
            update._compatible(row['conditions'])
        except VpnError as exc:
            if exc.code not in ('python_incompatible', 'unsafe_schema_transition'):
                raise
            continue
        choices.append((candidate, index))
    for _, index in sorted(choices, reverse=True):
        candidate = _slot(root, index, doc['releases'][index], args.public_key_file)
        try:
            wheels.verify(candidate.wheelhouse, candidate.lock_sha256)
        except wheels.WheelError as exc:
            # Identical OS/CPU tags can have different libc or Python patch
            # requirements. Never downgrade selection on integrity failures.
            if str(exc) == 'wheel_incompatible':
                continue
            raise VpnError('wheelhouse_changed') from None
        break
    else:
        raise VpnError('no_compatible_newer_release')
    require_current(doc)
    row = doc['releases'][index]
    chosen = _slot(root, index, row, args.public_key_file)
    resolved = argparse.Namespace(**{**vars(args), **vars(chosen)})
    receipt = dict(catalog_sha256=digest, issued_at=doc['issued_at'], expires_at=doc['expires_at'],
                   publisher=doc['publisher'], target=target, version=row['version'],
                   manifest_sha256=row['manifest_sha256'], include_preview=args.include_preview)
    return resolved, receipt


def check(args):
    chosen, receipt = select(args)
    proof, report, _, _, _ = update._snapshot(chosen)
    _require(proof['manifest_sha256'] == receipt['manifest_sha256']
             and proof['key_sha256'] == receipt['publisher'] and report['target'] == receipt['target'],
             'mirror_changed')
    require_current(receipt)
    return dict(ok=True, code='mirror_verified', current_version=PRODUCT_VERSION,
                app_sha256=chosen.app_sha256, lock_sha256=chosen.lock_sha256,
                dependency_wheels=report['wheels'], **receipt)
