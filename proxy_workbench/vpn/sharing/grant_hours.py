"""Time available to one grant-bound personal listener, measured per local opening."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import math
import os
import re

from proxy_workbench.proxies.jobs import schedule as scheduler
from ..exits import VpnError


_REVIEW_SECONDS = 120
_DAYS = scheduler.WEEKDAY_NAMES
_ZONE = re.compile(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*')
_TIME = re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]')


def normalize(document):
    """Keep only an IANA zone, opening weekdays, one range and an elapsed-time cap."""
    if type(document) is not dict or set(document) != {'timezone', 'days', 'window', 'minutes'}:
        raise VpnError('invalid_hours')
    zone, days, window, minutes = (document[k] for k in ('timezone', 'days', 'window', 'minutes'))
    if (type(zone) is not str or len(zone) > 96 or not _ZONE.fullmatch(zone)
            or zone in ('localtime', 'posixrules') or zone.startswith(('right/', 'posix/'))
            or type(days) not in (list, tuple) or not 1 <= len(days) <= 7
            or any(type(day) is not str or day not in _DAYS for day in days)
            or len(set(days)) != len(days) or type(minutes) is not int or not 1 <= minutes <= 1440
            or type(window) is not str or len(window) != 11):
        raise VpnError('invalid_hours')
    start, _, end = window.partition('-')
    if not _TIME.fullmatch(start) or not (_TIME.fullmatch(end) or end == '24:00') or start == end:
        raise VpnError('invalid_hours')
    try:
        scheduler._tz(zone)
    except scheduler.ScheduleError:
        raise VpnError('invalid_hours') from None
    return dict(timezone=zone, days=[day for day in _DAYS if day in days], window=window, minutes=minutes)


def _digest(key, revision, text):
    return hashlib.sha256(f'pwb-listener-hours-v1\0{key}\0{revision}\0{text}'.encode('ascii')).digest()


def read(row):
    """Distinguish old grants and explicit removal from a missing or damaged restriction."""
    if 'hours_revision' not in row.keys():
        return 0, None
    revision, text, checksum = row['hours_revision'], row['hours_policy'], row['hours_digest']
    if revision == 0 and text is None and checksum is None:
        return 0, None
    try:
        if (type(revision) is not int or revision < 1 or type(text) is not str or len(text) > 512
                or type(checksum) is not bytes
                or not hmac.compare_digest(checksum, _digest(row['id'], revision, text))):
            raise ValueError
        document = None if text == 'null' else normalize(json.loads(text))
        if json.dumps(document, sort_keys=True, separators=(',', ':')) != text:
            raise ValueError
        return revision, document
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_hours') from None


def store(conn, key, revision, document):
    from . import grants as vpn_grants

    version = vpn_grants._schema(conn)
    if version == vpn_grants._SCHEMA:
        vpn_grants._upgrade_policies(conn)
    if version != vpn_grants._HOURS_SCHEMA:
        conn.execute('ALTER TABLE grants ADD COLUMN hours_revision INTEGER NOT NULL DEFAULT 0')
        conn.execute('ALTER TABLE grants ADD COLUMN hours_policy TEXT')
        conn.execute('ALTER TABLE grants ADD COLUMN hours_digest BLOB')
        conn.execute("UPDATE meta SET value=? WHERE key='schema'", (vpn_grants._HOURS_SCHEMA,))
    text = json.dumps(document, sort_keys=True, separators=(',', ':'))
    updated = conn.execute('UPDATE grants SET hours_policy=?,hours_revision=?,hours_digest=? '
                           "WHERE id=? AND state='active' AND hours_revision=?",
                           (text, revision + 1, _digest(key, revision + 1, text), key, revision))
    if updated.rowcount != 1:
        raise VpnError('plan_changed')


def window(document, now):
    """Return the current or next nonempty UTC interval, indexed by its local opening weekday."""
    try:
        zone = scheduler._tz(document['timezone'])
        days = document['days']
        start, end = document['window'].split('-')
        first = datetime.fromtimestamp(now, timezone.utc).astimezone(zone).date() - timedelta(days=1)
        opening = scheduler.parse_hhmm(start)
        closing = 1440 if end == '24:00' else scheduler.parse_hhmm(end)
        if closing <= opening:
            closing += 1440
        # A weekly opening can disappear completely in a spring clock gap.
        for offset in range(16):
            day = first + timedelta(days=offset)
            if _DAYS[day.weekday()] not in days:
                continue
            left = scheduler._boundary(zone, day, opening, which='start').timestamp()
            right = scheduler._boundary(zone, day, closing, which='end').timestamp()
            if right > max(left, now):
                return int(left), int(right)
    except (scheduler.ScheduleError, OverflowError, OSError, TypeError, ValueError, AttributeError):
        pass
    raise VpnError('invalid_hours')


def deadline(conn, device, document, now, *, session=None, started=None):
    """Charge the open duration of earlier dedicated ports, even after a reconnect."""
    if document is None:
        return None
    left, right = window(document, now)
    if left > now or (session is not None and (type(started) is not int or not left <= started <= now)):
        raise VpnError('outside_hours')
    remaining = document['minutes'] * 60
    # DeviceUsageStore admits at most one open session per device. A delayed
    # settlement of an already closed port belongs to its original window.
    for row in conn.execute(
        "SELECT session_id,started_at,ended_at,state FROM sessions WHERE device_id=? "
        "AND source_kind='local_gateway' AND started_at>=? AND started_at<?",
        (device, left, right),
    ):
        if row['session_id'] == session:
            continue
        begin, end = row['started_at'], row['ended_at']
        if (row['state'] not in ('settled', 'incomplete') or type(begin) is not int
                or type(end) is not int or not left <= begin <= end <= now):
            raise VpnError('time_unavailable')
        # Epoch counters have whole-second precision. Charge any partial
        # final second so rapid reconnects cannot produce free time.
        remaining -= end - begin + 1
        if remaining <= 0:
            raise VpnError('time_exhausted')
    cutoff = min(right, (now if session is None else started) + remaining)
    if not now < cutoff:
        raise VpnError('time_exhausted')
    return cutoff


def _report(document, now):
    if document is None:
        return None
    left, right = window(document, now)
    return dict(document, window_opens_at=left, window_closes_at=right, inside_window=left <= now < right)


def _time_balance(conn, key, document, expiry, now, active):
    if document is None:
        return dict(state='unrestricted')
    opened = dict(session=active['session_id'], started=active['started_at']) if active else {}
    try:
        end = min(deadline(conn, key, document, now, **opened), expiry)
    except VpnError as exc:
        if exc.code in ('outside_hours', 'time_exhausted'):
            return dict(state=exc.code, remaining_seconds=0)
        raise
    return dict(state='session_open' if active else 'no_open_session',
                remaining_seconds=max(0, int(end - now)), cutoff=int(end))


def _balance(data, key, document, expiry):
    """Read the listener-time ceiling separately from the grant transaction."""
    from . import usage as device_usage

    if document is None:
        return dict(state='unrestricted')
    try:
        meter = device_usage.DeviceUsageStore(data, read_only=True)
        with meter._transaction(write=False) as conn:
            now, rolled = meter._tick(conn, write=False)
            if rolled:
                raise VpnError('clock_rollback')
            policy = conn.execute("SELECT expires_at FROM device_policies WHERE device_id=? "
                                  "AND state='active' AND limit_source='measured' "
                                  "AND (expires_at IS NULL OR expires_at>?)", (key, now)).fetchone()
            if policy is None:
                return dict(state='measured_policy_required')
            active = conn.execute("SELECT session_id,started_at FROM sessions WHERE device_id=? "
                                  "AND state='open' AND source_kind='local_gateway'", (key,)).fetchall()
            if len(active) > 1:
                raise VpnError('time_unavailable')
            return _time_balance(conn, key, document, min(expiry, policy['expires_at'] or expiry),
                                 now, active[0] if active else None)
    except VpnError as exc:
        return dict(state='measured_policy_required' if exc.code == 'not_created' else 'time_unavailable')


def _metered(conn, meter, row, live, now):
    """Use the same charged buckets as port admission, or the live pinned balance."""
    from . import usage as device_usage

    key = row['id']
    policy = conn.execute("SELECT expires_at,period,limit_bytes FROM device_policies WHERE device_id=? "
                          "AND state='active' AND limit_source='measured' "
                          "AND (expires_at IS NULL OR expires_at>?)", (key, now)).fetchone()
    if policy is None:
        return
    active = conn.execute("SELECT session_id,started_at,meter_id FROM sessions WHERE device_id=? "
                          "AND state='open' AND source_kind='local_gateway' LIMIT 2", (key,)).fetchall()
    if len(active) > 1:
        raise VpnError('time_unavailable')
    current = active[0] if active else None
    if current and (not live or live['id'] != key or live['session'] != current['session_id']
                    or live['meter'] != current['meter_id'] or live['revision'] != row['revision']):
        # A previous or foreign process can have an unsettled session. Never
        # report its missing counters as a fresh allowance or a measured zero.
        raise VpnError('time_unavailable')
    expiry = min(row['expires_at'], policy['expires_at'] or row['expires_at'])
    times = _time_balance(conn, key, row['hours'], expiry, now, current)
    if current and live['seconds'] is not None:
        if live['seconds'] <= 0:
            times = dict(state='time_exhausted', remaining_seconds=0)
        elif 'remaining_seconds' in times:
            times['remaining_seconds'] = min(times['remaining_seconds'], math.ceil(live['seconds']))
    if current:
        # The listener already deducted settled traffic at admission. Adding
        # in-flight bytes a second time would report a false exhaustion.
        remaining = live['bytes']
    elif policy['limit_bytes'] is None:
        remaining = None
    else:
        limit = policy['limit_bytes']
        if type(limit) is not int or not 1 <= limit <= device_usage.MAX_BYTES:
            raise VpnError('invalid_limit')
        start, end = device_usage.period_window(now, policy['period'])
        measured, _ = meter._evaluate_buckets_for_budget(conn, key, start, end, 'measured')
        charged = measured['total_bytes'] + measured['unfinished_bytes'] + measured['overlap_bytes']
        remaining = max(0, limit - charged)
    if remaining is not None and (type(remaining) is not int or not 0 <= remaining <= device_usage.MAX_BYTES):
        raise VpnError('invalid_limit')
    row.update(time_budget=times, traffic=dict(state='unlimited' if remaining is None else 'measured',
                                              remaining_bytes=remaining, live=current is not None))
    if times['state'] == 'time_exhausted':
        row['alerts'].append('time')
    if remaining == 0:
        row['alerts'].append('traffic')


def overview(data, *, clock, live):
    """Read persisted single-access grants without requiring a running subscription server."""
    from . import usage as device_usage, grants as vpn_grants

    rows = []
    try:
        grants = vpn_grants.GrantStore(data, read_only=True, clock=clock)
    except VpnError as exc:
        if exc.code == 'not_created':
            return rows
        raise
    with grants._transaction(write=False) as conn:
        now, rolled = grants._tick(conn, write=False)
        if rolled:
            raise VpnError('clock_rollback')
        records = conn.execute("SELECT * FROM grants WHERE state='active' AND expires_at>? "
                               "ORDER BY expires_at,id LIMIT ?", (now, vpn_grants.MAX_ACTIVE + 1)).fetchall()
        if len(records) > vpn_grants.MAX_ACTIVE:
            raise VpnError('store_unavailable')
        for record in records:
            try:
                _selection(record)
            except VpnError:
                continue
            revision, document = read(record)
            expiry = record['expires_at']
            if type(expiry) not in (int, float) or not now < expiry <= 253402300799:
                raise VpnError('store_unavailable')
            rows.append(dict(id=vpn_grants._grant_id(record['id']), revision=revision, expires_at=int(expiry),
                             hours=_report(document, now), time_budget=dict(state='measured_policy_required'),
                             traffic=dict(state='unconfigured'), alerts=[]))
    if not rows:
        return rows
    try:
        meter = device_usage.DeviceUsageStore(data, read_only=True, clock=clock)
        with meter._transaction(write=False) as conn:
            now, rolled = meter._tick(conn, write=False)
            if rolled:
                raise VpnError('clock_rollback')
            for row in rows:
                try:
                    _metered(conn, meter, row, live, now)
                except (VpnError, TypeError, ValueError, OverflowError):
                    row.update(time_budget=dict(state='time_unavailable'), traffic=dict(state='unavailable'))
    except VpnError as exc:
        if exc.code != 'not_created':
            raise
    return rows


def _selection(row):
    from . import grants as vpn_grants

    try:
        key, = vpn_grants._keys(row['selection'])
        if (len(key) != 4 or type(key[3]) is not str or not re.fullmatch('[a-f0-9]{64}', key[3])):
            raise ValueError
        vpn_grants._checked_policy(row)
    except (TypeError, ValueError, KeyError, RecursionError):
        raise VpnError('invalid_selection') from None


def action(args):
    """Read, plan or commit a single-grant time policy. No paths or labels in the response."""
    from . import grants as vpn_grants

    key = vpn_grants._grant_id(args.id)
    supplied = any(getattr(args, field) is not None for field in ('timezone', 'days', 'window', 'minutes'))
    if ((args.clear and supplied) or (args.confirm is not None and not (supplied or args.clear))
            or (supplied and args.window is None and args.minutes is None)):
        raise VpnError('invalid_request')
    document = None
    if supplied:
        days = args.days if args.days is not None else 'all'
        values = {'all': _DAYS, 'weekdays': _DAYS[:5], 'weekend': _DAYS[5:]}
        document = normalize(dict(timezone=args.timezone, days=values.get(days, days.split(',')),
                                  window=args.window if args.window is not None else '00:00-24:00',
                                  minutes=args.minutes if args.minutes is not None else 1440))
    applying = args.confirm is not None
    grants = vpn_grants.GrantStore(args.data, read_only=not applying, existing_only=True)
    if not (supplied or args.clear):
        row = grants._active_grant(key)
        _selection(row)
        revision, previous = read(row)
        return dict(ok=True, scope='personal_listener', id=key, revision=revision,
                    expires_at=int(row['expires_at']), current=_report(previous, grants._now()),
                    time_budget=_balance(args.data, key, previous, row['expires_at']))
    return revise(grants, key, document, confirm=args.confirm)


def revise(grants, key, document, *, confirm=None, expected_revision=None, before_commit=None):
    """Shared CLI and Desktop transaction. None explicitly removes a schedule."""
    from . import grants as vpn_grants

    key = vpn_grants._grant_id(key)
    if document is not None:
        document = normalize(document)
    applying = confirm is not None
    with grants._transaction(write=applying) as conn:
        now, rolled = grants._tick(conn, write=applying)
        if rolled:
            raise VpnError('clock_rollback')
        row = conn.execute('SELECT * FROM grants WHERE id=?', (key,)).fetchone()
        if (row is None or row['state'] != 'active' or type(row['expires_at']) not in (int, float)
                or not math.isfinite(row['expires_at']) or row['expires_at'] <= now):
            raise VpnError('not_active')
        _selection(row)
        revision, previous = read(row)
        if expected_revision is not None and revision != expected_revision:
            raise VpnError('plan_changed')
        report = dict(ok=True, id=key, revision=revision, expires_at=int(row['expires_at']),
                      current=_report(previous, now), scope='personal_listener')
        if previous == document:
            raise VpnError('plan_changed' if applying else 'unchanged')
        stamp = int(now)
        if applying:
            match = re.fullmatch(r'([0-9]{1,12})\.([0-9a-f]{64})', confirm)
            if not match:
                raise VpnError('invalid_confirmation')
            stamp = int(match[1])
            if not 0 <= now - stamp < _REVIEW_SECONDS:
                raise VpnError('preview_expired')
        report.update(proposed=_report(document, now), review_expires_at=stamp + _REVIEW_SECONDS,
                      reconnect_required=True)
        digest = hashlib.sha256(b'pwb-listener-hours-review-v1\0' + os.fsencode(grants._path))
        digest.update(json.dumps(report, sort_keys=True, separators=(',', ':')).encode('ascii'))
        for field in row.keys():
            value = row[field]
            binary = value if type(value) is bytes else json.dumps(value).encode('ascii')
            digest.update(hashlib.sha256(binary).digest())
        confirmation = f'{stamp}.{digest.hexdigest()}'
        if not applying:
            return dict(report, applied=False, confirmation=confirmation)
        if not hmac.compare_digest(confirmation, confirm):
            raise VpnError('plan_changed')
        store(conn, key, revision, document)
        grants._log(conn, now, key, 'hours_cleared' if document is None else 'hours_set')
        if before_commit is not None:
            before_commit()
        if not 0 <= grants._now() - stamp < _REVIEW_SECONDS:
            raise VpnError('preview_expired')
        return dict(report, applied=True, revision=revision + 1, current=report['proposed'])
