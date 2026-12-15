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
"""
from __future__ import annotations

from collections.abc import Mapping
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
_PROFILE = re.compile('[a-f0-9]{24}')
_RATE_TEXT = re.compile(r'[0-9]{1,6}(?:\.[0-9]{1,12})?')
_ADDRESS_LIKE = re.compile(r'[0-9a-fA-F:.]*[:.][0-9a-fA-F:.]*')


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
            or not set(request) <= {'providers', 'profiles', 'sample', 'rates'}:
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


def build(connections, request, now=None):
    """One table of the newest N saved observations per provider and profile."""
    providers, profiles, sample, rates = parse_request(request)
    now = time.time() if now is None else now
    if not history._number(now):
        raise ReportError('invalid_time')
    since = now - history.WEEK
    wanted_providers, wanted_profiles = set(providers), set(profiles)
    if isinstance(connections, Mapping):
        connections = connections.values()
    found = {}
    origins = {}
    for store, conn in enumerate(dict.fromkeys(connections)):
        selected = history._rows(conn, now, providers=providers)
        for key, _, provider, _, _, _, trimmed_at, events in selected:
            if provider not in wanted_providers:
                continue
            for position, event in enumerate(events):
                if event.task not in wanted_profiles or event.at < since:
                    continue
                origins.setdefault(event.task, event.origin)
                # Bound resident history by the report dimensions, even if an
                # operator has thousands of accounts for the same provider.
                bucket = found.setdefault((event.task, provider), [])
                item = (event.at, (store, key), -position, event, trimmed_at is not None)
                if len(bucket) < sample:
                    heapq.heappush(bucket, item)
                elif item > bucket[0]:
                    heapq.heapreplace(bucket, item)
    rows, pooled = [], {provider: [] for provider in providers}
    for profile in profiles:
        for provider in providers:
            events = found.get((profile, provider), [])
            # Newest first; equal timestamps resolve by store and access, not by read order.
            picked = [(event, access, truncated)
                      for _, access, _, event, truncated in sorted(events, reverse=True)]
            pooled[provider].extend(picked)
            rows.append(dict(profile_id=profile, provider=provider, **_cell(picked, sample, rates.get(provider))))
    totals = []
    for provider in providers:
        cell = _cell(pooled[provider], sample * len(profiles), rates.get(provider))
        cell['insufficient'] = any(row['insufficient'] for row in rows if row['provider'] == provider)
        totals.append(dict(provider=provider, **cell))
    short = sum(row['insufficient'] for row in rows)
    return dict(schema=SCHEMA, generated_at=now, window=dict(days=history.WEEK // history.DAY, since=since, until=now),
                sample=sample, providers=providers, comparable=not short, insufficient_cells=short,
                profiles=[dict(profile_id=profile, site=_site(origins[profile]) if profile in origins else None)
                          for profile in profiles],
                rows=rows, totals=totals)
