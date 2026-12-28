"""Tell whether another account on this computer could replace a program.

An export command runs with the rights of the person who started the watcher.
A program that somebody else can overwrite, or whose folder or link somebody
else can swap, would hand those rights over. Every folder and link on the way
to the program counts, not only the file itself.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import sys

from proxy_workbench.base import paths

MAX_LINKS = 40
# On macOS the members of the group admin already manage the whole computer,
# and Homebrew and /Applications belong to that group.
_MACOS_ADMIN_GROUP = 80
_LINK_TAGS = (0xA000000C, 0xA0000003)  # symbolic link, junction

# Windows accounts that already control the computer: the system, the
# administrators, the built-in administrator and Windows' own installer.
# OW means the owner, who is checked separately.
_WINDOWS_TRUSTED = frozenset((
    'SY', 'BA', 'LA', 'OW', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'))
_WINDOWS_RIGHTS = {
    'GA': 0x10000000, 'GX': 0x20000000, 'GW': 0x40000000, 'GR': 0x80000000,
    'RC': 0x20000, 'SD': 0x10000, 'WD': 0x40000, 'WO': 0x80000,
    'FA': 0x1F01FF, 'FR': 0x120089, 'FW': 0x120116, 'FX': 0x1200A0,
    'CC': 0x1, 'DC': 0x2, 'LC': 0x4, 'SW': 0x8, 'RP': 0x10, 'WP': 0x20, 'DT': 0x40, 'LO': 0x80, 'CR': 0x100,
}
_TAKE_OVER = 0x100D0000  # delete, change permissions, change owner, everything
_WRITE_FILE = _TAKE_OVER | 0x40000116  # contents and attributes
_USE_FOLDER = _TAKE_OVER | 0x40000046  # add files and folders, delete children
_REPLACE_CHILD = _TAKE_OVER | 0x40


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or getattr(info, 'st_reparse_tag', 0) in _LINK_TAGS


def _steps(program: Path):
    """Yield every folder, link and file that the system passes to reach the program."""
    current = Path(program.anchor)
    yield current, current.lstat()
    todo, links = list(reversed(program.parts[1:])), 0
    while todo:
        name = todo.pop()
        if name == '..':
            current = current.parent
            continue
        node = current / name
        info = node.lstat()
        yield node, info
        if not _is_link(info):
            current = node
            continue
        links += 1
        target = Path(os.readlink(node).removeprefix('\\\\?\\'))
        if links > MAX_LINKS or os.name == 'nt' and target.is_absolute() and not paths.windows_local_path(target):
            raise OSError
        if target.is_absolute():
            current = Path(target.anchor)
            yield current, current.lstat()
            todo.extend(reversed(target.parts[1:]))
        else:
            todo.extend(reversed(target.parts))


def _shared_posix(info: os.stat_result) -> bool:
    if info.st_uid not in (0, os.geteuid()):
        return True
    if stat.S_ISLNK(info.st_mode):
        return False  # The mode of a link means nothing, its folder decides.
    if stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX:
        return False  # As in /tmp, only the owner can move or delete an entry.
    groups = (0, _MACOS_ADMIN_GROUP) if sys.platform == 'darwin' else (0,)
    return bool(info.st_mode & 0o002 or info.st_mode & 0o020 and info.st_gid not in groups)


def _rights(text: str) -> int:
    if re.fullmatch('0x[0-9a-fA-F]{1,8}', text):
        return int(text, 16)
    result = 0
    for index in range(0, len(text), 2):
        result |= _WINDOWS_RIGHTS.get(text[index:index + 2], 0xFFFFFFFF)
    return result


def shared_by_descriptor(text: str | None, user: str, rights: int) -> bool:
    """True unless a Windows owner and access list keep these rights from other accounts."""
    match = re.fullmatch(r'O:([A-Z]{2}|S-[0-9-]+)D:(?:P|AR|AI)*((?:\([^()]*\))*)', text or '')
    if not match or match[1] not in _WINDOWS_TRUSTED | {user}:
        return True
    for entry in re.findall(r'\(([^()]*)\)', match[2]):
        fields = entry.split(';')
        if len(fields) < 6:
            return True
        kind, flags, granted, account = fields[0], fields[1], fields[2], fields[5]
        inherit_only = 'IO' in [flags[index:index + 2] for index in range(0, len(flags), 2)]
        if kind in ('D', 'OD', 'XD') or inherit_only or account in _WINDOWS_TRUSTED | {user}:
            continue
        if _rights(granted) & rights:
            return True
    return False


class _WindowsAccess:
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        from .events_live_windows import current_user_sid

        self.c, self.w = c, w
        self.kernel = c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
        self.security = c.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True)
        self.kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        self.kernel.CreateFileW.restype = w.HANDLE
        self.user = current_user_sid(self.kernel, self.security)

    def descriptor(self, path: Path) -> str | None:
        """Read the owner and the access list of the entry itself, never of a link's target."""
        c, w = self.c, self.w
        # READ_CONTROL | FILE_READ_ATTRIBUTES, share all, OPEN_EXISTING,
        # BACKUP_SEMANTICS (folders) | OPEN_REPARSE_POINT.
        handle = w.HANDLE(self.kernel.CreateFileW(str(path), 0x20080, 7, None, 3, 0x02200000, None))
        if not handle.value or handle.value == w.HANDLE(-1).value:
            raise OSError
        try:
            raw, size, text = c.create_string_buffer(65536), w.DWORD(), w.LPWSTR()
            if not self.security.GetKernelObjectSecurity(handle, 5, raw, len(raw), c.byref(size)):
                raise OSError
            if not self.security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                    raw, 1, 5, c.byref(text), None):
                raise OSError
            try:
                return text.value
            finally:
                self.kernel.LocalFree(text)
        finally:
            self.kernel.CloseHandle(handle)


def others_can_replace(program: Path) -> bool:
    """Check an absolute path. OSError means that a step could not be read."""
    steps = list(_steps(program))
    if os.name != 'nt':
        return any(_shared_posix(info) for _, info in steps)
    access = _WindowsAccess()
    # A folder that holds the program or a link to it must not take new files
    # from others: Windows loads libraries from the folder of the program.
    holders = {node.parent for node, info in steps if _is_link(info) or not stat.S_ISDIR(info.st_mode)}
    for node, info in steps:
        rights = (_WRITE_FILE if _is_link(info) or not stat.S_ISDIR(info.st_mode)
                  else _USE_FOLDER if node in holders else _REPLACE_CHILD)
        if shared_by_descriptor(access.descriptor(node), access.user, rights):
            return True
    return False
