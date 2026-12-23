"""Estimate monthly VPS charges offline from an operator's local quote."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, localcontext

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.sites import integrity
from . import port as ssh_port, port_saved as ssh_port_saved
from .port import _require
from ..exits import VpnError

MAX_QUOTE_BYTES = 65536
_AMOUNTS = {'monthly', 'hourly', 'hours', 'ip_monthly', 'fees_monthly',
            'projected_gb', 'included_gb', 'extra_per_gb'}
_FIELDS = _AMOUNTS | {'provider', 'currency', 'count', 'profiles'}
_DECIMAL = re.compile(r'[0-9]{1,12}(?:\.[0-9]{1,12})?')


def _text(value):
    if value is None:
        return None
    result = format(value, 'f')
    return result.rstrip('0').rstrip('.') if '.' in result else result


def _price(item):
    _require(type(item) is dict and item.keys() <= _FIELDS, 'invalid_quote')
    provider, currency, count = item.get('provider'), item.get('currency'), item.get('count')
    _require(type(provider) is str and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}', provider)
             and not backup_guard.contains_credential(provider), 'invalid_quote_provider')
    _require(type(currency) is str and re.fullmatch('[A-Z]{3}', currency), 'invalid_quote_currency')
    _require(type(count) is int and 1 <= count <= 10000, 'invalid_quote_count')
    values = {}
    for key in _AMOUNTS.intersection(item):
        value = item[key]
        _require(type(value) is str and _DECIMAL.fullmatch(value), 'invalid_quote_amount')
        values[key] = Decimal(value)
    _require('hours' not in values or 'hourly' in values and values['hours'] <= 744, 'invalid_quote_hours')

    missing = [k for k in ('ip_monthly', 'fees_monthly', 'included_gb', 'projected_gb') if k not in values]
    compute = values.get('monthly')
    if 'hourly' in values:
        if 'hours' not in values:
            compute = None
            missing.append('hours')
        else:
            charge = values['hourly'] * values['hours']
            compute = charge if compute is None else min(charge, compute)
    elif compute is None:
        missing.append('monthly_or_hourly')

    extra = traffic = None
    if 'included_gb' in values and 'projected_gb' in values:
        extra = max(Decimal(0), values['projected_gb'] - values['included_gb'])
        if extra and 'extra_per_gb' not in values:
            missing.append('extra_per_gb')
        else:
            traffic = extra * values.get('extra_per_gb', Decimal(0))

    ip, fees = values.get('ip_monthly'), values.get('fees_monthly')
    total = None if missing else compute + ip + fees + traffic
    unit = dict(compute=_text(compute), ip=_text(ip), fees=_text(fees), extra_gb=_text(extra),
                traffic=_text(traffic), total=_text(total))
    return dict(item, missing=missing, per_vps=unit, monthly_total=_text(None if missing else total * count))


def estimate(paths, profiles=None):
    """Bind even unused rates and assumptions to this review, without storing the quote."""
    if type(paths) is bytes:
        # Desktop supplies the bytes selected in the browser, never a server-side path.
        raw = paths
        _require(0 < len(raw) <= MAX_QUOTE_BYTES, 'invalid_quote')
    else:
        _require(len(paths) == 1, 'invalid_arguments')
        try:
            raw = integrity._read_stable(paths[0], MAX_QUOTE_BYTES)
        except (ValueError, OSError):
            raise VpnError('invalid_quote') from None
    try:
        quote = json.loads(raw.decode('utf-8'), object_pairs_hook=backup_guard.unique_members)
    except (ValueError, RecursionError):
        raise VpnError('invalid_quote') from None
    _require(type(quote) is dict and set(quote) == {'schema', 'items'} and quote['schema'] == 'ssh-vps-quote/1'
             and type(quote['items']) is list and 1 <= len(quote['items']) <= 128, 'invalid_quote')

    assigned = set()
    totals = {}
    # Two 24-digit factors, a five-digit count and at most 128 summed rows.
    with localcontext(prec=64):
        items = [_price(item) for item in quote['items']]
        for item in items:
            if profiles is not None or 'profiles' in item:
                names = item.get('profiles')
                _require(type(names) is list and 1 <= len(names) <= 8, 'quote_profiles')
                for name in names:
                    _require(type(name) is str and ssh_port_saved.NAME.fullmatch(name)
                             and name not in assigned, 'quote_profiles')
                    assigned.add(name)
            currency, total = item['currency'], item['monthly_total']
            prior = totals.get(currency, Decimal(0))
            totals[currency] = None if total is None or prior is None else prior + Decimal(total)
    _require(profiles is None or assigned == set(profiles), 'quote_profiles')
    return dict(source='operator_quote', quote_sha256=hashlib.sha256(raw).hexdigest(),
                complete=None not in totals.values(), count=sum(item['count'] for item in items),
                items=items, monthly_by_currency={key: _text(value) for key, value in totals.items()})


def _parser():
    parser = ssh_port._Parser(prog='proxy-workbench ssh-port estimate', description=__doc__, allow_abbrev=False)
    parser.add_argument('--quote', action='append', required=True, metavar='FILE',
                        help='Local ssh-vps-quote/1 JSON. See docs/gateway/ssh-port.md for fields.')
    return parser


def run(argv):
    result = estimate(_parser().parse_args(argv).quote)
    print(json.dumps({'state': 'estimate' if result['complete'] else 'incomplete', 'monthly_cost': result}))
    return 0 if result['complete'] else 1
