"""Review a signed country's bucket order against the owner's existing asset pins."""
from __future__ import annotations

import os

from . import asset_catalog as catalog, asset_catalog_bundles as bundles
from . import asset_catalog_filter as filters, asset_catalog_geoip as geoip
from . import asset_catalog_panel as panel, corporate_bundle as files
from . import region_options, region_presets as presets, vpn_distribution as dist
from .asset_catalog_geoip import _stamp
from .offline_delivery import _read_bounded
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


def _check_pins(data, owner):
    """Reject stale local plans even if the corresponding cache has been removed."""
    cache, key, target = bundles._locations(data, allow_missing_cache=True)
    public = catalog._key(cache, key)
    _require(_sha(public) == owner['publisher'], 'changed_file')
    version, digest = owner['version'], owner['catalog_sha256']
    if cache.exists() and catalog._history(cache, public, version, allow_current=True) == version:
        doc = catalog._catalog(cache / f'v{version}', public, version)
        _require(_sha(_json(doc)) == digest, 'catalog_mismatch')
    state = bundles._read(target, public)
    if state:
        _require(version >= state['highest'], 'version_not_newer')
    for pin in (state and state['active'], filters._active(data / 'signed-filter.json', public)):
        if pin:
            _require(version >= pin['version'], 'version_not_newer')
            _require(version != pin['version'] or digest == pin['catalog_sha256'], 'catalog_mismatch')
    _, history = geoip._paths(data)
    highest, record = geoip._latest(history, public)
    _require(version >= highest, 'version_not_newer')
    _require(version != highest or digest == _sha(_json(record)), 'catalog_mismatch')


def _review(args, data, path, reviewed):
    revision, expected = reviewed or (None, None)
    tracked = [data / region_options.PUBLIC_KEY, data / 'asset-publisher.pub']
    if reviewed:
        # Invalidate Desktop approval even on a byte-identical file replacement.
        tracked.append(presets._directory(data) / presets._release_name(revision, expected))
    stamps = [_stamp(p) for p in tracked]
    key = region_options._publisher(data, args.public_key)
    code, release, digest = presets._installed_country(data, args.country, key, None, expected)
    if reviewed:
        _require(release['revision'] == revision, 'revision_changed')
    item = release['countries'][code]
    _require('asset_mirrors' in item, 'asset_mirrors_unavailable')
    stamp = _stamp(path)
    owner, identity = panel._mirror_source(data)
    _check_pins(data, owner)
    raw = _read_bounded(path, 2048, 'invalid_mirror_plan')
    _require(stamp and stamp == _stamp(path) and stamps == [_stamp(p) for p in tracked], 'changed_file')
    new = dict(version=owner['version'], catalog_sha256=owner['catalog_sha256'], mirrors=item['asset_mirrors'])
    result = dict(country=code, revision=release['revision'], release_sha256=digest,
                  publisher_sha256=_sha(bytes.fromhex(key)), expires_at=release['expires_at'],
                  warning=item['warning'][args.language], asset_publisher_sha256=owner['publisher'],
                  previous_sha256=_sha(raw), plan=new, changed=owner['mirrors'] != new['mirrors'])
    if reviewed:
        # Only the Desktop owner dialog needs the full current destinations.
        result['previous_mirrors'] = owner['mirrors']
    approval = _sha(_json(['region-asset-mirrors-v1', str(data), identity, stamp, stamps, args.language, result]))
    return result, approval, identity, stamp


def run(args, *, reviewed=None):
    """The regional install lock also serializes reviewed mirror changes."""
    try:
        data = dist._local(files.local_path(args.data))
        path = data / 'asset-mirrors.json'
        _require(_stamp(data, folder=True), 'data_required')
        folder = dist._local(presets._directory(data))
        if args.confirm_mirrors is None:
            result, approval, _, _ = _review(args, data, path, reviewed)
            return dict(result, status='preview', preview_sha256=approval)

        _require(len(args.confirm_mirrors) == 1, 'invalid_arguments')
        with presets._install_lock(folder, blocking=False), files._directory(data) as fd:
            result, approval, identity, stamp = _review(args, data, path, reviewed)
            _require(args.confirm_mirrors[0].lower() == approval, 'plan_changed')
            if not result['changed']:
                return dict(result, status='unchanged')
            if fd is not None:
                info = os.fstat(fd)
                _require(identity == (info.st_dev, info.st_ino), 'changed_file')

            def recheck():
                _require(_review(args, data, path, reviewed)[1] == approval, 'plan_changed')

            geoip._replace((fd, identity), path, _json(result['plan']), stamp, recheck)
            try:
                presets._sync_directory(data)
            except OSError:
                result['storage_warning'] = 'directory_sync_failed'
            return dict(result, status='applied')
    except presets.PresetError:
        raise
    except VpnError as error:
        raise presets.PresetError(error.code) from None
    except (OSError, RuntimeError, ValueError, TypeError):
        raise presets.PresetError('storage_error') from None
