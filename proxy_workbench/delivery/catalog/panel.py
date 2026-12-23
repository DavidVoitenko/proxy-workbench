"""Owner-only signed release review and confirmed profile, data set, GeoIP or core changes."""
from __future__ import annotations

import base64
from dataclasses import asdict
import errno
import json
import re
import secrets
import sqlite3
import time
from threading import Event
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import mirrors as asset_catalog_mirrors
from . import releases as catalog
from proxy_workbench.base.storage import db
from .. import delivery_signature, pipx_mirror
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from ..pipx_update import _require
from proxy_workbench.vpn.exits import VpnError


# Allow room for base64 and JSON under the existing 32 MiB Desktop request limit.
_MAX_RELEASE = 23 * 1024 * 1024
_TTL = 120

# Never forward free text, dotted region version strings or future CLI details.
_SUMMARY_FIELDS = {
    'geodata': ('countries',),
    'profile': ('entry_class',),
    'filter': ('rules', 'exceptions'),
    'source_bundle': ('unique', 'duplicates'),
    'check_bundle': ('checks', 'hosts'),
}


def _decode(value, limit, code):
    _require(type(value) is str and 0 < len(value) <= 4 * ((limit + 2) // 3), code)
    try:
        raw = base64.b64decode(value, validate=True)
    except ValueError:
        raise VpnError(code) from None
    _require(len(raw) <= limit and base64.b64encode(raw).decode('ascii') == value, code)
    return raw


def _pins(payload):
    version, digest = payload['version'], payload['confirm_sha256']
    _require(type(version) is str, 'invalid_version')
    try:
        version = catalog._version(version)
    except ValueError:
        raise VpnError('invalid_version') from None
    _require(type(digest) is str and re.fullmatch('[a-f0-9]{64}', digest), 'invalid_digest')
    return version, digest


def _summary(kind, summary):
    fields = ('countries', 'ipv4_ranges', 'ipv6_ranges') if kind == 'geoip' else _SUMMARY_FIELDS[kind]
    row = {field: summary[field] for field in fields}
    if kind == 'check_bundle':
        row['types'] = len(summary['rule_types'])
    return row


def _review(payload):
    version, digest = _pins(payload)
    files = payload['files']
    key = _decode(payload['public_key'], 66, 'invalid_public_key')
    _require(delivery_signature._HEX.fullmatch(key), 'invalid_public_key')
    public = bytes.fromhex(key.decode('ascii'))
    _require(type(files) is dict and {catalog._CATALOG, catalog._SIGNATURE} <= files.keys(), 'invalid_files')
    raw = _decode(files[catalog._CATALOG], catalog._MAX_CATALOG, 'invalid_catalog')
    signature = _decode(files[catalog._SIGNATURE], 64, 'invalid_catalog_signature')
    doc = catalog._parse_catalog(raw, signature, public, version)
    catalog._confirm(doc, digest)
    assets = doc['assets']
    _require(assets.keys() <= _SUMMARY_FIELDS.keys() | {'profile_bundle'}, 'invalid_files')  # GeoIP stays on disk
    _require(files.keys() == {catalog._CATALOG, catalog._SIGNATURE, *(k + '.json' for k in assets)},
             'invalid_files')
    _require(len(raw) + len(signature) + sum(pin['size'] for pin in assets.values()) <= _MAX_RELEASE,
             'release_too_large')
    options = SimpleNamespace(target=None, country=None)
    preview = {}
    profile = bundle = None
    for kind, pin in assets.items():
        data = _decode(files[kind + '.json'], pin['size'], 'asset_mismatch')
        parsed = catalog._checked_asset(kind, pin, data)
        if kind == 'profile':
            profile = data
        summary = catalog._preview(kind, parsed, options)
        if kind == 'profile_bundle':
            bundle = parsed
            # Only the gallery fields needed to identify and review each choice.
            preview[kind] = [dict(id=row['id'], name=row['name'], entry_class=row['entry_class'],
                                  maintainer=row['maintainer'], digest=row['digest'], targets=row['targets'])
                             for row in summary]
            continue
        preview[kind] = _summary(kind, summary)
    pipx_mirror.require_current(doc)
    report = dict(ok=True, code='catalog_verified', version=version, catalog_sha256=digest,
                  publisher=doc['publisher'], expires_at=doc['expires_at'], assets=assets, preview=preview)
    return report, doc, profile, bundle


def _geoip(app, payload):
    from . import geoip as country
    from proxy_workbench.vpn import distribution as dist

    action = payload['action']
    restore = action in ('geoip-restore-plan', 'geoip-restore')
    applying = action in ('geoip-install', 'geoip-restore')
    fields = {'action', 'version', 'confirm_sha256'}
    if applying:
        fields.update(('confirm', 'ticket'))
    _require(payload.keys() == fields, 'invalid_request')
    version, digest = _pins(payload)
    if applying:
        ticket = payload['ticket']
        _require(payload['confirm'] is True and type(ticket) is str and re.fullmatch('[a-f0-9]{64}', ticket),
                 'invalid_request')
        with app.mutex:
            pending = getattr(app, '_asset_geoip_review', None)
            _require(pending and secrets.compare_digest(ticket, pending.ticket), 'install_plan_mismatch')
            app._asset_geoip_review = None
            _require((restore, version, digest) == pending.request, 'install_plan_mismatch')

    data = dist._local(app.data)
    key = catalog._workspace_key(data)
    cache = data / 'signed-assets'
    root = cache / f'v{version}'
    args = SimpleNamespace(command='verify', version=version, confirm_sha256=digest, public_key_file=key,
                           directory=root, data=data, db=None, preview=not applying, target=None, country=None,
                           install_geoip=pending.pin if applying and not restore else None,
                           restore_sha256=pending.pin if applying and restore else None)

    def guard():
        if applying:
            _require(0 <= time.monotonic() - pending.mono < _TTL
                     and 0 <= time.time() - pending.wall < _TTL, 'install_plan_mismatch')
        _require(not app.running(), 'geoip_busy')
        _require(catalog._workspace_key(data) == key, 'changed_file')
        if not restore:
            for path in (cache, root):
                dist._safe(dist._local(path).lstat(), directory=True)

    # The app lock excludes workers and direct GeoIP downloads. The catalog
    # writer also excludes signed CLI changes at publication time.
    country._paths(data)
    country._stamp(data / 'workbench.lock')
    with profile_gallery._desktop_lock(app):
        guard()
        if restore:
            result = country.restore(args, guard=guard, require_signed_live=True)
        else:
            result = catalog._verify(root, catalog._key(cache, key), args, guard=guard)
        if applying:
            app.geo_cache = (None, None)
            return dict(ok=True, code=result['code'], applied=True, version=version)

        guard()
        review = SimpleNamespace(ticket=secrets.token_hex(32), request=(restore, version, digest),
                                 pin=result['restore_sha256' if restore else 'install_sha256'],
                                 mono=time.monotonic(), wall=time.time())
        app._asset_geoip_review = review
        report = dict(ok=True, code=result['code'], applied=False, ticket=review.ticket, valid_seconds=_TTL,
                      version=version, catalog_sha256=digest, publisher=result['publisher'],
                      highest_version=result['highest_version'], previous_sha256=result['previous_sha256'])
        if restore:
            return dict(report, current_sha256=result['current_sha256'], ranges=result['preview'])
        return dict(report, expires_at=result['expires_at'], metadata_only=result['metadata_only'],
                    resume=result['resume'], ranges=result['preview']['geoip'], asset=result['assets']['geoip'],
                    valid_seconds=min(_TTL, result['expires_at'] - int(review.wall)))


MAX_MIRROR_PLAN_BYTES = 4096  # Five 512-character roots plus version, SHA-256 and JSON.


def _mirror_source(data):
    """The owner authorizes a particular catalog and an ordered set of public mirrors on disk."""
    from . import bundles
    from proxy_workbench.vpn import distribution as dist
    from .geoip import _stamp

    cache, key, _ = bundles._locations(data, allow_missing_cache=True)
    path = cache.parent / 'asset-mirrors.json'
    stamp = _stamp(path)
    _require(stamp, 'mirror_plan_required')
    raw = catalog.offline_delivery._read_bounded(path, MAX_MIRROR_PLAN_BYTES, 'invalid_mirror_plan')
    try:
        plan = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
    except (ValueError, RecursionError):
        raise VpnError('invalid_mirror_plan') from None
    _require(type(plan) is dict and plan.keys() == {'version', 'catalog_sha256', 'mirrors'}
             and bundles._version(plan['version']) and bundles._digest(plan['catalog_sha256']),
             'invalid_mirror_plan')
    asset_catalog_mirrors.sources(plan['mirrors'], assets=True)
    public = catalog._key(cache, key)
    _require(stamp == _stamp(path), 'changed_file')
    return dict(plan, publisher=catalog._sha(public)), _stamp(cache.parent, folder=True)


def _data_set(args, check):
    """Use the CLI transaction. Expose only counts, release pins and the combined approval."""
    from . import bundles, restore as asset_catalog_restore

    restore = args.command == 'restore-set'
    if restore:
        result = asset_catalog_restore.restore(args, check=check, require_filter=True)
        target = result['previous']
    else:
        result = bundles.update(args, check=check)
        target = dict(version=result['version'], catalog_sha256=result['catalog_sha256'])
    report = dict(ok=True, code=result['code'], applied=result['applied'], **target)
    if not args.preview:
        return report, None

    kinds = (*bundles._KINDS, 'geoip', 'filter')
    geo = result['geoip']
    report.update(publisher=result['publisher'], expires_at=result['expires_at'],
                  assets={k: result['assets'][k] for k in kinds},
                  preview={k: _summary(k, result['preview'][k]) for k in kinds},
                  bundles=result['current'] if restore else result['bundles']['current'],
                  filter=result['filter']['current'], previous_sha256=geo['previous_sha256'],
                  resume=result.get('resume', False))
    if restore:
        report.update(current_sha256=geo['current_sha256'], highest_version=result['highest_version'])
        return report, result['restore_sha256']
    if args.resume:
        report['reused'] = len(result['reused_assets'])
    if result['code'] == 'set_current':
        return report, None
    report.update(set_sha256=result['set_sha256'], geoip_current=geo['code'] == 'geoip_current',
                  metadata_only=geo.get('metadata_only', False))
    return report, result['set_sha256']


def _core_plan(data, plan, review, cpu, download, check):
    """CPU choices require authenticated metadata, never a speculative archive download."""
    from . import core
    from .geoip import _stamp

    report = dict(ok=True, code='core_mirrors', applied=False, **plan)
    if not review.builds:
        _require(cpu is None, 'platform_mismatch')
        report.update(current=core.current(data, review.default, review=review), core=asdict(review.default))
        return report, 'core-download'
    cached = data / 'signed-assets' / f"v{plan['version']}"
    if not download and not _stamp(cached, folder=True):
        _require(cpu is None, 'platform_mismatch')
        return dict(report, catalog_required=True), 'core-catalog'

    args = SimpleNamespace(command='update-core', data=data, preview=True, version=plan['version'],
                           confirm_sha256=plan['catalog_sha256'], mirror=plan['mirrors'] if download else None,
                           resume=download)
    result = core.update(args, check=check, review=review, cpu=cpu, choices=True)
    report.update({key: result[key] for key in ('current', 'choices', 'cpu', 'core', 'expires_at')})
    return report, 'core-download' if report['cpu'] else None


def _core(args, check):
    from . import core as asset_catalog_core

    result = asset_catalog_core.update(args, check=check, review=args.review, cpu=args.cpu)
    if not args.preview:
        return dict(ok=True, code=result['code'], applied=True, current=result['current']), None
    fields = ('ok', 'code', 'applied', 'version', 'catalog_sha256', 'publisher', 'expires_at',
              'core', 'current', 'resume_offset')
    report = {key: result[key] for key in fields}
    if args.cpu is not None:
        report['cpu'] = args.cpu
    return report, result['install_sha256']


def _mirror(app, payload):
    from . import core
    from .geoip import _stamp

    action = payload['action']
    kind, operation = action.split('-', 1)
    slot = f'_asset_{kind}_review'
    busy = kind + '_busy'
    download = operation in ('download', 'catalog')
    install = operation in ('install', 'restore')
    restore = operation in ('restore-plan', 'restore')
    confirmed = download or install
    original = cpu = review = None
    if confirmed:
        _require(payload.keys() == {'action', 'confirm', 'ticket'} and payload['confirm'] is True
                 and type(payload['ticket']) is str and re.fullmatch('[a-f0-9]{64}', payload['ticket']),
                 'invalid_request')
    elif kind == 'core' and operation in ('builds', 'cache') and 'cpu' in payload:
        cpu = payload['cpu']
        _require(payload.keys() == {'action', 'cpu'} and cpu in ('standard', 'compatible'), 'invalid_request')
    elif operation in ('recover-plan', 'restore-plan'):
        _require(payload.keys() == {'action', 'original_sha256'}, 'invalid_request')
        original = payload['original_sha256']
        _require(type(original) is str and re.fullmatch('[a-f0-9]{64}', original), 'invalid_digest')
    else:
        _require(payload.keys() == {'action'}, 'invalid_request')

    def fresh():
        _require(0 <= time.monotonic() - pending.mono < _TTL
                 and 0 <= time.time() - pending.wall < _TTL, 'install_plan_mismatch')

    with app.mutex:
        _require(not getattr(app, '_asset_mirror_busy', False), busy)
        if confirmed:
            pending = getattr(app, slot, None)
            _require(pending and secrets.compare_digest(payload['ticket'], pending.ticket), 'install_plan_mismatch')
        setattr(app, slot, None)
        if confirmed:
            _require(pending.action == action, 'install_plan_mismatch')
            original = pending.original
            cpu = pending.cpu
            fresh()
        _require(not app.running(), busy)
        app._asset_mirror_busy = True

    def inputs():
        plan, workspace = _mirror_source(app.data)
        if kind == 'core':
            workspace = (workspace, _stamp(app.data / 'asset-mirrors.json'),
                         _stamp(app.data / 'asset-publisher.pub'))
        return plan, workspace

    try:
        source = inputs()
        if kind == 'core':
            review = core._selection(app.data, desktop=True)
        if confirmed:
            _require(pending.source == source and pending.review == review, 'install_plan_mismatch')
        plan, _ = source

        def check():
            if install:
                fresh()
            _require(not app.running(), busy)
            _require(source == inputs(), 'changed_file')

        if operation in ('builds', 'catalog'):
            report, next_action = _core_plan(app.data, plan, review, cpu, download, check)
            cpu, pin = report.get('cpu'), None
        elif operation == 'plan':
            report = dict(ok=True, code=kind + '_mirrors', applied=False, **plan)
            pin = None
            next_action = kind + '-download'
        else:
            args = SimpleNamespace(data=app.data, preview=not install, version=plan['version'],
                                   confirm_sha256=plan['catalog_sha256'],
                                   mirror=plan['mirrors'] if download else None, resume=download)
            next_action = kind + ('-restore' if restore else '-install')

            approval = pending.pin if install else None
            if kind == 'core':
                args.command = 'update-core'
                args.install_core = approval
                args.review, args.cpu = review, cpu
                evaluate = _core
            elif restore:
                args.command = 'restore-set'
                args.original_sha256 = original
                args.restore_sha256 = approval
                evaluate = _data_set
            else:
                args.command = 'update-set'
                args.with_filter = True
                args.recover_set = original
                args.apply_set = approval
                evaluate = _data_set

            if install:
                _stamp(app.data / 'workbench.lock')
                with profile_gallery._desktop_lock(app):
                    try:
                        return evaluate(args, check)[0]
                    finally:
                        if kind == 'set':
                            # Even a failed commit can have replaced the database.
                            app.geo_cache = (None, None)
            # Never hold the Desktop mutex across a network request. The catalog
            # writer serializes cache publication with offline CLI operations.
            report, pin = evaluate(args, check)

        with app.mutex:
            check()
            if review:
                review.check(app.data)
            if report['code'] == 'set_current':
                return report
            approval = SimpleNamespace(action=next_action, source=source, original=original, cpu=cpu, review=review,
                                       ticket=secrets.token_hex(32), pin=pin, mono=time.monotonic(), wall=time.time())
            valid = min(_TTL, report['expires_at'] - int(approval.wall)) if 'expires_at' in report else _TTL
            _require(valid > 0, 'catalog_expired')
            if next_action is None:
                return report
            setattr(app, slot, approval)
            return dict(report, ticket=approval.ticket, valid_seconds=valid)
    finally:
        with app.mutex:
            app._asset_mirror_busy = False


def _installer_generation(app):
    """Apply the installed Desktop mirror policy, including shutdown and source changes."""
    service = app.version_notice.catalog
    with service._condition:
        if service._closed or service._pending or not service._can_use_mirror():
            return None
        return service._generation


def _prepare_options(app):
    from .. import update_preflight as check
    from proxy_workbench.vpn import distribution as dist

    try:
        check._target(check.PRODUCT_VERSION)
        desktop = _installer_generation(app) is not None
    except check.Refusal:
        desktop = False
    try:
        dist._pins(dist._target())
        core = True
    except VpnError:
        core = False
    return dict(ok=True, code='preparation_options', desktop=desktop, core=core)


def _prepare(app, payload):
    """Issue a short-lived approval for the CLI plan. Accept no client paths, keys or mirrors."""
    from . import prepare
    from .bundles import _digest

    action = payload['action']
    if action == 'prepare-options':
        _require(payload.keys() == {'action'}, 'invalid_request')
        return _prepare_options(app)

    download = action == 'prepare-download'
    cancel = action == 'prepare-cancel'
    if download or cancel:
        fields = {'action', 'ticket'}
        if download:
            fields.update(('confirm', 'download_sha256'))
            _require(payload.get('confirm') is True and _digest(payload.get('download_sha256')), 'invalid_request')
        _require(payload.keys() == fields and _digest(payload['ticket']), 'invalid_request')
    else:
        flags = ('desktop', 'core', 'data_set', 'with_filter', 'parallel')
        _require(payload.keys() == {'action', *flags} and all(type(payload[k]) is bool for k in flags),
                 'invalid_request')
        args = SimpleNamespace(data=app.data, download=None, verify_cache=action == 'prepare-cache',
                               **{k: payload[k] for k in flags})

    with app.mutex:
        pending = getattr(app, '_asset_prepare_review', None)
        if cancel:
            # Cancellation can arrive before the confirmed request, or while either branch is running.
            current = getattr(app, '_asset_prepare_active', None) or pending
            _require(current and secrets.compare_digest(current.ticket, payload['ticket']), 'download_plan_mismatch')
            current.stop.set()
            app._asset_prepare_review = None
            return dict(ok=True, code='cancel_requested', applied=False)
        _require(not getattr(app, '_asset_mirror_busy', False), 'prepare_busy')
        if download:
            _require(pending and secrets.compare_digest(pending.ticket, payload['ticket']), 'download_plan_mismatch')
        app._asset_prepare_review = None
        if download:
            _require(pending.digest == payload['download_sha256']
                     and 0 <= time.monotonic() - pending.mono < _TTL
                     and 0 <= time.time() - pending.wall < _TTL, 'download_plan_mismatch')
            args = pending.args
            args.download = [pending.digest]
        app._asset_prepare_active = pending if download else None
        app._asset_mirror_busy = True

    try:
        generation = None
        if args.desktop:
            generation = pending.generation if download else _installer_generation(app)

        def active():
            _require(not download or not pending.stop.is_set(), 'download_cancelled')
            _require(not app.running() and not getattr(app, '_gateway_closing', False), 'prepare_busy')
            if args.desktop:
                _require(generation is not None and _installer_generation(app) == generation,
                         'desktop_mirror_unavailable')
                _require(not app.version_notice.catalog.status()['checking'], 'prepare_busy')

        active()
        result = prepare.run(args, active=active)
        with app.mutex:
            active()
            app._asset_prepare_active = None
            if not result['ok']:
                return result
            if action == 'prepare-plan':
                review = SimpleNamespace(args=args, generation=generation, digest=result['download_sha256'],
                                         ticket=secrets.token_hex(32), stop=Event(),
                                         mono=time.monotonic(), wall=time.time())
                app._asset_prepare_review = review
                return dict(result, ticket=review.ticket, valid_seconds=_TTL)
            # Installation approvals belong to the separate offline review panels.
            fields = {'desktop': ('size', 'sha256'), 'core': ('expires_at', 'archive', 'sha256'),
                      'data_set': ('expires_at', 'assets')}
            verified = {kind: {key: report[key] for key in fields[kind]}
                        for kind, report in result['verified'].items()}
            return dict(ok=True, code='updates_cached', applied=False, plan=result['plan'], verified=verified)
    finally:
        with app.mutex:
            app._asset_prepare_active = None
            app._asset_mirror_busy = False


def _issue_ticket(app, action, pin, doc):
    review = SimpleNamespace(action=action, ticket=secrets.token_hex(32), pin=pin,
                             mono=time.monotonic(), wall=time.time())
    app._asset_profile_review = review
    return dict(ticket=review.ticket, valid_seconds=min(_TTL, max(0, doc['expires_at'] - int(review.wall))))


def _handle(app, payload):
    fields = {'action', 'public_key', 'version', 'confirm_sha256', 'files'}
    action = payload.get('action') if type(payload) is dict else None
    if action in ('prepare-options', 'prepare-plan', 'prepare-download', 'prepare-cache', 'prepare-cancel'):
        return _prepare(app, payload)
    if action in ('core-plan', 'core-builds', 'core-catalog', 'core-cache', 'core-download', 'core-install',
                  'set-plan', 'set-cache', 'set-download', 'set-install',
                  'set-recover-plan', 'set-restore-plan', 'set-restore'):
        kind = action.split('-', 1)[0]
        try:
            return _mirror(app, payload)
        except RuntimeError as exc:
            # exclusive_lock also wraps storage errors raised after acquiring the lock.
            cause = exc.__cause__
            if isinstance(cause, OSError) and cause.errno not in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                return dict(ok=False, code=kind + '_unavailable')
            return dict(ok=False, code=kind + '_busy')
        except OSError:
            return dict(ok=False, code=kind + '_unavailable')
    if action in ('geoip-plan', 'geoip-install', 'geoip-restore-plan', 'geoip-restore'):
        try:
            return _geoip(app, payload)
        except RuntimeError:
            return dict(ok=False, code='geoip_busy')
        except OSError:
            return dict(ok=False, code='geoip_unavailable')
    batch = action in ('plan-profiles', 'install-profiles', 'archive-profiles')
    _require(batch or action in ('preview', 'plan', 'install'), 'invalid_request')
    archiving = action == 'archive-profiles'
    applying = archiving or action in ('install', 'install-profiles')
    if batch:
        fields.add('profile_ids')
    if applying:
        fields.update(('confirm', 'ticket'))
        token = payload.get('ticket')
        _require(payload.get('confirm') is True and type(token) is str
                 and re.fullmatch('[a-f0-9]{64}', token), 'invalid_request')
    _require(payload.keys() == fields, 'invalid_request')
    if applying:
        with app.mutex:
            pending = getattr(app, '_asset_profile_review', None)
            _require(pending and secrets.compare_digest(token, pending.ticket), 'install_plan_mismatch')
            app._asset_profile_review = None
            _require(pending.action == action, 'install_plan_mismatch')

    report, doc, profile, bundle = _review(payload)
    if action == 'preview':
        return report
    source = catalog._select_profiles(bundle, payload['profile_ids']) if batch else None
    _require(batch or profile is not None, 'profile_unavailable')

    def current():
        # All input bytes were reverified in memory. The CLI plan binds the signed
        # manifest (including its publisher and every file digest) to this store.
        pipx_mirror.require_current(doc)
        if applying:
            _require(0 <= time.monotonic() - pending.mono < _TTL
                     and 0 <= time.time() - pending.wall < _TTL, 'install_plan_mismatch')

    args = SimpleNamespace(db=app.data / db.DB_FILENAME,
                           install_profile=pending.pin if action == 'install' else None,
                           install_profiles=pending.pin if action == 'install-profiles' else None,
                           archive_profiles=pending.pin if archiving else None)

    def evaluate():
        current()
        return catalog._profile_import(args, profile, report['catalog_sha256'], current,
                                       initialize=app.writable_connection, source=source)

    if applying:
        with profile_gallery._desktop_lock(app):
            _require(not app.running(), 'profile_database_unavailable')
            result = evaluate()
            if batch:
                response = dict(ok=True, code=result['code'], applied=True, profiles=result['profiles'])
                if not archiving:
                    receipt = result['archive_sha256']
                    response.update(archive_sha256=receipt, **_issue_ticket(app, 'archive-profiles', receipt, doc))
                return response
        return dict(ok=True, code=result['code'], applied=True,
                    profile_id=result['profile_id'], profile_revision=result['profile_revision'])

    result = evaluate()
    # Only the latest plan is usable. Keep neither the release nor profile text.
    with app.mutex:
        current()
        approval = _issue_ticket(app, 'install-profiles' if batch else 'install', result['install_sha256'], doc)
    key = 'profiles' if batch else 'profile'
    return dict(report, code=result['code'], applied=False, **{key: result[key]}, **approval)


def handler(app, payload):
    try:
        return _handle(app, payload)
    except VpnError as exc:
        return dict(ok=False, code=exc.code)
    except profile_gallery.GalleryError as exc:
        code = 'profile_database_unavailable' if exc.code == profile_gallery.E_GALLERY_IO else 'profile_rejected'
        return dict(ok=False, code=code)
    except (OSError, sqlite3.Error, db.DbError, RuntimeError):
        return dict(ok=False, code='profile_database_unavailable')
    except UnsupportedAlgorithm:
        return dict(ok=False, code='signature_check_unavailable')
    except (ValueError, TypeError, RecursionError, OverflowError):
        return dict(ok=False, code='invalid_request')
