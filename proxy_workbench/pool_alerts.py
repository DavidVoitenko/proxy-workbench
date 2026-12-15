"""Watch the active publication's available addresses and raise local health alerts.

Optional and separate from the GUI, scheduler and exporter. It reads
``exports/current.json`` and the matching verified generation, counts rows
whose ``valid_until`` is still in the future, and keeps a small alert state in
the data directory. Output is JSON lines on stdout. With ``--send`` the same
alert events are POSTed to a loopback receiver through :mod:`export_events`.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import secrets
import stat
import sys
import time

from . import core, export_events as events, exportsvc
from .maintenance import exclusive_lock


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
        raw = path.read_bytes()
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

    if not isinstance(data, dict) or data.get('version') != STATE_VERSION or set(data) != {
            'version', 'state', 'available', 'minimum', 'since', 'notified_at', 'pending', 'dropped'}:
        return False
    if (data['state'] not in STATES or not count(data['available']) or type(data['minimum']) is not int
            or data['minimum'] < 1 or not stamp(data['since'])
            or not (data['notified_at'] is None or stamp(data['notified_at']))
            or not count(data['dropped']) or data['dropped'] is None
            or not isinstance(data['pending'], list) or len(data['pending']) > MAX_PENDING):
        return False
    for item in data['pending']:
        if (not isinstance(item, dict) or set(item) != {'key', 'body', 'attempts', 'next_at'}
                or not isinstance(item['key'], str) or len(item['key']) != 64
                or any(c not in '0123456789abcdef' for c in item['key'])
                or type(item['attempts']) is not int or not 0 <= item['attempts'] < 2**31
                or not stamp(item['next_at']) or not _valid_body(item['body'])):
            return False
    return True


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
    try:
        raw = path.read_bytes()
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
    with temporary.open('wb') as handle:
        handle.write(json.dumps(data, sort_keys=True).encode('ascii'))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def advance(saved, state, available, minimum, now, queue):
    """Apply one health reading. Return the new state and the events to report.

    ``queue`` appends events to the delivery queue. Without it, events are
    only reported on stdout.
    """
    at = int(now)
    data = dict(saved) if saved else dict(version=STATE_VERSION, state=None, available=None,
                                          minimum=minimum, since=at, notified_at=None, pending=[], dropped=0)
    data['pending'] = list(data['pending'])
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
        undelivered = any(item['body']['state'] == state for item in data['pending'])
        # A queued alert for this state stands in for the reminder.
        kind = None if queue and undelivered else 'reminder'
        if kind is None:
            data['notified_at'] = at
    data.update(state=state, available=available, minimum=minimum)
    if kind is None:
        return data, [], first
    data['notified_at'] = at
    body = dict(event=kind, state=state, previous=previous, available=available, minimum=minimum,
                since=data['since'], at=at)
    if queue:
        data['pending'].append(dict(key=secrets.token_hex(32), body=body, attempts=0, next_at=at))
        overflow = len(data['pending']) - MAX_PENDING
        if overflow > 0:
            del data['pending'][:overflow]
            data['dropped'] += overflow
    return data, [body], first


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
            _log('delivered', event=item['body']['event'], state=item['body']['state'], status=status)
            continue
        attempts = item['attempts'] + 1
        delay = min(REMIND_SECONDS, RETRY_SECONDS * 2 ** min(attempts - 1, 16))
        data['pending'][0] = dict(item, attempts=attempts, next_at=at + delay)
        _log('delivery_failed', status=status, attempt=attempts, retry_in=delay)
        break
    return data


@contextmanager
def _checked_lock(path):
    if path.is_symlink():
        raise ValueError
    with exclusive_lock(path):
        yield


def run(data_dir, minimum, *, once, endpoint=None, interval=POLL_SECONDS):
    state_path, lock_path = data_dir / STATE_FILE, data_dir / LOCK
    publication = Publication(data_dir / 'exports')
    with _checked_lock(lock_path):
        saved = load_state(state_path)
        if saved is None:
            _log('first_run', minimum=minimum)
        shown = None
        while True:
            now = time.time()
            state, available = health(publication.check(now), minimum)
            data, raised, first = advance(saved, state, available, minimum, now, endpoint is not None)
            if (state, available) != shown or once:
                _log('status', state=state, available=available, minimum=minimum)
                shown = state, available
            if first and not raised:
                _log('baseline', state=state)
            for body in raised:
                _log(body['event'], state=body['state'], previous=body['previous'],
                     available=body['available'], minimum=minimum)
            if data['dropped'] != (saved or {}).get('dropped', 0):
                _log('dropped', count=data['dropped'])
            # Persist queued events before any request, so a restart after a
            # lost response resends them with the same Idempotency-Key.
            if data != saved:
                save_state(state_path, data)
                saved = data
            if endpoint is not None and saved['pending']:
                data = deliver(saved, endpoint, now)
                if data != saved:
                    save_state(state_path, data)
                    saved = data
            if once:
                return 1 if endpoint is not None and saved['pending'] else 0
            time.sleep(interval)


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
    args = parser.parse_args(argv)
    try:
        if not args.data.is_dir():
            raise ValueError
        endpoint = None
        if args.send:
            endpoint = events._endpoint(os.environ.get(WEBHOOK_ENV))
            if endpoint is None:
                _log('invalid_webhook')
                return 2
        return run(args.data, args.minimum, once=args.once, endpoint=endpoint, interval=args.interval)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        _log('local_state_error')
        return 2


if __name__ == '__main__':
    sys.exit(main())
