"""Local Windows RAS and IP Helper evidence. Never publish handles or interface keys."""
from __future__ import annotations

from collections import Counter, defaultdict
import ctypes as c
import ipaddress
import struct
import threading


_DWORD = c.c_uint32
_GUID = _DWORD * 4
_SYSTEM32 = 0x800
_CONNECTED = 0x2000
_MAX_CONNECTIONS = 256
_MAX_ADDRESSES = 20000
_READ = threading.Lock()


class _Connection(c.Structure):
    # RASCONNW, including the correlation ID present since Windows 8.
    _layout_ = 'ms'
    _pack_ = 4
    _fields_ = [
        ('size', _DWORD), ('handle', c.c_void_p), ('entry', c.c_wchar * 257),
        ('device_type', c.c_wchar * 17), ('device', c.c_wchar * 129),
        ('phonebook', c.c_wchar * 260), ('subentry', _DWORD),
        ('guid', _GUID), ('flags', _DWORD), ('luid', _DWORD * 2), ('correlation', _GUID),
    ]


class _Status(c.Structure):
    # RASCONNSTATUSW. Opaque RASTUNNELENDPOINT fields contain no evidence we need.
    _layout_ = 'ms'
    _pack_ = 4
    _fields_ = [
        ('size', _DWORD), ('state', _DWORD), ('error', _DWORD),
        ('device_type', c.c_wchar * 17), ('device', c.c_wchar * 129),
        ('number', c.c_wchar * 129), ('local', _DWORD * 5), ('remote', _DWORD * 5),
        ('substate', _DWORD),
    ]


def _function(dll, name, *types):
    fn = getattr(dll, name)
    fn.argtypes = types
    fn.restype = _DWORD
    return fn


def _addresses(helper):
    """IPv4 route print identifies an interface by local address, not by index."""
    get_table = _function(helper, 'GetIpAddrTable', c.c_void_p, c.POINTER(_DWORD), c.c_int)
    # MIB_IPADDRTABLE starts with a count followed by 24-byte MIB_IPADDRROWs.
    buf = c.create_string_buffer(4 + 24 * _MAX_ADDRESSES)
    size = _DWORD(c.sizeof(buf))
    if get_table(buf, c.byref(size), 0):
        return None
    count, = struct.unpack_from('<I', buf)
    if count > _MAX_ADDRESSES or 4 + 24 * count > size.value:
        return None
    owners = defaultdict(set)
    for pos in range(count):
        raw, index = struct.unpack_from('<4sI', buf, 4 + 24 * pos)
        addr = ipaddress.IPv4Address(raw)
        if index and not addr.is_unspecified:
            owners['v4:' + str(addr)].add(index)
    result = defaultdict(set)
    ambiguous = set()
    for key, indices in owners.items():
        if len(indices) != 1:
            ambiguous.update(indices)
        else:
            result[next(iter(indices))].add(key)
    return {i: frozenset(keys) for i, keys in result.items() if i not in ambiguous}


def _collect():
    # No PATH lookup, registry profile inventory, dial operation or network probe.
    ras = c.WinDLL('rasapi32.dll', winmode=_SYSTEM32)
    enumerate_ras = _function(ras, 'RasEnumConnectionsW', c.POINTER(_Connection),
                              c.POINTER(_DWORD), c.POINTER(_DWORD))
    status = _function(ras, 'RasGetConnectStatusW', c.c_void_p, c.POINTER(_Status))
    rows = (_Connection * _MAX_CONNECTIONS)()
    rows[0].size = c.sizeof(_Connection)
    size, count = _DWORD(c.sizeof(rows)), _DWORD()
    if (enumerate_ras(rows, c.byref(size), c.byref(count)) or count.value > len(rows)
            or size.value < count.value * c.sizeof(_Connection)):
        return None
    names = Counter(rows[i].entry.casefold() for i in range(count.value))
    active = {}
    for i in range(count.value):
        row = rows[i]
        if not row.device_type:
            return None
        if row.device_type.casefold() != 'vpn':
            continue
        state = _Status()
        state.size = c.sizeof(_Status)
        if (not row.handle or status(row.handle, c.byref(state)) or state.error
                or state.state != _CONNECTED or row.handle in active):
            return None  # Mid-transition. Do not report the connection as absent.
        active[row.handle] = (row.entry, bytes(row.correlation))
    if not active:
        return {}
    helper = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32)
    to_luid = _function(helper, 'ConvertInterfaceAliasToLuid', c.c_wchar_p, c.POINTER(c.c_uint64))
    to_index = _function(helper, 'ConvertInterfaceLuidToIndex', c.POINTER(c.c_uint64), c.POINTER(_DWORD))
    addresses = _addresses(helper)
    mapped = {}
    for handle, (name, correlation) in active.items():
        luid, index = c.c_uint64(), _DWORD()
        # Exact alias resolution only after RAS positively identifies a VPN.
        # NET_LUID.IfType occupies the upper 16 bits. Never join to Ethernet.
        if (not name or names[name.casefold()] != 1
                or to_luid(name, c.byref(luid)) or luid.value >> 48 not in (23, 131)
                or to_index(c.byref(luid), c.byref(index)) or not index.value):
            mapped[handle, correlation] = (None, None)
        else:
            mapped[handle, correlation] = (luid.value, index.value)
    counts = Counter(index for _, index in mapped.values())
    result = {}
    for identity, (luid, index) in mapped.items():
        v4 = v6 = None
        if index and counts[index] == 1:
            v4 = addresses.get(index) if addresses is not None else None
            v6 = frozenset((f'v6:{index}',))
        result[identity, luid] = (v4, v6)
    return result


def capture():
    """Bound a blocking RAS call. At most one outstanding native reader."""
    if not _READ.acquire(blocking=False):
        return None
    value = []

    def run():
        try:
            value.append(_collect())
        except (OSError, ValueError, AttributeError, c.ArgumentError, OverflowError):
            pass
        finally:
            _READ.release()

    reader = threading.Thread(target=run, daemon=True)
    try:
        reader.start()
    except RuntimeError:
        _READ.release()
        return None
    reader.join(1.5)
    return value[0] if not reader.is_alive() and value else None
