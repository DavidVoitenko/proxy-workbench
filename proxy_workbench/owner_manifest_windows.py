"""Pinned, owner-only Windows files for an offline owner-har manifest."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import ntpath
import os
from pathlib import PureWindowsPath

from .private_storage_windows import _Windows, _local
from .ssh_host_journal_windows import _Rename


def local_path(raw):
    """Validate the spelling before any drive or file lookup."""
    path = PureWindowsPath(raw)
    if (not raw or not raw.isprintable() or ntpath.basename(raw) != path.name or '..' in path.parts
            or any(char in raw for char in '~$%*?[]{}`')):
        raise ValueError
    if not path.is_absolute():
        if path.root or path.drive:
            raise ValueError
        path = PureWindowsPath(os.getcwd()) / path
    if len(path.parts) < 3 or not _local(path):
        raise ValueError
    return path


class WindowsManifest:
    def __init__(self, stack, target):
        self.stack = stack
        self.target = target
        self.parent = target.parent
        self.api = _Windows(target)
        self.kernel = self.api.kernel
        self.inputs = []
        # Pin every component without write or delete sharing. Never create
        # or change permissions on a directory supplied by the caller.
        for entry in reversed(self.parent.parents[:-1]):
            self.api.directory(stack, entry, create=False, private=False, staged=True)
        self.folder = self.api.directory(stack, self.parent, create=False, private=True, staged=True)
        self.identity = self._folder_id()

    def _folder_id(self):
        info = self.api._inspect(self.folder, directory=True, private=True, staged=True)
        if not (info.high or info.low):
            raise ValueError
        return info.volume, info.high, info.low

    def _stamp(self, handle):
        info = self.api._inspect(handle, directory=False, private=True, staged=True)
        if self.kernel.GetFileType(handle) != 1 or info.size_high or not (info.high or info.low):
            raise ValueError
        return (info.volume, info.high, info.low, info.written.dwHighDateTime,
                info.written.dwLowDateTime, info.size_low)

    def _snapshot(self, handle, limit):
        before = self._stamp(handle)
        size = before[-1]
        if not 0 < size <= limit:
            raise ValueError
        data, count = c.create_string_buffer(size + 1), w.DWORD()
        if (not self.kernel.SetFilePointerEx(handle, c.c_int64(0), None, 0)
                or not self.kernel.ReadFile(handle, data, len(data), c.byref(count), None)
                or count.value != size or self._stamp(handle) != before):
            raise ValueError
        return before, data[:size]

    def read(self, name, limit):
        path = self.parent / name
        # A name discovered by scanning a portable set can be a DOS device
        # even though its ASCII spelling is a valid HAR name on POSIX.
        if not _local(path):
            raise ValueError
        handle = self.api._open(path, directory=False, private=True, staged=True)
        self.stack.callback(self.kernel.CloseHandle, handle)
        self.api._inspect(handle, directory=False, private=True, staged=True)
        # Bind the actual long name, including case, despite Win32 aliases
        # and a possible change between directory enumeration and open.
        actual = c.create_unicode_buffer(32768)
        length = self.kernel.GetFinalPathNameByHandleW(handle, actual, len(actual), 0)
        if not 0 < length < len(actual):
            raise ValueError
        opened = PureWindowsPath(actual.value.removeprefix('\\\\?\\'))
        if opened != path or opened.name != name:
            raise ValueError
        stamp, raw = self._snapshot(handle, limit)
        self.inputs.append((handle, stamp, raw))
        return raw

    def check(self):
        if self._folder_id() != self.identity:
            raise ValueError
        for handle, stamp, raw in self.inputs:
            if self._snapshot(handle, len(raw)) != (stamp, raw):
                raise ValueError

    def publish(self, raw):
        stage = self.target.with_name('.owner-har-' + os.urandom(16).hex() + '.tmp')
        set_info = self.kernel.SetFileInformationByHandle
        with self.api._attributes(directory=False) as attributes:
            # GENERIC_READ | GENERIC_WRITE | DELETE, no sharing, CREATE_NEW,
            # OPEN_REPARSE_POINT. Only our private staging handle may be deleted.
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(stage), 0xC0010000, 0, attributes, 1, 0x00200000, None))
            if not handle.value or handle.value == w.HANDLE(-1).value:
                raise ValueError
            self.stack.callback(self.kernel.CloseHandle, handle)
        discard = True
        try:
            count = w.DWORD()
            made = self._stamp(handle)
            if (made[-1] or not self.kernel.WriteFile(handle, raw, len(raw), c.byref(count), None)
                    or count.value != len(raw) or not self.kernel.FlushFileBuffers(handle)):
                raise ValueError
            stamp, saved = self._snapshot(handle, len(raw))
            if stamp[:3] != made[:3] or saved != raw:
                raise ValueError
            target = str(self.target).encode('utf-16-le')
            rename = _Rename(replace=False, length=len(target))
            c.resize(rename, c.sizeof(_Rename) + len(target))
            c.memmove(c.addressof(rename) + _Rename.name.offset, target, len(target))
            self.check()
            # FileRenameInfo with ReplaceIfExists false. Never delete the
            # published file if interrupted immediately after the rename.
            discard = False
            if not set_info(handle, 3, c.byref(rename), c.sizeof(rename)):
                discard = True
                raise ValueError
        finally:
            if discard:
                delete = w.BOOL(True)
                set_info(handle, 4, c.byref(delete), c.sizeof(delete))
