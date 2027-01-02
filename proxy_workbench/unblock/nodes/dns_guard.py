"""Rules applied after other desktop options, including home network exceptions."""
from __future__ import annotations

from dataclasses import replace

from proxy_workbench.network.dns import guard
from .model import UnblockError


def apply_saved(data, options):
    if not hasattr(options, 'dns_guard') or options.gateway:
        return options
    if not options.dns_guard:
        choice = guard.read(data)
        if not choice:
            return options
        options = replace(options, dns_guard=True, dns=guard.addresses(*choice, ipv6=options.ipv6))
    return replace(options, near_dns=(), dns_search=guard.search_domains())


class Bootstrap(dict):
    """Keep the transport for preflight without adding private keys to the core document."""

    def __init__(self, urls, ipv6=False):
        from . import profile
        self.resolvers = tuple(profile.resolver(url) for url in urls)
        if not self.resolvers or not all(item.literal for item in self.resolvers):
            raise UnblockError('invalid_dns')
        servers = [item.url for item in self.resolvers]
        super().__init__({'enable': True, 'ipv6': ipv6, 'use-system-hosts': False, 'use-hosts': True,
                          'nameserver': servers, 'proxy-server-nameserver': servers, 'default-nameserver': servers})

    @classmethod
    def from_core(cls, servers, ipv6):
        return cls(tuple('h3://' + url[8:].removesuffix('#h3=true') if url.endswith('#h3=true') else url
                         for url in servers), ipv6)


def scan_dns(data, dns):
    if isinstance(dns, Bootstrap):
        return dns
    if choice := guard.read(data):
        return Bootstrap(guard.addresses(*choice))
    return dns


def wireguard(proxies, servers):
    for item in proxies:
        if item['type'] in ('wireguard', 'openvpn'):
            item.update({'remote-dns-resolve': True, 'dns': servers})


def configure(config, options):
    from . import profile
    if options.desync_port is not None and options.mode == 'blocked':
        raise UnblockError('kill_switch_unavailable')
    dns = config['dns']
    encrypted = [profile.resolver(url) for url in options.dns]
    nodes = [server.url for server in encrypted]
    protected = [server.via('#' + profile.OPEN) for server in encrypted]
    private = tuple(dict.fromkeys((*profile.LOCAL_NAMES, 'localhost', *options.dns_search)))
    local = ['*', *('+.' + name for name in private), 'use-application-dns.net']
    # The leak check only asks for these addresses. A fake reply would never reach its test zone.
    probe = '*.*.' + guard.LEAK_ZONE
    policy = {','.join(local): ['rcode://name_error'],
              probe: [url + '&disable-qtype-64=true&disable-qtype-65=true' for url in protected]}
    dns.update({'nameserver': protected, 'direct-nameserver': protected,
                'default-nameserver': nodes, 'proxy-server-nameserver': nodes,
                'nameserver-policy': policy,
                'direct-nameserver-follow-policy': True, 'fake-ip-filter': [*local, probe]})
    wireguard(config['proxies'], nodes)
    # Explicit DoH in a browser is HTTPS. Only known endpoints can be identified without reading TLS.
    rules = [f'DST-PORT,{port},REJECT' for port in guard.PORTS]
    # A SOCKS client can pass a search-expanded name without asking our DNS listener.
    rules += [f'DOMAIN-SUFFIX,{name},REJECT' for name in private if name != 'localhost']
    rules.append('DOMAIN,use-application-dns.net,REJECT')
    rules.append('DOMAIN-REGEX,^[a-zA-Z0-9_-]+$,REJECT')
    rules += [f'DOMAIN-SUFFIX,{name},REJECT' for name in guard.BROWSER_NAMES]
    rules += [f'AND,((DST-PORT,443),(IP-CIDR{"6" if ":" in ip else ""},{ip}/{128 if ":" in ip else 32},no-resolve)),REJECT'
              for ip in guard.BROWSER_IPS]
    config['rules'][:0] = rules
    config['sniffer']['enable'] = True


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
        'domain_regex': ['^[^.]+$'],
        'domain_suffix': [*profile.LOCAL_NAMES, *options.dns_search, 'localhost', 'use-application-dns.net'],
        'action': 'predefined', 'rcode': 'NXDOMAIN'})
    config['inbounds'][0].pop('route_exclude_address', None)
    sniff = route['rules'].pop(1) if route['rules'][1].get('action') == 'sniff' else {
        'ip_cidr': ['0.0.0.0/0', '::/0'], 'port': 443, 'action': 'sniff'}
    route['rules'][1:1] = [
        {'port': list(guard.PORTS[1:]), 'action': 'reject'},
        sniff,
        {'domain_regex': ['^[^.]+$'], 'domain_suffix': [*profile.LOCAL_NAMES, *options.dns_search],
         'domain': ['use-application-dns.net'], 'action': 'reject'},
        {'domain_suffix': list(guard.BROWSER_NAMES), 'action': 'reject'},
        {'port': 443, 'ip_cidr': [ip + ('/128' if ':' in ip else '/32') for ip in guard.BROWSER_IPS],
         'action': 'reject'},
    ]
