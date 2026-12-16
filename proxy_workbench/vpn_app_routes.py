"""Private, offline Mihomo profile for one approved exit and named TCP clients."""
from __future__ import annotations

import hmac
import json
import re

from . import device_policy_review, personal, route_policy, vpn_core, vpn_devices
from .vpn_exits import VpnError


MAX_APPS = 64
MAX_NAME = 128
_MAX_BYTES = 64 * 1024
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+ -]*')


def _selection(exits, apps):
    if type(exits) not in (tuple, list) or len(exits) != 1:
        raise VpnError('invalid_pool')
    exit_, = vpn_devices._approved(exits)
    if type(apps) is not list or not 1 <= len(apps) <= MAX_APPS:
        raise VpnError('invalid_apps')
    seen = set()
    for name in apps:
        if (type(name) is not str or len(name) > MAX_NAME or not _NAME.fullmatch(name)
                or name.endswith((' ', '.')) or name.lower() in seen):
            raise VpnError('invalid_apps')
        seen.add(name.lower())
    return exit_


def render(exits, apps, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Build a TCP allowlist with no selector, direct route or listener."""
    vpn_devices._check_consent(include_credentials, confirm)
    exit_ = _selection(exits, apps)
    proxies = vpn_core._proxies([exit_], include_credentials=include_credentials)
    rules = ['NETWORK,UDP,REJECT']
    rules.extend(f'PROCESS-NAME,{name},exit-{exit_.id}' for name in apps)
    rules.append('MATCH,REJECT')
    profile = vpn_core._encode({
        'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always',
        'proxies': proxies, 'rules': rules,
    })
    if not verify(profile.to_bytes(), exits, apps, include_credentials=include_credentials):
        raise VpnError('invalid_profile')
    return profile


def verify(content, exits, apps, *, include_credentials=False) -> bool:
    """Check the supplied bytes against the original selection, without rerendering."""
    if type(content) is not bytes or not 0 < len(content) <= _MAX_BYTES or type(include_credentials) is not bool:
        return False
    try:
        exit_ = _selection(exits, apps)
        doc = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) != {'mode', 'allow-lan', 'ipv6', 'find-process-mode', 'proxies', 'rules'}
                or doc['mode'] != 'rule' or doc['allow-lan'] is not False or doc['ipv6'] is not False
                or doc['find-process-mode'] != 'always'):
            return False
        tag = 'exit-' + exit_.id
        if device_policy_review._members(doc['proxies'], clash=True) != [tag]:
            return False
        proxy, = doc['proxies']
        entry = exit_.entry
        endpoint = entry.endpoint
        kind = 'socks5' if endpoint.scheme in ('socks5', 'socks5h') else 'http'
        if ((proxy['server'], proxy['port'], proxy['type']) != (endpoint.host, endpoint.port, kind)
                or (kind == 'http' and proxy['tls'] != (endpoint.scheme == 'https'))):
            return False
        # The exit ID deliberately survives password changes. Check each
        # credential against the current approval independently of that ID.
        if include_credentials and entry.username is not None:
            for field in ('username', 'password'):
                if not hmac.compare_digest(proxy[field].encode(), getattr(entry, field).encode()):
                    return False
        elif 'username' in proxy or 'password' in proxy:
            return False
        rules = doc['rules']
        if (type(rules) is not list or len(rules) != len(apps) + 2
                or rules[0] != 'NETWORK,UDP,REJECT' or rules[-1] != 'MATCH,REJECT'):
            return False
        return all(line.split(',') == ['PROCESS-NAME', name, tag]
                   for line, name in zip(rules[1:-1], apps, strict=True))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        return False
