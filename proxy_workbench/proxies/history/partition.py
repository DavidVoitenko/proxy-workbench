"""Offline, lossless partitioning of aged public observations into a cold archive and full restore."""
from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from itertools import chain, groupby, zip_longest
from pathlib import Path

from proxy_workbench.base.storage import backup_guard, db
from proxy_workbench.base import local_files as corporate_bundle
from . import compression as history_compression, orphan_compact, orphan_evidence
from ..checks import engine as proxytool
from ..results import quality
from proxy_workbench.base.paths import regular_file

DAY = orphan_evidence.DAY
MIN_RETENTION_DAYS = 90
RETENTION_DAYS = 90
FORMAT = 'pwb-history-partition-v1'
COLD_SCHEMA_VERSION = 1
JOB_FORMAT = 'pwb-history-partition-v2'
JOB_COLD_VERSION = 2
COLD_APPLICATION_ID = 0x50574248  # "PWBH"
COLD_DB_FILENAME = 'history-cold.sqlite3'
COMPRESSED_COLD = COLD_DB_FILENAME + '.gz'
MANIFEST_FILENAME = 'partition-manifest.json'
MANIFEST_MAX_BYTES = 8 * 1024 * 1024
JSON_FIELD_MAX_BYTES = 16 * 1024 * 1024
TERMINAL_JOB_STATES = frozenset({'succeeded', 'partial', 'failed', 'cancelled', 'timed_out'})
_DELETE_BATCH = 500
_INSERT_BATCH = 500
_SIDECARS = ('-wal', '-shm', '-journal')
_COLD_TABLE_BASE = """CREATE TABLE cold_observations(
    source_rowid INTEGER PRIMARY KEY,
    id TEXT UNIQUE NOT NULL,
    job_id TEXT,
    endpoint_id TEXT NOT NULL,
    access_id TEXT NOT NULL,
    access_revision INTEGER NOT NULL,
    profile_id TEXT NOT NULL,
    profile_revision INTEGER NOT NULL,
    started_at REAL,
    finished_at REAL,
    verdict TEXT NOT NULL,
    error_code TEXT,
    error_stage TEXT"""
_COLD_INDEX_DDL = 'CREATE INDEX cold_observations_endpoint_started ON cold_observations(endpoint_id, started_at DESC)'
_COLD_META_DDL = 'CREATE TABLE cold_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID'


def _cold_table_ddl(version):
    extra = ''
    if version == 21:
        extra = """,
    exit_ip TEXT,
    exit_country TEXT,
    exit_country_source TEXT,
    exit_country_at REAL"""
    return _COLD_TABLE_BASE + extra + '\n)'


def _validate_retention_days(retention_days):
    if type(retention_days) is not int or retention_days < MIN_RETENTION_DAYS:
        raise ValueError(f'retention_days must be an integer >= {MIN_RETENTION_DAYS}')
    return retention_days


def _is_finite_ts(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _encode_cell(value):
    if value is None:
        return b'N'
    if type(value) is int:
        return b'I' + str(value).encode('ascii') + b';'
    if type(value) is float:
        if math.isnan(value):
            return b'FN;'
        return b'F' + value.hex().encode('ascii') + b';'
    if type(value) is str:
        raw = value.encode('utf-8')
        return b'S' + str(len(raw)).encode('ascii') + b':' + raw
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        return b'B' + str(len(raw)).encode('ascii') + b':' + raw
    raise TypeError(f'Unsupported SQLite value type: {type(value)!r}')


def _cells_equal(left, right):
    if len(left) != len(right):
        return False
    for a, b in zip(left, right):
        if type(a) is not type(b):
            if not (isinstance(a, (bytes, bytearray, memoryview)) and isinstance(b, (bytes, bytearray, memoryview))):
                return False
            if bytes(a) != bytes(b):
                return False
            continue
        if type(a) is float and math.isnan(a) and math.isnan(b):
            continue
        if a != b:
            return False
    return True


def _hash_row(hasher, row):
    hasher.update(b'R' + str(len(row)).encode('ascii') + b':')
    for cell in row:
        hasher.update(_encode_cell(cell))


def _table_projection(conn, table):
    quoted = '"' + table.replace('"', '""') + '"'
    fields = {row[1].lower() for row in conn.execute(f'PRAGMA table_info({quoted})')}
    rowid = next((key for key in ('_rowid_', 'rowid', 'oid') if key not in fields), None)
    projection = '*'
    if rowid:
        try:
            conn.execute(f'SELECT {rowid} FROM {quoted} LIMIT 0')
        except sqlite3.OperationalError as exc:
            if 'no such column' not in str(exc):
                raise
        else:
            projection = f'{rowid}, *'
    return quoted, projection


def _full_snapshot_digest(conn):
    hasher = hashlib.sha256()
    header = db.read_header(conn)
    _hash_row(hasher, header)
    for row in conn.execute('SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name'):
        _hash_row(hasher, tuple(row))
    if db._table_exists(conn, 'sqlite_sequence'):
        hasher.update(b'SEQ')
        for row in conn.execute('SELECT name, seq FROM sqlite_sequence ORDER BY name'):
            _hash_row(hasher, tuple(row))
    for table in db.tables(conn):
        quoted, projection = _table_projection(conn, table)
        hasher.update(b'TBL' + _encode_cell(table))
        for row in conn.execute(f'SELECT {projection} FROM {quoted} NOT INDEXED'):
            _hash_row(hasher, tuple(row))
    return hasher.hexdigest()


def _observations_digest(conn, *, cold=False):
    hasher = hashlib.sha256()
    if cold:
        sql = 'SELECT * FROM cold_observations NOT INDEXED'
    else:
        sql = 'SELECT _rowid_, * FROM observations NOT INDEXED'
    count = 0
    min_rowid = None
    max_rowid = None
    for row in conn.execute(sql):
        tup = tuple(row)
        rid = tup[0]
        if count == 0:
            min_rowid = rid
        max_rowid = rid
        count += 1
        _hash_row(hasher, tup)
    return {
        'rows': count,
        'rowid_min': min_rowid,
        'rowid_max': max_rowid,
        'sha256': hasher.hexdigest(),
    }


def _tables_equal_except_observations(left, right, *, job_tables=()):
    if db.read_header(left) != db.read_header(right):
        return False
    left_master = [tuple(r) for r in left.execute('SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name')]
    right_master = [tuple(r) for r in right.execute('SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name')]
    if len(left_master) != len(right_master) or any(not _cells_equal(a, b) for a, b in zip(left_master, right_master)):
        return False
    left_seq = db._table_exists(left, 'sqlite_sequence')
    right_seq = db._table_exists(right, 'sqlite_sequence')
    if left_seq != right_seq:
        return False
    if left_seq:
        l_rows = [tuple(r) for r in left.execute('SELECT name, seq FROM sqlite_sequence ORDER BY name')]
        r_rows = [tuple(r) for r in right.execute('SELECT name, seq FROM sqlite_sequence ORDER BY name')]
        if len(l_rows) != len(r_rows) or any(not _cells_equal(a, b) for a, b in zip(l_rows, r_rows)):
            return False
    left_tables = db.tables(left)
    if left_tables != db.tables(right):
        return False
    for table in left_tables:
        if table == 'observations' or table in job_tables:
            continue
        quoted, projection = _table_projection(left, table)
        sql = f'SELECT {projection} FROM {quoted} NOT INDEXED'
        l_cur = left.execute(sql)
        r_cur = right.execute(sql)
        for a, b in zip_longest(l_cur, r_cur):
            if a is None or b is None or not _cells_equal(tuple(a), tuple(b)):
                return False
    return True


def _verify_disjoint_merge(source_conn, compact_conn, cold_conn, confirmed):
    """Stream-verify that compact.observations ⊔ cold.cold_observations == source.observations (exact rowids & types)."""
    src_cur = source_conn.execute('SELECT _rowid_, * FROM observations NOT INDEXED')
    cmp_cur = compact_conn.execute('SELECT _rowid_, * FROM observations NOT INDEXED')
    cld_cur = cold_conn.execute('SELECT * FROM cold_observations NOT INDEXED')
    cmp_row = cmp_cur.fetchone()
    cld_row = cld_cur.fetchone()
    kept_hash = hashlib.sha256()
    moved_hash = hashlib.sha256()
    total_hash = hashlib.sha256()
    kept_count = moved_count = 0
    kept_min = kept_max = moved_min = moved_max = None

    while True:
        src_row = src_cur.fetchone()
        if src_row is None:
            if cmp_row is not None or cld_row is not None:
                return None
            break
        src_tup = tuple(src_row)
        if cmp_row is not None and cld_row is not None and cmp_row[0] == cld_row[0]:
            return None
        if cmp_row is not None and (cld_row is None or cmp_row[0] < cld_row[0]):
            chosen = tuple(cmp_row)
            is_cold = False
            cmp_row = cmp_cur.fetchone()
        elif cld_row is not None:
            chosen = tuple(cld_row)
            is_cold = True
            cld_row = cld_cur.fetchone()
        else:
            return None
        if not _cells_equal(chosen, src_tup):
            return None
        _hash_row(total_hash, src_tup)
        rid = src_tup[0]
        if is_cold:
            if moved_count >= len(confirmed) or confirmed[moved_count] != (rid, chosen[1]):
                return None
            if moved_count == 0:
                moved_min = rid
            moved_max = rid
            moved_count += 1
            _hash_row(moved_hash, chosen)
        else:
            if kept_count == 0:
                kept_min = rid
            kept_max = rid
            kept_count += 1
            _hash_row(kept_hash, chosen)

    return {
        'total_rows': kept_count + moved_count,
        'total_digest_sha256': total_hash.hexdigest(),
        'kept_rows': kept_count,
        'kept_rowid_min': kept_min,
        'kept_rowid_max': kept_max,
        'kept_digest_sha256': kept_hash.hexdigest(),
        'moved_rows': moved_count,
        'moved_rowid_min': moved_min,
        'moved_rowid_max': moved_max,
        'moved_digest_sha256': moved_hash.hexdigest(),
    }


def _collect_json_observation_ids(raw, found):
    if raw is None or raw == '':
        return True
    if isinstance(raw, bytes):
        if len(raw) > JSON_FIELD_MAX_BYTES:
            return False
        try:
            raw = raw.decode('utf-8')
        except UnicodeDecodeError:
            return False
    elif isinstance(raw, str):
        if len(raw.encode('utf-8')) > JSON_FIELD_MAX_BYTES:
            return False
    else:
        return False
    try:
        parsed = json.loads(raw, object_pairs_hook=orphan_evidence.unique_fields)
    except (ValueError, RecursionError):
        return False

    stack = [(parsed, False)]
    while stack:
        node, linked = stack.pop()
        if isinstance(node, dict):
            for k, v in node.items():
                if linked:
                    found.add(k)
                stack.append((v, linked or 'observation' in k.lower()))
        elif isinstance(node, list):
            stack.extend((item, linked) for item in node)
        elif linked and isinstance(node, str) and node:
            found.add(node)
    return True


def _collect_json_refs(conn, sql, refs):
    for (raw,) in conn.execute(sql):
        if raw is None or raw == '':
            continue
        if isinstance(raw, bytes):
            if len(raw) > JSON_FIELD_MAX_BYTES:
                return False
            try:
                raw = raw.decode('utf-8')
            except UnicodeDecodeError:
                return False
        elif isinstance(raw, str):
            if len(raw.encode('utf-8')) > JSON_FIELD_MAX_BYTES:
                return False
        else:
            return False
        try:
            parsed = json.loads(raw, object_pairs_hook=orphan_evidence.unique_fields)
        except (ValueError, RecursionError):
            return False
        if not isinstance(parsed, list) or not all(isinstance(item, str) and item for item in parsed):
            return False
        refs.update(parsed)
    return True


def _validate_observation_verdict(raw_blob, *, canonical, endpoint_id, profile_id, profile_revision, started_at, job_id):
    if raw_blob is None:
        return False
    if isinstance(raw_blob, str):
        raw_bytes = raw_blob.encode('utf-8')
    elif isinstance(raw_blob, (bytes, bytearray, memoryview)):
        raw_bytes = bytes(raw_blob)
    else:
        return False
    if not raw_bytes or len(raw_bytes) > quality.VERDICT_LIMIT:
        return False
    try:
        text = raw_bytes.decode('utf-8')
    except UnicodeDecodeError:
        return False
    if backup_guard.contains_credential(text):
        return False
    try:
        payload = json.loads(text, object_pairs_hook=orphan_evidence.unique_fields)
    except (ValueError, RecursionError):
        return False
    if not isinstance(payload, dict) or backup_guard.contains_credential(payload):
        return False
    if payload.get('proxy') != canonical:
        return False
    if payload.get('endpoint_id') != endpoint_id:
        return False
    if payload.get('collection_id') != db.PUBLIC_COLLECTION_ID:
        return False
    if payload.get('access_id') != db.PUBLIC_ACCESS_ID:
        return False
    if type(payload.get('access_revision')) is not int or payload.get('access_revision') != 1:
        return False
    if payload.get('profile_id') != profile_id:
        return False
    if type(payload.get('profile_revision')) is not int or payload.get('profile_revision') != profile_revision or profile_revision <= 0:
        return False
    if type(payload.get('checked_at')) not in (int, float) or payload.get('checked_at') != started_at:
        return False
    if job_id is None:
        if payload.get('job_id') not in (None, ''):
            return False
    elif payload.get('job_id') != job_id:
        return False
    return True


def _superseded_public(conn, cutoff, now):
    """Require a current tracked result for every old public check identity on an endpoint."""
    from .job_selection import PUBLIC_CHECK_KINDS
    # Results and items carry the public consumer ID. Only observations
    # carry the endpoint's anonymous access ID used by the history key.
    current = set()
    for ep, access, rev, profile, version, canonical, stamp, job_id, verdict in conn.execute(
        """SELECT r.endpoint_id, o.access_id, o.access_revision, r.profile_id, r.profile_revision,
                  e.canonical, r.checked_at, r.job_id, o.verdict
           FROM results r JOIN endpoints e ON e.id=r.endpoint_id AND e.canonical=r.proxy
           JOIN observations o ON o.id=r.observation_id AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id
                AND o.profile_id=r.profile_id AND o.profile_revision=r.profile_revision
                AND o.started_at=r.checked_at AND o.verdict=r.payload
           JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=e.id AND a.access_revision=o.access_revision
                AND a.mode='none' AND a.secret_ref IS NULL
           JOIN job j ON j.id=r.job_id AND j.state='succeeded' AND j.kind IN (SELECT value FROM json_each(?))
                AND j.collection_id=?
                AND j.profile_id=r.profile_id AND j.profile_revision=r.profile_revision
           JOIN job_item i ON i.job_id=j.id AND i.item_id=e.id AND i.endpoint_id=e.id
                AND i.observation_id=o.id AND i.state='done' AND i.access_id=r.access_id
                AND i.access_revision=r.access_revision
           WHERE r.access_id=? AND r.access_revision=1
             AND r.checked_at BETWEEN ? AND ? AND o.finished_at BETWEEN o.started_at AND ?
             AND j.started_at<=o.started_at AND j.finished_at BETWEEN o.finished_at AND ?""",
        (json.dumps(PUBLIC_CHECK_KINDS), db.PUBLIC_COLLECTION_ID, db.PUBLIC_ACCESS_ID, cutoff, now, now, now),
    ):
        if _validate_observation_verdict(verdict, canonical=canonical, endpoint_id=ep, profile_id=profile,
                                         profile_revision=version, started_at=stamp, job_id=job_id):
            current.add((ep, access, rev, profile, version))
    missing = {row[0] for row in conn.execute(
        """SELECT DISTINCT endpoint_id, access_id, access_revision, profile_id, profile_revision
           FROM observations WHERE job_id IS NOT NULL AND started_at < ?""", (cutoff,)
    ) if tuple(row) not in current}
    return {key[0] for key in current} - missing


def _known_tables(conn):
    """Only our two exact policy journals may extend the partition whitelist."""
    tables = dict(conn.execute(
        "SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*'"
    ))
    if tables.keys() == orphan_compact._WORKBENCH_TABLES:
        return True
    from . import orphan_retention, orphan_weekly
    for journal in (orphan_weekly, orphan_retention):
        if tables.get(journal.TABLE) == journal._DDL:
            del tables[journal.TABLE]
    return tables.keys() == orphan_compact._WORKBENCH_TABLES


def evaluate(data, conn, db_path, now, *, marked, retention_days=RETENTION_DAYS, job_rows=None,
             include_superseded_checks=False):
    """Compute a fail-closed, quantitative partition plan for aged public archive history."""
    retention_days = _validate_retention_days(retention_days)
    cutoff = now - retention_days * DAY
    blockers = []

    if sqlite3.sqlite_version_info < (3, 27):
        blockers.append('sqlite_version_unsupported')
    if Path(db_path).stat().st_nlink != 1:
        blockers.append('hardlinked_database')

    structure_ok = not orphan_compact.has_unsupported_structure(conn)
    columns = orphan_compact.archive_columns('observations', db.read_header(conn)[0])
    if structure_ok and tuple(row[1] for row in conn.execute('PRAGMA table_xinfo(observations)')) != columns:
        structure_ok = False
    if structure_ok and not _known_tables(conn):
        structure_ok = False
    if structure_ok and (db._referrers(conn, 'observations') - {'results'}):
        structure_ok = False
    if structure_ok and orphan_compact.has_plaintext_credentials(conn):
        blockers.append('plaintext_credentials_present')
    if any((data / name).exists() for name in ('personal.sqlite3', 'personal.pwv', 'gui-scope-exclusions.json')):
        blockers.append('private_or_unverified_sidecar')
    if conn.execute(
        'SELECT 1 FROM job WHERE state IS NULL OR state NOT IN '
        "('succeeded','partial','failed','cancelled','timed_out') LIMIT 1"
    ).fetchone():
        blockers.append('unfinished_jobs')
    if not conn.execute(
        "SELECT 1 FROM collections WHERE id=? AND kind='public' AND archived_at IS NULL",
        (db.PUBLIC_COLLECTION_ID,),
    ).fetchone():
        blockers.append('public_base_unavailable')
    archive = conn.execute('SELECT name, kind, archived_at FROM collections WHERE id=?', (orphan_evidence.ARCHIVE,)).fetchone()
    if archive and (
        tuple(archive[:2]) != (orphan_evidence.NAME, 'private')
        or not _is_finite_ts(archive[2])
        or archive[2] > now
    ):
        blockers.append('archive_identity_unknown')

    if include_superseded_checks and job_rows is None:
        raise ValueError('Superseded checks require whole-job partitioning.')
    if not include_superseded_checks and (not archive or not conn.execute(
        'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1', (orphan_evidence.ARCHIVE,)
    ).fetchone()):
        # A normal preview with no archived members needs no history index.
        count = conn.execute('SELECT count(*) FROM observations').fetchone()[0]
        if not structure_ok:
            blockers.append('unsupported_database_structure')
        return {
            **({'eligible_jobs': 0, 'eligible_rechecks': 0} if job_rows is not None else {}),
            'retention_days': retention_days, 'cutoff_at': cutoff,
            'total_observations': count, 'eligible_observations': 0, 'eligible_endpoints': 0,
            'retained_observations': count, 'eligible_payload_bytes': 0,
            'eligible_rowid_min': None, 'eligible_rowid_max': None,
            'retained_reasons': {'not_archived_public': count} if count else {},
            'reclaims_occupied_history': True,
        }, [*blockers, 'no_eligible_history'], []

    obs_refs = {}  # obs_id -> reason (first recorded reason wins deterministically)

    def _add_obs_ref(obs_id, reason):
        if obs_id is not None and obs_id != '' and obs_id not in obs_refs:
            obs_refs[obs_id] = reason

    for (obs_id,) in conn.execute('SELECT observation_id FROM results WHERE observation_id IS NOT NULL'):
        _add_obs_ref(obs_id, 'referenced_by_result')
    for (obs_id,) in conn.execute('SELECT observation_id FROM job_item WHERE observation_id IS NOT NULL'):
        _add_obs_ref(obs_id, 'referenced_by_job_item')
    for (obj_id,) in conn.execute("SELECT object_id FROM audit_log WHERE object_id IS NOT NULL AND object_id != ''"):
        _add_obs_ref(obj_id, 'referenced_by_audit_log')

    for table, col, reason in (
        ('audit_log', 'scope_json', 'referenced_by_audit_log'),
        ('job', 'scope_json', 'referenced_by_job'),
        ('job_event', 'data_json', 'referenced_by_job_event'),
        ('checkpoint', 'state_json', 'referenced_by_checkpoint'),
        ('export_artifact', 'manifest_json', 'referenced_by_export_artifact'),
    ):
        found_ids = set()
        for (raw,) in conn.execute(f'SELECT {col} FROM {table} WHERE {col} IS NOT NULL AND {col} != ""'):
            if not _collect_json_observation_ids(raw, found_ids):
                structure_ok = False
                break
        for obs_id in sorted(found_ids):
            _add_obs_ref(obs_id, reason)

    bad_result_endpoints = set()
    for ep_id, acc_id, acc_rev, raw in conn.execute(
        'SELECT endpoint_id, access_id, access_revision, CAST(payload AS BLOB) FROM results'
    ):
        if acc_id != db.PUBLIC_ACCESS_ID or acc_rev != 1:
            bad_result_endpoints.add(ep_id)
        found_ids = set()
        if not _collect_json_observation_ids(raw, found_ids):
            structure_ok = False
            bad_result_endpoints.add(ep_id)
            continue
        try:
            parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=orphan_evidence.unique_fields)
        except (UnicodeDecodeError, ValueError, RecursionError):
            bad_result_endpoints.add(ep_id)
            continue
        if not isinstance(parsed, dict) or parsed.get('collection_id') != db.PUBLIC_COLLECTION_ID:
            bad_result_endpoints.add(ep_id)
        for obs_id in sorted(found_ids):
            _add_obs_ref(obs_id, 'referenced_by_result')

    if not structure_ok:
        blockers.append('unsupported_database_structure')

    jobs_by_id = {
        jid: (state, collection_id, finished_at)
        for jid, state, collection_id, finished_at in conn.execute(
            'SELECT id, state, collection_id, finished_at FROM job'
        )
    }

    anonymous_accesses = {
        (acc_id, ep_id, acc_rev)
        for acc_id, ep_id, acc_rev in conn.execute(
            "SELECT id, endpoint_id, access_revision FROM accesses WHERE mode = 'none' AND secret_ref IS NULL"
        )
    }

    # Re-added archive entries and memberships shared with any other
    # collection remain protected in both modes.
    collections = (orphan_evidence.ARCHIVE if archive else db.PUBLIC_COLLECTION_ID,
                   db.PUBLIC_COLLECTION_ID if include_superseded_checks else orphan_evidence.ARCHIVE)
    superseded = _superseded_public(conn, cutoff, now) if include_superseded_checks else set()
    other_memberships = {ep_id for (ep_id,) in conn.execute(
        'SELECT DISTINCT endpoint_id FROM membership WHERE collection_id NOT IN (?,?)', collections,
    )}
    if include_superseded_checks:
        other_memberships.update(ep_id for (ep_id,) in conn.execute(
            'SELECT endpoint_id FROM membership GROUP BY endpoint_id HAVING count(*)>1'
        ))
    private_access_endpoints = {
        ep_id for (ep_id,) in conn.execute(
            "SELECT DISTINCT endpoint_id FROM accesses WHERE mode <> 'none' OR secret_ref IS NOT NULL"
        )
    }
    public_ms_endpoints = {
        ep_id for (ep_id,) in conn.execute(
            "SELECT DISTINCT endpoint_id FROM membership_source WHERE collection_id = ? AND origin = 'public'",
            (db.PUBLIC_COLLECTION_ID,),
        )
    }
    non_public_ms_refs = {
        ep_id for (ep_id,) in conn.execute(
            "SELECT DISTINCT endpoint_id FROM membership_source WHERE collection_id <> ? OR origin <> 'public'",
            (db.PUBLIC_COLLECTION_ID,),
        )
    }
    pool_refs = {ref for (ref,) in conn.execute('SELECT DISTINCT endpoint_id FROM pool_member')}
    exclusion_refs = {ref for (ref,) in conn.execute('SELECT DISTINCT proxy FROM candidate_scope_exclusion')}
    active_gen_refs = {
        ref for (ref,) in conn.execute(
            'SELECT DISTINCT e.endpoint_id FROM source_generation_entry e '
            'JOIN source_generation g ON g.id = e.generation_id WHERE g.active = 1'
        )
    }
    feed_refs = set()
    if not _collect_json_refs(conn, 'SELECT active_json FROM source_feed', feed_refs):
        if 'unsupported_database_structure' not in blockers:
            blockers.append('unsupported_database_structure')
    if not _collect_json_refs(conn, 'SELECT last_good_json FROM source_feed', feed_refs):
        if 'unsupported_database_structure' not in blockers:
            blockers.append('unsupported_database_structure')

    import_refs = set()
    for (raw,) in conn.execute('SELECT report_json FROM import_batch WHERE report_json IS NOT NULL AND report_json != ""'):
        try:
            doc = json.loads(raw, object_pairs_hook=orphan_evidence.unique_fields)
        except (ValueError, RecursionError):
            if 'unsupported_database_structure' not in blockers:
                blockers.append('unsupported_database_structure')
            continue
        if isinstance(doc, dict):
            for key in ('added', 'removed'):
                items = doc.get(key)
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, str) and item:
                            import_refs.add(item)

    unverified_candidate_seen = {
        ep_id for (ep_id,) in conn.execute(
            """SELECT DISTINCT cs.endpoint_id FROM candidate_seen cs
               WHERE NOT EXISTS (
                   SELECT 1 FROM membership_source s
                   WHERE s.collection_id = ? AND s.endpoint_id = cs.endpoint_id
                     AND s.source_id = cs.source AND s.origin = 'public'
               )""",
            (db.PUBLIC_COLLECTION_ID,),
        )
    }
    non_public_job_items = set()
    for ep_id, item_id, acc_id, acc_rev, job_id in conn.execute(
        'SELECT endpoint_id, item_id, access_id, access_revision, job_id FROM job_item'
    ):
        j_row = jobs_by_id.get(job_id)
        if acc_id != db.PUBLIC_ACCESS_ID or acc_rev != 1 or not j_row or j_row[1] != db.PUBLIC_COLLECTION_ID:
            if ep_id:
                non_public_job_items.add(ep_id)
            if item_id:
                non_public_job_items.add(item_id)

    safe_endpoints = {}
    live = set()
    protected_reasons = {}
    for ep_id, origin, added_at, canonical, collection in conn.execute(
        """SELECT m.endpoint_id, m.origin, m.added_at, e.canonical, m.collection_id
           FROM membership m LEFT JOIN endpoints e ON e.id = m.endpoint_id
           WHERE m.collection_id IN (?,?)""",
        collections,
    ):
        reason = None
        if origin != 'public' or not _is_finite_ts(added_at) or added_at > now:
            reason = 'not_archived_public'
        elif collection == db.PUBLIC_COLLECTION_ID and ep_id not in superseded:
            reason = 'no_current_public_result'
        elif canonical is None or proxytool.normalize(canonical) != canonical or db.endpoint_id(canonical) != ep_id:
            reason = 'unverified_identity'
        elif canonical in marked or ep_id in marked:
            reason = 'marked_annotation'
        elif ep_id in other_memberships:
            reason = 'in_other_collection'
        elif ep_id in private_access_endpoints:
            reason = 'private_access'
        elif (
            ep_id not in public_ms_endpoints
            or ep_id in non_public_ms_refs
            or canonical in non_public_ms_refs
        ):
            reason = 'source_provenance_unverified'
        elif ep_id in pool_refs or canonical in pool_refs:
            reason = 'in_pool'
        elif canonical in exclusion_refs:
            reason = 'scope_exclusion'
        elif ep_id in active_gen_refs or canonical in active_gen_refs:
            reason = 'active_source_generation'
        elif ep_id in feed_refs or canonical in feed_refs:
            reason = 'source_feed_reference'
        elif ep_id in import_refs or canonical in import_refs:
            reason = 'import_history'
        elif ep_id in unverified_candidate_seen:
            reason = 'unverified_legacy_reference'
        elif ep_id in bad_result_endpoints:
            reason = 'non_public_or_unverified_result'
        elif ep_id in non_public_job_items or canonical in non_public_job_items:
            reason = 'non_public_job_reference'

        if reason:
            protected_reasons[ep_id] = reason
        else:
            safe_endpoints[ep_id] = canonical
            if collection == db.PUBLIC_COLLECTION_ID:
                live.add(ep_id)

    # A v2 selection has to be closed under all job and observation
    # references. Do not waive an individual reference on its own.
    linked = set()
    held = set()
    jobs = {}
    if job_rows is not None:
        from . import job_rows as history_job_rows, job_selection as history_job_selection
        jobs.update(eligible_jobs=0, eligible_rechecks=0)
        if not blockers:
            try:
                history_job_rows.validate_source(conn)
                selected = history_job_selection.select(
                    conn, safe_endpoints, cutoff, now, protected=held, counts=jobs
                )
                linked = set(selected['observations'])
                job_rows.update((name, selected[name]) for name in history_job_rows.TABLES)
                jobs.update(
                    eligible_jobs=len(job_rows['job']),
                    job_counts={name: len(rows) for name, rows in job_rows.items()},
                    job_digest=history_job_rows.digest(conn, job_rows),
                )
            except (ValueError, sqlite3.Error, OverflowError, RecursionError):
                blockers.append('job_history_unverified')

    row_bytes_expr = orphan_compact._row_bytes_sql(columns)
    # Sort metadata only. An invalid timestamp sorts first, so a group
    # can be rejected without accumulating its entire verdict history.
    obs_sql = """
        SELECT _rowid_, id, job_id, endpoint_id, access_id, access_revision,
               profile_id, profile_revision, started_at, finished_at,
               (typeof(started_at) IN ('integer','real') AND started_at > 0
                AND typeof(finished_at) IN ('integer','real')
                AND started_at <= finished_at AND finished_at <= ?) AS valid_time
        FROM observations
        WHERE endpoint_id IN (SELECT endpoint_id FROM membership WHERE collection_id IN (?,?))
        ORDER BY endpoint_id, access_id, access_revision, profile_id, profile_revision,
                 valid_time ASC, finished_at DESC, started_at DESC, _rowid_ DESC
    """
    payload_sql = f"""
        SELECT CASE WHEN length(CAST(verdict AS BLOB)) <= ? THEN CAST(verdict AS BLOB) END,
               {row_bytes_expr} FROM observations WHERE _rowid_ = ?
    """
    total_observations = conn.execute('SELECT count(*) FROM observations').fetchone()[0]
    retained_reasons = Counter()
    eligible_pairs = []
    eligible_endpoints = set()
    live_count = 0
    eligible_payload_bytes = 0
    eligible_rowid_min = None
    eligible_rowid_max = None

    for key, group_iter in groupby(
        conn.execute(obs_sql, (now, *collections)),
        key=lambda r: (r[3], r[4], r[5], r[6], r[7]),
    ):
        first = next(group_iter)
        ep_id = key[0]
        if ep_id not in safe_endpoints or not first[10]:
            reason = protected_reasons.get(ep_id, 'unknown_or_invalid_timestamp')
            retained_reasons[reason] += 1 + sum(1 for _ in group_iter)
            continue

        canonical = safe_endpoints[ep_id]
        top_stamp = (first[9], first[8])
        for r in chain((first,), group_iter):
            rid, obs_id, job_id, _ep, acc_id, acc_rev, prof_id, prof_rev, started_at, finished_at, _valid = r
            if type(obs_id) is not str or not obs_id:
                retained_reasons['unverified_identity'] += 1
                continue
            if (finished_at, started_at) == top_stamp:
                retained_reasons['latest_for_key'] += 1
                continue
            if started_at >= cutoff or finished_at >= cutoff:
                retained_reasons['within_retention_window'] += 1
                continue
            if ep_id in live and rid not in linked:
                # The wider scope never includes standalone public observations.
                retained_reasons['protected_public_history'] += 1
                continue
            if job_rows is not None and rid not in linked and (job_id is not None or obs_id in held):
                retained_reasons['protected_job_history'] += 1
                continue
            if obs_id in obs_refs and rid not in linked:
                retained_reasons[obs_refs[obs_id]] += 1
                continue
            if job_id is not None:
                job_row = jobs_by_id.get(job_id)
                if (
                    not job_row
                    or job_row[0] not in TERMINAL_JOB_STATES
                    or job_row[1] != db.PUBLIC_COLLECTION_ID
                    or not _is_finite_ts(job_row[2])
                    or job_row[2] >= cutoff
                ):
                    retained_reasons['unverified_job'] += 1
                    continue
            if (acc_id, ep_id, acc_rev) not in anonymous_accesses:
                retained_reasons['unverified_access'] += 1
                continue
            raw_verdict, row_bytes = conn.execute(payload_sql, (quality.VERDICT_LIMIT, rid)).fetchone()
            if not _validate_observation_verdict(
                raw_verdict,
                canonical=canonical,
                endpoint_id=ep_id,
                profile_id=prof_id,
                profile_revision=prof_rev,
                started_at=started_at,
                job_id=job_id,
            ):
                retained_reasons['unverified_verdict'] += 1
                continue

            live_count += ep_id in live
            eligible_pairs.append((rid, obs_id))
            eligible_endpoints.add(ep_id)
            eligible_payload_bytes += int(row_bytes or 0)
            if eligible_rowid_min is None or rid < eligible_rowid_min:
                eligible_rowid_min = rid
            if eligible_rowid_max is None or rid > eligible_rowid_max:
                eligible_rowid_max = rid

    outside = total_observations - len(eligible_pairs) - sum(retained_reasons.values())
    if outside:
        retained_reasons['not_archived_public'] += outside
    # All selected observations must also pass the ordinary v1 checks
    # (age, identity, anonymous access and payload). No partial job moves.
    if linked and sum(rid in linked for rid, _ in eligible_pairs) != len(linked):
        blockers.append('incomplete_job_selection')
    eligible_pairs.sort(key=lambda item: item[0])
    if not eligible_pairs:
        blockers.append('no_eligible_history')

    if blockers:
        effective_pairs = []
    else:
        effective_pairs = eligible_pairs

    plan = {
        **jobs,
        **({'superseded_public_observations': live_count} if include_superseded_checks else {}),
        'retention_days': retention_days,
        'cutoff_at': cutoff,
        'total_observations': total_observations,
        'eligible_observations': len(eligible_pairs),
        'eligible_endpoints': len(eligible_endpoints),
        'retained_observations': total_observations - len(eligible_pairs),
        'eligible_payload_bytes': eligible_payload_bytes,
        'eligible_rowid_min': eligible_rowid_min,
        'eligible_rowid_max': eligible_rowid_max,
        'retained_reasons': dict(sorted(retained_reasons.items())),
        'reclaims_occupied_history': True,
    }
    return plan, blockers, effective_pairs


def plan_fingerprint(plan, eligible_pairs, *, compress_cold=False):
    """Stable confirmation fingerprint that survives consecutive CLI invocations."""
    if not eligible_pairs:
        return None
    digest = hashlib.sha256()
    for pair in eligible_pairs:
        _hash_row(digest, pair)
    sel_hash = digest.hexdigest()
    return [
        *(['gzip'] if compress_cold else []),
        *(['superseded-public-checks', plan['superseded_public_observations']]
          if 'superseded_public_observations' in plan else []),
        *([JOB_FORMAT, plan['job_counts'], plan['job_digest']] if 'job_digest' in plan else []),
        plan['retention_days'],
        plan['eligible_observations'],
        plan['eligible_payload_bytes'],
        plan['eligible_rowid_min'],
        plan['eligible_rowid_max'],
        sel_hash,
    ]


def _plain_directory(path):
    """Windows junctions can pass both is_dir() and a negative symlink check."""
    try:
        return corporate_bundle._real_directory(path.lstat())
    except OSError:
        return False


def validate_output_dir(data, destination, *, error_cls, parent_info=None):
    """Validate that destination is a brand-new local directory outside --data."""
    if not isinstance(destination, (str, Path)):
        raise error_cls('Partition target must be a new local directory path.')
    raw = str(destination)
    if (
        not raw.strip()
        or not raw.isprintable()
        or raw.startswith(('//', '\\\\'))
        or raw == ':memory:'
        or raw.lower().startswith('file:')
        or '://' in raw
    ):
        raise error_cls('Partition target must be a new local directory path.')
    if backup_guard.contains_credential(raw):
        raise error_cls('Partition target path must not contain credentials.')
    trimmed = raw.rstrip('/\\')
    if not trimmed or Path(trimmed).name in ('', '.', '..'):
        raise error_cls('Partition target must be a new local directory path.')
    target = Path(trimmed).absolute()
    if target.name in ('', '.', '..') or target.name.rstrip(' .').casefold().endswith(_SIDECARS):
        raise error_cls('Partition target must be a new local directory path.')
    parent = target.parent
    if not _plain_directory(parent):
        raise error_cls('Partition target parent directory must exist and must not be a symbolic link.')
    if parent_info is not None and not os.path.samestat(parent_info, parent.stat()):
        raise error_cls('Partition target directory changed.')
    data_resolved = data.resolve()
    parent_resolved = parent.resolve()
    if parent_resolved == data_resolved or data_resolved in parent_resolved.parents:
        raise error_cls('Partition target must be outside the source data directory.')
    if os.path.lexists(target):
        raise error_cls('Partition target directory already exists.')
    return target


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


def _read_file_header(path):
    with path.open('rb') as handle:
        return handle.read(100)


@contextmanager
def _stage_dir(parent, parent_info, prefix, error_cls):
    with ExitStack() as stack:
        parent_fd = None
        entry = parent.lstat()
        if not corporate_bundle._real_directory(entry) or not os.path.samestat(parent_info, entry):
            raise error_cls('Target parent directory changed.')
        if shutil.rmtree.avoids_symlink_attacks and os.stat in os.supports_dir_fd:
            parent_fd = os.open(parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0))
            stack.callback(os.close, parent_fd)
            if not os.path.samestat(parent_info, os.fstat(parent_fd)):
                raise error_cls('Target parent directory changed.')
        folder = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
        name = folder.name if parent_fd is not None else folder
        original = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not corporate_bundle._real_directory(original):
            raise error_cls('Staging directory changed.')
        try:
            yield folder, parent_fd
        finally:
            try:
                current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                current = None  # The complete folder was published by rename.
            if current is not None and os.path.samestat(original, current):
                shutil.rmtree(name, dir_fd=parent_fd)


def _fsync_file(path):
    # Windows _commit needs a writable handle. Never create or truncate a
    # missing stage, or open a SQLite file in CRT text mode.
    flags = os.O_RDWR | os.O_BINARY if os.name == 'nt' else os.O_RDONLY
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path_or_fd):
    if isinstance(path_or_fd, int):
        os.fsync(path_or_fd)
        return
    fd = os.open(path_or_fd, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish_directory(stage, target_dir, *, parent_fd, parent_info, error_cls, cold_filename=COLD_DB_FILENAME):
    # A sequence of links in a public directory exposes a partial database
    # and makes rollback unsafe if another process places its own files there.
    if not os.path.samestat(parent_info, target_dir.parent.lstat()):
        raise error_cls('Partition target parent directory changed.')
    if parent_fd is not None and not os.path.samestat(parent_info, os.fstat(parent_fd)):
        raise error_cls('Partition target parent directory changed.')
    if set(os.listdir(stage)) != {db.DB_FILENAME, cold_filename, MANIFEST_FILENAME}:
        raise error_cls('Unexpected files in the staged partition.')
    if parent_fd is not None:
        _fsync_dir(stage)
    try:
        if parent_fd is None:
            if os.name != 'nt':
                raise NotImplementedError
            corporate_bundle._publish(None, stage, target_dir)
        else:
            corporate_bundle._publish(parent_fd, stage.name, target_dir.name)
    except FileExistsError:
        raise error_cls('Partition target directory already exists.') from None
    except NotImplementedError:
        raise error_cls('Atomic publication is unavailable on this system.') from None
    if parent_fd is not None:
        _fsync_dir(parent_fd)


def _vacuum_into(conn, target):
    conn.execute('PRAGMA query_only = OFF')
    try:
        conn.execute('VACUUM INTO ?', (str(target),))
    finally:
        conn.execute('PRAGMA query_only = ON')


def _build_compact_db(src_ro, work_path, staged_compact, eligible_rowids, *, jobs=None):
    _vacuum_into(src_ro, work_path)
    with closing(sqlite3.connect(work_path, isolation_level=None)) as work:
        work.execute('PRAGMA trusted_schema = OFF')
        work.execute('PRAGMA foreign_keys = ON')
        work.execute('PRAGMA journal_mode = DELETE')
        work.execute('BEGIN IMMEDIATE')
        if jobs is not None:
            from . import job_rows as history_job_rows
            history_job_rows.prune(work, jobs)
        deleted = 0
        for start in range(0, len(eligible_rowids), _DELETE_BATCH):
            chunk = eligible_rowids[start:start + _DELETE_BATCH]
            marks = ','.join('?' * len(chunk))
            deleted += work.execute(f'DELETE FROM observations WHERE _rowid_ IN ({marks})', chunk).rowcount
        if deleted != len(eligible_rowids):
            raise ValueError('Deleted observation count mismatch')
        if work.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Foreign key check failed after pruning observations')
        work.execute('COMMIT')
        work.execute('VACUUM INTO ?', (str(staged_compact),))
    work_path.unlink(missing_ok=True)


def _build_cold_db(src_ro, scratch_cold, staged_cold, eligible_rowids, *, retention_days,
                   source_snapshot_sha256, jobs=None):
    version = db.read_header(src_ro)[0]
    columns = orphan_compact.archive_columns('observations', version)
    cold_version = JOB_COLD_VERSION if jobs is not None else COLD_SCHEMA_VERSION
    with closing(sqlite3.connect(scratch_cold, isolation_level=None)) as cold:
        cold.execute('PRAGMA trusted_schema = OFF')
        cold.execute('PRAGMA journal_mode = DELETE')
        cold.execute(f'PRAGMA application_id = {COLD_APPLICATION_ID}')
        cold.execute(f'PRAGMA user_version = {cold_version}')
        cold.execute('BEGIN IMMEDIATE')
        cold.execute(_cold_table_ddl(version))
        cold.execute(_COLD_INDEX_DDL)
        cold.execute(_COLD_META_DDL)
        placeholders = ', '.join('?' * (1 + len(columns)))
        for start in range(0, len(eligible_rowids), _INSERT_BATCH):
            chunk = eligible_rowids[start:start + _INSERT_BATCH]
            marks = ','.join('?' * len(chunk))
            with (
                closing(src_ro.execute(
                    f'SELECT _rowid_, * FROM observations WHERE _rowid_ IN ({marks}) ORDER BY _rowid_',
                    chunk,
                )) as rows,
                closing(cold.executemany(
                    f'INSERT INTO cold_observations VALUES ({placeholders})',
                    rows,
                )) as inserted,
            ):
                if inserted.rowcount != len(chunk):
                    raise ValueError('Cold archive row selection mismatch')
        digest = _observations_digest(cold, cold=True)
        meta = {
            'format': JOB_FORMAT if jobs is not None else FORMAT,
            'cold_schema_version': cold_version,
            'cold_application_id': COLD_APPLICATION_ID,
            'main_schema_version': version,
            'main_application_id': db.APPLICATION_ID,
            'retention_days': retention_days,
            'moved_rows': digest['rows'],
            'moved_rowid_min': digest['rowid_min'],
            'moved_rowid_max': digest['rowid_max'],
            'moved_digest_sha256': digest['sha256'],
            'source_snapshot_sha256': source_snapshot_sha256,
        }
        if jobs is not None:
            from . import job_rows as history_job_rows
            history_job_rows.write(src_ro, cold, jobs)
            meta['jobs'] = {
                'counts': {name: len(rows) for name, rows in jobs.items()},
                'sha256': history_job_rows.digest(src_ro, jobs),
            }
        cold.executemany(
            'INSERT INTO cold_meta(key, value) VALUES (?, ?)',
            [(k, json.dumps(v, sort_keys=True, separators=(',', ':'))) for k, v in sorted(meta.items())],
        )
        cold.execute('COMMIT')
        cold.execute('VACUUM INTO ?', (str(staged_cold),))
    scratch_cold.unlink(missing_ok=True)


def _read_cold_meta(cold_conn):
    if not db._table_exists(cold_conn, 'cold_meta') or not db._table_exists(cold_conn, 'cold_observations'):
        return None
    meta = {}
    for k, v in cold_conn.execute('SELECT key, value FROM cold_meta'):
        try:
            meta[k] = json.loads(v, object_pairs_hook=orphan_evidence.unique_fields)
        except (ValueError, RecursionError):
            return None
    version = meta.get('main_schema_version')
    ddl = cold_conn.execute("SELECT sql FROM sqlite_master WHERE name='cold_observations'").fetchone()[0]
    if (type(version) is not int or version not in orphan_compact.SUPPORTED_VERSIONS
            or meta.get('main_application_id') != db.APPLICATION_ID
            or type(meta.get('cold_schema_version')) is not int
            or (meta['cold_schema_version'], meta.get('cold_application_id')) != db.read_header(cold_conn)
            or ddl != _cold_table_ddl(version)):
        return None
    return meta


def partition_database(
    data,
    source_path,
    destination,
    *,
    before,
    snapshot_fn,
    guard_locks_fn,
    marked_fn,
    busy_message,
    error_cls,
    parent_info,
    verify_plan,
    now=None,
    retention_days=RETENTION_DAYS,
    include_completed_jobs=False,
    include_superseded_checks=False,
    compress_cold=False,
    review_staged=None,
):
    """Partition aged safe public observations into a new directory with compact DB + cold archive + manifest."""
    try:
        retention_days = _validate_retention_days(retention_days)
    except ValueError as exc:
        raise error_cls(str(exc)) from None

    if sqlite3.sqlite_version_info < (3, 27):
        raise error_cls('SQLite 3.27 or newer is required for history partitioning.')
    if source_path.stat().st_nlink != 1:
        raise error_cls('Use an independent database copy.')

    target_dir = validate_output_dir(data, destination, error_cls=error_cls, parent_info=parent_info)
    when = time.time() if now is None else now

    with ExitStack() as stack:
        guard_locks_fn(data, stack)
        if snapshot_fn(data) != before:
            raise error_cls(busy_message)
        header_before = _read_file_header(source_path)
        marked = marked_fn()
        src_conn = stack.enter_context(
            closing(
                sqlite3.connect(
                    source_path.as_uri() + '?mode=ro&immutable=1',
                    uri=True,
                    timeout=0,
                    isolation_level=None,
                )
            )
        )
        src_conn.execute('PRAGMA query_only = ON')
        src_conn.execute('PRAGMA trusted_schema = OFF')
        orphan_compact.validate_source(src_conn, error_cls=error_cls)
        if orphan_compact.has_unsupported_structure(src_conn):
            raise error_cls('Unsupported database structure.')
        if orphan_compact.has_plaintext_credentials(src_conn):
            raise error_cls('Plaintext credentials detected; migrate secrets before partitioning.')

        selected_jobs = {} if include_completed_jobs else None
        plan, blockers, eligible_pairs = evaluate(
            data, src_conn, source_path, when, marked=marked, retention_days=retention_days,
            job_rows=selected_jobs, include_superseded_checks=include_superseded_checks,
        )
        version = db.read_header(src_conn)[0]
        cold_version = JOB_COLD_VERSION if include_completed_jobs else COLD_SCHEMA_VERSION
        archive_format = JOB_FORMAT if include_completed_jobs else FORMAT
        job_options = {'jobs': selected_jobs} if include_completed_jobs else {}
        job_tables = tuple(selected_jobs or ())
        if blockers or not eligible_pairs:
            raise error_cls('History partitioning is blocked or has no eligible records.')
        if not verify_plan(plan_fingerprint(plan, eligible_pairs, compress_cold=compress_cold)):
            raise error_cls('No matching preview. Inspect the offline copy again.')

        before_bytes = source_path.stat().st_size
        page_size = int(src_conn.execute('PRAGMA page_size').fetchone()[0])
        page_count = int(src_conn.execute('PRAGMA page_count').fetchone()[0])
        freelist_pages = int(src_conn.execute('PRAGMA freelist_count').fetchone()[0])
        live_pages = max(1, page_count - freelist_pages)
        required = ((4 if include_completed_jobs else 2) * live_pages + 8) * page_size
        try:
            available = shutil.disk_usage(target_dir.parent).free
        except OSError:
            raise error_cls('Cannot check free disk space in the destination directory.') from None
        if available < required:
            raise error_cls('Not enough free disk space in the destination directory.')

        source_snapshot_sha256 = _full_snapshot_digest(src_conn)
        eligible_rowids = [rid for rid, _obs_id in eligible_pairs]

        validate_output_dir(data, target_dir, error_cls=error_cls, parent_info=parent_info)
        with _stage_dir(target_dir.parent, parent_info, '.pwb-partition-', error_cls) as (stage, parent_fd):
            work_compact = stage / 'work-compact.sqlite3'
            staged_compact = stage / db.DB_FILENAME
            scratch_cold = stage / 'work-cold.sqlite3'
            staged_cold = stage / COLD_DB_FILENAME
            staged_manifest = stage / MANIFEST_FILENAME

            try:
                _build_compact_db(src_conn, work_compact, staged_compact, eligible_rowids, **job_options)
                _build_cold_db(
                    src_conn,
                    scratch_cold,
                    staged_cold,
                    eligible_rowids,
                    retention_days=retention_days,
                    source_snapshot_sha256=source_snapshot_sha256,
                    **job_options,
                )
            except (OSError, sqlite3.Error, ValueError) as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to finish history partitioning.') from None
                raise error_cls('History partitioning failed.') from None

            if snapshot_fn(data) != before or _read_file_header(source_path) != header_before:
                raise error_cls(busy_message)
            validate_output_dir(data, target_dir, error_cls=error_cls, parent_info=parent_info)

            try:
                with (
                    closing(sqlite3.connect(staged_compact.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0)) as cmp_conn,
                    closing(sqlite3.connect(staged_cold.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0)) as cld_conn,
                ):
                    for c in (cmp_conn, cld_conn):
                        c.execute('PRAGMA query_only = ON')
                        c.execute('PRAGMA trusted_schema = OFF')

                    orphan_compact.validate_source(cmp_conn, error_cls=error_cls)
                    if orphan_compact.has_unsupported_structure(cmp_conn):
                        raise error_cls('Partitioned main database failed structure verification.')
                    if int(cmp_conn.execute('PRAGMA freelist_count').fetchone()[0]) != 0:
                        raise error_cls('Partitioned main database failed free-page verification.')

                    if db.read_header(cld_conn) != (cold_version, COLD_APPLICATION_ID):
                        raise error_cls('Cold history archive header failed verification.')
                    if orphan_compact.has_unsupported_structure(cld_conn):
                        raise error_cls('Cold history archive failed structure verification.')
                    if cld_conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                        raise error_cls('Cold history archive failed integrity verification.')
                    if int(cld_conn.execute('PRAGMA freelist_count').fetchone()[0]) != 0:
                        raise error_cls('Cold history archive failed free-page verification.')

                    if not _tables_equal_except_observations(src_conn, cmp_conn, job_tables=job_tables):
                        raise error_cls('Partitioned main database modified non-observation data.')
                    merge = _verify_disjoint_merge(src_conn, cmp_conn, cld_conn, eligible_pairs)
                    if not merge or merge['moved_rows'] != len(eligible_pairs):
                        raise error_cls('Partitioned databases failed lossless merge verification.')

                    cold_meta = _read_cold_meta(cld_conn)
                    if include_completed_jobs:
                        from . import job_rows as history_job_rows
                        history_job_rows.verify(src_conn, cmp_conn, cld_conn, selected_jobs)
                        jobs = {'counts': plan['job_counts'], 'sha256': plan['job_digest']}
                        _check_job_archive(cmp_conn, cld_conn, cold_meta, jobs, error_cls)
                        if backup_guard.database_contains_credentials(cld_conn):
                            raise error_cls('Plaintext credentials detected in cold history archive.')
                        _populate_restore(
                            cmp_conn, cld_conn, stage / 'trial.sqlite3', has_jobs=True,
                            error_cls=error_cls, expected=source_snapshot_sha256,
                        )
                    if (
                        not cold_meta
                        or cold_meta['main_schema_version'] != version
                        or cold_meta.get('format') != archive_format
                        or cold_meta.get('moved_rows') != merge['moved_rows']
                        or cold_meta.get('moved_digest_sha256') != merge['moved_digest_sha256']
                        or cold_meta.get('source_snapshot_sha256') != source_snapshot_sha256
                    ):
                        raise error_cls('Cold history metadata failed verification.')
            except error_cls:
                raise
            except (OSError, sqlite3.Error, ValueError):
                raise error_cls('Partitioned databases failed verification.') from None

            compact_bytes = staged_compact.stat().st_size
            compact_sha256 = db.sha256_file(staged_compact)
            cold_bytes = staged_cold.stat().st_size
            cold_sha256 = db.sha256_file(staged_cold)
            compression = {}
            if compress_cold:
                packed = stage / COMPRESSED_COLD
                compression = history_compression.pack(
                    staged_cold, packed, size=cold_bytes, sha256=cold_sha256, error_cls=error_cls,
                )
                # Only this unpublished staging file was created by this invocation.
                staged_cold.unlink()
                staged_cold = packed
                cold_bytes = packed.stat().st_size
                cold_sha256 = db.sha256_file(packed)

            manifest = {
                'format': archive_format,
                **({'jobs': jobs} if include_completed_jobs else {}),
                'created_at': int(when) if type(when) is int else float(when),
                'retention_days': retention_days,
                'source_schema_version': version,
                'source_application_id': db.APPLICATION_ID,
                'source_bytes': before_bytes,
                'source_snapshot_sha256': source_snapshot_sha256,
                'compact': {
                    'filename': db.DB_FILENAME,
                    'bytes': compact_bytes,
                    'sha256': compact_sha256,
                    'schema_version': version,
                    'application_id': db.APPLICATION_ID,
                },
                'cold': {
                    **compression,
                    'filename': staged_cold.name,
                    'bytes': cold_bytes,
                    'sha256': cold_sha256,
                    'schema_version': cold_version,
                    'application_id': COLD_APPLICATION_ID,
                },
                'observations': {
                    'total_rows': merge['total_rows'],
                    'total_digest_sha256': merge['total_digest_sha256'],
                    'kept_rows': merge['kept_rows'],
                    'kept_rowid_min': merge['kept_rowid_min'],
                    'kept_rowid_max': merge['kept_rowid_max'],
                    'kept_digest_sha256': merge['kept_digest_sha256'],
                    'moved_rows': merge['moved_rows'],
                    'moved_rowid_min': merge['moved_rowid_min'],
                    'moved_rowid_max': merge['moved_rowid_max'],
                    'moved_digest_sha256': merge['moved_digest_sha256'],
                },
            }
            staged_manifest.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + '\n',
                encoding='utf-8',
            )
            os.chmod(staged_compact, 0o600)
            os.chmod(staged_cold, 0o600)
            os.chmod(staged_manifest, 0o600)
            _fsync_file(staged_compact)
            _fsync_file(staged_cold)
            _fsync_file(staged_manifest)
            manifest_sha256 = db.sha256_file(staged_manifest)

            # A size-limited run measures the finished files and tests recovery
            # here. Returning a preview lets the staging context discard them.
            decision = True if review_staged is None else review_staged(stage, manifest)
            if snapshot_fn(data) != before or _read_file_header(source_path) != header_before:
                raise error_cls(busy_message)
            validate_output_dir(data, target_dir, error_cls=error_cls, parent_info=parent_info)

            if isinstance(decision, dict):
                return decision
            if decision is not True:
                raise error_cls('Partition publication was not approved.')
            try:
                _publish_directory(
                    stage,
                    target_dir,
                    parent_fd=parent_fd,
                    parent_info=parent_info,
                    cold_filename=staged_cold.name,
                    error_cls=error_cls,
                )
            except error_cls:
                raise
            except OSError as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to publish partitioned archive.') from None
                raise error_cls('Cannot publish partitioned archive directory.') from None

    return {
        'mode': 'partition',
        **({'moved_jobs': plan['eligible_jobs'], 'moved_rechecks': plan['eligible_rechecks']}
           if include_completed_jobs else {}),
        'verified': True,
        'deleted': 0,
        'moved': merge['moved_rows'],
        'kept_observations': merge['kept_rows'],
        'retention_days': retention_days,
        'reclaims_occupied_history': True,
        'database_bytes_before': before_bytes,
        'compact_database_bytes': compact_bytes,
        'cold_database_bytes': cold_bytes,
        **({'cold_compression': 'gzip', 'uncompressed_cold_bytes': compression['uncompressed_bytes'],
            'cold_bytes_saved': compression['uncompressed_bytes'] - cold_bytes} if compress_cold else {}),
        'reclaimed_main_bytes': max(0, before_bytes - compact_bytes),
        'compact_sha256': compact_sha256,
        'cold_sha256': cold_sha256,
        'manifest_sha256': manifest_sha256,
        'source_snapshot_sha256': source_snapshot_sha256,
    }


def _partition_snapshot(part_dir):
    compact_path = part_dir / db.DB_FILENAME
    raw_path = part_dir / COLD_DB_FILENAME
    packed_path = part_dir / COMPRESSED_COLD
    if os.path.lexists(packed_path) and os.path.lexists(raw_path):
        raise ValueError('Ambiguous partition cold history.')
    cold_path = packed_path if os.path.lexists(packed_path) else raw_path
    manifest_path = part_dir / MANIFEST_FILENAME
    for db_file in (compact_path, raw_path, packed_path):
        for suffix in _SIDECARS:
            if os.path.lexists(str(db_file) + suffix):
                raise ValueError('Partition database has active SQLite sidecar files.')
    stamps = []
    for path in (compact_path, cold_path, manifest_path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            raise ValueError('Partition directory is missing required files.') from None
        if not regular_file(info):
            raise ValueError('Partition files must be regular files without links.')
        if info.st_nlink != 1:
            raise ValueError('Partition database files must be independent copies.')
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return cold_path.name, stamps


def _is_sha256_hex(val):
    return type(val) is str and len(val) == 64 and all(c in '0123456789abcdef' for c in val)


def _populate_restore(compact, cold, scratch, *, has_jobs, error_cls, target=None, expected=None):
    """Exercise the same typed insertions for a trial and a requested restore."""
    _vacuum_into(compact, scratch)
    with closing(sqlite3.connect(scratch, isolation_level=None)) as dst:
        dst.execute('PRAGMA trusted_schema = OFF')
        dst.execute('PRAGMA foreign_keys = ON')
        dst.execute('PRAGMA journal_mode = DELETE')
        dst.execute('BEGIN IMMEDIATE')
        columns = orphan_compact.archive_columns('observations', db.read_header(compact)[0])
        placeholders = ', '.join('?' * (1 + len(columns)))
        insert_sql = f"INSERT OR ABORT INTO observations(_rowid_, {', '.join(columns)}) VALUES ({placeholders})"
        rows = cold.execute('SELECT * FROM cold_observations ORDER BY source_rowid')
        dst.executemany(insert_sql, rows)
        if has_jobs:
            from . import job_rows as history_job_rows
            history_job_rows.restore(dst, cold)
        if dst.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise error_cls('Restored database failed foreign key verification.')
        if expected is not None and _full_snapshot_digest(dst) != expected:
            raise error_cls('Trial restoration does not match the source database.')
        if target is not None:
            dst.execute('COMMIT')
            dst.execute('VACUUM INTO ?', (str(target),))
        else:
            dst.execute('ROLLBACK')
    scratch.unlink(missing_ok=True)


def _check_job_archive(compact, cold, metadata, jobs, error_cls):
    from . import job_rows as history_job_rows

    # Extra columns and tables would be lost silently on restore. The
    # per-job DDL is also checked in history_job_rows.digest(cold=True).
    if not metadata or metadata['main_schema_version'] > db.read_header(compact)[0]:
        raise error_cls('Unsupported history batch schema.')
    expected = {
        ('table', 'cold_observations'): _cold_table_ddl(metadata['main_schema_version']),
        ('table', 'cold_meta'): _COLD_META_DDL,
        ('index', 'cold_observations_endpoint_started'): _COLD_INDEX_DDL,
        ('index', 'sqlite_autoindex_cold_observations_1'): None,
    }
    structure = {(kind, name): sql for kind, name, sql in cold.execute(
        'SELECT type, name, sql FROM main.sqlite_master'
    )}
    for name in history_job_rows.TABLES:
        if not structure.pop(('table', 'cold_' + name), None):
            raise error_cls('An archived job table is missing.')
    if structure != expected:
        raise error_cls('Unexpected archived history structure.')
    if (not isinstance(jobs, dict) or set(jobs) != {'counts', 'sha256'}
            or not isinstance(jobs['counts'], dict)
            or set(jobs['counts']) != set(history_job_rows.TABLES)
            or not _is_sha256_hex(jobs['sha256'])
            or metadata.get('jobs') != jobs
            or metadata.get('cold_schema_version') != JOB_COLD_VERSION):
        raise error_cls('Invalid archived job metadata.')
    try:
        history_job_rows.validate_source(compact)
        for table in history_job_rows.TABLES:
            count = jobs['counts'][table]
            if type(count) is not int or count < 0 or count != cold.execute(
                f'SELECT count(*) FROM cold_{table}'
            ).fetchone()[0]:
                raise error_cls('Archived job counts differ from the approved selection.')
        if history_job_rows.digest(cold, cold=True) != jobs['sha256']:
            raise error_cls('Archived job records differ from the approved selection.')
    except (ValueError, sqlite3.Error):
        raise error_cls('Archived job verification failed.') from None


def _validate_manifest(manifest_path, *, error_cls):
    if manifest_path.stat().st_size > MANIFEST_MAX_BYTES:
        raise error_cls('Partition manifest is too large.')
    try:
        manifest = json.loads(
            manifest_path.read_text(encoding='utf-8'),
            object_pairs_hook=orphan_evidence.unique_fields,
        )
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        raise error_cls('Cannot read partition manifest.') from None

    if not isinstance(manifest, dict):
        raise error_cls('Invalid partition manifest.')
    has_jobs = manifest.get('format') == JOB_FORMAT
    if manifest.get('format') not in (FORMAT, JOB_FORMAT) or ('jobs' in manifest) != has_jobs:
        raise error_cls('Unsupported partition manifest format.')
    if type(manifest.get('retention_days')) is not int or manifest['retention_days'] < MIN_RETENTION_DAYS:
        raise error_cls('Invalid partition retention window.')
    version = manifest.get('source_schema_version')
    if (
        type(version) is not int or version not in orphan_compact.SUPPORTED_VERSIONS
        or manifest.get('source_application_id') != db.APPLICATION_ID
        or not _is_sha256_hex(manifest.get('source_snapshot_sha256'))
    ):
        raise error_cls('Unsupported partition source metadata.')

    compact = manifest.get('compact')
    cold = manifest.get('cold')
    obs = manifest.get('observations')
    if not isinstance(compact, dict) or not isinstance(cold, dict) or not isinstance(obs, dict):
        raise error_cls('Invalid partition manifest sections.')

    if (
        compact.get('filename') != db.DB_FILENAME
        or type(compact.get('schema_version')) is not int
        or compact['schema_version'] != version
        or compact.get('application_id') != db.APPLICATION_ID
        or type(compact.get('bytes')) is not int
        or compact['bytes'] <= 0
        or not _is_sha256_hex(compact.get('sha256'))
    ):
        raise error_cls('Invalid compact database entry in partition manifest.')

    if (
        cold.get('filename') not in (COLD_DB_FILENAME, COMPRESSED_COLD)
        or type(cold.get('schema_version')) is not int
        or cold.get('schema_version') != (JOB_COLD_VERSION if has_jobs else COLD_SCHEMA_VERSION)
        or cold.get('application_id') != COLD_APPLICATION_ID
        or type(cold.get('bytes')) is not int
        or cold['bytes'] <= 0
        or not _is_sha256_hex(cold.get('sha256'))
    ):
        raise error_cls('Invalid cold database entry in partition manifest.')

    if cold['filename'] == COMPRESSED_COLD:
        size = cold.get('uncompressed_bytes')
        if (cold.get('compression') != 'gzip' or type(size) is not int
                or not cold['bytes'] < size <= history_compression.MAX_RAW_BYTES
                or not _is_sha256_hex(cold.get('uncompressed_sha256'))):
            raise error_cls('Unsupported compressed cold history metadata.')
    elif {'compression', 'uncompressed_bytes', 'uncompressed_sha256'}.intersection(cold):
        raise error_cls('Unexpected compression metadata for plain cold history.')

    for k in ('total_rows', 'kept_rows', 'moved_rows'):
        if type(obs.get(k)) is not int or obs[k] < 0:
            raise error_cls('Invalid observation counters in partition manifest.')
    if obs['moved_rows'] <= 0 or obs['kept_rows'] + obs['moved_rows'] != obs['total_rows']:
        raise error_cls('Invalid observation counts in partition manifest.')
    for k in ('total_digest_sha256', 'kept_digest_sha256', 'moved_digest_sha256'):
        if not _is_sha256_hex(obs.get(k)):
            raise error_cls('Invalid observation digests in partition manifest.')

    return manifest


def restore_partition(
    partition_dir,
    destination,
    *,
    guard_locks_fn,
    busy_message,
    error_cls,
):
    """Verify a partitioned directory and losslessly reconstruct the full database into a new standalone file."""
    part_dir = Path(partition_dir).absolute()
    if not _plain_directory(part_dir):
        raise error_cls('Select an existing partition directory without a symbolic link.')

    target = orphan_compact.validate_target(part_dir, destination, error_cls=error_cls)
    parent_info = target.parent.stat()

    try:
        before = _partition_snapshot(part_dir)
    except ValueError as exc:
        raise error_cls(str(exc)) from None

    compact_path = part_dir / db.DB_FILENAME
    cold_path = part_dir / before[0]
    manifest_path = part_dir / MANIFEST_FILENAME

    with ExitStack() as stack:
        guard_locks_fn(part_dir, stack)
        try:
            if _partition_snapshot(part_dir) != before:
                raise error_cls(busy_message)
        except ValueError as exc:
            raise error_cls(str(exc)) from None

        compact_header = _read_file_header(compact_path)
        cold_header = _read_file_header(cold_path)
        manifest = _validate_manifest(manifest_path, error_cls=error_cls)
        archive_format = manifest['format']
        cold_version = manifest['cold']['schema_version']
        has_jobs = archive_format == JOB_FORMAT
        job_tables = ()

        if compact_path.stat().st_size != manifest['compact']['bytes'] or db.sha256_file(compact_path) != manifest['compact']['sha256']:
            raise error_cls('Partition main database checksum mismatch.')
        if (cold_path.name != manifest['cold']['filename'] or cold_path.stat().st_size != manifest['cold']['bytes']
                or db.sha256_file(cold_path) != manifest['cold']['sha256']):
            raise error_cls('Partition cold history checksum mismatch.')

        cold_db = cold_path
        if cold_path.name == COMPRESSED_COLD:
            if shutil.disk_usage(target.parent).free < manifest['cold']['uncompressed_bytes']:
                raise error_cls('Not enough free disk space to unpack cold history.')
            unpack_dir, _ = stack.enter_context(_stage_dir(target.parent, parent_info, '.pwb-unpack-', error_cls))
            cold_db = unpack_dir / COLD_DB_FILENAME
            with cold_db.open('xb') as output:
                history_compression.unpack(cold_path, manifest['cold'], output=output, error_cls=error_cls)
            if db.sha256_file(cold_db) != manifest['cold']['uncompressed_sha256']:
                raise error_cls('Unpacked cold history checksum mismatch.')

        cmp_conn = stack.enter_context(
            closing(sqlite3.connect(compact_path.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0))
        )
        cld_conn = stack.enter_context(
            closing(sqlite3.connect(cold_db.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0))
        )
        for c in (cmp_conn, cld_conn):
            c.execute('PRAGMA query_only = ON')
            c.execute('PRAGMA trusted_schema = OFF')

        orphan_compact.validate_source(cmp_conn, error_cls=error_cls)
        if db.read_header(cmp_conn)[0] != manifest['source_schema_version']:
            raise error_cls('Partition main database version does not match manifest.')
        if orphan_compact.has_unsupported_structure(cmp_conn):
            raise error_cls('Partition main database has unsupported structure.')
        if orphan_compact.has_plaintext_credentials(cmp_conn):
            raise error_cls('Plaintext credentials detected in partition main database.')
        if int(cmp_conn.execute('PRAGMA freelist_count').fetchone()[0]) != 0:
            raise error_cls('Partition main database failed free-page verification.')

        if db.read_header(cld_conn) != (cold_version, COLD_APPLICATION_ID):
            raise error_cls('Cold history archive has an unsupported version or application id.')
        if orphan_compact.has_unsupported_structure(cld_conn):
            raise error_cls('Cold history archive has unsupported structure.')
        if cld_conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise error_cls('Cold history archive failed its integrity check.')
        if int(cld_conn.execute('PRAGMA freelist_count').fetchone()[0]) != 0:
            raise error_cls('Cold history archive failed free-page verification.')
        if backup_guard.database_contains_credentials(cld_conn):
            raise error_cls('Plaintext credentials detected in cold history archive.')

        cold_meta = _read_cold_meta(cld_conn)
        if (
            not cold_meta
            or cold_meta['main_schema_version'] != manifest['source_schema_version']
            or cold_meta.get('format') != archive_format
            or cold_meta.get('retention_days') != manifest['retention_days']
            or cold_meta.get('moved_rows') != manifest['observations']['moved_rows']
            or cold_meta.get('moved_digest_sha256') != manifest['observations']['moved_digest_sha256']
            or cold_meta.get('source_snapshot_sha256') != manifest['source_snapshot_sha256']
        ):
            raise error_cls('Cold history metadata does not match partition manifest.')

        if has_jobs:
            from . import job_rows as history_job_rows
            _check_job_archive(cmp_conn, cld_conn, cold_meta, manifest['jobs'], error_cls)
            job_tables = history_job_rows.TABLES
        cmp_obs = _observations_digest(cmp_conn, cold=False)
        cld_obs = _observations_digest(cld_conn, cold=True)
        if (
            cmp_obs['rowid_min'] != manifest['observations'].get('kept_rowid_min')
            or cmp_obs['rowid_max'] != manifest['observations'].get('kept_rowid_max')
            or cld_obs['rowid_min'] != manifest['observations'].get('moved_rowid_min')
            or cld_obs['rowid_max'] != manifest['observations'].get('moved_rowid_max')
            or cmp_obs['rows'] != manifest['observations']['kept_rows']
            or cmp_obs['sha256'] != manifest['observations']['kept_digest_sha256']
            or cld_obs['rows'] != manifest['observations']['moved_rows']
            or cld_obs['sha256'] != manifest['observations']['moved_digest_sha256']
        ):
            raise error_cls('Observation digests do not match partition manifest.')

        # The scratch transaction enforces both unique keys with INSERT OR
        # ABORT. Never materialize four sets of IDs proportional to all history.
        cmp_page_size = int(cmp_conn.execute('PRAGMA page_size').fetchone()[0])
        cmp_pages = int(cmp_conn.execute('PRAGMA page_count').fetchone()[0])
        cld_pages = int(cld_conn.execute('PRAGMA page_count').fetchone()[0])
        cld_page_size = int(cld_conn.execute('PRAGMA page_size').fetchone()[0])
        required = (2 * cmp_pages + 8) * cmp_page_size + 2 * cld_pages * cld_page_size
        try:
            available = shutil.disk_usage(target.parent).free
        except OSError:
            raise error_cls('Cannot check free disk space in the destination directory.') from None
        if available < required:
            raise error_cls('Not enough free disk space in the destination directory.')

        orphan_compact.validate_target(part_dir, target, error_cls=error_cls, parent_info=parent_info)
        with _stage_dir(target.parent, parent_info, '.pwb-restore-', error_cls) as (stage, _parent_fd):
            scratch = stage / 'scratch-restored.sqlite3'
            staged_restored = stage / 'restored.sqlite3'
            try:
                _populate_restore(
                    cmp_conn, cld_conn, scratch, has_jobs=has_jobs, error_cls=error_cls,
                    target=staged_restored,
                )
            except error_cls:
                raise
            except (OSError, sqlite3.Error, ValueError) as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to finish partition restore.') from None
                raise error_cls('Partition restore failed.') from None

            try:
                if _partition_snapshot(part_dir) != before:
                    raise error_cls(busy_message)
            except ValueError as exc:
                raise error_cls(str(exc)) from None
            if _read_file_header(compact_path) != compact_header or _read_file_header(cold_path) != cold_header:
                raise error_cls(busy_message)
            orphan_compact.validate_target(part_dir, target, error_cls=error_cls, parent_info=parent_info)

            try:
                with closing(sqlite3.connect(staged_restored.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0)) as res_conn:
                    res_conn.execute('PRAGMA query_only = ON')
                    res_conn.execute('PRAGMA trusted_schema = OFF')
                    orphan_compact.validate_source(res_conn, error_cls=error_cls)
                    if orphan_compact.has_unsupported_structure(res_conn):
                        raise error_cls('Restored database failed structure verification.')
                    if int(res_conn.execute('PRAGMA freelist_count').fetchone()[0]) != 0:
                        raise error_cls('Restored database failed free-page verification.')
                    if not _tables_equal_except_observations(cmp_conn, res_conn, job_tables=job_tables):
                        raise error_cls('Restored database failed non-observation table verification.')
                    res_obs = _observations_digest(res_conn, cold=False)
                    if (
                        res_obs['rows'] != manifest['observations']['total_rows']
                        or res_obs['sha256'] != manifest['observations']['total_digest_sha256']
                    ):
                        raise error_cls('Restored observations do not match manifest digest.')
                    restored_snapshot_sha256 = _full_snapshot_digest(res_conn)
                    if restored_snapshot_sha256 != manifest['source_snapshot_sha256']:
                        raise error_cls('Restored database snapshot does not match original source digest.')
            except error_cls:
                raise
            except sqlite3.Error:
                raise error_cls('Restored database failed verification.') from None

            restored_bytes = staged_restored.stat().st_size
            output_sha256 = db.sha256_file(staged_restored)
            os.chmod(staged_restored, 0o600)
            _fsync_file(staged_restored)

            try:
                if _partition_snapshot(part_dir) != before:
                    raise error_cls(busy_message)
            except ValueError as exc:
                raise error_cls(str(exc)) from None
            if _read_file_header(compact_path) != compact_header or _read_file_header(cold_path) != cold_header:
                raise error_cls(busy_message)
            orphan_compact.validate_target(part_dir, target, error_cls=error_cls, parent_info=parent_info)

            try:
                orphan_compact._publish_new(staged_restored, target, error_cls=error_cls)
            except error_cls:
                raise
            except OSError as exc:
                if _is_space_error(exc):
                    raise error_cls('Not enough free disk space to finish partition restore.') from None
                raise error_cls('Cannot publish restored database file.') from None

    return {
        'mode': 'restore-partition',
        **({'restored_jobs': manifest['jobs']['counts']['job']} if has_jobs else {}),
        'verified': True,
        'deleted': 0,
        'restored_observations': manifest['observations']['moved_rows'],
        'total_observations': manifest['observations']['total_rows'],
        'database_bytes': restored_bytes,
        'output_sha256': output_sha256,
        'source_snapshot_sha256': restored_snapshot_sha256,
    }
