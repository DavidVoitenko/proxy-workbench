"""One private choice of signed sources and checks, consumed only on explicit request."""
from __future__ import annotations

from contextlib import nullcontext
import json
import os
import re
import sys
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import releases as catalog, mirrors as asset_catalog_mirrors
from proxy_workbench.base import local_files as files
from .. import offline_kit as kit
from . import geoip as country_db
from proxy_workbench.base import paths
from .. import pipx_mirror
from proxy_workbench.vpn import distribution as dist
from .geoip import _replace, _stamp
from ..offline_delivery import _read_bounded
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


_KINDS = ('source_bundle', 'check_bundle')
_FORMAT = 'proxy-workbench/signed-bundles/v1'
_BAD = 'invalid_bundle_selection'


def _locations(data, *, allow_missing_cache=False):
    _require(os.name != 'nt' or sys.version_info >= (3, 13), 'private_storage_unavailable')
    data = dist._local(data)
    _require(_stamp(data, folder=True), 'data_required')
    cache = data / 'signed-assets'
    if not allow_missing_cache or os.path.lexists(cache):
        dist._safe(dist._local(cache).lstat(), directory=True)
    key = catalog._workspace_key(data)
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
    return _parse_selection(_read_bounded(path, 2048, _BAD), public)


def _parse_selection(raw, public):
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


def update(args, *, check=None):
    """Fetch only for preview. Confirm the exact local pair or full set offline."""
    full = args.command == 'update-set'
    with_filter = full and args.with_filter
    approval = args.apply_set if full else args.select_bundles
    recovery = args.recover_set if full else None
    if recovery is not None:
        _require(_digest(recovery), 'invalid_digest')
        _require(not args.mirror and not args.resume, 'recovery_offline_only')
    required = (*_KINDS, 'geoip') if full else _KINDS
    if with_filter:
        required += ('filter',)
    _require(args.confirm_sha256 is not None, 'catalog_pin_required')
    if args.resume:
        _require(args.preview, 'preview_required')
        _require(args.mirror, 'invalid_mirrors')
    if not args.preview:
        _require(args.mirror is None, 'preview_required')
        _require(_digest(approval), 'invalid_digest')
    sources = asset_catalog_mirrors.sources(args.mirror, assets=True) if args.mirror else ()
    cache, key, target = _locations(args.data, allow_missing_cache=True)
    public = catalog._key(cache, key)
    root = dist._local(cache / f'v{args.version}')
    pins = dict(version=args.version, confirm_sha256=args.confirm_sha256, public_key_file=key)
    fetched = None
    if args.mirror and not root.exists():
        state = _read(target, public)
        _require(not state or args.version > state['highest'], 'version_not_newer')
        if full:
            _, history = country_db._paths(args.data)
            _require(args.version > country_db._latest(history, public)[0], 'version_not_newer')
        fetch = SimpleNamespace(command='fetch', preview=False, cache=cache, mirror=args.mirror, **pins)
        mirrors = catalog._Mirrors(sources, args.version, before_request=check)
        reuse = None
        if with_filter:
            active = state and state['active']
            reuse = {active['version']: active['catalog_sha256']} if active else {}
        fetched = catalog._fetch(fetch, required=required, resume=args.resume, mirrors=mirrors, reuse=reuse)
    dist._safe(cache.lstat(), directory=True)
    dist._safe(dist._local(root).lstat(), directory=True)
    verify = SimpleNamespace(command='update-set' if full else 'verify', directory=root,
                             with_filter=with_filter, bundles=target.parent, pair=True,
                             preview=args.preview, recover_set=recovery,
                             select_bundles=None if full else approval, apply_set=approval if full else None,
                             data=target.parent if full else None, db=None, country=None, target=None, **pins)
    result = catalog._verify(root, public, verify, guard=check)
    if args.resume or with_filter and args.mirror:
        result['reused_assets'] = fetched['reused_assets'] if fetched else sorted(result['assets'])
    return result


def _changes(cache, public, active, doc):
    # Compare publisher declarations even when the old release has expired.
    assets = {}
    if active:
        root = dist._local(cache / f"v{active['version']}")
        dist._safe(root.lstat(), directory=True)
        old = catalog._catalog(root, public, active['version'], current=False)
        catalog._confirm(old, active['catalog_sha256'])
        assets = old['assets']
    return {kind: dict(before=assets[kind]['sha256'] if kind in assets else None,
                       after=doc['assets'][kind]['sha256']) for kind in _KINDS}


def _checkpoint(path, public, checkpoint, digest, catalog_pin):
    dist._safe(checkpoint.lstat())
    raw = _read_bounded(checkpoint, 8192, 'invalid_set_history')
    _require(_sha(raw) == digest, 'set_history_mismatch')
    try:
        plan = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        _require(type(plan) is dict and _json(plan) == raw
                 and plan.get('action') in ('update-set-v2', 'update-set-v3')
                 and plan.get('catalog') == catalog_pin and plan.get('publisher') == _sha(public)
                 and plan.get('workspace') == list(_stamp(path.parent, folder=True)), 'set_history_mismatch')
        saved = plan.get('before')
        if plan['action'] == 'update-set-v3':
            active = plan.get('filter_before')
            _require('before' in plan and 'filter_before' in plan and (active is None or _release(active)),
                     'set_history_mismatch')
        if saved is not None or plan['action'] == 'update-set-v2':
            saved = _parse_selection(_json(saved), public)
    except VpnError:
        raise
    except (ValueError, RecursionError):
        raise VpnError('invalid_set_history') from None
    return plan, saved


def _set_selection(path, public, folder, args):
    """Only the independently saved original approval authenticates lost local history."""
    checkpoint = folder / 'set-plan.json'
    if args.recover_set is None:
        state = _read(path, public)
        _require(state is not None or not _stamp(checkpoint), 'bundle_history_missing')
        return state
    _require(_stamp(checkpoint) and not _stamp(folder / 'set-applied')
             and not _stamp(folder / 'restored'), 'set_recovery_unavailable')
    _, saved = _checkpoint(path, public, checkpoint, args.recover_set, args.confirm_sha256)
    try:
        live = _read(path, public)
    except VpnError as exc:
        if exc.code != _BAD:
            raise
    else:
        _require(live is None, 'bundle_selection_present')
    return saved


def update_set(args, public, doc, signature, raw, unchanged):
    """Bind one approval to both local plans. Keep both writer locks through the switch."""
    cache, _, selection = _locations(args.data)
    target, history = country_db._paths(args.data)
    folder = history / f'v{args.version}'
    review = SimpleNamespace(**dict(vars(args), preview=True))
    updating = args.version if args.with_filter else None

    def load(path, key):
        return _set_selection(path, key, folder, args)

    def check_install():
        # Before reserving a newer floor, authenticate the restored status,
        # selection and history. install() already hashes the live database.
        unchanged()
        if filters:
            filters.load(selection, public)
        highest = country_db._history_version(history, updating=updating)
        if highest and highest < args.version and _stamp(history / f'v{highest}' / 'set-restored'):
            from .restore import country_revision
            country_revision(target, revalidate=True)

    with (nullcontext() if args.preview else dist._writer(cache)):
        filters = None
        if args.with_filter:
            from .filter import SetFilter
            filters = SetFilter(args, public, doc, selection, folder)
            load = filters.load
        geo = country_db.install(review, public, doc, signature, raw, check_install, allow_current=True)
        if args.recover_set is not None and not filters:
            _require(geo['code'] == 'geoip_current' or geo.get('metadata_only'), 'set_recovery_unavailable')
        pair = select(review, public, doc, unchanged, load=load)
        pair_pin = pair.pop('select_sha256', None)
        geo_pin = geo.pop('install_sha256', None)
        report = dict(code='set_planned', applied=False, bundles=pair, geoip=geo)
        if filters:
            report['filter'] = filters.report
            if filters.pending:
                report['resume'] = True
        if pair_pin is None and geo_pin is None and not (filters and filters.pending):
            if filters:
                from .restore import check_active
                check_active(selection.parent, public, filters.before)
            _require(args.preview, 'version_not_newer')
            return dict(report, code='set_current')
        before = load(selection, public)
        if before is not None and geo_pin is not None and pair_pin is not None:
            meta = country_db.geo.meta_path(target)
            geo['previous_status_sha256'] = _sha(_read_bounded(meta, 4096, 'invalid_geoip_metadata')
                                                 if _stamp(meta) else b'{}')
        plan = _json(dict(action='update-set-v3' if filters else 'update-set-v2',
                          catalog=args.confirm_sha256, publisher=_sha(public),
                          workspace=_stamp(selection.parent, folder=True), recovery=args.recover_set,
                          selection=_stamp(selection), before=before, pair=pair, pair_pin=pair_pin,
                          geoip=geo, geoip_pin=geo_pin, **(filters.fields if filters else {})))
        pin = _sha(plan)
        if args.recover_set is not None:
            report['recovered_from'] = args.recover_set
        if args.preview:
            return dict(report, set_sha256=pin)
        _require(pin == args.apply_set, 'install_plan_mismatch')

        # Reserve the reviewed selection with the GeoIP receipt before the first
        # rename. A retry never overwrites that original checkpoint.
        with country_db._writer(target, country_db._stamps(target)) as writer:
            if geo_pin is None:
                current = country_db.install(review, public, doc, signature, raw, unchanged, allow_current=True)
                _require(current == geo, 'changed_file')
            else:
                args.install_geoip = geo_pin
                checkpoint = plan if filters or before is not None and pair_pin is not None else None
                geo = country_db.install(args, public, doc, signature, raw, check_install, writer=writer,
                                         set_plan=checkpoint)
                geo.pop('install_sha256')
            installed = country_db._stamps(target)

            def still_installed():
                country_db._check(target, installed)
                _require(_stamp(folder / 'applied') and not _stamp(folder / 'restored')
                         and country_db._latest(history, public, updating=updating) == (args.version, doc),
                         'changed_file')
                if filters:
                    filters.guard()
                    _require(_read_bounded(country_db.geo.meta_path(target), 4096, 'geoip_changed')
                             == _read_bounded(folder / 'set-status', 4096, 'geoip_changed'), 'geoip_changed')
                unchanged()

            if pair_pin is not None:
                args.select_bundles = pair_pin
                pair = select(args, public, doc, still_installed, cache_locked=True, load=load)
                pair.pop('select_sha256')
            else:
                _require(select(review, public, doc, still_installed, load=load) == pair, 'changed_file')
            if filters:
                filters.finish(pin, writer, still_installed)
            elif _stamp(folder / 'set-plan.json') and not _stamp(folder / 'set-applied'):
                files.publish_private_file(folder / 'set-applied', b'1')
        return dict(report, code='set_applied', applied=True, bundles=pair, geoip=geo, set_sha256=pin)


def select(args, public, doc, unchanged, *, cache_locked=False, load=_read):
    cache, key, target = _locations(args.bundles)
    _, history = country_db._paths(target.parent)
    updating = args.version if getattr(args, 'with_filter', False) else None
    highest = country_db._history_version(history, updating=updating)
    root = cache / f'v{args.version}'
    _require(dist._local(args.directory) == root and (
        args.public_key_file is None or dist._local(args.public_key_file) == key),
             'bundle_location_mismatch')
    dist._safe(dist._local(root).lstat(), directory=True)
    pair = getattr(args, 'pair', False)
    if pair:
        for kind in _KINDS:
            _require(kind in doc['assets'], kind + '_unavailable')
    else:
        _require(any(kind in doc['assets'] for kind in _KINDS), 'bundles_unavailable')
    identity = _stamp(target.parent, folder=True)
    before = _stamp(target)
    state = load(target, public)
    active = state['active'] if state else None
    high = state['highest'] if state else 0
    candidate = dict(version=args.version, catalog_sha256=args.confirm_sha256)

    def recheck():
        country_db._history_version(history, updating=updating)
        _require((cache, key, target) == _locations(target.parent)
                 and _stamp(target.parent, folder=True) == identity and before == _stamp(target)
                 and state == load(target, public), 'changed_file')
        dist._safe(dist._local(root).lstat(), directory=True)
        unchanged()

    if pair and args.preview and candidate == active:
        recheck()
        return dict(code='bundles_current', applied=False, current=active, highest_version=high,
                    previous=state['previous'])

    restore = not pair and state is not None and candidate == state['previous']
    if restore and highest and high == highest:
        _require(not country_db._filter_plan(history / f'v{highest}'), 'restore_set_required')
    _require(restore or args.version > high, 'version_not_newer')
    after = dict(format=_FORMAT, publisher=_sha(public), highest=max(high, args.version),
                 active=candidate, previous=None if restore else active)
    pin = _sha(_json(dict(directory=str(target.parent), identity=identity, stamp=before, old=state, new=after)))
    report = dict(code='bundle_restore_planned' if restore else 'bundle_selection_planned',
                  applied=False, current=active, highest_version=high, previous=after['previous'])
    if pair:
        report['bundle_changes'] = _changes(cache, public, active, doc)
    report['restore_sha256' if restore else 'select_sha256'] = pin

    recheck()
    if args.preview:
        return report
    _require(pin == (args.restore_bundles if restore else args.select_bundles), 'install_plan_mismatch')
    with (nullcontext() if cache_locked else dist._writer(cache)), files._directory(target.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(os.fstat(fd), target.parent.lstat()), 'changed_file')
        _replace((fd, identity), target, _json(after), before, recheck)
    return dict(report, code='bundles_restored' if restore else 'bundles_selected', applied=True,
                current=candidate, highest_version=after['highest'])


def _verified(options, kinds, *, capture=None):
    data = getattr(options, 'data', None)
    cache, key, target = _locations(data if data is not None else paths.default_data())
    public = catalog._key(cache, key)
    state = _read(target, public)
    _require(state is not None, 'bundles_unselected')
    active = state['active']
    digest = active['catalog_sha256']
    _require(getattr(options, '_signed_catalog_sha256', digest) == digest, 'bundle_selection_changed')
    root = cache / f"v{active['version']}"

    def guard():
        from .restore import check_active
        check_active(target.parent, public, state)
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
        _require(public == catalog._key(cache, key), 'changed_file')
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
