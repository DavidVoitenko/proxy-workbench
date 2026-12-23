"""Bind a signed download to the existing personal TUN, without starting or changing it."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from functools import partial
import ipaddress
import socket
import struct
import sys

from proxy_workbench.vpn import distribution as dist
from ..pipx_update import _require
from proxy_workbench.vpn.exits import VpnError


@dataclass(frozen=True)
class _Link:
    device: str
    ipv4: int
    ipv6: int
    identity: object


def _check(condition):
    _require(condition, 'download_refused')


def _linux(address, remaining):
    from proxy_workbench.vpn.linux import status

    deadline = status._now() + int(remaining * 1e9)
    evidence = {}
    report = status._snapshot(deadline=deadline, evidence=evidence)
    _check(report['ready'] and evidence['pid'])
    if address is not None:
        read = partial(status._read, deadline=deadline)
        _check(status._route(f'-{address.version}', str(address), read) == 'tun')
    index = socket.if_nametoindex(status._INTERFACE)
    identity = evidence['pid'], evidence['details'].get('InvocationID'), evidence['guard']
    return _Link(status._INTERFACE, index, index, identity)


def _mac(address):
    from proxy_workbench.vpn.macos import status

    code, report = status._snapshot()
    _check(code == 0 and report['shared_utun'])
    state, job = status._job()
    _check(state == 'running' and job)
    kind, device = status._route('-inet', '192.0.2.1')
    _check(kind == 'utun' and device and status._route('-inet6', '2001:db8::1') == (kind, device))
    if address is not None:
        flag = '-inet' if address.version == 4 else '-inet6'
        _check(status._route(flag, str(address)) == (kind, device))
    index = socket.if_nametoindex(device)
    return _Link(device, index, index, job)


def _windows(address):
    from proxy_workbench.vpn.windows import status

    targets = (status._V4, status._V6) + (() if address is None else (address,))
    link, routes = status._observe(targets)
    _check(link.state == 'up' and link.luid and routes == ('adapter',) * len(targets))
    return _Link('pwbtun0', link.v4, link.v6, link.luid)


def capture(deadline, address=None):
    """The first call precedes DNS. Later calls also require the exact destination route."""
    remaining = dist._remaining(deadline)
    try:
        ip = ipaddress.ip_address(address) if address is not None else None
        if sys.platform.startswith('linux'):
            link = _linux(ip, remaining)
        elif sys.platform == 'darwin':
            link = _mac(ip)
        elif sys.platform == 'win32':
            link = _windows(ip)
        else:
            raise VpnError('download_refused')
        _check(link.ipv4 > 0 and link.ipv6 > 0)
    except (OSError, ValueError, AttributeError, ctypes.ArgumentError, OverflowError):
        raise VpnError('download_refused') from None
    dist._remaining(deadline)
    return link


def require_socket(sock, link, address, deadline, *, bind=False):
    """Check OS routing and socket affinity before connecting and before sending HTTP."""
    _check(capture(deadline, address) == link)
    v4 = sock.family == socket.AF_INET
    _check(sock.family in (socket.AF_INET, socket.AF_INET6))
    level = socket.IPPROTO_IP if v4 else socket.IPPROTO_IPV6
    index = link.ipv4 if v4 else link.ipv6
    try:
        if sys.platform.startswith('linux'):
            level, option = socket.SOL_SOCKET, socket.SO_BINDTODEVICE
            expected = link.device.encode('ascii') + b'\0'
        elif sys.platform == 'darwin':
            # Darwin SDK: IP_BOUND_IF / IPV6_BOUND_IF take native unsigned indices.
            option = 25 if v4 else 125
            expected = struct.pack('=I', index)
        elif sys.platform == 'win32':
            # Winsock IP_UNICAST_IF uses network order. IPV6_UNICAST_IF uses host order.
            option = 31
            expected = struct.pack('!I' if v4 else '=I', index)
        else:
            raise VpnError('download_refused')
        if bind:
            sock.setsockopt(level, option, expected)
        _check(sock.getsockopt(level, option, max(16, len(expected)) if sys.platform.startswith('linux')
                               else len(expected)) == expected)
    except (OSError, AttributeError, ValueError, struct.error):
        raise VpnError('download_refused') from None
