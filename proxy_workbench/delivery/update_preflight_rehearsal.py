"""Rehearse only this build's database opener on a private, disposable restore."""
from __future__ import annotations

from contextlib import closing
import errno
from itertools import zip_longest
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile

from proxy_workbench.base.storage import db
from . import update_preflight as check
from proxy_workbench.workspace import transfer
from .update_preflight import Refusal


def require_passive_schema(conn):
    """Reject active schema objects before integrity checks, scans or writable opens."""
    conn.execute('PRAGMA trusted_schema=OFF')
    # Ordinary tables and indexes have storage. Views, triggers and virtual
    # tables do not. Inspect the catalog before asking SQLite about columns.
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type NOT IN ('table','index') "
                    "OR rootpage IS NULL OR rootpage < 1 LIMIT 1").fetchone():
        raise Refusal('unsupported_rehearsal_schema')
    scope_ddl = db.SCOPE_EXCLUSION_DDL[0].replace(' IF NOT EXISTS', '')
    for table, sql in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
        # The only CHECK used by the local migrations is a column comparison.
        if not sql or (re.search(r'\bCHECK\b', sql, re.I) and sql != scope_ddl):
            raise Refusal('unsupported_rehearsal_schema')
        for field in conn.execute(f'PRAGMA table_xinfo({db._ident(table)})'):
            default, hidden = field[4], field[6]
            if hidden or (default is not None and not re.fullmatch(r"-?\d+(?:\.\d+)?|'[^']*'|NULL", default, re.I)):
                raise Refusal('unsupported_rehearsal_schema')
        for index in conn.execute(f'PRAGMA index_list({db._ident(table)})'):
            if index[4] or any(row[1] == -2 for row in conn.execute(f'PRAGMA index_info({db._ident(index[1])})')):
                raise Refusal('unsupported_rehearsal_schema')


def _check_current(conn):
    db.assert_current(conn)
    if (db.read_header(conn)[1] != db.APPLICATION_ID
            or conn.execute('PRAGMA integrity_check(1)').fetchone()[0] != 'ok'
            or conn.execute('PRAGMA foreign_key_check').fetchone() is not None):
        raise Refusal('database_not_verified')
    _check_contract(conn, db.SCHEMA_VERSION)


def _check_contract(conn, version):
    # A user_version stamp alone can hide a missing table or column. Derive
    # the contract in a new empty database, allowing optional application columns.
    with closing(sqlite3.connect(':memory:', isolation_level=None)) as reference:
        reference.row_factory = sqlite3.Row
        context = db._MigrationContext(now=0)
        for migration in db.MIGRATIONS[:version + 1]:
            migration.apply(reference, context)
        for table in db.tables(reference):
            if (not set(db.columns(reference, table)) <= set(db.columns(conn, table))
                    or db.primary_key(reference, table) != db.primary_key(conn, table)):
                raise Refusal('incomplete_rehearsal_schema')


def _preserved(before, after, migrated):
    """Stream existing values in B-tree order, allowing additive migrations."""
    tables = set(db.tables(before))
    if migrated:
        tables.discard('schema_migrations')
    if not tables <= set(db.tables(after)):
        raise Refusal('rehearsal_data_changed')
    rows = 0
    for table in tables:
        fields = db.columns(before, table)
        if not set(fields) <= set(db.columns(after, table)):
            raise Refusal('rehearsal_data_changed')
        columns = ', '.join(map(db._ident, fields))
        sql = f'SELECT {columns} FROM {db._ident(table)} NOT INDEXED'
        for old, new in zip_longest(before.execute(sql), after.execute(sql)):
            if new is None or old != tuple(new):
                raise Refusal('rehearsal_data_changed')
            rows += 1
    return {'tables_checked': len(tables), 'rows_checked': rows}


def _open_copy(directory, files, schema):
    path = directory / db.DB_FILENAME
    created = {}
    for name, raw in files.items():
        transfer._write_exclusive(None, directory, name, raw, created)

    conn, report = db.open_db(path, create=False, app_version=check.PRODUCT_VERSION)
    with closing(conn):
        expected = 'current' if schema == db.SCHEMA_VERSION else 'migrated'
        if report.previous_version != schema or report.status != expected:
            raise Refusal('rehearsal_open_failed')

    # Verify what remains on disk after the writer and its WAL have closed.
    with closing(db.connect(path, read_only=True)) as after, closing(sqlite3.connect(':memory:')) as before:
        after.execute('PRAGMA trusted_schema=OFF')
        _check_current(after)
        before.deserialize(files[db.DB_FILENAME])
        before.execute('PRAGMA trusted_schema=OFF')
        counts = _preserved(before, after, report.changed)
    for name, raw in files.items():
        if name != db.DB_FILENAME and transfer._read_regular_file(directory / name, len(raw))[0] != raw:
            raise Refusal('rehearsal_data_changed')
    return dict(counts, database_status=report.status, target_data_schema=db.SCHEMA_VERSION,
                settings_checked=len(files) - 1, ready=True)


def rehearse_open(files, schema):
    # Old rebuilds deliberately replace or merge measurements. Do not
    # certify these transitions with an additive row preservation check.
    if any(schema < version <= db.SCHEMA_VERSION for version in db.DESTRUCTIVE_MIGRATIONS):
        raise Refusal('unsupported_rehearsal_schema')
    try:
        root = transfer._local_path(tempfile.gettempdir())
        # Include the opener's backup, WAL and schema workspace.
        required = sum(map(len, files.values())) + 2 * len(files[db.DB_FILENAME]) + 1024 * 1024
        if shutil.disk_usage(root).free < required:
            raise Refusal('insufficient_rehearsal_space')
        with tempfile.TemporaryDirectory(prefix='.pwb-rehearsal-', dir=root) as scratch:
            return _open_copy(Path(scratch), files, schema)
    except (db.DbError, sqlite3.Error, OSError, RuntimeError) as exc:
        cause = exc.__cause__ or exc
        if (getattr(cause, 'errno', None) == errno.ENOSPC
                or getattr(cause, 'sqlite_errorcode', None) == sqlite3.SQLITE_FULL
                or isinstance(exc, db.DbError) and exc.message.startswith('not enough disk space')):
            raise Refusal('insufficient_rehearsal_space') from None
        raise Refusal('rehearsal_open_failed') from None
