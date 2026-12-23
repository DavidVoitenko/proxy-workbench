"""Read existing local PEMs on Windows without creating copies or changing ACLs."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
import sys

from proxy_workbench.network.corporate import ca as corporate_ca
from ..ssh import port_windows as ssh_port_windows
from .. import distribution as vpn_distribution
from proxy_workbench.desktop.updates.desktop_install import _pin


def _security(stream):
    import msvcrt

    kernel = c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
    advapi = c.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True)
    handle = w.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
    owner = ssh_port_windows._user(advapi, kernel)
    acl = ssh_port_windows._descriptor(advapi, kernel, handle)
    if not ssh_port_windows._private(acl, owner):
        raise ValueError
    return acl


def _snapshot(stream, info):
    if not info.st_ino or not 0 < info.st_size <= corporate_ca.MAX_PEM_BYTES:
        raise ValueError
    acl = _security(stream)
    stream.seek(0)
    raw = stream.read(info.st_size + 1)
    if len(raw) != info.st_size:
        raise ValueError
    # Windows permits restoring the modification time after editing a file.
    stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
             acl, hashlib.sha256(raw).digest())
    return stamp, raw


@contextmanager
def read(path):
    if (sys.version_info < (3, 13) or not path.is_absolute() or not str(path).isprintable()
            or len(path.drive) != 2 or not path.name or '..' in path.parts
            or any(os.path.isreserved(part) for part in path.parts[1:])):
        raise ValueError
    # _pin checks DRIVE_FIXED before walking the path and denies writers and
    # deletion. The DACL on the opened handle replaces POSIX mode checks.
    with _pin(path), vpn_distribution._read(path, private=False) as (stream, info):
        stamp, raw = _snapshot(stream, info)
        yield (path, stamp), raw
        after = os.fstat(stream.fileno())
        vpn_distribution._safe(after, private=False)
        if _snapshot(stream, after)[0] != stamp:
            raise ValueError
