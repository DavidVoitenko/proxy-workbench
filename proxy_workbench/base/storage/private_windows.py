"""Private local device databases and staged run inputs on Windows."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
from pathlib import PureWindowsPath
import re
import stat
import time

from proxy_workbench.proxies.export.events_live_windows import _Attributes, current_user_sid
from ..paths import windows_local_path as _local
from proxy_workbench.vpn.ssh.port_windows import _descriptor
from proxy_workbench.vpn.exits import VpnError


class _FileInfo(c.Structure):
    """BY_HANDLE_FILE_INFORMATION."""
    _fields_ = [('attributes', w.DWORD), ('created', w.FILETIME), ('accessed', w.FILETIME),
                ('written', w.FILETIME), ('volume', w.DWORD), ('size_high', w.DWORD),
                ('size_low', w.DWORD), ('links', w.DWORD), ('high', w.DWORD), ('low', w.DWORD)]


def _private(descriptor, sid, *, directory):
    # Also accept Python's mkdir(0700) DACL with SYSTEM, Administrators and
    # OWNER RIGHTS. OW is meaningful only after checking this object's owner.
    # Child files may inherit these grants from a verified protected directory.
    owner = re.escape(sid)
    control = 'P(?:AI)?' if directory else 'P?(?:AI)?'
    flags = '(?:OICI|CIOI)' if directory else '(?:ID)?'
    ace = rf'\(A;{flags};FA;;;(?:{owner}|SY|BA|OW)\)'
    return bool(re.fullmatch(rf'O:{owner}D:{control}(?:{ace})+', descriptor)
                and re.search(rf';;;(?:{owner}|OW)\)', descriptor))


_ADMINISTRATORS_SID = 'S-1-5-32-544'
_JOURNAL_CHECKS = 8


def _elevated_admin_auxiliary(descriptor, sid, *, directory, auxiliary, staged):
    return (auxiliary and not directory and not staged
            and isinstance(descriptor, str) and isinstance(sid, str) and bool(sid)
            and descriptor == f'O:BAD:(A;;FA;;;{sid})')


def _elevated_admin_token(kernel, security):
    token, size = w.HANDLE(), w.DWORD()
    try:
        if (not security.OpenProcessToken(w.HANDLE(-1), 8, c.byref(token))  # TOKEN_QUERY
                or not token.value or token.value == w.HANDLE(-1).value):
            return False
        try:
            owner = c.create_string_buffer(1024)
            if not security.GetTokenInformation(token, 4, owner, len(owner), c.byref(size)):  # TokenOwner
                return False
            owner_ptr = w.LPVOID.from_buffer(owner)
            if not owner_ptr.value:
                return False
            sid = w.LPWSTR()
            if not security.ConvertSidToStringSidW(owner_ptr, c.byref(sid)):
                return False
            try:
                if sid.value != _ADMINISTRATORS_SID:
                    return False
            finally:
                if sid.value is not None:
                    kernel.LocalFree(sid)
            elevation = w.DWORD()
            if not security.GetTokenInformation(
                    token, 20, c.byref(elevation), c.sizeof(elevation), c.byref(size)):  # TokenElevation
                return False
            return elevation.value == 1
        finally:
            kernel.CloseHandle(token)
    except (AttributeError, c.ArgumentError, OSError, TypeError, ValueError, OverflowError):
        return False


class _Windows:
    def __init__(self, path):
        if not _local(path):
            raise VpnError('unsafe_path')
        self.kernel = c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
        self.security = c.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True)
        if self.kernel.GetDriveTypeW(path.anchor) != 3:  # DRIVE_FIXED
            raise VpnError('unsafe_path')
        flags, serial = w.DWORD(), w.DWORD()
        if not (self.kernel.GetVolumeInformationW(
                path.anchor, None, 0, c.byref(serial), None, c.byref(flags), None, 0)
                and flags.value & 8):  # FILE_PERSISTENT_ACLS
            raise VpnError('private_storage_unavailable')
        self.volume = serial.value
        self.kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                            w.DWORD, w.DWORD, w.HANDLE]
        self.kernel.CreateFileW.restype = w.HANDLE
        self.sid = current_user_sid(self.kernel, self.security)

    def _owner_acl(self, *, directory):
        flags = 'OICI' if directory else ''
        return f'O:{self.sid}D:P(A;{flags};FA;;;{self.sid})'

    @contextmanager
    def _attributes(self, *, directory):
        descriptor = self._owner_acl(directory=directory)
        sd = w.LPVOID()
        if not (self.security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                descriptor, 1, c.byref(sd), None) and sd.value):
            raise VpnError('private_storage_unavailable')
        try:
            yield c.byref(_Attributes(c.sizeof(_Attributes), sd, False))
        finally:
            self.kernel.LocalFree(sd)

    def _mkdir(self, path):
        with self._attributes(directory=True) as attributes:
            if not self.kernel.CreateDirectoryW(str(path), attributes) and c.get_last_error() != 183:
                raise VpnError('store_unavailable')

    def _open(self, path, *, directory, private, auxiliary=False, attributes=None, staged=False):
        # READ_CONTROL for security, FILE_READ_ATTRIBUTES for identity. Request
        # traverse/read and withhold FILE_SHARE_DELETE to pin the name. SQLite
        # must still be free to create and remove its own transient journals.
        access = 0x80 | (0x20000 if private else 0)
        if not auxiliary:
            access |= 0x20 if directory else 1
        if staged and not directory:
            access = 0x80000000  # GENERIC_READ, including READ_CONTROL
        share = 1 if staged else (7 if auxiliary else 3)
        for attempt in range(3):
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(path), access, share, attributes,
                4 if attributes else 3,  # OPEN_ALWAYS with private creation or OPEN_EXISTING
                0x02200000 if directory else 0x00200000, None))  # BACKUP_SEMANTICS | OPEN_REPARSE_POINT
            if handle.value and handle.value != w.HANDLE(-1).value:
                return handle
            error = c.get_last_error()
            if error in (2, 3):
                raise FileNotFoundError
            # A concurrent commit can leave a journal pending deletion. Only
            # proceed after it disappears or we can inspect it successfully.
            if not auxiliary or error not in (5, 32) or attempt == 2:
                raise VpnError('store_unavailable')
            time.sleep(0.002)

    def _inspect(self, handle, *, directory, private, staged=False, auxiliary=False):
        info = _FileInfo()
        if not self.kernel.GetFileInformationByHandle(handle, c.byref(info)):
            raise VpnError('store_unavailable')
        if (info.attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or staged and info.volume != self.volume
                or bool(info.attributes & stat.FILE_ATTRIBUTE_DIRECTORY) != directory
                or not directory and info.links != 1):
            raise VpnError('unsafe_path')
        if private:
            acl = _descriptor(self.security, self.kernel, handle)
            # Staged inputs never need SQLite's inherited or legacy grants.
            if staged:
                if acl.replace('D:PAI', 'D:P') != self._owner_acl(directory=directory):
                    raise VpnError('unsafe_permissions')
            elif not (_private(acl, self.sid, directory=directory)
                      or (_elevated_admin_auxiliary(
                          acl, self.sid, directory=directory, auxiliary=auxiliary, staged=staged)
                          and _elevated_admin_token(self.kernel, self.security))):
                raise VpnError('unsafe_permissions')
        return info

    def _verify(self, stack, handle, *, directory, private, staged=False):
        stack.callback(self.kernel.CloseHandle, handle)
        self._inspect(handle, directory=directory, private=private, staged=staged)

    def directory(self, stack, path, *, create, private, staged=False):
        try:
            handle = self._open(path, directory=True, private=private, staged=staged)
        except FileNotFoundError:
            if not create:
                raise
            self._mkdir(path)
            # Verify even on ERROR_ALREADY_EXISTS, and even for new parents.
            private = True
            handle = self._open(path, directory=True, private=True, staged=staged)
        self._verify(stack, handle, directory=True, private=private, staged=staged)
        return handle

    def file(self, stack, path, *, create):
        if create:
            with self._attributes(directory=False) as attributes:
                handle = self._open(path, directory=False, private=True, attributes=attributes)
        else:
            handle = self._open(path, directory=False, private=True)
        self._verify(stack, handle, directory=False, private=True)
        for suffix in ('-journal', '-wal', '-shm'):
            self._journal(str(path) + suffix)

    def _named(self, handle):
        # NTFS counts only links that are not deleted. A file that no longer
        # answers has no proven name either.
        info = _FileInfo()
        return bool(self.kernel.GetFileInformationByHandle(handle, c.byref(info)) and info.links)

    def _journal(self, name):
        # Another connection creates and deletes this file on every commit. A
        # file deleted after we opened it can no longer be found by SQLite, so
        # look at the name again. Any file still there must pass every check.
        for _ in range(_JOURNAL_CHECKS):
            try:
                handle = self._open(name, directory=False, private=True, auxiliary=True)
            except FileNotFoundError:
                return
            with ExitStack() as stack:
                stack.callback(self.kernel.CloseHandle, handle)
                try:
                    self._inspect(handle, directory=False, private=True, auxiliary=True)
                    return
                except (VpnError, OSError):
                    if self._named(handle):
                        raise
        raise VpnError('store_unavailable')

    def input_file(self, stack, path, size, content, *, consume=None):
        # Pin every component without write or delete sharing. Only the
        # direct child of the configured workspace may be created here.
        for entry in reversed(path.parent.parents[:-1]):
            self.directory(stack, entry, create=False, private=False, staged=True)
        writing = content is not None
        folder = self.directory(stack, path.parent, create=writing, private=True, staged=True)
        if writing:
            with self._attributes(directory=False) as attributes:
                # GENERIC_READ | GENERIC_WRITE | DELETE, no sharing,
                # CREATE_NEW, FILE_FLAG_OPEN_REPARSE_POINT.
                handle = w.HANDLE(self.kernel.CreateFileW(
                    str(path), 0xC0010000, 0, attributes, 1, 0x00200000, None))
                if not handle.value or handle.value == w.HANDLE(-1).value:
                    raise VpnError('store_unavailable')
        else:
            handle = self._open(path, directory=False, private=True, staged=True)
        stack.callback(self.kernel.CloseHandle, handle)

        def verify(length):
            info = self._inspect(handle, directory=False, private=True, staged=True)
            if self.kernel.GetFileType(handle) != 1 or info.size_high or info.size_low != length:
                raise VpnError('unsafe_path')

        try:
            verify(0 if writing else size)
            count = w.DWORD()
            if writing:
                if (len(content) != size or not self.kernel.WriteFile(handle, content, size, c.byref(count), None)
                        or count.value != size or not self.kernel.FlushFileBuffers(handle)):
                    raise VpnError('store_unavailable')
            elif consume is not None:
                from proxy_workbench.proxies.jobs.run_inputs import VERIFY_BLOCK_BYTES
                data = c.create_string_buffer(min(size, VERIFY_BLOCK_BYTES) + 1)
                remaining = size
                while remaining:
                    length = min(remaining, VERIFY_BLOCK_BYTES)
                    # Keep the extra byte on the last read to catch growth.
                    requested = length + int(length == remaining)
                    if (not self.kernel.ReadFile(handle, data, requested, c.byref(count), None)
                            or count.value != length):
                        raise VpnError('store_unavailable')
                    consume(memoryview(data)[:length])
                    remaining -= length
            else:
                data = c.create_string_buffer(size + 1)
                if not self.kernel.ReadFile(handle, data, len(data), c.byref(count), None) or count.value != size:
                    raise VpnError('store_unavailable')
                content = data[:size]
            verify(size)
            self._inspect(folder, directory=True, private=True, staged=True)
            return content
        except BaseException:
            if writing:
                # FileDispositionInfo targets only our CREATE_NEW handle.
                # Never remove a pathname after a failed open or verification.
                delete = w.BOOL(True)
                self.kernel.SetFileInformationByHandle(handle, 4, c.byref(delete), c.sizeof(delete))
            raise


def create_private_file(path):
    """Like mkstemp, with an explicit user-only ACL even in a shared directory."""
    import msvcrt
    import os

    try:
        api = _Windows(path.absolute())
        with api._attributes(directory=False) as attributes:
            # GENERIC_WRITE, no sharing, CREATE_NEW, OPEN_REPARSE_POINT.
            handle = w.HANDLE(api.kernel.CreateFileW(str(path), 0x40000000, 0, attributes, 1, 0x00200000, None))
    except VpnError as exc:
        raise OSError('private file creation failed') from exc
    if not handle.value or handle.value == w.HANDLE(-1).value:
        raise OSError('private file creation failed')
    try:
        return msvcrt.open_osfhandle(handle.value, os.O_WRONLY | os.O_BINARY)
    except BaseException:
        api.kernel.CloseHandle(handle)
        path.unlink(missing_ok=True)
        raise


def run_input(data, name, size, *, content=None, consume=None):
    """Create, snapshot or verify one private chunk through the pinned handle."""
    from proxy_workbench.proxies.sources.importer import MAX_IMPORT_BYTES
    try:
        if (type(size) is not int or not 0 < size <= MAX_IMPORT_BYTES
                or not re.fullmatch(r'job-[0-9a-f]{16}\.txt', name)):
            raise VpnError('unsafe_path')
        path = PureWindowsPath(data) / 'run-inputs' / name
        with ExitStack() as stack:
            return _Windows(path).input_file(stack, path, size, content, consume=consume)
    except (AttributeError, c.ArgumentError, OSError, TypeError, ValueError, OverflowError):
        raise OSError('private file storage unavailable') from None


@contextmanager
def database(path, *, create, missing_dir, missing_file):
    """Hold verified names until SQLite closes, including ATTACH transactions."""
    with ExitStack() as stack:
        missing = missing_dir
        try:
            windows = _Windows(path)
            for entry in reversed(path.parents[:-1]):  # drive root already checked
                windows.directory(stack, entry, create=create, private=entry == path.parent)
            missing = missing_file
            windows.file(stack, path, create=create)
        except FileNotFoundError:
            raise VpnError(missing) from None
        except VpnError:
            raise
        except (AttributeError, c.ArgumentError, OSError, TypeError, ValueError, OverflowError):
            raise VpnError('private_storage_unavailable') from None
        yield
