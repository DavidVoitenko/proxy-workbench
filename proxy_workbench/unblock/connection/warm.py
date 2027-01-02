"""Reusable loopback connections, event-driven waits, and a pre-warmed idle core.

Nothing in this module opens routes, listeners, or network traffic. A warm core
runs with `rules: ['MATCH,REJECT']`, `mixed-port: 0`, `tun: false`, and
`dns: false`, so it stays completely inert until a session or scan claims it.
"""
from __future__ import annotations

from collections import deque
from contextlib import ExitStack, suppress
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import threading
import time


#: Toggle for loopback HTTP keep-alive pooling (kept switchable for benchmarks).
REUSE_LOOPBACK = True

_MAX_IDLE = 16


class StopSignal:
    """Thread-safe event that wakes subscribed waiters immediately on `set()`."""

    def __init__(self):
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._callbacks = []

    def set(self):
        with self._lock:
            self._event.set()
            callbacks = tuple(self._callbacks)
        for callback in callbacks:
            with suppress(Exception):
                callback()

    def clear(self):
        self._event.clear()

    def is_set(self):
        return self._event.is_set()

    def wait(self, timeout=None):
        return self._event.wait(timeout)

    def subscribe(self, callback):
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)
            already = self._event.is_set()
        if already:
            with suppress(Exception):
                callback()

    def unsubscribe(self, callback):
        with self._lock:
            with suppress(ValueError):
                self._callbacks.remove(callback)


class FutureWaiter:
    """Wait for the first completed future or a stop signal without busy polling."""

    def __init__(self, stop_event=None):
        self._condition = threading.Condition()
        self._stop_event = stop_event
        self._subscribed = False
        if stop_event is not None and hasattr(stop_event, 'subscribe'):
            stop_event.subscribe(self._wake)
            self._subscribed = True

    def _wake(self, *_):
        with self._condition:
            self._condition.notify_all()

    def track(self, future):
        future.add_done_callback(self._wake)
        return future

    def wait(self, waiting, stopped, poll_fallback=0.1):
        """Return `(done, pending)` immediately when any future finishes or `stopped()` turns true."""
        with self._condition:
            while waiting and not stopped():
                done = {future for future in waiting if future.done()}
                if done:
                    return done, waiting - done
                if self._stop_event is not None and self._stop_event.is_set():
                    break
                self._condition.wait(poll_fallback)
            done = {future for future in waiting if future.done()}
            return done, waiting - done

    def close(self):
        if self._subscribed and self._stop_event is not None:
            self._stop_event.unsubscribe(self._wake)
            self._subscribed = False


class LoopbackPool:
    """Bounded pool of keep-alive HTTP connections to one local controller port."""

    def __init__(self, host, port, secret, *, max_idle=_MAX_IDLE):
        self._host = host
        self._port = port
        self._secret = secret
        self._max_idle = max(1, max_idle)
        self._lock = threading.Lock()
        self._idle = deque()
        self._closed = False

    def _borrow(self, timeout):
        with self._lock:
            if self._closed:
                return None, False
            while self._idle:
                conn = self._idle.pop()
                conn.timeout = timeout
                if conn.sock is not None:
                    with suppress(OSError):
                        conn.sock.settimeout(timeout)
                    return conn, True
                with suppress(OSError):
                    conn.close()
        return HTTPConnection(self._host, self._port, timeout=timeout), False

    def _release(self, conn):
        evicted = None
        with self._lock:
            if self._closed or conn.sock is None:
                evicted = conn
            else:
                if len(self._idle) >= self._max_idle:
                    evicted = self._idle.popleft()
                self._idle.append(conn)
        if evicted is not None:
            with suppress(OSError):
                evicted.close()

    def _request_once(self, conn, method, path, body, timeout):
        headers = {
            'Authorization': 'Bearer ' + self._secret,
            'Connection': 'keep-alive',
        }
        if body is not None:
            headers['Content-Type'] = 'application/json'
        conn.timeout = timeout
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
        conn.request(method, path, body, headers)
        return conn.getresponse()

    def call(self, method, path, body, timeout, *, max_body):
        """Send one controller request and return `(status, raw_bytes)`.

        Retries once on a fresh connection when a pooled idle socket was closed
        by the controller before a response status arrived. Silence is no closed
        socket: asked again, a hanging core would hold everybody twice as long.
        """
        conn, reused = self._borrow(timeout)
        if conn is None:
            conn, reused = HTTPConnection(self._host, self._port, timeout=timeout), False
        for attempt in range(2):
            reusable = False
            try:
                answer = self._request_once(conn, method, path, body, timeout)
            except (OSError, HTTPException) as exc:
                with suppress(OSError):
                    conn.close()
                if reused and attempt == 0 and not isinstance(exc, TimeoutError):
                    conn, reused = HTTPConnection(self._host, self._port, timeout=timeout), False
                    continue
                raise
            try:
                raw = answer.read(max_body + 1)
                if answer.length and len(raw) <= max_body:
                    raise HTTPException('incomplete response')
                reusable = not answer.will_close and len(raw) <= max_body and conn.sock is not None
                return answer.status, raw
            finally:
                if reusable:
                    self._release(conn)
                else:
                    with suppress(OSError):
                        conn.close()
        raise HTTPException('request failed')

    def close(self):
        with self._lock:
            self._closed = True
            items = list(self._idle)
            self._idle.clear()
        for conn in items:
            with suppress(OSError):
                conn.close()


def _default_cores(data):
    from .controller import Cores
    return Cores(data)


def _default_core(cores):
    from .controller import Core
    return Core(cores)


class WarmCore:
    """Keeps one verified idle core ready before the person presses Connect."""

    def __init__(self, data, *, enabled=True, cores_factory=None, core_factory=None):
        self.data = Path(data)
        self.enabled = bool(enabled)
        self._cores_factory = cores_factory or _default_cores
        self._core_factory = core_factory or _default_core
        self._custom = cores_factory is not None or core_factory is not None
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._ready.set()
        self._warming = False
        self._closed = False
        self._thread = None
        self._core = None
        self._stack = None
        self._stamp = None
        self.hits = 0
        self.misses = 0

    def _disk_stamp(self):
        folder = self.data / 'vpn-core'
        try:
            with os.scandir(folder) as entries:
                rows = sorted(
                    (entry.name, info.st_mtime_ns, info.st_size, info.st_ino)
                    for entry in entries
                    if not entry.name.startswith('.') and (info := entry.stat(follow_symlinks=False))
                )
        except OSError:
            return None
        return tuple(rows) if rows else None

    def _can_warm(self):
        if not self.enabled or self._closed:
            return False
        if self._custom:
            return True
        return self._disk_stamp() is not None

    def schedule(self):
        """Start pre-warming one idle core in a daemon thread if none is ready or pending."""
        if not self._can_warm():
            return False
        with self._lock:
            if self._closed or self._warming or self._core is not None:
                return False
            self._warming = True
            self._ready.clear()
            thread = threading.Thread(target=self._build, name='unblock-warm-core', daemon=True)
            self._thread = thread
        try:
            thread.start()
        except RuntimeError:
            with self._lock:
                self._warming = False
                self._thread = None
                self._ready.set()
            return False
        return True

    ensure = schedule

    def _build(self):
        stack = ExitStack()
        core = None
        stamp = None if self._custom else self._disk_stamp()
        keep = False
        try:
            if not self._closed and (self._custom or stamp is not None):
                cores = stack.enter_context(self._cores_factory(self.data))
                if not self._closed:
                    core = self._core_factory(cores)
                    with self._lock:
                        if not self._closed and core.alive():
                            self._core = core
                            self._stack = stack
                            self._stamp = stamp
                            keep = True
        except Exception:
            keep = False
        finally:
            if not keep:
                self._discard(core, stack)
            with self._lock:
                self._warming = False
                if self._thread is threading.current_thread():
                    self._thread = None
                self._ready.set()

    @staticmethod
    def _discard(core, stack):
        if core is not None:
            with suppress(Exception):
                core.close()
        if stack is not None:
            with suppress(Exception):
                stack.close()

    def ready(self):
        with self._lock:
            return self._core is not None and not self._closed

    def claim(self, *, wait=True, timeout=5.0, refill=False):
        """Return the warmed idle core and transfer ownership of its verified copy, or None."""
        if not self.enabled or self._closed:
            with self._lock:
                self.misses += 1
            return None
        if wait:
            with self._lock:
                warming = self._warming
            if warming:
                self._ready.wait(max(0.0, timeout))
        with self._lock:
            core, stack, stamp = self._core, self._stack, self._stamp
            self._core = self._stack = self._stamp = None
            if core is None or self._closed:
                self.misses += 1
                bad_core, bad_stack = core, stack
                core = None
            else:
                bad_core = bad_stack = None
        if core is None:
            self._discard(bad_core, bad_stack)
            return None
        valid = True
        with suppress(Exception):
            valid = bool(core.alive())
        if valid and not self._custom and stamp != self._disk_stamp():
            valid = False
        if not valid:
            self._discard(core, stack)
            with self._lock:
                self.misses += 1
            return None
        if hasattr(core, '_stack'):
            core._stack.callback(stack.close)
        else:
            # Test fakes without an ExitStack keep cleanup hooked to close().
            original_close = core.close

            def close_all():
                try:
                    return original_close()
                finally:
                    with suppress(Exception):
                        stack.close()

            core.close = close_all
        with self._lock:
            self.hits += 1
        if refill:
            self.schedule()
        return core

    def close(self):
        with self._lock:
            self._closed = True
            core, stack = self._core, self._stack
            self._core = self._stack = self._stamp = None
            thread = self._thread
            self._ready.set()
        self._discard(core, stack)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        with self._lock:
            left_core, left_stack = self._core, self._stack
            self._core = self._stack = self._stamp = None
        self._discard(left_core, left_stack)
