"""One owner-approved, offline Webshare review schedule per private index.

The timer updates only a shortlist. A distinct owner action can copy selected
items into the regular Desktop queue. No timer path opens the vault or network.
"""
from __future__ import annotations

import ipaddress
import json
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit

from ..own import desk as personal
from . import sync as provider_sync
from . import replacement as review
from . import replacement_webshare as webshare
from .replacement import _Refused, _require

_TABLE = """CREATE TABLE IF NOT EXISTS provider_replacement_schedule(
    slot INTEGER PRIMARY KEY CHECK(slot=1), schedule_id TEXT NOT NULL,
    policy TEXT NOT NULL, plan_id INTEGER NOT NULL, minutes INTEGER NOT NULL,
    approved_at REAL NOT NULL, checked_at REAL NOT NULL, next_at REAL,
    revision TEXT, proposals TEXT NOT NULL)"""

_FIELDS = {
    'schedule-open': {'entries'},
    'schedule-save': {'policy', 'plan_id', 'minutes', 'revision'},
    'schedule-run': {'schedule_id'},
    'schedule-stop': {'schedule_id'},
    'schedule-keep': {'schedule_id', 'revision', 'item'},
    'schedule-queue': {'schedule_id', 'revision', 'order', 'previous_queue'},
}


def _saved(conn):
    if review._has_ledger(conn, 'provider_replacement_schedule'):
        return conn.execute('SELECT * FROM provider_replacement_schedule WHERE slot=1').fetchone()


def _settings(policy, plan, minutes):
    review._validate(policy)
    _require(policy['source'] == 'webshare' and 'proposal_hours' in policy
             and type(minutes) is int and 1 <= minutes <= 15 and webshare._positive(plan),
             'invalid_request')


def _inspect(conn, policy, plan, minutes, approved, now, expected=None):
    """Pin the account, exact managed rows and all endpoints, allowing new check times."""
    result = review._plan(conn, policy, now)
    keys = result[1]
    account = provider_sync._account(conn)
    owner = provider_sync._account_id('system', 'webshare', account['ref'])
    _require(owner and provider_sync._timestamp(account['last_sync']) and account['last_sync'] <= now,
             'account_unavailable')
    inventory, complete = review._inventory(conn, 'webshare')
    _require(complete, 'inventory_conflict')
    fixed = {entry['id'] for entry in policy['static']}
    identities = {}
    for entry in personal._records(conn, access_ids=tuple(keys)):
        key = entry['id']
        endpoint = urlsplit(entry['proxy'])
        identity = None
        if key in fixed:
            matches = inventory.get(keys[key], ())
            _require(endpoint.scheme == 'http' and ipaddress.ip_address(endpoint.hostname).version == 4
                     and len(matches) == 1 and matches[0][0] == key, 'inventory_conflict')
            identity = matches[0][3]
        identities[key] = (identity, entry['endpoint_id'])
    signature = review._digest(['webshare-offline-review/1', approved, policy, plan, minutes, owner, identities])
    _require(expected is None or expected == signature, 'revision_conflict')
    webshare._queue_clear(conn, plan)
    if review._has_ledger(conn, 'provider_webshare_pause'):
        webshare._allowed(conn)
    if review._has_ledger(conn, 'provider_webshare_preview'):
        selected = {keys[key] for key in fixed}
        pending = conn.execute(
            "SELECT address_key FROM provider_webshare_preview WHERE state IN ('unknown','validating')")
        _require(all(address not in selected for (address,) in pending), 'queue_pending')
    return signature, result


def _current(conn, saved, now):
    _require(saved['checked_at'] <= now and saved['approved_at'] <= saved['checked_at'], 'clock_conflict')
    policy = json.loads(saved['policy'])
    _settings(policy, saved['plan_id'], saved['minutes'])
    _, result = _inspect(conn, policy, saved['plan_id'], saved['minutes'], saved['approved_at'],
                         now, saved['schedule_id'])
    return policy, result


def _scan(conn, saved, now):
    # A failed scan clears the last shortlist. Never move a saved review to
    # another connection or billing period, even after a restart.
    try:
        _, (report, *_) = _current(conn, saved, now)
        revision, order, issue = report['revision'], report['proposals'], None
    except _Refused as exc:
        revision, order, issue = None, [], str(exc)
    retry = issue in (None, 'queue_pending', 'provider_rate', 'account_unavailable')
    due = now + saved['minutes'] * 60 if retry else None
    # A clock set back behind the approval would refuse every later review as a clock conflict.
    now = max(now, saved['approved_at'])
    conn.execute("""UPDATE provider_replacement_schedule SET checked_at=?, next_at=?,
                    revision=?, proposals=? WHERE slot=1""",
                 (now, due, revision, json.dumps(order)))


def _tick(data):
    """Return seconds to the next wake, or None when no review is due again."""
    if not (data / personal.PRIVATE_DB).is_file():
        return None
    with review._index(data, write=False) as conn:
        saved = _saved(conn)
        if not saved or saved['next_at'] is None:
            return None
        now = time.time()
        if saved['checked_at'] <= now < saved['next_at']:
            return saved['next_at'] - now
    with review._index(data, write=True) as conn:
        saved = _saved(conn)
        if not saved or saved['next_at'] is None:
            return None
        now = time.time()
        if not saved['checked_at'] <= now < saved['next_at']:
            _scan(conn, saved, now)
            saved = _saved(conn)
        return None if saved['next_at'] is None else saved['next_at'] - now


class ReplacementSchedule:
    """Wake only for an existing schedule. Do not replay missed intervals."""
    def __init__(self, data):
        self.data = data
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.closed = False
        self.worker = None
        if (data / personal.PRIVATE_DB).is_file():
            self.refresh()

    def refresh(self):
        with self.lock:
            if self.closed:
                return
            self.wake.set()
            if self.worker is None:
                self.worker = threading.Thread(target=self._loop, name='replacement-review', daemon=True)
                self.worker.start()

    def _loop(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                self.wake.clear()
            try:
                delay = _tick(self.data)
            except (OSError, sqlite3.Error):
                delay = 60
            except (ValueError, TypeError, ArithmeticError, RecursionError, personal.PersonalError):
                delay = None
            if delay is None:
                with self.lock:
                    if self.wake.is_set():
                        continue
                    self.worker = None
                    return
            self.wake.wait(max(1, min(60, delay)))

    def close(self):
        with self.lock:
            self.closed = True
            self.wake.set()
            worker = self.worker
        if worker:
            worker.join()


def _previous_queue(conn, *, replacing=False):
    if not review._has_ledger(conn, 'provider_webshare_selection'):
        return None
    key = webshare._saved_key(conn)
    if key and replacing:
        # A previous queue may use a different plan or different addresses.
        # Preserve its recovery controls while an operation is unresolved.
        raw = conn.execute('SELECT selection FROM provider_webshare_selection WHERE slot=1').fetchone()[0]
        policy, plan, revision, order = webshare._desktop_selection(json.loads(raw))
        webshare._queue_clear(conn, plan)
        _, _, step = webshare._queue_step(conn, policy, plan, revision, order, allow_stale=True)
        if step:
            estimate = webshare._desktop_estimate(conn, policy, step)
            _require(estimate.get('state') not in ('preview_unknown', 'stale')
                     and estimate.get('preview_state') != 'validating', 'queue_pending')
    return key


def _open(conn, saved, entries, now):
    status = dict(schedule_id=saved['schedule_id'], plan_id=str(saved['plan_id']), minutes=saved['minutes'],
                  approved_at=saved['approved_at'], checked_at=saved['checked_at'], next_at=saved['next_at'])
    try:
        policy, (report, *_) = _current(conn, saved, now)
        _require(saved['revision'] == report['revision'] and json.loads(saved['proposals']) == report['proposals'],
                 'revision_conflict')
    except _Refused as exc:
        return dict(status, state='paused', issue=str(exc))
    except (ValueError, TypeError, RecursionError, personal.PersonalError):
        # The owner must still be able to remove an unreadable schedule.
        return dict(status, state='paused', issue='unavailable')
    indices = {(row['id'], row['revision']): i for i, row in enumerate(entries)}
    positions = [indices.get((row['id'], row['revision'])) for row in policy['static']]
    return dict(status, state='ready', positions=positions, previous_queue=_previous_queue(conn), review=report)


def _action(data, payload):
    action = payload['action']
    opening = action == 'schedule-open'
    fields = _FIELDS[action] | {'action'}
    if opening:
        _require(set(payload) == fields, 'invalid_request')
        entries = payload['entries']
        _require(isinstance(entries, list) and len(entries) <= personal.MAX_ROWS
                 and all(review._valid_entry(row) for row in entries)
                 and len({row['id'] for row in entries}) == len(entries), 'invalid_request')
        if not (data / personal.PRIVATE_DB).exists():
            return dict(state='empty')
    else:
        _require(set(payload) == fields | {'confirm', 'dry_run'} and payload['confirm'] is True
                 and payload['dry_run'] is True, 'invalid_request')
    for key in ('schedule_id', 'revision'):
        if key in fields:
            _require(isinstance(payload[key], str) and re.fullmatch('[a-f0-9]{64}', payload[key]), 'invalid_request')
    with review._index(data, write=not opening) as conn:
        saved = _saved(conn)
        now = time.time()
        if opening:
            return _open(conn, saved, entries, now) if saved else dict(state='empty')
        if action == 'schedule-save':
            _require(not saved, 'schedule_exists')
            policy, minutes = payload['policy'], payload['minutes']
            plan = review._plan_id(payload['plan_id'], 'invalid_request')
            _settings(policy, plan, minutes)
            key, (report, *_) = _inspect(conn, policy, plan, minutes, now, now)
            _require(report['revision'] == payload['revision'], 'revision_conflict')
            conn.execute(_TABLE)
            conn.execute('INSERT INTO provider_replacement_schedule VALUES(1,?,?,?,?,?,?,?,?,?)',
                         (key, json.dumps(policy), plan, minutes, now, now, now + minutes * 60,
                          report['revision'], json.dumps(report['proposals'])))
            return dict(state='saved', schedule_id=key, approved_at=now)
        _require(saved and saved['schedule_id'] == payload['schedule_id'], 'revision_conflict')
        if action == 'schedule-stop':
            conn.execute('DELETE FROM provider_replacement_schedule WHERE slot=1')
            return dict(state='empty')
        if action == 'schedule-run':
            _scan(conn, saved, now)
            return dict(state='checked')
        policy, result = _current(conn, saved, now)
        report, keys, prior, samples = result
        _require(report['revision'] == saved['revision'] == payload['revision']
                 and json.loads(saved['proposals']) == report['proposals'], 'revision_conflict')
        if action == 'schedule-keep':
            item = payload['item']
            _require(type(item) is int and item in report['proposals'], 'not_eligible')
            review._record(conn, policy, report, keys, prior, samples, now, 'kept', item, report['revision'])
            _scan(conn, saved, now)
            return dict(state='kept')
        _require(_previous_queue(conn, replacing=True) == payload['previous_queue'], 'queue_conflict')
        selection = webshare._desktop_selection(dict(policy=policy, plan_id=str(saved['plan_id']),
                                                      revision=report['revision'], order=payload['order']))
        order = selection[-1]
        _require(order == [i for i in report['proposals'] if i in order], 'not_eligible')
        return webshare._save_selection(conn, *selection)


def desktop(data, payload):
    return dict(_action(data, payload), dry_run=True, provider_changes=0)
