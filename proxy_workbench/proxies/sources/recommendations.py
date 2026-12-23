"""Source membership and recommendation scores for measured proxies.

Exports and result pages share the same per-source weighting and history rules.
"""
from __future__ import annotations

import math
import sqlite3
import sys


def listed_counts(db, *, proxies=None):
    """Independent publisher families offering each address; mirrors count once."""
    sql = ("SELECT c.proxy,COUNT(DISTINCT COALESCE(NULLIF(i.family_id,''),c.source)) "
           "FROM candidate_seen c LEFT JOIN source_identity i ON i.source_id=c.source ")
    if proxies is not None:
        addresses = tuple(dict.fromkeys(proxies))
        counts = {}
        for start in range(0, len(addresses), 500):
            page = addresses[start:start + 500]
            where = 'WHERE c.proxy IN (' + ','.join('?' * len(page)) + ') '
            try:
                counts.update(db.execute(sql + where + 'GROUP BY c.proxy', page))
            except sqlite3.Error:
                return {}
        return counts
    try:
        return dict(db.execute(sql + 'GROUP BY c.proxy'))
    except sqlite3.Error:
        return {}


def source_map(db, profile=None, *, proxies=None):
    """Return every source key associated with a candidate.

    ``candidate_meta.source`` is retained as a first-seen compatibility
    field, but it is not authoritative: the many-to-many ``candidate_seen``
    table is what prevents source health and recommendations from depending
    on collection order.

    With ``profile`` only addresses that have a result in that profile are
    mapped.  Pass ``proxies`` alone for a page already scoped to a profile:
    both source tables are indexed by proxy, so no results join is needed.
    """
    result = {}
    if profile is None:
        meta_sql = 'SELECT proxy, source FROM candidate_meta WHERE source IS NOT NULL'
        seen_sql = 'SELECT proxy, source FROM candidate_seen'
        params = ()
    else:
        meta_sql = ('SELECT m.proxy, m.source FROM results r JOIN candidate_meta m ON m.proxy = r.proxy '
                    'WHERE r.profile = ? AND m.source IS NOT NULL')
        seen_sql = ('SELECT s.proxy, s.source FROM results r JOIN candidate_seen s ON s.proxy = r.proxy '
                    'WHERE r.profile = ?')
        params = (profile,)

    def collect(meta, seen, bindings):
        try:
            for proxy, source in db.execute(meta, bindings):
                if source:
                    result.setdefault(proxy, []).append(source)
        except sqlite3.Error:
            pass
        try:
            for proxy, source in db.execute(seen, bindings):
                if not source:
                    continue
                values = result.setdefault(proxy, [])
                if source not in values:
                    values.append(source)
        except sqlite3.Error:
            pass

    if proxies is None:
        collect(meta_sql, seen_sql, params)
    else:
        addresses = tuple(dict.fromkeys(proxies))
        if not addresses:
            return {}
        # Keep each query below SQLite's historical limit of 999 parameters.
        for start in range(0, len(addresses), 500):
            page = addresses[start:start + 500]
            marks = ','.join('?' * len(page))
            if profile is None:
                collect(meta_sql + f' AND proxy IN ({marks})', seen_sql + f' WHERE proxy IN ({marks})', page)
            else:
                clause = f' AND r.proxy IN ({marks})'
                collect(meta_sql + clause, seen_sql + clause, params + page)
    return {proxy: tuple(values) for proxy, values in result.items()}


def recommendation_sources(db, proxies, revisions):
    """Source keys and family counts for one bounded block of matching rows.

    The historical profile join repeats the first source for every result
    revision. Seen sources are unique by (proxy, source), and secondary keys
    follow the primary in source order. Keep that weighting for scoring.
    """
    addresses = tuple(dict.fromkeys(proxies))
    if not addresses:
        return {}, {}
    marks = ','.join('?' * len(addresses))
    try:
        primary = dict(db.execute(f'SELECT proxy, source FROM candidate_meta '
                                  f'WHERE proxy IN ({marks}) AND source IS NOT NULL', addresses))
    except sqlite3.Error:
        primary = {}
    keys = {p: [source] * revisions.get(p, 1) for p, source in primary.items() if source}
    families = {}
    try:
        rows = db.execute(
            "SELECT c.proxy, c.source, COALESCE(NULLIF(i.family_id,''),c.source) "
            "FROM candidate_seen c LEFT JOIN source_identity i ON i.source_id=c.source "
            f"WHERE c.proxy IN ({marks}) ORDER BY c.proxy, c.source", addresses)
    except sqlite3.Error:
        # Older databases may have no source_identity or even no seen table.
        try:
            rows = db.execute(f'SELECT proxy,source,NULL FROM candidate_seen WHERE proxy IN ({marks}) '
                              'ORDER BY proxy,source', addresses)
        except sqlite3.Error:
            rows = ()
    for proxy, source, family in rows:
        if family is not None:
            families.setdefault(proxy, set()).add(family)
        if source and source != primary.get(proxy):
            keys.setdefault(proxy, []).append(source)
    return ({p: tuple(values) for p, values in keys.items()},
            {p: len(values) for p, values in families.items()})


def _source_values(value):
    if isinstance(value, (list, tuple, set)):
        return tuple(item for item in value if isinstance(item, str) and item)
    return (value,) if isinstance(value, str) and value else ()


def recommender(source_quality, listed, sources, min_success=2/3):
    """Recommended score: quality, survival across re-checks, rarity across lists and the source's record.

    A proxy offered by one list is used by fewer people than one in twenty lists; a list whose
    proxies keep working earns trust. Both only reorder proxies that already passed.  A proxy
    present in several lists gets the mean of those lists' records, rather than an order-dependent
    credit to whichever collector happened to finish first.

    Call `score.explain(row)` for the numeric factors. Source rates are fixed at
    construction, but the per-address lookups may be refilled between pages.
    """
    # Resolve the engine once per scorer. Its history and source hooks can
    # still change between result pages.
    from ..checks import engine as proxytool

    def valid_count(value):
        if type(value) is int:
            return 0 <= value <= sys.maxsize
        return type(value) is float and value >= 0 and math.isfinite(value)

    rates = {}
    for key, stats in source_quality.items() if hasattr(source_quality, 'items') else ():
        if not isinstance(stats, dict):
            continue
        passed, checked = stats.get('passed', 0), stats.get('checked', 0)
        if valid_count(passed) and valid_count(checked) and passed <= checked:
            rates[key] = (passed + 1) / (checked + 10)
    best = max(rates.values(), default=0) or 1
    family_count = getattr(listed, 'get', None)
    source_keys = getattr(sources, 'get', None)
    last_sources = (None, 0, 0.5)

    def calculate(row, explain):
        nonlocal last_sources
        proxy = row.get('proxy')
        if not isinstance(proxy, str):
            proxy = ''
        quality = row.get('score') or 0
        if type(quality) not in (int, float) or not -sys.float_info.max <= quality <= sys.float_info.max:
            quality = 0
        try:
            history = proxytool.row_history(row, min_success)
            checks, passes = history['checks'], history['passes']
        except (AttributeError, KeyError, TypeError, OverflowError):
            checks = passes = 0
        if not valid_count(checks) or not valid_count(passes) or passes > checks:
            checks = passes = 0
        families = family_count(proxy, 0) if family_count else 0
        if not valid_count(families):
            families = 0
        # Adjacent revisions can share one long immutable tuple. Reuse its
        # weighted rate by identity only, never by address or mutable list.
        keys = source_keys(proxy) if source_keys else None
        cached = last_sources
        if keys is cached[0]:
            _, known_sources, source_relative = cached
        elif keys:
            if not isinstance(keys, tuple):
                keys = proxytool._source_values(keys)
            known = [rates[key] for key in keys if isinstance(key, str) and key and key in rates]
            known_sources = len(known)
            source_relative = (sum(known) / known_sources) / best if known else 0.5
            if len(keys) > 1:
                last_sources = (keys, known_sources, source_relative)
        else:
            known_sources, source_relative = 0, 0.5
        uptime_factor = 0.5 + 0.5 * (passes / checks if checks else 0)
        rarity_factor = 0.5 + 0.5 * (1 / math.sqrt(families)) if families > 1 else 1.0
        source_factor = 0.5 + 0.5 * source_relative
        value = round(quality * uptime_factor * rarity_factor * source_factor, 5)
        if not explain:
            return value
        return dict(quality=quality, checks=checks, passes=passes,
                    history_estimated=not row.get('history'), families=families,
                    known_sources=known_sources, source_relative=source_relative,
                    uptime_factor=uptime_factor, rarity_factor=rarity_factor,
                    source_factor=source_factor, score=value)

    def score(row):
        return calculate(row, False)

    def explain(row):
        return calculate(row, True)

    score.explain = explain
    return score
