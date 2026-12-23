"""Audit saved provider samples, invoice counters and explicit plan prices offline."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
import io
import json
from pathlib import Path
import re
import sys
import time

from ..own import history
from proxy_workbench.base import project_sign
from . import report
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from proxy_workbench.base.route_policy import unique_fields


GB = 1_000_000_000
MAX_BYTES = 2**53 - 1
MAX_DATE = 253402300799
ERRORS = ('proxy', 'site', 'network', 'other')


class Invalid(ValueError):
    """Fixed diagnostic codes only."""

    line = None


class InvoiceInvalid(Invalid):
    """Fixed code plus the CSV line number. Never the cell contents."""

    def __init__(self, code, line):
        super().__init__(code)
        self.line = line


def _require(ok, code='invalid_terms'):
    if not ok:
        raise Invalid(code)


def _fields(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required).union(optional)


def _integer(value, low=0, high=MAX_BYTES):
    return type(value) is int and low <= value <= high


def _cell(row, target, start, end):
    """Check all counters we consume. Never copy arbitrary strings from the report."""
    count = row['observations']
    _require(_integer(count, 0, target) and _integer(row['accesses'], int(count > 0), count)
             and count <= row['accesses'] * history.MAX_HISTORY
             and _integer(row['traffic_bytes'], 0, count * 2**40)
             and _integer(row['shortfall']) and row['shortfall'] == target - count
             and row['insufficient'] is (count < target) and type(row['truncated']) is bool
             and _fields(row['errors'], ERRORS), 'invalid_sample')
    errors = row['errors']
    _require(all(_integer(n, 0, count) for n in (row['passed'], row['checks'], row['unknown'], *errors.values()))
             and row['checks'] == row['passed'] + errors['proxy'] + errors['site']
             and row['unknown'] == errors['network'] + errors['other']
             and row['checks'] + row['unknown'] == count, 'invalid_counts')
    first, last = row['oldest_at'], row['newest_at']
    if count:
        _require(history._number(first) and history._number(last) and start <= first <= last <= end
                 and (count != 1 or first == last), 'invalid_sample_dates')
    else:
        _require(first is last is None and not row['truncated'], 'invalid_empty_sample')


def _validate_report(data, now):
    _require(data['schema'] == report.SCHEMA and isinstance(data['profiles'], list)
             and len(data['profiles']) <= report.MAX_PROFILES, 'invalid_report')
    names, profiles, sample, _ = report.parse_request(dict(
        providers=data['providers'], profiles=[p['profile_id'] for p in data['profiles']], sample=data['sample']))
    end = data['generated_at']
    _require(history._number(end) and end <= now and data['window']['days'] == 7
             and data['window']['until'] == end and data['window']['since'] == end - history.WEEK,
             'invalid_report_window')
    rows, totals = data['rows'], data['totals']
    _require(isinstance(rows, list) and isinstance(totals, list) and len(rows) == len(names) * len(profiles)
             and len(totals) == len(names), 'invalid_matrix')
    for i, row in enumerate(rows):
        _require(row['profile_id'] == profiles[i // len(names)] and row['provider'] == names[i % len(names)],
                 'invalid_matrix')
        _cell(row, sample, end - history.WEEK, end)
    for i, total in enumerate(totals):
        cells = rows[i::len(names)]
        _cell(total, sample * len(profiles), end - history.WEEK, end)
        active = [cell for cell in cells if cell['observations']]
        _require(total['provider'] == names[i]
                 and all(total[k] == sum(cell[k] for cell in cells)
                         for k in ('observations', 'passed', 'traffic_bytes'))
                 and all(total['errors'][k] == sum(cell['errors'][k] for cell in cells) for k in ERRORS)
                 and max(c['accesses'] for c in cells) <= total['accesses'] <= sum(c['accesses'] for c in cells)
                 and total['truncated'] == any(c['truncated'] for c in cells)
                 and total['oldest_at'] == min((c['oldest_at'] for c in active), default=None)
                 and total['newest_at'] == max((c['newest_at'] for c in active), default=None),
                 'inconsistent_totals')
    return names


def _usd(value, *, rate=True):
    # Avoid accepting binary floats or silently rounding a submitted invoice.
    _require(type(value) in (str, int) and re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,6})?', str(value)),
             'invalid_price')
    number = Decimal(value)
    _require(not rate or number <= report.MAX_RATE, 'invalid_price')
    return number


def _money(amount):
    text = format(amount, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _usage(value, purchased, now):
    required = ('start', 'end', 'uploaded_bytes', 'downloaded_bytes', 'billed_bytes')
    _require(_fields(value, required, ('failed_bytes', 'billed_usd', 'rate_usd_per_gb'))
             and all(_integer(value[key]) for key in required)
             and purchased <= value['start'] < value['end'] <= now, 'invalid_usage')
    local = value['uploaded_bytes'] + value['downloaded_bytes']
    _require(local <= MAX_BYTES and ('failed_bytes' not in value or _integer(value['failed_bytes'], 0, local)),
             'invalid_usage')
    billed = value['billed_bytes']
    delta = billed - local
    result = dict(start=value['start'], end=value['end'], uploaded_bytes=value['uploaded_bytes'],
                  downloaded_bytes=value['downloaded_bytes'], gateway_bytes=local,
                  failed_bytes=value.get('failed_bytes'), billed_bytes=billed, billed_minus_gateway_bytes=delta,
                  difference_percent=str((Decimal(delta) * 100 / local).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
                  if local else None)
    if 'billed_usd' in value:
        result['billed_usd'] = _money(_usd(value['billed_usd'], rate=False))
    if 'rate_usd_per_gb' in value:
        rate = _usd(value['rate_usd_per_gb'])
        result.update(rate_usd_per_gb=_money(rate), gateway_at_rate_usd=_money(local * rate / GB),
                      billed_volume_at_rate_usd=_money(billed * rate / GB))
        if 'failed_bytes' in value:
            result['failed_at_rate_usd'] = _money(value['failed_bytes'] * rate / GB)
        if 'billed_usd' in result:
            result['bill_minus_gateway_cost_usd'] = _money(Decimal(result['billed_usd']) - local * rate / GB)
    return result


ALERT_PERCENT = re.compile(r'[0-9]{1,5}(?:\.[0-9]{1,2})?')
ALERT_MAX_PERCENT = 10_000


def alert_settings(value):
    """Validate an optional overuse threshold. Returns canonical settings; absent criteria are None."""
    keys = ('max_excess_bytes', 'max_excess_percent')
    _require(_fields(value, (), keys) and any(k in value for k in keys), 'invalid_overuse_alert')
    limit = value.get('max_excess_bytes')
    _require(limit is None and 'max_excess_bytes' not in value or _integer(limit), 'invalid_overuse_alert')
    percent = value.get('max_excess_percent')
    if 'max_excess_percent' in value:
        # Strings or integers only: a binary float would silently change the threshold.
        _require(type(percent) in (str, int) and ALERT_PERCENT.fullmatch(str(percent))
                 and Decimal(percent) <= ALERT_MAX_PERCENT, 'invalid_overuse_alert')
        percent = _money(Decimal(percent))
    return dict(max_excess_bytes=limit, max_excess_percent=percent)


def overuse_check(settings, state, excess=None, gateway=None):
    """One source against the threshold. Only state 'compared' carries counters to evaluate.

    The condition is strict: excess > max_excess_bytes, and excess * 100 > max_excess_percent * gateway
    in exact arithmetic, never the rounded difference_percent. Gateway zero is an unknown denominator.
    """
    if state != 'compared':
        return dict(state=state, excess_bytes=None, bytes=None, percent=None)
    limit, percent = settings['max_excess_bytes'], settings['max_excess_percent']
    by_bytes = 'not_set' if limit is None else 'exceeded' if excess > limit else 'within'
    if percent is None:
        by_percent = 'not_set'
    elif not gateway:
        by_percent = 'unknown_denominator'
    else:
        by_percent = 'exceeded' if Decimal(excess) * 100 > Decimal(percent) * gateway else 'within'
    checks = {by_bytes, by_percent} - {'not_set'}
    overall = 'exceeded' if 'exceeded' in checks else 'within' if checks == {'within'} else 'undetermined'
    return dict(state=overall, excess_bytes=excess, bytes=by_bytes, percent=by_percent)


def _forecast(value, ordered):
    plans = ('per_gb', 'per_ip', 'unlimited')
    _require(_fields(value, ('days', 'sample_runs', 'sample_bytes', 'runs'), plans)
             and _integer(value['days'], 1, 366) and _integer(value['sample_bytes'], 1)
             and all(_integer(value[k], 1, 10**9) for k in ('sample_runs', 'runs'))
             and any(k in value for k in plans), 'invalid_forecast')
    # A fractional byte cannot be invoiced. Round the period total up once.
    runs = value['sample_runs']
    volume = (value['sample_bytes'] * value['runs'] + runs - 1) // runs
    _require(volume <= MAX_BYTES, 'forecast_limit')
    rates = {name: _usd(value[name]) for name in plans if name in value}
    units = dict(per_gb=Decimal(volume) / GB, per_ip=ordered, unlimited=1)
    costs = {name: rate * units[name] for name, rate in rates.items()}
    lowest = min(costs.values())
    return dict(days=value['days'], sample_runs=runs, sample_bytes=value['sample_bytes'], runs=value['runs'],
                projected_bytes=volume, runs_per_gb=GB * runs // value['sample_bytes'],
                rates_usd={k: _money(v) for k, v in rates.items()}, costs_usd={k: _money(v) for k, v in costs.items()},
                lowest_cost_plans=[k for k in costs if costs[k] == lowest] if len(costs) > 1 else [])


def _evidence(cell, purchased):
    if not cell['observations']:
        state = 'no_observations'
    elif cell['newest_at'] < purchased:
        state = 'before_purchase'
    elif cell['oldest_at'] < purchased:
        state = 'overlaps_purchase'
    elif cell['errors']['proxy']:
        state = 'proxy_errors_observed'
    elif cell['passed']:
        state = 'passes_observed'
    else:
        state = 'inconclusive'
    return dict(state=state, observations=cell['observations'], accesses=cell['accesses'], passed=cell['passed'],
                errors={k: cell['errors'][k] for k in ERRORS}, response_body_bytes=cell['traffic_bytes'],
                oldest_at=cell['oldest_at'], newest_at=cell['newest_at'], shortfall=cell['shortfall'],
                truncated=cell['truncated'])


def _audit_one(data, spec, index, now):
    _require(_fields(spec, ('provider', 'ordered', 'purchased_at'),
                     ('refund_until', 'refund_max_bytes', 'renewal_at', 'usage', 'forecast', 'exclusive_batch',
                      'overuse_alert')))
    purchased, ordered = spec['purchased_at'], spec['ordered']
    _require(_integer(ordered, 1, 1_000_000) and _integer(purchased, 0, now)
             and type(spec.get('exclusive_batch', False)) is bool)
    total = _evidence(data['totals'][index], purchased)
    profiles = [dict(profile_index=j, **_evidence(cell, purchased))
                for j, cell in enumerate(data['rows'][index::len(data['providers'])], 1)]
    item = dict(provider_index=index + 1, ordered=ordered, purchased_at=purchased, sample=total,
                profiles=profiles, unsampled_entries=None, entries_with_proxy_error=None)
    # A pooled sample can contain repeated checks. Report exact entry
    # counts only when the operator confirms the batch and the data prove them.
    if spec.get('exclusive_batch') and total['state'] not in ('before_purchase', 'overlaps_purchase'):
        _require(total['accesses'] <= ordered, 'batch_count_mismatch')
        item['unsampled_entries'] = ordered - total['accesses']
        if total['observations'] == total['accesses'] and total['observations']:
            item['entries_with_proxy_error'] = total['errors']['proxy']
    for key in ('refund_until', 'renewal_at'):
        if key in spec:
            date = spec[key]
            _require(_integer(date, purchased + 1, MAX_DATE), 'invalid_deadline')
            item[key] = dict(at=date, reached=now >= date, seconds_left=max(0, date - int(now)))
    if 'usage' in spec:
        item['usage'] = _usage(spec['usage'], purchased, now)
    if 'refund_max_bytes' in spec:
        cap = spec['refund_max_bytes']
        _require(_integer(cap, 1))
        usage = item.get('usage')
        state = 'unknown'
        # A bill crossing the refund deadline cannot establish the
        # volume before that deadline.
        if usage and usage['end'] <= spec.get('refund_until', now):
            if usage['billed_bytes'] >= cap:
                state = 'at_or_above'
            elif usage['start'] == purchased:
                state = 'below_at_period_end'
        item['refund_traffic'] = dict(exclusive_limit_bytes=cap, state=state)
    if 'forecast' in spec:
        item['forecast'] = _forecast(spec['forecast'], ordered)
    if 'overuse_alert' in spec:
        settings = alert_settings(spec['overuse_alert'])
        usage = item.get('usage')
        check = (overuse_check(settings, 'compared', usage['billed_minus_gateway_bytes'], usage['gateway_bytes'])
                 if usage else overuse_check(settings, 'no_gateway_usage'))
        item['overuse_alert'] = dict(settings, terms_billed=check)
    return item


INVOICE_HEADER = ('provider', 'period_start', 'period_end', 'unit', 'billed_quantity', 'billed_usd')
INVOICE_UNITS = dict(B=1, kB=10**3, MB=10**6, GB=10**9, TB=10**12,
                     KiB=2**10, MiB=2**20, GiB=2**30, TiB=2**40)
INVOICE_MAX_ROWS = 10_000
INVOICE_LIMIT = 256 * 1024
_STAMP = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')
_QUANTITY = re.compile(r'[0-9]{1,15}(?:\.[0-9]{1,9})?')


def _stamp(text, line):
    if not _STAMP.fullmatch(text):
        raise InvoiceInvalid('invalid_invoice_time', line)
    try:
        moment = datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise InvoiceInvalid('invalid_invoice_time', line) from None
    return int(moment.timestamp())


def parse_invoice_csv(text, *, now):
    """Strict provider-invoice/1 CSV -> rows. Errors carry a line number, never cell text."""
    if not isinstance(text, str) or '\x00' in text:
        raise Invalid('invalid_invoice_csv')
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    try:
        header = next(reader, None)
        if header is None or tuple(header) != INVOICE_HEADER:
            raise InvoiceInvalid('invalid_invoice_header', 1)
        rows, seen = [], set()
        for cells in reader:
            line = reader.line_num
            if len(rows) >= INVOICE_MAX_ROWS:
                raise InvoiceInvalid('invoice_too_many_rows', line)
            if len(cells) != len(INVOICE_HEADER) or any(c != c.strip() for c in cells):
                raise InvoiceInvalid('invalid_invoice_row', line)
            provider, start, end, unit, quantity, usd = cells
            if not provider:
                raise InvoiceInvalid('invalid_invoice_row', line)
            start, end = _stamp(start, line), _stamp(end, line)
            if not start < end <= now:
                raise InvoiceInvalid('invalid_invoice_period', line)
            if unit not in INVOICE_UNITS:
                raise InvoiceInvalid('invalid_invoice_unit', line)
            billed = None
            if quantity:
                # An empty cell is unknown, never zero.
                if not _QUANTITY.fullmatch(quantity):
                    raise InvoiceInvalid('invalid_invoice_quantity', line)
                with localcontext() as context:
                    context.prec = 50
                    exact = Decimal(quantity) * INVOICE_UNITS[unit]
                if exact != exact.to_integral_value() or exact > MAX_BYTES:
                    raise InvoiceInvalid('inexact_invoice_quantity', line)
                billed = int(exact)
            money = None
            if usd:
                try:
                    money = _usd(usd, rate=False)
                except Invalid:
                    raise InvoiceInvalid('invalid_invoice_usd', line) from None
            key = (provider, start, end)
            if key in seen:
                raise InvoiceInvalid('duplicate_invoice_row', line)
            seen.add(key)
            rows.append(dict(provider=provider, start=start, end=end, billed_bytes=billed, usd=money, line=line))
    except csv.Error:
        raise Invalid('invalid_invoice_csv') from None
    if not rows:
        raise Invalid('empty_invoice_csv')
    return rows


def _unit_ratio(a, b):
    """True when a/b is close (0.1%) to a binary/decimal unit factor: GB read as GiB or back."""
    for k in (1, 2, 3):
        for big, small in ((1024**k, 1000**k), (1000**k, 1024**k)):
            if abs(a * small - b * big) * 1000 <= b * big:
                return True
    return False


def _invoice(rows, usage):
    """Compare one provider's detail rows with the gateway meter for exactly the same period."""
    rows = sorted(rows, key=lambda r: (r['start'], r['end']))
    for before, after in zip(rows, rows[1:]):
        if after['start'] < before['end']:
            # Overlapping rows would count the same traffic twice.
            raise InvoiceInvalid('overlapping_invoice_rows', max(before['line'], after['line']))
    quantities = [r['billed_bytes'] for r in rows]
    known = None if None in quantities else sum(quantities)
    _require(known is None or known <= MAX_BYTES, 'invoice_limit')
    usd = None if any(r['usd'] is None for r in rows) else _money(sum(r['usd'] for r in rows))
    result = dict(rows=len(rows), start=rows[0]['start'], end=rows[-1]['end'], invoice_bytes=known, invoice_usd=usd,
                  rows_without_quantity=quantities.count(None), reasons=[])
    if usage is None:
        result['state'] = 'no_gateway_usage'
        return result
    low, high = usage['start'], usage['end']
    covered = sum(max(0, min(r['end'], high) - max(r['start'], low)) for r in rows)
    outside = sum(r['end'] - r['start'] for r in rows) - covered
    result.update(gap_seconds=(high - low) - covered, outside_seconds=outside)
    if covered != high - low or outside:
        # Totals over different intervals are not comparable.
        result['state'] = 'period_mismatch'
        result['reasons'].append('period_mismatch')
        return result
    if known is None:
        result['state'] = 'incomplete_quantity'
        result['reasons'].append('missing_quantity')
        return result
    local, delta = usage['gateway_bytes'], known - usage['gateway_bytes']
    reasons = result['reasons']
    result.update(state='compared', gateway_bytes=local, invoice_minus_gateway_bytes=delta,
                  difference_percent=str((Decimal(delta) * 100 / local).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
                  if local else None,
                  invoice_minus_terms_billed_bytes=known - usage['billed_bytes'])
    if delta == 0:
        reasons.append('equal')
    if known != usage['billed_bytes']:
        reasons.append('detail_differs_from_terms_billed')
    if usd is not None and 'billed_usd' in usage and Decimal(usd) != Decimal(usage['billed_usd']):
        reasons.append('detail_usd_differs_from_terms')
    if delta > 0 and usage['failed_bytes'] is not None and delta <= usage['failed_bytes']:
        reasons.append('not_above_failed_bytes')
    if delta and local and known and _unit_ratio(known, local):
        reasons.append('binary_decimal_unit_ratio')
    if delta and not {'not_above_failed_bytes', 'binary_decimal_unit_ratio'} & set(reasons):
        reasons.append('unexplained')
    return result


def build(data, terms, *, now=None, invoice=None):
    """Return anonymous provider numbers in the order of the saved report."""
    now = time.time() if now is None else now
    try:
        _require(history._number(now), 'invalid_time')
        names = _validate_report(data, now)
        _require(_fields(terms, ('schema', 'providers')) and terms['schema'] == 'provider-terms/1'
                 and isinstance(terms['providers'], list) and 1 <= len(terms['providers']) <= len(names))
        chosen = {}
        for spec in terms['providers']:
            name = spec['provider']
            _require(name in names and name not in chosen, 'invalid_provider')
            chosen[name] = spec
        with localcontext() as context:
            context.prec = 50
            items = [_audit_one(data, chosen[name], index, now)
                     for index, name in enumerate(names) if name in chosen]
            if invoice is not None:
                grouped = {}
                for row in invoice:
                    if row['provider'] not in chosen:
                        raise InvoiceInvalid('unknown_invoice_provider', row['line'])
                    grouped.setdefault(row['provider'], []).append(row)
                for item, name in zip(items, [n for n in names if n in chosen]):
                    item['invoice'] = (_invoice(grouped[name], item.get('usage')) if name in grouped
                                       else dict(state='no_rows', rows=0, reasons=[]))
                    if 'overuse_alert' in item:
                        alert, inv = item['overuse_alert'], item['invoice']
                        alert['invoice_detail'] = overuse_check(alert, inv['state'], inv.get('invoice_minus_gateway_bytes'),
                                                                inv.get('gateway_bytes'))
        limits = ['sample_not_inventory', 'check_bodies_exclude_gateway_and_overhead',
                  'manual_counters_same_scope_required', 'estimates_not_refund_decisions']
        result = dict(schema='provider-audit/1', as_of=now, report_at=data['generated_at'],
                      sample_per_profile=data['sample'], providers=items, limits=limits)
        if invoice is not None:
            result['invoice_rows'] = len(invoice)
            limits.append('invoice_detail_unverified')
        return result
    except Invalid:
        raise
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        raise Invalid('invalid_input') from None


def _utc(stamp):
    return datetime.fromtimestamp(int(stamp), timezone.utc).strftime('%Y-%m-%d %H:%M:%S') if stamp is not None else '—'


def html(result):
    """Self-contained print view of the validated, anonymous result."""
    from html import escape

    states = dict(no_observations='Нет замеров', before_purchase='До покупки',
                  overlaps_purchase='Есть замеры до покупки', proxy_errors_observed='Есть ошибки прокси',
                  passes_observed='Есть успешные проверки', inconclusive='Нет вывода о прокси')
    plans = dict(per_gb='За ГБ', per_ip='За IP', unlimited='Безлимит')
    parts = ['<!doctype html><html lang="ru"><meta charset="utf-8">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
             '<title>Приёмка и сверка</title><style>body{font:16px/1.5 system-ui;max-width:70rem;margin:2em auto;'
             'padding:0 1em}table{border-collapse:collapse;width:100%;font-size:.875em}td,th{padding:.45em;'
             'border-bottom:1px solid #ccc;text-align:left}h2,h3{break-after:avoid}tr{break-inside:avoid}'
             'section{margin-top:2em}strong{font-variant-numeric:tabular-nums}</style><body>',
             '<h1>Приёмка и сверка</h1>',
             f"<p>Сформировано {_utc(result['as_of'])} UTC. История на {_utc(result['report_at'])} UTC. "
             "Номера взяты из исходного отчёта. Все даты указаны по UTC.</p>"]

    def table(headers, rows):
        parts.append('<table><thead><tr>' + ''.join(f'<th>{v}</th>' for v in headers) + '</tr></thead><tbody>')
        for row in rows:
            parts.append('<tr>' + ''.join('<td>' + escape(str(v)) + '</td>' for v in row) + '</tr>')
        parts.append('</tbody></table>')

    for item in result['providers']:
        parts.append(f"<section><h2>Провайдер №{item['provider_index']}</h2>"
                     f"<p>Заказано {item['ordered']} записей. Покупка {_utc(item['purchased_at'])}.</p>")
        for key, label in [('refund_until', 'Срок возврата'), ('renewal_at', 'Продление')]:
            if key in item:
                deadline = item[key]
                text = 'дата наступила' if deadline['reached'] else f"осталось {deadline['seconds_left']} с"
                parts.append(f"<p><strong>{label}</strong> · {_utc(deadline['at'])} · {text}</p>")
        if 'refund_traffic' in item:
            cap = item['refund_traffic']
            status = dict(at_or_above='порог достигнут', below_at_period_end='ниже порога на конец периода',
                          unknown='не хватает данных')[cap['state']]
            parts.append(f"<p>Условие расхода менее {cap['exclusive_limit_bytes']} байт · {status}.</p>")
        if item['unsampled_entries'] is not None:
            parts.append(f"<p>Вне выборки {item['unsampled_entries']} записей заказа.</p>")
        errors = item['entries_with_proxy_error']
        parts.append('<p>Число записей с ошибкой прокси неизвестно.</p>' if errors is None else
                     f'<p>Записей с ошибкой прокси в выборке · {errors}.</p>')

        def row(cell):
            first, last = _utc(cell['oldest_at']), _utc(cell['newest_at'])
            state = states[cell['state']] + (' · история усечена' if cell['truncated'] else '')
            return [cell.get('profile_index', 'Всего'), state, first if first == last else f'{first} — {last}',
                    cell['accesses'], cell['observations'], cell['shortfall'], cell['passed'], *[cell['errors'][k] for k in ERRORS],
                    cell['response_body_bytes']]

        table(['Профиль', 'Выборка', 'Время', 'Записей', 'Попыток', 'Не хватает', 'Успех', 'Прокси', 'Сайт', 'Сеть',
               'Прочее', 'Байт'], [row(c) for c in [item['sample'], *item['profiles']]])
        if 'usage' in item:
            u = item['usage']
            parts.append(f"<h3>Сверка за период {_utc(u['start'])} — {_utc(u['end'])}</h3>")
            table(['Отправлено', 'Получено', 'Шлюз', 'Из них неудачные', 'Провайдер', 'Разница, байт', 'Разница, %'],
                  [[u['uploaded_bytes'], u['downloaded_bytes'], u['gateway_bytes'], u['failed_bytes']
                    if u['failed_bytes'] is not None else '—', u['billed_bytes'], u['billed_minus_gateway_bytes'],
                    u['difference_percent'] or '—']])
            if 'billed_usd' in u or 'rate_usd_per_gb' in u:
                table(['USD за ГБ', 'По шлюзу', 'По объёму провайдера', 'За неудачные', 'Счёт', 'Счёт минус шлюз'],
                      [[u.get(k, '—') for k in ('rate_usd_per_gb', 'gateway_at_rate_usd', 'billed_volume_at_rate_usd',
                                                'failed_at_rate_usd', 'billed_usd', 'bill_minus_gateway_cost_usd')]])
        if 'invoice' in item:
            inv = item['invoice']
            notes = dict(no_rows='в детализации нет строк', no_gateway_usage='нет счётчиков шлюза в условиях',
                          period_mismatch='периоды не совпадают, сравнения нет',
                          incomplete_quantity='у части строк нет объёма, сравнения нет', compared='сравнено')
            parts.append(f"<h3>Детализация провайдера</h3><p>{inv['rows']} строк · {notes[inv['state']]}.</p>")
            if inv['state'] == 'period_mismatch':
                parts.append(f"<p>Не покрыто детализацией {inv['gap_seconds']} с периода шлюза, "
                             f"вне периода {inv['outside_seconds']} с.</p>")
            if inv['state'] == 'compared':
                table(['Детализация, байт', 'Шлюз, байт', 'Разница, байт', 'Разница, %', 'Детализация минус условия',
                       'Сумма, USD', 'Пояснения'],
                      [[inv['invoice_bytes'], inv['gateway_bytes'], inv['invoice_minus_gateway_bytes'],
                        inv['difference_percent'] or '—', inv['invoice_minus_terms_billed_bytes'],
                        inv['invoice_usd'] or '—', ', '.join(inv['reasons'])]])
        if 'overuse_alert' in item:
            alert = item['overuse_alert']
            verdicts = dict(exceeded='порог превышен', within='в пределах порога',
                            undetermined='не определено', not_set='не задан',
                            unknown_denominator='нет знаменателя: шлюз 0 байт', no_gateway_usage='нет счётчиков шлюза',
                            no_rows='нет строк детализации', period_mismatch='периоды не совпадают',
                            incomplete_quantity='нет объёма в части строк')
            limit, percent = alert['max_excess_bytes'], alert['max_excess_percent']
            parts.append('<h3>Порог предупреждения о перерасходе</h3><p>Предупреждение, если провайдер насчитал '
                         'больше шлюза строго более чем на '
                         + ' или на '.join(x for x in (f'{limit} байт' if limit is not None else '',
                                                       f'{percent}% от шлюза' if percent is not None else '') if x)
                         + '. Процент сравнивается точно, без округления.</p>')
            sources = [('По условиям', alert['terms_billed'])]
            if 'invoice_detail' in alert:
                sources.append(('По детализации', alert['invoice_detail']))
            table(['Источник', 'Итог', 'Превышение, байт', 'По байтам', 'По процентам'],
                  [[label, verdicts[c['state']], '—' if c['excess_bytes'] is None else c['excess_bytes'],
                    verdicts.get(c['bytes'], '—'), verdicts.get(c['percent'], '—')] for label, c in sources])
        if 'forecast' in item:
            f = item['forecast']
            parts.append(f"<h3>Прогноз на {f['days']} дн.</h3><p>Замер {f['sample_bytes']} байт за "
                         f"{f['sample_runs']} задач. Для {f['runs']} задач ожидается {f['projected_bytes']} байт. "
                         f"На 1 ГБ хватит примерно на {f['runs_per_gb']} задач.</p>")
            table(['Тариф', 'Ставка, USD', 'За период, USD', 'Сравнение'],
                  [[plans[k], f['rates_usd'][k], cost, 'Минимум' if k in f['lowest_cost_plans'] else '']
                   for k, cost in f['costs_usd'].items()])
        parts.append('</section>')
    parts.append('<p>В выборке указаны попытки. Ошибка сайта не доказывает неисправность прокси. '
                 'Байты проверок включают только записанные тела ответов. Трафик шлюза, заголовки и накладные '
                 'расходы туда не входят. Сверка использует введённые счётчики за одинаковый период и состав '
                 'услуг. Расхождение требует проверки условий тарифа и само по себе не доказывает переплату '
                 'или право на возврат.</p></body></html>')
    return project_sign.sign('\n'.join(parts) + '\n', 'ru', link=False)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid('invalid_arguments')


def _path(value):
    _require(value.strip() and '://' not in value and not value.replace('\\', '/').startswith('//'), 'local_file_required')
    path = Path(value)
    _require(not path.is_symlink(), 'local_file_required')
    return path


def _raw(value, limit):
    path = _path(value)
    _require(path.is_file(), 'local_file_required')
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    _require(len(raw) <= limit, 'input_too_large')
    return raw


def _read(value, limit):
    raw = _raw(value, limit)

    def reject(_):
        raise Invalid('invalid_number')

    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields, parse_constant=reject)


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.provider_audit', description=__doc__, allow_abbrev=False)
    parser.add_argument('--report', required=True, help='saved provider-report/1 JSON')
    parser.add_argument('--terms', required=True, help='local provider-terms/1 JSON')
    parser.add_argument('--output', help='new JSON file instead of stdout')
    parser.add_argument('--html', help='additional new standalone HTML file')
    parser.add_argument('--invoice-csv', help='optional provider-invoice/1 CSV traffic detail')
    try:
        args = parser.parse_args(argv)
        now = time.time()
        invoice = None
        if args.invoice_csv is not None:
            try:
                text = _raw(args.invoice_csv, INVOICE_LIMIT).decode('utf-8-sig')
            except UnicodeDecodeError:
                raise Invalid('invalid_invoice_csv') from None
            invoice = parse_invoice_csv(text, now=now)
        data = build(_read(args.report, 128 * 1024), _read(args.terms, 32 * 1024), now=now, invoice=invoice)
        text = json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'
        files = []
        if args.output is not None:
            files.append((_path(args.output), text))
        if args.html is not None:
            files.append((_path(args.html), html(data)))
        _require(len({p.resolve() for p, _ in files}) == len(files)
                 and all(not p.exists() and p.parent.is_dir() for p, _ in files), 'invalid_destination')
        for path, body in files:
            write_new_file(path, body)
        if args.output is None:
            sys.stdout.write(text)
        return 0
    except Invalid as exc:
        code, line = str(exc), exc.line
    except (ValueError, RecursionError, OverflowError, OSError, RuntimeError):
        code, line = 'cannot_read_or_write', None
    print(json.dumps({'error': code} if line is None else {'error': code, 'line': line}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
