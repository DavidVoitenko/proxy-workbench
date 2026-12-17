"""Review static provider entries offline and record the owner's manual decisions locally."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import ipaddress
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlsplit

from . import personal, personal_history as history, provider_sync
from .proxytool import _is_blocked_source_ip
from .route_policy import unique_fields


_DIAL = {'proxy_error', 'proxy_timeout', 'connect_refused'}
_SKEW = 120
_FRESH = 900
_SPAN = 900
_COUNT = 3
# Deliberately independent of the access lifecycle. A sync may remove an
# access, or give it a fresh ID without changing the address under review.
_LEDGER = """CREATE TABLE IF NOT EXISTS provider_replacement(
    source TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL,
    allowance INTEGER NOT NULL, prior_used INTEGER NOT NULL, prior_hosts TEXT NOT NULL,
    address_key TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('submitted','kept')),
    recorded_at REAL NOT NULL, review TEXT NOT NULL UNIQUE,
    failures INTEGER NOT NULL, first_at REAL NOT NULL, last_at REAL NOT NULL,
    PRIMARY KEY(source,period_start,address_key))"""


class _Refused(ValueError):
    pass


def _require(ok, reason='invalid_policy'):
    if not ok:
        raise _Refused(reason)


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _policy(path):
    _require(path.is_file() and not path.is_symlink())
    with path.open('rb') as stream:
        raw = stream.read(131073)
    _require(len(raw) <= 131072)
    try:
        return _validate(json.loads(raw.decode(), object_pairs_hook=unique_fields))
    except (ValueError, RecursionError):
        raise _Refused('invalid_policy') from None


def _validate(p):
    try:
        _require(isinstance(p, dict) and set(p) == {
            'schema', 'source', 'static', 'controls', 'owned_profiles', 'limit',
            'period_start', 'period_end', 'prior_used', 'already_submitted'})
        _require(p['schema'] == 'provider-replacement-policy/1' and p['source'] in provider_sync.LABELS)
        entries = set()
        for name, bound in (('static', 500), ('controls', 20)):
            _require(isinstance(p[name], list) and 1 <= len(p[name]) <= bound)
            for row in p[name]:
                _require(isinstance(row, dict) and set(row) == {'id', 'revision'}
                         and re.fullmatch('acc_[a-f0-9]{24}', row['id']) and row['id'] not in entries
                         and type(row['revision']) is int and 1 <= row['revision'] <= 2**63 - 1)
                entries.add(row['id'])
        profiles = p['owned_profiles']
        _require(isinstance(profiles, list) and 1 <= len(profiles) <= 10
                 and all(re.fullmatch('[a-f0-9]{24}', key) for key in profiles)
                 and len(set(profiles)) == len(profiles))
        start, end = [date.fromisoformat(p[k]) for k in ('period_start', 'period_end')]
        _require(start.isoformat() == p['period_start'] and end.isoformat() == p['period_end']
                 and 1 <= (end - start).days <= 366)
        prior = p['already_submitted']
        _require(isinstance(prior, list) and len(set(prior)) == len(prior)
                 and set(prior) <= {row['id'] for row in p['static']}
                 and type(p['limit']) is int and type(p['prior_used']) is int
                 and len(prior) <= p['prior_used'] <= p['limit'] <= 1000000)
    except (TypeError, ValueError, RecursionError):
        raise _Refused('invalid_policy') from None
    return p


def _snapshot(conn, p, now):
    account = provider_sync._account(conn, p['source'])
    _require(account and not account['failure'] and not provider_sync._awaiting_review(conn, account),
             'account_unavailable')
    links = {access: key for key, (access, _) in provider_sync._links(conn, p['source']).items()}
    _require(all(item['id'] in links for item in p['static']), 'ownership_conflict')
    selected = {row['id']: row['revision'] for row in p['static'] + p['controls']}
    addresses = {}
    stamp = [tuple(account)]
    for row in personal._records(conn, access_ids=tuple(selected)):
        key = row['id']
        _require(selected[key] == row['revision'] == row['access_revision']
                 and personal._public(row, 'system')['status'] not in
                 ('delete_pending', 'unavailable', 'expired'), 'revision_conflict')
        host = urlsplit(row['proxy']).hostname
        _require(not _is_blocked_source_ip(host), 'literal_address_required')
        ip = ipaddress.ip_address(host)
        addresses[key] = str(getattr(ip, 'ipv4_mapped', None) or ip)
        stamp.append((links.get(key), tuple(row)))
    _require(addresses.keys() == selected.keys(), 'revision_conflict')
    _require(len(set(addresses.values())) == len(addresses), 'duplicate_address')
    samples = {}
    origins = {}
    for key, _, _, _, _, _, cut, events in sorted(history._rows(conn, now, access_ids=selected)):
        stamp.append((key, cut, events))
        # Never rely on a tied group split by retention.
        samples[key] = sorted((e for e in events if e.at >= now - history.WEEK
                               and (cut is None or e.at > cut)), key=lambda e: e.at)
        for event in samples[key]:
            if event.task in p['owned_profiles']:
                _require(origins.setdefault(event.task, event.stored_origin) == event.stored_origin,
                         'profile_conflict')
    _require(samples.keys() == selected.keys(), 'revision_conflict')
    keys = {key: _digest([p['source'], address]) for key, address in addresses.items()}
    return keys, samples, _digest(stamp)


def _control_times(p, samples):
    result = {task: set() for task in p['owned_profiles']}
    disputed = set()
    for row in p['controls']:
        for at, group in groupby(samples[row['id']], key=lambda e: e.at):
            checks = list(group)
            if any(e.status != 'passed' for e in checks):
                disputed.add(at)
                continue
            for event in checks:
                if event.task in result:
                    result[event.task].add(at)
    return {task: sorted(times) for task, times in result.items()}, sorted(disputed)


def _match(stamps, at, used):
    index = bisect_right(stamps, at + _SKEW) - 1
    while index >= 0 and stamps[index] >= at - _SKEW:
        if stamps[index] not in used:
            return stamps[index]
        index -= 1
    return None


def _evidence(events, controls, disputed, now):
    # Work backwards through the current uninterrupted failure series only.
    # Each distinct observation time needs its own successful control.
    times = []
    used = set()
    reason = 'no_checks'
    for at, group in groupby(reversed(events), key=lambda e: e.at):
        checks = list(group)
        if times and times[-1] - at > history.FAILURE_GAP_SECONDS:
            reason = 'gap'
            break
        if not all(e.status in _DIAL for e in checks):
            reason = 'recovered' if any(e.status == 'passed' for e in checks) else 'inconclusive'
            break
        if any(e.task not in controls for e in checks):
            reason = 'outside_scope'
            break
        # A nearby failed control can contradict a pass from just before
        # a shared outage. Withhold this time even if another route passed.
        index = bisect_left(disputed, at - _SKEW)
        if index < len(disputed) and disputed[index] <= at + _SKEW:
            reason = 'missing_control'
            break
        # Multiple profiles at the same instant count once, and each
        # profile must have matching evidence. Never recycle a timestamp.
        matches = {_match(controls[check.task], at, used) for check in checks}
        if None in matches:
            reason = 'missing_control'
            break
        used.update(matches)
        times.append(at)
        reason = 'short_series'
    if times and now - times[0] > _FRESH:
        reason = 'stale'
    elif len(times) >= _COUNT and times[0] - times[-1] >= _SPAN:
        reason = 'review'
    return dict(state=reason, failures=len(times), first_at=times[-1] if times else None,
                last_at=times[0] if times else None)


def _decisions(conn, p, prior, now):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_replacement'").fetchone():
        return {}, set()
    current, submitted = {}, set()
    for row in conn.execute('SELECT * FROM provider_replacement WHERE source=?', (p['source'],)):
        key = row['address_key']
        _require(row['recorded_at'] <= now, 'clock_conflict')
        if row['decision'] == 'submitted':
            submitted.add(key)
        if row['period_end'] <= p['period_start'] or row['period_start'] >= p['period_end']:
            continue
        _require(row['period_start'] == p['period_start'] and row['period_end'] == p['period_end']
                 and row['allowance'] == p['limit'] and row['prior_used'] <= p['prior_used'], 'period_conflict')
        prior.update(json.loads(row['prior_hosts']))
        current[key] = row['decision']
    _require(len(prior) <= p['prior_used'], 'period_conflict')
    _require(not prior.intersection(current), 'duplicate_decision')
    return current, submitted


def _plan(conn, p, now):
    today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    _require(p['period_start'] <= today < p['period_end'], 'outside_period')
    keys, samples, snapshot = _snapshot(conn, p, now)
    controls, disputed = _control_times(p, samples)
    prior = {keys[key] for key in p['already_submitted']}
    current, submitted = _decisions(conn, p, prior, now)
    used = p['prior_used'] + sum(v == 'submitted' for v in current.values())
    remaining = max(0, p['limit'] - used)
    rows = []
    planned = 0
    for number, item in enumerate(p['static'], 1):
        key = keys[item['id']]
        row = _evidence(samples[item['id']], controls, disputed, now)
        if key in prior or key in submitted:
            row['state'] = 'already_submitted'
        elif key in current:
            row['state'] = 'kept'
        elif row['state'] == 'review':
            if planned < remaining:
                planned += 1
            else:
                row['state'] = 'limit_reached'
        rows.append(dict(item=number, **row))
    report = dict(schema='provider-replacement/1', source=p['source'], provider_changes=0,
                  period_start=p['period_start'], period_end=p['period_end'], limit=p['limit'],
                  used=used, remaining=remaining, planned=planned, rows=rows)
    report['revision'] = _digest([p, snapshot, current, report])
    return report, keys, prior


def _run(data, p, *, record=None, item=None, revision=None):
    path = data / personal.PRIVATE_DB
    _require(path.is_file() and not path.is_symlink(), 'invalid_storage')
    uri = path.absolute().as_uri() + ('?mode=rw' if record else '?mode=ro')
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=OFF')
        if not record:
            conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN IMMEDIATE' if record else 'BEGIN')
        _require(conn.execute('PRAGMA application_id').fetchone()[0] == personal.APP_ID
                 and conn.execute('PRAGMA user_version').fetchone()[0] == 1, 'invalid_storage')
        now = time.time()
        report, keys, prior = _plan(conn, p, now)
        if record:
            _require(report['revision'] == revision, 'revision_conflict')
            _require(1 <= item <= len(report['rows']), 'invalid_item')
            row = report['rows'][item - 1]
            _require(row['state'] == 'review', 'not_eligible')
            key = keys[p['static'][item - 1]['id']]
            conn.execute(_LEDGER)
            conn.execute('INSERT INTO provider_replacement VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (p['source'], p['period_start'], p['period_end'], p['limit'], p['prior_used'],
                          json.dumps(sorted(prior)), key, record, now, revision,
                          row['failures'], row['first_at'], row['last_at']))
            report, _, _ = _plan(conn, p, now)
            report['recorded'] = dict(item=item, decision=record)
        return dict(report, generated_at=now, dry_run=not record)


def desktop(data: Path, payload):
    """The owner route supplies the data root. No client file or path is accepted."""
    try:
        _require(type(payload) is dict, 'invalid_request')
        if payload.get('action') == 'preview':
            _require(set(payload) == {'action', 'policy'}, 'invalid_request')
            return _run(data, _validate(payload['policy']))
        _require(set(payload) == {'action', 'policy', 'decision', 'item', 'revision', 'confirm'}
                 and payload['action'] == 'record' and payload['confirm'] is True
                 and payload['decision'] in ('kept', 'submitted')
                 and type(payload['item']) is int and 1 <= payload['item'] <= 500
                 and isinstance(payload['revision'], str) and re.fullmatch('[a-f0-9]{64}', payload['revision']),
                 'invalid_request')
        return _run(data, _validate(payload['policy']), record=payload['decision'],
                    item=payload['item'], revision=payload['revision'])
    except _Refused as exc:
        raise personal.PersonalError(str(exc)) from None
    except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, RecursionError, ArithmeticError,
            personal.PersonalError):
        raise personal.PersonalError('unavailable') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Refused('invalid_arguments')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench provider-replacement', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', action='append', type=Path, required=True, help='existing personal data directory')
    parser.add_argument('--policy', action='append', type=Path, required=True, help='private local JSON policy')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='read-only preview (default)')
    mode.add_argument('--record', action='append', choices=('submitted', 'kept'), help='local decision only')
    parser.add_argument('--item', action='append', type=int, help='one-based position in the static list')
    parser.add_argument('--revision', action='append', help='exact review digest')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        for name in ('data', 'policy', 'record', 'item', 'revision'):
            values = getattr(args, name)
            if values is not None:
                _require(len(values) == 1, 'invalid_arguments')
                setattr(args, name, values[0])
        _require(bool(args.record) == (args.item is not None) == (args.revision is not None)
                 and (not args.record or re.fullmatch('[a-f0-9]{64}', args.revision)), 'invalid_arguments')
        result = _run(args.data, _policy(args.policy), record=args.record, item=args.item, revision=args.revision)
    except _Refused as exc:
        result = dict(error=str(exc), provider_changes=0)
    except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, RecursionError, ArithmeticError,
            personal.PersonalError):
        result = dict(error='unavailable', provider_changes=0)
    print(json.dumps(result, sort_keys=True))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    raise SystemExit(main())
