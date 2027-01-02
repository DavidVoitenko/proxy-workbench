"""One rolling request window and a finite body allowance per monitor or local agent."""
from contextlib import closing, contextmanager, suppress
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import threading
import time

from proxy_workbench.base.local_files import local_path

_BODY_CAP = 256 * 1024


class BudgetUnavailable(Exception):
    """No request or body read may proceed without a committed reservation."""


def _limits(per_minute, max_bytes):
    rate = 30 if per_minute is None else per_minute
    size = 8_000_000 if max_bytes is None else max_bytes
    if type(rate) is not int or not 1 <= rate <= 600 or type(size) is not int or not 1 <= size <= 500_000_000:
        raise ValueError('invalid monitor limits')
    return rate, size


def _path(value):
    path = Path(value)
    if not path.is_absolute() or ':' in path.name:
        raise ValueError
    return local_path(value)


def _connect(path):
    # Never re-create a missing database on a read, even after a restart.
    return sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=.5, isolation_level=None)


def initialize(path, per_minute=None, max_bytes=None):
    rate, size = _limits(per_minute, max_bytes)
    created = False
    try:
        path = _path(path)
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        created = True
        with closing(_connect(path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE mcp_budget_v1 (id INTEGER PRIMARY KEY CHECK(id=1), '
                       'per_minute INTEGER NOT NULL, max_bytes INTEGER NOT NULL, '
                       'remaining INTEGER NOT NULL, requests TEXT NOT NULL)')
            db.execute('INSERT INTO mcp_budget_v1 VALUES (1,?,?,?,?)', (rate, size, size, '[]'))
    except (OSError, sqlite3.Error, ValueError):
        if created:
            with suppress(OSError):
                path.unlink()
        raise ValueError('budget creation requires a new absolute file in a private local directory') from None


def _load(db):
    row = db.execute('SELECT per_minute, max_bytes, remaining, requests FROM mcp_budget_v1 '
                     'WHERE id=1 AND length(requests) <= 32768').fetchone()
    if row is None:
        raise ValueError
    rate, size, remaining, window = row
    if type(rate) is not int or type(size) is not int or type(remaining) is not int or not 0 <= remaining <= size:
        raise ValueError
    _limits(rate, size)
    requests = json.loads(window)
    if (type(requests) is not list or len(requests) > rate
            or any(type(t) not in (int, float) or not 0 <= t < 2**53 for t in requests)
            or requests != sorted(requests)):
        raise ValueError
    return rate, size, remaining, requests


class Budget:
    """Serialize accounting independently of network reads, with SQLite across processes."""

    def __init__(self, path=None, per_minute=None, max_bytes=None, now=None):
        self._lock = threading.Lock()
        self.rate, self.remaining = _limits(per_minute, max_bytes)
        self.maximum = self.remaining
        self.requests = []
        self.now = now or (time.monotonic if path is None else time.time)
        self.path = None
        if path is None:
            return
        if per_minute is not None or max_bytes is not None:
            raise ValueError('set --per-minute and --max-bytes only when creating the budget')
        try:
            self.path = _path(path)
            self.original = self.path.lstat()
            with self._locked():
                pass
        except (BudgetUnavailable, OSError, ValueError):
            raise ValueError('cannot open local monitor budget') from None

    @contextmanager
    def _locked(self):
        with self._lock, self._transaction():
            yield

    @contextmanager
    def _transaction(self):
        if self.path is None:
            yield
            return
        try:
            info = _path(self.path).lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or not os.path.samestat(info, self.original)):
                raise ValueError
            with closing(_connect(self.path)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                self.rate, size, remaining, before = _load(db)
                self.maximum = size
                self.remaining, self.requests = remaining, before
                yield
                if self.remaining != remaining or self.requests != before:
                    if not 0 <= self.remaining <= size:
                        raise ValueError
                    changed = db.execute('UPDATE mcp_budget_v1 SET remaining=?, requests=? WHERE id=1',
                                         (self.remaining, json.dumps(self.requests)))
                    if changed.rowcount != 1:
                        raise ValueError
        except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError):
            raise BudgetUnavailable from None

    def _recent(self, now):
        if self.path is not None and self.requests and now < self.requests[-1]:
            raise BudgetUnavailable
        return [t for t in self.requests if t > now - 60]

    def status(self, *, details=False):
        # Read both counters from the same snapshot. A status request should
        # never consume a slot, expire the saved window or grant more bytes.
        with self._locked():
            now = self.now()
            recent = self._recent(now)
            result = dict(per_minute=self.rate, requests_left=self.rate - len(recent),
                          max_bytes=self.maximum, bytes_left=self.remaining,
                          available=len(recent) < self.rate and self.remaining > 0)
            if details:
                reasons = []
                if len(recent) == self.rate:
                    reasons.append('request_limit')
                if not self.remaining:
                    reasons.append('byte_limit')
                result.update(scope='shared_file' if self.path else 'process',
                              next_request_release_s=math.ceil(60 - (now - recent[0])) if recent else None,
                              max_body_bytes=min(self.remaining, _BODY_CAP), stop_reasons=reasons)
            return result

    def request(self, *, check_only=False, worker_requests=0, worker_bytes=0):
        # A queued check can outlive stdio. Debit its entire allowance
        # atomically with the POST, even if the receipt is later lost.
        if any(type(n) is not int or n < 0 for n in (worker_requests, worker_bytes)):
            raise BudgetUnavailable
        with self._locked():
            now = self.now()
            recent = self._recent(now)
            if len(recent) + worker_requests >= self.rate or self.remaining <= worker_bytes:
                return False
            if not check_only:
                self.requests = recent + [now] * (1 + worker_requests)
                self.remaining -= worker_bytes
            return True

    def reserve(self, length=None):
        """Recheck the latest balance after receiving headers, before reading any body."""
        with self._locked():
            cap = min(self.remaining, _BODY_CAP)
            count = cap if length is None else length
            if not 0 < count <= cap:
                return 0
            self.remaining -= count
            return count

    def refund(self, unused):
        # Only a completed finite stream can release an unused reservation.
        with self._locked():
            self.remaining += unused
