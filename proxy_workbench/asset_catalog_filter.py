"""Private, forward-only selection of one signed domain blocklist for explicit offline use."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import asset_catalog as catalog, asset_catalog_bundles as bundles, corporate_bundle as files
from . import domain_blocklist, offline_kit as kit, pipx_mirror, vpn_distribution as dist
from .asset_catalog_geoip import _replace, _stamp
from .offline_delivery import _read_bounded
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


_FORMAT = 'proxy-workbench/signed-filter/v1'
_BAD = 'invalid_filter_selection'


def _locations(data):
    cache, key, _ = bundles._locations(data)
    return cache, key, cache.parent / 'signed-filter.json'


def _active(path, public):
    if not _stamp(path):
        return None
    dist._safe(path.lstat())
    raw = _read_bounded(path, 2048, _BAD)
    try:
        state = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        _require(type(state) is dict and state.keys() == {'format', 'publisher', 'active'}
                 and state['format'] == _FORMAT and bundles._release(state['active']) and _json(state) == raw, _BAD)
        _require(state['publisher'] == _sha(public), 'publisher_changed')
        return state['active']
    except VpnError:
        raise
    except (ValueError, RecursionError):
        raise VpnError(_BAD) from None


def select(args, public, doc, unchanged):
    _require('filter' in doc['assets'], 'filter_unavailable')
    cache, key, path = _locations(args.filter)
    root = cache / f'v{args.version}'
    _require(dist._local(args.directory) == root and dist._local(args.public_key_file) == key,
             'filter_location_mismatch')
    identity = _stamp(path.parent, folder=True)
    before = _stamp(path)
    current = _active(path, public)
    candidate = dict(version=args.version, catalog_sha256=args.confirm_sha256)
    state = dict(format=_FORMAT, publisher=_sha(public), active=candidate)

    def recheck():
        _require(_locations(path.parent) == (cache, key, path) and _stamp(path.parent, folder=True) == identity
                 and before == _stamp(path) and current == _active(path, public), 'changed_file')
        dist._safe(dist._local(root).lstat(), directory=True)
        catalog._history(cache, public, args.version, allow_current=True)
        unchanged()

    recheck()
    if args.preview and current == candidate:
        return dict(code='filter_current', applied=False, current=current)
    _require(current is None or args.version > current['version'], 'version_not_newer')
    pin = _sha(_json(dict(directory=str(path.parent), identity=identity, stamp=before, old=current, new=state)))
    if args.preview:
        return dict(code='filter_selection_planned', applied=False, current=current, select_sha256=pin)
    _require(args.select_filter == pin, 'install_plan_mismatch')
    with dist._writer(cache), files._directory(path.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(os.fstat(fd), path.parent.lstat()), 'changed_file')
        _replace((fd, identity), path, _json(state), before, recheck)
    return dict(code='filter_selected', applied=True, current=candidate, select_sha256=pin)


def read(data, *, confirm_sha256=None):
    """Consume the parsed filter from the authenticated bytes without reopening a file."""
    try:
        with kit._errors('file_unavailable'):
            cache, key, path = _locations(data)
            public = pipx_mirror._key(cache, key)
            active = _active(path, public)
            _require(active is not None, 'filter_unselected')
            root = cache / f"v{active['version']}"

            def guard():
                _require(_locations(path.parent) == (cache, key, path) and _active(path, public) == active,
                         'filter_selection_changed')
                dist._safe(dist._local(root).lstat(), directory=True)

            guard()
            args = SimpleNamespace(command='verify', version=active['version'], public_key_file=key,
                                   confirm_sha256=active['catalog_sha256'], preview=False, data=None, db=None)
            verified = {}
            report = catalog._verify(root, public, args, guard=guard, verified_filter=verified)
            _require('filter' in verified, 'filter_unavailable')
            if confirm_sha256 is not None:
                _require(bundles._digest(confirm_sha256), 'invalid_digest')
                _require(confirm_sha256 == report['assets']['filter']['sha256'], 'preview_changed')
            return verified['filter']
    except VpnError as exc:
        raise domain_blocklist.BlocklistError(exc.code) from None
    except UnsupportedAlgorithm:
        raise domain_blocklist.BlocklistError('signature_check_unavailable') from None
