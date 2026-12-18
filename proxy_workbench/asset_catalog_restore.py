"""Offline reversal of one approved full set. The commit marker gates signed readers."""
from __future__ import annotations

from contextlib import nullcontext
import os
from types import SimpleNamespace

from . import asset_catalog as catalog, asset_catalog_bundles as bundles, asset_catalog_geoip as country
from . import corporate_bundle as files, geo, geoip, offline_kit as kit, pipx_mirror, vpn_distribution as dist
from .asset_catalog_geoip import _stamp
from .offline_delivery import _read_bounded
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


def _commit(active, status):
    return _json(dict(active=active, status_sha256=_sha(status)))


def _restored_digest(target, folder, public, selection, *, current):
    """Authenticate the commit against the original plan, status and previous signed manifest."""
    issue = 'set_restore_changed'
    highest = int(folder.name[1:])
    intent, checkpoint = folder / 'set-restore', folder / 'set-plan.json'
    _require(_stamp(intent) and _stamp(checkpoint) and _stamp(folder / 'restored')
             and _read_bounded(folder / 'restored', 1, issue) == b'1', issue)
    original = _read_bounded(intent, 64, issue)
    _require(original == _sha(_read_bounded(checkpoint, 8192, issue)).encode(), issue)
    latest = catalog._catalog(folder, public, highest, current=False)
    plan, saved = bundles._checkpoint(target.parent.parent / 'signed-bundles.json', public, checkpoint,
                                      original.decode('ascii'), _sha(_json(latest)))
    active = saved['active']
    # An independently selected newer pair may have superseded the restored pair.
    _require(selection and (selection == dict(saved, highest=highest, previous=None)
                            or selection['active']['version'] > highest), issue)
    status = _read_bounded(geo.meta_path(target), 4096, issue)
    before = country._receipt(folder)
    geo_plan = plan.get('geoip')
    _require(type(geo_plan) is dict and geo_plan.get('previous_sha256') == before['sha256']
             and geo_plan.get('previous_status_sha256', before['meta_sha256']) == before['meta_sha256']
             == _sha(status) and country._installed_status(status, active['version'])
             and _read_bounded(folder / 'set-restored', 1024, issue) == _commit(active, status), issue)
    previous = catalog._catalog(folder.parent / f"v{active['version']}", public, active['version'], current=current)
    catalog._confirm(previous, active['catalog_sha256'])
    _require('geoip' in previous['assets'] and before['sha256'] == previous['assets']['geoip']['sha256'], issue)
    return before['sha256']


def country_revision(path):
    """Return a generation for a reader or cache, without rehashing a large file on cache hits."""
    with kit._errors('set_restore_changed'):
        target, history = country._paths(path.parent.parent)
        state = country._stamps(target)
        highest = country._history_version(history)
        folder = history / f'v{highest}'
        committed = _stamp(folder / 'set-restored') if highest else None
        digest = None
        if committed:
            cache, key, selection = bundles._locations(target.parent.parent, allow_missing_cache=True)
            public = pipx_mirror._key(cache, key)
            digest = _restored_digest(target, folder, public, bundles._read(selection, public), current=False)
        country._check(target, state)
        _require(state['database'], 'geoip_changed')
        return state['database'], (highest, committed, state['metadata']), digest


def check_active(data, public, selection):
    """Never dispatch @signed in the middle of a set switch or with a damaged restored DB."""
    target, history = country._paths(data)
    highest = country._history_version(history)
    if not highest:
        return
    folder = history / f'v{highest}'
    active = selection['active']
    if _stamp(folder / 'set-restored') and active['version'] <= highest:
        state, _, _ = country._snapshot(target)
        _require(state['sha256'] == _restored_digest(target, folder, public, selection, current=True),
                 'set_restore_changed')
        country._check(target, state)
    elif _stamp(folder / 'set-plan.json') and not _stamp(folder / 'restored'):
        if active['version'] == highest:
            doc = catalog._catalog(folder, public, highest)
            catalog._confirm(doc, active['catalog_sha256'])
            state, _, status = country._snapshot(target)
            _require('geoip' in doc['assets'] and state['sha256'] == doc['assets']['geoip']['sha256']
                     and country._installed_status(status, highest), 'geoip_changed')
            if _stamp(folder / 'set-status'):
                _require(status == _read_bounded(folder / 'set-status', 4096, 'geoip_changed'), 'geoip_changed')
            country._check(target, state)
        elif active['version'] < highest:
            _require(_stamp(folder / 'set-applied'), 'set_update_pending')
            _require(selection['highest'] >= highest, 'bundle_selection_changed')


def _release(cache, key, public, pin):
    version = pin['version']
    root = dist._local(cache / f'v{version}')
    dist._safe(root.lstat(), directory=True)
    args = SimpleNamespace(command='verify', version=version, confirm_sha256=pin['catalog_sha256'],
                           public_key_file=key, data=None, db=None, preview=True, target=None, country=None)
    doc = catalog._catalog(root, public, version)
    _require(all(kind in doc['assets'] for kind in (*bundles._KINDS, 'geoip')), 'incomplete_set')
    names = {catalog._CATALOG, catalog._SIGNATURE, *(catalog._asset_name(k) for k in doc['assets'])}
    inventory = kit._inventory(root, names)
    report = catalog._verify(root, public, args, expected=doc)
    return root, doc, inventory, report['preview']


def restore(args):
    _require(bundles._digest(args.original_sha256), 'invalid_digest')
    cache, key, selection = bundles._locations(args.data)
    target, history = country._paths(args.data)
    _require(_stamp(history, folder=True), 'set_recovery_unavailable')
    with (nullcontext() if args.preview else dist._writer(cache)):
        with (nullcontext() if args.preview else country._writer(target, country._stamps(target))) as writer:
            return _restore(args, cache, key, selection, target, history, writer)


def _restore(args, cache, key, selection, target, history, writer):
    public = pipx_mirror._key(cache, key)
    highest, latest = country._latest(history, public, allow_pending=True)
    _require(highest == args.version, 'version_mismatch')
    catalog._confirm(latest, args.confirm_sha256)
    folder = history / f'v{highest}'
    pending, committed = folder / 'set-restore', folder / 'set-restored'
    checkpoint = folder / 'set-plan.json'
    _require(_stamp(checkpoint), 'set_recovery_unavailable')
    plan, saved = bundles._checkpoint(selection, public, checkpoint, args.original_sha256, args.confirm_sha256)
    previous = saved['active']
    current = dict(version=highest, catalog_sha256=args.confirm_sha256)
    old_folder = history / f"v{previous['version']}"
    meta = geo.meta_path(target)
    paths = [key, selection, target, meta, checkpoint, pending, committed,
             *(folder / name for name in ('catalog.json', 'catalog.sig', 'applied', 'restored', 'set-applied',
                                          'set-status', 'before.json', 'previous.gz', 'previous.meta.json')),
             *(old_folder / name for name in ('catalog.json', 'catalog.sig', 'applied', 'restored'))]
    revisions = {path: _stamp(path) for path in paths}
    identity = _stamp(selection.parent, folder=True)
    if revisions[committed]:
        state, _, _ = country._snapshot(target)
        _require(state['sha256'] == _restored_digest(target, folder, public,
                                                     bundles._read(selection, public), current=False),
                 'set_restore_changed')
        country._check(target, state)
        raise VpnError('set_already_restored')
    resume = bool(revisions[pending])
    _require(resume or not revisions[folder / 'restored'], 'set_recovery_unavailable')
    _require(saved['highest'] < highest and revisions[old_folder / 'applied']
             and not revisions[old_folder / 'restored'] and plan.get('geoip_pin') and plan.get('pair_pin'),
             'set_recovery_unavailable')
    releases = [_release(cache, key, public, pin) for pin in (current, previous)]
    old = releases[1][1]
    _require(latest == releases[0][1] and old == catalog._catalog(old_folder, public, previous['version']),
             'set_history_mismatch')
    before = country._receipt(folder)
    raw = _read_bounded(folder / 'previous.gz', geoip.MAX_DOWNLOAD_BYTES, 'geoip_backup_mismatch')
    status = _read_bounded(folder / 'previous.meta.json', 4096, 'geoip_backup_mismatch')
    geo_plan = plan.get('geoip')
    _require(type(geo_plan) is dict and geo_plan.get('previous_sha256') == before['sha256']
             == old['assets']['geoip']['sha256'] == _sha(raw)
             and geo_plan.get('previous_status_sha256', before['meta_sha256']) == before['meta_sha256']
             == _sha(status) and country._installed_status(status, previous['version']), 'geoip_backup_mismatch')

    # An earlier reversal can leave both floors above the active version.
    floor = geo_plan.get('highest_version')
    _require(bundles._version(floor) and previous['version'] <= floor < highest, 'set_history_mismatch')
    if floor > previous['version']:
        marker = history / f'v{floor}' / 'set-restored'
        revisions[marker] = _stamp(marker)
        _require(revisions[marker] and _read_bounded(marker, 1024, 'set_history_mismatch')
                 == _commit(previous, status), 'set_history_mismatch')

    selected = bundles._read(selection, public)
    installed = dict(saved, highest=highest, active=current, previous=previous)
    restored = dict(saved, highest=highest, previous=None)
    applied = bool(revisions[folder / 'set-applied'])
    original = selected == saved and revisions[selection] and list(revisions[selection]) == plan.get('selection')
    missing = selected is None and revisions[folder / 'applied']
    _require(selected == installed or (resume and selected == restored) or (not applied and (original or missing)),
             'bundle_selection_changed')
    state, _, live_status = country._snapshot(target)
    new_hash = latest['assets']['geoip']['sha256']
    live_new = country._installed_status(live_status, highest)
    if live_new and ('previous_status_sha256' in geo_plan or revisions[folder / 'set-status']):
        _require(_read_bounded(folder / 'set-status', 4096, 'geoip_changed') == live_status, 'geoip_changed')
    if resume:
        _require(_read_bounded(pending, 64, 'set_history_mismatch') == args.original_sha256.encode(),
                 'set_history_mismatch')
    original_db = state['sha256'] == before['sha256'] and (resume or not revisions[folder / 'applied'])
    original_status = live_status == status and (resume or not applied and selected != installed)
    _require((state['sha256'] == new_hash or original_db) and (live_new or original_status), 'geoip_changed')

    def recheck():
        _require(identity == _stamp(selection.parent, folder=True)
                 and all(_stamp(path) == stamp for path, stamp in revisions.items())
                 and _sha(_read_bounded(checkpoint, 8192, 'invalid_set_history')) == args.original_sha256
                 and public == pipx_mirror._key(cache, key)
                 and (highest, latest) == country._latest(history, public, allow_pending=True), 'changed_file')
        for root, doc, inventory, _ in releases:
            dist._safe(dist._local(root).lstat(), directory=True)
            _require(inventory == kit._inventory(root, inventory[0]) and not inventory[1]
                     and doc == catalog._catalog(root, public, doc['version']), 'changed_file')

    recheck()
    digest = _sha(_json(dict(action='restore-set-v1', original=args.original_sha256, data=str(selection.parent),
                             identity=identity, stamps=list(revisions.values()), state=state, selected=selected,
                             releases=[item[2] for item in releases], restored=restored, before=before)))
    report = dict(ok=True, code='set_restore_planned', applied=False, resume=resume, restore_sha256=digest,
                  publisher=latest['publisher'], highest_version=highest, current=selected and selected['active'],
                  previous=previous, expires_at=old['expires_at'], assets=old['assets'], preview=releases[1][3],
                  geoip=dict(current_sha256=state['sha256'], previous_sha256=before['sha256']))
    if args.preview:
        return report
    _require(args.restore_sha256 == digest, 'install_plan_mismatch')

    def write(path, content, directory):
        country._replace(directory, path, content, revisions[path], recheck)
        revisions[path] = _stamp(path)
        _require(_read_bounded(path, len(content), 'changed_file') == content, 'changed_file')

    # Publish intent before any change visible to GeoIP or @signed readers.
    with files._directory(folder) as fd, files._directory(selection.parent) as data_fd:
        receipt_writer = fd, _stamp(folder, folder=True)
        if not resume:
            write(pending, args.original_sha256.encode(), receipt_writer)
        # Persist intent first, including on retry after a failed directory flush.
        if fd is not None:
            os.fsync(fd)
        if state['sha256'] != before['sha256']:
            write(target, raw, writer)
        if live_status != status:
            write(meta, status, writer)
        if selected != restored:
            write(selection, _json(restored), (data_fd, identity))
        if not revisions[folder / 'restored']:
            write(folder / 'restored', b'1', receipt_writer)
        if fd is not None:
            for directory in (writer[0], data_fd, fd):
                os.fsync(directory)
        write(committed, _commit(previous, status), receipt_writer)
        if fd is not None:
            os.fsync(fd)
        recheck()
    return dict(report, code='set_restored', applied=True, current=previous)
