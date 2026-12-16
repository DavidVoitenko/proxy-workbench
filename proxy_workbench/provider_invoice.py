"""Reconcile selected local CSV columns against settled private gateway usage."""
from __future__ import annotations

from contextlib import ExitStack, closing
from datetime import datetime
import re
import sqlite3
import time

from . import personal, provider_ledger as ledger, provider_report, provider_sync


_MAX = 2**53 - 1
_UNITS = {'B': 1, 'KB': 1000, 'MB': 1000**2, 'GB': 1000**3,
          'KiB': 1024, 'MiB': 1024**2, 'GiB': 1024**3}
_CURRENCIES = ('USD', 'EUR', 'GBP', 'UAH', 'PLN', 'RUB', 'CAD', 'AUD', 'CNY', 'JPY', 'CHF')
_BASE = {'action', 'storage', 'provider', 'start', 'end'}
_COMPARE = _BASE | {'rows', 'unit', 'currency', 'decimal', 'timed'}
_STAMP = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                    r'(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])')


class _Invalid(ValueError):
    def __init__(self, code, row=None):
        self.code = code
        self.row = row
        super().__init__(code)


def _scaled(value, multiplier, separator, row):
    """Exact decimal arithmetic, rejecting partial bytes and sub-micro amounts."""
    if type(value) is not str or len(value) > 30:
        raise _Invalid('invalid_number', row)
    whole, sign, fraction = value.partition(separator)
    if not re.fullmatch('[0-9]{1,16}', whole) or sign and not re.fullmatch('[0-9]{1,12}', fraction):
        raise _Invalid('invalid_number', row)
    number, remainder = divmod(int(whole + fraction) * multiplier, 10**len(fraction))
    if remainder or number > _MAX:
        raise _Invalid('invalid_number', row)
    return number


def _instant(value, row):
    if type(value) is str:
        if re.fullmatch('[0-9]{1,12}', value) and int(value) <= 253402300799:
            return int(value)
        if _STAMP.fullmatch(value):
            try:
                date = datetime.fromisoformat(value)
                if date.tzinfo is not None and 0 <= date.timestamp() <= 253402300799:
                    return int(date.timestamp())
            except (ValueError, OverflowError, OSError):
                pass
    raise _Invalid('invalid_time', row)


def _money(micros):
    whole, part = divmod(micros, 1_000_000)
    return f'{whole}.{part:06d}'.rstrip('0').rstrip('.')


def _bill(body):
    rows = body['rows']
    if (type(rows) is not list or not 1 <= len(rows) <= 4096
            or type(body['unit']) is not str or body['unit'] not in _UNITS
            or body['decimal'] not in ('.', ',') or type(body['timed']) is not bool
            or body['currency'] is not None and body['currency'] not in _CURRENCIES):
        raise _Invalid('invalid_request')
    groups = {}
    billed = money = excluded = missing = 0
    for line, item in enumerate(rows, 2):
        if type(item) is not list or len(item) != 4:
            raise _Invalid('invalid_request', line)
        code, quantity, charge, when = item
        if code is not None and (type(code) is not str or not ledger._ID.fullmatch(code)):
            raise _Invalid('invalid_mapping', line)
        if body['timed']:
            if not body['start'] <= _instant(when, line) < body['end']:
                excluded += 1
                continue
        elif when is not None:
            raise _Invalid('invalid_time', line)
        amount = _scaled(quantity, _UNITS[body['unit']], body['decimal'], line)
        if body['currency'] is None and charge is not None:
            raise _Invalid('invalid_request', line)
        cost = None if charge is None else _scaled(charge, 1_000_000, body['decimal'], line)
        billed += amount
        money += cost or 0
        if max(billed, money) > _MAX:
            raise _Invalid('invalid_number', line)
        group = groups.setdefault(code, dict(lines=0, billed_bytes=0, micros=0, missing=0))
        group['lines'] += 1
        group['billed_bytes'] += amount
        group['micros'] += cost or 0
        if body['currency'] and cost is None:
            group['missing'] += 1
            missing += 1
    if not groups:
        raise _Invalid('empty_window')
    return groups, dict(lines=len(rows) - excluded, excluded=excluded, billed_bytes=billed,
                        amount=_money(money) if body['currency'] and not missing else None,
                        missing_amounts=missing)


def _read(conn, storage, label, start, end, now):
    key = personal._provider_name(label).casefold()
    groups, _, combined = ledger._events(conn, personal._limit_digest(key), start, end)

    def usage(rows):
        return ledger._usage(rows, storage, start, end, now=now)

    unknown = usage(groups.pop(None, []))
    active = {item['account_id']: item['entry'][-12:] for item in ledger._logins(conn, storage)
              if item['label'].casefold() == key and item['created_at'] is not None and item['created_at'] < end}
    readings = {code: usage(rows) for code, rows in groups.items()}
    archived = sorted(code for code, data in readings.items() if code not in active and data['state'] != 'no_data')
    accounts = [dict(account_id=code, entry_code=active.get(code), number=index)
                for index, code in enumerate([*active, *archived], 1)]
    return accounts, readings, unknown, usage(combined)


def _compare(body, bill, accounts, readings, unknown, total):
    """Return display mapping separately. Only report is safe to download."""
    groups, totals = bill
    if not (groups.keys() - {None}) <= {r['account_id'] for r in accounts}:
        raise _Invalid('invalid_mapping')
    unmatched = groups.get(None, {})
    ambiguous = unknown['state'] != 'no_data' or bool(unmatched)
    rows = []
    for account in accounts:
        key = account['account_id']
        invoice = groups.get(key)
        usage = readings.get(key)
        measured = usage['gateway_bytes'] if usage and usage['sessions'] else None
        billed = invoice['billed_bytes'] if invoice else None
        delta = None
        if invoice is None:
            state = 'missing_invoice'
        elif not usage or usage['state'] == 'no_data':
            state = 'missing_history'
        elif ambiguous or usage['state'] != 'complete':
            state = 'incomplete'
        else:
            delta = billed - measured
            state = 'different' if delta else 'equal'
        amount = (_money(invoice['micros']) if invoice and body['currency'] and not invoice['missing'] else None)
        rows.append(dict(number=account['number'], state=state, lines=invoice['lines'] if invoice else 0,
                         billed_bytes=billed, measured_bytes=measured, difference_bytes=delta, amount=amount,
                         missing_amounts=invoice['missing'] if invoice else 0,
                         reasons=usage['reasons'] if usage else ['no_sessions']))
    compared = [row for row in rows if row['difference_bytes'] is not None]
    complete = bool(rows) and len(compared) == len(rows) and total['state'] == 'complete' and not ambiguous
    totals.update(measured_bytes=total['gateway_bytes'] if total['sessions'] else None,
                  unassigned_bytes=unknown['gateway_bytes'], unmatched_lines=unmatched.get('lines', 0),
                  unmatched_bytes=unmatched.get('billed_bytes', 0), compared=len(compared),
                  different=sum(row['state'] == 'different' for row in rows),
                  missing_invoice=sum(row['state'] == 'missing_invoice' for row in rows),
                  missing_history=sum(row['state'] == 'missing_history' for row in rows),
                  difference_bytes=totals['billed_bytes'] - total['gateway_bytes'] if complete else None)
    return dict(schema='provider-invoice/1', start=body['start'], end=body['end'], unit='B',
                currency=body['currency'], complete=complete, totals=totals, accounts=rows,
                unassigned_state=unknown['state'], reasons=total['reasons'])


def handler(app, payload):
    """Authenticated owner POST. Read an open store or the system index in read-only mode."""
    try:
        if type(payload) is not dict or payload.get('action') not in ('accounts', 'compare'):
            raise _Invalid('invalid_request')
        compare = payload['action'] == 'compare'
        if set(payload) != (_COMPARE if compare else _BASE):
            raise _Invalid('invalid_request')
        start, end, storage = payload['start'], payload['end'], payload['storage']
        now = int(time.time())
        if (storage not in provider_sync.STORES or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= now or end - start > 366 * 86400):
            raise _Invalid('invalid_time')
        label = provider_report._provider_label(payload['provider'])
        bill = _bill(payload) if compare else None
        desk = app.personal
        with desk.lock, ExitStack() as stack:
            if desk.closed:
                raise _Invalid('unavailable')
            conn = desk._db.get(storage)
            if storage == 'file' and conn is None:
                raise _Invalid('vault_locked')
            if storage == 'system' and conn is None and desk.path.exists():
                if desk.path.is_symlink() or not desk.path.is_file():
                    raise _Invalid('unavailable')
                conn = stack.enter_context(closing(sqlite3.connect(desk.path.absolute().as_uri() + '?mode=ro',
                                                                   uri=True, timeout=1)))
                conn.execute('PRAGMA trusted_schema=OFF')
                conn.execute('PRAGMA query_only=ON')
                if (conn.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                        or conn.execute('PRAGMA user_version').fetchone()[0] != 1):
                    raise _Invalid('unavailable')
            records = _read(conn, storage, label, start, end, now)
        result = dict(ok=True, accounts=records[0])
        if compare:
            result['report'] = _compare(payload, bill, *records)
        return result
    except _Invalid as exc:
        return dict(ok=False, code=exc.code, **({'row': exc.row} if exc.row else {}))
    except provider_report.ReportError:
        return dict(ok=False, code='invalid_request')
    except (personal.PersonalError, sqlite3.Error, ValueError, TypeError, OverflowError, OSError):
        return dict(ok=False, code='unavailable')
