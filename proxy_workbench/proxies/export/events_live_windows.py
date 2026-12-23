"""Private, delete-on-close Windows lease files for the local port watcher."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import secrets
import sys

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.base.paths import windows_local_path


class _Attributes(c.Structure):
    _fields_ = [('size', w.DWORD), ('descriptor', w.LPVOID), ('inherit', w.BOOL)]


class _Overlapped(c.Structure):
    _fields_ = [('internal', w.LPVOID), ('high', w.LPVOID), ('offset', w.DWORD),
                ('offset_high', w.DWORD), ('event', w.HANDLE)]


def _check(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


def _kernel(*, offline=False):
    if not offline and sys.version_info < (3, 13):
        raise ValueError
    return c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)


def check_local(*values, offline=False):
    # Reject UNC, devices, streams and mapped drives before walking a path.
    kernel = _kernel(offline=offline)
    for value in values:
        path = Path(value)
        if path.drive and (len(path.drive) != 2 or not path.is_absolute()):
            raise ValueError
        path = path.absolute()
        if (not windows_local_path(path)
                or kernel.GetDriveTypeW(path.anchor) != 3):  # DRIVE_FIXED
            raise ValueError


def _owner_sddl(kernel, security, sid):
    # Windows renders some account SIDs as SDDL aliases (e.g. LA). Use
    # the system's spelling, but only if it resolves to the same token SID.
    descriptor, text = w.LPVOID(), w.LPWSTR()
    _check(security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        'O:' + sid, 1, c.byref(descriptor), None))
    try:
        _check(security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            descriptor, 1, 1, c.byref(text), None))
        try:
            rendered = text.value
        finally:
            kernel.LocalFree(text)
    finally:
        kernel.LocalFree(descriptor)
    if not rendered or not rendered.startswith('O:') or not rendered[2:]:
        raise ValueError('Missing Windows owner')
    if rendered == 'O:' + sid:
        return sid
    expanded, owner, defaulted = w.LPVOID(), w.LPVOID(), w.BOOL()
    _check(security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        rendered, 1, c.byref(expanded), None))
    try:
        _check(security.GetSecurityDescriptorOwner(expanded, c.byref(owner), c.byref(defaulted)))
        if not owner.value:
            raise ValueError('Missing Windows owner')
        numeric = w.LPWSTR()
        _check(security.ConvertSidToStringSidW(owner, c.byref(numeric)))
        try:
            if numeric.value != sid:
                raise ValueError('Windows owner mismatch')
        finally:
            kernel.LocalFree(numeric)
    finally:
        kernel.LocalFree(expanded)
    return rendered[2:]


def current_user_sid(kernel, security):
    token, size = w.HANDLE(), w.DWORD()
    _check(security.OpenProcessToken(w.HANDLE(-1), 8, c.byref(token)))  # TOKEN_QUERY
    try:
        user, sid = c.create_string_buffer(1024), w.LPWSTR()
        _check(security.GetTokenInformation(token, 1, user, len(user), c.byref(size)))
        _check(security.ConvertSidToStringSidW(w.LPVOID.from_buffer(user), c.byref(sid)))
        try:
            return _owner_sddl(kernel, security, sid.value)
        finally:
            kernel.LocalFree(sid)
    finally:
        kernel.CloseHandle(token)


class WindowsFiles:
    def __init__(self):
        self.kernel = _kernel()
        self.security = c.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True)
        self.kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                            w.DWORD, w.DWORD, w.HANDLE]
        self.kernel.CreateFileW.restype = w.HANDLE
        sid = current_user_sid(self.kernel, self.security)
        self.descriptor = f'O:{sid}D:P(A;;FA;;;{sid})'

    def _security(self, handle):
        # Check both owner and protected DACL on the opened file, including
        # on creation in case the filesystem ignored its security descriptor.
        actual, size, text = c.create_string_buffer(65536), w.DWORD(), w.LPWSTR()
        _check(self.security.GetKernelObjectSecurity(handle, 5, actual, len(actual), c.byref(size)))
        _check(self.security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            actual, 1, 5, c.byref(text), None))
        try:
            return text.value
        finally:
            self.kernel.LocalFree(text)

    def _open(self, path, *, writer):
        import msvcrt

        sd = w.LPVOID()
        attrs = None
        if writer:
            _check(self.security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                self.descriptor, 1, c.byref(sd), None))
            attrs = _Attributes(c.sizeof(_Attributes), sd, False)
        try:
            # OPEN_REPARSE_POINT in both cases. The creator denies other writers
            # and renames. Readers must share DELETE for DELETE_ON_CLOSE.
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(path), 0xC0010000 if writer else 0x80000000, 1 if writer else 7,
                c.byref(attrs) if writer else None, 1 if writer else 3,
                0x04200000 if writer else 0x00200000, None))
            _check(handle.value != w.HANDLE(-1).value)
        finally:
            if sd.value:
                self.kernel.LocalFree(sd)
        try:
            return msvcrt.open_osfhandle(handle.value, os.O_BINARY | (os.O_RDWR if writer else os.O_RDONLY))
        except BaseException:
            self.kernel.CloseHandle(handle)
            raise

    def _verified(self, fd, path):
        import msvcrt

        handle = w.HANDLE(msvcrt.get_osfhandle(fd))
        info = os.fstat(fd)
        vpn_distribution._safe(info)
        if not info.st_ino or info.st_size or self._security(handle) != self.descriptor:
            raise ValueError
        named = path.lstat()
        vpn_distribution._safe(named)
        if not os.path.samestat(info, named):
            raise ValueError
        return handle, info

    def _lock(self, handle, *, writer):
        # The range may extend past EOF. A shared probe can only conflict
        # with an exclusive writer, never with another probe.
        flags = 1 | (2 if writer else 0)  # FAIL_IMMEDIATELY | EXCLUSIVE_LOCK
        if self.kernel.LockFileEx(handle, flags, 0, 1, 0, c.byref(_Overlapped())):
            return True
        if not writer and c.get_last_error() == 33:  # ERROR_LOCK_VIOLATION
            return False
        raise c.WinError(c.get_last_error())

    def create(self, folder, prefix):
        check_local(folder)
        path = vpn_distribution._local(folder) / (prefix + secrets.token_hex(16))
        fd = self._open(path, writer=True)
        try:
            handle, _ = self._verified(fd, path)
            self._lock(handle, writer=True)
            return fd, path
        except BaseException:
            os.close(fd)
            raise

    def pulse(self, fd, path):
        handle, _ = self._verified(fd, path)
        stamp = w.FILETIME()
        self.kernel.GetSystemTimePreciseAsFileTime(c.byref(stamp))
        _check(self.kernel.SetFileTime(handle, None, None, c.byref(stamp)))

    @contextmanager
    def probe(self, path, before):
        fd = self._open(path, writer=False)
        try:
            handle, info = self._verified(fd, path)
            if not os.path.samestat(before, info) or self._lock(handle, writer=False):
                raise ValueError
            yield info
        finally:
            os.close(fd)
