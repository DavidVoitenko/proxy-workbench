"""Private Windows Desktop approval and pinned, isolated platform-tools copies."""
from __future__ import annotations

import ctypes as c
import hashlib
import os
import re
import tempfile
from contextlib import ExitStack, contextmanager, nullcontext
from ctypes import wintypes as w
from pathlib import Path

from proxy_workbench.network.dns import lab_windows as dns_lab_windows
from ..ssh import port_windows as ssh_port_windows
from ..windows import core as vpn_core_windows
from .. import local_routes as vpn_local_routes
from ..wireguard import port_windows as wireguard_port_windows
from proxy_workbench.base.storage import private_windows as storage
from .. import distribution as files
from .android_usb_approval import _LIMIT, _NAME
from proxy_workbench.desktop.control import INSTANCE_LOCK_NAME
from proxy_workbench.delivery.offline_delivery import _file_stamp
from proxy_workbench.network.trusted.networks import _strict_json
from ..exits import VpnError

_NAMES = ('adb.exe', 'AdbWinApi.dll', 'AdbWinUsbApi.dll')
_ERRORS = (AttributeError, c.ArgumentError, OSError, TypeError, ValueError, OverflowError)


def account():
    try:
        if not vpn_core_windows.supported():
            raise ValueError
        return wireguard_port_windows._identity()  # No elevation or service session.
    except (*_ERRORS, VpnError):
        raise VpnError('usb_private_profile_required') from None


def _parents(stack, path):
    if not path.name or '..' in path.parts or not str(path).isprintable():
        raise ValueError
    api = storage._Windows(path)  # Validate the local fixed drive before opening any component.
    for entry in reversed(path.parents[:-1]):
        api.directory(stack, entry, create=False, private=False, staged=True)
    return api


def _file_id(info):
    if not (info.high or info.low):
        raise ValueError
    return (info.volume, info.high, info.low, info.created.dwHighDateTime, info.created.dwLowDateTime)


def _owned(api, handle, *, directory):
    # The existing Desktop profile and its lock can inherit private user,
    # SYSTEM and Administrators grants. New approvals require a protected ACL.
    info = api._inspect(handle, directory=directory, private=False, staged=True)
    acl = ssh_port_windows._descriptor(api.security, api.kernel, handle)
    if not dns_lab_windows._private(acl, api.sid):
        raise ValueError
    return info


def _read(api, handle, info):
    if api.kernel.GetFileType(handle) != 1 or info.size_high or not 0 < info.size_low <= _LIMIT:
        raise ValueError
    data, count = c.create_string_buffer(info.size_low + 1), w.DWORD()
    if not api.kernel.ReadFile(handle, data, len(data), c.byref(count), None) or count.value != info.size_low:
        raise ValueError
    return data[:count.value]


@contextmanager
def profile(data, sid, *, issuing):
    """Pin the live Desktop, serialize all grant operations on an adjacent lock byte."""
    try:
        with ExitStack() as stack:
            api = _parents(stack, data)
            if not sid or sid != api.sid:
                raise ValueError
            folder = api._open(data, directory=True, private=True)
            stack.callback(api.kernel.CloseHandle, folder)
            folder_id = _file_id(_owned(api, folder, directory=True))
            # Desktop keeps a read/write handle open and exclusively locks
            # byte 0x7fffffff. Share both accesses but never share delete.
            lock = api._open(data / INSTANCE_LOCK_NAME, directory=False, private=True)
            kernel = api.kernel
            stack.callback(kernel.CloseHandle, lock)
            info = _owned(api, lock, directory=False)
            if kernel.LockFile(lock, 0x7fffffff, 0, 1, 0) or c.get_last_error() != 33:
                raise ValueError  # Must be ERROR_LOCK_VIOLATION, not an unlocked stale record.
            if not kernel.LockFile(lock, 0x7ffffffe, 0, 1, 0):
                raise ValueError
            stack.callback(kernel.UnlockFile, lock, 0x7ffffffe, 0, 1, 0)
            raw = _read(api, lock, info)
            instance = _strict_json(raw)
            if (type(instance) is not dict or not instance.get('url') or not instance.get('token')
                    or type(instance.get('pid')) is not int or instance['pid'] <= 0
                    or not issuing and instance['pid'] != os.getpid()):
                raise ValueError
            identity = [sid, str(data).casefold(), folder_id, _file_id(info), hashlib.sha256(raw).hexdigest()]
            yield _Receipt(api, data / _NAME, identity)
    except VpnError as exc:
        if exc.code in ('unsafe_path', 'unsafe_permissions', 'store_unavailable', 'private_storage_unavailable',
                        'invalid_input'):
            raise VpnError('usb_private_profile_required') from None
        raise
    except _ERRORS:
        raise VpnError('usb_private_profile_required') from None


class _Receipt:
    def __init__(self, api, path, identity):
        self.api = api
        self.kernel = api.kernel
        self.path = path
        self.identity = identity

    @contextmanager
    def _open(self, *, create=False):
        with self.api._attributes(directory=False) if create else nullcontext() as attrs:
            # GENERIC_READ, DELETE and (only at CREATE_NEW) GENERIC_WRITE.
            # Exclusive handles, no reparse traversal or path-based unlink.
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(self.path), 0xC0010000 if create else 0x80010000, 0,
                attrs, 1 if create else 3, 0x00200000, None))
            if not handle.value or handle.value == w.HANDLE(-1).value:
                if not create and c.get_last_error() == 2:
                    yield None, None
                    return
                raise ValueError
        try:
            info = self.api._inspect(handle, directory=False, private=True, staged=True)
            if self.kernel.GetFileType(handle) != 1:
                raise ValueError
            yield handle, info
        finally:
            self.kernel.CloseHandle(handle)

    def pending(self):
        with self._open() as (handle, _):
            return handle is not None

    def _discard(self, handle):
        delete = w.BOOL(True)
        if not self.kernel.SetFileInformationByHandle(handle, 4, c.byref(delete), c.sizeof(delete)):
            raise ValueError

    def write(self, seal):
        with self._open() as (old, _):
            if old is not None:
                self._discard(old)
        with self._open(create=True) as (handle, info):
            try:
                raw, count = seal(_file_id(info)), w.DWORD()
                if (info.size_high or info.size_low
                        or not self.kernel.WriteFile(handle, raw, len(raw), c.byref(count), None)
                        or count.value != len(raw) or not self.kernel.FlushFileBuffers(handle)):
                    raise ValueError
            except BaseException:
                self._discard(handle)
                raise

    def consume(self, unseal):
        with self._open() as (handle, info):
            if handle is None or info.size_low <= 28:
                raise VpnError('usb_approval_required')
            result = unseal(_file_id(info), _read(self.api, handle, info))
            self._discard(handle)
            return result


def _bundle(stack, path, pins, *, output=None):
    if len(pins) != 3 or not all(type(pin) is str and re.fullmatch('[a-f0-9]{64}', pin) for pin in pins):
        raise VpnError('invalid_adb_sha256')
    if path.name != _NAMES[0]:
        raise ValueError
    api = _parents(stack, path)
    stamps = []
    for name, digest in zip(_NAMES, pins):
        source = path.with_name(name)
        handle = api._open(source, directory=False, private=False, staged=True)
        api._verify(stack, handle, directory=False, private=False, staged=True)
        if api.kernel.GetFileType(handle) != 1:
            raise ValueError
        with files._read(source, private=False) as (stream, info):
            if not info.st_ino or not 0 < info.st_size <= 128 << 20:
                raise ValueError
            with (output / name).open('xb') if output else nullcontext() as copy:
                files._verify(stream, info.st_size, digest, 'android_tools_changed', copy)
            stamps.append(list(_file_stamp(info)))
    return stamps


def verify(path, pins, *, output=None):
    try:
        with ExitStack() as stack:
            return _bundle(stack, path, pins, output=output)
    except (*_ERRORS, VpnError) as exc:
        if isinstance(exc, VpnError) and exc.code == 'invalid_adb_sha256':
            raise
        raise VpnError('android_tools_changed') from None


@contextmanager
def staged(args):
    """Only in the dedicated guard. Never execute in the caller's platform-tools directory."""
    from proxy_workbench.integrations.mcp.playwright_windows import _folder
    account()
    pins = (args.adb_sha256, *args.dlls)
    with ExitStack() as stack:
        try:
            local = _folder(0x1C)  # Local AppData, without consulting TEMP.
            api = _parents(stack, local / 'pwb-usb')
            # Drop any inherited DLL search directory (including a frozen runtime's).
            if not api.kernel.SetDllDirectoryW(''):
                raise ValueError
            system = str(vpn_local_routes._windows_directory().parent)
            os.environ.update(SystemRoot=system, WINDIR=system)
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=local, prefix='pwb-usb-')))
            api.directory(stack, root, create=False, private=True)
            if verify(args.adb, pins, output=root) != args.stamp:
                raise VpnError('android_tools_changed')
            exe = root / _NAMES[0]
            # Pin the copies against modification and rename through final cleanup.
            _bundle(stack, exe, pins)
            if set(os.listdir(root)) != set(_NAMES):
                raise ValueError
        except _ERRORS:
            raise VpnError('android_tools_changed') from None
        yield root, exe
