"""Only the verified VPN may receive packets forwarded from the console.

A persistent WFP block is in place before Wi-Fi starts. Its sole exception lives
in a dynamic session, so process death revokes it even if tethering survives.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
from uuid import UUID

from proxy_workbench.unblock.connection import elevated_windows as win


_NAME = 'Proxy Workbench console Wi-Fi'
_FORWARD = (win._guid('a82acc24-4ee1-4ee1-b465-fd1d25cb10a4'), win._guid('7b964818-19c7-493a-b71f-832c3684d28c'))
_INBOUND = (win._guid('5926dfc8-e3cf-4426-a283-dc393f5d0f9d'), win._guid('634a869f-fc23-4b90-b0c1-bf620a36ae6f'))
_EGRESS = win._guid('1076b8a5-6323-4c5e-9810-e8d3fc9e6136')
_LOCAL_PORT = win._guid('0c1ba1af-5765-453f-af22-a8f791ac775b')
_FILTER_GONE, _LAYER_GONE = 0x80320003, 0x80320007


def _key(owner, part):
    # Records never supply an arbitrary WFP object to delete.
    raw = sha256(f'{_NAME}/{owner}/{part}'.encode('ascii')).digest()[:16]
    return win._guid(str(UUID(bytes=raw)))


def _check(error):
    if error:
        raise OSError('Windows filtering platform')


@contextmanager
def _transaction(dynamic=False):
    api, handle = win._dll('fwpuclnt'), w.HANDLE()
    session = win._Session(name=_NAME, flags=int(dynamic), wait=2500)
    _check(api.FwpmEngineOpen0(None, 0xFFFFFFFF, None, c.byref(session), c.byref(handle)))
    try:
        _check(api.FwpmTransactionBegin0(handle, 0))
        yield api, handle
        _check(api.FwpmTransactionCommit0(handle))
    except BaseException:
        api.FwpmTransactionAbort0(handle)
        api.FwpmEngineClose0(handle)
        raise
    else:
        if not dynamic:
            _check(api.FwpmEngineClose0(handle))


def _add(api, handle, key, sublayer, layer, incoming, *, vpn=None, dhcp=False):
    # FWP_UINT64 values are indirect. Keep both objects alive through FilterAdd.
    source, target = c.c_uint64(incoming), c.c_uint64(vpn or 0)
    fields = [win._Condition(win._LINK, 0, win._Value(4, c.addressof(source)))]
    if vpn is not None:
        fields.append(win._Condition(_EGRESS, 0, win._Value(4, c.addressof(target))))
    if dhcp:
        # The host provides DHCP, never a DNS proxy or another path to the internet.
        fields.append(win._Condition(_LOCAL_PORT, 10, win._Value(2, 67)))  # FWP_MATCH_NOT_EQUAL
    rows = (win._Condition * len(fields))(*fields)
    allow = vpn is not None
    rule = win._Filter(key=key, name=_NAME, flags=0 if allow else 1, layer=layer, sublayer=sublayer,
                       weight=win._Value(1, 15 if allow else 0), count=len(rows), conditions=c.addressof(rows),
                       action=win._PERMIT if allow else win._BLOCK)
    _check(api.FwpmFilterAdd0(handle, c.byref(rule), None, None))


def _blocks(record):
    for index, luid in enumerate(record['wifi']):
        for number, layer in enumerate((*_FORWARD, *_INBOUND)):
            yield _key(record['owner'], f'{index}.{number}'), layer, luid, number == 2


class Wall:
    def __init__(self):
        self._permit = None

    def protect(self, record):
        with _transaction() as (api, handle):
            key = _key(record['owner'], 'layer')
            layer = win._Sublayer(key=key, name=_NAME, flags=1, weight=0xFFF1)
            _check(api.FwpmSubLayerAdd0(handle, c.byref(layer), None))
            for ident, where, source, dhcp in _blocks(record):
                _add(api, handle, ident, key, where, source, dhcp=dhcp)

    def allow(self, record, source):
        with _transaction(dynamic=True) as (api, handle):
            _add(api, handle, _key(record['owner'], 'live'), _key(record['owner'], 'layer'),
                 _FORWARD[0], source, vpn=record['vpn'])
        self._permit = handle

    def close(self):
        handle, self._permit = self._permit, None
        if handle is not None:
            _check(win._dll('fwpuclnt').FwpmEngineClose0(handle))

    def remove(self, record):
        with _transaction() as (api, handle):
            def delete(name, key, gone):
                call = getattr(api, name)
                call.argtypes, call.restype = (w.HANDLE, c.c_void_p), w.DWORD
                error = call(handle, c.byref(key))
                if error != gone:
                    _check(error)

            for ident, *_ in _blocks(record):
                delete('FwpmFilterDeleteByKey0', ident, _FILTER_GONE)
            delete('FwpmSubLayerDeleteByKey0', _key(record['owner'], 'layer'), _LAYER_GONE)
