"""Comparable provider report from saved private checks. No network, vault or write I/O.

Contract (schema ``provider-report/1``)
=====================================

``build(connections, request, now=None) -> dict``

* ``connections`` -- the already open private stores, exactly what
  :func:`personal_history.compare_many` accepts (``PersonalDesk._db``: a mapping
  of storage name to ``sqlite3.Connection``, or an iterable of connections).
  The function only reads; it never creates tables or opens databases.
* ``request`` -- a JSON object with exactly these keys:

  ``providers``  list of 2..5 distinct provider labels (1..80 characters, as
                 saved in **My proxies**; IP-like labels, URLs and control
                 characters are rejected)
  ``profiles``   list of 1..10 distinct check profile IDs (24 hex characters,
                 the ``profile_id`` from history or ``compare_many``)
  ``sample``     integer N, 1..500: the newest N observations per provider
                 and profile within the last seven days
  ``matched``    optional boolean: equal conclusive sample sizes within
                 the common time range of all providers for each profile
  ``rates``      optional object ``{provider: USD per decimal GB}``; a number or
                 a decimal string, 0..100000, rounded half-up to 6 decimals

  Invalid input raises :class:`ReportError` (a ``ValueError``) whose ``code``
  is one of ``invalid_request``, ``invalid_providers``, ``invalid_profiles``,
  ``invalid_sample``, ``invalid_rates``, ``invalid_time``.

The result is a JSON-ready dict without raw events, access IDs, endpoints,
credentials, paths, response content or exit IPs::

    {schema, generated_at, window: {days, since, until}, sample, providers,
     comparable,           # true when every cell has N observations
     insufficient_cells,   # number of cells below N
     profiles: [{profile_id, site}],        # site: scheme://host[:port], IP hosts masked
     rows: [cell, ...],                      # profile-major, providers in request order
     totals: [cell without profile_id, ...]} # per provider, pooled over its sampled cells

    cell = {profile_id, provider, accesses, observations, shortfall, insufficient,
            truncated, oldest_at, newest_at,
            checks, passed, unknown, success_rate,          # as personal_history: site failures count
            errors: {proxy, site, network, other},           # every non-passed observation, once
            latency_ms: {samples, median, p95},              # passed checks with timings, nearest-rank p95
            traffic_bytes, rate_usd_per_gb, cost_usd, cost_per_success_usd}

Costs are ``traffic_bytes * rate / 1e9`` and that divided by ``passed``, both
rounded half-up to 10 decimals; they are ``None`` without a rate, recorded
bytes or (per success) a success.

The optional top-level ``reliability`` block (``provider-reliability/1``, see
:func:`reliability`) adds a 95% Wilson interval for ``success_rate`` on the
same ``passed / checks`` denominator, cautions and per-profile pairwise
comparisons. It refers to ``rows``, ``totals``, ``providers`` and ``profiles``
by index only and never names a winner. Older ``provider-report/1`` readers
ignore it.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from contextlib import ExitStack
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import heapq
import ipaddress
import math
import re
import time

from . import personal_history as history


SCHEMA = 'provider-report/1'
MIN_PROVIDERS, MAX_PROVIDERS = 2, 5
MAX_PROFILES = 10
MAX_SAMPLE = 500
MAX_RATE = Decimal(100000)
RATE_STEP = Decimal('0.000001')
COST_STEP = Decimal('0.0000000001')
NETWORK_FAILURES = frozenset({'timeout', 'dns_error', 'network_down'})
_CONCLUSIVE = history.PROXY_FAILURES | history.SITE_FAILURES | {'passed'}
_PROFILE = re.compile('[a-f0-9]{24}')
_RATE_TEXT = re.compile(r'[0-9]{1,6}(?:\.[0-9]{1,12})?')
_ADDRESS_LIKE = re.compile(r'[0-9a-fA-F:.]*[:.][0-9a-fA-F:.]*')

RELIABILITY_SCHEMA = 'provider-reliability/1'
WILSON_Z = 1.959963984540054        # two-sided 95%
INTERVAL_STEP = 10_000              # four decimals, rounded outward
MIN_CHECKS = 30                     # fewer conclusive checks: "few_checks"
UNKNOWN_SHARE = 0.2                 # unknown / observations above this: "many_unknown"
UNKNOWN_GAP = 0.2                   # larger difference between two cells: not comparable
DOMINANT_SHARE = 0.5                # one login supplies more than this share: "dominant_access"
SHORT_SPAN_SECONDS = 3600           # whole sample inside one hour: "short_span"


class ReportError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _has_address(label):
    for token in _ADDRESS_LIKE.findall(label):
        for candidate in (token, token.strip('.:')):
            try:
                ipaddress.ip_address(candidate)
                return True
            except ValueError:
                pass
    return False


def _provider_label(value):
    if not isinstance(value, str):
        raise ReportError('invalid_providers')
    label = value.strip()
    if (not 1 <= len(label) <= 80 or '://' in label or re.search(r'[@\x00-\x1f\x7f\ud800-\udfff]|:\d+:[^:]+:', label)
            or _has_address(label)):
        raise ReportError('invalid_providers')
    return label


def _rate(value):
    if type(value) in (int, float):
        if not 0 <= value <= MAX_RATE:
            raise ReportError('invalid_rates')
        text = repr(value)
    elif isinstance(value, str) and _RATE_TEXT.fullmatch(value.strip()):
        text = value.strip()
    else:
        raise ReportError('invalid_rates')
    try:
        exact = Decimal(text)
    except InvalidOperation:
        raise ReportError('invalid_rates') from None
    if not 0 <= exact <= MAX_RATE:
        raise ReportError('invalid_rates')
    rate = exact.quantize(RATE_STEP, rounding=ROUND_HALF_UP)
    # A positive rate must not silently turn into free traffic.
    if exact and not rate:
        raise ReportError('invalid_rates')
    return rate


def parse_request(request):
    """Validate and normalise a request. Returns (providers, profiles, sample, rates)."""
    if not isinstance(request, Mapping) or not {'providers', 'profiles', 'sample'} <= set(request) \
            or not set(request) <= {'providers', 'profiles', 'sample', 'rates', 'matched'} \
            or type(request.get('matched', False)) is not bool:
        raise ReportError('invalid_request')
    providers, profiles = request['providers'], request['profiles']
    if not isinstance(providers, list) or not MIN_PROVIDERS <= len(providers) <= MAX_PROVIDERS:
        raise ReportError('invalid_providers')
    providers = [_provider_label(item) for item in providers]
    if len(set(providers)) != len(providers):
        raise ReportError('invalid_providers')
    if (not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES
            or not all(isinstance(item, str) and _PROFILE.fullmatch(item) for item in profiles)
            or len(set(profiles)) != len(profiles)):
        raise ReportError('invalid_profiles')
    sample = request['sample']
    if type(sample) is not int or not 1 <= sample <= MAX_SAMPLE:
        raise ReportError('invalid_sample')
    raw = request.get('rates')
    raw = {} if raw is None else raw
    if not isinstance(raw, Mapping) or len(raw) > MAX_PROVIDERS:
        raise ReportError('invalid_rates')
    rates = {}
    for name, value in raw.items():
        if not isinstance(name, str) or name.strip() not in providers or name.strip() in rates:
            raise ReportError('invalid_rates')
        rates[name.strip()] = _rate(value)
    return providers, profiles, sample, rates


def _site(origin):
    """scheme://host[:port] with literal IP hosts reduced to their leading part."""
    scheme, _, rest = origin.partition('://')
    if rest.startswith('['):
        host, _, port = rest[1:].partition(']')
    else:
        host, _, port = rest.partition(':')
        port = ':' + port if port else ''
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return origin
    if address.version == 4:
        host = '.'.join(host.split('.')[:2] + ['x', 'x'])
    else:
        host = '[' + address.exploded.split(':')[0] + ':x]'
    return f'{scheme}://{host}{port}'


def _percentile(values, share):
    # Nearest rank: always an observed latency, never an interpolated one.
    return round(values[max(0, math.ceil(share * len(values)) - 1)], 2)


def _median(values):
    middle = len(values) // 2
    if len(values) % 2:
        return round(values[middle], 2)
    return round((values[middle - 1] + values[middle]) / 2, 2)


def _cost(traffic, rate, divisor):
    if rate is None or not traffic or not divisor:
        return None
    return float((Decimal(traffic) * rate / Decimal(10**9) / divisor).quantize(COST_STEP, rounding=ROUND_HALF_UP))


def _cell(picked, sample, rate):
    """picked: newest-first [(event, access, truncated)]."""
    totals = history._Totals()
    errors = dict(proxy=0, site=0, network=0, other=0)
    latencies = []
    for event, _, _ in picked:
        totals.add(event, site=True)
        if event.status == 'passed':
            if event.latency is not None:
                latencies.append(event.latency)
        elif event.status in history.PROXY_FAILURES:
            errors['proxy'] += 1
        elif event.status in history.SITE_FAILURES:
            errors['site'] += 1
        elif event.status in NETWORK_FAILURES:
            errors['network'] += 1
        else:
            errors['other'] += 1
    latencies.sort()
    public = totals.public()
    del public['avg_latency_ms']
    count = len(picked)
    return dict(accesses=len({access for _, access, _ in picked}), observations=count,
                shortfall=max(0, sample - count), insufficient=count < sample,
                truncated=any(cut for _, _, cut in picked),
                oldest_at=min((event.at for event, _, _ in picked), default=None),
                newest_at=max((event.at for event, _, _ in picked), default=None),
                **public, errors=errors,
                latency_ms=dict(samples=len(latencies),
                                median=_median(latencies) if latencies else None,
                                p95=_percentile(latencies, .95) if latencies else None),
                rate_usd_per_gb=float(rate) if rate is not None else None,
                cost_usd=_cost(totals.traffic, rate, 1),
                cost_per_success_usd=_cost(totals.traffic, rate, totals.passed))


def wilson(passed, checks):
    """95% Wilson score interval for passed/checks, rounded outward to 4 decimals.

    Returns ``None`` without conclusive checks. Assumes independent checks;
    callers flag the situations where that assumption is doubtful.
    """
    if not checks:
        return None
    z2 = WILSON_Z * WILSON_Z
    share = passed / checks
    scale = 1 + z2 / checks
    centre = (share + z2 / (2 * checks)) / scale
    half = WILSON_Z / scale * math.sqrt(share * (1 - share) / checks + z2 / (4 * checks * checks))
    low = 0.0 if passed == 0 else max(0.0, math.floor((centre - half) * INTERVAL_STEP) / INTERVAL_STEP)
    high = 1.0 if passed == checks else min(1.0, math.ceil((centre + half) * INTERVAL_STEP) / INTERVAL_STEP)
    return dict(low=low, high=high)


def _largest_share(picked):
    """Share of the sample supplied by the most active login (store and access kept apart)."""
    if not picked:
        return 0.0
    return max(Counter(access for _, access, _ in picked).values()) / len(picked)


def _assess(cell, largest):
    """Interval and cautions for one cell. Only counters and ratios, never labels."""
    checks, count = cell['checks'], cell['observations']
    warnings = []
    if not checks:
        warnings.append('no_checks')
    elif checks < MIN_CHECKS:
        warnings.append('few_checks')
    if count and cell['unknown'] / count > UNKNOWN_SHARE:
        warnings.append('many_unknown')
    if checks:
        if cell['accesses'] == 1:
            warnings.append('single_access')
        elif largest > DOMINANT_SHARE:
            warnings.append('dominant_access')
        if count > 1 and cell['newest_at'] - cell['oldest_at'] < SHORT_SPAN_SECONDS:
            warnings.append('short_span')
    return dict(checks=checks, passed=cell['passed'], interval=wilson(cell['passed'], checks), warnings=warnings)


def _pair(profile, a, b, left, right, cells):
    first, second = cells[left], cells[right]
    result = dict(profile=profile, a=a, b=b, status='no_data', higher=None, reasons=[],
                  cautions=sorted(set(first['warnings']) | set(second['warnings'])))
    if first['interval'] is None or second['interval'] is None:
        result['reasons'].append('no_checks')
        return result
    one, two = first['source'], second['source']
    if one['newest_at'] < two['oldest_at'] or two['newest_at'] < one['oldest_at']:
        result['reasons'].append('periods_disjoint')
    if abs(one['unknown'] / one['observations'] - two['unknown'] / two['observations']) > UNKNOWN_GAP:
        result['reasons'].append('unknown_share_differs')
    if result['reasons']:
        result['status'] = 'not_comparable'
        return result
    x, y = first['interval'], second['interval']
    if x['low'] > y['high']:
        result['higher'] = a
    elif y['low'] > x['high']:
        result['higher'] = b
    else:
        result['status'] = 'overlap'
        return result
    result['status'] = 'tentative' if result['cautions'] else 'separated'
    return result


def reliability(rows, totals, row_shares, total_shares, providers, profiles):
    """``provider-reliability/1`` block for an already built report.

    ``rows``/``totals`` are the report cells, ``*_shares`` the largest
    single-login share of each cell. Comparisons are made only within one
    profile; pooled totals mix different sites and are never compared.
    """
    assessed = []
    for cell, share in zip(rows, row_shares):
        item = _assess(cell, share)
        item['source'] = cell
        assessed.append(item)
    pooled = []
    for provider, (cell, share) in enumerate(zip(totals, total_shares)):
        item = _assess(cell, share)
        cells = rows[provider::len(providers)]
        if sum(1 for row in cells if row['checks']) > 1:
            item['warnings'].append('pooled_profiles')
        pooled.append(item)
    comparisons = []
    width = len(providers)
    for p in range(len(profiles)):
        for a in range(width):
            for b in range(a + 1, width):
                comparisons.append(_pair(p, a, b, p * width + a, p * width + b, assessed))
    for item in assessed:
        del item['source']
    return dict(schema=RELIABILITY_SCHEMA, method='wilson', confidence=0.95, metric='success_rate',
                denominator='checks', independence='assumed_not_verified',
                thresholds=dict(min_checks=MIN_CHECKS, unknown_share=UNKNOWN_SHARE, unknown_gap=UNKNOWN_GAP,
                                dominant_access_share=DOMINANT_SHARE, short_span_seconds=SHORT_SPAN_SECONDS),
                rows=assessed, totals=pooled, comparisons=comparisons)


def _observations(connections, providers, profiles, now):
    """Keep the original tie-breakers without retaining every account's history."""
    since = now - history.WEEK
    wanted_providers, wanted_profiles = set(providers), set(profiles)
    for store, conn in enumerate(connections):
        selected = history._rows(conn, now, providers=providers)
        for key, _, provider, _, _, _, trimmed_at, events in selected:
            if provider not in wanted_providers:
                continue
            for position, event in enumerate(events):
                if event.task in wanted_profiles and since <= event.at <= now:
                    yield provider, (event.at, (store, key), -position, event, trimmed_at is not None)


def _windows(observations, providers, profiles, origins):
    """Intersect complete retained spans before taking any newest-N sample."""
    bounds = {}
    conclusive, excluded = Counter(), Counter()
    for provider, (_, _, _, event, _) in observations:
        key = event.task, provider
        if origins.setdefault(event.task, event.origin) != event.origin:
            origins[event.task] = None
        if event.status not in _CONCLUSIVE:
            excluded[key] += 1
            continue
        conclusive[key] += 1
        first, last = bounds.get(key, (event.at, event.at))
        bounds[key] = min(first, event.at), max(last, event.at)

    windows = {}
    for profile in profiles:
        keys = [(profile, provider) for provider in providers]
        start = end = reason = None
        if profile in origins and origins[profile] is None:
            reason = 'profile_conflict'
        elif any(key not in bounds for key in keys):
            reason = 'no_checks'
        else:
            start = max(bounds[key][0] for key in keys)
            end = min(bounds[key][1] for key in keys)
            if start > end:
                reason, start, end = 'periods_disjoint', None, None
        windows[profile] = dict(since=start, until=end, reason=reason,
                                conclusive=[conclusive[key] for key in keys],
                                excluded_unknown=[excluded[key] for key in keys], available=[0] * len(keys))
    return windows


def _sample(stores, providers, profiles, sample, now, matched):
    found, origins, windows = {}, {}, {}
    if matched:
        windows = _windows(_observations(stores, providers, profiles, now), providers, profiles, origins)
        if all(window['reason'] for window in windows.values()):
            return found, origins, windows
    for provider, item in _observations(stores, providers, profiles, now):
        event = item[3]
        if windows:
            window = windows[event.task]
            if (window['reason'] or event.status not in _CONCLUSIVE
                    or not window['since'] <= event.at <= window['until']):
                continue
            window['available'][providers.index(provider)] += 1
        else:
            origins.setdefault(event.task, event.origin)
        # Bound resident history by the report dimensions, even if an
        # operator has thousands of accounts for the same provider.
        bucket = found.setdefault((event.task, provider), [])
        if len(bucket) < sample:
            heapq.heappush(bucket, item)
        elif item > bucket[0]:
            heapq.heapreplace(bucket, item)
    return found, origins, windows


def build(connections, request, now=None):
    """One table of the newest N saved observations per provider and profile."""
    providers, profiles, sample, rates = parse_request(request)
    now = time.time() if now is None else now
    if not history._number(now):
        raise ReportError('invalid_time')
    since = now - history.WEEK
    if isinstance(connections, Mapping):
        connections = connections.values()
    stores = tuple(dict.fromkeys(connections))
    matched = request.get('matched', False)
    with ExitStack() as snapshots:
        if matched:
            # Both passes must see the same history in each open store.
            # Never close a read or write transaction owned by the caller.
            for conn in stores:
                if not conn.in_transaction:
                    conn.execute('BEGIN')
                    snapshots.callback(conn.execute, 'ROLLBACK')
        found, origins, windows = _sample(stores, providers, profiles, sample, now, matched)
    rows, row_shares, pooled = [], [], {provider: [] for provider in providers}
    profile_rows = []
    for profile in profiles:
        info = dict(profile_id=profile, site=_site(origins[profile]) if origins.get(profile) else None)
        profile_rows.append(info)
        actual = sample
        if windows:
            window = windows[profile]
            actual = min(sample, *window['available'])
            if not window['reason'] and actual < sample:
                window['reason'] = 'insufficient_sample' if actual else 'empty_overlap'
            info['matching'] = dict(window, actual=actual,
                                    state='full' if actual == sample else 'short' if actual else 'unavailable')
        for provider in providers:
            events = found.get((profile, provider), [])
            # Newest first; equal timestamps resolve by store and access, not by read order.
            picked = [(event, access, truncated)
                      for _, access, _, event, truncated in sorted(events, reverse=True)[:actual]]
            pooled[provider].extend(picked)
            rows.append(dict(profile_id=profile, provider=provider, **_cell(picked, sample, rates.get(provider))))
            row_shares.append(_largest_share(picked))
    totals = []
    for provider in providers:
        cell = _cell(pooled[provider], sample * len(profiles), rates.get(provider))
        cell['insufficient'] = any(row['insufficient'] for row in rows if row['provider'] == provider)
        totals.append(dict(provider=provider, **cell))
    total_shares = [_largest_share(pooled[provider]) for provider in providers]
    short = sum(row['insufficient'] for row in rows)
    return dict(schema=SCHEMA, generated_at=now, window=dict(days=history.WEEK // history.DAY, since=since, until=now),
                sample=sample, providers=providers, comparable=not short, insufficient_cells=short,
                profiles=profile_rows,
                rows=rows, totals=totals,
                reliability=reliability(rows, totals, row_shares, total_shares, providers, profiles))
