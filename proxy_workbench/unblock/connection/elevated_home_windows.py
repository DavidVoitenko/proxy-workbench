"""The Windows calls behind `elevated_home`: who may be passed on, and whether the system passes anything on at all.

The filtering platform is asked at the place where a packet of one adapter is about to leave by another. Two sessions
are at work. The closing filter stops everything that arrives from the home network; it belongs to no process and stays
until it is taken away or Windows starts anew. What opens the way for the devices is a dynamic session: the kernel
removes it together with this process, however that ends. So a killed process leaves the devices without internet, and
never with a way past the VPN.

Standard library only, see `elevated_host`.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import ipaddress
import socket

from . import elevated_windows as system
from ..nodes.model import UnblockError


_FORWARD = system._guid('a82acc24-4ee1-4ee1-b465-fd1d25cb10a4')          # FWPM_LAYER_IPFORWARD_V4
_FROM, _CAME, _LEAVES = map(system._guid, (
    'ae96897e-2e94-4bc9-b313-b27ee80e574d',                              # FWPM_CONDITION_IP_SOURCE_ADDRESS
    '2311334d-c92d-45bf-9496-edf447820e2d',                              # FWPM_CONDITION_SOURCE_INTERFACE_INDEX
    '35cf6522-4139-45ee-a0d5-67b80949d879'))                             # FWPM_CONDITION_DESTINATION_INTERFACE_INDEX
_SUBLAYER, _SHUT = map(system._guid, ('5c0dfd37-9a1f-4f0b-8f0a-6d2f2b8c7a11', '5c0dfd37-9a1f-4f0b-8f0a-6d2f2b8c7a12'))
_ABSENT = (0x80320003, 0x80320007)                                       # FWP_E_FILTER_NOT_FOUND, FWP_E_SUBLAYER_NOT_FOUND
_NAME = 'Proxy Workbench home gateway'
_calls = {}


def _call(library, name, *arguments, known=()):
    """The error number when it is one of `known`, otherwise `UnblockError`."""
    if not _calls:
        for where, rows in {
            'fwpuclnt': (('FwpmFilterDeleteByKey0', w.HANDLE, c.c_void_p), ('FwpmSubLayerDeleteByKey0', w.HANDLE, c.c_void_p),
                         ('FwpmFilterGetByKey0', w.HANDLE, c.c_void_p, c.c_void_p)),
            'iphlpapi': (('GetIpInterfaceEntry', c.c_void_p), ('SetIpInterfaceEntry', c.c_void_p),
                         ('ConvertInterfaceLuidToIndex', c.c_void_p, c.c_void_p)),
        }.items():
            for function, *types in rows:
                found = getattr(system._dll(where), function)
                found.restype, found.argtypes = w.DWORD, types
                _calls[function] = found
    error = getattr(system._dll(library), name)(*arguments)
    if error and error not in known:
        raise UnblockError('kill_switch_unavailable' if library == 'fwpuclnt' else 'device_failed', f'{name} {error:#x}')
    return error


class _Engine:
    """One session of the filtering platform and one step of changes in it."""

    def __init__(self, flags=0):
        self._handle, session = w.HANDLE(), system._Session(name=_NAME, flags=flags, wait=5000)
        _call('fwpuclnt', 'FwpmEngineOpen0', None, 0xFFFFFFFF, None, c.byref(session), c.byref(self._handle))

    def change(self, step):
        _call('fwpuclnt', 'FwpmTransactionBegin0', self._handle, 0)
        try:
            step()
            _call('fwpuclnt', 'FwpmTransactionCommit0', self._handle)
        except BaseException:
            system._dll('fwpuclnt').FwpmTransactionAbort0(self._handle)
            raise

    def add(self, action, weight, *conditions, key=None):
        kept = [value for *_, value in conditions]                       # The engine copies them, but only inside the call.
        rows = (system._Condition * len(conditions))(*(
            system._Condition(field, 0, system._Value(0x100, c.addressof(value)) if kind == 'address'
                              else system._Value(3, value)) for field, kind, value in conditions))
        row = system._Filter(name=_NAME, layer=_FORWARD, sublayer=_SUBLAYER, weight=system._Value(1, weight),
                             count=len(rows), conditions=c.addressof(rows), action=action)
        if key is not None:
            row.key = key
        _call('fwpuclnt', 'FwpmFilterAdd0', self._handle, c.byref(row), None, None)
        del kept

    def sublayer(self):
        _call('fwpuclnt', 'FwpmSubLayerAdd0', self._handle,
              c.byref(system._Sublayer(key=_SUBLAYER, name=_NAME, weight=0xFFF0)), None, known=(0x80320009,))

    def forget(self):
        _call('fwpuclnt', 'FwpmFilterDeleteByKey0', self._handle, c.byref(_SHUT), known=_ABSENT)
        _call('fwpuclnt', 'FwpmSubLayerDeleteByKey0', self._handle, c.byref(_SUBLAYER), known=_ABSENT)

    def has(self):
        found = c.c_void_p()
        if _call('fwpuclnt', 'FwpmFilterGetByKey0', self._handle, c.byref(_SHUT), c.byref(found), known=_ABSENT):
            return False
        system._dll('fwpuclnt').FwpmFreeMemory0(c.byref(found))
        return True

    def close(self):
        handle, self._handle = self._handle, None
        if handle is not None:
            system._dll('fwpuclnt').FwpmEngineClose0(handle)


def _with(work):
    engine = _Engine()
    try:
        return work(engine)
    finally:
        engine.close()


def shut(index):
    """Nothing that arrives on this adapter is passed on, until `unshut` or the next start of Windows."""
    def step(engine):
        def put():
            engine.forget()
            engine.sublayer()
            engine.add(system._BLOCK, 0, (_CAME, 'number', index), key=_SHUT)
        engine.change(put)
    _with(step)


def is_shut():
    return _with(_Engine.has)


def unshut():
    _with(lambda engine: engine.change(engine.forget))


def way(index, link, devices):
    """The devices may enter the adapter of the VPN. Close the result to end that."""
    engine = _Engine(flags=1)                                            # Dynamic.
    try:
        def put():
            for device in devices:
                address = (c.c_uint32 * 2)(int(ipaddress.IPv4Address(device)), 0xFFFFFFFF)
                engine.add(system._PERMIT, 15, (_CAME, 'number', index), (_LEAVES, 'number', link), (_FROM, 'address', address))
        engine.change(put)
    except BaseException:
        engine.close()
        raise
    return engine


def number(alias):
    """The number of an adapter by its name, or None."""
    luid, index = c.c_uint64(), w.DWORD()
    if system._dll('iphlpapi').ConvertInterfaceAliasToLuid(alias, c.byref(luid)):
        return None
    return None if _call('iphlpapi', 'ConvertInterfaceLuidToIndex', c.byref(luid), c.byref(index), known=(2, 87)) else index.value


def _row(index):
    """MIB_IPINTERFACE_ROW for IPv4. The system writes the whole row."""
    row = c.create_string_buffer(512)
    row[0:2] = int(socket.AF_INET).to_bytes(2, 'little')
    row[16:20] = index.to_bytes(4, 'little')
    _call('iphlpapi', 'GetIpInterfaceEntry', row)
    return row


def forwards(index):
    return bool(_row(index)[41][0])


def forward(index, on):
    """Whether packets that arrive here may be passed on. The system forgets this with its next start."""
    row = _row(index)
    row[41] = bytes([on])
    row[144:148] = bytes(4)                                              # SitePrefixLength must be zero for IPv4.
    _call('iphlpapi', 'SetIpInterfaceEntry', row)
    if forwards(index) != bool(on):
        raise UnblockError('device_failed', 'forwarding')
