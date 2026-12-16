"""One private gateway allowance per normalized provider and storage."""
from __future__ import annotations

import secrets
import sqlite3
import time

from .personal import MAX_ROWS, PersonalError, _limit_digest, _provider_labels, _provider_name
from .traffic_budget import TrafficBudget, TrafficLimit, _window, usage_after_edit


_MAX = 2**53 - 1
_SCHEMA = """CREATE TABLE IF NOT EXISTS private_provider_budget(
    digest BLOB PRIMARY KEY NOT NULL, period TEXT NOT NULL, limit_bytes INTEGER,
    period_start INTEGER NOT NULL, spent_until INTEGER NOT NULL,
    used_bytes INTEGER NOT NULL, hold BLOB)"""


def _read_many(conn, digests):
    """Missing settings are unlimited. Validate every row even if unrequested."""
    if conn is None:
        return {}
    wanted = set(digests)
    try:
        table = conn.execute("SELECT type FROM sqlite_master WHERE name='private_provider_budget' COLLATE NOCASE").fetchone()
        if table is None:
            return {}
        if table[0] != 'table':
            raise PersonalError('invalid_limits')
        seen = set()
        found = {}
        for row in conn.execute("""SELECT digest,period,limit_bytes,period_start,spent_until,used_bytes,hold
                                   FROM private_provider_budget LIMIT ?""", (MAX_ROWS + 1,)):
            key, period, limit, start, floor, used, hold = row
            if (type(key) is not bytes or len(key) != 32 or key in seen or len(seen) >= MAX_ROWS
                    or period not in ('day', 'month')
                    or limit is not None and (type(limit) is not int or not 0 <= limit <= _MAX)
                    or type(used) is not int or not 0 <= used <= _MAX
                    or hold is not None and (type(hold) is not bytes or len(hold) != 16 or not limit or used >= limit)
                    or type(start) is not int or not 0 <= start < 253_399_622_400
                    or type(floor) is not int or floor < 0 or floor % 86400):
                raise PersonalError('invalid_limits')
            win_start, win_end = _window(start, period)
            if win_start != start or floor >= win_end:
                raise PersonalError('invalid_limits')
            seen.add(key)
            if key in wanted:
                found[key] = dict(row)
        return found
    except (sqlite3.Error, ValueError, OverflowError, OSError):
        raise PersonalError('invalid_limits') from None


def _read(conn, digest):
    """Missing settings are unlimited. A malformed table cannot grant traffic."""
    return _read_many(conn, (digest,)).get(digest)


def _charged(row):
    return row['limit_bytes'] if row['hold'] is not None else row['used_bytes']


def _budget(row, **options):
    return TrafficBudget(row['limit_bytes'], period=row['period'], period_start=row['period_start'],
                         used_bytes=_charged(row), spent_until=row['spent_until'], clock=time.time, **options)


def _edit(conn, digest, body):
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        prior = _read(conn, digest)
        limit = body['limit_bytes']
        if prior is None and limit is None:
            return
        period = body.get('period') or prior['period']
        now = time.time()
        start, _ = _window(now, period)
        used, floor = 0, start
        if prior:
            charged = _charged(prior)
            floor = prior['spent_until']
            before = prior['period_start']
            _, reset = _window(before, prior['period'])
            if charged and now >= reset:
                floor = max(floor, reset)
            elif charged and period != prior['period']:
                floor = max(floor, before)
            used, start = usage_after_edit(charged, prior['period'], before, period, max(floor, now))
        conn.execute(_SCHEMA)
        if not prior and conn.execute('SELECT count(*) FROM private_provider_budget').fetchone()[0] >= MAX_ROWS:
            raise PersonalError('invalid_limits')
        conn.execute('''INSERT OR REPLACE INTO private_provider_budget
                        (digest,period,limit_bytes,period_start,spent_until,used_bytes,hold)
                        VALUES(?,?,?,?,?,?,NULL)''', (digest, period, limit, start, floor, used))


def action(desk, body):
    """Called under the desk lock. Never read credentials to inspect settings."""
    storage, label = body.get('storage'), body.get('provider')
    if set(body) == {'storage'} and storage in ('session', 'system', 'file'):
        conn = desk._db.get(storage)
        if storage == 'file' and conn is None:
            raise PersonalError('vault_locked')
        labels = sorted(_provider_labels(conn).values(), key=str.casefold) if conn is not None else []
        return dict(storage=storage, providers=labels)
    if (storage not in ('session', 'system', 'file') or type(label) is not str
            or not 1 <= len(label) <= 80 or not label.isprintable() or not label.strip()):
        raise PersonalError('invalid_request')
    key = _provider_name(label).casefold()
    digest = _limit_digest(key)
    conn = desk._db.get(storage)
    if storage == 'file' and conn is None:
        raise PersonalError('vault_locked')
    listener = desk.listener
    running = bool(listener and listener.storage == storage and listener.slots.key == key)
    if set(body) != {'storage', 'provider'}:
        limit = body.get('limit_bytes')
        expected = {'storage', 'provider', 'limit_bytes', 'confirm'}
        if limit is not None:
            expected.add('period')
            if type(limit) is not int or not 0 <= limit <= _MAX or body.get('period') not in ('day', 'month'):
                raise PersonalError('invalid_limits')
        if set(body) != expected:
            raise PersonalError('invalid_request')
        if body['confirm'] is not True:
            raise PersonalError('confirmation_required')
        if running:
            raise PersonalError('disconnect_first')
        if desk.running or desk.sync.busy:
            raise PersonalError('busy')
        if conn is None or key not in _provider_labels(conn):
            raise PersonalError('unknown_provider')
        try:
            _edit(conn, digest, body)
        except sqlite3.Error:
            raise PersonalError('vault_write') from None
        if storage == 'file':
            desk._save_file()
    row = _read(conn, digest)
    summary = None
    if row and row['limit_bytes'] is not None:
        if running and listener.provider_budget:
            summary = listener.provider_budget.snapshot()
        else:
            summary = _budget(row).snapshot()
            summary['unconfirmed'] = row['hold'] is not None and summary['period_start'] == row['period_start']
    return dict(storage=storage, enabled=summary is not None, running=running, budget=summary)


def reserve(desk, storage, key, total):
    """The caller owns BEGIN IMMEDIATE for this hold, the access hold and usage marker."""
    if not key:
        return None
    digest = _limit_digest(key)
    row = _read(desk._db[storage], digest)
    if row is None or row['limit_bytes'] is None:
        return None
    return Reservation(desk, storage, digest, row, total)


class Reservation:
    """The private listener owns the current period until its final settlement."""

    def __init__(self, desk, storage, digest, row, total):
        self.desk, self.storage, self.digest = desk, storage, digest
        self.conn = desk._db[storage]
        self.hold = secrets.token_bytes(16)
        self.budget = _budget(row, reserve_window=self._rollover, total_budget=total)
        try:
            state = self.budget.checkpoint(opening=True)
        except TrafficLimit:
            raise PersonalError('budget_exhausted') from None
        self._write(state, row['hold'], self.hold)

    def snapshot(self):
        return dict(self.budget.snapshot(period_only=True), unconfirmed=False)

    def _write(self, state, old, new):
        changed = self.conn.execute('''UPDATE private_provider_budget
            SET period_start=?, spent_until=?, used_bytes=?, hold=? WHERE digest=? AND hold IS ?''',
                                    (state['period_start'], state['spent_until'], state['used_bytes'],
                                     new, self.digest, old))
        if changed.rowcount != 1:
            raise PersonalError('invalid_limits')

    def settle(self):
        self._write(self.budget.checkpoint(), self.hold, None)

    def _rollover(self, start, floor):
        # The relay holds the budget lock. Never wait for the UI, which may be
        # reading counters or joining this same listener thread during close.
        if not self.desk.lock.acquire(blocking=False):
            return False
        try:
            if self.desk.closed or self.desk._db.get(self.storage) is not self.conn:
                return False
            with self.conn:
                self.conn.execute('BEGIN IMMEDIATE')
                self._write(dict(period_start=start, spent_until=floor, used_bytes=0), self.hold, self.hold)
            if self.storage == 'file':
                # Do not call _save_file from the listener loop. Its failure
                # handler would try to close this same listener synchronously.
                self.desk._file.save(self.conn)
            return True
        except Exception:
            # No bytes can be admitted until the new hold is durable.
            return False
        finally:
            self.desk.lock.release()
