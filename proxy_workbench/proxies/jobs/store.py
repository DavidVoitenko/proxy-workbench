"""Job and item lifecycle: one persisted run of the workbench.

A job fixes its input — collection, profile revision, item list — when it is
created, and keeps every finished observation across pause, cancel and crash.
A repeat of the same request with the same idempotency key returns the same job
instead of a second one, and ``resume`` works on the items the job was created
with: it never widens the scope and never re-uses membership that has since
left the collection.

State lives in the four tables of migration 6 (``job``, ``job_item``,
``job_event``, ``checkpoint``). The standalone schema and value types live in
``jobs_contract``. The store combines queue and lifecycle writes here with
queries in ``jobs_reads`` and checkpoint management in ``jobs_recovery``.
A recheck creates a new job with new items (§6.3), so the previous run
keeps its history, its last completed result and its queue.

This module owns state only. Driving items (claiming, probing, publishing) is
`proxies/checks/pipeline.py`'s job; a second worker loop is deliberately not introduced here.

Contract: the shared contract (job and item states), §3.3 (migration 6),
§5.4 (error codes), §5.6 (structured events), §6.4 (one DB writer).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from itertools import islice
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence

from proxy_workbench.base.feed_cursor import CompletedFeeds
from .contract import (
    CODE_INTERRUPTED, CODE_OBSOLETE_MEMBERSHIP, CODE_OK, DEFAULT_MAX_QUEUE_ITEMS,
    ITEM_STATES, ITEM_TRANSITIONS, JOB_TRANSITIONS, TERMINAL_ITEM_STATES,
    TERMINAL_JOB_STATES, UNFINISHED_ITEM_STATES,
    Busy, Conflict, IdempotencyConflict, ItemNotFound, Job, JobEvent, JobItem,
    QueueItem, QueueLimit, RetryDeferred, Scope, StateConflict, Validation,
    _ITEM_COLUMNS, _JOB_COLUMNS,
    _canonical, _text, _validate_queue_identity, install_list_indexes,
)
from .reads import JobReadsMixin
from .recovery import JobRecoveryMixin

# Keep the original module as the import location for callers and migrations.
from .contract import (
    ACTIVE_JOB_STATES as ACTIVE_JOB_STATES,
    DEFAULT_HEARTBEAT_TIMEOUT_S as DEFAULT_HEARTBEAT_TIMEOUT_S,
    DETAIL_ALL_FAILED as DETAIL_ALL_FAILED,
    DETAIL_BUDGET as DETAIL_BUDGET,
    DETAIL_CANCELLED as DETAIL_CANCELLED,
    DETAIL_COMPLETE as DETAIL_COMPLETE,
    DETAIL_CRASHED as DETAIL_CRASHED,
    DETAIL_EMPTY as DETAIL_EMPTY,
    DETAIL_STOPPED as DETAIL_STOPPED,
    JOB_STATES as JOB_STATES,
    LIST_INDEXES as LIST_INDEXES,
    MIGRATION as MIGRATION,
    RESERVED_CHECKPOINTS as RESERVED_CHECKPOINTS,
    SCHEMA as SCHEMA,
    JobError as JobError,
    JobNotFound as JobNotFound,
    Progress as Progress,
    Recovery as Recovery,
    _CHECKPOINT_COLUMNS as _CHECKPOINT_COLUMNS,
    _EVENT_COLUMNS as _EVENT_COLUMNS,
    _SUMMARY_COLUMNS as _SUMMARY_COLUMNS,
    _digest as _digest,
    _event_json as _event_json,
    _event_number as _event_number,
    _freeze as _freeze,
    _plain as _plain,
    install_schema as install_schema,
    schedule_deferrals as schedule_deferrals,
    stream_id as stream_id,
)
from .reads import _INDEXED_PROGRESS as _INDEXED_PROGRESS, scope_sql as scope_sql
from .recovery import _CHECKPOINT_NAME_RE as _CHECKPOINT_NAME_RE

#: Payload keys refused in events and checkpoints: an event is persisted in
#: cleartext and travels to every consumer, so credentials never enter it.
#: `access_id` and `secret_ref` stay allowed.
FORBIDDEN_PAYLOAD_KEYS = frozenset({
    'password', 'passwd', 'secret', 'token', 'credentials', 'credential', 'api_key',
    'authorization', 'auth', 'userinfo', 'proxy_auth', 'bearer',
})
_USERINFO_RE = re.compile(r'(?i)[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^/\s@]*@')


def _check_public_payload(value: Any, path: str = 'data') -> None:
    """Refuse secrets in anything that is persisted or streamed (F29, §5.6).

    Two shapes are detectable and are refused: a key that names a credential,
    and a value that carries URL userinfo.  Free text is the caller's
    responsibility — a diagnostic string must be a message of `base/diagnostics.py`,
    never a copy of an exception or a response body.
    """
    # Both literals are mandatory in _USERINFO_RE. Most values are
    # hashes or event codes, for which a regex scan is unnecessary.
    if type(value) is str and ('://' not in value or '@' not in value):
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key).lower() in FORBIDDEN_PAYLOAD_KEYS:
                raise Validation(f'{path}.{key} must not carry credentials')
            _check_public_payload(item, f'{path}.{key}')
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _check_public_payload(item, f'{path}[{index}]')
    elif isinstance(value, str):
        if _USERINFO_RE.search(value):
            raise Validation(f'{path} must not carry URL userinfo')


def new_job_id() -> str:
    """Job ids are opaque and unique, like the ones the GUI already hands out."""
    return 'job-' + secrets.token_hex(8)


def _input_digest(kind: str, scope: Scope, queue: Sequence[QueueItem]) -> str:
    """What a job was asked to do: kind, scope and the exact queue of the request."""
    rows = ((item.item_id, item.endpoint_id, item.access_id, item.access_revision) for item in queue)
    return _digest_rows(kind, scope, rows)[0]


def _digest_rows(kind: str, scope: Scope, rows: Iterable[tuple]) -> tuple[str, int]:
    """Hash an ordered queue from either a submission or a SQLite cursor."""
    # Keep the canonical [kind, scope_json, [[...], ...]] byte stream.
    # Queue fields are scalars, so they need no recursive copy via _plain.
    prefix = _canonical([kind, scope.canonical()])[:-1] + ',['
    digest = hashlib.sha256(prefix.encode('utf-8'))
    source = iter(rows)
    count = 0
    while batch := list(islice(source, 1024)):
        if count:
            digest.update(b',')
        block = json.dumps(batch, sort_keys=True, separators=(',', ':'), allow_nan=False)
        digest.update(block[1:-1].encode('utf-8'))
        count += len(batch)
    digest.update(b']]')
    return digest.hexdigest(), count


class WriterGate:
    """At most one DB-writing executor at a time.

    In process this is a plain non-reentrant lock.  Across processes the
    integrator passes the existing `workbench.lock` callback as ``os_lock``, so
    this module never grows a second file-lock implementation; that callback is
    expected to raise ``OSError`` when the lock is taken.
    """

    def __init__(self, *, os_lock: Any = None) -> None:
        self._lock = threading.Lock()
        self._owner: str | None = None
        self._os_lock = os_lock

    @property
    def owner(self) -> str | None:
        return self._owner

    @property
    def busy(self) -> bool:
        return self._owner is not None

    @contextlib.contextmanager
    def hold(self, owner: str, path: Any = None):
        owner = _text(owner, 'owner', max_length=256)
        if not self._lock.acquire(blocking=False):
            raise Busy(f'the database is being written by {self._owner}')
        try:
            if self._os_lock is None:
                self._owner = owner
                yield owner
                return
            try:
                with self._os_lock(path):
                    self._owner = owner
                    yield owner
            except OSError as exc:
                raise Busy(f'database is locked: {exc}') from None
        finally:
            self._owner = None
            self._lock.release()


def _summarize_ids(ids: Sequence[str], limit: int = 50) -> dict:
    """Event payload for a potentially huge id list: count plus a bounded sample."""
    ordered = sorted(ids)
    payload: dict[str, Any] = {'count': len(ordered)}
    if ordered:
        payload['items'] = ordered[:limit]
        payload['truncated'] = len(ordered) > limit
    return payload


SCAN_BATCH_SIZE = 128
PROTECTED_QUEUE_LIMIT = 500


class JobStore(JobReadsMixin, JobRecoveryMixin):
    """Persistent job and item state over one SQLite connection.

    The store owns its transactions: every mutation runs in ``BEGIN IMMEDIATE``,
    so with the single-writer rule of §6.4 two callers can never interleave a
    read-modify-write (idempotency, item claims, event sequence numbers).
    """

    def __init__(self, conn: sqlite3.Connection, *, clock=time.time,
                 max_queue_items: int = DEFAULT_MAX_QUEUE_ITEMS) -> None:
        self._conn = conn
        self._clock = clock
        self.max_queue_items = int(max_queue_items)
        self._last_job = None

    # -- plumbing ---------------------------------------------------------

    def _now(self, now: float | None = None) -> float:
        return float(self._clock() if now is None else now)

    @contextlib.contextmanager
    def _write(self):
        conn = self._conn
        if conn.in_transaction:
            # The scanner writes a result and its observation before moving
            # the item. Keep those changes atomic instead of attempting a
            # nested BEGIN (or implicitly committing them via isolation_level).
            conn.execute('SAVEPOINT workbench_job_write')
            try:
                yield conn
            except BaseException:
                conn.execute('ROLLBACK TO SAVEPOINT workbench_job_write')
                conn.execute('RELEASE SAVEPOINT workbench_job_write')
                raise
            else:
                conn.execute('RELEASE SAVEPOINT workbench_job_write')
            return
        saved = conn.isolation_level
        if saved is not None:
            conn.isolation_level = None
        try:
            conn.execute('BEGIN IMMEDIATE')
            try:
                yield conn
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute('ROLLBACK')
                raise
            conn.execute('COMMIT')
        finally:
            if saved is not None:
                conn.isolation_level = saved

    def _emit(self, conn: sqlite3.Connection, job_id: str, type_: str, code: str,
              data: Mapping[str, Any] | None = None, *, item_id: str | None = None,
              at: float | None = None) -> JobEvent:
        payload: dict[str, Any] = dict(data or {})
        if item_id is not None:
            payload['item_id'] = item_id
        _check_public_payload(payload)
        row = conn.execute('SELECT max(seq) FROM job_event WHERE job_id=?', (job_id,)).fetchone()
        seq = 1 if row is None or row[0] is None else int(row[0]) + 1
        stamp = self._now(at)
        conn.execute(
            'INSERT INTO job_event (job_id, seq, at, type, code, data_json) VALUES (?,?,?,?,?,?)',
            (job_id, seq, stamp, type_, code, _canonical(payload)))
        return JobEvent(job_id=job_id, seq=seq, at=stamp, type=type_, code=code,
                        data=MappingProxyType(payload), item_id=item_id)

    def emit(self, job_id: str, type: str, code: str = CODE_OK,
             data: Mapping[str, Any] | None = None, *, item_id: str | None = None) -> JobEvent:
        """Append one structured event of a job (no aggregated log lines)."""
        _text(type, 'event type', max_length=64)
        _text(code, 'event code', max_length=64)
        with self._write() as conn:
            self._job(conn, job_id)
            return self._emit(conn, job_id, type, code, data, item_id=item_id)

    def _put_checkpoint(self, conn: sqlite3.Connection, job_id: str, name: str,
                        state: Mapping[str, Any], at: float | None = None) -> dict:
        stamp = self._now(at)
        if name in ('execution', 'collection') and 'completed_feeds' in state:
            feeds = state['completed_feeds']
            if type(feeds) is CompletedFeeds:
                counters = dict(state)
                del counters['completed_feeds']
                _check_public_payload(counters, f'checkpoint.{name}')
                if feeds.store(conn, job_id, name, stamp, _canonical(counters)):
                    return {'name': name, 'at': stamp, 'state': dict(counters, completed_feeds=list(feeds))}
                state = dict(counters, completed_feeds=sorted(feeds))
        _check_public_payload(state, f'checkpoint.{name}')
        conn.execute(
            'INSERT INTO checkpoint (job_id, name, at, state_json) VALUES (?,?,?,?)'
            ' ON CONFLICT(job_id, name) DO UPDATE SET at=excluded.at, state_json=excluded.state_json',
            (job_id, name, stamp, _canonical(state)))
        return {'name': name, 'at': stamp, 'state': dict(state)}

    def _control_replayed(self, conn: sqlite3.Connection, job_id: str, action: str,
                          idempotency_key: str) -> bool:
        rows = conn.execute(
            "SELECT data_json FROM job_event WHERE job_id=? AND type='job.state' ORDER BY seq",
            (job_id,))
        for (raw,) in rows:
            data = json.loads(raw or '{}')
            if data.get('action') == action and data.get('idempotency_key') == idempotency_key:
                return True
        return False

    def _insert_items(self, conn: sqlite3.Connection, job_id: str, items: Iterable[QueueItem]) -> int:
        queue = {}
        for item in items:
            if item.item_id in queue:
                raise Validation(f'duplicate item_id {item.item_id}: one item is checked once')
            queue[item.item_id] = item
        if not queue:
            return 0
        if len(queue) > self.max_queue_items:
            raise QueueLimit(f'{len(queue)} items exceed max_queue_items={self.max_queue_items}')
        insert = 'INSERT INTO job_item (job_id, item_id, endpoint_id, access_id, access_revision, state) '
        first = next(iter(queue.values()))
        try:
            # The normal check queue varies only by endpoint. Bind each ID
            # once, in insertion order, and share the other three parameters.
            if len(queue) >= 1024 and all(
                    item.item_id == item.endpoint_id and item.access_id == first.access_id
                    and item.access_revision == first.access_revision for item in queue.values()):
                # Even an unusably low limit must attempt the insert and
                # raise SQLite's binding error inside the transaction.
                size = max(1, min(2048, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 3))
                ids = iter(queue)
                while batch := tuple(islice(ids, size)):
                    values = ','.join(['(?)'] * len(batch))
                    conn.execute(insert + "SELECT ?,column1,column1,?,?,'pending' FROM (VALUES " + values + ')',
                                 (job_id, first.access_id, first.access_revision, *batch))
            else:
                conn.executemany(insert + "VALUES (?,?,?,?,?,'pending')",
                                 ((job_id, item.item_id, item.endpoint_id, item.access_id, item.access_revision)
                                  for item in queue.values()))
        except sqlite3.IntegrityError as exc:
            raise Validation(f'item already queued: {exc}') from None
        return len(queue)

    def _set_state(self, conn: sqlite3.Connection, job: Job, new_state: str, *,
                   at: float | None = None, reason_code: str | None = None,
                   event_data: Mapping[str, Any] | None = None) -> Job:
        if new_state not in JOB_TRANSITIONS.get(job.state, frozenset()):
            raise StateConflict(f'{job.state} -> {new_state} is not a job transition')
        stamp = self._now(at)
        finished = stamp if new_state in TERMINAL_JOB_STATES else None
        conn.execute(
            'UPDATE job SET state=?, started_at=coalesce(started_at, ?), finished_at=? WHERE id=?',
            (new_state, stamp if new_state == 'running' else None, finished, job.id))
        payload = {'from': job.state, 'to': new_state}
        payload.update(event_data or {})
        self._emit(conn, job.id, 'job.state', reason_code or CODE_OK, payload, at=stamp)
        return self._job(conn, job.id)

    def _requeue(self, conn: sqlite3.Connection, job_id: str) -> dict:
        """Reset only active rows and summarize all pending work in this transaction."""
        active = tuple(state for state in UNFINISHED_ITEM_STATES if state != 'pending')
        placeholders = ','.join('?' * len(active))
        conn.execute(
            f"UPDATE job_item SET state='pending' WHERE job_id=? AND state IN ({placeholders})",
            (job_id, *active))
        count = conn.execute("SELECT count(*) FROM job_item WHERE job_id=? AND state='pending'",
                             (job_id,)).fetchone()[0]
        if not count:
            return {'count': 0}
        # Match _summarize_ids without sorting or holding every identifier.
        # A long pending queue can use the primary key in item order. For
        # a short tail, let SQLite use the state index and sort just the tail.
        # Unary + on the ordering expression prevents SQLite preferring a
        # full primary-key walk for a handful of widely separated rows.
        state, order = ('+state', 'item_id') if count >= 1024 else ('state', '+item_id')
        sample = conn.execute(
            f"SELECT item_id FROM job_item WHERE job_id=? AND {state}='pending' ORDER BY {order} LIMIT 50",
            (job_id,))
        return {'count': count, 'items': [row[0] for row in sample], 'truncated': count > 50}

    # -- creation ---------------------------------------------------------

    def create_job(self, kind: str, scope: Scope, items: Iterable[QueueItem] = (), *,
                   idempotency_key: str | None = None, job_id: str | None = None) -> Job:
        """Create a ``created`` job with its scope and queue fixed.

        With an ``idempotency_key`` the request is idempotent: the same
        key and the same input return the same job, the same key with a
        different input is ``E_CONFLICT_IDEMPOTENCY``.
        """
        kind = _text(kind, 'kind', max_length=64)
        if not isinstance(scope, Scope):
            raise Validation('scope must be a Scope')
        queue = list(items)
        digest = _input_digest(kind, scope, queue)
        with self._write() as conn:
            if idempotency_key is not None:
                _text(idempotency_key, 'idempotency_key', max_length=256)
                row = conn.execute(
                    f'SELECT {", ".join(_JOB_COLUMNS)} FROM job WHERE idempotency_key=?',
                    (idempotency_key,)).fetchone()
                if row is not None:
                    existing = self._job_from_row(row)
                    if existing.input_digest != digest:
                        raise IdempotencyConflict(
                            f'key {idempotency_key!r} is already bound to job {existing.id}')
                    return existing
            job_id = job_id or new_job_id()
            if conn.execute('SELECT 1 FROM job WHERE id=?', (job_id,)).fetchone() is not None:
                raise Conflict(f'job {job_id} already exists')
            # Files migrated by base/storage/db.py never ran install_schema: the first job
            # written brings the list indexes along (a no-op once they exist,
            # and undone together with the job if this transaction fails).
            install_list_indexes(conn)
            if idempotency_key is not None:
                # A keyed API submission can grow millions of item events.
                # Index only transitions, before the first result is written.
                # Older files still replay correctly without this index.
                conn.execute("CREATE INDEX IF NOT EXISTS job_event_transition "
                             "ON job_event(job_id, seq) WHERE type='job.state'")
            stamp = self._now()
            conn.execute(
                'INSERT INTO job (id, kind, state, scope_json, input_digest, profile_id,'
                ' profile_revision, collection_id, idempotency_key, created_at, started_at, finished_at)'
                ' VALUES (?,?,?,?,?,?,?,?,?,?,NULL,NULL)',
                (job_id, kind, 'created', scope.to_json(), digest, scope.profile_id,
                 scope.profile_revision, scope.collection_id, idempotency_key, stamp))
            queued = self._insert_items(conn, job_id, queue)
            self._emit(conn, job_id, 'job.state', CODE_OK,
                       {'from': None, 'to': 'created', 'kind': kind, 'queued': queued,
                        'input_digest': digest}, at=stamp)
            return self._job(conn, job_id)

    def submit(self, kind: str, scope: Scope, items: Iterable[QueueItem] = (), *,
               idempotency_key: str | None = None) -> Job:
        """Create and queue a job in one call — what ``POST /v1/jobs`` needs.

        A replay of the same request returns the job that request produced, in
        whatever state it has reached.  The caller asked "run this", was answered
        with a job id, and repeating the question must not become a different
        answer: a job that is already running, finished, cancelled or recovered
        is still *that* job.  Queueing it again would both break the state
        machine and do the one thing F11 forbids — the same request producing a
        second run.
        """
        job = self.create_job(kind, scope, items, idempotency_key=idempotency_key)
        if job.state != 'created':
            return job
        return self.queue(job.id)

    def enqueue(self, job_id: str, items: Iterable[QueueItem]) -> int:
        """Add items to a job that has not started.  Impossible afterwards: the
        queue of a running job is its fixed input."""
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.state != 'created':
                raise StateConflict(f'queue is fixed in state {job.state}')
            count = self._insert_items(conn, job_id, items)
            self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': count})
            return count

    def _run_batch_scope(self, conn, job_id):
        job = self._job(conn, job_id)
        if (job.kind != 'run' or job.state != 'running' or job.cli_owned
                or job.scope.filters.get('check_as_collected') is not True):
            raise StateConflict('only a running incremental API run can append items')
        if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                            (job.collection_id,)).fetchone():
            raise Validation('collection is unavailable')
        # Resolve the pinned named revision first, then legacy profile IDs.
        named = f'{job.profile_id}@{job.profile_revision}'
        profile = conn.execute('SELECT revision, archived_at FROM profiles WHERE id IN (?,?) '
                               'ORDER BY id=? DESC LIMIT 1', (named, job.profile_id, named)).fetchone()
        if not profile or profile[1] is not None or (profile[0] or 1) != job.profile_revision:
            raise Validation('profile is unavailable')
        saved = self._get_checkpoint(conn, job_id, 'collection')
        sealed = bool(saved and saved['state'].get('queue_ready'))
        limit = job.scope.budgets.get('max_items')
        if limit is not None and (type(limit) is not int or limit < 0):
            raise Validation('max_items must be a non-negative integer')
        return job, saved, sealed, limit

    @staticmethod
    def _insert_run_ids(conn, job_id, keys):
        from proxy_workbench.base.storage.db import PUBLIC_ACCESS_ID

        values = ','.join(['(?)'] * len(keys))
        inserted = conn.execute(
            'INSERT INTO job_item(job_id, item_id, endpoint_id, access_id, access_revision, state) '
            f"SELECT ?,column1,column1,?,1,'pending' FROM (VALUES {values})",
            (job_id, PUBLIC_ACCESS_ID, *keys))
        if inserted.rowcount != len(keys):
            raise StateConflict('incomplete run queue batch')

    def seed_run_queue(self, job_id):
        """Admit the first collection in canonical order under a single write lock."""
        from proxy_workbench.base.storage.db import PUBLIC_ACCESS_ID

        with self._write() as conn:
            job, _, sealed, limit = self._run_batch_scope(conn, job_id)
            if sealed or conn.execute('SELECT 1 FROM job_item WHERE job_id=? LIMIT 1', (job_id,)).fetchone():
                raise StateConflict('direct admission requires an empty, open queue')
            protocol = job.scope.filters.get('protocol', 'all')
            if protocol != 'all' or limit is not None:
                # The query reads only endpoints and membership. Unlike a
                # resumed run it never consults the journal being written.
                from ..checks.engine import collection_queue_keys
                keys = collection_queue_keys(conn, job.collection_id, protocol=protocol, limit=limit)
                size = max(1, min(2048, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 2))
                total = 0
                while batch := tuple(islice(keys, size)):
                    for key in batch:
                        _validate_queue_identity(key, key, 1)
                    total += len(batch)
                    if total > self.max_queue_items:
                        raise QueueLimit(f'run exceeds max_queue_items={self.max_queue_items}')
                    self._insert_run_ids(conn, job_id, batch)
                if total:
                    self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': total})
                return total
            # Membership is unique per collection. Validate its keys with the
            # same rule as QueueItem before copying them under the same lock.
            total = 0
            for key, in conn.execute('SELECT endpoint_id FROM membership WHERE collection_id=?', (job.collection_id,)):
                _validate_queue_identity(key, key, 1)
                total += 1
                if total > self.max_queue_items:
                    raise QueueLimit(f'run exceeds max_queue_items={self.max_queue_items}')
            if not total:
                return 0
            inserted = conn.execute(
                'INSERT INTO job_item(job_id, item_id, endpoint_id, access_id, access_revision, state) '
                "SELECT ?,m.endpoint_id,m.endpoint_id,?,1,'pending' FROM membership m "
                'CROSS JOIN endpoints e ON e.id=m.endpoint_id WHERE m.collection_id=? ORDER BY e.canonical',
                (job_id, PUBLIC_ACCESS_ID, job.collection_id))
            if inserted.rowcount != total:
                raise StateConflict('incomplete run queue batch')
            self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': total})
            return total

    def _run_member_scope(self, conn, job_id):
        job, _, sealed, limit = self._run_batch_scope(conn, job_id)
        if sealed:
            raise StateConflict('the run queue is sealed')
        queued = conn.execute('SELECT count(*) FROM job_item WHERE job_id=?', (job_id,)).fetchone()[0]
        return job, queued, None if limit is None else max(0, limit - queued)

    def resume_run_queue(self, job_id):
        """Recover the membership cursor and free slots from one journal snapshot."""
        from ..checks.engine import collection_queue

        with self._write() as conn:
            job, queued, slots = self._run_member_scope(conn, job_id)
            if slots == 0:
                return None, 0
            end = conn.execute('SELECT coalesce(max(rowid),0) FROM membership').fetchone()[0]
            if slots is not None and slots < 1024 and end < 1024:
                # Keep the ordinary small batch path for a small database.
                members = collection_queue(conn, job.collection_id, protocol=job.scope.filters.get('protocol', 'all'),
                                           exclude_job_id=job_id, limit=slots)
                added = len(self.append_run_batch(job_id, members)) if members else 0
            else:
                added = self._append_run_members(conn, job, queued, slots, None)
            return end, None if slots is None else slots - added

    def append_run_members(self, job_id, *, rowid_window=None):
        """Add unqueued members of a resumed or growing run without a Python item list."""
        with self._write() as conn:
            job, queued, slots = self._run_member_scope(conn, job_id)
            if slots == 0:
                return 0
            return self._append_run_members(conn, job, queued, slots, rowid_window)

    def _append_run_members(self, conn, job, queued, slots, rowid_window):
        from proxy_workbench.base.storage.db import PUBLIC_ACCESS_ID
        from ..checks.engine import _ordered_member_query, _queue_protocols

        # Read one extra member to distinguish an exact fit from an
        # overflow. The job's explicit limit always takes precedence.
        available = max(0, self.max_queue_items - queued)
        maximum = min(available + 1, 2**63 - 1)
        if slots is not None:
            maximum = min(maximum, slots)
        patterns = _queue_protocols(job.scope.filters.get('protocol', 'all'))
        last = conn.execute('SELECT coalesce(max(rowid),0) FROM job_item').fetchone()[0]

        def insert(query, params):
            # Finish the SELECT before opening another cursor on the journal.
            return conn.execute(
                'INSERT INTO job_item(job_id,item_id,endpoint_id,access_id,access_revision,state) '
                "SELECT ?,endpoint_id,endpoint_id,?,1,'pending' FROM (" + query + ')',
                (job.id, PUBLIC_ACCESS_ID, *params)).rowcount

        added = 0
        if rowid_window is None and maximum < 1024:
            # A dense collection can fill the remaining slots from the
            # canonical index alone. Allow for an already queued prefix.
            prefix = 'SELECT id, canonical FROM endpoints'
            if patterns:
                prefix = ' UNION ALL '.join([prefix + ' WHERE canonical GLOB ?'] * len(patterns))
            added = insert(
                f'SELECT e.id AS endpoint_id FROM ({prefix} ORDER BY canonical LIMIT ?) e '
                'CROSS JOIN membership m ON m.endpoint_id=e.id WHERE m.collection_id=? '
                'AND NOT EXISTS (SELECT 1 FROM job_item j WHERE j.job_id=? AND j.item_id=e.id) '
                'ORDER BY e.canonical LIMIT ?',
                (*patterns, queued + max(32, 2 * maximum), job.collection_id, job.id, maximum))
        if added < maximum:
            # A sparse prefix still comes first. The journal now excludes
            # those rows as well, and both statements roll back together.
            added += insert(*_ordered_member_query(conn, job.collection_id, patterns, maximum - added,
                                                   job.id, rowid_window))
        if added > available:
            raise QueueLimit(f'run exceeds max_queue_items={self.max_queue_items}')
        if added:
            # Validate new identities without rereading old observations.
            count = 0
            for key, in conn.execute('SELECT endpoint_id FROM job_item NOT INDEXED '
                                     'WHERE rowid>? AND job_id=?', (last, job.id)):
                _validate_queue_identity(key, key, 1)
                count += 1
            if count != added:
                raise StateConflict('incomplete run queue batch')
            self._emit(conn, job.id, 'job.progress', CODE_OK, {'queued': added})
        return added

    def append_run_batch(self, job_id: str, items: Iterable[QueueItem], *, seal: bool = False) -> list[QueueItem]:
        """Admit public members once while an opted-in API run is collecting.

        The original request digest stays fixed. The worker selects protocols,
        and this transaction checks membership and seals the final queue.
        """
        from proxy_workbench.base.storage.db import PUBLIC_ACCESS_ID

        if type(seal) is not bool or not isinstance(items, Iterable) or isinstance(items, (str, bytes, Mapping)):
            raise Validation('expected a batch of queue items and a boolean seal')
        with self._write() as conn:
            job, saved, sealed, limit = self._run_batch_scope(conn, job_id)
            # Empty sweeps and the final seal still validate the live scope,
            # but cannot consume another queue slot.
            total = 0
            if type(items) not in (tuple, list) or items:
                total = conn.execute('SELECT count(*) FROM job_item WHERE job_id=?', (job_id,)).fetchone()[0]
            size = max(1, min(2048, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 2))
            source = iter(items)
            added = []
            while sealed or limit is None or total < limit:
                batch = {}
                for item in islice(source, size):
                    if (not isinstance(item, QueueItem) or item.item_id != item.endpoint_id
                            or item.access_id != PUBLIC_ACCESS_ID or item.access_revision != 1):
                        raise Validation('expected a public endpoint with its default access')
                    batch.setdefault(item.item_id, item)
                if not batch:
                    break
                marks = ','.join('?' * len(batch))
                members = dict(conn.execute(
                    'SELECT m.endpoint_id, j.item_id FROM membership m '
                    'LEFT JOIN job_item j ON j.job_id=? AND j.item_id=m.endpoint_id '
                    f'WHERE m.collection_id=? AND m.endpoint_id IN ({marks})',
                    (job_id, job.collection_id, *batch)))
                if len(members) != len(batch):
                    raise Validation('endpoint is outside the collection')
                fresh = [key for key in batch if members[key] is None]
                if not fresh:
                    continue
                if sealed:
                    raise StateConflict('the run queue is sealed')
                if limit is not None:
                    fresh = fresh[:limit - total]
                if total + len(fresh) > self.max_queue_items:
                    raise QueueLimit(f'run exceeds max_queue_items={self.max_queue_items}')
                self._insert_run_ids(conn, job_id, fresh)
                added.extend(batch[key] for key in fresh)
                total += len(fresh)
            if seal and not sealed:
                state = saved['state'] if saved else dict(requests=0, bytes=0, seconds=0, added=0)
                self._put_checkpoint(conn, job_id, 'collection', dict(state, queue_ready=True))
                self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': len(added), 'phase': 'check'})
            elif added:
                self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': len(added)})
            return added

    def freeze_run_queue(self, job_id: str, collection: Mapping[str, Any], select_items) -> dict | None:
        """Snapshot a run's check phase once, including an empty selection.

        The submitted input digest covers the request, not the result of
        collection. Read membership under the same lock as the phase change.
        """
        started = time.monotonic()
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.kind != 'run':
                raise StateConflict('only a combined run can defer its queue')
            if job.state != 'running':
                return None
            saved = self._get_checkpoint(conn, job_id, 'collection')
            if saved and saved['state'].get('queue_ready'):
                return saved['state']
            if conn.execute('SELECT 1 FROM job_item WHERE job_id=? LIMIT 1', (job_id,)).fetchone():
                raise StateConflict('the run already has a queue')
            count = self._insert_items(conn, job_id, select_items())
            checkpoint = dict(collection, queue_ready=True,
                              seconds=collection.get('seconds', 0) + (time.monotonic() - started))
            if (job.scope.filters.get('no_sources') is True
                    and job.scope.filters.get('reuse_fresh') is False and 0 < count <= PROTECTED_QUEUE_LIMIT):
                # The input digest belongs to the submitted request. Bind the
                # deferred queue separately for a protected interruption review.
                items = conn.execute('SELECT item_id,endpoint_id,access_id,access_revision FROM job_item '
                                     'WHERE job_id=? ORDER BY rowid', (job_id,))
                checkpoint['queue_digest'] = _digest_rows(job.kind, job.scope, map(tuple, items))[0]
            self._put_checkpoint(conn, job_id, 'collection', checkpoint)
            self._emit(conn, job_id, 'job.progress', CODE_OK, {'queued': count, 'phase': 'check'})
            return checkpoint

    def queue(self, job_id: str) -> Job:
        """``created`` -> ``queued``: waiting for the single DB writer or a slot."""
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.state == 'queued':
                return job
            return self._set_state(conn, job, 'queued')

    # -- lifecycle --------------------------------------------------------

    def start(self, job_id: str, *, reason_code: str | None = None) -> Job:
        """``queued`` -> ``running``.  Refused while another job is running.

        The refusal is ``E_CONFLICT_BUSY`` rather than a second writer on the
        same database.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.state == 'running':
                return job
            if job.state != 'queued':
                raise StateConflict(f'start is not allowed in state {job.state}')
            other = conn.execute(
                'SELECT id FROM job WHERE state=? AND id<>? LIMIT 1', ('running', job_id)).fetchone()
            if other is not None:
                raise Busy(f'job {other[0]} is running')
            started = self._set_state(conn, job, 'running', reason_code=reason_code)
            self._put_checkpoint(conn, job_id, 'heartbeat', {'at': self._now(), 'owner': job_id})
            return started

    def pause(self, job_id: str, *, reason_code: str | None = None,
              idempotency_key: str | None = None) -> Job:
        """Stop cleanly and stay resumable; finished observations stay finished.

        Idempotent both by state (pausing a paused job changes nothing) and by
        key: a replayed pause cannot stop a job that has since resumed.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if idempotency_key is not None and self._control_replayed(conn, job_id, 'pause', idempotency_key):
                return job
            if job.state == 'paused':
                return job
            if job.state not in ('created', 'queued', 'running'):
                raise StateConflict(f'pause is not allowed in state {job.state}')
            requeued = self._requeue(conn, job_id)
            data = {'action': 'pause', 'idempotency_key': idempotency_key,
                    'requeued': requeued}
            if job.state == 'created':
                job = self._set_state(conn, job, 'queued', reason_code=reason_code, event_data=data)
            job = self._set_state(conn, job, 'paused', reason_code=reason_code, event_data=data)
            self._put_checkpoint(conn, job_id, 'interrupt', {'at': self._now(), 'reason': 'paused'})
            return job

    def resume(self, job_id: str, *, scope: Scope | None = None, member_ids: Iterable[str] | None = None,
               membership_epoch: int | None = None, idempotency_key: str | None = None,
               expected_seq: int | None = None) -> Job:
        """``paused`` -> ``queued`` on exactly the items the job was created with.

        ``scope`` is accepted only to be checked: a different scope is
        ``E_CONFLICT_REVISION``, because a changed profile is a new job (§6.2),
        not a continuation.  ``member_ids`` marks queued items that have left
        the collection as ``blocked`` instead of measuring them.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if idempotency_key is not None and self._control_replayed(conn, job_id, 'resume', idempotency_key):
                return job
            # The operator may have left the confirmation open through a
            # resume and another pause in a different window.
            if expected_seq is not None and (type(expected_seq) is not int
                                             or expected_seq != self.last_seq(job_id)):
                raise Conflict('job changed since preview')
            if scope is not None:
                if not isinstance(scope, Scope):
                    raise Validation('scope must be a Scope')
                if scope.canonical() != job.scope.canonical():
                    raise Conflict('resume keeps the recorded scope; submit a new job instead')
            if member_ids is not None:
                self._drop_obsolete(conn, job_id, member_ids, membership_epoch)
                job = self._job(conn, job_id)
            if job.state == 'queued':
                return job
            if job.state != 'paused':
                raise StateConflict(f'resume is not allowed in state {job.state}')
            requeued = self._requeue(conn, job_id)
            data = {'action': 'resume', 'idempotency_key': idempotency_key,
                    'requeued': requeued}
            job = self._set_state(conn, job, 'queued', reason_code=None, event_data=data)
            self._put_checkpoint(conn, job_id, 'interrupt', {'at': self._now(), 'reason': 'resumed'})
            return job

    def cancel(self, job_id: str, *, reason_code: str | None = None,
               idempotency_key: str | None = None) -> Job:
        """Explicit user cancellation.  Items are left exactly as they are, so
        the queue of unfinished work and every finished observation survive."""
        with self._write() as conn:
            job = self._job(conn, job_id)
            if idempotency_key is not None and self._control_replayed(conn, job_id, 'cancel', idempotency_key):
                return job
            if job.state == 'cancelled':
                return job
            if job.terminal:
                raise StateConflict(f'cancel is not allowed in state {job.state}')
            data = {'action': 'cancel', 'idempotency_key': idempotency_key}
            job = self._set_state(conn, job, 'cancelled', reason_code=reason_code, event_data=data)
            return job

    def retry(self, job_id: str, *, items: Iterable[str] | None = None, scope: Scope | None = None,
              kind: str | None = None, idempotency_key: str | None = None) -> Job:
        """Start a new job from what a finished one did not complete (§6.2).

        The old job is never touched: its history, its last completed result and
        its queue stay readable, and the new job gets new items.
        """
        retried, _ = self._retry(job_id, items=items, scope=scope, kind=kind,
                                 idempotency_key=idempotency_key, in_collection=False)
        return retried

    def retry_in_collection(self, job_id: str, *, idempotency_key: str | None = None) -> tuple[Job | None, int]:
        """Retry within the live collection. Return the number of excluded items
        and no new job if all remaining items were blocked or removed.
        """
        return self._retry(job_id, items=None, scope=None, kind=None,
                           idempotency_key=idempotency_key, in_collection=True)

    @staticmethod
    def _retry_subset(conn, job_id, items):
        """Match requested IDs in bounded reads, retaining caller order and duplicate checks."""
        size = max(1, min(1024, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1))
        ids = iter(items)
        while batch := tuple(islice(ids, size)):
            marks = ','.join('?' * len(batch))
            found = {row[0]: row for row in conn.execute(
                'SELECT item_id,endpoint_id,access_id,access_revision,state FROM job_item '
                f'WHERE job_id=? AND item_id IN ({marks})', (job_id, *batch))}
            for key in batch:
                row = found.get(key)
                if row is None:
                    raise ItemNotFound(f'{job_id}/{key}')
                if row[4] != 'done':
                    yield QueueItem(row[1], row[0], row[2], row[3])

    @staticmethod
    def _retry_rows(rows):
        for item, endpoint, access, revision in rows:
            _validate_queue_identity(item, endpoint, revision)
            yield item, endpoint, access, revision

    def _retry(self, job_id, *, items, scope, kind, idempotency_key, in_collection):
        with self._write() as conn:
            job = self._job(conn, job_id)
            # Retry a run's eligible check items only. A new collection
            # requires a new submission, never a retry of the fixed queue.
            new_kind = kind or ('recheck' if job.kind in ('run', 'scan', 'recheck', 'export') else job.kind)
            if new_kind == 'run':
                raise StateConflict('retry cannot start collection')
            if job.kind == 'run':
                saved = self._get_checkpoint(conn, job_id, 'collection')
                if not saved or not saved['state'].get('queue_ready'):
                    raise StateConflict('collection has no check queue to retry')
            if idempotency_key is not None:
                row = conn.execute(
                    f'SELECT {", ".join(_JOB_COLUMNS)} FROM job WHERE idempotency_key=?',
                    (idempotency_key,)).fetchone()
                if row is not None:
                    existing = self._job_from_row(row)
                    origin = conn.execute(
                        'SELECT data_json FROM job_event WHERE job_id=? AND seq=1',
                        (existing.id,)).fetchone()
                    try:
                        details = json.loads(origin[0]) if origin else {}
                    except (TypeError, ValueError):
                        details = {}
                    if (existing.id == job.id or existing.kind != new_kind
                            or not isinstance(details, dict) or details.get('retry_of') != job.id):
                        raise IdempotencyConflict(
                            f'key {idempotency_key!r} is already bound to job {existing.id}')
                    return existing, details.get('excluded_blocked', 0)
            if scope is not None and scope.canonical() != job.scope.canonical():
                raise Conflict('a changed scope is a new job, not a retry of this one')
            # Replay an existing successful retry above. A new retry must
            # honor a persisted service deadline even after an API restart.
            # Refuse before scanning or copying the queue or binding a key.
            if job.kind in ('check', 'scan', 'quick_test', 'recheck', 'pool_recheck', 'run'):
                from proxy_workbench.base.http_outcomes import service_stop
                execution = self._get_checkpoint(conn, job_id, 'execution')
                if execution:
                    now = self._now()
                    stop = service_stop(execution['state'], now=now, started=job.created_at)
                    if stop.get('next_attempt_at') is not None:
                        raise RetryDeferred(stop['next_attempt_at'], now, stop.get('target_status'))
                # Retry would give an interrupted private search another
                # allowance and discard its goal progress and service stop.
                if job.kind == 'run' and (job.protected_cli_search or self.has_search_pause(job_id)
                        or job.private_search and execution and 'interruption' in execution['state']):
                    raise Conflict('an interrupted private search can only continue in the same job')
            excluded = 0
            if items is None:
                # The digest and the copy use the same order and the same
                # transaction. Never load a list of JobItems or their verdicts.
                source = "FROM job_item j WHERE j.job_id=? AND j.state<>'done'"
                params = (job_id,)
                if in_collection:
                    source += " AND j.state<>'blocked'"
                    if new_kind in ('check', 'recheck', 'quick_test', 'pool_recheck'):
                        if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                            (job.collection_id,)).fetchone():
                            raise Conflict('the original collection is no longer active')
                        source += (' AND EXISTS (SELECT 1 FROM membership m WHERE m.collection_id=?'
                                   ' AND m.endpoint_id=j.endpoint_id)')
                        params += (job.collection_id,)
                source += ' ORDER BY j.rowid'
                columns = 'j.item_id,j.endpoint_id,j.access_id,j.access_revision'
                rows = conn.execute(f'SELECT {columns} {source}', params)
                digest, count = _digest_rows(new_kind, job.scope, self._retry_rows(rows))
                if in_collection:
                    remaining = conn.execute(
                        "SELECT count(*) FROM job_item WHERE job_id=? AND state<>'done'", (job_id,)).fetchone()[0]
                    excluded = remaining - count
                    if not count and excluded:
                        return None, excluded
            else:
                queue = list(self._retry_subset(conn, job_id, items))
                count = len(queue)
                digest = _input_digest(new_kind, job.scope, queue)
            if not count:
                raise StateConflict('nothing to retry: every item is done')
            if count > self.max_queue_items:
                raise QueueLimit(f'{count} items exceed max_queue_items={self.max_queue_items}')
            stamp = self._now()
            new_id = new_job_id()
            conn.execute(
                'INSERT INTO job (id, kind, state, scope_json, input_digest, profile_id,'
                ' profile_revision, collection_id, idempotency_key, created_at, started_at, finished_at)'
                ' VALUES (?,?,?,?,?,?,?,?,?,?,NULL,NULL)',
                (new_id, new_kind, 'created', job.scope.to_json(), digest, job.profile_id,
                 job.profile_revision, job.collection_id, idempotency_key, stamp))
            if items is None:
                try:
                    copied = conn.execute(
                        'INSERT INTO job_item (job_id,item_id,endpoint_id,access_id,access_revision,state) '
                        f"SELECT ?,{columns},'pending' {source}", (new_id, *params))
                except sqlite3.IntegrityError as exc:
                    raise Validation(f'cannot copy retry queue: {exc}') from None
                if copied.rowcount != count:
                    raise Validation('retry queue changed during copy')
            else:
                self._insert_items(conn, new_id, queue)
            self._emit(conn, new_id, 'job.state', CODE_OK,
                       {'from': None, 'to': 'created', 'kind': new_kind, 'queued': count,
                        'input_digest': digest, 'retry_of': job.id, 'retried_items': count,
                        **({'excluded_blocked': excluded} if excluded else {})}, at=stamp)
            self._set_state(conn, self._job(conn, new_id), 'queued',
                            event_data={'action': 'retry', 'retry_of': job.id})
            return self._job(conn, new_id), excluded

    def finish(self, job_id: str, *, state: str | None = None, reason_code: str | None = None,
               now: float | None = None) -> Job:
        """End a running job.  Without an explicit state the result follows the
        items: all terminal -> ``succeeded``, some unfinished -> ``partial``."""
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.terminal:
                return job
            if job.state not in ('running', 'queued'):
                raise StateConflict(f'finish is not allowed in state {job.state}')
            if job.state == 'queued':
                # A queued job has no items in flight: finishing it is a decision
                # of the worker, not something the queue state implies.
                raise StateConflict('a queued job must be started before it can finish')
            if state is None:
                unfinished = conn.execute(
                    f'SELECT count(*) FROM job_item WHERE job_id=? AND state NOT IN'
                    f' ({",".join("?" * len(TERMINAL_ITEM_STATES))})',
                    (job_id, *sorted(TERMINAL_ITEM_STATES))).fetchone()[0]
                state = 'partial' if unfinished else 'succeeded'
            if state not in TERMINAL_JOB_STATES:
                raise Validation(f'{state} is not a terminal job state')
            return self._set_state(conn, job, state, at=now, reason_code=reason_code)

    def fail(self, job_id: str, *, reason_code: str, detail: str = '', now: float | None = None) -> Job:
        """Record an execution error as a diagnosis, keeping everything measured."""
        _text(reason_code, 'reason_code', max_length=64)
        _check_public_payload({'detail': detail}, 'fail')
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.terminal:
                return job
            return self._set_state(conn, job, 'failed', at=now, reason_code=reason_code,
                                   event_data={'detail': detail} if detail else None)

    def record_execution(self, job_id: str, checkpoint: Mapping[str, Any], *,
                         failure_detail: str | None = None) -> Job:
        """Publish the outcome and counters in one transaction.

        A pause or cancel committed while the worker was finishing takes
        precedence. Its completed measurements and cost are still retained.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if failure_detail is not None:
                if not job.terminal and job.state != 'paused':
                    job = self.fail(job_id, reason_code=checkpoint.get('error') or CODE_INTERRUPTED,
                                    detail=failure_detail)
            elif job.state == 'running':
                job = self.finish(job_id, state='partial' if checkpoint.get('state') == 'partial' else 'succeeded',
                                  reason_code=checkpoint.get('stop_reason') or CODE_OK)
            self.save_checkpoint(job_id, 'execution', checkpoint)
            return job

    # -- membership -------------------------------------------------------

    def sync_membership(self, job_id: str, member_ids: Iterable[str], *,
                        membership_epoch: int | None = None) -> dict:
        """Mark queued items that left the collection as ``blocked``.

        Only removals are applied: ``resume`` never gains items it did not have
        (scope is fixed) and never measures an address that is no longer a
        member.  Returns the blocked items and the counts behind it.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.terminal:
                raise StateConflict(f'membership of a finished job is history, state {job.state}')
            return self._drop_obsolete(conn, job_id, member_ids, membership_epoch)

    def _drop_obsolete(self, conn: sqlite3.Connection, job_id: str, member_ids: Iterable[str],
                       membership_epoch: int | None) -> dict:
        members = set(member_ids)
        placeholders = ','.join('?' * len(UNFINISHED_ITEM_STATES))
        rows = conn.execute(
            f'SELECT item_id, endpoint_id FROM job_item WHERE job_id=? AND state IN ({placeholders})',
            (job_id, *UNFINISHED_ITEM_STATES)).fetchall()
        dropped = [row for row in rows if row[1] not in members]
        if not dropped:
            return {'blocked': 0, 'items': []}
        conn.executemany(
            'UPDATE job_item SET state=?, error_code=? WHERE job_id=? AND item_id=?',
            [('blocked', CODE_OBSOLETE_MEMBERSHIP, job_id, row[0]) for row in dropped])
        payload = _summarize_ids([row[0] for row in dropped])
        payload['membership_epoch'] = membership_epoch
        self._emit(conn, job_id, 'item.state', CODE_OBSOLETE_MEMBERSHIP, payload)
        return {'blocked': len(dropped), 'items': [row[0] for row in dropped]}

    # -- queue and items --------------------------------------------------

    def claim(self, job_id: str, *, item_id: str | None = None) -> JobItem | None:
        """Take the next queued item into ``probing``; ``None`` when the queue is empty.

        A ``prefiltered`` item is claimable as well: the cheap prefilter already
        passed, so the full measurement is what comes next.
        """
        claimable = ('pending', 'prefiltered')
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.state != 'running':
                raise StateConflict(f'claiming requires a running job, state is {job.state}')
            if item_id is not None:
                item = self._item(conn, job_id, item_id)
                row = (item.job_id, item.item_id, item.endpoint_id, item.access_id,
                       item.access_revision, item.state, item.observation_id, item.error_code)
            else:
                row = conn.execute(
                    f'SELECT {", ".join(_ITEM_COLUMNS)} FROM job_item WHERE job_id=? AND state IN (?,?)'
                    ' ORDER BY rowid LIMIT 1', (job_id, *claimable)).fetchone()
                if row is None:
                    return None
            if row[5] not in claimable:
                raise StateConflict(f'item {row[1]} is {row[5]}, not queued')
            self._item_state(conn, self._item_from_row(row), 'probing')
            return self._item(conn, job_id, row[1])

    def mark_prefiltered(self, job_id: str, item_id: str) -> JobItem:
        """The cheap TCP prefilter passed (§6.3); the item stays resumable."""
        with self._write() as conn:
            return self._item_state(conn, self._item(conn, job_id, item_id), 'prefiltered')

    def record_observation(self, job_id: str, item_id: str, observation_id: str) -> JobItem:
        """Attach a finished measurement to its item before the verdict is known.

        The id is written in the same transaction as the call, so a stop between
        "measured" and "judged" still leaves the observation recoverable.
        """
        _text(observation_id, 'observation_id', max_length=256)
        with self._write() as conn:
            item = self._item(conn, job_id, item_id)
            if item.terminal:
                raise StateConflict(f'item {item_id} is already {item.state}')
            conn.execute('UPDATE job_item SET observation_id=? WHERE job_id=? AND item_id=?',
                         (observation_id, job_id, item_id))
            self._emit(conn, job_id, 'item.observation', CODE_OK, {'observation_id': observation_id},
                       item_id=item_id)
            return self._item(conn, job_id, item_id)

    def finish_item(self, job_id: str, item_id: str, state: str, *, observation_id: str | None = None,
                    error_code: str | None = None, verdict: Mapping[str, Any] | None = None) -> JobItem:
        """Terminal state of an item, written together with its observation id.

        ``done`` requires ``observation_id``: "done" means there is an
        observation with an explicit measurement time (§6.3), and the write is
        atomic, so a refused call leaves the item and its measurement untouched.
        """
        if state not in ITEM_STATES:
            raise Validation(f'unknown item state {state}')
        if state == 'done' and not observation_id:
            raise Validation('done requires the observation_id of a finished measurement')
        if observation_id is not None:
            _text(observation_id, 'observation_id', max_length=256)
        if error_code is not None:
            _text(error_code, 'error_code', max_length=64)
        payload = dict(verdict or {})
        _check_public_payload(payload, 'verdict')
        with self._write() as conn:
            item = self._item(conn, job_id, item_id)
            if item.terminal:
                raise StateConflict(f'item {item_id} is already {item.state}')
            if observation_id is not None:
                conn.execute('UPDATE job_item SET observation_id=? WHERE job_id=? AND item_id=?',
                             (observation_id, job_id, item_id))
            item = self._item_state(conn, item, state, error_code=error_code)
            self._emit(conn, job_id, 'item.verdict', error_code or CODE_OK,
                       {'state': state, 'verdict': payload, 'observation_id': observation_id},
                       item_id=item_id)
            return item

    def finish_scan_batch(self, job_id: str, items: Iterable[tuple[str, str, str | None, str | None]]) -> None:
        """Claim and finish up to 128 scan items atomically, retaining individual events."""
        if not isinstance(items, Iterable) or isinstance(items, (str, bytes, Mapping)):
            raise Validation('expected a batch of scan items')
        batch = {}
        events = []

        def event(kind, code, payload):
            _check_public_payload(payload)
            events.append((kind, code, _canonical(payload)))

        for item in items:
            if len(batch) >= SCAN_BATCH_SIZE:
                raise Validation(f'a scan batch holds at most {SCAN_BATCH_SIZE} items')
            if not isinstance(item, tuple) or len(item) != 4:
                raise Validation('expected item_id, state, observation_id and error_code')
            item_id, state, observation_id, error_code = item
            _text(item_id, 'item_id', max_length=256)
            if item_id in batch:
                raise Validation('duplicate item_id in scan batch')
            if state == 'partial':
                if observation_id is not None or error_code is not None:
                    raise Validation('a reused partial item has no new observation or error')
                verdict = {'reused': True}
            elif state in ('done', 'unreachable'):
                _text(observation_id, 'observation_id', max_length=256)
                if error_code is not None:
                    _text(error_code, 'error_code', max_length=64)
                    _check_public_payload(error_code, 'error_code')
                event('item.observation', CODE_OK, {'item_id': item_id, 'observation_id': observation_id})
                verdict = {}
            else:
                raise Validation('invalid scan item state')
            event('item.verdict', error_code or CODE_OK,
                  {'item_id': item_id, 'state': state, 'verdict': verdict, 'observation_id': observation_id})
            batch[item_id] = (state, observation_id, error_code)

        if not batch:
            return
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.state != 'running':
                raise StateConflict(f'claiming requires a running job, state is {job.state}')
            marks = ','.join('?' * len(batch))
            scope = f'job_id=? AND item_id IN ({marks})'
            ids = (job_id, *batch)
            states = dict(conn.execute(f'SELECT item_id, state FROM job_item WHERE {scope}', ids))
            for item_id, (state, _, _) in batch.items():
                if item_id not in states:
                    raise ItemNotFound(f'{job_id}/{item_id}')
                if ('probing' not in ITEM_TRANSITIONS.get(states[item_id], ())
                        or state not in ITEM_TRANSITIONS['probing']):
                    raise StateConflict(f'item {item_id} is {states[item_id]}, not queued')

            claimed = conn.execute(f"UPDATE job_item SET state='probing' WHERE {scope}", ids)
            if claimed.rowcount != len(batch):
                raise StateConflict('incomplete scan batch claim')
            # At most 7 * 128 + 1 bindings, within SQLite's older limit of 999.
            # Requeued observations and error codes survive absent replacements.
            case = 'CASE item_id ' + 'WHEN ? THEN ? ' * len(batch) + 'END'
            fields = [value for index in range(3) for key, values in batch.items() for value in (key, values[index])]
            finished = conn.execute(
                f'UPDATE job_item SET state={case}, observation_id=coalesce({case}, observation_id), '
                f"error_code=coalesce({case}, error_code) WHERE {scope} AND state='probing'", (*fields, *ids))
            if finished.rowcount != len(batch):
                raise StateConflict('incomplete scan batch verdict')

            # Reserve exactly the sequence used by this transaction. A rollback
            # or an intervening event cannot leave stale numbers in the store.
            last = conn.execute('SELECT max(seq) FROM job_event WHERE job_id=?', (job_id,)).fetchone()[0]
            seq = int(last or 0)
            for start in range(0, len(events), SCAN_BATCH_SIZE):
                chunk = events[start:start + SCAN_BATCH_SIZE]
                args = []
                for kind, code, data in chunk:
                    seq += 1
                    args.extend((job_id, seq, self._now(), kind, code, data))
                values = ','.join(['(?,?,?,?,?,?)'] * len(chunk))
                inserted = conn.execute(
                    'INSERT INTO job_event (job_id, seq, at, type, code, data_json) VALUES ' + values, args)
                if inserted.rowcount != len(chunk):
                    raise StateConflict('incomplete scan batch events')

            counts_job = job_id if job.kind == 'run' else None
            if job.kind == 'check' and job.cli_owned and job.scope.filters.get('batch_of'):
                # Only a child of this exact CLI invocation can advance its
                # root's totals. Every observation still names its own batch.
                root = self._job(conn, job.scope.filters['batch_of'])
                if (root.kind == 'run' and root.cli_owned and root.collection_id == job.collection_id
                        and root.profile_id == job.profile_id and root.profile_revision == job.profile_revision
                        and root.scope.filters.get('cli_run') == job.scope.filters['cli_run']):
                    counts_job = root.id
            if counts_job and job.scope.filters.get('reuse_fresh', True):
                # A reused verdict can point at an earlier job's observation.
                # Classify only this bounded batch, in the verdict transaction.
                # A standalone lifecycle store may have no observation table.
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observations'").fetchone():
                    observations = tuple(values[1] for values in batch.values())
                    new = conn.execute(f'SELECT count(*) FROM observations WHERE id IN ({marks}) AND job_id=?',
                                       (*observations, job_id)).fetchone()[0]
                    previous = (self._get_checkpoint(conn, counts_job, 'run_counts') or {}).get('state', {})
                    self._put_checkpoint(conn, counts_job, 'run_counts', {
                        'new_checks': previous.get('new_checks', 0) + new,
                        'reused_checks': previous.get('reused_checks', 0) + len(batch) - new,
                    })

    def _item_state(self, conn: sqlite3.Connection, item: JobItem, new_state: str, *,
                    error_code: str | None = None) -> JobItem:
        if new_state not in ITEM_TRANSITIONS.get(item.state, frozenset()):
            raise StateConflict(f'item {item.item_id}: {item.state} -> {new_state} is not a transition')
        conn.execute('UPDATE job_item SET state=?, error_code=coalesce(?, error_code)'
                     ' WHERE job_id=? AND item_id=?', (new_state, error_code, item.job_id, item.item_id))
        return self._item(conn, item.job_id, item.item_id)
