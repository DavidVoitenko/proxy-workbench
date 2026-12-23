"""Storage estimation and standalone offline compaction for stopped Workbench copies."""
from __future__ import annotations

import errno
import os
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager, ExitStack
from pathlib import Path

from proxy_workbench.base.storage import backup_guard, db
from . import orphan_evidence

HISTORY_GROUPS = {
    'measurement': ('observations', 'results'),
    'source': ('source_generation', 'source_generation_entry', 'source_observation'),
    'job': ('job', 'job_item', 'job_event', 'checkpoint'),
    'other_history': ('audit_log', 'export_artifact', 'import_batch', 'schedule_run'),
}
HISTORY_TABLES = tuple(table for group in HISTORY_GROUPS.values() for table in group)
_WORKBENCH_TABLES = frozenset((
    *HISTORY_TABLES, 'schema_migrations', 'candidates', 'candidate_seen', 'candidate_meta',
    'profiles', 'endpoints', 'collections', 'membership', 'accesses', 'pools', 'pool_member',
    'schedules', 'api_keys', 'source_state', 'source_identity', 'source_feed',
    'membership_source', 'candidate_scope_exclusion',
))

SUPPORTED_VERSIONS = (20, 21)
_GEO_COLUMNS = {
    'endpoints': ('hosting_basis',),
    'observations': ('exit_ip', 'exit_country', 'exit_country_source', 'exit_country_at'),
    'pools': ('quota_basis',),
}
_ARCHIVE_COLUMNS = {
    'membership': ('collection_id', 'endpoint_id', 'added_at', 'origin'),
    'endpoints': (
        'id',
        'canonical',
        'host',
        'port',
        'scheme',
        'ip_version',
        'country',
        'country_source',
        'country_at',
        'asn',
        'provider',
        'hosting',
        'cidr',
        'first_seen_at',
        'last_seen_at',
    ),
    'observations': (
        'id',
        'job_id',
        'endpoint_id',
        'access_id',
        'access_revision',
        'profile_id',
        'profile_revision',
        'started_at',
        'finished_at',
        'verdict',
        'error_code',
        'error_stage',
    ),
    'results': (
        'profile',
        'proxy',
        'payload',
        'observation_id',
        'endpoint_id',
        'access_id',
        'access_revision',
        'profile_id',
        'profile_revision',
        'checked_at',
        'valid_until',
        'error_code',
        'error_stage',
        'job_id',
    ),
    'membership_source': ('collection_id', 'endpoint_id', 'source_id', 'origin', 'added_at', 'last_seen_at'),
    'source_generation_entry': ('generation_id', 'endpoint_id', 'metadata_json'),
    'job_item': ('job_id', 'item_id', 'endpoint_id', 'access_id', 'access_revision', 'state', 'observation_id', 'error_code'),
    'candidates': ('proxy', 'endpoint_id'),
    'candidate_seen': ('proxy', 'source', 'endpoint_id'),
    'candidate_meta': ('proxy', 'country', 'source'),
}

_SIDECARS = ('-wal', '-shm', '-journal')


def archive_columns(table, version):
    return _ARCHIVE_COLUMNS[table] + (_GEO_COLUMNS.get(table, ()) if version == 21 else ())


def supported_schema(conn):
    version, app_id = db.read_header(conn)
    if version not in SUPPORTED_VERSIONS or app_id != db.APPLICATION_ID:
        return False
    # A changed version stamp must never make a v21 file look like a v20
    # archive or allow generated columns in place of stored measurements.
    for table, names in _GEO_COLUMNS.items():
        fields = [tuple(row[1:]) for row in conn.execute(f'PRAGMA table_xinfo({table})')]
        if version == 20:
            if any(field[0] in names for field in fields):
                return False
        elif fields[-len(names):] != [
            (name, 'REAL' if name == 'exit_country_at' else 'TEXT', 0, None, 0, 0) for name in names
        ]:
            return False
    return True


def validate_source(conn, *, error_cls):
    """A version stamp alone does not establish a usable Workbench database."""
    if not supported_schema(conn) or not _WORKBENCH_TABLES.issubset(db.tables(conn)):
        raise error_cls('A complete Workbench schema v20 or v21 database is required.')
    check = conn.execute('PRAGMA integrity_check')
    first = check.fetchone()
    if not first or first[0] != 'ok' or check.fetchone() is not None:
        raise error_cls('The source database failed its integrity check.')
    # Some SQLite builds skip CHECK constraints on read-only connections.
    # Verify the exclusion invariant without opening a writable source.
    if conn.execute('SELECT 1 FROM candidate_scope_exclusion WHERE exclusive = shared LIMIT 1').fetchone():
        raise error_cls('The source database failed its integrity check.')
    if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise error_cls('The source database failed its foreign key check.')


def _cell_bytes_sql(column):
    return (
        f"CASE typeof({column}) WHEN 'null' THEN 0 WHEN 'integer' THEN 8 "
        f"WHEN 'real' THEN 8 ELSE length(CAST({column} AS BLOB)) END"
    )


def _row_bytes_sql(columns):
    return ' + '.join(_cell_bytes_sql(col) for col in columns)


def _dbstat_by_table(conn):
    try:
        rows = conn.execute(
            """SELECT coalesce(m.tbl_name, d.name) AS tbl,
                      coalesce(sum(d.pgsize), 0),
                      coalesce(sum(d.unused), 0)
               FROM dbstat d
               LEFT JOIN sqlite_master m ON m.name = d.name
               GROUP BY tbl"""
        ).fetchall()
    except sqlite3.Error:
        return False, {}
    return True, {str(tbl): (int(pgsize), int(unused)) for tbl, pgsize, unused in rows}


def _archive_storage(conn):
    other_archived_collections = int(
        conn.execute(
            'SELECT count(*) FROM collections WHERE archived_at IS NOT NULL AND id <> ?',
            (orphan_evidence.ARCHIVE,),
        ).fetchone()[0]
    )
    other_archived_membership_rows = int(
        conn.execute(
            """SELECT count(*) FROM membership
               WHERE collection_id IN (SELECT id FROM collections WHERE archived_at IS NOT NULL AND id <> ?)""",
            (orphan_evidence.ARCHIVE,),
        ).fetchone()[0]
    )
    membership_expr = _row_bytes_sql(_ARCHIVE_COLUMNS['membership'])
    archived_endpoints, membership_payload_bytes = conn.execute(
        f'SELECT count(*), coalesce(sum({membership_expr}), 0) FROM membership WHERE collection_id = ?',
        (orphan_evidence.ARCHIVE,),
    ).fetchone()
    archived_endpoints = int(archived_endpoints)
    membership_payload_bytes = int(membership_payload_bytes)

    zero_keys = ('endpoints', 'observations', 'results', 'membership_source', 'source_generation_entry', 'job_item', 'legacy')
    if archived_endpoints == 0:
        return {
            'archived_endpoints': 0,
            'membership_payload_bytes': 0,
            'other_archived_collections': other_archived_collections,
            'other_archived_membership_rows': other_archived_membership_rows,
            'retained_rows': dict.fromkeys(zero_keys, 0),
            'retained_payload_bytes': dict.fromkeys((*zero_keys, 'total'), 0),
        }

    cte = """WITH archived(id, canonical) AS (
        SELECT m.endpoint_id, e.canonical
        FROM membership m
        LEFT JOIN endpoints e ON e.id = m.endpoint_id
        WHERE m.collection_id = :archive
    )"""
    params = {'archive': orphan_evidence.ARCHIVE}
    queries = {
        'endpoints': (
            'endpoints',
            'id IN (SELECT id FROM archived)',
        ),
        'observations': (
            'observations',
            'endpoint_id IN (SELECT id FROM archived)',
        ),
        'results': (
            'results',
            'endpoint_id IN (SELECT id FROM archived) OR proxy IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL)',
        ),
        'membership_source': (
            'membership_source',
            'endpoint_id IN (SELECT id FROM archived) OR endpoint_id IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL)',
        ),
        'source_generation_entry': (
            'source_generation_entry',
            'endpoint_id IN (SELECT id FROM archived) OR endpoint_id IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL)',
        ),
        'job_item': (
            'job_item',
            'endpoint_id IN (SELECT id FROM archived) OR endpoint_id IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL) '
            'OR item_id IN (SELECT id FROM archived)',
        ),
    }

    version = db.read_header(conn)[0]
    retained_rows = {}
    retained_payload_bytes = {}
    for key, (table, where) in queries.items():
        expr = _row_bytes_sql(archive_columns(table, version))
        count, nbytes = conn.execute(
            f'{cte} SELECT count(*), coalesce(sum({expr}), 0) FROM {table} WHERE {where}',
            params,
        ).fetchone()
        retained_rows[key] = int(count)
        retained_payload_bytes[key] = int(nbytes)

    legacy_queries = (
        ('candidates', 'proxy IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL) OR endpoint_id IN (SELECT id FROM archived)'),
        ('candidate_seen', 'proxy IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL) OR endpoint_id IN (SELECT id FROM archived)'),
        ('candidate_meta', 'proxy IN (SELECT canonical FROM archived WHERE canonical IS NOT NULL)'),
    )
    legacy_rows = 0
    legacy_bytes = 0
    for table, where in legacy_queries:
        expr = _row_bytes_sql(_ARCHIVE_COLUMNS[table])
        count, nbytes = conn.execute(
            f'{cte} SELECT count(*), coalesce(sum({expr}), 0) FROM {table} WHERE {where}',
            params,
        ).fetchone()
        legacy_rows += int(count)
        legacy_bytes += int(nbytes)
    retained_rows['legacy'] = legacy_rows
    retained_payload_bytes['legacy'] = legacy_bytes
    retained_payload_bytes['total'] = sum(retained_payload_bytes.values())

    return {
        'archived_endpoints': archived_endpoints,
        'membership_payload_bytes': membership_payload_bytes,
        'other_archived_collections': other_archived_collections,
        'other_archived_membership_rows': other_archived_membership_rows,
        'retained_rows': retained_rows,
        'retained_payload_bytes': retained_payload_bytes,
    }


def storage_estimate(conn, db_path):
    """Measure real file size, freelist pages, history tables, and retained archive payload."""
    database_bytes = Path(db_path).stat().st_size
    page_size = int(conn.execute('PRAGMA page_size').fetchone()[0])
    page_count = int(conn.execute('PRAGMA page_count').fetchone()[0])
    freelist_pages = int(conn.execute('PRAGMA freelist_count').fetchone()[0])
    allocated_bytes = page_count * page_size
    freelist_bytes = freelist_pages * page_size
    live_bytes = max(0, allocated_bytes - freelist_bytes)

    dbstat_available, by_table = _dbstat_by_table(conn)
    unused_page_bytes = sum(unused for _, unused in by_table.values()) if dbstat_available else None

    tables = {}
    for table in HISTORY_TABLES:
        rows = int(conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0])
        if dbstat_available:
            pgsize, unused = by_table.get(table, (0, 0))
            tables[table] = {'rows': rows, 'bytes': pgsize, 'unused_bytes': unused}
        else:
            tables[table] = {'rows': rows, 'bytes': None, 'unused_bytes': None}

    history = {'tables': tables}
    if dbstat_available:
        total = 0
        for group_name, group_tables in HISTORY_GROUPS.items():
            group_bytes = sum(tables[name]['bytes'] for name in group_tables)
            history[f'{group_name}_bytes'] = group_bytes
            total += group_bytes
        history['total_bytes'] = total
    else:
        for group_name in HISTORY_GROUPS:
            history[f'{group_name}_bytes'] = None
        history['total_bytes'] = None

    return {
        'database_bytes': database_bytes,
        'page_size': page_size,
        'page_count': page_count,
        'allocated_bytes': allocated_bytes,
        'freelist_pages': freelist_pages,
        'freelist_bytes': freelist_bytes,
        'live_bytes': live_bytes,
        'dbstat_available': dbstat_available,
        'unused_page_bytes': unused_page_bytes,
        'reclaims_occupied_history': False,
        'history': history,
        'archive': _archive_storage(conn),
    }


def has_unsupported_structure(conn):
    """Reject triggers and virtual tables before any read-only VACUUM INTO."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' LIMIT 1").fetchone():
        return True
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND lower(coalesce(sql, '')) LIKE 'create virtual table%' LIMIT 1"
    ).fetchone():
        return True
    return False


def has_plaintext_credentials(conn):
    """Check both stored tables and accesses.secret_ref for plaintext secrets."""
    try:
        if backup_guard.database_contains_credentials(conn):
            return True
    except RecursionError:
        return True
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accesses'").fetchone():
        for (ref,) in conn.execute("SELECT secret_ref FROM accesses WHERE secret_ref IS NOT NULL AND secret_ref != ''"):
            if db._looks_like_credential(ref):
                return True
    return False


def compact_blockers(conn, db_path, storage):
    """Return ordered reasons why offline compaction cannot proceed."""
    blockers = []
    if sqlite3.sqlite_version_info < (3, 27):
        blockers.append('sqlite_version_unsupported')
    if storage['freelist_pages'] <= 0:
        blockers.append('no_free_pages')
    if Path(db_path).stat().st_nlink != 1:
        blockers.append('hardlinked_database')
    if has_unsupported_structure(conn):
        blockers.append('unsupported_database_structure')
    if has_plaintext_credentials(conn):
        blockers.append('plaintext_credentials_present')
    return blockers


def plan_fingerprint(storage):
    """Bind the confirmation token to the exact observed database dimensions."""
    return [
        storage['page_size'],
        storage['page_count'],
        storage['freelist_pages'],
        storage['database_bytes'],
    ]


def validate_target(data, destination, *, error_cls, parent_info=None):
    """Validate that destination is a new local file path outside the source data directory."""
    if not isinstance(destination, (str, Path)):
        raise error_cls('Compaction target must be a new local SQLite file path.')
    raw = str(destination)
    if (
        not raw.strip()
        or not raw.isprintable()
        or raw.startswith(('//', '\\\\'))
        or raw.endswith(('/', '\\'))
        or raw == ':memory:'
        or raw.lower().startswith('file:')
        or '://' in raw
    ):
        raise error_cls('Compaction target must be a new local SQLite file path.')
    if backup_guard.contains_credential(raw):
        raise error_cls('Compaction target path must not contain credentials.')
    if Path(raw).name in ('', '.', '..'):
        raise error_cls('Compaction target must be a new local SQLite file path.')
    target = Path(raw).absolute()
    if target.name in ('', '.', '..') or target.name.rstrip(' .').casefold().endswith(_SIDECARS):
        raise error_cls('Compaction target must be a new local SQLite file path.')
    parent = target.parent
    if not parent.exists() or not parent.is_dir() or parent.is_symlink():
        raise error_cls('Compaction target parent directory must exist and must not be a symbolic link.')
    if parent_info is not None and not os.path.samestat(parent_info, parent.stat()):
        raise error_cls('Compaction target directory changed.')
    data_resolved = data.resolve()
    parent_resolved = parent.resolve()
    if parent_resolved == data_resolved or data_resolved in parent_resolved.parents:
        raise error_cls('Compaction target must be outside the source data directory.')
    if os.path.lexists(target):
        raise error_cls('Compaction target already exists.')
    for suffix in _SIDECARS:
        if os.path.lexists(str(target) + suffix):
            raise error_cls('Compaction target sidecar already exists.')
    return target


def _read_file_header(path):
    with path.open('rb') as handle:
        return handle.read(100)


def _is_space_error(exc):
    if isinstance(exc, OSError):
        return exc.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', -1))
    if isinstance(exc, sqlite3.Error):
        code = getattr(exc, 'sqlite_errorcode', None)
        if code == getattr(sqlite3, 'SQLITE_FULL', 13):
            return True
        text = str(exc).lower()
        return 'disk is full' in text or 'database or disk is full' in text
    return False


def _vacuum_into(conn, staged):
    # VACUUM INTO writes only to the staged file while reading an immutable source.
    conn.execute('PRAGMA query_only = OFF')
    try:
        conn.execute('VACUUM INTO ?', (str(staged),))
    finally:
        conn.execute('PRAGMA query_only = ON')


@contextmanager
def _stage(parent, parent_info, error_cls):
    """Clean only our private staging directory, even if its parent is renamed."""
    with ExitStack() as stack:
        parent_fd = None
        if shutil.rmtree.avoids_symlink_attacks and os.stat in os.supports_dir_fd:
            parent_fd = os.open(parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0))
            stack.callback(os.close, parent_fd)
            if not os.path.samestat(parent_info, os.fstat(parent_fd)):
                raise error_cls('Compaction target directory changed.')
        folder = Path(tempfile.mkdtemp(prefix='.pwb-compact-', dir=parent))
        name = folder.name if parent_fd is not None else folder
        original = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not stat.S_ISDIR(original.st_mode):
            raise error_cls('Compaction staging directory changed.')
        try:
            yield folder / 'compacted.sqlite3'
        finally:
            # A replacement at the old location belongs to somebody else.
            if os.path.samestat(original, os.stat(name, dir_fd=parent_fd, follow_symlinks=False)):
                shutil.rmtree(name, dir_fd=parent_fd)


def _publish_new(staged, target, *, error_cls):
    # A rename after a separate existence check can replace another writer's
    # file. The hard link is the only supported no-clobber publication.
    try:
        os.link(staged, target)
    except FileExistsError:
        raise error_cls('Compaction target already exists.') from None
    except (AttributeError, NotImplementedError):
        raise error_cls('Compaction requires hard link support in the destination directory.') from None


def compact_database(
    data,
    source_path,
    target,
    *,
    before,
    snapshot_fn,
    guard_locks_fn,
    busy_message,
    error_cls,
    parent_info,
    expected_plan=None,
):
    """Write a verified compacted copy of a stopped database to a new standalone file."""
    if sqlite3.sqlite_version_info < (3, 27):
        raise error_cls('SQLite 3.27 or newer is required for standalone compaction.')
    if source_path.stat().st_nlink != 1:
        raise error_cls('Use an independent database copy.')

    with ExitStack() as stack:
        guard_locks_fn(data, stack)
        if snapshot_fn(data) != before:
            raise error_cls(busy_message)
        header_before = _read_file_header(source_path)
        conn = stack.enter_context(
            closing(
                sqlite3.connect(
                    source_path.as_uri() + '?mode=ro&immutable=1',
                    uri=True,
                    timeout=0,
                    isolation_level=None,
                )
            )
        )
        conn.execute('PRAGMA query_only = ON')
        conn.execute('PRAGMA trusted_schema = OFF')
        validate_source(conn, error_cls=error_cls)
        if has_unsupported_structure(conn):
            raise error_cls('Unsupported database structure.')
        if has_plaintext_credentials(conn):
            raise error_cls('Plaintext credentials detected; migrate secrets before compacting.')

        before_bytes = source_path.stat().st_size
        before_page_size = int(conn.execute('PRAGMA page_size').fetchone()[0])
        before_page_count = int(conn.execute('PRAGMA page_count').fetchone()[0])
        before_freelist_pages = int(conn.execute('PRAGMA freelist_count').fetchone()[0])
        if expected_plan is not None and [
            before_page_size,
            before_page_count,
            before_freelist_pages,
            before_bytes,
        ] != expected_plan:
            raise error_cls('No matching preview. Inspect the offline copy again.')
        if before_freelist_pages <= 0:
            raise error_cls('No free pages available to reclaim.')

        required = (max(0, before_page_count - before_freelist_pages) + 4) * before_page_size
        try:
            available = shutil.disk_usage(target.parent).free
        except OSError:
            raise error_cls('Cannot check free disk space in the destination directory.') from None
        if available < required:
            raise error_cls('Not enough free disk space in the destination directory.')

        validate_target(data, target, error_cls=error_cls, parent_info=parent_info)
        with _stage(target.parent, parent_info, error_cls) as staged:
            try:
                _vacuum_into(conn, staged)
            except (OSError, sqlite3.Error) as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to finish compaction.') from None
                raise error_cls('Database compaction failed.') from None

            if snapshot_fn(data) != before or _read_file_header(source_path) != header_before:
                raise error_cls(busy_message)
            validate_target(data, target, error_cls=error_cls, parent_info=parent_info)

            try:
                with closing(
                    sqlite3.connect(
                        staged.as_uri() + '?mode=ro&immutable=1',
                        uri=True,
                        timeout=0,
                        isolation_level=None,
                    )
                ) as copy:
                    copy.execute('PRAGMA query_only = ON')
                    copy.execute('PRAGMA trusted_schema = OFF')
                    if db.read_header(copy) != db.read_header(conn) or has_unsupported_structure(copy):
                        raise error_cls('Compacted database failed verification.')
                    if (not db._matching_snapshot(conn, copy)
                            or copy.execute('PRAGMA foreign_key_check').fetchone() is not None):
                        raise error_cls('Compacted database failed verification.')
                    after_page_size = int(copy.execute('PRAGMA page_size').fetchone()[0])
                    after_page_count = int(copy.execute('PRAGMA page_count').fetchone()[0])
                    after_freelist_pages = int(copy.execute('PRAGMA freelist_count').fetchone()[0])
            except sqlite3.Error:
                raise error_cls('Compacted database failed verification.') from None

            if after_freelist_pages != 0:
                raise error_cls('Compacted database failed verification.')

            after_bytes = staged.stat().st_size
            output_sha256 = db.sha256_file(staged)
            os.chmod(staged, 0o600)

            if snapshot_fn(data) != before or _read_file_header(source_path) != header_before:
                raise error_cls(busy_message)

            validate_target(data, target, error_cls=error_cls, parent_info=parent_info)
            try:
                _publish_new(staged, target, error_cls=error_cls)
            except error_cls:
                raise
            except OSError as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to finish compaction.') from None
                raise error_cls('Cannot publish compacted database file.') from None

    return {
        'mode': 'compact',
        'deleted': 0,
        'verified': True,
        'reclaims_occupied_history': False,
        'database_bytes_before': before_bytes,
        'database_bytes_after': after_bytes,
        'reclaimed_bytes': max(0, before_bytes - after_bytes),
        'page_size_before': before_page_size,
        'page_size_after': after_page_size,
        'page_count_before': before_page_count,
        'page_count_after': after_page_count,
        'freelist_pages_before': before_freelist_pages,
        'freelist_pages_after': after_freelist_pages,
        'freelist_bytes_before': before_freelist_pages * before_page_size,
        'freelist_bytes_after': after_freelist_pages * after_page_size,
        'output_sha256': output_sha256,
    }
