"""Private, offline profiles for a previously approved destination-to-exit assignment."""
from __future__ import annotations

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.base import route_policy
from . import core as vpn_core
from .clients import devices as vpn_devices
from .exits import VpnError
from .personal import MAX_SELECTION


def _assignments(routes, pool, approved_direct):
    if type(routes) not in (list, tuple) or not 1 <= len(routes) <= route_policy.MAX_RULES:
        raise VpnError('invalid_policy')
    rules, ids = [], []
    for pair in routes:
        if (type(pair) not in (tuple, list) or len(pair) != 2 or type(pair[0]) is not str
                or type(pair[1]) is not str):
            raise VpnError('invalid_policy')
        rules.append(dict(match=pair[0], action='allow'))
        ids.append(pair[1])
    if set(ids) - {'DIRECT'} != {item.id for item in pool}:
        raise VpnError('invalid_policy')
    # Share the exact-name grammar with the single-selector device profiles.
    normalized = vpn_devices._destination_rules(dict(schema=1, rules=rules))
    if len({name for name, _ in normalized}) != len(normalized):
        raise VpnError('invalid_policy')
    assignments = [(name, identifier if identifier == 'DIRECT' else 'exit-' + identifier)
                   for (name, _), identifier in zip(normalized, ids, strict=True)]
    direct = tuple(name for name, tag in assignments if tag == 'DIRECT')
    if type(approved_direct) not in (list, tuple) or tuple(approved_direct) != direct:
        raise VpnError('invalid_policy')
    return assignments


def render(kind, exits, routes, *, include_credentials=False, confirm=False, approved_direct=()) -> vpn_core.PrivateConfig:
    """Bind each exact DNS name to one approved exit or a reviewed direct route. No lookup, group or fallback."""
    if type(kind) is not str or kind not in ('clash', 'sing-box'):
        raise VpnError('invalid_kind')
    vpn_devices._check_consent(include_credentials, confirm)
    if type(exits) not in (list, tuple) or not 1 <= len(exits) <= MAX_SELECTION:
        raise VpnError('invalid_pool')
    pool = vpn_devices._approved(exits)
    assignments = _assignments(routes, pool, approved_direct)
    if kind == 'clash':
        rules = ['NETWORK,UDP,REJECT']
        rules.extend(f'DOMAIN,{name},{tag}' for name, tag in assignments)
        rules.append('MATCH,REJECT')
        return vpn_core._encode({
            'mode': 'rule', 'allow-lan': False, 'ipv6': False,
            'proxies': vpn_core._proxies(pool, include_credentials=include_credentials),
            'rules': rules,
        })

    rules = [dict(network='udp', action='reject')]
    rules.extend(dict(domain=[name], action='route', outbound=tag) for name, tag in assignments)
    rules.append(dict(action='reject'))
    document = dict(outbounds=[vpn_devices._outbound(item, include_credentials) for item in pool],
                    route=dict(rules=rules))
    if approved_direct:
        document['outbounds'].append(dict(type='direct', tag='DIRECT'))
        # The general export checker deliberately disallows all direct routes.
        # Only this profile may have that one diagnostic, with the exact scope
        # checked above and independently reviewed on the serialized bytes.
        baseline = '.'.join(map(str, exportsvc.SINGBOX_RULE_ACTIONS_FROM))
        if exportsvc.check_singbox(document, baseline) != (False, ('E_EXPORT_DIRECT_FORBIDDEN',)):
            raise VpnError('incompatible_target')
    elif not vpn_devices._structure_ok(document, None):
        raise VpnError('incompatible_target')
    return vpn_core._encode(document)
