"""Audit saved provider samples, invoice counters and explicit plan prices offline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
import json
from pathlib import Path
import re
import sys
import time

from . import personal_history as history, provider_report as report
from .redirect_compare import write_new_file
from .route_policy import unique_fields


GB = 1_000_000_000
MAX_BYTES = 2**53 - 1
MAX_DATE = 253402300799
ERRORS = ('proxy', 'site', 'network', 'other')


class Invalid(ValueError):
    """Fixed diagnostic codes only."""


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
                     ('refund_until', 'refund_max_bytes', 'renewal_at', 'usage', 'forecast', 'exclusive_batch')))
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
    return item


def build(data, terms, *, now=None):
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
        return dict(schema='provider-audit/1', as_of=now, report_at=data['generated_at'],
                    sample_per_profile=data['sample'], providers=items,
                    limits=['sample_not_inventory', 'check_bodies_exclude_gateway_and_overhead',
                            'manual_counters_same_scope_required', 'estimates_not_refund_decisions'])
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
    return '\n'.join(parts) + '\n'


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid('invalid_arguments')


def _path(value):
    _require(value.strip() and '://' not in value and not value.replace('\\', '/').startswith('//'), 'local_file_required')
    path = Path(value)
    _require(not path.is_symlink(), 'local_file_required')
    return path


def _read(value, limit):
    path = _path(value)
    _require(path.is_file(), 'local_file_required')
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    _require(len(raw) <= limit, 'input_too_large')

    def reject(_):
        raise Invalid('invalid_number')

    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields, parse_constant=reject)


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.provider_audit', description=__doc__, allow_abbrev=False)
    parser.add_argument('--report', required=True, help='saved provider-report/1 JSON')
    parser.add_argument('--terms', required=True, help='local provider-terms/1 JSON')
    parser.add_argument('--output', help='new JSON file instead of stdout')
    parser.add_argument('--html', help='additional new standalone HTML file')
    try:
        args = parser.parse_args(argv)
        data = build(_read(args.report, 128 * 1024), _read(args.terms, 32 * 1024))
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
        code = str(exc)
    except (ValueError, RecursionError, OverflowError, OSError, RuntimeError):
        code = 'cannot_read_or_write'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
