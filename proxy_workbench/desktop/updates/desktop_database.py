"""Compare the live workspace with content fingerprints from the approved recovery point."""
from __future__ import annotations

import base64
from contextlib import closing, suppress
import hashlib
import json
import os
import sqlite3

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import update_preflight as check, update_preflight_rehearsal as rehearsal
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import records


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
_STREAM = 'fingerprints-v1'
_WIDTH = hashlib.sha256().digest_size
# One 32-byte fingerprint per row. A row and its required primary key
# index occupy at least 16 bytes even for the shortest identifiers.
_MAX_STREAM = 2 * records.MAX_DB_BYTES
_SELECTOR = 8
# SQLite supplies flat tuples of scalars. Reuse the same compact JSON settings
# for every row without allocating a new encoder or tracking circular objects.
_encode_row = json.JSONEncoder(ensure_ascii=False, allow_nan=False, check_circular=False,
                              separators=(',', ':')).encode


def _fingerprint(prefix, row):
    # Fixed projections and JSON scalars preserve field boundaries, NULLs and
    # types. Never parse or normalize the saved configuration itself.
    if not isinstance(row[0], str) or not row[0]:
        raise check.Refusal('database_not_verified')
    try:
        raw = _encode_row(tuple(row))
    except (TypeError, ValueError):
        raise check.Refusal('database_not_verified') from None
    return hashlib.sha256(prefix + raw.encode()).digest()


def _member_rows(conn, identifier):
    for row in conn.execute("""
            SELECT m.endpoint_id, e.canonical, m.origin, m.added_at
            FROM membership m LEFT JOIN endpoints e ON e.id=m.endpoint_id
            WHERE m.collection_id=? ORDER BY m.endpoint_id COLLATE BINARY""", (identifier,)):
        if not isinstance(row[1], str) or not row[1]:
            raise check.Refusal('database_not_verified')
        yield row


def _members(conn, identifier, key):
    # The membership primary key supplies stable endpoint order. Scope even
    # repeated addresses to one collection in one randomized recovery point.
    prefix = key + b'member:'
    for row in _member_rows(conn, identifier):
        yield _fingerprint(prefix, row)


def _profile_rows(conn):
    for row in conn.execute("""
            SELECT id, revision, config, name, parent_id, digest, created_at, archived_at, is_default
            FROM profiles ORDER BY id"""):
        if type(row[1]) is not int or row[1] < 1:
            raise check.Refusal('database_not_verified')
        yield row


def _collection_rows(conn):
    # Migration 20 adds collections.revision and legitimate appends can
    # increment it. Compare the saved metadata independently of that counter.
    return conn.execute("""
            SELECT id, name, created_at, archived_at FROM collections
            WHERE kind='private' ORDER BY id""")


def _contents(conn, digest):
    # Keep full fingerprints in binary form. Only inline receipts need hex.
    salt = bytes.fromhex(digest)
    profile = salt + b'profile:'
    collection = salt + b'collection:'
    for row in _profile_rows(conn):
        yield _fingerprint(profile, row), None
    for row in _collection_rows(conn):
        key = _fingerprint(collection, row)
        yield key, _members(conn, row[0], key)


def _comparison_rows(conn, rows):
    # Keep the original identity separate from the contents. A rename changes
    # one collection, not every entry it contains. Nothing is persisted here.
    previous = None
    for key, row in rows(conn):
        fingerprint = _fingerprint(b'', row)
        if previous is not None and key <= previous:
            raise check.Refusal('database_not_verified')
        previous = key
        yield key, fingerprint


def _entry_rows(conn):
    for collection in _collection_rows(conn):
        for member in _member_rows(conn, collection[0]):
            yield (collection[0], member[0]), member


def _changes(saved, live, *, runtime=False):
    """Merge two ordered streams without retaining a list of IDs or addresses."""
    counts = dict(unchanged=0, changed=0, missing=0, added=0)
    if runtime:
        counts['runtime_changed'] = 0
    current = next(live, None)
    for row in saved:
        key, fingerprint = row[:2]
        while current is not None and current[0] < key:
            counts['added'] += 1
            current = next(live, None)
        if current is None or current[0] != key:
            counts['missing'] += 1
        else:
            counts['unchanged' if current[1] == fingerprint else 'changed'] += 1
            if runtime and current[2] != row[2]:
                counts['runtime_changed'] += 1
            current = next(live, None)
    if current is not None:
        counts['added'] += 1 + sum(1 for _ in live)
    return counts


def compare_user_data(original, live):
    """Aggregate only the profile and private collection fields checked at restart."""
    def profiles(conn):
        return ((row[0], row) for row in _profile_rows(conn))

    def collections(conn):
        return ((row[0], row) for row in _collection_rows(conn))

    counts = {}
    for name, rows in (('profiles', profiles), ('private_collections', collections),
                       ('private_entries', _entry_rows)):
        counts[name] = _changes(_comparison_rows(original, rows), _comparison_rows(live, rows))
    return dict(status=_status(counts.values()), **counts)


def _status(groups):
    if any(c['missing'] or c['changed'] for c in groups):
        return 'originals_changed'
    return 'additions_only' if any(c['added'] for c in groups) else 'unchanged'


# The schema contracts have already been checked on both databases. Only
# synthesize the values migrations 17 and 19 give rows predating a column.
_SCHEDULE_DEFAULTS = dict.fromkeys(name for name, _ in db.SCHEDULE_RUNTIME_COLUMNS)
_SCHEDULE_DEFAULTS.update(paused=0, catch_up=0, max_catch_up=1, activated_at=None,
                          skipped=0, catch_up_grace_s=0.0, name='', revision=1,
                          action='', collection_id=None)
_RUN_STATE = ('next_run_at', 'last_run_at', 'activated_at', 'updated_at', 'skipped', 'counters_json')


def _schedule_rows(conn, columns):
    # A pause can prevent future runs. Keep it with enabled and the other
    # user settings, independently of advancing timestamps and counters.
    settings = sorted((set(columns) | _SCHEDULE_DEFAULTS.keys()) - set(_RUN_STATE) - {'id'})
    previous = None
    for row in conn.execute("""
            SELECT s.*, p.collection_id, p.profile_id, p.profile_revision
            FROM schedules s LEFT JOIN pools p ON p.id=s.pool_id COLLATE BINARY
            ORDER BY s.id COLLATE BINARY"""):
        spec = _SCHEDULE_DEFAULTS | dict(zip(columns, row))
        key, pool = spec['id'], row[-3:]
        if (not isinstance(key, str) or not key.strip() or previous is not None and key <= previous
                or spec['enabled'] not in (0, 1) or spec['paused'] not in (0, 1)
                or type(spec['revision']) is not int or spec['revision'] < 1):
            raise check.Refusal('database_not_verified')
        if spec['kind'] == 'interval':
            interval = spec['interval_minutes']
            if not isinstance(interval, (int, float)) or interval <= 0:
                raise check.Refusal('database_not_verified')
        elif spec['kind'] != 'slots' or not spec['window_json']:
            raise check.Refusal('database_not_verified')
        if spec['pool_id'] is not None:
            collection, profile, revision = pool
            if (not all(isinstance(value, str) and value.strip() for value in (spec['pool_id'], collection, profile))
                    or type(revision) is not int or revision < 1):
                raise check.Refusal('database_not_verified')
        previous = key
        saved = (key, *(spec[name] for name in settings), *pool)
        runtime = (key, *(spec[name] for name in _RUN_STATE))
        yield key, _fingerprint(b'', saved), _fingerprint(b'', runtime)


def compare_schedules(original, live):
    """Compare persisted schedules and their pool bindings without loading the scheduler."""
    before, after = db.columns(original, 'schedules'), db.columns(live, 'schedules')
    if (db.read_header(original)[0] < 7 or not set(before) <= set(after)
            or not set(after) <= set(before) | _SCHEDULE_DEFAULTS.keys()):
        return {'status': 'unknown'}
    counts = _changes(_schedule_rows(original, before), _schedule_rows(live, after), runtime=True)
    return dict(status=_status((counts,)), **counts)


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


def _fingerprints(conn, digest):
    # All three namespaces are distinct and members include their collection
    # key. The entire old sequence must occur in order, even across additions.
    for key, members in _contents(conn, digest):
        yield key
        if members is not None:
            yield from members


def _needs_file(conn):
    # Upper bound on the inline JSON, including base64 padding, one list
    # digest per collection and room for the signed header and envelope.
    profiles, collections, members = conn.execute("""
        SELECT (SELECT count(*) FROM profiles), count(*),
               coalesce(sum((SELECT count(*) FROM membership WHERE collection_id=c.id)), 0)
        FROM collections c WHERE kind='private'""").fetchone()
    return 70 * profiles + 114 * collections + 12 * members + check.MAX_MANIFEST + 256 > records.MAX_MANIFEST_BYTES


def _path(folder, digest):
    if not records.SHA256_RE.fullmatch(digest):
        raise check.Refusal('invalid_receipt')
    path = vpn_distribution._local(folder / ('contents-' + digest))
    vpn_distribution._safe(path.parent.lstat(), directory=True)
    return path


def _stream_digest(fingerprints, output=None):
    total = hashlib.sha256()
    size = 0
    for item in fingerprints:
        size += len(item)
        if (len(item) != _WIDTH or size > _MAX_STREAM
                or (output is not None and output.write(item) != _WIDTH)):
            raise check.Refusal('database_not_verified')
        total.update(item)
    if not size:
        raise check.Refusal('database_not_verified')
    return size, total.hexdigest()


def _write_file(folder, directory, digest, schema, fingerprints):
    """Publish only a complete stream. Re-derive all evidence on an approved retry."""
    from proxy_workbench.base import local_files as corporate_bundle, file_vault

    path = _path(folder, digest)

    def same_parent():
        if not os.path.samestat(directory, _path(folder, digest).parent.lstat()):
            raise check.Refusal('changed_during_check')

    with corporate_bundle._directory(path.parent) as fd:
        same_parent()
        if fd is not None and not os.path.samestat(directory, os.fstat(fd)):
            raise check.Refusal('changed_during_check')
        target = path.name if fd is not None else path
        try:
            saved = os.stat(target, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            # A process killed during writing can leave a private scratch file.
            # Never resume from a prefix or remove a previous process's file.
            name = '.contents-' + os.urandom(16).hex()
            stage = name if fd is not None else path.parent / name
            flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
            created = None
            try:
                with os.fdopen(os.open(stage, flags, 0o600, dir_fd=fd), 'w+b') as stream:
                    created = os.fstat(stream.fileno())
                    size, sha = _stream_digest(fingerprints, stream)
                    stream.flush()
                    file_vault._durable_file(stream.fileno())
                    stream.seek(0)
                    if check._digest(stream, size) != sha:
                        raise check.Refusal('database_not_verified')
                saved = os.stat(stage, dir_fd=fd, follow_symlinks=False)
                vpn_distribution._safe(saved)
                same_parent()
                if not os.path.samestat(created, saved) or saved.st_size != size:
                    raise check.Refusal('changed_during_check')
                corporate_bundle._publish(fd, stage, target)
                created = None
            finally:
                with suppress(OSError):
                    if created is not None and os.path.samestat(created, os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)
        else:
            vpn_distribution._safe(saved)
            stamp = check._file_stamp(saved)
            size, sha = _stream_digest(fingerprints)
            same_parent()
            if saved.st_size != size:
                raise check.Refusal('database_not_verified')
            with check._checked_open(path, stamp) as stream:
                if check._digest(stream, size) != sha:
                    raise check.Refusal('database_not_verified')
        # Repeat the directory flush even when the previous rename succeeded.
        if fd is not None:
            os.fsync(fd)
        same_parent()
        current = path.lstat()
        vpn_distribution._safe(current)
        if not os.path.samestat(saved, current) or current.st_size != size:
            raise check.Refusal('changed_during_check')
    return dict(format=_STREAM, schema=schema, size=size, sha256=sha,
                checksum=_checksum(schema, [size, sha], digest + _STREAM))


def _validate_file(folder, baseline, digest):
    if set(baseline) != {'format', 'schema', 'size', 'sha256', 'checksum'}:
        raise check.Refusal('invalid_receipt')
    schema, size, sha = baseline['schema'], baseline['size'], baseline['sha256']
    if (type(schema) is not int or not 1 <= schema <= db.SCHEMA_VERSION
            or type(size) is not int or not 0 < size <= _MAX_STREAM or size % _WIDTH
            or not isinstance(sha, str) or not records.SHA256_RE.fullmatch(sha)
            or baseline['checksum'] != _checksum(schema, [size, sha], digest + _STREAM)):
        raise check.Refusal('invalid_receipt')
    path = _path(folder, digest)
    info = path.lstat()
    vpn_distribution._safe(info)
    if info.st_size != size:
        raise check.Refusal('database_not_verified')
    return path, check._file_stamp(info)


def pin_file(folder, baseline, digest, stack, pin, stamps):
    """Read back and protect the exact file through native dispatch."""
    if isinstance(baseline, dict) and baseline.get('format') == _STREAM:
        path, stamp = _validate_file(folder, baseline, digest)
        stack.enter_context(pin(path))
        with check._checked_open(path, stamp) as stream:
            if check._digest(stream, baseline['size']) != baseline['sha256']:
                raise check.Refusal('database_not_verified')
        stamps[path] = stamp
        return baseline['sha256']
    return None


def _compare_file(conn, folder, baseline, digest):
    path, stamp = _validate_file(folder, baseline, digest)
    live = _fingerprints(conn, digest)
    total = hashlib.sha256()
    changed = False
    with check._checked_open(path, stamp) as stream:
        for _ in range(baseline['size'] // _WIDTH):
            item = stream.read(_WIDTH)
            if len(item) != _WIDTH:
                return 'unavailable'
            total.update(item)
            if not changed and item not in live:
                changed = True
        if total.hexdigest() != baseline['sha256']:
            return 'unavailable'
        # A same-size edit behind the reader can retain Windows timestamps.
        stream.seek(0)
        if check._digest(stream, baseline['size']) != baseline['sha256']:
            return 'unavailable'
    if _validate_file(folder, baseline, digest) != (path, stamp):
        return 'unavailable'
    return 'changed' if changed else 'ready'


def snapshot(raw, digest, *, folder=None, directory=None, before_file=None):
    """Take evidence only from the decrypted, compared and rehearsed backup."""
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.deserialize(raw)
        conn.execute('PRAGMA trusted_schema=OFF')
        schema, _ = db.read_header(conn)
        if folder is not None and _needs_file(conn):
            if before_file is not None:
                before_file()
            return _write_file(folder, directory, digest, schema, _fingerprints(conn, digest))
        rows = {}
        budget = records.MAX_MANIFEST_BYTES
        for fingerprint, members in _contents(conn, digest):
            key = fingerprint.hex()
            value = '' if members is None else _pack(members, budget)
            budget -= len(key) + len(value) + 6
            if budget < 0:
                raise check.Refusal('receipt_too_large')
            rows[key] = value
    return dict(schema=schema, rows=rows, format=_CONTENT, sha256=_checksum(schema, rows, digest + _CONTENT))


def _compare(conn, receipt, folder=None):
    rehearsal._check_current(conn)
    if 'database_v1' not in receipt:
        return 'legacy'
    baseline = receipt['database_v1']
    if isinstance(baseline, dict) and baseline.get('format') == _STREAM:
        if folder is None:
            return 'unavailable'
        return _compare_file(conn, folder, baseline, receipt['recovery_sha256'])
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
    for fingerprint, members in _contents(conn, digest):
        key = fingerprint.hex()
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
            # A damaged one may just have been put aside by the start of the application.
            return 'unavailable' if any(path.parent.glob(f'{path.stem}.damaged-*{path.suffix}')) else 'missing'
        vpn_distribution._safe(before, private=False)
        stamp = check._file_stamp(before)
        # An idle WAL-mode DB would acquire new sidecars even on a read-only
        # open. With a live WAL, use SQLite locking to see committed changes.
        journals = _journals(path)
        if journals and journals != {'-wal', '-shm'}:
            return 'unavailable'
        uri = path.as_uri() + ('?mode=ro' if journals else '?mode=ro&immutable=1')
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn:
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('BEGIN')
            from .desktop_receipt import DIRECTORY

            result = _compare(conn, receipt, data / DIRECTORY)
            if _journals(path) != journals:
                return 'unavailable'
            check._require_unchanged(vpn_distribution._local(path), stamp)
            return result
    except (OSError, ValueError, sqlite3.Error, db.DbError, check.Refusal):
        return 'unavailable'
