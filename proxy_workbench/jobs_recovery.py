"""Job checkpoints, worker heartbeats, sleep accounting and crash recovery."""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Mapping

from .jobs_contract import (
    CODE_INTERRUPTED, CODE_OK, DEFAULT_HEARTBEAT_TIMEOUT_S, RESERVED_CHECKPOINTS,
    Job, JobNotFound, Recovery, StateConflict, Validation,
    _CHECKPOINT_COLUMNS, _JOB_COLUMNS, _text,
)

_CHECKPOINT_NAME_RE = re.compile(r'[A-Za-z0-9_.\-]{1,64}\Z')


class JobRecoveryMixin:
    """Use the store's transactions and state transitions for recovery."""

    def _get_checkpoint(self, conn: sqlite3.Connection, job_id: str, name: str) -> dict | None:
        row = conn.execute(
            f'SELECT {", ".join(_CHECKPOINT_COLUMNS)} FROM checkpoint WHERE job_id=? AND name=?',
            (job_id, name)).fetchone()
        if row is None:
            return None
        values = dict(zip(_CHECKPOINT_COLUMNS, row))
        return {'name': values['name'], 'at': values['at'], 'state': json.loads(values['state_json'] or '{}')}

    def _last_checkpoint(self, conn: sqlite3.Connection, job_id: str) -> dict | None:
        row = conn.execute('SELECT name, at FROM checkpoint WHERE job_id=? ORDER BY at DESC, name LIMIT 1',
                           (job_id,)).fetchone()
        return None if row is None else {'name': row[0], 'at': row[1]}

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
