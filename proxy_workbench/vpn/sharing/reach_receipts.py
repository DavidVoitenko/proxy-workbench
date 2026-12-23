"""Owner-only receipts for explicitly saved HTTPS check histories."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import json
import re
import secrets
import sqlite3

from .. import distribution as vpn_distribution
from . import grants as vpn_grants
from ..exits import VpnError


_WINDOW = 64
_MAX_NUMBER = 2**53 - 1
_HEX = re.compile('[0-9a-f]{64}')


def _digest(value):
    return type(value) is str and _HEX.fullmatch(value)


def _mac(key, role, *items):
    payload = json.dumps(items, separators=(',', ':')).encode('ascii')
    return hmac.digest(key, b'pwb-reach-history-v1\0' + role + b'\0' + payload, 'sha256')


def _history_digest(status):
    # Match the closed projection and insertion order of reachability.js buildHistory.
    session = status['session']
    attempts = session['attempts']
    ports = [dict(port=row['port'], confirmed=0, no_return=0, no_request=0) for row in status['entries']]
    reports = 0
    for attempt in attempts:
        if attempt['results'] is not None:
            reports += 1
            for port, outcome in zip(ports, attempt['results'], strict=True):
                port[outcome] += 1
    history = dict(family=session['family'], state=status['state'], started=len(attempts), reports=reports,
                   missing=len(attempts) - reports, ports=ports, attempts=attempts)
    return hashlib.sha256(json.dumps(history, separators=(',', ':')).encode('ascii')).hexdigest()


@contextmanager
def _store(preview, *, write=False):
    # One row. The authenticated suffix contains a private server fingerprint
    # per issuance, never the host, report, peer, link identifier or date.
    path = vpn_distribution._local(preview.desk.path.parent / 'vpn-reach' / 'history.sqlite3')
    mode = '?mode=rw' if write else '?mode=ro'
    with vpn_grants._connection(path, mode, 1, initialize=write) as db, db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        if write:
            db.execute('CREATE TABLE IF NOT EXISTS issuer_v1 (id INTEGER PRIMARY KEY CHECK(id=1), '
                       'secret BLOB, high INTEGER, servers BLOB, seal BLOB)')
        row = db.execute('SELECT secret, high, servers, seal FROM issuer_v1 WHERE id=1').fetchone()
        if row is None and write:
            secret, high, servers = secrets.token_bytes(32), 0, b''
        else:
            if row is None:
                raise VpnError('store_unavailable')
            secret, high, servers, seal = row
            if (type(secret) is not bytes or len(secret) != 32 or type(high) is not int
                    or not 1 <= high <= _MAX_NUMBER or type(servers) is not bytes
                    or len(servers) != min(_WINDOW, high) * 32 or type(seal) is not bytes
                    or not hmac.compare_digest(seal, _mac(secret, b'index', high, servers.hex()))):
                raise VpnError('store_unavailable')
        owner = preview.restore
        key = _mac(secret, b'owner', owner._owner_uid(), owner._effective_owner_id(), str(path))
        yield db, secret, key, high, servers


def _receipt(key, number, digest):
    return dict(v=1, number=number, stamp=_mac(key, b'number', number).hex(),
                tag=_mac(key, b'report', number, digest).hex())


def _issue(preview, body):
    if (set(body) != {'action', 'confirm', 'id', 'digest'} or body['confirm'] is not True
            or type(body['id']) is not str or not _digest(body['digest'])):
        raise VpnError('invalid_request')
    share = preview.share
    with share.owner._lock:
        status = share.check_status()
        if (share.settings is None or 'session' not in status
                or status['state'] not in ('confirmed', 'partial', 'expired', 'revoked')
                or status['id'] != body['id'] or not hmac.compare_digest(_history_digest(status), body['digest'])):
            raise VpnError('preview_expired')
        # Retries and other windows must never turn a second download of a
        # single check into another observation, even if the first reply was lost.
        saved = share._reach.saved_receipt
        with _store(preview, write=saved is None) as (db, secret, key, high, servers):
            origin = _mac(key, b'server', share.settings.origin)
            if saved is not None:
                receipt = _receipt(key, saved['number'], body['digest'])
                if saved != receipt or _server(servers, high, saved['number']) != origin:
                    raise VpnError('preview_expired')
                return dict(receipt=receipt)
            number = high + 1
            if number > _MAX_NUMBER:
                raise VpnError('store_unavailable')
            servers = (servers + origin)[-32 * _WINDOW:]
            seal = _mac(secret, b'index', number, servers.hex())
            db.execute('INSERT OR REPLACE INTO issuer_v1 VALUES (1, ?, ?, ?, ?)', (secret, number, servers, seal))
            receipt = _receipt(key, number, body['digest'])
        share._reach.saved_receipt = receipt
        return dict(receipt=receipt)


def _server(servers, high, number):
    if not high - _WINDOW < number <= high:
        return None
    start = len(servers) - 32 * (high - number + 1)
    return servers[start:start + 32]


def _valid(row):
    return (type(row) is dict and set(row) == {'v', 'number', 'stamp', 'tag', 'digest'}
            and type(row['v']) is int and row['v'] == 1
            and type(row['number']) is int and 1 <= row['number'] <= _MAX_NUMBER
            and all(_digest(row[k]) for k in ('stamp', 'tag', 'digest')))


def _verify(preview, body):
    if (set(body) != {'action', 'receipts'} or type(body['receipts']) is not list
            or not 1 <= len(body['receipts']) <= 12 or not all(map(_valid, body['receipts']))):
        raise VpnError('invalid_request')
    with _store(preview) as (_, _, key, high, servers):
        settings = preview.share.settings
        origin = _mac(key, b'server', settings.origin) if settings else None
        for row in body['receipts']:
            number = row['number']
            expected = _receipt(key, number, row['digest'])
            stamp = hmac.compare_digest(expected['stamp'], row['stamp'])
            tag = hmac.compare_digest(expected['tag'], row['tag'])
            if not stamp and not tag:
                # A changed serial invalidates both fields. Recognize a stamp
                # from this window without exporting a stable owner identifier.
                if any(hmac.compare_digest(_mac(key, b'number', n).hex(), row['stamp'])
                       for n in range(max(1, high - _WINDOW + 1), high + 1)):
                    return dict(verdict='changed')
                return dict(verdict='unknown')
            if not stamp or not tag or number > high:
                return dict(verdict='changed')
            server = _server(servers, high, number)
            if server is None:
                return dict(verdict='stale')
            if origin is not None and not hmac.compare_digest(server, origin):
                return dict(verdict='different')
            origin = server
        numbers = [row['number'] for row in body['receipts']]
        if len(set(numbers)) != len(numbers):
            return dict(verdict='duplicate')
        if numbers != sorted(numbers):
            return dict(verdict='reverse')
        return dict(verdict='verified', latest=high)


def action(preview, body):
    if body.get('action') not in ('reach-verify', 'reach-receipt'):
        raise VpnError('invalid_request')
    verify = body['action'] == 'reach-verify'
    try:
        return _verify(preview, body) if verify else _issue(preview, body)
    except (sqlite3.Error, OSError, VpnError) as error:
        if isinstance(error, VpnError) and error.code in ('invalid_request', 'preview_expired'):
            raise
        if verify:
            return dict(verdict='unknown')
        raise VpnError('store_unavailable') from None
