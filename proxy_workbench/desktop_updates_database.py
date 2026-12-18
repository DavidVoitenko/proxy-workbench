"""Compare the live workspace with structural evidence from the approved recovery point."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import sqlite3

from . import db, update_preflight as check, update_preflight_rehearsal as rehearsal
from . import vpn_distribution, workspace_records as records


def _rows(conn, recovery_sha256):
    # Names, addresses and configuration never enter the receipt. Scope the
    # fingerprints to a single randomized recovery point and separate tables.
    salt = bytes.fromhex(recovery_sha256)

    def fingerprint(prefix, identifier):
        if not isinstance(identifier, str) or not identifier:
            raise check.Refusal('database_not_verified')
        return hashlib.sha256(salt + prefix + identifier.encode()).hexdigest()

    for identifier, revision in conn.execute('SELECT id, revision FROM profiles'):
        if type(revision) is not int or revision < 1:
            raise check.Refusal('database_not_verified')
        yield fingerprint(f'profile:{revision}:'.encode(), identifier), 0
    for identifier, count in conn.execute("""
            SELECT c.id, (SELECT count(*) FROM membership WHERE collection_id=c.id)
            FROM collections c WHERE c.kind='private'"""):
        yield fingerprint(b'collection:', identifier), count


def _checksum(schema, rows, digest):
    # Detect accidental edits, including truncation to an empty baseline.
    raw = json.dumps([digest, schema, rows], sort_keys=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def snapshot(raw, digest):
    """Take evidence only from the decrypted, compared and rehearsed backup."""
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.deserialize(raw)
        conn.execute('PRAGMA trusted_schema=OFF')
        schema, _ = db.read_header(conn)
        rows = {}
        for key, count in _rows(conn, digest):
            if len(rows) >= records.MAX_MANIFEST_BYTES // 69:
                raise check.Refusal('receipt_too_large')
            rows[key] = count
    return dict(schema=schema, rows=rows, sha256=_checksum(schema, rows, digest))


def _compare(conn, receipt):
    rehearsal._check_current(conn)
    if 'database_v1' not in receipt:
        return 'legacy'
    baseline = receipt['database_v1']
    if not isinstance(baseline, dict) or set(baseline) != {'schema', 'rows', 'sha256'}:
        return 'unavailable'
    schema, rows, digest = baseline['schema'], baseline['rows'], receipt['recovery_sha256']
    if (type(schema) is not int or not 1 <= schema <= db.SCHEMA_VERSION
            or not isinstance(rows, dict)
            or any(not records.SHA256_RE.fullmatch(key) or type(n) is not int or n < 0
                   for key, n in rows.items())
            or baseline['sha256'] != _checksum(schema, rows, digest)):
        return 'unavailable'
    remaining = rows.copy()
    for key, count in _rows(conn, digest):
        if count < remaining.pop(key, 0):
            return 'changed'
    return 'changed' if remaining else 'ready'


def _journals(path):
    present = set()
    for suffix in ('-wal', '-shm', '-journal'):
        sibling = path.with_name(path.name + suffix)
        try:
            vpn_distribution._safe(sibling.lstat(), private=False)
        except FileNotFoundError:
            continue
        present.add(suffix)
    return present


def inspect(data, receipt):
    """Read a single committed snapshot. Never create, restore or migrate the database."""
    try:
        path = vpn_distribution._local(data / db.DB_FILENAME)
        try:
            before = path.lstat()
        except FileNotFoundError:
            return 'missing'
        vpn_distribution._safe(before, private=False)
        stamp = check._file_stamp(before)
        # An idle WAL-mode DB would acquire new sidecars even on a read-only
        # open. With a live WAL, use SQLite locking to see committed changes.
        journals = _journals(path)
        if journals and journals != {'-wal', '-shm'}:
            return 'unavailable'
        uri = path.as_uri() + ('?mode=ro' if journals else '?mode=ro&immutable=1')
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('BEGIN')
            result = _compare(conn, receipt)
            if _journals(path) != journals:
                return 'unavailable'
            check._require_unchanged(vpn_distribution._local(path), stamp)
            return result
    except (OSError, ValueError, sqlite3.Error, db.DbError, check.Refusal):
        return 'unavailable'
