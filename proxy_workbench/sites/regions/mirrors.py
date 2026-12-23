"""Review a signed country's bucket order against the owner's existing asset pins."""
from __future__ import annotations

import os
import re

from proxy_workbench.delivery.catalog import releases as catalog, bundles
from proxy_workbench.delivery.catalog import filter as filters, geoip
from proxy_workbench.delivery.catalog import panel
from proxy_workbench.base import local_files as files
from . import options as region_options, presets
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.delivery.catalog.geoip import _stamp
from proxy_workbench.delivery.offline_delivery import _read_bounded
from proxy_workbench.delivery.pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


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


def _dns_approval(args, reference):
    """Check the owner's saved binding offline, without exposing local files or endpoint."""
    from proxy_workbench.network.dns import lab as dns_lab, lab_profile as dns_lab_profile

    _require(reference, 'dns_reference_unavailable')
    name, device, selection, binding = args.local_profile
    _require(name == reference['profile'], 'dns_profile_unapproved')
    _require(re.fullmatch('[a-fA-F0-9]{64}', binding), 'invalid_local_profile')
    paths = [dist._local(files.local_path(p)) for p in (device, selection, args.ca_file)]
    stamps = [_stamp(p) for p in paths]
    try:
        _, _, transport, _ = dns_lab_profile._load_selection(
            paths[:2], paths[2], expected_binding=binding.lower(), confirm_credentials=args.confirm_credentials)
    except dns_lab.LabInputError as error:
        raise presets.PresetError(error.code) from None
    _require(transport == reference['transport'], 'dns_transport_mismatch')
    # The binding covers device and CA bytes, endpoint and transport. Bind
    # the exact selection file too, including changes to its encoding.
    raw = _read_bounded(paths[1], 1024, 'invalid_lab_profile')
    _require(all(stamps) and stamps == [_stamp(p) for p in paths], 'changed_file')
    return _sha(_json([list(map(str, paths)), stamps, binding.lower(), _sha(raw), args.confirm_credentials]))


def _review(args, data, path, reviewed, joint):
    revision, expected = reviewed or (None, None)
    tracked = [data / region_options.PUBLIC_KEY, data / 'asset-publisher.pub']
    if reviewed:
        # Invalidate approval even on a byte-identical file replacement.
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
    raw = _read_bounded(path, panel.MAX_MIRROR_PLAN_BYTES, 'invalid_mirror_plan')
    new = dict(version=owner['version'], catalog_sha256=owner['catalog_sha256'], mirrors=item['asset_mirrors'])
    result = dict(country=code, revision=release['revision'], release_sha256=digest,
                  publisher_sha256=_sha(bytes.fromhex(key)), expires_at=release['expires_at'],
                  warning=item['warning'][args.language], asset_publisher_sha256=owner['publisher'],
                  previous_sha256=_sha(raw), plan=new, changed=owner['mirrors'] != new['mirrors'])
    if reviewed:
        result['previous_mirrors'] = owner['mirrors']
    scope = 'region-asset-mirrors-v1'
    if joint:
        _require(result['publisher_sha256'] != owner['publisher'], 'publisher_keys_must_differ')
        dns = _dns_approval(args, item.get('dns_lab'))
        scope = ['region-prepare-v1', dns]
        result.update(options=item['options'], dns_lab=item['dns_lab'],
                      effects=dict(check='return_options_only', dns_lab='verify_binding_only',
                                   asset_mirrors='replace_all' if result['changed'] else 'keep', network='none'))
        _require(presets._latest(presets._directory(data)) == tracked[-1], 'revision_changed')
        presets._current(release, presets._clock(None))
    _require(stamp and stamp == _stamp(path) and stamps == [_stamp(p) for p in tracked], 'changed_file')
    approval = _sha(_json([scope, str(data), identity, stamp, stamps, args.language, result]))
    return result, approval, identity, stamp


def prepare(args):
    """Approve one installed country's complete offline plan in a single transaction."""
    if not 1 <= args.revision <= presets._MAX_REVISION or not re.fullmatch('[a-fA-F0-9]{64}', args.sha256):
        raise presets.PresetError('invalid_arguments')
    args.language = args.language or 'en'
    return _run(args, (args.revision, args.sha256.lower()), args.confirm_plan, joint=True)


def run(args, *, reviewed=None):
    if args.confirm_mirrors is not None and len(args.confirm_mirrors) != 1:
        raise presets.PresetError('invalid_arguments')
    confirmation = args.confirm_mirrors[0] if args.confirm_mirrors else None
    return _run(args, reviewed, confirmation, joint=False)


def _run(args, reviewed, confirmation, *, joint):
    """The regional install lock also serializes reviewed mirror changes."""
    try:
        data = dist._local(files.local_path(args.data))
        path = data / 'asset-mirrors.json'
        _require(_stamp(data, folder=True), 'data_required')
        folder = dist._local(presets._directory(data))
        if confirmation is None:
            result, approval, _, _ = _review(args, data, path, reviewed, joint)
            return dict(result, status='preview', preview_sha256=approval)

        with presets._install_lock(folder, blocking=False), files._directory(data) as fd:
            result, approval, identity, stamp = _review(args, data, path, reviewed, joint)
            _require(confirmation.lower() == approval, 'plan_changed')
            if not result['changed']:
                return dict(result, status='unchanged')
            if fd is not None:
                info = os.fstat(fd)
                _require(identity == (info.st_dev, info.st_ino), 'changed_file')

            def recheck():
                _require(_review(args, data, path, reviewed, joint)[1] == approval, 'plan_changed')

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
