"""Conservative local route comparison for an owner-confirmed Windows TUN export."""
from __future__ import annotations

import ctypes as c
import ipaddress
from pathlib import Path

from ..devices import bundle as device_bundle
from ..clients import profile_review as vpn_profile_review
from . import status as ip

_LOOPBACK = 24  # IF_TYPE_SOFTWARE_LOOPBACK
_LOCAL4 = ipaddress.IPv4Address('127.0.0.1')
_LOCAL6 = ipaddress.IPv6Address('::1')
_MAX_SERVERS = 64


class _Server(c.Structure):
    """IP_ADAPTER_DNS_SERVER_ADDRESS with an embedded SOCKET_ADDRESS."""
    _fields_ = [('length', ip._DWORD), ('reserved', ip._DWORD), ('next', c.c_void_p),
                ('address', c.c_void_p), ('size', c.c_int32)]


def _servers(buf, size, ptr, remaining):
    # Every reference must stay inside the GetAdaptersAddresses allocation.
    start = c.addressof(buf)
    end = start + size
    seen = set()
    while ptr:
        if len(seen) >= remaining or ptr in seen or not start <= ptr <= end - c.sizeof(_Server):
            raise ValueError
        seen.add(ptr)
        node = _Server.from_buffer(buf, ptr - start)
        if (not c.sizeof(_Server) <= node.length <= end - ptr or node.size not in (16, 28)
                or not node.address or not start <= node.address <= end - node.size):
            raise ValueError
        offset = node.address - start
        raw = buf[offset:offset + node.size]
        if raw[:2] == b'\x02\0' and node.size == 16:
            address = ipaddress.IPv4Address(raw[4:8])
        elif raw[:2] == b'\x17\0' and node.size == 28:
            address = ipaddress.IPv6Address(raw[8:24])
            scope = int.from_bytes(raw[24:], 'little')
            if address.ipv4_mapped or address.is_unspecified or (address.is_link_local and not scope):
                raise ValueError
            if scope:
                address = ipaddress.IPv6Address(f'{address}%{scope}')
        else:
            raise ValueError
        if address.is_unspecified or address.is_multicast:
            raise ValueError
        yield address
        ptr = node.next


class _Inventory:
    def __init__(self, read):
        self.interfaces = {}
        self.dns = {}
        self.remaining = _MAX_SERVERS
        self.link = ip._adapter(read, self._inspect)

    def _inspect(self, buf, size, row, tun):
        if (not row.luid or row.luid in self.dns or (tun and row.kind in (0, _LOOPBACK))
                or (row.dns and row.status not in (1, 2, 3, 5, 6, 7))):
            raise ValueError
        for family, index in ((4, row.index), (6, row.ipv6_index)):
            if index:
                key = family, index
                if key in self.interfaces:
                    raise ValueError
                self.interfaces[key] = row.luid, row.kind, row.status
        # Include competing DNS paths on active adapters. Do not retain names.
        servers = tuple(_servers(buf, size, row.dns, self.remaining)) if row.status == 1 else ()
        self.remaining -= len(servers)
        self.dns[row.luid] = servers

    def destinations(self):
        return {key: values for key, values in self.dns.items() if values}


def _outside(before, after, address, index, state):
    """Distinguish a stable live uplink from a loopback, stale or reused index."""
    if state != 'other':
        return state
    key = address.version, index
    first = before.interfaces.get(key)
    last = after.interfaces.get(key)
    if first != last:
        return 'changed'
    if not first:
        return 'unknown'
    _, kind, status = first
    if not kind or status not in (1, 2, 3, 5, 6, 7):
        return 'unknown'
    if status != 1:
        return 'inactive'
    return 'loopback' if kind == _LOOPBACK else 'other'


def _observe(proxy, resolver):
    adapters, best = ip._api()
    before = _Inventory(adapters)
    servers = before.destinations()
    destinations = dict(ipv4=ip._V4, ipv6=ip._V6, proxy=proxy, doh=resolver,
                        loopback4=_LOCAL4, loopback6=_LOCAL6)
    addresses = dict.fromkeys(destinations.values())
    for listed in servers.values():
        addresses.update(dict.fromkeys(listed))
    first = {addr: ip._route(best, addr) for addr in addresses}
    last = {addr: ip._route(best, addr) for addr in addresses}
    after = _Inventory(adapters)
    link = ip._stable_link(before.link, after.link)

    def route(addr):
        index = link.v4 if addr.version == 4 else link.v6
        return ip._compare(first[addr], last[addr], index if link.luid else None)

    details = dict(interface=link.state, dns=link.dns)
    for name, addr in destinations.items():
        state = route(addr)
        if name in ('proxy', 'loopback4', 'loopback6'):
            state = _outside(before, after, addr, first[addr], state)
        details[name] = state
    paths = {route(addr) for listed in servers.values() for addr in listed}
    if servers != after.destinations():
        paths.add('changed')
    details['dns_routes'] = next((state for state in (
        'unknown', 'changed', 'uncompared', 'other', 'no_route', 'adapter'
    ) if state in paths), 'no_server')
    return details


def _result(details):
    states = details.values()
    if 'unknown' in states:
        return 2, 'check_ip_helper'
    if 'changed' in states:
        return 1, 'retry_after_transition'
    if details['interface'] != 'up':
        return 1, 'review_adapter'
    if details['proxy'] != 'other':
        return 1, 'review_proxy_route'
    if details['loopback4'] != 'loopback' or details['loopback6'] != 'loopback':
        return 1, 'review_loopback'
    if details['ipv4'] != 'adapter' or details['ipv6'] != 'adapter':
        return 1, 'review_both_routes'
    if details['dns'] != 'listed' or details['doh'] != 'adapter' or details['dns_routes'] != 'adapter':
        return 1, 'review_dns_routes'
    return 0, 'verify_ownership_and_traffic_separately'


def check(profile, *, confirm_ipv6=False):
    from ..wireguard.port_windows import _identity, _local_paths

    _identity()
    _local_paths(Path(profile).parent, profile)
    raw = device_bundle._read(profile, 65536)
    exit_, doh = vpn_profile_review.approved_default(raw, target='windows', ipv6_tcp=confirm_ipv6)
    proxy, resolver = ip.split_targets([exit_.entry.endpoint.host, doh])
    try:
        details = _observe(proxy, resolver)
    except (OSError, ValueError, AttributeError, c.ArgumentError, OverflowError):
        details = dict.fromkeys(('interface', 'dns', 'ipv4', 'ipv6', 'proxy', 'doh',
                                 'loopback4', 'loopback6', 'dns_routes'), 'unknown')
    code, hint = _result(details)
    return code, dict(local_checks_match=code == 0, ownership_verified=False,
                      protection_verified=False, hint=hint, **details)
