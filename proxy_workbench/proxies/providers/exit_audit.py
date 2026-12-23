"""Audit sticky sessions and exit repetition from a saved owner log, offline.

Integration interface (no other module is changed):

    build(log, terms, *, since=None, until=None, now=None) -> dict   # 'exit-audit/1'
    share(report) -> dict                                             # 'exit-audit-share/1'
    main(argv=None) -> int
        python -m proxy_workbench.exit_audit --log exit-log.json --terms exit-terms.json
            [--since UNIX] [--until UNIX] [--output report.json] [--share share.json]

Input schemas are 'exit-log/1' and 'exit-terms/1' (see docs/gateway/exit-audit.md).
Errors raise ``provider_audit.Invalid`` with fixed codes; the CLI prints
``{"error": code}`` on stderr and returns 2, like ``provider_audit``.

The command opens no sockets, sends nothing and starts no checks. Exit IPs,
opaque exit IDs and session labels exist only in memory: they are replaced by
internal ordinals right after parsing and never reach an output, an error or
a log. Sessions appear by one-based position only.
"""
from __future__ import annotations

import argparse
import bisect
from collections import Counter
import ipaddress
import json
import math
import re
import sys
import time

from .audit import Invalid, _Parser, _fields, _integer, _path, _read, _require
from proxy_workbench.sites.regions.redirect_compare import write_new_file


SCHEMA = 'exit-audit/1'
SHARE_SCHEMA = 'exit-audit-share/1'
MAX_DATE = 253402300799
MAX_OBSERVATIONS = 200_000
MAX_SESSIONS = 10_000
MAX_STICKY = 31 * 86400
LOG_LIMIT = 32 * 1024 * 1024
TERMS_LIMIT = 1024 * 1024
FAMILIES = ('ipv4', 'ipv6', 'unknown')
VERDICTS = ('held', 'changed', 'not_contradicted', 'no_observations', 'no_claim')
BINS = (('1', 1, 1), ('2', 2, 2), ('3-5', 3, 5), ('6-10', 6, 10), ('11+', 11, None))
_COUNTRY = re.compile(r'[A-Z]{2}')
# Why a part of a promise window stays unconfirmed, in report order. A window
# with no exit at all has the extra reason 'no_exit_observed'.
REASONS = ('outside_period', 'before_first_observation', 'max_gap_exceeded', 'unknown_result',
           'exit_changed', 'after_last_observation')
LIMITS = ['owner_log_only', 'unknown_intervals_not_confirmed', 'change_time_bounded_by_observations',
          'pool_expectation_assumes_uniform_draws', 'not_a_refund_decision']


def _label(value):
    return isinstance(value, str) and 1 <= len(value) <= 256 and value.isprintable()


def _ip(text):
    """Return a comparable key and family. The text itself is never kept or echoed."""
    _require(isinstance(text, str) and 2 <= len(text) <= 64, 'invalid_exit')
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        raise Invalid('invalid_exit') from None
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    # Drop an IPv6 zone: it names a local interface, not the exit.
    return ('ip', address.version, int(address)), f'ipv{address.version}'


def _parse_log(log, now):
    _require(_fields(log, ('schema', 'observations')) and log['schema'] == 'exit-log/1'
             and isinstance(log['observations'], list) and len(log['observations']) <= MAX_OBSERVATIONS,
             'invalid_log')
    tokens, families, kinds, rows = {}, {}, set(), []
    for index, item in enumerate(log['observations']):
        _require(_fields(item, ('at',), ('session', 'ip', 'exit_id', 'family', 'country')), 'invalid_observation')
        at = item['at']
        _require(_integer(at, 0, MAX_DATE) and at <= now, 'invalid_observation_time')
        session = item.get('session')
        _require('session' not in item or _label(session), 'invalid_observation')
        country = item.get('country')
        _require('country' not in item or (isinstance(country, str) and _COUNTRY.fullmatch(country)),
                 'invalid_country')
        if 'ip' in item:
            _require('exit_id' not in item and 'family' not in item, 'invalid_observation')
            key, family = _ip(item['ip'])
            kinds.add('ip')
        elif 'exit_id' in item:
            _require(_label(item['exit_id']) and item.get('family', 'unknown') in FAMILIES, 'invalid_exit')
            key, family = ('id', item['exit_id']), item.get('family', 'unknown')
            kinds.add('id')
        else:
            # A recorded attempt without a usable exit is an unknown point.
            _require('family' not in item and 'country' not in item, 'invalid_observation')
            key = family = None
        token = None
        if key is not None:
            token = tokens.setdefault(key, len(tokens))
            _require(families.setdefault(token, family) == family, 'inconsistent_family')
        rows.append((at, index, session, token, family, country))
    # Different identifier kinds cannot be compared with each other.
    _require(len(kinds) <= 1, 'mixed_exit_kinds')
    rows.sort(key=lambda row: (row[0], row[1]))
    return rows


def _parse_terms(terms, now):
    optional = ('sticky_seconds', 'pool_size', 'country', 'sessions')
    _require(_fields(terms, ('schema', 'max_gap_seconds'), optional) and terms['schema'] == 'exit-terms/1'
             and _integer(terms['max_gap_seconds'], 1, 86400)
             and ('sticky_seconds' not in terms or _integer(terms['sticky_seconds'], 1, MAX_STICKY))
             and ('pool_size' not in terms or _integer(terms['pool_size'], 1, 10**12))
             and ('country' not in terms or (isinstance(terms['country'], str)
                                             and _COUNTRY.fullmatch(terms['country']))), 'invalid_terms')
    declared = {}
    sessions = terms.get('sessions', [])
    _require(isinstance(sessions, list) and len(sessions) <= MAX_SESSIONS, 'invalid_terms')
    for spec in sessions:
        _require(_fields(spec, ('session', 'start'), ('sticky_seconds',)) and _label(spec['session'])
                 and spec['session'] not in declared and _integer(spec['start'], 0, MAX_DATE)
                 and spec['start'] <= now, 'invalid_session_claim')
        sticky = spec.get('sticky_seconds', terms.get('sticky_seconds'))
        _require(_integer(sticky, 1, MAX_STICKY), 'invalid_session_claim')
        declared[spec['session']] = (spec['start'], sticky)
    return declared


def _between(points, low, high):
    """True if a sorted point lies strictly inside (low, high)."""
    i = bisect.bisect_right(points, low)
    return i < len(points) and points[i] < high


def _edges(start, end, low, high, first=None, last=None):
    """Unconfirmed parts at the window edges; without a stream the whole period part is empty."""
    if low > high:
        return [('outside_period', start, end)]
    inner = [('no_exit_observed', low, high)] if first is None else [
        ('before_first_observation', low, first), ('after_last_observation', last, high)]
    return [('outside_period', start, low), *inner, ('outside_period', high, end)]


def _longest(holes):
    """Longest unconfirmed interval, the earliest on a tie; zero-length holes are ignored."""
    best = max((h for h in holes if h[2] > h[1]), key=lambda h: (h[2] - h[1], -h[1]), default=None)
    return None if best is None else dict(reason=best[0], from_at=best[1], to_at=best[2], seconds=best[2] - best[1])


def _unconfirmed(holes):
    by_reason = {reason: dict(intervals=0, seconds=0) for reason in REASONS}
    for reason, a, b in holes:
        if b > a:
            by_reason[reason]['intervals'] += 1
            by_reason[reason]['seconds'] += b - a
    return dict(by_reason=by_reason, longest=_longest(holes))


def _evaluate(rows, start, end, since, until, gap):
    """Compare one session with the window [start, end] it was promised."""
    low, high = max(start, since), min(end, until)
    inside = [row for row in rows if low <= row[0] <= high]
    breaks = [row[0] for row in inside if row[3] is None]
    streams, switches, previous = {}, 0, None
    for row in inside:
        if row[3] is None:
            continue
        switches += previous is not None and previous != row[4]
        previous = row[4]
        streams.setdefault(row[4], []).append(row)
    length, first, breach, gaps, families = end - start, None, False, 0, {}
    worst = []
    for family in FAMILIES:
        seq = streams.get(family)
        if not seq:
            continue
        covered = run = longest = changes = 0
        holes = _edges(start, end, low, high, seq[0][0], seq[-1][0])
        for a, b in zip(seq, seq[1:]):
            if a[3] != b[3]:
                changes += 1
                run = 0
                holes.append(('exit_changed', a[0], b[0]))
                # The change happened in (a, b]. Only a change certainly before
                # the promised end contradicts the promise.
                if b[0] < end:
                    breach = True
                    first = min(first or (a[0], b[0]), (a[0], b[0]))
            elif b[0] - a[0] > gap:
                gaps += 1
                run = 0
                holes.append(('max_gap_exceeded', a[0], b[0]))
            elif _between(breaks, a[0], b[0]):
                run = 0
                holes.append(('unknown_result', a[0], b[0]))
            else:
                covered += b[0] - a[0]
                run += b[0] - a[0]
                longest = max(longest, run)
        unconfirmed = _unconfirmed(holes)
        if unconfirmed['longest'] is not None:
            worst.append(dict(family=family, **unconfirmed['longest']))
        families[family] = dict(observations=len(seq), distinct_exits=len({row[3] for row in seq}),
                                changes=changes, covered_seconds=covered, longest_confirmed_hold_seconds=longest,
                                confirmed_share=round(covered / length, 4) if length else None,
                                unconfirmed=unconfirmed)
    if not families:
        hole = _longest(_edges(start, end, low, high))
        worst = [] if hole is None else [dict(family=None, **hole)]
    covered = min((f['covered_seconds'] for f in families.values()), default=0)
    if not families:
        verdict = 'no_observations'
    elif breach:
        verdict = 'changed'
    elif all(f['covered_seconds'] == length for f in families.values()):
        # Sums of confirmed pairs reach the full length only if observations
        # sit on both ends and nothing in between is unknown.
        verdict = 'held'
    else:
        verdict = 'not_contradicted'
    return dict(start=start, end=end, clipped=(low, high) != (start, end), verdict=verdict,
                observations=sum(f['observations'] for f in families.values()), unknown_observations=len(breaks),
                outside_window=len(rows) - len(inside), family_switches=switches, gaps=gaps,
                covered_seconds=covered, coverage=round(covered / length, 4) if length else None,
                first_change=None if first is None else dict(
                    from_at=first[0], to_at=first[1], after_seconds_min=max(0, first[0] - start),
                    after_seconds_max=first[1] - start),
                longest_unconfirmed=min(worst, key=lambda h: (-h['seconds'], h['from_at']), default=None),
                families=families)


def _repetition(groups, observed, pool, country):
    """Each sessionless observation and each new exit of a session stream is one assignment."""
    assignments = []
    for key, rows in groups:
        last = {}
        for row in rows:
            if row[3] is None:
                continue
            if key is None or last.get(row[4]) != row[3]:
                assignments.append((row[3], row[4]))
                last[row[4]] = row[3]
    counts = Counter(token for token, _ in assignments)
    total, unique = len(assignments), len(counts)
    per_family = {}
    for family in FAMILIES:
        tokens = [token for token, f in assignments if f == family]
        if tokens:
            per_family[family] = dict(assignments=len(tokens), unique_exits=len(set(tokens)))
    result = dict(assignments=total, unique_exits=unique, repeated_assignments=total - unique,
                  unique_ratio=round(unique / total, 4) if total else None,
                  top_exit_share=round(max(counts.values()) / total, 4) if total else None,
                  exits_by_assignments={name: sum(1 for n in counts.values() if lo <= n and (hi is None or n <= hi))
                                        for name, lo, hi in BINS},
                  families=per_family, pool=None)
    if pool is not None:
        expected = 0.0 if not total else 1.0 if pool == 1 else pool * -math.expm1(total * math.log1p(-1 / pool))
        result['pool'] = dict(claimed=pool, expected_unique_if_uniform=round(expected, 2),
                              expected_repeats_if_uniform=round(total - expected, 2),
                              exceeds_claimed=unique > pool)
    known = [row for row in observed if row[3] is not None]
    places = {}
    for row in known:
        if row[5] is not None:
            places.setdefault(row[3], set()).add(row[5])
    countries = dict(observations=dict(Counter(row[5] for row in known if row[5] is not None)),
                     without_country=sum(row[5] is None for row in known),
                     exits_seen_in_several=sum(len(v) > 1 for v in places.values()),
                     claimed=country, mismatched=None)
    if country is not None:
        countries['mismatched'] = sum(row[5] is not None and row[5] != country for row in known)
    return result, countries


def _report_unconfirmed(claimed):
    """Totals over sessions with a promise; seconds overlap across families, so only intervals are summed."""
    intervals = dict.fromkeys(REASONS, 0)
    worst = []
    for s in claimed:
        for family in s['families'].values():
            for reason, value in family['unconfirmed']['by_reason'].items():
                intervals[reason] += value['intervals']
        if s['longest_unconfirmed'] is not None:
            worst.append(dict(session_index=s['session_index'], **s['longest_unconfirmed']))
    longest = min(worst, key=lambda h: (-h['seconds'], h['from_at'], h['session_index']), default=None)
    incomplete = sum(s['covered_seconds'] < s['promised_seconds'] for s in claimed)
    return dict(sessions_incomplete=incomplete, intervals=intervals, longest=longest)


def build(log, terms, *, since=None, until=None, now=None):
    """Return an anonymous audit of a saved exit log against the provider's promise."""
    now = time.time() if now is None else now
    try:
        _require(type(now) in (int, float) and math.isfinite(now) and 0 <= now <= MAX_DATE, 'invalid_time')
        rows = _parse_log(log, now)
        declared = _parse_terms(terms, now)
        gap, sticky = terms['max_gap_seconds'], terms.get('sticky_seconds')
        until = int(now) if until is None else until
        if since is None:
            since = min([row[0] for row in rows] + [s for s, _ in declared.values()], default=until)
        _require(_integer(since, 0, MAX_DATE) and _integer(until, 0, MAX_DATE) and since <= until <= now,
                 'invalid_period')
        observed = [row for row in rows if since <= row[0] <= until]
        groups = {name: [] for name in declared}
        for row in observed:
            groups.setdefault(row[2], []).append(row)
        sessionless = groups.pop(None, [])
        sessions = []
        for index, (name, group) in enumerate(groups.items(), 1):
            if name in declared:
                start, promise = declared[name]
                source = 'declared'
            else:
                start, promise = group[0][0], sticky
                source = 'first_observation'
            if promise is None:
                end = group[-1][0]
                item = _evaluate(group, start, end, since, until, gap)
                item.update(verdict='no_claim', coverage=None, end=None, clipped=False)
                for family in item['families'].values():
                    family['confirmed_share'] = None
            else:
                item = _evaluate(group, start, start + promise, since, until, gap)
            sessions.append(dict(session_index=index, declared=name in declared, start_source=source,
                                 promised_seconds=promise, **item))
        claimed = [s for s in sessions if s['verdict'] != 'no_claim']
        promised = sum(s['promised_seconds'] for s in claimed)
        repetition, countries = _repetition([(None, sessionless), *groups.items()], observed,
                                            terms.get('pool_size'), terms.get('country'))
        return dict(
            schema=SCHEMA, as_of=now, period=dict(since=since, until=until),
            terms=dict(max_gap_seconds=gap, sticky_seconds=sticky, pool_size=terms.get('pool_size'),
                       country=terms.get('country'), declared_sessions=len(declared)),
            observations=dict(total=len(rows), in_period=len(observed),
                              with_exit=sum(row[3] is not None for row in observed),
                              unknown=sum(row[3] is None for row in observed),
                              sessionless=len(sessionless)),
            coverage=dict(promised_seconds=promised, covered_seconds=sum(s['covered_seconds'] for s in claimed),
                          ratio=round(sum(s['covered_seconds'] for s in claimed) / promised, 4) if promised else None),
            verdicts={v: sum(s['verdict'] == v for s in sessions) for v in VERDICTS},
            unconfirmed=_report_unconfirmed(claimed),
            sessions=sessions, repetition=repetition, countries=countries, limits=list(LIMITS))
    except Invalid:
        raise
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, AttributeError):
        raise Invalid('invalid_input') from None


def share(report):
    """Aggregate for the provider: no labels, exits or per-observation data."""
    changed = [dict(session_index=s['session_index'], start=s['start'], promised_seconds=s['promised_seconds'],
                    change_after_seconds_min=s['first_change']['after_seconds_min'],
                    change_after_seconds_max=s['first_change']['after_seconds_max'],
                    change_from_at=s['first_change']['from_at'], change_to_at=s['first_change']['to_at'])
               for s in report['sessions'] if s['verdict'] == 'changed']
    return dict(schema=SHARE_SCHEMA, as_of=report['as_of'], period=report['period'], terms=report['terms'],
                observations=report['observations'], coverage=report['coverage'], verdicts=report['verdicts'],
                unconfirmed=report['unconfirmed'], sessions_changed=changed, repetition=report['repetition'],
                countries=report['countries'], limits=report['limits'])


def _dump(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.exit_audit', description=__doc__.splitlines()[0],
                     allow_abbrev=False)
    parser.add_argument('--log', required=True, help='saved exit-log/1 JSON')
    parser.add_argument('--terms', required=True, help='local exit-terms/1 JSON')
    parser.add_argument('--since', type=int, help='period start, Unix seconds UTC')
    parser.add_argument('--until', type=int, help='period end, Unix seconds UTC')
    parser.add_argument('--output', help='new JSON file instead of stdout')
    parser.add_argument('--share', help='additional new aggregate JSON for the provider')
    try:
        args = parser.parse_args(argv)
        data = build(_read(args.log, LOG_LIMIT), _read(args.terms, TERMS_LIMIT), since=args.since, until=args.until)
        text = _dump(data)
        files = []
        if args.output is not None:
            files.append((_path(args.output), text))
        if args.share is not None:
            files.append((_path(args.share), _dump(share(data))))
        _require(len({p.resolve() for p, _ in files}) == len(files)
                 and all(not p.exists() and p.parent.is_dir() for p, _ in files), 'invalid_destination')
        for path, body in files:
            write_new_file(path, body)
        if args.output is None:
            sys.stdout.write(text)
        return 0
    except Invalid as exc:
        code = str(exc)
    except (ValueError, RecursionError, OverflowError, OSError, RuntimeError):
        code = 'cannot_read_or_write'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
