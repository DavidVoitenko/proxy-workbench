"""Review static entries locally or explicitly approve a single Webshare operation."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from contextlib import closing, contextmanager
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

from ..own import desk as personal, history, recovery as personal_recovery
from . import sync as provider_sync
from ..checks.engine import _is_blocked_source_ip
from proxy_workbench.base.route_policy import unique_fields


_DIAL = {'proxy_error', 'proxy_timeout', 'connect_refused'}
_SKEW = 120
_FRESH = 900
_SPAN = 900
_COUNT = 3
_MAX_STATIC = 500
# Deliberately independent of the access lifecycle. A sync may remove an
# access, or give it a fresh ID without changing the address under review.
_LEDGER = """CREATE TABLE IF NOT EXISTS provider_replacement(
    source TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL,
    allowance INTEGER NOT NULL, prior_used INTEGER NOT NULL, prior_hosts TEXT NOT NULL,
    address_key TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('submitted','kept')),
    recorded_at REAL NOT NULL, review TEXT NOT NULL UNIQUE,
    failures INTEGER NOT NULL, first_at REAL NOT NULL, last_at REAL NOT NULL,
    PRIMARY KEY(source,period_start,address_key))"""
# Optional companion to the original append-only ledger. Old decisions
# cannot be attributed to an account retrospectively after a reconnect.
_CONTEXT = """CREATE TABLE IF NOT EXISTS provider_replacement_context(
    review TEXT PRIMARY KEY REFERENCES provider_replacement(review),
    account_id TEXT NOT NULL, last_sync REAL NOT NULL, entry_key TEXT NOT NULL,
    failed_profiles TEXT NOT NULL)"""
_BASELINE = """CREATE TABLE IF NOT EXISTS provider_replacement_baseline(
    review TEXT PRIMARY KEY REFERENCES provider_replacement(review),
    access_key TEXT NOT NULL, inventory TEXT NOT NULL)"""
_CHANGE = """CREATE TABLE IF NOT EXISTS provider_replacement_change(
    review TEXT PRIMARY KEY REFERENCES provider_replacement(review),
    entry_key TEXT NOT NULL, address_key TEXT NOT NULL, identity_key TEXT NOT NULL, observed REAL NOT NULL)"""
_RECEIPT = """CREATE TABLE IF NOT EXISTS provider_replacement_receipt(
    review TEXT PRIMARY KEY REFERENCES provider_replacement(review),
    address_key TEXT UNIQUE NOT NULL, entry_key TEXT UNIQUE NOT NULL,
    matched_at REAL NOT NULL, last_sync REAL NOT NULL, revision TEXT NOT NULL)"""


class _Refused(ValueError):
    pass


def _require(ok, reason='invalid_policy'):
    if not ok:
        raise _Refused(reason)


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _private_json(path):
    _require(path.is_file() and not path.is_symlink())
    with path.open('rb') as stream:
        raw = stream.read(131073)
    _require(len(raw) <= 131072)
    try:
        return json.loads(raw.decode(), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise _Refused('invalid_policy') from None


def _policy(path):
    return _validate(_private_json(path))


def _valid_entry(row):
    return (isinstance(row, dict) and set(row) == {'id', 'revision'} and isinstance(row['id'], str)
            and re.fullmatch('acc_[a-f0-9]{24}', row['id'])
            and type(row['revision']) is int and 1 <= row['revision'] <= 2**63 - 1)


def _valid_period(start, end):
    try:
        first, stop = date.fromisoformat(start), date.fromisoformat(end)
        return first.isoformat() == start and stop.isoformat() == end and 1 <= (stop - first).days <= 366
    except (TypeError, ValueError):
        return False


def _validate(p):
    try:
        _require(isinstance(p, dict) and set(p) - {'proposal_hours'} == {
            'schema', 'source', 'static', 'controls', 'owned_profiles', 'limit',
            'period_start', 'period_end', 'prior_used', 'already_submitted'})
        _require(p['schema'] == 'provider-replacement-policy/1' and p['source'] in provider_sync.LABELS)
        if 'proposal_hours' in p:
            _require(type(p['proposal_hours']) is int
                     and 1 <= p['proposal_hours'] < history.MAX_HISTORY)
        entries = set()
        for name, bound in (('static', _MAX_STATIC), ('controls', 20)):
            _require(isinstance(p[name], list) and 1 <= len(p[name]) <= bound)
            for row in p[name]:
                _require(_valid_entry(row) and row['id'] not in entries)
                entries.add(row['id'])
        profiles = p['owned_profiles']
        _require(isinstance(profiles, list) and 1 <= len(profiles) <= 10
                 and all(re.fullmatch('[a-f0-9]{24}', key) for key in profiles)
                 and len(set(profiles)) == len(profiles))
        _require(_valid_period(p['period_start'], p['period_end']))
        prior = p['already_submitted']
        _require(isinstance(prior, list) and len(set(prior)) == len(prior)
                 and set(prior) <= {row['id'] for row in p['static']}
                 and type(p['limit']) is int and type(p['prior_used']) is int
                 and len(prior) <= p['prior_used'] <= p['limit'] <= 1000000)
    except (TypeError, ValueError, RecursionError):
        raise _Refused('invalid_policy') from None
    return p


def _address_key(source, row):
    host = urlsplit(row['proxy']).hostname
    _require(not _is_blocked_source_ip(host), 'literal_address_required')
    ip = ipaddress.ip_address(host)
    return _digest([source, str(getattr(ip, 'ipv4_mapped', None) or ip)])


def _snapshot(conn, p, now, *, storage='system'):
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
                 and personal._public(row, storage)['status'] not in
                 ('delete_pending', 'unavailable', 'expired'), 'revision_conflict')
        addresses[key] = _address_key(p['source'], row)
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
    return addresses, samples, _digest(stamp)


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


def _paused_origins(conn, origins, now):
    # A Retry-After can be saved without an observation. Literal origins
    # are redacted in history, so a match cannot be excluded for them.
    paused = set()
    for salt, tag, retry_at in conn.execute('SELECT salt,site,retry_at FROM private_check_delay'):
        _require(provider_sync._timestamp(retry_at) and isinstance(salt, bytes) and len(salt) == 16
                 and isinstance(tag, bytes) and len(tag) == 32, 'invalid_storage')
        if retry_at > now:
            paused.update(origin for origin in origins if '[' in origin or
                          personal_recovery._digest(salt, 'site', origin) == tag)
    return paused


def _evidence(events, controls, disputed, now, *, proposal_hours=None, paused=()):
    # Work backwards through the current uninterrupted failure series only.
    # Each distinct observation time needs its own successful control.
    times = []
    used = set()
    reason = 'no_checks'
    detail = None
    for at, group in groupby(reversed(events), key=lambda e: e.at):
        checks = list(group)
        if times and times[-1] - at > history.FAILURE_GAP_SECONDS:
            reason = 'gap'
            break
        if not all(e.status in _DIAL for e in checks):
            reason = 'recovered' if any(e.status == 'passed' for e in checks) else 'inconclusive'
            if reason == 'inconclusive':
                detail = min(e.status for e in checks if e.status not in _DIAL)
            break
        if any(e.task not in controls for e in checks):
            reason = 'outside_scope'
            break
        # A nearby failed control can contradict a pass from just before
        # a shared outage. Withhold this time even if another route passed.
        index = bisect_left(disputed, at - _SKEW)
        if index < len(disputed) and disputed[index] <= at + _SKEW:
            reason = 'missing_control'
            detail = 'control_failed'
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
    row = dict(state=reason, failures=len(times), first_at=times[-1] if times else None,
               last_at=times[0] if times else None)
    if proposal_hours is None:
        return row

    row['span_seconds'] = times[0] - times[-1] if times else 0
    if reason == 'review':
        # Do not shorten a mixed series to make it eligible online.
        refused = _refused_series(row, events)
        if not refused:
            row.update(state='inconclusive', reason='proxy_timeout')
        elif any(e.stored_origin in paused for e in refused):
            row.update(state='inconclusive', reason='check_cooldown')
        elif row['span_seconds'] < proposal_hours * 3600:
            row.update(state='short_series', reason='duration_required')
        else:
            row['reason'] = 'sustained_refusal'
    else:
        row['reason'] = detail if reason in ('inconclusive', 'missing_control') and detail else reason
    return row


def _has_ledger(conn, name='provider_replacement'):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def _decisions(conn, p, prior, now):
    if not _has_ledger(conn):
        return {}, set()
    current, submitted = {}, set()
    for row in conn.execute('SELECT * FROM provider_replacement WHERE source=?', (p['source'],)):
        key = row['address_key']
        _require(provider_sync._timestamp(row['recorded_at']) and row['recorded_at'] <= now, 'clock_conflict')
        if row['decision'] == 'submitted':
            submitted.add(key)
        if row['period_end'] <= p['period_start'] or row['period_start'] >= p['period_end']:
            continue
        _require(row['period_start'] == p['period_start'] and row['period_end'] == p['period_end']
                 and row['allowance'] == p['limit'] and row['prior_used'] <= p['prior_used'], 'period_conflict')
        prior.update(json.loads(row['prior_hosts']))
        current[key] = row
    _require(len(prior) <= p['prior_used'], 'period_conflict')
    _require(not prior.intersection(current), 'duplicate_decision')
    return current, submitted


def _plan(conn, p, now, *, storage='system', quota=None):
    today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    _require(p['period_start'] <= today < p['period_end'], 'outside_period')
    keys, samples, snapshot = _snapshot(conn, p, now, storage=storage)
    controls, disputed = _control_times(p, samples)
    prior = {keys[key] for key in p['already_submitted']}
    if quota is None:
        decisions, submitted = _decisions(conn, p, prior, now)
    else:
        _require(storage == 'file', 'invalid_arguments')
        decisions, submitted = _system_quota(quota, conn, p, prior, now)
    current = {key: row['decision'] for key, row in decisions.items()}
    used = p['prior_used'] + sum(v == 'submitted' for v in current.values())
    remaining = max(0, p['limit'] - used)
    hours = p.get('proposal_hours')
    paused = set()
    if hours and personal_recovery._has(conn, 'private_check_delay'):
        origins = {e.stored_origin for events in samples.values() for e in events if e.task in controls}
        paused = _paused_origins(conn, origins, now)
    rows = []
    candidates = []
    for number, item in enumerate(p['static'], 1):
        key = keys[item['id']]
        row = _evidence(samples[item['id']], controls, disputed, now, proposal_hours=hours, paused=paused)
        row['item'] = number
        if key in prior or key in submitted:
            row['state'] = 'already_submitted'
        elif key in current:
            row['state'] = 'kept'
        elif row['state'] == 'review':
            candidates.append(row)
        rows.append(row)
    if hours:
        candidates.sort(key=lambda row: (-row['span_seconds'], -row['failures'], row['item']))
    planned = min(len(candidates), remaining)
    for row in candidates[planned:]:
        row['state'] = 'limit_reached'
    report = dict(schema='provider-replacement/1', source=p['source'], provider_changes=0,
                  period_start=p['period_start'], period_end=p['period_end'], limit=p['limit'],
                  used=used, remaining=remaining, planned=planned, rows=rows)
    if hours:
        report['proposal_hours'] = hours
        report['proposals'] = [row['item'] for row in candidates[:planned]]
    if storage == 'file':
        # A copy is evidence only. Never issue a revision for a decision or provider operation.
        report.update(schema='provider-replacement-file-review/1', storage='file')
        if quota is not None:
            report['system_quota'] = dict(submitted=len(current), external_used=p['prior_used'],
                                          account_confirmed_by_owner=True)
    else:
        report['revision'] = _digest([p, snapshot, current, report])
    return report, keys, prior, samples


def _profile_key(event):
    return _digest([event.task, event.stored_origin])


def _selection_profiles(p, entry, row, samples):
    # Keep the original policy order even after the access disappears. A
    # profile without a known origin stays unbound rather than inferred later.
    known = {e.task: e for events in samples.values() for e in events if e.task in p['owned_profiles']}
    series = [e for e in samples[entry['id']] if row['first_at'] <= e.at <= row['last_at']]
    profiles = [[_profile_key(known[task]) if task in known else None, len({e.at for e in series if e.task == task})]
                for task in p['owned_profiles']]
    return json.dumps(dict(version=2, profiles=profiles), separators=(',', ':'))


def _saved_profiles(context):
    saved = json.loads(context['failed_profiles'], object_pairs_hook=unique_fields)
    if isinstance(saved, list):
        # Older submissions retain only the sorted failing digests.
        profiles = [(key, None) for key in saved]
    else:
        _require(isinstance(saved, dict) and saved.get('version') == 2, 'missing_context')
        profiles = saved.get('profiles')
        _require(isinstance(profiles, list) and all(isinstance(pair, list) and len(pair) == 2
                 and type(pair[1]) is int and 0 <= pair[1] <= history.MAX_HISTORY for pair in profiles),
                 'missing_context')
    keys = [key for key, count in profiles if key is not None or count != 0]
    _require(1 <= len(profiles) <= 10 and any(count != 0 for _, count in profiles)
             and all(isinstance(key, str) and re.fullmatch('[a-f0-9]{64}', key) for key in keys)
             and len(keys) == len(set(keys)), 'missing_context')
    return profiles


def _remember(conn, p, entry, review, row, samples):
    account = provider_sync._account(conn, p['source'])
    conn.execute(_CONTEXT)
    conn.execute('INSERT INTO provider_replacement_context VALUES(?,?,?,?,?)',
                 (review, provider_sync._account_id('system', p['source'], account['ref']),
                  account['last_sync'], _digest(entry), _selection_profiles(p, entry, row, samples)))
    # A missing baseline must never be reconstructed from a later inventory.
    # Keep ordinary submissions available even for partially readable lists.
    matches, complete = _inventory(conn, p['source'])
    if complete:
        baseline = {identity: key for key, rows in matches.items() for _, _, _, identity, _ in rows}
        conn.execute(_BASELINE)
        conn.execute('INSERT INTO provider_replacement_baseline VALUES(?,?,?)',
                     (review, _digest(entry['id']), json.dumps(baseline, sort_keys=True)))


def _inventory(conn, source, *, endpoints=None):
    # A sync can rotate a login, change the port or issue a new access ID.
    # Compare canonical IPs across the entire managed list, never row positions.
    identities = {access: _digest(identity) for identity, (access, _) in provider_sync._links(conn, source).items()}
    ids = list(identities)
    matches = {}
    seen = 0
    for start in range(0, len(ids), 500):
        for row in personal._records(conn, access_ids=ids[start:start + 500]):
            try:
                status = personal._public(row, 'system')['status']
                key = _address_key(source, row)
            except (ValueError, personal.PersonalError):
                continue
            seen += 1
            if endpoints is not None:
                endpoint = _digest([key, urlsplit(row['proxy']).port])
                endpoints[endpoint] = dict(id=row['id'], revision=row['revision'])
            matches.setdefault(key, []).append((row['id'], row['revision'], status,
                                                identities[row['id']], row['endpoint_id']))
    return matches, bool(ids) and seen == len(ids)


def pending_review(conn, access):
    """Match the exact outgoing access *before* applying a one-row Webshare change."""
    if not (_has_ledger(conn, 'provider_replacement_baseline')
            and _has_ledger(conn, 'provider_replacement_context') and _has_ledger(conn)):
        return None
    account = provider_sync._account(conn)
    rows = conn.execute(
        'SELECT c.review,c.entry_key,b.inventory,d.address_key FROM provider_replacement_context c '
        'JOIN provider_replacement_baseline b USING(review) JOIN provider_replacement d USING(review) '
        "WHERE d.source='webshare' AND d.decision='submitted' AND c.account_id=? AND b.access_key=?",
        (provider_sync._account_id('system', 'webshare', account['ref']), _digest(access))).fetchall()
    if len(rows) != 1:
        return None
    review, entry_key, inventory, original = rows[0]
    matches, complete = _inventory(conn, 'webshare')
    if not complete or any(len(group) != 1 for group in matches.values()) or original not in matches:
        return None
    current, revision, *_ = matches[original][0]
    before = {group[0][3]: key for key, group in matches.items()}
    if (access == current and _digest(dict(id=access, revision=revision)) == entry_key
            and json.dumps(before, sort_keys=True) == inventory):
        return review
    return None


def observe_change(conn, review, record, access, now):
    # Commit the suggestion with the applied sync, never with a pending preview.
    conn.execute(_CHANGE)
    conn.execute('INSERT INTO provider_replacement_change VALUES(?,?,?,?,?)',
                 (review, _digest(dict(id=access.id, revision=access.access_revision)),
                  _address_key('webshare', dict(proxy=record.entry.endpoint.canonical)),
                  _digest(record.identity), now))


def _passing_evidence(conn, entry, recorded, context, now):
    # Require fresh passes on every originally failing profile after the
    # most recent contradictory observation. A tie cannot prove recovery.
    profiles = {key for key, count in _saved_profiles(context) if count != 0}
    for _, _, _, _, _, _, cut, events in history._rows(conn, now, access_ids=[entry['id']]):
        after = max(recorded, cut or 0, max((e.at for e in events if e.status != 'passed'), default=0))
        passed = {_profile_key(e) for e in events if e.at > after and e.at >= now - _FRESH}
        if profiles and profiles <= passed:
            return _digest([cut, events])
    return None


def _outcome(conn, entry, decision, context, account, connected, inventory, now):
    if not account:
        return 'unknown', 'account_unavailable'
    if connected != context['account_id']:
        return 'unknown', 'account_changed'
    if inventory is None:
        return 'unknown', 'account_unavailable'
    if (not provider_sync._timestamp(context['last_sync']) or not provider_sync._timestamp(account['last_sync'])
            or not context['last_sync'] <= decision['recorded_at'] < account['last_sync'] <= now):
        return 'unknown', 'sync_required'
    matches, complete = inventory
    found = matches.get(decision['address_key'], [])
    if not found:
        if not complete or (entry and conn.execute('SELECT 1 FROM personal WHERE id=?', (entry['id'],)).fetchone()):
            return 'unknown', 'incomplete_inventory'
        return 'missing', 'absent_from_local_list'
    if len(found) != 1:
        return 'unknown', 'ambiguous_address'
    access, revision, status, _, _ = found[0]
    if status in ('delete_pending', 'unavailable', 'expired'):
        return 'unknown', 'entry_unavailable'
    if not entry or access != entry['id'] or revision != entry['revision']:
        return 'present', 'access_changed'
    if _passing_evidence(conn, entry, decision['recorded_at'], context, now):
        return 'recovered', 'fresh_pass'
    return 'present', 'recovery_unverified'


def _request_code(review):
    # Stable across list reordering and removal, unrelated to an IP or a login.
    return _digest(['local-request', review])[:12]


def _archive_entries(conn, contexts):
    # Resolve exact revisions against every local row, including orphaned
    # entries. Losing a provider link alone cannot establish absence.
    wanted = {row['entry_key'] for row in contexts.values()}
    entries = {}
    if wanted:
        for record in conn.execute('SELECT id,revision FROM personal'):
            entry = dict(record)
            key = _digest(entry)
            if key in wanted:
                entries[key] = (None, entry)
    return entries


def _receipt(row):
    _require(provider_sync._timestamp(row['matched_at']) and provider_sync._timestamp(row['last_sync'])
             and row['last_sync'] < row['matched_at'], 'invalid_storage')
    return dict(state='operator_matched', provider_confirmed=False, matched_at=row['matched_at'],
                last_sync=row['last_sync'], check_at_match='fresh_pass')


def _receipt_binding(conn, entry, context, address, matched, synced, approval):
    # Keep the approval and a second digest in the existing private slot.
    # A provider row swap or endpoint edit must not redirect a saved match.
    link = conn.execute('SELECT a.id,a.access_revision,a.endpoint_id,a.mode,a.secret_ref,a.created_at,a.rotated_at,l.row_key '
                        'FROM accesses a JOIN provider_link l ON l.access_id=a.id WHERE a.id=?',
                        (entry['id'],)).fetchone()
    _require(link, 'access_changed')
    return _digest([context['review'], context['account_id'], context['entry_key'], context['failed_profiles'],
                    address, tuple(link), float(matched), float(synced), approval])


def _verify_binding(conn, entry, context, receipt):
    if re.fullmatch('[a-f0-9]{64}', receipt['revision']):
        return False  # Older receipt with only the approval digest.
    saved = json.loads(receipt['revision'])
    _require(isinstance(saved, list) and len(saved) == 2, 'missing_context')
    approval, binding = saved
    _require(isinstance(approval, str) and re.fullmatch('[a-f0-9]{64}', approval) and binding == _receipt_binding(
        conn, entry, context, receipt['address_key'], receipt['matched_at'], receipt['last_sync'], approval),
        'identity_conflict')
    return True


def _check_result(status):
    if status == 'passed':
        return 'passed'
    if status == 'connect_refused':
        return 'refused'
    if status in history.PROXY_FAILURES or status in history.SITE_FAILURES or status == 'failed':
        return 'failed'
    return 'inconclusive'


def _after_profile(number, key, before, events, synced, paused, now):
    # One sample per time and profile. An interrupted or conflicting latest
    # attempt cannot silently fall back to an earlier successful check.
    checks = []
    for at, group in groupby(events, key=lambda e: e.at):
        results = {_check_result(e.status) for e in group}
        checks.append((at, results.pop() if len(results) == 1 else 'inconclusive'))
    first = checks[0][0] if checks else None
    last, result = checks[-1] if checks else (None, None)
    if not key:
        state = 'missing_context'
    elif not checks:
        state = 'no_checks'
    elif last <= synced:
        state = 'before_sync'
    elif last < now - _FRESH:
        state = 'stale'
    elif events[-1].stored_origin in paused:
        state = 'check_cooldown'
    else:
        state = result
    passes = [at for at, status in checks if status == 'passed']
    failures = [at for at, status in checks if status in ('refused', 'failed')]
    return dict(profile=number, before_failures=before, state=state, first_at=first, last_at=last,
                last_result=result, checks=len(checks), passed=len(passes), failures=len(failures),
                refusals=sum(status == 'refused' for _, status in checks),
                inconclusive=len(checks) - len(passes) - len(failures),
                last_pass_at=passes[-1] if passes else None, last_failure_at=failures[-1] if failures else None,
                gaps_over_1h=sum(b[0] - a[0] > history.FAILURE_GAP_SECONDS for a, b in zip(checks, checks[1:])))


def _after_match(conn, decision, context, receipt, row, account, inventory, now):
    # The original decision and receipt stay readable even if the replacement
    # can no longer be attributed to this connection and exact access revision.
    if row['state'] != 'missing':
        reason = row['reason'] if row['state'] == 'unknown' else 'identity_conflict'
        return dict(reason=reason, profiles=[])
    try:
        matched, synced, address = receipt['matched_at'], receipt['last_sync'], receipt['address_key']
        _require(matched <= now and decision['recorded_at'] < synced <= account['last_sync'], 'sync_required')
        _require(row.get('webshare_state', 'completed') == 'completed', 'identity_conflict')
        group = inventory[0].get(address, ())
        _require(group, 'access_changed')
        _require(len(group) == 1, 'ambiguous_address')
        access, revision, status, _, _ = group[0]
        entry = dict(id=access, revision=revision)
        _require(_valid_entry(entry) and _digest(entry) == receipt['entry_key'], 'access_changed')
        _require(status not in ('delete_pending', 'unavailable', 'expired'), 'entry_unavailable')
        if not _verify_binding(conn, entry, context, receipt):
            # Old approvals only have a digest. Apply the same inventory and
            # provider identity checks as reopening the existing match.
            _, baseline = _submission(conn, decision['source'], _request_code(decision['review']))
            change = None
            if _has_ledger(conn, 'provider_replacement_change'):
                change = conn.execute('SELECT * FROM provider_replacement_change WHERE review=? AND entry_key=?',
                                      (decision['review'], receipt['entry_key'])).fetchone()
            _candidate(conn, decision['source'], entry, decision, baseline, now,
                       change=change, matched=True, inventory=inventory)
        profiles = _saved_profiles(context)
        # Read the full retained suffix. The standard seven-day summary
        # discards older trim markers, which still matter for an old match.
        saved = None
        if _has_ledger(conn, 'personal_history'):
            saved = conn.execute('SELECT trimmed_at,events FROM personal_history WHERE id=? AND revision=?',
                                 (access, revision)).fetchone()
        cut, raw = saved or (None, None)
        _require(cut is None or (history._number(cut) and cut <= now), 'sync_required')
        selected = {key: [] for key, _ in profiles}
        origins = set()
        for event in sorted(history._events(raw), key=lambda e: e.at):
            if max(matched, cut or 0) < event.at <= now and (key := _profile_key(event)) in selected:
                selected[key].append(event)
                origins.add(event.stored_origin)
        paused = (_paused_origins(conn, origins, now)
                  if origins and _has_ledger(conn, 'private_check_delay') else set())
        return dict(numbering='log' if profiles[0][1] is None else 'selection',
                    trimmed_at=cut if cut and cut > matched else None,
                    profiles=[_after_profile(i, key, before, selected[key], account['last_sync'], paused, now)
                              for i, (key, before) in enumerate(profiles, 1)])
    except _Refused as exc:
        return dict(reason=str(exc), profiles=[])
    except (TypeError, ValueError, RecursionError):
        return dict(reason='missing_context', profiles=[])


def _webshare_job(conn, review):
    if _has_ledger(conn, 'provider_webshare_job'):
        return conn.execute('SELECT * FROM provider_webshare_job WHERE review=?', (review,)).fetchone()


def _follow_up(conn, p, now, *, archive=False, desktop_view=False):
    # The original policy can outlive its period, controls and static entries.
    # Its historical allowance is still governed by the same ledger rules.
    decisions, _ = _decisions(conn, p, set(), now)
    submitted = [row for row in decisions.values() if row['decision'] == 'submitted']
    account = provider_sync._account(conn, p['source'])
    contexts = {}
    if submitted and _has_ledger(conn, 'provider_replacement_context'):
        contexts = {row['review']: row for row in conn.execute(
            'SELECT c.* FROM provider_replacement_context c JOIN provider_replacement d USING(review) '
            'WHERE d.source=? AND d.period_start=?', (p['source'], p['period_start']))}
    jobs = {}
    if submitted and p['source'] == 'webshare' and _has_ledger(conn, 'provider_webshare_job'):
        jobs = {row['review']: row for row in conn.execute(
            'SELECT j.review,j.state,j.plan_id FROM provider_webshare_job j JOIN provider_replacement d USING(review) '
            'WHERE d.source=? AND d.period_start=?', (p['source'], p['period_start']))}
    receipts = {}
    if submitted and _has_ledger(conn, 'provider_replacement_receipt'):
        receipts = {row['review']: row for row in conn.execute(
            'SELECT r.* FROM provider_replacement_receipt r JOIN provider_replacement d USING(review) '
            'WHERE d.source=? AND d.period_start=?', (p['source'], p['period_start']))}
    connected = provider_sync._account_id('system', p['source'], account['ref']) if account else None
    linked = {key: row for key, row in contexts.items() if row['account_id'] == connected}
    inventory = None
    if linked and account and not account['failure'] and not provider_sync._awaiting_review(conn, account):
        inventory = _inventory(conn, p['source'])
    entries = (_archive_entries(conn, linked) if archive else
               {_digest(entry): (n, entry) for n, entry in enumerate(p['static'], 1)})
    rows = []
    counts = dict(present=0, missing=0, recovered=0, unknown=0)
    for decision in sorted(submitted, key=lambda row: row['recorded_at']):
        context = contexts.get(decision['review'])
        item, entry = entries.get(context and context['entry_key'], (None, None))
        if (not context or not re.fullmatch('[a-f0-9]{64}', context['entry_key'])
                or not re.fullmatch('[a-f0-9]{64}', decision['address_key'])):
            state, reason = 'unknown', 'missing_context'
        elif not archive and not entry:
            state, reason = 'unknown', 'policy_entry_changed'
        else:
            _require(archive or entry['id'] not in p['already_submitted'], 'duplicate_decision')
            state, reason = _outcome(conn, entry, decision, context, account, connected, inventory, now)
        row = dict(recorded_at=decision['recorded_at'], state=state, reason=reason)
        if archive:
            _require(type(decision['failures']) is int and decision['failures'] >= _COUNT
                     and provider_sync._timestamp(decision['first_at']) and provider_sync._timestamp(decision['last_at'])
                     and decision['first_at'] <= decision['last_at'] <= decision['recorded_at'], 'invalid_storage')
            row.update(code=_request_code(decision['review']), failures=decision['failures'],
                       first_at=decision['first_at'], last_at=decision['last_at'])
        else:
            row['item'] = item
        job = jobs.get(decision['review'])
        if job:
            row['webshare_state'] = job['state']
            if desktop_view and archive:
                # The approval itself stays in the ledger. A manual entry
                # never gets this receipt, even with a matching address.
                row['approved_plan_id'] = str(job['plan_id'])
            if desktop_view and archive and job['state'] == 'unknown' and state == 'missing':
                from . import replacement_webshare as provider_replacement_webshare
                plan = provider_replacement_webshare.single_plan(conn, decision['review'])
                if plan is not None:
                    row['single_plan_id'] = str(plan)
        if decision['review'] in receipts:
            receipt = receipts[decision['review']]
            row['receipt'] = _receipt(receipt)
            row['receipt']['provider_confirmed'] = row.get('webshare_state') == 'completed'
            row['after_match'] = _after_match(conn, decision, context, receipt, row, account, inventory, now)
        rows.append(row)
        counts[state] += 1
    used = p['prior_used'] + len(submitted)
    sync = provider_sync._timestamp(account['last_sync']) if account and (linked or not archive) else None
    schema = 'provider-replacement-archive/1' if archive else 'provider-replacement-follow-up/1'
    return dict(schema=schema, source=p['source'], provider_changes=0,
                period_start=p['period_start'], period_end=p['period_end'], limit=p['limit'],
                used=used, remaining=max(0, p['limit'] - used), counts=counts, rows=rows,
                last_sync=sync, generated_at=now, dry_run=True)


@contextmanager
def _index(data, *, write):
    path = data / personal.PRIVATE_DB
    _require(path.is_file() and not path.is_symlink(), 'invalid_storage')
    uri = path.absolute().as_uri() + ('?mode=rw' if write else '?mode=ro')
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=OFF')
        if not write:
            conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        _require(conn.execute('PRAGMA application_id').fetchone()[0] == personal.APP_ID
                 and conn.execute('PRAGMA user_version').fetchone()[0] == 1, 'invalid_storage')
        yield conn


def _archive(data, selection=None, *, desktop_view=False):
    with _index(data, write=False) as conn:
        now = time.time()
        periods = []
        if _has_ledger(conn):
            # External usage can grow even when the last decision was kept.
            for source, start, end, limit, prior, count in conn.execute(
                    "SELECT source,period_start,period_end,max(allowance),max(prior_used),sum(decision='submitted') "
                    "FROM provider_replacement GROUP BY source,period_start,period_end "
                    "HAVING sum(decision='submitted')>0 ORDER BY period_start DESC,source"):
                _require(source in provider_sync.LABELS and _valid_period(start, end)
                         and type(limit) is int and type(prior) is int and 0 <= prior <= limit <= 1000000,
                         'invalid_storage')
                if selection == (source, start, end):
                    period = dict(source=source, period_start=start, period_end=end, limit=limit, prior_used=prior)
                    report = _follow_up(conn, period, now, archive=True, desktop_view=desktop_view)
                    if desktop_view and source == 'webshare':
                        from . import replacement_webshare as provider_replacement_webshare
                        batch = provider_replacement_webshare.saved_batch(conn, start, now)
                        if batch:
                            report['last_batch'] = batch
                    return report
                periods.append(dict(source=source, period_start=start, period_end=end, submitted=count))
        _require(selection is None, 'period_conflict')
        return dict(schema='provider-replacement-periods/1', periods=periods, generated_at=now,
                    provider_changes=0, dry_run=True)


def _submission(conn, source, code):
    _require(_has_ledger(conn), 'request_not_found')
    decisions = [row for row in conn.execute(
        "SELECT * FROM provider_replacement WHERE source=? AND decision='submitted'", (source,))
        if _request_code(row['review']) == code]
    _require(decisions, 'request_not_found')
    _require(len(decisions) == 1, 'ambiguous_request')
    decision, = decisions
    _require(_has_ledger(conn, 'provider_replacement_context')
             and _has_ledger(conn, 'provider_replacement_baseline'), 'missing_context')
    context = conn.execute(
        'SELECT c.*,b.access_key,b.inventory FROM provider_replacement_context c '
        'JOIN provider_replacement_baseline b USING(review) WHERE c.review=?', (decision['review'],)).fetchone()
    _require(context and re.fullmatch('[a-f0-9]{64}', context['entry_key'])
             and re.fullmatch('[a-f0-9]{64}', context['access_key']), 'missing_context')
    return decision, context


def _synced_account(conn, source, decision, context, now, *, matched=False):
    account = provider_sync._account(conn, source)
    _require(account and not account['failure'] and not provider_sync._awaiting_review(conn, account),
             'account_unavailable')
    connected = provider_sync._account_id('system', source, account['ref'])
    _require(connected and connected == context['account_id'], 'account_changed')
    synced = provider_sync._timestamp(account['last_sync'])
    _require(synced and synced <= now and (matched or now - _FRESH <= synced)
             and provider_sync._timestamp(context['last_sync'])
             and context['last_sync'] <= decision['recorded_at'] < synced, 'sync_required')
    return account


def _candidate(conn, source, entry, decision, context, now, *, change=None, matched=False, inventory=None):
    synced = _synced_account(conn, source, decision, context, now, matched=matched)['last_sync']
    matches, complete = _inventory(conn, source) if inventory is None else inventory
    _require(complete, 'incomplete_inventory')
    old = decision['address_key']
    _require(old not in matches, 'original_present')
    _require(not any(_digest(access) == context['access_key'] for access, in conn.execute('SELECT id FROM personal')),
             'incomplete_inventory')
    new = next((key for key, rows in matches.items() if any(r[0] == entry['id'] for r in rows)), None)
    _require(new, 'ownership_conflict')
    _require(len(matches[new]) == 1, 'ambiguous_address')
    _, revision, status, identity, _ = matches[new][0]
    _require(revision == entry['revision'], 'revision_conflict')
    _require(status not in ('delete_pending', 'unavailable', 'expired'), 'entry_unavailable')

    before = json.loads(context['inventory'], object_pairs_hook=unique_fields)
    _require(isinstance(before, dict) and all(re.fullmatch('[a-f0-9]{64}', key)
             and re.fullmatch('[a-f0-9]{64}', address) for key, address in before.items()), 'invalid_storage')
    originals = [key for key, address in before.items() if address == old]
    _require(len(originals) == 1, 'ambiguous_address')
    addresses = set(before.values())
    _require(new not in addresses, 'address_not_new')
    # A provider may keep the original row ID or issue a new one. Do not
    # cross two changed rows, even if both endpoints pass the same checks.
    retained = identity == originals[0]
    if not retained:
        _require(identity not in before and all(r[3] != originals[0] for rows in matches.values() for r in rows),
                 'identity_conflict')
    if change:
        _require(decision['recorded_at'] < change['observed'] <= synced
                 and (new, identity) == (change['address_key'], change['identity_key']), 'identity_conflict')
    if change and not matched:
        # A later refresh must not redirect a suggestion or turn a second
        # change, a duplicate or a row-ID swap into a unique pair.
        expected = dict(before)
        del expected[originals[0]]
        expected[identity] = new
        _require(all(len(group) == 1 for group in matches.values())
                 and {group[0][3]: key for key, group in matches.items()} == expected,
                 'identity_conflict')
    summary = dict(identity='retained' if retained else 'new', last_sync=synced,
                   added_addresses=len(matches.keys() - addresses), removed_addresses=len(addresses - matches.keys()))
    return new, summary, _digest(matches)


def _reconcile(data, request, revision, *, suggested=False, entries=None):
    if entries is None:
        _require(isinstance(request, dict) and set(request) == {'schema', 'source', 'code', 'replacement'}
                 and request['schema'] == 'provider-replacement-match/1' and isinstance(request['source'], str)
                 and request['source'] in provider_sync.LABELS and isinstance(request['code'], str)
                 and re.fullmatch('[a-f0-9]{12}', request['code']) and _valid_entry(request['replacement']))
    source, code = request['source'], request['code']
    _require(not suggested or source == 'webshare', 'invalid_request')
    with _index(data, write=revision is not None) as conn:
        now = time.time()
        decision, context = _submission(conn, source, code)
        review = decision['review']
        job = _webshare_job(conn, review)
        change = receipt = None
        position = {}
        if suggested:
            if _has_ledger(conn, 'provider_replacement_receipt'):
                receipt = conn.execute('SELECT * FROM provider_replacement_receipt WHERE review=?',
                                       (review,)).fetchone()
            _require(not receipt or revision is None, 'already_matched')
            if _has_ledger(conn, 'provider_replacement_change'):
                change = conn.execute('SELECT * FROM provider_replacement_change WHERE review=?', (review,)).fetchone()
                if receipt and change and receipt['entry_key'] != change['entry_key']:
                    change = None  # The operator independently matched another entry.
            if change or receipt:
                key = (receipt or change)['entry_key']
            else:
                # A multi-row refresh cannot produce a single-change suggestion.
                # Only an exact provider-confirmed pair can identify its entry.
                _require(job and job['state'] == 'completed', 'no_suggestion')
                from . import replacement_webshare as provider_replacement_webshare
                endpoints, _ = provider_replacement_webshare._batch_entries(conn)
                endpoint = job['new_endpoint']
                _require(endpoint in endpoints, 'no_suggestion')
                _require(not conn.execute('SELECT 1 FROM provider_webshare_job WHERE review<>? AND new_endpoint=?',
                                          (review, endpoint)).fetchone(), 'ambiguous_address')
                key = _digest(endpoints[endpoint])
            if entries is not None:
                # The private list stays in Desktop. Return only a one-based
                # position, never a provider, access or profile identifier.
                item = next((i for i, row in enumerate(entries, 1) if _digest(row) == key), None)
                _require(item, 'revision_conflict')
                position['item'] = item
                request = dict(schema='provider-replacement-match/1', source=source, code=code,
                               replacement=entries[item - 1])
            _require(_digest(request['replacement']) == key, 'revision_conflict')
        entry = request['replacement']
        new, summary, inventory = _candidate(conn, source, entry, decision, context, now,
                                             change=change, matched=bool(receipt))
        if job:
            _require(job['state'] == 'completed', 'submission_unconfirmed')
            endpoint = next(personal._records(conn, access_ids=[entry['id']]))['proxy']
            _require(job['new_endpoint'] == _digest([new, urlsplit(endpoint).port]), 'identity_conflict')
        if not receipt and _has_ledger(conn, 'provider_replacement_receipt'):
            _require(not conn.execute('SELECT 1 FROM provider_replacement_receipt '
                                      'WHERE review=? OR address_key=? OR entry_key=?',
                                      (review, new, _digest(entry))).fetchone(), 'already_matched')
        after = summary['last_sync']
        if receipt:
            _require(new == receipt['address_key'], 'identity_conflict')
            _verify_binding(conn, entry, context, receipt)
            after = max(after, _receipt(receipt)['matched_at'])
        evidence = _passing_evidence(conn, entry, after, context, now)
        report = dict(schema='provider-replacement-reconciliation/1', source=source, code=code,
                      provider_changes=0, provider_confirmed=bool(job), dry_run=revision is None,
                      generated_at=now, recorded_at=decision['recorded_at'], original='missing',
                      replacement='fresh_pass' if evidence else 'unverified', **summary, **position)
        if receipt:
            return dict(report, state='operator_matched', matched_at=receipt['matched_at'])
        if not evidence:
            _require(revision is None, 'checks_required')
            return dict(report, state='checks_required')
        proof = [request, tuple(decision), tuple(context), summary, inventory, evidence]
        if change:
            proof.append(tuple(change))
        digest = _digest(proof)
        if revision is None:
            return dict(report, state='confirmation_required', revision=digest)
        _require(digest == revision, 'revision_conflict')
        conn.execute(_RECEIPT)
        binding = _receipt_binding(conn, entry, context, new, now, summary['last_sync'], revision)
        conn.execute('INSERT INTO provider_replacement_receipt VALUES(?,?,?,?,?,?)',
                     (review, new, _digest(entry), now, summary['last_sync'], json.dumps([revision, binding])))
        return dict(report, state='operator_matched', matched_at=now)


def _refused_series(row, events):
    # personal_check._tcp_failure maps ConnectionRefusedError to proxy_error.
    # A timeout can qualify for offline review only.
    series = [e for e in events if e.at >= row['first_at']]
    return series if all(e.status in ('proxy_error', 'connect_refused') for e in series) else []


def _record(conn, p, report, keys, prior, samples, now, record, item, revision):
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
    if record == 'submitted':
        _remember(conn, p, p['static'][item - 1], revision, row, samples)


def _copy_index(blob):
    """Authenticate the PWV envelope, skipping the entire credential frame."""
    import getpass
    import warnings
    from cryptography.exceptions import InvalidTag
    from proxy_workbench.base import file_vault

    end = len(file_vault.MAGIC) + file_vault.SALT
    start = end + file_vault.NONCE
    _require(blob.startswith(file_vault.MAGIC) and len(blob) > start + 16 + 8, 'invalid_storage')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('Workbench file vault passphrase: ')
    except (getpass.GetPassWarning, EOFError, OSError, KeyboardInterrupt):
        raise _Refused('vault_password') from None
    _require(12 <= len(password) <= 1024 and password.strip(), 'vault_password')
    try:
        cipher = file_vault._cipher(password, blob[len(file_vault.MAGIC):end])
        data = cipher.decrypt(blob[end:start], blob[start:], blob[:end])
    except (InvalidTag, ValueError):
        raise _Refused('vault_unauthorized') from None
    size = int.from_bytes(data[:8], 'big')
    _require(0 < size < len(data) - 8, 'invalid_storage')
    return data[8 + size:]


def _quota_policy(path):
    # A standalone copy review must never accept this lower external count.
    policy = _private_json(path)
    _require(isinstance(policy, dict) and policy.get('schema') == 'provider-replacement-file-quota/1'
             and policy.get('source') == 'webshare' and 'prior_used' not in policy and 'external_used' in policy)
    policy['schema'] = 'provider-replacement-policy/1'
    policy['prior_used'] = policy.pop('external_used')
    return _validate(policy)


def _quota_inventory(conn, storage, now):
    # Account refs are independently random per store. The owner attests to
    # the account and plan. Check all Webshare rows, including unselected ones.
    source = 'webshare'
    account, = provider_sync._accounts(conn, source)
    account_id = provider_sync._account_id(storage, source, account['ref'])
    _require(account_id and not account['failure'] and not provider_sync._awaiting_review(conn, account)
             and provider_sync._timestamp(account['last_sync']) and now - _FRESH <= account['last_sync'] <= now)
    links = {}
    for identity, access in conn.execute(
            "SELECT row_key,access_id FROM provider_link WHERE instr(row_key, ':')=0 OR row_key GLOB 'webshare:*'"):
        _require(re.fullmatch('[a-f0-9]{64}', identity) and re.fullmatch('acc_[a-f0-9]{24}', access)
                 and access not in links)
        links[access] = identity
    _require(2 <= len(links) <= personal.MAX_ROWS and len(set(links.values())) == len(links))
    inventory = {}
    ids = list(links)
    for start in range(0, len(ids), 500):
        for row in personal._records(conn, access_ids=ids[start:start + 500]):
            entry = personal._public(row, storage)
            key = _address_key(source, row)
            _require(key not in inventory and entry['auth'] and entry['proxy'].startswith('http://')
                     and entry['status'] not in ('delete_pending', 'unavailable', 'expired'))
            inventory[key] = (_digest(links[row['id']]), entry['proxy'])
    _require(len(inventory) == len(ids))
    return account_id, account['last_sync'], inventory


def _system_quota(system, copy, p, prior, now):
    # Never reveal which connection, inventory row, submission or balance
    # failed verification. An unbound "kept" in this period also blocks use.
    try:
        _require(not _has_ledger(copy))
        account_id, synced, inventory = _quota_inventory(system, 'system', now)
        _require(_quota_inventory(copy, 'file', now)[2] == inventory)
        current, submitted = _decisions(system, p, prior, now)
        _require(current and len(prior) == p['prior_used'] and not prior.intersection(submitted))
        seen, plans, reserved = set(), set(), 0
        for row in system.execute("SELECT * FROM provider_replacement WHERE source='webshare' ORDER BY recorded_at"):
            start, end = row['period_start'], row['period_end']
            _require(_valid_period(start, end)
                     and start <= datetime.fromtimestamp(row['recorded_at'], timezone.utc).date().isoformat() < end)
            active = start == p['period_start']
            if row['decision'] == 'kept' and not active:
                continue
            key, review = row['address_key'], row['review']
            _require(row['decision'] == 'submitted' and key not in seen and re.fullmatch('[a-f0-9]{64}', key)
                     and re.fullmatch('[a-f0-9]{64}', review))
            seen.add(key)
            context, = system.execute(
                'SELECT c.account_id,c.last_sync,b.inventory FROM provider_replacement_context c '
                'JOIN provider_replacement_baseline b USING(review) WHERE c.review=?', (review,))
            _require(context['account_id'] == account_id and provider_sync._timestamp(context['last_sync'])
                     and context['last_sync'] <= min(synced, row['recorded_at']))
            before = json.loads(context['inventory'], object_pairs_hook=unique_fields)
            _require(isinstance(before, dict) and list(before.values()).count(key) == 1
                     and all(re.fullmatch('[a-f0-9]{64}', k) and re.fullmatch('[a-f0-9]{64}', v)
                             for k, v in before.items()))
            if key in inventory:
                _require(before.get(inventory[key][0]) == key)
            else:
                _require(synced > row['recorded_at'])
            if not active:
                continue
            hosts = json.loads(row['prior_hosts'])
            _require(isinstance(hosts, list) and all(re.fullmatch('[a-f0-9]{64}', h) for h in hosts)
                     and type(row['prior_used']) is int and len(set(hosts)) == len(hosts) == row['prior_used'])
            # Even an unknown or failed submission keeps its local reservation.
            job = _webshare_job(system, review)
            if job:
                plans.add(job['plan_id'])
                _require(type(job['plan_id']) is int and job['plan_id'] > 0 and len(plans) == 1
                         and type(job['available']) is int and 1 <= job['available'] <= 10
                         and p['limit'] <= 10 and 10 - job['available'] <= reserved + row['prior_used'])
            reserved += 1
        _require(reserved == len(current) and reserved + p['prior_used'] <= p['limit'])
        return current, submitted
    except (ValueError, KeyError, TypeError, IndexError, sqlite3.Error, personal.PersonalError,
            RecursionError, ArithmeticError, OSError):
        raise _Refused('system_quota_unverified') from None


@contextmanager
def _memory_index(raw):
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.row_factory = sqlite3.Row
        conn.deserialize(raw)
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA temp_store=MEMORY')
        conn.execute('PRAGMA query_only=ON')
        _require(conn.execute('PRAGMA application_id').fetchone()[0] == personal.APP_ID
                 and conn.execute('PRAGMA user_version').fetchone()[0] == 1
                 and conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
                 and conn.execute('PRAGMA foreign_key_check').fetchone() is None, 'invalid_storage')
        yield conn


def _quota_stamp(path):
    from proxy_workbench.workspace import transfer

    info = transfer._local_path(path).lstat()
    _require(transfer.regular_file(info) and info.st_nlink == 1, 'invalid_storage')
    for suffix in ('-wal', '-shm', '-journal'):
        try:
            path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        raise _Refused('invalid_storage')
    return transfer._stat_stamp(info)


def _file_review(path, policy, *, system_quota=None):
    from proxy_workbench.base import file_vault
    _require(file_vault.supported(), 'vault_unsupported')
    from proxy_workbench.workspace import transfer

    try:
        read_policy = _policy if system_quota is None else _quota_policy
        p = read_policy(transfer._local_path(policy))
        path = transfer._local_path(path)
        blob, before = transfer._read_regular_file(path, file_vault.MAX_SIZE)
        if system_quota is not None:
            db = transfer._local_path(system_quota / personal.PRIVATE_DB)
            stamp = _quota_stamp(db)
        with _memory_index(_copy_index(blob)) as conn:
            if system_quota is None:
                now = time.time()
                report, _, _, _ = _plan(conn, p, now, storage='file')
            else:
                raw, opened = transfer._read_regular_file(db, file_vault.MAX_SIZE)
                # SQLite header bytes 18–19 must both specify rollback mode.
                # A detached WAL database can omit committed reservations.
                _require(stamp == transfer._stat_stamp(opened) and raw[18:20] == b'\x01\x01', 'invalid_storage')
                with _memory_index(raw) as quota:
                    now = time.time()
                    report, _, _, _ = _plan(conn, p, now, storage='file', quota=quota)
                _require(_quota_stamp(db) == stamp, 'invalid_storage')
    except transfer.WorkspaceTransferError:
        raise _Refused('invalid_storage') from None
    _require(transfer._stat_stamp(path.lstat()) == transfer._stat_stamp(before), 'vault_changed')
    return dict(report, generated_at=now, dry_run=True)


def _run(data, p, *, record=None, item=None, revision=None, follow_up=False, desktop_view=False):
    with _index(data, write=bool(record)) as conn:
        now = time.time()
        if follow_up:
            return _follow_up(conn, p, now)
        report, keys, prior, samples = _plan(conn, p, now)
        if record:
            _record(conn, p, report, keys, prior, samples, now, record, item, revision)
            report, _, _, samples = _plan(conn, p, now)
            report['recorded'] = dict(item=item, decision=record)
            if record == 'submitted':
                report['recorded']['code'] = _request_code(revision)
        if desktop_view and p['source'] == 'webshare':
            # Display hint only. Preserve the CLI digest and independently
            # recheck eligibility before every online operation.
            for row, entry in zip(report['rows'], p['static']):
                if row['state'] == 'review':
                    row['webshare_eligible'] = bool(_refused_series(row, samples[entry['id']]))
        return dict(report, generated_at=now, dry_run=not record)


def _plan_id(value, reason):
    _require(isinstance(value, str) and re.fullmatch('[1-9][0-9]{0,18}', value)
             and int(value) < 2**63, reason)
    return int(value)


def desktop(data: Path, payload):
    """The owner route supplies the data root. No client file or path is accepted."""
    try:
        _require(type(payload) is dict, 'invalid_request')
        action = payload.get('action')
        if action in ('schedule-open', 'schedule-save', 'schedule-stop', 'schedule-run',
                      'schedule-keep', 'schedule-queue'):
            from . import replacement_schedule as provider_replacement_schedule
            return provider_replacement_schedule.desktop(data, payload)
        if action in ('queue-save', 'queue-open', 'queue-estimate', 'queue-prepare', 'queue-submit',
                      'queue-find-preview', 'queue-recover-preview', 'queue-poll-preview', 'queue-find-submission',
                      'webshare-status', 'webshare-status-batch', 'webshare-recover', 'webshare-recover-single'):
            from . import replacement_webshare as provider_replacement_webshare
            return provider_replacement_webshare.desktop_queue(data, payload)
        if action == 'list-periods':
            _require(set(payload) == {'action'}, 'invalid_request')
            if not (data / personal.PRIVATE_DB).exists():
                return dict(schema='provider-replacement-periods/1', periods=[], generated_at=time.time(),
                            provider_changes=0, dry_run=True)
            return _archive(data)
        if action == 'archive':
            _require(set(payload) == {'action', 'source', 'period_start', 'period_end'}
                     and isinstance(payload['source'], str) and payload['source'] in provider_sync.LABELS
                     and _valid_period(payload['period_start'], payload['period_end']), 'invalid_request')
            return _archive(data, (payload['source'], payload['period_start'], payload['period_end']),
                            desktop_view=True)
        if action == 'reconcile':
            _require(set(payload) == {'action', 'match'}, 'invalid_request')
            return _reconcile(data, payload['match'], None)
        if action == 'locate':
            _require(set(payload) == {'action', 'source', 'code', 'entries'} and payload['source'] == 'webshare'
                     and isinstance(payload['code'], str) and re.fullmatch('[a-f0-9]{12}', payload['code'])
                     and isinstance(payload['entries'], list) and len(payload['entries']) <= personal.MAX_ROWS
                     and all(_valid_entry(entry) for entry in payload['entries'])
                     and len({entry['id'] for entry in payload['entries']}) == len(payload['entries']),
                     'invalid_request')
            return _reconcile(data, payload, None, suggested=True, entries=payload['entries'])
        if action in ('confirm-replacement', 'confirm-suggestion'):
            _require(set(payload) == {'action', 'match', 'revision', 'confirm'} and payload['confirm'] is True
                     and isinstance(payload['revision'], str) and re.fullmatch('[a-f0-9]{64}', payload['revision']),
                     'invalid_request')
            return _reconcile(data, payload['match'], payload['revision'], suggested=action == 'confirm-suggestion')
        if action in ('preview', 'follow-up'):
            _require(set(payload) == {'action', 'policy'}, 'invalid_request')
            return _run(data, _validate(payload['policy']), follow_up=action == 'follow-up', desktop_view=True)
        _require(payload.get('confirm') is True and type(payload.get('item')) is int
                 and 1 <= payload['item'] <= _MAX_STATIC and isinstance(payload.get('revision'), str)
                 and re.fullmatch('[a-f0-9]{64}', payload['revision']), 'invalid_request')
        selection = {'action', 'policy', 'item', 'revision', 'confirm'}
        if action == 'webshare-preview':
            from . import replacement_webshare as provider_replacement_webshare
            _require(set(payload) == selection | {'plan_id', 'dry_run'} and payload['dry_run'] is True,
                     'invalid_request')
            plan_id = _plan_id(payload['plan_id'], 'invalid_request')
            policy = _validate(payload['policy'])
            return provider_replacement_webshare.preview(data, policy, plan_id, payload['item'], payload['revision'])
        _require(action == 'record' and set(payload) == selection | {'decision'}
                 and payload['decision'] in ('kept', 'submitted'), 'invalid_request')
        return _run(data, _validate(payload['policy']), record=payload['decision'],
                    item=payload['item'], revision=payload['revision'], desktop_view=True)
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
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument('--data', action='append', type=Path, help='existing system-store data directory')
    storage.add_argument('--file-copy', action='append', type=Path, metavar='FILE',
                         help='review a local encrypted .pwv copy with --policy --confirm-owner --dry-run only')
    parser.add_argument('--confirm-owner', action='append_const', const=True,
                        help='authorize opening your own --file-copy in memory for this review')
    parser.add_argument('--system-quota', action='append', type=Path, metavar='DIR',
                        help='check a stopped System log for a Webshare --file-copy with a file-quota policy')
    parser.add_argument('--confirm-same-account', action='append_const', const=True,
                        help='confirm both stores share one Webshare account and allowance for --system-quota')
    parser.add_argument('--policy', action='append', type=Path, help='private JSON policy, except for history or reconciliation')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list-periods', action='store_true', help='list periods with locally recorded requests')
    mode.add_argument('--archive', action='append', nargs=3, metavar=('SOURCE', 'START', 'END'),
                      help='read requests and checks after matching by profile without the original policy')
    mode.add_argument('--reconcile', action='append', type=Path, metavar='FILE',
                      help='compare a submitted request code with a new entry in a private JSON file')
    parser.add_argument('--confirm-replacement', action='append_const', const=True,
                        help='save the operator match locally with --reconcile and its exact --revision')
    mode.add_argument('--dry-run', action='store_true',
                      help='read-only preview (default). Set proposal_hours in the policy for a ranked batch')
    mode.add_argument('--webshare-preview', action='append_const', const=True,
                      help='approve one online dry run for this Webshare plan, item and revision')
    mode.add_argument('--webshare-recover-preview', action='append', metavar='JOB_ID',
                      help='verify a lost dry-run reply for this exact Webshare selection (GET only)')
    mode.add_argument('--webshare-prepare', action='append_const', const=True,
                      help='check the included quota and prepare an approval after a validated Webshare dry run')
    mode.add_argument('--webshare-submit', action='append', metavar='APPROVAL',
                      help='irreversibly replace one failed IP using one included slot with this exact approval')
    mode.add_argument('--webshare-status', action='append', metavar='CODE',
                      help='check a recorded Webshare submission by local code without resubmitting')
    mode.add_argument('--webshare-status-batch', action='append', metavar='CODE[,CODE...]',
                      help='check up to ten recorded Webshare jobs once and compare with the synced list (GET only)')
    mode.add_argument('--webshare-recover', action='append', nargs=2, metavar=('CODE', 'JOB_ID'),
                      help='verify a lost single or queued reply against Webshare history and a fresh sync (GET only)')
    parser.add_argument('--plan-id', action='append', help='Webshare plan number for preview, preparation or submission')
    parser.add_argument('--webshare-queue', action='append', metavar='ITEMS',
                        help='ordered proposal numbers, e.g. 3,1. Keep the original --revision for every step')
    parser.add_argument('--confirm-zero-cost', action='append_const', const=True,
                        help='confirm that this queued submission is included at no additional charge')
    mode.add_argument('--follow-up', action='store_true', help='read local submission and matched profile results')
    mode.add_argument('--record', action='append', choices=('submitted', 'kept'), help='local decision only')
    parser.add_argument('--item', action='append', type=int, help='one-based position in the static list')
    parser.add_argument('--revision', action='append', help='exact review digest')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        for name in ('data', 'file_copy', 'confirm_owner', 'system_quota', 'confirm_same_account',
                     'policy', 'record', 'item', 'revision',
                     'webshare_preview', 'plan_id',
                     'webshare_prepare', 'webshare_submit', 'webshare_status', 'webshare_queue', 'confirm_zero_cost',
                     'webshare_status_batch', 'webshare_recover', 'webshare_recover_preview',
                     'archive', 'reconcile', 'confirm_replacement'):
            values = getattr(args, name)
            if values is not None:
                _require(len(values) == 1, 'invalid_arguments')
                setattr(args, name, values[0])
        preview_id = (None if args.webshare_recover_preview is None
                      else _plan_id(args.webshare_recover_preview, 'invalid_arguments'))
        online = bool(args.webshare_preview or preview_id or args.webshare_prepare or args.webshare_submit is not None)
        queued = args.webshare_queue is not None
        _require(not queued or online or not (args.record or args.follow_up or args.archive or args.reconcile
                                              or args.list_periods or args.webshare_status or args.webshare_recover
                                              or args.webshare_status_batch is not None),
                 'invalid_arguments')
        _require(bool(args.confirm_zero_cost) == bool(queued and args.webshare_submit is not None), 'invalid_arguments')
        selection = bool(args.record or online)
        _require(selection == (args.item is not None) and (not args.confirm_replacement or args.reconcile)
                 and bool(selection or queued or args.confirm_replacement) == (args.revision is not None)
                 and (args.revision is None or re.fullmatch('[a-f0-9]{64}', args.revision))
                 and (args.webshare_submit is None or re.fullmatch('[a-f0-9]{64}', args.webshare_submit))
                 and (args.webshare_status is None or re.fullmatch('[a-f0-9]{12}', args.webshare_status))
                 and (online or queued) == (args.plan_id is not None), 'invalid_arguments')
        history_mode = bool(args.list_periods or args.archive)
        standalone = (history_mode or args.reconcile or args.webshare_status or args.webshare_recover
                      or args.webshare_status_batch is not None)
        _require(bool(standalone) == (args.policy is None), 'invalid_arguments')
        _require(bool(args.confirm_owner) == (args.file_copy is not None), 'invalid_arguments')
        _require(bool(args.confirm_same_account) == (args.system_quota is not None)
                 and (args.system_quota is None or args.file_copy is not None), 'invalid_arguments')
        if args.file_copy is not None:
            _require(args.dry_run and not queued, 'invalid_arguments')
            result = _file_review(args.file_copy, args.policy, system_quota=args.system_quota)
        elif args.reconcile:
            result = _reconcile(args.data, _private_json(args.reconcile), args.revision)
        elif history_mode:
            if args.archive:
                source, start, end = args.archive
                _require(source in provider_sync.LABELS and _valid_period(start, end), 'invalid_arguments')
            result = _archive(args.data, tuple(args.archive) if args.archive else None)
        elif args.webshare_recover:
            from . import replacement_webshare as provider_replacement_webshare
            code, job_id = args.webshare_recover
            _require(re.fullmatch('[a-f0-9]{12}', code), 'invalid_arguments')
            result = provider_replacement_webshare.recover(args.data, code, _plan_id(job_id, 'invalid_arguments'))
        elif args.webshare_status:
            from . import replacement_webshare as provider_replacement_webshare
            result = provider_replacement_webshare.status(args.data, args.webshare_status)
        elif args.webshare_status_batch is not None:
            from . import replacement_webshare as provider_replacement_webshare
            result = provider_replacement_webshare.status_batch(args.data, args.webshare_status_batch)
        elif queued:
            from . import replacement_webshare as webshare
            result = webshare.queue(args.data, args.policy, _plan_id(args.plan_id, 'invalid_arguments'),
                                    args.revision, args.webshare_queue, args.item, args.webshare_preview,
                                    args.webshare_submit, preview_id=preview_id)
        elif online:
            from . import replacement_webshare as webshare
            plan_id = _plan_id(args.plan_id, 'invalid_arguments')
            if preview_id is not None:
                result = webshare.recover_preview(args.data, args.policy, plan_id, args.item, args.revision, preview_id)
            elif args.webshare_preview:
                result = webshare.preview(args.data, args.policy, plan_id, args.item, args.revision)
            else:
                result = webshare.prepare_or_submit(args.data, args.policy, plan_id, args.item,
                                                     args.revision, args.webshare_submit)
        else:
            result = _run(args.data, _policy(args.policy), record=args.record, item=args.item,
                          revision=args.revision, follow_up=args.follow_up)
    except _Refused as exc:
        result = dict(error=str(exc), provider_changes=0)
    except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, RecursionError, ArithmeticError,
            personal.PersonalError):
        result = dict(error='unavailable', provider_changes=0)
    print(json.dumps(result, sort_keys=True))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    raise SystemExit(main())
