"""Identify a TCP client by its retained Windows process handle and socket pair."""
from __future__ import annotations

import ctypes as c
import os
from pathlib import PureWindowsPath

from . import vpn_port_windows as win
from .vpn_exits import VpnError


def _identify(children, source, port):
    kernel = c.WinDLL('kernel32.dll', winmode=win._SYSTEM32)
    process_id = kernel.GetProcessId
    process_id.argtypes = [c.c_void_p]
    process_id.restype = win._DWORD
    image = kernel.QueryFullProcessImageNameW
    image.argtypes = [c.c_void_p, win._DWORD, c.c_wchar_p, c.POINTER(win._DWORD)]
    image.restype = c.c_int
    query = c.WinDLL('iphlpapi.dll', winmode=win._SYSTEM32).GetExtendedTcpTable
    query.argtypes = [c.c_void_p, c.POINTER(win._DWORD), c.c_int, win._DWORD, c.c_int, win._DWORD]
    query.restype = win._DWORD

    # Pin original process handles before the table snapshot. Never OpenProcess
    # on an observed PID, even if its image might have a familiar basename.
    allowed = {}
    for child in children:
        handle = int(child._handle)
        if not handle or process_id(handle) != child.pid or child.pid in allowed:
            raise VpnError('unverified_client')
        allowed[child.pid] = (child, handle)
    owners = {}
    for state, addr, raw_port, remote, raw_other, pid, created in win._rows(query, 2, 8, win._TCP4, 8):
        if addr != win._LOOPBACK or remote != win._LOOPBACK:
            continue
        endpoint = int.from_bytes(raw_port, 'big'), int.from_bytes(raw_other, 'big')
        if endpoint not in ((source, port), (port, source)):
            continue
        if state != win._ESTABLISHED or created <= 0 or endpoint in owners:
            raise VpnError('unverified_client')
        owners[endpoint] = pid
    pid = owners.get((source, port))
    if pid not in allowed or owners.get((port, source)) != os.getpid():
        raise VpnError('unverified_client')
    child, handle = allowed[pid]
    path = c.create_unicode_buffer(32768)
    length = win._DWORD(len(path))
    if (child.poll() is not None or not image(handle, 0, path, c.byref(length))
            or not 0 < length.value < len(path) or int(child._handle) != handle
            or process_id(handle) != pid or child.pid != pid):
        raise VpnError('unverified_client')
    return child, PureWindowsPath(path.value)
