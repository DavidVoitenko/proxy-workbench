"""SQLite schema, state transitions and immutable values shared by the job store."""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import sqlite3
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping

from proxy_workbench.base.feed_cursor import CompletedFeeds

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


def install_schema(conn: sqlite3.Connection) -> None:
    """Create the four job tables of migration 6; idempotent and additive.

    Standalone stores use the same table layout as migration 6 in `base/storage/db.py`.
    The only additions are the optional :data:`LIST_INDEXES`.
    This function never migrates a column or data.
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


JOB_STATES = ('created', 'queued', 'running', 'paused', 'succeeded', 'partial',
              'failed', 'cancelled', 'timed_out')
TERMINAL_JOB_STATES = frozenset({'succeeded', 'partial', 'failed', 'cancelled', 'timed_out'})
ACTIVE_JOB_STATES = frozenset({'queued', 'running'})
ITEM_STATES = ('pending', 'prefiltered', 'probing', 'done', 'unreachable', 'blocked',
               'partial', 'failed')
TERMINAL_ITEM_STATES = frozenset({'done', 'unreachable', 'blocked', 'partial', 'failed'})
UNFINISHED_ITEM_STATES = tuple(state for state in ITEM_STATES if state not in TERMINAL_ITEM_STATES)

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


def _digest(*parts: Any) -> str:
    return hashlib.sha256(_canonical(list(parts)).encode('utf-8')).hexdigest()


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
