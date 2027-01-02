"""Read filters, country criteria and sort orders shared by API and desktop readers."""
from __future__ import annotations

import math
from urllib.parse import parse_qs

from proxy_workbench.proxies.export.programs import PROGRAM_FORMAT_KEYS
from proxy_workbench.proxies.checks import anonymity
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks.engine import PROTOCOLS, proxy_protocol


FORMATS = ('json', 'txt', 'hostport')
MAX_LIMIT = 1_000_000

#: Reasons a consumer may ask for, kept in one place so CLI, GUI and API answer
#: with the same vocabulary.
FRESHNESS_MODES = ('fresh', 'expired', 'unknown', 'all')


#: How a query flag is spelled when it arrives from a URL.  ``apiv1`` already
#: coerces the declared boolean parameters, so these are the values a caller
#: may still send by hand and the values a test passes in.
TRUE_VALUES = ('1', 'true', 'yes', 'on')


def _flag(query, name):
    """Whether a declared boolean query parameter was asked for."""
    value = (query or {}).get(name)
    if isinstance(value, str):
        return value.strip().lower() in TRUE_VALUES
    return bool(value)


_NUMERIC_TYPES = frozenset((int, float))
_NUMERIC_OR_NONE = frozenset((int, float, type(None)))
_STR_TYPES = frozenset((str,))


def parse_query(query):
    """Validated filters from a query string; raises ValueError with a message."""
    values = {key: items[-1] for key, items in parse_qs(query, keep_blank_values=True).items()}
    protocol = values.get('protocol', 'all') or 'all'
    if protocol == 'socks5h':
        protocol = 'socks5'
    if protocol not in PROTOCOLS:
        raise ValueError('protocol: all, http, https or socks5')
    countries = geoip.parse_countries(values.get('country', ''))
    minimum = values.get('anonymity', 'any') or 'any'
    if minimum not in anonymity.MIN_LEVELS:
        raise ValueError('anonymity: any, anonymous or elite')
    fmt = values.get('format', 'json') or 'json'
    if fmt not in FORMATS and fmt not in PROGRAM_FORMAT_KEYS:
        raise ValueError('format: json, txt, hostport or the key of a program, for example squid')
    try:
        max_latency = float(values.get('max_latency') or 0)
        min_mbps = float(values.get('min_mbps') or 0)
        limit = int(values.get('limit') or 0)
    except ValueError:
        raise ValueError('max_latency, min_mbps and limit must be numbers') from None
    if not 0 <= max_latency < float('inf') or not 0 <= min_mbps < float('inf') or not 0 <= limit <= MAX_LIMIT:
        raise ValueError('max_latency, min_mbps and limit must not be negative')
    hosting = values.get('hosting', '')
    if hosting not in ('', '0', '1'):
        raise ValueError('hosting: 0 (hide hosting providers) or 1 (only hosting providers)')
    freshness = values.get('freshness', 'fresh') or 'fresh'
    if freshness not in FRESHNESS_MODES:
        raise ValueError('freshness: fresh, expired, unknown or all')
    return dict(protocol=protocol, countries=countries, anonymity=minimum, max_latency=max_latency,
                min_mbps=min_mbps, limit=limit, format=fmt, hosting=hosting, freshness=freshness)


def policy_of(query, *, min_success=2/3, strict=False, denylist=None, max_age_seconds=None):
    """The one admission policy the read paths share."""
    return core.Policy(
        max_age_seconds=float(max_age_seconds or core.DEFAULT_MAX_AGE_SECONDS),
        min_success=min_success, min_anonymity=query.get('anonymity', 'any'),
        strict=strict, protocol=query.get('protocol', 'all'),
        countries=frozenset(query.get('countries') or ()),
        exclude_hosting=query.get('hosting') == '1',
        max_latency_ms=query.get('max_latency') or None,
        denied=frozenset(denylist.proxies) if denylist else frozenset(),
        deny_match=denylist.match if denylist else None,
        allow_missing_identity=True, protocol_of=proxy_protocol)


def select(rows, query, *, denylist=None, now=None, workbench=None, limit=None):
    """The rows a query selects, decided by the one admission contract.

    Every surface that shows a list -- CLI ``get``, the GUI table and this API --
    calls this function, so one scope gives one set (F18, F29 acceptance 7).
    The country part is ``geo``'s rule, reached through ``workbench`` when the
    caller has one, so this list and an export cannot disagree about a row.
    """
    from .server import freshness_of, time
    now = time.time() if now is None else now
    policy = policy_of(query, denylist=denylist)
    rank = anonymity.LEVEL_RANK
    wanted = query.get('freshness', 'fresh')
    keep_min_mbps = query.get('min_mbps') or 0
    max_latency = float(query.get('max_latency') or 0)
    hosting = query.get('hosting')
    selected = []
    for row in rows:
        if wanted != 'all' and freshness_of(row, now) != wanted:
            continue
        if keep_min_mbps and (row.get('mbps') or 0) < keep_min_mbps:
            continue
        if max_latency:
            latency = row.get('latency_ms')
            if latency is None or latency > max_latency:
                continue
        if hosting in ('0', '1') and bool(row.get('hosting')) is not (hosting == '1'):
            continue
        if query.get('anonymity', 'any') != 'any' and \
                rank.get(row['anonymity'] or 'unknown', -1) < rank[query['anonymity']]:
            continue
        if policy.protocol and policy.protocol != 'all' and row['protocol'] != policy.protocol:
            continue
        selected.append(row)
        if limit and not policy.countries and len(selected) >= limit:
            break
    return country_selected(selected, query, now=now, workbench=workbench)


#: The one country rule of F08, applied to a set of rows.
#:
#: This used to be ``row['country'] not in query['countries']`` written out
#: here and again in ``_matches`` -- an include-only test that could not say
#: "not this country", could not compare the exit country, and dropped an
#: unknown country without saying so.  The criterion was already written, in
#: ``geo``, and already reached by the CLI, the export and the GUI list; it
#: simply was not on this path, so two copies of the rule answered for the
#: same rows.  Both copies now call the same function, which is read-only and
#: starts nothing.
def country_criterion_of(query, *, basis='endpoint', unknown='exclude'):
    """The criterion this API's query asks for, or an empty one."""
    from proxy_workbench.proxies.checks.geography import geo
    wanted = query.get('countries') if isinstance(query, dict) else None
    if not wanted:
        return geo.CountryCriterion()
    return geo.parse_criterion({'include': list(wanted), 'basis': basis, 'unknown': unknown})


def country_selected(rows, query, *, now=None, workbench=None):
    """The rows one country criterion keeps, through the rule the export uses."""
    from proxy_workbench.proxies.checks import engine as proxytool
    wanted = query.get('countries') if isinstance(query, dict) else None
    if not wanted:
        return list(rows)
    criterion = country_criterion_of(query)
    if workbench is not None:
        return list(workbench.filter_by_country(rows, criterion, now=now).kept)
    return list(proxytool.filter_by_country(rows, criterion, now=now).kept)


def country_matches(row, query, *, now=None, workbench=None):
    """Whether one row satisfies the query's country criterion."""
    return bool(country_selected([row], query, now=now, workbench=workbench))


def _number(value, missing):
    try:
        return float(value) if value is not None else missing
    except (TypeError, ValueError):
        return missing


#: The order each ``sort`` names, over the published row: the same keys, in the
#: same priority, as the engine's own ``EXPORT_ORDERS`` puts them in SQL.
_SORT_KEYS = {
    'quality': lambda row: (-_number(row.get('score'), float('-inf')),
                            _number(row.get('latency_ms'), float('inf')), row.get('proxy') or ''),
    'speed': lambda row: (_number(row.get('latency_ms'), float('inf')),
                          -_number(row.get('reliability'), float('-inf')), row.get('proxy') or ''),
    'stability': lambda row: (_number(row.get('jitter_ms'), float('inf')),
                              _number(row.get('latency_ms'), float('inf')), row.get('proxy') or ''),
    'uptime': lambda row: (-_number(row.get('uptime'), float('-inf')),
                           -_number(row.get('checks'), float('-inf')),
                           -_number(row.get('score'), float('-inf')), row.get('proxy') or ''),
    'bandwidth': lambda row: (row.get('mbps') is None, -_number(row.get('mbps'), 0.0),
                              -_number(row.get('score'), float('-inf')), row.get('proxy') or ''),
}
_DEFAULT_SORT_KEYS = dict(_SORT_KEYS)
_SORT_FIELDS = {
    'quality': ('score', 'latency_ms'),
    'speed': ('latency_ms', 'reliability'),
    'stability': ('jitter_ms', 'latency_ms'),
    'uptime': ('uptime', 'checks', 'score'),
    'bandwidth': ('mbps', 'score'),
}


def _numeric_column(rows, field, missing):
    """Homogeneous float list for one field, or ``(None, False)`` for legacy/NaN rows."""
    return _numeric_values([row[field] for row in rows], missing)


def _numeric_values(values, missing):
    types = set(map(type, values))
    if not (types <= _NUMERIC_OR_NONE):
        return None, False
    has_none = type(None) in types
    if int in types:
        values = [missing if v is None else float(v) for v in values] if has_none else list(map(float, values))
    elif has_none:
        values = [missing if v is None else v for v in values]
    if math.isnan(sum(values)):
        return None, False
    return values, has_none


def _quality_ordered(rows):
    """Prove the published order matches the default key, including every tie."""
    previous_score = math.inf
    previous_latency = -math.inf
    previous_proxy = ''
    try:
        for row in rows:
            score, latency, proxy = row['score'], row['latency_ms'], row['proxy']
            if (type(score) not in _NUMERIC_OR_NONE or type(latency) not in _NUMERIC_OR_NONE
                    or type(proxy) is not str):
                return False
            score = -math.inf if score is None else float(score)
            latency = math.inf if latency is None else float(latency)
            if score != score or latency != latency or score > previous_score:
                return False
            if score == previous_score and (latency < previous_latency or
                                             (latency == previous_latency and proxy < previous_proxy)):
                return False
            previous_score, previous_latency, previous_proxy = score, latency, proxy
    except (KeyError, OverflowError):
        return False
    return True


def _sort_order(rows, name, columns=None):
    """Permutation of ``rows`` matching ``_DEFAULT_SORT_KEYS[name]``, or ``None``."""
    if columns is not None:
        proxies, values, lats = columns
    elif name in ('quality', 'speed'):
        # A shuffled snapshot can be much larger than the CPU cache. Read
        # its three sort fields together before sorting the compact columns.
        field = 'score' if name == 'quality' else 'reliability'
        proxies, values, lats = [], [], []
        for row in rows:
            proxies.append(row['proxy'])
            values.append(row[field])
            lats.append(row['latency_ms'])
    else:
        proxies = [row['proxy'] for row in rows]
    if not (set(map(type, proxies)) <= _STR_TYPES):
        return None
    order = list(range(len(rows)))
    if name in ('quality', 'speed'):
        values, _ = _numeric_values(values, -math.inf)
        lats, _ = _numeric_values(lats, math.inf)
        if values is None or lats is None:
            return None
        order.sort(key=proxies.__getitem__)
        if name == 'speed':
            if values and values.count(values[0]) != len(values):
                order.sort(key=values.__getitem__, reverse=True)
            order.sort(key=lats.__getitem__)
        else:
            order.sort(key=lats.__getitem__)
            order.sort(key=values.__getitem__, reverse=True)
        return order
    if name == 'bandwidth':
        raw_mbps = [row['mbps'] for row in rows]
        types = set(map(type, raw_mbps))
        if not (types <= _NUMERIC_OR_NONE):
            return None
        has_none = type(None) in types
        if int in types:
            mbps = [-math.inf if v is None else float(v) for v in raw_mbps] if has_none else list(map(float, raw_mbps))
        elif has_none:
            mbps = [-math.inf if v is None else v for v in raw_mbps]
        else:
            mbps = raw_mbps
        scores, _ = _numeric_column(rows, 'score', -math.inf)
        if math.isnan(sum(mbps)) or scores is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=scores.__getitem__, reverse=True)
        order.sort(key=mbps.__getitem__, reverse=True)
        if has_none:
            order = [i for i in order if raw_mbps[i] is not None] + [i for i in order if raw_mbps[i] is None]
        return order
    if name == 'stability':
        jitters, _ = _numeric_column(rows, 'jitter_ms', math.inf)
        lats, _ = _numeric_column(rows, 'latency_ms', math.inf)
        if jitters is None or lats is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=lats.__getitem__)
        order.sort(key=jitters.__getitem__)
        return order
    if name == 'uptime':
        uptimes, _ = _numeric_column(rows, 'uptime', -math.inf)
        checks, _ = _numeric_column(rows, 'checks', -math.inf)
        scores, _ = _numeric_column(rows, 'score', -math.inf)
        if uptimes is None or checks is None or scores is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=scores.__getitem__, reverse=True)
        order.sort(key=checks.__getitem__, reverse=True)
        order.sort(key=uptimes.__getitem__, reverse=True)
        return order
    return None


def sort_rows(rows, sort):
    """Rows in the order ``sort`` asks for.

    ``recommended`` (or no sort) is the order the snapshot was published in:
    the recommendation score is computed at export time and is not a field of
    the published row, so it cannot be recomputed here.
    """
    from .server import _MAX_SORT_ROWS, _sort_order
    name = str(sort or '')
    key = _SORT_KEYS.get(name)
    if not key:
        return list(rows)
    if key is _DEFAULT_SORT_KEYS.get(name):
        items = rows if isinstance(rows, (list, tuple)) else list(rows)
        if name == 'quality' and _quality_ordered(items):
            return list(items)
        if not 128 <= len(items) <= _MAX_SORT_ROWS:
            return sorted(items, key=key)
        try:
            order = _sort_order(items, name)
        except (KeyError, TypeError, ValueError, OverflowError):
            order = None
        if order is not None:
            return list(map(items.__getitem__, order))
        return sorted(items, key=key)
    return sorted(rows, key=key)
