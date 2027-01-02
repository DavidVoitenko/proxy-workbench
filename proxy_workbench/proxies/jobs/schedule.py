"""F15: schedules, quiet hours, budgets and state-change notifications.

The module is a leaf. It answers two questions — *when* a piece of work may
start and *how much* of it is allowed — and publishes the answer. It never opens
a socket, never writes DDL and never delivers anything outside the process:
external email and webhooks need a channel implementation plus a target the
user selected explicitly, because F15 forbids sending to anybody who did not
ask for it.

Time handling. The public API speaks unix seconds. Windows are local
wall-clock ranges in a named timezone, and every day of a window is resolved
once: an ambiguous wall clock (a DST fold) yields one interval that covers both
passes, and a nonexistent wall clock (a DST gap) yields the interval that ends
where the clock jumps away. A daily slot fires once per local date — the fold
does not double it and the gap does not invent a run at a time that never
happened. `dst_policy` decides whether such a slot is shifted to the transition
or skipped with a reason.

Traffic accounting. Workbench traffic (`probe`, `source`, `retry`, `judge`,
`speedtest`) and relay traffic are counted in separate counters: relay bytes
never consume a workbench budget, and workbench bytes never appear as billable
traffic. Once a limit is reached the work that already started may still land,
but only within a bounded in-flight reserve, and the snapshot says how much
that reserve is and how much of it is outstanding.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import time
from collections import deque as deque
from dataclasses import dataclass, field, fields, replace
from datetime import date as date, datetime, timedelta, timezone as timezone
from pathlib import Path
from typing import Callable, Iterable as Iterable, Mapping, Optional, Protocol, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError as ZoneInfoNotFoundError

# Keep existing scheduler imports available to the CLI, desktop and job runner.
from proxy_workbench.base import i18n as i18n
from .schedule_budgets import (
    PROBE as PROBE, SOURCE as SOURCE, RETRY as RETRY, JUDGE as JUDGE, SPEEDTEST as SPEEDTEST,
    RELAY as RELAY, WORKBENCH_CLASSES, CHEAP_CLASSES as CHEAP_CLASSES, ALL_CLASSES as ALL_CLASSES,
    MIB as MIB, RESET_NONE as RESET_NONE, RESET_HOURLY as RESET_HOURLY, RESET_DAILY as RESET_DAILY,
    RESET_MONTHLY as RESET_MONTHLY, RESET_RULES as RESET_RULES, Budgets, BudgetCounters,
    LimitView as LimitView, BudgetSnapshot as BudgetSnapshot, BudgetDenial as BudgetDenial,
    Reservation as Reservation, reset_key as reset_key, next_reset_at as next_reset_at, BudgetLedger,
)
from .schedule_messages import (
    REASON_DUE, REASON_MANUAL, REASON_NOT_DUE, REASON_DISABLED, REASON_PAUSED_USER, REASON_PAUSED_QUIET,
    REASON_PAUSED_BUDGET as REASON_PAUSED_BUDGET, REASON_PAUSED_METERED, REASON_PAUSED_BATTERY,
    REASON_WINDOW_CLOSED, REASON_NO_SLOT, REASON_DST_SKIPPED, REASON_COALESCED, REASON_COALESCED_SLEEP,
    REASON_BUDGET_DENIED as REASON_BUDGET_DENIED, REASON_STAGE_NOT_ALLOWED as REASON_STAGE_NOT_ALLOWED,
    DECISION_REASONS as DECISION_REASONS, MESSAGES as MESSAGES, message as message, describe as describe,
    ScheduleError,
)
from .schedule_notifications import (
    NOTIFIER_HISTORY as NOTIFIER_HISTORY, NOTIFY_PAUSED, NOTIFY_RESUMED, NOTIFY_QUIET, NOTIFY_WINDOW,
    NOTIFY_BUDGET as NOTIFY_BUDGET, NOTIFY_BUDGET_RESET as NOTIFY_BUDGET_RESET,
    NOTIFY_BELOW_MINIMUM as NOTIFY_BELOW_MINIMUM, NOTIFY_RECOVERED as NOTIFY_RECOVERED, NOTIFY_POWER,
    NOTIFY_SKIPPED, NOTIFICATION_CODES as NOTIFICATION_CODES, SEVERITY_INFO as SEVERITY_INFO,
    SEVERITY_WARNING, SEVERITY_CRITICAL as SEVERITY_CRITICAL, CHANNEL_IN_APP as CHANNEL_IN_APP,
    CHANNEL_OS as CHANNEL_OS, CHANNEL_EMAIL as CHANNEL_EMAIL, CHANNEL_WEBHOOK as CHANNEL_WEBHOOK,
    EXTERNAL_CHANNELS as EXTERNAL_CHANNELS, SKIP_NO_CHANNEL as SKIP_NO_CHANNEL,
    SKIP_NO_TARGET as SKIP_NO_TARGET, SKIP_TARGET_OFF as SKIP_TARGET_OFF,
    SKIP_NOT_CONFIRMED as SKIP_NOT_CONFIRMED, SKIP_NO_IMPLEMENTATION as SKIP_NO_IMPLEMENTATION,
    Target as Target, NotificationConfig, Notification, Delivery as Delivery,
    DispatchReport as DispatchReport, Channel as Channel, Dispatcher as Dispatcher, NotifyPolicy,
    Change as Change, STATE_OK as STATE_OK, STATE_ALERT as STATE_ALERT, STATE_UNKNOWN as STATE_UNKNOWN,
    StateWatcher as StateWatcher, Notifier,
)
from .schedule_power import (
    POWER_IGNORE as POWER_IGNORE, POWER_PAUSE as POWER_PAUSE, POWER_BELOW_PERCENT as POWER_BELOW_PERCENT,
    POWER_CHEAP_ONLY as POWER_CHEAP_ONLY, BATTERY_POLICIES as BATTERY_POLICIES,
    METERED_POLICIES as METERED_POLICIES, UNKNOWN_AS_METERED as UNKNOWN_AS_METERED,
    UNKNOWN_AS_UNMETERED as UNKNOWN_AS_UNMETERED, UNKNOWN_METERED_POLICIES as UNKNOWN_METERED_POLICIES,
    PowerSignal, PowerPolicy, PowerDecision as PowerDecision, POWER_SIGNAL_ABSENT as POWER_SIGNAL_ABSENT,
    POWER_BATTERY, POWER_METERED as POWER_METERED, POWER_METERED_UNKNOWN as POWER_METERED_UNKNOWN,
    POWER_NONE as POWER_NONE, power_decision, eco_power_policy, _linux_power, _macos_power, _windows_power,
)
from .schedule_windows import (
    UTC as UTC, WEEKDAY_NAMES, ALL_WEEKDAYS as ALL_WEEKDAYS, DST_SKIP, DST_SHIFT as DST_SHIFT,
    DST_POLICIES, _tz, _weekdays as _weekdays, parse_hhmm as parse_hhmm, format_hhmm as format_hhmm,
    local_instants as local_instants, dst_gap_transition as dst_gap_transition, _boundary as _boundary,
    slot_instant as slot_instant, Window, Slot, in_windows, windows_next_open, quiet_until, next_slots,
)

#: Notifications never scan further back than this after a very long pause; the plan is marked truncated.
MAX_LOOKBACK_DAYS = 400
#: How many runs the in-memory store keeps per schedule; SQLite keeps the real history.
IN_MEMORY_RUN_HISTORY = 50
#: Bound on how many times the planner may jump from a closed window to the next one.
MAX_WINDOW_JUMPS = 64
#: How many occurrences since the last run are looked at one by one: a week of every minute.
MAX_OPEN_OCCURRENCES = 10_080
#: A clock set back by less than this is an ordinary correction: no slot runs twice because of it.
CLOCK_CORRECTION_S = 3600.0

KIND_INTERVAL = 'interval'
KIND_SLOTS = 'slots'
SCHEDULE_KINDS = (KIND_INTERVAL, KIND_SLOTS)


MACOS_POWER_AGE_S = 10.0
_macos_reading = float('-inf'), PowerSignal()


def read_system_signal(platform: str = sys.platform, sysfs: Path = Path('/sys/class/power_supply'),
                       runner: Callable[..., object] = subprocess.run) -> PowerSignal:
    """Ask the OS. Unknown everywhere else; never raises."""
    try:
        if platform.startswith('linux'):
            return _linux_power(sysfs)
        if platform == 'darwin':
            if runner is not subprocess.run:
                return _macos_power(runner)
            # A reading starts a program, and the timer asks every second.
            global _macos_reading
            if time.monotonic() - _macos_reading[0] > MACOS_POWER_AGE_S:
                _macos_reading = time.monotonic(), _macos_power(runner)
            return _macos_reading[1]
        if platform == 'win32':
            return _windows_power()
    except Exception:  # noqa: BLE001 - an OS probe must never break the scheduler
        return PowerSignal()
    return PowerSignal()


# ----------------------------------------------------------------- spec/store


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


@dataclass(frozen=True)
class ScheduleSpec:
    """A persisted schedule: when work may run and under which limits."""

    id: str
    kind: str = KIND_INTERVAL
    interval_minutes: Optional[float] = None
    windows: tuple[Window, ...] = ()
    slots: tuple[Slot, ...] = ()
    timezone: str = 'UTC'
    quiet_hours: tuple[Window, ...] = ()
    budgets: Budgets = field(default_factory=Budgets)
    power: PowerPolicy = field(default_factory=PowerPolicy)
    notify: NotifyPolicy = field(default_factory=NotifyPolicy)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)
    enabled: bool = True
    catch_up: bool = False
    max_catch_up: int = 1
    catch_up_grace_s: float = 0.0
    wake_gap_s: float = 0.0
    dst_policy: str = DST_SKIP
    pool_id: Optional[str] = None
    name: str = ''
    revision: int = 1
    action: str = ''
    collection_id: Optional[str] = None

    @property
    def effective_action(self) -> str:
        return self.action or ('refill' if self.pool_id else 'check')

    @property
    def effective_wake_gap_s(self) -> float:
        """Gap that counts as sleep.

        Zero means "auto": four intervals for an interval schedule, an hour for
        slot schedules that have no interval to relate the tick cadence to.
        """
        if self.wake_gap_s > 0:
            return self.wake_gap_s
        if self.interval_s:
            return max(4.0 * self.interval_s, 900.0)
        return 3600.0

    def __post_init__(self):
        if not self.id or not str(self.id).strip():
            raise ScheduleError('E_VALIDATION_FIELD', 'id', 'нужен идентификатор', 'need an id')
        if self.kind not in SCHEDULE_KINDS:
            raise ScheduleError('E_VALIDATION_FIELD', 'kind',
                                f'неизвестный вид расписания {self.kind!r}', f'unknown schedule kind {self.kind!r}')
        if self.action not in ('', 'check', 'refill', 'recheck', 'export', 'source'):
            raise ScheduleError('E_VALIDATION_FIELD', 'action',
                                f'неизвестное действие {self.action!r}', f'unknown action {self.action!r}')
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ScheduleError('E_VALIDATION_FIELD', 'revision', 'ожидалось целое >= 1', 'expected an integer >= 1')
        if self.kind == KIND_INTERVAL:
            # NaN passes both comparisons, and SQLite then keeps it as NULL.
            if not _number(self.interval_minutes) or not 0 < self.interval_minutes <= 1440:
                raise ScheduleError('E_VALIDATION_FIELD', 'interval_minutes',
                                    'ожидалось 0 < интервал <= 1440 минут',
                                    'expected 0 < interval <= 1440 minutes')
        elif not self.slots:
            raise ScheduleError('E_VALIDATION_FIELD', 'slots',
                                'для вида slots нужен хотя бы один слот',
                                'kind=slots needs at least one slot')
        if not isinstance(self.max_catch_up, int) or self.max_catch_up < 1:
            raise ScheduleError('E_VALIDATION_FIELD', 'max_catch_up', 'ожидалось целое >= 1', 'expected an integer >= 1')
        if not all(_number(value) and value >= 0 for value in (self.wake_gap_s, self.catch_up_grace_s)):
            raise ScheduleError('E_VALIDATION_FIELD', 'wake_gap_s', 'ожидалось >= 0', 'expected >= 0')
        if self.dst_policy not in DST_POLICIES:
            raise ScheduleError('E_VALIDATION_FIELD', 'dst_policy',
                                f'неизвестная политика {self.dst_policy!r}', f'unknown policy {self.dst_policy!r}')
        _tz(self.timezone)

    @property
    def interval_s(self) -> Optional[float]:
        return None if self.interval_minutes is None else float(self.interval_minutes) * 60.0

    def to_dict(self) -> dict:
        return {
            'id': self.id, 'kind': self.kind, 'interval_minutes': self.interval_minutes,
            'windows': [item.to_dict() for item in self.windows],
            'slots': [item.to_dict() for item in self.slots],
            'timezone': self.timezone,
            'quiet_hours': [item.to_dict() for item in self.quiet_hours],
            'budgets': self.budgets.to_dict(), 'power': self.power.to_dict(), 'notify': self.notify.to_dict(),
            'notifications': self.notifications.to_dict(), 'enabled': self.enabled,
            'catch_up': self.catch_up, 'max_catch_up': self.max_catch_up,
            'catch_up_grace_s': self.catch_up_grace_s, 'wake_gap_s': self.wake_gap_s,
            'dst_policy': self.dst_policy, 'pool_id': self.pool_id,
            'name': self.name, 'revision': self.revision, 'action': self.action,
            'collection_id': self.collection_id,
        }

    @classmethod
    def from_dict(cls, data: object) -> 'ScheduleSpec':
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_SCHEMA', 'schedule',
                                f'ожидался объект расписания, получено {type(data).__name__}',
                                f'expected a schedule object, got {type(data).__name__}')
        known = {item.name for item in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ScheduleError('E_VALIDATION_UNKNOWN_FIELD', 'schedule',
                                f'неизвестные поля: {", ".join(sorted(unknown))}',
                                f'unknown fields: {", ".join(sorted(unknown))}')
        if 'id' not in data:
            raise ScheduleError('E_VALIDATION_FIELD', 'id', 'нужен идентификатор', 'need an id')
        windows = tuple(Window.from_dict(item, 'windows') for item in data.get('windows') or ())
        quiet = tuple(Window.from_dict(item, 'quiet_hours') for item in data.get('quiet_hours') or ())
        slots = tuple(Slot.from_dict(item, 'slots') for item in data.get('slots') or ())
        return cls(
            id=str(data['id']), kind=str(data.get('kind') or KIND_INTERVAL),
            interval_minutes=data.get('interval_minutes'), windows=windows, slots=slots,
            timezone=str(data.get('timezone') or 'UTC'), quiet_hours=quiet,
            budgets=Budgets.from_dict(data.get('budgets')), power=PowerPolicy.from_dict(data.get('power')),
            notify=NotifyPolicy.from_dict(data.get('notify')),
            notifications=NotificationConfig.from_dict(data.get('notifications')),
            enabled=bool(data.get('enabled', True)), catch_up=bool(data.get('catch_up', False)),
            max_catch_up=int(data.get('max_catch_up') or 1),
            catch_up_grace_s=float(data.get('catch_up_grace_s') or 0.0),
            wake_gap_s=float(data.get('wake_gap_s') or 0.0),
            dst_policy=str(data.get('dst_policy') or DST_SKIP),
            pool_id=data.get('pool_id'),
            name=str(data.get('name') or ''), revision=data.get('revision', 1),
            action=str(data.get('action') or ''), collection_id=data.get('collection_id'),
        )


@dataclass
class ScheduleState:
    """Runtime state of a schedule. Persisted through the store seam."""

    last_run_at: Optional[float] = None
    next_run_at: Optional[float] = None
    activated_at: Optional[float] = None
    paused: bool = False
    pause_reason: Optional[str] = None
    resume_at: Optional[float] = None
    runs: int = 0
    skipped: int = 0
    counters: BudgetCounters = field(default_factory=BudgetCounters)

    def to_dict(self) -> dict:
        return {'last_run_at': self.last_run_at, 'next_run_at': self.next_run_at,
                'activated_at': self.activated_at, 'paused': self.paused, 'pause_reason': self.pause_reason,
                'resume_at': self.resume_at, 'runs': self.runs, 'skipped': self.skipped,
                'counters': self.counters.to_dict()}

    @classmethod
    def from_dict(cls, data: object) -> 'ScheduleState':
        if not isinstance(data, Mapping):
            return cls()
        known = {key: data[key] for key in ('last_run_at', 'next_run_at', 'activated_at', 'paused',
                                            'pause_reason', 'resume_at', 'runs', 'skipped') if key in data}
        return cls(counters=BudgetCounters.from_dict(data.get('counters')), **known)


@dataclass(frozen=True)
class RunRequest:
    """An instruction to run something. The job layer executes it.

    `run_id` is derived from the schedule and the planned instant, so a repeated
    tick produces the same id and the caller can treat it as idempotent.
    """

    schedule_id: str
    run_id: str
    reason: str
    scheduled_for: float
    requested_at: float
    missed: int = 0
    coalesced: bool = False
    pool_id: Optional[str] = None
    stages: tuple[str, ...] = WORKBENCH_CLASSES
    budgets: Budgets = field(default_factory=Budgets)
    action: str = ''
    collection_id: Optional[str] = None
    # Dispatch-only rate ceiling. The durable calendar stores the owner's
    # budgets; only the queued job stores this desktop launch's limits.
    launch_rate: Optional[int] = field(default=None, kw_only=True, repr=False)

    def to_dict(self) -> dict:
        return {'schedule_id': self.schedule_id, 'run_id': self.run_id, 'reason': self.reason,
                'scheduled_for': self.scheduled_for, 'requested_at': self.requested_at, 'missed': self.missed,
                'coalesced': self.coalesced, 'pool_id': self.pool_id, 'stages': list(self.stages),
                'budgets': self.budgets.to_dict(), 'action': self.action,
                'collection_id': self.collection_id}


@dataclass(frozen=True)
class Decision:
    """Why a tick did or did not produce a run, with the numbers to explain it."""

    schedule_id: str
    action: str
    reason: str
    at: float
    next_run_at: Optional[float] = None
    resume_at: Optional[float] = None
    missed: int = 0
    detail: tuple[tuple[str, object], ...] = ()

    def to_dict(self) -> dict:
        return {'schedule_id': self.schedule_id, 'action': self.action, 'reason': self.reason, 'at': self.at,
                'next_run_at': self.next_run_at, 'resume_at': self.resume_at, 'missed': self.missed,
                'detail': dict(self.detail)}

    def get(self, key: str, default: object = None) -> object:
        return dict(self.detail).get(key, default)


@dataclass(frozen=True)
class TickReport:
    """Everything one tick decided. Nothing was executed by the module."""

    at: float
    decisions: tuple[Decision, ...] = ()
    run_requests: tuple[RunRequest, ...] = ()
    woke: bool = False

    def to_dict(self) -> dict:
        return {'at': self.at, 'woke': self.woke,
                'decisions': [item.to_dict() for item in self.decisions],
                'run_requests': [item.to_dict() for item in self.run_requests]}


@dataclass(frozen=True)
class Plan:
    """What the calendar says at one instant, before policy is applied.

    `moments` are the planned instants that are due, oldest first and already
    filtered by the windows. `overdue` counts every occurrence that came due
    since the last run, so the caller can report how much was merged or skipped.
    """

    reason: str
    moments: tuple[float, ...] = ()
    overdue: int = 0
    next_at: Optional[float] = None
    resume_at: Optional[float] = None
    dst_skipped: int = 0
    truncated: bool = False

    def to_dict(self) -> dict:
        return {'reason': self.reason, 'moments': list(self.moments), 'overdue': self.overdue,
                'next_at': self.next_at, 'resume_at': self.resume_at, 'dst_skipped': self.dst_skipped,
                'truncated': self.truncated}


class ScheduleStore(Protocol):
    """Persistence seam. The module writes no DDL: an implementation stores what
    `db.migrate()` already created ."""

    def save_spec(self, spec: ScheduleSpec) -> None: ...

    def load_specs(self) -> list[ScheduleSpec]: ...

    def remove_spec(self, schedule_id: str) -> bool: ...

    def save_state(self, schedule_id: str, state: ScheduleState) -> None: ...

    def load_state(self, schedule_id: str) -> Optional[ScheduleState]: ...

    def append_run(self, schedule_id: str, run: RunRequest, finished_at: Optional[float] = None,
                   run_state: str = 'requested') -> None: ...

    def recent_runs(self, schedule_id: str, limit: int = 10) -> list[dict]: ...


class InMemoryScheduleStore:
    """Default store: survives a scheduler restart inside one process, writes nothing."""

    def __init__(self):
        self.specs: dict[str, ScheduleSpec] = {}
        self.states: dict[str, ScheduleState] = {}
        self.runs: dict[str, list[dict]] = {}

    def save_spec(self, spec: ScheduleSpec) -> None:
        self.specs[spec.id] = spec

    def load_specs(self) -> list[ScheduleSpec]:
        return [self.specs[key] for key in sorted(self.specs)]

    def remove_spec(self, schedule_id: str) -> bool:
        self.states.pop(schedule_id, None)
        self.runs.pop(schedule_id, None)
        return self.specs.pop(schedule_id, None) is not None

    def save_state(self, schedule_id: str, state: ScheduleState) -> None:
        self.states[schedule_id] = replace(state)

    def load_state(self, schedule_id: str) -> Optional[ScheduleState]:
        found = self.states.get(schedule_id)
        return replace(found) if found is not None else None

    def append_run(self, schedule_id: str, run: RunRequest, finished_at: Optional[float] = None,
                   run_state: str = 'requested') -> None:
        history = self.runs.setdefault(schedule_id, [])
        history.append({'id': run.run_id, 'schedule_id': schedule_id, 'started_at': run.scheduled_for,
                        'finished_at': finished_at, 'state': run_state, 'counters': run.to_dict()})
        del history[:-IN_MEMORY_RUN_HISTORY]

    def recent_runs(self, schedule_id: str, limit: int = 10) -> list[dict]:
        return list(reversed(self.runs.get(schedule_id, [])))[:limit]


#: Columns of migration 7 that this module needs but the shared contract does not define yet.
#: `base/storage/db.py` owns the DDL.
REQUESTED_COLUMNS = {
    'schedules': ('last_run_at', 'paused', 'pause_reason', 'resume_at', 'dst_policy', 'catch_up',
                  'max_catch_up', 'wake_gap_s', 'power_json', 'notify_json', 'notifications_json',
                  'counters_json', 'updated_at'),
    'schedule_run': ('reason', 'missed'),
}


class SqliteScheduleStore:
    """Adapter over the tables `db.migrate()` creates .

    It issues no DDL. Columns the contract does not define yet are used when
    present and ignored when absent, so the module works both before and after
    the migration gains them. `persists_runtime_state` and `persists_counters`
    say which case applies; until `counters_json` exists a restart restarts the
    period counters.
    """

    def __init__(self, connection, table_prefix: str = ''):
        self.connection = connection
        self.prefix = table_prefix
        self.available = self._columns('schedules')
        self.run_columns = self._columns('schedule_run')
        self.persists_runtime_state = 'last_run_at' in self.available and 'paused' in self.available
        self.persists_counters = 'counters_json' in self.available

    def _table(self, name: str) -> str:
        return f'{self.prefix}{name}'

    def _columns(self, table: str) -> set[str]:
        try:
            rows = self.connection.execute(f'PRAGMA table_info({self._table(table)})').fetchall()
        except Exception:  # noqa: BLE001 - a missing table is a configuration state, not a crash
            return set()
        return {row[1] for row in rows}

    def save_spec(self, spec: ScheduleSpec) -> None:
        window_json = json.dumps({'windows': [item.to_dict() for item in spec.windows],
                                  'slots': [item.to_dict() for item in spec.slots]}, sort_keys=True)
        quiet_json = json.dumps([item.to_dict() for item in spec.quiet_hours], sort_keys=True)
        columns = ['id', 'pool_id', 'kind', 'interval_minutes', 'window_json', 'timezone',
                   'quiet_hours_json', 'budgets_json', 'next_run_at', 'enabled']
        values: list[object] = [spec.id, spec.pool_id, spec.kind, spec.interval_minutes, window_json,
                                spec.timezone, quiet_json, json.dumps(spec.budgets.to_dict(), sort_keys=True),
                                None, 1 if spec.enabled else 0]
        self._write_extra('schedules', columns, values, spec)

    def _write_extra(self, table: str, columns: list[str], values: list[object], spec: ScheduleSpec) -> None:
        name = self._table(table)
        if 'id' not in self.available:
            return
        if 'dst_policy' in self.available:
            columns.append('dst_policy')
            values.append(spec.dst_policy)
        if 'catch_up' in self.available:
            columns.append('catch_up')
            values.append(1 if spec.catch_up else 0)
        if 'max_catch_up' in self.available:
            columns.append('max_catch_up')
            values.append(spec.max_catch_up)
        if 'wake_gap_s' in self.available:
            columns.append('wake_gap_s')
            values.append(spec.wake_gap_s)
        if 'catch_up_grace_s' in self.available:
            columns.append('catch_up_grace_s')
            values.append(spec.catch_up_grace_s)
        for column in ('name', 'revision', 'action', 'collection_id'):
            if column in self.available:
                columns.append(column)
                values.append(getattr(spec, column))
        if 'power_json' in self.available:
            columns.append('power_json')
            values.append(json.dumps(spec.power.to_dict(), sort_keys=True))
        if 'notify_json' in self.available:
            columns.append('notify_json')
            values.append(json.dumps(spec.notify.to_dict(), sort_keys=True))
        if 'notifications_json' in self.available:
            columns.append('notifications_json')
            values.append(json.dumps(spec.notifications.to_dict(), sort_keys=True))
        placeholders = ', '.join('?' for _ in columns)
        # `INSERT OR REPLACE` is a DELETE plus an INSERT in SQLite: every column
        # left out of the list comes back at its default.  `paused`,
        # `pause_reason`, `resume_at`, `counters_json` and `last_run_at` are not
        # in that list, so before this change a user pause and the spent daily
        # budget survived a restart and were then silently wiped by the next
        # `save_spec` -- the moment the user edited the interval.  An upsert
        # that only names the columns it writes keeps the rest.
        assignments = ', '.join(f'"{column}"=excluded."{column}"' for column in columns
                                if column not in ('id', 'next_run_at'))
        self.connection.execute(
            f'INSERT INTO {name} ({", ".join(columns)}) VALUES ({placeholders})'
            f' ON CONFLICT(id) DO UPDATE SET {assignments}', values)
        self.connection.commit()

    def load_specs(self) -> list[ScheduleSpec]:
        name = self._table('schedules')
        if not self._column_names('schedules'):
            return []
        rows = self.connection.execute(f'SELECT * FROM {name} ORDER BY id').fetchall()
        columns = self._column_names('schedules')
        return [self._spec_from_row(dict(zip(columns, row))) for row in rows]

    def _column_names(self, table: str) -> list[str]:
        rows = self.connection.execute(f'PRAGMA table_info({self._table(table)})').fetchall()
        return [row[1] for row in rows]

    def _spec_from_row(self, record: Mapping[str, object]) -> ScheduleSpec:
        window = json.loads(record.get('window_json') or '{}')
        data: dict = {
            'id': str(record['id']), 'kind': str(record.get('kind') or KIND_INTERVAL),
            'interval_minutes': record.get('interval_minutes'), 'timezone': str(record.get('timezone') or 'UTC'),
            'windows': window.get('windows') or [], 'slots': window.get('slots') or [],
            'quiet_hours': json.loads(record.get('quiet_hours_json') or '[]'),
            'budgets': json.loads(record.get('budgets_json') or '{}'),
            'enabled': bool(record.get('enabled', 1)),
            'pool_id': record.get('pool_id'),
        }
        for column in ('power_json', 'notify_json', 'notifications_json'):
            if record.get(column):
                data[column[:-5]] = json.loads(record[column])
        for column in ('dst_policy', 'max_catch_up', 'wake_gap_s', 'catch_up_grace_s'):
            if record.get(column) is not None:
                data[column] = record[column]
        for column in ('name', 'revision', 'action', 'collection_id'):
            if record.get(column) is not None:
                data[column] = record[column]
        if record.get('catch_up') is not None:
            data['catch_up'] = bool(record['catch_up'])
        return ScheduleSpec.from_dict(data)

    def remove_spec(self, schedule_id: str) -> bool:
        if 'id' not in self.available:
            return False
        cursor = self.connection.execute(f'DELETE FROM {self._table("schedules")} WHERE id = ?', (schedule_id,))
        self.connection.commit()
        return cursor.rowcount > 0

    def save_state(self, schedule_id: str, state: ScheduleState) -> None:
        name = self._table('schedules')
        columns: list[str] = []
        values: list[object] = []
        for column in ('activated_at', 'skipped'):
            if column in self.available:
                columns.append(column)
                values.append(getattr(state, column))
        if 'last_run_at' in self.available:
            columns.append('last_run_at')
            values.append(state.last_run_at)
        if 'next_run_at' in self.available:
            columns.append('next_run_at')
            values.append(state.next_run_at)
        if 'paused' in self.available:
            columns.append('paused')
            values.append(1 if state.paused else 0)
        if 'pause_reason' in self.available:
            columns.append('pause_reason')
            values.append(state.pause_reason)
        if 'resume_at' in self.available:
            columns.append('resume_at')
            values.append(state.resume_at)
        if 'counters_json' in self.available:
            columns.append('counters_json')
            values.append(json.dumps(state.counters.to_dict(), sort_keys=True))
        if not columns or 'id' not in self.available:
            return
        self.connection.execute(
            f'UPDATE {name} SET {", ".join(f"{column} = ?" for column in columns)} WHERE id = ?',
            [*values, schedule_id])
        self.connection.commit()

    def load_state(self, schedule_id: str) -> Optional[ScheduleState]:
        name = self._table('schedules')
        wanted = ('last_run_at', 'next_run_at', 'activated_at', 'skipped',
                  'paused', 'pause_reason', 'resume_at', 'counters_json')
        columns = [column for column in wanted if column in self.available]
        if not columns or 'id' not in self.available:
            return None
        row = self.connection.execute(
            f'SELECT {", ".join(columns)} FROM {name} WHERE id = ?', (schedule_id,)).fetchone()
        if row is None:
            return None
        record = dict(zip(columns, row))
        last_run_at = record.get('last_run_at')
        history = self.recent_runs(schedule_id, 1)
        if last_run_at is None and history:
            # The contract schema has no last_run_at column: the newest recorded run is the anchor,
            # which is what keeps the interval grid and the no-catch-up rule across a restart.
            last_run_at = max(item.get('started_at') or 0.0 for item in history)
        total = self.connection.execute(
            f'SELECT COUNT(*) FROM {self._table("schedule_run")} WHERE schedule_id = ?',
            (schedule_id,)).fetchone()[0]
        return ScheduleState(
            last_run_at=last_run_at, next_run_at=record.get('next_run_at'),
            activated_at=record.get('activated_at'), skipped=int(record.get('skipped') or 0),
            paused=bool(record.get('paused') or False), pause_reason=record.get('pause_reason'),
            resume_at=record.get('resume_at'), runs=int(total),
            counters=BudgetCounters.from_dict(json.loads(record.get('counters_json') or '{}')))

    def append_run(self, schedule_id: str, run: RunRequest, finished_at: Optional[float] = None,
                   run_state: str = 'requested') -> None:
        name = self._table('schedule_run')
        if not {'id', 'schedule_id'} <= self.run_columns:
            return
        columns = ['id', 'schedule_id', 'started_at', 'finished_at', 'state', 'counters_json']
        values: list[object] = [run.run_id, schedule_id, run.scheduled_for, finished_at, run_state,
                                json.dumps(run.to_dict(), sort_keys=True)]
        if 'reason' in self.run_columns:
            columns.append('reason')
            values.append(run.reason)
        if 'missed' in self.run_columns:
            columns.append('missed')
            values.append(run.missed)
        placeholders = ', '.join('?' for _ in columns)
        self.connection.execute(
            f'INSERT OR REPLACE INTO {name} ({", ".join(columns)}) VALUES ({placeholders})', values)
        self.connection.commit()

    def recent_runs(self, schedule_id: str, limit: int = 10) -> list[dict]:
        name = self._table('schedule_run')
        if 'schedule_id' not in self.run_columns:
            return []
        rows = self.connection.execute(
            f'SELECT * FROM {name} WHERE schedule_id = ? ORDER BY started_at DESC, id DESC LIMIT ?',
            (schedule_id, limit)).fetchall()
        columns = self._column_names('schedule_run')
        return [dict(zip(columns, row)) for row in rows]


# ------------------------------------------------------------------ scheduler


class Scheduler:
    """Decides when a schedule may run and how much it may spend.

    The module never runs the work itself: a tick returns `RunRequest` objects
    for the job layer to execute. A tick is a pure function of the current
    time and the stored state, so the same instant always produces the same
    `run_id`.
    """

    def __init__(self, store: Optional[ScheduleStore] = None, clock: Callable[[], float] = time.time,
                 notifier: Optional[Notifier] = None,
                 power_reader: Optional[Callable[[], PowerSignal]] = None, eco: bool = False):
        self.store = store or InMemoryScheduleStore()
        self.clock = clock
        self.notifier = notifier or Notifier()
        # Resolved when the engine is built, not when the module is imported,
        # so a replaced module-level reader reaches engines built internally.
        self.power_reader = power_reader if power_reader is not None else read_system_signal
        # Desktop eco mode of the running application.  It is never stored:
        # it tightens calendar firings of this engine only (see `_tick_one`).
        self.eco = eco is True
        self._state: dict[str, ScheduleState] = {}
        self._last_tick: Optional[float] = None
        self._woke_pending = False
        for spec in self.store.load_specs():
            stored = self.store.load_state(spec.id)
            if stored is not None:
                self._state[spec.id] = stored

    # -- registration -----------------------------------------------------

    def add(self, spec: ScheduleSpec | Mapping[str, object]) -> ScheduleSpec:
        """Validate, persist and activate a schedule. Invalid input raises ScheduleError."""
        spec = spec if isinstance(spec, ScheduleSpec) else ScheduleSpec.from_dict(spec)
        _tz(spec.timezone)
        _tz(spec.budgets.timezone)
        self.store.save_spec(spec)
        self._state.setdefault(spec.id, ScheduleState())
        return spec

    def get(self, schedule_id: str) -> Optional[ScheduleSpec]:
        for spec in self.store.load_specs():
            if spec.id == schedule_id:
                return spec
        return None

    def list(self) -> list[ScheduleSpec]:
        return self.store.load_specs()

    def remove(self, schedule_id: str) -> bool:
        self._state.pop(schedule_id, None)
        return self.store.remove_spec(schedule_id)

    def state(self, schedule_id: str) -> ScheduleState:
        found = self._state.get(schedule_id)
        if found is None:
            found = ScheduleState()
            self._state[schedule_id] = found
        return found

    def ledger(self, schedule_id: str, spec: Optional[ScheduleSpec] = None,
               now: Optional[float] = None) -> BudgetLedger:
        """The budget view of a schedule, with the stages the current power policy allows."""
        spec = spec or self.get(schedule_id)
        if spec is None:
            raise ScheduleError('E_VALIDATION_FIELD', 'schedule_id',
                                f'расписания {schedule_id!r} нет', f'no schedule {schedule_id!r}')
        now = self.clock() if now is None else now
        decision = power_decision(spec.power, self.power_reader())
        state = self.state(schedule_id)
        ledger = BudgetLedger(spec.budgets, state.counters, now, decision.stages)
        state.counters = ledger.counters
        return ledger

    # -- manual control ---------------------------------------------------

    def run_now(self, schedule_id: str, at: Optional[float] = None) -> Optional[RunRequest]:
        """Ask for a run outside the calendar, for example the "check now" action.

        A disabled schedule, a paused one, quiet hours, a closed window and a
        power restriction all still refuse: a manual run is not a way around the
        policy the user configured. The run counts as a run, so the interval grid
        restarts from now instead of firing twice.
        """
        now = self.clock() if at is None else at
        spec = self.get(schedule_id)
        if spec is None:
            raise ScheduleError('E_VALIDATION_FIELD', 'schedule_id',
                                f'расписания {schedule_id!r} нет', f'no schedule {schedule_id!r}')
        state = self.state(schedule_id)
        if self._policy_block(spec, state, now) is not None:
            return None
        power = power_decision(spec.power, self.power_reader())
        run = RunRequest(schedule_id=spec.id, run_id=make_run_id(spec.id, now), reason=REASON_MANUAL,
                         scheduled_for=now, requested_at=now, missed=0, coalesced=False,
                         pool_id=spec.pool_id, stages=power.stages, budgets=spec.budgets,
                         action=spec.effective_action, collection_id=spec.collection_id)
        state.last_run_at = now
        step = spec.interval_s or 0.0
        state.next_run_at = now + step if step else None
        state.runs += 1
        self.store.save_state(schedule_id, state)
        self.store.append_run(schedule_id, run)
        return run

    def blocked_by(self, schedule_id: str, at: Optional[float] = None) -> Optional[Decision]:
        """Why this schedule cannot run right now, or None when nothing blocks it."""
        now = self.clock() if at is None else at
        spec = self.get(schedule_id)
        if spec is None:
            raise ScheduleError('E_VALIDATION_FIELD', 'schedule_id',
                                f'расписания {schedule_id!r} нет', f'no schedule {schedule_id!r}')
        return self._policy_block(spec, self.state(schedule_id), now)

    def _policy_block(self, spec: ScheduleSpec, state: ScheduleState, now: float) -> Optional[Decision]:
        """The first reason this schedule may not run, or None when nothing blocks it."""
        tz = _tz(spec.timezone)
        if not spec.enabled:
            return Decision(spec.id, 'skip', REASON_DISABLED, now)
        if state.paused:
            return Decision(spec.id, 'skip', state.pause_reason or REASON_PAUSED_USER, now,
                            resume_at=state.resume_at)
        until = quiet_until(spec.quiet_hours, datetime.fromtimestamp(now, tz), tz)
        if until is not None:
            return Decision(spec.id, 'skip', REASON_PAUSED_QUIET, now, resume_at=until.timestamp())
        if not in_windows(spec.windows, datetime.fromtimestamp(now, tz), tz):
            opened = windows_next_open(spec.windows, datetime.fromtimestamp(now, tz), tz)
            return Decision(spec.id, 'skip', REASON_WINDOW_CLOSED, now,
                            resume_at=opened.timestamp() if opened else None)
        power = power_decision(spec.power, self.power_reader())
        if power.restricted:
            reason = REASON_PAUSED_BATTERY if power.reason == POWER_BATTERY else REASON_PAUSED_METERED
            return Decision(spec.id, 'skip', reason, now, detail=(('power_reason', power.reason),))
        return None

    def pause(self, schedule_id: str, reason: str = REASON_PAUSED_USER,
              at: Optional[float] = None) -> Decision:
        """Stop the schedule until it is resumed. Nothing is queued while it is paused."""
        at = self.clock() if at is None else at
        state = self.state(schedule_id)
        state.paused = True
        state.pause_reason = reason
        state.resume_at = None
        self.store.save_state(schedule_id, state)
        notification = Notification(subject=schedule_id, code=NOTIFY_PAUSED, at=at, severity=SEVERITY_WARNING,
                                    data=(('reason', reason),))
        self.notifier.emit(notification, self._policy(schedule_id))
        return Decision(schedule_id, 'skip', reason, at, next_run_at=state.next_run_at)

    def resume(self, schedule_id: str, at: Optional[float] = None) -> Decision:
        """Resume a paused schedule. Overdue occurrences are coalesced, never replayed."""
        at = self.clock() if at is None else at
        state = self.state(schedule_id)
        was_paused = state.paused
        reason = state.pause_reason
        state.paused = False
        state.pause_reason = None
        state.resume_at = None
        if was_paused:
            self.store.save_state(schedule_id, state)
            notification = Notification(subject=schedule_id, code=NOTIFY_RESUMED, at=at,
                                        data=(('reason', reason or 'auto'),))
            self.notifier.emit(notification, self._policy(schedule_id))
        return Decision(schedule_id, 'resume', REASON_DUE if was_paused else REASON_NOT_DUE, at,
                        next_run_at=state.next_run_at)

    def mark_wake(self, at: Optional[float] = None) -> float:
        """Tell the scheduler the machine just woke up. The next tick coalesces what is overdue.

        The platform layer calls this when it sees a resume, so a wake is
        not guessed from a tick gap alone.
        """
        self._woke_pending = True
        return self.clock() if at is None else at

    # -- planning ---------------------------------------------------------

    def plan(self, spec: ScheduleSpec, state: ScheduleState, now: float) -> 'Plan':
        """Which planned instants are due at `now`, how many were missed, and why not.

        Windows are a filter on any plan: a candidate outside every window is
        skipped, and the plan reports when the next one inside the window is.
        """
        tz = _tz(spec.timezone)
        base = state.last_run_at if state.last_run_at is not None else state.activated_at
        if base is None:
            return Plan(REASON_NOT_DUE, next_at=None)
        keep = spec.max_catch_up
        if spec.kind == KIND_SLOTS:
            moments, overdue, dst_skipped, truncated = self._slot_candidates(spec, tz, base, now, keep)
        else:
            moments, overdue, dst_skipped = self._interval_candidates(spec, tz, base, now, keep)
            truncated = False
        inside = [item for item in moments if in_windows(spec.windows, datetime.fromtimestamp(item, tz), tz)]
        if inside:
            stale = bool(spec.catch_up_grace_s and now - inside[-1] > spec.catch_up_grace_s)
            return Plan(REASON_DUE if not stale else REASON_COALESCED, tuple(inside), overdue,
                        next_at=self._next_inside(spec, tz, state, inside[-1], now), dst_skipped=dst_skipped,
                        truncated=truncated)
        after = moments[-1] if moments else base
        following = self._next_inside(spec, tz, state, after, now)
        if following is None:
            return Plan(REASON_NO_SLOT, dst_skipped=dst_skipped, truncated=truncated)
        if following > now:
            reason = REASON_WINDOW_CLOSED if not in_windows(spec.windows, datetime.fromtimestamp(now, tz), tz) \
                else REASON_NOT_DUE
            return Plan(reason, next_at=following, resume_at=following, overdue=overdue,
                        dst_skipped=dst_skipped, truncated=truncated)
        return Plan(REASON_DUE, (following,), 0, next_at=following, dst_skipped=dst_skipped)

    def _interval_candidates(self, spec: ScheduleSpec, tz: ZoneInfo, base: float, now: float,
                             keep: int) -> tuple[list[float], int, int]:
        """Occurrences strictly after the anchor. Activation is the origin, not a run."""
        step = spec.interval_s or 0.0
        if step <= 0 or now <= base:
            return [], 0, 0
        count = int((now - base) // step)
        first = max(1, count - keep + 1)
        moments = [base + step * index for index in range(first, count + 1)]
        return moments, count, 0

    def _slot_candidates(self, spec: ScheduleSpec, tz: ZoneInfo, base: float, now: float,
                         keep: int) -> tuple[list[float], int, int, bool]:
        """Slots due since the last run. The enumeration is bounded, not open ended."""
        first_day = datetime.fromtimestamp(base, tz).date() - timedelta(days=1)
        last_day = datetime.fromtimestamp(now, tz).date()
        if (last_day - first_day).days > MAX_LOOKBACK_DAYS:
            first_day = last_day - timedelta(days=MAX_LOOKBACK_DAYS)
            truncated = True
        else:
            truncated = False
        moments: list[float] = []
        skipped = 0
        day = first_day
        while day <= last_day:
            for slot in spec.slots:
                if WEEKDAY_NAMES[day.weekday()] not in slot.weekdays:
                    continue
                moment = slot.instant_on(tz, day, spec.dst_policy)
                if moment is None:
                    skipped += 1
                    continue
                stamp = moment.timestamp()
                if base < stamp <= now:
                    moments.append(stamp)
            day += timedelta(days=1)
        moments.sort()
        return moments[-keep:], len(moments), skipped, truncated

    def _open_occurrences(self, spec: ScheduleSpec, tz: ZoneInfo, state: ScheduleState, now: float) -> int:
        """Occurrences since the last run in the hours the owner left open.

        ``missed`` raises an alert. A night that the owner closed is no miss.
        """
        base = state.last_run_at if state.last_run_at is not None else state.activated_at
        if spec.kind == KIND_SLOTS:
            moments, *_ = self._slot_candidates(spec, tz, base, now, sys.maxsize)
        else:
            moments, *_ = self._interval_candidates(spec, tz, base, now, MAX_OPEN_OCCURRENCES)
        times = (datetime.fromtimestamp(item, tz) for item in moments)
        return sum(in_windows(spec.windows, item, tz) and quiet_until(spec.quiet_hours, item, tz) is None
                   for item in times)

    def _next_inside(self, spec: ScheduleSpec, tz: ZoneInfo, state: ScheduleState, after: float,
                     now: float) -> Optional[float]:
        """First planned instant after `after` that falls inside the windows. None if there is none."""
        base = state.last_run_at if state.last_run_at is not None else state.activated_at
        if base is None:
            return None
        if spec.kind == KIND_SLOTS:
            cursor = datetime.fromtimestamp(after, UTC)
            for _ in range(MAX_WINDOW_JUMPS):
                moment, _ = next_slots(tz, spec.slots, cursor, spec.dst_policy)
                if moment is None or in_windows(spec.windows, moment, tz):
                    return moment.timestamp() if moment else None
                opened = windows_next_open(spec.windows, moment, tz)
                if opened is None:
                    return None
                # A slot exactly at the opening counts; `next_slots` looks strictly after.
                cursor = max(moment, opened.astimezone(UTC) - timedelta(microseconds=1))
            return None
        step = spec.interval_s or 0.0
        if step <= 0:
            return None
        candidate = base + (int((after - base) // step) + 1) * step
        for _ in range(MAX_WINDOW_JUMPS):
            if in_windows(spec.windows, datetime.fromtimestamp(candidate, tz), tz):
                return candidate
            opened = windows_next_open(spec.windows, datetime.fromtimestamp(candidate, tz), tz)
            if opened is None:
                return None
            stamp = opened.timestamp()
            index = -(-(stamp - base) // step)  # ceil: first grid point at or after the opening
            candidate = base + max(index, int((candidate - base) // step) + 1) * step
        return None

    # -- ticking ----------------------------------------------------------

    def tick(self, at: Optional[float] = None) -> TickReport:
        """Decide what may run now. No job is started here."""
        now = self.clock() if at is None else at
        if not isinstance(now, (int, float)) or isinstance(now, bool) or not math.isfinite(now):
            raise ScheduleError('E_TIME_UNKNOWN', 'at', f'время {now!r} непригодно', f'time {now!r} is not usable')
        specs = self.store.load_specs()
        # This runs every second, also without a schedule that could depend on the battery.
        signal = self.power_reader() if any(spec.enabled for spec in specs) else PowerSignal()
        woke = self._woke_pending or (self._last_tick is not None
                                      and (now - self._last_tick) >= self._wake_gap(specs))
        self._woke_pending = False
        decisions: list[Decision] = []
        requests: list[RunRequest] = []
        for spec in specs:
            decision, runs = self._tick_one(spec, now, signal=signal, woke=woke)
            decisions.append(decision)
            requests.extend(runs)
        self._last_tick = now
        return TickReport(at=now, decisions=tuple(decisions), run_requests=tuple(requests), woke=woke)

    def power_policy(self, spec: ScheduleSpec) -> PowerPolicy:
        """The policy calendar firings obey: the owner's, tightened by eco mode."""
        return eco_power_policy(spec.power) if self.eco else spec.power

    def _wake_gap(self, specs: Sequence[ScheduleSpec]) -> float:
        gaps = [spec.effective_wake_gap_s for spec in specs]
        return min(gaps) if gaps else float('inf')

    def _policy(self, schedule_id: str) -> NotifyPolicy:
        spec = self.get(schedule_id)
        return spec.notify if spec else NotifyPolicy()

    def _tick_one(self, spec: ScheduleSpec, now: float, *, signal: PowerSignal,
                  woke: bool) -> tuple[Decision, list[RunRequest]]:
        state = self.state(spec.id)
        tz = _tz(spec.timezone)
        if state.activated_at is None:
            state.activated_at = now
            self.store.save_state(spec.id, state)
        # The clock of the computer was ahead and has been set right. An anchor in
        # the future would keep the schedule silent until that day comes.
        ahead = [name for name in ('last_run_at', 'activated_at')
                 if (getattr(state, name) or 0) > now + CLOCK_CORRECTION_S]
        if ahead:
            for name in ahead:
                setattr(state, name, now)
            self.store.save_state(spec.id, state)

        if not spec.enabled:
            return Decision(spec.id, 'skip', REASON_DISABLED, now, next_run_at=state.next_run_at), []

        # Power pauses are conditional, not user pauses. Re-evaluate the OS
        # signal even while paused, so plugging in or changing networks resumes.
        if state.paused and state.pause_reason in (REASON_PAUSED_BATTERY, REASON_PAUSED_METERED):
            if not power_decision(spec.power, signal).restricted:
                state.paused = False
                state.pause_reason = None
                state.resume_at = None
                self.store.save_state(spec.id, state)
        # A pause that expired on its own (quiet hours, budget reset) is lifted here.
        # Quiet hours also end when they were taken away or the clock was set back.
        quiet_over = (state.pause_reason == REASON_PAUSED_QUIET
                      and quiet_until(spec.quiet_hours, datetime.fromtimestamp(now, tz), tz) is None)
        if state.paused and (quiet_over or state.resume_at is not None and now >= state.resume_at):
            state.paused = False
            state.pause_reason = None
            state.resume_at = None
            self.store.save_state(spec.id, state)
        if state.paused:
            reason = state.pause_reason or REASON_PAUSED_USER
            return Decision(spec.id, 'skip', reason, now, next_run_at=state.next_run_at,
                            resume_at=state.resume_at), []

        until = quiet_until(spec.quiet_hours, datetime.fromtimestamp(now, tz), tz)
        if until is not None:
            state.paused, state.pause_reason, state.resume_at = True, REASON_PAUSED_QUIET, until.timestamp()
            self.store.save_state(spec.id, state)
            self.notifier.emit(Notification(subject=spec.id, code=NOTIFY_QUIET, at=now,
                                            data=(('resume_at', state.resume_at),)), spec.notify)
            return Decision(spec.id, 'skip', REASON_PAUSED_QUIET, now, next_run_at=state.next_run_at,
                            resume_at=state.resume_at), []

        if not in_windows(spec.windows, datetime.fromtimestamp(now, tz), tz):
            opened = windows_next_open(spec.windows, datetime.fromtimestamp(now, tz), tz)
            resume_at = opened.timestamp() if opened else None
            self.notifier.emit(Notification(subject=spec.id, code=NOTIFY_WINDOW, at=now,
                                            data=(('resume_at', resume_at),)), spec.notify)
            return Decision(spec.id, 'skip', REASON_WINDOW_CLOSED, now, next_run_at=state.next_run_at,
                            resume_at=resume_at), []

        power = power_decision(self.power_policy(spec), signal)
        ledger = BudgetLedger(spec.budgets, state.counters, now, power.stages)
        if power.restricted:
            reason = REASON_PAUSED_BATTERY if power.reason == POWER_BATTERY else REASON_PAUSED_METERED
            if self.eco and not power_decision(spec.power, signal).restricted:
                # Only eco mode holds this firing back.  Nothing is written:
                # the owner's pause state, next run and counters stay as they
                # were, and the occurrence stays overdue.  The first tick
                # without the restriction merges it into one run.
                return Decision(spec.id, 'skip', reason, now, next_run_at=state.next_run_at,
                                detail=(('power_reason', power.reason), ('eco', True))), []
            state.paused, state.pause_reason, state.resume_at = True, reason, None
            self.store.save_state(spec.id, state)
            self.notifier.emit(Notification(subject=spec.id, code=NOTIFY_POWER, at=now,
                                            data=(('reason', power.reason),)), spec.notify)
            return Decision(spec.id, 'skip', reason, now, next_run_at=state.next_run_at,
                            detail=(('power_reason', power.reason),)), []

        plan = self.plan(spec, state, now)
        if not plan.moments:
            state.next_run_at = plan.next_at
            state.counters = ledger.counters
            self.store.save_state(spec.id, state)
            if plan.dst_skipped and plan.reason == REASON_NO_SLOT:
                self.notifier.emit(Notification(subject=spec.id, code=NOTIFY_SKIPPED, at=now,
                                                data=(('reason', REASON_DST_SKIPPED),
                                                      ('slots', plan.dst_skipped))), spec.notify)
            return Decision(spec.id, 'skip', plan.reason, now, next_run_at=plan.next_at,
                            resume_at=plan.resume_at, detail=(('dst_skipped', plan.dst_skipped),)), []

        reason, moments, coalesced, missed = self._decide_dispatch(spec, plan, woke)
        if not moments:
            return Decision(spec.id, 'skip', reason, now, next_run_at=plan.next_at, missed=missed), []
        if missed and (spec.windows or spec.quiet_hours):
            missed = min(missed, max(0, self._open_occurrences(spec, tz, state, now) - len(moments)))

        # A merged run is requested for the instant we decided to run it, not for the
        # occurrence it stands in for; `missed` says how many were folded into it.
        stamps = [now] * len(moments) if coalesced else list(moments)
        requests = []
        for stamp in stamps:
            requests.append(RunRequest(schedule_id=spec.id, run_id=make_run_id(spec.id, stamp),
                                       reason=reason, scheduled_for=stamp, requested_at=now,
                                       missed=missed, coalesced=coalesced, pool_id=spec.pool_id,
                                       stages=power.stages, budgets=spec.budgets,
                                       action=spec.effective_action, collection_id=spec.collection_id))
            self.store.append_run(spec.id, requests[-1])
        step = spec.interval_s or 0.0
        state.last_run_at = stamps[-1]
        if coalesced and step:
            state.next_run_at = now + step
        else:
            state.next_run_at = plan.next_at if plan.next_at and plan.next_at > now else (now + step if step else None)
        state.runs += len(requests)
        state.skipped += max(0, plan.overdue - len(requests))
        state.counters = ledger.counters
        self.store.save_state(spec.id, state)
        decision = Decision(spec.id, 'run', reason, now, next_run_at=state.next_run_at, missed=missed,
                            detail=(('coalesced', coalesced), ('planned', len(moments)),
                                    ('stages', ','.join(power.stages)), ('power_reason', power.reason),
                                    ('truncated', plan.truncated)))
        return decision, requests

    def _decide_dispatch(self, spec: ScheduleSpec, plan: 'Plan', woke: bool) -> tuple[str, list[float], bool, int]:
        """How many of the due occurrences run now, and what becomes of the rest.

        Sleep, an expired catch-up grace and a schedule without catch-up all merge
        the overdue occurrences into one run; with catch-up at most
        `max_catch_up` of them are replayed and the rest are reported as merged.
        """
        if len(plan.moments) == 1 and plan.overdue == 1 and not woke:
            return REASON_DUE, list(plan.moments), False, 0
        if woke:
            return REASON_COALESCED_SLEEP, [plan.moments[-1]], True, plan.overdue - 1
        if plan.reason == REASON_COALESCED:
            return REASON_COALESCED, [plan.moments[-1]], True, plan.overdue - 1
        if not spec.catch_up or self.eco:
            # Eco mode never replays a backlog: one run stands for all of it.
            return REASON_COALESCED, [plan.moments[-1]], True, plan.overdue - 1
        return REASON_DUE, list(plan.moments), False, plan.overdue - len(plan.moments)

    # -- reporting --------------------------------------------------------

    def report(self, at: Optional[float] = None) -> dict:
        """Per-schedule status for the UI: next run, why it is stopped, budget, signals."""
        now = self.clock() if at is None else at
        signal = self.power_reader()
        items = []
        for spec in self.store.load_specs():
            state = self.state(spec.id)
            ledger = BudgetLedger(spec.budgets, state.counters, now)
            tz = _tz(spec.timezone)
            items.append({
                'id': spec.id, 'kind': spec.kind, 'enabled': spec.enabled, 'paused': state.paused,
                'pause_reason': state.pause_reason, 'resume_at': state.resume_at,
                'next_run_at': state.next_run_at, 'last_run_at': state.last_run_at,
                'runs': state.runs, 'skipped': state.skipped,
                'in_window': in_windows(spec.windows, datetime.fromtimestamp(now, tz), tz),
                'quiet': quiet_until(spec.quiet_hours, datetime.fromtimestamp(now, tz), tz) is not None,
                'power': power_decision(self.power_policy(spec), signal).to_dict(),
                'budget': ledger.snapshot(now).to_dict(),
            })
        return {'at': now, 'power': signal.to_dict(), 'schedules': items,
                'notifications': [item.to_dict() for item in self.notifier.sent],
                'suppressed': self.notifier.suppressed_count(),
                'persistence': self.persistence()}

    def persistence(self) -> dict:
        """What survives a restart on the store this scheduler is talking to.

        A budget that silently resets is worse than no budget: the user reads the
        counter, trusts it, and a restart hands the whole limit back.  So the two
        runtime facts — the pause and the period counters — are reported as *lost*
        rather than quietly defaulted, and the caller can say so instead of
        claiming a limit that is not being enforced across a restart.  The module
        writes no DDL, so the fix belongs to the migrator that owns `schedules`
        (the columns are in :data:`REQUESTED_COLUMNS`).
        """
        runtime = bool(getattr(self.store, 'persists_runtime_state', False))
        counters = bool(getattr(self.store, 'persists_counters', False))
        lost = [name for name, kept in (('paused', runtime), ('counters', counters)) if not kept]
        return {'persists_runtime_state': runtime, 'persists_counters': counters,
                'lost_on_restart': lost,
                'requested_columns': {name: list(columns) for name, columns in REQUESTED_COLUMNS.items()}}


def make_run_id(schedule_id: str, scheduled_for: float) -> str:
    """Deterministic id: the same plan for the same instant yields the same id."""
    digest = hashlib.sha256(f'{schedule_id}|{scheduled_for:.3f}'.encode('utf-8')).hexdigest()
    return f'{schedule_id}-{digest[:16]}'
