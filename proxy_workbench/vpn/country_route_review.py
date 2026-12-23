"""Verify a private country-routing profile against the approved selection, offline."""
from __future__ import annotations

import json

from .clients import policy_review as device_policy_review, devices as vpn_devices
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from . import sensitive as vpn_sensitive
from .personal import MAX_SELECTION


def _routes(routes, pool, approved_direct):
    if type(routes) not in (tuple, list) or not 1 <= len(routes) <= route_policy.MAX_RULES:
        raise ValueError
    seen, used, expected = set(), set(), []
    for pair in routes:
        if type(pair) not in (tuple, list) or len(pair) != 2:
            raise ValueError
        domain, exit_id = pair
        if type(domain) is not str or not domain.isascii() or type(exit_id) is not str:
            raise ValueError
        name = vpn_sensitive._name(domain)
        if name in seen:
            raise ValueError
        seen.add(name)
        if exit_id == 'DIRECT':
            expected.append((name, 'DIRECT'))
            continue
        if len(exit_id) != 64:
            raise ValueError
        used.add(exit_id)
        expected.append((name, 'exit-' + exit_id))
    if used != {item.id for item in pool}:
        raise ValueError
    if (type(approved_direct) not in (list, tuple)
            or tuple(name for name, tag in expected if tag == 'DIRECT') != tuple(approved_direct)):
        raise ValueError
    return expected


def _review_members(rows, pool, kind, credentials):
    # The existing structural parser checks strict types, TLS settings,
    # credential pairing, SOCKS version and the absence of unknown fields.
    clash = kind == 'clash'
    tags = device_policy_review._members(rows, clash=clash)
    if tags != ['exit-' + item.id for item in pool]:
        return False
    for row, item in zip(rows, pool):
        if row['type'] == 'http':
            scheme = 'https' if row.get('tls') else 'http'
        else:
            scheme = 'socks5'
        observed = (scheme, row['server'], row['port' if clash else 'server_port'],
                    row.get('username'), row.get('password'))
        if observed != vpn_devices._expected(kind, item, credentials):
            return False
    return True


def verify(content: bytes, kind: str, exits, routes, *, include_credentials=False, approved_direct=()) -> bool:
    """Compare every exit and route, revealing no profile data or parser diagnostics."""
    if (type(content) is not bytes or not 0 < len(content) <= device_policy_review._MAX_BYTES
            or type(kind) is not str or kind not in ('clash', 'sing-box')
            or type(include_credentials) is not bool
            or type(exits) not in (list, tuple) or not 1 <= len(exits) <= MAX_SELECTION):
        return False
    try:
        pool = vpn_devices._approved(exits)
        expected = _routes(routes, pool, approved_direct)
        doc = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if type(doc) is not dict:
            return False
        if kind == 'clash':
            if (set(doc) != {'mode', 'allow-lan', 'ipv6', 'proxies', 'rules'} or doc['mode'] != 'rule'
                    or doc['allow-lan'] is not False or doc['ipv6'] is not False):
                return False
            members, rules = doc['proxies'], doc['rules']
            if (type(rules) is not list or len(rules) != len(expected) + 2
                    or rules[0] != 'NETWORK,UDP,REJECT' or rules[-1] != 'MATCH,REJECT'):
                return False
            if any(rule.split(',') != ['DOMAIN', name, tag]
                   for rule, (name, tag) in zip(rules[1:-1], expected)):
                return False
        else:
            if set(doc) != {'outbounds', 'route'} or set(doc['route']) != {'rules'}:
                return False
            members, rules = doc['outbounds'], doc['route']['rules']
            if approved_direct:
                if type(members) is not list or members[-1] != {'type': 'direct', 'tag': 'DIRECT'}:
                    return False
                members = members[:-1]
            if (type(rules) is not list or len(rules) != len(expected) + 2
                    or rules[0] != {'network': 'udp', 'action': 'reject'}
                    or rules[-1] != {'action': 'reject'}):
                return False
            if any(rule != {'domain': [name], 'action': 'route', 'outbound': tag}
                   for rule, (name, tag) in zip(rules[1:-1], expected)):
                return False
        return _review_members(members, pool, kind, include_credentials)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        return False
