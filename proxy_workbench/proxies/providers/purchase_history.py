"""Per-access acceptance of one purchased batch from saved private checks.

No network, credential resolution or writes. The optional endpoint review
uses the operator's configured local network facts. Complements :mod:`provider_audit`, which
works on a saved provider report; this module reads the already open private
stores directly, like :func:`provider_report.build`.

Contract (schema ``purchase-history/1``)
========================================

``build(connections, request, now=None, *, public_conn=None, asn_lookup=None, denylist_path=None) -> dict``

* ``connections`` -- ``PersonalDesk._db``: a mapping of storage name to an open
  ``sqlite3.Connection``, or an iterable of connections. Only read; no tables
  are created and no databases are opened.
* ``request`` -- a JSON object with these keys. Supply at least one of
  ``refund_until`` and ``renewal_days``. Country and traffic limit are optional::

      provider          label exactly as saved in My proxies (1..80 chars,
                        URLs, "@", host:port:user:pass and IP addresses rejected)
      purchased_from    } accesses of that provider added to My proxies in
      purchased_until   } [purchased_from, purchased_until] form the batch
      checks_from       } saved checks in [checks_from, checks_until] count;
      checks_until      } purchased_from <= checks_from < checks_until <= now
      refund_until      refund deadline; checks_until <= refund_until and
                        purchased_until <= refund_until
      renewal_days      optional expiration window, 1..366 UTC calendar days
      country           expected exit country, ISO 3166-1 alpha-2
      network_type      optional expected endpoint type, never an exit claim
      public_overlap    optional comparison with the local public base
      blacklist_overlap optional comparison with an explicit local IP/CIDR denylist
      traffic_limit_mb  refund traffic limit in decimal MB, 1..10**12
      include_timeline  optional per-item list of check times and statuses (bool)
      acceptance_summary    optional automatic anonymous acceptance summary (bool)
      acceptance_stale_hours optional freshness cutoff in hours, 1..8784 (requires
                            acceptance_summary=True; defaults to 24)

  Times are Unix seconds or ISO 8601 strings with an explicit offset or ``Z``;
  every span is at most 366 days. A batch holds at most 500 accesses.
  Invalid input raises :class:`PurchaseError` (a ``ValueError``) whose ``code``
  is one of ``invalid_request``, ``invalid_provider``, ``invalid_time``,
  ``invalid_interval``, ``invalid_country``, ``invalid_limit``, ``invalid_network_type``,
  ``too_many_items``.

The result is JSON-ready and holds no provider label, access ID, endpoint,
login, secret, note, URL, site or exit address::

    {schema, generated_at,
     conditions: {purchased_from, purchased_until, checks_from, checks_until,
                  refund_until, country, traffic_limit_bytes},
     refund: {deadline, deadline_at, remaining_seconds, passed},
     summary: {items, fault_confirmed, unconfirmed, intermittent, working,
               not_attributable, unchecked, country_mismatch},
     coverage: {complete, checked_items, unchecked_items, truncated_items,
                rotated_items},
     traffic: {gateway_bytes, check_bytes, total_bytes, limit_bytes,
               exceeded, lower_bound},
     items: [item, ...],   # ordered by added_at, numbered from 1
     notes: [code, ...]}   # applicable limitations, fixed codes

    item = {item, added_at, expires, verdict, failing_since,
            observations, passed, access_failures, site_failures, unknown,
            statuses: {status: count},
            first_check_at, last_check_at, last_passed_at,
            access_failure_at: [unix seconds, ...],
            country: {matched, mismatched, unrecorded} | None,
            country_evidence: {status, primary, secondary, counts, last_conflict_at} | None,
            traffic: {gateway_bytes, check_bytes},
            truncated, rotated}

An item may also have ``exit_quality`` ({network, denylist, at}) from its
latest in-window check. It never supplies evidence about the entry endpoint.

With ``include_timeline=True``, ``conditions.include_timeline`` is true and
each item has ``timeline``, a list of {at, status} pairs in observation order.

When requested, ``renewal`` summarises saved expiry dates and the previous
24 hours of checks. Each item then has a ``renewal_status``. Without a supplied
deadline, ``refund`` is null and ``conditions`` omits ``refund_until``. When
``acceptance_summary`` is true, ``acceptance_summary`` provides a
``purchase-acceptance/1`` evaluation over the built report without altering
existing fields.

Verdicts use only conclusive checks (``passed`` and access failures, see
``personal_history.PROXY_FAILURES``) in time order: ``fault_confirmed`` -- the
last two or more are access failures; ``unconfirmed`` -- one access failure and
no success; ``intermittent`` -- successes and access failures;
``working`` -- successes only; ``not_attributable`` -- only site failures or
inconclusive outcomes; ``unchecked`` -- no saved check in the window.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import os
import re
import sqlite3
import time

from proxy_workbench.base.storage import db
from ..own import exit_country, history
from proxy_workbench.network import facts as network_facts
from . import report, purchase_acceptance, purchase_denylist


SCHEMA = 'purchase-history/1'
CROSSCHECK_ENV = 'PROXY_WORKBENCH_PURCHASE_NETWORK_FACTS'
MAX_SPAN = 366 * history.DAY
MAX_ITEMS = 500
MAX_LIMIT_MB = 10**12
MIN_CONFIRMED = 2
VERDICTS = ('fault_confirmed', 'unconfirmed', 'intermittent', 'working', 'not_attributable', 'unchecked')
_FIELDS = frozenset({'provider', 'purchased_from', 'purchased_until', 'checks_from', 'checks_until'})
_OPTIONAL = frozenset({'country', 'traffic_limit_mb', 'refund_until', 'renewal_days',
                       'network_type', 'public_overlap', 'blacklist_overlap',
                       'acceptance_summary', 'acceptance_stale_hours', 'include_timeline'})
_RENEWAL_STATES = ('fault_confirmed', 'working', 'unchecked', 'stale', 'incomplete', 'inconclusive')
_ISO = re.compile(r'\d{4}-\d{2}-\d{2}T[0-9:.]{5,15}(?:Z|[+-]\d{2}:\d{2})')


class PurchaseError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _time(value):
    if isinstance(value, str):
        if not _ISO.fullmatch(value):
            raise PurchaseError('invalid_time')
        try:
            value = datetime.fromisoformat(value).timestamp()
        except (ValueError, OverflowError):
            raise PurchaseError('invalid_time') from None
    if not history._number(value):
        raise PurchaseError('invalid_time')
    return value


def parse_request(request, now):
    """Validate and normalise. Returns (provider, conditions)."""
    if (not isinstance(request, Mapping) or not _FIELDS <= set(request) <= _FIELDS | _OPTIONAL
            or not ('refund_until' in request or 'renewal_days' in request)):
        raise PurchaseError('invalid_request')
    try:
        provider = report._provider_label(request['provider'])
    except report.ReportError:
        raise PurchaseError('invalid_provider') from None
    times = {key: _time(request[key]) for key in sorted(_FIELDS - {'provider'})}
    bought, bought_end = times['purchased_from'], times['purchased_until']
    start, end = times['checks_from'], times['checks_until']
    if not (bought <= bought_end and bought <= start < end <= now
            and max(bought_end - bought, end - start) <= MAX_SPAN):
        raise PurchaseError('invalid_interval')
    if 'refund_until' in request:
        deadline = times['refund_until'] = _time(request['refund_until'])
        if not max(end, bought_end) <= deadline <= bought + MAX_SPAN:
            raise PurchaseError('invalid_interval')
    if 'renewal_days' in request:
        days = request['renewal_days']
        if type(days) is not int or not 1 <= days <= 366:
            raise PurchaseError('invalid_interval')
        times['renewal_days'] = days
    expected = request.get('network_type', '')
    if type(expected) is not str or expected == 'unknown' or (expected and expected not in network_facts.TYPES):
        raise PurchaseError('invalid_network_type')
    if expected:
        times['network_type'] = expected
    overlap = request.get('public_overlap', False)
    if type(overlap) is not bool:
        raise PurchaseError('invalid_request')
    if overlap:
        times['public_overlap'] = True
    blacklist = request.get('blacklist_overlap', False)
    if type(blacklist) is not bool:
        raise PurchaseError('invalid_request')
    if blacklist:
        times['blacklist_overlap'] = True
    timeline = request.get('include_timeline', False)
    if type(timeline) is not bool:
        raise PurchaseError('invalid_request')
    if timeline:
        times['include_timeline'] = True
    acceptance = request.get('acceptance_summary', False)
    if type(acceptance) is not bool:
        raise PurchaseError('invalid_request')
    if acceptance:
        times['acceptance_summary'] = True
    if 'acceptance_stale_hours' in request:
        if not acceptance:
            raise PurchaseError('invalid_request')
        stale_hours = request['acceptance_stale_hours']
        if type(stale_hours) is not int or not 1 <= stale_hours <= purchase_acceptance.MAX_STALE_HOURS:
            raise PurchaseError('invalid_interval')
        times['acceptance_stale_hours'] = stale_hours
    country = request.get('country')
    if country is not None:
        if not isinstance(country, str) or not re.fullmatch('[A-Za-z]{2}', country):
            raise PurchaseError('invalid_country')
        country = country.upper()
    limit = request.get('traffic_limit_mb')
    if limit is not None and (type(limit) is not int or not 1 <= limit <= MAX_LIMIT_MB):
        raise PurchaseError('invalid_limit')
    return provider, dict(times, country=country, traffic_limit_bytes=None if limit is None else limit * 1_000_000)


def providers(connections):
    # The purchase selector must preserve exact labels, including expired
    # entries. Concurrency groups fold distinct labels together.
    labels = set()
    for conn in connections.values():
        for label, in conn.execute(
                "SELECT DISTINCT p.provider FROM personal p JOIN accesses a ON a.id=p.id "
                "WHERE p.status!='delete_pending' AND p.revision=a.access_revision"):
            try:
                labels.add(report._provider_label(label))
            except report.ReportError:
                continue
    return sorted(labels, key=lambda value: (value.casefold(), value))


def _batch(conn, provider, bought, bought_end, now):
    """Current revisions of one provider's accesses added in the purchase interval."""
    def exists(name):
        return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    traffic = exists('private_traffic')
    trimmed = exists('personal_history')
    sql = f"""SELECT p.id,a.created_at,a.rotated_at,p.expires,p.provider,
                     {'t.bytes' if traffic else 'NULL'},{'h.trimmed_at' if trimmed else 'NULL'}
              FROM personal p JOIN accesses a ON a.id=p.id
              {'LEFT JOIN private_traffic t ON t.id=p.id' if traffic else ''}
              {'LEFT JOIN personal_history h ON h.id=p.id AND h.revision=p.revision' if trimmed else ''}
              WHERE p.revision=a.access_revision AND p.status!='delete_pending'
                AND a.created_at BETWEEN ? AND ?"""
    found = {}
    for key, added, rotated, expires, label, used, cut in conn.execute(sql, (bought, min(now, bought_end))):
        if not history._number(added) or not isinstance(label, str) or label.strip() != provider:
            continue
        if len(found) >= MAX_ITEMS:
            raise PurchaseError('too_many_items')
        try:
            expires = datetime.strptime(expires, '%Y-%m-%d').date().isoformat() if expires else None
        except (TypeError, ValueError):
            expires = None
        found[key] = dict(added=added, rotated=rotated if history._number(rotated) else None, expires=expires,
                          gateway=used if type(used) is int and used >= 0 else 0,
                          trimmed=cut if history._number(cut) else None)
    if not found:
        return {}
    # Reuse the history reader for revision checks, provider sanitising, event
    # validation and dropping future readings; keep only this provider's batch.
    result = {}
    for key, rev, label, _, _, _, _, events, facts in history._rows(
            conn, now, access_ids=found, include_facts=True):
        if key in found and label == provider:
            result[key] = dict(found[key], revision=rev, events=events, facts=facts)
    return result


def _verdict(conclusive):
    """conclusive: passed / access-failure booleans in time order (True = passed)."""
    if not conclusive:
        return None, 0
    trailing = len(conclusive) - (max(i for i, ok in enumerate(conclusive) if ok) + 1 if any(conclusive) else 0)
    failures = conclusive.count(False)
    if trailing >= MIN_CONFIRMED:
        return 'fault_confirmed', trailing
    if not failures:
        return 'working', 0
    return ('intermittent' if any(conclusive) else 'unconfirmed'), trailing


def _country_evidence(events, facts):
    counts = dict.fromkeys(exit_country.STATES, 0)
    latest = latest_at = last_conflict = None
    for event in events:
        evidence = history.country_evidence(event, facts)
        if evidence:
            counts[evidence.status] += 1
            if evidence.status == 'conflict':
                last_conflict = event.at
            if event.at != latest_at or evidence.tie_key() > latest.tie_key():
                latest, latest_at = evidence, event.at
    if latest:
        return dict(latest._asdict(), counts=counts, last_conflict_at=last_conflict)
    return None


def _latest_exit_quality(events, access, cutoff):
    """No fallback to another profile, an older success or an earlier revision."""
    if not events:
        return None
    latest = events[-1]
    if (latest.at < cutoff or (len(events) > 1 and events[-2].at == latest.at)
            or (access['trimmed'] is not None and latest.at <= access['trimmed'])):
        return None
    rotated = access['rotated']
    if access['revision'] > 1 and (rotated is None or not access['added'] <= rotated <= latest.at):
        return None
    labels = history.exit_quality(latest, access['facts'])
    if labels:
        return dict(network=labels.network, denylist=labels.denylist, at=latest.at)
    return None


def _item(number, access, conditions, cutoff):
    start, end, expected = conditions['checks_from'], conditions['checks_until'], conditions['country']
    first = max(start, access['added'])
    events = sorted((e for e in access['events'] if first <= e.at <= end), key=lambda e: e.at)
    statuses = Counter(e.status for e in events)
    passed = statuses['passed']
    proxy = sum(statuses[s] for s in history.PROXY_FAILURES)
    site = sum(statuses[s] for s in history.SITE_FAILURES)
    conclusive = [e for e in events if e.status == 'passed' or e.status in history.PROXY_FAILURES]
    verdict, trailing = _verdict([e.status == 'passed' for e in conclusive])
    if verdict is None:
        verdict = 'not_attributable' if events else 'unchecked'
    country = None
    if expected:
        seen = [e.country for e in events if e.status == 'passed']
        matched = sum(code == expected for code in seen)
        unrecorded = seen.count(None)
        country = dict(matched=matched, mismatched=len(seen) - matched - unrecorded, unrecorded=unrecorded)
    # Consumption since purchase counts toward a refund limit, not just the window.
    spent = sum(e.traffic for e in access['events'] if e.at >= access['added'])
    rotated = access['revision'] > 1 and (access['rotated'] is None or access['rotated'] > start)
    item = dict(item=number, added_at=access['added'], expires=access['expires'], verdict=verdict,
                failing_since=conclusive[-trailing].at if verdict == 'fault_confirmed' else None,
                observations=len(events), passed=passed, access_failures=proxy, site_failures=site,
                unknown=len(events) - passed - proxy - site,
                statuses=dict(sorted(statuses.items())),
                first_check_at=events[0].at if events else None,
                last_check_at=events[-1].at if events else None,
                last_passed_at=max((e.at for e in events if e.status == 'passed'), default=None),
                access_failure_at=[e.at for e in events if e.status in history.PROXY_FAILURES],
                country=country, country_evidence=_country_evidence(events, access['facts']),
                traffic=dict(gateway_bytes=access['gateway'], check_bytes=spent),
                truncated=access['trimmed'] is not None and access['trimmed'] >= start,
                rotated=rotated,
                # Check bytes span the purchase, even when the displayed
                # verdict window starts after the last credential change.
                _short=access['revision'] > 1 or (
                    access['trimmed'] is not None and access['trimmed'] >= access['added']))
    quality = _latest_exit_quality(events, access, cutoff)
    if quality:
        item['exit_quality'] = quality
    if conditions.get('include_timeline'):
        item['timeline'] = [dict(at=e.at, status=e.status) for e in events]
    return item


def _renewal_window(now, days):
    if type(days) is not int or not 1 <= days <= 366:
        raise PurchaseError('invalid_interval')
    try:
        start = datetime.fromtimestamp(now, timezone.utc).date()
        through = start + timedelta(days=days - 1)
    except (OverflowError, OSError, ValueError):
        raise PurchaseError('invalid_interval') from None
    return start.isoformat(), through.isoformat(), max(0, now - history.DAY)


def _renewal_state(access, since, now):
    # Use the current revision, independently of the older refund window.
    rev, added = access['revision'], access['added']
    if type(rev) is not int or rev < 1 or not history._number(added):
        return 'incomplete'
    rotated = access['rotated'] if rev > 1 else added
    trimmed = access['trimmed']
    if (rotated is None or not history._number(rotated) or not added <= rotated <= now
            or (trimmed is not None and (not history._number(trimmed) or trimmed >= since))):
        return 'incomplete'
    events = [e for e in access['events'] if e.at >= rotated]
    if not events:
        return 'unchecked'
    # Checks from different profiles at the same instant are one observation
    # for confirmation, and conflicting evidence cannot be ordered.
    outcomes = {}
    for event in events:
        if event.status == 'passed' or event.status in history.PROXY_FAILURES:
            outcomes.setdefault(event.at, set()).add(event.status == 'passed')
    if not outcomes:
        return 'inconclusive'
    latest = max(outcomes)
    if latest < since:
        return 'stale'
    if latest < max(e.at for e in events) or len(outcomes[latest]) != 1:
        return 'inconclusive'
    if outcomes[latest] == {True}:
        return 'working'
    recent = sorted(at for at in outcomes if at >= since)
    if len(recent) >= MIN_CONFIRMED and all(outcomes[at] == {False} for at in recent[-MIN_CONFIRMED:]):
        return 'fault_confirmed'
    return 'inconclusive'


def _renewal(items, accesses, now, days):
    first_date, last_date, since = _renewal_window(now, days)
    counts = Counter()
    for item, (_, access) in zip(items, accesses):
        expires = item['expires']
        if not expires:
            state = 'unknown_expiry'
        elif expires < first_date:
            state = 'expired'
        elif expires > last_date:
            state = 'later'
        else:
            state = _renewal_state(access, since, now)
        item['renewal_status'] = state
        counts[state] += 1
    return dict(from_date=first_date, through_date=last_date, checks_from=since,
                due=sum(counts[key] for key in _RENEWAL_STATES),
                **{key: counts[key] for key in (*_RENEWAL_STATES, 'unknown_expiry', 'expired', 'later')})


def _endpoints(conn, batch):
    """Keep the original order and all items even when endpoint evidence is missing."""
    from ..checks.engine import normalize_custom
    if not batch:
        return
    sql = f"""SELECT a.id,a.access_revision,a.endpoint_id,e.canonical
              FROM accesses a JOIN endpoints e ON e.id=a.endpoint_id
              WHERE a.id IN ({','.join('?' for _ in batch)})"""
    try:
        for key, revision, endpoint, canonical in conn.execute(sql, tuple(batch)):
            if (revision == batch[key]['revision'] and type(canonical) is str and 0 < len(canonical) <= 512
                    and db.endpoint_id(canonical) == endpoint and normalize_custom(canonical) == canonical):
                batch[key]['endpoint'] = canonical
    except sqlite3.Error:
        for access in batch.values():
            access.pop('endpoint', None)


def _sources():
    """Pin both local inputs before either index or ASN lookup is read."""
    try:
        paths = [network_facts._path(os.environ.get(key, ''), absolute=True)
                 for key in (network_facts.ENV_NAME, CROSSCHECK_ENV)]
        return tuple((path, network_facts._stamp(path)) for path in paths)
    except network_facts.FactError:
        return None


def _crosscheck(sources, facts, endpoints, types, asn_lookup):
    if not sources or facts is None or facts.revision != sources[0][1]:
        return 'unavailable', None
    path, revision = sources[1]
    if revision[:2] == facts.revision[:2]:
        return 'duplicate', None
    try:
        other = network_facts.NetworkFacts.from_file(path)
    except network_facts.FactError:
        return 'unavailable', None
    if other.revision != revision:
        return 'unavailable', None
    # A byte copy, recompressed file or reordered copy cannot corroborate
    # itself. Compare validated, sorted range data rather than filenames.
    if other._ranges == facts._ranges:
        return 'duplicate', None
    secondary = network_facts.lookup_types(endpoints, other, asn_lookup=asn_lookup)
    results = []
    for endpoint, first, second in zip(endpoints, types, secondary, strict=True):
        ip = network_facts.endpoint_ip(endpoint)
        if ('unknown' in (first, second) or not facts.explicit_type(ip) or not other.explicit_type(ip)):
            results.append('unknown')
        else:
            results.append('agreed' if first == second else 'disputed')
    return 'ready', results


def _network(items, endpoints, expected, asn_lookup):
    enabled = bool(os.environ.get(CROSSCHECK_ENV))
    sources = _sources() if enabled else None
    facts, error = network_facts.configured()
    state = network_facts.status(facts, error)['state']
    types = network_facts.lookup_types(endpoints, facts, asn_lookup=asn_lookup)
    if enabled:
        cross_state, results = _crosscheck(sources, facts, endpoints, types, asn_lookup)
    # Never present the previous file's classification if it was replaced
    # during this review. A normal second lookup reuses the validated cache.
    if facts is not None and network_facts.configured()[0] is not facts:
        state = 'error'
        types = ['unknown'] * len(items)
    counts = dict(matched=0, mismatched=0, unknown=0)
    for item, kind in zip(items, types, strict=True):
        match = 'unknown' if kind == 'unknown' else 'matched' if kind == expected else 'mismatched'
        item.update(network_type=kind, network_match=match)
        counts[match] += 1
    if enabled:
        # A change in *either* file during either lookup invalidates the pair.
        if state != 'ready' or _sources() != sources:
            cross_state, results = 'unavailable', None
        cross = dict(agreed=0, disputed=0, unknown=0)
        for item, result in zip(items, results if results is not None else ['unknown'] * len(items), strict=True):
            item['network_crosscheck'] = result
            cross[result] += 1
        counts['crosscheck'] = dict(cross, state=cross_state)
    return dict(counts, state=state)


def _public_overlap(items, endpoints, conn):
    """One indexed lookup per distinct key in one statement, without exporting those keys."""
    keys = {db.endpoint_id(value) for value in endpoints if value}
    listed = None
    if conn is not None:
        # A missing or archived public base cannot establish a negative result.
        marks = ','.join('?' for _ in keys) or 'NULL'
        sql = f"""SELECT m.endpoint_id,e.canonical FROM collections c
                  LEFT JOIN membership m ON m.collection_id=c.id AND m.endpoint_id IN ({marks})
                  LEFT JOIN endpoints e ON e.id=m.endpoint_id
                  WHERE c.id=? AND c.kind='public' AND c.archived_at IS NULL"""
        try:
            rows = dict(conn.execute(sql, (*keys, db.PUBLIC_COLLECTION_ID)))
            if rows:
                listed = rows
        except sqlite3.Error:
            pass
    counts = dict(matched=0, not_listed=0, unknown=0)
    for item, endpoint in zip(items, endpoints, strict=True):
        match = 'unknown'
        if endpoint and listed is not None:
            key = db.endpoint_id(endpoint)
            if key not in listed:
                match = 'not_listed'
            elif listed[key] == endpoint:
                match = 'matched'
        item['public_overlap'] = match
        counts[match] += 1
    return dict(counts, state='ready' if listed is not None else 'unavailable')


def build(connections, request, now=None, *, public_conn=None, asn_lookup=None, denylist_path=None):
    """Anonymous per-access acceptance table for one purchased batch."""
    now = time.time() if now is None else now
    if not history._number(now):
        raise PurchaseError('invalid_time')
    provider, conditions = parse_request(request, now)
    review_endpoints = ('network_type' in conditions or 'public_overlap' in conditions
                        or 'blacklist_overlap' in conditions)
    if isinstance(connections, Mapping):
        connections = connections.values()
    conns = tuple(dict.fromkeys(connections))
    accesses = []
    for store, conn in enumerate(conns):
        found = _batch(conn, provider, conditions['purchased_from'], conditions['purchased_until'], now)
        if review_endpoints:
            _endpoints(conn, found)
        for key, access in found.items():
            accesses.append(((access['added'], store, key), access))
            if len(accesses) > MAX_ITEMS:
                raise PurchaseError('too_many_items')
    accesses.sort(key=lambda pair: pair[0])
    cutoff = purchase_acceptance.exit_quality_cutoff(conditions, now)
    items = [_item(n, access, conditions, cutoff) for n, (_, access) in enumerate(accesses, 1)]
    # Strip every internal flag, including the rows after the first short history.
    short = False
    for item in items:
        short |= item.pop('_short')

    summary = dict(items=len(items), **{v: sum(i['verdict'] == v for i in items) for v in VERDICTS},
                   country_mismatch=sum(bool(i['country'] and i['country']['mismatched']) for i in items))
    unchecked = summary['unchecked']
    truncated = sum(i['truncated'] for i in items)
    rotated = sum(i['rotated'] for i in items)
    gateway = sum(i['traffic']['gateway_bytes'] for i in items)
    checks = sum(i['traffic']['check_bytes'] for i in items)
    limit = conditions['traffic_limit_bytes']
    deadline = conditions.get('refund_until')
    notes = [code for code, applies in (
        ('no_items', not items),
        ('unchecked_items', unchecked),
        ('history_truncated', truncated),
        ('credentials_rotated', rotated),
        ('traffic_lower_bound', short),
        ('country_unrecorded', any(i['country'] and i['passed'] and not i['country']['matched']
                                   and not i['country']['mismatched'] for i in items)),
        ('refund_deadline_passed', deadline is not None and now > deadline),
    ) if applies]
    result = dict(
        schema=SCHEMA, generated_at=now, conditions=conditions,
        refund=None if deadline is None else dict(
            deadline=datetime.fromtimestamp(deadline, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            deadline_at=deadline, remaining_seconds=max(0, deadline - now), passed=now > deadline),
        summary=summary,
        coverage=dict(complete=bool(items) and not (unchecked or truncated or rotated),
                      checked_items=len(items) - unchecked, unchecked_items=unchecked,
                      truncated_items=truncated, rotated_items=rotated),
        traffic=dict(gateway_bytes=gateway, check_bytes=checks, total_bytes=gateway + checks, limit_bytes=limit,
                     exceeded=None if limit is None or (short and gateway + checks <= limit)
                     else gateway + checks > limit, lower_bound=short),
        items=items, notes=notes)
    if 'renewal_days' in conditions:
        result['renewal'] = _renewal(items, accesses, now, conditions['renewal_days'])
    if review_endpoints:
        endpoints = [access.get('endpoint') for _, access in accesses]
        if 'network_type' in conditions:
            result['network'] = _network(items, endpoints, conditions['network_type'], asn_lookup)
        if 'public_overlap' in conditions:
            result['public_overlap'] = _public_overlap(items, endpoints, public_conn)
        if 'blacklist_overlap' in conditions:
            result['blacklist_overlap'] = purchase_denylist.evaluate(
                items, endpoints, conns, denylist_path=denylist_path)
    if conditions.get('acceptance_summary'):
        details = [purchase_acceptance.item_detail(access, conditions) for _, access in accesses]
        result['acceptance_summary'] = purchase_acceptance.evaluate(result, item_details=details)
    return result
