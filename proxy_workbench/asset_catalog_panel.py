"""Owner-only, in-memory review of an explicitly pinned local release."""
from __future__ import annotations

import base64
import re
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import asset_catalog as catalog, delivery_signature, pipx_mirror
from .pipx_update import _require
from .vpn_exits import VpnError


# Allow room for base64 and JSON under the existing 32 MiB Desktop request limit.
_MAX_RELEASE = 23 * 1024 * 1024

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
    _require(type(payload) is dict and payload.keys() == {
        'action', 'public_key', 'version', 'confirm_sha256', 'files'
    } and payload['action'] == 'preview', 'invalid_request')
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
    _require(files.keys() == {catalog._CATALOG, catalog._SIGNATURE, *(k + '.json' for k in assets)},
             'invalid_files')
    _require(len(raw) + len(signature) + sum(pin['size'] for pin in assets.values()) <= _MAX_RELEASE,
             'release_too_large')
    options = SimpleNamespace(target=None, country=None)
    preview = {}
    for kind, pin in assets.items():
        data = _decode(files[kind + '.json'], pin['size'], 'asset_mismatch')
        parsed = catalog._checked_asset(kind, pin, data)
        summary = catalog._preview(kind, parsed, options)
        preview[kind] = {field: summary[field] for field in _SUMMARY_FIELDS[kind]}
        if kind == 'check_bundle':
            preview[kind]['types'] = len(summary['rule_types'])
    pipx_mirror.require_current(doc)
    return dict(ok=True, code='catalog_verified', version=version, catalog_sha256=digest,
                publisher=doc['publisher'], expires_at=doc['expires_at'], assets=assets, preview=preview)


def handler(app, payload):
    try:
        return _review(payload)
    except VpnError as exc:
        return dict(ok=False, code=exc.code)
    except UnsupportedAlgorithm:
        return dict(ok=False, code='signature_check_unavailable')
    except (ValueError, TypeError, RecursionError, OverflowError):
        return dict(ok=False, code='invalid_request')
