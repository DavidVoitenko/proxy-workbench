"""One latest state frame shared by the GUI's authenticated SSE connections."""
import hashlib
import json
import select
import sqlite3
import threading
import time


# Browsers have a small HTTP/1 connection pool per origin. Reserve room for
# ordinary controls, downloads and fallback polling even with many tabs open.
MAX_STREAMS = 4
ACTIVE_INTERVAL = 0.25
IDLE_INTERVAL = 1.0
REFRESH_INTERVAL = 15.0
HEARTBEAT = 10.0


def encode_state(state):
    payload = json.dumps(state, ensure_ascii=False).encode()
    return hashlib.sha1(payload).hexdigest()[:24], payload


def _stamp(path):
    try:
        info = path.stat()
        return info.st_mtime_ns, info.st_size, info.st_ino
    except OSError:
        return None


def _activity(app):
    """Cheap hints only. Recheck periodically for time-based transitions."""
    running = app.running()
    files = tuple(_stamp(app.data / name) for name in (
        'gui-progress.json', 'gui-job.json', 'gui-run.log', 'sources-report.json',
        'exports/current.json', 'exports/diagnostic.json', 'gui-annotations.json',
        'gui-views.json', 'gui-history.json'))
    runner = getattr(app, 'gateway', None)
    gateway = None
    if runner is not None:
        pool = runner.server.gateway.pool
        with pool.lock:
            gateway = (runner.port, pool.stats.copy(), len(pool.active), pool.generation)
    return (running, app.job.get('stopping'), files, gateway), running or bool(gateway and gateway[2])


class LiveState:
    """A subscriber samples for everyone. No worker or queue survives the last one."""

    def __init__(self):
        self._changed = threading.Condition()
        self._readers = 0
        self._closed = False
        self._sampling = False
        self._next_check = self._refresh_at = 0
        self._stamp = self._latest = None

    def wake(self):
        with self._changed:
            self._next_check = self._refresh_at = 0
            self._changed.notify_all()

    def close(self):
        with self._changed:
            self._closed = True
            self._changed.notify_all()

    def _next(self, app, previous):
        with self._changed:
            if self._closed:
                return None
            now = time.monotonic()
            if self._latest and self._latest[0] != previous:
                if previous is not None or (not self._sampling and now < self._next_check):
                    return self._latest
            if self._sampling or now < self._next_check:
                wait = IDLE_INTERVAL if self._sampling else self._next_check - now
                self._changed.wait(timeout=min(wait, IDLE_INTERVAL))
                return previous, None
            self._sampling = True
            self._next_check = now + IDLE_INTERVAL

        # No stream lock while taking the application mutex or gateway lock.
        # A slow writer never holds up a different tab or builds up a backlog.
        try:
            stamp, active = _activity(app)
            if stamp != self._stamp or now >= self._refresh_at:
                tag, payload = encode_state(app.state())
                with self._changed:
                    if not self._latest or self._latest[0] != tag:
                        frame = b'event: state\nid: ' + tag.encode() + b'\ndata: ' + payload + b'\n\n'
                        self._latest = tag, frame
                    self._stamp = stamp
                    self._refresh_at = now + REFRESH_INTERVAL
            if active:
                with self._changed:
                    self._next_check = min(self._next_check, now + ACTIVE_INTERVAL)
        finally:
            with self._changed:
                self._sampling = False
                self._changed.notify_all()
                latest = self._latest
        return latest if latest and latest[0] != previous else (previous, None)

    def serve(self, handler):
        with self._changed:
            admitted = not self._closed and self._readers < MAX_STREAMS
            if admitted:
                self._readers += 1
                # Check for changes before replaying a cached frame on reconnect.
                self._next_check = 0
        if not admitted:
            return handler.respond(503, dict(code='stream_unavailable'))
        try:
            handler.close_connection = True
            handler.connection.settimeout(5)
            handler.send_response(200)
            handler.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            handler.send_header('Cache-Control', 'no-store')
            handler.send_header('Connection', 'close')
            handler.end_headers()
            previous = None
            heartbeat = time.monotonic() + HEARTBEAT
            # This GET has no request body. Readability means the peer closed
            # or tried to pipeline another request into the dedicated stream.
            while not select.select([handler.connection], [], [], 0)[0]:
                event = self._next(handler.app, previous)
                if event is None:
                    return
                previous, frame = event
                if frame is None and time.monotonic() < heartbeat:
                    continue
                handler.wfile.write(frame or b': keepalive\n\n')
                handler.wfile.flush()
                heartbeat = time.monotonic() + HEARTBEAT
        except (OSError, ValueError, sqlite3.Error, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            # A closed tab is normal. Once headers went out, never append
            # an HTTP error or raw exception to an event stream.
            return
        finally:
            with self._changed:
                self._readers -= 1
                if not self._readers:
                    self._latest = self._stamp = None
                    self._next_check = self._refresh_at = 0
