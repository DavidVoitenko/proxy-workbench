"""Safe offline workspace-plan upgrade and atomic migration into a new directory.

Never modifies, locks for writing, or overwrites an existing managed workspace.
Reads a stopped, WAL-clean, symlink-free, hardlink-free source directory with
a valid ``workspace-plan.state.json`` manifest, computes a detailed safe diff,
stages an upgraded copy inside a private sibling directory (``0o700``) using
standard application writers, verifies managed state, user data, and database
history by read-back, and publishes atomically without replacing any target.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from typing import Any

from proxy_workbench.base.paths import snapshot_time_ns, unchanged_read
from proxy_workbench.base.storage import backup_guard, db
from proxy_workbench.integrations.gallery import bundle as gallery_bundle, profiles as profile_gallery
from proxy_workbench.gateway import password as gateway_password, group_plan, group_ports
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.history import orphan_compact
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.base import project_sign, route_policy
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
from . import plan_store as store, records as workspace_records
from .plan_store import WorkspaceStoreError

_LOCK_FILES = (
    'schedule-runtime.lock',
    'gui-instance.lock',
    'workbench.lock',
    'gui-settings.lock',
    'desktop-instance.lock',
)
_LOCK_SET = frozenset(_LOCK_FILES)
_PENDING_TEMP_PREFIXES = ('.pwb-', '.tmp')
_WAL_SUFFIXES = ('-wal', '-shm', '-journal')
_MAX_ENTRIES = 2048
_MAX_DEPTH = 8
_MAX_TOTAL_BYTES = 512 * 1024 * 1024
_MAX_DB_BYTES = 256 * 1024 * 1024
_MAX_JSON_BYTES = 8 * 1024 * 1024
_MANAGED_TABLES = frozenset({'profiles', 'pools', 'schedules', 'schema_migrations'})
_MANAGED_FILES = frozenset({'gui-settings.json', db.DB_FILENAME, store.GROUP_PORTS_FILENAME, store.STATE_FILENAME})
_PUBLIC_ADDRESS = 'gui-address.json'


def _check_preserved_file(rel: str, raw: bytes) -> None:
    """Only content we understand can accompany the managed database."""
    workspace_records.check_no_credentials(rel)
    if rel == gui.VIEWS_FILE:
        workspace_records.extract_views(raw)
        return
    if rel == _PUBLIC_ADDRESS:
        # A stale public discovery record grants no access. Never copy a
        # previous process's address, or silently discard unknown extra fields.
        info = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (not isinstance(info, dict) or set(info) != {'instance', 'port'}
                or type(info['port']) is not int or not 1 <= info['port'] <= 65535
                or not isinstance(info['instance'], str) or not re.fullmatch('[a-f0-9]{32}', info['instance'])):
            raise ValueError
        return
    text = raw.decode('utf-8')
    if '\x00' in text or re.search(r'-----BEGIN .*PRIVATE KEY-----', text, re.I):
        raise ValueError
    workspace_records.check_no_credentials(text)


def _check_database_scope(conn: sqlite3.Connection) -> str | None:
    # A full DB copy would duplicate authorization, including old verifiers.
    # A second worker must also never inherit queued work from this copy.
    if (set(db.tables(conn)) != orphan_compact._WORKBENCH_TABLES or not orphan_compact.supported_schema(conn)
            or conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') "
                            "OR upper(sql) LIKE 'CREATE VIRTUAL TABLE%' LIMIT 1").fetchone()):
        return 'unsupported_database_schema'
    if (conn.execute('SELECT 1 FROM api_keys LIMIT 1').fetchone()
            or conn.execute("SELECT 1 FROM accesses WHERE mode <> 'none' OR secret_ref IS NOT NULL LIMIT 1").fetchone()):
        return 'local_authorization_present'
    if conn.execute("SELECT 1 FROM job WHERE state IS NULL OR state NOT IN "
                    "('succeeded','failed','partial','cancelled','timed_out','done') LIMIT 1").fetchone():
        return 'unfinished_jobs'
    return None


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _stat_stamp(info: os.stat_result) -> tuple[Any, ...]:
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_size, info.st_mtime_ns, snapshot_time_ns(info))


def _normalize_local_path(raw_path: Any, *, err_cls: type[Exception] = WorkspaceStoreError) -> Path:
    if isinstance(raw_path, Path):
        text = os.fspath(raw_path)
    elif isinstance(raw_path, str):
        text = raw_path
    else:
        raise err_cls('invalid_data_path')
    if not text or '\x00' in text or not text.isprintable():
        raise err_cls('invalid_data_path')
    if text.startswith(('//', '\\\\')) or '://' in text:
        raise err_cls('invalid_data_path')
    raw = Path(text)
    if '..' in raw.parts:
        raise err_cls('invalid_data_path')
    path = raw.absolute()
    if sys.platform == 'darwin' and path.parts[1:2] in (('tmp',), ('var',)):
        path = Path('/private', *path.parts[1:])
    if str(path).startswith(('//', '\\\\')) or not path.name:
        raise err_cls('invalid_data_path')
    return path


def resolve_source_dir(raw_path: Any) -> Path:
    """Validate and resolve an existing stopped source workspace without following symlinks."""
    path = _normalize_local_path(raw_path)
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if part == path:
                raise WorkspaceStoreError('source_missing') from None
            raise WorkspaceStoreError('invalid_data_path') from None
        except OSError:
            raise WorkspaceStoreError('invalid_data_path') from None
        if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
            raise WorkspaceStoreError('invalid_data_path')
        if not store._real_directory(info):
            if part == path:
                raise WorkspaceStoreError('target_not_directory')
            raise WorkspaceStoreError('invalid_data_path')
    info = path.lstat()
    if not store._is_private_dir(info):
        raise WorkspaceStoreError('data_not_private')
    return path


def resolve_target_dir_for_upgrade(raw_path: Any, source_dir: Path) -> Path:
    """Validate and resolve a new destination directory that must not overlap ``source_dir``."""
    target = store.resolve_target_dir(raw_path)
    if target == source_dir or source_dir in target.parents or target in source_dir.parents:
        raise WorkspaceStoreError('target_overlaps_source')
    try:
        src_stat = source_dir.lstat()
    except OSError:
        raise WorkspaceStoreError('invalid_data_path') from None
    for part in (target, *target.parents):
        try:
            pstat = part.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            raise WorkspaceStoreError('invalid_data_path') from None
        if os.path.samestat(src_stat, pstat):
            raise WorkspaceStoreError('target_overlaps_source')
    return target


def _try_lock_existing(path: Path, stack: ExitStack) -> None:
    try:
        before = path.lstat()
    except FileNotFoundError:
        return
    except OSError:
        raise WorkspaceStoreError('storage_failed') from None
    if stat.S_ISLNK(before.st_mode) or _is_reparse_point(before) or not stat.S_ISREG(before.st_mode):
        raise WorkspaceStoreError('unsafe_path')
    if before.st_nlink != 1:
        raise WorkspaceStoreError('hardlink_refused')
    if os.name != 'nt' and (before.st_uid != os.geteuid() or before.st_mode & 0o022):
        raise WorkspaceStoreError('data_not_private')
    if path.name == 'desktop-instance.lock' and before.st_size > 0:
        raise WorkspaceStoreError('instance_running')

    if os.name == 'nt':
        import msvcrt
        try:
            handle = open(path, 'r+b')
        except OSError:
            raise WorkspaceStoreError('instance_running') from None
        stack.enter_context(handle)
        offset = 0x7FFFFFFF if path.name == 'desktop-instance.lock' else 0
        try:
            handle.seek(offset)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise WorkspaceStoreError('instance_running') from None

        def _unlock_win():
            with suppress(OSError):
                handle.seek(offset)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

        stack.callback(_unlock_win)
    else:
        import fcntl
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        try:
            fd = os.open(path, flags)
        except OSError:
            raise WorkspaceStoreError('storage_failed') from None
        handle = os.fdopen(fd, 'rb')
        stack.enter_context(handle)
        if not os.path.samestat(before, os.fstat(handle.fileno())):
            raise WorkspaceStoreError('source_changed')
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise WorkspaceStoreError('instance_running') from None

        def _unlock_posix():
            with suppress(OSError):
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

        stack.callback(_unlock_posix)


def _scan_source_tree(
    source_dir: Path,
) -> tuple[os.stat_result, list[tuple[str, bool, int]], dict[str, tuple[Any, ...]]]:
    try:
        dir_info = source_dir.lstat()
    except OSError:
        raise WorkspaceStoreError('source_missing') from None
    if stat.S_ISLNK(dir_info.st_mode) or _is_reparse_point(dir_info) or not store._real_directory(dir_info):
        raise WorkspaceStoreError('unsafe_path')
    if not store._is_private_dir(dir_info):
        raise WorkspaceStoreError('data_not_private')

    entries: list[tuple[str, bool, int]] = []
    stamps: dict[str, tuple[Any, ...]] = {}
    total_bytes = 0

    def walk(folder: Path, prefix: str, depth: int) -> None:
        nonlocal total_bytes
        if depth > _MAX_DEPTH:
            raise WorkspaceStoreError('too_large')
        with os.scandir(folder) as scan:
            items = sorted(scan, key=lambda e: e.name)
        for entry in items:
            if len(entries) >= _MAX_ENTRIES:
                raise WorkspaceStoreError('too_large')
            name = entry.name
            rel = f'{prefix}/{name}' if prefix else name
            if depth == 0 and name == 'desktop-control.sock':
                raise WorkspaceStoreError('instance_running')
            if name.startswith(_PENDING_TEMP_PREFIXES) or name.endswith('.tmp'):
                raise WorkspaceStoreError('pending_changes')
            # Windows DirEntry.stat() may report zero file IDs and link counts.
            # Ask the filesystem for the actual identity without following links.
            if name.endswith(_WAL_SUFFIXES):
                # Inspect before refusing to flag symlinks/hardlinks cleanly.
                try:
                    sinfo = Path(entry.path).lstat()
                except OSError:
                    raise WorkspaceStoreError('pending_wal_changes') from None
                if stat.S_ISLNK(sinfo.st_mode) or _is_reparse_point(sinfo) or not stat.S_ISREG(sinfo.st_mode):
                    raise WorkspaceStoreError('unsafe_path')
                if sinfo.st_nlink != 1:
                    raise WorkspaceStoreError('hardlink_refused')
                raise WorkspaceStoreError('pending_wal_changes')

            try:
                info = Path(entry.path).lstat()
            except OSError:
                raise WorkspaceStoreError('source_changed') from None
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
                raise WorkspaceStoreError('unsafe_path')
            if os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
                raise WorkspaceStoreError('data_not_private')

            if stat.S_ISDIR(info.st_mode):
                entries.append((rel, True, 0))
                stamps[rel] = _stat_stamp(info)
                walk(Path(entry.path), rel, depth + 1)
            elif stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1:
                    raise WorkspaceStoreError('hardlink_refused')
                total_bytes += info.st_size
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise WorkspaceStoreError('too_large')
                entries.append((rel, False, info.st_size))
                stamps[rel] = _stat_stamp(info)
            else:
                raise WorkspaceStoreError('unsafe_path')

    walk(source_dir, '', 0)
    return dir_info, entries, stamps


@contextmanager
def _stopped_source_guard(source_dir: Path):
    """Ensure ``source_dir`` is stopped, WAL-clean, private, and unchanged across operations."""
    if not os.path.lexists(source_dir):
        raise WorkspaceStoreError('source_missing')
    info = source_dir.lstat()
    if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not store._real_directory(info):
        raise WorkspaceStoreError('unsafe_path')
    if not store._is_private_dir(info):
        raise WorkspaceStoreError('data_not_private')

    with ExitStack() as stack:
        for lock_name in _LOCK_FILES:
            _try_lock_existing(source_dir / lock_name, stack)
        before_dir, before_entries, before_stamps = _scan_source_tree(source_dir)

        def recheck() -> None:
            after_dir, after_entries, after_stamps = _scan_source_tree(source_dir)
            if (_stat_stamp(before_dir) != _stat_stamp(after_dir)
                    or before_entries != after_entries
                    or before_stamps != after_stamps):
                raise WorkspaceStoreError('source_changed')

        yield {'dir_stat': before_dir, 'entries': before_entries, 'stamps': before_stamps}, recheck


def _read_regular_file_checked(
    path: Path,
    expected_stamp: tuple[Any, ...],
    max_bytes: int,
) -> tuple[bytes, str]:
    try:
        before = path.lstat()
    except OSError:
        raise WorkspaceStoreError('source_changed') from None
    if stat.S_ISLNK(before.st_mode) or _is_reparse_point(before) or not stat.S_ISREG(before.st_mode):
        raise WorkspaceStoreError('unsafe_path')
    if before.st_nlink != 1:
        raise WorkspaceStoreError('hardlink_refused')
    if _stat_stamp(before) != expected_stamp:
        raise WorkspaceStoreError('source_changed')
    if before.st_size > max_bytes:
        raise WorkspaceStoreError('too_large')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    try:
        with os.fdopen(os.open(path, flags), 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if (not stat.S_ISREG(opened.st_mode) or _is_reparse_point(opened)
                    or opened.st_nlink != 1 or _stat_stamp(opened) != expected_stamp):
                raise WorkspaceStoreError('source_changed')
            data = handle.read(max_bytes + 1)
            if len(data) > max_bytes or len(data) != opened.st_size:
                raise WorkspaceStoreError('source_changed')
            if not unchanged_read(before, opened, os.fstat(handle.fileno()), path.lstat()):
                raise WorkspaceStoreError('source_changed')
            return data, hashlib.sha256(data).hexdigest()
    except WorkspaceStoreError:
        raise
    except OSError:
        raise WorkspaceStoreError('storage_failed') from None


def _hash_file_checked(path: Path, expected_stamp: tuple[Any, ...], max_bytes: int) -> str:
    try:
        before = path.lstat()
    except OSError:
        raise WorkspaceStoreError('source_changed') from None
    if stat.S_ISLNK(before.st_mode) or _is_reparse_point(before) or not stat.S_ISREG(before.st_mode):
        raise WorkspaceStoreError('unsafe_path')
    if before.st_nlink != 1:
        raise WorkspaceStoreError('hardlink_refused')
    if _stat_stamp(before) != expected_stamp:
        raise WorkspaceStoreError('source_changed')
    if before.st_size > max_bytes:
        raise WorkspaceStoreError('too_large')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    digest = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(os.open(path, flags), 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if (not stat.S_ISREG(opened.st_mode) or _is_reparse_point(opened)
                    or opened.st_nlink != 1 or _stat_stamp(opened) != expected_stamp):
                raise WorkspaceStoreError('source_changed')
            for chunk in iter(lambda: handle.read(65536), b''):
                total += len(chunk)
                if total > max_bytes:
                    raise WorkspaceStoreError('too_large')
                digest.update(chunk)
            if total != opened.st_size:
                raise WorkspaceStoreError('source_changed')
            if not unchanged_read(before, opened, os.fstat(handle.fileno()), path.lstat()):
                raise WorkspaceStoreError('source_changed')
            return digest.hexdigest()
    except WorkspaceStoreError:
        raise
    except OSError:
        raise WorkspaceStoreError('storage_failed') from None


def _validate_receipt_structure(receipt: dict[str, Any] | None, sha256_re: Any, logical_id_re: Any) -> bool:
    if receipt is None:
        return False
    for key in ('normalized_sha256', 'source_sha256', 'catalog_sha256',
                'service_catalog_sha256', 'canonical_state_sha256'):
        val = receipt.get(key)
        if not isinstance(val, str) or not sha256_re.fullmatch(val):
            return False
    if receipt['catalog_revision'] < 0:
        return False
    files = receipt.get('files', {})
    if 'gui-settings.json' not in files or db.DB_FILENAME not in files:
        return False
    for fname, digest in files.items():
        if not isinstance(fname, str) or not isinstance(digest, str) or not sha256_re.fullmatch(digest):
            return False
    profile_refs = receipt.get('profile_refs', {})
    for lid, ref in profile_refs.items():
        if not isinstance(lid, str) or not logical_id_re.fullmatch(lid) or not isinstance(ref, dict):
            return False
        if not isinstance(ref.get('profile_id'), str) or not ref['profile_id']:
            return False
        if type(ref.get('profile_revision')) is not int or ref['profile_revision'] < 1:
            return False
        if not isinstance(ref.get('name'), str) or not ref['name']:
            return False
        if not isinstance(ref.get('digest'), str) or not sha256_re.fullmatch(ref['digest']):
            return False
    return True


def _history_tables_fingerprint(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Compute deterministic per-table row counts and digest for all non-managed SQLite tables."""
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        if row[0] not in _MANAGED_TABLES
    ]
    summary: dict[str, dict[str, Any]] = {}
    for table in tables:
        ident = '"' + table.replace('"', '""') + '"'
        # Full table scans have a stable rowid/primary key order on these
        # copies. Include hidden rowids without buffering all historical rows.
        try:
            cursor = conn.execute(f'SELECT _rowid_, * FROM main.{ident} NOT INDEXED')
        except sqlite3.OperationalError as exc:
            if 'no such column: _rowid_' not in str(exc):
                raise
            cursor = conn.execute(f'SELECT * FROM main.{ident} NOT INDEXED')
        col_names = [col[0] for col in cursor.description]
        count = 0
        digest = hashlib.sha256()
        digest.update(json.dumps(col_names, ensure_ascii=False).encode('utf-8'))
        for row in cursor:
            count += 1
            item = json.dumps(
                [dict(blob=val.hex()) if isinstance(val, bytes) else val for val in row],
                ensure_ascii=False,
                separators=(',', ':'),
                allow_nan=False,
            )
            digest.update(b'\n')
            digest.update(item.encode('utf-8'))
        summary[table] = {'count': count, 'sha256': digest.hexdigest()}
    return summary


def _inspect_source_state(
    source_dir: Path,
    snapshot: dict[str, Any],
    *,
    sha256_re: Any,
    logical_id_re: Any,
) -> dict[str, Any]:
    """Read and validate the current state of an existing stopped workspace without writing anything."""
    stamps = snapshot['stamps']
    entries = snapshot['entries']

    file_hashes: dict[str, str] = {}
    subdirs: list[str] = []
    blocked_files = False
    for rel, is_dir, _size in entries:
        if is_dir:
            if rel == 'notes':
                subdirs.append(rel)
            else:
                blocked_files = True
            continue
        if '/' not in rel and rel in _LOCK_SET or rel == gateway_password.FILENAME:
            continue        # The new folder gets its own locks and its own password.
        if rel in _MANAGED_FILES:
            limit = _MAX_DB_BYTES if rel == db.DB_FILENAME else _MAX_JSON_BYTES
            file_hashes[rel] = _hash_file_checked(source_dir / rel, stamps[rel], limit)
            continue
        if (rel not in (gui.VIEWS_FILE, 'denylist.txt', _PUBLIC_ADDRESS, project_sign.STATE_NAME)
                and not re.fullmatch(r'notes/[a-zA-Z0-9_-]{1,80}\.txt', rel)):
            blocked_files = True
            continue
        try:
            raw, file_hash = _read_regular_file_checked(source_dir / rel, stamps[rel], _MAX_JSON_BYTES)
            _check_preserved_file(rel, raw)
            if rel != _PUBLIC_ADDRESS:
                file_hashes[rel] = file_hash
        except (ValueError, RecursionError, workspace_records.WorkspaceTransferError):
            blocked_files = True

    source_tree_sha256 = store.canonical_sha256({'files': file_hashes, 'dirs': subdirs})
    conflicts: list[dict[str, Any]] = []

    receipt_path = source_dir / store.STATE_FILENAME
    if not receipt_path.exists():
        conflicts.append({'code': 'existing_directory_unmanaged'})
        return {
            'conflicts': conflicts,
            'source_tree_hashes': file_hashes,
            'source_subdirs': subdirs,
            'source_tree_sha256': source_tree_sha256,
            'receipt': None,
            'receipt_sha256': None,
        }

    receipt = store._read_receipt(source_dir)
    if not _validate_receipt_structure(receipt, sha256_re, logical_id_re):
        conflicts.append({'code': 'damaged_manifest'})
        return {
            'conflicts': conflicts,
            'source_tree_hashes': file_hashes,
            'source_subdirs': subdirs,
            'source_tree_sha256': source_tree_sha256,
            'receipt': None,
            'receipt_sha256': None,
        }

    if blocked_files:
        return {'conflicts': [{'code': 'unsupported_or_sensitive_files'}]}
    receipt_sha256 = file_hashes.get(store.STATE_FILENAME) or store._sha256_file(receipt_path)
    required_files = {'gui-settings.json', db.DB_FILENAME}
    if store.GROUP_PORTS_FILENAME in receipt['files']:
        required_files.add(store.GROUP_PORTS_FILENAME)
    missing_managed = sorted(name for name in required_files if name not in file_hashes)
    if missing_managed:
        conflicts.append({'code': 'missing_managed_file', 'files': missing_managed})

    # Inspect gui-settings.json
    settings_doc: dict[str, Any] | None = None
    settings_raw_bytes: bytes | None = None
    if 'gui-settings.json' in file_hashes:
        try:
            settings_raw_bytes, _ = _read_regular_file_checked(
                source_dir / 'gui-settings.json', stamps['gui-settings.json'], _MAX_JSON_BYTES
            )
            raw_json = json.loads(settings_raw_bytes.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
            if not isinstance(raw_json, dict):
                raise ValueError('invalid_settings')
            if backup_guard.contains_credential(raw_json):
                conflicts.append({'code': 'legacy_credentials_in_settings'})
            else:
                workspace_records.check_no_credentials(raw_json)
                loaded = source_management.read_settings(source_dir, persist_migration=False)
                if loaded is None:
                    conflicts.append({'code': 'damaged_settings'})
                else:
                    settings_doc = loaded
        except WorkspaceStoreError:
            raise
        except (OSError, UnicodeError, ValueError, RecursionError, workspace_records.WorkspaceTransferError):
            conflicts.append({'code': 'damaged_settings'})

    # Inspect proxies.sqlite3
    db_state: dict[str, Any] | None = None
    if db.DB_FILENAME in file_hashes:
        db_path = source_dir / db.DB_FILENAME
        try:
            conn = store._connect_immutable_ro(db_path)
        except (db.DbError, sqlite3.Error, OSError):
            conflicts.append({'code': 'damaged_database'})
        else:
            try:
                scope_error = _check_database_scope(conn)
                if scope_error:
                    return {'conflicts': [{'code': scope_error}]}
                integ = conn.execute('PRAGMA integrity_check(1)').fetchall()
                if not integ or integ[0][0] != 'ok':
                    raise ValueError('integrity_failed')
                user_version, app_id = db.read_header(conn)
                if app_id != db.APPLICATION_ID or user_version != db.SCHEMA_VERSION:
                    raise ValueError('header_mismatch')
                db.assert_current(conn)
                profiles.verify_schema(conn)
                pool_store = pools.PoolStore(conn)
                pool_store.require_schema()
                if conn.execute('PRAGMA foreign_key_check').fetchall():
                    raise ValueError('fk_failed')
                if backup_guard.database_contains_credentials(conn):
                    conflicts.append({'code': 'legacy_credentials_in_database'})
                else:
                    pstore = profiles.ProfileStore(conn, verify=False)
                    all_profiles = pstore.list(include_archived=True)
                    default_prof = pstore.default()
                    all_pools = pool_store.list()
                    pool_member_counts = {
                        p.id: len(pool_store.members(p.id))
                        for p in all_pools
                    }
                    sched_store = scheduler.SqliteScheduleStore(conn)
                    all_schedules = sched_store.load_specs()
                    sched_run_counts = {
                        s.id: conn.execute(
                            'SELECT COUNT(*) FROM schedule_run WHERE schedule_id = ?', (s.id,)
                        ).fetchone()[0]
                        for s in all_schedules
                    }
                    history_fp = _history_tables_fingerprint(conn)
                    db_state = {
                        'profiles': all_profiles,
                        'default_profile': default_prof,
                        'pools': all_pools,
                        'pool_member_counts': pool_member_counts,
                        'schedules': all_schedules,
                        'sched_run_counts': sched_run_counts,
                        'history_tables': history_fp,
                    }
            except (db.DbError, profiles.ProfileError, pools.PoolError, scheduler.ScheduleError,
                    sqlite3.Error, ValueError, KeyError, TypeError):
                conflicts.append({'code': 'damaged_database'})
            finally:
                conn.close()

    # Inspect optional group-ports.json
    groups_state: dict[str, Any] = {'present': False, 'groups': {}, 'held': set(), 'raw_bytes': None}
    if store.GROUP_PORTS_FILENAME in file_hashes:
        gp_path = source_dir / store.GROUP_PORTS_FILENAME
        try:
            gp_raw, _ = _read_regular_file_checked(gp_path, stamps[store.GROUP_PORTS_FILENAME], _MAX_JSON_BYTES)
            gp_doc = json.loads(gp_raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
            if not isinstance(gp_doc, dict) or gp_doc.get('schema') != 1:
                raise ValueError('invalid_groups')
            if backup_guard.contains_credential(gp_doc):
                conflicts.append({'code': 'legacy_credentials_in_groups'})
            else:
                manager = group_ports.GroupPorts(source_dir)
                try:
                    if manager._damaged or manager._listeners:
                        raise ValueError('damaged_groups')
                    groups_state = {
                        'present': True,
                        'groups': copy.deepcopy(manager._groups),
                        'held': set(manager._held),
                        'raw_bytes': gp_raw,
                    }
                finally:
                    manager.close()
        except WorkspaceStoreError:
            raise
        except (group_ports.GroupPortError, OSError, UnicodeError, ValueError, RecursionError):
            conflicts.append({'code': 'damaged_groups'})

    return {
        'conflicts': conflicts,
        'source_tree_hashes': file_hashes,
        'source_subdirs': subdirs,
        'source_tree_sha256': source_tree_sha256,
        'receipt': receipt,
        'receipt_sha256': receipt_sha256,
        'settings': settings_doc,
        'settings_raw_bytes': settings_raw_bytes,
        'db': db_state,
        'groups': groups_state,
    }


def _compute_upgrade_diff(
    source_state: dict[str, Any],
    plan_model: Any,
    source_catalog_doc: dict[str, Any],
) -> dict[str, Any]:
    """Compare current workspace state against ``plan_model`` safely without modifying anything."""
    conflicts: list[dict[str, Any]] = list(source_state['conflicts'])
    warnings: list[dict[str, Any]] = []
    if conflicts:
        return {'conflicts': conflicts, 'warnings': warnings, 'has_changes': False, 'has_policy_changes': False}

    receipt = source_state['receipt']
    settings = source_state['settings']
    db_state = source_state['db']
    groups_state = source_state['groups']
    existing_templates = {row['id']: row for row in receipt.get('account_plans', ())}
    desired_templates = {row['id']: row for row in plan_model.normalized_doc.get('account_plans', ())}
    if existing_templates.keys() - desired_templates.keys():
        conflicts.append({'code': 'account_removal_refused', 'section': 'account_plans'})
    if any(row['source'] != desired_templates[alias]['source'] for alias, row in existing_templates.items()
           if alias in desired_templates):
        conflicts.append({'code': 'account_adapter_conflict', 'section': 'account_plans'})

    # --- 1. Sources diff ---
    cur_sel = settings.get('source_selection', {})
    cur_rev = int(cur_sel.get('catalog_revision', 0))
    cur_selected = list(cur_sel.get('selected_ids', []))
    cur_disabled = list(cur_sel.get('download_disabled_ids', []))
    cur_use = bool(settings.get('use_sources', False))
    cur_sets = list(cur_sel.get('sets', []))
    cur_custom = list(cur_sel.get('custom_sources', []))
    cur_specs = dict(cur_sel.get('specs', {}))

    des_src = plan_model.sources
    des_rev = int(plan_model.catalog_revision)
    des_selected = list(des_src['selected_ids'])
    des_disabled = list(des_src['disabled_ids'])
    des_use = bool(des_src['use_sources'])
    des_sets = list(des_src['sets'])

    if cur_rev > des_rev:
        conflicts.append({'code': 'catalog_downgrade_refused', 'section': 'sources'})
    removed_sources = [sid for sid in cur_selected if sid not in set(des_selected)]
    if removed_sources:
        conflicts.append({'code': 'sources_removal_refused', 'section': 'sources', 'ids': removed_sources})

    added_sources = [sid for sid in des_selected if sid not in set(cur_selected)]
    disabled_added = [sid for sid in des_disabled if sid not in set(cur_disabled)]
    disabled_removed = [sid for sid in cur_disabled if sid not in set(des_disabled)]
    if disabled_removed or (not cur_use and des_use):
        conflicts.append({'code': 'source_reactivation_refused', 'section': 'sources'})
    sources_changed = (
        cur_use != des_use
        or cur_rev != des_rev
        or set(cur_selected) != set(des_selected)
        or set(cur_disabled) != set(des_disabled)
        or cur_sets != des_sets
    )
    if sources_changed and (cur_custom or cur_specs):
        conflicts.append({'code': 'sources_custom_conflict', 'section': 'sources'})

    sources_diff = {
        'changed': sources_changed,
        'catalog_revision': {'from': cur_rev, 'to': des_rev},
        'use_sources': {'from': cur_use, 'to': des_use},
        'added_ids': added_sources,
        'disabled_added': disabled_added,
        'disabled_removed': disabled_removed,
    }

    # --- 2. Profiles diff ---
    managed_refs: dict[str, dict[str, Any]] = dict(receipt['profile_refs'])
    all_db_profiles: list[profiles.ProfileRecord] = db_state['profiles']
    by_id: dict[str, profiles.ProfileRecord] = {rec.profile_id: rec for rec in all_db_profiles}
    default_prof: profiles.ProfileRecord | None = db_state['default_profile']

    desired_by_logical = {item.logical_id: item for item in plan_model.profiles}
    removed_profiles = sorted(lid for lid in managed_refs if lid not in desired_by_logical)
    if removed_profiles:
        conflicts.append({'code': 'profile_removal_refused', 'section': 'profiles', 'ids': removed_profiles})

    managed_profile_ids = {ref['profile_id'] for ref in managed_refs.values()}
    for lid, ref in managed_refs.items():
        rec = by_id.get(ref['profile_id'])
        if rec is None:
            conflicts.append({'code': 'managed_profile_missing', 'section': 'profiles', 'id': lid})
            continue
        if rec.archived:
            conflicts.append({'code': 'profile_archived_conflict', 'section': 'profiles', 'id': lid})
            continue
        if (rec.revision != ref['profile_revision']
                or rec.digest != ref['digest']
                or rec.name != ref['name']):
            conflicts.append({'code': 'profile_drift_conflict', 'section': 'profiles', 'id': lid})

    if (default_prof is not None
            and default_prof.profile_id not in managed_profile_ids
            and any(item.is_default for item in plan_model.profiles)):
        conflicts.append({'code': 'default_profile_conflict', 'section': 'profiles'})

    # Which managed profiles are currently referenced by existing DB pools or desired pools?
    referenced_profile_rows = {(p.profile_id, p.profile_revision) for p in db_state['pools']}
    referenced_logical_profiles = {p.profile for p in plan_model.pools}

    other_names_by_pid = {
        rec.profile_id: gallery_bundle._name_key(rec.name)
        for rec in all_db_profiles
    }
    all_digests = {rec.digest for rec in all_db_profiles}

    profile_ops: list[dict[str, Any]] = []
    profile_diff_entries: list[dict[str, Any]] = []
    any_managed_default_after = False
    had_managed_default_before = False
    for item in plan_model.profiles:
        lid = item.logical_id
        if item.is_default:
            any_managed_default_after = True
        if lid in managed_refs:
            ref = managed_refs[lid]
            rec = by_id.get(ref['profile_id'])
            if rec is None:
                continue
            if rec.is_default:
                had_managed_default_before = True
            spec_changed = (item.entry.digest != rec.digest or item.entry.name != rec.name)
            default_changed = (item.is_default and not rec.is_default)
            if spec_changed:
                in_use = ((rec.profile_id, rec.revision) in referenced_profile_rows
                          or lid in referenced_logical_profiles)
                if in_use:
                    conflicts.append({'code': 'profile_in_use_conflict', 'section': 'profiles', 'id': lid})
                    continue
                new_nkey = gallery_bundle._name_key(item.entry.name)
                if any(nkey == new_nkey and pid != rec.profile_id for pid, nkey in other_names_by_pid.items()):
                    conflicts.append({'code': 'profile_collision_conflict', 'section': 'profiles', 'id': lid})
                    continue
            if spec_changed or default_changed:
                op = {
                    'action': 'update',
                    'logical_id': lid,
                    'profile_id': rec.profile_id,
                    'base_revision': rec.revision,
                    'spec_changed': spec_changed,
                    'set_default': default_changed,
                    'entry_name': item.entry.name,
                    'entry_digest': item.entry.digest,
                }
                profile_ops.append(op)
                profile_diff_entries.append({
                    'id': lid,
                    'action': 'update',
                    'name': item.entry.name,
                    'spec_changed': spec_changed,
                    'is_default': {'from': rec.is_default, 'to': item.is_default} if default_changed else item.is_default,
                })
        else:
            new_nkey = gallery_bundle._name_key(item.entry.name)
            if new_nkey in other_names_by_pid.values() or item.entry.digest in all_digests:
                conflicts.append({'code': 'profile_collision_conflict', 'section': 'profiles', 'id': lid})
                continue
            profile_ops.append({
                'action': 'add',
                'logical_id': lid,
                'set_default': item.is_default,
                'entry_name': item.entry.name,
                'entry_digest': item.entry.digest,
            })
            profile_diff_entries.append({
                'id': lid,
                'action': 'add',
                'name': item.entry.name,
                'is_default': item.is_default,
            })

    if had_managed_default_before and not any_managed_default_after:
        conflicts.append({'code': 'default_profile_ambiguous', 'section': 'profiles'})

    # --- 3. Pools diff ---
    existing_pools = {p.id: p for p in db_state['pools']}
    pool_member_counts = db_state['pool_member_counts']
    pool_ops: list[dict[str, Any]] = []
    pool_diff_entries: list[dict[str, Any]] = []

    for p in plan_model.pools:
        cur = existing_pools.get(p.id)
        if cur is None:
            pool_ops.append({'action': 'add', 'id': p.id})
            pool_diff_entries.append({
                'id': p.id,
                'action': 'add',
                'profile': p.profile,
                'collection_id': p.collection_id,
                'desired': p.desired,
                'minimum': p.minimum,
                'reserve': p.reserve,
            })
            continue
        if cur.collection_id != p.collection_id:
            conflicts.append({'code': 'pool_collection_change_refused', 'section': 'pools', 'id': p.id})
            continue
        exp_ref = managed_refs.get(p.profile)
        if (exp_ref is None
                or cur.profile_id != exp_ref['profile_id']
                or cur.profile_revision != exp_ref['profile_revision']):
            conflicts.append({'code': 'pool_profile_change_refused', 'section': 'pools', 'id': p.id})
            continue
        cur_policy_dict = cur.policy.to_dict()
        field_changes: dict[str, dict[str, Any]] = {}
        if cur.desired != p.desired:
            field_changes['desired'] = {'from': cur.desired, 'to': p.desired}
        if cur.minimum != p.minimum:
            field_changes['minimum'] = {'from': cur.minimum, 'to': p.minimum}
        if cur.reserve != p.reserve:
            field_changes['reserve'] = {'from': cur.reserve, 'to': p.reserve}
        if cur_policy_dict != p.policy_dict:
            field_changes['policy'] = {'changed': True}
        if p.desired < pool_member_counts.get(p.id, 0):
            warnings.append({'code': 'pool_desired_below_members', 'section': 'pools', 'id': p.id})
        if field_changes:
            pool_ops.append({
                'action': 'update',
                'id': p.id,
                'target_changed': bool({'desired', 'minimum', 'reserve'} & set(field_changes)),
                'policy_changed': 'policy' in field_changes,
            })
            pool_diff_entries.append({
                'id': p.id,
                'action': 'update',
                'changes': field_changes,
            })

    # --- 4. Schedules diff ---
    existing_scheds = {s.id: s for s in db_state['schedules']}
    sched_ops: list[dict[str, Any]] = []
    sched_diff_entries: list[dict[str, Any]] = []

    for s in plan_model.schedules:
        cur = existing_scheds.get(s.id)
        if cur is None:
            sched_ops.append({'action': 'add', 'id': s.id})
            sched_diff_entries.append({
                'id': s.id,
                'action': 'add',
                'pool_id': s.spec.pool_id,
                'kind': s.spec.kind,
                'enabled': False,
            })
            continue
        cur_dict = cur.to_dict()
        des_dict = s.spec.to_dict()
        changed_fields = sorted(
            key for key in set(cur_dict) | set(des_dict)
            if key != 'enabled' and cur_dict.get(key) != des_dict.get(key)
        )
        if cur.enabled:
            if changed_fields:
                conflicts.append({'code': 'schedule_enabled_conflict', 'section': 'schedules', 'id': s.id})
            else:
                warnings.append({'code': 'schedule_runtime_enabled_preserved', 'section': 'schedules', 'id': s.id})
            continue
        if any(f in changed_fields for f in ('pool_id', 'action', 'collection_id')):
            conflicts.append({'code': 'schedule_incompatible_change', 'section': 'schedules', 'id': s.id})
            continue
        if changed_fields:
            sched_ops.append({'action': 'update', 'id': s.id})
            sched_diff_entries.append({
                'id': s.id,
                'action': 'update',
                'fields': changed_fields,
            })

    # --- 5. Groups diff ---
    existing_groups: dict[str, dict[str, Any]] = groups_state['groups']
    held_groups: set[str] = groups_state['held']
    group_changes: dict[str, dict[str, Any]] = {}
    group_creates: dict[str, dict[str, Any]] = {}
    group_diff_entries: list[dict[str, Any]] = []
    final_ports: dict[str, int] = {gid: grp['port'] for gid, grp in existing_groups.items()}
    has_policy_changes = False

    for cand in plan_model.groups:
        gid = cand['id']
        if gid not in existing_groups:
            group_creates[gid] = copy.deepcopy(cand)
            final_ports[gid] = cand['port']
            diff_fields = {k: {'from': None, 'to': cand[k]} for k in group_plan.SAFE_FIELDS}
            if 'route_policy' in cand:
                diff_fields['destinations'] = group_plan._policy_change(None, cand['route_policy'])
                has_policy_changes = True
            group_diff_entries.append({
                'id': gid,
                'action': 'add',
                'name': cand['name'],
                'stopped': True,
                'changes': diff_fields,
            })
            continue

        cur_grp = existing_groups[gid]
        limit = cur_grp.get('limit_bytes')
        if limit is not None and (cand.get('limit_bytes') is None or cand['limit_bytes'] > limit
                                  or cand['period'] != cur_grp['period']):
            conflicts.append({'code': 'group_budget_relaxation_refused', 'section': 'groups', 'id': gid})
            continue
        fields: dict[str, Any] = {
            key: cand[key]
            for key in group_plan.SAFE_FIELDS
            if cand[key] != cur_grp.get(key)
        }
        diff_fields = {key: ({'changed': True} if key in ('name', 'tag', 'pool_id')
                             else {'from': cur_grp.get(key), 'to': val}) for key, val in fields.items()}
        if gid in held_groups and ({'limit_bytes', 'period'} & set(fields)):
            conflicts.append({'code': 'group_reserved_budget_conflict', 'section': 'groups', 'id': gid})
            continue
        if 'route_policy' in cand:
            pol_diff = group_plan._policy_change(cur_grp.get('route_policy'), cand['route_policy'])
            if pol_diff is not None:
                fields['route_policy'] = copy.deepcopy(cand['route_policy'])
                diff_fields['destinations'] = pol_diff
                has_policy_changes = True
        elif cur_grp.get('route_policy') is not None:
            conflicts.append({'code': 'policy_removal_refused', 'section': 'groups', 'id': gid})
            continue

        final_ports[gid] = cand['port']
        if fields:
            group_changes[gid] = fields
            entry = {'id': gid, 'action': 'update', 'name': cand['name'], 'changes': diff_fields}
            if {'limit_bytes', 'period'} & set(fields):
                entry['usage_kept'] = True
            group_diff_entries.append(entry)

    seen_ports: dict[int, str] = {}
    for gid, port in sorted(final_ports.items()):
        if port in seen_ports:
            conflicts.append({'code': 'duplicate_port', 'section': 'groups', 'port': port})
        else:
            seen_ports[port] = gid

    has_changes = bool(
        sources_changed
        or profile_ops
        or pool_ops
        or sched_ops
        or group_changes
        or group_creates
        or receipt.get('normalized_sha256') != plan_model.normalized_sha256
        or receipt.get('source_sha256') != plan_model.source_sha256
        or receipt.get('catalog_revision') != source_catalog_doc['revision']
        or receipt.get('catalog_sha256') != plan_model.catalog_sha256
        or receipt.get('service_catalog_sha256') != plan_model.service_catalog_sha256
    )

    preserved = {
        'user_profiles': len(set(by_id) - managed_profile_ids),
        'user_pools': len(set(existing_pools) - {x.id for x in plan_model.pools}),
        'user_schedules': len(set(existing_scheds) - {x.id for x in plan_model.schedules}),
        'user_groups': len(set(existing_groups) - {g['id'] for g in plan_model.groups}),
        'user_files': len(set(source_state['source_tree_hashes']) - _MANAGED_FILES - {project_sign.STATE_NAME}),
        'history_tables': {
            name: meta['count']
            for name, meta in db_state['history_tables'].items()
            if meta['count'] > 0
        },
    }

    return {
        'conflicts': conflicts,
        'warnings': warnings,
        'has_changes': has_changes,
        'has_policy_changes': has_policy_changes,
        'sources_changed': sources_changed,
        'profile_ops': profile_ops,
        'pool_ops': pool_ops,
        'sched_ops': sched_ops,
        'group_changes': group_changes,
        'group_creates': group_creates,
        'diff': {
            'sources': sources_diff,
            'profiles': profile_diff_entries,
            'pools': pool_diff_entries,
            'schedules': sched_diff_entries,
            'groups': group_diff_entries,
        },
        'preserved': preserved,
    }


def _upgrade_plan_id(
    source_dir: Path,
    target_dir: Path,
    status: str,
    receipt_sha256: str,
    source_tree_sha256: str,
    model: Any,
) -> str:
    payload = {
        'kind': 'proxy-workbench/workspace-upgrade/1',
        'source': str(source_dir),
        'target': str(target_dir),
        'status': status,
        'source_manifest_sha256': receipt_sha256,
        'source_tree_sha256': source_tree_sha256,
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'catalog_revision': model.catalog_revision,
        'catalog_sha256': model.catalog_sha256,
        'service_catalog_sha256': model.service_catalog_sha256,
    }
    return store.canonical_sha256(payload)


def _policy_id_for(plan_id: str) -> str:
    return hashlib.sha256(
        b'proxy-workbench/workspace-plan/upgrade-policy/1\0' + plan_id.encode('ascii')
    ).hexdigest()


def _copy_checked_file(
    src_path: Path,
    dst_path: Path,
    expected_stamp: tuple[Any, ...],
    expected_sha256: str,
    max_bytes: int,
) -> None:
    raw, actual_sha256 = _read_regular_file_checked(src_path, expected_stamp, max_bytes)
    if actual_sha256 != expected_sha256:
        raise WorkspaceStoreError('source_changed')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    fd = os.open(dst_path, flags, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        if stream.write(raw) != len(raw):
            raise OSError('incomplete write')
        stream.flush()
        os.fsync(stream.fileno())


def _cleanup_staging_tree(
    parent_fd: int | None,
    stage_arg: Any,
    stage_path: Path,
    before_parent: os.stat_result,
    made_stat: os.stat_result,
    parent: Path,
) -> None:
    """Safely remove ONLY our verified private staging tree bottom-up without following symlinks."""
    with suppress(OSError):
        current_stage = os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False)
        if not (os.path.samestat(made_stat, current_stage)
                and os.path.samestat(before_parent, parent.lstat())
                and os.path.samestat(made_stat, stage_path.lstat())):
            return

        def clean_dir(folder: Path) -> None:
            dirs: list[Path] = []
            with os.scandir(folder) as scan:
                for entry in scan:
                    p = Path(entry.path)
                    info = entry.stat(follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        dirs.append(p)
                    elif stat.S_ISREG(info.st_mode):
                        with suppress(OSError):
                            p.unlink()
            for sub in dirs:
                clean_dir(sub)
                with suppress(OSError):
                    sub.rmdir()

        clean_dir(stage_path)
        os.rmdir(stage_arg, dir_fd=parent_fd)


def _merge_settings_for_upgrade(
    current_settings: dict[str, Any],
    plan_model: Any,
    source_catalog_doc: dict[str, Any],
) -> dict[str, Any]:
    merged = copy.deepcopy(current_settings)
    sources_cfg = plan_model.sources
    merged['use_sources'] = bool(sources_cfg['use_sources'])
    sel = dict(merged.get('source_selection') or {})
    sel['schema_version'] = 1
    sel['catalog_revision'] = source_catalog_doc['revision']
    sel['selected_ids'] = list(sources_cfg['selected_ids'])
    sel['download_disabled_ids'] = list(sources_cfg['disabled_ids'])
    sel['sets'] = list(sources_cfg['sets'])
    sel['specs'] = {}
    sel['custom_sources'] = []
    merged['source_selection'] = sel
    migrated = source_catalog.migrate_settings(merged, source_catalog_doc, upgrade_defaults=False)
    return gui.validate(migrated)


def _build_canonical_state_for_upgrade(
    folder: Path,
    plan_model: Any,
    source_state: dict[str, Any],
    expected_settings: dict[str, Any],
    expected_profile_refs: dict[str, dict[str, Any]],
    expected_groups: dict[str, dict[str, Any]],
    expected_held: set[str],
    source_catalog_doc: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Read back and verify every managed and preserved item in the staged/target directory."""
    del source_catalog_doc
    # 1. Sources & preserved settings
    settings_path = folder / 'gui-settings.json'
    if settings_path.is_symlink() or not settings_path.is_file():
        raise WorkspaceStoreError('verification_failed', section='sources')
    try:
        raw_settings = json.loads(settings_path.read_text(encoding='utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (OSError, UnicodeError, ValueError):
        raise WorkspaceStoreError('verification_failed', section='sources') from None
    if backup_guard.contains_credential(raw_settings):
        raise WorkspaceStoreError('verification_failed', section='sources')
    loaded_settings = source_management.read_settings(folder, persist_migration=False)
    if loaded_settings != expected_settings:
        raise WorkspaceStoreError('verification_failed', section='sources')
    sel = loaded_settings['source_selection']
    sources_snapshot = {
        'use_sources': loaded_settings['use_sources'],
        'catalog_revision': sel['catalog_revision'],
        'selected_ids': list(sel['selected_ids']),
        'disabled_ids': list(sel['download_disabled_ids']),
        'sources_count': len(loaded_settings['sources']),
    }

    # 2. Database: managed sections + preserved user entities + full history table parity
    db_path = folder / db.DB_FILENAME
    if db_path.is_symlink() or not db_path.is_file():
        raise WorkspaceStoreError('verification_failed', section='database')
    for sidecar in store._DB_SIDECARS + (f'{db.DB_FILENAME}-journal',):
        if os.path.lexists(folder / sidecar):
            raise WorkspaceStoreError('verification_failed', section='database')
    try:
        conn = store._connect_immutable_ro(db_path)
    except (db.DbError, sqlite3.Error, OSError):
        raise WorkspaceStoreError('verification_failed', section='database') from None
    try:
        integ = conn.execute('PRAGMA integrity_check(1)').fetchall()
        if not integ or integ[0][0] != 'ok':
            raise WorkspaceStoreError('verification_failed', section='database')
        if conn.execute('PRAGMA foreign_key_check').fetchall():
            raise WorkspaceStoreError('verification_failed', section='database')
        if backup_guard.database_contains_credentials(conn):
            raise WorkspaceStoreError('verification_failed', section='database')
        user_version, app_id = db.read_header(conn)
        if app_id != db.APPLICATION_ID or user_version != db.SCHEMA_VERSION:
            raise WorkspaceStoreError('verification_failed', section='database')
        db.assert_current(conn)
        profiles.verify_schema(conn)

        # Verify history tables match source byte-for-byte logically
        after_history = _history_tables_fingerprint(conn)
        if after_history != source_state['db']['history_tables']:
            raise WorkspaceStoreError('verification_failed', section='database')

        # Verify profiles (managed + preserved user profiles)
        pstore = profiles.ProfileStore(conn, verify=False)
        installed_profiles = pstore.list(include_archived=True)
        by_id = {rec.profile_id: rec for rec in installed_profiles}
        by_name = {rec.name: rec for rec in installed_profiles}
        resolved_refs: dict[str, dict[str, Any]] = {}
        logical_by_row: dict[tuple[str, int], str] = {}
        canonical_profiles: list[dict[str, Any]] = []
        for item in plan_model.profiles:
            rec = by_name.get(item.entry.name)
            if rec is None or rec.archived:
                raise WorkspaceStoreError('verification_failed', section='profiles')
            if rec.digest != item.entry.digest or rec.spec.as_dict() != item.entry.spec.as_dict():
                raise WorkspaceStoreError('verification_failed', section='profiles')
            if rec.is_default != item.is_default:
                raise WorkspaceStoreError('verification_failed', section='profiles')
            exp_ref = expected_profile_refs.get(item.logical_id)
            if (not isinstance(exp_ref, dict)
                    or rec.profile_id != exp_ref.get('profile_id')
                    or rec.revision != exp_ref.get('profile_revision')):
                raise WorkspaceStoreError('verification_failed', section='profiles')
            exported = profiles.export_profile(pstore, rec.profile_id, at=0.0)
            expected_doc = profile_gallery.to_import_document(item.entry)
            if store._profile_comparable(exported) != store._profile_comparable(expected_doc):
                raise WorkspaceStoreError('verification_failed', section='profiles')
            logical_by_row[(rec.profile_id, rec.revision)] = item.logical_id
            resolved_refs[item.logical_id] = {
                'profile_id': rec.profile_id,
                'profile_revision': rec.revision,
                'name': rec.name,
                'digest': rec.digest,
            }
            canonical_profiles.append({
                'id': item.logical_id,
                'name': rec.name,
                'digest': rec.digest,
                'is_default': rec.is_default,
            })

        # Verify unmanaged source profiles stayed untouched
        managed_pids = {ref['profile_id'] for ref in resolved_refs.values()}
        for src_rec in source_state['db']['profiles']:
            if src_rec.profile_id in managed_pids:
                continue
            cur_rec = by_id.get(src_rec.profile_id)
            if (cur_rec is None
                    or cur_rec.revision != src_rec.revision
                    or cur_rec.digest != src_rec.digest
                    or cur_rec.name != src_rec.name
                    or cur_rec.archived != src_rec.archived):
                raise WorkspaceStoreError('verification_failed', section='profiles')

        # Verify pools (managed + preserved user pools)
        pool_store = pools.PoolStore(conn)
        pool_store.require_schema()
        installed_pools = {p.id: p for p in pool_store.list()}
        canonical_pools: list[dict[str, Any]] = []
        src_pools = {p.id: p for p in source_state['db']['pools']}
        src_member_counts = source_state['db']['pool_member_counts']

        for expected_pool in plan_model.pools:
            spec = installed_pools.get(expected_pool.id)
            if spec is None:
                raise WorkspaceStoreError('verification_failed', section='pools')
            if (spec.collection_id != expected_pool.collection_id
                    or logical_by_row.get((spec.profile_id, spec.profile_revision)) != expected_pool.profile
                    or spec.desired != expected_pool.desired
                    or spec.minimum != expected_pool.minimum
                    or spec.reserve != expected_pool.reserve
                    or spec.policy.to_dict() != expected_pool.policy_dict):
                raise WorkspaceStoreError('verification_failed', section='pools')
            expected_members = src_member_counts.get(spec.id, 0)
            if len(pool_store.members(spec.id)) != expected_members:
                raise WorkspaceStoreError('verification_failed', section='pools')
            canonical_pools.append({
                'id': spec.id,
                'collection_id': spec.collection_id,
                'profile': expected_pool.profile,
                'desired': spec.desired,
                'minimum': spec.minimum,
                'reserve': spec.reserve,
                'policy': spec.policy.to_dict(),
            })

        planned_pool_ids = {p.id for p in plan_model.pools}
        for pid, src_pool in src_pools.items():
            if pid in planned_pool_ids:
                continue
            cur_pool = installed_pools.get(pid)
            if (cur_pool is None
                    or cur_pool.collection_id != src_pool.collection_id
                    or cur_pool.profile_id != src_pool.profile_id
                    or cur_pool.profile_revision != src_pool.profile_revision
                    or cur_pool.desired != src_pool.desired
                    or cur_pool.minimum != src_pool.minimum
                    or cur_pool.reserve != src_pool.reserve
                    or cur_pool.policy.to_dict() != src_pool.policy.to_dict()):
                raise WorkspaceStoreError('verification_failed', section='pools')

        # Verify schedules (managed + preserved user schedules)
        sched_store = scheduler.SqliteScheduleStore(conn)
        installed_scheds = {s.id: s for s in sched_store.load_specs()}
        src_scheds = {s.id: s for s in source_state['db']['schedules']}
        src_run_counts = source_state['db']['sched_run_counts']
        canonical_schedules: list[dict[str, Any]] = []
        for expected_sched in plan_model.schedules:
            spec = installed_scheds.get(expected_sched.id)
            if spec is None:
                raise WorkspaceStoreError('verification_failed', section='schedules')
            src_spec = src_scheds.get(expected_sched.id)
            if src_spec is not None and src_spec.enabled:
                if spec.to_dict() != src_spec.to_dict():
                    raise WorkspaceStoreError('verification_failed', section='schedules')
            else:
                if spec.enabled is not False or spec.to_dict() != expected_sched.spec.to_dict():
                    raise WorkspaceStoreError('verification_failed', section='schedules')
            run_count = conn.execute(
                'SELECT COUNT(*) FROM schedule_run WHERE schedule_id = ?', (spec.id,)
            ).fetchone()[0]
            if run_count != src_run_counts.get(spec.id, 0):
                raise WorkspaceStoreError('verification_failed', section='schedules')
            canonical_schedules.append(spec.to_dict())

        planned_sched_ids = {s.id for s in plan_model.schedules}
        for sid, src_spec in src_scheds.items():
            if sid in planned_sched_ids:
                continue
            cur_spec = installed_scheds.get(sid)
            if cur_spec is None or cur_spec.to_dict() != src_spec.to_dict():
                raise WorkspaceStoreError('verification_failed', section='schedules')
    except WorkspaceStoreError:
        raise
    except (db.DbError, profiles.ProfileError, pools.PoolError, scheduler.ScheduleError,
            sqlite3.Error, ValueError, KeyError):
        raise WorkspaceStoreError('verification_failed', section='database') from None
    finally:
        conn.close()

    # 3. Groups (managed + preserved user groups)
    gp_path = folder / store.GROUP_PORTS_FILENAME
    canonical_groups: list[dict[str, Any]] = []
    if not expected_groups:
        if os.path.lexists(gp_path):
            raise WorkspaceStoreError('verification_failed', section='groups')
    else:
        if gp_path.is_symlink() or not gp_path.is_file():
            raise WorkspaceStoreError('verification_failed', section='groups')
        try:
            raw_gp = json.loads(gp_path.read_text(encoding='utf-8'), object_pairs_hook=route_policy.unique_fields)
        except (OSError, UnicodeError, ValueError):
            raise WorkspaceStoreError('verification_failed', section='groups') from None
        if not isinstance(raw_gp, dict) or raw_gp.get('schema') != 1:
            raise WorkspaceStoreError('verification_failed', section='groups')
        if backup_guard.contains_credential(raw_gp):
            raise WorkspaceStoreError('verification_failed', section='groups')
        manager = group_ports.GroupPorts(folder)
        try:
            if manager._damaged or manager._listeners or manager._held != expected_held:
                raise WorkspaceStoreError('verification_failed', section='groups')
            if manager._groups != expected_groups:
                raise WorkspaceStoreError('verification_failed', section='groups')
            for g in plan_model.groups:
                canonical_groups.append(manager._groups[g['id']])
        except WorkspaceStoreError:
            raise
        except (group_ports.GroupPortError, OSError, ValueError, KeyError):
            raise WorkspaceStoreError('verification_failed', section='groups') from None
        finally:
            manager.close()

    canonical_state = {
        'schema': store.STATE_SCHEMA,
        'sources': sources_snapshot,
        'profiles': canonical_profiles,
        'pools': canonical_pools,
        'schedules': canonical_schedules,
        'groups': canonical_groups,
    }
    return canonical_state, resolved_refs


def plan_upgrade(source_data: Any, target_data: Any, spec_or_path: Any) -> dict[str, Any]:
    """Read-only upgrade preview from an existing managed workspace into a new directory."""
    from . import plan as workspace_plan

    catalog = source_catalog.load_bundled()
    svc_catalog = workspace_plan.servicecatalog.load_catalog()
    model = workspace_plan._resolve_plan_input(
        spec_or_path, source_catalog_doc=catalog, svc_catalog=svc_catalog
    )
    source_dir = resolve_source_dir(source_data)
    target_dir = resolve_target_dir_for_upgrade(target_data, source_dir)

    with _stopped_source_guard(source_dir) as (snapshot, recheck):
        source_state = _inspect_source_state(
            source_dir,
            snapshot,
            sha256_re=workspace_plan._SHA256_RE,
            logical_id_re=workspace_plan._LOGICAL_ID_RE,
        )
        diff_info = _compute_upgrade_diff(source_state, model, catalog)
        recheck()

    conflicts = list(diff_info['conflicts'])
    if os.path.lexists(target_dir):
        conflicts.append({'code': 'target_exists'})

    if conflicts:
        return {
            'status': 'conflict',
            'can_apply': False,
            'will_write': False,
            'source': None,
            'target': None,
            'normalized_sha256': model.normalized_sha256,
            'source_sha256': model.source_sha256,
            'conflicts': conflicts,
        }

    status = 'upgrade' if diff_info['has_changes'] else 'noop'
    plan_id = _upgrade_plan_id(
        source_dir,
        target_dir,
        status,
        source_state['receipt_sha256'],
        source_state['source_tree_sha256'],
        model,
    )
    if status == 'noop':
        return {
            'status': 'noop',
            'can_apply': False,
            'will_write': False,
            'source': None,
            'target': None,
            'plan_id': plan_id,
            'normalized_sha256': model.normalized_sha256,
            'source_sha256': model.source_sha256,
            'catalog_revision': model.catalog_revision,
            'catalog_sha256': model.catalog_sha256,
            'service_catalog_sha256': model.service_catalog_sha256,
            'warnings': diff_info['warnings'],
            'diff': diff_info['diff'],
            'preserved': diff_info['preserved'],
            'sections': workspace_plan._sections_summary(model),
        }

    result: dict[str, Any] = {
        'status': 'upgrade',
        'can_apply': True,
        'will_write': True,
        'source': None,
        'target': None,
        'plan_id': plan_id,
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'source_manifest_sha256': source_state['receipt_sha256'],
        'source_tree_sha256': source_state['source_tree_sha256'],
        'catalog_revision': model.catalog_revision,
        'catalog_sha256': model.catalog_sha256,
        'service_catalog_sha256': model.service_catalog_sha256,
        'warnings': diff_info['warnings'],
        'diff': diff_info['diff'],
        'preserved': diff_info['preserved'],
        'sections': workspace_plan._sections_summary(model),
    }
    if diff_info['has_policy_changes']:
        result['policy_id'] = _policy_id_for(plan_id)
    return result


def apply_upgrade(
    source_data: Any,
    target_data: Any,
    spec_or_path: Any,
    confirm: str,
    *,
    approve_policy: str | None = None,
) -> dict[str, Any]:
    """Atomically stage, verify, and publish an upgraded workspace into a new directory."""
    from . import plan as workspace_plan

    if not isinstance(confirm, str) or not workspace_plan._SHA256_RE.fullmatch(confirm):
        raise workspace_plan.WorkspacePlanError('confirmation_required')

    catalog = source_catalog.load_bundled()
    svc_catalog = workspace_plan.servicecatalog.load_catalog()
    model = workspace_plan._resolve_plan_input(
        spec_or_path, source_catalog_doc=catalog, svc_catalog=svc_catalog
    )
    source_dir = resolve_source_dir(source_data)
    target_dir = resolve_target_dir_for_upgrade(target_data, source_dir)

    with _stopped_source_guard(source_dir) as (snapshot, recheck):
        source_state = _inspect_source_state(
            source_dir,
            snapshot,
            sha256_re=workspace_plan._SHA256_RE,
            logical_id_re=workspace_plan._LOGICAL_ID_RE,
        )
        diff_info = _compute_upgrade_diff(source_state, model, catalog)
        recheck()

        conflicts = list(diff_info['conflicts'])
        if os.path.lexists(target_dir):
            conflicts.append({'code': 'target_exists'})
        if conflicts:
            raise workspace_plan.WorkspacePlanError('target_conflict', details={'conflicts': conflicts})

        status = 'upgrade' if diff_info['has_changes'] else 'noop'
        expected_plan_id = _upgrade_plan_id(
            source_dir,
            target_dir,
            status,
            source_state['receipt_sha256'],
            source_state['source_tree_sha256'],
            model,
        )
        if expected_plan_id != confirm:
            raise workspace_plan.WorkspacePlanError('stale_plan')

        expected_policy_id = (
            _policy_id_for(expected_plan_id)
            if status == 'upgrade' and diff_info['has_policy_changes']
            else None
        )
        if expected_policy_id is not None and approve_policy is None:
            raise workspace_plan.WorkspacePlanError('policy_confirmation_required')
        if approve_policy != expected_policy_id:
            raise workspace_plan.WorkspacePlanError('stale_policy')

        if status == 'noop':
            return {
                'applied': False,
                'status': 'noop',
                'plan_id': confirm,
                'source': None,
                'target': None,
                'normalized_sha256': model.normalized_sha256,
                'source_sha256': model.source_sha256,
                'diff': diff_info['diff'],
                'preserved': diff_info['preserved'],
            }

        parent = target_dir.parent
        before_parent = parent.lstat()
        if not store._real_directory(before_parent) or not store._is_private_parent(before_parent):
            raise WorkspaceStoreError('data_not_private')

        with store._open_directory_fd(parent) as parent_fd:
            if parent_fd is not None and not os.path.samestat(before_parent, os.fstat(parent_fd)):
                raise WorkspaceStoreError('invalid_data_path')
            dest_ref = target_dir if parent_fd is None else target_dir.name
            try:
                os.stat(dest_ref, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise WorkspaceStoreError('target_conflict')

            stage_name = '.pwb-ws-upg-' + os.urandom(16).hex()
            stage_arg = parent / stage_name if parent_fd is None else stage_name
            stage_path = parent / stage_name
            os.mkdir(stage_arg, 0o700, dir_fd=parent_fd)
            made_stat = os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False)

            try:
                if not store._real_directory(made_stat):
                    raise WorkspaceStoreError('storage_failed')

                # 1. Create preserved subdirectories and copy preserved files safely
                for subdir in source_state['source_subdirs']:
                    (stage_path / subdir).mkdir(mode=0o700, exist_ok=False)

                skip_copy = {store.STATE_FILENAME}
                if diff_info['sources_changed']:
                    skip_copy.add('gui-settings.json')

                stamps = snapshot['stamps']
                src_hashes = source_state['source_tree_hashes']
                for rel, expected_sha in sorted(src_hashes.items()):
                    if rel in skip_copy:
                        continue
                    limit = _MAX_DB_BYTES if rel in (db.DB_FILENAME, 'personal.sqlite3') else _MAX_TOTAL_BYTES
                    _copy_checked_file(
                        source_dir / rel,
                        stage_path / rel,
                        stamps[rel],
                        expected_sha,
                        limit,
                    )

                recheck()

                # 2. Apply sources upgrade if needed, preserving user settings fields
                if diff_info['sources_changed']:
                    expected_settings = _merge_settings_for_upgrade(source_state['settings'], model, catalog)
                    source_management.write_settings(stage_path, expected_settings)
                    lock_file = stage_path / 'gui-settings.lock'
                    if lock_file.exists() and not lock_file.is_symlink():
                        lock_file.unlink()
                else:
                    expected_settings = copy.deepcopy(source_state['settings'])

                # 3. Apply profiles, pools, and schedules upgrades to staged SQLite DB
                resolved_profile_refs: dict[str, dict[str, Any]] = {}
                old_refs = source_state['receipt']['profile_refs']
                conn = db.connect(stage_path)
                try:
                    conn.execute('PRAGMA foreign_keys = ON')
                    pstore = profiles.ProfileStore(conn, verify=True)
                    profile_ref_objs: dict[str, profiles.ProfileRef] = {}
                    for item in model.profiles:
                        lid = item.logical_id
                        if lid in old_refs:
                            old = old_refs[lid]
                            pid = old['profile_id']
                            rev = old['profile_revision']
                            op = next((o for o in diff_info['profile_ops'] if o['logical_id'] == lid), None)
                            if op and op['spec_changed']:
                                ref = pstore.update(
                                    pid,
                                    item.entry.spec,
                                    base_revision=op['base_revision'],
                                    name=item.entry.name,
                                )
                            else:
                                ref = profiles.ProfileRef(pid, rev)
                            if op and op['set_default']:
                                ref = pstore.set_default(pid)
                        else:
                            ref = profile_gallery.install(
                                pstore, item.entry, on_conflict='fail', catalog=svc_catalog
                            )
                            if item.is_default:
                                ref = pstore.set_default(ref.profile_id)
                        profile_ref_objs[lid] = ref
                        resolved_profile_refs[lid] = {
                            'profile_id': ref.profile_id,
                            'profile_revision': ref.revision,
                            'name': item.entry.name,
                            'digest': item.entry.digest,
                        }

                    pool_store = pools.PoolStore(conn)
                    pool_store.require_schema()
                    pool_ops_by_id = {op['id']: op for op in diff_info['pool_ops']}
                    for pool in model.pools:
                        op = pool_ops_by_id.get(pool.id)
                        if op is None:
                            continue
                        if op['action'] == 'add':
                            ref = profile_ref_objs[pool.profile]
                            pool_store.create(
                                pool.id,
                                collection_id=pool.collection_id,
                                profile_id=ref.profile_id,
                                profile_revision=ref.revision,
                                desired=pool.desired,
                                minimum=pool.minimum,
                                reserve=pool.reserve,
                                policy=pool.policy_dict,
                            )
                        else:
                            if op['target_changed']:
                                pool_store.set_target(
                                    pool.id,
                                    desired=pool.desired,
                                    minimum=pool.minimum,
                                    reserve=pool.reserve,
                                )
                            if op['policy_changed']:
                                pool_store.set_policy(pool.id, pool.policy_dict)

                    sched_store = scheduler.SqliteScheduleStore(conn)
                    sched_ops_by_id = {op['id']: op for op in diff_info['sched_ops']}
                    for sched in model.schedules:
                        if sched.id not in sched_ops_by_id:
                            continue
                        if sched.spec.enabled is not False:
                            raise WorkspaceStoreError('activation_forbidden', section='schedules')
                        sched_store.save_spec(sched.spec)

                    conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                finally:
                    conn.close()

                # 4. Apply group changes & creations through GroupPorts
                group_changes = diff_info['group_changes']
                group_creates = diff_info['group_creates']
                expected_groups = copy.deepcopy(source_state['groups']['groups'])
                expected_held = set(source_state['groups']['held'])

                if group_changes or group_creates:
                    manager = group_ports.GroupPorts(stage_path)
                    try:
                        for operation, gid, fields in group_plan._steps(
                            expected_groups, group_changes, group_creates
                        ):
                            if operation == 'create':
                                group_plan._create_group(manager, fields)
                            elif operation == 'policy-set':
                                manager.action({'action': 'policy-set', 'id': gid, 'policy': fields['route_policy']})
                            else:
                                manager.action(dict(fields, action='save', id=gid))
                        expected_groups = copy.deepcopy(manager._groups)
                        expected_held = set(manager._held)
                    finally:
                        manager.close()
                    # GroupPorts touches proxies.sqlite3 via target/quarantine helpers;
                    # truncate-checkpoint and close cleanly so no WAL/SHM sidecars remain.
                    chk_conn = db.connect(stage_path)
                    try:
                        chk_conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                    finally:
                        chk_conn.close()

                # 5. Secure permissions on all regular files in staging
                for root_dir, _dirnames, filenames in os.walk(stage_path):
                    rpath = Path(root_dir)
                    if rpath != stage_path:
                        os.chmod(rpath, 0o700)
                    for fname in filenames:
                        fpath = rpath / fname
                        if fname in _LOCK_SET or fname.endswith(_WAL_SUFFIXES) or fname.startswith(_PENDING_TEMP_PREFIXES):
                            raise WorkspaceStoreError('verification_failed')
                        store._secure_regular_file(fpath)

                # 6. Read-back verification of managed state, preserved user data, and history
                canonical_state, verified_refs = _build_canonical_state_for_upgrade(
                    stage_path,
                    model,
                    source_state,
                    expected_settings,
                    resolved_profile_refs,
                    expected_groups,
                    expected_held,
                    catalog,
                )
                canonical_state_sha256 = store.canonical_sha256(canonical_state)

                # Verify every preserved non-managed file is byte-for-byte intact
                for rel, expected_sha in src_hashes.items():
                    if rel in {'gui-settings.json', db.DB_FILENAME, store.GROUP_PORTS_FILENAME, store.STATE_FILENAME}:
                        continue
                    if store._sha256_file(stage_path / rel) != expected_sha:
                        raise WorkspaceStoreError('verification_failed')

                managed_names = ['gui-settings.json', db.DB_FILENAME]
                if expected_groups:
                    managed_names.append(store.GROUP_PORTS_FILENAME)
                file_hashes = {name: store._sha256_file(stage_path / name) for name in sorted(managed_names)}

                receipt = {
                    'schema': store.STATE_SCHEMA,
                    **({'account_plans': model.normalized_doc['account_plans']}
                       if 'account_plans' in model.normalized_doc else {}),
                    'normalized_sha256': model.normalized_sha256,
                    'source_sha256': model.source_sha256,
                    'catalog_revision': catalog['revision'],
                    'catalog_sha256': model.catalog_sha256,
                    'service_catalog_sha256': model.service_catalog_sha256,
                    'profile_refs': verified_refs,
                    'files': file_hashes,
                    'canonical_state_sha256': canonical_state_sha256,
                }
                with store._open_directory_fd(stage_arg, parent_fd) as stage_fd:
                    store._write_private_json(stage_fd, stage_path, store.STATE_FILENAME, receipt)
                    if stage_fd is not None:
                        with suppress(OSError):
                            os.fsync(stage_fd)

                if (store._read_receipt(stage_path) != receipt
                        or any(store._sha256_file(stage_path / name) != digest for name, digest in file_hashes.items())):
                    raise WorkspaceStoreError('verification_failed')

                recheck()
                if (not os.path.samestat(before_parent, parent.lstat())
                        or not os.path.samestat(made_stat, os.stat(stage_arg, dir_fd=parent_fd, follow_symlinks=False))):
                    raise WorkspaceStoreError('storage_failed')

                store._publish_dir_noreplace(parent_fd, stage_name, target_dir.name, parent)
            except BaseException:
                _cleanup_staging_tree(parent_fd, stage_arg, stage_path, before_parent, made_stat, parent)
                raise

    # Post-publish read-only verification on the published destination
    post_receipt = store._read_receipt(target_dir)
    if post_receipt != receipt:
        raise WorkspaceStoreError('verification_failed')
    for name, digest in file_hashes.items():
        if store._sha256_file(target_dir / name) != digest:
            raise WorkspaceStoreError('verification_failed')
    post_state, _ = _build_canonical_state_for_upgrade(
        target_dir,
        model,
        source_state,
        expected_settings,
        verified_refs,
        expected_groups,
        expected_held,
        catalog,
    )
    if store.canonical_sha256(post_state) != canonical_state_sha256:
        raise WorkspaceStoreError('verification_failed')

    return {
        'applied': True,
        'status': 'upgraded',
        'plan_id': confirm,
        'source': None,
        'target': None,
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'canonical_state_sha256': canonical_state_sha256,
        'files': {name: file_hashes[name] for name in sorted(file_hashes)},
        'state_file': store.STATE_FILENAME,
        'profile_refs': verified_refs,
        'warnings': diff_info['warnings'],
        'diff': diff_info['diff'],
        'preserved': diff_info['preserved'],
        'sections': workspace_plan._sections_summary(model),
    }
