"""Private, bounded proof of a confirmed file. Never an authorization or evidence."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3

from proxy_workbench.base.held import patiently
from proxy_workbench.base import file_vault
from .. import distribution as vpn_distribution
from ..sharing import grants as vpn_grants
from ..exits import VpnError


LIMIT = 64
_ROW = 64  # two SHA-256 tags, for lookup and exact comparison


def binding(preview, item, inputs):
    """Exclude ephemeral connection/unlock IDs, but bind the actual vault and access."""
    owner, desk = preview.restore, preview.desk
    storage = item['storage']
    store = desk._store(storage)
    if storage == 'file':
        try:
            store.vault.require_current(store.vault.unlock_id)
        except (OSError, file_vault.VaultError):
            raise VpnError('approval_expired') from None
    access = desk._access(store, item)
    context = [owner._owner_uid(), owner._effective_owner_id(), str(desk.path.absolute()),
               owner._storage_anchor(storage), storage, access.as_row(), inputs['scope'],
               inputs['policy'], inputs['blocklist'], inputs['rules'], inputs['reference']]
    return hashlib.sha256(json.dumps(context, separators=(',', ':')).encode()).hexdigest()


def _path(preview):
    return vpn_distribution._local(preview.desk.path.parent / 'vpn-policy' / 'profiles.sqlite3')


def _tag(key, role, data):
    return hmac.digest(key, b'pwb-policy-profile-v1\0' + role + b'\0' + data, 'sha256')


def _read(db, create):
    if create:
        db.execute('CREATE TABLE IF NOT EXISTS profiles_v1 (id INTEGER PRIMARY KEY CHECK(id=1), '
                   'salt BLOB, entries BLOB, seal BLOB)')
    rows = db.execute('SELECT id, salt, entries, seal FROM profiles_v1 LIMIT 2').fetchall()
    if not rows and create:
        return secrets.token_bytes(32), b''
    (number, salt, entries, seal), = rows
    if (number != 1 or type(salt) is not bytes or len(salt) != 32
            or type(entries) is not bytes or len(entries) % _ROW or len(entries) > LIMIT * _ROW
            or type(seal) is not bytes or not hmac.compare_digest(seal, _tag(salt, b'index', entries))):
        raise ValueError
    return salt, entries


def _exists(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _receipt(preview, digest, scope, *, validate=None, remember=False):
    path = _path(preview)
    # A default download must supersede any older receipt for identical bytes.
    # Neither a lookup nor a default download creates a directory or database.
    if not remember and not _exists(path):
        return False
    write = validate is not None
    mode = '?mode=rw' if write else '?mode=ro'
    with vpn_grants._connection(path, mode, 1, initialize=remember) as db, db:
        if path.stat().st_size > 256 << 10:
            raise ValueError
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 64 << 10)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        salt, entries = _read(db, remember)
        key = _tag(salt, b'file', digest)
        record = key + _tag(salt, b'binding', key + scope.encode('ascii'))
        rows = [entries[i:i + _ROW] for i in range(0, len(entries), _ROW)]
        if not write:
            return any(hmac.compare_digest(row, record) for row in rows)
        kept = [row for row in rows if not hmac.compare_digest(row[:32], key)]
        if remember:
            kept.append(record)
        if remember or kept != rows:
            entries = b''.join(kept[-LIMIT:])
            db.execute('INSERT OR REPLACE INTO profiles_v1 VALUES (1, ?, ?, ?)',
                       (salt, entries, _tag(salt, b'index', entries)))
        # Opening or locking the index can outlast the confirmation or a check.
        # Fail before committing a new binding or superseding an existing one.
        validate()


def record(preview, digest, scope, remember, validate):
    try:
        _receipt(preview, digest, scope, validate=validate, remember=remember)
    except VpnError as exc:
        if exc.code in ('preview_expired', 'profile_check', 'approval_expired'):
            raise
        raise VpnError('profile_storage') from None
    except (ValueError, OSError, sqlite3.Error):
        raise VpnError('profile_storage') from None


def matches(preview, digest, scope):
    try:
        return _receipt(preview, digest, scope)
    except (ValueError, OSError, sqlite3.Error):
        return False


def forget(preview, body):
    """Allow confirmed removal even if the private index is unreadable."""
    if set(body) != {'action', 'confirm'} or body['confirm'] is not True:
        raise VpnError('invalid_request')
    with preview.lock, preview.desk.lock:
        preview._policy_review = None
        getattr(preview, '_policy_files', {}).clear()
        try:
            path = _path(preview)
            if _exists(path):
                def _remove():
                    vpn_grants._check_file(path)
                    path.unlink()

                patiently(_remove)
        except (ValueError, OSError):
            raise VpnError('profile_storage') from None
    return dict(forgotten=True)
