"""Durable calendar dispatch shared by desktop and headless workers.

The job runner owns the timer. Desktop wake events call the same runtime; OS
locks serialize calendar decisions with execution and preserve spent budgets.
"""
from __future__ import annotations

import contextlib
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import threading

from proxy_workbench.base.storage import db
from . import schedule as scheduler
from proxy_workbench.base.maintenance import exclusive_lock


class ScheduleRuntime:
    def __init__(self, data, *, db_path=None):
        self.data = Path(data).resolve()
        self.db_path = Path(db_path).resolve() if db_path else self.data / db.DB_FILENAME
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._archive_retry_at = 0
        self._retention_retry_at = 0
        # Set by the desktop interface of this process while its eco switch
        # is on.  Headless runners never set it, and it is not persisted.
        self.eco = False

    def tick(self, *, woke=False):
        """Submit due and manually requested runs, preserving wake while busy."""
        if woke:
            self._wake.set()
        if not self._lock.acquire(blocking=False):
            return {'busy': True, 'submitted': []}
        try:
            with contextlib.ExitStack() as stack:
                try:
                    stack.enter_context(exclusive_lock(self.data / 'schedule-runtime.lock'))
                    stack.enter_context(exclusive_lock(self.data / 'workbench.lock'))
                except RuntimeError:
                    return {'busy': True, 'submitted': []}
                woke = self._wake.is_set()
                self._wake.clear()
                try:
                    return self._tick(woke=woke)
                except Exception:
                    if woke:
                        self._wake.set()
                    raise
        finally:
            self._lock.release()

    def _tick(self, *, woke=False):
        # Fresh state observes edits made by another interface or process.
        # Connections never cross threads; requested rows survive a restart.
        from .runner import submit_schedule
        eco = self.eco is True
        connection, _ = db.open_db(self.db_path)
        try:
            # Use one power reading for the calendar and for dispatch of
            # outstanding requests, including those from an interrupted host.
            signal = scheduler.read_system_signal() if eco else None
            engine = scheduler.Scheduler(scheduler.SqliteScheduleStore(connection), eco=eco,
                                         power_reader=(lambda: signal) if eco else None)
            if woke:
                engine.mark_wake()
            report = engine.tick()
            requested = connection.execute(
                "SELECT id, schedule_id, started_at, counters_json FROM schedule_run "
                "WHERE state='requested' ORDER BY started_at, id LIMIT 64").fetchall()
            submitted, failed, skipped = [], [], []
            advice = None
            for run_id, schedule_id, started_at, encoded in requested:
                spec = engine.get(schedule_id)
                if spec is None:
                    connection.execute("UPDATE schedule_run SET state='cancelled', finished_at=? "
                                       "WHERE id=? AND state='requested'", (report.at, run_id))
                    connection.commit()
                    skipped.append(run_id)
                    continue
                # Requests left by an interrupted host obey the same
                # catch-up policy as the calendar. An old slot cannot run
                # after a newer slot has already replaced it; eco mode never
                # replays a backlog either.
                if woke or eco or not spec.catch_up:
                    # Runs dated after now come from a computer clock that was ahead.
                    newer = connection.execute(
                        'SELECT id FROM schedule_run WHERE schedule_id=? AND started_at>? AND started_at<=? LIMIT 1',
                        (schedule_id, started_at, report.at)).fetchone()
                    if newer:
                        connection.execute("UPDATE schedule_run SET state='skipped', finished_at=?, reason=? "
                                           "WHERE id=? AND state='requested'",
                                           (report.at, scheduler.REASON_COALESCED, run_id))
                        connection.commit()
                        skipped.append(run_id)
                        continue
                if engine.blocked_by(schedule_id, at=report.at) is not None:
                    continue
                try:
                    payload = json.loads(encoded or '{}')
                    run = scheduler.RunRequest(
                        schedule_id=schedule_id, run_id=run_id,
                        reason=str(payload.get('reason') or scheduler.REASON_DUE),
                        scheduled_for=float(payload.get('scheduled_for', started_at)),
                        requested_at=float(payload.get('requested_at', started_at)),
                        missed=int(payload.get('missed') or 0), coalesced=bool(payload.get('coalesced')),
                        pool_id=payload.get('pool_id') or spec.pool_id,
                        stages=tuple(payload.get('stages') or scheduler.WORKBENCH_CLASSES),
                        budgets=scheduler.Budgets.from_dict(payload.get('budgets')),
                        action=payload.get('action') or spec.effective_action,
                        collection_id=payload.get('collection_id') or spec.collection_id)
                    if eco and run.reason != scheduler.REASON_MANUAL:
                        if signal.battery_supported and signal.on_battery is True:
                            continue
                        if run.action in ('check', 'recheck'):
                            from .eco import check_limits, recommendation
                            if advice is None:
                                advice = recommendation(signal=signal)
                            # A waiting request may predate a tighter owner limit.
                            workers = min(run.budgets.concurrency or 128, spec.budgets.concurrency or 128)
                            limits = check_limits(workers, 100, advice)
                            run = replace(run, budgets=replace(run.budgets, concurrency=limits['workers']),
                                          launch_rate=limits['rate'])
                    job = submit_schedule(self.data, run, db_path=self.db_path)
                    payload['job_id'] = job.id
                    connection.execute("UPDATE schedule_run SET state=?, counters_json=? "
                                       "WHERE id=? AND state='requested'",
                                       (job.state, json.dumps(payload, sort_keys=True), run_id))
                    connection.commit()
                    submitted.append(job.id)
                except Exception as exc:
                    code = getattr(exc, 'code', '') or 'E_STATE_SCHEDULE_FAILED'
                    if code == 'E_CONFLICT_BUSY' or isinstance(exc, sqlite3.OperationalError):
                        continue
                    connection.execute("UPDATE schedule_run SET state='failed', finished_at=?, reason=? "
                                       "WHERE id=? AND state='requested'", (report.at, code, run_id))
                    connection.commit()
                    failed.append(dict(run_id=run_id, code=code))
            result = dict(at=report.at, woke=bool(report.woke), eco=eco, schedules=len(report.decisions),
                          run_requests=len(report.run_requests), submitted=submitted,
                          failed=failed, skipped=skipped)
            # Run maintenance last, under the two locks already held by
            # tick(). Never delay a requested scan or act on a custom DB.
            idle = (not requested and not report.run_requests and self.db_path == self.data / db.DB_FILENAME
                    and not (eco and signal.battery_supported and signal.on_battery is True))
            if (idle and db._table_exists(connection, 'page_watch')
                    and connection.execute('SELECT 1 FROM page_watch WHERE due<=? LIMIT 1', (report.at,)).fetchone()):
                result['page_due'] = True
            if (idle and report.at >= self._archive_retry_at
                    and connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                           "AND name='orphan_weekly_journal'").fetchone()):
                try:
                    from ..history import orphan_weekly
                    archive = orphan_weekly.scheduled(self.data, connection, report.at)
                    if archive is not None:
                        result['weekly_archive'] = dict(moved=archive['moved'], deleted=0,
                                                        action=archive['history'][0]['action'])
                except Exception:
                    # A failed review rolls back independently. Keep the
                    # calendar available without retrying a broken file every second.
                    self._archive_retry_at = report.at + 3600
                    result['weekly_archive'] = dict(action='unavailable', moved=0, deleted=0)
            if (idle and report.at >= self._retention_retry_at
                    and connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                           "AND name='orphan_history_journal'").fetchone()):
                try:
                    from ..history import orphan_retention
                    review = orphan_retention.scheduled(self.data, connection, report.at)
                    if review is not None:
                        result['history_retention'] = dict(action=review['history'][0]['action'],
                            moved=review['moved'], deleted=0, reclaimed_bytes=review.get('reclaimed_bytes', 0))
                except Exception:
                    self._retention_retry_at = report.at + 3600
                    result['history_retention'] = dict(action='unavailable', moved=0, deleted=0)
            return result
        finally:
            connection.close()

_RUNTIMES = {}
_RUNTIME_LOCK = threading.Lock()


def runtime_for(data, *, db_path=None):
    data = Path(data).resolve()
    database = Path(db_path).resolve() if db_path else data / db.DB_FILENAME
    with _RUNTIME_LOCK:
        key = str(database)
        if key not in _RUNTIMES:
            _RUNTIMES[key] = ScheduleRuntime(data, db_path=database)
        return _RUNTIMES[key]
