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


def _find_link(buf, size, inspect=None):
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
        tun = raw.lower() == _ALIAS
        if inspect is not None:
            inspect(buf, size, row, tun)
        if not tun:
            continue
        if found or not row.luid:
            return _Link('unknown')
        if row.status == 1:  # IfOperStatusUp
            state = 'up'
        elif row.status in (2, 3, 5, 6, 7):
            state = 'inactive'
        else:
            return _Link('unknown')
        # The basic check only needs presence. Only the profile inspector follows the list.
        dns = 'listed' if row.dns else 'no_server'
        if row.dns and not start <= row.dns <= end - 8:
            dns = 'unknown'
        found = _Link(state, dns, row.luid, row.index, row.ipv6_index)
    return found or _Link('missing')


def _adapter(read, inspect=None):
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
        return _find_link(buf, size.value, inspect)
    return _Link('unknown')


def _route(read, destination):
    # SOCKADDR_IN or SOCKADDR_IN6. Windows AF_INET6 is 23, independent of
    # the platform running synthetic tests. Never constrain the chosen link.
    address = (_DWORD * 7)()
    v4 = destination.version == 4
    address[0] = 2 if v4 else 23
    c.memmove(c.byref(address, 4 if v4 else 8), destination.packed, len(destination.packed))
    if not v4 and destination.scope_id:
        address[6] = int(destination.scope_id)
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


def _api():
    helper = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32)
    adapters = helper.GetAdaptersAddresses
    adapters.argtypes = [_DWORD, _DWORD, c.c_void_p, c.c_void_p, c.POINTER(_DWORD)]
    adapters.restype = _DWORD
    best = helper.GetBestInterfaceEx
    best.argtypes = [c.c_void_p, c.POINTER(_DWORD)]
    best.restype = _DWORD
    return adapters, best


def _stable_link(before, after):
    if 'unknown' in (before.state, after.state):
        link = _Link('unknown', 'unknown')
    elif before._replace(dns=after.dns) != after:
        link = _Link('changed', 'not_checked')
    elif before.dns != after.dns:
        link = before._replace(dns='unknown' if 'unknown' in (before.dns, after.dns) else 'changed')
    else:
        link = before
    return link


def _observe(destinations):
    adapters, best = _api()
    before = _adapter(adapters)
    first = [_route(best, address) for address in destinations]
    last = [_route(best, address) for address in destinations]
    after = _adapter(adapters)
    link = _stable_link(before, after)
    routes = tuple(_compare(a, b, (link.v4 if addr.version == 4 else link.v6) if link.luid else None)
                   for addr, a, b in zip(destinations, first, last))
    return link, routes


def _read():
    link, (ipv4, ipv6) = _observe((_V4, _V6))
    return link.state, ipv4, ipv6, link.dns


def split_targets(lines):
    """Only explicit public IPv4 pins from a split profile. Do not resolve names."""
    from proxy_workbench.base.browser_origin import public_ipv4

    if type(lines) not in (list, tuple) or not 1 <= len(lines) <= 256:
        raise ValueError('invalid_targets')
    targets = tuple(ipaddress.IPv4Address(public_ipv4(value)) for value in lines)
    if len(set(targets)) != len(targets):
        raise ValueError('invalid_targets')
    return targets


def _snapshot(targets=None):
    if targets is not None:
        if type(targets) is not tuple or not 1 <= len(targets) <= 256 or any(
                type(t) is not ipaddress.IPv4Address for t in targets):
            raise ValueError('invalid_targets')
        targets = split_targets([str(t) for t in targets])
    try:
        if targets is None:
            interface, ipv4, ipv6, dns = _read()
            routes = (ipv4, ipv6)
        else:
            link, routes = _observe(targets)
            interface, dns = link.state, link.dns
    except (OSError, ValueError, AttributeError, c.ArgumentError, OverflowError):
        interface = dns = 'unknown'
        routes = ('unknown',) * (len(targets) if targets else 2)
    if interface == 'unknown' or 'unknown' in routes:
        code, hint = 2, 'check_ip_helper'
    elif interface == 'changed' or 'changed' in routes:
        code, hint = 1, 'retry_after_transition'
    elif interface != 'up':
        code, hint = 1, 'review_adapter'
    elif not all(route == 'adapter' for route in routes):
        code, hint = 1, 'review_split_routes' if targets else 'review_both_routes'
    else:
        code, hint = 0, 'verify_ownership_and_traffic_separately'
    # Never echo the pinned addresses, names, indices or even the failed position.
    details = (dict(checked=len(targets), matched=routes.count('adapter')) if targets
               else dict(ipv4=routes[0], ipv6=routes[1]))
    return code, dict(local_checks_match=code == 0, interface=interface, dns=dns,
                      ownership_verified=False, protection_verified=False, hint=hint, **details)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print('usage: proxy-workbench vpn-policy windows-status [--split-stdin | --profile PATH --confirm-owner [--confirm-ipv6]]\n'
              'Check the Windows adapter, IPv4 and IPv6 routes and DNS listing.\n'
              'For split routing, pipe 1 to 256 distinct public IPv4 service addresses, one per line.\n'
              'For your own Windows default-route export, supply its absolute local path and confirm ownership.\n'
              'Add --confirm-ipv6 only for an export that routes IPv6 TCP through your HTTPS proxy.\n'
              'This also checks the proxy, DNS and loopback routes. No packets are sent.\n'
              'Interface ownership, DNS operation and traffic protection remain unverified.')
        return 0
    profile = None
    if '--profile' in args and len(args) in (3, 4):
        pos = args.index('--profile')
        flags = sorted(args[:pos] + args[pos+2:])
        if (pos + 1 < len(args) and not args[pos+1].startswith('-')
                and flags in (['--confirm-owner'], ['--confirm-ipv6', '--confirm-owner'])):
            profile = args[pos+1]
    if args not in ([], ['--split-stdin']) and not profile:
        print(json.dumps({'error': 'invalid_arguments'}), file=sys.stderr)
        return 2
    if sys.platform != 'win32':
        print(json.dumps({'error': 'unsupported_platform'}), file=sys.stderr)
        return 2
    if profile:
        from . import profile_status as vpn_windows_profile_status
        try:
            code, report = vpn_windows_profile_status.check(profile, confirm_ipv6='--confirm-ipv6' in args)
        except (ValueError, OSError, AttributeError, TypeError, OverflowError, c.ArgumentError):
            print(json.dumps({'error': 'invalid_profile'}), file=sys.stderr)
            return 2
        print(json.dumps(report))
        return code
    targets = None
    if args:
        try:
            if sys.stdin is None or sys.stdin.isatty():
                raise ValueError
            text = sys.stdin.read(8193)
            if len(text) > 8192 or not text.isascii():
                raise ValueError
            targets = split_targets(text.splitlines())
        except (ValueError, OSError):
            print(json.dumps({'error': 'invalid_targets'}), file=sys.stderr)
            return 2
    code, report = _snapshot(targets)
    print(json.dumps(report))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
