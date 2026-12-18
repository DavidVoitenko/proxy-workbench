"""Job and item lifecycle: one persisted run of the workbench.

A job fixes its input — collection, profile revision, item list — when it is
created, and keeps every finished observation across pause, cancel and crash.
A repeat of the same request with the same idempotency key returns the same job
instead of a second one, and ``resume`` works on the items the job was created
with: it never widens the scope and never re-uses membership that has since
left the collection.

State lives in the four tables of the shared contract (``job``,
``job_item``, ``job_event``, ``checkpoint``), which this module co-owns with
``db.py``: :func:`install_schema` is the single DDL statement set for them, so
the migrator and the store cannot drift apart. Nothing outside those tables is
written, and no job is ever deleted — a recheck is a new job with new items
(§6.3), so the previous run keeps its history, its last completed result and
its queue.

This module owns state only. Driving items (claiming, probing, publishing) is
`pipeline.py`'s job; a second worker loop is deliberately not introduced here.

Contract: the shared contract (job and item states), §3.3 (migration 6),
§5.4 (error codes), §5.6 (structured events), §6.4 (one DB writer).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from itertools import islice
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence

from .feed_cursor import CompletedFeeds

#: Migration number that owns the four tables below.
MIGRATION = 6

SCHEMA = (
    'CREATE TABLE IF NOT EXISTS job('
    'id TEXT PRIMARY KEY, kind TEXT, state TEXT, scope_json TEXT, input_digest TEXT,'
    ' profile_id TEXT, profile_revision INTEGER, collection_id TEXT, idempotency_key TEXT,'
    ' created_at REAL, started_at REAL, finished_at REAL)',
    'CREATE TABLE IF NOT EXISTS job_item('
    'job_id TEXT NOT NULL REFERENCES job(id), item_id TEXT NOT NULL, endpoint_id TEXT,'
    ' access_id TEXT, access_revision INTEGER, state TEXT, observation_id TEXT, error_code TEXT,'
    ' PRIMARY KEY(job_id, item_id))',
    'CREATE TABLE IF NOT EXISTS job_event('
    'job_id TEXT, seq INTEGER, at REAL, type TEXT, code TEXT, data_json TEXT,'
    ' PRIMARY KEY(job_id, seq))',
    'CREATE TABLE IF NOT EXISTS checkpoint('
    'job_id TEXT, name TEXT, at REAL, state_json TEXT, PRIMARY KEY(job_id, name))',
)

#: Optional ordering indexes for job lists. Without them every jobs page sorts
#: the whole table on each poll; with them a page reads only its own rows. They
#: are additive: no column, no data migration and no ``user_version`` change.
#: A file without them stays valid and returns the same rows, only slower, so
#: they are created only on paths that already write (schema install, creating
#: a job), never by a read.
LIST_INDEXES = (
    'CREATE INDEX IF NOT EXISTS job_created ON job(created_at, id)',
    'CREATE INDEX IF NOT EXISTS job_collection_created ON job(collection_id, created_at, id)',
    'CREATE INDEX IF NOT EXISTS job_state_created ON job(state, created_at, id)',
)

_JOB_COLUMNS = ('id', 'kind', 'state', 'scope_json', 'input_digest', 'profile_id',
                'profile_revision', 'collection_id', 'idempotency_key', 'created_at',
                'started_at', 'finished_at')
_SUMMARY_COLUMNS = ('id', 'kind', 'state', 'profile_id', 'profile_revision', 'collection_id',
                    'created_at', 'started_at', 'finished_at')
_ITEM_COLUMNS = ('job_id', 'item_id', 'endpoint_id', 'access_id', 'access_revision',
                 'state', 'observation_id', 'error_code')
_EVENT_COLUMNS = ('seq', 'at', 'type', 'code', 'data_json')
_CHECKPOINT_COLUMNS = ('job_id', 'name', 'at', 'state_json')

JOB_STATES = ('created', 'queued', 'running', 'paused', 'succeeded', 'partial',
              'failed', 'cancelled', 'timed_out')
TERMINAL_JOB_STATES = frozenset({'succeeded', 'partial', 'failed', 'cancelled', 'timed_out'})
ACTIVE_JOB_STATES = frozenset({'queued', 'running'})
ITEM_STATES = ('pending', 'prefiltered', 'probing', 'done', 'unreachable', 'blocked',
               'partial', 'failed')
TERMINAL_ITEM_STATES = frozenset({'done', 'unreachable', 'blocked', 'partial', 'failed'})
UNFINISHED_ITEM_STATES = tuple(state for state in ITEM_STATES if state not in TERMINAL_ITEM_STATES)

# Seek to the next distinct state on (job_id, state), then let SQLite
# count that contiguous range. This avoids grouping every queue row and
# still discovers states written by another version of the workbench.
# The final NULL also counts legacy rows with no state through SQL IS.
# SQLite counts the whole B-tree by page. When both adjacent ranges
# are small, subtract their exact sizes to recover this job's total.
# Derive one common state from it. The thresholds affect cost only.
_INDEXED_PROGRESS = """
    WITH RECURSIVE states(value) AS (
        SELECT (SELECT state FROM job_item
                WHERE job_id=?1 AND state IS NOT NULL ORDER BY state LIMIT 1)
        UNION ALL
        SELECT (SELECT state FROM job_item
                WHERE job_id=?1 AND state>states.value ORDER BY state LIMIT 1)
        FROM states WHERE value IS NOT NULL
    ), queue(skipped) AS (
        SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM job_item WHERE job_id<?1 LIMIT 1 OFFSET 32)
                     AND NOT EXISTS (SELECT 1 FROM job_item WHERE job_id>?1 LIMIT 1 OFFSET 32)
                    THEN (SELECT value FROM states
                          WHERE EXISTS (SELECT 1 FROM job_item
                                        WHERE job_id=?1 AND state=states.value LIMIT 1 OFFSET 31)
                          ORDER BY value=?2 DESC LIMIT 1) END
    )
    SELECT value, CASE WHEN value=skipped THEN NULL
                       ELSE (SELECT count(*) FROM job_item WHERE job_id=?1 AND state IS states.value) END,
           CASE WHEN value=skipped THEN (SELECT count(*) FROM job_item)
                                        - (SELECT count(*) FROM job_item WHERE job_id<?1)
                                        - (SELECT count(*) FROM job_item WHERE job_id>?1) END,
           (SELECT max(seq) FROM job_event WHERE job_id=?1)
    FROM states CROSS JOIN queue"""

#: Job state machine of the shared contract.
JOB_TRANSITIONS = {
    'created': frozenset({'queued', 'cancelled', 'failed'}),
    'queued': frozenset({'running', 'paused', 'cancelled', 'timed_out', 'failed'}),
    'running': frozenset({'paused', 'succeeded', 'partial', 'failed', 'cancelled', 'timed_out'}),
    'paused': frozenset({'queued', 'cancelled', 'failed', 'timed_out'}),
    'succeeded': frozenset(),
    'partial': frozenset(),
    'failed': frozenset(),
    'cancelled': frozenset(),
    'timed_out': frozenset(),
}

#: Item state machine of the shared contract.  Terminal states are absorbing here:
#: a repeated check is a new item of a new job, never a rewritten one.
ITEM_TRANSITIONS = {
    'pending': frozenset({'prefiltered', 'probing', 'blocked'}),
    'prefiltered': frozenset({'probing', 'blocked'}),
    'probing': frozenset({'done', 'unreachable', 'blocked', 'partial', 'failed'}),
    'done': frozenset(),
    'unreachable': frozenset(),
    'blocked': frozenset(),
    'partial': frozenset(),
    'failed': frozenset(),
}

#: `state_detail` values shared with the snapshot contract.
DETAIL_COMPLETE = 'complete'
DETAIL_EMPTY = 'empty_no_match'
DETAIL_ALL_FAILED = 'all_failed'
DETAIL_BUDGET = 'budget_exhausted'
DETAIL_STOPPED = 'stopped'
DETAIL_CANCELLED = 'cancelled'
DETAIL_CRASHED = 'crashed'

#: Item state and code for a queued address that left the collection after the
#: job was created: `blocked` means "refused before measuring", never "checked".
CODE_OBSOLETE_MEMBERSHIP = 'OBSOLETE_MEMBERSHIP'
CODE_OK = 'OK'
CODE_INTERRUPTED = 'E_STATE_JOB_INTERRUPTED'

#: Checkpoint rows the store writes itself; callers may not overwrite them.
RESERVED_CHECKPOINTS = ('heartbeat', 'suspend', 'interrupt', 'run_counts')

DEFAULT_MAX_QUEUE_ITEMS = 1_000_000
DEFAULT_HEARTBEAT_TIMEOUT_S = 300.0

#: Payload keys refused in events and checkpoints: an event is persisted in
#: cleartext and travels to every consumer, so credentials never enter it.
#: `access_id` and `secret_ref` stay allowed.
FORBIDDEN_PAYLOAD_KEYS = frozenset({
    'password', 'passwd', 'secret', 'token', 'credentials', 'credential', 'api_key',
    'authorization', 'auth', 'userinfo', 'proxy_auth', 'bearer',
})
_USERINFO_RE = re.compile(r'(?i)[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^/\s@]*@')
_CHECKPOINT_NAME_RE = re.compile(r'[A-Za-z0-9_.\-]{1,64}\Z')


class JobError(Exception):
    """Base class of every refusal this module makes, carrying a §5.4 code."""

    code = 'E_STATE_JOB_TRANSITION'

    def __init__(self, detail: str = '', code: str | None = None):
        super().__init__(f'{code or type(self).code}: {detail}' if detail else (code or type(self).code))
        self.detail = detail
        if code is not None:
            self.code = code


class JobNotFound(JobError):
    code = 'E_STATE_JOB_NOT_FOUND'


class ItemNotFound(JobError):
    code = 'E_STATE_ITEM_NOT_FOUND'


class Busy(JobError):
    code = 'E_CONFLICT_BUSY'


class Conflict(JobError):
    code = 'E_CONFLICT_REVISION'


class RetryDeferred(Conflict):
    """The target requested a wait that has not expired yet."""

    def __init__(self, until, now, status):
        super().__init__('wait for the target retry window before retrying this job')
        self.next_attempt_at = until
        self.retry_after = max(1, math.ceil(until - now))
        self.target_status = status


class IdempotencyConflict(Conflict):
    code = 'E_CONFLICT_IDEMPOTENCY'


class StateConflict(JobError):
    code = 'E_STATE_JOB_TRANSITION'


class Validation(JobError):
    code = 'E_VALIDATION_FIELD'


class QueueLimit(JobError):
    code = 'E_LIMIT_QUEUE'


def _plain(value: Any) -> Any:
    """Materialise frozen containers so ``json`` can serialise them."""
    if type(value) is str:
        return value
    if type(value) is CompletedFeeds:
        return list(value)
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _freeze(value: Any) -> Any:
    """Deep-freeze a JSON-shaped value so a scope cannot change after creation."""
    if type(value) is str:
        return value
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _canonical(value: Any) -> str:
    return json.dumps(_plain(value), sort_keys=True, separators=(',', ':'), allow_nan=False)


def _text(value: Any, field_name: str, *, max_length: int = 4096) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Validation(f'{field_name} must be a non-empty string')
    if len(value) > max_length:
        raise Validation(f'{field_name} is longer than {max_length} characters')
    return value


def _check_public_payload(value: Any, path: str = 'data') -> None:
    """Refuse secrets in anything that is persisted or streamed (F29, §5.6).

    Two shapes are detectable and are refused: a key that names a credential,
    and a value that carries URL userinfo.  Free text is the caller's
    responsibility — a diagnostic string must be a message of `diagnostics.py`,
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


def _digest(*parts: Any) -> str:
    return hashlib.sha256(_canonical(list(parts)).encode('utf-8')).hexdigest()


def new_job_id() -> str:
    """Job ids are opaque and unique, like the ones the GUI already hands out."""
    return 'job-' + secrets.token_hex(8)


def scope_sql(collection_ids, pool_ids):
    """SQL predicates for job alias j, shared by history and progress reads."""
    conditions, params = [], []
    if collection_ids is not None:
        conditions.append('j.collection_id IN (SELECT value FROM json_each(?))')
        params.append(json.dumps(sorted(collection_ids)))
    if pool_ids is not None:
        # Only a pool-restricted caller needs this one field from the
        # scope. Missing pool bindings on pool jobs must fail closed.
        conditions.append("""
            CASE WHEN json_valid(j.scope_json) THEN
                CASE WHEN json_type(j.scope_json, '$.filters.pool_id') = 'text'
                     THEN json_extract(j.scope_json, '$.filters.pool_id') IN (SELECT value FROM json_each(?))
                     ELSE json_extract(j.scope_json, '$.filters.pool_id') IS NULL
                          AND substr(j.kind, 1, 5) <> 'pool_' END
            ELSE 0 END""")
        params.append(json.dumps(sorted(pool_ids)))
    return conditions, params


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


@dataclass(frozen=True)
class Scope:
    """The input of a job, fixed when the job is created.

    ``profile_revision`` is part of it, so a job always names the rules it ran
    under; changing the profile afterwards cannot silently retarget a finished
    job (§6.2, `E_CONFLICT_REVISION`).
    """

    collection_id: str
    profile_id: str
    profile_revision: int
    profile_digest: str = ''
    filters: Mapping[str, Any] = field(default_factory=dict)
    budgets: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, 'collection_id', _text(self.collection_id, 'collection_id', max_length=256))
        object.__setattr__(self, 'profile_id', _text(self.profile_id, 'profile_id', max_length=256))
        if not isinstance(self.profile_revision, int) or isinstance(self.profile_revision, bool):
            raise Validation('profile_revision must be an integer')
        if self.profile_revision < 1:
            raise Validation('profile_revision starts at 1')
        object.__setattr__(self, 'profile_digest', str(self.profile_digest or ''))
        filters, budgets = _freeze(self.filters), _freeze(self.budgets)
        try:
            _canonical({'filters': filters, 'budgets': budgets})
        except (TypeError, ValueError) as exc:
            raise Validation(f'scope must be JSON: {exc}') from None
        object.__setattr__(self, 'filters', filters)
        object.__setattr__(self, 'budgets', budgets)

    @property
    def timeout_s(self) -> float | None:
        """Whole-job deadline in seconds, not a per-request one."""
        value = self.budgets.get('timeout_s') if 'timeout_s' in self.budgets else None
        if value is None:
            return None
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise Validation('budgets.timeout_s must be a positive number of seconds')
        return float(value)

    def canonical(self) -> str:
        return _canonical({
            'collection_id': self.collection_id,
            'profile_id': self.profile_id,
            'profile_revision': self.profile_revision,
            'profile_digest': self.profile_digest,
            'filters': self.filters,
            'budgets': self.budgets,
        })

    def digest(self) -> str:
        return _digest(self.canonical())

    def to_json(self) -> str:
        return self.canonical()

    @classmethod
    def from_json(cls, text: str | None) -> 'Scope':
        raw = json.loads(text or '{}')
        return cls(collection_id=raw.get('collection_id') or '', profile_id=raw.get('profile_id') or '',
                   profile_revision=int(raw.get('profile_revision') or 1),
                   profile_digest=raw.get('profile_digest') or '',
                   filters=raw.get('filters') or {}, budgets=raw.get('budgets') or {})


def _validate_queue_identity(item_id, endpoint_id, access_revision):
    _text(endpoint_id, 'endpoint_id', max_length=256)
    if item_id is not endpoint_id:
        _text(item_id, 'item_id', max_length=256)
    if access_revision is not None and (not isinstance(access_revision, int) or isinstance(access_revision, bool)):
        raise Validation('access_revision must be an integer')


@dataclass(frozen=True)
class QueueItem:
    """One queued unit of work: an endpoint, optionally with its access revision."""

    endpoint_id: str
    item_id: str = ''
    access_id: str | None = None
    access_revision: int | None = None

    def __post_init__(self) -> None:
        if not self.item_id:
            object.__setattr__(self, 'item_id', self.endpoint_id)
        _validate_queue_identity(self.item_id, self.endpoint_id, self.access_revision)

    def to_json(self) -> dict:
        return dict(endpoint_id=self.endpoint_id, item_id=self.item_id,
                    access_id=self.access_id, access_revision=self.access_revision)


@dataclass(frozen=True)
class Job:
    """A persisted run.  ``state`` and ``input_digest`` never change after creation."""

    id: str
    kind: str
    state: str
    scope: Scope
    input_digest: str
    profile_id: str
    profile_revision: int
    collection_id: str
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    idempotency_key: str | None = None

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL_JOB_STATES

    @property
    def active(self) -> bool:
        return self.state in ACTIVE_JOB_STATES

    @property
    def cli_owned(self) -> bool:
        """Only the CLI can reconstruct the collection cursor and batch budgets."""
        return 'cli_run' in self.scope.filters

    @property
    def private_search(self) -> bool:
        """A search submitted with a frozen queue by Desktop or the private API."""
        flags = self.scope.filters
        return self.kind == 'run' and (flags.get('desktop_find') is True or bool(flags.get('find_request')))

    @property
    def protected_cli_search(self) -> bool:
        """Only the CLI can dispatch this single, explicitly protected queue."""
        flags = self.scope.filters
        return (self.kind == 'run' and flags.get('cli_run') == 'quick-find-v2'
                and flags.get('quick_find_plan') == 2 and flags.get('pause_on_interruption') is True)

    def to_json(self) -> dict:
        scope = json.loads(self.scope.to_json())
        filters = scope['filters']
        if 'input_owner' in filters:
            for field in ('input_owner', 'input_sha256', 'source_digest', 'input_review'):
                filters.pop(field, None)
        if 'local_inputs' in filters:
            filters['inputs_total'] = len(filters.pop('local_inputs'))
            filters.pop('staged_candidates', None)
        return {
            'id': self.id, 'kind': self.kind, 'state': self.state, 'stream': stream_id(self.id),
            'scope': scope, 'input_digest': self.input_digest,
            'profile_id': self.profile_id, 'profile_revision': self.profile_revision,
            'collection_id': self.collection_id, 'created_at': self.created_at,
            'started_at': self.started_at, 'finished_at': self.finished_at,
        }


def schedule_deferrals(job: Job, execution=None) -> dict:
    """Safe public counts from one occurrence, never the addresses or the checkpoint."""
    flags = job.scope.filters
    if (job.kind not in ('check', 'recheck', 'pool_recheck')
            or not flags.get('schedule_run_id') or not flags.get('schedule_id')
            or 'quarantine_skipped' not in flags):
        return {}
    original = flags['quarantine_skipped']
    if type(original) is not int or not 0 <= original < 2**53:
        return {}
    saved = execution if isinstance(execution, dict) else {}
    skipped = saved.get('quarantine_skipped', original)
    if type(skipped) is not int or not original <= skipped < 2**53:
        return {}
    until = saved.get('quarantine_until', flags.get('quarantine_until'))
    if type(until) not in (int, float) or not 0 < until < 8640000000000 or not skipped:
        until = None
    info = dict(quarantine_skipped=skipped, quarantine_until=until,
                quarantine_before_queue=original, quarantine_in_queue=skipped - original)
    if job.state == 'partial':
        reason = saved.get('stop_reason')
        if ((reason == 'E_PUBLIC_QUARANTINE' and skipped) or
                (reason == 'E_STATE_NO_OBSERVATION' and not skipped)):
            info['stop_reason'] = reason
    return info


@dataclass(frozen=True)
class JobItem:
    """One unit of the queue.  Identified by ``(job_id, item_id)`` (§6.3)."""

    job_id: str
    item_id: str
    state: str
    endpoint_id: str | None = None
    access_id: str | None = None
    access_revision: int | None = None
    observation_id: str | None = None
    error_code: str | None = None

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL_ITEM_STATES

    def to_json(self) -> dict:
        return {
            'job_id': self.job_id, 'item_id': self.item_id, 'stream': stream_id(self.job_id),
            'state': self.state, 'endpoint_id': self.endpoint_id, 'access_id': self.access_id,
            'access_revision': self.access_revision, 'observation_id': self.observation_id,
            'error_code': self.error_code,
        }


@dataclass(frozen=True)
class JobEvent:
    """One structured event (§5.6).  ``seq`` is gapless per job, starting at 1."""

    job_id: str
    seq: int
    at: float
    type: str
    code: str
    data: Mapping[str, Any] = field(default_factory=dict)
    item_id: str | None = None

    def to_json(self) -> dict:
        return _event_json(self.job_id, self.seq, self.at, self.type, self.code, self.item_id,
                           json.loads(_canonical(self.data)))


def _event_json(job_id, seq, at, kind, code, item_id, data):
    # The caller supplies a detached payload. Replay detection uses the
    # stored key, but it must never reach subscribers.
    data.pop('idempotency_key', None)
    return {'stream': stream_id(job_id), 'seq': seq, 'at': at, 'type': kind,
            'job_id': job_id, 'item_id': item_id, 'code': code, 'data': data}


def _event_number(value):
    # Preserve _canonical's allow_nan=False, including overflowing exponents.
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('nonfinite event value')
    return number


@dataclass(frozen=True)
class Progress:
    """Structured progress of a job, read in one grouped query."""

    job_id: str
    state: str
    state_detail: str | None
    by_state: Mapping[str, int]
    total: int
    finished: int
    unfinished: int
    last_seq: int
    elapsed_s: float
    remaining_s: float | None
    deadline_at: float | None
    slept_s: float
    last_checkpoint: Mapping[str, Any] | None

    def to_json(self) -> dict:
        return {
            'stream': stream_id(self.job_id), 'job_id': self.job_id, 'state': self.state,
            'state_detail': self.state_detail, 'total': self.total, 'finished': self.finished,
            'unfinished': self.unfinished, 'by_state': dict(self.by_state),
            'last_seq': self.last_seq, 'elapsed_s': self.elapsed_s,
            'remaining_s': self.remaining_s, 'deadline_at': self.deadline_at,
            'slept_s': self.slept_s,
            'last_checkpoint': dict(self.last_checkpoint) if self.last_checkpoint else None,
        }


@dataclass(frozen=True)
class Recovery:
    """What :meth:`JobStore.recover` found after an unclean stop."""

    jobs: tuple[str, ...]
    requeued_items: int
    observations_kept: int

    def to_json(self) -> dict:
        return {'jobs': list(self.jobs), 'requeued_items': self.requeued_items,
                'observations_kept': self.observations_kept}


def stream_id(job_id: str) -> str:
    """Event stream name of a job (§5.7: a stream always exists before its first event)."""
    return f'job:{job_id}'


def install_schema(conn: sqlite3.Connection) -> None:
    """Create the four job tables of migration 6; idempotent and additive.

    `db.py` calls this from migration 6 so there is exactly one DDL statement
    set for these tables.  Besides them it only adds the optional
    :data:`LIST_INDEXES`; it never migrates a column or data.
    """
    conn.execute('BEGIN IMMEDIATE')
    try:
        for statement in SCHEMA:
            conn.execute(statement)
        install_list_indexes(conn)
    except BaseException:
        with contextlib.suppress(sqlite3.Error):
            conn.execute('ROLLBACK')
        raise
    conn.execute('COMMIT')


def install_list_indexes(conn: sqlite3.Connection) -> None:
    """Add the optional job list indexes inside the caller's write transaction.

    A historical ``job`` table that cannot take an index (for example one that
    lacks a column) keeps working without it: the failed statement is undone on
    its own and the surrounding transaction continues.
    """
    for statement in LIST_INDEXES:
        try:
            conn.execute(statement)
        except sqlite3.OperationalError as exc:
            # Only tolerate a known legacy schema. A failed write (notably
            # SQLITE_FULL) can roll back the entire enclosing transaction.
            if not conn.in_transaction or not str(exc).startswith('no such column:'):
                raise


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


class JobStore:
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

    @staticmethod
    def _job_from_row(row: Sequence[Any]) -> Job:
        values = dict(zip(_JOB_COLUMNS, row))
        return Job(
            id=values['id'], kind=values['kind'], state=values['state'],
            scope=Scope.from_json(values['scope_json']), input_digest=values['input_digest'],
            profile_id=values['profile_id'], profile_revision=values['profile_revision'],
            collection_id=values['collection_id'], created_at=values['created_at'],
            started_at=values['started_at'], finished_at=values['finished_at'],
            idempotency_key=values['idempotency_key'],
        )

    @staticmethod
    def _item_from_row(row: Sequence[Any]) -> JobItem:
        values = dict(zip(_ITEM_COLUMNS, row))
        return JobItem(
            job_id=values['job_id'], item_id=values['item_id'], state=values['state'],
            endpoint_id=values['endpoint_id'], access_id=values['access_id'],
            access_revision=values['access_revision'], observation_id=values['observation_id'],
            error_code=values['error_code'],
        )

    def _job(self, conn: sqlite3.Connection, job_id: str) -> Job:
        _text(job_id, 'job_id', max_length=256)
        row = conn.execute(
            f'SELECT {", ".join(_JOB_COLUMNS)} FROM job WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise JobNotFound(job_id)
        # Each batch still reads the current transaction's row. Only reuse
        # the frozen Job and its nested Scope while every column matches.
        values = tuple(row)
        previous = self._last_job
        if previous is not None and previous[0] == values:
            return previous[1]
        job = self._job_from_row(values)
        self._last_job = values, job
        return job

    @staticmethod
    def _require_job(conn: sqlite3.Connection, job_id: str) -> None:
        """Check existence in this transaction without loading the input filters."""
        _text(job_id, 'job_id', max_length=256)
        if conn.execute('SELECT 1 FROM job WHERE id=?', (job_id,)).fetchone() is None:
            raise JobNotFound(job_id)

    def _item(self, conn: sqlite3.Connection, job_id: str, item_id: str) -> JobItem:
        row = conn.execute(
            f'SELECT {", ".join(_ITEM_COLUMNS)} FROM job_item WHERE job_id=? AND item_id=?',
            (job_id, item_id)).fetchone()
        if row is None:
            raise ItemNotFound(f'{job_id}/{item_id}')
        return self._item_from_row(row)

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

    def _get_checkpoint(self, conn: sqlite3.Connection, job_id: str, name: str) -> dict | None:
        row = conn.execute(
            f'SELECT {", ".join(_CHECKPOINT_COLUMNS)} FROM checkpoint WHERE job_id=? AND name=?',
            (job_id, name)).fetchone()
        if row is None:
            return None
        values = dict(zip(_CHECKPOINT_COLUMNS, row))
        return {'name': values['name'], 'at': values['at'], 'state': json.loads(values['state_json'] or '{}')}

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
            # Files migrated by db.py never ran install_schema: the first job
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
        from .db import PUBLIC_ACCESS_ID

        values = ','.join(['(?)'] * len(keys))
        inserted = conn.execute(
            'INSERT INTO job_item(job_id, item_id, endpoint_id, access_id, access_revision, state) '
            f"SELECT ?,column1,column1,?,1,'pending' FROM (VALUES {values})",
            (job_id, PUBLIC_ACCESS_ID, *keys))
        if inserted.rowcount != len(keys):
            raise StateConflict('incomplete run queue batch')

    def seed_run_queue(self, job_id):
        """Admit the first collection in canonical order under a single write lock."""
        from .db import PUBLIC_ACCESS_ID

        with self._write() as conn:
            job, _, sealed, limit = self._run_batch_scope(conn, job_id)
            if sealed or conn.execute('SELECT 1 FROM job_item WHERE job_id=? LIMIT 1', (job_id,)).fetchone():
                raise StateConflict('direct admission requires an empty, open queue')
            protocol = job.scope.filters.get('protocol', 'all')
            if protocol != 'all' or limit is not None:
                # The query reads only endpoints and membership. Unlike a
                # resumed run it never consults the journal being written.
                from .proxytool import collection_queue_keys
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
        from .proxytool import collection_queue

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
        from .db import PUBLIC_ACCESS_ID
        from .proxytool import _ordered_member_query, _queue_protocols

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
        from .db import PUBLIC_ACCESS_ID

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
                from .http_outcomes import service_stop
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

    def enforce_deadline(self, job_id: str, *, now: float | None = None) -> Job:
        """``timed_out`` when the whole-job budget is spent (§6.2, §5.5).

        Time spent asleep is added back, so closing the lid overnight does not
        turn a healthy job into ``timed_out``.
        """
        stamp = self._now(now)
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.terminal or not job.active:
                return job
            deadline = self._deadline(conn, job, stamp)
            if deadline is None or stamp <= deadline:
                return job
            return self._set_state(conn, job, 'timed_out', at=stamp, reason_code='E_LIMIT_BUDGET',
                                   event_data={'deadline_at': deadline})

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

    def items(self, job_id: str, *, state: str | None = None, limit: int | None = None) -> list[JobItem]:
        if state is not None and state not in ITEM_STATES:
            raise Validation(f'unknown item state {state}')
        self._require_job(self._conn, job_id)
        sql = f'SELECT {", ".join(_ITEM_COLUMNS)} FROM job_item WHERE job_id=?'
        params = [job_id]
        if state is not None:
            sql += ' AND state=?'
            params.append(state)
        sql += ' ORDER BY rowid'
        if limit is not None:
            sql += ' LIMIT ?'
            params.append(max(0, int(limit)))
        rows = self._conn.execute(sql, params).fetchall()
        return [self._item_from_row(row) for row in rows]

    def item(self, job_id: str, item_id: str) -> JobItem:
        return self._item(self._conn, job_id, item_id)

    def unfinished(self, job_id: str) -> int:
        self._require_job(self._conn, job_id)
        placeholders = ','.join('?' * len(UNFINISHED_ITEM_STATES))
        return int(self._conn.execute(
            f'SELECT count(*) FROM job_item WHERE job_id=? AND state IN ({placeholders})',
            (job_id, *UNFINISHED_ITEM_STATES)).fetchone()[0])

    # -- checkpoints, heartbeat, sleep -------------------------------------

    def has_search_pause(self, job_id: str) -> bool:
        """A missing or unreadable execution record must not reset a paused search."""
        return self._conn.execute("SELECT 1 FROM checkpoint WHERE job_id=? AND name='find_pause'",
                                  (job_id,)).fetchone() is not None

    def save_checkpoint(self, job_id: str, name: str, state: Mapping[str, Any], *,
                        emit: bool = True) -> dict:
        """Persist a named checkpoint so a restart does not start from zero."""
        if not isinstance(name, str) or not _CHECKPOINT_NAME_RE.match(name):
            raise Validation('checkpoint name must match [A-Za-z0-9_.-]{1,64}')
        if name in RESERVED_CHECKPOINTS:
            raise Validation(f'checkpoint {name} is written by the store')
        if not isinstance(state, Mapping):
            raise Validation('checkpoint state must be a mapping')
        with self._write() as conn:
            self._require_job(conn, job_id)
            saved = self._put_checkpoint(conn, job_id, name, state)
            if emit:
                counters = {key: value for key, value in state.items()
                            if isinstance(value, (int, float)) and not isinstance(value, bool)}
                self._emit(conn, job_id, 'job.checkpoint', CODE_OK,
                           {'name': name, 'counters': counters})
            return saved

    def checkpoint(self, job_id: str, name: str | None = None) -> dict | None:
        """One checkpoint, or every checkpoint of the job when ``name`` is None."""
        if name is not None:
            # A progress poll has already loaded the authorized job. Check
            # existence by primary key without decoding its scope again.
            _text(job_id, 'job_id', max_length=256)
            row = self._conn.execute(
                'SELECT c.name, c.at, c.state_json FROM job j '
                'LEFT JOIN checkpoint c ON c.job_id=j.id AND c.name=? WHERE j.id=?',
                (name, job_id)).fetchone()
            if row is None:
                raise JobNotFound(job_id)
            if row[0] is None:
                return None
            return {'name': row[0], 'at': row[1], 'state': json.loads(row[2] or '{}')}
        self._require_job(self._conn, job_id)
        found = {}
        for row in self._conn.execute(
                f'SELECT {", ".join(_CHECKPOINT_COLUMNS)} FROM checkpoint WHERE job_id=? ORDER BY name',
                (job_id,)).fetchall():
            values = dict(zip(_CHECKPOINT_COLUMNS, row))
            found[values['name']] = {'name': values['name'], 'at': values['at'],
                                     'state': json.loads(values['state_json'] or '{}')}
        return found

    def drop_checkpoint(self, job_id: str, name: str) -> None:
        with self._write() as conn:
            self._job(conn, job_id)
            conn.execute('DELETE FROM checkpoint WHERE job_id=? AND name=?', (job_id, name))

    def heartbeat(self, job_id: str, **fields: Any) -> dict:
        """Record that a live worker still owns the job.

        Recovery uses the age of this row, so a job whose worker died is found
        without parsing any aggregated log (§5.6).
        """
        job = self.job(job_id)
        if job.terminal:
            raise StateConflict(f'a {job.state} job has no live worker')
        state = {'at': self._now()}
        state.update(fields)
        with self._write() as conn:
            return self._put_checkpoint(conn, job_id, 'heartbeat', state)

    def mark_suspended(self, job_id: str) -> dict:
        """Record that the machine is going to sleep (§ F11 sleep handling).

        A sleeping machine sends no heartbeats, so without this marker recovery
        would mistake a pause for a crash.
        """
        with self._write() as conn:
            job = self._job(conn, job_id)
            if job.terminal:
                raise StateConflict(f'a {job.state} job is not suspended')
            previous = self._get_checkpoint(conn, job_id, 'suspend') or {}
            total = float(previous.get('state', {}).get('total_slept_s') or 0.0)
            return self._put_checkpoint(conn, job_id, 'suspend',
                                        {'suspended_at': self._now(), 'total_slept_s': total})

    def mark_awake(self, job_id: str) -> dict:
        """Close a sleep: the time spent asleep is added back to the budget."""
        with self._write() as conn:
            self._job(conn, job_id)
            record = self._get_checkpoint(conn, job_id, 'suspend')
            if not record:
                raise Validation('the job was not marked suspended')
            suspended_at = float(record['state'].get('suspended_at') or self._now())
            slept = max(0.0, self._now() - suspended_at)
            total = float(record['state'].get('total_slept_s') or 0.0) + slept
            saved = self._put_checkpoint(conn, job_id, 'suspend',
                                         {'suspended_at': suspended_at, 'woke_at': self._now(),
                                          'slept_s': slept, 'total_slept_s': total})
            self._emit(conn, job_id, 'job.progress', CODE_OK,
                       {'action': 'awake', 'slept_s': round(slept, 3)})
            return saved

    def slept_s(self, job_id: str) -> float:
        record = self.checkpoint(job_id, 'suspend')
        if not record:
            return 0.0
        return float(record['state'].get('total_slept_s') or 0.0)

    def _deadline(self, conn: sqlite3.Connection, job: Job, now: float) -> float | None:
        timeout = job.scope.timeout_s
        if timeout is None or job.started_at is None:
            return None
        record = self._get_checkpoint(conn, job.id, 'suspend') or {'state': {}}
        return float(job.started_at) + timeout + float(record['state'].get('total_slept_s') or 0.0)

    # -- crash recovery ---------------------------------------------------

    def recover(self, *, heartbeat_timeout_s: float = DEFAULT_HEARTBEAT_TIMEOUT_S,
                now: float | None = None) -> Recovery:
        """Bring jobs of a dead process back to a resumable ``paused`` state.

        Nothing is deleted and no finished observation is touched: unfinished
        items go back to ``pending`` and the job keeps its events, so the queue
        of work that was not done is exactly what ``resume`` will continue.
        A job that was marked suspended before the sleep is left alone.
        """
        stamp = self._now(now)
        with self._write() as conn:
            rows = conn.execute(
                f'SELECT {", ".join(_JOB_COLUMNS)} FROM job WHERE state IN ("queued", "running")'
                ' ORDER BY created_at').fetchall()
            recovered: list[str] = []
            requeued_total = 0
            kept = 0
            for row in rows:
                job = self._job_from_row(row)
                suspend = self._get_checkpoint(conn, job.id, 'suspend') or {'state': {}}
                if suspend.get('state', {}).get('suspended_at') and not suspend['state'].get('woke_at'):
                    continue
                beat = self._get_checkpoint(conn, job.id, 'heartbeat')
                last_seen = float(beat['at']) if beat else float(job.started_at or job.created_at)
                if stamp - last_seen <= float(heartbeat_timeout_s):
                    continue
                requeued = self._requeue(conn, job.id)
                kept += int(conn.execute(
                    'SELECT count(*) FROM job_item WHERE job_id=? AND observation_id IS NOT NULL',
                    (job.id,)).fetchone()[0])
                self._put_checkpoint(conn, job.id, 'interrupt',
                                     {'at': stamp, 'reason': 'heartbeat_timeout',
                                      'last_seen_at': last_seen})
                self._set_state(conn, job, 'paused', at=stamp, reason_code=CODE_INTERRUPTED,
                                event_data={'action': 'recover', 'last_seen_at': last_seen,
                                            'requeued': requeued})
                recovered.append(job.id)
                requeued_total += requeued['count']
            return Recovery(jobs=tuple(recovered), requeued_items=requeued_total,
                            observations_kept=kept)

    # -- reads ------------------------------------------------------------

    def job(self, job_id: str) -> Job:
        return self._job(self._conn, job_id)

    def active_counts(self) -> dict[str, int]:
        """Count jobs occupying queue slots without loading individual jobs or items."""
        return dict(self._conn.execute(
            "SELECT state, count(*) FROM job WHERE state IN ('queued','running','paused') GROUP BY state"))

    def jobs(self, *, kind: str | None = None, state: str | None = None,
             collection_ids: Sequence[str] | None = None, pool_ids: Sequence[str] | None = None,
             limit: int | None = None, offset: int = 0, newest_first: bool = False) -> list[Job]:
        rows = self._job_rows(_JOB_COLUMNS, collection_ids, limit, offset,
                              kind=kind, state=state, newest_first=newest_first, pool_ids=pool_ids)
        return [self._job_from_row(row) for row in rows]

    def job_summaries(self, *, collection_ids: Sequence[str] | None = None, pool_ids: Sequence[str] | None = None,
                      limit: int | None = 50, offset: int = 0) -> list[dict]:
        """Page operator-visible fields in the default jobs() order."""
        rows = self._job_rows(_SUMMARY_COLUMNS, collection_ids, limit, offset, pool_ids=pool_ids)
        return [dict(zip(_SUMMARY_COLUMNS, row), stream=stream_id(row[0])) for row in rows]

    def _job_rows(self, columns, collection_ids, limit, offset, *, kind=None, state=None, newest_first=False,
                  pool_ids=None):
        clauses, params = [], []
        if pool_ids is not None:
            clauses, params = scope_sql(collection_ids, pool_ids)
        elif collection_ids is not None:
            if not collection_ids:
                return ()
            clauses.append(f'collection_id IN ({",".join("?" * len(collection_ids))})')
            params.extend(collection_ids)
        if kind is not None:
            clauses.append('kind=?')
            params.append(kind)
        if state is not None:
            if state not in JOB_STATES:
                raise Validation(f'unknown job state {state}')
            clauses.append('state=?')
            params.append(state)
        source = ' FROM job AS j' if pool_ids is not None else ' FROM job'
        if collection_ids is None and state is None and kind is not None:
            # A kind-only filter has no matching ordering index. State polls
            # can instead seek directly to the running or queued range.
            source += ' NOT INDEXED'
        if clauses:
            source += ' WHERE ' + ' AND '.join(clauses)
        order = ' ORDER BY created_at DESC, id DESC' if newest_first else ' ORDER BY created_at, id'
        source += order
        limit = -1 if limit is None else int(limit)
        offset = max(0, int(offset))
        if limit >= 0 or offset:
            source += ' LIMIT ?'
            params.append(limit)
        if offset:
            source += ' OFFSET ?'
            params.append(offset)
        if offset and limit > 0 and collection_ids and len(collection_ids) > 1:
            # Each collection is ordered separately. Sort just the index
            # keys across collections, then fetch the requested rows. IN
            # does not preserve order, so order the small page again.
            source = ' FROM job WHERE rowid IN (SELECT rowid' + source + ')' + order
        return self._conn.execute(f'SELECT {", ".join(columns)}' + source, params)

    def count_jobs(self, *, collection_ids: Sequence[str] | None = None,
                   pool_ids: Sequence[str] | None = None) -> int:
        if pool_ids is not None:
            conditions, params = scope_sql(collection_ids, pool_ids)
            return int(self._conn.execute(
                'SELECT count(*) FROM job AS j WHERE ' + ' AND '.join(conditions), params).fetchone()[0])
        if collection_ids is None:
            return int(self._conn.execute('SELECT count(*) FROM job').fetchone()[0])
        if not collection_ids:
            return 0
        placeholders = ','.join('?' * len(collection_ids))
        return int(self._conn.execute(
            f'SELECT count(*) FROM job WHERE collection_id IN ({placeholders})',
            tuple(collection_ids)).fetchone()[0])

    def result_events(self, job: Job, *, after_seq: int, limit: int):
        """Only committed observations still belonging to this job's live collection."""
        return self._result_rows(job, after_seq, limit, probe=True)

    def _result_rows(self, job, after_seq, limit, positions=(), *, probe=False):
        # Partial queue items yield no results. For a long tail with
        # few potentially matching items, rule out unrelated IDs before
        # seeking into the queue for each verdict. Probe only the indexes
        # and use the same snapshot for the bounded list and the joins.
        params = [job.collection_id, job.id, after_seq]
        shortlist = ''
        if positions:
            # Previously located sparse windows still undergo every live
            # join. Only the event index seeks change.
            shortlist = f"AND v.seq IN ({','.join('?' * len(positions))}) "
            params.extend(positions)
        elif probe and after_seq and self._conn.in_transaction:
            long_tail = self._conn.execute(
                'SELECT 1 FROM job_event WHERE job_id=? AND seq > ? + 128 LIMIT 1', (job.id, after_seq)).fetchone()
            candidates = "FROM job_item WHERE job_id=? AND state IN ('done','unreachable')"
            if long_tail and self._has_queue_index() and not self._conn.execute(
                    f'SELECT 1 {candidates} LIMIT 1 OFFSET 32', (job.id,)).fetchone():
                shortlist = f"AND json_extract(v.data_json,'$.item_id') IN (SELECT item_id {candidates}) "
                params.append(job.id)

        # LIMIT 1 keeps SQLite from flattening EXISTS into a late join.
        # Check the live, nonempty collection once before the ordered
        # event scan. Skip removed items before fetching observations.
        return self._conn.execute(
            "SELECT v.seq,v.at,i.item_id,i.state,e.canonical,o.job_id,o.verdict "
            "FROM collections c CROSS JOIN job_event v "
            "CROSS JOIN job_item i ON i.job_id=v.job_id AND i.item_id=json_extract(v.data_json,'$.item_id') "
            "CROSS JOIN membership m ON m.collection_id=c.id AND m.endpoint_id=i.endpoint_id "
            "CROSS JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id "
            "CROSS JOIN endpoints e ON e.id=i.endpoint_id "
            "WHERE c.id=? AND c.archived_at IS NULL "
            "AND EXISTS (SELECT 1 FROM membership WHERE collection_id=c.id LIMIT 1) "
            "AND v.job_id=? AND v.seq>? AND v.type='item.verdict' "
            f"{shortlist}AND i.state IN ('done','unreachable') AND o.profile_id=? AND o.profile_revision=? "
            "ORDER BY v.seq LIMIT ?",
            (*params, job.scope.profile_id, job.scope.profile_revision, limit)
        ).fetchall()

    def recheck_hint(self, job: Job, endpoint: str, verdict: Mapping[str, Any]) -> dict:
        """Estimate an inspection interval from past completed success runs.

        A failure is observed at a check, not at the instant a connection
        stopped working. This is a scheduling hint, never a new validity TTL.
        """
        return self.recheck_hints(job, [(endpoint, verdict)]).get(0, {})

    def recheck_hints(self, job: Job, results: Sequence[tuple[str, Mapping[str, Any]]]) -> dict:
        """Read one SSE batch in the caller's snapshot, keyed by result position."""
        from itertools import groupby

        hints = {}
        params = []
        for index, (endpoint, verdict) in enumerate(results):
            checked = verdict.get('checked_at')
            expires = verdict.get('valid_until')
            if (type(checked) in (int, float) and type(expires) in (int, float)
                    and 0 < checked < expires < float('inf') and verdict.get('check_passed') is True):
                params.extend((index, endpoint, checked))
                hints[index] = {'completed_intervals': 0}
        if not hints:
            return hints

        # Seek the 64 newest rows separately for each result, before
        # filtering verdict scope. CROSS JOIN keeps each window together
        # so only one endpoint's samples are in memory at a time.
        values = ','.join(['(?,?,?)'] * len(hints))
        summary = ("CASE WHEN typeof(o.verdict)='text' AND length(CAST(o.verdict AS BLOB)) >= 1024 "
                   "AND json_valid(o.verdict) THEN json_remove(o.verdict,'$.samples') END")
        sql = (
            f'WITH wanted(pos,endpoint,checked) AS (VALUES {values}) '
            'SELECT w.pos,o.started_at,o.rowid,o.verdict,{summary} FROM wanted w '
            'CROSS JOIN observations o ON o.rowid IN ('
            'SELECT rowid FROM observations WHERE endpoint_id=w.endpoint '
            'AND profile_id=? AND profile_revision=? AND started_at<w.checked '
            'ORDER BY started_at DESC LIMIT 64)')
        params.extend((job.scope.profile_id, job.scope.profile_revision))
        try:
            rows = self._conn.execute(sql.format(summary=summary), params)
        except sqlite3.OperationalError as exc:
            # Standalone hint readers also work on SQLite builds without JSON.
            if not str(exc).startswith('no such function: json_'):
                raise
            rows = self._conn.execute(sql.format(summary='NULL'), params)
        for index, group in groupby(rows, key=lambda row: row[0]):
            hints[index] = self._interval_hint(results[index][1], group)
        return hints

    @staticmethod
    def _interval_hint(verdict, rows):
        import sys
        from statistics import median

        scope = ('collection_id', 'network_id', 'access_id', 'access_revision')
        samples = []
        digits = sys.get_int_max_str_digits()
        depth = sys.getrecursionlimit() // 2
        for _, at, rid, raw, summary in rows:
            # Hints never inspect individual attempts. Keep Python's full
            # decoder for NUL suffixes, long integers and deep documents
            # that SQLite might otherwise accept when removing samples.
            # A number over the limit spans at least four stride samples.
            if (summary is not None and '\0' not in raw and raw.count('[') + raw.count('{') < depth
                    and not (digits and len(raw) > digits and re.search('[0-9]{4}', raw[::digits // 4]))):
                raw = summary
            try:
                row = json.loads(raw)
            except (TypeError, ValueError, RecursionError):
                continue
            if not isinstance(row, dict) or any(row.get(k) != verdict.get(k) for k in scope):
                continue
            # IN returns rowids out of time order. Restore the start index's
            # descending times and ascending rowid tie-breaker.
            passed = row.get('check_passed')
            if type(passed) is bool:
                samples.append((at, -rid, passed))
        checked, expires = verdict['checked_at'], verdict['valid_until']
        spans = []
        failure = first = None
        for at, _, passed in sorted(samples, reverse=True):
            if passed is True:
                first = at
            elif passed is False:
                if first is not None and failure is not None and first < failure:
                    spans.append(failure - first)
                failure, first = at, None
        if first is not None and failure is not None and first < failure:
            spans.append(failure - first)
        hint = {'completed_intervals': len(spans)}
        if len(spans) >= 3:
            typical = median(spans)
            hint.update(median_observed_uptime_s=typical,
                        suggested_recheck_at=min(expires, checked + typical / 2))
        return hint

    def events(self, job_id: str, *, after_seq: int = 0, limit: int = 500,
               types: Sequence[str] | None = None) -> list[JobEvent]:
        """Events of a job with ``seq > after_seq`` (§5.7 resume rule)."""
        self._require_job(self._conn, job_id)
        events = []
        for seq, at, kind, code, raw in self._event_rows(job_id, after_seq, limit, types):
            data = json.loads(raw or '{}')
            events.append(JobEvent(job_id=job_id, seq=seq, at=at, type=kind, code=code,
                                   data=MappingProxyType(data), item_id=data.get('item_id')))
        return events

    def _event_rows(self, job_id, after_seq, limit, types=None):
        params: list[Any] = [job_id, int(after_seq)]
        sql = f'SELECT {", ".join(_EVENT_COLUMNS)} FROM job_event WHERE job_id=? AND seq>?'
        if types:
            sql += f' AND type IN ({",".join("?" * len(types))})'
            params.extend(types)
        sql += ' ORDER BY seq LIMIT ?'
        params.append(int(limit))
        return self._conn.execute(sql, params).fetchall()

    def _event_page(self, job: Job, after_seq: int, limit: int):
        """For a job just authorized in this snapshot, decode each payload once."""
        items = []
        decoder = json.JSONDecoder(parse_float=_event_number, parse_constant=_event_number)
        for seq, at, kind, code, raw in self._event_rows(job.id, after_seq, limit):
            if isinstance(raw, bytes):  # Legacy BLOB with a JSON encoding marker.
                data = json.loads(raw or '{}', parse_float=_event_number, parse_constant=_event_number)
            else:
                data = decoder.decode(raw or '{}')
            items.append(_event_json(job.id, seq, at, kind, code, data.get('item_id'), data))
        return items

    def emit(self, job_id: str, type: str, code: str = CODE_OK,
             data: Mapping[str, Any] | None = None, *, item_id: str | None = None) -> JobEvent:
        """Append one structured event of a job (no aggregated log lines)."""
        _text(type, 'event type', max_length=64)
        _text(code, 'event code', max_length=64)
        with self._write() as conn:
            self._job(conn, job_id)
            return self._emit(conn, job_id, type, code, data, item_id=item_id)

    def last_seq(self, job_id: str) -> int:
        row = self._conn.execute('SELECT max(seq) FROM job_event WHERE job_id=?',
                                 (job_id,)).fetchone()
        return 0 if row is None or row[0] is None else int(row[0])

    def pause_reason(self, job: Job) -> str | None:
        """Expose a recognized pause transition, never its raw event or a stale interrupt."""
        if job.state != 'paused':
            return None
        row = self._conn.execute(
            "SELECT code, data_json FROM job_event WHERE job_id=? AND type='job.state' "
            "ORDER BY seq DESC LIMIT 1", (job.id,)).fetchone()
        if not row or row[0] not in ('paused_by_user', CODE_INTERRUPTED):
            return None
        try:
            event = json.loads(row[1])
            # A damaged or ambiguous record is not evidence for a pause reason.
            if (not isinstance(event, dict) or event.get('to') != 'paused'
                    or event.get('from') not in ('queued', 'running') or _canonical(event) != row[1]):
                return None
        except (ValueError, RecursionError, TypeError, OverflowError):
            return None
        if row[0] == 'paused_by_user' and event.get('action') == 'pause':
            return 'paused_by_user'
        if row[0] == CODE_INTERRUPTED and event.get('action') == 'recover':
            return 'heartbeat_timeout'
        return None

    def run_eta(self, job_id: str) -> dict:
        """Safe run forecast from one read snapshot without scanning the item journal."""
        conn = self._conn
        own = not conn.in_transaction
        if own:
            conn.execute('BEGIN')
        try:
            return self._run_eta_snapshot(self._job(conn, job_id))
        finally:
            if own:
                conn.rollback()

    def _run_eta_snapshot(self, job, *, execution=None, collection=None, progress=None, checkpoints=None):
        """Use any counters already read from the same authorized snapshot."""
        from .run_eta import estimate

        if job.kind != 'run' or job.state not in JOB_STATES:
            raise Validation('run_eta requires a run job with a known state')

        def read(name):
            if checkpoints is not None:
                return json.loads(checkpoints[name] or '{}') or {}
            return (self._get_checkpoint(self._conn, job.id, name) or {}).get('state') or {}

        counts = {} if job.scope.filters.get('reuse_fresh') is False else read('run_counts')
        if job.cli_owned:
            return estimate(job, read('cli_progress'), {}, counts, current=True)
        if execution is None:
            execution = read('execution')
        if collection is None:
            collection = read('collection')
        current = True
        if job.state == 'running':
            seq = execution.get('queue_seq')
            last = progress['last_seq'] if progress is not None else self.last_seq(job.id)
            current = type(seq) is int and seq == last
        return estimate(job, execution, collection, counts, current=current)

    def progress_many(self, job_ids, *, collection_ids=None, pool_ids=None):
        """One snapshot of visible queues. Never materialize a Job, checkpoint or event payload."""
        if not job_ids:
            return {}
        marks = ','.join('?' for _ in job_ids)
        params = list(job_ids)
        conditions = [f'j.id IN ({marks})']
        scope, values = scope_sql(collection_ids, pool_ids)
        conditions.extend(scope)
        params.extend(values)
        # Seek distinct states only for authorized jobs. Carry their event
        # positions through the recursion so each journal is probed once.
        # The final NULL counts legacy NULL states and preserves empty jobs.
        visible_sql = f"""
            WITH RECURSIVE visible AS (
                SELECT j.id, j.kind, j.state,
                       (SELECT max(e.seq) FROM job_event e WHERE e.job_id=j.id) AS last_seq
                FROM job j WHERE {' AND '.join(conditions)}
            ),"""
        if self._has_queue_index():
            # If the 33rd entry from each end belongs to the same job,
            # at most 32 entries lie on either side of it. As in
            # _INDEXED_PROGRESS, derive one large state from the page
            # count, subtracting both neighbours and the remaining states.
            # Claims usually follow insertion order. A point lookup near
            # the middle lets us skip a long finished range late in a run.
            # Holes or out-of-order work only affect which count we derive.
            sql = """
                states(id, kind, status, last_seq, value) AS (
                    SELECT v.id, v.kind, v.state, v.last_seq,
                           (SELECT state FROM job_item WHERE job_id=v.id AND state IS NOT NULL
                            ORDER BY state LIMIT 1)
                    FROM visible v
                    UNION ALL
                    SELECT s.id, s.kind, s.status, s.last_seq,
                           (SELECT state FROM job_item WHERE job_id=s.id AND state>s.value
                            ORDER BY state LIMIT 1)
                    FROM states s WHERE value IS NOT NULL
                ), skipped AS (
                    SELECT id, value FROM states
                    WHERE id=(SELECT job_id FROM job_item ORDER BY job_id LIMIT 1 OFFSET 32)
                      AND id=(SELECT job_id FROM job_item ORDER BY job_id DESC LIMIT 1 OFFSET 32)
                      AND EXISTS (SELECT 1 FROM job_item WHERE job_id=states.id AND state=states.value
                                  LIMIT 1 OFFSET 31)
                    ORDER BY value=(SELECT state FROM job_item WHERE job_id=states.id AND rowid=
                                    ((SELECT min(rowid) FROM job_item) + (SELECT max(rowid) FROM job_item))/2)
                             DESC, value='pending' DESC LIMIT 1
                )
                SELECT s.id, s.kind, s.status, s.last_seq, s.value,
                       CASE WHEN k.id IS NULL THEN
                           (SELECT count(*) FROM job_item WHERE job_id=s.id AND state IS s.value) END,
                       CASE WHEN k.id IS NOT NULL THEN (SELECT count(*) FROM job_item)
                           - (SELECT count(*) FROM job_item WHERE job_id<s.id)
                           - (SELECT count(*) FROM job_item WHERE job_id>s.id) END
                FROM states s LEFT JOIN skipped k ON k.id=s.id AND k.value=s.value"""
        else:
            sql = """
                counts AS (
                    SELECT job_id, state, count(*) AS n FROM job_item
                    WHERE job_id IN (SELECT id FROM visible) GROUP BY job_id, state
                )
                SELECT v.id, v.kind, v.state, v.last_seq, c.state, c.n, NULL
                FROM visible v LEFT JOIN counts c ON c.job_id=v.id"""
        rows = self._conn.execute(visible_sql + sql, params)
        visible = {}
        skipped = None
        for job_id, kind, state, seq, item_state, count, size in rows:
            if job_id not in visible:
                progress = dict(total=0, finished=0, unfinished=0, last_seq=seq or 0,
                                by_state=dict.fromkeys(ITEM_STATES, 0))
                visible[job_id] = dict(id=job_id, kind=kind, state=state, progress=progress)
            progress = visible[job_id]['progress']
            if size is not None:
                skipped = progress, item_state, size
            elif count:
                self._add_state_count(progress, item_state, count)
        if skipped is not None:
            progress, item_state, size = skipped
            self._add_state_count(progress, item_state, size - progress['total'])
        return visible

    def eta_progress(self, visible):
        """Add run forecasts to already scoped queues inside the same read transaction."""
        runs = [row['id'] for row in visible.values() if row['kind'] == 'run']
        if not runs:
            return
        from . import run_inputs

        # One indexed join for the batch. Keep large lists of completed feeds
        # out of Python. Multi-path json_extract preserves JSON booleans.
        marks = ','.join('?' for _ in runs)
        columns = ', '.join('j.' + name for name in _JOB_COLUMNS)
        rows = self._conn.execute(f"""
            SELECT {columns}, e.state_json, b.state_json, n.state_json,
                   CASE WHEN instr(j.scope_json, '"local_inputs"') THEN c.state_json
                        ELSE json_extract(c.state_json, '$.queue_ready', '$.sources_done', '$.sources_total') END
            FROM job j
            LEFT JOIN checkpoint e ON e.job_id=j.id AND e.name='execution'
            LEFT JOIN checkpoint b ON b.job_id=j.id AND b.name='cli_progress'
            LEFT JOIN checkpoint n ON n.job_id=j.id AND n.name='run_counts'
            LEFT JOIN checkpoint c ON c.job_id=j.id AND c.name='collection'
            WHERE j.id IN ({marks})""", runs)
        for row in rows:
            job = self._job_from_row(row)
            item = visible[job.id]
            execution, cli, counts, collection = row[-4:]
            saved = json.loads(collection or '{}')
            if isinstance(saved, list):
                saved = dict(zip(('queue_ready', 'sources_done', 'sources_total'), saved, strict=True))
            filters = job.scope.filters
            if filters.get('local_inputs'):
                staged = run_inputs.progress(filters['local_inputs'], filters.get('staged_candidates'), saved)
                if staged:
                    item['staged'] = staged
            checkpoints = {'execution': execution, 'cli_progress': cli, 'run_counts': counts}
            item['eta'] = self._run_eta_snapshot(job, collection=saved, progress=item['progress'],
                                                 checkpoints=checkpoints)

    def staged_progress(self, visible):
        """Supplement an authorized batch of queues within its read transaction."""
        runs = [row['id'] for row in visible.values() if row['kind'] == 'run']
        if not runs:
            return
        from . import run_inputs

        # Restrict the checkpoint lookup to staged runs. Ordinary jobs can
        # have a large source journal that a progress poll must not load.
        marks = ','.join('?' for _ in runs)
        rows = self._conn.execute(f"""
            SELECT j.id, j.scope_json, c.state_json FROM job j
            LEFT JOIN checkpoint c ON c.job_id=j.id AND c.name='collection'
            WHERE j.id IN ({marks}) AND instr(j.scope_json, '"local_inputs"')""", runs)
        for job_id, scope, state in rows:
            try:
                scope = json.loads(scope)
                saved = json.loads(state) if state is not None else {}
            except (ValueError, TypeError, RecursionError):
                continue
            filters = scope.get('filters') if isinstance(scope, dict) else None
            if isinstance(filters, dict):
                counters = run_inputs.progress(filters.get('local_inputs'), filters.get('staged_candidates'), saved)
                if counters:
                    visible[job_id]['staged'] = counters

    @staticmethod
    def _add_state_count(progress, item_state, count):
        by_state = progress['by_state']
        bucket = item_state if item_state in ITEM_STATES else 'unknown'
        by_state[bucket] = by_state.get(bucket, 0) + count
        progress['total'] += count
        progress['finished' if item_state in TERMINAL_ITEM_STATES else 'unfinished'] += count

    def _has_queue_index(self):
        # A standalone lifecycle store can predate the covering index.
        # Keep the single table scan there instead of scanning per state.
        index = tuple(row[2] for row in self._conn.execute('PRAGMA index_info(job_item_state)'))
        return index[:2] == ('job_id', 'state')

    def queue_progress(self, job: Job) -> dict:
        """Only queue counts and event position for an already loaded job."""
        conn = self._conn
        # The choice only affects cost. A stale Job cannot affect counts.
        common = 'done' if job.terminal else 'pending'
        # The indexed statement always yields at least one row and also
        # carries the event position, so counts and last_seq come from one
        # statement (one read even in autocommit mode) without a second seek.
        indexed = self._has_queue_index()
        if indexed:
            rows = conn.execute(_INDEXED_PROGRESS, (job.id, common))
        else:
            rows = conn.execute('SELECT state, count(*), NULL, NULL FROM job_item WHERE job_id=? GROUP BY state',
                                (job.id,))
        counts = {state: 0 for state in ITEM_STATES}
        single_total = None
        last_seq = 0
        for state, count, size, seq in rows:
            if seq is not None:
                last_seq = int(seq)
            if count is None:
                common = state
                single_total = size
            elif count:
                counts[state] = int(count)
        total = sum(counts.values())
        if single_total is not None:
            counts[common] = single_total - total
            total = single_total
        finished = sum(counts[state] for state in TERMINAL_ITEM_STATES)
        if not indexed:
            last_seq = self.last_seq(job.id)
        return dict(total=total, finished=finished, unfinished=total - finished,
                    by_state=counts, last_seq=last_seq)

    def progress(self, job_id: str, *, now: float | None = None) -> Progress:
        """Counters of a job in one snapshot, plus its budget position."""
        stamp = self._now(now)
        conn = self._conn
        job = self._job(conn, job_id)
        queue = self.queue_progress(job)
        counts, total, finished = queue['by_state'], queue['total'], queue['finished']
        deadline = self._deadline(conn, job, stamp)
        suspend = self._get_checkpoint(conn, job_id, 'suspend') or {'state': {}}
        slept = float(suspend['state'].get('total_slept_s') or 0.0)
        interrupt = (self._get_checkpoint(conn, job_id, 'interrupt') or {}).get('state') or {}
        started = job.started_at
        return Progress(
            job_id=job_id, state=job.state, state_detail=self._state_detail(job, counts, total,
                                                                           finished, interrupt),
            by_state=MappingProxyType(counts), total=total, finished=finished,
            unfinished=queue['unfinished'], last_seq=queue['last_seq'],
            elapsed_s=max(0.0, (job.finished_at or stamp) - started) if started else 0.0,
            remaining_s=None if deadline is None else max(0.0, deadline - stamp),
            deadline_at=deadline, slept_s=slept,
            last_checkpoint=self._last_checkpoint(conn, job_id),
        )

    def _last_checkpoint(self, conn: sqlite3.Connection, job_id: str) -> dict | None:
        row = conn.execute('SELECT name, at FROM checkpoint WHERE job_id=? ORDER BY at DESC, name LIMIT 1',
                           (job_id,)).fetchone()
        return None if row is None else {'name': row[0], 'at': row[1]}

    @staticmethod
    def _state_detail(job: Job, counts: Mapping[str, int], total: int, finished: int,
                      interrupt: Mapping[str, Any]) -> str | None:
        """Why a job is in its terminal state, in the §4.3 vocabulary."""
        if job.state in ('created', 'queued', 'running'):
            return None
        if job.state == 'cancelled':
            return DETAIL_CANCELLED
        if job.state == 'timed_out':
            return DETAIL_BUDGET
        if job.state == 'paused':
            return DETAIL_CRASHED if interrupt.get('reason') == 'heartbeat_timeout' else DETAIL_STOPPED
        if job.state == 'failed':
            return DETAIL_ALL_FAILED if counts.get('done', 0) == 0 else DETAIL_STOPPED
        if finished < total:
            return DETAIL_STOPPED
        if total == 0 or counts.get('done', 0) == 0:
            return DETAIL_ALL_FAILED if total else DETAIL_EMPTY
        return DETAIL_COMPLETE
