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
        start, _ = _window(now, new_period)
    return used_bytes, start


class TrafficBudget:
    """One allowance across both directions, listeners and event loops.

    The owner persists used_bytes and period_start if the allowance should
    survive a new process. A zero ceiling means no transfer is permitted.
    """

    def __init__(self, limit_bytes, *, used_bytes=0, period='total', period_start=None, clock=time.time,
                 reserve_period=None):
        if any(type(n) is not int or n < 0 for n in (limit_bytes, used_bytes)):
            raise ValueError('traffic limits and usage must be non-negative integers')
        if period not in ('total', 'day', 'month'):
            raise ValueError('unknown traffic period')
        if period_start is not None and (type(period_start) not in (int, float) or not math.isfinite(period_start)):
            raise ValueError('invalid period start')
        self._clock = clock
        self._lock = threading.Lock()
        self._active = set()
        self._limit = limit_bytes
        self._used = used_bytes
        self._period = period
        self._start, self._reset = _window(clock() if period_start is None else period_start, period)

        # A listener may span several windows. Reading the clock or showing
        # status must not reserve an unused window on disk.
        self._reserve_period = reserve_period
        self._reserved_start = self._start

    def _remaining(self):
        if self._reset is not None and (now := self._clock()) >= self._reset:
            self._start, self._reset = _window(now, self._period)
            self._used = 0
        return max(0, self._limit - self._used)

    @property
    def remaining_bytes(self):
        with self._lock:
            return self._remaining()

    @property
    def exhausted(self):
        return self.remaining_bytes == 0

    def snapshot(self):
        with self._lock:
            remaining = self._remaining()
            return dict(limit_bytes=self._limit, used_bytes=self._used, remaining_bytes=remaining,
                        exhausted=not remaining, period=self._period, period_start=self._start,
                        reset_at=self._reset)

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
            size = min(len(data), budget._remaining())
            if size:
                if budget._reserve_period is not None and budget._reserved_start != budget._start:
                    # Only the first nonempty write in a new window does I/O.
                    # If this raises, no bytes leave and the next write retries.
                    budget._reserve_period(budget._start)
                    budget._reserved_start = budget._start
                writer.write(data if size == len(data) else data[:size])
                budget._used += size
            if budget._used < budget._limit:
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
