"""One private choice of signed sources and checks, consumed only on explicit request."""
from __future__ import annotations

import json
import os
import re
import sys
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import asset_catalog as catalog, corporate_bundle as files, offline_kit as kit
from . import paths, pipx_mirror, vpn_distribution as dist
from .asset_catalog_geoip import _replace, _stamp
from .offline_delivery import _read_bounded
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


_KINDS = ('source_bundle', 'check_bundle')
_FORMAT = 'proxy-workbench/signed-bundles/v1'
_BAD = 'invalid_bundle_selection'


def _locations(data):
    _require(os.name != 'nt' or sys.version_info >= (3, 13), 'private_storage_unavailable')
    data = dist._local(data)
    _require(_stamp(data, folder=True), 'data_required')
    cache, key = data / 'signed-assets', data / 'asset-publisher.pub'
    dist._safe(dist._local(cache).lstat(), directory=True)
    _require(_stamp(key), 'public_key_missing')
    return cache, key, data / 'signed-bundles.json'


def _digest(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value)


def _version(number):
    return type(number) is int and 1 <= number < 10**15


def _release(value):
    return (type(value) is dict and value.keys() == {'version', 'catalog_sha256'}
            and _version(value['version']) and _digest(value['catalog_sha256']))


def _read(path, public):
    """Treat a corrupt selection as an error, never a request to start over."""
    if not _stamp(path):
        return None
    dist._safe(path.lstat())
    raw = _read_bounded(path, 2048, _BAD)
    try:
        state = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        _require(type(state) is dict and state.keys() == {'format', 'publisher', 'highest', 'active', 'previous'}
                 and state['format'] == _FORMAT and _json(state) == raw, _BAD)
        high, active, prior = state['highest'], state['active'], state['previous']
        _require(_version(high) and _release(active) and active['version'] <= high, _BAD)
        if prior is not None:
            _require(_release(prior) and prior['version'] < active['version'] == high, _BAD)
        _require(state['publisher'] == _sha(public), 'publisher_changed')
        return state
    except VpnError:
        raise
    except (ValueError, RecursionError):
        raise VpnError(_BAD) from None


def select(args, public, doc, unchanged):
    cache, key, target = _locations(args.bundles)
    root = cache / f'v{args.version}'
    _require(dist._local(args.directory) == root and dist._local(args.public_key_file) == key,
             'bundle_location_mismatch')
    dist._safe(dist._local(root).lstat(), directory=True)
    _require(any(kind in doc['assets'] for kind in _KINDS), 'bundles_unavailable')
    identity = _stamp(target.parent, folder=True)
    before = _stamp(target)
    state = _read(target, public)
    active = state['active'] if state else None
    high = state['highest'] if state else 0
    candidate = dict(version=args.version, catalog_sha256=args.confirm_sha256)
    restore = state is not None and candidate == state['previous']
    _require(restore or args.version > high, 'version_not_newer')
    after = dict(format=_FORMAT, publisher=_sha(public), highest=max(high, args.version),
                 active=candidate, previous=None if restore else active)
    pin = _sha(_json(dict(directory=str(target.parent), identity=identity, stamp=before, old=state, new=after)))
    report = dict(code='bundle_restore_planned' if restore else 'bundle_selection_planned',
                  applied=False, current=active, highest_version=high, previous=after['previous'])
    report['restore_sha256' if restore else 'select_sha256'] = pin

    def recheck():
        _require((cache, key, target) == _locations(target.parent)
                 and _stamp(target.parent, folder=True) == identity and before == _stamp(target)
                 and state == _read(target, public), 'changed_file')
        dist._safe(dist._local(root).lstat(), directory=True)
        unchanged()

    recheck()
    if args.preview:
        return report
    _require(pin == (args.restore_bundles if restore else args.select_bundles), 'install_plan_mismatch')
    with dist._writer(cache), files._directory(target.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(os.fstat(fd), target.parent.lstat()), 'changed_file')
        _replace((fd, identity), target, _json(after), before, recheck)
    return dict(report, code='bundles_restored' if restore else 'bundles_selected', applied=True,
                current=candidate, highest_version=after['highest'])


def _verified(options, kinds, *, capture=None):
    data = getattr(options, 'data', None)
    cache, key, target = _locations(data if data is not None else paths.default_data())
    public = pipx_mirror._key(cache, key)
    state = _read(target, public)
    _require(state is not None, 'bundles_unselected')
    active = state['active']
    digest = active['catalog_sha256']
    _require(getattr(options, '_signed_catalog_sha256', digest) == digest, 'bundle_selection_changed')
    root = cache / f"v{active['version']}"

    def guard():
        _require(_locations(target.parent) == (cache, key, target) and state == _read(target, public),
                 'bundle_selection_changed')
        dist._safe(dist._local(root).lstat(), directory=True)

    guard()
    args = SimpleNamespace(command='verify', version=active['version'], confirm_sha256=digest,
                           public_key_file=key, data=None, db=None, preview=False)
    if capture is not None and getattr(options, '_signed_catalog_sha256', None) == digest:
        # Dispatch already checked the complete release, potentially including
        # a large country database. Reauthenticate only the requested bytes.
        report = catalog._catalog(root, public, active['version'])
        catalog._confirm(report, digest)
        for kind in kinds:
            _require(kind in report['assets'], kind + '_unavailable')
            pin = report['assets'][kind]
            raw = _read_bounded(root / catalog._asset_name(kind), pin['size'], 'asset_mismatch')
            _require(len(raw) == pin['size'] and _sha(raw) == pin['sha256'], 'asset_mismatch')
            capture[kind] = raw
        guard()
        _require(public == pipx_mirror._key(cache, key), 'changed_file')
        pipx_mirror.require_current(report)
    else:
        report = catalog._verify(root, public, args, guard=guard, bundles=capture)
        for kind in kinds:
            _require(kind in report['assets'], kind + '_unavailable')
    return digest


def pin(args):
    """Bind the resume key and both lazy CLI loaders to one verified release."""
    kinds = [kind for kind in _KINDS if getattr(args, kind, None) == '@signed']
    try:
        with kit._errors('file_unavailable'):
            args._signed_catalog_sha256 = _verified(args, kinds)
    except UnsupportedAlgorithm:
        raise VpnError('signature_check_unavailable') from None


def read(kind, options):
    """Return only the authenticated bytes. Do not return a path to reopen."""
    try:
        with kit._errors('file_unavailable'):
            _require(kind in _KINDS, 'invalid_asset_kind')
            captured = {}
            _verified(options, [kind], capture=captured)
            return captured[kind]
    except UnsupportedAlgorithm:
        raise VpnError('signature_check_unavailable') from None
