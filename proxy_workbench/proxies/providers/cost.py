"""Compare saved provider trials and bills offline, or model tariffs for one measured workload."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from functools import cmp_to_key
import hashlib
import hmac
from html import escape
import json
import math
from pathlib import Path
import re
import sys

from proxy_workbench.base import project_sign
from . import report, trial
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from proxy_workbench.base.route_policy import unique_fields


SCHEMA = 'provider-cost/1'
BILLS_SCHEMA = 'provider-trial-bills/1'
TRIAL_SCHEMA = trial.EXPORT_SCHEMA
GB = Decimal(1_000_000_000)
MAX_BYTES = 2**53 - 1
TRIAL_LIMIT = 128 * 1024
BILLS_LIMIT = 64 * 1024
COST_STEP = report.COST_STEP
PCT_STEP = Decimal('0.01')
RATIO_STEP = Decimal('0.0001')
UNKNOWN_GAP = Decimal('0.2')
ERRORS = ('proxy', 'site', 'network', 'other')

_TRIAL_KEYS = frozenset({
    'schema', 'state', 'sample', 'provider_count', 'comparable', 'incomplete',
    'insufficient_cells', 'cost_basis', 'has_rates', 'progress', 'providers', 'reliability',
})
_PROGRESS_KEYS = frozenset({'checked', 'total', 'skipped'})
_PROVIDER_EXPORT_KEYS = frozenset({
    'alias', 'order', 'accesses', 'observations', 'shortfall', 'insufficient', 'truncated',
    'checks', 'passed', 'unknown', 'success_rate', 'errors', 'latency_ms', 'traffic_bytes',
    'rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd',
})
_LATENCY_KEYS = frozenset({'samples', 'median', 'p95'})
_REL_KEYS = frozenset({
    'schema', 'method', 'confidence', 'metric', 'denominator', 'independence', 'rows', 'comparisons',
})
_REL_ROW_KEYS = frozenset({'alias', 'order', 'checks', 'passed', 'interval', 'warnings'})
_REL_INTERVAL_KEYS = frozenset({'low', 'high'})
_REL_COMP_KEYS = frozenset({'a', 'b', 'status', 'higher', 'reasons', 'cautions'})

_BILLS_KEYS = frozenset({'schema', 'trial_export_sha256', 'provider_count', 'trial_period', 'providers'})
_BILL_ENTRY_REQUIRED = frozenset({
    'alias', 'order', 'exclusive_to_trial', 'bill_period', 'billed_bytes', 'billed_usd',
})
_BILL_ENTRY_OPTIONAL = frozenset({'declared_rate_usd_per_gb'})
_PERIOD_KEYS = frozenset({'start', 'end'})

_SHA256_RE = re.compile(r'[0-9a-f]{64}')
_STAMP_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{3})?Z')
_USD_RE = re.compile(r'[0-9]{1,12}(?:\.[0-9]{1,6})?')
_RATE_RE = re.compile(r'[0-9]{1,6}(?:\.[0-9]{1,6})?')

LIMITS = (
    'no_routing_recommendation',
    'bills_user_supplied_unverified',
    'trial_sample_not_production_forecast',
    'response_bodies_exclude_transport_overhead',
    'exclusive_trial_billing_required_for_actual_cost',
)


class Invalid(ValueError):
    """Fixed diagnostic codes only; never echo paths, names, or secrets."""


def _require(ok, code='invalid_input'):
    if not ok:
        raise Invalid(code)


def _fields(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required).union(optional)


def _int(value, low=0, high=MAX_BYTES):
    return type(value) is int and low <= value <= high


def _finite_nonneg(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _fmt(amount):
    text = format(amount, 'f')
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _q_cost(amount):
    return _fmt(amount.quantize(COST_STEP, rounding=ROUND_HALF_UP))


def _q_pct(amount):
    return _fmt(amount.quantize(PCT_STEP, rounding=ROUND_HALF_UP))


def _q_ratio(amount):
    return _fmt(amount.quantize(RATIO_STEP, rounding=ROUND_HALF_UP))


def _dedupe(items):
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


# --------------------------------------------------------------------------- I/O

def _path(value):
    _require(
        isinstance(value, str)
        and value.strip()
        and '://' not in value
        and not value.replace('\\', '/').startswith('//'),
        'local_file_required',
    )
    path = Path(value)
    _require(not path.is_symlink(), 'local_file_required')
    return path


def _raw(value, limit):
    path = _path(value)
    _require(path.is_file(), 'local_file_required')
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    _require(len(raw) <= limit, 'input_too_large')
    _require(b'\x00' not in raw, 'invalid_input')
    return raw


def _parse_json(raw, *, invalid_code):
    def reject(_):
        raise Invalid('invalid_number')

    try:
        text = raw.decode('utf-8-sig')
        return json.loads(text, object_pairs_hook=unique_fields, parse_constant=reject)
    except Invalid:
        raise
    except ValueError as exc:
        if str(exc) == 'duplicate_field':
            raise Invalid('duplicate_field') from None
        raise Invalid(invalid_code) from None
    except UnicodeDecodeError:
        raise Invalid(invalid_code) from None


# --------------------------------------------------------------------------- validation

def _stamp(value, code):
    _require(type(value) is str and bool(_STAMP_RE.fullmatch(value)), code)
    try:
        dt = datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError:
        raise Invalid(code) from None
    elapsed = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (elapsed.days * 86400 + elapsed.seconds) * 1000 + elapsed.microseconds // 1000


def _seconds(ms):
    return ms // 1000 if ms % 1000 == 0 else ms / 1000


def _period(value, code):
    _require(_fields(value, _PERIOD_KEYS), code)
    start_ms = _stamp(value['start'], code)
    end_ms = _stamp(value['end'], code)
    _require(start_ms < end_ms, code)
    return dict(start=value['start'], end=value['end'], start_ms=start_ms, end_ms=end_ms)


def _money_str(value, pattern, code, *, max_value=None):
    _require(type(value) in (str, int) and bool(pattern.fullmatch(str(value))), code)
    amount = Decimal(str(value))
    if max_value is not None:
        _require(amount <= max_value, code)
    return amount


def _cost_matches(observed, expected):
    if expected is None:
        return observed is None
    if not _finite_nonneg(observed):
        return False
    return observed == expected


def _validate_reliability(rel, providers):
    _require(_fields(rel, _REL_KEYS), 'invalid_trial_reliability')
    _require(
        rel['schema'] == report.RELIABILITY_SCHEMA
        and rel['method'] == 'wilson'
        and type(rel['confidence']) in (int, float)
        and rel['confidence'] == 0.95
        and rel['metric'] == 'success_rate'
        and rel['denominator'] == 'checks'
        and rel['independence'] == 'assumed_not_verified',
        'invalid_trial_reliability',
    )
    rows = rel['rows']
    comparisons = rel['comparisons']
    _require(isinstance(rows, list) and len(rows) == len(providers) and isinstance(comparisons, list),
             'invalid_trial_reliability')
    aliases = [p['alias'] for p in providers]
    alias_set = set(aliases)
    for idx, (r_row, p_row) in enumerate(zip(rows, providers)):
        _require(_fields(r_row, _REL_ROW_KEYS), 'invalid_trial_reliability')
        _require(
            r_row['alias'] == p_row['alias']
            and type(r_row['order']) is int and r_row['order'] == idx + 1
            and type(r_row['checks']) is int and r_row['checks'] == p_row['checks']
            and type(r_row['passed']) is int and r_row['passed'] == p_row['passed'],
            'invalid_trial_reliability',
        )
        iv = r_row['interval']
        if p_row['checks'] == 0:
            _require(iv is None, 'invalid_trial_reliability')
        else:
            _require(
                _fields(iv, _REL_INTERVAL_KEYS)
                and _finite_nonneg(iv['low']) and _finite_nonneg(iv['high'])
                and 0.0 <= iv['low'] <= iv['high'] <= 1.0,
                'invalid_trial_reliability',
            )
        warnings = r_row['warnings']
        _require(
            isinstance(warnings, list)
            and all(type(w) is str and w in trial._RELIABILITY_WARNINGS for w in warnings),
            'invalid_trial_reliability',
        )
        _require(iv == report.wilson(p_row['passed'], p_row['checks']), 'invalid_trial_reliability')
        # Absolute observation times and individual login shares are redacted.
        # Check the cautions that can still be established from the counters.
        checks, count = p_row['checks'], p_row['observations']
        _require(
            len(warnings) == len(set(warnings))
            and ('no_checks' in warnings) == (checks == 0)
            and ('few_checks' in warnings) == (0 < checks < report.MIN_CHECKS)
            and ('many_unknown' in warnings) == (count > 0 and p_row['unknown'] / count > report.UNKNOWN_SHARE)
            and ('single_access' in warnings) == (checks > 0 and p_row['accesses'] == 1)
            and ('short_span' not in warnings or (checks > 0 and count > 1))
            and ('dominant_access' not in warnings or (checks > 0 and 1 < p_row['accesses'] < count))
            and 'pooled_profiles' not in warnings,
            'invalid_trial_reliability',
        )
    seen_pairs = set()
    _require(len(comparisons) == len(rows) * (len(rows) - 1) // 2, 'invalid_trial_reliability')
    for pair in comparisons:
        _require(_fields(pair, _REL_COMP_KEYS), 'invalid_trial_reliability')
        a, b = pair['a'], pair['b']
        _require(type(a) is str and type(b) is str and a in alias_set and b in alias_set and a != b,
                 'invalid_trial_reliability')
        pair_key = frozenset((a, b))
        _require(pair_key not in seen_pairs, 'invalid_trial_reliability')
        seen_pairs.add(pair_key)
        _require(isinstance(pair['reasons'], list), 'invalid_trial_reliability')
        i, j = aliases.index(a), aliases.index(b)
        x, y = rows[i]['interval'], rows[j]['interval']
        left, right = providers[i], providers[j]
        cautions = sorted(set(rows[i]['warnings']) | set(rows[j]['warnings']))
        higher = None
        reasons = []
        if x is None or y is None:
            status = 'no_data'
            reasons.append('no_checks')
        else:
            # The export retains the disjoint-period flag, but not the timestamps.
            if 'periods_disjoint' in pair['reasons']:
                reasons.append('periods_disjoint')
            if abs(left['unknown'] / left['observations'] -
                   right['unknown'] / right['observations']) > report.UNKNOWN_GAP:
                reasons.append('unknown_share_differs')
            if reasons:
                status = 'not_comparable'
            elif x['low'] > y['high'] or y['low'] > x['high']:
                higher = a if x['low'] > y['high'] else b
                status = 'tentative' if cautions else 'separated'
            else:
                status = 'overlap'
        _require(
            pair['status'] == status and pair['higher'] == higher
            and pair['reasons'] == reasons and pair['cautions'] == cautions,
            'invalid_trial_reliability',
        )


def _validate_trial(data):
    _require(isinstance(data, dict), 'invalid_trial')
    timed = data.get('schema') == trial.TIMED_EXPORT_SCHEMA
    keys = _TRIAL_KEYS | {'trial_period', 'duration_ms'} if timed else _TRIAL_KEYS
    _require(_fields(data, keys), 'invalid_trial')
    _require(
        (timed or data['schema'] == TRIAL_SCHEMA)
        and type(data['state']) is str and data['state'] in trial._FINISHED_STATES
        and data['cost_basis'] == trial.COST_BASIS,
        'invalid_trial',
    )
    sample = data['sample']
    provider_count = data['provider_count']
    _require(
        _int(sample, 1, trial.MAX_SAMPLE)
        and _int(provider_count, trial.MIN_PROVIDERS, trial.MAX_PROVIDERS)
        and sample * provider_count <= trial.MAX_TOTAL_REQUESTS,
        'invalid_trial',
    )
    _require(
        type(data['comparable']) is bool
        and type(data['incomplete']) is bool
        and type(data['has_rates']) is bool
        and _int(data['insufficient_cells'], 0, provider_count),
        'invalid_trial',
    )

    progress = data['progress']
    _require(_fields(progress, _PROGRESS_KEYS), 'invalid_trial_counts')
    planned = provider_count * sample
    checked = progress['checked']
    total = progress['total']
    skipped = progress['skipped']
    _require(
        _int(checked, 0, planned) and _int(total, 0, planned) and _int(skipped, 0, planned)
        and total + skipped == planned and checked <= total
        and (data['state'] != 'completed' or checked == planned)
        and (data['state'] != 'failed' or checked == 0),
        'invalid_trial_counts',
    )

    providers = data['providers']
    _require(isinstance(providers, list) and len(providers) == provider_count, 'invalid_trial')

    export_rates = []
    for idx, row in enumerate(providers):
        _require(_fields(row, _PROVIDER_EXPORT_KEYS, ('exit_diversity', 'exit_quality')), 'invalid_trial')
        _require(
            row['alias'] == f'provider-{idx + 1}' and type(row['order']) is int and row['order'] == idx + 1,
            'invalid_trial',
        )
        obs = row['observations']
        accesses = row['accesses']
        _require(
            _int(obs, 0, sample)
            and _int(accesses, 1 if obs > 0 else 0, obs)
            and _int(row['shortfall'], 0, sample)
            and row['shortfall'] == sample - obs
            and row['insufficient'] is (obs < sample)
            and type(row['truncated']) is bool
            and (obs > 0 or not row['truncated']),
            'invalid_trial_counts',
        )
        errors = row['errors']
        _require(_fields(errors, ERRORS), 'invalid_trial_counts')
        _require(
            all(_int(v, 0, obs) for v in errors.values())
            and _int(row['checks'], 0, obs)
            and _int(row['passed'], 0, obs)
            and _int(row['unknown'], 0, obs)
            and row['checks'] == row['passed'] + errors['proxy'] + errors['site']
            and row['unknown'] == errors['network'] + errors['other']
            and row['checks'] + row['unknown'] == obs,
            'invalid_trial_counts',
        )
        if 'exit_diversity' in row:
            diversity = row['exit_diversity']
            _require(_fields(diversity, trial.DIVERSITY_FIELDS)
                     and all(_int(n, 0, row['passed']) for n in diversity.values())
                     and diversity['unique_exits'] + diversity['repeated_assignments'] == diversity['observations']
                     and bool(diversity['unique_exits']) == bool(diversity['observations']),
                     'invalid_trial_counts')
        _require(('exit_quality' in row) == ('exit_quality' in providers[0]), 'invalid_trial_counts')
        if 'exit_quality' in row:
            quality = row['exit_quality']
            _require('exit_diversity' in row and _fields(quality, trial.QUALITY_FIELDS), 'invalid_trial_counts')
            unique = row['exit_diversity']['unique_exits']
            for group, fields in trial.QUALITY_FIELDS.items():
                counts = quality[group]
                _require(_fields(counts, fields) and all(_int(n, 0, unique) for n in counts.values())
                         and sum(counts.values()) == unique, 'invalid_trial_counts')
        sr = row['success_rate']
        if row['checks'] == 0:
            _require(sr is None, 'invalid_trial_counts')
        else:
            _require(
                _finite_nonneg(sr) and sr <= 1.0
                and sr == row['passed'] / row['checks'],
                'invalid_trial_counts',
            )
        lat = row['latency_ms']
        _require(_fields(lat, _LATENCY_KEYS) and _int(lat['samples'], 0, row['passed']), 'invalid_trial_counts')
        if lat['samples'] == 0:
            _require(lat['median'] is None and lat['p95'] is None, 'invalid_trial_counts')
        else:
            _require(
                _finite_nonneg(lat['median']) and _finite_nonneg(lat['p95'])
                and lat['median'] <= lat['p95'] <= 253402300799
                and (lat['samples'] != 1 or lat['median'] == lat['p95']),
                'invalid_trial_counts',
            )
        traffic = row['traffic_bytes']
        _require(_int(traffic, 0, obs * trial.MAX_CHECK_BYTES), 'invalid_trial_counts')

        raw_rate = row['rate_usd_per_gb']
        if raw_rate is None:
            _require(row['cost_usd'] is None and row['cost_per_success_usd'] is None, 'invalid_trial_cost')
            export_rates.append(None)
        else:
            _require(_finite_nonneg(raw_rate), 'invalid_trial_cost')
            try:
                rate_dec = report._rate(raw_rate)
            except report.ReportError:
                raise Invalid('invalid_trial_cost') from None
            _require(raw_rate == float(rate_dec), 'invalid_trial_cost')
            exp_cost = report._cost(traffic, rate_dec, 1)
            exp_per_success = report._cost(traffic, rate_dec, row['passed'])
            _require(
                _cost_matches(row['cost_usd'], exp_cost)
                and _cost_matches(row['cost_per_success_usd'], exp_per_success),
                'invalid_trial_cost',
            )
            export_rates.append(rate_dec)

    _require(sum(row['observations'] for row in providers) <= checked, 'invalid_trial_counts')
    insufficient_cells = sum(1 for row in providers if row['insufficient'])
    _require(
        data['insufficient_cells'] == insufficient_cells
        and data['comparable'] is (insufficient_cells == 0)
        and data['has_rates'] is any(rate is not None for rate in export_rates),
        'invalid_trial_counts',
    )
    expected_incomplete = (
        data['state'] != 'completed'
        or not data['comparable']
        or checked < total
        or skipped > 0
        or any(row['insufficient'] or row['truncated'] for row in providers)
    )
    _require(data['incomplete'] is expected_incomplete, 'invalid_trial_counts')
    _validate_reliability(data['reliability'], providers)
    return export_rates


def _validate_bills(bills, provider_count, trial_sha256):
    _require(_fields(bills, _BILLS_KEYS), 'invalid_bills')
    _require(bills['schema'] == BILLS_SCHEMA, 'invalid_bills')
    raw_sha = bills['trial_export_sha256']
    _require(type(raw_sha) is str and bool(_SHA256_RE.fullmatch(raw_sha)), 'invalid_bills_sha256')
    _require(hmac.compare_digest(raw_sha, trial_sha256), 'report_sha256_mismatch')
    _require(_int(bills['provider_count'], trial.MIN_PROVIDERS, trial.MAX_PROVIDERS), 'invalid_bills')
    _require(bills['provider_count'] == provider_count, 'provider_count_mismatch')

    trial_period = _period(bills['trial_period'], 'invalid_trial_period')
    entries = bills['providers']
    _require(isinstance(entries, list) and 1 <= len(entries) <= provider_count, 'invalid_bills')

    by_order = {}
    for entry in entries:
        _require(_fields(entry, _BILL_ENTRY_REQUIRED, _BILL_ENTRY_OPTIONAL), 'invalid_bill_entry')
        order = entry['order']
        alias = entry['alias']
        _require(_int(order, 1, provider_count) and type(alias) is str and alias == f'provider-{order}',
                 'invalid_bill_identity')
        _require(order not in by_order, 'duplicate_bill_provider')
        _require(type(entry['exclusive_to_trial']) is bool, 'invalid_bill_exclusivity')
        bill_period = _period(entry['bill_period'], 'invalid_bill_period')
        billed_bytes = entry['billed_bytes']
        _require(_int(billed_bytes, 0, MAX_BYTES), 'invalid_bill_bytes')
        billed_usd = _money_str(entry['billed_usd'], _USD_RE, 'invalid_bill_usd')
        declared_rate = None
        if 'declared_rate_usd_per_gb' in entry:
            declared_rate = _money_str(
                entry['declared_rate_usd_per_gb'],
                _RATE_RE,
                'invalid_declared_rate',
                max_value=report.MAX_RATE,
            )
        by_order[order] = dict(
            alias=alias,
            order=order,
            exclusive_to_trial=entry['exclusive_to_trial'],
            bill_period=bill_period,
            billed_bytes=billed_bytes,
            billed_usd=billed_usd,
            declared_rate=declared_rate,
        )
    return trial_period, by_order


# --------------------------------------------------------------------------- comparison

def _compare_per_success(a, b):
    left = a['_billed_usd'] * b['_passed']
    right = b['_billed_usd'] * a['_passed']
    if left < right:
        return -1
    if left > right:
        return 1
    return 0


def compare(trial_data, bills_data, *, trial_sha256):
    """Build an objective, anonymous cost comparison (schema ``provider-cost/1``)."""
    _require(type(trial_sha256) is str and bool(_SHA256_RE.fullmatch(trial_sha256)), 'invalid_bills_sha256')
    export_rates = _validate_trial(trial_data)
    provider_count = trial_data['provider_count']
    trial_period, bills_by_order = _validate_bills(bills_data, provider_count, trial_sha256)
    timed = trial_data['schema'] == trial.TIMED_EXPORT_SCHEMA
    if timed:
        recorded = _period(trial_data['trial_period'], 'invalid_trial_period')
        _require(
            _int(trial_data['duration_ms'], 1) and recorded['start_ms'] >= 0
            and recorded['end_ms'] - recorded['start_ms'] == trial_data['duration_ms'],
            'invalid_trial_period',
        )
        _require(
            recorded['start_ms'] == trial_period['start_ms'] and recorded['end_ms'] == trial_period['end_ms'],
            'trial_period_mismatch',
        )
        trial_period = recorded

    progress = trial_data['progress']
    planned = provider_count * trial_data['sample']
    trial_blockers = []
    if trial_data['state'] != 'completed':
        trial_blockers.append('trial_not_completed')
    if (
        trial_data['incomplete']
        or progress['checked'] < progress['total']
        or progress['skipped'] > 0
        or progress['total'] != planned
    ):
        trial_blockers.append('trial_incomplete')
    if not trial_data['comparable'] or trial_data['insufficient_cells'] > 0:
        trial_blockers.append('trial_not_comparable')
    trial_blockers = _dedupe(trial_blockers)

    t_start = trial_period['start_ms']
    t_end = trial_period['end_ms']
    t_span = t_end - t_start

    with localcontext() as context:
        context.prec = 50

        provider_results = []
        internal_eligible = []

        for idx, row in enumerate(trial_data['providers']):
            order = row['order']
            alias = row['alias']
            export_rate = export_rates[idx]
            bill = bills_by_order.get(order)
            bill_rate = bill['declared_rate'] if bill is not None else None

            uncertainty_reasons = []
            contradiction_reasons = []
            cautions = []
            provider_trial_blockers = []

            if row['insufficient']:
                provider_trial_blockers.append('insufficient_sample')
            if row['truncated']:
                provider_trial_blockers.append('truncated_history')
            if row['observations'] == 0:
                provider_trial_blockers.append('zero_observations')
            if row['checks'] == 0:
                provider_trial_blockers.append('zero_checks')
            if row['passed'] == 0:
                provider_trial_blockers.append('zero_passed')
            observed_bytes = row['traffic_bytes']
            if observed_bytes == 0:
                provider_trial_blockers.append('zero_observed_bytes')

            # Reconcile declared rate from trial export and bill file.
            if export_rate is not None and bill_rate is not None:
                if export_rate != bill_rate:
                    contradiction_reasons.append('declared_rate_mismatch')
                    declared_rate = None
                    declared_source = 'conflict'
                else:
                    declared_rate = export_rate
                    declared_source = 'both'
            elif export_rate is not None:
                declared_rate = export_rate
                declared_source = 'trial_export'
            elif bill_rate is not None:
                declared_rate = bill_rate
                declared_source = 'bill_file'
            else:
                declared_rate = None
                declared_source = None

            declared_body_cost = None
            declared_body_per_success = None
            if declared_rate is not None and observed_bytes > 0:
                declared_body_cost = Decimal(observed_bytes) * declared_rate / GB
                if row['passed'] > 0:
                    declared_body_per_success = declared_body_cost / row['passed']

            declared_block = dict(
                rate_usd_per_gb=_fmt(declared_rate) if declared_rate is not None else None,
                source=declared_source,
                body_cost_usd=_q_cost(declared_body_cost) if declared_body_cost is not None else None,
                body_cost_per_success_usd=(
                    _q_cost(declared_body_per_success) if declared_body_per_success is not None else None
                ),
            )

            # Reconcile bill exclusivity, period, and volume.
            if bill is None:
                uncertainty_reasons.append('missing_bill')
                bill_block = dict(
                    present=False,
                    exclusive_to_trial=None,
                    period_match='missing',
                    period=None,
                    gap_seconds=_seconds(t_span),
                    outside_seconds=0,
                    billed_bytes=None,
                    billed_usd=None,
                    volume_check='missing',
                )
            else:
                b_start = bill['bill_period']['start_ms']
                b_end = bill['bill_period']['end_ms']
                overlap = max(0, min(b_end, t_end) - max(b_start, t_start))
                gap_ms = t_span - overlap
                outside_ms = (b_end - b_start) - overlap
                if overlap == 0:
                    period_match = 'disjoint'
                    uncertainty_reasons.append('period_disjoint')
                elif gap_ms == 0 and outside_ms == 0:
                    period_match = 'exact'
                else:
                    period_match = 'mismatch'
                    uncertainty_reasons.append('period_mismatch')

                if not bill['exclusive_to_trial']:
                    uncertainty_reasons.append('bill_not_exclusive')

                billed_bytes = bill['billed_bytes']
                billed_usd = bill['billed_usd']
                if billed_bytes < observed_bytes:
                    volume_check = 'contradiction'
                    contradiction_reasons.append('billed_below_observed_body_bytes')
                elif billed_bytes == 0:
                    volume_check = 'zero'
                else:
                    volume_check = 'consistent'

                bill_block = dict(
                    present=True,
                    exclusive_to_trial=bill['exclusive_to_trial'],
                    period_match=period_match,
                    period=dict(start=bill['bill_period']['start'], end=bill['bill_period']['end']),
                    gap_seconds=_seconds(gap_ms),
                    outside_seconds=_seconds(outside_ms),
                    billed_bytes=billed_bytes,
                    billed_usd=_fmt(billed_usd),
                    volume_check=volume_check,
                )

            if contradiction_reasons:
                attribution = 'contradictory'
            elif uncertainty_reasons:
                attribution = 'uncertain'
            else:
                attribution = 'attributed'

            if attribution == 'attributed':
                billed_bytes = bill['billed_bytes']
                billed_usd = bill['billed_usd']
                actual_per_success = billed_usd / row['passed'] if row['passed'] > 0 else None
                actual_per_check = billed_usd / row['checks'] if row['checks'] > 0 else None
                actual_per_obs = billed_usd / row['observations'] if row['observations'] > 0 else None
                eff_billed_gb = billed_usd * GB / billed_bytes if billed_bytes > 0 else None
                eff_obs_gb = billed_usd * GB / observed_bytes if observed_bytes > 0 else None

                actual_block = dict(
                    attribution=attribution,
                    cost_usd=_fmt(billed_usd),
                    cost_per_success_usd=_q_cost(actual_per_success) if actual_per_success is not None else None,
                    cost_per_check_usd=_q_cost(actual_per_check) if actual_per_check is not None else None,
                    cost_per_observation_usd=_q_cost(actual_per_obs) if actual_per_obs is not None else None,
                    effective_usd_per_billed_gb=_q_cost(eff_billed_gb) if eff_billed_gb is not None else None,
                    effective_usd_per_observed_gb=_q_cost(eff_obs_gb) if eff_obs_gb is not None else None,
                )

                overhead_bytes = billed_bytes - observed_bytes
                overhead_pct = (
                    Decimal(overhead_bytes) * 100 / observed_bytes if observed_bytes > 0 else None
                )
                billed_ratio = Decimal(billed_bytes) / observed_bytes if observed_bytes > 0 else None
                overhead_share_pct = (
                    Decimal(overhead_bytes) * 100 / billed_bytes if billed_bytes > 0 else None
                )

                declared_billed_vol_cost = None
                traffic_overhead_cost = None
                billing_variance = None
                actual_minus_declared_body = None
                actual_minus_declared_per_success = None
                eff_minus_declared_rate = None

                if declared_rate is not None:
                    if declared_rate == 0 and billed_usd > 0:
                        cautions.append('nonzero_bill_at_zero_declared_rate')
                    declared_billed_vol_cost = Decimal(billed_bytes) * declared_rate / GB
                    traffic_overhead_cost = Decimal(overhead_bytes) * declared_rate / GB
                    billing_variance = billed_usd - declared_billed_vol_cost
                    if declared_body_cost is not None:
                        actual_minus_declared_body = billed_usd - declared_body_cost
                    if actual_per_success is not None and declared_body_per_success is not None:
                        actual_minus_declared_per_success = actual_per_success - declared_body_per_success
                    if eff_billed_gb is not None:
                        eff_minus_declared_rate = eff_billed_gb - declared_rate

                overhead_block = dict(
                    overhead_bytes=overhead_bytes,
                    overhead_percent=_q_pct(overhead_pct) if overhead_pct is not None else None,
                    billed_to_body_ratio=_q_ratio(billed_ratio) if billed_ratio is not None else None,
                    overhead_share_of_billed_percent=(
                        _q_pct(overhead_share_pct) if overhead_share_pct is not None else None
                    ),
                    declared_billed_volume_cost_usd=(
                        _q_cost(declared_billed_vol_cost) if declared_billed_vol_cost is not None else None
                    ),
                    traffic_overhead_cost_at_declared_rate_usd=(
                        _q_cost(traffic_overhead_cost) if traffic_overhead_cost is not None else None
                    ),
                    billing_variance_vs_declared_rate_usd=(
                        _q_cost(billing_variance) if billing_variance is not None else None
                    ),
                    actual_minus_declared_body_cost_usd=(
                        _q_cost(actual_minus_declared_body) if actual_minus_declared_body is not None else None
                    ),
                    actual_minus_declared_per_success_usd=(
                        _q_cost(actual_minus_declared_per_success)
                        if actual_minus_declared_per_success is not None else None
                    ),
                    effective_minus_declared_rate_usd_per_gb=(
                        _q_cost(eff_minus_declared_rate) if eff_minus_declared_rate is not None else None
                    ),
                )
            else:
                actual_block = dict(
                    attribution=attribution,
                    cost_usd=None,
                    cost_per_success_usd=None,
                    cost_per_check_usd=None,
                    cost_per_observation_usd=None,
                    effective_usd_per_billed_gb=None,
                    effective_usd_per_observed_gb=None,
                )
                overhead_block = dict(
                    overhead_bytes=None,
                    overhead_percent=None,
                    billed_to_body_ratio=None,
                    overhead_share_of_billed_percent=None,
                    declared_billed_volume_cost_usd=None,
                    traffic_overhead_cost_at_declared_rate_usd=None,
                    billing_variance_vs_declared_rate_usd=None,
                    actual_minus_declared_body_cost_usd=None,
                    actual_minus_declared_per_success_usd=None,
                    effective_minus_declared_rate_usd_per_gb=None,
                )

            zero_bill_reasons = []
            if bill is not None:
                if bill['billed_bytes'] == 0:
                    zero_bill_reasons.append('zero_billed_bytes')
                if bill['billed_usd'] == 0:
                    zero_bill_reasons.append('zero_billed_usd')

            exclusion_reasons = _dedupe([
                *trial_blockers,
                *provider_trial_blockers,
                *uncertainty_reasons,
                *contradiction_reasons,
                *zero_bill_reasons,
            ])

            if contradiction_reasons:
                status = 'contradictory'
            elif uncertainty_reasons:
                status = 'uncertain'
            elif exclusion_reasons:
                status = 'excluded'
            else:
                status = 'eligible'

            unknown_share = (
                Decimal(row['unknown']) / row['observations'] if row['observations'] > 0 else None
            )
            trial_block = dict(
                accesses=row['accesses'],
                observations=row['observations'],
                shortfall=row['shortfall'],
                insufficient=row['insufficient'],
                truncated=row['truncated'],
                checks=row['checks'],
                passed=row['passed'],
                unknown=row['unknown'],
                unknown_share=_q_ratio(unknown_share) if unknown_share is not None else None,
                success_rate=_q_ratio(Decimal(row['passed']) / row['checks']) if row['checks'] > 0 else None,
                errors=dict(row['errors']),
                latency_ms=dict(row['latency_ms']),
                observed_body_bytes=observed_bytes,
            )

            entry_out = dict(
                alias=alias,
                order=order,
                status=status,
                trial=trial_block,
                declared=declared_block,
                bill=bill_block,
                actual=actual_block,
                overhead=overhead_block,
                uncertainty_reasons=_dedupe(uncertainty_reasons),
                contradiction_reasons=_dedupe(contradiction_reasons),
                exclusion_reasons=exclusion_reasons,
                cautions=_dedupe(cautions),
            )
            provider_results.append(entry_out)

            if status == 'eligible':
                internal_eligible.append(dict(
                    alias=alias,
                    order=order,
                    accesses=row['accesses'],
                    observations=row['observations'],
                    _passed=row['passed'],
                    _checks=row['checks'],
                    _observed_bytes=observed_bytes,
                    _billed_bytes=bill['billed_bytes'],
                    _billed_usd=bill['billed_usd'],
                    _unknown_share=unknown_share,
                    actual_cost_usd=actual_block['cost_usd'],
                    actual_cost_per_success_usd=actual_block['cost_per_success_usd'],
                    declared_body_cost_per_success_usd=declared_block['body_cost_per_success_usd'],
                    overhead_bytes=overhead_block['overhead_bytes'],
                    overhead_percent=overhead_block['overhead_percent'],
                ))

        # Equal conditions and denominators verification across eligible providers.
        ranking_blockers = list(trial_blockers)
        equal_access_counts = None
        max_unknown_gap = None
        reliability_pairs_comparable = None

        if len(internal_eligible) >= 2:
            equal_access_counts = (
                len({p['accesses'] for p in internal_eligible}) == 1
                and all(p['accesses'] == p['observations'] for p in internal_eligible)
            )
            if not equal_access_counts:
                ranking_blockers.append('unequal_access_counts')

            shares = [p['_unknown_share'] for p in internal_eligible]
            gap_dec = max(shares) - min(shares)
            max_unknown_gap = _q_ratio(gap_dec)
            if gap_dec > UNKNOWN_GAP:
                ranking_blockers.append('unknown_share_differs')

            rel = trial_data['reliability']
            elig_aliases = {p['alias'] for p in internal_eligible}
            bad_pair = any(
                pair['a'] in elig_aliases
                and pair['b'] in elig_aliases
                and pair['status'] == 'not_comparable'
                for pair in rel['comparisons']
            )
            reliability_pairs_comparable = not bad_pair
            if bad_pair:
                ranking_blockers.append('reliability_not_comparable')

        ranking_blockers = _dedupe(ranking_blockers)
        equal_conditions = dict(
            trial_completed=trial_data['state'] == 'completed',
            trial_comparable=bool(trial_data['comparable']),
            full_progress=(
                not trial_data['incomplete']
                and progress['checked'] == progress['total'] == planned
                and progress['skipped'] == 0
            ),
            equal_access_counts_eligible=equal_access_counts,
            max_unknown_share_gap=max_unknown_gap,
            reliability_pairs_comparable=reliability_pairs_comparable,
            blockers=ranking_blockers,
        )

        excluded_summary = [
            dict(alias=p['alias'], order=p['order'], status=p['status'], reasons=list(p['exclusion_reasons']))
            for p in provider_results
            if p['status'] != 'eligible'
        ]

        if ranking_blockers:
            ranking = dict(
                state='not_comparable',
                basis='actual_cost_per_success_usd',
                ties_present=False,
                reasons=ranking_blockers,
                ordered=[],
                excluded=excluded_summary,
            )
        elif len(internal_eligible) < 2:
            ranking = dict(
                state='insufficient_eligible',
                basis='actual_cost_per_success_usd',
                ties_present=False,
                reasons=['fewer_than_two_eligible'],
                ordered=[],
                excluded=excluded_summary,
            )
        else:
            sorted_elig = sorted(
                internal_eligible,
                key=cmp_to_key(lambda a, b: _compare_per_success(a, b) or (a['order'] - b['order'])),
            )
            best = sorted_elig[0]
            best_usd = best['_billed_usd']
            best_passed = best['_passed']

            # Assign standard competition ranks (1, 1, 3) on exact rational equality.
            ranks = []
            for idx, item in enumerate(sorted_elig):
                if idx == 0:
                    ranks.append(1)
                elif _compare_per_success(sorted_elig[idx - 1], item) == 0:
                    ranks.append(ranks[-1])
                else:
                    ranks.append(idx + 1)

            rank_counts = {}
            for r in ranks:
                rank_counts[r] = rank_counts.get(r, 0) + 1
            ties_present = any(cnt > 1 for cnt in rank_counts.values())

            ordered = []
            for item, r in zip(sorted_elig, ranks):
                delta = (item['_billed_usd'] / item['_passed']) - (best_usd / best_passed)
                ratio = (item['_billed_usd'] * best_passed) / (best_usd * item['_passed'])
                ordered.append(dict(
                    rank=r,
                    tied=rank_counts[r] > 1,
                    alias=item['alias'],
                    order=item['order'],
                    passed=item['_passed'],
                    checks=item['_checks'],
                    observations=item['observations'],
                    observed_body_bytes=item['_observed_bytes'],
                    billed_bytes=item['_billed_bytes'],
                    actual_cost_usd=item['actual_cost_usd'],
                    actual_cost_per_success_usd=item['actual_cost_per_success_usd'],
                    declared_body_cost_per_success_usd=item['declared_body_cost_per_success_usd'],
                    overhead_bytes=item['overhead_bytes'],
                    overhead_percent=item['overhead_percent'],
                    delta_vs_lowest_per_success_usd=_q_cost(delta),
                    ratio_vs_lowest=_q_ratio(ratio),
                ))

            ranking = dict(
                state='ranked',
                basis='actual_cost_per_success_usd',
                ties_present=ties_present,
                reasons=[],
                ordered=ordered,
                excluded=excluded_summary,
            )

    return dict(
        schema=SCHEMA,
        trial_export_sha256=trial_sha256,
        cost_basis=dict(
            observed_bodies=trial_data['cost_basis'],
            actual='exclusive_trial_bill',
        ),
        trial=dict(
            state=trial_data['state'],
            sample=trial_data['sample'],
            provider_count=provider_count,
            comparable=bool(trial_data['comparable']),
            incomplete=bool(trial_data['incomplete']),
            insufficient_cells=trial_data['insufficient_cells'],
            has_rates=bool(trial_data['has_rates']),
            progress=dict(progress),
            period=dict(start=trial_period['start'], end=trial_period['end']),
            period_source='trial_export' if timed else 'bills_only_unverified',
            duration_ms=trial_data.get('duration_ms'),
        ),
        equal_conditions=equal_conditions,
        providers=provider_results,
        ranking=ranking,
        limits=[*LIMITS, 'trial_period_export_matched' if timed else 'trial_period_bills_only_unverified'],
    )


# --------------------------------------------------------------------------- HTML

_REASON_LABELS_RU = {
    'trial_not_completed': 'проба не завершена (state != completed)',
    'trial_incomplete': 'проба неполная',
    'trial_not_comparable': 'проба несопоставима',
    'insufficient_sample': 'неполная выборка провайдера',
    'truncated_history': 'история провайдера усечена',
    'zero_observations': 'ноль наблюдений',
    'zero_checks': 'ноль определённых проверок',
    'zero_passed': 'ноль успешных проверок',
    'zero_observed_bytes': 'ноль байт полезного тела',
    'missing_bill': 'нет счёта за пробу',
    'bill_not_exclusive': 'счёт относится не только к этой пробе',
    'period_mismatch': 'период счёта не совпадает с периодом пробы',
    'period_disjoint': 'период счёта не пересекается с периодом пробы',
    'billed_below_observed_body_bytes': 'оплачено меньше байт, чем зафиксировано в телах ответов',
    'declared_rate_mismatch': 'заявленный тариф в выгрузке и в файле счетов расходится',
    'zero_billed_bytes': 'ноль оплаченных байт',
    'zero_billed_usd': 'нулевая сумма счёта',
    'unequal_access_counts': 'неравное число доступов или повторное использование доступов',
    'unknown_share_differs': 'разница доли неопределённых исходов > 0.2',
    'reliability_not_comparable': 'пара несопоставима по надёжности (разная доля неизвестных исходов)',
    'fewer_than_two_eligible': 'менее двух провайдеров, допущенных к ранжированию',
    'nonzero_bill_at_zero_declared_rate': 'ненулевой счёт при нулевом заявленном тарифе',
}

_STATUS_LABELS_RU = {
    'eligible': 'допущен к ранжированию',
    'excluded': 'исключён из ранжирования',
    'uncertain': 'неопределённость счёта',
    'contradictory': 'противоречивые данные',
}


def _ru_reason(code):
    return _REASON_LABELS_RU.get(code, code)


def _cell(value):
    return '—' if value is None else str(value)


def html(result):
    """Self-contained printable Russian comparison report without routing advice."""
    parts = [
        '<!doctype html><html lang="ru"><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        '<title>Сравнение фактической стоимости провайдеров</title>',
        '<style>body{font:16px/1.5 system-ui;max-width:74rem;margin:2em auto;padding:0 1em}'
        'table{border-collapse:collapse;width:100%;font-size:.875em;margin-bottom:1.5em}'
        'td,th{padding:.45em;border-bottom:1px solid #ccc;text-align:left;vertical-align:top}'
        'h2,h3{break-after:avoid}tr{break-inside:avoid}code{font-size:.9em}'
        '.num{font-variant-numeric:tabular-nums}</style><body>',
        '<h1>Сравнение фактической стоимости провайдеров</h1>',
    ]

    def table(headers, rows):
        parts.append('<table><thead><tr>' + ''.join(f'<th>{escape(h)}</th>' for h in headers) + '</tr></thead><tbody>')
        for row in rows:
            parts.append('<tr>' + ''.join(f'<td class="num">{escape(str(c))}</td>' for c in row) + '</tr>')
        parts.append('</tbody></table>')

    tr = result['trial']
    eq = result['equal_conditions']
    parts.append(
        f"<p>SHA-256 выгрузки пробы: <code>{escape(result['trial_export_sha256'])}</code><br>"
        f"Состояние пробы: <strong>{escape(tr['state'])}</strong> · "
        f"Провайдеров: {tr['provider_count']} · Выборка: {tr['sample']}</p>"
    )
    if tr['period_source'] == 'trial_export':
        parts.append(f"<p>Период пробы совпадает с выгрузкой. Длительность {tr['duration_ms']} мс.</p>")
    else:
        parts.append('<p>Период пробы указан только в файле счетов. В выгрузке нет времени для сверки.</p>')

    parts.append('<h2>Проверка равных условий и знаменателей</h2>')
    table(
        ['Критерий', 'Значение'],
        [
            ['Проба завершена (completed)', 'да' if eq['trial_completed'] else 'нет'],
            ['Выборки сопоставимы', 'да' if eq['trial_comparable'] else 'нет'],
            ['Полный прогресс без пропусков', 'да' if eq['full_progress'] else 'нет'],
            ['Равное число доступов у допущенных', _cell(
                'да' if eq['equal_access_counts_eligible'] is True
                else 'нет' if eq['equal_access_counts_eligible'] is False else None
            )],
            ['Макс. разброс доли неизвестных исходов', _cell(eq['max_unknown_share_gap'])],
            ['Пары сопоставимы по надёжности', _cell(
                'да' if eq['reliability_pairs_comparable'] is True
                else 'нет' if eq['reliability_pairs_comparable'] is False else None
            )],
            ['Блокирующие причины', ', '.join(_ru_reason(r) for r in eq['blockers']) or 'нет'],
        ],
    )

    parts.append('<h2>Сводка по провайдерам</h2>')
    table(
        [
            'Провайдер', 'Статус', 'Успех / Проверки / Набл.',
            'Тело, байт', 'Счёт, байт', 'Накладные, байт (%)',
            'Заявл. тариф, $/ГБ', 'Заявл. тело за успех, $',
            'Счёт, $', 'Факт. за успех, $', 'Эфф. $/ГБ (счёт)',
            'Эфф. $/ГБ (тело)', 'Цена накладных, $', 'Отклонение счёта от тарифа, $',
            'Причины / примечания',
        ],
        [
            [
                p['alias'],
                _STATUS_LABELS_RU.get(p['status'], p['status']),
                f"{p['trial']['passed']} / {p['trial']['checks']} / {p['trial']['observations']}",
                p['trial']['observed_body_bytes'],
                _cell(p['bill']['billed_bytes']),
                (
                    f"{p['overhead']['overhead_bytes']} ({_cell(p['overhead']['overhead_percent'])}%)"
                    if p['overhead']['overhead_bytes'] is not None else '—'
                ),
                _cell(p['declared']['rate_usd_per_gb']),
                _cell(p['declared']['body_cost_per_success_usd']),
                _cell(p['actual']['cost_usd']),
                _cell(p['actual']['cost_per_success_usd']),
                _cell(p['actual']['effective_usd_per_billed_gb']),
                _cell(p['actual']['effective_usd_per_observed_gb']),
                _cell(p['overhead']['traffic_overhead_cost_at_declared_rate_usd']),
                _cell(p['overhead']['billing_variance_vs_declared_rate_usd']),
                ', '.join(_ru_reason(r) for r in [*p['exclusion_reasons'], *p['cautions']]) or '—',
            ]
            for p in result['providers']
        ],
    )

    rk = result['ranking']
    parts.append('<h2>Ранжирование по фактической стоимости успеха</h2>')
    if rk['state'] == 'ranked':
        table(
            [
                'Место', 'Провайдер', 'Успех', 'Тело, байт', 'Счёт, байт',
                'Факт. за успех, $', 'Заявл. тело за успех, $', 'Накладные, %',
                'Разница с мин., $', 'Отношение к мин.',
            ],
            [
                [
                    f"{row['rank']}{' (ничья)' if row['tied'] else ''}",
                    row['alias'],
                    row['passed'],
                    row['observed_body_bytes'],
                    row['billed_bytes'],
                    row['actual_cost_per_success_usd'],
                    _cell(row['declared_body_cost_per_success_usd']),
                    _cell(row['overhead_percent']),
                    row['delta_vs_lowest_per_success_usd'],
                    row['ratio_vs_lowest'],
                ]
                for row in rk['ordered']
            ],
        )
    else:
        reasons_text = ', '.join(_ru_reason(r) for r in rk['reasons']) or rk['state']
        parts.append(f"<p>Ранжирование не выполнено ({escape(rk['state'])}): {escape(reasons_text)}.</p>")

    if rk['excluded']:
        parts.append('<h3>Исключённые провайдеры</h3>')
        table(
            ['Провайдер', 'Статус', 'Причины исключения'],
            [
                [
                    e['alias'],
                    _STATUS_LABELS_RU.get(e['status'], e['status']),
                    ', '.join(_ru_reason(r) for r in e['reasons']) or '—',
                ]
                for e in rk['excluded']
            ],
        )

    parts.append(
        '<p>Расчёты выполнены в точной десятичной арифметике (1 ГБ = 1 000 000 000 байт). '
        'Заявленная стоимость учитывает только полезное тело ответов. Фактическая стоимость '
        'используется только при явной привязке к SHA-256 выгрузки, совпадении периода и '
        'подтверждении исключительности счёта для данной пробы. Отчёт носит описательный '
        'характер и не содержит рекомендаций по маршрутизации или выбору провайдера.</p></body></html>'
    )
    return project_sign.sign('\n'.join(parts) + '\n', 'ru', link=False)


# --------------------------------------------------------------------------- tariff scenarios

TARIFFS_SCHEMA = 'provider-tariffs/1'
FORECAST_SCHEMA = 'provider-cost-forecast/1'
SCENARIOS = ('low', 'expected', 'high')
_CURRENCY_DIGITS = {
    **dict.fromkeys('USD EUR GBP CHF CAD AUD NZD HKD SGD CNY INR RUB UAH KZT PLN CZK SEK NOK DKK BRL TRY AED'.split(), 2),
    'JPY': 0, 'KRW': 0, 'KWD': 3, 'BHD': 3,
}


def _tariff_specs(data, providers):
    _require(_fields(data, {'schema', 'provider', 'days', 'plans'}, {'observations_per_day'})
             and data['schema'] == TARIFFS_SCHEMA, 'invalid_tariffs')
    _require(data['provider'] in [p['alias'] for p in providers], 'invalid_tariff_provider')
    _require(_int(data['days'], 1, 366), 'invalid_tariff_days')
    daily = data.get('observations_per_day')
    if daily is not None:
        _require(_fields(daily, SCENARIOS)
                 and all(_int(daily[k], 0, 10**9) for k in SCENARIOS)
                 and daily['low'] < daily['expected'] < daily['high'], 'invalid_workload')
    plans = data['plans']
    _require(isinstance(plans, list) and 2 <= len(plans) <= 32, 'invalid_tariffs')
    specs = []
    for i, plan in enumerate(plans, 1):
        _require(_fields(plan, {'currency', 'period_days', 'base_fee', 'minimum', 'included_gb', 'tiers'}),
                 'invalid_tariff')
        currency = plan['currency']
        _require(type(currency) is str and currency in _CURRENCY_DIGITS, 'invalid_currency')
        _require(_int(plan['period_days'], 1, 366), 'invalid_tariff_days')
        tiers = plan['tiers']
        _require(isinstance(tiers, list) and 1 <= len(tiers) <= 16, 'invalid_tiers')
        bands = []
        previous = Decimal(0)
        for j, tier in enumerate(tiers):
            _require(_fields(tier, {'up_to_gb', 'per_gb'}), 'invalid_tiers')
            end = tier['up_to_gb']
            if j == len(tiers) - 1:
                _require(end is None, 'invalid_tiers')
            else:
                end = _money_str(end, _USD_RE, 'invalid_tiers')
                _require(end > previous, 'invalid_tiers')
                previous = end
            bands.append((end, _money_str(tier['per_gb'], _RATE_RE, 'invalid_tiers')))
        specs.append(dict(
            alias=f'plan-{i}', currency=currency, period_days=plan['period_days'],
            base_fee=_money_str(plan['base_fee'], _USD_RE, 'invalid_tariff'),
            minimum=_money_str(plan['minimum'], _USD_RE, 'invalid_tariff'),
            included_gb=_money_str(plan['included_gb'], _USD_RE, 'invalid_tariff'),
            tiers=bands,
        ))
    return specs


def _estimate_gb(amount):
    # Three significant digits for a workload extrapolation, never used in billing.
    return _fmt(amount.quantize(Decimal(1).scaleb(amount.adjusted() - 2), rounding=ROUND_HALF_UP))


def _tariff_period(spec, volume, denominator, days, count):
    # volume / denominator is projected GB. Keep the denominator through the
    # tier splits and fee comparison so a recurring fraction cannot cross a tier.
    excess = max(Decimal(0), volume - spec['included_gb'] * denominator)
    charge = start = Decimal(0)
    for end, rate in spec['tiers']:
        stop = excess if end is None else min(excess, end * denominator)
        charge += (stop - start) * rate
        if stop == excess:
            break
        start = stop
    before_floor = spec['base_fee'] * denominator + charge
    due = max(spec['minimum'] * denominator, before_floor)
    step = Decimal(1).scaleb(-_CURRENCY_DIGITS[spec['currency']])
    total = (due / denominator).quantize(step, rounding=ROUND_HALF_UP)
    return dict(
        days_used=days, periods=count, estimated_gb=_estimate_gb(volume / denominator),
        overage_gb=_estimate_gb(excess / denominator), minimum_applied=due > before_floor,
        overage_charge=_fmt((charge / denominator).quantize(step, rounding=ROUND_HALF_UP)),
        payable_per_period=_fmt(total),
    )


def _tariff_price(spec, days, daily_bytes, observations):
    full, last = divmod(days, spec['period_days'])
    segments = [
        _tariff_period(spec, daily_bytes * length, observations * GB, length, count)
        for length, count in ((spec['period_days'], full), (last, 1)) if length
    ]
    total = sum(Decimal(s['payable_per_period']) * s['periods'] for s in segments)
    return dict(total=_fmt(total), segments=segments)


def _tariff_groups(plans, available):
    groups = []
    for currency in sorted({p['currency'] for p in plans}):
        group = [p for p in plans if p['currency'] == currency]
        lowest = {}
        if not available:
            state = 'insufficient_data'
        elif len(group) < 2:
            state = 'single_plan'
        else:
            for key in SCENARIOS:
                totals = {p['alias']: Decimal(p['prices'][key]['total']) for p in group}
                best = min(totals.values())
                lowest[key] = [alias for alias, amount in totals.items() if amount == best]
                for p in group:
                    p['prices'][key]['above_lowest'] = _fmt(totals[p['alias']] - best)
            same = all(row == lowest['expected'] for row in lowest.values())
            state = ('same_lowest' if len(lowest['expected']) == 1 else 'tie') if same else 'load_sensitive'
        groups.append(dict(currency=currency, state=state, lowest=lowest))
    return groups


def forecast(comparison, tariffs, reliability):
    """Use one validated trial provider's attributed volume for every candidate."""
    specs = _tariff_specs(tariffs, comparison['providers'])
    source = next(p for p in comparison['providers'] if p['alias'] == tariffs['provider'])
    observations = source['trial']['observations']
    days, daily = tariffs['days'], tariffs.get('observations_per_day')
    blockers = [r for r in source['exclusion_reasons'] if r != 'zero_billed_usd']
    if daily is None:
        blockers.append('missing_workload')
    billed = source['bill']['billed_bytes'] if source['actual']['attribution'] == 'attributed' else None
    warnings = list(reliability['rows'][source['order'] - 1]['warnings'])
    if comparison['trial']['period_source'] != 'trial_export':
        warnings.append('unverified_period')
    elif comparison['trial']['duration_ms'] < report.SHORT_SPAN_SECONDS * 1000:
        warnings.append('short_span')
    if daily and observations and daily['expected'] * days > observations * 100:
        warnings.append('large_extrapolation')
    confidence = 'unavailable' if blockers else ('low' if warnings else 'limited')
    plans, workloads = [], {}
    with localcontext() as context:
        context.prec = 64
        if not blockers:
            for key in SCENARIOS:
                count = daily[key] * days
                workloads[key] = dict(observations=count, estimated_gb=_estimate_gb(
                    Decimal(billed) * count / (observations * GB)))
        for spec in specs:
            period = spec['period_days']
            periods = (days + period - 1) // period
            prices = {}
            for key in workloads:
                prices[key] = _tariff_price(spec, days, Decimal(billed) * daily[key], observations)
            plans.append(dict(
                alias=spec['alias'], currency=spec['currency'], period_days=period,
                periods=periods, paid_days=periods * period, base_fee=_fmt(spec['base_fee']),
                minimum=_fmt(spec['minimum']), included_gb=_fmt(spec['included_gb']),
                tiers=[dict(up_to_gb=None if end is None else _fmt(end), per_gb=_fmt(rate))
                       for end, rate in spec['tiers']],
                committed_minimum=_tariff_price(spec, days, Decimal(0), 1)['total'],
                prices=prices,
            ))
        groups = _tariff_groups(plans, not blockers)
    return dict(
        schema=FORECAST_SCHEMA, trial_export_sha256=comparison['trial_export_sha256'],
        source=dict(provider=source['alias'], observations=observations, billed_bytes=billed,
                    observed_body_bytes=source['trial']['observed_body_bytes'],
                    unknown=source['trial']['unknown'], attribution=source['actual']['attribution'],
                    period_source=comparison['trial']['period_source']),
        days=days, observations_per_day=daily, workloads=workloads, confidence=confidence,
        blockers=blockers, cautions=_dedupe(warnings), plans=plans, groups=groups,
        assumptions=['one_trial', 'same_billing_basis', 'uniform_daily_demand',
                     'whole_periods_no_rollover', 'no_currency_conversion', 'no_extra_taxes_or_fees'],
    )


_FORECAST_RU = {
    'missing_workload': 'задайте три значения observations_per_day',
    'few_checks': 'мало проверок с определённым результатом',
    'no_checks': 'нет проверок с определённым результатом',
    'many_unknown': 'много неопределённых результатов',
    'single_access': 'всего один доступ',
    'dominant_access': 'большинство наблюдений относится к одному доступу',
    'short_span': 'замеры охватывают меньше часа',
    'unverified_period': 'время пробы указано только в файле счетов',
    'large_extrapolation': 'ожидаемая нагрузка превышает выборку более чем в 100 раз',
    'unavailable': 'недостаточно данных', 'low': 'низкое', 'limited': 'ограниченное',
    'single_plan': 'для сравнения в этой валюте нужен второй тариф',
    'same_lowest': 'один тариф дешевле во всех трёх сценариях',
    'tie': 'несколько тарифов делят первое место во всех трёх сценариях',
    'load_sensitive': 'выбор зависит от нагрузки',
}


def forecast_text(result):
    src = result['source']
    lines = [
        f"Тарифы на {result['days']} дн. по пробе {src['provider']}",
        f"Наблюдений {src['observations']}, из них неопределённых {src['unknown']}. "
        f"Байт в телах ответов {src['observed_body_bytes']}, по счёту {_cell(src['billed_bytes'])}.",
        f"Доверие к прогнозу — {_FORECAST_RU[result['confidence']]}.",
    ]
    for reason in result['blockers'] + result['cautions']:
        lines.append('• ' + _FORECAST_RU.get(reason, _ru_reason(reason)))
    if result['blockers']:
        lines.append('Показана только обязательная плата за весь срок. Выбор тарифа недоступен.')
    else:
        lines.append('Сценарии по порядку — малая, ожидаемая и высокая нагрузка.')
        lines.append('Наблюдений в день — ' + ' / '.join(str(result['observations_per_day'][k]) for k in SCENARIOS))
        lines.append('Объём за срок, ГБ ≈ ' + ' / '.join(result['workloads'][k]['estimated_gb'] for k in SCENARIOS))
    for group in result['groups']:
        currency = group['currency']
        lines.append(f"\n{currency} · обязательная плата и оценка за весь срок")
        for plan in result['plans']:
            if plan['currency'] != currency:
                continue
            lines.append(f"{plan['alias']} · {plan['periods']} × {plan['period_days']} дн. · "
                         f"включено {plan['included_gb']} ГБ за период · минимум за срок {plan['committed_minimum']}")
            prices = plan['prices']
            if prices:
                lines.append('  Итого ≈ ' + ' / '.join(prices[k]['total'] for k in SCENARIOS))
                if group['lowest']:
                    lines.append('  Разница с самым дешёвым тарифом при ожидаемой нагрузке ≈ '
                                 + prices['expected']['above_lowest'])
        if group['lowest']:
            lines.append('Дешевле по сценариям — ' + ' / '.join(', '.join(group['lowest'][k]) for k in SCENARIOS))
        if group['state'] != 'insufficient_data':
            lines.append(_FORECAST_RU[group['state']].capitalize() + '.')
    lines.extend(['', 'Оценка по одной пробе при равномерной нагрузке и одинаковом учёте трафика.',
                  'Каждый начатый период оплачивается целиком. Остатки пакета сгорают.',
                  'Конвертация, дополнительные сборы и налоги не учтены. Платежи не выполняются.'])
    return '\n'.join(lines) + '\n'


# --------------------------------------------------------------------------- CLI

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid('invalid_arguments')


def _parser(prog='python -m proxy_workbench.provider_cost'):
    parser = _Parser(prog=prog, description=__doc__, allow_abbrev=False)
    parser.add_argument('--trial', required=True, metavar='PATH',
                        help='saved provider-trial-export/1 or /2 JSON')
    parser.add_argument('--bills', required=True, metavar='PATH',
                        help='local provider-trial-bills/1 JSON bound to the trial export SHA-256')
    parser.add_argument('--tariffs', metavar='PATH',
                        help='model local provider-tariffs/1 plans for one provider instead of comparing invoices')
    parser.add_argument('--text', action='store_true',
                        help='print readable tariff summary to stdout (use --output to also save JSON)')
    parser.add_argument('--output', metavar='NEW_FILE', help='write JSON report to a new local file instead of stdout')
    parser.add_argument('--html', metavar='NEW_FILE', help='write standalone Russian HTML report to a new local file')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        _require(not args.text or args.tariffs is not None, 'invalid_arguments')
        trial_raw = _raw(args.trial, TRIAL_LIMIT)
        trial_sha256 = hashlib.sha256(trial_raw).hexdigest()
        trial_data = _parse_json(trial_raw, invalid_code='invalid_trial')

        bills_raw = _raw(args.bills, BILLS_LIMIT)
        bills_data = _parse_json(bills_raw, invalid_code='invalid_bills')

        result = compare(trial_data, bills_data, trial_sha256=trial_sha256)
        if args.tariffs is not None:
            tariffs = _parse_json(_raw(args.tariffs, BILLS_LIMIT), invalid_code='invalid_tariffs')
            result = forecast(result, tariffs, trial_data['reliability'])
        text = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'

        files = []
        if args.output is not None:
            files.append((_path(args.output), text))
        if args.html is not None:
            printable = html(result) if args.tariffs is None else (
                '<!doctype html><html lang="ru"><meta charset="utf-8">'
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'">'
                '<title>Расчёт тарифов</title><body><pre>' + escape(forecast_text(result)) + '</pre></body></html>\n'
            )
            files.append((_path(args.html), printable))
        _require(
            len({p.resolve() for p, _ in files}) == len(files)
            and all(not p.exists() and p.parent.is_dir() for p, _ in files),
            'invalid_destination',
        )
        for path, body in files:
            write_new_file(path, body)
        if args.text:
            sys.stdout.write(forecast_text(result))
        elif args.output is None:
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
