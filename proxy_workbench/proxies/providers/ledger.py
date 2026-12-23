"""Local, login-scoped private gateway usage. Never resolve a credential."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import re
import sqlite3
import time

from ..own import desk as personal, usage as personal_usage
from . import budget as provider_budget, report as provider_report, sync as provider_sync
from ..own.desk import PersonalError, _provider_name


_ID = re.compile('[0-9a-f]{32}')
_IDENTITIES = """CREATE TABLE IF NOT EXISTS private_login_identity(
    id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE,
    account_id TEXT NOT NULL UNIQUE)"""
_LINKS = """CREATE TABLE IF NOT EXISTS private_gateway_session_account(
    seq INTEGER PRIMARY KEY REFERENCES private_gateway_usage(seq) ON DELETE CASCADE,
    account_id TEXT NOT NULL, revision INTEGER NOT NULL, source TEXT NOT NULL, source_account_id TEXT)"""


def _exists(conn, name):
    return conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name=? AND type='table'", (name,)).fetchone() is not None


def _code(storage, access_id):
    return hashlib.sha256(f'private-login/1:{storage}:{access_id}'.encode()).hexdigest()[:32]


def limit_key(account_id):
    return hashlib.sha256(('login-budget/1:' + account_id).encode()).digest()


def identity(conn, storage, access_id, revision, key):
    """Pin the exact revision in the caller's opening or editing transaction."""
    row = conn.execute("""SELECT p.provider FROM personal p JOIN accesses a ON a.id=p.id
        WHERE p.id=? AND p.revision=? AND p.revision=a.access_revision AND p.status!='delete_pending'""",
        (access_id, revision)).fetchone()
    if (storage not in provider_sync.STORES or type(revision) is not int or revision < 1 or row is None
            or _provider_name(row[0]).casefold() != key):
        raise PersonalError('invalid_selection')
    conn.execute(_IDENTITIES)
    conn.execute('INSERT INTO private_login_identity(id,account_id) VALUES(?,?) ON CONFLICT(id) DO NOTHING',
                 (access_id, _code(storage, access_id)))
    account = conn.execute('SELECT account_id FROM private_login_identity WHERE id=?', (access_id,)).fetchone()
    if not account or not isinstance(account[0], str) or not _ID.fullmatch(account[0]):
        raise PersonalError('invalid_record')
    return account[0]


def _source(conn, storage, access_id):
    if not _exists(conn, 'provider_link'):
        return 'manual', None
    row = conn.execute('SELECT row_key FROM provider_link WHERE access_id=?', (access_id,)).fetchone()
    if row is None:
        return 'manual', None
    if not isinstance(row[0], str):
        return 'unknown', None
    source = row[0].rpartition(':')[0] or provider_sync.SOURCE
    if source in provider_sync.LABELS:
        account = provider_sync._account(conn, source)
        link = account and provider_sync._account_id(storage, source, account['ref'])
        if link:
            return source, link
    return 'unknown', None


def bind_session(conn, seq, storage, access_id, revision, key):
    account = identity(conn, storage, access_id, revision, key)
    source, link = _source(conn, storage, access_id)
    conn.execute(_LINKS)
    conn.execute('INSERT INTO private_gateway_session_account VALUES(?,?,?,?,?)',
                 (seq, account, revision, source, link))


def _logins(conn, storage):
    if conn is None:
        return
    mapped = _exists(conn, 'private_login_identity')
    alias = 'm.account_id' if mapped else 'NULL'
    join = 'LEFT JOIN private_login_identity m ON p.id=m.id' if mapped else ''
    for entry, revision, label, expires, limit, created, account in conn.execute(f"""
            SELECT p.id,p.revision,p.provider,p.expires,p.limit_mb,a.created_at,{alias}
            FROM personal p JOIN accesses a ON a.id=p.id {join}
            WHERE p.revision=a.access_revision AND p.status!='delete_pending'
            ORDER BY a.created_at,p.id"""):
        if not isinstance(label, str):
            continue
        try:
            name = provider_report._provider_label(_provider_name(label))
        except provider_report.ReportError:
            continue
        if account is None:
            account = _code(storage, entry)
        if (not isinstance(account, str) or not _ID.fullmatch(account)
                or not isinstance(entry, str) or not re.fullmatch('acc_[0-9a-f]{24}', entry)
                or type(revision) is not int or revision < 1 or type(limit) is not int or not 0 <= limit <= 10**12
                or not isinstance(expires, str) or (expires and date.fromisoformat(expires).isoformat() != expires)):
            raise PersonalError('invalid_record')
        yield dict(account_id=account, entry=entry, revision=revision, label=name, expires=expires,
                   limit_mb=limit, created_at=provider_sync._timestamp(created))


def _events(conn, digest, start, end):
    """A missing session link is permanently unattributed, even with one login."""
    return _event_sets(conn, (digest,), start, end)[digest]


def _event_sets(conn, digests, start, end):
    """Read the bounded gateway history once for a multi-provider report."""
    events = {key: (defaultdict(list), defaultdict(set), []) for key in digests}
    if not events or not _exists(conn, 'private_gateway_usage'):
        return events
    linked = _exists(conn, 'private_gateway_session_account')
    fields = 'a.account_id,a.revision,a.source,a.source_account_id' if linked else 'NULL,NULL,NULL,NULL'
    join = 'LEFT JOIN private_gateway_session_account a ON a.seq=u.seq' if linked else ''
    maximum = personal_usage.MAX_SESSIONS + personal.MAX_ROWS
    where = 'WHERE u.provider=?' if len(events) == 1 else ''
    params = (next(iter(events)), maximum + 1) if where else (maximum + 1,)
    rows = conn.execute(f"""SELECT u.started,u.ended,u.uploaded,u.downloaded,u.failed,
            u.requests,u.errors,u.verified,{fields},u.provider FROM private_gateway_usage u {join}
            {where} ORDER BY u.seq LIMIT ?""", params)
    for index, row in enumerate(rows):
        if index >= maximum:
            raise PersonalError('unavailable')
        if row[12] not in events:
            continue
        groups, origins, combined = events[row[12]]
        record = tuple(row[:8])
        token, revision, source, source_account = row[8:12]
        if not (isinstance(token, str) and _ID.fullmatch(token) and type(revision) is int and revision > 0):
            token = None
        if (token is not None and type(record[0]) is int and record[0] < end
                and (record[1] is None or type(record[1]) is int and record[1] > start)):
            if source not in provider_sync.LABELS or not isinstance(source_account, str) or not _ID.fullmatch(source_account):
                source, source_account = ('manual' if source == 'manual' else 'unknown'), None
            origins[token].add((source, source_account))
        groups[token].append(record)
        combined.append(record)
    return events


def _usage(rows, storage, start, end, *, now=None):
    measurements = []
    # Keep one unfinished marker, as in the original provider usage reader.
    open_rows = [r for r in rows if r[1] is None]
    if len(open_rows) > 1:
        if any(type(r[0]) is not int for r in open_rows):
            raise PersonalError('invalid_record')
        first = min(open_rows, key=lambda r: r[0])
        rows = [r for r in rows if r[1] is not None or r is first]
    # A historical invoice can end before newer, valid sessions were logged.
    result = personal_usage.summarize_rows(rows, storage, start, end, end if now is None else now,
                                          measurements=measurements)
    result.update(first_at=min((a for a, _ in measurements), default=None),
                  last_at=max((b - 1 for _, b in measurements), default=None),
                  measured_days=len({(b - 1 - start) // 86400 for _, b in measurements}))
    return result


def _forecast(usage, days, budget, unknown):
    reasons = list(usage['reasons'])
    if usage['measured_days'] != days:
        reasons.append('missing_days')
    if unknown['state'] != 'no_data':
        reasons.append('unassigned')
    return provider_budget.project(dict(
        as_of=usage['end'], start=usage['start'], end=usage['end'], days=days, reasons=reasons,
        measured_bytes=usage['gateway_bytes'], state='insufficient', daily_bytes=None,
        projected_bytes=None, excess_bytes=None, exhaust_at=None), budget)


def _version(login, row):
    # A provider rotation can replace an access with another at revision 1.
    # Bind edits to the exact access and to the displayed settings.
    config = (login['entry'], login['revision'], login['label'], login['expires'],
              row and row['period'], row and row['limit_bytes'])
    return hashlib.sha256(repr(config).encode()).hexdigest()[:32]


def _report(desk, conn, storage, label, days):
    now = int(time.time())
    start = now - days * 86400
    key = _provider_name(label).casefold()
    groups, origins, combined = _events(conn, personal._limit_digest(key), start, now)
    unknown = _usage(groups.pop(None, []), storage, start, now)
    current = [r for r in _logins(conn, storage) if r['label'].casefold() == key]
    limits = provider_budget._read_many(conn, (limit_key(r['account_id']) for r in current), individual=True)
    shared = provider_budget.action(desk, dict(storage=storage, provider=label))['budget']
    lifetime = (dict(conn.execute('SELECT id,bytes FROM private_traffic'))
                if _exists(conn, 'private_traffic') else {})
    holds = (dict(conn.execute('SELECT id,ceiling FROM private_holds'))
             if _exists(conn, 'private_holds') else {})
    items = []
    for login in current:
        code = login['account_id']
        row = limits.get(limit_key(code))
        listener = personal.active_listener(desk.listener, login['entry'])
        active = bool(listener and listener.storage == storage)
        measured = lifetime.get(login['entry'], 0)
        if active:
            measured += max(0, listener.total_bytes() - listener.accounted_bytes)
        if type(measured) is not int or not 0 <= measured <= provider_budget._MAX:
            raise PersonalError('invalid_record')
        reserved = listener.prior_hold is not None if active else login['entry'] in holds
        budget = None
        if row and row['limit_bytes'] is not None:
            live = getattr(listener.provider_budget, 'login', None) if active else None
            if live and live.digest == limit_key(code):
                budget = live.snapshot()
            else:
                budget = provider_budget._budget(row).snapshot()
                budget['unconfirmed'] = row['hold'] is not None and budget['period_start'] == row['period_start']
        usage = _usage(groups.pop(code, []), storage, start, now)
        source, source_account = _source(conn, storage, login['entry'])
        items.append(dict(account_id=code, entry_code=login['entry'][-12:], revision=login['revision'],
                          version=_version(login, row), source=source, source_account_id=source_account,
                          created_at=login['created_at'], expires=login['expires'],
                          expired=bool(login['expires'] and date.fromisoformat(login['expires']) < date.today()),
                          lifetime_limit_mb=login['limit_mb'], lifetime_bytes=measured, prior_hold=reserved,
                          running=active, budget=budget, usage=usage,
                          forecast=_forecast(usage, days, budget, unknown)))
    archived = []
    for code, rows in groups.items():
        usage = _usage(rows, storage, start, now)
        if usage['state'] != 'no_data':
            archived.append(dict(account_id=code, usage=usage))
    for item in items + archived:
        item['origins'] = [dict(source=source, source_account_id=account) for source, account in
                           sorted(origins[item['account_id']], key=repr)]
    return dict(schema='provider-ledger/1', storage=storage, days=days, start=start, end=now,
                payment_status='unknown', shared_budget=shared, accounts=items, archived=archived,
                unassigned=unknown, total=_usage(combined, storage, start, now))


def _edit(desk, conn, body, key):
    if desk.running or desk.sync.busy:
        raise PersonalError('busy')
    if body['confirm'] is not True:
        raise PersonalError('confirmation_required')
    code = body['account_id']
    limit = body['limit_bytes']
    expiry = body['expires']
    if (not isinstance(code, str) or not _ID.fullmatch(code) or type(body['revision']) is not int
            or not isinstance(body['version'], str) or not _ID.fullmatch(body['version'])
            or body['period'] not in ('day', 'month') or (limit is not None and
                (type(limit) is not int or not 0 <= limit <= provider_budget._MAX))):
        raise PersonalError('invalid_request')
    try:
        if type(expiry) is not str or (expiry and date.fromisoformat(expiry).isoformat() != expiry):
            raise ValueError
    except ValueError:
        raise PersonalError('invalid_date') from None
    storage = body['storage']
    digest = limit_key(code)

    def update_login():
        login = next((r for r in _logins(conn, storage) if r['account_id'] == code), None)
        row = provider_budget._read_many(conn, (digest,), individual=True).get(digest)
        if (not login or login['label'].casefold() != key or login['revision'] != body['revision']
                or _version(login, row) != body['version']):
            raise PersonalError('invalid_selection')
        if desk.listener and desk.listener.storage == storage and personal.active_listener(desk.listener, login['entry']):
            raise PersonalError('disconnect_first')
        if identity(conn, storage, login['entry'], login['revision'], key) != code:
            raise PersonalError('invalid_selection')
        conn.execute('UPDATE personal SET expires=? WHERE id=? AND revision=?',
                     (expiry, login['entry'], login['revision']))

    if conn is None:
        raise PersonalError('invalid_selection')
    provider_budget._edit(conn, digest, body, update_login=update_login)
    if storage == 'file':
        desk._save_file()


def handler(app, payload):
    """Authenticated desktop route. Return only owner-facing labels and counters."""
    if type(payload) is dict and 'action' in payload:
        from . import forecast as provider_forecast
        return provider_forecast.handler(app, payload)
    if type(payload) is not dict or payload.get('storage') not in provider_sync.STORES:
        raise PersonalError('invalid_request')
    storage = payload['storage']
    desk = app.personal
    with desk.lock:
        if desk.closed:
            raise PersonalError('unavailable')
        try:
            if storage == 'system' and storage not in desk._db and desk.path.exists():
                desk._db[storage] = personal._connect(desk.path)
            conn = desk._db.get(storage)
            if storage == 'file' and conn is None:
                raise PersonalError('vault_locked')
            if set(payload) == {'storage'}:
                labels = {}
                for login in _logins(conn, storage):
                    name = login['label']
                    labels.setdefault(name.casefold(), name)
                return dict(storage=storage, providers=sorted(labels.values(), key=str.casefold))
            read = {'provider', 'storage', 'days'}
            edit = read | {'account_id', 'revision', 'version', 'limit_bytes', 'period', 'expires', 'confirm'}
            if (set(payload) not in (read, edit) or type(payload['days']) is not int
                    or not 1 <= payload['days'] <= 90):
                raise PersonalError('invalid_request')
            label = provider_report._provider_label(payload['provider'])
            if set(payload) == edit:
                _edit(desk, conn, payload, _provider_name(label).casefold())
            return _report(desk, conn, storage, label, payload['days'])
        except provider_report.ReportError:
            raise PersonalError('invalid_providers') from None
        except (sqlite3.Error, TypeError, ValueError, OSError, OverflowError):
            raise PersonalError('unavailable') from None
