"""Owner-only, handle-based storage for the Windows SSH host journal."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import ntpath
import secrets

from proxy_workbench.base.storage import backup_guard, private_windows as private_storage_windows
from .host_journal import Journal
from .port import _require
from .port_windows import _path
from ..exits import VpnError


@contextmanager
def _storage():
    try:
        yield
    except VpnError as exc:
        if exc.code == 'store_unavailable':
            raise VpnError('ssh_storage') from None
        raise
    except (AttributeError, c.ArgumentError):
        raise VpnError('private_storage_unavailable') from None
    except (ValueError, TypeError, RecursionError, OSError, OverflowError):
        raise VpnError('ssh_storage') from None


class _IoResult(c.Union):
    _fields_ = [('status', c.c_int32), ('pointer', c.c_void_p)]


class _IoStatus(c.Structure):
    """IO_STATUS_BLOCK."""
    _anonymous_ = ('result',)
    _fields_ = [('result', _IoResult), ('information', c.c_size_t)]


class _Rename(c.Structure):
    """FILE_RENAME_INFO, with a variable-length UTF-16 destination."""
    _fields_ = [('replace', c.c_uint32), ('root', w.HANDLE),
                ('length', c.c_uint32), ('name', c.c_uint16)]


def _nt_rename(set_info):
    """Resolve NtSetInformationFile before creating a staging handle."""
    ntdll = c.WinDLL('ntdll.dll', winmode=0x800)
    nt_set_info = ntdll.NtSetInformationFile
    nt_set_info.argtypes = [w.HANDLE, c.POINTER(_IoStatus), c.c_void_p, w.ULONG, w.ULONG]
    nt_set_info.restype = c.c_int32

    def commit(handle, leaf, *, replace, prepare, check, error):
        discard = True
        try:
            prepare(handle)
            target = leaf.encode('utf-16-le')
            size = max(_Rename.name.offset + len(target) + 2, c.sizeof(_Rename))
            buffer = c.create_string_buffer(size)
            rename = _Rename.from_buffer(buffer)
            rename.replace = replace
            rename.root = None
            rename.length = len(target)
            c.memmove(c.addressof(rename) + _Rename.name.offset, target, len(target))
            io_status = _IoStatus()
            check()
            # FileRenameInformation with a leaf name renames the verified handle
            # inside the pinned folder without reopening the parent. An interrupt
            # after success must never delete the published file.
            discard = False
            if nt_set_info(handle, c.byref(io_status), c.byref(rename), size, 10) or io_status.status:
                discard = True
                raise error
        finally:
            if discard:
                delete = w.BOOL(True)
                set_info(handle, 4, c.byref(delete), c.sizeof(delete))

    return commit


class WindowsJournal(Journal):
    def __init__(self, data, name, profile, windows):
        self.name = name
        self.lock = None
        with _storage():
            # Check the spelling and drive before the first filesystem lookup.
            folder = _path(str(data))
            self.path = folder / f'ssh-host-{name}.json'
            self.api = private_storage_windows._Windows(self.path)
            _require(self.api.sid and self.api.sid == windows.sid, 'ordinary_user_required')
            self.kernel = self.api.kernel
            # Keep each component pinned against renames for the whole CLI call.
            for entry in reversed(folder.parents[:-1]):
                self.api.directory(windows.stack, entry, create=False, private=False, staged=True)
            self.directory = self.api.directory(windows.stack, folder, create=False, private=True)
            self.parent = self._folder_id()
            self.scope = ('ssh-host-journal-v1', self.api.sid, str(self.path), profile)
            self.stamp = self._stamp()
            self.review = (*self.scope, self.parent, self.stamp)

    def _folder_id(self):
        info = self.api._inspect(self.directory, directory=True, private=True)
        _require(info.volume == self.api.volume and (info.high or info.low), 'unsafe_path')
        return info.volume, info.high, info.low

    def _file(self, handle):
        info = self.api._inspect(handle, directory=False, private=True, staged=True)
        _require(self.kernel.GetFileType(handle) == 1 and (info.high or info.low)
                 and not info.size_high and info.size_low <= 65536, 'ssh_storage')
        return info

    def _create(self, stack, path, *, lock):
        with self.api._attributes(directory=False) as attributes:
            # No sharing, including delete. OPEN_ALWAYS for the stable lock,
            # CREATE_NEW with DELETE access only for our own temporary sibling.
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(path), 0xC0000000 if lock else 0xC0010000, 0,
                attributes, 4 if lock else 1, 0x00200000, None))  # OPEN_REPARSE_POINT
            if not handle.value or handle.value == w.HANDLE(-1).value:
                if lock and c.get_last_error() in (32, 33):
                    raise VpnError('journal_busy')
                raise VpnError('ssh_storage')
            stack.callback(self.kernel.CloseHandle, handle)
            return handle

    @contextmanager
    def exclusive(self):
        with ExitStack() as stack:
            with _storage():
                self.lock = self._create(stack, self.path.with_suffix('.lock'), lock=True)
            try:
                self.check()
                yield
            finally:
                self.lock = None

    def _bytes(self, handle):
        info = self._file(handle)
        data, count = c.create_string_buffer(info.size_low + 1), w.DWORD()
        _require(self.kernel.ReadFile(handle, data, len(data), c.byref(count), None)
                 and count.value == info.size_low == self._file(handle).size_low, 'ssh_storage')
        return info, data[:count.value]

    def _stamp(self):
        with _storage(), ExitStack() as stack:
            _require(self.parent == self._folder_id(), 'review_changed')
            if self.lock:
                _require(not self._file(self.lock).size_low, 'ssh_storage')
            try:
                handle = self.api._open(self.path, directory=False, private=True, staged=True)
            except FileNotFoundError:
                self.raw = None
                return None
            stack.callback(self.kernel.CloseHandle, handle)
            info, self.raw = self._bytes(handle)
            # Bind even equal-length edits on a coarse clock. Only the digest,
            # never receipt bytes, goes into the review.
            return (info.volume, info.high, info.low, info.written.dwHighDateTime,
                    info.written.dwLowDateTime, hashlib.sha256(self.raw).hexdigest())

    def _read(self):
        # Parse only the handle snapshot captured by _stamp. The common
        # journal rechecks the stamp after parsing and after every commit.
        if self.raw is None:
            return None
        with _storage():
            state = json.loads(self.raw, object_pairs_hook=backup_guard.unique_members)
            _require(type(state) is dict, 'ssh_storage')
            return state

    def _write(self, state):
        content = json.dumps(state, sort_keys=True).encode()
        stage = self.path.with_name('.ssh-host-' + secrets.token_hex(16) + '.tmp')
        with _storage(), ExitStack() as stack:
            leaf = self.path.name
            _require(leaf and leaf not in ('.', '..') and ntpath.basename(leaf) == leaf
                     and not any(char in leaf for char in '\\/:'), 'unsafe_path')
            # Resolve the rename and discard API before creating a sibling.
            rename = _nt_rename(self.kernel.SetFileInformationByHandle)

            def prepare(staged):
                _require(not self._file(staged).size_low, 'ssh_storage')
                count = w.DWORD()
                _require(self.kernel.WriteFile(staged, content, len(content), c.byref(count), None)
                         and count.value == len(content) and self.kernel.FlushFileBuffers(staged)
                         and self.kernel.SetFilePointerEx(staged, c.c_int64(0), None, 0)
                         and self._bytes(staged)[1] == content, 'ssh_storage')

            handle = self._create(stack, stage, lock=False)
            rename(handle, leaf, replace=self.stamp is not None, prepare=prepare,
                   check=self.check, error=VpnError('ssh_storage'))
