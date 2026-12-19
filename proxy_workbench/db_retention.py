"""Preview and apply retention, prune source history and clean runtime files.

The preview and the transaction use the same predicates and dependency order.
Read the active schema version and size estimates through db at call time.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import sqlite3

from .db_connection import (
    DB_FILENAME, DbError, E_MIGRATION_FAILED, E_PATH_CONFLICT, RetentionError, _database_file,
    _ident, _sql_literal, _table_exists, columns, read_header, tables,
)


@dataclass(frozen=True)
class RetentionPolicy:
    """Age policy for stored measurements. Defaults are starting values, not proven optima."""

    max_age_seconds: float = None       # None => age is not used as a criterion
    expired_only: bool = True           # results: only rows whose valid_until has passed
    include: tuple = ("observations", "results")
    keep_newest: int = 0                # keep the N newest rows; alone it is a full policy
    protect_history: bool = False       # only retire standalone public archive observations

    def __post_init__(self):
        if type(self.protect_history) is not bool or (self.protect_history and "observations" not in self.include):
            raise RetentionError(E_PATH_CONFLICT, "protected retention requires observations")
        unknown = [name for name in self.include if name not in RETENTION_TIME_COLUMN]
        if unknown:
            raise RetentionError(E_PATH_CONFLICT, f"unknown retention target(s): {unknown}")
        if self.max_age_seconds is not None and self.max_age_seconds < 0:
            raise RetentionError(E_PATH_CONFLICT, "max_age_seconds must not be negative")
        if self.keep_newest < 0:
            raise RetentionError(E_PATH_CONFLICT, "keep_newest must not be negative")


#: Time column each retention target is aged by.
#: `observations` has no `checked_at` column -- migration 4 defines `started_at`/`finished_at`.
RETENTION_TIME_COLUMN = {"observations": "finished_at", "results": "checked_at"}


@dataclass(frozen=True)
class RetentionPreview:
    """What retention would delete, and how much data that is."""

    policy: RetentionPolicy
    now: float
    targets: tuple = ()                 # ((table, time_column, rows, oldest, newest), ...)
    total_rows: int = 0
    database_bytes: int = 0
    target_bytes: int = 0
    blocked: tuple = ()                 # ((table, (blocker, ...), rows), ...)
    #: Source fetch history past its bound (:func:`source_history_preview`).
    #: Pruned by ordinary retention unless protect_history is enabled:
    #: it is bounded by count, not by age, and no reader needs it.
    source_history: "dict | None" = None

    def rows_for(self, table):
        """The rows retention can actually remove. Blocked rows are not counted."""
        for name, _column, rows, _oldest, _newest in self.targets:
            if name == table:
                return rows
        return 0

    def blocked_by(self, table):
        """The referrers holding the rows of ``table`` back, or an empty tuple."""
        for name, blockers, _rows in self.blocked:
            if name == table:
                return tuple(blockers)
        return ()

    def blocked_rows(self, table=None):
        """Rows the policy matches that a referrer keeps alive."""
        if table is None:
            return sum(rows for _name, _blockers, rows in self.blocked)
        for name, _blockers, rows in self.blocked:
            if name == table:
                return rows
        return 0

    def runnable(self):
        """True when every matched row can actually be removed."""
        return not self.blocked

    def to_dict(self):
        return {
            "now": self.now,
            "max_age_seconds": self.policy.max_age_seconds,
            "expired_only": self.policy.expired_only,
            "keep_newest": self.policy.keep_newest,
            **({"protect_history": True} if self.policy.protect_history else {}),
            "total_rows": self.total_rows,
            "blocked_rows": self.blocked_rows(),
            "database_bytes": self.database_bytes,
            "target_bytes": self.target_bytes,
            "runnable": self.runnable(),
            "blocked": [{"table": name, "by": list(blockers), "rows": rows}
                        for name, blockers, rows in self.blocked],
            "targets": [
                {"table": name, "time_column": column, "rows": rows,
                 "oldest": oldest, "newest": newest}
                for name, column, rows, oldest, newest in self.targets
            ],
            "source_history": dict(self.source_history or {}),
        }


@dataclass(frozen=True)
class RetentionReport:
    deleted: tuple = ()                 # ((table, rows), ...)
    freed_bytes: int = 0
    database_bytes_before: int = 0
    database_bytes_after: int = 0
    vacuumed: bool = False
    preview: "RetentionPreview | None" = None

    def to_dict(self):
        return {
            "deleted": {name: rows for name, rows in self.deleted},
            "freed_bytes": self.freed_bytes,
            "database_bytes_before": self.database_bytes_before,
            "database_bytes_after": self.database_bytes_after,
            "vacuumed": self.vacuumed,
        }


@dataclass(frozen=True)
class CleanupPreview:
    """What a data-folder cleanup would remove, and what it refuses to touch."""

    data_path: str
    remove: tuple = ()                  # ((name, bytes), ...)
    protected: tuple = ()               # ((name, bytes, reason), ...)
    total_bytes: int = 0
    applied: bool = False

    def to_dict(self):
        return {
            "data_path": self.data_path,
            "remove": [{"name": name, "bytes": size} for name, size in self.remove],
            "protected": [{"name": name, "bytes": size, "reason": reason}
                          for name, size, reason in self.protected],
            "total_bytes": self.total_bytes,
            "applied": self.applied,
        }


@dataclass(frozen=True)
class CleanupReport:
    preview: CleanupPreview
    removed: tuple = ()
    failed: tuple = ()

    def to_dict(self):
        return {
            "preview": self.preview.to_dict(),
            "removed": list(self.removed),
            "failed": [{"name": name, "error": error} for name, error in self.failed],
        }


# ---------------------------------------------------------------------------
# retention and cleanup
# ---------------------------------------------------------------------------


def _retention_where(table, policy, now):
    """Predicate for deletable rows, or None when the policy deletes nothing at all."""
    column = RETENTION_TIME_COLUMN[table]
    clauses = []
    if policy.max_age_seconds is not None:
        clauses.append(f"{_ident(column)} IS NOT NULL"
                       f" AND {_ident(column)} <= {_sql_literal(now - policy.max_age_seconds)}")
    if table == "results" and policy.expired_only:
        # A row without valid_until is inconsistent and is never deleted by
        # age: retention removes old proof, it does not fix a missing TTL for a row.
        clauses.append(f"valid_until IS NOT NULL AND valid_until <= {_sql_literal(now)}")
    return " AND ".join(clauses) if clauses else None


def _retention_predicate(table, policy, now):
    """The full WHERE clause retention acts on: age, plus the `keep_newest` reserve.

    With no age criterion at all, `keep_newest` is the policy on its own: keep the
    N newest rows and delete the rest. The preview counts with this same predicate,
    so what it reports and what the delete removes cannot drift apart.
    """
    where = _retention_where(table, policy, now)
    if not policy.keep_newest:
        return where
    column = RETENTION_TIME_COLUMN[table]
    reserve = (f"rowid NOT IN (SELECT rowid FROM {_ident(table)}"
               f" ORDER BY {_ident(column)} DESC LIMIT {int(policy.keep_newest)})")
    return f"{where} AND {reserve}" if where else reserve


def _retention_sql(conn, table, policy, now):
    where = _retention_predicate(table, policy, now)
    # job_item.observation_id is a logical link, absent from SQLite's FK
    # list. Keep the measurement with its job, even after its result expires.
    # Older databases may predate the job table or this column.
    if where and table == "observations" and "observation_id" in columns(conn, "job_item"):
        where += " AND id NOT IN (SELECT observation_id FROM job_item WHERE observation_id IS NOT NULL)"
    return (f"DELETE FROM {_ident(table)} WHERE {where}", where) if where else (None, None)


def _referrers(conn, table):
    """Names of the tables whose foreign keys point at ``table``, read from the file."""
    found = set()
    for other in tables(conn):
        if other == table:
            continue
        for row in conn.execute("PRAGMA foreign_key_list(%s)" % _ident(other)):
            if row[2] == table:
                found.add(other)
    return found


def _retention_order(conn, tables):
    """The tables in the only order SQLite accepts: a referrer before what it points at.

    `results.observation_id REFERENCES observations(id)` and the pragma
    ``foreign_keys=ON`` (:func:`connect`) mean a `DELETE FROM observations` is refused
    while a result still points at the row.  The default policy names both tables and
    listed them in the wrong order, so the stock cleanup deleted nothing and then
    raised -- while the preview had already reported both tables.  The order
    comes from the live foreign keys, not from a hand-written list.
    """
    remaining = list(dict.fromkeys(tables))
    ordered = []
    while remaining:
        progressed = False
        for table in list(remaining):
            if not _referrers(conn, table) & set(remaining):
                ordered.append(table)
                remaining.remove(table)
                progressed = True
        if not progressed:          # a cycle: keep the caller's order for the rest
            ordered.extend(remaining)
            break
    return tuple(ordered)


def _retention_targets(conn, policy, now):
    """The one executable plan both the preview and the apply read.

    Returns ``(targets, blocked, total)``.  ``targets`` is in delete order -- a
    referrer before what it points at -- and ``blocked`` names, per table, the
    referrers that are still going to hold rows when its own delete comes.

    Counting the blockers *here* is what makes the preview honest.  A policy that
    names ``observations`` but not the ``results`` pointing at it cannot be run;
    SQLite refuses the delete, rolls the transaction back and removes nothing.  If
    the preview counted those rows anyway, the caller would be told about a
    deletion that :func:`apply_retention` then refuses to perform -- the exact
    disagreement between "what is reported" and "what is removed" this module
    promises never to have.  So the preview reports the block and the apply
    refuses on the same computed fact.

    A scheduled result table may retain rows referencing observations matched
    by the policy. Check the references that would survive its deletion.
    """
    targets, blocked, total = [], {}, 0
    present = [name for name in policy.include if _table_exists(conn, name)]
    scheduled = set()
    for table in _retention_order(conn, present):
        _delete, where = _retention_sql(conn, table, policy, now)
        column = RETENTION_TIME_COLUMN[table]
        if where is None:
            rows, oldest, newest = 0, None, None
        else:
            rows = conn.execute(
                f"SELECT count(*) FROM {_ident(table)} WHERE {where}").fetchone()[0]
            bounds = conn.execute(
                f"SELECT min({_ident(column)}), max({_ident(column)}) FROM {_ident(table)}"
                f" WHERE {where}").fetchone()
            oldest, newest = bounds[0], bounds[1]
        referrers = _referrers(conn, table)
        remaining = referrers - scheduled
        if rows and table == "observations" and "results" in referrers & scheduled:
            result_filter = _retention_predicate("results", policy, now) or "0"
            held = conn.execute(
                f"SELECT 1 FROM results WHERE ({result_filter}) IS NOT TRUE"
                f" AND observation_id IN (SELECT id FROM observations WHERE {where}) LIMIT 1"
            ).fetchone()
            if held:
                remaining.add("results")
        blockers = tuple(sorted(remaining))
        if rows and blockers:
            # A referrer the policy did not empty still holds these rows, so the
            # plan cannot remove them.  Count them as zero -- the number the preview
            # reports is the number the delete removes -- and report what is being
            # held back, and by whom, in `blocked`.
            blocked[table] = (blockers, int(rows))
            rows, oldest, newest = 0, None, None
        targets.append((table, column, int(rows), oldest, newest))
        scheduled.add(table)
        total += int(rows)
    return tuple(targets), tuple((table, blockers, rows)
                                 for table, (blockers, rows) in blocked.items()), total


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


def _excess_source_generations(conn, keep, source_ids=None):
    """Ids of the generations past the newest ``keep`` of each source.

    A generation the source state still names (current or last good) is never
    excess, whatever its age: it is the answer a 304 or an outage serves.
    """
    if not (_table_exists(conn, "source_generation") and _table_exists(conn, "source_generation_entry")):
        return []
    if source_ids is None:
        source_ids = [row[0] for row in conn.execute("SELECT DISTINCT source_id FROM source_generation")]
    protected = set()
    if _table_exists(conn, "source_state"):
        for current, last_good in conn.execute(
                "SELECT current_generation, last_good_generation FROM source_state"):
            protected.update(value for value in (current, last_good) if value)
    excess = []
    for source_id in dict.fromkeys(source_ids):
        excess.extend(row[0] for row in conn.execute(
            "SELECT id FROM source_generation WHERE source_id=? ORDER BY id DESC LIMIT -1 OFFSET ?",
            (source_id, max(1, int(keep)))) if row[0] not in protected)
    return excess


def _excess_source_observations_sql(keep, source_ids=None, held=True):
    """WHERE clause (and its parameters) of observations past the newest ``keep`` per source.

    ``held=True`` also leaves out every observation a generation points at.
    """
    ids = list(dict.fromkeys(source_ids)) if source_ids is not None else None
    scope = ""
    params = []
    if ids is not None:
        scope = "o.source_id IN (%s) AND " % ",".join("?" * len(ids))
        params.extend(ids)
    where = (scope + "o.id NOT IN (SELECT n.id FROM source_observation n WHERE n.source_id=o.source_id"
             " ORDER BY n.id DESC LIMIT ?)")
    params.append(max(1, int(keep)))
    if held:
        where += (" AND o.id NOT IN (SELECT observation_id FROM source_generation"
                  " WHERE observation_id IS NOT NULL)")
    return where, params


def source_history_preview(conn, *, keep_generations=None, keep_observations=None, source_ids=None):
    """What :func:`prune_source_history` would delete, counted without deleting."""
    keep_generations = SOURCE_GENERATION_KEEP if keep_generations is None else keep_generations
    keep_observations = SOURCE_OBSERVATION_KEEP if keep_observations is None else keep_observations
    result = {"keep_generations": int(keep_generations), "keep_observations": int(keep_observations),
              "generations": 0, "entries": 0, "observations": 0}
    if source_ids is not None and not list(source_ids):
        return result
    excess = _excess_source_generations(conn, keep_generations, source_ids)
    result["generations"] = len(excess)
    for start in range(0, len(excess), 500):
        chunk = excess[start:start + 500]
        result["entries"] += conn.execute(
            "SELECT count(*) FROM source_generation_entry WHERE generation_id IN (%s)"
            % ",".join("?" * len(chunk)), chunk).fetchone()[0]
    if _table_exists(conn, "source_observation") and _table_exists(conn, "source_generation"):
        where, params = _excess_source_observations_sql(keep_observations, source_ids, held=False)
        candidates = {row[0] for row in conn.execute(
            "SELECT o.id FROM source_observation o WHERE " + where, params)}
        if candidates:
            # Observations that only an excess generation holds go with it.
            dropping = set(excess)
            candidates -= {observation for generation, observation in conn.execute(
                "SELECT id, observation_id FROM source_generation WHERE observation_id IS NOT NULL")
                if generation not in dropping}
        result["observations"] = len(candidates)
    return result


def prune_source_history(conn, *, keep_generations=None, keep_observations=None, source_ids=None,
                         batch=None):
    """Bound the per-source fetch history: old generations, their entries, old observations.

    Deletes, per source, the generations past the newest ``keep_generations``
    (never one the source state still names), their entries in batches of
    ``batch`` rows with a commit after each, and the observations past the
    newest ``keep_observations`` that no remaining generation points at.
    ``source_ids`` limits the work to those sources -- the collector passes the
    one it just wrote.  Returns ``{"generations", "entries", "observations"}``.
    """
    if conn.in_transaction:
        raise DbError(E_MIGRATION_FAILED, "prune_source_history needs a connection outside a transaction")

    return _prune_source_history(conn, keep_generations, keep_observations, source_ids, batch)


def _prune_source_history(conn, keep_generations=None, keep_observations=None, source_ids=None,
                          batch=None):
    # Collection commits in batches. Retention owns a transaction for the entire plan.
    atomic = conn.in_transaction
    keep_generations = SOURCE_GENERATION_KEEP if keep_generations is None else keep_generations
    keep_observations = SOURCE_OBSERVATION_KEEP if keep_observations is None else keep_observations
    batch = max(1, int(batch or SOURCE_PRUNE_BATCH))
    deleted = {"generations": 0, "entries": 0, "observations": 0}
    if source_ids is not None:
        source_ids = list(dict.fromkeys(source_ids))
        if not source_ids:
            return deleted

    def write(sql, params=()):
        if atomic:
            return max(0, conn.execute(sql, params).rowcount)
        conn.execute("BEGIN IMMEDIATE")
        try:
            changed = conn.execute(sql, params).rowcount
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        return max(0, changed)

    for generation in _excess_source_generations(conn, keep_generations, source_ids):
        while True:
            changed = write(
                "DELETE FROM source_generation_entry WHERE generation_id=? AND endpoint_id IN"
                " (SELECT endpoint_id FROM source_generation_entry WHERE generation_id=? LIMIT ?)",
                (generation, generation, batch))
            deleted["entries"] += changed
            if changed < batch:
                break
        deleted["generations"] += write("DELETE FROM source_generation WHERE id=?", (generation,))
    if _table_exists(conn, "source_observation") and _table_exists(conn, "source_generation"):
        where, params = _excess_source_observations_sql(keep_observations, source_ids)
        while True:
            changed = write("DELETE FROM source_observation WHERE id IN (SELECT o.id FROM source_observation o"
                            " WHERE " + where + " LIMIT ?)", params + [batch])
            deleted["observations"] += changed
            if changed < batch:
                break
    return deleted


def _retention_inputs(conn):
    from . import orphans
    from .db import APPLICATION_ID, SCHEMA_VERSION

    path = Path(_database_file(conn))
    if path.name != DB_FILENAME or read_header(conn) != (SCHEMA_VERSION, APPLICATION_ID):
        raise RetentionError(E_PATH_CONFLICT, "protected retention requires a current Workbench database")
    try:
        # The connection owns its transaction and may have a WAL open.
        return orphans._snapshot(path.parent, writing=True)[1:]
    except (OSError, orphans.ReportError):
        raise RetentionError(E_PATH_CONFLICT, "cannot verify retention inputs") from None


def _protected_retention(conn, policy, now):
    """Reuse the partition allowlist, without retiring jobs, results or source history."""
    from . import history_partition, orphan_compact, orphans
    from .db import database_bytes, table_bytes

    inputs = _retention_inputs(conn)
    path = Path(_database_file(conn))
    try:
        orphan_compact.validate_source(conn, error_cls=orphans.ReportError)
        marked = orphans._marked(path.parent / orphans.ANNOTATIONS)
        _, blockers, pairs = history_partition.evaluate(path.parent, conn, path, now, marked=marked, job_rows={})
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, orphans.ReportError):
        raise RetentionError(E_PATH_CONFLICT, "cannot verify protected history") from None
    if set(blockers) - {"no_eligible_history"} or inputs != _retention_inputs(conn):
        raise RetentionError(E_PATH_CONFLICT, "protected history review is blocked or changed")
    _, where = _retention_sql(conn, "observations", policy, now)
    # Only integer rowids from this transaction enter the predicate. A
    # whole-job partition may move attached rows but retention never may.
    if pairs and where:
        ids = json.dumps([int(rid) for rid, _ in pairs])
        where += f" AND job_id IS NULL AND _rowid_ IN (SELECT value FROM json_each('{ids}'))"
    else:
        where = "0"
    count, oldest, newest = conn.execute(
        f"SELECT count(*), min(finished_at), max(finished_at) FROM observations WHERE {where}").fetchone()
    targets = (("observations", "finished_at", count, oldest, newest),)
    preview = RetentionPreview(policy, now, targets, count, database_bytes(path),
                               table_bytes(conn, "observations") or 0, source_history={})
    return preview, where, inputs


def retention_preview(conn, policy=None, *, now=None):
    """Count what retention would delete, plus the data size behind it.

    No writes: the call is safe to repeat and safe on a read-only connection.
    ``blocked`` names the tables whose rows the plan cannot remove, with the
    referrers that hold them, so the caller learns it here instead of from a
    failed cleanup.
    """
    from .db import _now, database_bytes, table_bytes

    policy = policy or RetentionPolicy()
    now = _now(now)
    if policy.protect_history:
        return _protected_retention(conn, policy, now)[0]
    targets, blocked, total = _retention_targets(conn, policy, now)
    return RetentionPreview(policy, now, targets, total,
                            database_bytes(_database_file(conn)),
                            sum(table_bytes(conn, target[0]) or 0 for target in targets),
                            blocked, source_history_preview(conn))


def _history_counts(history):
    return {table: history[key] for table, key in (
        ("source_generation_entry", "entries"), ("source_generation", "generations"),
        ("source_observation", "observations")) if history.get(key)}


def apply_retention(conn, policy=None, *, now=None, vacuum=False, expected_counts=None):
    """Recompute the plan under the write lock and delete its rows atomically."""
    from .db import _now, database_bytes, retention_preview

    policy = policy or RetentionPolicy()
    now = _now(now)
    before = database_bytes(_database_file(conn))
    deleted = []
    if conn.in_transaction:
        raise RetentionError(E_MIGRATION_FAILED, "retention needs a connection outside a transaction")
    try:
        conn.execute("BEGIN IMMEDIATE")
        if policy.protect_history:
            preview, guarded, inputs = _protected_retention(conn, policy, now)
        else:
            preview = retention_preview(conn, policy, now=now)
        if expected_counts is not None:
            counts = {table: rows for table, _, rows, _, _ in preview.targets if rows}
            counts.update(_history_counts(preview.source_history))
            if counts != expected_counts:
                raise RetentionError("E_RETENTION_CHANGED",
                                     "The number of rows selected for deletion has changed. Run the preview again.")
        for table, blockers, _rows in preview.blocked:
            raise RetentionError(E_MIGRATION_FAILED,
                                 f"cannot delete from {table}: {', '.join(blockers)} still point at it")
        for table, _column, rows, _oldest, _newest in preview.targets:
            if rows:
                if policy.protect_history:
                    delete = f"DELETE FROM observations WHERE {guarded}"
                else:
                    delete, _where = _retention_sql(conn, table, policy, now)
                deleted.append((table, conn.execute(delete).rowcount))
        if policy.protect_history:
            if inputs != _retention_inputs(conn):
                raise RetentionError("E_RETENTION_CHANGED", "retention inputs changed during cleanup")
        else:
            deleted.extend(_history_counts(_prune_source_history(conn)).items())
        conn.execute("COMMIT")
    except sqlite3.Error as exc:
        raise RetentionError(E_MIGRATION_FAILED, str(exc)) from exc
    finally:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    vacuumed = False
    if vacuum and deleted:
        try:
            conn.execute("VACUUM")
        except sqlite3.Error as exc:
            count = sum(rows for _, rows in deleted)
            raise RetentionError(E_MIGRATION_FAILED,
                                 f"{count} rows deleted, compaction failed: {exc}") from exc
        vacuumed = True
    after = database_bytes(_database_file(conn))
    # DELETE may only make pages reusable; it need not shrink the file, and
    # WAL can grow during cleanup. Never report a whole table as freed space.
    return RetentionReport(tuple(deleted), max(0, before - after), before,
                           after, vacuumed, preview)


#: Never removed by a cleanup: user settings and the denylist are the user's own files
#: (§3.6) -- `maintenance.RUNTIME_FILES` deliberately does not list them.
PRESERVED_FILES = ("gui-settings.json", "denylist.txt")
#: Secret material is out of scope for a data cleanup. The vault belongs to secrets.py.
PRESERVED_SECRET_FILES = ("secrets.json", "secrets.vault", "credentials.json", "vault")


def _entry_size(path):
    if path.is_file():
        return path.stat().st_size
    if path.is_dir():
        return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return 0


def cleanup_preview(data_path):
    """What a data-folder cleanup removes, what it keeps, and how big it is.

    The runtime lists come from ``maintenance`` so there is one definition of what a
    runtime artifact is; the preserved lists are enforced here and cannot be turned off.
    """
    from . import maintenance  # local import: maintenance owns those lists

    data = Path(data_path)
    remove, protected, total = [], [], 0
    for name in maintenance.RUNTIME_FILES:
        path = data / name
        if not (path.exists() or path.is_symlink()):
            continue
        size = _entry_size(path)
        remove.append((name, size))
        total += size
    for name in maintenance.RUNTIME_DIRS:
        path = data / name
        if not path.exists():
            continue
        size = _entry_size(path)
        remove.append((name + "/", size))
        total += size
    for name, reason in [(name, "user settings") for name in PRESERVED_FILES] + \
                        [(name, "secret material") for name in PRESERVED_SECRET_FILES]:
        path = data / name
        if path.exists():
            protected.append((name, _entry_size(path), reason))
    return CleanupPreview(str(data), tuple(remove), tuple(protected), total, False)


def cleanup(data_path, *, apply=False, keep_lock=False):
    """Remove runtime artifacts, reporting the preview either way.

    ``apply=False`` is the default: cleanup answers "what would go" until the caller
    says otherwise. Secrets and user settings are never in the removal list (§3.6).
    """
    preview = cleanup_preview(data_path)
    if not apply:
        return CleanupReport(preview, (), ())
    data = Path(preview.data_path)
    removed, failed = [], []
    for name, _size in preview.remove:
        if keep_lock and name.endswith(".lock"):
            continue
        path = data / name
        try:
            if name.endswith("/"):
                shutil.rmtree(path)
            else:
                path.unlink()
            removed.append(name)
        except OSError as exc:
            failed.append((name, str(exc)))
    applied = CleanupPreview(preview.data_path, preview.remove, preview.protected,
                             preview.total_bytes, True)
    return CleanupReport(applied, tuple(removed), tuple(failed))
