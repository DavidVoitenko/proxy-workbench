"""Opt-in split TUN with one IPv4 or IPv6 DNS destination and one numeric DoT upstream."""
from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, IPv6Interface, IPv6Network

from .vpn_exits import VpnError


_TUN6 = IPv6Interface('fd00:7777::1/126')
_UNICAST6 = IPv6Network('2000::/3')
_LOCAL6 = IPv6Network('fc00::/7')


def _ipv4(value, *, loopback=False):
    if type(value) is str and len(value) <= 15:
        try:
            ip = IPv4Address(value)
        except ValueError:
            pass
        else:
            if (str(ip) == value and ip.packed[0] != 0 and not ip.is_multicast and not ip.is_reserved
                    and not ip.is_link_local and (loopback or not ip.is_loopback)):
                return ip
    raise VpnError('invalid_tun_dns')


def _dns_address(value):
    if type(value) is str and len(value) <= 39 and ':' in value and '%' not in value:
        try:
            ip = IPv6Address(value)
        except ValueError:
            pass
        else:
            # One native unicast address. Never accept a zone, translated IPv4
            # address, transition tunnel, or an alias of the connected TUN link.
            if (str(ip) == value and (ip in _UNICAST6 or ip in _LOCAL6)
                    and ip.sixtofour is None and ip.teredo is None and ip not in _TUN6.network):
                return ip
        raise VpnError('invalid_tun_dns')
    return _ipv4(value)


@dataclass(frozen=True, slots=True, repr=False)
class TunDns:
    """Capture a designated DNS address and route only explicit IPv4 TCP targets via Personal."""

    upstream_ip: str
    dns_ip: str
    targets: tuple[str, ...]

    def __post_init__(self):
        _ipv4(self.upstream_ip, loopback=True)
        _dns_address(self.dns_ip)
        if type(self.targets) is not tuple or not 1 <= len(self.targets) <= 256:
            raise VpnError('invalid_tun_dns')
        for address in self.targets:
            _ipv4(address)
        if len(set((self.upstream_ip, self.dns_ip, *self.targets))) != len(self.targets) + 2:
            raise VpnError('invalid_tun_dns')

    def validate_proxies(self, proxies):
        routes = (self.dns_ip, *self.targets)
        for proxy in proxies:
            _ipv4(proxy['server'], loopback=True)
            if proxy['server'] in routes:
                raise VpnError('invalid_tun_dns')

    def apply(self, config):
        dns = _dns_address(self.dns_ip)
        ipv6 = dns.version == 6
        host = f'[{dns}]' if ipv6 else str(dns)
        # A supervised session keeps its authenticated API. A device file has none.
        config.pop('mixed-port', None)
        config.pop('authentication', None)
        # IPv6 transport to the TUN is independent of AAAA resolution.
        config['ipv6'] = ipv6
        upstream = f'tls://{self.upstream_ip}:853'
        config['dns'] = {
            'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
            'use-hosts': False, 'use-system-hosts': False,
            'default-nameserver': [upstream], 'nameserver': [upstream],
            'proxy-server-nameserver': [upstream], 'direct-nameserver': [upstream],
            'fallback': [],
        }
        config['tun'] = {
            'enable': True, 'device': 'pwbtun0', 'stack': 'gvisor',
            'auto-route': True, 'auto-detect-interface': False, 'auto-redirect': False,
            'route-address': [f'{dns}/{dns.max_prefixlen}', *(f'{ip}/32' for ip in self.targets)],
            'dns-hijack': [f'udp://{host}:53'],
        }
        if ipv6:
            config['tun']['inet6-address'] = [str(_TUN6)]
        config['rules'] = [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            *(f'IP-CIDR,{address}/32,Personal,no-resolve' for address in self.targets),
            'MATCH,REJECT',
        ]
