"""Watch the active publication's available addresses and raise local health alerts.

Optional and separate from the GUI, scheduler and exporter. It reads
``exports/current.json`` and the matching verified generation, counts rows
whose ``valid_until`` is still in the future, and keeps a small alert state in
the data directory. If the Workbench database exists, it also reads (never
writes) recent schedule runs and reports schedules that missed or failed
runs in a row, by the same rule as the GUI's alerts.
Output is JSON lines on stdout. With ``--send`` the same
alert events are POSTed to a loopback receiver through :mod:`export_events`.
With ``--notify`` they are also shown as local desktop notifications through
:mod:`native_alerts`; ``--dry-run`` prints those notifications instead.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from contextlib import closing, contextmanager
import hashlib
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import sys
import time

from proxy_workbench.base import admission as core
from proxy_workbench.base.held import patiently
from proxy_workbench.proxies.export import events, service as exportsvc
from . import native_alerts
from proxy_workbench.base.maintenance import exclusive_lock


WEBHOOK_ENV = 'PROXY_WORKBENCH_POOL_ALERT_WEBHOOK'
STATE_FILE = 'pool-alerts.json'
LOCK = 'pool-alerts.lock'
STATE_VERSION = 1
POLL_SECONDS = 30
REMIND_SECONDS = 3600
RETRY_SECONDS = 30
MAX_PENDING = 16
HEALTHY, BELOW, UNAVAILABLE, CORRUPT = 'healthy', 'below', 'unavailable', 'corrupt'
STATES = (HEALTHY, BELOW, UNAVAILABLE, CORRUPT)
_EVENTS = ('alert', 'reminder', 'recovered')
MISSED = 'missed'
_KEYS = frozenset({'version', 'state', 'available', 'minimum', 'since', 'notified_at', 'pending', 'dropped'})
# Optional keys, so older files stay valid: NATIVE appears once ``--notify``
# has been used, SCHEDULES once the database could be read.
NATIVE, SCHEDULES = 'native', 'schedules'
DATABASE = 'proxies.sqlite3'
#: Consecutive missed or unsuccessful runs that raise ``missed``. Same as the GUI.
MISSED_RUNS = 2
MAX_SCHEDULES = 1024
_UNFINISHED = ('requested', 'queued', 'running', 'paused')
_UNSUCCESSFUL = ('failed', 'skipped', 'timed_out')


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


class Publication:
    """Read the active publication. Unchanged generations are not hashed again."""

    def __init__(self, root):
        self.root = root
        self._cache = None

    def check(self, now):
        """Return ``(state, available)``. ``available`` is ``None`` unless it was counted."""
        try:
            pointer = events._pointer(self.root)
        except OSError:
            return UNAVAILABLE, None
        except (ValueError, TypeError, KeyError, RecursionError):
            return CORRUPT, None
        if pointer is None:
            return UNAVAILABLE, None
        folder = self.root / 'generations' / pointer['generation']
        try:
            if not os.path.lexists(folder):
                # A pruned or never-written generation, not a damaged one.
                return UNAVAILABLE, None
            starts, deadlines, expires_at = self._deadlines(pointer)
        except FileNotFoundError:
            # Removed while being read, or a damaged generation.
            return (CORRUPT if os.path.lexists(folder) else UNAVAILABLE), None
        except OSError:
            return UNAVAILABLE, None
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            self._cache = None
            return CORRUPT, None
        if expires_at is not None and expires_at <= now:
            # The whole set has passed its own lifetime.
            return BELOW, 0
        # A clock rollback can move measurements into the future. Both
        # boundaries are inclusive in the searches, giving [start, end).
        return None, bisect_right(starts, now) - bisect_right(deadlines, now)

    def _deadlines(self, pointer):
        folder, status = events._status(self.root, pointer)
        manifest = status['manifest']
        allowed = exportsvc._REPORT_FILES
        # Validate names before using them as paths, even for lstat.
        if not isinstance(manifest, dict) or not allowed <= manifest.keys() <= allowed | {'singbox.json'}:
            raise ValueError
        # Generations are immutable. Re-verify only if the pointer or any
        # manifest file's identity changes.
        signature = (json.dumps(pointer, sort_keys=True), status['exported'], tuple(
            (name, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
            for name in sorted(manifest) for info in [(folder / name).lstat()]))
        if self._cache and self._cache[0] == signature:
            return self._cache[1]
        events._verify_files(folder, status)
        path = folder / 'ranked.json'
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError
        raw = patiently(path.read_bytes)
        # Bind the parsed bytes to the verified checksum.
        if hashlib.sha256(raw).hexdigest() != manifest['ranked.json'].get('sha256'):
            raise ValueError
        rows = exportsvc._summary_records(raw)
        if rows is None:
            rows = json.loads(raw.decode('utf-8'))
        if not isinstance(rows, list) or len(rows) != status['exported']:
            raise ValueError
        starts, deadlines = [], []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError
            checked, until = core._number(row.get('checked_at')), core._number(row.get('valid_until'))
            if checked is not None and until is not None and checked < until:
                starts.append(checked)
                deadlines.append(until)
        starts.sort()
        deadlines.sort()
        expires_at = status.get('expires_at')
        if expires_at is not None and not _number(expires_at):
            raise ValueError
        result = (starts, deadlines, None if expires_at is None else float(expires_at))
        self._cache = (signature, result)
        return result


def health(reading, minimum):
    state, available = reading
    if state is None:
        state = HEALTHY if available >= minimum else BELOW
    return state, available


def _valid_state(data):
    """Strictly validate the saved alert state. Anything else is a local state error."""
    def stamp(value):
        return type(value) is int and 0 <= value < 2**53

    def count(value):
        return value is None or (type(value) is int and 0 <= value < 2**53)

    if (not isinstance(data, dict) or data.get('version') != STATE_VERSION
            or not _KEYS <= set(data) <= _KEYS | {NATIVE, SCHEDULES}):
        return False
    refs = data.get(SCHEDULES, [])
    if (not isinstance(refs, list) or len(refs) > MAX_SCHEDULES or refs != sorted(set(refs))
            or not all(isinstance(ref, str) and _hex(ref, 24) for ref in refs)):
        return False
    if (data['state'] not in STATES or not count(data['available']) or type(data['minimum']) is not int
            or data['minimum'] < 1 or not stamp(data['since'])
            or not (data['notified_at'] is None or stamp(data['notified_at']))
            or not count(data['dropped']) or data['dropped'] is None
            or not isinstance(data['pending'], list) or len(data['pending']) > MAX_PENDING):
        return False
    for item in data['pending']:
        if (not isinstance(item, dict) or set(item) != {'key', 'body', 'attempts', 'next_at'}
                or not isinstance(item['key'], str) or not _hex(item['key'], 64)
                or type(item['attempts']) is not int or not 0 <= item['attempts'] < 2**31
                or not stamp(item['next_at']) or not (_valid_body(item['body']) or _valid_missed(item['body']))):
            return False
    native = data.get(NATIVE, [])
    if not isinstance(native, list) or len(native) > MAX_PENDING:
        return False
    for index, item in enumerate(native):
        if (not isinstance(item, dict) or set(item) != {'body', 'attempts', 'next_at'}
                or type(item['attempts']) is not int or not 0 <= item['attempts'] < 2**31
                or not stamp(item['next_at'])
                or not (_valid_body(item['body']) or _valid_missed(item['body'])
                        or (index == 0 and _valid_dropped(item['body'])))):
            return False
    return True


def _hex(value, length):
    return len(value) == length and all(c in '0123456789abcdef' for c in value)


def _valid_missed(body):
    return (isinstance(body, dict) and set(body) == {'event', 'count', 'total', 'at'} and body['event'] == MISSED
            and type(body['count']) is int and type(body['total']) is int
            and 1 <= body['count'] <= body['total'] <= MAX_SCHEDULES and type(body['at']) is int)


def _valid_dropped(body):
    """A summary of native notifications dropped from a full queue. Only ever first."""
    return (isinstance(body, dict) and set(body) == {'event', 'count', 'at'} and body['event'] == 'dropped'
            and type(body['count']) is int and 2 <= body['count'] < 2**31 and type(body['at']) is int)


def _valid_body(body):
    return (isinstance(body, dict) and set(body) == {'event', 'state', 'previous', 'available', 'minimum',
                                                       'since', 'at'}
            and body['event'] in _EVENTS and body['state'] in STATES
            and (body['previous'] is None or body['previous'] in STATES)
            and (body['available'] is None or (type(body['available']) is int and body['available'] >= 0))
            and type(body['minimum']) is int and body['minimum'] >= 1
            and type(body['since']) is int and type(body['at']) is int)


def load_state(path):
    if path.is_symlink():
        raise ValueError
    def _read():
        if path.is_symlink():
            raise ValueError
        return path.read_bytes()
    try:
        raw = patiently(_read)
    except FileNotFoundError:
        return None
    if len(raw) > 1024 * 1024:
        raise ValueError
    data = json.loads(raw.decode('utf-8'))
    if not _valid_state(data):
        raise ValueError
    return data


def save_state(path, data):
    if path.is_symlink():
        raise ValueError
    temporary = path.with_name(path.name + '.tmp')
    if temporary.is_symlink():
        raise ValueError
    def _open_temp():
        if temporary.is_symlink():
            raise ValueError
        return temporary.open('wb')
    with patiently(_open_temp) as handle:
        handle.write(json.dumps(data, sort_keys=True).encode('ascii'))
        handle.flush()
        os.fsync(handle.fileno())
    def _replace():
        if path.is_symlink() or temporary.is_symlink():
            raise ValueError
        os.replace(temporary, path)
    patiently(_replace)


def _enqueue_native(items, body, at):
    """Append to the native queue. On overflow the oldest events become one ``dropped`` summary."""
    items.append(dict(body=body, attempts=0, next_at=at))
    if len(items) <= MAX_PENDING:
        return
    head = items[0]
    if head['body']['event'] == 'dropped':
        del items[1]
        items[0] = dict(head, body=dict(head['body'], count=head['body']['count'] + 1))
    else:
        # The summary takes the two oldest slots and keeps their retry schedule.
        items[:2] = [dict(head, body=dict(event='dropped', count=2, at=head['body']['at']))]


def advance(saved, state, available, minimum, now, queue, native=False):
    """Apply one health reading. Return the new state and the events to report.

    ``queue`` appends events to the delivery queue and ``native`` to the
    native notification queue. Without them, events are only reported on
    stdout. Both queues get the same deduplicated events.
    """
    at = int(now)
    data = dict(saved) if saved else dict(version=STATE_VERSION, state=None, available=None,
                                          minimum=minimum, since=at, notified_at=None, pending=[], dropped=0)
    data['pending'] = list(data['pending'])
    if native:
        data[NATIVE] = list(data.get(NATIVE, []))
    previous = data['state']
    first = saved is None
    kind = None
    if previous != state:
        data['since'] = at
        if state != HEALTHY:
            kind = 'alert'
        elif not first:
            kind = 'recovered'
    elif state != HEALTHY and (data['notified_at'] is None or at - data['notified_at'] >= REMIND_SECONDS):
        held = (data['pending'] if queue else []) + (data[NATIVE] if native else [])
        undelivered = any(item['body'].get('state') == state for item in held)
        # A queued alert for this state stands in for the reminder.
        kind = None if undelivered else 'reminder'
        if kind is None:
            data['notified_at'] = at
    data.update(state=state, available=available, minimum=minimum)
    if kind is None:
        return data, [], first
    data['notified_at'] = at
    body = dict(event=kind, state=state, previous=previous, available=available, minimum=minimum,
                since=data['since'], at=at)
    _enqueue(data, body, at, queue, native)
    return data, [body], first


def _enqueue(data, body, at, queue, native):
    """Add ``body`` to each enabled queue of ``data`` (already copied by the caller)."""
    if queue:
        data['pending'].append(dict(key=secrets.token_hex(32), body=body, attempts=0, next_at=at))
        overflow = len(data['pending']) - MAX_PENDING
        if overflow > 0:
            del data['pending'][:overflow]
            data['dropped'] += overflow
    if native:
        _enqueue_native(data[NATIVE], body, at)


def missed_schedules(data_dir):
    """Return sorted references of enabled schedules that missed or failed runs in a row.

    The rule and the queries are those of the GUI's schedule alerts: the latest
    run's ``missed`` count, or the two latest finished runs all unsuccessful.
    A reference is a hash of the schedule's id and timing, never the id itself.
    ``None`` means unknown: no database, or it could not be read. The database
    is opened read-only and never written.
    """
    path = data_dir / DATABASE
    if path.is_symlink() or not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True, timeout=2)) as conn:
            conn.execute('BEGIN')
            schedules = {row[0]: [row[0], *row[1:]] for row in conn.execute(
                'SELECT id,pool_id,kind,interval_minutes,timezone FROM schedules '
                'WHERE enabled=1 AND paused=0 ORDER BY id')}
            missed, recent = {}, {}
            for name, state, count in conn.execute(
                    'SELECT schedule_id,state,missed FROM schedule_run ORDER BY rowid DESC LIMIT 512'):
                if name not in schedules:
                    continue
                if name not in recent:
                    recent[name] = []
                    missed[name] = count or 0
                if len(recent[name]) < MISSED_RUNS and state not in _UNFINISHED:
                    recent[name].append(state)
        flagged = set()
        for name, states in recent.items():
            if (type(missed[name]) is int and missed[name] >= MISSED_RUNS) or (
                    len(states) == MISSED_RUNS and all(state in _UNSUCCESSFUL for state in states)):
                value = json.dumps(['schedule', *schedules[name]], separators=(',', ':'))
                flagged.add(hashlib.sha256(value.encode('utf-8')).hexdigest()[:24])
        return sorted(flagged)[:MAX_SCHEDULES]
    except (sqlite3.Error, TypeError, ValueError, UnicodeError, OSError):
        return None


def advance_schedules(data, refs, now, queue, native=False):
    """Raise ``missed`` once when schedules start missing runs. Return ``(data, events)``.

    The first readable observation is a quiet baseline, as in the GUI. A
    schedule raises again only after it has recovered. Unknown readings
    (``refs is None``) change nothing.
    """
    if refs is None:
        return data, []
    previous = data.get(SCHEDULES)
    if previous == refs:
        return data, []
    data = dict(data, **{SCHEDULES: refs})
    new = set(refs) - set(previous or ())
    if previous is None or not new:
        return data, []
    at = int(now)
    body = dict(event=MISSED, count=len(new), total=len(refs), at=at)
    data['pending'] = list(data['pending'])
    if native:
        data[NATIVE] = list(data.get(NATIVE, []))
    _enqueue(data, body, at, queue, native)
    return data, [body]


def _detail(body):
    """The log fields of a queued event: never more than event names and counts."""
    if body['event'] in (MISSED, 'dropped'):
        return dict(count=body['count'])
    return dict(state=body['state'])


def deliver(data, endpoint, now):
    """Post due events in order. Stop at the first failure to keep their order."""
    at = int(now)
    data = dict(data, pending=list(data['pending']))
    while data['pending']:
        item = data['pending'][0]
        if item['next_at'] > at:
            break
        try:
            status = events._post(endpoint, item['body'], item['key'])
        except (HTTPException, OSError):
            status = 0
        if 200 <= status < 300:
            data['pending'].pop(0)
            _log('delivered', event=item['body']['event'], status=status, **_detail(item['body']))
            continue
        attempts = item['attempts'] + 1
        delay = min(REMIND_SECONDS, RETRY_SECONDS * 2 ** min(attempts - 1, 16))
        data['pending'][0] = dict(item, attempts=attempts, next_at=at + delay)
        _log('delivery_failed', status=status, attempt=attempts, retry_in=delay)
        break
    return data


def notify(data, now, show, report=True):
    """Show due native notifications in order. Stop at the first failure to keep their order.

    ``show(body)`` returns ``True`` once the notification was handed to the
    system. A failed or raising adapter leaves the event queued for a retry.
    ``report=False`` (dry run) leaves the logging to ``show``.
    """
    at = int(now)
    items = list(data.get(NATIVE, []))
    data = dict(data, **{NATIVE: items})
    while items:
        item = items[0]
        if item['next_at'] > at:
            break
        try:
            shown = bool(show(item['body']))
        except Exception:  # noqa: BLE001 - an adapter failure must never lose the event
            shown = False
        body = item['body']
        if shown:
            items.pop(0)
            if report:
                _log('notified', event=body['event'], **_detail(body))
            continue
        attempts = item['attempts'] + 1
        delay = min(REMIND_SECONDS, RETRY_SECONDS * 2 ** min(attempts - 1, 16))
        items[0] = dict(item, attempts=attempts, next_at=at + delay)
        _log('notify_failed', event=body['event'], attempt=attempts, retry_in=delay)
        break
    return data


@contextmanager
def _checked_lock(path):
    if path.is_symlink():
        raise ValueError
    with exclusive_lock(path):
        yield


def run(data_dir, minimum, *, once, endpoint=None, interval=POLL_SECONDS, show=None, dry_run=False):
    """Watch the publication. ``show`` enables the native queue; ``dry_run`` never writes the state file."""
    state_path, lock_path = data_dir / STATE_FILE, data_dir / LOCK
    native = show is not None

    def persist(data):
        if not dry_run:
            save_state(state_path, data)
        return data

    publication = Publication(data_dir / 'exports')
    with _checked_lock(lock_path):
        saved = load_state(state_path)
        if saved is None:
            _log('first_run', minimum=minimum)
        shown = None
        while True:
            now = time.time()
            state, available = health(publication.check(now), minimum)
            data, raised, first = advance(saved, state, available, minimum, now, endpoint is not None, native)
            data, missed = advance_schedules(data, missed_schedules(data_dir), now, endpoint is not None, native)
            if (state, available) != shown or once:
                _log('status', state=state, available=available, minimum=minimum)
                shown = state, available
            if first and not raised:
                _log('baseline', state=state)
            for body in raised:
                _log(body['event'], state=body['state'], previous=body['previous'],
                     available=body['available'], minimum=minimum)
            for body in missed:
                _log(MISSED, count=body['count'], total=body['total'])
            if data['dropped'] != (saved or {}).get('dropped', 0):
                _log('dropped', count=data['dropped'])
            # Persist queued events before any request, so a restart after a
            # lost response resends them with the same Idempotency-Key.
            if data != saved:
                saved = persist(data)
            if endpoint is not None and saved['pending']:
                data = deliver(saved, endpoint, now)
                if data != saved:
                    saved = persist(data)
            if native and saved.get(NATIVE):
                data = notify(saved, now, show, report=not dry_run)
                if data != saved:
                    saved = persist(data)
            if once:
                waiting = (endpoint is not None and saved['pending']) or (native and saved.get(NATIVE))
                return 1 if waiting else 0
            time.sleep(interval)


def _preview(body):
    title, text = native_alerts.message(body)
    _log('notify_preview', event=body['event'], title=title, text=text)
    return True


def _positive(low):
    def parse(value):
        number = int(value)
        if number < low:
            raise ValueError
        return number
    return parse


def main(argv=None):
    parser = events._Parser(prog='python -m proxy_workbench.pool_alerts', description=__doc__,
                            allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--data', type=Path, required=True, help='existing Workbench data directory')
    parser.add_argument('--min', type=_positive(1), required=True, dest='minimum',
                        help='alert when fewer than this many unexpired addresses are available')
    parser.add_argument('--once', action='store_true', help='check once and exit')
    parser.add_argument('--interval', type=_positive(5), default=POLL_SECONDS,
                        help=f'seconds between checks while watching (default {POLL_SECONDS})')
    parser.add_argument('--send', action='store_true', help=f'opt in to local delivery using {WEBHOOK_ENV}')
    parser.add_argument('--notify', action='store_true',
                        help='opt in to local desktop notifications (macOS, Linux notify-send, Windows)')
    parser.add_argument('--dry-run', action='store_true',
                        help='with --notify: print notifications instead of showing them; never writes the state')
    args = parser.parse_args(argv)
    if args.dry_run and (not args.notify or args.send):
        parser.error('--dry-run requires --notify and excludes --send')
    try:
        if not args.data.is_dir():
            raise ValueError
        endpoint = None
        if args.send:
            endpoint = events._endpoint(os.environ.get(WEBHOOK_ENV))
            if endpoint is None:
                _log('invalid_webhook')
                return 2
        show = None
        if args.notify:
            program = native_alerts.executable()
            if program is None:
                _log('notify_unavailable')
                return 2
            show = _preview if args.dry_run else (
                lambda body: native_alerts.show(program, *native_alerts.message(body)))
        return run(args.data, args.minimum, once=args.once, endpoint=endpoint, interval=args.interval,
                   show=show, dry_run=args.dry_run)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        _log('local_state_error')
        return 2


if __name__ == '__main__':
    sys.exit(main())
