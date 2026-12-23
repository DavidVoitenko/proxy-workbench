"""One private gateway allowance per normalized provider and storage."""
from __future__ import annotations

from datetime import date
import secrets
import sqlite3
import time

from ..own.desk import MAX_ROWS, PersonalError, _limit_digest, _provider_labels, _provider_name
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit, _window, usage_after_edit


_MAX = 2**53 - 1
_DAY = 86400
_PROVIDER_TABLE = 'private_provider_budget'
_ACCOUNT_TABLE = 'private_login_budget'
_SCHEMA = """CREATE TABLE IF NOT EXISTS private_provider_budget(
    digest BLOB PRIMARY KEY NOT NULL, period TEXT NOT NULL, limit_bytes INTEGER,
    period_start INTEGER NOT NULL, spent_until INTEGER NOT NULL,
    used_bytes INTEGER NOT NULL, hold BLOB)"""


def _read_many(conn, digests, *, individual=False):
    """Missing settings are unlimited. Validate every row even if unrequested."""
    if conn is None:
        return {}
    wanted = set(digests)
    name = _ACCOUNT_TABLE if individual else _PROVIDER_TABLE
    try:
        table = conn.execute("SELECT type FROM sqlite_master WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        if table is None:
            return {}
        if table[0] != 'table':
            raise PersonalError('invalid_limits')
        seen = set()
        found = {}
        for row in conn.execute(f"""SELECT digest,period,limit_bytes,period_start,spent_until,used_bytes,hold
                                   FROM {name} LIMIT ?""", (MAX_ROWS + 1,)):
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


def _edit(conn, digest, body, *, update_login=None):
    individual = update_login is not None
    name = _ACCOUNT_TABLE if individual else _PROVIDER_TABLE
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        if individual:
            update_login()
        prior = _read_many(conn, (digest,), individual=individual).get(digest)
        limit = body['limit_bytes']
        if prior is None and limit is None:
            return
        period = prior['period'] if limit is None else body['period']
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
        conn.execute(_SCHEMA.replace(_PROVIDER_TABLE, name))
        if not prior and conn.execute(f'SELECT count(*) FROM {name}').fetchone()[0] >= MAX_ROWS:
            raise PersonalError('invalid_limits')
        conn.execute(f'''INSERT OR REPLACE INTO {name}
                        (digest,period,limit_bytes,period_start,spent_until,used_bytes,hold)
                        VALUES(?,?,?,?,?,?,NULL)''', (digest, period, limit, start, floor, used))


def _account_terms(conn, key):
    """Local expiry dates are user-entered and do not establish payment."""
    today = date.today()
    count = expired = unknown = 0
    nearest = None
    if conn is not None:
        rows = conn.execute("""SELECT p.provider, p.expires FROM personal p
            JOIN accesses a ON a.id=p.id WHERE p.revision=a.access_revision
            AND p.status!='delete_pending'""")
        for label, expiry in rows:
            if not isinstance(label, str) or _provider_name(label).casefold() != key:
                continue
            count += 1
            try:
                day = date.fromisoformat(expiry)
                if day.isoformat() != expiry:
                    raise ValueError
            except (TypeError, ValueError):
                unknown += 1
                continue
            if day < today:
                expired += 1
            elif nearest is None or day < nearest:
                nearest = day
    return dict(count=count, expired=expired, unknown=unknown,
                next_expiry=nearest.isoformat() if nearest is not None else None)


def _forecast(conn, storage, label, days, budget):
    """Project uncapped demand from settled sessions, independently of billing."""
    from ..own import usage as personal_usage

    now = int(time.time())
    end = now - now % _DAY
    start = end - days * _DAY
    key = _provider_name(label).casefold()
    usage = personal_usage.summary(conn, dict(provider=label, storage=storage, start=start, end=end))
    total = usage['gateway_bytes']
    reasons = list(usage['reasons'])
    first = last = None
    measured = None if 'unverified_session' in reasons else 0
    if usage['sessions'] and 'unverified_session' not in reasons:
        # The usage reader above owns counter validation and boundary rules.
        # Enrich only the same whole sessions, without allocating a session's
        # aggregate to each day it happened to cross.
        first, last, measured, count, amount = conn.execute("""
            SELECT min(started), max(ended)-1, count(DISTINCT ((ended-1)/86400)),
                   count(*), sum(uploaded+downloaded)
            FROM private_gateway_usage WHERE provider=? AND verified=1
            AND started>=? AND ended<=?""", (_limit_digest(key), start, end)).fetchone()
        if count != usage['sessions'] or amount != total:
            raise PersonalError('unavailable')
    if measured is not None and measured < days:
        reasons.append('missing_days')
    result = dict(schema='provider-budget-forecast/1', as_of=now, start=start, end=end, days=days,
                  sessions=usage['sessions'], measured_bytes=total, measured_days=measured,
                  missing_days=days - measured if measured is not None else None,
                  first_measurement_at=first, last_measurement_at=last,
                  accounts=_account_terms(conn, key), payment_status='unknown',
                  reset_at=budget['reset_at'] if budget else None, reasons=reasons,
                  state='insufficient', daily_bytes=None, projected_bytes=None,
                  excess_bytes=None, exhaust_at=None)
    return project(result, budget)


def project(result, budget):
    """Same conservative extrapolation for a shared label and a bound login."""
    reasons = result['reasons']
    total, days = result['measured_bytes'], result['days']
    now, start, end = result['as_of'], result['start'], result['end']
    if reasons:
        return result
    result['daily_bytes'] = (total + days - 1) // days
    if not budget:
        result['state'] = 'no_limit'
        return result
    if budget['unconfirmed']:
        reasons.append('unconfirmed')
        return result
    limit, used, remaining = budget['limit_bytes'], budget['used_bytes'], budget['remaining_bytes']
    reset = budget['reset_at']
    if (not budget['period_start'] <= now < reset or remaining != max(0, limit - used)):
        reasons.append('clock_uncertain')
        return result
    span = end - start
    # Keep the numerator unrounded until the final byte or second.
    demand = used + (total * (reset - now) + span - 1) // span
    if demand > _MAX:
        reasons.append('range')
        return result
    excess = max(0, demand - limit)
    result.update(projected_bytes=demand, excess_bytes=excess,
                  state='exhausted' if not remaining else 'at_risk' if excess else 'within_limit')
    if remaining and total:
        hit = now + (remaining * span + total - 1) // total
        if hit < reset:
            result['exhaust_at'] = hit
    return result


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
    days = body.get('forecast_days')
    if 'forecast_days' in body:
        if (set(body) != {'storage', 'provider', 'forecast_days'}
                or type(days) is not int or not 1 <= days <= 90):
            raise PersonalError('invalid_request')
    elif set(body) != {'storage', 'provider'}:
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
    result = dict(storage=storage, enabled=summary is not None, running=running, budget=summary)
    if days is not None:
        try:
            result['forecast'] = _forecast(conn, storage, label, days, summary)
        except (sqlite3.Error, ValueError, OverflowError, OSError):
            raise PersonalError('unavailable') from None
    return result


def reserve(desk, storage, key, total, *, access_id=None, revision=None):
    """The caller owns BEGIN IMMEDIATE for this hold, the access hold and usage marker."""
    conn = desk._db[storage]
    shared = login = None
    if key:
        digest = _limit_digest(key)
        row = _read(conn, digest)
        if row and row['limit_bytes'] is not None:
            shared = Reservation(desk, storage, digest, row, total)
    if access_id is not None:
        login = reserve_login(desk, storage, key, None if shared else total, access_id, revision)
    return LoginReservation(shared, login) if login else shared


def reserve_login(desk, storage, key, total, access_id, revision):
    """Allow multiple login meters to share one provider reservation."""
    from . import ledger as provider_ledger
    conn = desk._db[storage]
    account_id = provider_ledger.identity(conn, storage, access_id, revision, key)
    digest = provider_ledger.limit_key(account_id)
    row = _read_many(conn, (digest,), individual=True).get(digest)
    if row and row['limit_bytes'] is not None:
        return Reservation(desk, storage, digest, row, total, individual=True)


class Reservation:
    """The private listener owns the current period until its final settlement."""

    def __init__(self, desk, storage, digest, row, total, *, individual=False):
        self.desk, self.storage, self.digest = desk, storage, digest
        self.conn = desk._db[storage]
        self.table = _ACCOUNT_TABLE if individual else _PROVIDER_TABLE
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
        changed = self.conn.execute(f'''UPDATE {self.table}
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


class LoginReservation:
    """Settle both UTC windows in the caller's existing transaction."""

    def __init__(self, shared, login):
        self.shared, self.login = shared, login
        self.budget = _PairedBudget(shared.budget, login.budget) if shared else login.budget

    def snapshot(self):
        return self.shared.snapshot() if self.shared else None

    def settle(self):
        self.login.settle()
        if self.shared:
            self.shared.settle()


class _PairedBudget:
    """The shared meter also owns any lifetime and device ceilings."""

    def __init__(self, shared, login):
        self.shared, self.login = shared, login

    def pin_session_limit(self, amount):
        self.shared.pin_session_limit(amount)

    def session_snapshot(self):
        return self.shared.session_snapshot()

    def total_snapshot(self):
        return self.shared.total_snapshot()

    @property
    def remaining_bytes(self):
        return min(self.shared.remaining_bytes, self.login.remaining_bytes)

    @property
    def exhausted(self):
        return self.shared.exhausted or self.login.exhausted

    def snapshot(self, *, period_only=False):
        return min(self.shared.snapshot(period_only=period_only), self.login.snapshot(),
                   key=lambda row: row['remaining_bytes'])

    def attach(self):
        return _PairedTransfer(self, self.shared.attach(), self.login.attach())


class _ExactWriter:
    def __init__(self, writer, size):
        self.writer, self.size = writer, size

    def write(self, data):
        # If a concurrent transfer spent some of the inner allowance between
        # admission and write, fail before sending an unaccounted prefix.
        if len(data) != self.size:
            raise TrafficLimit
        self.writer.write(data)


class _LoginWriter:
    def __init__(self, login, writer):
        self.login, self.writer = login, writer

    def write(self, data):
        if self.login.write(_ExactWriter(self.writer, len(data)), data) != len(data):
            raise TrafficLimit


class _PairedTransfer:
    """One synchronous write under the shared lock, then the login lock."""

    def __init__(self, budget, shared, login):
        self.budget, self.shared, self.login = budget, shared, login

    @property
    def stopped(self):
        return self.shared.stopped or self.login.stopped

    def close(self):
        self.shared.close()
        self.login.close()

    def write(self, writer, data):
        if type(data) is not bytes:
            data = memoryview(data).cast('B')
        available = self.budget.remaining_bytes
        if not available or self.stopped:
            raise TrafficLimit
        return self.shared.write(_LoginWriter(self.login, writer), data[:available])
