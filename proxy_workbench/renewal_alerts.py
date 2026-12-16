"""Renewal alerts across open private proxy stores.

The anonymous summary reads no IDs. The owner panel separately uses
reminder_dates() to locate an access by ID. Both paths are read-only and
offline. Neither needs provider names, URLs, endpoints, notes or secrets.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
import re
import sqlite3
import time

from . import personal_history as history, purchase_history


DEFAULT_DAYS = 7
MIN_DAYS = 1
MAX_DAYS = 366
STATUSES = purchase_history._RENEWAL_STATES
FIELDS = ('days', 'due', *STATUSES, 'unknown_expiry', 'expired')
_ISO_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')


class RenewalAlertError(purchase_history.PurchaseError):
    """Fixed error code only; never echoes inputs or stored data."""


def _parse_expiry(value):
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _due_state(rev, added, rotated, checked, status, trimmed, raw, since, now):
    if type(rev) is not int or rev < 1 or not history._number(added):
        return 'incomplete'
    start = rotated if rev > 1 else added
    if (not history._number(start) or not added <= start <= now
            or (trimmed is not None and (not history._number(trimmed) or trimmed >= since))):
        return 'incomplete'
    if raw is None or raw == '':
        if checked is not None and not history._number(checked):
            return 'incomplete'
        legacy = history._legacy_event(rev, rotated, checked, status, None, None)
        events = [legacy] if legacy and legacy.at <= now else []
    else:
        try:
            events = [event for event in history._events(raw) if event.at <= now]
        except (ValueError, TypeError, RecursionError, OverflowError):
            return 'incomplete'
    access = dict(
        revision=rev,
        added=added,
        rotated=rotated if history._number(rotated) else None,
        trimmed=trimmed,
        events=events,
    )
    return purchase_history._renewal_state(access, since, now)


def _snapshot_connections(connections):
    if isinstance(connections, (str, bytes, bytearray)) or not isinstance(connections, (Mapping, Iterable)):
        raise RenewalAlertError('invalid_request')
    items = connections.values() if isinstance(connections, Mapping) else connections
    try:
        return tuple(dict.fromkeys(conn for conn in items if conn is not None))
    except TypeError:
        raise RenewalAlertError('invalid_request') from None


def _scan_connection(conn, first_date, last_date, since, now, counts):
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name IN ('personal','accesses','personal_history')"
            )
        }
        if 'personal' not in tables or 'accesses' not in tables:
            raise RenewalAlertError('invalid_storage')
        has_history = 'personal_history' in tables
        if has_history:
            sql = """SELECT p.revision, a.created_at, a.rotated_at, p.expires, p.checked_at, p.status,
                            h.trimmed_at,
                            CASE WHEN length(CAST(h.events AS BLOB)) > ? THEN 'invalid' ELSE h.events END
                     FROM personal p
                     JOIN accesses a ON a.id = p.id
                     LEFT JOIN personal_history h
                            ON h.id = p.id
                           AND h.revision = p.revision
                           AND typeof(p.expires) = 'text'
                           AND p.expires GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                           AND p.expires BETWEEN ? AND ?
                     WHERE p.revision = a.access_revision
                       AND p.status != 'delete_pending'"""
            params = (history.MAX_HISTORY_BYTES * 4, first_date, last_date)
        else:
            sql = """SELECT p.revision, a.created_at, a.rotated_at, p.expires, p.checked_at, p.status,
                            NULL, NULL
                     FROM personal p
                     JOIN accesses a ON a.id = p.id
                     WHERE p.revision = a.access_revision
                       AND p.status != 'delete_pending'"""
            params = ()
        for row in conn.execute(sql, params):
            rev, added, rotated, expires_raw, checked, status, trimmed, raw = row
            expires = _parse_expiry(expires_raw)
            if expires is None:
                counts['unknown_expiry'] += 1
            elif expires < first_date:
                counts['expired'] += 1
            elif expires <= last_date:
                counts[_due_state(rev, added, rotated, checked, status, trimmed, raw, since, now)] += 1
    except sqlite3.Error:
        raise RenewalAlertError('invalid_storage') from None


def summarize(connections, *, days=DEFAULT_DAYS, now=None):
    """Return an anonymous renewal summary across active entries in open stores."""
    now = time.time() if now is None else now
    if not history._number(now):
        raise RenewalAlertError('invalid_time')
    try:
        first_date, last_date, since = purchase_history._renewal_window(now, days)
    except purchase_history.PurchaseError as exc:
        raise RenewalAlertError(exc.code) from None
    conns = _snapshot_connections(connections)
    counts = Counter()
    for conn in conns:
        _scan_connection(conn, first_date, last_date, since, now, counts)
    due = sum(counts[key] for key in STATUSES)
    return {
        'days': days,
        'due': due,
        **{key: counts[key] for key in STATUSES},
        'unknown_expiry': counts['unknown_expiry'],
        'expired': counts['expired'],
    }


# This is an owner-only projection for the desktop's per-record reminders.
# The anonymous summarize() path above never reads identifiers.
OVERDUE_DAYS = 7


def reminder_dates(connections, *, days, now):
    """Yield current-revision owner references and UTC dates. Caller holds the desk lock."""
    first, last, _ = purchase_history._renewal_window(now, days)
    today = date.fromisoformat(first).toordinal()
    earliest = date.fromordinal(today - OVERDUE_DAYS).isoformat()
    query = """SELECT p.id, p.revision, p.expires
               FROM personal AS p JOIN accesses AS a ON p.id=a.id
               WHERE p.revision=a.access_revision AND p.status!='delete_pending'
                 AND typeof(p.expires)='text' AND p.expires BETWEEN ? AND ?"""
    for storage in ('session', 'system', 'file'):
        conn = connections.get(storage)
        if conn is None:
            continue
        for identifier, revision, raw in conn.execute(query, (earliest, last)):
            expiry = _parse_expiry(raw)
            if (expiry is None or type(revision) is not int or not 1 <= revision <= 2**53 - 1
                    or type(identifier) is not str or not re.fullmatch('acc_[a-f0-9]{24}', identifier)):
                continue
            yield storage, identifier, revision, expiry, date.fromisoformat(expiry).toordinal() - today
