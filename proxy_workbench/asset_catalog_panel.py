"""Owner-only local release review and confirmed profile or offline GeoIP changes."""
from __future__ import annotations

import base64
import re
import secrets
import sqlite3
import time
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import asset_catalog as catalog, db, delivery_signature, pipx_mirror, profile_gallery
from .pipx_update import _require
from .vpn_exits import VpnError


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
    _require(assets.keys() <= _SUMMARY_FIELDS.keys(), 'invalid_files')  # GeoIP stays on disk
    _require(files.keys() == {catalog._CATALOG, catalog._SIGNATURE, *(k + '.json' for k in assets)},
             'invalid_files')
    _require(len(raw) + len(signature) + sum(pin['size'] for pin in assets.values()) <= _MAX_RELEASE,
             'release_too_large')
    options = SimpleNamespace(target=None, country=None)
    preview = {}
    profile = None
    for kind, pin in assets.items():
        data = _decode(files[kind + '.json'], pin['size'], 'asset_mismatch')
        parsed = catalog._checked_asset(kind, pin, data)
        if kind == 'profile':
            profile = data
        summary = catalog._preview(kind, parsed, options)
        preview[kind] = {field: summary[field] for field in _SUMMARY_FIELDS[kind]}
        if kind == 'check_bundle':
            preview[kind]['types'] = len(summary['rule_types'])
    pipx_mirror.require_current(doc)
    report = dict(ok=True, code='catalog_verified', version=version, catalog_sha256=digest,
                  publisher=doc['publisher'], expires_at=doc['expires_at'], assets=assets, preview=preview)
    return report, doc, profile


def _geoip(app, payload):
    from . import asset_catalog_geoip as country, vpn_distribution as dist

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
    key = data / 'asset-publisher.pub'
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
        _require(country._stamp(key), 'public_key_missing')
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
            result = catalog._verify(root, pipx_mirror._key(cache, key), args, guard=guard)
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


def _handle(app, payload):
    fields = {'action', 'public_key', 'version', 'confirm_sha256', 'files'}
    action = payload.get('action') if type(payload) is dict else None
    if action in ('geoip-plan', 'geoip-install', 'geoip-restore-plan', 'geoip-restore'):
        try:
            return _geoip(app, payload)
        except RuntimeError:
            return dict(ok=False, code='geoip_busy')
        except OSError:
            return dict(ok=False, code='geoip_unavailable')
    _require(action in ('preview', 'plan', 'install'), 'invalid_request')
    installing = action == 'install'
    if installing:
        fields.update(('confirm', 'ticket'))
        token = payload.get('ticket')
        _require(payload.get('confirm') is True and type(token) is str
                 and re.fullmatch('[a-f0-9]{64}', token), 'invalid_request')
    _require(payload.keys() == fields, 'invalid_request')
    if installing:
        with app.mutex:
            pending = getattr(app, '_asset_profile_review', None)
            _require(pending and secrets.compare_digest(token, pending.ticket), 'install_plan_mismatch')
            app._asset_profile_review = None

    report, doc, profile = _review(payload)
    if action == 'preview':
        return report
    _require(profile is not None, 'profile_unavailable')

    def current():
        # All input bytes were reverified in memory. The CLI plan binds the signed
        # manifest (including its publisher and every file digest) to this store.
        pipx_mirror.require_current(doc)
        if installing:
            _require(0 <= time.monotonic() - pending.mono < _TTL
                     and 0 <= time.time() - pending.wall < _TTL, 'install_plan_mismatch')

    args = SimpleNamespace(db=app.data / db.DB_FILENAME,
                           install_profile=pending.pin if installing else None)

    def evaluate():
        current()
        return catalog._profile_import(args, profile, report['catalog_sha256'], current,
                                       initialize=app.writable_connection)

    if installing:
        with profile_gallery._desktop_lock(app):
            _require(not app.running(), 'profile_database_unavailable')
            result = evaluate()
        return dict(ok=True, code=result['code'], applied=True,
                    profile_id=result['profile_id'], profile_revision=result['profile_revision'])

    result = evaluate()
    # Only the latest plan is usable. Keep neither the release nor profile text.
    with app.mutex:
        current()
        review = SimpleNamespace(ticket=secrets.token_hex(32), pin=result['install_sha256'],
                                 mono=time.monotonic(), wall=time.time())
        app._asset_profile_review = review
    return dict(report, code=result['code'], applied=False, profile=result['profile'],
                ticket=review.ticket, valid_seconds=min(_TTL, doc['expires_at'] - int(review.wall)))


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
