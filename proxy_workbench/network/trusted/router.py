"""The network that this computer is in, told by its router. No permission, no scan, no question to anybody.

The system knows the hardware address of the router as soon as the first packet has gone there. Names of Wi-Fi are not
read: macOS asks for the place of the person before it tells one, and every café can carry the name of a home. The answer
is an ordinary snapshot for `networks.TrustPolicy`, which keeps salted digests only.

A copied hardware address looks like the network it was copied from. So this decides about comfort, such as whether a VPN
turns itself on, and never about what may be open.
"""
from __future__ import annotations

from contextlib import ExitStack, suppress
import ctypes
import ipaddress
from pathlib import Path
import re
import struct
import sys
import time

from proxy_workbench.vpn.exits import VpnError


_SERVICE = re.compile('[A-Za-z0-9_-]{1,128}')
#: What our own card for the whole computer gives out. Behind it nobody can see the real network.
_OURS = ipaddress.ip_network('198.18.0.0/15')


def _macos():
    """(address, hardware address) of the router. The system has asked it and keeps the answer beside its address. The
    table of `arp` is empty for programs that may not see the local network, and nobody has to be asked for that here.
    """
    from ..system_proxy_macos import _bindings
    from .networks_macos import _Reader

    class Store(_Reader):
        def __init__(self, resources):          # Without the Wi-Fi of the other one.
            self.api, self.resources = _bindings(), resources

    with ExitStack() as resources:
        store, key = Store(resources), 'State:/Network/Global/IPv4'
        service = store._state([key])[key]['PrimaryService']
        if not _SERVICE.fullmatch(service):
            return None
        key = f'State:/Network/Service/{service}/IPv4'
        row = store._state([key])[key]
        return (row['Router'], row['ARPResolvedHardwareAddress']) if row['Router'] == row['ARPResolvedIPAddress'] else None


def _linux(address, table=Path('/proc/net/arp')):
    for line in table.read_text(encoding='ascii').splitlines()[1:]:
        cells = line.split()
        if len(cells) >= 4 and cells[0] == address and int(cells[2], 16) & 2:       # ATF_COM: the entry is complete.
            return cells[3].lower()
    return None


def _rows(table, address):
    """`MIB_IPNETTABLE`: a count, then rows of 24 bytes. The type 2 is an entry that is no longer valid."""
    wanted = ipaddress.IPv4Address(address).packed
    for place in range(4, min(len(table), 4 + 24 * struct.unpack_from('<I', table)[0]) - 23, 24):
        size, raw, found, kind = struct.unpack_from('<4xI8s4sI', table, place)
        if found == wanted and size == 6 and kind != 2:
            return raw[:6].hex(':')
    return None


def _windows(address):
    from .networks_windows import _function
    helper, size = ctypes.WinDLL('iphlpapi.dll', winmode=0x800), ctypes.c_uint32()
    query = _function(helper, 'GetIpNetTable', ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int)
    for _ in range(3):                          # The table can grow between the two calls.
        room = ctypes.create_string_buffer(max(size.value, 4))
        code = query(room, ctypes.byref(size), 0)
        if code == 0:
            return _rows(room.raw, address)
        if code != 122:                         # ERROR_INSUFFICIENT_BUFFER
            return None
    return None


def _known():
    """(address, hardware address) of the router, as the system has them already. None when it does not know."""
    from proxy_workbench.unblock.servers.portmap import default_gateways
    with suppress(OSError, ValueError, TypeError, LookupError, AttributeError, VpnError, struct.error, ctypes.ArgumentError):
        if sys.platform == 'darwin':
            return _macos()
        if gateway := default_gateways().get(4):
            return gateway, (_windows if sys.platform == 'win32' else _linux)(gateway)
    return None


def snapshot(seq=0):
    """The present network for `TrustPolicy.match`, or None when its router does not tell it from others.

    `medium` is 'ethernet' for Wi-Fi as well, and the router stands in the place of a name: no name was read.
    """
    from .networks import parse_event
    address, found = _known() or (None, None)
    with suppress(VpnError, ValueError):        # A phone with mobile data only, or a tunnel: there is no router to see.
        if found and ipaddress.ip_address(address) not in _OURS:
            return parse_event(dict(type='snapshot', seq=seq, observed_at=time.time(), medium='ethernet', name=found,
                                    anchors=[found], captive='no', online=True))
    return None
