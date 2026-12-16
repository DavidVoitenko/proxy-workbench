"""A shared byte ceiling for gateway relays, independent of upstream selection."""
import asyncio
from datetime import datetime, timedelta, timezone
import math
import threading
import time


class TrafficLimit(Exception):
    """Local policy stopped the relay. The upstream did not fail."""


def _window(stamp, period):
    if period == 'total':
        return None, None
    start = datetime.fromtimestamp(stamp, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == 'month':
        start = start.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1)
    else:
        end = start + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def usage_after_edit(used_bytes, period, period_start, new_period, now):
    """Expire the previous window before moving its balance to the new one."""
    start, end = _window(now if period_start is None else period_start, period)
    if end is not None and now >= end:
        used_bytes = 0
        start, _ = _window(now, new_period)
    elif period != new_period:
        # A clock rollback must not move this charge into an earlier
        # calendar window that will expire as soon as the clock recovers.
        anchor = now if start is None else max(start, now)
        start, _ = _window(anchor, new_period)
    return used_bytes, start


class TrafficBudget:
    """One allowance across both directions, listeners and event loops.

    The owner persists the checkpoint if the allowance should survive a new
    process. A zero ceiling means no transfer is permitted.
    """

    def __init__(self, limit_bytes, *, used_bytes=0, period='total', period_start=None, clock=time.time,
                 reserve_period=None, spent_until=0, reserve_window=None, total_budget=None):
        if any(type(n) is not int or n < 0 for n in (limit_bytes, used_bytes)):
            raise ValueError('traffic limits and usage must be non-negative integers')
        if period not in ('total', 'day', 'month'):
            raise ValueError('unknown traffic period')
        if period_start is not None and (type(period_start) not in (int, float) or not math.isfinite(period_start)):
            raise ValueError('invalid period start')
        if type(spent_until) is not int or spent_until < 0 or spent_until % 86400:
            raise ValueError('invalid spent boundary')
        if reserve_period is not None and reserve_window is not None:
            raise ValueError('ambiguous reservation callback')
        self._clock = clock
        self._lock = threading.Lock()
        self._active = set()
        self._session = None
        self._limit = limit_bytes
        self._used = used_bytes
        # A dedicated personal listener may be subject to both its own
        # lifetime ceiling and a provider window. Take the initial counters
        # once and charge both under the same lock, after the same write.
        self._total = total_budget.snapshot() if total_budget is not None else None
        if self._total is not None and self._total['period'] != 'total':
            raise ValueError('expected a total budget')
        self._period = period
        self._start, self._reset = _window(clock() if period_start is None else period_start, period)

        # A listener may span several windows. Reading the clock or showing
        # status must not reserve an unused window on disk.
        self._reserve_period = reserve_period
        self._reserve_window = reserve_window
        self._reserved_start = self._start
        self._last_spent_end = spent_until

    def _calendar_time(self):
        now = self._clock()
        if type(now) not in (int, float) or not math.isfinite(now):
            raise TrafficLimit
        return now

    def _window_usage(self):
        # A status poll can observe midnight just before a clock correction.
        # Only a successful write replaces the previous accounting window.
        if self._reset is not None or self._last_spent_end:
            now = self._calendar_time()
            # A correction into an already spent window cannot borrow the
            # newer balance. Skipped windows never held a charge.
            if self._last_spent_end and now < self._last_spent_end:
                return self._start, self._reset, self._used, True
            if self._reset is not None and now >= self._reset:
                start, reset = _window(now, self._period)
                return start, reset, 0, False
        return self._start, self._reset, self._used, False

    def pin_session_limit(self, limit_bytes):
        """Set a single non-renewing ceiling before the listener starts."""
        if type(limit_bytes) is not int or limit_bytes < 0:
            raise ValueError('invalid session limit')
        with self._lock:
            if self._session is not None or self._active:
                raise ValueError('session limit already active')
            self._session = dict(limit_bytes=limit_bytes, used_bytes=0, remaining_bytes=limit_bytes,
                                 exhausted=not limit_bytes, period='total', period_start=None, reset_at=None)

    def session_snapshot(self):
        with self._lock:
            return self._session.copy() if self._session is not None else None

    def _available(self, used):
        remaining = max(0, self._limit - used)
        if self._total is not None:
            remaining = min(remaining, self._total['remaining_bytes'])
        if self._session is not None:
            remaining = min(remaining, self._session['remaining_bytes'])
        return remaining

    def _remaining(self):
        _, _, used, blocked = self._window_usage()
        return 0 if blocked else self._available(used)

    def _boundary(self, start):
        if start != self._start and self._used:
            return self._reset
        return self._last_spent_end

    def checkpoint(self, *, opening=False):
        """Pin the initial reservation, or settle only bytes actually forwarded."""
        with self._lock:
            if opening:
                start, reset, used, blocked = self._window_usage()
                if blocked or not self._available(used):
                    raise TrafficLimit
                self._last_spent_end = self._boundary(start)
                self._start, self._reset, self._used = start, reset, used
                self._reserved_start = start
            return dict(used_bytes=self._used, period_start=self._start, spent_until=self._last_spent_end)

    def _reserve_for_write(self, start, reset):
        if self._reserved_start == start or (self._reserve_period is None and self._reserve_window is None):
            return
        # A failed write may have left a newer hold on disk. Never replace
        # it with an older one after a clock correction.
        if start < self._reserved_start:
            raise TrafficLimit
        saved = (self._reserve_window(start, self._boundary(start)) if self._reserve_window is not None
                 else self._reserve_period(start))
        if saved is False:
            raise TrafficLimit
        self._reserved_start = start
        # Saving can block across a UTC boundary. Never send against a
        # reservation for a different window. The next write can retry.
        if not start <= self._calendar_time() < reset:
            raise TrafficLimit

    @property
    def remaining_bytes(self):
        with self._lock:
            return self._remaining()

    @property
    def exhausted(self):
        return self.remaining_bytes == 0

    def total_snapshot(self):
        with self._lock:
            return self._total.copy() if self._total is not None else None

    def snapshot(self, *, period_only=False):
        with self._lock:
            start, reset, used, blocked = self._window_usage()
            remaining = 0 if blocked else max(0, self._limit - used)
            result = dict(limit_bytes=self._limit, used_bytes=used, remaining_bytes=remaining,
                          exhausted=not remaining, period=self._period, period_start=start, reset_at=reset)
            if not period_only:
                for ceiling in (self._total, self._session):
                    if ceiling is not None and ceiling['remaining_bytes'] < result['remaining_bytes']:
                        result = ceiling.copy()
            return result

    def attach(self):
        """Register a handshake or relay until its finally block detaches it."""
        transfer = _Transfer(self)
        with self._lock:
            if self._remaining():
                self._active.add(transfer)
            else:
                transfer.stopped = True
        return transfer


class _Transfer:
    def __init__(self, budget):
        self.budget = budget
        self.task = asyncio.current_task()
        self.loop = asyncio.get_running_loop()
        self.stopped = False

    def close(self):
        with self.budget._lock:
            self.budget._active.discard(self)
            self.stopped = True
            self.task = None

    def _stop(self):
        # A queued callback must never cancel a task that has already
        # released this transfer and moved on to cleanup or another job.
        if self.task is not None:
            self.task.cancel()

    def write(self, writer, data):
        budget = self.budget
        with budget._lock:
            if self.stopped:
                raise TrafficLimit
            # StreamWriter.write is synchronous. Keep admission, the write
            # and its charge atomic, without holding the lock across drain().
            # A memoryview's length can count multi-byte elements or rows.
            # Slice the same byte view we measured, including after a save.
            if type(data) is not bytes:
                data = memoryview(data).cast('B')
            start, reset, used, blocked = budget._window_usage()
            if blocked:
                raise TrafficLimit
            available = budget._available(used)
            size = min(len(data), available)
            if size:
                budget._reserve_for_write(start, reset)
                writer.write(data if size == len(data) else data[:size])
                budget._last_spent_end = budget._boundary(start)
                budget._start, budget._reset, budget._used = start, reset, used + size
                for ceiling in (budget._total, budget._session):
                    if ceiling is not None:
                        ceiling['used_bytes'] += size
                        ceiling['remaining_bytes'] -= size
                        ceiling['exhausted'] = not ceiling['remaining_bytes']
            if size < available:
                return size
            stopped, budget._active = budget._active, set()
            for transfer in stopped:
                transfer.stopped = True
        # Wake idle tunnels and pending connection attempts as well. A
        # listener can run on a different thread with its own event loop.
        for transfer in stopped:
            try:
                transfer.loop.call_soon_threadsafe(transfer._stop)
            except RuntimeError:
                if not transfer.loop.is_closed():
                    raise
        return size
