"""Bounded observations in the private desk's own SQLite index. No network or vault I/O."""
from __future__ import annotations

from collections import Counter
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

from .exit_country import Evidence
from ..checks.engine import _is_blocked_source_ip, _parse_source_url, _source_ip_literal
from .trial_exit_quality import ExitQuality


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
_TASK = re.compile(r'[a-f0-9]{24}')
_COUNTRY = re.compile(r'[a-zA-Z]{2}')
# SQLite trim() defaults to ASCII space. Match str.strip() for provider
# labels, excluding C0 controls which the history reader rejects outright.
_PROVIDER_SPACES = (' \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006'
                    '\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000')
_HISTORY = """CREATE TABLE IF NOT EXISTS personal_history(
    id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, revision INTEGER NOT NULL,
    first_seen REAL NOT NULL, prior_ok REAL, prior_streak INTEGER NOT NULL,
    trimmed_at REAL, events TEXT NOT NULL)"""
# Preserve the 7/8-field event format for older readers. Evidence belongs
# only to an exact (access, revision, time, profile) observation.
_EVIDENCE = """CREATE TABLE IF NOT EXISTS personal_evidence(
    id TEXT PRIMARY KEY REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, facts TEXT NOT NULL)"""
_REFERENCE_STATES = ('matched', 'changed', 'unverified')
# Older readers reject additional fields in personal_evidence. Keep the
# presentation details independent of the authoritative comparison.
_ENCODINGS = ('identity', 'gzip', 'deflate', 'unsupported')
_CONTENT = """CREATE TABLE IF NOT EXISTS personal_content(
    id TEXT NOT NULL REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, task TEXT NOT NULL, checked_at REAL NOT NULL,
    comparison TEXT NOT NULL, encoding TEXT NOT NULL, expected INTEGER NOT NULL,
    PRIMARY KEY(id, task)) WITHOUT ROWID"""
_PAIR_DETAILS = """CREATE TABLE IF NOT EXISTS personal_pair_details(
    id TEXT NOT NULL REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, task TEXT NOT NULL, checked_at REAL NOT NULL,
    text_status TEXT NOT NULL, js_status TEXT NOT NULL,
    PRIMARY KEY(id, task)) WITHOUT ROWID"""
# One compact attempt per profile, independently of access scoring.
_LESSONS = """CREATE TABLE IF NOT EXISTS personal_lessons(
    id TEXT NOT NULL REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, task TEXT NOT NULL, checked_at REAL NOT NULL,
    sample TEXT NOT NULL CHECK(length(sample)<=512), PRIMARY KEY(id, task)) WITHOUT ROWID"""
_CERT_WARNINGS = """CREATE TABLE IF NOT EXISTS personal_cert_warnings(
    id TEXT NOT NULL REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, task TEXT NOT NULL, checked_at REAL NOT NULL,
    code TEXT NOT NULL, PRIMARY KEY(id, task)) WITHOUT ROWID"""


def _update_lesson(conn, access_id, revision, task, checked_at, trimmed, sample):
    if sample:
        conn.execute(_LESSONS)
    elif not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_lessons'").fetchone():
        return
    conn.execute("""DELETE FROM personal_lessons WHERE id=? AND
                 (revision!=? OR checked_at<=? OR (task=? AND checked_at<=?))""",
                 (access_id, revision, trimmed, task, checked_at))
    if sample and (trimmed is None or checked_at > trimmed):
        encoded = json.dumps(sample, separators=(',', ':'))
        if len(encoded) <= 512:
            conn.execute('INSERT OR IGNORE INTO personal_lessons VALUES(?,?,?,?,?)',
                         (access_id, revision, task, checked_at, encoded))
            conn.execute("""DELETE FROM personal_lessons WHERE id=? AND task IN
                         (SELECT task FROM personal_lessons WHERE id=?
                          ORDER BY checked_at DESC, task LIMIT -1 OFFSET 32)""", (access_id, access_id))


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
    statuses = spec.get('statuses', [200] if 'reference' in spec or 'reference_pair' in spec else range(200, 300))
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
    if 'reference' in spec:
        ref = spec['reference']
        if (type(ref) is not dict or set(ref) != {'sha256', 'bytes'}
                or not isinstance(ref['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', ref['sha256'])
                or type(ref['bytes']) is not int or not 1 <= ref['bytes'] <= 131072
                or method != 'GET' or set(statuses) != {200}):
            raise ValueError('invalid_target')
        key.extend((ref['sha256'], ref['bytes']))
    if 'reference_pair' in spec:
        from . import pair as personal_pair
        if ('reference' in spec or '_personal_ca_id' in spec or method != 'GET'
                or set(statuses) != {200} or spec.get('headers') or digest is not None):
            raise ValueError('invalid_target')
        key.extend(('private-pair/1', personal_pair.identity(url, spec['reference_pair'])))
    if 'ipv6_pin' in spec:
        from . import check_ipv6 as personal_check_ipv6
        address = personal_check_ipv6.pin(dict(spec, target=url))['address']
        key.extend(('private-ipv6/1', address))
    if '_personal_ca_id' in spec:
        # A manual CA approval is independent of ordinary checks and cannot
        # inherit another approval's per-site history, cooldown or resume key.
        binding = spec['_personal_ca_id']
        if (type(binding) is not str or not re.fullmatch('[a-f0-9]{64}', binding)
                or parsed.scheme != 'https' or method != 'GET'):
            raise ValueError('invalid_target')
        key.extend(('personal-ca/1', binding))
    return origin, hashlib.sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()[:24]


def profile_id(target):
    """Stable key for one URL and its response requirements."""
    return _profile(target)[1]


def _number(value):
    return type(value) in (float, int) and 0 <= value <= 253402300799 and math.isfinite(value)


# Redacted literal hosts cannot collide with actual URLs and fit the origin
# grammar of older readers. Keep the IPv4 prefix used by provider reports.
# A leading zero marks an unverified family (blocked or conflicting result).
_LITERAL = re.compile(r'(https?://)\[0?(6|4\.[0-9]{1,3}\.[0-9]{1,3})\](:[0-9]{1,5})?')


class _Event(NamedTuple):
    at: float
    stored_origin: str
    task: str
    status: str
    latency: float | None
    country: str | None
    traffic: int
    family: int | None

    @property
    def requested_family(self):
        if self.stored_origin.startswith(('https://[6]', 'https://..6.')):
            return 6
        if self.stored_origin.startswith('https://[4.'):
            return 4
        return None

    @property
    def target_family(self):
        return self.requested_family if self.status == 'passed' else None

    @property
    def origin(self):
        if self.stored_origin.startswith(('https://..6.', 'https://..06.')):
            return 'https://' + self.stored_origin.split('.', 3)[-1]
        marker = _LITERAL.fullmatch(self.stored_origin)
        if not marker:
            return self.stored_origin
        host = '[IPv6]' if marker[2] == '6' else marker[2][2:] + '.x.x'
        return marker[1] + host + (marker[3] or '')


def _history_origin(origin):
    """Redact literal addresses on both new writes and reads of older checks."""
    scheme, _, authority = origin.partition('://')
    if not authority or _LITERAL.fullmatch(origin):
        return origin
    if authority.startswith('['):
        host, _, port = authority[1:].partition(']')
    elif authority[0].isdigit():
        host, sep, number = authority.partition(':')
        port = sep + number
    else:
        return origin
    address = _source_ip_literal(host)
    if address is None:
        return origin
    address = getattr(address, 'ipv4_mapped', None) or address
    version = '6' if address.version == 6 else '4.' + str(address).rsplit('.', 2)[0]
    if _is_blocked_source_ip(address):
        version = '0' + version
    return f'{scheme}://[{version}]{port}'


def _event(at, origin, task, status, latency, country, traffic, family=None, *, profiles=None):
    if not _number(at) or not isinstance(origin, str) or not isinstance(task, str):
        raise ValueError('invalid_history')
    stored = profiles.get((origin, task)) if profiles is not None else None
    if stored is None:
        if (origin or task) and (not _ORIGIN.fullmatch(origin) or not _TASK.fullmatch(task)):
            raise ValueError('invalid_history')
        stored = _history_origin(origin)
        if profiles is not None:
            profiles[origin, task] = stored
    status = status if isinstance(status, str) and status in STATUSES else 'unknown'
    # A failed or truncated response cannot establish an exit country or IP
    # family. Apply this to previously stored observations as well as new ones.
    if status != 'passed' or not origin.startswith('https://'):
        country = family = None
    return _Event(at, stored, task, status,
                  latency if _number(latency) else None,
                  country.upper() if isinstance(country, str) and _COUNTRY.fullmatch(country) else None,
                  traffic if type(traffic) is int and 0 <= traffic <= 2**40 else 0,
                  family if type(family) is int and family in (4, 6) else None)


def _events(raw):
    if not raw:
        return []
    if not isinstance(raw, str) or len(raw) > MAX_HISTORY_BYTES:
        raise ValueError('invalid_history')
    items = json.loads(raw)
    if not isinstance(items, list) or len(items) > MAX_HISTORY:
        raise ValueError('invalid_history')
    # Share only validation and redaction of identical profile fields within
    # this one decoded history. Re-read all observations on every admission.
    profiles = {}
    for index, item in enumerate(items):
        if not isinstance(item, list) or len(item) not in (7, 8):
            raise ValueError('invalid_history')
        items[index] = _event(*item, profiles=profiles)
    return items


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


def _facts(raw):
    if raw is None:
        return {}
    if not isinstance(raw, str) or len(raw) > MAX_HISTORY_BYTES:
        raise ValueError('invalid_history')
    items = json.loads(raw)
    if not isinstance(items, list) or len(items) > MAX_HISTORY:
        raise ValueError('invalid_history')
    facts = {}
    for item in items:
        if not isinstance(item, list) or len(item) not in (4, 5, 6):
            raise ValueError('invalid_history')
        at, task, reference, tunnel = item[:4]
        evidence = Evidence.parse(item[4]) if len(item) >= 5 else None
        quality = ExitQuality.parse(item[5]) if len(item) == 6 else None
        if (not _number(at) or not isinstance(task, str) or not _TASK.fullmatch(task)
                or (reference is not None and reference not in _REFERENCE_STATES)
                or (tunnel is not None and tunnel is not True) or (at, task) in facts):
            raise ValueError('invalid_history')
        facts[at, task] = reference, tunnel, evidence, quality
    return facts


def country_evidence(event, facts):
    """Match the exact retained observation, never a provider or entry address."""
    if event.status == 'passed' and event.origin.startswith('https://'):
        saved = facts.get((event.at, event.task))
        # A conflicting retry can revoke the family. Preserve a recorded
        # disagreement so older country matches cannot take its place.
        if (saved and saved[2] and saved[2].country == event.country
                and (event.family or saved[2].status == 'conflict')):
            return saved[2]
    return None


def exit_quality(event, facts):
    """Only use labels bound to this exact successful, measured HTTPS echo."""
    if event.family and country_evidence(event, facts):
        return facts[event.at, event.task][3]
    return None


def _save_facts(conn, access_id, revision, facts, events):
    # Older applications can append or trim history without updating facts.
    # Only carry forward entries still represented in the retained suffix.
    retained = {(e.at, e.task) for e in events}
    rows = []
    for (at, task), value in facts.items():
        if (at, task) in retained:
            # Append a pair of fixed category codes only when measured. Old
            # reference-only and country-only records keep their wire shape.
            length = 4 if value[3] else 3 if value[2] else 2
            rows.append([at, task, *value[:length]])
    if rows:
        conn.execute("""INSERT INTO personal_evidence VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET
                        revision=excluded.revision, facts=excluded.facts""",
                     (access_id, revision, json.dumps(rows, separators=(',', ':'))))
    else:
        conn.execute('DELETE FROM personal_evidence WHERE id=?', (access_id,))


def _pack_events(events):
    """Encode the newest suffix together, trimming long histories by byte size."""
    kept = events[-MAX_HISTORY:]
    encoded = json.dumps(kept, separators=(',', ':'))
    if len(encoded) <= MAX_HISTORY_BYTES:
        return kept, encoded

    # Compact ASCII JSON uses one comma between adjacent rows. Measure only
    # the oldest rows needed to bring the remaining list under the byte cap.
    size = len(encoded)
    first = 0
    while size > MAX_HISTORY_BYTES:
        size -= len(json.dumps(kept[first], separators=(',', ':'))) + 1
        first += 1
    kept = kept[first:]
    return kept, json.dumps(kept, separators=(',', ':'))


def record(conn, access_id, revision, target, status, latency_ms, checked_at, *, country=None,
           traffic_bytes=0, family=None, reference_status=None, https_connect=None, country_evidence=None,
           exit_quality=None, reference_encoding=None, lesson=None, reference_parts=None, service_tls=None,
           cert_forged=None):
    """Append once under the desk lock. The caller owns the transaction."""
    if type(revision) is not int or revision < 1 or not _number(checked_at):
        return False
    origin, task = _profile(target)
    if isinstance(target, dict) and 'ipv6_pin' in target:
        # Two leading dots are impossible in a validated URL. Keep the
        # original domain and port, but never store the chosen IP in events.
        origin = origin.replace('https://', 'https://..6.', 1)
    evidence = None
    if country_evidence is not None:
        evidence = Evidence.parse(country_evidence)
        country = evidence.country
    event = _event(checked_at, origin, task, status, latency_ms, country, traffic_bytes, family)
    if evidence and not event.family:
        evidence = None
        event = event._replace(country=None)
    quality = ExitQuality.parse(exit_quality) if evidence and exit_quality is not None else None
    access = conn.execute("""SELECT a.created_at,a.rotated_at,p.checked_at,p.status,p.latency_ms,p.country,e.canonical
        FROM personal p JOIN accesses a ON a.id=p.id JOIN endpoints e ON e.id=a.endpoint_id
        WHERE p.id=? AND p.revision=? AND a.access_revision=p.revision AND p.status!='delete_pending'""",
                          (access_id, revision)).fetchone()
    if not access:
        return False
    reference = tunnel = expected = None
    paired = isinstance(target, dict) and 'reference_pair' in target
    if paired:
        from . import pair as personal_pair
        if (type(reference_parts) is not dict or reference_parts.keys() != {'text', 'js'}
                or any(state not in _REFERENCE_STATES for state in reference_parts.values())
                or personal_pair.verdict(**reference_parts) != reference_status):
            reference_parts = dict(text='unverified', js='unverified')
        reference = personal_pair.verdict(**reference_parts)
    elif isinstance(target, dict) and 'reference' in target:
        expected = target['reference']['bytes']
        reference = reference_status if reference_status in _REFERENCE_STATES else 'unverified'
    elif isinstance(target, dict) and reference_status in _REFERENCE_STATES:
        from . import reference as personal_reference
        if builtin := personal_reference.builtin(target):
            expected = builtin['bytes']
            reference = reference_status
    if (https_connect is True and origin.startswith('https://') and access[-1].startswith(('http://', 'https://'))
            and (isinstance(target, str) or target.get('method', 'GET') == 'GET')):
        tunnel = True
    conn.execute(_HISTORY)
    conn.execute(_EVIDENCE)
    saved = conn.execute("""SELECT h.first_seen,h.prior_ok,h.prior_streak,h.trimmed_at,h.events,e.facts
        FROM personal_history h LEFT JOIN personal_evidence e ON e.id=h.id AND e.revision=h.revision
        WHERE h.id=? AND h.revision=?""", (access_id, revision)).fetchone()
    first, prior_ok, streak, trimmed, raw, extra = saved or (
        access[1] if revision > 1 else access[0], None, 0, None, None, None)
    if trimmed is not None and checked_at <= trimmed:
        return False
    events = _events(raw)
    facts = _facts(extra)
    if not saved:
        legacy = _legacy_event(revision, *access[1:6])
        if legacy and legacy.at < checked_at:
            events.append(legacy)
    key = checked_at, task
    previous = next((item for item in events if (item.at, item.task) == key), None)
    if previous:
        _update_lesson(conn, access_id, revision, task, checked_at, trimmed, None)
        # A conflicting retry has no reliable ordering. Keep the original
        # check for the old counters, but revoke its positive evidence.
        prior = facts.get(key, (None, None, None, None))
        if previous != event or prior[:3] != (reference, tunnel, evidence):
            # A failed retry cannot erase a measured disagreement. Conversely
            # a conflicting retry must not leave the original country usable.
            unresolved = max((e for e in (prior[2], evidence if previous.family else None) if e and not e.country),
                             key=Evidence.tie_key, default=None)
            clear_country = previous.country and (prior[2] or unresolved)
            clear_family = previous.family and previous.family != event.family
            # Preserve the ambiguity even if a failed attempt arrived
            # first. The existing leading zero marker survives old readers.
            if clear_country or previous.requested_family or clear_family:
                rows = json.loads(raw)
                row = rows[events.index(previous)]
                if clear_family:
                    row.pop()  # Legacy 7-field shape means no measured family.
                if previous.requested_family:
                    row[1] = previous.stored_origin.replace('[', '[0').replace('://..6.', '://..06.')
                if clear_country:
                    row[5] = None
                conn.execute('UPDATE personal_history SET events=? WHERE id=? AND revision=?',
                             (json.dumps(rows, separators=(',', ':')), access_id, revision))
            if clear_country:
                conn.execute('UPDATE personal SET country=NULL WHERE id=? AND revision=? AND checked_at=?',
                             (access_id, revision, checked_at))
            if key in facts or unresolved:
                facts[key] = ('unverified' if prior[0] else None, None, unresolved, None)
                _save_facts(conn, access_id, revision, facts, events)
        elif prior[3] and prior[3] != quality:
            facts[key] = (*prior[:3], None)
            _save_facts(conn, access_id, revision, facts, events)
        return False
    # A legacy writer may have removed the event but left its sidecar.
    facts.pop(key, None)
    if reference or tunnel or evidence:
        facts[key] = reference, tunnel, evidence, quality
    events.append(event)
    events.sort(key=lambda item: item.at)
    first = min(first, events[0].at) if _number(first) else events[0].at
    # Retain the newest suffix, even for long origins. The discarded prefix
    # carries forward only its last success and confirmed failure streak.
    # Apply rolling time windows at read time, independently of retention.
    kept, serialized = _pack_events(events)
    for item in events[:len(events) - len(kept)]:
        trimmed = item.at
        if item.status == 'passed':
            prior_ok = item.at
        streak = _advance(item.status, streak)
    written = conn.execute("""INSERT INTO personal_history(id,revision,first_seen,prior_ok,prior_streak,trimmed_at,events)
        SELECT p.id, p.revision, ?, ?, ?, ?, ? FROM personal p JOIN accesses a ON a.id=p.id
        WHERE p.id=? AND p.revision=? AND a.access_revision=p.revision AND p.status!='delete_pending'
        ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, first_seen=excluded.first_seen,
            prior_ok=excluded.prior_ok, prior_streak=excluded.prior_streak,
            trimmed_at=excluded.trimmed_at, events=excluded.events""",
                           (first, prior_ok, streak, trimmed, serialized, access_id, revision))
    if written.rowcount == 1 and (facts or extra or not saved):
        _save_facts(conn, access_id, revision, facts, kept)
    if written.rowcount == 1:
        from ..checks.wire_report import private_sample
        sample = private_sample(lesson, access[-1].partition(':')[0], origin.partition(':')[0])
        if service_tls is not None and sample:
            from . import tls as personal_tls
            personal_tls.bind(sample, service_tls, access_id, revision, access[-1], event, target)
        _update_lesson(conn, access_id, revision, task, checked_at, trimmed, sample)
        if paired:
            conn.execute(_PAIR_DETAILS)
            conn.execute("""INSERT INTO personal_pair_details VALUES(?,?,?,?,?,?)
                ON CONFLICT(id,task) DO UPDATE SET revision=excluded.revision, checked_at=excluded.checked_at,
                    text_status=excluded.text_status, js_status=excluded.js_status
                WHERE personal_pair_details.revision!=excluded.revision
                    OR personal_pair_details.checked_at<=excluded.checked_at""",
                         (access_id, revision, task, checked_at, reference_parts['text'], reference_parts['js']))
        if expected and reference_encoding in _ENCODINGS and (trimmed is None or checked_at > trimmed):
            conn.execute(_CONTENT)
            conn.execute("""INSERT INTO personal_content VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(id,task) DO UPDATE SET revision=excluded.revision, checked_at=excluded.checked_at,
                    comparison=excluded.comparison, encoding=excluded.encoding, expected=excluded.expected
                WHERE personal_content.revision!=excluded.revision OR personal_content.checked_at<=excluded.checked_at""",
                         (access_id, revision, task, checked_at, reference, reference_encoding, expected))
        if trimmed is not None or (revision > 1 and not saved):
            for table in _history_tables(conn) & {'personal_content', 'personal_pair_details', 'personal_cert_warnings'}:
                conn.execute(f"DELETE FROM {table} WHERE id=? AND (revision!=? OR checked_at<=?)",
                             (access_id, revision, trimmed))
        if cert_forged is True and (trimmed is None or checked_at > trimmed):
            conn.execute(_CERT_WARNINGS)
            conn.execute("""INSERT INTO personal_cert_warnings VALUES(?,?,?,?,?)
                ON CONFLICT(id,task) DO UPDATE SET revision=excluded.revision, checked_at=excluded.checked_at,
                    code=excluded.code
                WHERE personal_cert_warnings.revision!=excluded.revision
                    OR personal_cert_warnings.checked_at<=excluded.checked_at""",
                         (access_id, revision, task, checked_at, 'TLS_CERT_FORGED'))
        elif 'personal_cert_warnings' in _history_tables(conn):
            conn.execute('DELETE FROM personal_cert_warnings WHERE id=? AND task=? AND (revision!=? OR checked_at<=?)',
                         (access_id, task, revision, checked_at))
    return written.rowcount == 1


def _history_tables(conn):
    # Optional tables are created on the first write. Discover them once per
    # read, even for an open connection that previously had no history.
    return {r[0] for r in conn.execute("""SELECT name FROM sqlite_master
        WHERE type='table' AND name IN (
            'personal_history','personal_evidence','personal_content','personal_lessons',
            'personal_pair_details','personal_cert_warnings')""")}


def _rows(conn, now, *, access_ids=None, providers=None, include_facts=False, tables=None):
    if tables is None:
        tables = _history_tables(conn)
    exists = 'personal_history' in tables
    extra = 'h.first_seen,h.prior_ok,h.prior_streak,h.trimmed_at,h.events' if exists else 'NULL,NULL,0,NULL,NULL'
    join = 'LEFT JOIN personal_history h ON h.id=p.id AND h.revision=p.revision' if exists else ''
    if include_facts and exists and 'personal_evidence' in tables:
        extra += ',e.facts'
        join += ' LEFT JOIN personal_evidence e ON e.id=h.id AND e.revision=h.revision'
    else:
        extra += ',NULL'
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
        key, rev, provider, created, rotated, checked, status, latency, country, first, ok, streak, cut, raw, facts = row
        if first is None:
            first = rotated if rev > 1 else created
        events = _events(raw)
        if not raw:
            legacy = _legacy_event(rev, rotated, checked, status, latency, country)
            if legacy:
                events.append(legacy)
        if _number(cut):
            # The retained suffix may start in the middle of a tied group.
            # The discarded profile could have contradicted this country.
            events = [e._replace(country=None) if e.at == cut and e.country else e for e in events]
            if cut > now:
                ok, streak = None, 0
        if (not isinstance(provider, str) or len(provider) > 80 or '://' in provider
                or re.search(r'[@\x00-\x1f]|:\d+:[^:]+:', provider)):
            provider = ''
        values = (key, rev, provider.strip(), first if _number(first) else None, ok if _number(ok) else None,
                  streak if type(streak) is int and streak >= 0 else 0,
                  cut if _number(cut) and cut >= now - WEEK else None, [event for event in events if event.at <= now])
        yield (*values, _facts(facts)) if include_facts else values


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


def _update_exit_history(site, at, family):
    """Keep enough evidence for a rolling window, including gaps between echoes."""
    if 'exit_history' not in site:
        site['exit_history'] = dict(last_ipv4_at=None, last_ipv6_at=None,
                                    penultimate_ipv6_at=None, last_unknown_at=None)
    series = site['exit_history']
    if family == 6:
        series['penultimate_ipv6_at'] = series['last_ipv6_at']
        series['last_ipv6_at'] = at
    elif family == 4:
        series['last_ipv4_at'] = at
    else:
        series['last_unknown_at'] = at


def _update_ipv6(site, at, family, target_family, now):
    """Track counts independently from the immediately preceding attempt."""
    if 'ipv6' not in site and family != 6 and target_family != 6:
        return
    if 'ipv6' not in site:
        site['ipv6'] = dict(exit_24h=0, exit_7d=0, target_24h=0, target_7d=0)
    stats = site['ipv6']
    for kind, version in (('exit', family), ('target', target_family)):
        stats[f'previous_{kind}_at'] = site['checked_at'] if site.get(f'{kind}_family') == 6 else None
        if version == 6:
            stats[f'{kind}_7d'] += 1
            stats[f'{kind}_24h'] += int(at >= now - DAY)


def matches_ipv6(site, window, now, *, target, exit_required):
    """Apply both requested conditions to the same latest one or two attempts."""
    since = now - (DAY if window.endswith('_24h') else WEEK)
    at = site['checked_at']
    if site['status'] != 'passed' or not since <= at <= now:
        return False
    for kind, required in (('exit', exit_required), ('target', target)):
        if not required:
            continue
        if site.get(f'{kind}_family') != 6:
            return False
        if window.startswith('two_'):
            previous = site.get('ipv6', {}).get(f'previous_{kind}_at')
            if previous is None or not since <= previous < at:
                return False
    return True


def check_history(conn, now, access_ids, tables):
    """Only the admission and outage facts used by a manual check.

    Keep the same revision, legacy, trimming and evidence validation as the
    list. No ratings, presentation details or credentials enter the queue.
    """
    result = {}
    rows = _rows(conn, now, access_ids=access_ids, include_facts=True, tables=tables)
    for key, _, _, _, _, streak, trimmed_at, events, _ in rows:
        sites = {}
        events.sort(key=lambda event: event.at)
        for event in events:
            streak = _advance(event.status, streak)
            if event.task and event.at >= now - WEEK:
                if event.task not in sites:
                    sites[event.task] = dict(profile_id=event.task, last_ok=None)
                site = sites[event.task]
                site['checked_at'] = event.at
                if event.status == 'passed':
                    site['last_ok'] = event.at
        result[key] = dict(quarantined=streak >= 3, trimmed_at=trimmed_at, sites=list(sites.values()))
    return result


def summary(conn, now=None, *, access_ids=None):
    """One current revision per private access, with no endpoint or credential data."""
    now = time.time() if now is None else now
    result = {}
    observations = {}
    tables = _history_tables(conn)
    rows = _rows(conn, now, access_ids=access_ids, include_facts=True, tables=tables)
    empty = None
    for key, rev, _, first, last_ok, streak, trimmed_at, events, facts in rows:
        # An import can list thousands of unchecked rows. Run validated
        # histories through the same aggregation once for the empty case.
        unchecked = not events and last_ok is None and not streak and trimmed_at is None
        if unchecked and empty is not None:
            result[key] = dict(empty, revision=rev, first_seen=first, sites=[],
                               stability_7d=dict(empty['stability_7d'], failure_periods=[]))
            continue
        day, week = _Totals(), _Totals()
        recent, sites = [], {}
        events.sort(key=lambda event: event.at)
        attempts = Counter((e.at, e.task) for e in events if e.at >= now - WEEK)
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
                    sites[event.task] = (_Totals(), dict(profile_id=event.task, last_ok=None))
                totals, site = sites[event.task]
                totals.add(event, site=True)
                reference, tunnel, _, _ = facts.get((event.at, event.task), (None, None, None, None))
                family, target_family = event.family, event.target_family
                if attempts[event.at, event.task] > 1 or trimmed_at == event.at:
                    reference = tunnel = family = target_family = None
                # A failure confirms no destination. Only attribute the
                # attempt to a literal family if its marker is unambiguous.
                site.pop('attempted_family', None)
                if (event.status != 'passed' and event.requested_family
                        and attempts[event.at, event.task] == 1 and trimmed_at != event.at):
                    site['attempted_family'] = event.requested_family
                _update_exit_history(site, event.at, family)
                _update_ipv6(site, event.at, family, target_family, now)
                site.update(status=event.status, checked_at=event.at, exit_family=family,
                            origin=event.origin, target_family=target_family,
                            reference_status=reference, https_connect=tunnel)
                if reference in ('matched', 'changed'):
                    site['reference_received_bytes'] = event.traffic
                else:
                    site.pop('reference_received_bytes', None)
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
        for site in details:
            if site['exit_history']['last_ipv6_at'] is None:
                del site['exit_history']
            if site['reference_status']:
                observations[key, rev, site['profile_id'], site['checked_at'], site['reference_status']] = site
        reference = tunnel = evidence = family = None
        if (details and (len(events) < 2 or events[-2].at != events[-1].at)
                and details[0]['checked_at'] == events[-1].at):
            reference, tunnel = details[0]['reference_status'], details[0]['https_connect']
            if trimmed_at != events[-1].at:
                evidence = country_evidence(events[-1], facts)
                family = events[-1].family
        result[key] = dict(revision=rev, first_seen=first, last_ok=last_ok,
                           reference_status=reference, https_connect=tunnel,
                           country_evidence=evidence._asdict() if evidence else None,
                           checks_24h=day.checks, passed_24h=day.passed, unknown_24h=day.unknown,
                           success_24h=day.public()['success_rate'],
                           checks_7d=week.checks, passed_7d=week.passed, unknown_7d=week.unknown,
                           success_7d=week_data['success_rate'], avg_latency_ms=week_data['avg_latency_ms'],
                           traffic_bytes_7d=week.traffic, recent_checks=len(recent), recent_passed=sum(recent),
                           score=score, failure_streak=streak, quarantined=streak >= 3,
                           exit_family=family,
                           truncated=trimmed_at is not None, trimmed_at=trimmed_at,
                           stable=(complete_recent and len(recent) >= 5 and score >= 80
                                   and streak == 0 and day.passed > 0),
                           stability_7d=_stability_window(events, week, now), sites=details)
        if unchecked:
            empty = result[key]
        if evidence:
            quality = exit_quality(events[-1], facts)
            if quality:
                result[key]['exit_quality'] = quality._asdict()
    if observations and 'personal_content' in tables:
        # One bounded read for a selection. Never promote old, conflicting
        # or trimmed observations into a new comparison.
        sql = "SELECT id,revision,task,checked_at,comparison,encoding,expected FROM personal_content WHERE checked_at>=?"
        params = (now - WEEK,)
        if access_ids is not None:
            sql += ' AND id IN (' + ','.join('?' for _ in result) + ')'
            params += tuple(result)
        for key, rev, task, at, comparison, encoding, expected in conn.execute(sql, params):
            site = observations.get((key, rev, task, at, comparison))
            if site and encoding in _ENCODINGS and type(expected) is int and 1 <= expected <= 131072:
                site['reference_encoding'] = encoding
                site['reference_expected_bytes'] = expected
    if observations and 'personal_pair_details' in tables:
        from . import pair as personal_pair
        sql = ('SELECT id,revision,task,checked_at,text_status,js_status FROM personal_pair_details '
               'WHERE checked_at>=?')
        params = (now - WEEK,)
        if access_ids is not None:
            sql += ' AND id IN (' + ','.join('?' for _ in result) + ')'
            params += tuple(result)
        for key, rev, task, at, text, js in conn.execute(sql, params):
            if text in _REFERENCE_STATES and js in _REFERENCE_STATES:
                site = observations.get((key, rev, task, at, personal_pair.verdict(text, js)))
                if site:
                    site['reference_parts'] = dict(text=text, js=js)
                    # Traffic includes the main service and all file reads.
                    site.pop('reference_received_bytes', None)
    if result and 'personal_lessons' in tables:
        sql = "SELECT id,revision,task,checked_at FROM personal_lessons WHERE checked_at>=?"
        params = (now - WEEK,)
        if access_ids is not None:
            sql += ' AND id IN (' + ','.join('?' for _ in result) + ')'
            params += tuple(result)
        positions = set(map(tuple, conn.execute(sql, params)))
        for key, row in result.items():
            for site in row['sites']:
                if (key, row['revision'], site['profile_id'], site['checked_at']) in positions:
                    site['has_lesson'] = True
    if result and 'personal_cert_warnings' in tables:
        sql = 'SELECT id,revision,task,checked_at,code FROM personal_cert_warnings WHERE checked_at>=?'
        params = (now - WEEK,)
        if access_ids is not None:
            sql += ' AND id IN (' + ','.join('?' for _ in result) + ')'
            params += tuple(result)
        warnings = {(key, rev, task, at): code for key, rev, task, at, code in conn.execute(sql, params)}
        for key, row in result.items():
            for site in row['sites']:
                code = warnings.get((key, row['revision'], site['profile_id'], site['checked_at']))
                if code:
                    site['cert_warning'] = code
            if row['sites'] and row['sites'][0].get('cert_warning'):
                row['cert_warning'] = row['sites'][0]['cert_warning']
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
