"""A private TCP exit after one proved pair. Only the last hop is selectable."""
from __future__ import annotations

from dataclasses import replace

from . import profile, public_nodes
from .model import Node, UnblockError


def check(proxy):
    """A proxy label can contain anything, including a copy of the login."""
    if (type(proxy) is not Node or proxy.source != 'personal' or proxy.kind not in ('http', 'socks5')
            or not public_nodes.public_host(proxy.server) or proxy.options.get('headers')
            or proxy.options.get('skip-cert-verify')):
        raise UnblockError('invalid_proxy')
    for field in ('username', 'password'):
        value = proxy.options.get(field)
        if (type(value) is not str or not value or not value.isprintable()
                or proxy.kind == 'socks5' and len(value.encode()) > 255
                or proxy.kind == 'http' and field == 'username' and ':' in value):
            raise UnblockError('invalid_credentials')


def build(nodes, options, *, proxy=None, **ports):
    """The usual document unless explicitly given an exit. Never print the returned document."""
    if proxy is None:
        return profile.build(nodes, options, **ports)
    check(proxy)
    if (len(options.pairs) != 1 or options.proving or options.guests or options.gateway or options.tun
            or options.lan or options.desync_port or options.fail_open or options.mode != 'all'
            or options.apps or options.direct_apps or options.direct_when_down or options.bypass_addresses
            or options.local_apps or options.direct_countries or options.site_countries or options.country_exits
            or options.site_pins or options.pin_exits or options.nearby or options.two_paths
            or options.domains or options.direct_domains):
        raise UnblockError('no_pair')
    # Keep the pair checks, including consent, encryption of the second hop and UDP compatibility.
    entry, second = (link.node for link in profile.plan(nodes, options).links)
    if (proxy.key in (entry.key, second.key)
            or any(proxy.server.rstrip('.').casefold() == hop.server.rstrip('.').casefold() for hop in (entry, second))):
        raise UnblockError('chain_repeats')
    route = (replace(entry, name='Entry'), replace(second, name='Second'), replace(proxy, name='Proxy'))
    strict = replace(options, pairs=(), chain=tuple(node.key for node in route), strategy='manual',
                     direct_private=False, udp=False, dns_upstream_via_proxy=True, plain_port=None,
                     allow_plain_http=False, plain_sites=(), strangers=(proxy.key,))
    document = profile.build(route, strict, **ports)
    # This port has no local exceptions either, even for loopback destinations.
    document['rules'] = [line.replace(',DIRECT', ',REJECT') for line in document['rules']]
    return profile.sealed(document)
