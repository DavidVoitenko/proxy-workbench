"""Read comparable saved observations for the local Results view."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from itertools import chain
import json
import math
import sqlite3
import sys
import time

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics


DAY = 86400
# The only time index starts with endpoint_id. A time-ordered query for the
# whole profile would read and sort the entire database before applying LIMIT.
ROW_LIMIT = 25000
BYTE_LIMIT = 48 * 1024 * 1024
VERDICT_LIMIT = 512 * 1024
HISTORY_CANDIDATES = 4096
NETWORK_LIMIT = 50


def _measured(value):
    return type(value) in (float, int) and 0 <= value <= sys.float_info.max


class _Counts:
    def __init__(self):
        self.checks = self.passed = 0
        self.endpoints = set()
        self.latencies = []

    def add(self, endpoint, passed, latency):
        self.checks += 1
        self.endpoints.add(endpoint)
        if passed:
            self.passed += 1
            if _measured(latency):
                self.latencies.append(latency)

    def summary(self):
        values = sorted(self.latencies)
        n = len(values)
        median = p95 = None
        if n:
            left, right = values[(n - 1) // 2], values[n // 2]
            median = left + (right - left) / 2
            p95 = values[(95 * n - 1) // 100]  # Nearest rank.
        return dict(checks=self.checks, passed=self.passed, failed=self.checks - self.passed,
                    unique=len(self.endpoints), latency_count=n, median_ms=median, p95_ms=p95)


def _latest(window, endpoint, at, passed, row):
    # Insertion order can differ from check time. At equal times _read visits
    # the most recently written row first.
    if endpoint not in window or at > window[endpoint][0]:
        asn = row.get('observed_asn')
        if type(asn) is not int or not 0 < asn < 2**32:
            asn = None
        window[endpoint] = (at, passed, row.get('latency_ms'), asn)


def _networks(current, previous):
    """Bucket one latest observation per address by the ASN saved at that time."""
    sizes = Counter(item[3] for item in current.values())
    unknown = sizes.pop(None, 0)
    # Cap the table by sample size, not pass rate. No individual address or
    # untrusted provider label leaves the database through the dashboard.
    largest = sorted(sizes, key=lambda asn: (-sizes[asn], asn))[:NETWORK_LIMIT]
    counts = {asn: _Counts() for asn in largest}
    changes = {asn: dict(matched=0, recovered=0, regressed=0) for asn in largest}
    for endpoint, (_, passed, latency, asn) in current.items():
        if asn not in counts:
            continue
        counts[asn].add(endpoint, passed, latency)
        prior = previous.get(endpoint)
        if prior and prior[3] == asn:
            change = changes[asn]
            change['matched'] += 1
            change['recovered'] += passed and not prior[1]
            change['regressed'] += prior[1] and not passed
    return dict(unknown=unknown, total=len(sizes),
                rows=[dict(asn=asn, **counts[asn].summary(), **changes[asn]) for asn in largest])


def _compare(previous, current, start, limited):
    """Keep the population fixed even when retry counts or membership change."""
    common = previous.keys() & current.keys()
    before, after = _Counts(), _Counts()
    recovered = regressed = 0
    for endpoint in common:
        _, was_ok, old_ms, _ = previous[endpoint]
        _, is_ok, new_ms, _ = current[endpoint]
        recovered += is_ok and not was_ok
        regressed += was_ok and not is_ok
        # A previously slow endpoint going offline must not lower the median.
        pair = was_ok and is_ok and _measured(old_ms) and _measured(new_ms)
        before.add(endpoint, was_ok, old_ms if pair else None)
        after.add(endpoint, is_ok, new_ms if pair else None)
    return dict(start=start, limited=limited, matched=len(common),
                previous_unique=len(previous), current_unique=len(current),
                recovered=recovered, regressed=regressed,
                before=before.summary(), after=after.summary())


def _failure(row):
    """Count the first identifiable cause once, even if a job retried it.

    Only fixed categories leave this function. In particular, classification
    can return arbitrary SOURCE_* markers from imported diagnostics.
    """
    samples = row.get('samples')
    attempts = samples if isinstance(samples, list) else ()
    for item in chain((row,), attempts):
        if not isinstance(item, dict) or item.get('ok') is True:
            continue
        marker = item.get('error_code') or item.get('error')
        if isinstance(marker, dict):
            marker = marker.get('code') or marker.get('error')
        stage, code = diagnostics.classification(marker if isinstance(marker, str) else None)
        status = item.get('status')
        if code in ('', 'UNKNOWN_FAILURE') and type(status) is int and 300 <= status <= 599:
            stage, code = diagnostics.classification(f'HTTP_{status}')
        if code in ('TIMEOUT', 'DNS_TIMEOUT', 'TCP_TIMEOUT'):
            return 'timeout', stage if stage in ('tcp', 'dns') else 'timeout'
        if stage in ('tcp', 'dns', 'handshake', 'tls'):
            return 'connection', stage
        if stage in ('auth', 'rate_limit'):
            return 'http', stage
        if code.startswith('HTTP_') and code[5:6] in ('3', '4', '5'):
            return 'http', 'http' + code[5]
        if stage in ('assertion', 'scope', 'device_network', 'budget'):
            return 'other', stage
        if code in ('BODY_TOO_LARGE', 'CONTENT_TRUNCATED'):
            return 'other', 'content'
    return 'other', 'other'


def _observation(raw, scope, endpoint, at, *, object_pairs_hook=None):
    """Validate the saved consumer identity and the outcome at this instant."""
    try:
        row = json.loads(raw, object_pairs_hook=object_pairs_hook)
    except (ValueError, RecursionError):
        return None
    # observations.access_id refers to the vault, not the consumer.
    if not isinstance(row, dict) or any(row.get(k) != v or type(row.get(k)) is not type(v)
                                        for k, v in scope.items()):
        return None
    proxy = row.get('proxy')
    history = row.get('history')
    if (not isinstance(proxy, str) or not proxy or len(proxy) > 512 or not proxy.isascii()
            or db.endpoint_id(proxy) != endpoint or row.get('endpoint_id', endpoint) != endpoint
            or type(row.get('checked_at')) not in (int, float) or row['checked_at'] != at
            or not isinstance(history, dict) or 'last_ok' not in history):
        return None
    last_ok = history['last_ok']
    if last_ok is not None and (type(last_ok) not in (int, float) or not 0 < last_ok <= at):
        return None
    return row, last_ok == at


def check_history(conn, row, *, recent=False, observe=None):
    """Read one bounded, newest-first timeline.

    The compact chart keeps 20 checks. Its optional local observer can still
    aggregate older validated verdicts within the same candidate and byte caps.
    """
    checks = []
    result = dict(checks=checks, has_more=False, limited=False)
    identifiers = ('proxy', 'profile_id', 'collection_id', 'network_id', 'access_id')
    revisions = ('profile_revision', 'access_revision')
    at = row.get('checked_at')
    if (type(at) not in (int, float) or not 0 < at < 8640000000000
            or any(not isinstance(row.get(k), str) or not row[k].strip() for k in identifiers)
            or any(type(row.get(k)) is not int or row[k] <= 0 for k in revisions)):
        return result
    scope = {k: row[k] for k in identifiers + revisions}
    endpoint = db.endpoint_id(scope['proxy'])
    if row.get('endpoint_id', endpoint) != endpoint:
        return result

    # Resolve timestamp ties on the covering endpoint/time index before
    # reading large verdicts. The extra candidate detects a truncated search.
    sql = """
        WITH candidates AS (
            SELECT rowid AS seq, started_at FROM observations
            WHERE endpoint_id=? AND started_at>0 AND started_at<=?
            ORDER BY started_at DESC, rowid DESC LIMIT ?
        )
        SELECT c.started_at, CASE
            WHEN o.profile_id IS NOT ? OR o.profile_revision IS NOT ? THEN X''
            WHEN length(CAST(o.verdict AS BLOB)) <= ? THEN CAST(o.verdict AS BLOB)
        END
        FROM candidates c CROSS JOIN observations o ON o.rowid=c.seq
        ORDER BY c.started_at DESC, c.seq DESC
    """
    params = (endpoint, at, HISTORY_CANDIDATES + 1, scope['profile_id'], scope['profile_revision'], VERDICT_LIMIT)
    try:
        rows = conn.execute(sql, params)
    except sqlite3.OperationalError as exc:
        if 'no such table: observations' in str(exc):
            return result
        raise
    remaining = BYTE_LIMIT
    for index, (started, raw) in enumerate(rows):
        if index == HISTORY_CANDIDATES:
            result['limited'] = True
            break
        if raw is None:
            result['limited'] = True
            continue
        if not raw:
            continue
        remaining -= len(raw)
        if remaining < 0:
            result['limited'] = True
            break
        observed = _observation(raw, scope, endpoint, started)
        if observed is None:
            continue
        if len(checks) == 200:
            result['has_more'] = True
            break
        saved, passed = observed
        if observe is not None:
            observe(saved, passed)
            if recent and len(checks) == 20:
                continue
        latency = saved.get('latency_ms')
        check = dict(checked_at=started, passed=passed,
                     latency_ms=latency if passed and _measured(latency) else None)
        if not recent:
            check['reason'] = None if passed else _failure(saved)[1]
        checks.append(check)
        if recent and len(checks) == 20 and observe is None:
            break
    return result


def _read(conn, scope, collection, start, end, consume):
    tables = {name for name, in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
        "('observations','candidate_scope_exclusion')")}
    if 'observations' not in tables:
        return False
    cutoff = conn.execute('SELECT rowid FROM observations ORDER BY rowid DESC LIMIT 1 OFFSET ?',
                          (ROW_LIMIT,)).fetchone()
    limited = cutoff is not None
    sql = """
        SELECT o.endpoint_id, o.started_at,
               CASE WHEN length(CAST(o.verdict AS BLOB)) <= ? THEN CAST(o.verdict AS BLOB) END
        FROM observations AS o
        WHERE o.profile_id=? AND o.profile_revision=? AND o.started_at BETWEEN ? AND ?
    """
    params = [VERDICT_LIMIT, scope['profile_id'], scope['profile_revision'], start, end]
    if cutoff:
        sql += ' AND o.rowid > ?'
        params.append(cutoff[0])
    if collection:
        # A collection selected in Results restricts current membership, while
        # the collection at measurement time remains part of the scope below.
        sql += ' AND EXISTS (SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=o.endpoint_id)'
        params.append(collection)
    if 'candidate_scope_exclusion' in tables:
        sql += """ AND NOT EXISTS (
            SELECT 1 FROM endpoints e JOIN candidate_scope_exclusion x ON x.proxy=e.canonical
            WHERE e.id=o.endpoint_id AND x.scope_digest=?)"""
        params.append(db.DEFAULT_SCOPE)
    remaining = BYTE_LIMIT
    for endpoint, at, raw in conn.execute(sql + ' ORDER BY o.rowid DESC', params):
        if raw is None:
            limited = True
            continue
        remaining -= len(raw)
        if remaining < 0:
            return True
        observed = _observation(raw, scope, endpoint, at)
        if observed is not None:
            row, passed = observed
            consume(endpoint, at, passed, row)
    return limited


class InvalidSelection(ValueError):
    """The request cannot select this period or collection."""


def _windows(days):
    end = time.time()
    start = end - days * DAY
    return start - days * DAY, start, end


def _read_windows(app, collection, previous_start, start, end, consume, consume_previous=None, *, required=False):
    """Pin one publication and transaction, with a separate byte cap per period."""
    plan = app.result_plan({}, now=end)
    status = plan.get('status') or {}
    # Do not infer the network or collection from an arbitrary latest row
    # when only last-profile.txt survives, or the publication is broken.
    if not (plan['available'] and plan['published'] and plan['profile'] and status.get('collection_id')):
        if required:
            raise ValueError('Нет доступного снимка результатов.')
        return False, False
    identity = app.snapshot_scope(status)
    access = app.snapshot_access()
    scope = dict(profile_id=plan['profile'],
                 profile_revision=status.get('profile_revision', identity.profile_revision),
                 network_id=status.get('request_profile_digest') or status.get('network_id') or identity.network_id,
                 collection_id=identity.collection_id,
                 access_id=access.access_id, access_revision=access.access_revision)
    if (type(scope['profile_revision']) is not int or scope['profile_revision'] <= 0
            or not isinstance(scope['network_id'], str)):
        raise ValueError('Некорректная область проверки.')
    if required and any(not isinstance(value, str) or not value.strip() for value in
                        (status.get('profile'), status['collection_id'], scope['network_id'])):
        raise ValueError('Некорректная область проверки.')
    try:
        conn = app.read_connection()
        if conn is None:
            if required:
                raise ValueError('Нет доступного снимка результатов.')
            return False, False
        with closing(conn):
            if collection and not app.collection_row(conn, collection):
                raise InvalidSelection('Коллекция не найдена.')
            if required:
                app.profile_config(conn, plan['profile'], required=True)
            limited = _read(conn, scope, collection, start, end, consume)
            prior_limited = False
            if consume_previous is not None:
                # [previous_start, start) and [start, end] never overlap.
                prior_limited = _read(conn, scope, collection, previous_start,
                                      math.nextafter(start, -math.inf), consume_previous)
            return limited, prior_limited
    except sqlite3.Error:
        raise ValueError('Не удалось прочитать историю проверок.') from None


def changes(app, payload):
    """Return address-level changes only on explicit request."""
    from .quality_changes import Changes

    if (not isinstance(payload, dict) or payload.keys() != {'days', 'collection'}
            or type(payload['days']) is not int or payload['days'] not in (1, 7, 30)
            or not isinstance(payload['collection'], str) or len(payload['collection']) > 128
            or payload['collection'] != payload['collection'].strip() or not payload['collection'].isprintable()):
        raise InvalidSelection('Проверьте период и коллекцию.')
    days = payload['days']
    previous_start, start, end = _windows(days)
    comparison = Changes()

    def consume_previous(endpoint, at, passed, row):
        comparison.observe(endpoint, at, passed, row, previous=True)

    limited, prior_limited = _read_windows(
        app, payload['collection'], previous_start, start, end, comparison.observe, consume_previous, required=True)
    return dict(days=days, start=start, end=end, previous_start=previous_start,
                limited=limited or prior_limited or comparison.skipped, **comparison.result())


def dashboard(app, query):
    """Return rolling 1-hour or 24-hour intervals, oldest first, and totals."""
    period = query.get('days', ['7'])
    if len(period) != 1 or period[0] not in ('1', '7', '30'):
        raise ValueError('Выберите период 1, 7 или 30 дней.')
    selected = query.get('collection', [''])
    if len(selected) != 1 or len(selected[0]) > 128:
        raise ValueError('Некорректная коллекция.')
    collection = selected[0].strip()
    comparison = query.get('compare', [])
    if comparison and comparison != ['previous']:
        raise ValueError('Можно сравнить только с предыдущим периодом.')
    networks = query.get('networks', [])
    if networks and networks != ['1']:
        raise ValueError('Некорректный параметр группировки по сетям.')
    previous, current = {}, {}
    days = int(period[0])
    previous_start, start, end = _windows(days)
    interval = 3600 if days == 1 else DAY
    buckets = [_Counts() for _ in range(days * DAY // interval)]
    totals = _Counts()
    failures = dict(timeout=0, connection=0, http=0, other=0)
    affected = defaultdict(set)
    by_reason = defaultdict(lambda: [0] * len(buckets))
    previous_failures = Counter()
    previous_checks = 0

    def consume(endpoint, at, passed, row):
        if comparison or networks:
            _latest(current, endpoint, at, passed, row)
        index = min(int((at - start) // interval), len(buckets) - 1)
        for counts in (totals, buckets[index]):
            counts.add(endpoint, passed, row.get('latency_ms'))
        if not passed:
            category, reason = _failure(row)
            failures[category] += 1
            affected[reason].add(endpoint)
            by_reason[reason][index] += 1

    def consume_previous(endpoint, at, passed, row):
        nonlocal previous_checks
        _latest(previous, endpoint, at, passed, row)
        previous_checks += 1
        if not passed:
            previous_failures[_failure(row)[1]] += 1

    limited, prior_limited = _read_windows(
        app, collection, previous_start, start, end, consume, consume_previous if comparison else None)
    data = dict(days=days, start=start, end=end, interval=interval, limited=limited,
                totals=totals.summary(), failures=failures,
                failure_reasons={key: dict(count=sum(counts), unique=len(affected[key]), buckets=counts)
                                 for key, counts in by_reason.items()},
                buckets=[dict(start=start + i * interval, **counts.summary())
                         for i, counts in enumerate(buckets)])
    if comparison:
        data['comparison'] = _compare(previous, current, previous_start, limited or prior_limited)
        data['comparison']['previous_checks'] = previous_checks
        data['comparison']['previous_failures'] = dict(previous_failures)
    if networks:
        data['networks'] = _networks(current, previous)
    return data
