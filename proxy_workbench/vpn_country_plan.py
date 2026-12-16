"""Private country bindings. Only corroborated observations from approved accesses qualify."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re

from . import country_route_review, route_policy, vpn_country_routes, vpn_personal, vpn_sensitive
from .vpn_exits import VpnError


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
    # Domain names are already protected by the destination policy. Keep only
    # their ordered country codes and the exact access-to-country assignment.
    codes: tuple
    bindings: tuple

    def proof_bytes(self):
        return json.dumps((self.codes, self.bindings), separators=(',', ':')).encode('ascii')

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
            assignments = tuple((rule['match'], by_country[code])
                                for rule, code in zip(document['rules'], self.codes, strict=True))
            result = vpn_country_routes.render(kind, members, assignments, include_credentials=credentials,
                                                confirm=confirm).to_bytes()
            if not country_route_review.verify(result, kind, members, assignments, include_credentials=credentials):
                raise VpnError('invalid_policy')
            self.check(pool)
            if pool._approved is not approval:
                raise VpnError('approval_expired')
            return result


def prepare(pool, selection, rows, *, subscription=False):
    """Validate the entire private mapping before requesting credentials."""
    if type(rows) is not list or not 1 <= len(rows) <= route_policy.MAX_RULES:
        raise VpnError('invalid_policy')
    domains, codes = {}, []
    for row in rows:
        if type(row) is not dict or set(row) != {'domain', 'country'}:
            raise VpnError('invalid_policy')
        name, code = row['domain'], row['country']
        if (type(name) is not str or not name.isascii() or type(code) is not str
                or not re.fullmatch('[A-Z]{2}', code) or code == 'ZZ'):
            raise VpnError('invalid_policy')
        try:
            name = vpn_sensitive._name(name)
        except (ValueError, UnicodeError):
            raise VpnError('invalid_policy') from None
        if name in domains:
            raise VpnError('invalid_policy')
        domains[name] = code
        codes.append(code)
    keys = vpn_personal._selection(selection)
    # A single-access grant could be opened on a local listener, which
    # understands site permissions but does not check changing exit regions.
    if subscription and len(keys) < 2:
        raise VpnError('country_minimum')
    bindings = _bindings(pool, keys)
    countries = {code for _, code in bindings}
    if len(countries) != len(bindings) or countries != set(codes):
        raise VpnError('country_unverified')
    policy = dict(schema=1, rules=[dict(match=name, action='allow') for name in domains])
    return policy, CountryPlan(tuple(codes), bindings)
