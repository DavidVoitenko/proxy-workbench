"""Private, read-only Windows IP Helper observations for the personal TUN."""
from __future__ import annotations

import ctypes as c
import ipaddress
import json
import sys
from typing import NamedTuple


_DWORD = c.c_uint32
_SYSTEM32 = 0x800
_ALIAS = 'pwbtun0\0'.encode('utf-16-le')
# AF_UNSPEC, include all interfaces, skip unicast, anycast and multicast lists.
_ADAPTER_FLAGS = 0x100 | 0x07
_V4 = ipaddress.IPv4Address('192.0.2.1')
_V6 = ipaddress.IPv6Address('2001:db8::1')


class _Adapter(c.Structure):
    """IP_ADAPTER_ADDRESSES through Luid. All pointers refer into the same buffer."""
    _fields_ = [
        ('length', _DWORD), ('index', _DWORD), ('next', c.c_void_p),
        ('name', c.c_void_p), ('address_lists', c.c_void_p * 3), ('dns', c.c_void_p),
        ('suffix', c.c_void_p), ('description', c.c_void_p), ('friendly', c.c_void_p),
        ('physical', c.c_ubyte * 8), ('physical_len', _DWORD), ('flags', _DWORD),
        ('mtu', _DWORD), ('kind', _DWORD), ('status', _DWORD), ('ipv6_index', _DWORD),
        ('zones', _DWORD * 16), ('prefix', c.c_void_p), ('speeds', c.c_uint64 * 2),
        ('wins', c.c_void_p), ('gateway', c.c_void_p), ('metrics', _DWORD * 2),
        ('luid', c.c_uint64),
    ]


class _Link(NamedTuple):
    state: str
    dns: str = 'not_checked'
    luid: int = 0
    v4: int = 0
    v6: int = 0


def _find_link(buf, size):
    start = c.addressof(buf)
    end = start + size
    ptr = start
    seen = set()
    found = None
    while ptr:
        if ptr in seen or not start <= ptr <= end - c.sizeof(_Adapter):
            return _Link('unknown')
        seen.add(ptr)
        row = _Adapter.from_buffer(buf, ptr - start)
        if not c.sizeof(_Adapter) <= row.length <= end - ptr:
            return _Link('unknown')
        ptr = row.next
        if not row.friendly or not start <= row.friendly <= end - 2:
            return _Link('unknown')
        # Compare only the fixed alias, including its UTF-16 terminator.
        offset = row.friendly - start
        raw = buf[offset:min(offset + len(_ALIAS), size)]
        if len(raw) < len(_ALIAS) and not any(raw[i:i + 2] == b'\0\0' for i in range(0, len(raw), 2)):
            return _Link('unknown')
        if raw.lower() != _ALIAS:
            continue
        if found or not row.luid:
            return _Link('unknown')
        if row.status == 1:  # IfOperStatusUp
            state = 'up'
        elif row.status in (2, 3, 5, 6, 7):
            state = 'inactive'
        else:
            return _Link('unknown')
        # Presence only. Do not follow the DNS list or read server addresses.
        dns = 'listed' if row.dns else 'no_server'
        if row.dns and not start <= row.dns <= end - 8:
            dns = 'unknown'
        found = _Link(state, dns, row.luid, row.index, row.ipv6_index)
    return found or _Link('missing')


def _adapter(read):
    size = _DWORD(15 * 1024)
    for _ in range(3):
        buf = c.create_string_buffer(size.value)
        code = read(0, _ADAPTER_FLAGS, None, buf, c.byref(size))
        if code == 232:  # ERROR_NO_DATA
            return _Link('missing')
        if code == 111 and len(buf) < size.value <= 4 * 1024 * 1024:  # ERROR_BUFFER_OVERFLOW
            continue
        if code or size.value > len(buf):
            break
        return _find_link(buf, size.value)
    return _Link('unknown')


def _route(read, destination):
    # SOCKADDR_IN or SOCKADDR_IN6. Windows AF_INET6 is 23, independent of
    # the platform running synthetic tests. Never constrain the chosen link.
    address = (_DWORD * 7)()
    v4 = destination.version == 4
    address[0] = 2 if v4 else 23
    c.memmove(c.byref(address, 4 if v4 else 8), destination.packed, len(destination.packed))
    index = _DWORD()
    code = read(address, c.byref(index))
    if code in (232, 1168, 1231, 1232):  # No data, not found, network/host unreachable
        return 'no_route'
    if code or not index.value:
        return 'unknown'
    return index.value


def _compare(first, second, expected):
    if 'unknown' in (first, second):
        return 'unknown'
    if first != second:
        return 'changed'
    if first == 'no_route':
        return 'no_route'
    if expected is None:
        return 'uncompared'
    return 'adapter' if first == expected else 'other'


def _read():
    helper = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32)
    adapters = helper.GetAdaptersAddresses
    adapters.argtypes = [_DWORD, _DWORD, c.c_void_p, c.c_void_p, c.POINTER(_DWORD)]
    adapters.restype = _DWORD
    best = helper.GetBestInterfaceEx
    best.argtypes = [c.c_void_p, c.POINTER(_DWORD)]
    best.restype = _DWORD
    before = _adapter(adapters)
    first4, first6 = _route(best, _V4), _route(best, _V6)
    last4, last6 = _route(best, _V4), _route(best, _V6)
    after = _adapter(adapters)
    if 'unknown' in (before.state, after.state):
        link = _Link('unknown', 'unknown')
    elif before._replace(dns=after.dns) != after:
        link = _Link('changed', 'not_checked')
    elif before.dns != after.dns:
        link = before._replace(dns='unknown' if 'unknown' in (before.dns, after.dns) else 'changed')
    else:
        link = before
    ipv4 = _compare(first4, last4, link.v4 if link.luid else None)
    ipv6 = _compare(first6, last6, link.v6 if link.luid else None)
    return link.state, ipv4, ipv6, link.dns


def _snapshot():
    try:
        interface, ipv4, ipv6, dns = _read()
    except (OSError, ValueError, AttributeError, c.ArgumentError, OverflowError):
        interface = ipv4 = ipv6 = dns = 'unknown'
    if 'unknown' in (interface, ipv4, ipv6):
        code, hint = 2, 'check_ip_helper'
    elif 'changed' in (interface, ipv4, ipv6):
        code, hint = 1, 'retry_after_transition'
    elif interface != 'up':
        code, hint = 1, 'review_adapter'
    elif ipv4 != 'adapter' or ipv6 != 'adapter':
        code, hint = 1, 'review_both_routes'
    else:
        code, hint = 0, 'verify_ownership_and_traffic_separately'
    return code, {
        'local_checks_match': code == 0, 'interface': interface,
        'ipv4': ipv4, 'ipv6': ipv6, 'dns': dns,
        'ownership_verified': False, 'protection_verified': False, 'hint': hint,
    }


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print('usage: proxy-workbench vpn-policy windows-status\n'
              'Check the local Windows adapter, IPv4 and IPv6 routes and DNS listing.\n'
              'Interface ownership, DNS operation and traffic protection remain unverified.')
        return 0
    if args or sys.platform != 'win32':
        error = 'invalid_arguments' if args else 'unsupported_platform'
        print(json.dumps({'error': error}), file=sys.stderr)
        return 2
    code, report = _snapshot()
    print(json.dumps(report))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
