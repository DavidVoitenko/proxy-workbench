"""Private gateway usage by provider. No requests, credentials or endpoints."""
import hashlib
import sqlite3
import time

from ..providers import report as provider_report
from .desk import PersonalError, _provider_name


MAX_SESSIONS = 4096
_MAX = 2**53 - 1
_SCHEMA = """CREATE TABLE IF NOT EXISTS private_gateway_usage(
    seq INTEGER PRIMARY KEY, provider BLOB NOT NULL, started INTEGER NOT NULL,
    ended INTEGER, uploaded INTEGER, downloaded INTEGER, failed INTEGER,
    requests INTEGER, errors INTEGER, verified INTEGER)"""


def _digest(provider):
    try:
        label = provider_report._provider_label(provider)
    except provider_report.ReportError:
        raise PersonalError('invalid_providers') from None
    return hashlib.sha256(_provider_name(label).casefold().encode('utf-8')).digest()


def begin(conn, provider, *, storage=None, access_id=None, revision=None):
    """The caller commits this marker with the hold, before opening the port."""
    try:
        key = _digest(provider)
    except PersonalError:
        # Unlabelled accounts can still use their gateway and byte budget.
        return None
    conn.execute(_SCHEMA)
    seq = conn.execute('INSERT INTO private_gateway_usage(provider,started) VALUES(?,?)',
                       (key, int(time.time()))).lastrowid
    if access_id is not None:
        from ..providers import ledger as provider_ledger
        provider_ledger.bind_session(conn, seq, storage, access_id, revision, _provider_name(provider).casefold())
    return seq


def cancel(conn, seq):
    if seq is not None:
        conn.execute('DELETE FROM private_gateway_usage WHERE seq=? AND ended IS NULL', (seq,))


def settle(conn, seq, counts, observed):
    """Record the entire session once, in the final traffic settlement transaction."""
    if seq is None:
        return
    up, down = counts['bytes_up'], counts['bytes_down']
    valid = counts['verified'] and up + down == observed
    # Include the last second even for a listener opened and closed in one
    # second. A report ending in that second cannot claim the full session.
    end = int(time.time()) + 1
    updated = conn.execute('''UPDATE private_gateway_usage
        SET ended=?,uploaded=?,downloaded=?,failed=?,requests=?,errors=?,verified=?
        WHERE seq=? AND ended IS NULL''',
                           (end, up, down, counts['failed_bytes'], counts['requests'],
                            counts['errors'], int(valid), seq))
    if updated.rowcount != 1:
        raise PersonalError('unavailable')
    # Never prune a potentially live marker. Its missing end is evidence
    # against claiming full coverage after an interrupted shutdown.
    conn.execute('''DELETE FROM private_gateway_usage WHERE ended IS NOT NULL AND seq <= (
        SELECT seq FROM private_gateway_usage WHERE ended IS NOT NULL ORDER BY seq DESC LIMIT 1 OFFSET ?
    )''', (MAX_SESSIONS,))


def _sessions(conn, key):
    if conn is None:
        return ()
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_gateway_usage'").fetchone():
            return ()
        # The earliest open marker already makes every later interval
        # uncertain. Keep its slot separate from completed history.
        return conn.execute('''SELECT started,ended,uploaded,downloaded,failed,requests,errors,verified
            FROM private_gateway_usage WHERE provider=? AND (ended IS NOT NULL OR seq=(
                SELECT seq FROM private_gateway_usage WHERE provider=? AND ended IS NULL
                ORDER BY started LIMIT 1))
            ORDER BY seq LIMIT ?''', (key, key, MAX_SESSIONS + 2)).fetchall()
    except sqlite3.Error:
        raise PersonalError('unavailable') from None


def summary(conn, body):
    """Include only whole, verified, finished sessions in [start, end)."""
    if set(body) != {'provider', 'storage', 'start', 'end'}:
        raise PersonalError('invalid_request')
    start, end, storage = body['start'], body['end'], body['storage']
    now = int(time.time())
    if (storage not in ('session', 'system', 'file') or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= now):
        raise PersonalError('invalid_request')
    key = _digest(body['provider'])
    if storage == 'file' and conn is None:
        raise PersonalError('vault_locked')
    rows = _sessions(conn, key)
    return summarize_rows(rows, storage, start, end, now)


def summarize_rows(rows, storage, start, end, now, *, measurements=None):
    """Apply identical settlement and time-boundary rules to a provider or login."""
    if len(rows) > MAX_SESSIONS + 1:
        raise PersonalError('unavailable')
    reasons = set()
    sessions = uploaded = downloaded = failed = requests = errors = 0
    previous = 0
    for began, closed, up, down, lost, count, bad, verified in rows:
        if type(began) is not int or not previous <= began <= now:
            reasons.add('unverified_session')
            continue
        previous = began
        if closed is None:
            if began < end:
                reasons.add('unfinished_session')
            continue
        if type(closed) is not int or not began < closed <= now + 1:
            reasons.add('unverified_session')
            continue
        if closed <= start or began >= end:
            continue
        if began < start or closed > end:
            reasons.add('session_overlap')
            continue
        if (verified != 1 or any(type(n) is not int or not 0 <= n <= _MAX for n in (up, down, lost, count, bad))
                or lost > up + down or bad > count or (lost and not bad) or (up + down and not count)):
            reasons.add('unverified_session')
            continue
        uploaded += up
        downloaded += down
        failed += lost
        requests += count
        errors += bad
        sessions += 1
        if measurements is not None:
            measurements.append((began, closed))
    if max(uploaded + downloaded, requests) > _MAX:
        raise PersonalError('unavailable')
    observed_from = rows[0][0] if rows and type(rows[0][0]) is int and 0 <= rows[0][0] <= now else None
    if sessions and observed_from is not None and start < observed_from:
        reasons.add('history_start')
    state = 'partial' if reasons else 'complete' if sessions else 'no_data'
    if not sessions:
        reasons.add('no_sessions')
    return dict(schema='provider-usage/1', storage=storage, start=start, end=end, state=state, observed_from=observed_from,
                sessions=sessions, requests=requests, errors=errors, uploaded_bytes=uploaded,
                downloaded_bytes=downloaded, gateway_bytes=uploaded + downloaded,
                failed_bytes=failed, reasons=sorted(reasons))
