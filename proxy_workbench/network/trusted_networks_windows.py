"""Opt-in Windows Wi-Fi reading from IP Helper and Native Wi-Fi. No scans or probes."""
from __future__ import annotations

import ctypes as ct
import hashlib
import ipaddress
import sys
import threading
import time

from proxy_workbench.vpn.exits import VpnError


_DWORD = ct.c_uint32
_GUID = _DWORD * 4
_SYSTEM32 = 0x800
_CURRENT_CONNECTION = 7
_READ = threading.Lock()
_TIMEOUT = 8
_generation = object()


def invalidate_reading():
    # An A -> B -> A roam can leave both samples identical. Mark reads
    # already in progress before the observer worker processes the event.
    global _generation
    _generation = object()


class _Route(ct.Structure):
    """MIB_IPFORWARD_ROW2 with opaque SOCKADDR_INET and IP_ADDRESS_PREFIX fields."""
    _fields_ = [
        ('luid', ct.c_uint64), ('index', _DWORD), ('prefix', ct.c_ubyte * 32),
        ('gateway', ct.c_ubyte * 28), ('site_prefix', ct.c_ubyte),
        ('valid', _DWORD), ('preferred', _DWORD), ('metric', _DWORD), ('protocol', _DWORD),
        ('loopback', ct.c_ubyte), ('flags', ct.c_ubyte * 3), ('age', _DWORD), ('origin', _DWORD),
    ]


class _Table(ct.Structure):
    _fields_ = [('count', _DWORD), ('rows', _Route * 1)]


class _Connection(ct.Structure):
    """WLAN_CONNECTION_ATTRIBUTES. Ignore the profile and all security attributes."""
    _fields_ = [
        ('state', _DWORD), ('mode', _DWORD), ('profile', ct.c_uint16 * 256),
        ('length', _DWORD), ('ssid', ct.c_ubyte * 32), ('bss_type', _DWORD),
        ('bssid', ct.c_ubyte * 6), ('radio_and_security', _DWORD * 9),
    ]


def _require(ok):
    if not ok:
        raise VpnError('network_ambiguous')


def _primary(rows):
    # The prefix length follows SOCKADDR_INET. Reject competing defaults,
    # even with different metrics, and non-Wi-Fi NET_LUID.IfType values.
    defaults = {}
    for row in rows:
        if row.prefix[28]:
            continue
        family = int.from_bytes(row.prefix[:2], 'little')
        _require(family in (2, 23) and family not in defaults and row.luid >> 48 == 71
                 and row.index and row.valid and not row.loopback
                 and row.gateway[:2] == row.prefix[:2])
        address = slice(4, 8) if family == 2 else slice(8, 24)
        gateway = ipaddress.ip_address(bytes(row.gateway[address]))
        _require(not any(row.prefix[address]) and not gateway.is_unspecified
                 and not gateway.is_multicast and not gateway.is_loopback
                 and gateway != ipaddress.IPv4Address('255.255.255.255'))
        defaults[family] = (row.luid, row.index, gateway.packed)
    _require(len({entry[:2] for entry in defaults.values()}) == 1)
    return tuple(sorted(defaults.values()))


def _association(connection):
    # wlan_interface_state_connected, dot11_BSS_type_infrastructure
    _require(connection.state == 1 and connection.bss_type == 1)
    if not 1 <= connection.length <= 32:
        raise VpnError('wifi_hidden')
    name = bytes(connection.ssid[:connection.length]).decode('utf-8')
    anchor = bytes(connection.bssid).hex(':')
    if (not name.isprintable() or name.strip().casefold() in
            ('', '<redacted>', 'redacted', '<unknown ssid>', '<hidden ssid>')
            or anchor in ('02:00:00:00:00:00', '00:00:00:00:00:00')):
        raise VpnError('wifi_hidden')
    _require(not connection.bssid[0] & 1)
    return name, anchor


def _function(dll, name, *types, result=_DWORD):
    function = getattr(dll, name)
    function.argtypes, function.restype = types, result
    return function


class _Reader:
    def __init__(self):
        helper = ct.WinDLL('iphlpapi.dll', winmode=_SYSTEM32)
        wlan = ct.WinDLL('wlanapi.dll', winmode=_SYSTEM32)
        p, ptr = ct.c_void_p, ct.POINTER
        self.table = _function(helper, 'GetIpForwardTable2', ct.c_uint16, ptr(ptr(_Table)))
        self.free_table = _function(helper, 'FreeMibTable', p, result=None)
        self.to_guid = _function(helper, 'ConvertInterfaceLuidToGuid', ptr(ct.c_uint64), ptr(_GUID))
        self.query = _function(wlan, 'WlanQueryInterface', p, ptr(_GUID), _DWORD, p, ptr(_DWORD), ptr(p), p)
        self.free = _function(wlan, 'WlanFreeMemory', p, result=None)
        self.close = _function(wlan, 'WlanCloseHandle', p, p)
        self.open = _function(wlan, 'WlanOpenHandle', _DWORD, p, ptr(_DWORD), ptr(p))

    def current(self, handle, deadline):
        table = ct.POINTER(_Table)()
        if self.table(0, ct.byref(table)) or not table:
            raise VpnError('unavailable')
        try:
            count = table.contents.count
            _require(0 < count <= 65536)
            rows = ct.cast(table.contents.rows, ct.POINTER(_Route))
            defaults = _primary(rows[i] for i in range(count))
        finally:
            self.free_table(table)
        guid = _GUID()
        _require(not self.to_guid(ct.byref(ct.c_uint64(defaults[0][0])), ct.byref(guid)) and any(guid))
        # A late service response must not trigger a new Wi-Fi query.
        if time.monotonic() >= deadline:
            raise VpnError('unavailable')
        size, data = _DWORD(), ct.c_void_p()
        status = self.query(handle, ct.byref(guid), _CURRENT_CONNECTION, None,
                            ct.byref(size), ct.byref(data), None)
        if status or not data:
            raise VpnError('wifi_hidden' if status == 5 else 'unavailable')
        try:
            _require(size.value == ct.sizeof(_Connection))
            name, anchor = _association(ct.cast(data, ct.POINTER(_Connection)).contents)
        finally:
            self.free(data)
        # Only an opaque path binding survives the action. It cannot grant trust.
        path = hashlib.sha256(bytes(guid) + repr(defaults).encode('ascii')).digest()
        return name, anchor, path

    def read(self, deadline):
        version, handle = _DWORD(), ct.c_void_p()
        if self.open(2, None, ct.byref(version), ct.byref(handle)) or not handle:
            raise VpnError('unavailable')
        try:
            _require(version.value == 2)
            first = self.current(handle, deadline)
            if time.monotonic() >= deadline:
                raise VpnError('unavailable')
            _require(first == self.current(handle, deadline))
            return first
        finally:
            self.close(handle, None)


def snapshot(seq):
    """Return a transient event and path. A blocked service cannot stall Desktop shutdown."""
    from .trusted_networks import parse_event

    if sys.platform != 'win32':
        raise VpnError('unsupported_platform')
    if not _READ.acquire(blocking=False):
        raise VpnError('unavailable')
    generation = _generation
    at, start = time.time(), time.monotonic()
    value = []
    error = 'unavailable'

    def read():
        nonlocal error
        try:
            value.append(_Reader().read(start + _TIMEOUT))
        except VpnError as exc:
            error = exc.code
        except (OSError, ValueError, TypeError, LookupError, OverflowError, AttributeError, ct.ArgumentError):
            pass
        finally:
            _READ.release()

    worker = threading.Thread(target=read, daemon=True, name='windows-wifi')
    try:
        worker.start()
    except RuntimeError:
        _READ.release()
        raise VpnError('unavailable') from None
    worker.join(_TIMEOUT)
    if worker.is_alive() or not value:
        raise VpnError(error)
    _require(0 <= time.monotonic() - start <= _TIMEOUT and 0 <= time.time() - at <= _TIMEOUT)
    name, anchor, path = value[0]
    event = dict(type='snapshot', seq=seq, observed_at=at, medium='wifi',
                 name=name, anchors=[anchor], online=None, captive='unknown')
    parse_event(event)
    _require(generation is _generation)
    return event, path
