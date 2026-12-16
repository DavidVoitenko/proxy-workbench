"""Isolated per-device traffic accounting, period limits, and renewal control.

Keeps an isolated SQLite store at ``<data>/vpn-device-usage/device_usage.sqlite3``.
Reads ``<data>/vpn-grants/grants.sqlite3`` strictly read-only when inspecting
``grt_...`` grants, never touching tokens or owner labels.

Never attributes device traffic by IP address or shared ratio, never prorates
sessions across billing boundaries, and strictly separates disposable offline
guest VM lab telemetry from measured local gateway/adapter traffic and from
external provider invoices.
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time

from . import device_meter, traffic_budget, vpn_grants
from .i18n import tr, utf8_output
from .vpn_exits import VpnError


DAY = 86400
DEFAULT_TTL = 30 * DAY
MIN_TTL = 60
MAX_TTL = 90 * DAY
MAX_BYTES = device_meter.MAX_BYTES
MAX_DEVICES = 256
MAX_SESSIONS = 8192
MAX_VM_LAB_BYTES = 1024 * 1024
JOURNAL_MAX = 256
CLOCK_SKEW = 5.0
BUSY_TIMEOUT = 10.0

PERIODS = ('month', 'day', 'total')
LIMIT_SOURCES = ('measured', 'guest_lab_telemetry')
SESSION_STATES = ('open', 'settled', 'incomplete')

_SCHEMA = 1
_DIR = 'vpn-device-usage'
_FILE = 'device_usage.sqlite3'
_MONTH = re.compile(r'^([0-9]{4})-(0[1-9]|1[0-2])$', re.ASCII)
_REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
_UNSET = object()

EVENTS = frozenset({
    'policy_set',
    'renewed',
    'suspended',
    'revoked',
    'session_started',
    'session_settled',
    'session_interrupted',
    'counter_reset',
    'vm_lab_recorded',
    'clock_rollback',
    'clock_reset',
})

_DDL = (
    'CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value NOT NULL)',
    """CREATE TABLE IF NOT EXISTS device_policies(
        device_id TEXT PRIMARY KEY,
        period TEXT NOT NULL CHECK (period IN ('month', 'day', 'total')),
        limit_bytes INTEGER,
        limit_source TEXT NOT NULL CHECK (limit_source IN ('measured', 'guest_lab_telemetry')),
        expires_at INTEGER,
        state TEXT NOT NULL CHECK (state IN ('active', 'suspended', 'revoked')),
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        renewals INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS sessions(
        session_id TEXT PRIMARY KEY,
        device_id TEXT NOT NULL,
        source_kind TEXT NOT NULL CHECK (source_kind IN ('local_gateway', 'device_adapter', 'guest_lab_telemetry')),
        meter_id TEXT,
        state TEXT NOT NULL CHECK (state IN ('open', 'settled', 'incomplete')),
        started_at INTEGER NOT NULL,
        last_sample_at INTEGER NOT NULL,
        ended_at INTEGER,
        last_raw_up INTEGER NOT NULL,
        last_raw_down INTEGER NOT NULL,
        last_raw_failed INTEGER NOT NULL,
        last_raw_requests INTEGER NOT NULL,
        last_raw_errors INTEGER NOT NULL,
        acc_up INTEGER NOT NULL,
        acc_down INTEGER NOT NULL,
        acc_failed INTEGER NOT NULL,
        acc_requests INTEGER NOT NULL,
        acc_errors INTEGER NOT NULL,
        payload_bytes INTEGER NOT NULL DEFAULT 0,
        overhead_bytes INTEGER NOT NULL DEFAULT 0,
        counter_resets INTEGER NOT NULL DEFAULT 0,
        verified INTEGER NOT NULL DEFAULT 1,
        report_code TEXT)""",
    """CREATE TABLE IF NOT EXISTS usage_segments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
        device_id TEXT NOT NULL,
        source_kind TEXT NOT NULL CHECK (source_kind IN ('local_gateway', 'device_adapter', 'guest_lab_telemetry')),
        seg_start INTEGER NOT NULL,
        seg_end INTEGER NOT NULL,
        delta_up INTEGER NOT NULL,
        delta_down INTEGER NOT NULL,
        delta_failed INTEGER NOT NULL,
        delta_requests INTEGER NOT NULL,
        delta_errors INTEGER NOT NULL,
        payload_bytes INTEGER NOT NULL DEFAULT 0,
        overhead_bytes INTEGER NOT NULL DEFAULT 0,
        counter_reset INTEGER NOT NULL DEFAULT 0,
        verified INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS session_samples(
        session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
        sample_id TEXT NOT NULL,
        applied_at INTEGER NOT NULL,
        PRIMARY KEY(session_id, sample_id))""",
    """CREATE TABLE IF NOT EXISTS device_journal(
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        at INTEGER NOT NULL,
        device_id TEXT,
        event TEXT NOT NULL,
        count INTEGER NOT NULL DEFAULT 1)""",
    'CREATE INDEX IF NOT EXISTS idx_segments_device_time ON usage_segments(device_id, seg_start, seg_end)',
    'CREATE INDEX IF NOT EXISTS idx_sessions_device ON sessions(device_id, started_at)',
)


def month_window(month_str: str) -> tuple[int, int]:
    """Convert strict YYYY-MM to UTC [start, end) epoch seconds."""
    if type(month_str) is not str:
        raise VpnError('invalid_period')
    match = _MONTH.fullmatch(month_str)
    if not match:
        raise VpnError('invalid_period')
    year, month = int(match.group(1)), int(match.group(2))
    if not 1970 <= year <= 2100:
        raise VpnError('invalid_period')
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
    return int(start.timestamp()), int(end.timestamp())


def period_window(stamp: int | float, period: str) -> tuple[int | None, int | None]:
    if period not in PERIODS:
        raise VpnError('invalid_period')
    return traffic_budget._window(stamp, period)


def _check_dir(path: Path, *, private: bool) -> None:
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & _REPARSE:
        raise VpnError('unsafe_path')
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & (0o077 if private else 0o022)):
        raise VpnError('unsafe_permissions')


def _check_file(path: Path) -> None:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise VpnError('store_unavailable') from None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, 'st_file_attributes', 0) & _REPARSE):
        raise VpnError('unsafe_path')
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise VpnError('unsafe_permissions')


def _validate_limit(value: object) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= MAX_BYTES:
        raise VpnError('invalid_limit')
    return value


def _validate_ttl(value: object) -> int:
    if type(value) not in (int, float) or isinstance(value, bool) or not math.isfinite(value):
        raise VpnError('invalid_ttl')
    if not MIN_TTL <= value <= MAX_TTL:
        raise VpnError('invalid_ttl')
    return int(value)


def _validate_epoch(value: object, *, code: str = 'invalid_timestamp') -> int:
    if type(value) is not int or not 0 <= value <= 253_399_622_400:
        raise VpnError(code)
    return value


def _classify_segment(seg_start: int, seg_end: int, win_start: int | None, win_end: int | None) -> str:
    """Partition segments into inside / overlap / outside without prorating."""
    if win_start is None or win_end is None:
        return 'inside'
    if seg_start == seg_end:
        return 'inside' if win_start <= seg_start < win_end else 'outside'
    if seg_end <= win_start or seg_start >= win_end:
        return 'outside'
    if seg_start >= win_start and seg_end <= win_end:
        return 'inside'
    return 'overlap'


def _compute_deltas(
    row: sqlite3.Row,
    *,
    bytes_up: int,
    bytes_down: int,
    failed_bytes: int,
    requests: int,
    errors: int,
    counter_reset: bool,
) -> tuple[int, int, int, int, int, bool]:
    prev_up = row['last_raw_up']
    prev_down = row['last_raw_down']
    prev_failed = row['last_raw_failed']
    prev_req = row['last_raw_requests']
    prev_err = row['last_raw_errors']

    dropped = (
        bytes_up < prev_up
        or bytes_down < prev_down
        or failed_bytes < prev_failed
        or requests < prev_req
        or errors < prev_err
    )
    if counter_reset:
        d_up, d_down = bytes_up, bytes_down
        d_failed, d_req, d_err = failed_bytes, requests, errors
        reset_occurred = True
    elif dropped:
        d_up = bytes_up if bytes_up < prev_up else bytes_up - prev_up
        d_down = bytes_down if bytes_down < prev_down else bytes_down - prev_down
        d_failed = failed_bytes if failed_bytes < prev_failed else failed_bytes - prev_failed
        d_req = requests if requests < prev_req else requests - prev_req
        d_err = errors if errors < prev_err else errors - prev_err
        reset_occurred = True
    else:
        d_up = bytes_up - prev_up
        d_down = bytes_down - prev_down
        d_failed = failed_bytes - prev_failed
        d_req = requests - prev_req
        d_err = errors - prev_err
        reset_occurred = False

    if d_up + d_down > MAX_BYTES or d_failed > d_up + d_down or d_err > d_req:
        raise VpnError('inconsistent_counters')
    return d_up, d_down, d_failed, d_req, d_err, reset_occurred


class DeviceUsageStore:
    """Isolated SQLite store for per-device traffic accounting, limits, and renewals."""

    def __init__(self, data: Path | str, *, clock=None, read_only: bool = False):
        if os.name == 'nt' and sys.version_info < (3, 13):
            raise VpnError('private_storage_unavailable')
        data_path = Path(data).absolute()
        if '..' in data_path.parts or str(data_path).startswith(('//', '\\\\')):
            raise VpnError('unsafe_path')
        self._data = data_path
        self._clock = time.time if clock is None else clock
        self._read_only = read_only
        if read_only:
            root = data_path / _DIR
            try:
                _check_dir(data_path, private=False)
                _check_dir(root, private=True)
                self._path = root / _FILE
                _check_file(self._path)
            except FileNotFoundError:
                raise VpnError('not_created') from None
            except VpnError as exc:
                if exc.code == 'store_unavailable':
                    raise VpnError('not_created') from None
                raise
            except OSError:
                raise VpnError('store_unavailable') from None
            return
        try:
            data_path.mkdir(mode=0o700, parents=True, exist_ok=True)
            _check_dir(data_path, private=False)
            root = data_path / _DIR
            try:
                root.mkdir(mode=0o700)
            except FileExistsError:
                pass
            _check_dir(root, private=True)
            self._path = root / _FILE
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
            try:
                os.close(os.open(self._path, flags, 0o600))
            except FileExistsError:
                pass
        except OSError:
            raise VpnError('store_unavailable') from None
        with self._transaction() as conn:
            for statement in _DDL:
                conn.execute(statement)
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema', ?), ('clock_high', 0.0)",
                (_SCHEMA,),
            )
            if conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0] != _SCHEMA:
                raise VpnError('unsupported_store')

    def __repr__(self) -> str:
        return 'DeviceUsageStore(<private>)'

    def __reduce__(self):
        raise TypeError('DeviceUsageStore cannot be serialized')

    # -- storage & clock -------------------------------------------------

    @contextmanager
    def _transaction(self, *, write: bool = True):
        if self._read_only and write:
            raise VpnError('read_only')
        _check_file(self._path)
        try:
            mode = '?mode=ro' if self._read_only else '?mode=rw'
            conn = sqlite3.connect(
                self._path.as_uri() + mode,
                uri=True,
                timeout=BUSY_TIMEOUT,
                isolation_level=None,
            )
        except sqlite3.Error:
            raise VpnError('store_unavailable') from None
        with closing(conn):
            try:
                conn.row_factory = sqlite3.Row
                conn.execute('PRAGMA synchronous=FULL')
                conn.execute('PRAGMA trusted_schema=OFF')
                conn.execute('PRAGMA foreign_keys=ON')
                conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                try:
                    if self._read_only:
                        version = conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
                        if version is None or version[0] != _SCHEMA:
                            raise VpnError('unsupported_store')
                    yield conn
                except BaseException:
                    conn.execute('ROLLBACK')
                    raise
                conn.execute('COMMIT')
            except sqlite3.Error:
                raise VpnError('store_unavailable') from None

    def _now(self) -> float:
        value = self._clock()
        if type(value) not in (int, float) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
            raise VpnError('clock_unavailable')
        return float(value)

    def _tick(self, conn: sqlite3.Connection, *, write: bool = True) -> tuple[float, bool]:
        now = self._now()
        high = float(conn.execute("SELECT value FROM meta WHERE key='clock_high'").fetchone()[0])
        if write and now > high:
            conn.execute("UPDATE meta SET value=? WHERE key='clock_high'", (now,))
        return max(now, high), now < high - CLOCK_SKEW

    def _log(self, conn: sqlite3.Connection, at: float, device_id: str | None, event: str) -> None:
        if event not in EVENTS:
            raise VpnError('invalid_event')
        last = conn.execute('SELECT seq, device_id, event FROM device_journal ORDER BY seq DESC LIMIT 1').fetchone()
        if (
            last is not None
            and last['device_id'] == device_id
            and last['event'] == event
            and event not in ('policy_set', 'session_settled', 'vm_lab_recorded')
        ):
            conn.execute('UPDATE device_journal SET count=count+1, at=? WHERE seq=?', (int(at), last['seq']))
        else:
            conn.execute(
                'INSERT INTO device_journal(at, device_id, event) VALUES (?, ?, ?)',
                (int(at), device_id, event),
            )
            conn.execute(
                'DELETE FROM device_journal WHERE seq <= (SELECT MAX(seq) FROM device_journal) - ?',
                (JOURNAL_MAX,),
            )

    def _grant_snapshot(self, device_id: str, effective_now: float) -> tuple[str, dict | None]:
        if not device_id.startswith('grt_'):
            return 'not_applicable', None
        try:
            store = vpn_grants.GrantStore(self._data, clock=lambda: effective_now, read_only=True)
            snapshot = store.status()
            if snapshot['clock_rollback']:
                return 'unavailable', None
            rows = snapshot['grants']
        except VpnError:
            return 'unavailable', None
        for row in rows:
            if row['id'] == device_id:
                return 'present', {
                    'id': row['id'],
                    'state': row['state'],
                    'expires_at': row['expires_at'],
                    'renewals': row['renewals'],
                }
        return 'not_found', None

    # -- policy & renewal ------------------------------------------------

    @staticmethod
    def _policy_dict(row: sqlite3.Row, now: float) -> dict:
        state = row['state']
        expires_at = row['expires_at']
        expired = expires_at is not None and int(now) >= expires_at
        if state == 'active' and expired:
            state = 'expired'
        return {
            'device_id': row['device_id'],
            'period': row['period'],
            'limit_bytes': row['limit_bytes'],
            'limit_source': row['limit_source'],
            'expires_at': expires_at,
            'state': state,
            'created_at': row['created_at'],
            'updated_at': row['updated_at'],
            'renewals': row['renewals'],
        }

    def set_policy(
        self,
        device_id: str,
        *,
        limit_bytes: int | None,
        period: str = 'month',
        limit_source: str = 'measured',
        ttl: int | float | None = None,
        expires_at: int | None = None,
        confirm: bool = False,
    ) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        device_id = device_meter.validate_device_id(device_id)
        limit_bytes = _validate_limit(limit_bytes)
        if period not in PERIODS:
            raise VpnError('invalid_period')
        if limit_source not in LIMIT_SOURCES:
            raise VpnError('invalid_limit_source')
        if ttl is not None and expires_at is not None:
            raise VpnError('invalid_request')
        ttl_val = _validate_ttl(ttl) if ttl is not None else None
        exp_val = _validate_epoch(expires_at) if expires_at is not None else None

        error = None
        policy = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            now_int = int(now)
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, device_id, 'clock_rollback')
            else:
                if ttl_val is not None:
                    exp = now_int + ttl_val
                elif exp_val is not None:
                    if exp_val <= now_int:
                        raise VpnError('invalid_ttl')
                    exp = exp_val
                else:
                    exp = None

                grant_status, grant = self._grant_snapshot(device_id, now)
                if grant_status == 'unavailable':
                    raise VpnError('grant_unavailable')
                if grant_status == 'not_found':
                    raise VpnError('unknown_grant')
                if grant_status == 'present' and grant['state'] != 'active':
                    raise VpnError('grant_not_active')

                existing = conn.execute(
                    'SELECT * FROM device_policies WHERE device_id=?', (device_id,)
                ).fetchone()
                if existing is None:
                    count = conn.execute('SELECT COUNT(*) FROM device_policies').fetchone()[0]
                    if count >= MAX_DEVICES:
                        raise VpnError('too_many_devices')
                    conn.execute(
                        '''INSERT INTO device_policies
                           (device_id, period, limit_bytes, limit_source, expires_at, state, created_at, updated_at, renewals)
                           VALUES (?, ?, ?, ?, ?, 'active', ?, ?, 0)''',
                        (device_id, period, limit_bytes, limit_source, exp, now_int, now_int),
                    )
                else:
                    conn.execute(
                        '''UPDATE device_policies
                           SET period=?, limit_bytes=?, limit_source=?, expires_at=?, state='active', updated_at=?
                           WHERE device_id=?''',
                        (period, limit_bytes, limit_source, exp, now_int, device_id),
                    )
                self._log(conn, now, device_id, 'policy_set')
                row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (device_id,)).fetchone()
                policy = self._policy_dict(row, now)
        if error:
            raise VpnError(error)
        return policy

    def renew_device(
        self,
        device_id: str,
        *,
        ttl: int | float | None = None,
        expires_at: int | None = None,
        limit_bytes: object = _UNSET,
        confirm: bool = False,
    ) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        device_id = device_meter.validate_device_id(device_id)
        if ttl is not None and expires_at is not None:
            raise VpnError('invalid_request')
        ttl_val = _validate_ttl(ttl) if ttl is not None else None
        exp_val = _validate_epoch(expires_at) if expires_at is not None else None
        new_limit = _validate_limit(limit_bytes) if limit_bytes is not _UNSET else _UNSET

        error = None
        policy = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            now_int = int(now)
            row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (device_id,)).fetchone()
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, device_id, 'clock_rollback')
            elif row is None:
                error = 'unknown_device'
            elif row['state'] == 'revoked':
                error = 'device_revoked'
            elif row['state'] == 'suspended':
                error = 'device_suspended'
            elif row['expires_at'] is not None and now_int >= row['expires_at']:
                error = 'expired'
            else:
                grant_status, grant = self._grant_snapshot(device_id, now)
                if grant_status == 'unavailable':
                    error = 'grant_unavailable'
                elif grant_status == 'not_found':
                    error = 'unknown_grant'
                elif grant_status == 'present' and grant['state'] != 'active':
                    error = 'grant_expired' if grant['state'] == 'expired' else 'grant_not_active'
                else:
                    if ttl_val is not None:
                        next_exp = now_int + ttl_val
                    elif exp_val is not None:
                        if exp_val <= now_int:
                            raise VpnError('invalid_ttl')
                        next_exp = exp_val
                    elif row['expires_at'] is not None or new_limit is _UNSET:
                        next_exp = now_int + DEFAULT_TTL
                    else:
                        next_exp = row['expires_at']

                    final_limit = row['limit_bytes'] if new_limit is _UNSET else new_limit
                    conn.execute(
                        '''UPDATE device_policies
                           SET expires_at=?, limit_bytes=?, updated_at=?, renewals=renewals+1
                           WHERE device_id=?''',
                        (next_exp, final_limit, now_int, device_id),
                    )
                    self._log(conn, now, device_id, 'renewed')
                    updated = conn.execute(
                        'SELECT * FROM device_policies WHERE device_id=?', (device_id,)
                    ).fetchone()
                    policy = self._policy_dict(updated, now)
        if error:
            raise VpnError(error)
        return policy

    def revoke_device(self, device_id: str, *, suspend: bool = False, confirm: bool = False) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        if type(suspend) is not bool:
            raise VpnError('invalid_request')
        device_id = device_meter.validate_device_id(device_id)
        target_state = 'suspended' if suspend else 'revoked'
        with self._transaction() as conn:
            now, _ = self._tick(conn)
            row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (device_id,)).fetchone()
            if row is None:
                raise VpnError('unknown_device')
            if row['state'] != target_state:
                conn.execute(
                    'UPDATE device_policies SET state=?, updated_at=? WHERE device_id=?',
                    (target_state, int(now), device_id),
                )
                self._log(conn, now, device_id, target_state)
            updated = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (device_id,)).fetchone()
            return self._policy_dict(updated, now)

    def reset_clock(self, *, confirm: bool = False) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        with self._transaction() as conn:
            now = self._now()
            high = float(conn.execute("SELECT value FROM meta WHERE key='clock_high'").fetchone()[0])
            suspended = conn.execute(
                "UPDATE device_policies SET state='suspended', updated_at=? WHERE state='active'",
                (int(max(now, high)),),
            ).rowcount
            conn.execute("UPDATE meta SET value=? WHERE key='clock_high'", (now,))
            self._log(conn, now, None, 'clock_reset')
        return {'reset_to': int(now), 'suspended_devices': suspended}

    # -- session metering ------------------------------------------------

    def start_session(
        self,
        device_id: str,
        session_id: str,
        *,
        started_at: int | None = None,
        initial_up: int = 0,
        initial_down: int = 0,
        initial_failed: int = 0,
        initial_requests: int = 0,
        initial_errors: int = 0,
        source_kind: str = 'device_adapter',
        meter_id: str | None = None,
        require_access: bool = False,
    ) -> dict:
        device_id = device_meter.validate_device_id(device_id)
        session_id = device_meter.validate_session_id(session_id)
        source_kind = device_meter.validate_source_kind(source_kind)
        if type(require_access) is not bool:
            raise VpnError('invalid_request')
        if source_kind == 'guest_lab_telemetry':
            raise VpnError('invalid_source_kind')
        if meter_id is not None:
            meter_id = device_meter.validate_meter_id(meter_id)
        for val in (initial_up, initial_down, initial_failed, initial_requests, initial_errors):
            device_meter.validate_nonneg_int(val)
        if initial_up + initial_down > MAX_BYTES or initial_failed > initial_up + initial_down or initial_errors > initial_requests:
            raise VpnError('inconsistent_counters')
        explicit_ts = _validate_epoch(started_at) if started_at is not None else None

        error = None
        result = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, device_id, 'clock_rollback')
            else:
                ts = int(now) if explicit_ts is None else explicit_ts
                if ts > now + CLOCK_SKEW:
                    raise VpnError('invalid_timestamp')
                existing = conn.execute('SELECT * FROM sessions WHERE session_id=?', (session_id,)).fetchone()
                if existing is not None:
                    if (
                        existing['device_id'] != device_id
                        or existing['source_kind'] != source_kind
                        or (meter_id is not None and existing['meter_id'] is not None and existing['meter_id'] != meter_id)
                    ):
                        raise VpnError('session_binding_mismatch')
                    if existing['state'] == 'open':
                        raise VpnError('session_already_open')
                    raise VpnError('duplicate_session')

                if require_access:
                    # Check the live policy and claim the single session under
                    # the same SQLite write lock, even across desk processes.
                    decision = self._evaluate_access(conn, device_id, now, rolled)
                    if not decision['allowed']:
                        raise VpnError(decision['reasons'][0])
                    if decision['limit_source'] != 'measured':
                        raise VpnError('invalid_limit_source')
                    if device_id.startswith('grt_') and decision['grant_state'] != 'active':
                        raise VpnError('grant_unavailable')
                    if conn.execute("SELECT 1 FROM sessions WHERE device_id=? AND state='open' LIMIT 1",
                                    (device_id,)).fetchone():
                        raise VpnError('session_already_open')

                # A session is also a billing record and a replay guard.
                # MAX_SESSIONS bounds the listing, never the accounting ledger.
                conn.execute(
                    '''INSERT INTO sessions(
                           session_id, device_id, source_kind, meter_id, state,
                           started_at, last_sample_at, ended_at,
                           last_raw_up, last_raw_down, last_raw_failed, last_raw_requests, last_raw_errors,
                           acc_up, acc_down, acc_failed, acc_requests, acc_errors,
                           payload_bytes, overhead_bytes, counter_resets, verified, report_code)
                       VALUES (?, ?, ?, ?, 'open', ?, ?, NULL, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, 0, 0, 1, NULL)''',
                    (
                        session_id, device_id, source_kind, meter_id,
                        ts, ts,
                        initial_up, initial_down, initial_failed, initial_requests, initial_errors,
                    ),
                )
                self._log(conn, now, device_id, 'session_started')
                result = {
                    'session_id': session_id,
                    'device_id': device_id,
                    'source_kind': source_kind,
                    'state': 'open',
                    'started_at': ts,
                }
                if require_access:
                    result['remaining_bytes'] = decision['remaining_bytes']
        if error:
            raise VpnError(error)
        return result

    def sample_session(
        self,
        session_id: str,
        *,
        bytes_up: int,
        bytes_down: int,
        failed_bytes: int = 0,
        requests: int = 0,
        errors: int = 0,
        at: int | None = None,
        sample_id: str | None = None,
        counter_reset: bool = False,
        meter_id: str | None = None,
        verified: bool = True,
    ) -> dict:
        session_id = device_meter.validate_session_id(session_id)
        for val in (bytes_up, bytes_down, failed_bytes, requests, errors):
            device_meter.validate_nonneg_int(val)
        if bytes_up + bytes_down > MAX_BYTES or failed_bytes > bytes_up + bytes_down or errors > requests:
            raise VpnError('inconsistent_counters')
        if type(counter_reset) is not bool or type(verified) is not bool:
            raise VpnError('invalid_counter')
        if sample_id is not None:
            sample_id = device_meter.validate_sample_id(sample_id)
        if meter_id is not None:
            meter_id = device_meter.validate_meter_id(meter_id)
        explicit_ts = _validate_epoch(at) if at is not None else None

        with self._transaction() as conn:
            now, _ = self._tick(conn)
            ts = int(now) if explicit_ts is None else explicit_ts
            row = conn.execute('SELECT * FROM sessions WHERE session_id=?', (session_id,)).fetchone()
            if row is None:
                raise VpnError('unknown_session')
            if row['state'] == 'settled':
                raise VpnError('session_already_settled')
            if row['state'] != 'open':
                raise VpnError('session_not_open')
            if meter_id is not None and row['meter_id'] is not None and meter_id != row['meter_id']:
                raise VpnError('session_binding_mismatch')
            if ts < row['last_sample_at'] or ts > now + CLOCK_SKEW:
                raise VpnError('invalid_timestamp')

            if sample_id is not None:
                seen = conn.execute(
                    'SELECT 1 FROM session_samples WHERE session_id=? AND sample_id=?',
                    (session_id, sample_id),
                ).fetchone()
                if seen is not None:
                    return {
                        'session_id': session_id,
                        'device_id': row['device_id'],
                        'duplicate_sample': True,
                        'delta_up': 0,
                        'delta_down': 0,
                        'acc_up': row['acc_up'],
                        'acc_down': row['acc_down'],
                        'counter_reset': False,
                        'counter_resets': row['counter_resets'],
                    }
                conn.execute(
                    'INSERT INTO session_samples(session_id, sample_id, applied_at) VALUES (?, ?, ?)',
                    (session_id, sample_id, ts),
                )

            d_up, d_down, d_failed, d_req, d_err, reset_occurred = _compute_deltas(
                row,
                bytes_up=bytes_up,
                bytes_down=bytes_down,
                failed_bytes=failed_bytes,
                requests=requests,
                errors=errors,
                counter_reset=counter_reset,
            )
            if row['acc_up'] + d_up + row['acc_down'] + d_down > MAX_BYTES:
                raise VpnError('counter_overflow')

            new_up = row['acc_up'] + d_up
            new_down = row['acc_down'] + d_down
            new_failed = row['acc_failed'] + d_failed
            new_req = row['acc_requests'] + d_req
            new_err = row['acc_errors'] + d_err
            new_resets = row['counter_resets'] + (1 if reset_occurred else 0)
            new_verified = 1 if (row['verified'] and verified) else 0

            conn.execute(
                '''UPDATE sessions
                   SET last_sample_at=?,
                       last_raw_up=?, last_raw_down=?, last_raw_failed=?, last_raw_requests=?, last_raw_errors=?,
                       acc_up=?, acc_down=?, acc_failed=?, acc_requests=?, acc_errors=?,
                       counter_resets=?, verified=?
                   WHERE session_id=? AND state='open' ''',
                (
                    ts, bytes_up, bytes_down, failed_bytes, requests, errors,
                    new_up, new_down, new_failed, new_req, new_err,
                    new_resets, new_verified, session_id,
                ),
            )
            if d_up or d_down or d_failed or d_req or d_err or reset_occurred or not verified:
                conn.execute(
                    '''INSERT INTO usage_segments(
                           session_id, device_id, source_kind, seg_start, seg_end,
                           delta_up, delta_down, delta_failed, delta_requests, delta_errors,
                           payload_bytes, overhead_bytes, counter_reset, verified)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)''',
                    (
                        session_id, row['device_id'], row['source_kind'], row['last_sample_at'], ts,
                        d_up, d_down, d_failed, d_req, d_err,
                        int(reset_occurred), int(verified),
                    ),
                )
            if reset_occurred:
                self._log(conn, now, row['device_id'], 'counter_reset')
            return {
                'session_id': session_id,
                'device_id': row['device_id'],
                'duplicate_sample': False,
                'delta_up': d_up,
                'delta_down': d_down,
                'acc_up': new_up,
                'acc_down': new_down,
                'counter_reset': reset_occurred,
                'counter_resets': new_resets,
            }

    def end_session(
        self,
        session_id: str,
        *,
        bytes_up: int | None = None,
        bytes_down: int | None = None,
        failed_bytes: int | None = None,
        requests: int | None = None,
        errors: int | None = None,
        at: int | None = None,
        verified: bool = True,
        counter_reset: bool = False,
        meter_id: str | None = None,
    ) -> dict:
        session_id = device_meter.validate_session_id(session_id)
        if type(verified) is not bool or type(counter_reset) is not bool:
            raise VpnError('invalid_counter')
        if meter_id is not None:
            meter_id = device_meter.validate_meter_id(meter_id)
        explicit_ts = _validate_epoch(at) if at is not None else None
        has_final = bytes_up is not None or bytes_down is not None
        if has_final:
            if bytes_up is None or bytes_down is None:
                raise VpnError('invalid_counter')
            failed_bytes = 0 if failed_bytes is None else failed_bytes
            requests = 0 if requests is None else requests
            errors = 0 if errors is None else errors
            for val in (bytes_up, bytes_down, failed_bytes, requests, errors):
                device_meter.validate_nonneg_int(val)
            if bytes_up + bytes_down > MAX_BYTES or failed_bytes > bytes_up + bytes_down or errors > requests:
                raise VpnError('inconsistent_counters')

        with self._transaction() as conn:
            now, _ = self._tick(conn)
            ts = int(now) if explicit_ts is None else explicit_ts
            row = conn.execute('SELECT * FROM sessions WHERE session_id=?', (session_id,)).fetchone()
            if row is None:
                raise VpnError('unknown_session')
            if row['state'] == 'settled':
                raise VpnError('session_already_settled')
            if row['state'] != 'open':
                raise VpnError('session_not_open')
            if meter_id is not None and row['meter_id'] is not None and meter_id != row['meter_id']:
                raise VpnError('session_binding_mismatch')
            if ts < row['last_sample_at'] or ts > now + CLOCK_SKEW:
                raise VpnError('invalid_timestamp')

            new_up = row['acc_up']
            new_down = row['acc_down']
            new_failed = row['acc_failed']
            new_req = row['acc_requests']
            new_err = row['acc_errors']
            new_resets = row['counter_resets']
            new_verified = 1 if (row['verified'] and verified) else 0
            raw_up = row['last_raw_up']
            raw_down = row['last_raw_down']
            raw_failed = row['last_raw_failed']
            raw_req = row['last_raw_requests']
            raw_err = row['last_raw_errors']

            if has_final:
                d_up, d_down, d_failed, d_req, d_err, reset_occurred = _compute_deltas(
                    row,
                    bytes_up=bytes_up,
                    bytes_down=bytes_down,
                    failed_bytes=failed_bytes,
                    requests=requests,
                    errors=errors,
                    counter_reset=counter_reset,
                )
                if new_up + d_up + new_down + d_down > MAX_BYTES:
                    raise VpnError('counter_overflow')
                new_up += d_up
                new_down += d_down
                new_failed += d_failed
                new_req += d_req
                new_err += d_err
                new_resets += int(reset_occurred)
                raw_up, raw_down = bytes_up, bytes_down
                raw_failed, raw_req, raw_err = failed_bytes, requests, errors
                if d_up or d_down or d_failed or d_req or d_err or reset_occurred or not verified:
                    conn.execute(
                        '''INSERT INTO usage_segments(
                               session_id, device_id, source_kind, seg_start, seg_end,
                               delta_up, delta_down, delta_failed, delta_requests, delta_errors,
                               payload_bytes, overhead_bytes, counter_reset, verified)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)''',
                        (
                            session_id, row['device_id'], row['source_kind'], row['last_sample_at'], ts,
                            d_up, d_down, d_failed, d_req, d_err,
                            int(reset_occurred), int(verified),
                        ),
                    )
                if reset_occurred:
                    self._log(conn, now, row['device_id'], 'counter_reset')

            updated = conn.execute(
                '''UPDATE sessions
                   SET state='settled', ended_at=?, last_sample_at=?,
                       last_raw_up=?, last_raw_down=?, last_raw_failed=?, last_raw_requests=?, last_raw_errors=?,
                       acc_up=?, acc_down=?, acc_failed=?, acc_requests=?, acc_errors=?,
                       counter_resets=?, verified=?
                   WHERE session_id=? AND state='open' ''',
                (
                    ts, ts,
                    raw_up, raw_down, raw_failed, raw_req, raw_err,
                    new_up, new_down, new_failed, new_req, new_err,
                    new_resets, new_verified, session_id,
                ),
            )
            if updated.rowcount != 1:
                raise VpnError('session_already_settled')
            self._log(conn, now, row['device_id'], 'session_settled')
            return {
                'session_id': session_id,
                'device_id': row['device_id'],
                'source_kind': row['source_kind'],
                'state': 'settled',
                'started_at': row['started_at'],
                'ended_at': ts,
                'bytes_up': new_up,
                'bytes_down': new_down,
                'total_bytes': new_up + new_down,
                'failed_bytes': new_failed,
                'requests': new_req,
                'errors': new_err,
                'counter_resets': new_resets,
                'verified': bool(new_verified),
            }

    def mark_interrupted(self, session_id: str, *, at: int | None = None) -> dict:
        """Close an un-settled session after a restart/crash as incomplete."""
        session_id = device_meter.validate_session_id(session_id)
        explicit_ts = _validate_epoch(at) if at is not None else None
        with self._transaction() as conn:
            now, _ = self._tick(conn)
            ts = int(now) if explicit_ts is None else explicit_ts
            row = conn.execute('SELECT * FROM sessions WHERE session_id=?', (session_id,)).fetchone()
            if row is None:
                raise VpnError('unknown_session')
            if row['state'] == 'settled':
                raise VpnError('session_already_settled')
            if row['state'] == 'incomplete':
                return {
                    'session_id': session_id,
                    'device_id': row['device_id'],
                    'state': 'incomplete',
                    'ended_at': row['ended_at'],
                    'bytes_up': row['acc_up'],
                    'bytes_down': row['acc_down'],
                }
            if ts < row['last_sample_at'] or ts > now + CLOCK_SKEW:
                raise VpnError('invalid_timestamp')
            conn.execute(
                "UPDATE sessions SET state='incomplete', ended_at=?, verified=0 WHERE session_id=? AND state='open'",
                (ts, session_id),
            )
            self._log(conn, now, row['device_id'], 'session_interrupted')
            return {
                'session_id': session_id,
                'device_id': row['device_id'],
                'state': 'incomplete',
                'ended_at': ts,
                'bytes_up': row['acc_up'],
                'bytes_down': row['acc_down'],
            }

    def record_vm_lab(
        self,
        device_id: str,
        report: dict,
        *,
        session_id: str,
        started_at: int,
        ended_at: int | None = None,
        confirm: bool = False,
    ) -> dict:
        if confirm is not True:
            raise VpnError('confirmation_required')
        device_id = device_meter.validate_device_id(device_id)
        session_id = device_meter.validate_session_id(session_id)
        start_ts = _validate_epoch(started_at)
        end_ts = start_ts if ended_at is None else _validate_epoch(ended_at)
        if end_ts < start_ts:
            raise VpnError('invalid_timestamp')
        metrics = device_meter.extract_vm_lab_measurement(report)

        error = None
        with self._transaction() as conn:
            now, rolled = self._tick(conn)
            if rolled:
                error = 'clock_rollback'
                self._log(conn, now, device_id, 'clock_rollback')
            elif end_ts > now + CLOCK_SKEW:
                raise VpnError('invalid_timestamp')
            else:
                if conn.execute('SELECT 1 FROM sessions WHERE session_id=?', (session_id,)).fetchone():
                    raise VpnError('duplicate_session')
                tx = metrics['bytes_up']
                rx = metrics['bytes_down']
                payload = metrics['payload_bytes']
                overhead = metrics['overhead_bytes']
                conn.execute(
                    '''INSERT INTO sessions(
                           session_id, device_id, source_kind, meter_id, state,
                           started_at, last_sample_at, ended_at,
                           last_raw_up, last_raw_down, last_raw_failed, last_raw_requests, last_raw_errors,
                           acc_up, acc_down, acc_failed, acc_requests, acc_errors,
                           payload_bytes, overhead_bytes, counter_resets, verified, report_code)
                       VALUES (?, ?, 'guest_lab_telemetry', 'vm_lab', 'settled',
                               ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, 0, 0, 0, ?, ?, 0, 1, ?)''',
                    (
                        session_id, device_id,
                        start_ts, end_ts, end_ts,
                        tx, rx, tx, rx, payload, overhead, metrics['report_code'],
                    ),
                )
                conn.execute(
                    '''INSERT INTO usage_segments(
                           session_id, device_id, source_kind, seg_start, seg_end,
                           delta_up, delta_down, delta_failed, delta_requests, delta_errors,
                           payload_bytes, overhead_bytes, counter_reset, verified)
                       VALUES (?, ?, 'guest_lab_telemetry', ?, ?, ?, ?, 0, 0, 0, ?, ?, 0, 1)''',
                    (session_id, device_id, start_ts, end_ts, tx, rx, payload, overhead),
                )
                self._log(conn, now, device_id, 'vm_lab_recorded')
        if error:
            raise VpnError(error)
        return {
            'session_id': session_id,
            'device_id': device_id,
            'source_kind': 'guest_lab_telemetry',
            'state': 'settled',
            'started_at': start_ts,
            'ended_at': end_ts,
            **metrics,
        }

    # -- summaries & access check ----------------------------------------

    def _aggregate_device(
        self,
        conn: sqlite3.Connection,
        device_id: str,
        win_start: int | None,
        win_end: int | None,
        source_filter: str,
    ) -> tuple[dict, dict]:
        sessions = conn.execute(
            'SELECT * FROM sessions WHERE device_id=? ORDER BY started_at, session_id',
            (device_id,),
        ).fetchall()
        segments = conn.execute(
            'SELECT * FROM usage_segments WHERE device_id=? ORDER BY id',
            (device_id,),
        ).fetchall()

        seg_by_session: dict[str, list[sqlite3.Row]] = {}
        for seg in segments:
            seg_by_session.setdefault(seg['session_id'], []).append(seg)

        def empty_bucket():
            return {
                'bytes_up': 0,
                'bytes_down': 0,
                'total_bytes': 0,
                'failed_bytes': 0,
                'requests': 0,
                'errors': 0,
                'payload_bytes': 0,
                'overhead_bytes': 0,
                'sessions': 0,
                'open_sessions': 0,
                'incomplete_sessions': 0,
                'unfinished_bytes': 0,
                'overlap_bytes': 0,
                'counter_resets': 0,
                'reasons': set(),
            }

        measured = empty_bucket()
        guest = empty_bucket()

        for ses in sessions:
            kind = ses['source_kind']
            if source_filter != 'all' and kind != source_filter:
                continue
            target = guest if kind == 'guest_lab_telemetry' else measured
            ses_segs = seg_by_session.get(ses['session_id'], ())

            ses_class = _classify_segment(
                ses['started_at'],
                ses['ended_at'] if ses['ended_at'] is not None else ses['last_sample_at'],
                win_start,
                win_end,
            )
            in_or_overlap = ses_class in ('inside', 'overlap')
            # A still-open session started before window end makes the window partial even if 0 bytes yet.
            open_before_end = (
                ses['state'] == 'open'
                and (win_end is None or ses['started_at'] < win_end)
                and (win_start is None or ses['last_sample_at'] >= win_start or ses['started_at'] < win_end)
            )
            if not in_or_overlap and not open_before_end:
                continue

            if ses['state'] == 'open':
                target['open_sessions'] += 1
                target['reasons'].add('unfinished_session')
            elif ses['state'] == 'incomplete':
                target['incomplete_sessions'] += 1
                target['reasons'].add('incomplete_session')
            else:
                if ses_class == 'inside':
                    target['sessions'] += 1

            if not ses['verified'] and ses['state'] == 'settled':
                target['reasons'].add('unverified_session')
            if ses['counter_resets']:
                target['counter_resets'] += ses['counter_resets']

            if ses_class == 'overlap':
                target['reasons'].add('period_boundary_overlap')

            for seg in ses_segs:
                cls = _classify_segment(seg['seg_start'], seg['seg_end'], win_start, win_end)
                if cls == 'outside':
                    continue
                seg_bytes = seg['delta_up'] + seg['delta_down']
                if cls == 'overlap':
                    target['overlap_bytes'] += seg_bytes
                    target['reasons'].add('period_boundary_overlap')
                    continue
                # cls == 'inside'
                if ses['state'] in ('open', 'incomplete'):
                    target['unfinished_bytes'] += seg_bytes
                    continue
                if not seg['verified']:
                    target['reasons'].add('unverified_session')
                target['bytes_up'] += seg['delta_up']
                target['bytes_down'] += seg['delta_down']
                target['total_bytes'] += seg_bytes
                target['failed_bytes'] += seg['delta_failed']
                target['requests'] += seg['delta_requests']
                target['errors'] += seg['delta_errors']
                target['payload_bytes'] += seg['payload_bytes']
                target['overhead_bytes'] += seg['overhead_bytes']

        def finalize(bucket: dict, *, is_guest: bool) -> dict:
            reasons = sorted(bucket['reasons'])
            has_any = (
                bucket['sessions'] > 0
                or bucket['open_sessions'] > 0
                or bucket['incomplete_sessions'] > 0
                or bucket['total_bytes'] > 0
                or bucket['unfinished_bytes'] > 0
                or bucket['overlap_bytes'] > 0
            )
            if not has_any:
                state = 'no_data'
                reasons = ['no_sessions']
            elif reasons:
                state = 'partial'
            else:
                state = 'complete'
            if is_guest:
                return {
                    'sessions': bucket['sessions'],
                    'open_sessions': bucket['open_sessions'],
                    'incomplete_sessions': bucket['incomplete_sessions'],
                    'tun_tx_bytes': bucket['bytes_up'],
                    'tun_rx_bytes': bucket['bytes_down'],
                    'tun_total_bytes': bucket['total_bytes'],
                    'payload_bytes': bucket['payload_bytes'],
                    'overhead_bytes': bucket['overhead_bytes'],
                    'unfinished_bytes': bucket['unfinished_bytes'],
                    'overlap_bytes': bucket['overlap_bytes'],
                    'state': state,
                    'reasons': reasons,
                    'measurement_basis': 'disposable_offline_guest_lab_not_provider_billing',
                    'is_provider_bill': False,
                    'is_host_vpn': False,
                }
            return {
                'bytes_up': bucket['bytes_up'],
                'bytes_down': bucket['bytes_down'],
                'total_bytes': bucket['total_bytes'],
                'failed_bytes': bucket['failed_bytes'],
                'requests': bucket['requests'],
                'errors': bucket['errors'],
                'sessions': bucket['sessions'],
                'open_sessions': bucket['open_sessions'],
                'incomplete_sessions': bucket['incomplete_sessions'],
                'unfinished_bytes': bucket['unfinished_bytes'],
                'overlap_bytes': bucket['overlap_bytes'],
                'counter_resets': bucket['counter_resets'],
                'state': state,
                'reasons': reasons,
            }

        return finalize(measured, is_guest=False), finalize(guest, is_guest=True)

    def _evaluate_access(
        self,
        conn: sqlite3.Connection,
        device_id: str,
        now: float,
        rolled: bool,
    ) -> dict:
        row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (device_id,)).fetchone()
        grant_status, grant = self._grant_snapshot(device_id, now)
        reasons = []
        if rolled:
            reasons.append('clock_rollback')

        if row is None:
            reasons.append('unknown_device')
            return {
                'allowed': False,
                'reasons': reasons,
                'device_id': device_id,
                'period': None,
                'period_start': None,
                'period_end': None,
                'limit_bytes': None,
                'limit_source': None,
                'used_bytes': 0,
                'unfinished_bytes': 0,
                'overlap_bytes': 0,
                'accounted_bytes': 0,
                'remaining_bytes': None,
                'expires_at': None,
                'grant_state': grant['state'] if grant else grant_status,
                'renewals': 0,
                'renewal_eligible': False,
                'is_provider_bill': False,
            }

        policy = self._policy_dict(row, now)
        if policy['state'] == 'revoked':
            reasons.append('device_revoked')
        elif policy['state'] == 'suspended':
            reasons.append('device_suspended')
        elif policy['state'] == 'expired':
            reasons.append('expired')

        if grant_status == 'unavailable':
            reasons.append('grant_unavailable')
        elif grant_status == 'not_found':
            reasons.append('unknown_grant')
        elif grant_status == 'present' and grant['state'] != 'active':
            reasons.append('grant_' + grant['state'])

        win_start, win_end = period_window(now, policy['period'])
        source_filter = 'guest_lab_telemetry' if policy['limit_source'] == 'guest_lab_telemetry' else 'all'
        measured, guest = self._evaluate_buckets_for_budget(conn, device_id, win_start, win_end, policy['limit_source'])
        bucket = guest if policy['limit_source'] == 'guest_lab_telemetry' else measured

        used = bucket['tun_total_bytes'] if policy['limit_source'] == 'guest_lab_telemetry' else bucket['total_bytes']
        unfinished = bucket['unfinished_bytes']
        overlap = bucket['overlap_bytes']
        accounted = used + unfinished + overlap
        limit = policy['limit_bytes']
        if limit is None:
            remaining = None
            exhausted = False
        else:
            remaining = max(0, limit - accounted)
            exhausted = remaining == 0
            if exhausted:
                reasons.append('budget_exhausted')

        renewal_eligible = (
            not rolled
            and policy['state'] == 'active'
            and (grant_status == 'not_applicable' or (grant is not None and grant['state'] == 'active'))
        )
        return {
            'allowed': len(reasons) == 0,
            'reasons': reasons,
            'device_id': device_id,
            'period': policy['period'],
            'period_start': win_start,
            'period_end': win_end,
            'limit_bytes': limit,
            'limit_source': policy['limit_source'],
            'used_bytes': used,
            'unfinished_bytes': unfinished,
            'overlap_bytes': overlap,
            'accounted_bytes': accounted,
            'remaining_bytes': remaining,
            'expires_at': policy['expires_at'],
            'grant_state': grant['state'] if grant else grant_status,
            'renewals': policy['renewals'],
            'renewal_eligible': renewal_eligible,
            'is_provider_bill': False,
        }

    def _evaluate_buckets_for_budget(
        self,
        conn: sqlite3.Connection,
        device_id: str,
        win_start: int | None,
        win_end: int | None,
        limit_source: str,
    ) -> tuple[dict, dict]:
        if limit_source == 'guest_lab_telemetry':
            return self._aggregate_device(conn, device_id, win_start, win_end, 'guest_lab_telemetry')
        return self._aggregate_device(conn, device_id, win_start, win_end, 'all')

    def check_access(self, device_id: str, *, at: int | None = None) -> dict:
        device_id = device_meter.validate_device_id(device_id)
        explicit_ts = _validate_epoch(at) if at is not None else None
        with self._transaction(write=False) as conn:
            now, rolled = self._tick(conn, write=False)
            if explicit_ts is not None:
                if explicit_ts < now - CLOCK_SKEW:
                    rolled = True
                else:
                    now = float(explicit_ts)
            return self._evaluate_access(conn, device_id, now, rolled)

    def summary(
        self,
        *,
        device_id: str | None = None,
        month: str | None = None,
        start: int | None = None,
        end: int | None = None,
        source_kind: str = 'all',
    ) -> dict:
        if device_id is not None:
            device_id = device_meter.validate_device_id(device_id)
        if source_kind != 'all':
            source_kind = device_meter.validate_source_kind(source_kind)
        if month is not None and (start is not None or end is not None):
            raise VpnError('invalid_request')
        if (start is None) != (end is None):
            raise VpnError('invalid_request')

        with self._transaction(write=False) as conn:
            now, rolled = self._tick(conn, write=False)
            if month is not None:
                win_start, win_end = month_window(month)
                window_kind = 'month'
            elif start is not None:
                win_start = _validate_epoch(start)
                win_end = _validate_epoch(end)
                if win_end <= win_start:
                    raise VpnError('invalid_period')
                window_kind = 'custom'
            else:
                win_start, win_end = period_window(now, 'month')
                window_kind = 'month'

            if device_id is not None:
                device_ids = [device_id]
            else:
                rows = conn.execute(
                    '''SELECT device_id FROM device_policies
                       UNION
                       SELECT DISTINCT device_id FROM sessions
                       ORDER BY device_id'''
                ).fetchall()
                device_ids = [r[0] for r in rows]

            devices = []
            for dev in device_ids:
                policy_row = conn.execute('SELECT * FROM device_policies WHERE device_id=?', (dev,)).fetchone()
                policy = self._policy_dict(policy_row, now) if policy_row is not None else None
                grant_status, grant = self._grant_snapshot(dev, now)
                measured, guest = self._aggregate_device(conn, dev, win_start, win_end, source_kind)
                access = self._evaluate_access(conn, dev, now, rolled) if policy is not None else None

                budget = None
                if policy is not None:
                    # Budget view uses the device's own configured period window when inspecting live budget.
                    b_start, b_end = period_window(now, policy['period'])
                    if b_start == win_start and b_end == win_end and source_kind == 'all':
                        b_measured, b_guest = measured, guest
                    else:
                        b_measured, b_guest = self._evaluate_buckets_for_budget(
                            conn, dev, b_start, b_end, policy['limit_source']
                        )
                    b_bucket = b_guest if policy['limit_source'] == 'guest_lab_telemetry' else b_measured
                    used = b_bucket['tun_total_bytes'] if policy['limit_source'] == 'guest_lab_telemetry' else b_bucket['total_bytes']
                    unfinished = b_bucket['unfinished_bytes']
                    overlap = b_bucket['overlap_bytes']
                    accounted = used + unfinished + overlap
                    limit = policy['limit_bytes']
                    remaining = None if limit is None else max(0, limit - accounted)
                    budget = {
                        'period': policy['period'],
                        'period_start': b_start,
                        'period_end': b_end,
                        'limit_bytes': limit,
                        'limit_source': policy['limit_source'],
                        'used_bytes': used,
                        'unfinished_bytes': unfinished,
                        'overlap_bytes': overlap,
                        'accounted_bytes': accounted,
                        'remaining_bytes': remaining,
                        'exhausted': remaining == 0 if remaining is not None else False,
                        'conservative_deduction': (unfinished + overlap) > 0,
                    }

                devices.append({
                    'device_id': dev,
                    'policy': policy,
                    'grant': grant if grant is not None else {'state': grant_status},
                    'measured': measured,
                    'guest_telemetry': guest,
                    'budget': budget,
                    'access_allowed': access['allowed'] if access is not None else False,
                    'access_reasons': access['reasons'] if access is not None else ['no_policy'],
                    'renewal_eligible': access['renewal_eligible'] if access is not None else False,
                })

            return {
                'schema': 'device-usage/1',
                'at': int(now),
                'window': {
                    'kind': window_kind,
                    'start': win_start,
                    'end': win_end,
                    'source_kind': source_kind,
                },
                'clock_rollback': rolled,
                'attribution_method': 'explicit_device_session_only',
                'ip_or_share_attribution': False,
                'guest_telemetry_separated': True,
                'is_provider_bill': False,
                'devices': devices,
            }

    def sessions(
        self,
        *,
        device_id: str | None = None,
        state: str = 'all',
        limit: int = 50,
    ) -> list[dict]:
        if device_id is not None:
            device_id = device_meter.validate_device_id(device_id)
        if state != 'all' and state not in SESSION_STATES:
            raise VpnError('invalid_request')
        if type(limit) is not int or not 1 <= limit <= MAX_SESSIONS:
            raise VpnError('invalid_limit')
        clauses = []
        params: list = []
        if device_id is not None:
            clauses.append('device_id=?')
            params.append(device_id)
        if state != 'all':
            clauses.append('state=?')
            params.append(state)
        where = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        params.append(limit)
        with self._transaction(write=False) as conn:
            rows = conn.execute(
                f'SELECT * FROM sessions {where} ORDER BY started_at DESC, session_id DESC LIMIT ?',
                params,
            ).fetchall()
        return [
            {
                'session_id': row['session_id'],
                'device_id': row['device_id'],
                'source_kind': row['source_kind'],
                'state': row['state'],
                'started_at': row['started_at'],
                'last_sample_at': row['last_sample_at'],
                'ended_at': row['ended_at'],
                'bytes_up': row['acc_up'],
                'bytes_down': row['acc_down'],
                'total_bytes': row['acc_up'] + row['acc_down'],
                'failed_bytes': row['acc_failed'],
                'requests': row['acc_requests'],
                'errors': row['acc_errors'],
                'payload_bytes': row['payload_bytes'],
                'overhead_bytes': row['overhead_bytes'],
                'counter_resets': row['counter_resets'],
                'verified': bool(row['verified']),
                'report_code': row['report_code'],
            }
            for row in rows
        ]

    def journal(self, limit: int = 50) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= JOURNAL_MAX:
            raise VpnError('invalid_limit')
        with self._transaction(write=False) as conn:
            rows = conn.execute(
                'SELECT at, device_id, event, count FROM device_journal ORDER BY seq DESC LIMIT ?',
                (limit,),
            ).fetchall()
        return [
            {'at': row['at'], 'device_id': row['device_id'], 'event': row['event'], 'count': row['count']}
            for row in rows
        ]


# ------------------------------------------------------------------ CLI


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _read_vm_lab_file(path_value: str) -> dict:
    text = str(path_value)
    if '://' in text or text.startswith(('//', '\\\\')):
        raise VpnError('unsafe_path')
    path = Path(text)
    if '..' in path.parts or not text.lower().endswith('.json'):
        raise VpnError('unsupported_file')
    try:
        info = path.lstat()
    except OSError:
        raise VpnError('file_unreadable') from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_VM_LAB_BYTES:
        raise VpnError('unsafe_path')
    if getattr(info, 'st_file_attributes', 0) & _REPARSE:
        raise VpnError('unsafe_path')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    try:
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise VpnError('unsafe_path')
            raw = stream.read(MAX_VM_LAB_BYTES + 1)
    except OSError:
        raise VpnError('file_unreadable') from None
    if len(raw) > MAX_VM_LAB_BYTES:
        raise VpnError('invalid_size')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise VpnError('invalid_json') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"code":"invalid_arguments","ok":false}\n')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog='proxy-workbench device-usage',
        description='Per-device traffic accounting, period limits, and renewal control.',
        allow_abbrev=False,
    )
    parser.add_argument('--data', required=True, type=Path, help='Workbench data directory')
    parser.add_argument('--json', action='store_true', help='print JSON output')
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)

    p_summary = commands.add_parser('summary', help='summarize device usage and remaining budget')
    p_summary.add_argument('--device', metavar='ALIAS', help='device alias (grt_... or dev_...)')
    win_group = p_summary.add_mutually_exclusive_group()
    win_group.add_argument('--month', metavar='YYYY-MM', help='UTC calendar month')
    win_group.add_argument('--start', type=int, metavar='EPOCH', help='UTC window start (with --end)')
    p_summary.add_argument('--end', type=int, metavar='EPOCH', help='UTC window end (with --start)')
    p_summary.add_argument(
        '--source-kind',
        choices=('all', *device_meter.SOURCE_KINDS),
        default='all',
        help='filter usage source kind',
    )

    p_limit = commands.add_parser('set-limit', help='configure device period, budget, and expiry')
    p_limit.add_argument('--device', required=True, metavar='ALIAS')
    cap_group = p_limit.add_mutually_exclusive_group(required=True)
    cap_group.add_argument('--limit-bytes', type=int, metavar='INT')
    cap_group.add_argument('--unlimited', action='store_true')
    p_limit.add_argument('--period', choices=PERIODS, default='month')
    p_limit.add_argument('--limit-source', choices=LIMIT_SOURCES, default='measured')
    term_group = p_limit.add_mutually_exclusive_group()
    term_group.add_argument('--ttl', type=int, metavar='SECONDS')
    term_group.add_argument('--expires-at', type=int, metavar='EPOCH')
    p_limit.add_argument('--confirm', action='store_true')

    p_renew = commands.add_parser('renew', help='extend an active device term without clearing usage')
    p_renew.add_argument('--device', required=True, metavar='ALIAS')
    rterm_group = p_renew.add_mutually_exclusive_group()
    rterm_group.add_argument('--ttl', type=int, metavar='SECONDS')
    rterm_group.add_argument('--expires-at', type=int, metavar='EPOCH')
    p_renew.add_argument('--limit-bytes', type=int, metavar='INT')
    p_renew.add_argument('--confirm', action='store_true')

    p_revoke = commands.add_parser('revoke', help='revoke or suspend device policy')
    p_revoke.add_argument('--device', required=True, metavar='ALIAS')
    p_revoke.add_argument('--suspend', action='store_true')
    p_revoke.add_argument('--confirm', action='store_true')

    p_check = commands.add_parser('check', help='check whether a device currently has budget and term access')
    p_check.add_argument('--device', required=True, metavar='ALIAS')
    p_check.add_argument('--at', type=int, metavar='EPOCH')

    p_vm = commands.add_parser('import-vm-lab', help='import verified packaging/vm_lab console JSON report')
    p_vm.add_argument('--device', required=True, metavar='ALIAS')
    p_vm.add_argument('--session', required=True, metavar='SESSION_ID')
    p_vm.add_argument('--file', required=True, metavar='PATH')
    p_vm.add_argument('--started-at', required=True, type=int, metavar='EPOCH')
    p_vm.add_argument('--ended-at', type=int, metavar='EPOCH')
    p_vm.add_argument('--confirm', action='store_true')

    p_sessions = commands.add_parser('sessions', help='list recorded device sessions')
    p_sessions.add_argument('--device', metavar='ALIAS')
    p_sessions.add_argument('--state', choices=('all', *SESSION_STATES), default='all')
    p_sessions.add_argument('--limit', type=int, default=50)

    p_journal = commands.add_parser('journal', help='show device accounting journal')
    p_journal.add_argument('--limit', type=int, default=50)

    return parser


def render(result: dict) -> str:
    if not result.get('ok'):
        return f"{tr('Ошибка', 'Error')}: {result.get('code', 'unknown')}"
    if 'devices' in result:
        lines = [
            tr(
                f"Учёт по устройствам ({result['window']['kind']} {result['window']['start']}..{result['window']['end']})",
                f"Device usage ({result['window']['kind']} {result['window']['start']}..{result['window']['end']})",
            )
        ]
        if not result['devices']:
            lines.append(tr('Устройств пока нет.', 'No devices recorded yet.'))
        for item in result['devices']:
            m = item['measured']
            g = item['guest_telemetry']
            b = item['budget']
            rem = 'unlimited' if b is None or b['remaining_bytes'] is None else str(b['remaining_bytes'])
            lines.append(
                f"{item['device_id']}: measured={m['total_bytes']}B ({m['state']}), "
                f"guest_lab={g['tun_total_bytes']}B ({g['state']}), "
                f"remaining={rem}, allowed={item['access_allowed']}"
            )
        lines.append(
            tr(
                'Локальный замер и телеметрия гостя отделены от счёта провайдера.',
                'Local meter and guest telemetry are separate from provider billing.',
            )
        )
        return '\n'.join(lines)
    if 'allowed' in result:
        return (
            f"{result['device_id']}: allowed={result['allowed']} "
            f"remaining={result['remaining_bytes']} reasons={','.join(result['reasons']) or 'none'}"
        )
    if 'policy' in result:
        p = result['policy']
        return f"{p['device_id']}: state={p['state']} period={p['period']} limit={p['limit_bytes']} renewals={p['renewals']}"
    if 'sessions' in result:
        return '\n'.join(
            f"{s['session_id']} {s['device_id']} [{s['source_kind']}] {s['state']} {s['total_bytes']}B"
            for s in result['sessions']
        ) or tr('Сеансов нет.', 'No sessions.')
    if 'journal' in result:
        return '\n'.join(
            f"{e['at']} {e['device_id'] or '-'} {e['event']} x{e['count']}"
            for e in result['journal']
        ) or tr('Журнал пуст.', 'Journal is empty.')
    if 'session_id' in result:
        return f"{result['session_id']}: {result['device_id']} [{result['source_kind']}] tx={result['bytes_up']} rx={result['bytes_down']}"
    return json.dumps(result, ensure_ascii=False, sort_keys=True)


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == 'summary' and args.month is not None and args.end is not None:
        parser.error('mutually exclusive window options')
    if args.command == 'summary' and (args.start is None) != (args.end is None):
        parser.error('both --start and --end are required')

    exit_ok = True
    try:
        read_only = args.command in ('summary', 'check', 'sessions', 'journal')
        store = DeviceUsageStore(args.data, read_only=read_only)
        if args.command == 'summary':
            report = store.summary(
                device_id=args.device,
                month=args.month,
                start=args.start,
                end=args.end,
                source_kind=args.source_kind,
            )
            result = dict(ok=True, **report)
        elif args.command == 'set-limit':
            limit = None if args.unlimited else args.limit_bytes
            policy = store.set_policy(
                args.device,
                limit_bytes=limit,
                period=args.period,
                limit_source=args.limit_source,
                ttl=args.ttl,
                expires_at=args.expires_at,
                confirm=args.confirm,
            )
            result = dict(ok=True, policy=policy)
        elif args.command == 'renew':
            kwargs = dict(ttl=args.ttl, expires_at=args.expires_at, confirm=args.confirm)
            if args.limit_bytes is not None:
                kwargs['limit_bytes'] = args.limit_bytes
            policy = store.renew_device(args.device, **kwargs)
            result = dict(ok=True, policy=policy)
        elif args.command == 'revoke':
            policy = store.revoke_device(args.device, suspend=args.suspend, confirm=args.confirm)
            result = dict(ok=True, policy=policy)
        elif args.command == 'check':
            decision = store.check_access(args.device, at=args.at)
            exit_ok = decision['allowed']
            result = dict(ok=exit_ok, **decision)
        elif args.command == 'import-vm-lab':
            report = _read_vm_lab_file(args.file)
            recorded = store.record_vm_lab(
                args.device,
                report,
                session_id=args.session,
                started_at=args.started_at,
                ended_at=args.ended_at,
                confirm=args.confirm,
            )
            result = dict(ok=True, **recorded)
        elif args.command == 'sessions':
            rows = store.sessions(device_id=args.device, state=args.state, limit=args.limit)
            result = dict(ok=True, sessions=rows)
        else:
            rows = store.journal(limit=args.limit)
            result = dict(ok=True, journal=rows)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
        exit_ok = False

    print(json.dumps(result, ensure_ascii=False, sort_keys=True) if args.json else render(result))
    return 0 if exit_ok else 1


if __name__ == '__main__':
    utf8_output()
    raise SystemExit(main())
