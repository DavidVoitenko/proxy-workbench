"""Local, passive IPv4 adapter inventory for a desktop LAN grant.

The public preview only names the interface, subnet and concrete address.
Change markers are kept in process, never copied to the UI or saved.
"""
import ctypes as ct
from dataclasses import dataclass, field
import ipaddress
import os
from pathlib import Path
import socket
import sys
from typing import NamedTuple


_PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


@dataclass(frozen=True)
class Interface:
    name: str
    network: str
    marker: tuple = field(repr=False)


class Preview(NamedTuple):
    grants: dict
    deadline: float
    runner: object
    addresses: object
    port: int
    created: float
    epoch: int

    def __repr__(self):
        return f'Preview(port={self.port}, choices={len(self.grants)})'


def private_interfaces(hosts, inventory):
    """Address-only providers can supply the host without an inferred prefix."""
    return {host: inventory.get(host) if isinstance(inventory, dict) else None
            for host in hosts if any(ipaddress.ip_address(host) in network for network in _PRIVATE)}


def interfaces():
    """Exclude ambiguous duplicate addresses. Binding an IP cannot choose between them."""
    found = {}
    try:
        rows = _windows() if sys.platform == 'win32' else _posix()
        for host, name, prefix, marker in rows:
            try:
                network = str(ipaddress.IPv4Interface(f'{host}/{prefix}').network)
            except ValueError:
                network = None      # Windows gives an unknown prefix as 255.
            if network is None or not name or not name.isprintable() or len(name) > 128:
                # An adapter without a usable label still owns this address.
                found[host] = None
                continue
            item = Interface(name, network, marker)
            found[host] = item if found.get(host, item) == item else None
    except (OSError, ValueError, AttributeError, ct.ArgumentError):
        return {}
    return {host: value for host, value in found.items() if value is not None}


def _mac_routes():
    """Only current SystemConfiguration path changes, no Wi-Fi names or scans."""
    from contextlib import ExitStack
    from proxy_workbench.network.system_proxy_macos import _bindings
    import plistlib

    api = _bindings()
    with ExitStack() as stack:
        def own(ref):
            if not ref:
                raise OSError('network state unavailable')
            stack.callback(api.CFRelease, ref)
            return ref

        raw = plistlib.dumps(['State:/Network/Global/IPv4',
                              'State:/Network/Interface/[^/]+/IPv4'], fmt=plistlib.FMT_BINARY)
        data = own(api.CFDataCreate(None, raw, len(raw)))
        patterns = own(api.CFPropertyListCreateWithData(None, data, 0, None, None))
        routes = own(api.SCDynamicStoreCopyMultiple(None, None, patterns))
        data = own(api.CFPropertyListCreateData(None, routes, 200, 0, None))
        size = api.CFDataGetLength(data)
        content = api.CFDataGetBytePtr(data)
        if not content or not 0 < size <= 1024 * 1024:
            raise OSError('network state unavailable')
        # A network signature can include a hardware address. Keep only a
        # process-local change marker from the current IPv4 state.
        info = plistlib.loads(ct.string_at(content, size))
        return hash(repr([(key, route.get('PrimaryService'), route.get('Router'), route.get('NetworkSignature'))
                          for key, route in sorted(info.items())]))


def _posix():
    # The leading fields of struct ifaddrs have the same layout on Darwin
    # and Linux. sockaddr_in starts with either len/family or a short family.
    class Address(ct.Structure):
        pass

    pointer = ct.POINTER(Address)
    Address._fields_ = [('next', pointer), ('name', ct.c_char_p), ('flags', ct.c_uint),
                        ('addr', ct.c_void_p), ('mask', ct.c_void_p)]
    libc = ct.CDLL(None)
    libc.getifaddrs.argtypes = [ct.POINTER(pointer)]
    libc.getifaddrs.restype = ct.c_int
    libc.freeifaddrs.argtypes = [pointer]
    libc.freeifaddrs.restype = None
    mac = sys.platform == 'darwin'
    path = _mac_routes() if mac else ()
    head = pointer()
    if libc.getifaddrs(ct.byref(head)):
        raise OSError('getifaddrs')
    try:
        current = head
        while current:
            row = current.contents
            current = row.next
            # IFF_UP, IFF_RUNNING, !IFF_LOOPBACK, !IFF_POINTOPOINT.
            if (not row.name or not row.addr or not row.mask
                    or row.flags & 0x41 != 0x41 or row.flags & 0x18):
                continue
            raw = ct.string_at(row.addr, 8)
            family = raw[1] if mac else int.from_bytes(raw[:2], sys.byteorder)
            if family != socket.AF_INET:
                continue
            name = os.fsdecode(row.name)
            host = socket.inet_ntoa(raw[4:])
            mask = socket.inet_ntoa(ct.string_at(row.mask + 4, 4))
            try:
                marker = (socket.if_nametoindex(name), path)
            except OSError:
                continue    # This adapter went away at this moment. The others are still there.
            if sys.platform == 'linux' and '/' not in name:
                try:
                    changes = (Path('/sys/class/net') / name / 'carrier_changes').read_text('ascii')
                except OSError:
                    changes = None
                marker += (changes,)
            yield host, name, mask, marker
    finally:
        libc.freeifaddrs(head)


def _windows():
    # IP_ADAPTER_ADDRESSES through NetworkGuid and IP_ADAPTER_UNICAST_ADDRESS
    # through OnLinkPrefixLength. Windows owns the linked lists in our buffer.
    u32, p = ct.c_uint32, ct.c_void_p

    class Unicast(ct.Structure):
        pass

    class Adapter(ct.Structure):
        pass

    class SocketAddress(ct.Structure):
        _fields_ = [('sockaddr', p), ('size', ct.c_int)]

    Unicast._fields_ = [
        ('length', u32), ('flags', u32), ('next', ct.POINTER(Unicast)),
        ('address', SocketAddress), ('prefix_origin', u32), ('suffix_origin', u32),
        ('dad_state', u32), ('lifetimes', u32 * 3), ('prefix', ct.c_ubyte)]
    Adapter._fields_ = [
        ('length', u32), ('index', u32), ('next', ct.POINTER(Adapter)), ('name', ct.c_char_p),
        ('unicast', ct.POINTER(Unicast)), ('other_lists', p * 5), ('friendly', ct.c_wchar_p),
        ('physical', ct.c_ubyte * 8), ('physical_len', u32), ('flags', u32), ('mtu', u32),
        ('kind', u32), ('status', u32), ('ipv6_index', u32), ('zones', u32 * 16),
        ('prefix', p), ('speeds', ct.c_uint64 * 2), ('wins', p), ('gateway', p),
        ('metrics', u32 * 2), ('luid', ct.c_uint64), ('dhcp', SocketAddress),
        ('compartment', u32), ('network_guid', ct.c_ubyte * 16)]
    read = ct.WinDLL('iphlpapi').GetAdaptersAddresses
    read.argtypes = [u32, u32, p, p, ct.POINTER(u32)]
    read.restype = u32
    size = u32(15 * 1024)
    for _ in range(3):
        if not 0 < size.value <= 4 * 1024 * 1024:
            return
        buf = ct.create_string_buffer(size.value)
        code = read(socket.AF_INET, 0x0e, None, buf, ct.byref(size))
        if code != 111:  # ERROR_BUFFER_OVERFLOW
            break
    if code:
        return
    current = ct.cast(buf, ct.POINTER(Adapter))
    while current:
        row = current.contents
        current = row.next
        if row.length < Adapter.network_guid.offset + 16 or row.status != 1 or row.kind in (24, 131):
            continue
        marker = (row.index, row.luid, bytes(row.network_guid))
        address = row.unicast
        while address:
            item = address.contents
            address = item.next
            if (item.length <= Unicast.prefix.offset or item.dad_state != 4
                    or item.address.size < 8 or not item.address.sockaddr):
                continue
            host = socket.inet_ntoa(ct.string_at(item.address.sockaddr + 4, 4))
            yield host, row.friendly, item.prefix, marker
