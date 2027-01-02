"""Versioned SQLite schema, collections, pre-migration backup, restore and retention.

This module defines and upgrades the schema. It also builds SQLite snapshots
because older SQLite versions need temporary indexes during compaction.
All database operations remain available under their original names here.

Public API
----------
versioning
    :data:`SCHEMA_VERSION`, :data:`APPLICATION_ID`, :func:`probe`, :func:`migrate`,
    :func:`open_db`, :func:`current_version`, :func:`assert_current`
introspection
    :func:`describe`, :func:`tables`, :func:`columns`, :func:`indexes`
endpoints
    :func:`endpoint_id`, :func:`upsert_endpoint`
collections
    :func:`create_collection`, :func:`rename_collection`, :func:`archive_collection`,
    :func:`get_collection`, :func:`list_collections`, :func:`add_member`,
    :func:`remove_member`, :func:`collection_members`, :func:`endpoint_collections`,
    :func:`legacy_summary`
scope exclusions
    :func:`add_scope_exclusion`, :func:`scope_exclusions`, :func:`excluded_addresses`,
    :func:`clear_scope_exclusions`
backup
    :func:`create_backup`, :func:`verify_backup`, :func:`list_backups`, :func:`manifest_path`
restore
    :func:`restore_preview`, :func:`restore`, :func:`rollback`, :func:`migrate_data_path`
retention and cleanup
    :func:`retention_preview`, :func:`apply_retention`, :func:`cleanup_preview`, :func:`cleanup`
secrets
    :func:`secret_bindings`, :func:`rebind_secrets`

Two rules are enforced here rather than documented and hoped for:

* **Credentials never reach this module.** ``accesses.secret_ref`` holds an opaque
  reference that ``base/secrets.py`` resolves; :func:`rebind_secrets` refuses values that
  look like a userinfo, so no backup manifest, preview or report can carry a secret
  value (F24, §5.1).
* **Refusals write nothing.** A database newer than this program, a foreign
  ``application_id`` or a corrupt file is rejected before the first ``CREATE``,
  ``ALTER`` or ``INSERT``, including the ``user_version`` write itself (§3.5.5).

Endpoint identity: :func:`endpoint_id` is a pure function of the canonical address
string, so the same address collected from a list and measured by a scan lands on one
``endpoints`` row without a second normalizer. Callers pass a canonical string
(``scheme://host:port``, lowercase host, no userinfo); the UNIQUE constraint on
``endpoints.canonical`` is the last line of defence.
"""
from __future__ import annotations

from contextlib import closing, suppress
from dataclasses import dataclass, replace as replace
import hashlib
from itertools import zip_longest
import json
import math as math
import os
from pathlib import Path
import shutil as shutil
import sqlite3
import stat
import tempfile
import time as time
from typing import Callable

from . import db_startup
from .backup_guard import (
    contains_credential as contains_credential,
    database_contains_credentials as database_contains_credentials,
    path_contains_credential as path_contains_credential,
)

# Preserve the original import paths, including helpers shared by recovery
# and workspace checks. Schema versions and migration dispatch stay here.
from .db_backup import (
    BACKUP_DIRNAME, BackupManifest, RestorePreview, RestoreReport,
    MANIFEST_SCHEMA as MANIFEST_SCHEMA,
    MANIFEST_SUFFIX as MANIFEST_SUFFIX,
    _default_backup_name as _default_backup_name,
    as_manifest as as_manifest,
    backup_workspace_bytes as backup_workspace_bytes,
    create_backup, list_backups, local_backup_manifest, manifest_path, migrate_data_path,
    restore, restore_preview, rollback, verify_backup,
)
from .db_collections import (
    COLLECTION_KINDS, DEFAULT_SCOPE, LEGACY_COLLECTION_ID, LEGACY_COLLECTION_NAME, PUBLIC_ACCESS_ID,
    PUBLIC_COLLECTION_ID, PUBLIC_COLLECTION_NAME,
    COLLECTION_ORIGINS as COLLECTION_ORIGINS,
    _revision_bump as _revision_bump,
    add_member, add_scope_exclusion, archive_collection, clear_scope_exclusions, collection_members,
    create_collection, endpoint_collections, excluded_addresses, get_collection, legacy_summary,
    list_collections, remove_member, rename_collection, scope_exclusions, unarchive_collection,
    upsert_endpoint,
)
from .db_connection import (
    DB_FILENAME, BackupError, DbCorruptError, DbError, DbForeignError, DbVersionError, RetentionError,
    E_BACKUP_FAILED, E_FOREIGN_DB, E_MIGRATION_FAILED, E_PATH_CONFLICT, E_VERSION_AHEAD,
    E_DB_CORRUPT as E_DB_CORRUPT,
    _Connection as _Connection,
    _PAGE_CACHE_KIB as _PAGE_CACHE_KIB,
    _WAL_CHECKPOINT_BYTES as _WAL_CHECKPOINT_BYTES,
    _database_file as _database_file,
    _idle_stamp as _idle_stamp,
    _probe as _probe,
    _check_startup, _connect, _ident, _now, _require_space, _source_database, _sql_literal, _table_exists,
    columns, connect, current_version, database_bytes, describe, endpoint_id, indexes, primary_key,
    probe, read_header, table_bytes, tables,
)
from .db_retention import (
    CleanupPreview, CleanupReport, RetentionPolicy, RetentionPreview,
    RetentionReport, apply_retention, cleanup, cleanup_preview, prune_source_history,
    retention_preview, source_history_preview,
    PRESERVED_FILES as PRESERVED_FILES,
    PRESERVED_SECRET_FILES as PRESERVED_SECRET_FILES,
    RETENTION_TIME_COLUMN as RETENTION_TIME_COLUMN,
    _entry_size as _entry_size,
    _excess_source_generations as _excess_source_generations,
    _excess_source_observations_sql as _excess_source_observations_sql,
    _history_counts as _history_counts,
    _protected_retention as _protected_retention,
    _prune_source_history as _prune_source_history,
    _referrers as _referrers,
    _retention_inputs as _retention_inputs,
    _retention_order as _retention_order,
    _retention_predicate as _retention_predicate,
    _retention_sql as _retention_sql,
    _retention_targets as _retention_targets,
    _retention_where as _retention_where,
)
from .db_secrets import (
    RebindReport, SecretBinding, rebind_secrets, secret_bindings,
    _access_rows as _access_rows,
    _looks_like_credential as _looks_like_credential,
    _secret_bindings as _secret_bindings,
)

__all__ = [
    "SCHEMA_VERSION", "APPLICATION_ID", "DB_FILENAME", "BACKUP_DIRNAME",
    "PUBLIC_COLLECTION_ID", "LEGACY_COLLECTION_ID", "PUBLIC_COLLECTION_NAME",
    "LEGACY_COLLECTION_NAME", "COLLECTION_KINDS", "MIGRATIONS", "SOURCE_TABLES_DDL",
    "SOURCE_INDEXES", "SCHEDULE_RUNTIME_COLUMNS", "SCHEDULE_RUN_COLUMNS",
    "SCOPE_EXCLUSION_DDL", "DEFAULT_SCOPE",
    "DbError", "DbVersionError", "DbForeignError", "DbCorruptError", "BackupError",
    "RetentionError", "Migration", "MigrationReport", "BackupManifest", "RestorePreview",
    "RestoreReport", "RetentionPolicy", "RetentionPreview", "RetentionReport",
    "CleanupPreview", "CleanupReport", "SecretBinding", "RebindReport",
    "connect", "probe", "read_header", "migrate", "open_db", "current_version",
    "assert_current", "describe", "tables", "columns", "indexes", "primary_key",
    "database_bytes", "table_bytes", "endpoint_id", "upsert_endpoint",
    "create_collection", "rename_collection", "archive_collection", "unarchive_collection",
    "get_collection",
    "list_collections", "add_member", "remove_member", "collection_members",
    "endpoint_collections", "legacy_summary", "add_scope_exclusion", "scope_exclusions",
    "excluded_addresses", "clear_scope_exclusions", "create_backup", "verify_backup",
    "list_backups", "local_backup_manifest", "manifest_path", "restore_preview", "restore", "rollback",
    "migrate_data_path", "retention_preview", "apply_retention", "cleanup_preview",
    "source_history_preview", "prune_source_history", "SOURCE_GENERATION_KEEP",
    "cleanup", "secret_bindings", "rebind_secrets", "write_json", "read_json",
    "sha256_file",
]

# ---------------------------------------------------------------------------
# version identity
# ---------------------------------------------------------------------------

#: `pipx-update` of 3.3.0 to 3.3.3 reads this literal from the file of the new version and refuses without it.
DB_FILENAME = "proxies.sqlite3"
SCHEMA_VERSION = 21
#: Magic number of this package. 0 means "no application id yet" (pre-versioning file).
APPLICATION_ID = 0x50574231

_BATCH = 500


#: Source generations kept per source, entries included.  Every reader needs
#: only the newest one -- the contribution/overlap views read the active
#: generation, a 304 re-applies the last good one -- so a short history is kept
#: for the cache view and nothing older: one generation of the full catalog is
#: hundreds of thousands of entry rows, and a watched collection used to add
#: one per run forever.
SOURCE_GENERATION_KEEP = 3
#: Fetch observations kept per source: the detail view shows the last 20.
SOURCE_OBSERVATION_KEEP = 50
#: Entry rows deleted per statement, so a prune never holds the write lock long.
SOURCE_PRUNE_BATCH = 20_000


@dataclass(frozen=True)
class MigrationReport:
    """What :func:`migrate` did, in the order it did it."""

    path: str
    status: str                          # 'created' | 'migrated' | 'current'
    previous_version: int
    schema_version: int
    application_id: int
    applied: tuple = ()                  # ((version, name), ...)
    backup: "BackupManifest | None" = None
    legacy_candidates: int = 0           # candidates moved to endpoints + legacy collection

    @property
    def changed(self):
        return bool(self.applied)

    def to_dict(self):
        return {
            "path": self.path,
            "status": self.status,
            "previous_version": self.previous_version,
            "schema_version": self.schema_version,
            "application_id": self.application_id,
            "applied": [list(item) for item in self.applied],
            "backup": self.backup.to_dict() if self.backup else None,
            "legacy_candidates": self.legacy_candidates,
        }


@dataclass
class _MigrationContext:
    now: float
    app_version: str = None
    backup: object = None
    legacy_candidates: int = 0


def _add_column(conn, table, column, declaration):
    """Idempotent ADD COLUMN: a column that is already there is a no-op."""
    if column in columns(conn, table):
        return False
    conn.execute(f"ALTER TABLE {_ident(table)} ADD COLUMN {_ident(column)} {declaration}")
    return True


# ---------------------------------------------------------------------------
# migrations 0..21
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[sqlite3.Connection, _MigrationContext], None]


def _m0(conn, context):
    """application_id, the migration journal, and the pre-versioning tables.

    The five tables at the bottom are what the unversioned ``open_db`` created.
   ``IF NOT EXISTS`` gives a fresh database the same starting
    point as a migrated legacy one, and migration 5 then breaks the positional
    writes into three of them (§3.5.2).
    """
    conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
    # Idempotent on purpose: :func:`connect` already registers it for every
    # connection, and this line only matters for a caller that built its own
    # sqlite3 connection and applies migrations by hand.  Migration 13 backfills
    # `results.endpoint_id` with one set-based statement instead of a row loop.
    conn.create_function("endpoint_id", 1, endpoint_id, deterministic=True)
    conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
        version INTEGER PRIMARY KEY, applied_at REAL, app_version TEXT, backup_path TEXT)""")
    conn.execute("CREATE TABLE IF NOT EXISTS candidates(proxy TEXT PRIMARY KEY)")
    conn.execute("""CREATE TABLE IF NOT EXISTS candidate_meta(
        proxy TEXT PRIMARY KEY, country TEXT, source TEXT)""")
    conn.execute("CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, config TEXT NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS candidate_seen(
        proxy TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(proxy, source)) WITHOUT ROWID""")
    conn.execute("""CREATE TABLE IF NOT EXISTS results(
        profile TEXT NOT NULL, proxy TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(profile, proxy))""")


def _m1(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS endpoints(
        id TEXT PRIMARY KEY,
        canonical TEXT UNIQUE NOT NULL,
        host TEXT,
        port INTEGER,
        scheme TEXT,
        ip_version INTEGER,
        country TEXT,
        country_source TEXT,
        country_at REAL,
        asn INTEGER,
        provider TEXT,
        hosting INTEGER,
        cidr TEXT,
        first_seen_at REAL,
        last_seen_at REAL)""")


def _default_collections(conn, now):
    """The public base and personal collections are different rows, not one list.

    The legacy collection keeps the honest name from §3.4 -- "Ранее собранные" -- and
    is never merged into a personal collection, so a private list never starts out
    holding addresses that were collected from public sources (F02, дефект 11).
    """
    conn.executemany(
        "INSERT OR IGNORE INTO collections(id, name, kind, created_at) VALUES (?,?,?,?)",
        [(PUBLIC_COLLECTION_ID, PUBLIC_COLLECTION_NAME, "public", now),
         (LEGACY_COLLECTION_ID, LEGACY_COLLECTION_NAME, "public", now)])


def _import_legacy_candidates(conn, now):
    """Move legacy candidates into `endpoints` and the legacy public collection.

    Idempotent: both target tables have UNIQUE/PK keys, so a second run inserts
    nothing. No personal collection is touched and no name or origin is invented.
    """
    if not _table_exists(conn, "candidates"):
        return 0
    cursor = conn.execute(
        "SELECT c.proxy AS proxy, m.country AS country FROM candidates c"
        " LEFT JOIN candidate_meta m ON m.proxy = c.proxy")
    moved = 0
    while True:
        batch = cursor.fetchmany(_BATCH)
        if not batch:
            break
        conn.executemany(
            "INSERT OR IGNORE INTO endpoints(id, canonical, first_seen_at, last_seen_at, country, country_at)"
            " VALUES (?,?,?,?,?,?)",
            [(endpoint_id(row["proxy"]), row["proxy"], now, now, row["country"],
              now if row["country"] else None) for row in batch])
        conn.executemany(
            "INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin)"
            " VALUES (?,?,?,'legacy')",
            [(LEGACY_COLLECTION_ID, endpoint_id(row["proxy"]), now) for row in batch])
        moved += len(batch)
    return moved


def _m2(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS collections(
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        archived_at REAL,
        created_at REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS membership(
        collection_id TEXT REFERENCES collections(id),
        endpoint_id TEXT REFERENCES endpoints(id),
        added_at REAL,
        origin TEXT NOT NULL,
        PRIMARY KEY(collection_id, endpoint_id))""")
    _default_collections(conn, context.now)
    context.legacy_candidates = _import_legacy_candidates(conn, context.now)


def _m3(conn, context):
    # `secret_ref` is a reference resolved by base/secrets.py; no credential value is stored.
    conn.execute("""CREATE TABLE IF NOT EXISTS accesses(
        id TEXT PRIMARY KEY,
        endpoint_id TEXT NOT NULL REFERENCES endpoints(id),
        mode TEXT NOT NULL,
        secret_ref TEXT,
        access_revision INTEGER NOT NULL,
        created_at REAL,
        rotated_at REAL)""")


def _m4(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS observations(
        id TEXT PRIMARY KEY,
        job_id TEXT,
        endpoint_id TEXT NOT NULL REFERENCES endpoints(id),
        access_id TEXT NOT NULL REFERENCES accesses(id),
        access_revision INTEGER NOT NULL,
        profile_id TEXT NOT NULL,
        profile_revision INTEGER NOT NULL,
        started_at REAL,
        finished_at REAL,
        verdict TEXT NOT NULL,
        error_code TEXT,
        error_stage TEXT)""")


#: Columns migration 5 adds to `results`. profile_id/profile_revision are declared here
#: and nowhere else (§3.3).
RESULTS_COLUMNS = (
    ("observation_id", "TEXT REFERENCES observations(id)"),
    ("endpoint_id", "TEXT REFERENCES endpoints(id)"),
    ("access_id", "TEXT"),
    ("access_revision", "INTEGER"),
    ("profile_id", "TEXT"),
    ("profile_revision", "INTEGER"),
    ("checked_at", "REAL"),
    ("valid_until", "REAL"),
    ("error_code", "TEXT"),
    ("error_stage", "TEXT"),
    ("job_id", "TEXT"),
)
#: These NOT NULL DEFAULT columns exist so that the old positional INSERT breaks
#: immediately and without writing: `table candidates has 2 columns but 1 values
#: was supplied` (§3.5.2).
WRITE_GUARD_COLUMNS = (("candidates", "endpoint_id"), ("candidate_seen", "endpoint_id"))


def _m5(conn, context):
    for column, declaration in RESULTS_COLUMNS:
        _add_column(conn, "results", column, declaration)
    for table, column in WRITE_GUARD_COLUMNS:
        _add_column(conn, table, column, "TEXT NOT NULL DEFAULT ''")
        # The guard column carries a real value instead of staying a dead default:
        # migration 2 already created the matching endpoint for every candidate.
        conn.execute(
            f"UPDATE {_ident(table)} SET {_ident(column)} = COALESCE("
            f"(SELECT e.id FROM endpoints e WHERE e.canonical = {_ident(table)}.proxy), '')"
            f" WHERE {_ident(column)} = ''")


def _m6(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS job(
        id TEXT PRIMARY KEY, kind TEXT, state TEXT, scope_json TEXT, input_digest TEXT,
        profile_id TEXT, profile_revision INTEGER, collection_id TEXT, idempotency_key TEXT,
        created_at REAL, started_at REAL, finished_at REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS job_item(
        job_id TEXT NOT NULL REFERENCES job(id), item_id TEXT NOT NULL, endpoint_id TEXT,
        access_id TEXT, access_revision INTEGER, state TEXT, observation_id TEXT, error_code TEXT,
        PRIMARY KEY(job_id, item_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS job_event(
        job_id TEXT, seq INTEGER, at REAL, type TEXT, code TEXT, data_json TEXT,
        PRIMARY KEY(job_id, seq))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS checkpoint(
        job_id TEXT, name TEXT, at REAL, state_json TEXT, PRIMARY KEY(job_id, name))""")


def _m7(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS pools(
        id TEXT PRIMARY KEY, collection_id TEXT, profile_id TEXT, profile_revision INTEGER,
        policy_json TEXT, desired INTEGER, minimum INTEGER, reserve INTEGER, state TEXT,
        deficit_reason TEXT, next_attempt_at REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS pool_member(
        pool_id TEXT, endpoint_id TEXT, state TEXT, admitted_at REAL, released_at REAL,
        PRIMARY KEY(pool_id, endpoint_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS schedules(
        id TEXT PRIMARY KEY, pool_id TEXT, kind TEXT, interval_minutes REAL, window_json TEXT,
        timezone TEXT, quiet_hours_json TEXT, budgets_json TEXT, next_run_at REAL, enabled INTEGER)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS schedule_run(
        id TEXT PRIMARY KEY, schedule_id TEXT, started_at REAL, finished_at REAL, state TEXT,
        counters_json TEXT)""")


def _m8(conn, context):
    # verifier/verifier_salt/verifier_algo hold a one-way verifier, never the key.
    conn.execute("""CREATE TABLE IF NOT EXISTS api_keys(
        id TEXT PRIMARY KEY, prefix TEXT NOT NULL, name TEXT, purpose TEXT, created_at REAL,
        expires_at REAL, last_used_at REAL, revoked_at REAL, permissions_json TEXT NOT NULL,
        resource_scope_json TEXT NOT NULL, rate_limit_json TEXT, concurrency_json TEXT,
        rotation_grace_until REAL, verifier TEXT NOT NULL, verifier_salt TEXT NOT NULL,
        verifier_algo TEXT NOT NULL)""")


def _m9(conn, context):
    # Profiles stayed content-addressed, so `id` is the digest of the config and the
    # backfill is a fact rather than an invention. The name stays NULL: a legacy
    # profile has no name and F02 forbids making one up.
    for column, declaration in (
        ("name", "TEXT"),
        ("revision", "INTEGER NOT NULL DEFAULT 1"),
        ("parent_id", "TEXT"),
        ("digest", "TEXT NOT NULL DEFAULT ''"),
        ("created_at", "REAL"),
        ("archived_at", "REAL"),
        ("is_default", "INTEGER NOT NULL DEFAULT 0"),
    ):
        _add_column(conn, "profiles", column, declaration)
    conn.execute("UPDATE profiles SET digest = id WHERE digest = ''")


def _m10(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS audit_log(
        at REAL NOT NULL, key_id TEXT, operation TEXT NOT NULL, object_kind TEXT, object_id TEXT,
        scope_json TEXT, result TEXT, error_code TEXT)""")


def _m11(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS export_artifact(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, collection_id TEXT, profile_id TEXT,
        profile_revision INTEGER, generation TEXT, published_at REAL, expires_at REAL,
        state TEXT, reason_code TEXT, manifest_json TEXT)""")


def _m12(conn, context):
    conn.execute("""CREATE TABLE IF NOT EXISTS import_batch(
        id TEXT PRIMARY KEY, collection_id TEXT, created_at REAL, state TEXT, report_json TEXT,
        revision INTEGER)""")


#: The `results` columns, in the order the rebuild statements use them.
RESULTS_NEW_COLUMNS = (
    "profile", "proxy", "payload", "observation_id", "endpoint_id", "access_id",
    "access_revision", "profile_id", "profile_revision", "checked_at", "valid_until",
    "error_code", "error_stage", "job_id",
)
#: The key migration 13 built.  Kept verbatim: it is the key an existing 13/14
#: database carries, and migration 15 reads it to decide whether it still has to work.
RESULTS_NEW_KEY = ("profile_id", "profile_revision", "access_id", "access_revision",
                   "endpoint_id", "job_id")
#: The key of one measurement of record.  A row is the address, not the run: two
#: access revisions of one address are two rows, a repeat check in a new job is
#: the *same* row -- `job_id` stays a column naming the last job that measured the
#: address, and the per-job item lives in `job_item(job_id, item_id)`.
RESULTS_KEY = ("profile_id", "profile_revision", "access_id", "access_revision", "endpoint_id")
RESULTS_NEW_SQL = """CREATE TABLE results_new(
    profile TEXT NOT NULL,
    proxy TEXT NOT NULL,
    payload TEXT NOT NULL,
    observation_id TEXT REFERENCES observations(id),
    endpoint_id TEXT NOT NULL REFERENCES endpoints(id),
    access_id TEXT NOT NULL DEFAULT '',
    access_revision INTEGER NOT NULL DEFAULT 0,
    profile_id TEXT NOT NULL DEFAULT '',
    profile_revision INTEGER NOT NULL DEFAULT 0,
    checked_at REAL,
    valid_until REAL,
    error_code TEXT,
    error_stage TEXT,
    job_id TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(profile_id, profile_revision, access_id, access_revision, endpoint_id, job_id))"""
#: The rebuilt table of migration 15: one row per address per profile and access.
RESULTS_KEY_SQL = RESULTS_NEW_SQL.replace(
    "PRIMARY KEY(profile_id, profile_revision, access_id, access_revision, endpoint_id, job_id)",
    "PRIMARY KEY(profile_id, profile_revision, access_id, access_revision, endpoint_id)")


def _m13(conn, context):
    """The rebuild SQLite cannot avoid: a PRIMARY KEY cannot be altered otherwise.

    Legacy rows are backfilled from their own `profile`/`proxy` values, so a past
    measurement keeps a real endpoint row. The key columns are NOT NULL, so two
    access revisions of one address cannot collapse into one row, which is what F04
    requires. Migration 15 narrows the key further, to one row per address.
    Re-running on an already rebuilt table is a no-op (§3.3).

    The backfill has to reach the layer that is actually checked.  `export()` and the
    GUI table read `results.payload` and never the identity columns, so a payload left
    untouched made every historic row fail admission on a scope it was never measured
    in -- the migration claimed the rows stayed "readable" while nothing could read
    them.  The identity is therefore written into the payload too, and only
    where it is recoverable from the legacy file itself: `proxy`, `profile` and the
    legacy collection the candidates were imported into.  What a 2.x file simply does
    not record -- the network the check ran on, a lifetime -- is left absent on
    purpose; admission then refuses the row with that true reason instead of a scope
    mismatch, and the user's remedy is a recheck.
    """
    if tuple(primary_key(conn, "results")) == RESULTS_NEW_KEY:
        return
    now = context.now
    # `endpoint_id` carries a foreign key, so every backfilled value must already
    # exist. Addresses measured before `endpoints` existed become honest new rows.
    conn.execute(
        "INSERT OR IGNORE INTO endpoints(id, canonical, first_seen_at, last_seen_at)"
        " SELECT endpoint_id(proxy), proxy, ?, ? FROM results"
        " WHERE endpoint_id IS NULL OR endpoint_id = '' GROUP BY proxy", (now, now))
    conn.execute("UPDATE results SET endpoint_id = endpoint_id(proxy)"
                 " WHERE endpoint_id IS NULL OR endpoint_id = ''")
    conn.execute("UPDATE results SET profile_id = profile WHERE profile_id IS NULL OR profile_id = ''")
    conn.execute("UPDATE results SET access_id = '' WHERE access_id IS NULL")
    conn.execute("UPDATE results SET job_id = '' WHERE job_id IS NULL")
    conn.execute("UPDATE results SET access_revision = 0 WHERE access_revision IS NULL")
    conn.execute("UPDATE results SET profile_revision = 0 WHERE profile_revision IS NULL")
    # A pre-`profiles`-revisions file has exactly one revision of a profile -- its
    # config digest -- so revision 1 is a fact about the file, not a guess.  A 2.x
    # measurement had no access identity at all, so the credential-free public one is
    # the only identity the file can attest to.  A file that *does* carry access rows
    # keeps its empty access columns: which credential measured that address was
    # never recorded, and admission has to say exactly that.
    conn.execute("UPDATE results SET profile_revision = 1 WHERE profile_revision = 0")
    if not _has_accesses(conn):
        conn.execute("UPDATE results SET access_id = ? WHERE access_id = ''", (PUBLIC_ACCESS_ID,))
        conn.execute("UPDATE results SET access_revision = 1 WHERE access_revision = 0")
    column_list = ", ".join(_ident(name) for name in RESULTS_NEW_COLUMNS)
    conn.execute(RESULTS_NEW_SQL)
    conn.execute(f"INSERT INTO results_new ({column_list}) SELECT {column_list} FROM results")
    conn.execute("DROP TABLE results")
    conn.execute("ALTER TABLE results_new RENAME TO results")
    _backfill_payload_identity(conn)


def _backfill_payload_identity(conn):
    """Copy the recovered identity of a legacy row into its payload.

    Only keys that are absent are filled, so a row a later version already wrote is
    left exactly as it is.  ``network_id`` and ``valid_until`` are deliberately not
    in the list: inventing either would be a measurement this program never made.
    """
    rows = conn.execute(
        "SELECT rowid, proxy, payload, profile_id, profile_revision, access_id,"
        " access_revision, endpoint_id FROM results").fetchall()
    legacy = _legacy_members(conn)
    updates = []
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        recovered = {"proxy": row["proxy"], "profile_id": row["profile_id"],
                     "profile_revision": row["profile_revision"],
                     "access_id": row["access_id"],
                     "access_revision": row["access_revision"]}
        if row["endpoint_id"] in legacy:
            # The address was in the legacy candidate list, so the collection those
            # candidates were imported into is the one it was collected for.
            recovered["collection_id"] = LEGACY_COLLECTION_ID
        filled = {name: value for name, value in recovered.items()
                  if payload.get(name) in (None, "")}
        if not filled:
            continue
        payload.update(filled)
        updates.append((json.dumps(payload, ensure_ascii=False), row["rowid"]))
    if updates:
        conn.executemany("UPDATE results SET payload=? WHERE rowid=?", updates)


def _legacy_members(conn):
    """Endpoint ids the legacy `collect` run put into the legacy collection."""
    if not _table_exists(conn, "membership"):
        return frozenset()
    return frozenset(row[0] for row in conn.execute(
        "SELECT endpoint_id FROM membership WHERE collection_id=?", (LEGACY_COLLECTION_ID,)))


def _has_accesses(conn):
    """Whether the file records access identities at all."""
    if not _table_exists(conn, "accesses"):
        return False
    return conn.execute("SELECT 1 FROM accesses LIMIT 1").fetchone() is not None


def _m14(conn, context):
    for statement in (
        "CREATE INDEX IF NOT EXISTS results_profile_valid_until ON results(profile_id, valid_until)",
        "CREATE INDEX IF NOT EXISTS results_access ON results(access_id, access_revision)",
        "CREATE INDEX IF NOT EXISTS results_endpoint_checked ON results(endpoint_id, checked_at DESC)",
        "CREATE INDEX IF NOT EXISTS membership_endpoint ON membership(endpoint_id)",
        # §3.3 asks for checked_at here, but migration 4 gives observations
        # started_at/finished_at and §3.2 allows indexes only over existing columns.
        "CREATE INDEX IF NOT EXISTS observations_endpoint_started ON observations(endpoint_id, started_at DESC)",
        "CREATE INDEX IF NOT EXISTS job_item_state ON job_item(job_id, state)",
        "CREATE INDEX IF NOT EXISTS endpoints_canonical ON endpoints(canonical)",
        "CREATE INDEX IF NOT EXISTS api_keys_prefix ON api_keys(prefix)",
    ):
        conn.execute(statement)


def _collapse_payload(newest, group):
    """The newest payload plus the summed history of the rows it replaces.

    Collapsing must not forget what was measured: `checks`/`passes` are the counters
    ranked.csv and the GUI publish, so they are added over the whole group while the
    verdict itself stays the newest one.
    """
    if len(group) < 2:
        return newest["payload"]
    try:
        row = json.loads(newest["payload"])
    except (TypeError, ValueError):
        return newest["payload"]
    if not isinstance(row, dict):
        return newest["payload"]
    checks = passes = 0
    bounds = {"first_checked": None, "last_ok": None}
    for item in group:
        try:
            body = json.loads(item["payload"])
        except (TypeError, ValueError):
            continue
        history = body.get("history") if isinstance(body, dict) else None
        if not isinstance(history, dict):
            continue
        try:
            checks += int(history.get("checks") or 0)
            passes += int(history.get("passes") or 0)
        except (TypeError, ValueError):
            continue
        for field, better in (("first_checked", min), ("last_ok", max)):
            value = history.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            current = bounds[field]
            if current is None or better(value, current):
                bounds[field] = value
    if not checks and not passes:
        return newest["payload"]
    first_checked, last_ok = bounds["first_checked"], bounds["last_ok"]
    row["history"] = {"checks": checks, "passes": passes, "first_checked": first_checked,
                      "last_ok": last_ok}
    return json.dumps(row, ensure_ascii=False)


def _m15(conn, context):
    """One row per address: a generation is a set of addresses, not of measurements.

    With `job_id` still in the key a repeat check left a second row of the same
    address standing beside the first, every consumer judged the rows independently,
    and the endpoint appeared twice in every artifact (F28, §7.10). It also meant a
    fresh failure could not cancel the older success: the failed row was rejected
    while the stale one kept its own, unexpired `valid_until`.

    The newest measurement of an address therefore *replaces* the row -- the
    per-check history it carried is summed in, so nothing measured is lost -- and
    `job_id` remains a column naming the last job that touched the address. The
    per-job item is not here: it is `job_item(job_id, item_id)`, and a repeat check
    in a new job still creates a new item there.
    """
    if tuple(primary_key(conn, "results")) == RESULTS_KEY:
        return
    column_list = ", ".join(_ident(name) for name in RESULTS_NEW_COLUMNS)
    keep = {}
    for raw in conn.execute(f"SELECT rowid, {column_list} FROM results").fetchall():
        values = dict(zip(RESULTS_NEW_COLUMNS, raw[1:]))
        key = tuple(values.get(name) for name in RESULTS_KEY)
        rank = (values.get("checked_at") if isinstance(values.get("checked_at"), (int, float))
                else float("-inf"), raw[0])
        current = keep.get(key)
        if current is None or rank > current[0]:
            keep[key] = (rank, values, [values])
        else:
            current[2].append(values)
    conn.execute(RESULTS_KEY_SQL)
    placeholders = ", ".join("?" * len(RESULTS_NEW_COLUMNS))
    for _key, (_rank, newest, group) in keep.items():
        values = dict(newest)
        values["payload"] = _collapse_payload(newest, group)
        conn.execute(f"INSERT OR REPLACE INTO results_new ({column_list})"
                     f" VALUES ({placeholders})",
                     tuple(values.get(name) for name in RESULTS_NEW_COLUMNS))
    conn.execute("DROP TABLE results")
    conn.execute("ALTER TABLE results_new RENAME TO results")
    # Renaming rebuilds the table, so migration 14's indexes over `results` went with
    # the old one.  Re-create exactly those three; the rest are on other tables.
    for statement in (
        "CREATE INDEX IF NOT EXISTS results_profile_valid_until ON results(profile_id, valid_until)",
        "CREATE INDEX IF NOT EXISTS results_access ON results(access_id, access_revision)",
        "CREATE INDEX IF NOT EXISTS results_endpoint_checked ON results(endpoint_id, checked_at DESC)",
    ):
        conn.execute(statement)


# ---------------------------------------------------------------------------
# source desk, schedule runtime, scope exclusions (migrations 16..18)
# ---------------------------------------------------------------------------

#: The tables the source desk and the source views are written against.
#:
#: `source_feed` and `membership_source` are :data:`sourcedesk.REQUESTED_DDL`
#: verbatim.  That constant is the contract between the module and the
#: migrator, and it has to stay a
#: string nobody outside this file executes -- so the shape is repeated here and
#: `tests/proxies/sources/test_area_ddl_sourcedesk.py` compares the migrated table against a
#: database built from the constant itself, so the two cannot drift.
#:
#: The other five come from the generation DDL of the sources branch, moved
#: here as migrations instead of an `executescript` in that branch's `open_db`
#: One translation was applied: the branch keys its rows by the
#: address *string* (`source_generation_entry(generation_id, proxy)`), while
#: the shared contract makes `endpoints(id, canonical)` the one address entity, so
#: that column is `endpoint_id`.
#:
#: Foreign keys are declared only where the parent is unconditionally written
#: first: a generation exists before its entries, an observation before the
#: generation that cites it.  `membership_source` deliberately has none -- the
#: declared DDL has none, and `SourceDesk.apply_plan` writes the *canonical
#: address* it got from `ImportedEndpoint.endpoint` into `endpoint_id`, so a
#: reference to `endpoints(id)` would reject the module's own writes.  That
#: two-address-models conflict belongs to `proxies/sources/desk.py`, not to a constraint invented here.
SOURCE_TABLES_DDL = (
    """CREATE TABLE IF NOT EXISTS source_observation(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        endpoint_id TEXT NOT NULL,
        started_at REAL NOT NULL,
        ended_at REAL,
        http_state TEXT NOT NULL,
        parse_state TEXT NOT NULL,
        cache_state TEXT NOT NULL,
        outcome TEXT NOT NULL,
        status INTEGER,
        attempts INTEGER NOT NULL DEFAULT 0,
        pages INTEGER NOT NULL DEFAULT 0,
        bytes INTEGER NOT NULL DEFAULT 0,
        received INTEGER NOT NULL DEFAULT 0,
        recognized INTEGER NOT NULL DEFAULT 0,
        accepted INTEGER NOT NULL DEFAULT 0,
        rejected INTEGER NOT NULL DEFAULT 0,
        duplicate INTEGER NOT NULL DEFAULT 0,
        duplicates_existing INTEGER NOT NULL DEFAULT 0,
        blocked INTEGER NOT NULL DEFAULT 0,
        new_endpoints INTEGER NOT NULL DEFAULT 0,
        partial INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        retryable INTEGER NOT NULL DEFAULT 0,
        body_sha256 TEXT,
        fallback_used INTEGER NOT NULL DEFAULT 0,
        profile_digest TEXT,
        retry_after REAL,
        UNIQUE(run_id, source_id, endpoint_id))""",
    """CREATE TABLE IF NOT EXISTS source_generation(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_id TEXT NOT NULL,
        observation_id INTEGER REFERENCES source_observation(id),
        state TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 0,
        last_good INTEGER NOT NULL DEFAULT 0,
        created_at REAL NOT NULL,
        record_count INTEGER NOT NULL DEFAULT 0,
        estimated_bytes INTEGER NOT NULL DEFAULT 0,
        profile_digest TEXT,
        endpoint_url TEXT)""",
    """CREATE TABLE IF NOT EXISTS source_generation_entry(
        generation_id INTEGER NOT NULL REFERENCES source_generation(id),
        endpoint_id TEXT NOT NULL,
        metadata_json TEXT,
        PRIMARY KEY(generation_id, endpoint_id)) WITHOUT ROWID""",
    """CREATE TABLE IF NOT EXISTS source_state(
        source_id TEXT NOT NULL,
        endpoint_id TEXT NOT NULL,
        final_url TEXT,
        etag TEXT,
        last_modified TEXT,
        last_attempt_at REAL,
        last_success_at REAL,
        last_body_at REAL,
        last_304_at REAL,
        current_generation INTEGER,
        last_good_generation INTEGER,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        backoff_until REAL,
        quarantine_until REAL,
        retry_after REAL,
        last_error TEXT,
        profile_digest TEXT,
        PRIMARY KEY(source_id, endpoint_id)) WITHOUT ROWID""",
    """CREATE TABLE IF NOT EXISTS source_identity(
        source_id TEXT PRIMARY KEY,
        family_id TEXT,
        publisher_id TEXT,
        metadata_json TEXT)""",
    """CREATE TABLE IF NOT EXISTS source_feed(
        source_id TEXT NOT NULL,
        collection_id TEXT NOT NULL,
        mode TEXT NOT NULL,
        url_ref TEXT NOT NULL,
        public_url TEXT NOT NULL,
        source_format TEXT NOT NULL,
        adapter_kind TEXT,
        adapter_profile TEXT,
        header_refs_json TEXT NOT NULL,
        access_ref TEXT,
        access_id TEXT,
        access_revision INTEGER NOT NULL DEFAULT 1,
        etag TEXT,
        last_modified TEXT,
        body_sha256 TEXT,
        active_json TEXT NOT NULL,
        last_good_json TEXT NOT NULL,
        last_attempt_at REAL,
        last_success_at REAL,
        last_good_at REAL,
        last_validated_at REAL,
        expires_at REAL,
        next_attempt_at REAL,
        retry_after REAL,
        quarantine_until REAL,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        last_outcome TEXT,
        last_error TEXT,
        PRIMARY KEY(source_id, collection_id))""",
    """CREATE TABLE IF NOT EXISTS membership_source(
        collection_id TEXT NOT NULL,
        endpoint_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        origin TEXT NOT NULL,
        added_at REAL NOT NULL,
        last_seen_at REAL,
        PRIMARY KEY(collection_id, endpoint_id, source_id)) WITHOUT ROWID""",
)

#: Indexes over the source tables.  The first two are the ones
#: :data:`sourcedesk.REQUESTED_DDL` declares; the rest serve the reads that
#: `source_management` actually issues (`history()` and `cache_state()` are
#: `WHERE source_id=? ORDER BY id DESC LIMIT n`, and `runtime_snapshot()` counts
#: per `source_id`) -- without them those are full scans of a table that grows
#: with every fetch.
SOURCE_INDEXES = (
    "CREATE INDEX IF NOT EXISTS membership_source_by_source ON membership_source(collection_id, source_id)",
    "CREATE INDEX IF NOT EXISTS source_feed_by_collection ON source_feed(collection_id)",
    "CREATE INDEX IF NOT EXISTS source_observation_by_source ON source_observation(source_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS source_generation_by_source ON source_generation(source_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS source_generation_by_observation ON source_generation(observation_id)",
    "CREATE INDEX IF NOT EXISTS source_state_by_source ON source_state(source_id)",
    "CREATE INDEX IF NOT EXISTS membership_source_by_endpoint ON membership_source(collection_id, endpoint_id)",
)


def _m16(conn, context):
    """The seven tables the source desk and the source views are written against.

    Purely additive: eight `CREATE ... IF NOT EXISTS` and no read of an existing
    row, so the cost does not depend on how much the file already holds and
    re-running it on a migrated database writes nothing.
    """
    for statement in SOURCE_TABLES_DDL + SOURCE_INDEXES:
        conn.execute(statement)


#: Columns `schedules` needs so that a pause and a period budget survive a
#: restart, plus the spec columns `SqliteScheduleStore.save_spec` writes only
#: when they exist (the same names are the scheduler's own
#: `REQUESTED_COLUMNS`).
#:
#: `paused` and `counters_json` are the two the contract is really about: without
#: them a restart hands the whole daily limit back, so the user reads a
#: counter, trusts it, and gets more than the limit allows.
SCHEDULE_RUNTIME_COLUMNS = (
    ("last_run_at", "REAL"),
    ("paused", "INTEGER NOT NULL DEFAULT 0"),
    ("pause_reason", "TEXT"),
    ("resume_at", "REAL"),
    ("dst_policy", "TEXT"),
    ("catch_up", "INTEGER NOT NULL DEFAULT 0"),
    ("max_catch_up", "INTEGER NOT NULL DEFAULT 1"),
    ("wake_gap_s", "REAL"),
    ("power_json", "TEXT"),
    ("notify_json", "TEXT"),
    ("notifications_json", "TEXT"),
    ("counters_json", "TEXT"),
    ("updated_at", "REAL"),
)
#: The same for one recorded run: why it was due and whether it was missed.
SCHEDULE_RUN_COLUMNS = (
    ("reason", "TEXT"),
    ("missed", "INTEGER NOT NULL DEFAULT 0"),
)


def _m17(conn, context):
    """`schedules` learns the pause and the budget it has been writing nowhere.

    Additive, and `_add_column` makes it a no-op per column, so a file that a
    later build already carries them is left exactly as it is.  The defaults are
    the honest ones for a row that was saved before this migration: not paused,
    no counters spent, no grid anchor -- never a paused-looking 0 that would
    hide the fact.
    """
    for column, declaration in SCHEDULE_RUNTIME_COLUMNS:
        _add_column(conn, "schedules", column, declaration)
    for column, declaration in SCHEDULE_RUN_COLUMNS:
        _add_column(conn, "schedule_run", column, declaration)


#: A scope exclusion removes an address from the user's own scope -- not from
#: the database, and not from the global denylist
#: (`source-system-design.ru.md` §12.3: "Scan/export exclude them, but the data
#: is not deleted").  The GUI keeps these in a sidecar precisely because no such
#: table existed; the three routes it serves need `scope`, `source`, address,
#: time and the exclusive flag.
#:
#: `exclusive` and `shared` are one fact under two names: the GUI stores
#: `shared` and reasons about "exclusive addresses", and a reader of either name
#: must get the truth, so a CHECK makes a contradictory row unstorable.  The
#: foreign sources branch has the same table without the last three columns and
#: the same key, so the names stay compatible.
SCOPE_EXCLUSION_DDL = (
    """CREATE TABLE IF NOT EXISTS candidate_scope_exclusion(
        proxy TEXT NOT NULL,
        reason TEXT,
        source_id TEXT,
        scope_digest TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL,
        expires_at REAL,
        as_seen TEXT,
        exclusive INTEGER NOT NULL DEFAULT 1,
        shared INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(proxy, scope_digest),
        CHECK(exclusive <> shared)) WITHOUT ROWID""",
    "CREATE INDEX IF NOT EXISTS candidate_scope_exclusion_by_source"
    " ON candidate_scope_exclusion(source_id)",
    "CREATE INDEX IF NOT EXISTS candidate_scope_exclusion_by_scope"
    " ON candidate_scope_exclusion(scope_digest, created_at)",
)


def _m18(conn, context):
    """`candidate_scope_exclusion`: what the GUI kept in a JSON sidecar.

    Additive, and an exclusion is a statement about the user's scope, never
    about the address: the row is created here and no row of `candidates`,
    `membership` or `membership_source` is touched, so undo is a delete and
    another source's membership is unaffected by construction.
    """
    for statement in SCOPE_EXCLUSION_DDL:
        conn.execute(statement)


def _m19(conn, context):
    """Keep schedule runtime, execution scope and editable metadata."""
    _add_column(conn, "schedules", "activated_at", "REAL")
    _add_column(conn, "schedules", "skipped", "INTEGER NOT NULL DEFAULT 0")
    _add_column(conn, "schedules", "catch_up_grace_s", "REAL NOT NULL DEFAULT 0")
    _add_column(conn, "schedules", "name", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "schedules", "revision", "INTEGER NOT NULL DEFAULT 1")
    _add_column(conn, "schedules", "action", "TEXT NOT NULL DEFAULT ''")
    _add_column(conn, "schedules", "collection_id", "TEXT")


def _m20(conn, context):
    """Collections learn a revision; the audit log gets its time index.

    ``PATCH /v1/collections/{id}`` needs ``If-Match``, and a collection had
    nothing to compare it with, so every rename was refused.  Existing rows
    start at revision 1, the value a reader of an old file sees.  The index
    lets the audit retention delete the oldest rows without a full scan.
    Both changes are additive.
    """
    _add_column(conn, "collections", "revision", "INTEGER NOT NULL DEFAULT 1")
    conn.execute("CREATE INDEX IF NOT EXISTS audit_log_at ON audit_log(at)")


def _m21(conn, context):
    """Preserve measured exits apart from endpoint metadata and the pool count unit.

    Old measurements have no trusted lookup snapshot. Never reinterpret them
    with a newer country file or rewrite a potentially very large history.
    Pool units, in contrast, are determined by their saved policy alone.
    """
    _add_column(conn, "endpoints", "hosting_basis", "TEXT")
    for name in ("exit_ip", "exit_country", "exit_country_source"):
        _add_column(conn, "observations", name, "TEXT")
    _add_column(conn, "observations", "exit_country_at", "REAL")
    if _add_column(conn, "pools", "quota_basis", "TEXT"):
        from proxy_workbench.gateway.rotation.pools import Policy, PoolError
        for key, raw in conn.execute("SELECT id, policy_json FROM pools WHERE policy_json IS NOT NULL"):
            try:
                policy = json.loads(raw)
                if not isinstance(policy, dict):
                    continue
                basis = Policy.from_dict(policy).quota_basis
            except (TypeError, ValueError, PoolError, OverflowError, RecursionError):
                continue
            conn.execute("UPDATE pools SET quota_basis=? WHERE id=?", (basis, key))


MIGRATIONS = (
    Migration(0, "application_id_and_journal", _m0),
    Migration(1, "endpoints", _m1),
    Migration(2, "collections_and_membership", _m2),
    Migration(3, "accesses", _m3),
    Migration(4, "observations", _m4),
    Migration(5, "results_columns_and_write_guard", _m5),
    Migration(6, "jobs", _m6),
    Migration(7, "pools_and_schedules", _m7),
    Migration(8, "api_keys", _m8),
    Migration(9, "profile_revisions", _m9),
    Migration(10, "audit_log", _m10),
    Migration(11, "export_artifacts", _m11),
    Migration(12, "import_batches", _m12),
    Migration(13, "results_rebuild", _m13),
    Migration(14, "indexes", _m14),
    Migration(15, "results_one_row_per_address", _m15),
    Migration(16, "source_tables", _m16),
    Migration(17, "schedule_runtime_columns", _m17),
    Migration(18, "candidate_scope_exclusion", _m18),
    Migration(19, "schedule_activation_and_catch_up", _m19),
    Migration(20, "collection_revision_and_audit_index", _m20),
    Migration(21, "measured_exit_geography_and_pool_quota", _m21),
)

#: Migrations that rewrite data they did not create: a `DROP TABLE` plus a copy, so
#: the old rows are gone for good and a mistake is not reversible from the file
#: itself.  Any update that runs one of these takes a technical backup with a
#: manifest *first* -- whatever `user_version` the file happens to carry, not only a
#: legacy file at version 0 (F24, defect "backup only for user_version == 0").
DESTRUCTIVE_MIGRATIONS = frozenset({13, 15})

assert tuple(migration.version for migration in MIGRATIONS) == tuple(range(SCHEMA_VERSION + 1))


# ---------------------------------------------------------------------------
# schema checks and startup
# ---------------------------------------------------------------------------


def _reject_newer_schema(user_version):
    if user_version > SCHEMA_VERSION:
        raise DbVersionError(
            E_VERSION_AHEAD,
            f"database is at version {user_version}, this program knows {SCHEMA_VERSION}. "
            "Open a compatible pre-migration backup in a new data folder or use a newer program.")


def assert_current(conn):
    """Refuse to work with a database that is not exactly at :data:`SCHEMA_VERSION`."""
    user_version, application_id = read_header(conn)
    if application_id not in (0, APPLICATION_ID):
        raise DbForeignError(E_FOREIGN_DB, "application_id belongs to another application")
    _reject_newer_schema(user_version)
    if user_version < SCHEMA_VERSION:
        raise DbVersionError(
            E_MIGRATION_FAILED, f"database is at version {user_version}, migrate() it first")
    return user_version


# A read-only search may use this optional index after a tracked measurement.
# Malformed / non-canonical legacy labels still need Python's strip and upper.
# Keep them together in a separate bucket instead of silently skipping them.
COUNTRY_BUCKET = "CASE WHEN {field} GLOB '[A-Z][A-Z]' THEN {field} ELSE '' END"
COUNTRY_ROWS = "{field} IS NOT NULL AND {field} != ''"
COUNTRY_INDEX = ("CREATE INDEX candidate_country_lookup ON candidate_meta("
                 + COUNTRY_BUCKET.format(field='country') + ",proxy,country) WHERE "
                 + COUNTRY_ROWS.format(field='country'))


def ensure_observation_lookup(conn):
    """Prepare optional query indexes on the first tracked measurement write.

    Resolving the access for each address otherwise scans every access ever
    recorded. The index carries no uniqueness constraint or new data fields.
    Build it inside the writer's transaction, including on existing v20 files,
    without changing which versions can open the database.
    """
    # Embedders can supply a connection with the tables already installed
    # but no version header. Leave its schema entirely to the caller.
    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
        return
    assert_current(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS accesses_by_endpoint ON accesses(endpoint_id)")
    conn.execute(COUNTRY_INDEX.replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ", 1))


def migration_workspace_bytes(version, size):
    """Space guard shared with the stopped-profile preview, excluding the snapshot."""
    rebuild = any(step >= version for step in DESTRUCTIVE_MIGRATIONS)
    return 1024 * 1024 + (size if rebuild else 0)


def migrate(path, *, backup_dir=None, app_version=None, now=None, create=True):
    """Upgrade an existing schema only after a verified, restorable snapshot.

    Read the header before opening a writer, which would switch the journal to
    WAL even if we then refused the file. Each numbered migration commits its
    DDL, journal row and version together. No backup is needed on first install
    or if the database is already current.
    """
    return _startup(path, return_connection=False, backup_dir=backup_dir, app_version=app_version,
                    now=now, create=create)


def open_db(path, **kwargs):
    """Drop-in replacement for the unversioned ``open_db``: connection + report."""
    return _startup(path, return_connection=True, **kwargs)


def _startup(path, *, return_connection, backup_dir=None, app_version=None, now=None, create=True):
    path = _source_database(path)
    try:
        if not path.parent.is_dir():
            if not create:
                raise DbError(E_PATH_CONFLICT, "database file does not exist", path=path)
            path.parent.mkdir(parents=True, exist_ok=True)
        # Each migration commits separately. Even the initial header check
        # must wait, or a peer can back up a half-installed schema.
        with db_startup.locked(path):
            report, identity = _migrate(path, backup_dir, app_version, _now(now), create)
            if not return_connection:
                return report
            conn = _connect(path, expected=(identity, (report.schema_version, report.application_id)))
            try:
                assert_current(conn)
            except BaseException:
                conn.close()
                raise
            return conn, report
    except (OSError, sqlite3.Error) as exc:
        raise DbError(E_MIGRATION_FAILED, str(exc), path=path) from exc


def _migrate(path, backup_dir, app_version, now, create):
    try:
        identity = path.stat()
    except FileNotFoundError:
        identity = None
    if identity and not stat.S_ISREG(identity.st_mode):
        raise DbError(E_PATH_CONFLICT, "database must be a regular file", path=path)
    existed = identity is not None and identity.st_size > 0
    if not existed and not create:
        raise DbError(E_PATH_CONFLICT, "database file does not exist", path=path)

    user_version, application_id = probe(path) if existed else (0, 0)
    if application_id not in (0, APPLICATION_ID):
        raise DbForeignError(
            E_FOREIGN_DB, f"application_id {application_id} does not belong to this package")
    _reject_newer_schema(user_version)
    if existed and not os.path.samestat(identity, path.stat()):
        raise DbError(E_MIGRATION_FAILED, "database file changed during startup", path=path)
    if existed and user_version == SCHEMA_VERSION:
        return MigrationReport(str(path), "current", user_version, SCHEMA_VERSION,
                               application_id, (), None, 0), identity

    # Allow for schema pages and the migration journal. Rebuilds can need
    # another database's worth of space. Recheck after the backup, which can
    # be on the same filesystem. SQLite still handles concurrent disk usage.
    workspace = migration_workspace_bytes(user_version, database_bytes(path) if existed else 0)
    _require_space(path.parent, workspace)
    backup = None
    if existed:
        backup = create_backup(path, backup_dir or path.parent / BACKUP_DIRNAME,
                               reason="pre-migration", app_version=app_version, now=now, verify=True)
        _require_space(path.parent, workspace)
        if (backup.schema_version, backup.application_id) != (user_version, application_id):
            raise DbError(E_MIGRATION_FAILED, "database version changed during backup", path=path)
        if not os.path.samestat(identity, path.stat()):
            raise DbError(E_MIGRATION_FAILED, "database file changed during backup", path=path)

    if identity is None:
        # A plain SQLite opener (including the API key manager) may already
        # have created an empty file. Never adopt a nonempty one unexamined.
        try:
            path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        identity = path.stat()
        if not stat.S_ISREG(identity.st_mode) or identity.st_size:
            raise DbError(E_MIGRATION_FAILED, "database appeared during startup", path=path)
    header = user_version, application_id
    conn = _connect(path, expected=(identity, header))
    try:
        context = _MigrationContext(now=now, app_version=app_version, backup=backup)
        applied = []
        for migration in MIGRATIONS:
            if migration.version < user_version:
                continue
            try:
                conn.execute("BEGIN IMMEDIATE")
                _check_startup(conn, path, identity, header)
                migration.apply(conn, context)
                # The boundary migration runs again on upgrades. Keep its
                # original timestamp, app version and pre-upgrade backup path.
                conn.execute(
                    "INSERT INTO schema_migrations"
                    "(version, applied_at, app_version, backup_path) VALUES (?,?,?,?) "
                    "ON CONFLICT(version) DO NOTHING",
                    (migration.version, now, app_version, backup.path if backup else None))
                conn.execute(f"PRAGMA user_version={migration.version}")
                conn.execute("COMMIT")
                header = (migration.version, APPLICATION_ID if migration.version == 0 else header[1])
            except sqlite3.Error as exc:
                # SQLITE_FULL may have already rolled back the transaction.
                if conn.in_transaction:
                    with suppress(sqlite3.Error):
                        conn.execute("ROLLBACK")
                raise DbError(E_MIGRATION_FAILED,
                              f"migration {migration.version} ({migration.name}) failed: {exc}",
                              path=path) from exc
            applied.append((migration.version, migration.name))

        status = "created" if (not existed and applied) else ("migrated" if applied else "current")
        _check_startup(conn, path, identity, header)
        return MigrationReport(str(path), status, user_version, SCHEMA_VERSION, header[1],
                               tuple(applied), backup, context.legacy_candidates), identity
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# SQLite snapshots and file helpers
# ---------------------------------------------------------------------------


def write_json(path, payload):
    """Write JSON atomically, so an interrupted run leaves no half-written manifest."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)
    return str(path)


def read_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path):
    """Hash backups with a single reusable buffer, regardless of file size."""
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _matching_snapshot(reader, copy):
    """Check all schema objects, declared values, hidden rowids and sequence counters."""
    if read_header(reader) != read_header(copy) or copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        return False

    def equal(sql):
        left = map(tuple, reader.execute(sql))
        right = map(tuple, copy.execute(sql))
        return all(a == b for a, b in zip_longest(left, right))

    if not equal("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"):
        return False
    if _table_exists(reader, "sqlite_sequence") and not equal("SELECT name, seq FROM sqlite_sequence ORDER BY name"):
        return False
    for table in tables(reader):
        name = '"' + table.replace('"', '""') + '"'
        # Scan the table B-tree in key order without sorting or materializing
        # the database. WITHOUT ROWID tables already contain their whole key.
        fields = {row[1].lower() for row in reader.execute(f"PRAGMA table_info({name})")}
        rowid = next((key for key in ("_rowid_", "rowid", "oid") if key not in fields), None)
        projection = "*"
        if rowid:
            try:
                reader.execute(f"SELECT {rowid} FROM {name} LIMIT 0")
            except sqlite3.OperationalError as exc:
                if "no such column" not in str(exc):
                    raise
            else:
                projection = f"{rowid}, *"
        if not equal(f"SELECT {projection} FROM {name} NOT INDEXED"):
            return False
    return True


def _clean_snapshot(reader, target):
    """Rebuild only a disposable copy of the pinned SQLite read transaction."""
    page_size = reader.execute("PRAGMA page_size").fetchone()[0]
    pages = reader.execute("PRAGMA page_count").fetchone()[0]
    free = reader.execute("PRAGMA freelist_count").fetchone()[0]
    # The physical copy includes free pages. The rebuild needs room for the
    # live data alongside it. Both files stay on the destination filesystem.
    rebuild_pages = pages - free if sqlite3.sqlite_version_info >= (3, 27) else 2 * pages
    _require_space(target.parent, (pages + rebuild_pages + 2) * page_size, backup=True)
    with tempfile.TemporaryDirectory(prefix=".pwb-snapshot-", dir=target.parent) as tmp:
        physical = Path(tmp) / "raw.sqlite"
        clean = Path(tmp) / "clean.sqlite"
        with closing(sqlite3.connect(physical, isolation_level=None)) as scratch:
            reader.backup(scratch)
            scratch.execute("PRAGMA journal_mode=DELETE")
            if sqlite3.sqlite_version_info >= (3, 27):
                scratch.execute(f"VACUUM INTO {_sql_literal(str(clean))}")
            else:
                # A plain VACUUM may renumber an unindexed table. Give such
                # tables a disposable index so SQLite must keep the rowids.
                guards = []
                for i, table in enumerate(tables(scratch)):
                    name = '"' + table.replace('"', '""') + '"'
                    if scratch.execute(f"PRAGMA index_list({name})").fetchone() is None:
                        guard = f"pwb_preserve_rowid_{i}"
                        scratch.execute(f"CREATE INDEX {guard} ON {name}(1)")
                        guards.append(guard)
                scratch.execute("VACUUM")
                for guard in guards:
                    scratch.execute(f"DROP INDEX {guard}")
                clean = physical
        with closing(sqlite3.connect(clean.absolute().as_uri() + "?mode=ro", uri=True)) as copy:
            if not _matching_snapshot(reader, copy):
                raise BackupError(E_BACKUP_FAILED, "rebuilt database differs from its source")
        clean.chmod(0o600)
        clean.replace(target)


def _copy_consistently(conn, target):
    """Copy through a path SQLite itself guarantees to be consistent."""
    if sqlite3.sqlite_version_info >= (3, 27):
        conn.execute(f"VACUUM INTO {_sql_literal(str(target))}")
        return "VACUUM INTO"
    conn.execute("BEGIN")
    try:
        _clean_snapshot(conn, target)
    finally:
        conn.rollback()
    return "backup API"
