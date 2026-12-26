"""SQLite connections, file probes and schema inspection for Workbench.

Neither connect nor probe runs migrations. Call db.migrate or db.open_db
to check and upgrade the schema under the startup lock.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import time

DB_FILENAME = "proxies.sqlite3"

# Error codes from the shared contract (domains DATA and VALIDATION).
E_VERSION_AHEAD = "E_DATA_DB_VERSION_AHEAD"
E_FOREIGN_DB = "E_DATA_DB_FOREIGN"
E_MIGRATION_FAILED = "E_DATA_MIGRATION_FAILED"
E_BACKUP_FAILED = "E_DATA_BACKUP_FAILED"
E_DB_CORRUPT = "E_DATA_DB_CORRUPT"
E_PATH_CONFLICT = "E_VALIDATION_FIELD"

# Allocated lazily per connection. The default 2 MiB page cache churns the
# endpoint/membership indexes during a public-list import; every 4 MiB WAL
# checkpoint then rewrites those pages, stalling a Windows scan for seconds.
_PAGE_CACHE_KIB = 32 * 1024
_WAL_CHECKPOINT_BYTES = 32 * 1024 * 1024


class DbError(Exception):
    """Base class for every refusal this module makes. Always carries a code."""

    def __init__(self, code, message, *, path=None):
        super().__init__(f"{code}: {message}" if not path else f"{code}: {message} ({path})")
        self.code = code
        self.message = message
        self.path = path


class DbVersionError(DbError):
    """The file was written by a newer program: refuse, do not downgrade it."""


class DbForeignError(DbError):
    """`application_id` belongs to another application: this is not our database."""


class DbCorruptError(DbError):
    """The file exists but is not a readable SQLite database; never recreate it."""


class BackupError(DbError):
    """A backup, a manifest or a checksum could not be produced or verified."""


class RetentionError(DbError):
    """A retention or cleanup request is not executable as described."""


def _now(now):
    return time.time() if now is None else float(now)


def endpoint_id(canonical):
    """Stable id of a canonical address: the same string always gives the same id."""
    return hashlib.sha256(str(canonical).encode("utf-8")).hexdigest()[:16]


def _ident(name):
    """Quote an identifier. Names come from internal constants; the check stays."""
    if not str(name).replace("_", "").isalnum():
        raise DbError(E_PATH_CONFLICT, f"unsafe identifier: {name!r}")
    return '"' + str(name) + '"'


def _sql_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def _table_exists(conn, name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def columns(conn, table):
    quoted = _ident(table)
    cache = getattr(conn, '_column_cache', None)
    if cache is None:
        return [row[1] for row in conn.execute(f"PRAGMA table_info({quoted})")]
    # SQLite's schema cookie also sees ALTER/DROP from other connections and
    # transactional rollbacks. Never keep columns based only on a file name.
    version = conn.execute('PRAGMA schema_version').fetchone()[0]
    if version != conn._column_cache_version:
        cache.clear()
        conn._column_cache_version = version
    if table not in cache:
        cache[table] = tuple(row[1] for row in conn.execute(f"PRAGMA table_info({quoted})"))
    return list(cache[table])


def primary_key(conn, table):
    rows = sorted(conn.execute(f"PRAGMA table_info({_ident(table)})"), key=lambda row: row[5])
    return [row[1] for row in rows if row[5]]


def tables(conn):
    return [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def indexes(conn):
    return [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def database_bytes(path):
    """Size of a database file including its WAL sidecars; a missing file is 0 bytes."""
    path = Path(path) if str(path) else None
    if path is None or not path.name:
        return 0
    total = path.stat().st_size if path.is_file() else 0
    for suffix in ("-wal", "-shm"):
        extra = path.with_name(path.name + suffix)
        if extra.is_file():
            total += extra.stat().st_size
    return total


def _database_file(conn):
    """Path of the main database behind a connection; '' for an in-memory one.

    `Connection.database` is not part of the documented API any more, so the path is
    read from the pragma instead of guessed.
    """
    row = conn.execute("PRAGMA database_list").fetchone()
    return row[2] if row and row[2] else ""


def table_bytes(conn, table):
    """Pages used by one table, or None when this build has no dbstat virtual table.

    `dbstat.name` holds a plain name, so the table is passed unquoted: a double
    quoted "name" would be read as an identifier and match nothing.
    """
    try:
        row = conn.execute("SELECT sum(pgsize) FROM dbstat WHERE name = ?", (str(table),)).fetchone()
    except sqlite3.Error:
        return None
    return int(row[0]) if row and row[0] is not None else 0


def describe(conn):
    """Schema snapshot: every table with its columns, key and indexes."""
    return {name: {"columns": columns(conn, name),
                   "primary_key": primary_key(conn, name),
                   "indexes": [row[0] for row in conn.execute(f"PRAGMA index_list({_ident(name)})")]}
            for name in tables(conn)}


def _require_space(directory, required, *, backup=False):
    """Check each destination separately, including custom backup volumes."""
    error = BackupError if backup else DbError
    code = E_BACKUP_FAILED if backup else E_MIGRATION_FAILED
    try:
        available = shutil.disk_usage(directory).free
    except OSError as exc:
        raise error(code, "cannot check free disk space", path=directory) from exc
    if available < required:
        raise error(code, f"not enough disk space (need {required} bytes, have {available})",
                    path=directory)


def _check_startup(conn, path, identity, header):
    if not os.path.samestat(identity, path.stat()):
        raise DbError(E_MIGRATION_FAILED, "database file changed during startup", path=path)
    if read_header(conn) != header:
        raise DbError(E_MIGRATION_FAILED, "database version changed during startup", path=path)


def _source_database(source):
    """A source is a data folder, a database file or an existing backup file."""
    source = Path(source)
    return source / DB_FILENAME if source.is_dir() else source


class _Connection(sqlite3.Connection):
    """Schema metadata belongs to the connection and dies when it is closed."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._column_cache = {}
        self._column_cache_version = None


def connect(path, *, read_only=False):
    """Open a connection with this package's settings and no implicit transactions.

    ``isolation_level=None`` puts transaction control in the caller's hands, which is
    what "every migration runs in one transaction" means in practice. A data folder
    is accepted anywhere a database file is, and resolves to its ``DB_FILENAME``.
    """
    return _connect(_source_database(path), read_only=read_only)


def _connect(path, *, read_only=False, expected=None):
    if expected is not None:
        # Never recreate a disappeared file between backup and writer open.
        conn = sqlite3.connect(f"{path.absolute().as_uri()}?mode=rw", uri=True, isolation_level=None,
                               factory=_Connection)
    elif read_only:
        if not path.is_file():
            raise DbError(E_FOREIGN_DB, "database file does not exist", path=path)
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, isolation_level=None,
                               factory=_Connection)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, isolation_level=None, factory=_Connection)
    try:
        conn.row_factory = sqlite3.Row
        # The same id function the Python API uses, registered on *every* connection
        # and not only in migration 0.  Migration 13 backfills `results.endpoint_id`
        # with one set-based statement, so it needs the function -- and a file left by
        # an intermediate build of this branch (user_version 1..14) starts above
        # migration 0 and never runs it.  With the registration here, such a file
        # migrates; with it only in `_m0`, the same file died at
        # "no such function: endpoint_id" before a single row was written.
        conn.create_function("endpoint_id", 1, endpoint_id, deterministic=True)
        # A read-only open does not touch the file, so the header is read once here:
        # a file that is not a database has to fail at the open, not at the first query.
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        # foreign_keys is a no-op inside a transaction, so it is set before any BEGIN.
        conn.execute("PRAGMA foreign_keys=ON")
        if expected is not None:
            _check_startup(conn, path, *expected)
        if not read_only:
            conn.execute(f"PRAGMA cache_size=-{_PAGE_CACHE_KIB}")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            # Keep automatic checkpoints, but amortise their disk sync across
            # 32 MiB of WAL rather than every small result batch.
            page_size = int(conn.execute("PRAGMA page_size").fetchone()[0])
            checkpoint_pages = max(1, _WAL_CHECKPOINT_BYTES // page_size)
            conn.execute(f"PRAGMA wal_autocheckpoint={checkpoint_pages}")
            from proxy_workbench.base import vault as os_vault
            os_vault.restrict_path(path, 0o600)
            for suffix in ('-wal', '-shm'):
                os_vault.restrict_path(path.with_name(path.name + suffix), 0o600)
    except (DbError, OSError, sqlite3.Error):
        # A file that is not a database fails right here; the handle must not leak.
        conn.close()
        raise
    return conn


def read_header(conn):
    """``user_version`` and ``application_id``, straight from the file header."""
    return (int(conn.execute("PRAGMA user_version").fetchone()[0]),
            int(conn.execute("PRAGMA application_id").fetchone()[0]))


def _idle_stamp(path):
    # Even a mode=ro connection can create -wal and -shm beside a closed
    # WAL database. Only trust a sidecar-free read while the file is stable.
    path = path.resolve(strict=True)
    for suffix in ("-wal", "-journal", "-shm"):
        try:
            Path(str(path) + suffix).lstat()
        except FileNotFoundError:
            continue
        return None
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def probe(path):
    """Read the version of a database without writing anything into it."""
    path = _source_database(path)
    if not path.is_file() or path.stat().st_size == 0:
        return 0, 0
    stamp = _idle_stamp(path)
    if stamp is not None:
        try:
            header = _probe(path, immutable=True)
        except DbCorruptError:
            if _idle_stamp(path) == stamp:
                raise
        else:
            if _idle_stamp(path) == stamp:
                return header
    return _probe(path)


def _probe(path, *, immutable=False):
    uri = path.absolute().as_uri() + "?mode=ro" + ("&immutable=1" if immutable else "")
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as conn:
        try:
            conn.execute("BEGIN")
            conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
            return read_header(conn)
        except sqlite3.DatabaseError as exc:
            raise DbCorruptError(E_DB_CORRUPT, str(exc), path=path) from exc


def current_version(path):
    return probe(path)[0]
