"""Private local SQLite storage for device grants and usage on Windows."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import ntpath
import re
import stat
import time

from .export_events_live_windows import _Attributes, current_user_sid
from .ssh_port_windows import _descriptor
from .vpn_exits import VpnError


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


def _local(path):
    if not path.is_absolute() or not re.fullmatch('[a-zA-Z]:', path.drive):
        return False
    for part in path.parts[1:]:
        if (part.endswith((' ', '.')) or re.search(r'[:*?"<>|\x00-\x1f]', part)
                or (ntpath.isreserved(part) if hasattr(ntpath, 'isreserved')
                    else type(path)(part).is_reserved())):
            return False
    return True


class _Windows:
    def __init__(self, path):
        if not _local(path):
            raise VpnError('unsafe_path')
        self.kernel = c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
        self.security = c.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True)
        if self.kernel.GetDriveTypeW(path.anchor) != 3:  # DRIVE_FIXED
            raise VpnError('unsafe_path')
        flags = w.DWORD()
        if not (self.kernel.GetVolumeInformationW(
                path.anchor, None, 0, None, None, c.byref(flags), None, 0)
                and flags.value & 8):  # FILE_PERSISTENT_ACLS
            raise VpnError('private_storage_unavailable')
        self.kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                            w.DWORD, w.DWORD, w.HANDLE]
        self.kernel.CreateFileW.restype = w.HANDLE
        self.sid = current_user_sid(self.kernel, self.security)

    @contextmanager
    def _attributes(self, *, directory):
        flags = 'OICI' if directory else ''
        descriptor = f'O:{self.sid}D:P(A;{flags};FA;;;{self.sid})'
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

    def _open(self, path, *, directory, private, auxiliary=False, attributes=None):
        # READ_CONTROL for security, FILE_READ_ATTRIBUTES for identity. Request
        # traverse/read and withhold FILE_SHARE_DELETE to pin the name. SQLite
        # must still be free to create and remove its own transient journals.
        access = 0x80 | (0x20000 if private else 0)
        if not auxiliary:
            access |= 0x20 if directory else 1
        for attempt in range(3):
            handle = w.HANDLE(self.kernel.CreateFileW(
                str(path), access, 7 if auxiliary else 3, attributes,
                4 if attributes else 3,  # OPEN_ALWAYS with private creation or OPEN_EXISTING
                0x02200000 if directory else 0x00200000, None))  # BACKUP_SEMANTICS | OPEN_REPARSE_POINT
            if handle.value != w.HANDLE(-1).value:
                return handle
            error = c.get_last_error()
            if error in (2, 3):
                raise FileNotFoundError
            # A concurrent commit can leave a journal pending deletion. Only
            # proceed after it disappears or we can inspect it successfully.
            if not auxiliary or error not in (5, 32) or attempt == 2:
                raise VpnError('store_unavailable')
            time.sleep(0.002)

    def _verify(self, stack, handle, *, directory, private):
        stack.callback(self.kernel.CloseHandle, handle)
        info = _FileInfo()
        if not self.kernel.GetFileInformationByHandle(handle, c.byref(info)):
            raise VpnError('store_unavailable')
        if (info.attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or bool(info.attributes & stat.FILE_ATTRIBUTE_DIRECTORY) != directory
                or not directory and info.links != 1):
            raise VpnError('unsafe_path')
        if private:
            acl = _descriptor(self.security, self.kernel, handle)
            if not _private(acl, self.sid, directory=directory):
                raise VpnError('unsafe_permissions')

    def directory(self, stack, path, *, create, private):
        try:
            handle = self._open(path, directory=True, private=private)
        except FileNotFoundError:
            if not create:
                raise
            self._mkdir(path)
            # Verify even on ERROR_ALREADY_EXISTS, and even for new parents.
            private = True
            handle = self._open(path, directory=True, private=True)
        self._verify(stack, handle, directory=True, private=private)

    def file(self, stack, path, *, create):
        if create:
            with self._attributes(directory=False) as attributes:
                handle = self._open(path, directory=False, private=True, attributes=attributes)
        else:
            handle = self._open(path, directory=False, private=True)
        self._verify(stack, handle, directory=False, private=True)
        for suffix in ('-journal', '-wal', '-shm'):
            try:
                journal = self._open(str(path) + suffix, directory=False, private=True, auxiliary=True)
            except FileNotFoundError:
                continue
            with ExitStack() as check:
                self._verify(check, journal, directory=False, private=True)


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
