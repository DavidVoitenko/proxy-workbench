"""One owner-declared quota, without sharing or modifying gateway limits."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from fractions import Fraction
import hashlib
import math
import time

from proxy_workbench.base import file_vault
from ..own import desk as personal, usage as personal_usage
from . import budget as provider_budget, ledger, sync as provider_sync
from ..own.desk import PersonalError
from .forecast import _connection
from .invoice import _projection


_MAX = provider_budget._MAX
_TTL = 600
_FIELDS = {'action', 'issued_at', 'accounts', 'start', 'reset_at', 'limit_bytes'}
_SCHEMA = 'combined-quota/1'


def _available(desk, storage):
    if storage == 'system' and desk._file_only:
        return False
    vault = getattr(desk, '_' + storage)
    if storage == 'file':
        if vault is None or vault.locked:
            return False
        try:
            vault.require_current(vault.unlock_id)
        except file_vault.VaultError:
            return False
    # The system index can be read without opening the OS keychain.
    return vault is None or not (vault.locked or getattr(vault, 'expired', False))


def _choices(desk, conn, storage, issued, now):
    today = date.today().isoformat()
    unlock = desk._file.unlock_id if storage == 'file' else None
    for login in ledger._logins(conn, storage):
        if (login['expires'] and login['expires'] < today or not login['created_at']
                or login['created_at'] > now + 1):
            continue
        source, owner = ledger._source(conn, storage, login['entry'])
        if source == 'unknown':
            continue
        synced = None
        if source != 'manual':
            provider = provider_sync._account(conn, source)
            synced = provider_sync._timestamp(provider['last_sync'])
            if not synced or synced > now + 1 or provider['failure'] or provider_sync._awaiting_review(conn, provider):
                continue
        # A desk restart, file relock, edit, credential rotation or unlink
        # invalidates the displayed choice. No credentials enter the binding.
        binding = (storage, issued, unlock, login['entry'], login['account_id'], login['revision'],
                   login['created_at'], login['expires'], login['label'], source, owner, synced)
        key = hashlib.blake2s(repr(binding).encode(), key=desk._check_seed, person=b'quota-v1', digest_size=16).hexdigest()
        choice = dict(storage=storage, key=key, provider=login['label'], source=source,
                      entry_code=login['entry'][-12:], expires=login['expires'])
        yield choice, login, (personal._limit_digest(login['label'].casefold()), login['revision'], source, owner)


def _selection(body, now):
    mode = 'remaining_bytes' if 'remaining_bytes' in body else 'external_bytes'
    if (set(body) != _FIELDS | {mode} or any(type(body[field]) is not int or not 0 <= body[field] <= _MAX
            for field in ('start', 'reset_at', 'issued_at', 'limit_bytes', mode))
            or not body['start'] < now < body['reset_at'] <= body['start'] + 366 * 86400
            or type(body['accounts']) is not list or not 2 <= len(body['accounts']) <= 128):
        raise PersonalError('invalid_request')
    if not 0 <= now - body['issued_at'] < _TTL:
        raise PersonalError('invalid_selection')
    selected = defaultdict(set)
    for row in body['accounts']:
        if (type(row) is not dict or set(row) != {'storage', 'key'} or row['storage'] not in provider_sync.STORES
                or type(row['key']) is not str or not ledger._ID.fullmatch(row['key'])
                or row['key'] in selected[row['storage']]):
            raise PersonalError('invalid_request')
        selected[row['storage']].add(row['key'])
    if len(selected) < 2:
        raise PersonalError('invalid_request')
    return selected


def _measure(conn, storage, chosen, start, now, stamps):
    """Scan once per store. A lifetime count is a cross-check, never another charge."""
    reasons = defaultdict(set)
    events = defaultdict(list)
    by_label = defaultdict(set)
    for account, (_, _, binding) in chosen.items():
        by_label[binding[0]].add(account)
    linked = ledger._exists(conn, 'private_gateway_session_account')
    if ledger._exists(conn, 'private_gateway_usage') and linked:
        maximum = personal_usage.MAX_SESSIONS + personal.MAX_ROWS
        rows = conn.execute("""SELECT u.started,u.ended,u.uploaded,u.downloaded,u.failed,
            u.requests,u.errors,u.verified,a.account_id,u.provider,a.revision,a.source,a.source_account_id
            FROM private_gateway_usage u LEFT JOIN private_gateway_session_account a USING(seq)
            ORDER BY u.seq LIMIT ?""", (maximum + 1,))
        for i, row in enumerate(rows):
            if i >= maximum:
                raise PersonalError('unavailable')
            code, digest = row[8:10]
            began, ended, up, down = row[:4]
            if type(began) is not int or (ended is not None and type(ended) is not int):
                raise PersonalError('invalid_record')
            if code not in chosen:
                if (ended is None or ended > start) and (type(code) is not str or not ledger._ID.fullmatch(code)):
                    for account in by_label.get(digest, ()):
                        reasons[account].add('unassigned')
                continue
            events[code].append(tuple(row[:8]))
            if began == now:
                reasons[code].add('unfinished_session' if ended is None else 'session_overlap')
            if ended is not None and ended <= start:
                continue
            if tuple(row[9:]) != chosen[code][2] or began < int(chosen[code][1]['created_at']):
                reasons[code].add('login_changed')
            if ended is not None and type(up) is int and type(down) is int and up + down:
                # A copied journal can have new sequence numbers, account IDs,
                # labels and ancillary counters. Never guess which copy is real.
                for stamp in (('window', began, ended), ('start', began, up + down), ('end', ended, up + down)):
                    if stamp in stamps:
                        reasons[code].add('duplicate')
                    stamps.add(stamp)
    lifetime = dict(conn.execute('SELECT id,bytes FROM private_traffic')) if ledger._exists(
        conn, 'private_traffic') else {}
    holds = dict(conn.execute('SELECT id,ceiling FROM private_holds')) if ledger._exists(
        conn, 'private_holds') else {}
    for code, (choice, login, _) in chosen.items():
        rows = events[code]
        usage = ledger._usage(rows, storage, start, now)
        reasons[code].update(set(usage['reasons']) - {'history_start'})
        total = lifetime.get(login['entry'])
        if (type(total) is not int or not 0 <= total <= _MAX or login['entry'] in holds
                or any(type(n) is not int or n < 0 for row in rows if row[1] is not None for n in row[2:4])
                or total != sum(row[2] + row[3] for row in rows if row[1] is not None)):
            reasons[code].add('history_gap')
        yield dict(storage=storage, key=choice['key'], sessions=usage['sessions'],
                   gateway_bytes=None if reasons[code] else usage['gateway_bytes'], reasons=sorted(reasons[code]))


def _forecast(body, rows, now):
    result = dict(schema=_SCHEMA, start=body['start'], as_of=now, reset_at=body['reset_at'],
                  limit_bytes=body['limit_bytes'], accounts=rows, payment_status='unknown',
                  billing_period_verified=False, totals=None, forecast=None,
                  reasons=sorted({r for row in rows for r in row['reasons']}))
    if result['reasons']:
        return result
    gateway = sum(row['gateway_bytes'] for row in rows)
    limit = body['limit_bytes']
    if 'remaining_bytes' in body:
        used = limit - body['remaining_bytes']
        if used < gateway:
            result['reasons'].append('conflict')
            return result
    else:
        used = gateway + body['external_bytes']
    if used > _MAX:
        raise PersonalError('invalid_request')
    remaining = max(0, limit - used)
    result['totals'] = dict(gateway_bytes=gateway, external_bytes=used - gateway,
                            used_bytes=used, remaining_bytes=remaining)
    rate = Fraction(used, now - body['start'])
    daily = math.ceil(rate * 86400)
    if daily > _MAX or used + math.ceil(rate * (body['reset_at'] - now)) > _MAX:
        result['reasons'].append('range')
        return result
    future = _projection(rate, remaining, now, body['reset_at'])
    demand = used + future['projected_bytes']
    result['forecast'] = dict(state=future['state'], daily_bytes=daily, projected_bytes=demand,
                              excess_bytes=max(0, demand - limit), exhaust_at=future['exhaust_at'],
                              remaining_at_reset_bytes=future['remaining_at_reset_bytes'])
    return result


def read(desk, body):
    """Called under the owner route's desk lock. Never create an index."""
    now = int(time.time())
    listing = body == {'action': 'combined-options'}
    if not listing and body['action'] != 'combined-forecast':
        raise PersonalError('invalid_request')
    selection = None if listing else _selection(body, now)
    issued = now if listing else body['issued_at']
    rows, unavailable = [], []
    stamps, identities = set(), set()
    for storage in provider_sync.STORES:
        if selection and storage not in selection:
            continue
        if not _available(desk, storage):
            if selection:
                raise PersonalError('vault_locked')
            unavailable.append(storage)
            continue
        with _connection(desk, storage) as conn:
            choices = _choices(desk, conn, storage, issued, now)
            if listing:
                rows.extend(choice for choice, _, _ in choices)
                continue
            chosen = {}
            for choice, login, binding in choices:
                if choice['key'] in selection[storage]:
                    code = login['account_id']
                    if code in identities or login['entry'] in identities:
                        raise PersonalError('invalid_selection')
                    identities.update((code, login['entry']))
                    chosen[code] = (choice, login, binding)
            if len(chosen) != len(selection[storage]):
                raise PersonalError('invalid_selection')
            rows.extend(_measure(conn, storage, chosen, body['start'], now, stamps))
    if listing:
        return dict(schema=_SCHEMA, issued_at=issued, expires_at=issued + _TTL, accounts=rows, unavailable=unavailable)
    return _forecast(body, rows, now)
