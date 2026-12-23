"""Owner-only Desktop controls for personal-ca. No file paths from clients."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time

from proxy_workbench.network.corporate import personal_ca as trust
from proxy_workbench.network.corporate.personal_ca import ApprovalError


_LIFETIME = 120
_FIELDS = {
    'status': set(),
    'preview': {'origin', 'pem'},
    'cancel': {'review'},
    'enable': {'review', 'confirm_origin', 'confirm_sha256', 'confirm'},
    'replace': {'review', 'confirm_origin', 'confirm_sha256', 'confirm'},
    'revoke': {'approval', 'confirm'},
}


def _current(record):
    if record is None:
        return None
    # Compare the entire private record, including the random revision, even
    # when only the service name or formatting of a certificate has changed.
    snapshot = json.dumps(record, sort_keys=True, separators=(',', ':')).encode('ascii')
    result = dict(approval=hashlib.sha256(snapshot).hexdigest(),
                  source='import' if record['schema'] == trust._IMPORT else 'file',
                  origin=record.get('origin'), origin_sha256=record['origin_sha256'],
                  ca_sha256=record['ca_sha256'], pem_sha256=record['pem_sha256'])
    try:
        facts, _ = trust._validated(record)
    except (ValueError, OSError):
        # An expired root or missing CLI file must still be revocable.
        return dict(result, valid=False)
    return dict(result, valid=True, **{k: facts[k] for k in ('not_before', 'not_after')})


def _preview(desk, path, payload):
    desk._personal_ca_review = None
    trust._ca()
    origin, scope = trust._origin(payload['origin'])
    pem = payload['pem']
    facts, _ = trust._import_material(pem)
    current = _current(trust._load(path))
    operation = 'replace' if current else 'enable'
    nonce = secrets.token_hex(32)
    record = dict(schema=trust._IMPORT, origin=origin, origin_sha256=scope,
                  certificate_pem=pem, ca_sha256=facts['ca_sha256'],
                  pem_sha256=facts['pem_sha256'], revision=secrets.token_hex(32))
    desk._personal_ca_review = dict(token=hashlib.sha256(nonce.encode('ascii')).digest(),
                                    created=time.monotonic(), wall=time.time(), path=path,
                                    current=current, record=record, operation=operation)
    return dict(ok=True, current=current, candidate=dict(origin=origin, **facts),
                operation=operation, review=nonce, seconds=_LIFETIME)


def _fresh(pending):
    return (0 <= time.monotonic() - pending['created'] < _LIFETIME
            and 0 <= time.time() - pending['wall'] < _LIFETIME)


def _consume(desk, path, payload):
    pending = getattr(desk, '_personal_ca_review', None)
    nonce = payload['review']
    if (not pending or type(nonce) is not str or not trust._HEX.fullmatch(nonce)
            or not hmac.compare_digest(pending['token'], hashlib.sha256(nonce.encode('ascii')).digest())):
        raise ApprovalError('stale_review')
    desk._personal_ca_review = None
    if pending['path'] != path or not _fresh(pending):
        raise ApprovalError('stale_review')
    return pending


def _action(desk, payload):
    if type(payload) is not dict:
        raise ApprovalError('invalid_request')
    operation = payload.get('action')
    if (type(operation) is not str or operation not in _FIELDS
            or set(payload) != _FIELDS[operation] | {'action'}):
        raise ApprovalError('invalid_request')
    path = trust._location(desk.path.parent)
    if operation == 'status':
        pending = getattr(desk, '_personal_ca_review', None)
        if pending and not _fresh(pending):
            desk._personal_ca_review = None
        return dict(ok=True, current=_current(trust._load(path)))
    if operation == 'preview':
        return _preview(desk, path, payload)
    if operation == 'cancel':
        _consume(desk, path, payload)
        return dict(ok=True)
    if payload['confirm'] is not True:
        raise ApprovalError('confirmation_required')
    if operation == 'revoke':
        with trust._writer(path):
            previous = trust._load(path)
            current = _current(previous)
            key = payload['approval']
            if (not current or type(key) is not str or not trust._HEX.fullmatch(key)
                    or not hmac.compare_digest(current['approval'], key)
                    or trust._load(path) != previous):
                raise ApprovalError('approval_changed')
            desk._personal_ca_review = None
            path.unlink()
            trust._sync_directory(path.parent)
        return dict(ok=True, current=None)

    pending = _consume(desk, path, payload)
    if pending['operation'] != operation:
        raise ApprovalError('stale_review')
    candidate = pending['record']
    pin = payload['confirm_sha256']
    if payload['confirm_origin'] != candidate['origin']:
        raise ApprovalError('origin_mismatch')
    if (type(pin) is not str or not re.fullmatch('[a-fA-F0-9]{64}', pin)
            or not hmac.compare_digest(pin.lower(), candidate['pem_sha256'])):
        raise ApprovalError('pem_pin_mismatch')
    with trust._writer(path):
        previous = trust._load(path)
        if _current(previous) != pending['current']:
            raise ApprovalError('approval_changed')
        if not _fresh(pending):
            raise ApprovalError('stale_review')
        trust._save_import(path, previous, candidate)
        return dict(ok=True, current=_current(candidate))


def handler(app, payload):
    try:
        desk = app.personal
        with desk.lock:
            return _action(desk, payload)
    except ApprovalError as exc:
        return dict(ok=False, code=exc.code)
    except (OSError, RuntimeError, ValueError, TypeError, ImportError, OverflowError):
        return dict(ok=False, code='approval_unavailable')
