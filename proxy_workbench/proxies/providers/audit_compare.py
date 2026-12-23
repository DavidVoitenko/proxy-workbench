"""Compare two saved provider-audit/1 results offline, only where they are comparable."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, localcontext
from html import escape
import json
import re
import sys

from ..own import history
from proxy_workbench.base import project_sign
from . import audit, report
from proxy_workbench.sites.regions.redirect_compare import write_new_file


SCHEMA = 'provider-audit-compare/1'
SOURCE = 'provider-audit/1'
INPUT_LIMIT = 256 * 1024
DAY = 86400
MAX_ORDERED = 1_000_000
PLANS = ('per_gb', 'per_ip', 'unlimited')
EVIDENCE = ('state', 'observations', 'accesses', 'passed', 'errors', 'response_body_bytes', 'oldest_at',
            'newest_at', 'shortfall', 'truncated')
BASE_LIMITS = ['sample_not_inventory', 'check_bodies_exclude_gateway_and_overhead',
               'manual_counters_same_scope_required', 'estimates_not_refund_decisions']
INVOICE_LIMIT = 'invoice_detail_unverified'
ITEM_REQUIRED = {'provider_index', 'ordered', 'purchased_at', 'sample', 'profiles', 'unsampled_entries',
                 'entries_with_proxy_error'}
ITEM_OPTIONAL = {'refund_until', 'renewal_at', 'refund_traffic', 'usage', 'forecast', 'invoice', 'overuse_alert'}
REFUND_STATES = ('at_or_above', 'below_at_period_end', 'unknown')
INVOICE_STATES = ('no_rows', 'no_gateway_usage', 'period_mismatch', 'incomplete_quantity', 'compared')
INVOICE_REASONS = ('equal', 'detail_differs_from_terms_billed', 'detail_usd_differs_from_terms',
                   'not_above_failed_bytes', 'binary_decimal_unit_ratio', 'unexplained')
INVOICE_BASE = {'state', 'rows', 'start', 'end', 'invoice_bytes', 'invoice_usd', 'rows_without_quantity', 'reasons'}
LIMITS = ['matches_confirmed_by_operator', 'sides_validated_not_reverified_against_sources',
          'changes_are_after_minus_before', 'differences_are_not_findings']
_MATCH = re.compile(r'([1-9]):([1-9])')
_MONEY = re.compile(r'[0-9]{1,16}(?:\.[0-9]{1,6})?')

Invalid = audit.Invalid
_require = audit._require
_integer = audit._integer


# --------------------------------------------------------------------------- validation

def _percent(part, whole):
    if not whole:
        return None
    return str((Decimal(part) * 100 / whole).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def _canonical_money(value):
    return isinstance(value, str) and bool(_MONEY.fullmatch(value)) and audit._money(Decimal(value)) == value


def _evidence(cell, purchased, start, end, cap):
    """One sample cell. Recompute its state so no other value can pass."""
    _require(isinstance(cell, dict) and set(cell) == set(EVIDENCE) and isinstance(cell['errors'], dict)
             and set(cell['errors']) == set(audit.ERRORS)
             and all(_integer(cell[k]) for k in ('observations', 'accesses', 'passed', 'response_body_bytes', 'shortfall'))
             and all(_integer(cell['errors'][k]) for k in audit.ERRORS) and type(cell['truncated']) is bool)
    count = cell['observations']
    _require(count <= cap and cell['shortfall'] == cap - count
             and cell['passed'] + sum(cell['errors'].values()) == count
             and int(count > 0) <= cell['accesses'] <= count <= cell['accesses'] * history.MAX_HISTORY
             and cell['response_body_bytes'] <= count * 2**40)
    first, last = cell['oldest_at'], cell['newest_at']
    if count:
        _require(history._number(first) and history._number(last) and start <= first <= last <= end
                 and (count != 1 or first == last))
    else:
        _require(first is None and last is None and not cell['truncated'])
    _require(audit._evidence(dict(cell, traffic_bytes=cell['response_body_bytes']), purchased) == cell)


def _sample(item, sample, start, end):
    purchased, profiles, total = item['purchased_at'], item['profiles'], item['sample']
    _require(isinstance(profiles, list) and 1 <= len(profiles) <= report.MAX_PROFILES)
    for index, cell in enumerate(profiles, 1):
        _require(isinstance(cell, dict) and type(cell.get('profile_index')) is int and cell['profile_index'] == index)
        _evidence({k: v for k, v in cell.items() if k != 'profile_index'}, purchased, start, end, sample)
    _evidence(total, purchased, start, end, sample * len(profiles))
    active = [c for c in profiles if c['observations']]
    _require(all(total[k] == sum(c[k] for c in profiles) for k in ('observations', 'passed', 'response_body_bytes'))
             and all(total['errors'][k] == sum(c['errors'][k] for c in profiles) for k in audit.ERRORS)
             and max(c['accesses'] for c in profiles) <= total['accesses'] <= sum(c['accesses'] for c in profiles)
             and total['truncated'] == any(c['truncated'] for c in profiles)
             and total['oldest_at'] == min((c['oldest_at'] for c in active), default=None)
             and total['newest_at'] == max((c['newest_at'] for c in active), default=None))


def _deadline(value, purchased, now):
    _require(isinstance(value, dict) and set(value) == {'at', 'reached', 'seconds_left'}
             and _integer(value['at'], purchased + 1, audit.MAX_DATE) and value['reached'] is (now >= value['at'])
             and _integer(value['seconds_left'], 0, audit.MAX_DATE)
             and value['seconds_left'] == max(0, value['at'] - int(now)))


def _usage(value, purchased, now):
    """Rebuild the entered counters and require the audit's own arithmetic to reproduce every field."""
    _require(isinstance(value, dict) and all(isinstance(value.get(k, ''), str) for k in ('billed_usd', 'rate_usd_per_gb')))
    spec = {k: value[k] for k in ('start', 'end', 'uploaded_bytes', 'downloaded_bytes', 'billed_bytes')}
    if value['failed_bytes'] is not None:
        spec['failed_bytes'] = value['failed_bytes']
    spec.update({k: value[k] for k in ('billed_usd', 'rate_usd_per_gb') if k in value})
    _require(audit._usage(spec, purchased, now) == value)


def _forecast(value, ordered):
    rates = value['rates_usd']
    _require(isinstance(rates, dict) and set(rates) <= set(PLANS) and all(isinstance(v, str) for v in rates.values()))
    spec = {k: value[k] for k in ('days', 'sample_runs', 'sample_bytes', 'runs')}
    spec.update(rates)
    _require(audit._forecast(spec, ordered) == value)


def _refund(item, now):
    value = item['refund_traffic']
    _require(isinstance(value, dict) and set(value) == {'exclusive_limit_bytes', 'state'}
             and _integer(value['exclusive_limit_bytes'], 1) and value['state'] in REFUND_STATES)
    usage, state = item.get('usage'), 'unknown'
    limit = item['refund_until']['at'] if 'refund_until' in item else now
    if usage and usage['end'] <= limit:
        if usage['billed_bytes'] >= value['exclusive_limit_bytes']:
            state = 'at_or_above'
        elif usage['start'] == item['purchased_at']:
            state = 'below_at_period_end'
    _require(value['state'] == state)


def _invoice(value, usage):
    _require(isinstance(value, dict) and value.get('state') in INVOICE_STATES and isinstance(value.get('reasons'), list))
    state, reasons = value['state'], value['reasons']
    if state == 'no_rows':
        _require(set(value) == {'state', 'rows', 'reasons'} and _integer(value['rows'], 0, 0) and reasons == [])
        return 0
    known, usd = value['invoice_bytes'], value['invoice_usd']
    _require(_integer(value['rows'], 1, audit.INVOICE_MAX_ROWS) and _integer(value['start']) and _integer(value['end'])
             and value['start'] < value['end'] and _integer(value['rows_without_quantity'], 0, value['rows'])
             and (known is None) == (value['rows_without_quantity'] > 0) and (known is None or _integer(known))
             and (usd is None or _canonical_money(usd)))
    if state == 'no_gateway_usage':
        _require(usage is None and set(value) == INVOICE_BASE and reasons == [])
        return value['rows']
    extra = {'gap_seconds', 'outside_seconds'}
    _require(usage is not None and _integer(value['gap_seconds']) and _integer(value['outside_seconds']))
    exact = not value['gap_seconds'] and not value['outside_seconds']
    if state == 'period_mismatch':
        _require(set(value) == INVOICE_BASE | extra and reasons == ['period_mismatch'] and not exact)
    elif state == 'incomplete_quantity':
        _require(set(value) == INVOICE_BASE | extra and reasons == ['missing_quantity'] and exact and known is None
                 and (value['start'], value['end']) == (usage['start'], usage['end']))
    else:
        local = usage['gateway_bytes']
        delta = None if known is None else known - local
        _require(set(value) == INVOICE_BASE | extra | {'gateway_bytes', 'invoice_minus_gateway_bytes',
                                                         'difference_percent', 'invoice_minus_terms_billed_bytes'}
                 and exact and known is not None and (value['start'], value['end']) == (usage['start'], usage['end'])
                 and value['gateway_bytes'] == local and value['invoice_minus_gateway_bytes'] == delta
                 and value['difference_percent'] == _percent(delta, local)
                 and value['invoice_minus_terms_billed_bytes'] == known - usage['billed_bytes']
                 and all(isinstance(r, str) for r in reasons)
                 and reasons == [r for r in INVOICE_REASONS if r in reasons]
                 and ('equal' in reasons) == (delta == 0)
                 and ('detail_differs_from_terms_billed' in reasons) == (known != usage['billed_bytes'])
                 and ('unexplained' in reasons) == bool(delta and not {'not_above_failed_bytes',
                                                                       'binary_decimal_unit_ratio'} & set(reasons)))
    return value['rows']


def _check_overuse(item):
    """Recompute alert outcomes before accepting an audit with thresholds."""
    alert = item['overuse_alert']
    _require(isinstance(alert, dict))
    expected = audit.alert_settings({name: alert.get(name)
                                     for name in ('max_excess_bytes', 'max_excess_percent')
                                     if alert.get(name) is not None})
    usage = item.get('usage')
    expected['terms_billed'] = (audit.overuse_check(expected, 'compared', usage['billed_minus_gateway_bytes'],
                                                   usage['gateway_bytes'])
                                if usage else audit.overuse_check(expected, 'no_gateway_usage'))
    if 'invoice' in item:
        invoice = item['invoice']
        expected['invoice_detail'] = audit.overuse_check(expected, invoice['state'],
                                                         invoice.get('invoice_minus_gateway_bytes'),
                                                         invoice.get('gateway_bytes'))
    _require(alert == expected)


def _check(data):
    top = {'schema', 'as_of', 'report_at', 'sample_per_profile', 'providers', 'limits'}
    _require(isinstance(data, dict) and top <= set(data) <= top | {'invoice_rows'} and data['schema'] == SOURCE)
    now, at, sample = data['as_of'], data['report_at'], data['sample_per_profile']
    _require(history._number(now) and history._number(at) and history.WEEK <= at <= now
             and _integer(sample, 1, report.MAX_SAMPLE))
    items, invoiced = data['providers'], 'invoice_rows' in data
    _require(isinstance(items, list) and 1 <= len(items) <= report.MAX_PROVIDERS and all(isinstance(i, dict) for i in items)
             and data['limits'] == BASE_LIMITS + [INVOICE_LIMIT] * invoiced)
    indices = [item.get('provider_index') for item in items]
    _require(all(_integer(i, 1, report.MAX_PROVIDERS) for i in indices) and indices == sorted(set(indices)))
    counts, rows = set(), 0
    for item in items:
        _require(ITEM_REQUIRED <= set(item) <= ITEM_REQUIRED | ITEM_OPTIONAL and ('invoice' in item) == invoiced)
        ordered, purchased = item['ordered'], item['purchased_at']
        _require(_integer(ordered, 1, MAX_ORDERED) and _integer(purchased, 0, now))
        _sample(item, sample, at - history.WEEK, at)
        counts.add(len(item['profiles']))
        total, unsampled, errors = item['sample'], item['unsampled_entries'], item['entries_with_proxy_error']
        _require(unsampled is None or (_integer(unsampled, 0, ordered) and unsampled == ordered - total['accesses']
                                       and total['state'] not in ('before_purchase', 'overlaps_purchase')))
        _require(errors is None or (unsampled is not None and _integer(errors)
                                    and total['observations'] == total['accesses'] > 0
                                    and errors == total['errors']['proxy']))
        for key in ('refund_until', 'renewal_at'):
            if key in item:
                _deadline(item[key], purchased, now)
        if 'usage' in item:
            _usage(item['usage'], purchased, now)
        if 'refund_traffic' in item:
            _refund(item, now)
        if 'forecast' in item:
            _require(isinstance(item['forecast'], dict))
            _forecast(item['forecast'], ordered)
        if invoiced:
            rows += _invoice(item['invoice'], item.get('usage'))
        if 'overuse_alert' in item:
            _check_overuse(item)
    _require(len(counts) == 1)
    if invoiced:
        _require(_integer(data['invoice_rows'], 1, audit.INVOICE_MAX_ROWS) and data['invoice_rows'] == rows)
    return counts.pop()


def validate(data, side):
    """Return the profile count of a well-formed audit; fixed error code naming only the side."""
    try:
        with localcontext() as context:
            context.prec = 50
            return _check(data)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, AttributeError, ArithmeticError):
        raise Invalid(f'invalid_{side}') from None


# --------------------------------------------------------------------------- comparison

def _change(before, after):
    if before is None or after is None:
        return None
    if isinstance(before, str):
        delta = Decimal(after) - Decimal(before) + 0
        return audit._money(delta)
    delta = after - before
    return round(delta, 6) if isinstance(delta, float) else delta


def _points(before, after):
    if before is None or after is None:
        return None
    return str((Decimal(after) - Decimal(before) + 0).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def _row(before, after, comparable, *, points=False):
    change = (_points if points else _change)(before, after) if comparable else None
    return dict(before=before, after=after, change=change, comparable=comparable)


def _section(reasons, rows, **extra):
    return dict(state='not_comparable' if reasons else 'compared', reasons=reasons, rows=rows, **extra)


def _absent(before, after):
    missing = 'missing_both' if before is None and after is None else 'missing_before' if before is None else 'missing_after'
    return dict(state='absent', reasons=[missing], rows={})


def _counters(cell):
    e = cell['errors']
    checks, unknown = cell['passed'] + e['proxy'] + e['site'], e['network'] + e['other']
    return dict(observations=cell['observations'], accesses=cell['accesses'], passed=cell['passed'],
                proxy=e['proxy'], site=e['site'], network=e['network'], other=e['other'], checks=checks,
                unknown=unknown, response_body_bytes=cell['response_body_bytes'], shortfall=cell['shortfall'],
                success_percent=_percent(cell['passed'], checks), proxy_error_percent=_percent(e['proxy'], checks),
                unknown_percent=_percent(unknown, cell['observations']))


def _reliability(x, y, reasons):
    ok = not reasons
    b, a = _counters(x['sample']), _counters(y['sample'])
    rows = {k: _row(b[k], a[k], ok, points=k.endswith('_percent')) for k in b}
    notes = [f'incomplete_{side}' for side, cell in (('before', x['sample']), ('after', y['sample']))
             if cell['shortfall'] or cell['truncated']]
    profiles = []
    if ok:
        for p, q in zip(x['profiles'], y['profiles']):
            pb, pa = _counters(p), _counters(q)
            profiles.append(dict(profile_index=p['profile_index'],
                                 **{k: _row(pb[k], pa[k], True, points=k.endswith('_percent'))
                                    for k in ('observations', 'checks', 'success_percent', 'proxy_error_percent')}))
    return _section(list(reasons), rows, before_state=x['sample']['state'], after_state=y['sample']['state'],
                    notes=notes, profiles=profiles)


def _batch(x, y, sample_reasons):
    same = (x['ordered'], x['purchased_at']) == (y['ordered'], y['purchased_at'])
    reasons = ([] if same else ['different_purchase']) + list(sample_reasons)
    rows = dict(ordered=_row(x['ordered'], y['ordered'], True),
                purchased_at=_row(x['purchased_at'], y['purchased_at'], True),
                **{k: _row(x[k], y[k], not reasons) for k in ('unsampled_entries', 'entries_with_proxy_error')})
    return _section(reasons, rows, same_purchase=same)


def _time(x, y):
    rows = {k: _row(x['sample'][k], y['sample'][k], True) for k in ('oldest_at', 'newest_at')}
    deadlines = {}
    for key in ('refund_until', 'renewal_at'):
        b, a = x.get(key, {}).get('at'), y.get(key, {}).get('at')
        state = ('absent' if b is None and a is None else 'added' if b is None else 'removed' if a is None
                 else 'same' if a == b else 'changed')
        deadlines[key] = dict(state=state, **_row(b, a, state in ('same', 'changed')))
    refund = [item.get('refund_traffic', {}).get('state') for item in (x, y)]
    return dict(state='compared', reasons=[], rows=rows, deadlines=deadlines,
                refund_traffic=dict(before=refund[0], after=refund[1]))


def _per_day(value, seconds):
    if value is None:
        return None
    return int((Decimal(value) * DAY / seconds).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _usd_per_day(value, seconds):
    if value is None:
        return None
    return audit._money((Decimal(value) * DAY / seconds).quantize(Decimal('.000001'), rounding=ROUND_HALF_UP))


def _usd_per_gb(usd, volume):
    if usd is None or not volume:
        return None
    return audit._money((Decimal(usd) * audit.GB / volume).quantize(Decimal('.000001'), rounding=ROUND_HALF_UP))


def _spend(x, y):
    u, v = x.get('usage'), y.get('usage')
    if u is None or v is None:
        return _absent(u, v)
    reasons = []
    if v['start'] < u['end']:
        reasons.append('usage_periods_reversed' if v['end'] <= u['start'] else 'usage_periods_overlap')
    ok = not reasons
    du, dv = u['end'] - u['start'], v['end'] - v['start']
    same = ok and du == dv
    notes = [] if du == dv else ['different_durations']
    rows = dict(start=_row(u['start'], v['start'], ok), end=_row(u['end'], v['end'], ok),
                duration_seconds=_row(du, dv, ok))
    for key in ('gateway_bytes', 'billed_bytes', 'failed_bytes', 'billed_minus_gateway_bytes'):
        rows[key] = _row(u[key], v[key], same)
        if key != 'billed_minus_gateway_bytes':
            rows[f'{key}_per_day'] = _row(_per_day(u[key], du), _per_day(v[key], dv), ok)
    rows['difference_percent'] = _row(u['difference_percent'], v['difference_percent'], ok, points=True)
    rows['billed_usd'] = _row(u.get('billed_usd'), v.get('billed_usd'), same)
    rows['billed_usd_per_day'] = _row(_usd_per_day(u.get('billed_usd'), du), _usd_per_day(v.get('billed_usd'), dv), ok)
    rows['billed_usd_per_billed_gb'] = _row(_usd_per_gb(u.get('billed_usd'), u['billed_bytes']),
                                            _usd_per_gb(v.get('billed_usd'), v['billed_bytes']), ok)
    rows['rate_usd_per_gb'] = _row(u.get('rate_usd_per_gb'), v.get('rate_usd_per_gb'), ok)
    rows['bill_minus_gateway_cost_usd'] = _row(u.get('bill_minus_gateway_cost_usd'),
                                               v.get('bill_minus_gateway_cost_usd'), same)
    return _section(reasons, rows, notes=notes)


def _detail(x, y, spend):
    p, q = x.get('invoice'), y.get('invoice')
    if p is None or q is None:
        return _absent(p, q)
    reasons = [] if spend['state'] == 'compared' else ['usage_not_comparable']
    reasons += [f'invoice_not_compared_{side}' for side, inv in (('before', p), ('after', q))
                if inv['state'] != 'compared']
    ok, same = not reasons, not reasons and not spend.get('notes')
    rows = dict(rows=_row(p['rows'], q['rows'], ok),
                **{k: _row(p.get(k), q.get(k), same) for k in ('invoice_bytes', 'invoice_usd',
                                                                'invoice_minus_gateway_bytes',
                                                                'invoice_minus_terms_billed_bytes')},
                difference_percent=_row(p.get('difference_percent'), q.get('difference_percent'), ok, points=True))
    return _section(reasons, rows, before_state=p['state'], after_state=q['state'],
                    before_reasons=list(p['reasons']), after_reasons=list(q['reasons']))


def _plans(x, y):
    f, g = x.get('forecast'), y.get('forecast')
    if f is None or g is None:
        return _absent(f, g)
    same_work = (f['days'], f['runs']) == (g['days'], g['runs'])
    notes = [] if same_work else ['different_workload']
    if x['ordered'] != y['ordered']:
        notes.append('different_ordered')
    per_run = [str((Decimal(h['sample_bytes']) / h['sample_runs']).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
               for h in (f, g)]
    rows = dict(days=_row(f['days'], g['days'], True), runs=_row(f['runs'], g['runs'], True),
                bytes_per_run=_row(*per_run, True), runs_per_gb=_row(f['runs_per_gb'], g['runs_per_gb'], True),
                projected_bytes=_row(f['projected_bytes'], g['projected_bytes'], same_work))
    for plan in PLANS:
        rows[f'rate_{plan}'] = _row(f['rates_usd'].get(plan), g['rates_usd'].get(plan), True)
        comparable = same_work and (plan != 'per_ip' or x['ordered'] == y['ordered'])
        rows[f'cost_{plan}'] = _row(f['costs_usd'].get(plan), g['costs_usd'].get(plan), comparable)
    return _section([], rows, notes=notes)


def parse_matches(values):
    """'B:A' strings -> one-to-one pairs of provider numbers. Never guessed from equal numbers."""
    pairs = []
    for value in values or ():
        found = _MATCH.fullmatch(value) if isinstance(value, str) else None
        _require(found, 'invalid_match')
        pairs.append((int(found[1]), int(found[2])))
    _require(pairs, 'match_required')
    _require(len({b for b, _ in pairs}) == len(pairs) == len({a for _, a in pairs}), 'invalid_match')
    return pairs


def compare(before, after, matches, *, same_profiles=False):
    """Pairs only as confirmed by the operator. Numbers and fixed codes only."""
    profiles = validate(before, 'before'), validate(after, 'after')
    _require(before['report_at'] != after['report_at'], 'ambiguous_order')
    _require(before['report_at'] < after['report_at'], 'before_is_newer')
    _require(type(same_profiles) is bool, 'invalid_arguments')
    pairs = parse_matches(matches)
    by_b = {item['provider_index']: item for item in before['providers']}
    by_a = {item['provider_index']: item for item in after['providers']}
    _require(all(b in by_b and a in by_a for b, a in pairs), 'invalid_match')
    sample_reasons = [] if same_profiles else ['profiles_unconfirmed']
    if profiles[0] != profiles[1]:
        sample_reasons.append('profile_count_differs')
    if before['sample_per_profile'] != after['sample_per_profile']:
        sample_reasons.append('sample_size_differs')
    if after['report_at'] - history.WEEK < before['report_at']:
        sample_reasons.append('overlapping_windows')
    with localcontext() as context:
        context.prec = 50
        items = []
        for b, a in sorted(pairs):
            x, y = by_b[b], by_a[a]
            spend = _spend(x, y)
            items.append(dict(before_index=b, after_index=a, purchase=_batch(x, y, sample_reasons),
                              reliability=_reliability(x, y, sample_reasons), time=_time(x, y), spend=spend,
                              invoice=_detail(x, y, spend), forecast=_plans(x, y)))

    def side(data, count):
        age = data['as_of'] - data['report_at']
        return dict(as_of=data['as_of'], report_at=data['report_at'], report_age_seconds=int(age),
                    stale=age > history.WEEK, sample_per_profile=data['sample_per_profile'], profiles=count,
                    providers=sorted(by_b if data is before else by_a), invoice_rows=data.get('invoice_rows'))

    return dict(schema=SCHEMA, before=side(before, profiles[0]), after=side(after, profiles[1]),
                report_shift_seconds=_change(before['report_at'], after['report_at']),
                windows_overlap='overlapping_windows' in sample_reasons, profiles_confirmed=same_profiles,
                sample_reasons=sample_reasons, pairs=items,
                unmatched_before=sorted(set(by_b) - {b for b, _ in pairs}),
                unmatched_after=sorted(set(by_a) - {a for _, a in pairs}), limits=list(LIMITS))


# --------------------------------------------------------------------------- HTML

LABELS = dict(
    observations='Попыток', accesses='Записей', passed='Успех', proxy='Ошибки прокси', site='Ошибки сайта',
    network='Ошибки сети', other='Прочее', checks='Проверок с выводом', unknown='Без вывода',
    response_body_bytes='Байт тел ответов', shortfall='Не хватает до выборки', success_percent='Доля успеха, %',
    proxy_error_percent='Доля ошибок прокси, %', unknown_percent='Доля без вывода, %', ordered='Заказано записей',
    purchased_at='Покупка', unsampled_entries='Вне выборки', entries_with_proxy_error='Записей с ошибкой прокси',
    oldest_at='Первая попытка', newest_at='Последняя попытка', start='Начало периода', end='Конец периода',
    duration_seconds='Длительность, с', gateway_bytes='Шлюз, байт', gateway_bytes_per_day='Шлюз, байт в сутки',
    billed_bytes='Провайдер, байт', billed_bytes_per_day='Провайдер, байт в сутки', failed_bytes='Неудачные, байт',
    failed_bytes_per_day='Неудачные, байт в сутки', billed_minus_gateway_bytes='Провайдер минус шлюз, байт',
    difference_percent='Расхождение, %', billed_usd='Счёт, USD', billed_usd_per_day='Счёт, USD в сутки',
    billed_usd_per_billed_gb='Счёт за ГБ провайдера, USD', rate_usd_per_gb='Ставка, USD за ГБ',
    bill_minus_gateway_cost_usd='Счёт минус шлюз по ставке, USD', rows='Строк детализации',
    invoice_bytes='Детализация, байт', invoice_usd='Детализация, USD',
    invoice_minus_gateway_bytes='Детализация минус шлюз, байт',
    invoice_minus_terms_billed_bytes='Детализация минус условия, байт', days='Дней прогноза',
    runs='Задач за период', bytes_per_run='Байт на задачу', runs_per_gb='Задач на 1 ГБ',
    projected_bytes='Ожидаемый объём, байт', rate_per_gb='Ставка за ГБ, USD', rate_per_ip='Ставка за IP, USD',
    rate_unlimited='Безлимит, USD', cost_per_gb='За период по ГБ, USD', cost_per_ip='За период по IP, USD',
    cost_unlimited='За период безлимит, USD', refund_until='Срок возврата', renewal_at='Продление')
REASONS = dict(
    profiles_unconfirmed='не подтверждено, что профили те же и в том же порядке',
    profile_count_differs='разное число профилей', sample_size_differs='разный размер выборки на профиль',
    overlapping_windows='семидневные окна историй пересекаются', different_purchase='это разные покупки',
    missing_before='нет данных в «до»', missing_after='нет данных в «после»', missing_both='нет данных ни в одной',
    usage_periods_overlap='периоды счётчиков пересекаются', usage_periods_reversed='период «после» раньше периода «до»',
    usage_not_comparable='счётчики шлюза несопоставимы', invoice_not_compared_before='в «до» детализация не сверена',
    invoice_not_compared_after='в «после» детализация не сверена',
    different_durations='периоды разной длины: абсолютные суммы не сравниваются, только в сутки',
    different_workload='разные дни или число задач: суммы за период не сравниваются',
    different_ordered='разное число записей: стоимость за IP не сравнивается',
    incomplete_before='выборка «до» неполная или усечена', incomplete_after='выборка «после» неполная или усечена')
STATES = dict(no_observations='Нет замеров', before_purchase='До покупки', overlaps_purchase='Есть замеры до покупки',
              proxy_errors_observed='Есть ошибки прокси', passes_observed='Есть успешные проверки',
              inconclusive='Нет вывода о прокси', no_rows='нет строк', no_gateway_usage='нет счётчиков шлюза',
              period_mismatch='периоды не совпадают', incomplete_quantity='нет объёма в части строк',
              compared='сверено', at_or_above='порог достигнут', below_at_period_end='ниже порога',
              unknown='не хватает данных', same='без изменений', changed='изменился', added='появился',
              removed='исчез', absent='нет')
TIMES = {'purchased_at', 'oldest_at', 'newest_at', 'start', 'end', 'refund_until', 'renewal_at'}
FORMULAS = [
    'Изменение = После − До. Для долей — в процентных пунктах.',
    'Доля успеха, % = Успех × 100 / (Успех + Ошибки прокси + Ошибки сайта).',
    'Доля ошибок прокси, % = Ошибки прокси × 100 / (Успех + Ошибки прокси + Ошибки сайта).',
    'Доля без вывода, % = (Ошибки сети + Прочее) × 100 / Попыток.',
    'В сутки = значение × 86 400 / длительность периода в секундах.',
    'Счёт за ГБ провайдера, USD = Счёт × 1 000 000 000 / байт провайдера.',
    'Байт на задачу = байт замера / задач замера.',
    'Деление на ноль даёт «неизвестно», а не ноль.']


def _value(key, value):
    if value is None:
        return 'неизвестно'
    if key in TIMES and not isinstance(value, str):
        return audit._utc(value) + ' UTC'
    if isinstance(value, float):
        return f'{value:.3f}'.rstrip('0').rstrip('.')
    return str(value)


def html(result):
    """Self-contained print view in the style of the provider audit page."""
    parts = ['<!doctype html><html lang="ru"><meta charset="utf-8">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
             '<title>Сравнение сверок</title><style>body{font:16px/1.5 system-ui;max-width:70rem;margin:2em auto;'
             'padding:0 1em}table{border-collapse:collapse;width:100%;font-size:.875em}td,th{padding:.45em;'
             'border-bottom:1px solid #ccc;text-align:left}h2,h3{break-after:avoid}tr{break-inside:avoid}'
             'section{margin-top:2em}strong{font-variant-numeric:tabular-nums}</style><body>',
             '<h1>Сравнение сверок</h1>']

    def text(value):
        parts.append('<p>' + escape(value) + '</p>')

    def table(headers, rows):
        parts.append('<table><thead><tr>' + ''.join(f'<th>{escape(v)}</th>' for v in headers) + '</tr></thead><tbody>')
        for row in rows:
            parts.append('<tr>' + ''.join('<td>' + escape(str(v)) + '</td>' for v in row) + '</tr>')
        parts.append('</tbody></table>')

    def reasons(codes):
        return '; '.join(REASONS.get(c, STATES.get(c, c)) for c in codes)

    def section(title, data):
        parts.append(f'<h3>{escape(title)}</h3>')
        if data['state'] == 'absent':
            text('Не сравнивается: ' + reasons(data['reasons']) + '.')
            return
        if data['reasons']:
            text('Не сравнивается: ' + reasons(data['reasons']) + '. Показаны значения без изменения.')
        if data.get('notes'):
            text('Оговорки: ' + reasons(data['notes']) + '.')
        rows = []
        for key, row in data['rows'].items():
            change = ('не сравнивается' if not row['comparable'] else
                      _value(None, row['change']) if key not in TIMES else
                      'неизвестно' if row['change'] is None else f"{_value(None, row['change'])} с")
            rows.append([LABELS[key], _value(key, row['before']), _value(key, row['after']), change])
        table(['Показатель', 'До', 'После', 'Изменение'], rows)

    b, a = result['before'], result['after']
    table(['Сводка', 'История на', 'Сформирована', 'Возраст истории, с', 'Устарела', 'Выборка на профиль',
           'Профилей', 'Провайдеры №'],
          [[name, _value('end', s['report_at']), _value('end', s['as_of']), s['report_age_seconds'],
            'да' if s['stale'] else 'нет', s['sample_per_profile'], s['profiles'],
            ', '.join(map(str, s['providers']))] for name, s in (('До', b), ('После', a))])
    text(f"Истории разделяет {_value(None, result['report_shift_seconds'])} с. Окна "
         + ('пересекаются.' if result['windows_overlap'] else 'не пересекаются.')
         + ' Провайдеры и профили обозначены номерами из своих сводок. Номера сопоставлены только по вашему '
           'подтверждению. Все даты по UTC.')
    if result['unmatched_before']:
        text('Без подтверждённой пары в «до» (выбыли или не сопоставлены): №'
             + ', №'.join(map(str, result['unmatched_before'])) + '.')
    if result['unmatched_after']:
        text('Без подтверждённой пары в «после» (новые или не сопоставлены): №'
             + ', №'.join(map(str, result['unmatched_after'])) + '.')
    for pair in result['pairs']:
        parts.append(f"<section><h2>Провайдер №{pair['before_index']} до · №{pair['after_index']} после</h2>")
        rel = pair['reliability']
        text(f"Выборка: до — {STATES[rel['before_state']]}, после — {STATES[rel['after_state']]}.")
        section('Покупка', pair['purchase'])
        section('Надёжность', rel)
        if rel['profiles']:
            table(['Профиль', 'Попыток до', 'Попыток после', 'Доля успеха до, %', 'Доля успеха после, %',
                   'Изменение, п. п.'],
                  [[p['profile_index'], p['observations']['before'], p['observations']['after'],
                    _value(None, p['success_percent']['before']), _value(None, p['success_percent']['after']),
                    _value(None, p['success_percent']['change'])] for p in rel['profiles']])
        t = pair['time']
        section('Время', t)
        table(['Дата', 'До', 'После', 'Состояние'],
              [[LABELS[k], _value(k, d['before']), _value(k, d['after']), STATES[d['state']]]
               for k, d in t['deadlines'].items()])
        refund = t['refund_traffic']
        text('Порог трафика для возврата: до — ' + STATES.get(refund['before'], 'не задан') + ', после — '
             + STATES.get(refund['after'], 'не задан') + '. Сроки и пороги отсчитаны от времени каждой сводки.')
        section('Расходы', pair['spend'])
        inv = pair['invoice']
        section('Детализация провайдера', inv)
        if inv['state'] != 'absent':
            text(f"Состояние детализации: до — {STATES[inv['before_state']]}, после — {STATES[inv['after_state']]}.")
        section('Прогноз и тарифы', pair['forecast'])
        parts.append('</section>')
    parts.append('<section><h2>Формулы</h2>' + ''.join(f'<p>{escape(f)}</p>' for f in FORMULAS) + '</section>')
    parts.append('<p>Сравнение использует только две проверенные сводки и ничего не замеряет заново. «Неизвестно» '
                 'означает отсутствие данных, а не ноль. Разница не доказывает переплату, неисправность или право '
                 'на возврат. Ошибка сайта не доказывает неисправность прокси.</p></body></html>')
    return project_sign.sign('\n'.join(parts) + '\n', 'ru', link=False)


# --------------------------------------------------------------------------- CLI

def _parser(prog='python -m proxy_workbench.audit_compare'):
    parser = audit._Parser(prog=prog, description=__doc__, allow_abbrev=False)
    parser.add_argument('--before', required=True, metavar='PATH', help='older saved provider-audit/1 JSON')
    parser.add_argument('--after', required=True, metavar='PATH', help='newer saved provider-audit/1 JSON')
    parser.add_argument('--html', required=True, metavar='NEW_FILE', help='new standalone HTML report')
    parser.add_argument('--output', metavar='NEW_FILE', help='new JSON file instead of standard output')
    parser.add_argument('--match', action='append', metavar='BEFORE:AFTER',
                        help='confirm that provider number BEFORE in --before is provider AFTER in --after; repeat')
    parser.add_argument('--same-profiles', action='store_true',
                        help='confirm that both audits used the same profiles in the same order')
    return parser


def _load(value, side):
    try:
        return audit._read(value, INPUT_LIMIT)
    except Invalid as exc:
        if str(exc) in ('local_file_required', 'input_too_large'):
            raise
        raise Invalid(f'invalid_{side}') from None
    except (ValueError, RecursionError):
        raise Invalid(f'invalid_{side}') from None


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        result = compare(_load(args.before, 'before'), _load(args.after, 'after'), args.match,
                         same_profiles=args.same_profiles)
        text = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'
        files = [(audit._path(args.html), html(result))]
        if args.output is not None:
            files.append((audit._path(args.output), text))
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
