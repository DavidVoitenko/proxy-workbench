"""Review public memberships, move them reversibly or configure a weekly archive policy."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import sqlite3
import stat
import sys
import uuid
import time
from contextlib import ExitStack, closing
from pathlib import Path

from proxy_workbench.base.storage import db
from . import partition as history_partition, orphan_compact, orphan_evidence
from proxy_workbench.base import maintenance
from proxy_workbench.base.paths import regular_file

DAY = 86400
LOCKS = ('workbench.lock', 'gui-instance.lock', 'desktop-instance.lock', 'schedule-runtime.lock')
ANNOTATIONS = 'gui-annotations.json'
SIDECARS = (ANNOTATIONS, 'gui-settings.json', 'source-catalog.json', 'sources.json',
            'personal.sqlite3', 'personal.pwv', 'gui-scope-exclusions.json')
BUSY = 'Close Workbench and its workers before inspecting this database.'


class ReportError(Exception):
    """The selected folder does not provide a stable, known snapshot."""


def _snapshot(data, *, writing=False):
    path = data / db.DB_FILENAME
    for suffix in (() if writing else ('-wal', '-shm', '-journal')):
        if os.path.lexists(str(path) + suffix):
            raise ReportError(BUSY)
    stamps = []
    for file in (path, *(data / name for name in (*SIDECARS, *LOCKS))):
        try:
            info = file.lstat()
        except FileNotFoundError:
            if file == path:
                raise ReportError('No Workbench database found in the selected directory.') from None
            stamps.append(None)
            continue
        if stat.S_ISLNK(info.st_mode):
            raise ReportError('Database, annotation and lock files must not be symbolic links.')
        if not regular_file(info):
            raise ReportError('Expected regular files in the selected directory.')
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    return stamps


def _guard_existing_locks(data, stack):
    # maintenance.exclusive_lock creates missing files. A report must leave
    # even a freshly migrated directory unchanged.
    for name in LOCKS:
        path = data / name
        try:
            before = path.lstat()
        except FileNotFoundError:
            continue
        if not regular_file(before):
            raise ReportError(BUSY)
        handle = stack.enter_context(path.open('rb'))
        if not os.path.samestat(before, os.fstat(handle.fileno())):
            raise ReportError(BUSY)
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
    if path.stat().st_size > 64 * 1024**2:
        raise ReportError('Annotation index is too large to inspect.')
    try:
        document = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=orphan_evidence.unique_fields)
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


def _token(data, stamps, action, rows):
    if not rows:
        return None
    content = json.dumps([str(data), stamps, action, rows], separators=(',', ':'))
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def report(directory, *, now=None, include_completed_jobs=False, include_superseded_checks=False, compress_cold=False):
    """Aggregate only. A missing measurement is never evidence of failure."""
    data = Path(directory).absolute()
    if not history_partition._plain_directory(data):
        raise ReportError('Select an existing data directory without a symbolic link.')
    when = time.time() if now is None else now
    if type(when) not in (int, float) or not 0 < when < 2**53 or not math.isfinite(when):
        raise ReportError('Invalid review time.')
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
        orphan_compact.validate_source(conn, error_cls=ReportError)
        conn.create_function('marked', 1, marked.__contains__)
        groups = dict(conn.execute(_GROUPS, {'now': when, 'cutoff': cutoff}))
        latest = conn.execute("""
            SELECT max(stamp) FROM (
                SELECT max(checked_at) AS stamp FROM results WHERE checked_at BETWEEN 1 AND ?
                UNION ALL
                SELECT max(finished_at) FROM observations WHERE finished_at BETWEEN 1 AND ?
            )""", (when, when)).fetchone()[0]
        evidence, eligible, restore = orphan_evidence.evaluate(data, conn, when)
        db_path = data / db.DB_FILENAME
        storage = orphan_compact.storage_estimate(conn, db_path)
        compact_blockers = orphan_compact.compact_blockers(conn, db_path, storage)
        partition, partition_blockers, partition_rows = history_partition.evaluate(
            data, conn, db_path, when, marked=marked, job_rows={} if include_completed_jobs else None,
            include_superseded_checks=include_superseded_checks,
        )
        if _snapshot(data) != before:
            raise ReportError(BUSY)

    blockers = evidence['blockers']
    if latest is None or latest < cutoff:
        blockers.append('no_recorded_check_in_last_30_days')
    total = sum(groups.values())
    compact_preview = None if compact_blockers else _token(
        data, before, 'compact', orphan_compact.plan_fingerprint(storage)
    )
    if compress_cold:
        partition['cold_compression'] = 'gzip'
    partition_preview = None if partition_blockers else _token(
        data, before, 'partition', history_partition.plan_fingerprint(partition, partition_rows, compress_cold=compress_cold)
    )
    return dict(evidence, mode='report_only', total=total, outside_collections=total - groups.get('collection', 0),
                groups=groups, latest_measurement_at=latest, last_seen_cutoff=cutoff,
                eligible=len(eligible), restorable=len(restore), deleted=0,
                storage=storage, compact_blockers=compact_blockers,
                partition=partition, partition_blockers=partition_blockers,
                archive_preview=_token(data, before, 'archive', eligible),
                restore_preview=_token(data, before, 'restore', restore),
                compact_preview=compact_preview,
                partition_preview=partition_preview)


def _last_review(path, now):
    if not path.exists():
        return None
    invalid = 'Invalid weekly review state. Check the separate review folder.'
    if path.stat().st_size > 4096:
        raise ReportError(invalid)
    record = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=orphan_evidence.unique_fields)
    if not isinstance(record, dict) or set(record) != {'reviewed_at', 'snapshot', 'public', 'eligible'}:
        raise ReportError(invalid)
    stamp, digest = record['reviewed_at'], record['snapshot']
    if (type(stamp) not in (int, float) or not 0 < stamp <= now
            or not isinstance(digest, str) or len(digest) != 64
            or any(c not in '0123456789abcdef' for c in digest)
            or any(type(record[k]) is not int for k in ('public', 'eligible'))
            or not 0 <= record['eligible'] <= record['public']):
        raise ReportError(invalid)
    return record


def _review_stamp(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not regular_file(info) or info.st_nlink != 1:
        raise ReportError('Review files must be independent regular files.')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _publish_review(state, record, parent_fd, validate):
    # A renamed parent must not redirect either the temporary file or its publication.
    name = state.with_name('.weekly-' + uuid.uuid4().hex)
    if parent_fd is not None:
        name = name.name
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    fd = os.open(name, flags, 0o600, dir_fd=parent_fd)
    made = os.fstat(fd)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(record, handle)
            handle.flush()
            os.fsync(handle.fileno())
            made = os.fstat(handle.fileno())
        validate()
        staged = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not os.path.samestat(made, staged) or staged.st_nlink != 1 or staged.st_size != made.st_size:
            raise ReportError('Weekly review staging file changed.')
        os.replace(name, state.name if parent_fd is not None else state,
                   src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    except BaseException:
        try:
            if os.path.samestat(made, os.stat(name, dir_fd=parent_fd, follow_symlinks=False)):
                os.unlink(name, dir_fd=parent_fd)
        except FileNotFoundError:
            pass
        raise


def _weekly_review(directory, folder):
    """Run on demand. Only the separate review folder can receive writes."""
    data, requested = Path(directory).absolute(), Path(folder).absolute()
    if not folder.strip() or not history_partition._plain_directory(requested):
        raise ReportError('Use a separate existing private review folder outside the offline copy.')
    root = requested.resolve(strict=True)
    identity = root.stat()
    if (os.name != 'nt' and identity.st_mode & 0o022) or root.is_relative_to(data.resolve()):
        raise ReportError('Use a separate existing private review folder outside the offline copy.')
    state = root / 'orphan-weekly-v1.json'
    lock = root / 'orphan-weekly.lock'
    original = _review_stamp(state)
    _review_stamp(lock)
    if data.is_symlink() or (data / db.DB_FILENAME).lstat().st_nlink != 1:
        raise ReportError('Use an independent database copy.')
    changed = 'Weekly review directory or files changed.'
    try:
        with ExitStack() as stack:
            parent_fd = None
            if os.name == 'posix':
                import fcntl
                parent_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                stack.callback(os.close, parent_fd)
                if not os.path.samestat(identity, os.fstat(parent_fd)):
                    raise ReportError(changed)
                fd = os.open(lock.name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
                handle = stack.enter_context(os.fdopen(fd, 'r+b'))
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                handle = stack.enter_context(maintenance.exclusive_lock(lock))

            def validate():
                if (requested.resolve(strict=True) != root or not os.path.samestat(identity, root.lstat())
                        or _review_stamp(lock) is None or not os.path.samestat(os.fstat(handle.fileno()), lock.lstat())
                        or _review_stamp(state) != original):
                    raise ReportError(changed)

            validate()
            now = time.time()
            previous = _last_review(state, now)
            before = _snapshot(data)
            # Even an early invocation must reject stale evidence and busy copies.
            current = report(data, now=now)
            if current['blockers']:
                raise ReportError('Weekly review blocked by ' + ', '.join(current['blockers']))
            groups = current['public_groups']
            public, eligible = sum(groups.values()), current['eligible']
            snapshot = _token(data, before, 'weekly-review', [groups, current['archive_preview']])
            if _snapshot(data) != before:
                raise ReportError(BUSY)
            validate()
            if previous and previous['snapshot'] == snapshot and now < previous['reviewed_at'] + 7 * DAY:
                return dict(mode='weekly_review', due=False, next_review_at=previous['reviewed_at'] + 7 * DAY,
                            summary='Unchanged since the last review. No action needed.', deleted=0, moved=0)
            record = dict(reviewed_at=now, snapshot=snapshot, public=public, eligible=eligible)
            def validate_publication():
                validate()
                if _snapshot(data) != before:
                    raise ReportError(BUSY)

            _publish_review(state, record, parent_fd, validate_publication)
            return dict(mode='weekly_review', due=True, next_review_at=now + 7 * DAY,
                        summary=f'{eligible} of {public} public entries qualify for manual archive. '
                                f'{public - eligible} stay in the public base. Nothing moved or deleted.',
                        public=public, eligible=eligible, public_groups=groups,
                        verified_sources=current['verified_sources'],
                        latest_verified_scan_at=current['latest_verified_scan_at'], archived=current['archived'],
                        archive_preview=current['archive_preview'], deleted=0, moved=0)
    except RuntimeError:
        raise ReportError('Cannot lock or update the weekly review folder.') from None


def _move_membership(conn, action, rows, now):
    """Apply the exact reviewed membership pairs inside the caller's transaction."""
    source, target = db.PUBLIC_COLLECTION_ID, orphan_evidence.ARCHIVE
    if action == 'restore':
        source, target = target, source
    elif not conn.execute('SELECT 1 FROM collections WHERE id=?', (target,)).fetchone():
        db.create_collection(conn, orphan_evidence.NAME, collection_id=target, now=now)
        db.archive_collection(conn, target, now=now)
    moved = conn.executemany("""UPDATE membership SET collection_id=? WHERE collection_id=?
        AND endpoint_id=? AND origin='public' AND added_at=?""",
        ((target, source, key, added) for key, added in rows)).rowcount
    if moved != len(rows):
        raise ReportError('The reviewed membership changed.')
    return moved


def _move(directory, action, confirmation):
    """Revalidate in a write transaction. Membership is the only data moved."""
    data = Path(directory).absolute()
    before = _snapshot(data)
    expected = report(data)[action + '_preview']
    changed = 'No matching preview. Inspect the offline copy again.'
    if not expected or not confirmation.isascii() or not hmac.compare_digest(expected, confirmation):
        raise ReportError(changed)
    path = data / db.DB_FILENAME
    if path.stat().st_nlink != 1:
        raise ReportError('Use an independent database copy.')
    with ExitStack() as stack:
        _guard_existing_locks(data, stack)
        if _snapshot(data) != before:
            raise ReportError(changed)
        conn = stack.enter_context(closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=0)))
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        if (not orphan_compact.supported_schema(conn)
                or conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' LIMIT 1").fetchone()):
            raise ReportError('Unsupported database structure.')
        marked = _marked(data / ANNOTATIONS)
        conn.create_function('marked', 1, marked.__contains__)
        now = time.time()
        _, candidates, restore = orphan_evidence.evaluate(data, conn, now)
        rows = candidates if action == 'archive' else restore
        if _token(data, before, action, rows) != confirmation:
            raise ReportError(changed)
        moved = _move_membership(conn, action, rows, now)
        if _snapshot(data, writing=True) != before:
            raise ReportError(changed)
        conn.commit()
        return {'mode': action, 'moved': moved, 'deleted': 0}


def _compact(directory, destination, confirmation):
    """Compact already-free pages of a stopped offline copy into a new standalone file."""
    data = Path(directory).absolute()
    if not history_partition._plain_directory(data):
        raise ReportError('Select an existing data directory without a symbolic link.')
    target = orphan_compact.validate_target(data, destination, error_cls=ReportError)
    parent_info = target.parent.stat()
    before = _snapshot(data)
    preview = report(data)
    expected = preview['compact_preview']
    changed = 'No matching preview. Inspect the offline copy again.'
    if not expected or not confirmation.isascii() or not hmac.compare_digest(expected, confirmation):
        raise ReportError(changed)
    return orphan_compact.compact_database(
        data,
        data / db.DB_FILENAME,
        target,
        before=before,
        snapshot_fn=_snapshot,
        guard_locks_fn=_guard_existing_locks,
        busy_message=BUSY,
        error_cls=ReportError,
        parent_info=parent_info,
        expected_plan=orphan_compact.plan_fingerprint(preview['storage']),
    )


def _partition(directory, destination, confirmation, *, include_completed_jobs=False,
               include_superseded_checks=False, compress_cold=False, review_staged=None):
    """Partition aged safe public archive observations into a new directory with compact DB and cold archive."""
    data = Path(directory).absolute()
    if not history_partition._plain_directory(data):
        raise ReportError('Select an existing data directory without a symbolic link.')
    target = history_partition.validate_output_dir(data, destination, error_cls=ReportError)
    parent_info = target.parent.stat()
    before = _snapshot(data)
    now = time.time()
    if not confirmation.isascii():
        raise ReportError('No matching preview. Inspect the offline copy again.')
    return history_partition.partition_database(
        data,
        data / db.DB_FILENAME,
        target,
        before=before,
        snapshot_fn=_snapshot,
        guard_locks_fn=_guard_existing_locks,
        marked_fn=lambda: _marked(data / ANNOTATIONS),
        include_completed_jobs=include_completed_jobs,
        include_superseded_checks=include_superseded_checks,
        compress_cold=compress_cold,
        review_staged=review_staged,
        verify_plan=lambda plan: hmac.compare_digest(_token(data, before, 'partition', plan), confirmation),
        busy_message=BUSY,
        error_cls=ReportError,
        parent_info=parent_info,
        now=now,
    )


def _limited_partition(directory, destination, maximum, confirmation, **options):
    """Measure a complete partition before offering or accepting approval."""
    from proxy_workbench.base import local_files as corporate_bundle
    from . import archive as history_archive

    data = corporate_bundle.local_path(directory)
    target = corporate_bundle.local_path(destination)
    history_partition.validate_output_dir(data, destination, error_cls=ReportError)
    parent = target.parent.stat()
    inspection = report(data, **options)
    size = inspection['storage']['database_bytes']
    plan = inspection['partition']
    selection = inspection['partition_preview']
    preview = dict(
        mode='limit-preview', max_active_bytes=maximum, database_bytes_before=size,
        eligible_observations=plan['eligible_observations'], eligible_jobs=plan.get('eligible_jobs', 0),
        total_observations=plan['total_observations'], retained_observations=plan['retained_observations'],
        retained_reasons=plan['retained_reasons'], retention_days=plan['retention_days'],
        partition_blockers=inspection['partition_blockers'], limit_preview=None, published=False, deleted=0,
    )
    mismatch = 'No matching size limit preview. Inspect the offline copy again.'
    if size <= maximum or not selection:
        if confirmation is not None:
            raise ReportError(mismatch)
        if size <= maximum:
            return dict(preview, status='already_within_limit', over_limit_bytes=0,
                        summary='The current working file fits. No archive is needed.')
        return dict(preview, status='partition_blocked', over_limit_bytes=size - maximum,
                    summary='No safe transfer is available. Review partition_blockers and retained_reasons.')

    def review(stage, manifest):
        if not os.path.samestat(parent, target.parent.stat()):
            raise ReportError('Partition target directory changed.')
        digest = manifest['source_snapshot_sha256']
        compact = manifest['compact']
        cold = manifest['cold']
        excess = max(0, compact['bytes'] - maximum)
        # Exclude created_at, which necessarily differs across invocations.
        token = _token(data, selection, 'limit-active-bytes-v1', [
            maximum, str(target), parent.st_dev, parent.st_ino, digest, compact, cold,
        ])
        if confirmation is not None and (
            excess or not confirmation.isascii() or not hmac.compare_digest(token, confirmation)
        ):
            raise ReportError(mismatch)
        before = history_archive._snapshot(stage)
        if before[1][db.DB_FILENAME][2] != compact['bytes']:
            raise ReportError('Staged working file size changed.')
        history_archive._trial(stage, target.parent, parent, digest)
        if history_archive._snapshot(stage) != before:
            raise ReportError('Staged partition changed during recovery verification.')
        if confirmation is None:
            summary = (
                'Moving all eligible history still leaves the file over budget. '
                'The limit includes protected records, other tables and indexes.'
                if excess else 'The tested working file fits. Confirm to archive all eligible history.'
            )
            return dict(preview, status='limit_unreachable' if excess else 'ready', summary=summary,
                        compact_database_bytes=compact['bytes'], cold_database_bytes=cold['bytes'],
                        over_limit_bytes=excess, recovery_verified=True,
                        limit_preview=None if excess else token)
        return True  # The exact approved partition may now be published.

    result = _partition(data, target, selection, review_staged=review, **options)
    if confirmation is None:
        return result
    return dict(result, status='applied', max_active_bytes=maximum, over_limit_bytes=0,
                recovery_verified=True, published=True)


def _restore_partition(directory, destination):
    """Verify a partitioned directory and reconstruct the full database into a new standalone file."""
    return history_partition.restore_partition(
        directory,
        destination,
        guard_locks_fn=_guard_existing_locks,
        busy_message=BUSY,
        error_cls=ReportError,
    )


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench orphans', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='explicit Workbench data directory')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='print aggregate counts (default)')
    mode.add_argument('--weekly-review', metavar='STATE_DIR',
                      help='review weekly on a stopped copy, storing only separate review metadata')
    mode.add_argument('--weekly-archive', choices=('preview', 'enable', 'disable', 'status', 'run', 'undo'),
                      help='manage a separate, opt-in weekly reversible archive on this workspace')
    mode.add_argument('--history-retention', choices=('preview', 'once', 'enable', 'status', 'run', 'disable', 'undo'),
                      help='archive whole old public checks and reclaim space in this workspace')
    parser.add_argument('--retention-days', type=int, help='keep at least this many days of history (90–3650)')
    parser.add_argument('--limit', type=int, help='maximum entries or history observations per pass (1–10000)')
    mode.add_argument('--archive', action='store_true', help='move reviewed public membership to the archive')
    mode.add_argument('--restore', action='store_true', help='restore archived membership still absent from the base')
    mode.add_argument(
        '--compact-into',
        metavar='NEW.sqlite3',
        help='write a compacted copy of the stopped database into a new standalone file',
    )
    mode.add_argument(
        '--partition-into',
        metavar='NEW_DIR',
        help='partition aged public archive observations into a new directory with compact DB and cold archive',
    )
    parser.add_argument(
        '--max-active-bytes', type=int, metavar='N',
        help='measure a stopped --partition-into plan against a working file size limit, then repeat with --confirm',
    )
    mode.add_argument(
        '--restore-partition-into',
        metavar='NEW.sqlite3',
        help='restore a partitioned directory into a new verified standalone database file',
    )
    parser.add_argument(
        '--include-completed-jobs', action='store_true',
        help='also partition complete unreferenced public check jobs with their old measurements (v2)',
    )
    parser.add_argument(
        '--include-superseded-checks', action='store_true',
        help='extend --include-completed-jobs to public checks replaced by a current tracked result',
    )
    parser.add_argument('--compress-cold', action='store_true',
                        help='store only the cold database as a verified gzip stream')
    parser.add_argument('--offline-copy', action='store_true', help='confirm this is a stopped, independent copy')
    parser.add_argument('--confirm', help='matching preview token from the same copy')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.data.strip():
        parser.error('--data cannot be empty')
    if args.max_active_bytes is not None and (
        args.max_active_bytes <= 0 or not args.offline_copy or not args.partition_into
    ):
        parser.error('A positive --max-active-bytes requires --offline-copy and --partition-into.')
    if args.retention_days is not None and not args.history_retention:
        parser.error('--retention-days requires --history-retention.')
    if args.history_retention:
        if args.offline_copy or args.include_completed_jobs or args.include_superseded_checks or args.compress_cold:
            parser.error('History retention cannot be combined with offline operations.')
        if args.history_retention in ('preview', 'enable', 'once'):
            if args.retention_days is None or args.limit is None:
                parser.error('Supply --retention-days and --limit.')
        elif args.retention_days is not None or args.limit is not None:
            parser.error('Only preview, enable and once take retention settings.')
        if (args.history_retention in ('enable', 'once', 'undo', 'disable')) != (args.confirm is not None):
            parser.error('Supply --confirm only for enable, once, disable or undo.')
    elif args.weekly_archive:
        if args.offline_copy or args.include_completed_jobs or args.include_superseded_checks or args.compress_cold:
            parser.error('Weekly archive policy cannot be combined with offline operations.')
        if args.weekly_archive in ('preview', 'enable'):
            if args.limit is None or not 1 <= args.limit <= orphan_evidence.MAX_MOVES:
                parser.error('Choose a weekly --limit from 1 to 10000.')
        elif args.limit is not None:
            parser.error('--limit is only for weekly archive preview or enable.')
        if (args.weekly_archive in ('enable', 'undo')) != (args.confirm is not None):
            parser.error('Only enable and undo require --confirm with their matching token.')
    elif args.limit is not None:
        parser.error('--limit requires --weekly-archive or --history-retention.')
    if args.compact_into is not None and not args.compact_into.strip():
        parser.error('--compact-into cannot be empty')
    if args.partition_into is not None and not args.partition_into.strip():
        parser.error('--partition-into cannot be empty')
    if args.restore_partition_into is not None and not args.restore_partition_into.strip():
        parser.error('--restore-partition-into cannot be empty')
    action = (
        'archive'
        if args.archive
        else 'restore'
        if args.restore
        else 'compact'
        if args.compact_into is not None
        else 'partition'
        if args.partition_into is not None
        else 'restore-partition'
        if args.restore_partition_into is not None
        else None
    )
    if args.compress_cold and (action not in (None, 'partition') or args.weekly_review is not None):
        parser.error('--compress-cold is for previews and --partition-into only.')
    if args.include_superseded_checks and not args.include_completed_jobs:
        parser.error('--include-superseded-checks requires --include-completed-jobs.')
    if args.include_completed_jobs and action not in (None, 'partition'):
        parser.error('--include-completed-jobs is for previews and --partition-into only.')
    if args.weekly_archive or args.history_retention:
        pass  # The policy has separate confirmation tokens.
    elif args.weekly_review is not None:
        if not args.offline_copy or args.confirm is not None or args.include_completed_jobs:
            parser.error('--weekly-review requires --offline-copy without --confirm or --include-completed-jobs.')
    elif action == 'restore-partition':
        if not args.offline_copy or args.confirm is not None:
            parser.error('A stopped offline copy without --confirm is required to restore a partition.')
    elif action and args.max_active_bytes is None and not (args.offline_copy and args.confirm):
        parser.error('A stopped offline copy and a matching preview token are required.')
    elif not action and (args.offline_copy or args.confirm is not None):
        parser.error('Choose an explicit operation for the confirmation.')
    try:
        if args.history_retention:
            from . import orphan_retention
            result = orphan_retention.command(args.data, args.history_retention, args.retention_days,
                                              args.limit, args.confirm)
        elif args.weekly_archive:
            from . import orphan_weekly
            result = orphan_weekly.command(args.data, args.weekly_archive, args.limit, args.confirm)
        elif args.weekly_review is not None:
            result = _weekly_review(args.data, args.weekly_review)
        elif action == 'compact':
            result = _compact(args.data, args.compact_into, args.confirm)
        elif action == 'partition':
            options = dict(include_completed_jobs=args.include_completed_jobs,
                           include_superseded_checks=args.include_superseded_checks, compress_cold=args.compress_cold)
            if args.max_active_bytes is None:
                result = _partition(args.data, args.partition_into, args.confirm, **options)
            else:
                result = _limited_partition(args.data, args.partition_into, args.max_active_bytes,
                                            args.confirm, **options)
        elif action == 'restore-partition':
            result = _restore_partition(args.data, args.restore_partition_into)
        elif action:
            result = _move(args.data, action, args.confirm)
        else:
            result = report(args.data, include_completed_jobs=args.include_completed_jobs,
                            include_superseded_checks=args.include_superseded_checks, compress_cold=args.compress_cold)
    except ReportError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
        print('Cannot inspect the selected database and annotations safely.', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
