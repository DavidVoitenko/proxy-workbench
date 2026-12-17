"""Opt-in split IPv4 TUN with one DNS-over-TLS upstream, without bootstrap DNS."""
from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address

from .vpn_exits import VpnError


def _ipv4(value, *, loopback=False):
    if type(value) is str and len(value) <= 15:
        try:
            ip = IPv4Address(value)
        except ValueError:
            pass
        else:
            if (str(ip) == value and ip.packed[0] != 0 and not ip.is_multicast and not ip.is_reserved
                    and not ip.is_link_local and (loopback or not ip.is_loopback)):
                return
    raise VpnError('invalid_tun_dns')


@dataclass(frozen=True, slots=True, repr=False)
class TunDns:
    """Capture a designated DNS address and route only explicit TCP targets via Personal."""

    upstream_ip: str
    dns_ip: str
    targets: tuple[str, ...]

    def __post_init__(self):
        _ipv4(self.upstream_ip, loopback=True)
        _ipv4(self.dns_ip)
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
        routes = (self.dns_ip, *self.targets)
        # The TUN is the only traffic input. Keep the authenticated control API.
        del config['mixed-port'], config['authentication']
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
            'route-address': [address + '/32' for address in routes],
            'dns-hijack': [f'udp://{self.dns_ip}:53'],
        }
        config['rules'] = [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            *(f'IP-CIDR,{address}/32,Personal,no-resolve' for address in self.targets),
            'MATCH,REJECT',
        ]
