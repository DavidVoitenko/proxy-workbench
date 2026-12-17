"""Owner-only local release review and optional, one-shot profile import."""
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


def _review(payload):
    version, digest, files = payload['version'], payload['confirm_sha256'], payload['files']
    _require(type(version) is str, 'invalid_version')
    try:
        version = catalog._version(version)
    except ValueError:
        raise VpnError('invalid_version') from None
    _require(type(digest) is str and re.fullmatch('[a-f0-9]{64}', digest), 'invalid_digest')
    key = _decode(payload['public_key'], 66, 'invalid_public_key')
    _require(delivery_signature._HEX.fullmatch(key), 'invalid_public_key')
    public = bytes.fromhex(key.decode('ascii'))
    _require(type(files) is dict and {catalog._CATALOG, catalog._SIGNATURE} <= files.keys(), 'invalid_files')
    raw = _decode(files[catalog._CATALOG], catalog._MAX_CATALOG, 'invalid_catalog')
    signature = _decode(files[catalog._SIGNATURE], 64, 'invalid_catalog_signature')
    doc = catalog._parse_catalog(raw, signature, public, version)
    catalog._confirm(doc, digest)
    assets = doc['assets']
    _require(assets.keys() <= _SUMMARY_FIELDS.keys(), 'invalid_files')  # CLI-only kinds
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


def _handle(app, payload):
    fields = {'action', 'public_key', 'version', 'confirm_sha256', 'files'}
    action = payload.get('action') if type(payload) is dict else None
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
