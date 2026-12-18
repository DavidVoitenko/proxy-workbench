"""Public Windows RAS calls. No dial parameters, credential or profile writers."""
from __future__ import annotations

import ctypes as c
from dataclasses import dataclass
import hashlib
from pathlib import PureWindowsPath
from uuid import UUID

from .vpn_exits import VpnError
from .vpn_windows_connections import _Connection, _Status, _CONNECTED, _DWORD, _GUID, _SYSTEM32

_PTR = c.c_void_p
_STR = c.c_wchar_p
_USER = 0  # REN_User in RASENTRYNAMEW.dwFlags. RASCONNW has different flags.
_VPN = 2  # RASET_Vpn


class _EntryName(c.Structure):
    _layout_ = 'ms'
    _pack_ = 4
    _fields_ = [('size', _DWORD), ('name', c.c_wchar * 257), ('flags', _DWORD),
                ('book', c.c_wchar * 261)]


class _Entry(c.Structure):
    """RASENTRYW through Windows 7. Unused variable strings stay opaque."""
    _layout_ = 'ms'
    _pack_ = 4
    _fields_ = [
        ('size', _DWORD), ('options_and_country', _DWORD * 3),
        ('numbers', c.c_uint16 * (11 + 129)), ('addresses_and_framing', _DWORD * 9),
        ('scripts', c.c_uint16 * (260 * 3)), ('device', c.c_uint16 * (17 + 129)),
        ('x25', c.c_uint16 * (33 + 201 * 3)), ('link_options', _DWORD * 10),
        ('kind', _DWORD), ('auth_options', _DWORD * 2), ('guid', _GUID),
        ('custom_dial', c.c_uint16 * 260), ('vpn_options', _DWORD * 3),
        ('dns_suffix', c.c_uint16 * 256), ('tcp', _DWORD),
        ('prerequisite', c.c_uint16 * (260 + 257)), ('redial', _DWORD * 2),
        ('ipv6_and_metrics', _DWORD * 16),
    ]


class _Dialog(c.Structure):
    _layout_ = 'ms'
    _pack_ = 4
    _fields_ = [('size', _DWORD), ('owner', _PTR), ('flags', _DWORD),
                ('x', c.c_int32), ('y', c.c_int32), ('subentry', _DWORD),
                ('error', _DWORD), ('reserved', c.c_size_t * 2)]


@dataclass(frozen=True, repr=False)
class Profile:
    uuid: str
    book: str
    name: str
    revision: bytes


@dataclass(frozen=True, repr=False)
class Connection:
    uuid: str
    book: str
    name: str
    handle: int
    login: bytes
    correlation: bytes
    flags: int
    state: str


def _rows(call, struct, *args):
    rows = (struct * 512)()
    rows[0].size = c.sizeof(struct)
    size, count = _DWORD(c.sizeof(rows)), _DWORD()
    if (call(*args, rows, c.byref(size), c.byref(count))
            or count.value > len(rows) or not count.value * c.sizeof(struct) <= size.value <= c.sizeof(rows)):
        raise VpnError('win_unavailable')
    return rows[:count.value]


class Windows:
    def __init__(self):
        def bind(library, name, result, *args):
            fn = getattr(library, name)
            fn.restype, fn.argtypes = result, args
            setattr(self, name, fn)

        def system(name):
            return c.WinDLL(name + '.dll', winmode=_SYSTEM32, use_last_error=True)

        kernel, security, ras = system('kernel32'), system('advapi32'), system('rasapi32')
        bind(kernel, 'CloseHandle', c.c_int, _PTR)
        bind(kernel, 'CreateEventW', _PTR, _PTR, c.c_int, c.c_int, _STR)
        bind(kernel, 'OpenEventW', _PTR, _DWORD, c.c_int, _STR)
        bind(kernel, 'SetEvent', c.c_int, _PTR)
        bind(kernel, 'WaitForSingleObject', _DWORD, _PTR, _DWORD)
        bind(security, 'OpenProcessToken', c.c_int, _PTR, _DWORD, _PTR)
        bind(security, 'GetTokenInformation', c.c_int, _PTR, _DWORD, _PTR, _DWORD, _PTR)
        bind(ras, 'RasEnumEntriesW', _DWORD, _STR, _STR, _PTR, _PTR, _PTR)
        bind(ras, 'RasGetEntryPropertiesW', _DWORD, _STR, _STR, _PTR, _PTR, _PTR, _PTR)
        bind(ras, 'RasEnumConnectionsW', _DWORD, _PTR, _PTR, _PTR)
        bind(ras, 'RasGetConnectStatusW', _DWORD, _PTR, _PTR)
        bind(ras, 'RasConnectionNotificationW', _DWORD, _PTR, _PTR, _DWORD)
        bind(ras, 'RasHangUpW', _DWORD, _PTR)
        bind(system('rasdlg'), 'RasDialDlgW', c.c_int, _STR, _STR, _STR, _PTR)
        self.login = self._login()

    def _login(self):
        token = _PTR()
        if not self.OpenProcessToken(-1, 8, c.byref(token)):  # Current process, TOKEN_QUERY.
            raise VpnError('ordinary_user_required')

        def info(kind, value):
            size = _DWORD()
            if (not self.GetTokenInformation(token, kind, c.byref(value), c.sizeof(value), c.byref(size))
                    or size.value != c.sizeof(value)):
                raise VpnError('ordinary_user_required')
            return value

        try:
            # TokenElevation, TokenSessionId and TOKEN_STATISTICS.AuthenticationId.
            if info(20, _DWORD()).value or not info(12, _DWORD()).value:
                raise VpnError('ordinary_user_required')
            login = bytes(info(10, (_DWORD * 14)()))[8:16]
            if not any(login):
                raise VpnError('ordinary_user_required')
            return login
        finally:
            self.CloseHandle(token)

    def profiles(self):
        result = {}
        for row in _rows(self.RasEnumEntriesW, _EntryName, None, None):
            if row.flags != _USER:
                continue
            path = PureWindowsPath(row.book)
            if (not row.name or not path.is_absolute() or len(path.drive) != 2 or '..' in path.parts
                    or path.suffix.casefold() != '.pbk'):
                raise VpnError('win_profile')
            data = c.create_string_buffer(65536)  # Includes space for alternate numbers.
            entry = _Entry.from_buffer(data)
            entry.size = c.sizeof(_Entry)
            size = _DWORD(c.sizeof(data))
            if (self.RasGetEntryPropertiesW(row.book, row.name, data, c.byref(size), None, None)
                    or not c.sizeof(_Entry) <= size.value <= c.sizeof(data)):
                raise VpnError('win_unavailable')
            if entry.kind != _VPN or entry.custom_dial[0]:
                continue
            uuid = str(UUID(bytes_le=bytes(entry.guid)))
            if not any(entry.guid) or uuid in result:
                raise VpnError('win_profile')
            result[uuid] = Profile(uuid, row.book, row.name, hashlib.sha256(data[:size.value]).digest())
        return result

    def status(self, handle):
        status = _Status()
        status.size = c.sizeof(_Status)
        code = self.RasGetConnectStatusW(handle, c.byref(status))
        if code == 6:  # ERROR_INVALID_HANDLE after RasHangUp.
            return 'ended'
        if code or status.error or status.state != _CONNECTED:
            return 'unknown'
        return 'activated'

    def connections(self):
        result = []
        for row in _rows(self.RasEnumConnectionsW, _Connection):
            if not row.device_type or not row.handle:
                raise VpnError('win_identity')
            if row.device_type.casefold() != 'vpn':
                continue
            result.append(Connection(str(UUID(bytes_le=bytes(row.guid))), row.phonebook, row.entry,
                                     row.handle, bytes(row.luid), bytes(row.correlation), row.flags,
                                     self.status(row.handle)))
        return result

    def create(self, stack, name=None):
        c.set_last_error(0)
        handle = self.CreateEventW(None, True, False, name)
        if not handle:
            raise VpnError('win_channel')
        stack.callback(self.CloseHandle, handle)
        if c.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            raise VpnError('busy')
        return handle

    def lookup(self, stack, name):
        handle = self.OpenEventW(0x100002, False, name)  # SYNCHRONIZE | EVENT_MODIFY_STATE
        if handle:
            stack.callback(self.CloseHandle, handle)
        elif c.get_last_error() != 2:  # ERROR_FILE_NOT_FOUND
            raise VpnError('win_channel')
        return handle

    def watch(self, stack, flags, handle=-1):
        event = self.create(stack)
        if self.RasConnectionNotificationW(handle, event, flags):
            raise VpnError('win_identity')
        return event

    def wait(self, event, ms=0):
        result = self.WaitForSingleObject(event, ms)
        if result not in (0, 258):  # WAIT_OBJECT_0 / WAIT_TIMEOUT
            raise VpnError('win_channel')
        return result == 0

    def signal(self, event):
        if not self.SetEvent(event):
            raise VpnError('win_channel')

    def dial(self, profile):
        dialog = _Dialog()
        dialog.size = c.sizeof(_Dialog)
        if not self.RasDialDlgW(profile.book, profile.name, None, c.byref(dialog)) or dialog.error:
            raise VpnError('win_activation')

    def hang_up(self, handle):
        if self.RasHangUpW(handle):
            raise VpnError('win_stop')
