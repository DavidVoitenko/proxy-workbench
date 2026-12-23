"""In-app renewal reminders. No credential lookup, provider call or external notification."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
import time

from proxy_workbench.base import file_vault, route_policy
from ..own import desk as personal
from . import renewal_alerts as alerts


_FILE = 'renewal-panel.json'
_PAGE = 50
# The reminder window includes today. A payment due on Friday first
# appears on Tuesday, three full calendar days before the paid-through date.
_DEFAULT_WINDOW = 4
_MAX_MARKS = 8192
_MAX_BYTES = 1024 * 1024
_KEY = re.compile('[a-f0-9]{64}')
_VIEWS = ('active', 'snoozed', 'hidden')


class RenewalPanelError(ValueError):
    """The owner endpoint returns a fixed code without private context."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _read(path, today):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return dict(version=1, enabled=True, days=_DEFAULT_WINDOW, marks={})
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _MAX_BYTES
            or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        raw = stream.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise ValueError
    prefs = json.loads(raw.decode('ascii'), object_pairs_hook=route_policy.unique_fields)
    if (type(prefs) is not dict or set(prefs) != {'version', 'enabled', 'days', 'marks'}
            or type(prefs['version']) is not int or prefs['version'] != 1
            or type(prefs['enabled']) is not bool or type(prefs['days']) is not int
            or not alerts.MIN_DAYS <= prefs['days'] <= alerts.MAX_DAYS
            or type(prefs['marks']) is not dict or len(prefs['marks']) > _MAX_MARKS):
        raise ValueError
    for key, mark in list(prefs['marks'].items()):
        if (not _KEY.fullmatch(key) or type(mark) is not list or len(mark) != 2
                or mark[0] not in ('snoozed', 'hidden') or type(mark[1]) is not int
                or not 1 <= mark[1] <= date.max.toordinal()):
            raise ValueError
        if mark[1] <= today:
            del prefs['marks'][key]
    return prefs


def _write(path, prefs):
    if len(prefs['marks']) > _MAX_MARKS:
        raise RenewalPanelError('too_many_reminders')
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent, prefix='.renewal-', delete=False) as out:
            tmp = out.name
            out.write(json.dumps(prefs, sort_keys=True, separators=(',', ':')).encode('ascii'))
            out.flush()
            file_vault._durable_file(out.fileno())
        os.replace(tmp, path)
        tmp = None
        file_vault._sync_directory(path.parent)
    except OSError:
        raise RenewalPanelError('storage_failed') from None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


@contextmanager
def _connections(desk):
    # Mirror the existing anonymous report. Never create or unlock a store
    # to refresh a banner, even when the owner has not opened My proxies.
    if 'system' in desk._db or not desk.path.exists():
        yield desk._db
        return
    if desk.path.is_symlink() or not desk.path.is_file():
        raise ValueError
    with closing(sqlite3.connect(desk.path.absolute().as_uri() + '?mode=ro', uri=True, timeout=1)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        if (conn.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                or conn.execute('PRAGMA user_version').fetchone()[0] != 1):
            raise ValueError
        yield dict(desk._db, system=conn)


def _validate(payload):
    if type(payload) is not dict:
        raise RenewalPanelError('invalid_request')
    op = payload.get('action')
    fields = set(payload) - {'action'}
    if op == 'status' and not fields:
        return op
    if (op == 'list' and fields <= {'view', 'offset'} and payload.get('view', 'active') in _VIEWS
            and type(payload.get('offset', 0)) is int and 0 <= payload.get('offset', 0) < 2**31):
        return op
    if (op == 'settings' and fields == {'enabled', 'days'} and type(payload['enabled']) is bool
            and type(payload['days']) is int and alerts.MIN_DAYS <= payload['days'] <= alerts.MAX_DAYS):
        return op
    if type(payload.get('key')) is str and _KEY.fullmatch(payload['key']):
        if op in ('open', 'dismiss', 'restore') and fields == {'key'}:
            return op
        if (op == 'snooze' and fields == {'key', 'days'} and type(payload['days']) is int
                and payload['days'] in (1, 3, 7)):
            return op
    raise RenewalPanelError('invalid_request')


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(',', ':')).encode('ascii')).hexdigest()


def _report(desk, payload, op):
    path = desk.path.parent / _FILE
    now = time.time()
    today = datetime.fromtimestamp(now, timezone.utc).date().toordinal()
    prefs = _read(path, today)
    if op == 'settings':
        prefs.update(enabled=payload['enabled'], days=payload['days'])
        _write(path, prefs)
        return dict(saved=True)
    if op == 'status' and not prefs['enabled']:
        return dict(enabled=False, days=prefs['days'], active=0)
    session = getattr(desk, '_renewal_session', {})
    counts = dict.fromkeys(_VIEWS, 0)
    view = payload.get('view', 'active')
    rows = []
    with _connections(desk) as connections:
        for storage, identifier, revision, expires, remaining in alerts.reminder_dates(
                connections, days=prefs['days'], now=now):
            # A password rotation alone does not reopen a handled billing term.
            # A different expiration date is a different reminder.
            term = _digest('renewal-term/1', storage, identifier, expires)
            marks = session if storage == 'session' else prefs['marks']
            mark = marks.get(term)
            if mark and mark[1] <= today:
                mark = None
            state = mark[0] if mark else 'active'
            counts[state] += 1
            if op == 'status':
                continue
            # Recompute under the desk lock for every mutation and navigation.
            # A changed term, revision, disposition or UTC day invalidates old buttons.
            key = _digest('renewal-action/1', term, revision, mark, today)
            if op == 'list':
                if state == view:
                    until = date.fromordinal(mark[1]).isoformat() if state == 'snoozed' else None
                    rows.append(dict(key=key, storage=storage, expires=expires, remaining=remaining, until=until))
                continue
            if key != payload['key']:
                continue
            if op == 'open':
                return dict(id=identifier, storage=storage, revision=revision, expires=expires)
            if op == 'restore':
                marks.pop(term, None)
            elif op == 'dismiss':
                marks[term] = ['hidden', today + alerts.MAX_DAYS + alerts.OVERDUE_DAYS + 1]
            else:
                # A reminder due in the future must return by its due date.
                # Today's and recent past-due entries can return during the grace period.
                delay = min(payload['days'], remaining if remaining > 0 else remaining + alerts.OVERDUE_DAYS)
                if delay < 1:
                    raise RenewalPanelError('stale_record')
                marks[term] = ['snoozed', today + delay]
            if storage == 'session':
                desk._renewal_session = {k: v for k, v in session.items() if v[1] > today}
            else:
                _write(path, prefs)
            return dict(saved=True)
    if op == 'status':
        return dict(enabled=True, days=prefs['days'], active=counts['active'])
    if op != 'list':
        raise RenewalPanelError('stale_record')
    rows.sort(key=lambda row: (row['expires'], row['storage'], row['key']))
    offset = min(payload.get('offset', 0), (max(0, len(rows) - 1) // _PAGE) * _PAGE)
    return dict(enabled=prefs['enabled'], days=prefs['days'], counts=counts, view=view, offset=offset,
                items=rows[offset:offset + _PAGE], more=offset + _PAGE < len(rows))


def handler(app, payload):
    """Strict owner-only POST. No endpoint, label, vault reference or credential leaves this projection."""
    op = _validate(payload)
    desk = app.personal
    try:
        with desk.lock:
            if desk.closed:
                raise RenewalPanelError('unavailable')
            return _report(desk, payload, op)
    except RenewalPanelError:
        raise
    except (OSError, sqlite3.Error, TypeError, ValueError, RecursionError, OverflowError):
        raise RenewalPanelError('unavailable') from None
