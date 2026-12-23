"""Private allowance readiness and opt-in notices. No probes or account selection."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import date
import hashlib
import sqlite3
import time

from ..own import desk as personal
from . import budget, ledger, sync as provider_sync
from ..own.desk import PersonalError


_DEFAULT = dict(enabled=False, percent=15, hours=24, days=7)
_PRIORITY = ('exhausted', 'unconfirmed', 'low', 'predicted', 'insufficient', 'within_limit')
_PREFERENCES = """CREATE TABLE IF NOT EXISTS private_quota_watch(
    slot INTEGER PRIMARY KEY CHECK(slot=1), enabled INTEGER NOT NULL,
    percent INTEGER NOT NULL, hours INTEGER NOT NULL, days INTEGER NOT NULL)"""
_MUTED = """CREATE TABLE IF NOT EXISTS private_quota_snooze(
    meter TEXT PRIMARY KEY, window_id TEXT NOT NULL, reset_at INTEGER)"""


def _validate(settings):
    if type(settings['enabled']) is not bool:
        raise PersonalError('invalid_limits')
    for field, maximum in (('percent', 99), ('hours', 744), ('days', 90)):
        if type(settings[field]) is not int or not 1 <= settings[field] <= maximum:
            raise PersonalError('invalid_limits')
    return settings


def _preferences(conn):
    if not ledger._exists(conn, 'private_quota_watch'):
        return _DEFAULT.copy()
    row = conn.execute('SELECT enabled,percent,hours,days FROM private_quota_watch WHERE slot=1').fetchone()
    if row is None:
        return _DEFAULT.copy()
    if row[0] not in (0, 1):
        raise PersonalError('invalid_limits')
    return _validate(dict(enabled=bool(row[0]), percent=row[1], hours=row[2], days=row[3]))


@contextmanager
def _connection(desk, storage, write=False):
    conn = desk._db.get(storage)
    if conn is None:
        if storage == 'file':
            raise PersonalError('vault_locked')
        if write:
            conn = desk._db[storage] = personal._connect(':memory:' if storage == 'session' else desk.path)
        elif storage == 'system' and desk.path.exists():
            if desk.path.is_symlink() or not desk.path.is_file():
                raise PersonalError('invalid_storage')
            with closing(sqlite3.connect(desk.path.absolute().as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA trusted_schema=OFF')
                db.execute('PRAGMA query_only=ON')
                if (db.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                        or db.execute('PRAGMA user_version').fetchone()[0] != 1):
                    raise PersonalError('invalid_storage')
                yield db
            return
    yield conn


def _balance(row, live):
    if not row or row['limit_bytes'] is None:
        return None
    if live and live.digest == row['digest']:
        return live.snapshot()
    balance = budget._budget(row).snapshot()
    balance['unconfirmed'] = row['hold'] is not None and row['period_start'] == balance['period_start']
    return balance


def _meter(scope, digest, balance, usage, unknown, settings, muted, now):
    if not balance:
        return None
    remaining = balance['remaining_bytes']
    limit = balance['limit_bytes']
    reset = balance['reset_at']
    lifetime = scope == 'lifetime'
    # Lifetime ceilings have no UTC reset. Use the same evidence requirements
    # as a periodic projection, then solve for the first future whole second.
    forecast = ledger._forecast(usage, settings['days'], None if lifetime else balance, unknown)
    hit = forecast['exhaust_at']
    if lifetime and forecast['daily_bytes'] and remaining and not balance['unconfirmed']:
        volume = usage['gateway_bytes']
        at = now + (remaining * (now - usage['start']) + volume - 1) // volume
        if at <= 253402300799:
            hit = at
    if balance['unconfirmed'] or ('clock_uncertain' in forecast['reasons']) or (
            not lifetime and (not balance['period_start'] <= now < reset or
                              remaining != max(0, limit - balance['used_bytes']))):
        state, hit = 'unconfirmed', None
    elif not remaining:
        state = 'exhausted'
    elif remaining * 100 <= limit * settings['percent']:
        state = 'low'
    elif hit is not None:
        state = 'predicted'
    elif forecast['daily_bytes'] is None or forecast['reasons']:
        state = 'insufficient'
    else:
        state = 'within_limit'
    threshold = state in ('low', 'exhausted', 'unconfirmed') or (
        state == 'predicted' and hit - now <= settings['hours'] * 3600)
    meter = hashlib.sha256(f"{usage['storage']}:{scope}:".encode() + digest).hexdigest()[:32]
    window = (balance['period'], balance['period_start'], reset, limit if lifetime else None)
    window_id = hashlib.sha256((meter + repr(window)).encode()).hexdigest()[:32]
    snoozed = muted.get(meter) == window_id
    return dict(scope=scope, meter=meter, window_id=window_id, state=state,
                alert=settings['enabled'] and threshold and not snoozed, snoozed=snoozed,
                can_snooze=settings['enabled'] and threshold, limit_bytes=limit, remaining_bytes=remaining,
                used_bytes=balance['used_bytes'], period=balance['period'], reset_at=reset, exhaust_at=hit,
                daily_bytes=forecast['daily_bytes'], projected_bytes=forecast['projected_bytes'],
                excess_bytes=forecast['excess_bytes'], missing_days=settings['days'] - usage['measured_days'],
                reasons=forecast['reasons'])


def _report(desk, conn, storage, settings):
    now = int(time.time())
    start = now - settings['days'] * 86400
    logins = defaultdict(list)
    for item in ledger._logins(conn, storage):
        logins[item['label'].casefold()].append(item)
    providers = {key: personal._limit_digest(key) for key in logins}
    shared = budget._read_many(conn, providers.values())
    limits = budget._read_many(conn, (ledger.limit_key(item['account_id'])
                               for group in logins.values() for item in group), individual=True)
    history = ledger._event_sets(conn, providers.values(), start, now)
    muted = dict(conn.execute('SELECT meter,window_id FROM private_quota_snooze')) if ledger._exists(
        conn, 'private_quota_snooze') else {}
    lifetime = dict(conn.execute('SELECT id,bytes FROM private_traffic')) if ledger._exists(conn, 'private_traffic') else {}
    holds = dict(conn.execute('SELECT id,ceiling FROM private_holds')) if ledger._exists(conn, 'private_holds') else {}
    listener = desk.listener if desk.listener and desk.listener.storage == storage else None
    reservation = listener.provider_budget if listener else None
    live_shared = getattr(reservation, 'shared', reservation)
    today = date.today().isoformat()
    groups = []
    for key in sorted(logins):
        digest = providers[key]
        sessions, _, combined = history[digest]
        unknown = ledger._usage(sessions.get(None, []), storage, start, now)
        common = _meter('shared', digest, _balance(shared.get(digest), live_shared),
                        ledger._usage(combined, storage, start, now), {'state': 'no_data'}, settings, muted, now)
        accounts = []
        for item in logins[key]:
            account, entry = item['account_id'], item['entry']
            active = personal.active_listener(listener, entry)
            live_login = getattr(active.provider_budget, 'login', None) if active else None
            login_key = ledger.limit_key(account)
            usage = ledger._usage(sessions.get(account, []), storage, start, now)
            individual = _meter('individual', login_key, _balance(limits.get(login_key), live_login),
                                usage, unknown, settings, muted, now)
            total = None
            if item['limit_mb']:
                used, hold = lifetime.get(entry, 0), holds.get(entry)
                if active:
                    used += max(0, active.total_bytes() - active.accounted_bytes)
                    hold = active.prior_hold
                limit = item['limit_mb'] * 1_000_000
                if (type(used) is not int or used < 0
                        or hold is not None and (type(hold) is not int or hold < 0)):
                    raise PersonalError('invalid_limits')
                # Personal limits allow up to 10**12 MB. An unsafe byte value
                # must neither round in Desktop nor hide the other logins.
                unsafe = max(used, hold or 0, limit) > budget._MAX
                balance = dict(limit_bytes=limit, used_bytes=used, unconfirmed=unsafe or hold is not None,
                               remaining_bytes=max(0, limit - max(used, hold or 0)),
                               reset_at=None, period_start=None, period='total')
                total = _meter('lifetime', login_key, balance, usage, unknown, settings, muted, now)
                if unsafe:
                    total.update(limit_bytes=None, used_bytes=None, remaining_bytes=None)
            meters = [m for m in (individual, total) if m]
            states = [m['state'] for m in meters]
            if common:
                states.append(common['state'])
            expired = bool(item['expires'] and item['expires'] < today)
            state = 'expired' if expired else next((s for s in _PRIORITY if s in states), 'no_limit')
            accounts.append(dict(account_id=account, entry_code=entry[-12:], expires=item['expires'],
                                 expired=expired, state=state, meters=meters, running=active is not None,
                                 first_at=usage['first_at'], last_at=usage['last_at']))
        current = [item['label'] for item in logins[key] if not item['expires'] or item['expires'] >= today]
        label = min(current) if current else min(item['label'] for item in logins[key])
        groups.append(dict(provider=label, shared=common, accounts=accounts))
    result = dict(schema='provider-quota-watch/1', storage=storage, settings=settings,
                  as_of=now, groups=groups, payment_status='unknown')
    result['alerts'] = sum(m['alert'] for m in _meters(result))
    return result


def _meters(report):
    for group in report['groups']:
        if group['shared']:
            yield group['shared']
        for account in group['accounts']:
            yield from account['meters']


def _save(conn, settings):
    conn.execute(_PREFERENCES)
    conn.execute('INSERT OR REPLACE INTO private_quota_watch VALUES(1,?,?,?,?)',
                 (settings['enabled'], settings['percent'], settings['hours'], settings['days']))


def _snooze(conn, report, payload):
    meter = next((m for m in _meters(report) if m['window_id'] == payload['window_id']), None)
    if not meter or (payload['snooze'] and not meter['can_snooze']):
        raise PersonalError('invalid_selection')
    conn.execute(_MUTED)
    conn.execute('DELETE FROM private_quota_snooze WHERE reset_at IS NOT NULL AND reset_at<=?',
                 (report['as_of'],))
    if payload['snooze']:
        conn.execute('INSERT OR REPLACE INTO private_quota_snooze VALUES(?,?,?)',
                     (meter['meter'], meter['window_id'], meter['reset_at']))
    else:
        conn.execute('DELETE FROM private_quota_snooze WHERE meter=?', (meter['meter'],))


def handler(app, payload):
    """Owner-only extension of the existing ledger route."""
    action = payload['action']
    desk = app.personal
    with desk.lock:
        if desk.closed:
            raise PersonalError('unavailable')
        try:
            if action in ('combined-options', 'combined-forecast'):
                from . import budget_combined as provider_budget_combined
                return provider_budget_combined.read(desk, payload)
            if action == 'quota-alerts' and set(payload) == {'action'}:
                alerts = []
                for storage in provider_sync.STORES:
                    if storage == 'file' and storage not in desk._db:
                        continue
                    with _connection(desk, storage) as conn:
                        settings = _preferences(conn)
                        if settings['enabled']:
                            count = _report(desk, conn, storage, settings)['alerts']
                            if count:
                                alerts.append(dict(storage=storage, count=count))
                return dict(alerts=alerts)
            storage = payload.get('storage')
            if storage not in provider_sync.STORES:
                raise PersonalError('invalid_request')
            keys = {'action', 'storage'}
            if action == 'quota-settings':
                keys.update(_DEFAULT)
                keys.add('confirm')
            elif action == 'quota-snooze':
                keys.update(('window_id', 'snooze', 'confirm'))
            elif action != 'quota-watch':
                raise PersonalError('invalid_request')
            if set(payload) != keys:
                raise PersonalError('invalid_request')
            write = action != 'quota-watch'
            if write:
                if payload['confirm'] is not True:
                    raise PersonalError('confirmation_required')
                if desk.running or desk.sync.busy or (desk.sync.preview and desk.sync.preview.storage == storage):
                    raise PersonalError('busy')
                if action == 'quota-settings':
                    settings = _validate({k: payload[k] for k in _DEFAULT})
                elif type(payload['snooze']) is not bool or not isinstance(payload['window_id'], str):
                    raise PersonalError('invalid_request')
            with _connection(desk, storage, write) as conn:
                if write:
                    with conn:
                        conn.execute('BEGIN IMMEDIATE')
                        if action == 'quota-settings':
                            _save(conn, settings)
                        else:
                            _snooze(conn, _report(desk, conn, storage, _preferences(conn)), payload)
                    if storage == 'file':
                        desk._save_file()
                return _report(desk, conn, storage, _preferences(conn))
        except (sqlite3.Error, ValueError, TypeError, OSError, OverflowError):
            raise PersonalError('unavailable') from None
