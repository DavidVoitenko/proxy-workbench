"""Bounded observations in the private desk's own SQLite index. No network or vault I/O."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
from itertools import groupby
import json
import math
import re
from statistics import median
import time
from typing import NamedTuple

from .proxytool import _parse_source_url


DAY = 86400
WEEK = 7 * DAY
MAX_HISTORY = 128
MAX_HISTORY_BYTES = 16384
FAILURE_GAP_SECONDS = 3600
MAX_FAILURE_PERIODS = 5
PROXY_FAILURES = frozenset({'proxy_error', 'proxy_timeout', 'connect_refused', 'auth_failed', 'auth_required'})
SITE_FAILURES = frozenset({'blocked', 'verification_required', 'service_error', 'content_mismatch',
                           'hash_mismatch', 'forbidden'})
STATUSES = PROXY_FAILURES | SITE_FAILURES | {
    'passed', 'unknown', 'failed', 'timeout', 'dns_error', 'network_down', 'rate_limit',
    'rate_limited', 'target_unavailable', 'vault_locked', 'local_denied',
}
_ORIGIN = re.compile(r'https?://(?:[a-z0-9._-]+|\[[a-f0-9:.]+\])(?::[0-9]{1,5})?')
# SQLite trim() defaults to ASCII space. Match str.strip() for provider
# labels, excluding C0 controls which the history reader rejects outright.
_PROVIDER_SPACES = (' \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006'
                    '\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000')
_HISTORY = """CREATE TABLE IF NOT EXISTS personal_history(
    id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, revision INTEGER NOT NULL,
    first_seen REAL NOT NULL, prior_ok REAL, prior_streak INTEGER NOT NULL,
    trimmed_at REAL, events TEXT NOT NULL)"""


def _profile(target):
    spec = {'url': target} if isinstance(target, str) else target
    if not isinstance(spec, dict):
        raise ValueError('invalid_target')
    url = spec.get('url')
    if not isinstance(url, str) or not 1 <= len(url) <= 2048:
        raise ValueError('invalid_target')
    parsed, host, port = _parse_source_url(url)
    origin = parsed.scheme + '://' + (f'[{host}]' if ':' in host else host)
    if port != (443 if parsed.scheme == 'https' else 80):
        origin += f':{port}'
    statuses = spec.get('statuses', range(200, 300))
    contains, digest = spec.get('contains'), spec.get('sha256')
    method = spec.get('method', 'GET')
    if (not _ORIGIN.fullmatch(origin) or not isinstance(statuses, (list, tuple, range))
            or not 1 <= len(statuses) <= 500 or any(type(n) is not int or not 100 <= n <= 599 for n in statuses)
            or (contains is not None and not isinstance(contains, str))
            or (digest is not None and not isinstance(digest, str)) or method not in ('GET', 'HEAD')):
        raise ValueError('invalid_target')
    # Only the origin and a one-way identifier leave this function. Different
    # paths, query strings or response requirements must not share a verdict.
    key = [origin, parsed.path or '/', parsed.query, method, sorted(set(statuses)), contains, (digest or '').lower()]
    return origin, hashlib.sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()[:24]


def profile_id(target):
    """Stable key for one URL and its response requirements."""
    return _profile(target)[1]


def _number(value):
    return type(value) in (float, int) and 0 <= value <= 253402300799 and math.isfinite(value)


class _Event(NamedTuple):
    at: float
    origin: str
    task: str
    status: str
    latency: float | None
    country: str | None
    traffic: int
    family: int | None


def _event(at, origin, task, status, latency, country, traffic, family=None):
    if (not _number(at) or not isinstance(origin, str) or not isinstance(task, str)
            or ((origin or task) and (not _ORIGIN.fullmatch(origin) or not re.fullmatch('[a-f0-9]{24}', task)))):
        raise ValueError('invalid_history')
    status = status if isinstance(status, str) and status in STATUSES else 'unknown'
    # A failed or truncated response cannot establish an exit country or IP
    # family. Apply this to previously stored observations as well as new ones.
    if status != 'passed' or not origin.startswith('https://'):
        country = family = None
    return _Event(at, origin, task, status,
                  latency if _number(latency) else None,
                  country.upper() if isinstance(country, str) and re.fullmatch('[a-zA-Z]{2}', country) else None,
                  traffic if type(traffic) is int and 0 <= traffic <= 2**40 else 0,
                  family if type(family) is int and family in (4, 6) else None)


def _events(raw):
    if not raw:
        return []
    if not isinstance(raw, str) or len(raw) > MAX_HISTORY_BYTES:
        raise ValueError('invalid_history')
    items = json.loads(raw)
    if (not isinstance(items, list) or len(items) > MAX_HISTORY
            or not all(isinstance(item, list) and len(item) in (7, 8) for item in items)):
        raise ValueError('invalid_history')
    return [_event(*item) for item in items]


def _advance(status, streak):
    if status == 'passed':
        return 0
    return streak + int(status in PROXY_FAILURES)


def _legacy_event(revision, rotated, checked, status, latency, country):
    """The last pre-history check can contribute to stability, but has no known profile."""
    if (_number(checked) and status in STATUSES
            and (revision == 1 or (_number(rotated) and checked >= rotated))):
        return _event(checked, '', '', status, latency, country, 0)
    return None


def record(conn, access_id, revision, target, status, latency_ms, checked_at, *, country=None, traffic_bytes=0, family=None):
    """Append once under the desk lock. The caller owns the transaction."""
    if type(revision) is not int or revision < 1 or not _number(checked_at):
        return False
    origin, task = _profile(target)
    event = _event(checked_at, origin, task, status, latency_ms, country, traffic_bytes, family)
    access = conn.execute("""SELECT a.created_at,a.rotated_at,p.checked_at,p.status,p.latency_ms,p.country
        FROM personal p JOIN accesses a ON a.id=p.id
        WHERE p.id=? AND p.revision=? AND a.access_revision=p.revision AND p.status!='delete_pending'""",
                          (access_id, revision)).fetchone()
    if not access:
        return False
    conn.execute(_HISTORY)
    saved = conn.execute("""SELECT first_seen, prior_ok, prior_streak, trimmed_at, events
        FROM personal_history WHERE id=? AND revision=?""", (access_id, revision)).fetchone()
    first, prior_ok, streak, trimmed, raw = saved or (access[1] if revision > 1 else access[0], None, 0, None, None)
    if trimmed is not None and checked_at <= trimmed:
        return False
    events = _events(raw)
    if not saved:
        legacy = _legacy_event(revision, *access[1:])
        if legacy and legacy.at < checked_at:
            events.append(legacy)
    if any(item.at == checked_at and item.task == task for item in events):
        return False
    events.append(event)
    events.sort(key=lambda item: item.at)
    first = min(first, events[0].at) if _number(first) else events[0].at
    # Retain the newest suffix, even for long origins. The discarded prefix
    # carries forward only its last success and confirmed failure streak.
    packed, size = [], 2
    for item in reversed(events):
        encoded = json.dumps(item, separators=(',', ':'))
        # A future clock reading must not evict an otherwise valid week.
        # Apply rolling time windows at read time, independently of retention.
        if len(packed) >= MAX_HISTORY or size + len(encoded) > MAX_HISTORY_BYTES:
            break
        packed.append(encoded)
        size += len(encoded) + 1
    for item in events[:len(events) - len(packed)]:
        trimmed = item.at
        if item.status == 'passed':
            prior_ok = item.at
        streak = _advance(item.status, streak)
    serialized = '[' + ','.join(reversed(packed)) + ']'
    written = conn.execute("""INSERT INTO personal_history(id,revision,first_seen,prior_ok,prior_streak,trimmed_at,events)
        SELECT p.id, p.revision, ?, ?, ?, ?, ? FROM personal p JOIN accesses a ON a.id=p.id
        WHERE p.id=? AND p.revision=? AND a.access_revision=p.revision AND p.status!='delete_pending'
        ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, first_seen=excluded.first_seen,
            prior_ok=excluded.prior_ok, prior_streak=excluded.prior_streak,
            trimmed_at=excluded.trimmed_at, events=excluded.events""",
                           (first, prior_ok, streak, trimmed, serialized, access_id, revision))
    return written.rowcount == 1


def _rows(conn, now, *, access_ids=None, providers=None):
    # A read of an existing private database must not create or alter tables.
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_history'").fetchone()
    extra = 'h.first_seen,h.prior_ok,h.prior_streak,h.trimmed_at,h.events' if exists else 'NULL,NULL,0,NULL,NULL'
    join = 'LEFT JOIN personal_history h ON h.id=p.id AND h.revision=p.revision' if exists else ''
    sql = f"""SELECT p.id,p.revision,p.provider,a.created_at,a.rotated_at,p.checked_at,p.status,
                     p.latency_ms,p.country,{extra}
              FROM personal p JOIN accesses a ON a.id=p.id {join}
              WHERE p.revision=a.access_revision AND p.status!='delete_pending'"""
    params = ()
    if access_ids is not None:
        params = tuple(access_ids)
        if not params:
            return
        # A purchase batch is capped at 500. Avoid loading and decoding the
        # retained history of every other provider under the private desk lock.
        sql += ' AND p.id IN (' + ','.join('?' for _ in params) + ')'
    if providers is not None:
        labels = tuple(providers)
        if not labels:
            return
        # The report selects at most five labels. Filter on the personal
        # table so unrelated history blobs never cross the SQLite boundary.
        marks = ','.join('?' for _ in labels)
        sql += (" AND typeof(p.provider)='text' AND length(p.provider)<=80"
                f" AND trim(p.provider, ?) IN ({marks})")
        params += (_PROVIDER_SPACES, *labels)
    for row in conn.execute(sql, params):
        key, rev, provider, created, rotated, checked, status, latency, country, first, ok, streak, cut, raw = row
        if first is None:
            first = rotated if rev > 1 else created
        events = _events(raw)
        if not raw:
            legacy = _legacy_event(rev, rotated, checked, status, latency, country)
            if legacy:
                events.append(legacy)
        if _number(cut) and cut > now:
            ok, streak = None, 0
        if (not isinstance(provider, str) or len(provider) > 80 or '://' in provider
                or re.search(r'[@\x00-\x1f]|:\d+:[^:]+:', provider)):
            provider = ''
        yield (key, rev, provider.strip(), first if _number(first) else None, ok if _number(ok) else None,
               streak if type(streak) is int and streak >= 0 else 0, cut if _number(cut) and cut >= now - WEEK else None,
               [event for event in events if event.at <= now])


@dataclass
class _Totals:
    checks: int = 0
    passed: int = 0
    unknown: int = 0
    samples: int = 0
    elapsed: float = 0
    traffic: int = 0

    def add(self, event, *, site=False):
        self.traffic += event.traffic
        if event.status == 'passed':
            self.passed += 1
            if event.latency is not None:
                self.samples += 1
                self.elapsed += event.latency
        elif event.status not in PROXY_FAILURES and not (site and event.status in SITE_FAILURES):
            self.unknown += 1
            return
        self.checks += 1

    def public(self):
        return dict(checks=self.checks, passed=self.passed, unknown=self.unknown,
                    success_rate=self.passed / self.checks if self.checks else None,
                    avg_latency_ms=round(self.elapsed / self.samples, 2) if self.samples else None,
                    traffic_bytes=self.traffic)


def _stability_window(events, week, now):
    """Describe retained evidence. Never extend a failure to the next success or to now."""
    times = sorted((e for e in events if now - WEEK <= e.at <= now), key=lambda e: e.at, reverse=True)
    intervals, periods = [], []
    last_definite = next_success = newer = current = None
    site_failures = 0
    # Checks against different profiles may have exactly the same timestamp.
    # A mixed group has no reliable internal ordering and breaks a series.
    for stamp, group in groupby(times, key=lambda e: e.at):
        statuses = [e.status for e in group]
        if newer is not None:
            intervals.append(newer - stamp)
            if newer - stamp > FAILURE_GAP_SECONDS:
                current = None
        newer = stamp
        failures = sum(status in PROXY_FAILURES for status in statuses)
        site_failures += sum(status in SITE_FAILURES for status in statuses)
        success = 'passed' in statuses
        if last_definite is None and (success or failures):
            last_definite = stamp
        if failures:
            if current is None or failures != len(statuses):
                current = dict(first_at=stamp, last_at=stamp, failures=0, next_success_at=next_success)
                periods.append(current)
            current['first_at'] = stamp
            current['failures'] += failures
        if failures != len(statuses):
            current = None
        if success:
            next_success = stamp
    return dict(observations=len(times), access_failures=week.checks - week.passed,
                site_failures=site_failures, inconclusive=week.unknown - site_failures,
                last_check_at=times[0].at if times else None, last_definite_at=last_definite,
                median_interval_s=median(intervals) if intervals else None,
                max_gap_s=max(intervals, default=None),
                gaps_over_1h=sum(gap > FAILURE_GAP_SECONDS for gap in intervals),
                failure_period_count=len(periods), failure_periods=periods[:MAX_FAILURE_PERIODS])


def summary(conn, now=None):
    """One current revision per private access, with no endpoint or credential data."""
    now = time.time() if now is None else now
    result = {}
    for key, rev, _, first, last_ok, streak, trimmed_at, events in _rows(conn, now):
        day, week = _Totals(), _Totals()
        recent, sites = [], {}
        for event in events:
            streak = _advance(event.status, streak)
            if event.status == 'passed':
                last_ok = event.at
            if event.at < now - WEEK:
                continue
            week.add(event)
            if event.at >= now - DAY:
                day.add(event)
            if event.status == 'passed' or event.status in PROXY_FAILURES:
                recent.append(event.status == 'passed')
            if event.task:
                if event.task not in sites:
                    sites[event.task] = (_Totals(), dict(profile_id=event.task, origin=event.origin, last_ok=None))
                totals, site = sites[event.task]
                totals.add(event, site=True)
                site.update(status=event.status, checked_at=event.at, exit_family=event.family)
                if event.status == 'passed':
                    site['last_ok'] = event.at
        recent = recent[-10:]
        score = round(100 * sum(recent) / len(recent)) if recent else None
        # A trimmed week can hide failures among the last ten definite
        # results. Keep the sample score, but require a complete rating window
        # for the stable filter when earlier results have been discarded.
        complete_recent = trimmed_at is None or len(recent) == 10
        week_data = week.public()
        details = [dict(site, **totals.public()) for totals, site in sites.values()]
        details.sort(key=lambda site: site['checked_at'], reverse=True)
        result[key] = dict(revision=rev, first_seen=first, last_ok=last_ok,
                           checks_24h=day.checks, passed_24h=day.passed, unknown_24h=day.unknown,
                           success_24h=day.public()['success_rate'],
                           checks_7d=week.checks, passed_7d=week.passed, unknown_7d=week.unknown,
                           success_7d=week_data['success_rate'], avg_latency_ms=week_data['avg_latency_ms'],
                           traffic_bytes_7d=week.traffic, recent_checks=len(recent), recent_passed=sum(recent),
                           score=score, failure_streak=streak, quarantined=streak >= 3,
                           exit_family=events[-1].family if events and events[-1].at >= now - WEEK else None,
                           truncated=trimmed_at is not None, trimmed_at=trimmed_at,
                           stable=(complete_recent and len(recent) >= 5 and score >= 80
                                   and streak == 0 and day.passed > 0),
                           stability_7d=_stability_window(events, week, now), sites=details)
    return result


def compare_many(connections, now=None):
    """Pool observations rather than averaging averages across open stores."""
    now = time.time() if now is None else now
    groups = {}
    if isinstance(connections, Mapping):
        connections = connections.values()
    for conn in dict.fromkeys(connections):
        for _, _, provider, _, _, _, trimmed_at, events in _rows(conn, now):
            seen = set()
            for event in events:
                if not event.task or event.at < now - WEEK:
                    continue
                key = provider, event.origin, event.task
                if key not in groups:
                    groups[key] = dict(accesses=0, totals=_Totals(), countries=set(), truncated=False)
                group = groups[key]
                if key not in seen:
                    group['accesses'] += 1
                    seen.add(key)
                group['totals'].add(event, site=True)
                if event.country:
                    group['countries'].add(event.country)
                group['truncated'] |= trimmed_at is not None
    return [dict(provider=provider, origin=origin, profile_id=task, accesses=group['accesses'],
                 countries=sorted(group['countries']), truncated=group['truncated'], **group['totals'].public())
            for (provider, origin, task), group in sorted(groups.items())]


def compare(conn, now=None):
    return compare_many([conn], now)
