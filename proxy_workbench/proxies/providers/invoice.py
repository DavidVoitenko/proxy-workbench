"""Compare invoice CSVs and provider counters with settled private gateway usage."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import csv
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import hashlib
import io
from itertools import pairwise
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time

from proxy_workbench.base import paths
from ..own import desk as personal
from . import ledger, report as provider_report, sync as provider_sync


_MAX = 2**53 - 1
_MAX_COUNTER_ROWS = 4096
_UNITS = {'B': 1, 'KB': 1000, 'MB': 1000**2, 'GB': 1000**3,
          'KiB': 1024, 'MiB': 1024**2, 'GiB': 1024**3}
_CURRENCIES = ('USD', 'EUR', 'GBP', 'UAH', 'PLN', 'RUB', 'CAD', 'AUD', 'CNY', 'JPY', 'CHF')
_BASE = {'action', 'storage', 'provider', 'start', 'end'}
_READINGS = _BASE | {'rows', 'unit', 'decimal'}
_COMPARE = _READINGS | {'currency', 'timed'}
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


def _counter_pairs(body):
    """Pair exact per-login observations at both endpoints, independent of row order."""
    rows, unit = body['rows'], body['unit']
    if (type(rows) is not list or not 2 <= len(rows) <= _MAX_COUNTER_ROWS
            or type(unit) is not str or unit not in _UNITS or body['decimal'] not in ('.', ',')):
        raise _Invalid('invalid_request')
    begin, finish = {}, {}
    endpoints = {body['start']: begin, body['end']: finish}
    for line, row in enumerate(rows, 2):
        if type(row) is not list or len(row) != 4:
            raise _Invalid('invalid_request', line)
        code, at, symbol, value = row
        snapshot = endpoints.get(_instant(at, line))
        if snapshot is None:
            raise _Invalid('invalid_time', line)
        if symbol != unit:
            raise _Invalid('unit_mismatch', line)
        if type(code) is not str or not ledger._ID.fullmatch(code) or code in snapshot:
            raise _Invalid('counter_mapping', line)
        snapshot[code] = _scaled(value, _UNITS[unit], body['decimal'], line)
    if begin.keys() != finish.keys():
        raise _Invalid('counter_mapping')
    if any(finish[k] < v for k, v in begin.items()):
        raise _Invalid('counter_reset')
    return {k: (v, finish[k]) for k, v in begin.items()}


def _check_history(conn, body, pairs, *, shared):
    """Cross-check retained settlements against the independent lifetime meter."""
    storage, start, end = body['storage'], body['start'], body['end']
    key = personal._provider_name(body['provider'].strip()).casefold()
    digest = personal._limit_digest(key)
    bindings = {}
    for login in ledger._logins(conn, storage):
        code = login['account_id']
        if code not in pairs:
            continue
        if (login['label'].casefold() != key or not login['created_at'] or login['created_at'] > start
                or code in bindings):
            raise _Invalid('login_changed')
        source, owner = ledger._source(conn, storage, login['entry'])
        if source == 'unknown':
            raise _Invalid('login_changed')
        bindings[code] = (digest, login['revision'], source, owner)
    if bindings.keys() != pairs.keys():
        raise _Invalid('login_changed')
    if shared and len({(source, owner) for _, _, source, owner in bindings.values()}) != 1:
        raise _Invalid('mixed_sources')
    if not ledger._exists(conn, 'private_traffic') or not ledger._exists(conn, 'private_login_identity'):
        raise _Invalid('history_gap')
    retained = dict.fromkeys(pairs, 0)
    for code, began, ended, up, down, *binding in conn.execute("""
            SELECT a.account_id,u.started,u.ended,u.uploaded,u.downloaded,
                   u.provider,a.revision,a.source,a.source_account_id
            FROM private_gateway_usage u JOIN private_gateway_session_account a USING(seq)"""):
        if code not in pairs:
            continue
        if began < end and (ended is None or ended > start) and tuple(binding) != bindings[code]:
            raise _Invalid('login_changed')
        if ended is not None:
            if any(type(n) is not int or not 0 <= n <= _MAX for n in (up, down)):
                raise _Invalid('history_gap')
            retained[code] += up + down
    lifetime = dict(conn.execute("""SELECT m.account_id,t.bytes FROM private_traffic t
        JOIN private_login_identity m USING(id)"""))
    if any(type(lifetime.get(code)) is not int or lifetime[code] != size or size > _MAX
           for code, size in retained.items()):
        raise _Invalid('history_gap')


def _counter_report(conn, body, pairs, accounts, readings, unknown, total, *, shared=False):
    if pairs.keys() != {a['account_id'] for a in accounts}:
        raise _Invalid('counter_mapping')
    if unknown['state'] != 'no_data':
        raise _Invalid('unassigned')
    for usage in [total, *(readings.get(code) for code in pairs)]:
        if not usage:
            raise _Invalid('history_gap')
        # The first session may start after the first reading. Only accept
        # this when the full retained history accounts for all lifetime bytes.
        for reason in usage['reasons']:
            if reason not in ('history_start', 'no_sessions'):
                raise _Invalid(reason)
        if not usage['sessions']:
            raise _Invalid('history_gap')
    _check_history(conn, body, pairs, shared=shared)
    rows = []
    for account in accounts:
        code = account['account_id']
        first, last = pairs[code]
        usage = readings[code]
        change = last - first
        rows.append(dict(number=account['number'], provider_start_bytes=first, provider_end_bytes=last,
                         provider_change_bytes=change, gateway_bytes=usage['gateway_bytes'],
                         failed_bytes=usage['failed_bytes'], sessions=usage['sessions'],
                         provider_minus_gateway_bytes=change - usage['gateway_bytes']))
    change = sum(row['provider_change_bytes'] for row in rows)
    if change > _MAX:
        raise _Invalid('invalid_number')
    totals = dict(provider_change_bytes=change, gateway_bytes=total['gateway_bytes'],
                  failed_bytes=total['failed_bytes'], sessions=total['sessions'],
                  provider_minus_gateway_bytes=change - total['gateway_bytes'],
                  different=sum(row['provider_minus_gateway_bytes'] != 0 for row in rows))
    return dict(schema='provider-readings/1', start=body['start'], end=body['end'], unit='B',
                invoice=False, billing_period_verified=False, payment_status='unknown',
                accounts=rows, totals=totals)


def _check_window(start, end, now):
    if (type(start) is not int or type(end) is not int
            or not 0 <= start < end <= now or end - start > 366 * 86400):
        raise _Invalid('invalid_time')


def handler(app, payload):
    """Authenticated owner POST. Read an open store or the system index in read-only mode."""
    try:
        actions = {'accounts': _BASE, 'compare': _COMPARE, 'readings': _READINGS}
        if type(payload) is not dict or type(payload.get('action')) is not str:
            raise _Invalid('invalid_request')
        action = payload['action']
        if set(payload) != actions.get(action):
            raise _Invalid('invalid_request')
        start, end, storage = payload['start'], payload['end'], payload['storage']
        now = int(time.time())
        if storage not in provider_sync.STORES:
            raise _Invalid('invalid_time')
        _check_window(start, end, now)
        label = provider_report._provider_label(payload['provider'])
        bill = _bill(payload) if action == 'compare' else None
        pairs = _counter_pairs(payload) if action == 'readings' else None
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
                conn.row_factory = sqlite3.Row
                conn.execute('PRAGMA trusted_schema=OFF')
                conn.execute('PRAGMA query_only=ON')
                if (conn.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                        or conn.execute('PRAGMA user_version').fetchone()[0] != 1):
                    raise _Invalid('unavailable')
            records = _read(conn, storage, label, start, end, now)
            result = dict(ok=True, accounts=records[0])
            if pairs is not None:
                result['report'] = _counter_report(conn, payload, pairs, *records)
        if bill is not None:
            result['report'] = _compare(payload, bill, *records)
        return result
    except _Invalid as exc:
        return dict(ok=False, code=exc.code, **({'row': exc.row} if exc.row else {}))
    except provider_report.ReportError:
        return dict(ok=False, code='invalid_request')
    except (personal.PersonalError, sqlite3.Error, ValueError, TypeError, OverflowError, OSError):
        return dict(ok=False, code='unavailable')


# A baseline belongs to the provider connection, not to the display name.
# The same FK policy as provider_usage_snapshot removes it on disconnect.
_BASELINE = """CREATE TABLE IF NOT EXISTS provider_usage_baseline(
    source TEXT PRIMARY KEY REFERENCES provider_account(source) ON DELETE CASCADE,
    binding BLOB NOT NULL, synced REAL NOT NULL, reading INTEGER NOT NULL,
    used_gb REAL NOT NULL, limit_gb REAL, lifetime INTEGER NOT NULL)"""


def _reading(used, limit):
    if (type(used) not in (int, float) or not 0 <= used <= 10**12
            or limit is not None and (type(limit) not in (int, float) or not used < limit <= 10**12)):
        raise _Invalid('invalid_reading')
    # SQLite stores a REAL. Convert each displayed value separately to avoid
    # binary floating-point subtraction or silently rounding fractional bytes.
    size = Decimal(str(used)) * 10**9
    if size != int(size) or size > _MAX:
        raise _Invalid('inexact_reading')
    return int(size)


def _local(conn, login, owner, start, end, now):
    code = login['account_id']
    digest = personal._limit_digest(login['label'].casefold())
    groups, origins, _ = ledger._events(conn, digest, start, end)
    unknown = ledger._usage(groups.get(None, []), 'system', start, end, now=now)
    if unknown['state'] != 'no_data':
        raise _Invalid('unassigned')
    if origins[code] - {('decodo', owner)}:
        raise _Invalid('login_changed')
    if ledger._exists(conn, 'private_gateway_session_account') and conn.execute("""
            SELECT 1 FROM private_gateway_usage u JOIN private_gateway_session_account a USING(seq)
            WHERE (a.account_id=? OR a.source_account_id=?) AND u.started<? AND (u.ended IS NULL OR u.ended>?)
            AND (a.revision!=? OR u.provider!=? OR a.account_id!=?) LIMIT 1""",
            (code, owner, end, start, login['revision'], digest, code)).fetchone():
        raise _Invalid('login_changed')
    return ledger._usage(groups.get(code, []), 'system', start, end, now=now)


def _decodo(conn, action):
    now = time.time()
    account = provider_sync._account(conn, 'decodo')
    if not account or account['failure'] or not ledger._exists(conn, 'provider_usage_snapshot'):
        raise _Invalid('sync_required')
    owner = provider_sync._account_id('system', 'decodo', account['ref'])
    synced = provider_sync._timestamp(account['last_sync'])
    reading = conn.execute("SELECT rowid,used_gb,limit_gb FROM provider_usage_snapshot WHERE source='decodo'").fetchone()
    if not owner or not synced or synced > now or not reading:
        raise _Invalid('sync_required')
    number, used, limit = reading
    size = _reading(used, limit)
    links = provider_sync._links(conn, 'decodo')
    if len(links) != 1:
        raise _Invalid('login_unavailable')
    identity, (entry, _) = next(iter(links.items()))
    login = next((r for r in ledger._logins(conn, 'system') if r['entry'] == entry), None)
    if not login or not re.fullmatch('[a-f0-9]{64}', identity):
        raise _Invalid('login_unavailable')
    binding = hashlib.sha256(repr((owner, identity, entry, login['account_id'],
                                   login['revision'], login['label'])).encode()).digest()
    traffic = ledger._exists(conn, 'private_traffic') and conn.execute(
        'SELECT bytes FROM private_traffic WHERE id=?', (entry,)).fetchone()
    lifetime = traffic[0] if traffic else 0
    if type(lifetime) is not int or not 0 <= lifetime <= _MAX:
        raise _Invalid('invalid_history')
    # Requiring an idle meter since sync pins the settled lifetime counter
    # to the same instant, even for an account with no prior sessions.
    if _local(conn, login, owner, synced, int(now) + 1, int(now))['state'] != 'no_data':
        raise _Invalid('gateway_not_idle_at_sync')
    if action == 'start':
        conn.execute(_BASELINE)
        conn.execute("INSERT OR REPLACE INTO provider_usage_baseline VALUES('decodo',?,?,?,?,?,?)",
                     (binding, synced, number, used, limit, lifetime))
        return dict(state='started', start=synced, provider_start_gb=used)
    previous = ledger._exists(conn, 'provider_usage_baseline') and conn.execute("""
        SELECT binding,synced,reading,used_gb,limit_gb,lifetime
        FROM provider_usage_baseline WHERE source='decodo'""").fetchone()
    if not previous:
        raise _Invalid('start_required')
    key, start, serial, before, previous_limit, initial = previous
    if key != binding:
        raise _Invalid('login_changed')
    if not provider_sync._timestamp(start) or start >= synced:
        raise _Invalid('new_sync_required')
    # INSERT OR REPLACE allocates a fresh rowid per successful refresh.
    # Refuse skipped observations: an intervening decrease could be hidden.
    if type(serial) is not int or number != serial + 1:
        raise _Invalid('reading_gap')
    delta = size - _reading(before, previous_limit)
    if delta < 0 or previous_limit != limit:
        raise _Invalid('counter_reset_or_limit_changed')
    local = _local(conn, login, owner, start, synced, int(now))
    for reason in local['reasons']:
        if reason not in ('history_start', 'no_sessions'):
            raise _Invalid(reason)
    if not local['sessions']:
        raise _Invalid('no_sessions')
    # A recorded baseline proves coverage before the first session only
    # when all bytes are accounted for by fully verified whole sessions.
    if type(initial) is not int or initial < 0 or not traffic or lifetime - initial != local['gateway_bytes']:
        raise _Invalid('history_gap')
    return dict(state='compared', start=start, end=synced, provider_start_gb=before, provider_end_gb=used,
                provider_change_bytes=delta, gateway_bytes=local['gateway_bytes'], sessions=local['sessions'],
                failed_bytes=local['failed_bytes'], provider_minus_gateway_bytes=delta - local['gateway_bytes'])


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Invalid('invalid_arguments')


_DELIMITERS = {'comma': ',', 'semicolon': ';', 'tab': '\t'}
_MAX_CSV = 256 * 1024
_MAX_SNAPSHOTS = 32


def _local_file(path):
    # Reject aliases in the user-selected path. macOS puts its own temporary
    # directories under /var and /tmp, both system aliases for /private.
    if path.drive.startswith('\\\\'):
        raise ValueError
    for parent in reversed(path.parents):
        if sys.platform == 'darwin' and parent in (Path('/var'), Path('/tmp')):
            continue
        info = parent.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError
    info = path.lstat()
    if not paths.regular_file(info) or info.st_nlink != 1:
        raise ValueError
    return info


def _snapshot(path, delimiter):
    """Read one bounded snapshot. Never infer separate endpoints within a file."""
    try:
        before = _local_file(path)
        if not 0 < before.st_size <= _MAX_CSV:
            raise ValueError
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not paths.regular_file(opened) or not os.path.samestat(before, opened):
                raise ValueError
            raw = stream.read(_MAX_CSV + 1)
            if (len(raw) != before.st_size or b'\0' in raw
                    or not paths.unchanged_read(before, opened, os.fstat(stream.fileno()), path.lstat())):
                raise ValueError
        reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''), delimiter=delimiter, strict=True)
        records = (row for row in reader if row)
        if next(records, None) != ['account_id', 'at', 'unit', 'used']:
            raise ValueError
        rows = []
        for row in records:
            if len(row) != 4 or len(rows) >= _MAX_COUNTER_ROWS // 2:
                raise ValueError
            rows.append(row)
        if not rows:
            raise ValueError
    except (OSError, ValueError, csv.Error):
        raise _Invalid('invalid_file') from None
    at = _instant(rows[0][1], 2)
    if rows[0][2] not in _UNITS:
        raise _Invalid('unit_mismatch')
    for line, (_, when, _, _) in enumerate(rows, 2):
        if when != str(at) and not (when.endswith('Z') and _instant(when, line) == at):
            raise _Invalid('invalid_time', line)
    return at, rows


def _projection(rate, remaining, as_of, reset):
    """Round only the final byte and second, as in provider_budget.project."""
    demand = math.ceil(rate * (reset - as_of))
    if demand > _MAX:
        raise _Invalid('invalid_number')
    excess = max(0, demand - remaining)
    hit = as_of + math.ceil(remaining / rate) if remaining and rate else None
    return dict(state='exhausted' if not remaining else 'at_risk' if excess else 'within_limit',
                projected_bytes=demand, excess_bytes=excess, remaining_at_reset_bytes=max(0, remaining - demand),
                exhaust_at=hit if hit is not None and hit < reset else None)


def _forecast(reports, remaining, reset):
    """Combine the same logins over adjacent intervals, weighted by elapsed time."""
    start, as_of = reports[0]['start'], reports[-1]['end']
    rates = {}
    for number, report in enumerate(reports, 1):
        totals = report['totals']
        span = report['end'] - report['start']
        rates[number] = Fraction(totals['provider_change_bytes'], span)
        totals['absolute_difference_bytes'] = abs(totals['provider_minus_gateway_bytes'])
        totals['absolute_login_differences_bytes'] = sum(
            abs(row['provider_minus_gateway_bytes']) for row in report['accounts'])
    totals = {key: sum(report['totals'][key] for report in reports)
              for key in ('provider_change_bytes', 'gateway_bytes', 'failed_bytes', 'sessions',
                          'provider_minus_gateway_bytes', 'absolute_login_differences_bytes')}
    totals['absolute_period_differences_bytes'] = sum(r['totals']['absolute_difference_bytes'] for r in reports)
    if max(totals.values()) > _MAX:
        raise _Invalid('invalid_number')

    def extreme(period):
        return dict(period=period, **_projection(rates[period], remaining, as_of, reset))

    average = Fraction(totals['provider_change_bytes'], as_of - start)
    warnings = ['billing_period_unverified', 'balance_user_supplied']
    if totals['absolute_login_differences_bytes']:
        warnings.append('provider_gateway_difference')
    if not average:
        warnings.append('no_provider_change')
    return dict(schema='provider-readings-forecast/1', unit='B', invoice=False, payment_status='unknown',
                billing_period_verified=False, warnings=warnings, start=start, as_of=as_of, reset_at=reset,
                remaining_bytes=remaining, periods=reports, totals=totals,
                average=_projection(average, remaining, as_of, reset),
                slowest=extreme(min(rates, key=rates.get)), fastest=extreme(max(rates, key=rates.get)))


def _readings_cli(argv):
    from . import replacement as provider_replacement

    parser = _Parser(prog='python -m proxy_workbench provider-invoice readings', allow_abbrev=False,
                     description='Compare consecutive cumulative CSV readings with the System ledger offline.')
    parser.add_argument('--data-dir', '--data', type=Path, action='append', required=True, metavar='DIR',
                        help='existing directory containing personal.sqlite3')
    parser.add_argument('--provider', action='append', required=True, metavar='LABEL', help='local provider label')
    parser.add_argument('--snapshot', type=Path, action='append', required=True, metavar='CSV',
                        help=f'repeat for 2–{_MAX_SNAPSHOTS} files in time order (account_id,at,unit,used)')
    parser.add_argument('--decimal', choices=('.', ','), action='append', metavar='CHAR',
                        help='decimal point (default) or comma')
    parser.add_argument('--delimiter', choices=_DELIMITERS, action='append', help='default is comma')
    parser.add_argument('--remaining-bytes', action='append', metavar='N',
                        help='shared bytes left at the last snapshot (requires --reset-at and 3+ snapshots)')
    parser.add_argument('--reset-at', action='append', metavar='UTC',
                        help='forecast from the last snapshot to this reset (Unix seconds or ISO with zone)')
    location = {}
    forecast = False
    try:
        args = parser.parse_args(argv)
        options = (args.data_dir, args.provider, args.decimal, args.delimiter, args.remaining_bytes, args.reset_at)
        if not 2 <= len(args.snapshot) <= _MAX_SNAPSHOTS or any(v and len(v) > 1 for v in options):
            raise _Invalid('invalid_arguments')
        if args.remaining_bytes or args.reset_at:
            if not args.remaining_bytes or not args.reset_at or len(args.snapshot) < 3:
                raise _Invalid('invalid_arguments')
            remaining = args.remaining_bytes[0]
            if not re.fullmatch('[0-9]{1,16}', remaining) or int(remaining) > _MAX:
                raise _Invalid('invalid_number')
            reset = _instant(args.reset_at[0], None)
            forecast = True
        label = provider_report._provider_label(args.provider[0])
        delimiter = _DELIMITERS[(args.delimiter or ['comma'])[0]]
        decimal = (args.decimal or ['.'])[0]
        snapshots = []
        for number, path in enumerate(args.snapshot, 1):
            location = dict(snapshot=number)
            snapshots.append(_snapshot(path, delimiter))
        location = {}
        if forecast and not 0 < reset - snapshots[-1][0] <= 366 * 86400:
            raise _Invalid('invalid_time')
        data = args.data_dir[0]
        _local_file(data / personal.PRIVATE_DB)
        # One read transaction pins all intervals to the same retained history.
        reports = []
        with provider_replacement._index(data, write=False) as conn:
            now = int(time.time())
            for period, ((start, first), (end, last)) in enumerate(pairwise(snapshots), 1):
                location = dict(period=period)
                _check_window(start, end, now)
                body = dict(storage='system', provider=label, start=start, end=end,
                            rows=first + last, unit=first[0][2], decimal=decimal)
                pairs = _counter_pairs(body)
                records = _read(conn, 'system', label, start, end, now)
                reports.append(_counter_report(conn, body, pairs, *records, shared=forecast))
        location = {}
        if forecast:
            result = _forecast(reports, int(remaining), reset)
        else:
            result = reports[0] if len(reports) == 1 else dict(schema='provider-readings-series/1', periods=reports)
    except _Invalid as exc:
        result = dict(error=exc.code, **location)
        if forecast and location:
            result['warning'] = 'incomplete_series'
    except provider_report.ReportError:
        result = dict(error='invalid_request')
    except (OSError, sqlite3.Error, ValueError, TypeError, ArithmeticError, personal.PersonalError):
        result = dict(error='unavailable')
    print(json.dumps(result, sort_keys=True))
    return 2 if 'error' in result else 0


def _parser():
    parser = _Parser(prog='python -m proxy_workbench provider-invoice', allow_abbrev=False,
                     description='Compare saved System readings with local gateway usage offline.',
                     epilog='For two or more cumulative CSV files, use provider-invoice readings --help.')
    parser.add_argument('action', choices=('start', 'compare'),
                        help='start replaces the Decodo baseline, compare reads it after one refresh')
    parser.add_argument('--data-dir', '--data', type=Path, action='append', required=True,
                        help='existing personal data directory containing personal.sqlite3')
    return parser


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == 'readings':
        return _readings_cli(argv[1:])

    from . import replacement as provider_replacement

    try:
        args = _parser().parse_args(argv)
        if len(args.data_dir) != 1:
            raise _Invalid('invalid_arguments')
        with provider_replacement._index(args.data_dir[0], write=args.action == 'start') as conn:
            result = _decodo(conn, args.action)
    except _Invalid as exc:
        result = dict(error=exc.code)
    except (OSError, sqlite3.Error, ValueError, TypeError, ArithmeticError, personal.PersonalError):
        result = dict(error='unavailable')
    print(json.dumps(dict(schema='decodo-readings/1', storage='system', invoice=False,
                          billing_period_verified=False, **result), sort_keys=True))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    raise SystemExit(main())
