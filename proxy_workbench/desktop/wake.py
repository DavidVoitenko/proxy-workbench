"""Observe platform sleep and route changes and account for sleep in jobs and schedules."""
from __future__ import annotations

import contextlib
import sqlite3
import threading
import time

PLATFORM_POLL_S = 5.0
WAKE_GAP_S = 90.0


class PlatformObserver:
    """Sleep, wake and network change, from the OS where it can tell us.

    On macOS the menu bar helper forwards the real ``NSWorkspace`` notifications
    and the real network path, because only the system knows when the lid
    closed. Linux can receive logind and NetworkManager events over the system
    bus independently of the tray. Windows registers power and IP Helper
    callbacks without a window. Underneath the native observers, a poll
    compares the wall clock with the monotonic clock: a machine that slept
    comes back with a wall clock that jumped forward and a monotonic clock that
    did not, and that difference is the slept time.  Windows counts sleep inside
    its monotonic clock, so the poll alone can miss sleep there.
    """

    def __init__(self, on_sleep, on_wake, on_network, *, gap_s=WAKE_GAP_S, poll_s=PLATFORM_POLL_S,
                 platform=None, initial_network=None):
        from .host import network_fingerprint, sys

        self.on_sleep = on_sleep
        self.on_wake = on_wake
        self.on_network = on_network
        self.gap_s = float(gap_s)
        self.poll_s = float(poll_s)
        self.platform = sys.platform if platform is None else platform
        self._stop = threading.Event()
        self._condition = threading.Condition()
        self._menu_observing = False
        self._thread = None
        self._clock_lock = threading.Lock()
        self._native_lock = threading.Lock()
        self._linux_events = None
        self._windows_events = None
        self._native_sleeping = False
        self._origin_wall = time.time()
        self._origin_mono = time.monotonic()
        self._network = network_fingerprint() if initial_network is None else tuple(initial_network)
        self.clock_gaps_supported = self.platform != 'win32'

    def start(self):
        if self._thread is None and not self._stop.is_set():
            if self.platform == 'linux':
                from .linux_events import LinuxEvents
                self._linux_events = LinuxEvents(self._platform_event)
                self._linux_events.start()
            elif self.platform == 'win32':
                from .windows_events import WindowsEvents
                self._windows_events = WindowsEvents(self._platform_event)
                self._windows_events.start()
            self._thread = threading.Thread(target=self._loop, name='desktop-platform', daemon=True)
            self._thread.start()
        return self

    def stop(self):
        with self._condition:
            self._stop.set()
            self._condition.notify_all()
        if self._linux_events is not None:
            self._linux_events.stop()
        if self._windows_events is not None:
            self._windows_events.stop()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=self.poll_s + 1.0)

    def menu_observing(self, ready):
        with self._condition:
            self._menu_observing = self.platform == 'darwin' and ready
            self._condition.notify_all()

    def _loop(self):
        while True:
            with self._condition:
                if self._stop.is_set():
                    return
                if self._condition.wait(None if self._menu_observing else self.poll_s):
                    continue
            try:
                self._poll()
            except Exception:  # a background observer may never take the work down
                pass

    def _clock_gap(self, *, native=False):
        with self._clock_lock:
            wall, mono = time.time(), time.monotonic()
            drift = (wall - self._origin_wall) - (mono - self._origin_mono)
            if not native and abs(drift) < self.gap_s:
                return None
            self._origin_wall, self._origin_mono = wall, mono
            # A backwards jump is a changed clock, not a sleep: nothing slept.
            return max(0.0, drift)

    def _poll(self):
        # Leave a pending native sleep to its matching wake. The latter
        # consumes the elapsed clock gap even when the timer runs first.
        with self._native_lock:
            gap = None if self._native_sleeping else self._clock_gap()
            if gap is not None:
                self.on_wake(slept_s=gap, source='clock')
            self._check_network()

    @staticmethod
    def _sample_routes():
        from .host import network_fingerprint
        try:
            return network_fingerprint()
        except (OSError, ValueError):
            # A failed sample must not swallow a native path interruption.
            return ()

    def _check_network(self, *, path_changed=False):
        current = self._sample_routes()
        if current != self._network:
            previous, self._network = self._network, current
            self.on_network(previous=previous, current=current, source='address')
        elif path_changed:
            self.on_network(source='path')

    def _platform_event(self, name, body):
        with self._native_lock:
            if self._stop.is_set():
                return
            if name == 'address':
                self._check_network()
                return
            if name == 'path':
                # IP Helper and CoreWLAN signal changes only, even when
                # the local address and interface have stayed the same.
                self._check_network(path_changed=True)
                return
            if name == 'network' and body.get('status') in ('satisfied', 'internet_access'):
                # The last five-second route sample can predate sign-in.
                # Publish both signals together, without a transient release.
                previous, self._network = self._network, self._sample_routes()
                self.on_network(previous=previous, current=self._network,
                                status=body['status'], source='system')
                return
            if name == 'wake':
                try:
                    # Refresh while a paired sleep still blocks admission.
                    self._check_network()
                finally:
                    self._native_sleeping = False
                    self.native_event(name, body)
                return
            if name == 'sleep':
                self._native_sleeping = True
            self.native_event(name, body)

    def native_event(self, name, body=None):
        """A report from the native observer or menu bar helper."""
        body = body or {}
        if name == 'wake':
            # Consume the clock gap here too. A later poll must not invalidate
            # a fresh confirmation for a wake already seen by the native helper.
            gap = self._clock_gap(native=True)
            self.on_wake(slept_s=float(body.get('slept_s', gap) or 0.0), source='system')
        elif name == 'sleep':
            self.on_sleep(source='system')
        elif name == 'network':
            self.on_network(status=str(body.get('status') or ''), source='system')
        return name


# -- the sleep the job layer and the scheduler have to hear about -----------

def _data_connection(layout, timeout=10.0):
    """A short-lived connection to the application's own database."""
    from proxy_workbench.base.storage import db
    connection, _ = db.open_db(str(layout.data))
    with contextlib.suppress(sqlite3.Error, AttributeError, TypeError):
        connection.execute(f'PRAGMA busy_timeout={int(timeout * 1000)}')
    return connection


def mark_jobs_suspended(layout):
    """Record every live job as sleeping before the machine goes to sleep.

    A sleeping machine sends no heartbeat, and the heartbeat timeout is minutes
    long.  Without this marker the first recovery after a resume would read the
    silence as a crash and requeue work that is still running.
    """
    from proxy_workbench.proxies.jobs import store as jobs
    marked, errors = [], []
    connection = None
    try:
        connection = _data_connection(layout)
        store = jobs.JobStore(connection)
        for job in store.jobs():
            if not job.active:
                continue
            with contextlib.suppress(jobs.JobError):
                store.mark_suspended(job.id)
                marked.append(job.id)
    except (OSError, sqlite3.Error, jobs.JobError) as exc:
        errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(sqlite3.Error):
                connection.close()
    return dict(jobs=marked, errors=errors)


def close_job_sleeps(layout):
    """Give the slept time back to every job that was marked suspended."""
    from proxy_workbench.proxies.jobs import store as jobs
    closed, errors = [], []
    connection = None
    try:
        connection = _data_connection(layout)
        store = jobs.JobStore(connection)
        for job in store.jobs():
            if not job.active:
                continue
            record = store.checkpoint(job.id, 'suspend')
            state = (record or {}).get('state') or {}
            if not state.get('suspended_at') or state.get('woke_at'):
                continue
            try:
                saved = store.mark_awake(job.id)
            except jobs.JobError as exc:
                errors.append(f'{job.id}: {exc}')
            else:
                closed.append(dict(job=job.id, slept_s=float(saved['state'].get('slept_s') or 0.0)))
    except (OSError, sqlite3.Error, jobs.JobError) as exc:
        errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(sqlite3.Error):
                connection.close()
    return dict(jobs=closed, errors=errors)


def open_schedule_engine(layout):
    """A ``Scheduler`` over the application's own schedule tables.

    The connection is returned as well, because the caller has to close it: a
    schedule engine is a view over one connection, not a global.
    """
    from proxy_workbench.proxies.jobs import schedule as scheduler
    connection = _data_connection(layout)
    return connection, scheduler.Scheduler(scheduler.SqliteScheduleStore(connection))


def wake_tick(engine):
    """Consume the wake in one tick, now, while the machine is awake.

    ``mark_wake`` is only a flag; the tick is what acts on it.  Ticking straight
    after the mark is the whole point: a schedule that missed six intervals
    while the machine slept comes back with one coalesced run instead of six
    replays, and the overdue slots are decided once rather than rediscovered on
    every later tick.  Nothing is executed here - the job layer owns that - so
    the report is the evidence, not a claim that work was started.
    """
    at = engine.mark_wake()
    report = engine.tick()
    reasons = {}
    for decision in report.decisions:
        reasons[decision.reason] = reasons.get(decision.reason, 0) + 1
    return dict(at=at, woke=bool(report.woke), schedules=len(report.decisions),
                run_requests=len(report.run_requests), reasons=reasons,
                decisions=[decision.reason for decision in report.decisions])
