"""Review or explicitly move one owner-approved Webshare IPv4 authorization."""
from __future__ import annotations

import argparse
from datetime import datetime
from decimal import Decimal
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import time
import warnings

import httpx

from .dashboard_widgets import _read_regular_checked
from .route_policy import unique_fields


_BASE = 'https://proxy.webshare.io/api/v2/'
_AUTH = 'proxy/ipauthorization/'
_MAX_BYTES = 256 * 1024
_MAX_AGE = 600
_FIELDS = {'schema', 'approved_at', 'plan_id', 'monthly_price_usd', 'owned_authorization',
           'new_ip', 'exclusive_ip', 'additional_cost_usd'}


class _Refused(ValueError):
    """Fixed diagnostic codes only."""


def _require(ok, reason='invalid_response'):
    if not ok:
        raise _Refused(reason)


def _invalid_constant(_):
    raise ValueError


def _json(raw, reason='invalid_response'):
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields,
                          parse_float=Decimal, parse_constant=_invalid_constant)
    except (ValueError, RecursionError, ArithmeticError):
        raise _Refused(reason) from None
    _require(type(data) is dict, reason)
    return data


def _number(value):
    return type(value) is int and 0 < value < 2**63


def _price(value):
    return type(value) in (int, Decimal) and 0 < value < 10**9


def _ip(value):
    if type(value) is not str:
        return False
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return str(ip) == value and ip.is_global and not ip.is_multicast and not ip.is_reserved


def _time(value):
    if type(value) is str and len(value) <= 40:
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                return stamp.timestamp()
        except (ValueError, OSError, OverflowError):
            pass
    raise _Refused('invalid_time')


def _record(row):
    _require(type(row) is dict and set(row) == {'id', 'ip_address', 'created_at', 'last_used_at'})
    _require(_number(row['id']) and _ip(row['ip_address']))
    created = _time(row['created_at'])
    _require(row['last_used_at'] is None or _time(row['last_used_at']) >= created)
    return row


def _snapshot(path):
    _require('://' not in path and not path.replace('\\', '/').startswith('//'), 'invalid_snapshot')
    info = Path(path).lstat()
    _require(info.st_nlink == 1 and (os.name != 'posix' or info.st_uid == os.getuid()), 'invalid_snapshot')
    data = _json(_read_regular_checked(path, 8192, private_only=True), 'invalid_snapshot')
    _require(set(data) == _FIELDS and data['schema'] == 'webshare-allowlist/1', 'invalid_snapshot')
    _require(_number(data['plan_id']) and _price(data['monthly_price_usd'])
             and type(data['additional_cost_usd']) is int and data['additional_cost_usd'] == 0,
             'cost_unconfirmed')
    _require(data['exclusive_ip'] is True and _ip(data['new_ip']), 'ownership_unconfirmed')
    old = _record(data['owned_authorization'])
    _require(old['ip_address'] != data['new_ip'], 'already_current')
    approved = _time(data['approved_at'])
    _require(_time(old['created_at']) <= approved and 0 <= time.time() - approved <= _MAX_AGE, 'stale_snapshot')
    return data


class _Webshare:
    def __init__(self, wire, key, snapshot):
        self.wire = wire
        self.key = key
        self.snapshot = snapshot
        self.deadline = time.monotonic() + 120
        self.plan = snapshot['plan_id']

    def _request(self, method, path, *, query=None, data=None, expected=200):
        _require(time.monotonic() < self.deadline, 'review_expired')
        request = httpx.Request(method, _BASE + path, params=query, json=data,
                                headers={'Authorization': 'Token ' + self.key, 'Accept': 'application/json',
                                         'Accept-Encoding': 'identity'},
                                extensions={'timeout': httpx.Timeout(6).as_dict()})
        reply = self.wire.handle_request(request)
        try:
            _require(reply.status_code != 429, 'rate_limited')
            _require(reply.status_code == expected, 'provider_refused')
            _require(reply.headers.get('content-encoding', 'identity').lower() == 'identity')
            declared = reply.headers.get('content-length')
            if declared is not None:
                _require(re.fullmatch('[0-9]{1,12}', declared) and int(declared) <= _MAX_BYTES)
            raw = bytearray()
            for chunk in reply.iter_bytes():
                _require(time.monotonic() < self.deadline and len(raw) + len(chunk) <= _MAX_BYTES)
                raw.extend(chunk)
            _require(declared is None or len(raw) == int(declared))
            if expected == 204:
                _require(not raw)
                return None
            return _json(raw)
        finally:
            reply.close()

    def state(self):
        plan = self._request('GET', f'subscription/plan/{self.plan}/')
        _require(_number(plan.get('id')) and plan['id'] == self.plan and plan.get('status') == 'active'
                 and plan.get('proxy_type') in ('shared', 'semidedicated', 'dedicated')
                 and plan.get('is_unlimited_ip_authorizations') is True
                 and _price(plan.get('monthly_price'))
                 and plan['monthly_price'] == self.snapshot['monthly_price_usd'], 'cost_unconfirmed')
        _time(plan.get('updated_at'))
        listing = self._request('GET', _AUTH, query=dict(plan_id=self.plan, page=1, page_size=100))
        rows = listing.get('results')
        _require(type(rows) is list and type(listing.get('count')) is int
                 and listing['count'] == len(rows) <= 100
                 and listing.get('next', False) is None and listing.get('previous', False) is None,
                 'incomplete_list')
        records = {}
        addresses = set()
        for row in rows:
            item = _record(row)
            _require(item['id'] not in records and item['ip_address'] not in addresses, 'ambiguous_list')
            records[item['id']] = item
            addresses.add(item['ip_address'])
        observed = self._request('GET', _AUTH + 'whatsmyip/')
        _require(observed.get('ip_address') == self.snapshot['new_ip'], 'ip_changed')
        return (plan['proxy_type'], plan['updated_at']), records

    def add(self):
        return _record(self._request('POST', _AUTH, query=dict(plan_id=self.plan),
                                     data=dict(ip_address=self.snapshot['new_ip']), expected=201))

    def check_owned(self):
        old = self.snapshot['owned_authorization']
        path = _AUTH + str(old['id']) + '/'
        query = dict(plan_id=self.plan)
        _require(_record(self._request('GET', path, query=query)) == old, 'authorization_changed')

    def remove_owned(self):
        path = _AUTH + str(self.snapshot['owned_authorization']['id']) + '/'
        self._request('DELETE', path, query=dict(plan_id=self.plan), expected=204)


def _review(snapshot, records):
    old = snapshot['owned_authorization']
    others = sorted(set(records) - {old['id']})
    print(f"Webshare plan {snapshot['plan_id']} · active · unlimited IP authorizations\n"
          f"Monthly price USD {snapshot['monthly_price_usd']} · additional cost confirmed by owner USD 0\n"
          f"+ {snapshot['new_ip']}\n- {old['ip_address']} (authorization {old['id']})\n"
          f"Unchanged authorization IDs {others}", file=sys.stderr)


def _confirm(snapshot):
    old = snapshot['owned_authorization']
    phrase = f"MOVE {snapshot['plan_id']} {old['id']} {snapshot['new_ip']}"
    print("Verify the plan and list in your dashboard. Only continue if the new IP is exclusively yours, "
          "unused on other plans or accounts, and both operations are included at no extra cost.\n"
          f"Type {phrase} to proceed.", file=sys.stderr)
    return sys.stdin.readline(128).rstrip('\r\n') == phrase


def _run(args, progress):
    snapshot = _snapshot(args.snapshot)
    old = snapshot['owned_authorization']
    _require(sys.stdin.isatty() and sys.stderr.isatty(), 'private_terminal_required')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        key = getpass.getpass('Webshare API key: ')
    _require(re.fullmatch('[!-~]{1,1024}', key), 'invalid_key')
    with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
        api = _Webshare(wire, key, snapshot)
        plan, records = api.state()
        _require(records.get(old['id']) == old, 'authorization_changed')
        _require(len(records) < 100, 'incomplete_list')
        _require(all(r['ip_address'] != snapshot['new_ip'] for r in records.values()), 'already_authorized')
        _review(snapshot, records)
        if not args.apply:
            progress['state'] = 'preview'
            return
        _require(_confirm(snapshot), 'cancelled')
        _require(api.state() == (plan, records), 'state_changed')
        _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        # From here, a lost response means an unknown outcome. Never retry
        # a write or compensate by deleting an address from a fresh list.
        progress['state'] = 'add_unconfirmed'
        added = api.add()
        _require(added['ip_address'] == snapshot['new_ip'] and added['id'] not in records
                 and added['last_used_at'] is None, 'unexpected_add')
        both = dict(records)
        both[added['id']] = added
        _require(api.state() == (plan, both), 'state_changed')
        progress['state'] = 'added_no_delete'
        api.check_owned()
        _require(_snapshot(args.snapshot) == snapshot, 'snapshot_changed')
        progress['state'] = 'removal_unconfirmed'
        api.remove_owned()
        del both[old['id']]
        _require(api.state() == (plan, both), 'state_changed')
        progress['state'] = 'verified'


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Refused('invalid_arguments')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench provider-allowlist', description=__doc__, allow_abbrev=False)
    parser.add_argument('--snapshot', required=True, action='append', metavar='FILE',
                        help='private owner-approved JSON snapshot')
    parser.add_argument('--apply', action='count', default=0,
                        help='ask for explicit confirmation after the read-only preview')
    return parser


def main(argv=None):
    progress = {'state': 'no_write'}
    try:
        args = _parser().parse_args(argv)
        _require(len(args.snapshot) == 1 and args.apply <= 1, 'invalid_arguments')
        args.snapshot = args.snapshot[0]
        _run(args, progress)
    except _Refused as exc:
        progress['error'] = str(exc)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        progress['error'] = 'cancelled'
    except (httpx.HTTPError, httpx.StreamError, OSError, ValueError, RuntimeError, ArithmeticError):
        progress['error'] = 'unavailable'
    print(json.dumps(progress, sort_keys=True))
    return 0 if 'error' not in progress else (2 if progress['state'] == 'no_write' else 3)


if __name__ == '__main__':
    raise SystemExit(main())
