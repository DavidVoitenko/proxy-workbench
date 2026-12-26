"""Rules applied after other desktop options, including home network exceptions."""
from __future__ import annotations

from dataclasses import replace

from proxy_workbench.network.dns import guard
from .model import UnblockError


def apply_saved(data, options):
    if options.gateway or options.dns_guard:
        return options
    choice = guard.read(data)
    if not choice:
        return options
    return replace(options, dns_guard=True, dns=guard.addresses(*choice, ipv6=options.ipv6))


def configure(config, options):
    from . import profile
    if options.desync_port is not None and options.mode == 'blocked':
        raise UnblockError('kill_switch_unavailable')
    dns = config['dns']
    encrypted = [profile.resolver(url) for url in options.dns]
    nodes = [server.url for server in encrypted]
    protected = [server.via('#' + profile.OPEN) for server in encrypted]
    local = ['*', *('+.' + name for name in (*profile.LOCAL_NAMES, 'localhost'))]
    # Mozilla's automatic DoH detection and Apple's private relay checks.
    local.extend(('use-application-dns.net', 'mask.icloud.com', 'mask-h2.icloud.com'))
    dns.update({'nameserver': protected, 'direct-nameserver': protected,
                'default-nameserver': nodes, 'proxy-server-nameserver': nodes,
                'nameserver-policy': {','.join(local): ['rcode://name_error']},
                'direct-nameserver-follow-policy': True, 'fake-ip-filter': local})
    for item in config['proxies']:
        if item['type'] == 'wireguard':
            item.update({'remote-dns-resolve': True, 'dns': nodes})
    # Explicit DoH in a browser is HTTPS. Only known endpoints can be identified without reading TLS.
    rules = [f'DST-PORT,{port},REJECT' for port in guard.PORTS]
    rules += [f'DOMAIN-SUFFIX,{name},REJECT' for name in guard.BROWSER_NAMES]
    rules += [f'AND,((DST-PORT,443),(IP-CIDR{"6" if ":" in ip else ""},{ip}/{128 if ":" in ip else 32},no-resolve)),REJECT'
              for ip in guard.BROWSER_IPS]
    config['rules'][:0] = rules


def sing_box(config, options):
    from . import profile
    dns, route = config['dns'], config['route']
    servers = {item['tag']: item for item in dns['servers']}
    if 'detour' not in servers['dns-open']:
        raise UnblockError('invalid_dns')
    servers['dns-direct'] = dict(servers['dns-open'], tag='dns-direct')
    dns['servers'] = list(servers.values())
    # Keep a node's own ECH query, and suppress service hints for the sites behind it.
    dns['rules'] = [rule for rule in dns['rules'] if rule.get('server') != 'dns-direct']
    dns['rules'].insert(int(dns['rules'][0].get('server') == 'dns-nodes'), {
        'domain_regex': ['^[^.]+$'], 'domain_suffix': [*profile.LOCAL_NAMES, 'localhost', 'use-application-dns.net'],
        'action': 'predefined', 'rcode': 'NXDOMAIN'})
    config['inbounds'][0].pop('route_exclude_address', None)
    route['rules'][1:1] = [
        {'port': list(guard.PORTS[1:]), 'action': 'reject'},
        {'domain_suffix': list(guard.BROWSER_NAMES), 'action': 'reject'},
        {'port': 443, 'ip_cidr': [ip + ('/128' if ':' in ip else '/32') for ip in guard.BROWSER_IPS],
         'action': 'reject'},
    ]
