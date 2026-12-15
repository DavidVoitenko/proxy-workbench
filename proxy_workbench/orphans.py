"""Count unlisted endpoints in a stopped Workbench database. No deletion."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from . import db


DAY = 86400
LOCKS = ('workbench.lock', 'gui-instance.lock', 'desktop-instance.lock', 'schedule-runtime.lock')
ANNOTATIONS = 'gui-annotations.json'
BUSY = 'Close Workbench and its workers before inspecting this database.'


class ReportError(Exception):
    """The selected folder does not provide a stable, known snapshot."""


def _snapshot(data):
    path = data / db.DB_FILENAME
    for suffix in ('-wal', '-shm', '-journal'):
        if os.path.lexists(str(path) + suffix):
            raise ReportError(BUSY)
    stamps = []
    for file in (path, data / ANNOTATIONS, *(data / name for name in LOCKS)):
        if file.is_symlink():
            raise ReportError('Database, annotation and lock files must not be symbolic links.')
        if not file.exists():
            if file == path:
                raise ReportError('No Workbench database found in the selected directory.')
            stamps.append(None)
            continue
        if not file.is_file():
            raise ReportError('Expected regular files in the selected directory.')
        info = file.stat()
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return stamps


def _guard_existing_locks(data, stack):
    # maintenance.exclusive_lock creates missing files. A report must leave
    # even a freshly migrated directory unchanged.
    for name in LOCKS:
        path = data / name
        if not path.exists():
            continue
        handle = stack.enter_context(path.open('rb'))
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBRLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            raise ReportError(BUSY) from None


def _marked(path):
    if not path.exists():
        return set()
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, RecursionError):
        raise ReportError('Cannot read the annotation index.') from None
    if not isinstance(document, dict) or not isinstance(document.get('entries'), dict):
        raise ReportError('Invalid annotation index.')
    # Even an empty annotation may carry undo history. Keep every key.
    return set(document['entries'])


# Each row contributes to just the first matching group. Several tables use
# canonical addresses instead of hashes despite the column name endpoint_id.
# Materialize unindexed reference lists once, not once per candidate.
_GROUPS = """
WITH source_refs(ref) AS (
    SELECT endpoint_id FROM membership_source
    UNION ALL SELECT endpoint_id FROM source_generation_entry
    UNION ALL SELECT endpoint_id FROM source_state
    UNION ALL SELECT endpoint_id FROM source_observation
    UNION ALL SELECT j.value FROM source_feed f, json_each(f.active_json) j
    UNION ALL SELECT j.value FROM source_feed f, json_each(f.last_good_json) j
), classified AS (
    SELECT CASE
      WHEN e.id IN (SELECT endpoint_id FROM membership) THEN 'collection'
      WHEN marked(e.canonical) THEN 'annotation'
      WHEN e.id IN (SELECT endpoint_id FROM accesses) THEN 'access'
      WHEN e.id IN (SELECT endpoint_id FROM pool_member)
        OR e.canonical IN (SELECT endpoint_id FROM pool_member) THEN 'pool'
      WHEN e.id IN (SELECT endpoint_id FROM job_item)
        OR e.canonical IN (SELECT endpoint_id FROM job_item)
        OR e.id IN (SELECT item_id FROM job_item) THEN 'job'
      WHEN e.id IN (SELECT endpoint_id FROM results)
        OR e.canonical IN (SELECT proxy FROM results)
        OR e.id IN (SELECT endpoint_id FROM observations) THEN 'measurement'
      WHEN e.id IN (SELECT ref FROM source_refs)
        OR e.canonical IN (SELECT ref FROM source_refs) THEN 'source'
      WHEN e.canonical IN (
          SELECT item.value FROM import_batch b, json_each(b.report_json, '$.removed') item
          UNION ALL
          SELECT item.value FROM import_batch b, json_each(b.report_json, '$.added') item
      ) THEN 'import_history'
      WHEN e.canonical IN (SELECT proxy FROM candidate_scope_exclusion) THEN 'exclusion'
      WHEN e.canonical IN (SELECT proxy FROM candidates)
        OR e.canonical IN (SELECT proxy FROM candidate_seen)
        OR e.canonical IN (SELECT proxy FROM candidate_meta)
        OR e.id IN (SELECT endpoint_id FROM candidates)
        OR e.id IN (SELECT endpoint_id FROM candidate_seen) THEN 'legacy'
      WHEN typeof(e.last_seen_at) NOT IN ('real', 'integer')
        OR e.last_seen_at <= 0 OR e.last_seen_at > :now THEN 'unlinked_age_unknown'
      WHEN e.last_seen_at < :cutoff THEN 'unlinked_last_seen_over_30d'
      ELSE 'unlinked_last_seen_within_30d' END AS reason
    FROM endpoints e
)
SELECT reason, count(*) FROM classified GROUP BY reason
"""


def report(directory, *, now=None):
    """Aggregate only. A missing measurement is never evidence of failure."""
    data = Path(directory).absolute()
    if data.is_symlink() or not data.is_dir():
        raise ReportError('Select an existing data directory without a symbolic link.')
    when = time.time() if now is None else now
    cutoff = when - 30 * DAY
    before = _snapshot(data)
    with ExitStack() as stack:
        _guard_existing_locks(data, stack)
        marked = _marked(data / ANNOTATIONS)
        # Reject WAL and journal files above because immutable readers can
        # miss pending changes. This mode does not create WAL/SHM sidecars.
        uri = (data / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1'
        conn = stack.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
        conn.execute('PRAGMA query_only = ON')
        conn.execute('PRAGMA trusted_schema = OFF')
        if db.read_header(conn) != (20, db.APPLICATION_ID):
            raise ReportError('This report requires a Workbench schema v20 database.')
        conn.create_function('marked', 1, marked.__contains__)
        groups = dict(conn.execute(_GROUPS, {'now': when, 'cutoff': cutoff}))
        latest = conn.execute("""
            SELECT max(stamp) FROM (
                SELECT max(checked_at) AS stamp FROM results WHERE checked_at BETWEEN 1 AND ?
                UNION ALL
                SELECT max(finished_at) FROM observations WHERE finished_at BETWEEN 1 AND ?
            )""", (when, when)).fetchone()[0]
        if _snapshot(data) != before:
            raise ReportError(BUSY)

    blockers = ['no_independent_proof_of_14_days_offline', 'original_ownership_unknown']
    if latest is None or latest < cutoff:
        blockers.append('no_recorded_check_in_last_30_days')
    total = sum(groups.values())
    return dict(mode='report_only', total=total, outside_collections=total - groups.get('collection', 0),
                groups=groups, latest_measurement_at=latest, last_seen_cutoff=cutoff, blockers=blockers,
                eligible=0, deleted=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='explicit path to a stopped Workbench data directory')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='print aggregate counts (default)')
    mode.add_argument('--apply', action='store_true', help='refused because schema v20 cannot prove eligibility')
    args = parser.parse_args(argv)
    if not args.data.strip():
        parser.error('--data cannot be empty')
    if args.apply:
        parser.error('Report only. Schema v20 cannot prove prior ownership and 14 days of failure.')
    try:
        result = report(args.data)
    except ReportError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error):
        print('Cannot inspect the selected database and annotations safely.', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
