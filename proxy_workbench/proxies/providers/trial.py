"""Controlled comparative sampling across saved personal proxy accounts."""
from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import heapq
import hmac
import json
import math
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlsplit
import weakref

from ..own import desk as personal, history as personal_history, profiles as personal_profiles, trial_exit_quality
from . import budget as provider_budget, report as provider_report
from ..checks import engine


SCHEMA = 'provider-trial/1'
RESULT_SCHEMA = 'provider-trial-result/1'
EXPORT_SCHEMA = 'provider-trial-export/1'
EXPORT_FILENAME = 'provider-trial-anonymized.json'
TIMED_EXPORT_SCHEMA = 'provider-trial-export/2'
TIMED_EXPORT_FILENAME = 'provider-trial-timed.json'
COST_BASIS = 'response_bodies_only'
DIVERSITY_FIELDS = ('observations', 'unique_exits', 'repeated_assignments')
QUALITY_FIELDS = trial_exit_quality.FIELDS
STORAGES = ('session', 'file')
MIN_PROVIDERS = 2
MAX_PROVIDERS = 5
MAX_SAMPLE = 40
MAX_TOTAL_REQUESTS = 200
MAX_CHECK_BYTES = 262144
MAX_TOTAL_BYTES = MAX_TOTAL_REQUESTS * MAX_CHECK_BYTES
PREVIEW_SECONDS = personal.PREVIEW_SECONDS
UNUSABLE = frozenset({'expired', 'delete_pending', 'unavailable'})
AUTH_LOST = frozenset({'auth_failed', 'auth_required'})
_FINISHED_STATES = frozenset({'completed', 'partial', 'stopped', 'failed'})
_ERROR_KEYS = ('proxy', 'site', 'network', 'other')
_RELIABILITY_WARNINGS = frozenset({
    'no_checks', 'few_checks', 'many_unknown', 'single_access',
    'dominant_access', 'short_span', 'pooled_profiles',
})
_PAIR_STATUSES = frozenset({'no_data', 'not_comparable', 'overlap', 'tentative', 'separated'})
_PAIR_REASONS = frozenset({'no_checks', 'periods_disjoint', 'unknown_share_differs'})
_PROFILE_RE = re.compile('[a-f0-9]{24}')
_SKIP_KEYS = ('unusable', 'quarantined', 'busy', 'cooldown', 'budget', 'denied')


def _fingerprint(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode('utf-8')).digest()


def _validate_provider_label(value):
    try:
        label = provider_report._provider_label(value)
    except provider_report.ReportError:
        raise personal.PersonalError('invalid_providers') from None
    key = personal._provider_name(label).casefold()
    if not label.isprintable() or key in ('__proto__', 'constructor', 'prototype'):
        raise personal.PersonalError('invalid_providers')
    return label


def _validate_storage(desk, storage):
    if storage not in STORAGES:
        raise personal.PersonalError('select_storage')
    if storage == 'file' and desk._file is None:
        raise personal.PersonalError('vault_locked')


def _file_ref(desk):
    vault = getattr(desk, '_file', None)
    if vault is None:
        return None
    try:
        return weakref.ref(vault)
    except TypeError:
        return None


def _parse_rates(raw, providers):
    if raw is None:
        return {}
    if type(raw) is not dict or len(raw) > MAX_PROVIDERS:
        raise personal.PersonalError('invalid_rates')
    allowed = set(providers)
    rates = {}
    for name, value in raw.items():
        if type(name) is not str:
            raise personal.PersonalError('invalid_rates')
        label = name.strip()
        if label not in allowed or label in rates:
            raise personal.PersonalError('invalid_rates')
        try:
            rates[label] = provider_report._rate(value)
        except provider_report.ReportError:
            raise personal.PersonalError('invalid_rates') from None
    return rates


def _finite_nonneg(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return float(value)
    return None


def _is_incomplete(state, results, progress):
    return (
        state != 'completed'
        or not results.get('comparable')
        or progress['checked'] < progress['total']
        or progress['skipped'] > 0
        or any(row.get('insufficient') or row.get('truncated') for row in results['rows'])
    )


def _copy_quality(row):
    return {section: {key: row['exit_quality'][section][key] for key in fields}
            for section, fields in QUALITY_FIELDS.items()}


def _cost_row(row, rate):
    copied = dict(row)
    copied['errors'] = dict(row['errors'])
    copied['latency_ms'] = dict(row['latency_ms'])
    if 'exit_diversity' in row:
        copied['exit_diversity'] = dict(row['exit_diversity'])
    if 'exit_quality' in row:
        copied['exit_quality'] = _copy_quality(row)
    copied['rate_usd_per_gb'] = float(rate) if rate is not None else None
    copied['cost_usd'] = provider_report._cost(row['traffic_bytes'], rate, 1)
    copied['cost_per_success_usd'] = provider_report._cost(row['traffic_bytes'], rate, row['passed'])
    return copied


def _anonymized_reliability(rel, aliases):
    if not isinstance(rel, dict):
        return None
    rows = []
    for idx, item in enumerate(rel.get('rows') or ()):
        if idx >= len(aliases) or not isinstance(item, dict):
            continue
        iv = item.get('interval')
        interval = (
            dict(low=_finite_nonneg(iv.get('low')), high=_finite_nonneg(iv.get('high')))
            if isinstance(iv, dict) else None
        )
        rows.append(dict(
            alias=aliases[idx],
            order=idx + 1,
            checks=int(item.get('checks', 0)),
            passed=int(item.get('passed', 0)),
            interval=interval,
            warnings=[w for w in (item.get('warnings') or ()) if w in _RELIABILITY_WARNINGS],
        ))
    comparisons = []
    for pair in rel.get('comparisons') or ():
        if not isinstance(pair, dict):
            continue
        a = pair.get('a')
        b = pair.get('b')
        if type(a) is not int or type(b) is not int or not (0 <= a < len(aliases) and 0 <= b < len(aliases)):
            continue
        higher = pair.get('higher')
        higher_alias = aliases[higher] if type(higher) is int and 0 <= higher < len(aliases) else None
        status = pair.get('status') if pair.get('status') in _PAIR_STATUSES else 'no_data'
        reasons = [r for r in (pair.get('reasons') or ()) if r in _PAIR_REASONS]
        cautions = [c for c in (pair.get('cautions') or ()) if c in _RELIABILITY_WARNINGS]
        comparisons.append(dict(
            a=aliases[a],
            b=aliases[b],
            status=status,
            higher=higher_alias,
            reasons=reasons,
            cautions=cautions,
        ))
    return dict(
        schema=provider_report.RELIABILITY_SCHEMA,
        method='wilson',
        confidence=0.95,
        metric='success_rate',
        denominator='checks',
        independence='assumed_not_verified',
        rows=rows,
        comparisons=comparisons,
    )


def _export_period(started_at, finished_at):
    """Use frozen wall-clock endpoints at millisecond resolution, never the download time."""
    def stamp(ms):
        seconds, fraction = divmod(ms, 1000)
        return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S') + f'.{fraction:03d}Z'

    try:
        start, end = (math.floor(t * 1000) for t in (started_at, finished_at))
        if not 0 <= start < end:
            raise ValueError
        return dict(start=stamp(start), end=stamp(end)), end - start
    except (ValueError, OverflowError, TypeError, OSError):
        raise personal.PersonalError('unavailable') from None


def _anonymized_export(state, results, progress, rates):
    aliases = [f'provider-{i + 1}' for i in range(len(results['rows']))]
    incomplete = _is_incomplete(state, results, progress)
    exported_rows = []
    for idx, row in enumerate(results['rows']):
        rate = rates.get(row['provider'])
        errors = {k: int((row.get('errors') or {}).get(k, 0)) for k in _ERROR_KEYS}
        lat = row.get('latency_ms') or {}
        latency_ms = dict(
            samples=int(lat.get('samples', 0)),
            median=_finite_nonneg(lat.get('median')),
            p95=_finite_nonneg(lat.get('p95')),
        )
        traffic_bytes = int(row['traffic_bytes'])
        passed = int(row['passed'])
        exported_rows.append(dict(
            alias=aliases[idx],
            order=idx + 1,
            accesses=int(row['accesses']),
            observations=int(row['observations']),
            shortfall=int(row['shortfall']),
            insufficient=bool(row['insufficient']),
            truncated=bool(row['truncated']),
            checks=int(row['checks']),
            passed=passed,
            unknown=int(row['unknown']),
            success_rate=_finite_nonneg(row.get('success_rate')),
            errors=errors,
            latency_ms=latency_ms,
            traffic_bytes=traffic_bytes,
            rate_usd_per_gb=float(rate) if rate is not None else None,
            cost_usd=provider_report._cost(traffic_bytes, rate, 1),
            cost_per_success_usd=provider_report._cost(traffic_bytes, rate, passed),
        ))
        if 'exit_diversity' in row:
            exported_rows[-1]['exit_diversity'] = {k: int(row['exit_diversity'][k]) for k in DIVERSITY_FIELDS}
        if 'exit_quality' in row:
            exported_rows[-1]['exit_quality'] = _copy_quality(row)
    return dict(
        schema=EXPORT_SCHEMA,
        state=state,
        sample=int(results['sample']),
        provider_count=len(aliases),
        comparable=bool(results['comparable']),
        incomplete=bool(incomplete),
        insufficient_cells=int(results['insufficient_cells']),
        cost_basis=COST_BASIS,
        has_rates=bool(rates),
        progress=dict(
            checked=int(progress['checked']),
            total=int(progress['total']),
            skipped=int(progress['skipped']),
        ),
        providers=exported_rows,
        reliability=_anonymized_reliability(results.get('reliability'), aliases),
    )


def _load_denylist(data_dir):
    rules = engine.load_local_denylist(data_dir)
    if rules.error:
        raise personal.PersonalError('unavailable')
    return rules


def _load_https_profile(desk, storage, profile_id, *, entries=None):
    if not isinstance(profile_id, str) or not _PROFILE_RE.fullmatch(profile_id):
        raise personal.PersonalError('invalid_selection')
    if entries is None:
        entries = personal_profiles.entries({storage: desk._db.get(storage)})
    profile = next((p for p in entries if p['storage'] == storage and p['id'] == profile_id), None)
    if profile is None:
        raise personal.PersonalError('invalid_selection')
    spec = dict(profile['spec'])
    try:
        task, config, interval_min = personal_profiles.validate(spec)
    except (ValueError, KeyError, TypeError):
        raise personal.PersonalError('invalid_target') from None
    parsed = urlsplit(spec['target'])
    # Trial previews reserve exactly one request per access.
    if task != profile_id or parsed.scheme != 'https' or parsed.query or 'reference_pair' in spec:
        raise personal.PersonalError('invalid_target')
    return spec, config, interval_min


def _trial_profiles(desk, storage, ids):
    entries = personal_profiles.entries({storage: desk._db.get(storage)})
    return {pid: _load_https_profile(desk, storage, pid, entries=entries) for pid in ids}


def _provider_budgets_remaining(desk, storage, provider_keys):
    conn = desk._db.get(storage)
    digests = {pkey: personal._limit_digest(pkey) for pkey in provider_keys}
    rows = provider_budget._read_many(conn, digests.values())
    listener = desk.listener
    listener_active = (
        listener is not None
        and listener.storage == storage
        and listener.provider_budget is not None
    )
    remaining = {}
    for pkey, digest in digests.items():
        row = rows.get(digest)
        if row is None or row['limit_bytes'] is None:
            remaining[pkey] = None
            continue
        if listener_active and listener.slots.key == pkey:
            snap = listener.provider_budget.snapshot()
        else:
            snap = provider_budget._budget(row).snapshot()
        remaining[pkey] = 0 if snap['exhausted'] else int(snap['remaining_bytes'])
    return remaining


def _history_for_trial(conn, now, *, access_ids=None, providers=None, profile_id=None):
    """Build trial-needed history state using personal_history._rows validation."""
    week_ago = now - personal_history.WEEK
    wanted = profile_id if isinstance(profile_id, tuple) else (profile_id,)
    result = {}
    for key, _, _, _, _, streak, trimmed_at, events in personal_history._rows(
        conn, now, access_ids=access_ids, providers=providers,
    ):
        profile_at = {}
        for event in events:
            streak = personal_history._advance(event.status, streak)
            if profile_id and event.task in wanted and event.at >= week_ago:
                profile_at[event.task] = event.at
        result[key] = dict(
            quarantined=streak >= 3,
            trimmed_at=trimmed_at,
            sites=tuple(dict(profile_id=pid, checked_at=stamp) for pid, stamp in profile_at.items()),
        )
    return result


def _storage_items(desk, storage, *, providers=None, access_ids=None, profile_id=None):
    """Fetch and validate trial items from one storage without scanning unrelated stores."""
    conn = desk._db.get(storage)
    if conn is None:
        return []
    if providers is not None and not providers:
        return []
    if access_ids is not None and not access_ids:
        return []
    tables = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name IN ('private_traffic', 'private_holds')"
        )
    }
    cols = "p.*, a.mode, a.endpoint_id, a.access_revision, e.canonical AS proxy"
    joins = ""
    if 'private_traffic' in tables:
        cols += ", t.bytes AS _traffic_bytes"
        joins += " LEFT JOIN private_traffic t ON t.id=p.id"
    else:
        cols += ", 0 AS _traffic_bytes"
    if 'private_holds' in tables:
        cols += ", hl.ceiling AS _hold_ceiling"
        joins += " LEFT JOIN private_holds hl ON hl.id=p.id"
    else:
        cols += ", NULL AS _hold_ceiling"
    sql = f"SELECT {cols} FROM personal p JOIN accesses a ON a.id=p.id JOIN endpoints e ON e.id=a.endpoint_id{joins}"
    clauses = []
    params = []
    if providers is not None:
        labels = tuple(providers)
        marks = ','.join('?' for _ in labels)
        clauses.append(
            f"typeof(p.provider)='text' AND length(p.provider)<=80 AND trim(p.provider, ?) IN ({marks})"
        )
        params.append(personal_history._PROVIDER_SPACES)
        params.extend(labels)
    if access_ids is not None:
        ids = tuple(access_ids)
        marks = ','.join('?' for _ in ids)
        clauses.append(f"p.id IN ({marks})")
        params.extend(ids)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY a.created_at, a.rowid"
    rows = conn.execute(sql, params).fetchall()
    if not rows:
        return []
    history = _history_for_trial(
        conn, time.time(), access_ids=access_ids, providers=providers, profile_id=profile_id,
    )
    items = []
    for row in rows:
        result = personal._public(row, storage)
        result['history'] = history.get(row['id'])
        used = row['_traffic_bytes'] or 0
        if desk.listener and desk.listener.access_id == row['id']:
            used += max(0, desk.listener.total_bytes() - desk.listener.accounted_bytes)
        elif row['_hold_ceiling'] is not None:
            result['reserved_bytes'] = row['_hold_ceiling']
        charged = max(used, result.get('reserved_bytes', 0))
        result.update(traffic_bytes=used, over_limit=bool(row['limit_mb'] and charged >= row['limit_mb'] * 1_000_000))
        items.append(result)
    return items


def _copy_reliability_item(item):
    iv = item.get('interval')
    return dict(
        checks=item['checks'],
        passed=item['passed'],
        interval=dict(iv) if iv is not None else None,
        warnings=list(item['warnings']),
    )


def _copy_results(results):
    """Return an isolated copy of frozen trial results without recursive deepcopy."""
    if results is None:
        return None
    rows = []
    for row in results['rows']:
        copied = dict(row)
        copied['errors'] = dict(row['errors'])
        copied['latency_ms'] = dict(row['latency_ms'])
        if 'exit_diversity' in row:
            copied['exit_diversity'] = dict(row['exit_diversity'])
        if 'exit_quality' in row:
            copied['exit_quality'] = _copy_quality(row)
        rows.append(copied)
    rel = results.get('reliability')
    if rel is not None:
        rel = dict(
            schema=rel['schema'],
            method=rel['method'],
            confidence=rel['confidence'],
            metric=rel['metric'],
            denominator=rel['denominator'],
            independence=rel['independence'],
            thresholds=dict(rel['thresholds']),
            rows=[_copy_reliability_item(item) for item in rel['rows']],
            totals=[_copy_reliability_item(item) for item in rel['totals']],
            comparisons=[
                dict(
                    profile=pair['profile'],
                    a=pair['a'],
                    b=pair['b'],
                    status=pair['status'],
                    higher=pair['higher'],
                    reasons=list(pair['reasons']),
                    cautions=list(pair['cautions']),
                )
                for pair in rel['comparisons']
            ],
        )
    return dict(
        schema=results['schema'],
        profile_id=results['profile_id'],
        storage=results['storage'],
        sample=results['sample'],
        providers=list(results['providers']),
        comparable=results['comparable'],
        insufficient_cells=results['insufficient_cells'],
        rows=rows,
        reliability=rel,
    )


def _item_skip_reason(desk, item, profile_id, interval_min, rules, now, stages=1):
    if (item['status'] in UNUSABLE or item['status'] in AUTH_LOST
            or (item['expires'] and date.fromisoformat(item['expires']) < date.today())):
        return 'unusable'
    if desk.listener is not None and personal.in_use(desk.listener, item['id']):
        return 'busy'
    if rules.match(item['proxy']):
        return 'denied'
    if (item.get('history') or {}).get('quarantined'):
        return 'quarantined'
    checked = item.get('checked_at')
    if checked is not None and checked > now:
        return 'cooldown'
    if interval_min > 0 and not list(personal_profiles.eligible([item], profile_id, interval_min, False, now)):
        return 'cooldown'
    charged = max(item['traffic_bytes'], item.get('reserved_bytes', 0))
    if item.get('over_limit') or (item['limit_mb'] > 0
                                  and charged + stages * MAX_CHECK_BYTES > item['limit_mb'] * 1_000_000):
        return 'budget'
    return None


def _sort_key(item, profile_id):
    sites = (item.get('history') or {}).get('sites', ())
    wanted = profile_id if isinstance(profile_id, tuple) else (profile_id,)
    profile_at = max((s['checked_at'] for s in sites if s['profile_id'] in wanted), default=0)
    return (profile_at, item.get('checked_at') or 0, item['id'])


def _safe_progress(progress):
    if not isinstance(progress, dict):
        return dict(checked=0, total=0, skipped=0, error=None)
    result = dict(
        checked=int(progress.get('checked', 0)),
        total=int(progress.get('total', 0)),
        skipped=int(progress.get('skipped', 0)),
        error=progress.get('error') if isinstance(progress.get('error'), str) else None,
    )
    for key in ('gateway_wait_skipped', 'expired_skipped'):
        if type(progress.get(key)) is int and progress[key] > 0:
            result[key] = progress[key]
    if type(progress.get('retry_at')) in (int, float):
        result['retry_at'] = progress['retry_at']
    return result


def _safe_outcomes(outcomes):
    if not isinstance(outcomes, dict):
        return {}
    return {k: int(v) for k, v in outcomes.items() if isinstance(k, str) and type(v) is int and v > 0}


def _limits_info():
    return dict(
        min_providers=MIN_PROVIDERS,
        max_providers=MAX_PROVIDERS,
        max_sample_per_provider=MAX_SAMPLE,
        max_total_requests=MAX_TOTAL_REQUESTS,
        max_bytes_per_request=MAX_CHECK_BYTES,
        max_total_bytes=MAX_TOTAL_BYTES,
        global_concurrency=personal.CHECK_WORKERS,
        rate_limit_per_sec=personal.CHECK_RATE,
        preview_seconds=PREVIEW_SECONDS,
    )


def _empty_skipped():
    return {key: 0 for key in _SKIP_KEYS}


def _estimates(sample, providers_count, max_bytes):
    per_provider_bytes = sample * MAX_CHECK_BYTES
    return dict(
        requests_per_provider=sample,
        total_requests=sample * providers_count,
        max_bytes_per_request=MAX_CHECK_BYTES,
        max_bytes_per_provider=per_provider_bytes,
        max_total_bytes=providers_count * per_provider_bytes,
        applied_max_bytes=max_bytes,
        global_concurrency=personal.CHECK_WORKERS,
        rate_limit_per_sec=personal.CHECK_RATE,
    )


def _exit_counts(picked, tags, quality):
    """Treat each fixed-sample access as one sessionless exit-audit observation."""
    from . import exit_audit
    observed = []
    for index, (event, (_, access_id), _) in enumerate(picked):
        if (event.status == 'passed' and event.family and event.origin.startswith('https://')
                and access_id in tags):
            observed.append((event.at, index, None, tags[access_id], f'ipv{event.family}', None))
    repetition, _ = exit_audit._repetition([(None, observed)], observed, None, None)
    counts = dict(exit_diversity=dict(observations=repetition['assignments'],
                                      unique_exits=repetition['unique_exits'],
                                      repeated_assignments=repetition['repeated_assignments']))
    if quality is not None:
        counts['exit_quality'] = quality.summarize(row[3] for row in observed)
    return counts


def _series_summary(plan):
    series = plan['series']
    profiles = list(series['profiles'])
    estimates = _estimates(plan['sample'] * len(profiles), len(plan['providers']), plan['max_bytes'])
    return dict(stage=plan['stage'], profile_ids=profiles, estimates=estimates, sample_digest=series['sample_digest'])


def _series_metrics(groups, planned):
    """Pool timed successes, never percentiles or averages of different denominators."""
    observed = sum(row['observations'] for row in groups)
    checks = sum(row['checks'] for row in groups)
    passed = sum(row['passed'] for row in groups)
    times = sorted(ms for row in groups for ms in row['times'])
    return dict(
        planned=planned, observations=observed, shortfall=planned - observed,
        checks=checks, passed=passed, unknown=observed - checks,
        success_rate=passed / checks if checks else None,
        traffic_bytes=sum(row['traffic_bytes'] for row in groups),
        latency_ms=dict(samples=len(times), median=provider_report._median(times) if times else None,
                        p95=provider_report._percentile(times, .95) if times else None),
    )


def _series_state(run, state):
    plan = run['series_plan']
    if state == 'failed' and plan['stage'] > 1:
        return 'partial'
    if state != 'completed':
        return state
    if run.get('series_blocked'):
        return run['series_blocked']
    if (not run['results'] or run['progress'].get('retry_at') or run['outcomes'].get('blocked')
            or _is_incomplete(state, run['results'], run['progress'])
            or any(row['unknown'] or row['errors']['proxy'] for row in run['results']['rows'])):
        return 'partial'
    return 'awaiting_confirmation' if plan['stage'] < len(plan['series']['profiles']) else 'completed'


def _series_prices(row, parts, rates):
    """Price all recorded bytes once, without rounding each provider's contribution."""
    if 'provider' in row:
        rate = rates.get(parts[0][0])
        row['rate_usd_per_gb'] = float(rate) if rate is not None else None
    weighted = None
    if row['traffic_bytes'] and all(label in rates for label, _ in parts):
        weighted = sum(rates[label] * item['traffic_bytes'] for label, item in parts)

    def cost(divisor):
        # The byte multiplier is already in the weighted sum of decimal rates.
        value = provider_report._cost(1, weighted, divisor)
        if value == 0 and weighted:
            # Even a tiny measured response at a positive rate isn't free.
            return float(weighted / 10**9 / divisor)
        return value

    row.update(cost_usd=cost(1), cost_per_success_usd=cost(row['passed']))


def _series_report(run, state, *, anonymous=False, rates=None):
    """Build fresh aggregates. Keep the original anonymous JSON/1 shape unchanged."""
    plan = run['series_plan']
    series = plan['series']
    profiles = series['profiles']
    providers = plan['providers']
    cells, durations = series['cells'], series['durations']
    sample = plan['sample']
    state = _series_state(run, state)
    detailed = not anonymous or rates is not None
    rows, totals, services = [], [], []
    for i, pid in enumerate(profiles, 1):
        service = f'service-{i}' if anonymous else pid
        group = []
        for j, label in enumerate(providers, 1):
            cell = cells.get((pid, label))
            if cell:
                group.append(cell)
            row = dict(service=service, provider=f'provider-{j}' if anonymous else label,
                       **_series_metrics([cell] if cell else [], sample))
            if detailed and cell and 'exit_diversity' in cell:
                row['exit_diversity'] = {key: cell['exit_diversity'][key] for key in DIVERSITY_FIELDS}
                if 'exit_quality' in cell:
                    row['exit_quality'] = _copy_quality(cell)
            if rates is not None:
                _series_prices(row, [(label, row)], rates)
            rows.append(row)
        service_row = dict(service=service, **_series_metrics(group, sample * len(providers)))
        if detailed:
            service_row['duration_ms'] = durations.get(pid)
        if rates is not None:
            _series_prices(service_row, list(zip(providers, rows[-len(providers):])), rates)
        services.append(service_row)
    for j, label in enumerate(providers, 1):
        group = [cells[pid, label] for pid in profiles if (pid, label) in cells]
        row = dict(provider=f'provider-{j}' if anonymous else label,
                   **_series_metrics(group, sample * len(profiles)))
        if rates is not None:
            _series_prices(row, [(label, row)], rates)
        totals.append(row)
    result = dict(state=state, incomplete=state != 'completed', sample=sample, rows=rows,
                  totals=totals, services=services, insufficient_cells=sum(row['shortfall'] > 0 for row in rows))
    if detailed:
        summary = _series_metrics(cells.values(), sample * len(providers) * len(profiles))
        measured = len(durations) == plan['stage'] and None not in durations.values()
        summary['duration_ms'] = round(sum(durations.values()), 3) if measured else None
        if rates is not None:
            _series_prices(summary, list(zip(providers, totals)), rates)
            result['cost_basis'] = COST_BASIS
        result['summary'] = summary
    return result


class Trial:
    """Controlled preview -> confirm -> run -> stop -> results lifecycle."""

    def __init__(self, desk, *, clock=time.time, monotonic=None):
        self.desk = desk
        self.clock = clock
        self.monotonic = monotonic
        self._pending = None
        self._run = None
        self._retry_after = {}
        self.closed = False

    def _elapsed(self):
        if self.monotonic is not None:
            return self.monotonic()
        return time.monotonic() if self.clock is time.time else self.clock()

    def _is_running(self):
        return (self._run is not None and self._run['finished_at'] is None and self.desk.running
                and self._run['worker'] is getattr(self.desk, 'worker', None))

    def _vault_valid(self, storage, vault_ref):
        if storage != 'file':
            return True
        current = getattr(self.desk, '_file', None)
        return current is not None and not current.locked and vault_ref is not None and vault_ref() is current

    def _run_storage_valid(self, run):
        """A frozen report still belongs to the exact open store that produced it."""
        conn = self.desk._db.get(run['storage'])
        if conn is None or conn is not run['connection']:
            return False
        try:
            # SQLite rejects this property on closed handles, without issuing SQL.
            _ = conn.in_transaction
        except sqlite3.Error:
            return False
        if run['storage'] == 'file':
            if not self._vault_valid('file', run['vault_ref']):
                return False
            if 'series' in run or 'series_plan' in run:
                try:
                    self.desk._file.require_current(self.desk._file.unlock_id)
                except (personal.file_vault.VaultError, personal.vaults.SecretError, OSError):
                    return False
            return True
        vault = self.desk._session
        if (vault is None or vault.locked or vault.expired or run['session_ref'] is None
                or run['session_ref']() is not vault):
            return False
        try:
            return vault.claim(vault.session_id) is vault
        except personal.vaults.SecretVaultLocked:
            return False

    def _expire_pending(self):
        pending = self._pending
        if pending is None:
            return
        if (self._elapsed() >= pending['deadline_mono']
                or self.clock() >= pending['expires_at']):
            self._pending = None

    def on_vault_lock(self):
        """Called under desk.lock when the encrypted file vault locks."""
        if self._pending and self._pending['storage'] == 'file':
            self._pending['vault_invalidated'] = True
            self._pending.pop('series', None)
            self._pending.pop('connection', None)
        if self._run and self._run['storage'] == 'file':
            self._run['results'] = None
            self._run['connection'] = None
            self._run.pop('series_plan', None)
            self._run.pop('exit_key', None)
            self._run.pop('exit_tags', None)
            self._run.pop('exit_quality', None)
            if self._is_running():
                self._run['stopped'] = True
                self.desk.stop.set()

    def _worker_run(self):
        run = self._run
        if run and run['worker'] is threading.current_thread() and run['finished_at'] is None:
            return run
        return None

    def prepare_exit_observer(self, options):
        """Install the observer only on this trial's worker, under desk.lock."""
        run = self._worker_run()
        if run is not None and 'exit_key' in run:
            options['exit_observer'] = self._observe_exit

    def _observe_exit(self, access_id, packed):
        with self.desk.lock:
            run = self._worker_run()
            if run is not None and 'exit_key' in run and access_id in run['provider_of']:
                # Only a successfully committed check can contribute to the final counts.
                tag = hmac.digest(run['exit_key'], packed, 'sha256')
                run['exit_tags'][access_id] = tag
                if 'exit_quality' in run:
                    run['exit_quality'].observe(tag, packed)

    def on_recorded(self, access_id, stamp):
        """Track only observations committed by this trial's worker under desk.lock."""
        run = self._worker_run()
        if run is not None:
            run['recorded'][access_id] = stamp

    def on_finished(self):
        """Freeze results under desk.lock after saving the vault, while the worker is alive."""
        run = self._worker_run()
        if run is None:
            return
        run['finished_at'] = self.clock()
        if 'series_plan' in run:
            end = self._elapsed()
            run['next_allowed'] = end + 1 / personal.CHECK_RATE
            elapsed = round((end - run['started_mono']) * 1000, 3)
            run['series_plan']['series']['durations'][run['profile_id']] = elapsed if elapsed > 0 else None
        run['progress'] = progress = _safe_progress(run['progress'])
        run['outcomes'] = _safe_outcomes(run['outcomes'])
        if progress.get('retry_at'):
            key = (run['storage'], run['profile_id'])
            self._retry_after[key] = max(self._retry_after.get(key, 0), progress['retry_at'])
        run.pop('exit_key', None)
        try:
            if self._run_storage_valid(run):
                run['results'] = self._collect_results(run)
        except (sqlite3.Error, ValueError, TypeError, OverflowError, KeyError):
            # Never retry against another worker's history or expose database details.
            progress['error'] = progress.get('error') or 'unavailable'
        finally:
            run.pop('exit_tags', None)
            run.pop('exit_quality', None)

    def on_stop(self):
        """Called under desk.lock when the desk receives a stop action."""
        if self._is_running():
            self._run['stopped'] = True

    def close(self):
        self.closed = True
        self._pending = None
        self._run = None
        self._retry_after.clear()

    def action(self, body):
        if type(body) is not dict:
            raise personal.PersonalError('invalid_request')
        with self.desk.lock:
            if self.closed or self.desk.closed:
                raise personal.PersonalError('unavailable')
            action = 'status' if not body else body.get('action')
            if action == 'options':
                return self._options(body)
            if action in ('preview', 'series-preview'):
                return self._preview(body)
            if action == 'series-next':
                return self._next(body)
            if action == 'series-export':
                return self._series_export(body)
            if action == 'series-report':
                return self._series_bill(body)
            if action == 'start':
                return self._start(body)
            if action in ('status', 'result'):
                return self._status(body)
            if action == 'stop':
                return self._stop(body)
            if action == 'cost':
                return self._cost(body)
            if action == 'export':
                return self._export(body)
            raise personal.PersonalError('invalid_request')

    def _options(self, body):
        if set(body) != {'action', 'storage'}:
            raise personal.PersonalError('invalid_request')
        storage = body.get('storage')
        _validate_storage(self.desk, storage)
        rules = _load_denylist(self.desk.path.parent)
        now = self.clock()
        counts = {}
        validated_labels = {}
        for item in _storage_items(self.desk, storage):
            raw_provider = item['provider']
            if raw_provider not in validated_labels:
                try:
                    validated_labels[raw_provider] = _validate_provider_label(raw_provider)
                except personal.PersonalError:
                    validated_labels[raw_provider] = None
            label = validated_labels[raw_provider]
            if label is None:
                continue
            bucket = counts.setdefault(label, [0, 0])
            bucket[0] += 1
            if _item_skip_reason(self.desk, item, '', 0, rules, now) is None:
                bucket[1] += 1
        providers = [
            dict(provider=label, total=total, eligible_base=elig)
            for label, (total, elig) in sorted(counts.items(), key=lambda pair: pair[0].casefold())
        ]
        conn = self.desk._db.get(storage)
        entries = personal_profiles.entries({storage: conn}) if conn is not None else []
        profiles = []
        for entry in entries:
            target = entry['spec'].get('target', '')
            parsed = urlsplit(target)
            if parsed.scheme == 'https' and not parsed.query and 'reference_pair' not in entry['spec']:
                profiles.append(dict(profile_id=entry['id'], interval_min=entry['spec'].get('interval_min', 0)))
        return dict(
            schema=SCHEMA,
            storage=storage,
            running=self._is_running(),
            providers=providers,
            profiles=profiles,
            limits=_limits_info(),
        )

    def _preview(self, body):
        series = body['action'] == 'series-preview'
        required = {'action', 'storage', 'providers', 'profile_ids' if series else 'profile_id', 'sample'}
        if not required <= set(body) or set(body) - required - {'max_bytes'}:
            raise personal.PersonalError('invalid_request')
        if self.desk.running or self.desk.sync.busy:
            raise personal.PersonalError('busy')
        storage = body['storage']
        _validate_storage(self.desk, storage)

        raw_providers = body['providers']
        if not isinstance(raw_providers, list) or not MIN_PROVIDERS <= len(raw_providers) <= MAX_PROVIDERS:
            raise personal.PersonalError('invalid_providers')
        providers = [_validate_provider_label(p) for p in raw_providers]
        provider_keys = [personal._provider_name(p).casefold() for p in providers]
        if len(set(providers)) != len(providers) or len(set(provider_keys)) != len(provider_keys):
            raise personal.PersonalError('invalid_providers')

        ids = body['profile_ids'] if series else [body['profile_id']]
        if series and (type(ids) is not list or not 2 <= len(ids) <= 4
                       or not all(type(pid) is str for pid in ids) or len(set(ids)) != len(ids)):
            raise personal.PersonalError('invalid_selection')
        stages = len(ids)
        profile_id = ids[0]
        profiles = _trial_profiles(self.desk, storage, ids)
        spec = profiles[profile_id][0]
        wanted = tuple(ids) if series else profile_id
        sample = body['sample']
        if (type(sample) is not int or not 1 <= sample <= MAX_SAMPLE
                or sample * len(providers) * stages > MAX_TOTAL_REQUESTS):
            raise personal.PersonalError('invalid_sample')

        max_bytes = body.get('max_bytes')
        if max_bytes is not None and (type(max_bytes) is not int or not 1 <= max_bytes <= MAX_TOTAL_BYTES):
            raise personal.PersonalError('invalid_limits')

        now = self.clock()
        if any(self._retry_after.get((storage, pid), 0) > now for pid in ids):
            raise personal.PersonalError('interval_active')

        rules = _load_denylist(self.desk.path.parent)
        per_provider_max_bytes = stages * sample * MAX_CHECK_BYTES
        total_max_bytes = len(providers) * per_provider_max_bytes
        if max_bytes is not None and total_max_bytes > max_bytes:
            raise personal.PersonalError('budget_exhausted')

        remaining_by_key = _provider_budgets_remaining(self.desk, storage, provider_keys)
        budget_remaining = {}
        for label, pkey in zip(providers, provider_keys):
            rem = remaining_by_key[pkey]
            if rem is not None and rem < per_provider_max_bytes:
                raise personal.PersonalError('budget_exhausted')
            budget_remaining[label] = rem

        by_provider = {label: [] for label in providers}
        matching_items = []
        for item in _storage_items(self.desk, storage, providers=providers, profile_id=wanted):
            label = item['provider'].strip()
            if label in by_provider:
                by_provider[label].append(item)
                matching_items.append(item)

        limits = self.desk._admission_limits(matching_items)

        eligible = {}
        skipped = {}
        for label in providers:
            elig_list = []
            skip_counts = _empty_skipped()
            for item in by_provider[label]:
                for pid, (_, _, minutes) in profiles.items():
                    reason = _item_skip_reason(self.desk, item, pid, minutes, rules, now, stages)
                    if reason is not None:
                        break
                if reason is None:
                    elig_list.append(item)
                else:
                    skip_counts[reason] += 1
            eligible[label] = elig_list
            skipped[label] = skip_counts

        max_equal_sample = min(len(eligible[label]) for label in providers)
        if max_equal_sample < sample:
            if all(len(eligible[label]) + skipped[label]['budget'] >= sample for label in providers):
                raise personal.PersonalError('budget_exhausted')
            self._pending = None
            short_providers = [label for label in providers if len(eligible[label]) < sample]
            if all(len(eligible[label]) + skipped[label]['cooldown'] >= sample for label in short_providers):
                reason = 'interval_active'
            elif all(len(eligible[label]) + skipped[label]['quarantined'] >= sample for label in short_providers):
                reason = 'quarantined'
            elif all(len(eligible[label]) + skipped[label]['busy'] >= sample for label in short_providers):
                reason = 'busy_accesses'
            else:
                reason = 'insufficient_accesses'
            per_provider = [
                dict(
                    provider=label,
                    selected=0,
                    eligible=len(eligible[label]),
                    total=len(by_provider[label]),
                    concurrency_limit=limits.get(pkey),
                    budget_remaining_bytes=budget_remaining[label],
                    skipped=skipped[label],
                )
                for label, pkey in zip(providers, provider_keys)
            ]
            response = dict(
                schema=SCHEMA,
                ready=False,
                reason=reason,
                storage=storage,
                profile_id=profile_id,
                providers=list(providers),
                sample=sample,
                max_equal_sample=max_equal_sample,
                ticket=None,
                selection_digest=None,
                expires_at=None,
                expires_in_s=0,
                estimates=_estimates(0, len(providers), max_bytes),
                per_provider=per_provider,
            )

            if series:
                response['profile_ids'] = list(ids)
            return response

        chosen_by_provider = {
            label: (heapq.nsmallest(sample, eligible[label], key=lambda item: _sort_key(item, wanted))
                    if sample < len(eligible[label])
                    else sorted(eligible[label], key=lambda item: _sort_key(item, wanted)))
            for label in providers
        }
        ordered = [chosen_by_provider[label][idx] for idx in range(sample) for label in providers]
        if len({item['id'] for item in ordered}) != len(ordered):
            raise personal.PersonalError('invalid_selection')

        fp = _fingerprint(spec)
        selection_digest = hashlib.sha256(
            json.dumps(
                [storage, profile_id, fp.hex(), list(providers), sample,
                 [[item['id'], item['revision']] for item in ordered]],
                separators=(',', ':'),
            ).encode('utf-8')
        ).hexdigest()[:16]

        ticket = secrets.token_urlsafe(32)
        expires_at = now + PREVIEW_SECONDS
        deadline_mono = self._elapsed() + PREVIEW_SECONDS
        estimates = _estimates(sample, len(providers), max_bytes)
        self._pending = dict(
            ticket=ticket,
            selection_digest=selection_digest,
            storage=storage,
            profile_id=profile_id,
            profile_fingerprint=fp,
            providers=tuple(providers),
            provider_keys=tuple(provider_keys),
            sample=sample,
            max_bytes=max_bytes,
            selected_ids=tuple(item['id'] for item in ordered),
            revisions={item['id']: item['revision'] for item in ordered},
            provider_of={item['id']: item['provider'].strip() for item in ordered},
            estimates=estimates,
            expires_at=expires_at,
            deadline_mono=deadline_mono,
            vault_ref=_file_ref(self.desk) if storage == 'file' else None,
            vault_invalidated=False,
        )
        if series:
            fps = {pid: _fingerprint(profile[0]) for pid, profile in profiles.items()}
            digest = _fingerprint([selection_digest, [fp.hex() for fp in fps.values()], max_bytes]).hex()[:16]
            if storage == 'session' and self.desk._session is None:
                self._pending = None
                raise personal.PersonalError('stale_trial')
            self._pending.update(
                series=dict(profiles=tuple(ids), fingerprints=fps, sample_digest=digest, cells={}, durations={}),
                connection=self.desk._db[storage],
                session_ref=weakref.ref(self.desk._session) if storage == 'session' else None,
                stage=1,
                selection_digest=_fingerprint([digest, 1]).hex()[:16],
            )
            try:
                self._verify_plan(self._pending, now, preview=True)
            except Exception:
                self._pending = None
                raise
        per_provider = [
            dict(
                provider=label,
                selected=sample,
                eligible=len(eligible[label]),
                total=len(by_provider[label]),
                concurrency_limit=limits.get(pkey),
                budget_remaining_bytes=budget_remaining[label],
                skipped=skipped[label],
            )
            for label, pkey in zip(providers, provider_keys)
        ]
        response = dict(
            schema=SCHEMA,
            ready=True,
            reason=None,
            storage=storage,
            profile_id=profile_id,
            providers=list(providers),
            sample=sample,
            max_equal_sample=max_equal_sample,
            ticket=ticket,
            selection_digest=self._pending['selection_digest'],
            expires_at=expires_at,
            expires_in_s=PREVIEW_SECONDS,
            estimates=dict(estimates),
            per_provider=per_provider,
        )
        if series:
            response['series'] = _series_summary(self._pending)
        return response

    def _finished_series(self, body):
        required = {'action', 'trial_id'}
        if body['action'] == 'series-report':
            required.add('sample_digest')
            if 'rates' in body:
                required.add('rates')
        if set(body) != required or type(body['trial_id']) is not str:
            raise personal.PersonalError('invalid_request')
        run = self._run
        if not run or run['id'] != body['trial_id']:
            raise personal.PersonalError('stale_trial')
        if not self._run_storage_valid(run):
            raise personal.PersonalError('vault_locked' if run['storage'] == 'file' else 'stale_trial')
        if 'series_plan' not in run:
            raise personal.PersonalError('stale_trial')
        if self.desk.running or self.desk.sync.busy or run['finished_at'] is None:
            raise personal.PersonalError('busy')
        return run, self._run_state(run)[1]

    def _next(self, body):
        run, state = self._finished_series(body)
        if _series_state(run, state) != 'awaiting_confirmation':
            raise personal.PersonalError('stale_trial')
        previous = run['series_plan']
        series = previous['series']
        stage = previous['stage'] + 1
        pid = series['profiles'][stage - 1]
        now = self.clock()
        self._pending = pending = dict(
            previous, stage=stage, previous=run['id'], profile_id=pid,
            profile_fingerprint=series['fingerprints'][pid],
            ticket=secrets.token_urlsafe(32), expires_at=now + PREVIEW_SECONDS,
            deadline_mono=self._elapsed() + PREVIEW_SECONDS,
            selection_digest=_fingerprint([series['sample_digest'], stage]).hex()[:16],
        )
        try:
            self._verify_plan(pending, now, preview=True)
        except Exception:
            self._reject_plan(pending)
            raise
        return dict(
            schema=SCHEMA, ready=True, storage=run['storage'], profile_id=pid,
            providers=list(run['providers']), sample=run['sample'], estimates=dict(run['estimates']),
            ticket=pending['ticket'], selection_digest=pending['selection_digest'],
            expires_at=pending['expires_at'], expires_in_s=PREVIEW_SECONDS, series=_series_summary(pending),
        )

    def _series_export(self, body):
        run, state = self._finished_series(body)
        report = _series_report(run, state, anonymous=True)
        return dict(schema=SCHEMA, action='series-export', trial_id=run['id'],
                    filename='provider-series-anonymized.json',
                    export=dict(schema='provider-series-export/1', **report))

    def _series_bill(self, body):
        if type(body.get('sample_digest')) is not str:
            raise personal.PersonalError('invalid_request')
        run, state = self._finished_series(body)
        digest = run['series_plan']['series']['sample_digest']
        if body['sample_digest'] != digest:
            raise personal.PersonalError('selection_changed')
        rates = _parse_rates(body.get('rates'), run['providers'])
        report = _series_report(run, state, anonymous=True, rates=rates)
        return dict(schema=SCHEMA, action='series-report', trial_id=run['id'], sample_digest=digest,
                    report=dict(schema='provider-series-report/1', **report))

    def _start(self, body):
        allowed = {'action', 'ticket', 'confirm', 'selection_digest'}
        required = {'action', 'ticket', 'confirm'}
        if not required <= set(body) or set(body) - allowed:
            raise personal.PersonalError('invalid_request')
        if body.get('confirm') is not True:
            raise personal.PersonalError('confirmation_required')
        if self.desk.running or self.desk.sync.busy:
            raise personal.PersonalError('busy')

        pending = self._pending
        if pending is None:
            raise personal.PersonalError('preview_expired')
        ticket = body.get('ticket')
        if not isinstance(ticket, str) or not ticket.isascii() or not hmac.compare_digest(ticket, pending['ticket']):
            raise personal.PersonalError('preview_expired')
        if 'selection_digest' in body or 'series' in pending:
            digest = body.get('selection_digest')
            if (not isinstance(digest, str) or not digest.isascii()
                    or not hmac.compare_digest(digest, pending['selection_digest'])):
                raise personal.PersonalError('selection_changed')

        if pending.get('vault_invalidated') or not self._vault_valid(pending['storage'], pending['vault_ref']):
            self._pending = None
            raise personal.PersonalError('vault_locked')

        now = self.clock()
        if self._elapsed() >= pending['deadline_mono'] or now >= pending['expires_at']:
            self._pending = None
            raise personal.PersonalError('preview_expired')

        if 'series' in pending and pending['stage'] > 1:
            if self._run is None or self._run['id'] != pending['previous'] or self._run.get('series_blocked'):
                self._pending = None
                raise personal.PersonalError('stale_trial')
            if self._elapsed() < self._run['next_allowed']:
                raise personal.PersonalError('interval_active')
        try:
            return self._launch(pending, now)
        except Exception:
            self._reject_plan(pending)
            raise

    def _reject_plan(self, pending):
        self._pending = None
        if self._run and pending.get('previous') == self._run['id']:
            self._run['series_blocked'] = 'partial'

    def _verify_plan(self, pending, now, *, preview=False):
        storage = pending['storage']
        profile_id = pending['profile_id']
        series = pending.get('series')
        ids = series['profiles'] if series else (profile_id,)
        remaining = ids[pending.get('stage', 1) - 1:]
        if series and not self._run_storage_valid(pending):
            raise personal.PersonalError('vault_locked' if storage == 'file' else 'stale_trial')
        if any(self._retry_after.get((storage, pid), 0) > now for pid in remaining):
            raise personal.PersonalError('interval_active')
        try:
            profiles = _trial_profiles(self.desk, storage, ids)
        except personal.PersonalError:
            raise personal.PersonalError('profile_changed') from None
        fingerprints = series['fingerprints'] if series else {profile_id: pending['profile_fingerprint']}
        if any(_fingerprint(profiles[pid][0]) != fingerprints[pid] for pid in ids):
            raise personal.PersonalError('profile_changed')
        spec = profiles[profile_id][0]
        if series:
            from ..own import recovery as personal_recovery
            store = self.desk._store(storage)
            for pid in remaining:
                fields, config, _ = profiles[pid]
                if set(fields) - {'target', 'expected_status', 'contains', 'interval_min', 'exit_lookup',
                                  'reference', 'ipv6_pin'}:
                    raise personal.PersonalError('invalid_target')
                personal_recovery.check_delay(self.desk, [dict(storage=storage)], config)
        quality = trial_exit_quality.Snapshot.configured() if not preview and spec.get('exit_lookup') is True else None
        if quality is not None:
            self._expire_pending()
            if self._pending is None:
                raise personal.PersonalError('preview_expired')
            now = self.clock()
        rules = _load_denylist(self.desk.path.parent)
        selected_ids = pending['selected_ids']
        id_marks = ','.join('?' for _ in selected_ids)
        for other in ('session', 'system', 'file'):
            if other == storage:
                continue
            if other == 'system' and other not in self.desk._db and self.desk.path.exists():
                self.desk._db['system'] = personal._connect(self.desk.path)
            other_conn = self.desk._db.get(other)
            if other_conn is not None:
                dup = other_conn.execute(
                    f"SELECT 1 FROM personal p JOIN accesses a ON a.id=p.id "
                    f"JOIN endpoints e ON e.id=a.endpoint_id WHERE p.id IN ({id_marks}) LIMIT 1",
                    selected_ids,
                ).fetchone()
                if dup is not None:
                    raise personal.PersonalError('selection_changed')

        by_id = {}
        for row in _storage_items(
            self.desk, storage, access_ids=selected_ids,
            profile_id=remaining if any(profiles[pid][2] for pid in remaining) else None,
        ):
            key = row['id']
            if key in by_id:
                raise personal.PersonalError('selection_changed')
            by_id[key] = row

        chosen_items = []
        for access_id in selected_ids:
            row = by_id.get(access_id)
            if row is None or row['provider'].strip() != pending['provider_of'][access_id]:
                raise personal.PersonalError('selection_changed')
            if (row['revision'] != pending['revisions'][access_id]
                    or row['status'] in UNUSABLE
                    or (row['expires'] and date.fromisoformat(row['expires']) < date.today())):
                raise personal.PersonalError('revision_changed')
            if row['status'] in AUTH_LOST:
                raise personal.PersonalError('selection_changed')
            if self.desk.listener is not None and personal.in_use(self.desk.listener, access_id):
                raise personal.PersonalError('disconnect_first')
            if (row.get('history') or {}).get('quarantined') or rules.match(row['proxy']):
                raise personal.PersonalError('selection_changed')
            checked = row.get('checked_at')
            if (checked is not None and checked > now) or any(
                    profiles[pid][2] and not list(personal_profiles.eligible([row], pid, profiles[pid][2], False, now))
                    for pid in remaining):
                raise personal.PersonalError('interval_active')
            charged = max(row['traffic_bytes'], row.get('reserved_bytes', 0))
            if row.get('over_limit') or (row['limit_mb'] > 0
                    and charged + len(remaining) * MAX_CHECK_BYTES > row['limit_mb'] * 1_000_000):
                raise personal.PersonalError('budget_exhausted')
            if series:
                try:
                    if not store.usable(self.desk._access(store, row)):
                        raise personal.PersonalError('vault_unavailable')
                except personal.vaults.SecretError:
                    raise personal.PersonalError('vault_unavailable') from None
            chosen_items.append(row)

        per_provider_max_bytes = pending['sample'] * len(remaining) * MAX_CHECK_BYTES
        if pending['max_bytes'] is not None and len(pending['providers']) * per_provider_max_bytes > pending['max_bytes']:
            raise personal.PersonalError('budget_exhausted')
        remaining_by_key = _provider_budgets_remaining(self.desk, storage, pending['provider_keys'])
        for pkey in pending['provider_keys']:
            rem = remaining_by_key[pkey]
            if rem is not None and rem < per_provider_max_bytes:
                raise personal.PersonalError('budget_exhausted')

        self.desk._admission_limits(chosen_items)

        self._expire_pending()
        if self._pending is not pending:
            raise personal.PersonalError('preview_expired')
        return spec, quality

    def _launch(self, pending, now):
        spec, quality = self._verify_plan(pending, now)
        storage = pending['storage']
        profile_id = pending['profile_id']
        self._pending = None
        check_body = dict(spec)
        check_body.pop('retry_quarantined', None)
        check_body['ids'] = list(pending['selected_ids'])
        if 'series' in pending:
            started_mono = self._elapsed()
            check_body['expected_accesses'] = [[storage, pending['revisions'][key]] for key in pending['selected_ids']]
        self.desk.handle('check', check_body, apply_saved_reference=False)

        self._run = dict(
            id=secrets.token_hex(8),
            storage=storage,
            profile_id=profile_id,
            providers=pending['providers'],
            sample=pending['sample'],
            selected_ids=pending['selected_ids'],
            provider_of=pending['provider_of'],
            estimates=dict(pending['estimates']),
            started_at=now,
            finished_at=None,
            stopped=False,
            vault_ref=pending['vault_ref'],
            session_ref=weakref.ref(self.desk._session) if storage == 'session' else None,
            connection=self.desk._db[storage],
            worker=getattr(self.desk, 'worker', None),
            progress=self.desk.progress,
            outcomes=self.desk.outcomes,
            recorded={},
            results=None,
        )
        if 'series' in pending:
            self._run['started_mono'] = started_mono
            self._run['series_plan'] = {k: v for k, v in pending.items() if k != 'ticket'}
        if spec.get('exit_lookup') is True:
            self._run.update(exit_key=secrets.token_bytes(32), exit_tags={})
            if quality is not None:
                self._run['exit_quality'] = quality
        return self._render_run()

    def _run_state(self, run):
        running = self._is_running()
        progress = _safe_progress(run['progress'])
        outcomes = _safe_outcomes(run['outcomes'])
        if running:
            state = 'stopping' if run['stopped'] else 'running'
        else:
            error = progress.get('error')
            checked = progress['checked']
            if run['stopped']:
                state = 'stopped'
            elif error and checked == 0:
                state = 'failed'
            elif error or checked < len(run['selected_ids']):
                state = 'partial'
            else:
                state = 'completed'
        return running, state, progress, outcomes

    def _require_finished_run(self, body):
        allowed = {'action', 'trial_id', 'rates', 'storage'}
        if body.get('action') == 'export':
            allowed.add('include_period')
            if type(body.get('include_period', False)) is not bool:
                raise personal.PersonalError('invalid_request')
        required = {'action', 'trial_id'}
        if not required <= set(body) or set(body) - allowed:
            raise personal.PersonalError('invalid_request')
        trial_id = body.get('trial_id')
        if type(trial_id) is not str or not trial_id:
            raise personal.PersonalError('invalid_request')
        if 'storage' in body and body['storage'] not in STORAGES:
            raise personal.PersonalError('select_storage')
        run = self._run
        if run is None or not trial_id.isascii() or not hmac.compare_digest(trial_id, run['id']):
            raise personal.PersonalError('stale_trial')
        if not self._run_storage_valid(run):
            raise personal.PersonalError('vault_locked' if run['storage'] == 'file' else 'stale_trial')
        if 'storage' in body:
            if body['storage'] == 'file' and self.desk._file is None:
                raise personal.PersonalError('vault_locked')
            if body['storage'] != run['storage']:
                raise personal.PersonalError('stale_trial')
        if self._is_running() or run['finished_at'] is None or self.desk.running or self.desk.sync.busy:
            raise personal.PersonalError('busy')
        if run['results'] is None:
            raise personal.PersonalError('unavailable')
        _, state, progress, _ = self._run_state(run)
        if state not in _FINISHED_STATES:
            raise personal.PersonalError('busy')
        rates = _parse_rates(body.get('rates'), run['providers'])
        return run, state, progress, rates

    def _cost(self, body):
        run, state, progress, rates = self._require_finished_run(body)
        results = run['results']
        rows = [_cost_row(row, rates.get(row['provider'])) for row in results['rows']]
        return dict(
            schema=SCHEMA,
            action='cost',
            trial_id=run['id'],
            state=state,
            storage=run['storage'],
            profile_id=run['profile_id'],
            providers=list(run['providers']),
            sample=run['sample'],
            comparable=bool(results['comparable']),
            incomplete=_is_incomplete(state, results, progress),
            insufficient_cells=int(results['insufficient_cells']),
            cost_basis=COST_BASIS,
            rows=rows,
        )

    def _export(self, body):
        run, state, progress, rates = self._require_finished_run(body)
        payload = _anonymized_export(state, run['results'], progress, rates)
        filename = EXPORT_FILENAME
        if body.get('include_period'):
            period, duration = _export_period(run['started_at'], run['finished_at'])
            payload.update(schema=TIMED_EXPORT_SCHEMA, trial_period=period, duration_ms=duration)
            filename = TIMED_EXPORT_FILENAME
        return dict(
            schema=SCHEMA,
            action='export',
            trial_id=run['id'],
            filename=filename,
            export=payload,
        )

    def _stop(self, body):
        if set(body) != {'action', 'trial_id'} or type(body['trial_id']) is not str:
            raise personal.PersonalError('invalid_request')
        if self._run is None or body['trial_id'] != self._run['id']:
            raise personal.PersonalError('stale_trial')
        if self._is_running():
            self._run['stopped'] = True
            self.desk.stop.set()
        elif ('series_plan' in self._run
              and _series_state(self._run, self._run_state(self._run)[1]) == 'awaiting_confirmation'):
            self._run['series_blocked'] = 'stopped'
            if self._pending and self._pending.get('previous') == self._run['id']:
                self._pending = None
        return self._render_run()

    def _status(self, body):
        if body and set(body) != {'action'}:
            raise personal.PersonalError('invalid_request')
        return self._render_run()

    def _collect_results(self, run):
        conn = self.desk._db.get(run['storage'])
        if conn is None:
            return None
        recorded = run['recorded']
        by_provider = {label: [] for label in run['providers']}
        if recorded:
            read_now = max(recorded.values())
            for key, _, _, _, _, _, _, events in personal_history._rows(
                    conn, read_now, access_ids=recorded):
                event = next((e for e in events if e.task == run['profile_id'] and e.at == recorded[key]), None)
                if event is None:
                    continue
                # Retention of earlier history cannot truncate this exact committed event.
                by_provider[run['provider_of'][key]].append((event, (0, key), False))

        quality = run.get('exit_quality')
        if quality is not None:
            quality.validate()
        rows = []
        row_shares = []
        for label in run['providers']:
            picked = sorted(by_provider[label], key=lambda item: item[0].at, reverse=True)
            cell = provider_report._cell(picked, run['sample'], None)
            for cost_key in ('rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd'):
                cell.pop(cost_key, None)
            if 'exit_tags' in run:
                cell.update(_exit_counts(picked, run['exit_tags'], quality))
            rows.append(dict(profile_id=run['profile_id'], provider=label, **cell))
            row_shares.append(provider_report._largest_share(picked))

        rel = provider_report.reliability(
            rows,
            [dict(row) for row in rows],
            row_shares,
            list(row_shares),
            list(run['providers']),
            [run['profile_id']],
        )
        short = sum(1 for row in rows if row['insufficient'])
        if 'series_plan' in run:
            # Keep only numeric measurements, even if an earlier stage leaves history.
            cells = run['series_plan']['series']['cells']
            for row in rows:
                picked = by_provider[row['provider']]
                times = tuple(event.latency for event, _, _ in picked
                              if event.status == 'passed' and event.latency is not None)
                cell = cells[run['profile_id'], row['provider']] = dict(
                    observations=row['observations'], checks=row['checks'], passed=row['passed'],
                    traffic_bytes=row['traffic_bytes'], times=times,
                )
                if 'exit_diversity' in row:
                    cell['exit_diversity'] = dict(row['exit_diversity'])
                if 'exit_quality' in row:
                    cell['exit_quality'] = _copy_quality(row)
        return dict(
            schema=RESULT_SCHEMA,
            profile_id=run['profile_id'],
            storage=run['storage'],
            sample=run['sample'],
            providers=list(run['providers']),
            comparable=not short,
            insufficient_cells=short,
            rows=rows,
            reliability=rel,
        )

    def _render_run(self):
        self._expire_pending()
        pending = self._pending
        has_preview = (
            pending is not None
            and not pending.get('vault_invalidated')
            and self._vault_valid(pending['storage'], pending['vault_ref'])
            and ('series' not in pending or self._run_storage_valid(pending))
        )
        preview_expires_at = pending['expires_at'] if has_preview else None

        run = self._run
        if run is None:
            return dict(
                schema=SCHEMA,
                state='idle',
                trial_id=None,
                running=False,
                desk_running=self.desk.running,
                has_preview=has_preview,
                preview_expires_at=preview_expires_at,
            )

        if not self._run_storage_valid(run):
            return dict(
                schema=SCHEMA,
                state='vault_locked',
                trial_id=run['id'],
                storage=run['storage'],
                running=False,
                desk_running=self.desk.running,
                has_preview=False,
                preview_expires_at=None,
                results=None,
            )

        running, state, progress, outcomes = self._run_state(run)
        result = dict(
            schema=SCHEMA,
            state=state,
            trial_id=run['id'],
            running=running,
            desk_running=self.desk.running,
            storage=run['storage'],
            profile_id=run['profile_id'],
            providers=list(run['providers']),
            sample=run['sample'],
            started_at=run['started_at'],
            finished_at=run['finished_at'],
            estimates=dict(run['estimates']),
            progress=progress,
            outcomes=outcomes,
            results=_copy_results(run['results']),
            has_preview=has_preview,
            preview_expires_at=preview_expires_at,
        )
        if 'series_plan' in run:
            result['series'] = dict(**_series_summary(run['series_plan']), **_series_report(run, state))
        return result
