"""Private, offline profiles for a previously approved destination-to-exit assignment."""
from __future__ import annotations

from . import route_policy, vpn_core, vpn_devices
from .vpn_exits import VpnError
from .vpn_personal import MAX_SELECTION


def _assignments(routes, pool):
    if type(routes) not in (list, tuple) or not 1 <= len(routes) <= route_policy.MAX_RULES:
        raise VpnError('invalid_policy')
    rules, ids = [], []
    for pair in routes:
        if (type(pair) not in (tuple, list) or len(pair) != 2 or type(pair[0]) is not str
                or type(pair[1]) is not str):
            raise VpnError('invalid_policy')
        rules.append(dict(match=pair[0], action='allow'))
        ids.append(pair[1])
    if set(ids) != {item.id for item in pool}:
        raise VpnError('invalid_policy')
    # Share the exact-name grammar with the single-selector device profiles.
    normalized = vpn_devices._destination_rules(dict(schema=1, rules=rules))
    if len({name for name, _ in normalized}) != len(normalized):
        raise VpnError('invalid_policy')
    return [(name, 'exit-' + identifier) for (name, _), identifier in zip(normalized, ids)]


def render(kind, exits, routes, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Bind each exact DNS name to one approved exit. No lookup, group or fallback."""
    if type(kind) is not str or kind not in ('clash', 'sing-box'):
        raise VpnError('invalid_kind')
    vpn_devices._check_consent(include_credentials, confirm)
    if type(exits) not in (list, tuple) or not 1 <= len(exits) <= MAX_SELECTION:
        raise VpnError('invalid_pool')
    pool = vpn_devices._approved(exits)
    assignments = _assignments(routes, pool)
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
    if not vpn_devices._structure_ok(document, None):
        raise VpnError('incompatible_target')
    return vpn_core._encode(document)
