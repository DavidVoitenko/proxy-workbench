"""Compare the live workspace with content fingerprints from the approved recovery point."""
from __future__ import annotations

import base64
from contextlib import closing
import hashlib
import json
import sqlite3

from . import db, update_preflight as check, update_preflight_rehearsal as rehearsal
from . import vpn_distribution, workspace_records as records


def _legacy_rows(conn, recovery_sha256):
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


# The outer database_v1 envelope is also read by the old GUI during
# recovery. Version the new comparison inside it, including the checksum.
_CONTENT = 'content-v1'
_SELECTOR = 8


def _fingerprint(prefix, row):
    # Fixed projections and JSON scalars preserve field boundaries, NULLs and
    # types. Never parse or normalize the saved configuration itself.
    if not isinstance(row[0], str) or not row[0]:
        raise check.Refusal('database_not_verified')
    try:
        raw = json.dumps(tuple(row), ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    except (TypeError, ValueError):
        raise check.Refusal('database_not_verified') from None
    return hashlib.sha256(prefix + raw.encode()).digest()


def _members(conn, identifier, key):
    # The membership primary key supplies stable endpoint order. Scope even
    # repeated addresses to one collection in one randomized recovery point.
    prefix = bytes.fromhex(key) + b'member:'
    for row in conn.execute("""
            SELECT m.endpoint_id, e.canonical, m.origin, m.added_at
            FROM membership m LEFT JOIN endpoints e ON e.id=m.endpoint_id
            WHERE m.collection_id=? ORDER BY m.endpoint_id COLLATE BINARY""", (identifier,)):
        if not isinstance(row[1], str) or not row[1]:
            raise check.Refusal('database_not_verified')
        yield _fingerprint(prefix, row)


def _contents(conn, digest):
    salt = bytes.fromhex(digest)
    for row in conn.execute("""
            SELECT id, revision, config, name, parent_id, digest, created_at, archived_at, is_default
            FROM profiles ORDER BY id"""):
        if type(row[1]) is not int or row[1] < 1:
            raise check.Refusal('database_not_verified')
        yield _fingerprint(salt + b'profile:', row).hex(), None
    # Migration 20 adds collections.revision and legitimate appends can
    # increment it. Compare the saved metadata independently of that counter.
    for row in conn.execute("""
            SELECT id, name, created_at, archived_at FROM collections
            WHERE kind='private' ORDER BY id"""):
        key = _fingerprint(salt + b'collection:', row).hex()
        yield key, _members(conn, row[0], key)


def _pack(members, budget):
    # Store short selectors for skipping later additions. The final SHA-256
    # covers every FULL fingerprint, so a selector collision cannot hide loss.
    selectors = bytearray()
    total = hashlib.sha256()
    for member in members:
        selectors.extend(member[:_SELECTOR])
        total.update(member)
        if len(selectors) > budget:
            raise check.Refusal('receipt_too_large')
    selectors.extend(total.digest())
    return base64.b64encode(selectors).decode('ascii')


def _preserved(members, encoded):
    saved = base64.b64decode(encoded, validate=True)
    total = hashlib.sha256()
    end = len(saved) - total.digest_size
    if end < 0 or end % _SELECTOR:
        raise check.Refusal('database_not_verified')
    # In endpoint order the old rows must be a subsequence of the live
    # rows. Scan once without building a set of addresses or reading additions
    # after the last match.
    for offset in range(0, end, _SELECTOR):
        selector = saved[offset:offset + _SELECTOR]
        for member in members:
            if member.startswith(selector):
                total.update(member)
                break
        else:
            return False
    return total.digest() == saved[end:]


def snapshot(raw, digest):
    """Take evidence only from the decrypted, compared and rehearsed backup."""
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.deserialize(raw)
        conn.execute('PRAGMA trusted_schema=OFF')
        schema, _ = db.read_header(conn)
        rows = {}
        budget = records.MAX_MANIFEST_BYTES
        for key, members in _contents(conn, digest):
            value = '' if members is None else _pack(members, budget)
            budget -= len(key) + len(value) + 6
            if budget < 0:
                raise check.Refusal('receipt_too_large')
            rows[key] = value
    return dict(schema=schema, rows=rows, format=_CONTENT, sha256=_checksum(schema, rows, digest + _CONTENT))


def _compare(conn, receipt):
    rehearsal._check_current(conn)
    if 'database_v1' not in receipt:
        return 'legacy'
    baseline = receipt['database_v1']
    required = {'schema', 'rows', 'sha256'}
    if not isinstance(baseline, dict) or set(baseline) not in (required, required | {'format'}):
        return 'unavailable'
    schema, rows, digest = baseline['schema'], baseline['rows'], receipt['recovery_sha256']
    if (type(schema) is not int or not 1 <= schema <= db.SCHEMA_VERSION
            or not isinstance(rows, dict) or any(not records.SHA256_RE.fullmatch(key) for key in rows)):
        return 'unavailable'
    if 'format' not in baseline:
        if (any(type(n) is not int or n < 0 for n in rows.values())
                or baseline['sha256'] != _checksum(schema, rows, digest)):
            return 'unavailable'
        remaining = rows.copy()
        for key, count in _legacy_rows(conn, digest):
            if count < remaining.pop(key, 0):
                return 'changed'
        # A count-only match cannot certify the original contents.
        return 'changed' if remaining else 'legacy'
    if (baseline['format'] != _CONTENT or any(not isinstance(v, str) for v in rows.values())
            or baseline['sha256'] != _checksum(schema, rows, digest + _CONTENT)):
        return 'unavailable'
    remaining = rows.copy()
    for key, members in _contents(conn, digest):
        if key not in remaining:
            continue
        saved = remaining.pop(key)
        if members is None:
            if saved:
                return 'unavailable'
        elif not _preserved(members, saved):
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
