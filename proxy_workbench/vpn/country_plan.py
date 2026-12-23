"""Private country bindings. Only corroborated observations from approved accesses qualify."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re

from . import (
    country_route_review, country_routes as vpn_country_routes, personal as vpn_personal, sensitive as vpn_sensitive,
)
from proxy_workbench.base import route_policy
from .exits import VpnError


def _bindings(pool, keys):
    with pool._desk.lock:
        available = pool._available(set(keys))
        now = pool._clock()
        result = []
        for key in keys:
            if key not in available:
                raise VpnError('country_unverified')
            code = vpn_personal.observed_country(available[key][1], now=now)
            if code is None:
                raise VpnError('country_unverified')
            result.append((key, code))
        return tuple(sorted(result))


@dataclass(frozen=True, repr=False, slots=True)
class CountryPlan:
    # Keep the approval in memory. Recovery and grant verification use digests.
    codes: tuple
    bindings: tuple
    approved_direct: tuple = ()

    def proof_bytes(self):
        scope = (self.codes, self.bindings)
        if self.approved_direct:
            scope += (self.approved_direct,)
        return json.dumps(scope, separators=(',', ':')).encode('ascii')

    def check(self, pool):
        if _bindings(pool, [key for key, _ in self.bindings]) != self.bindings:
            raise VpnError('country_unverified')

    def render(self, pool, kind, document, credentials, confirm):
        with pool._desk.lock:
            approval = pool._approved
            exits, codes = pool.resolve_countries()
            members = tuple(exits)
            by_key = tuple(sorted((grant.key, code) for grant, code in zip(approval, codes, strict=True)))
            if by_key != self.bindings or pool._approved is not approval:
                raise VpnError('country_unverified')
            by_country = dict(zip(codes, (item.id for item in members), strict=True))
            if document is None or any(rule['action'] != 'allow' for rule in document['rules']):
                raise VpnError('invalid_policy')
            if len(document['rules']) != len(self.codes):
                raise VpnError('invalid_policy')
            assignments = tuple((rule['match'], 'DIRECT' if code == 'DIRECT' else by_country[code])
                                for rule, code in zip(document['rules'], self.codes, strict=True))
            result = vpn_country_routes.render(kind, members, assignments, include_credentials=credentials,
                                                confirm=confirm, approved_direct=self.approved_direct).to_bytes()
            if not country_route_review.verify(result, kind, members, assignments, include_credentials=credentials,
                                               approved_direct=self.approved_direct):
                raise VpnError('invalid_policy')
            self.check(pool)
            if pool._approved is not approval:
                raise VpnError('approval_expired')
            return result


def _destinations(rows):
    """Expand the desktop domain + www preset in rule order before checking consent."""
    if type(rows) is not list or not 1 <= len(rows) <= route_policy.MAX_RULES:
        raise VpnError('invalid_policy')
    domains = {}

    def add(name, code):
        if type(name) is not str or not name.isascii() or len(domains) >= route_policy.MAX_RULES:
            raise VpnError('invalid_policy')
        try:
            name = vpn_sensitive._name(name)
        except (ValueError, UnicodeError):
            raise VpnError('invalid_policy') from None
        if name in domains:
            raise VpnError('invalid_policy')
        domains[name] = code
        return name

    for row in rows:
        if type(row) is not dict or type(row.get('country')) is not str:
            raise VpnError('invalid_policy')
        code = row['country']
        if code == 'DIRECT' and row.keys() == {'country', 'domains_with_www'}:
            bases = row['domains_with_www']
            if type(bases) is not list or not bases or len(domains) + 2 * len(bases) > route_policy.MAX_RULES:
                raise VpnError('invalid_policy')
            for base in bases:
                name = add(base, code)
                if name.startswith('www.'):
                    raise VpnError('invalid_policy')
                add('www.' + name, code)
        elif row.keys() == {'domain', 'country'} and re.fullmatch('[A-Z]{2}|DIRECT', code) and code != 'ZZ':
            add(row['domain'], code)
        else:
            raise VpnError('invalid_policy')
    return domains


def prepare(pool, selection, rows, *, subscription=False, approved_direct=(), confirm_direct=False,
            confirm_direct_subscription=False):
    """Validate the entire private mapping before requesting credentials."""
    domains = _destinations(rows)
    codes = tuple(domains.values())
    direct = tuple(name for name, code in domains.items() if code == 'DIRECT')
    if (confirm_direct is not bool(direct) or type(approved_direct) not in (tuple, list)
            or tuple(approved_direct) != direct or confirm_direct_subscription is not bool(subscription and direct)):
        raise VpnError('invalid_policy')
    keys = vpn_personal._selection(selection)
    # A single-access grant could be opened on a local listener, which
    # understands site permissions but does not check changing exit regions.
    if subscription and len(keys) < 2:
        raise VpnError('country_minimum')
    bindings = _bindings(pool, keys)
    countries = {code for _, code in bindings}
    if len(countries) != len(bindings) or countries != set(codes) - {'DIRECT'}:
        raise VpnError('country_unverified')
    policy = dict(schema=1, rules=[dict(match=name, action='allow') for name in domains])
    return policy, CountryPlan(codes, bindings, direct)
