"""Offline inspection of private device profiles. No rendering, I/O or diagnostics."""
from __future__ import annotations

import json
import re

from . import personal, route_policy, vpn_sensitive


# Up to 1000 exits with two 1024-byte fields (possibly JSON-escaped), TLS
# metadata, membership lists and up to 256 destinations with 32 ports each.
_MAX_BYTES = 8 * 1024 * 1024
_TAG = re.compile(r'exit-[0-9a-f]{64}')
_PORT_RULE = re.compile(r'AND,\(\(NETWORK,TCP\),\(DOMAIN,([a-z0-9.-]+)\),\(DST-PORT,([1-9][0-9]{0,4})\)\),Personal')


def valid_ports(ports):
    """Bound the Clash expansion to 32 rules per destination."""
    return (type(ports) in (list, tuple) and len(ports) <= 32
            and all(type(p) is int and 1 <= p <= 65535 for p in ports)
            and list(ports) == sorted(set(ports)))


def _members(rows, *, clash):
    """Only allow the renderer's TCP proxy types, including inside the selector."""
    if type(rows) is not list or not 1 <= len(rows) <= personal.MAX_ROWS:
        raise ValueError
    tag_field, port_field = ('name', 'port') if clash else ('tag', 'server_port')
    tags = []
    for row in rows:
        tag, host, port = row[tag_field], row['server'], row[port_field]
        if (not _TAG.fullmatch(tag) or tags and tag <= tags[-1]
                or type(port) is not int or not 1 <= port <= 65535
                or type(host) is not str or not 1 <= len(host) <= 253):
            raise ValueError
        authority = f'[{host}]' if ':' in host else host
        if personal.parse_entry(f'http://{authority}:{port}').endpoint.host != host:
            raise ValueError
        fields = {tag_field, port_field, 'type', 'server'}
        if row['type'] == 'http':
            if clash:
                fields.add('tls')
                if type(row['tls']) is not bool:
                    raise ValueError
                if row['tls']:
                    fields.add('skip-cert-verify')
                    if row['skip-cert-verify'] is not False:
                        raise ValueError
            elif 'tls' in row:
                fields.add('tls')
                tls = row['tls']
                if (set(tls) != {'enabled', 'insecure', 'server_name'} or tls['enabled'] is not True
                        or tls['insecure'] is not False or tls['server_name'] != host):
                    raise ValueError
        elif clash and row['type'] == 'socks5' and row['udp'] is False:
            fields.add('udp')
        elif not clash and row['type'] == 'socks' and row['version'] == '5':
            fields.add('version')
        else:
            raise ValueError
        if 'username' in row:
            fields.update(('username', 'password'))
            personal._credential(row['username'], row['type'], login=True)
            personal._credential(row['password'], row['type'])
        if set(row) != fields:
            raise ValueError
        tags.append(tag)
    return tags


def _clash(doc, allowed_ports=None):
    if (set(doc) != {'mode', 'allow-lan', 'ipv6', 'proxies', 'proxy-groups', 'rules'}
            or doc['mode'] != 'rule' or doc['allow-lan'] is not False or doc['ipv6'] is not False):
        raise ValueError
    tags = _members(doc['proxies'], clash=True)
    if doc['proxy-groups'] != [dict(name='Personal', type='select', proxies=tags)]:
        raise ValueError
    rules = doc['rules']
    if type(rules) is not list or rules[0] != 'NETWORK,UDP,REJECT' or rules[-1] != 'MATCH,REJECT':
        raise ValueError
    lines = iter(rules[1:-1])
    for line in lines:
        if allowed_ports is not None and line.startswith('AND,'):
            domain = None
            for i, port in enumerate(allowed_ports):
                match = _PORT_RULE.fullmatch(next(lines, '') if i else line)
                if not match or (domain and match[1] != domain) or int(match[2]) != port:
                    raise ValueError
                domain = match[1]
            yield domain, 'allow'
            continue
        kind, domain, target = line.split(',')
        if (kind != 'DOMAIN' or target not in ('Personal', 'REJECT')
                or target == 'Personal' and allowed_ports is not None):
            raise ValueError
        yield domain, 'allow' if target == 'Personal' else 'block'


def _sing_box(doc, allowed_ports=None):
    if set(doc) != {'outbounds', 'route'} or set(doc['route']) != {'rules'}:
        raise ValueError
    selector, *members = doc['outbounds']
    tags = _members(members, clash=False)
    if selector != dict(type='selector', tag='Personal', outbounds=tags, default=tags[0]):
        raise ValueError
    rules = doc['route']['rules']
    if (type(rules) is not list or rules[0] != {'network': 'udp', 'action': 'reject'}
            or rules[-1] != {'action': 'reject'}):
        raise ValueError
    for row in rules[1:-1]:
        if type(row['domain']) is not list or len(row['domain']) != 1:
            raise ValueError
        if set(row) == {'domain', 'action'} and row['action'] == 'reject':
            yield row['domain'][0], 'block'
        elif row['action'] == 'route' and row['outbound'] == 'Personal':
            fields = {'domain', 'action', 'outbound'}
            if allowed_ports is not None:
                fields.update(('network', 'port'))
                if (row['network'] != 'tcp' or row['port'] != list(allowed_ports)
                        or any(type(p) is not int for p in row['port'])):
                    raise ValueError
            if set(row) != fields:
                raise ValueError
            yield row['domain'][0], 'allow'
        else:
            raise ValueError


def verify(content: bytes, kind: str, destination_policy: dict, *, allowed_ports=None) -> bool:
    """Check normalized policy and selector structure, not the identity or reachability of exits."""
    if (type(content) is not bytes or not 0 < len(content) <= _MAX_BYTES
            or type(kind) is not str or kind not in ('clash', 'sing-box')
            or type(destination_policy) is not dict):
        return False
    try:
        policy = route_policy.Policy(destination_policy)
        if policy.document() != destination_policy or any(
                type(name) is not str or vpn_sensitive._name(name) != name for name, _ in policy.rules):
            return False
        doc = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if allowed_ports is not None and (type(allowed_ports) is not tuple or not allowed_ports
                                           or not valid_ports(allowed_ports)):
            return False
        rules = _clash(doc, allowed_ports) if kind == 'clash' else _sing_box(doc, allowed_ports)
        return tuple(rules) == policy.rules
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        return False
