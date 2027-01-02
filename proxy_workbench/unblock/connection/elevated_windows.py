"""The Windows calls of the whole-computer mode, for the application and for the administrator's process.

A named pipe joins the two. Its descriptor admits one user, the administrators and the system, the
kernel tells each side the process at the other end, and the administrator's side opens it without the
right to be impersonated. The core lives in a job that dies with its process, and the kill switch is a
dynamic session of the filtering platform, which the kernel removes together with the process.

Standard library only, see `elevated_host`.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes as c
from ctypes import wintypes as w
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import threading
import time

from proxy_workbench.network.dns import guard
from ..nodes import profile
from .elevated_host import FOLDER, MAX_REQUEST, Channel, recover_parts
from ..nodes.model import UnblockError


_SYSTEM32 = 0x800
_BAD = c.c_void_p(-1).value
_ONLY_ADMINISTRATORS = 'O:BAG:BAD:P(A;OICI;FA;;;BA)(A;OICI;FA;;;SY)'
_PPP, _VIRTUAL = 23, (23, 53, 131)       # PPP, a virtual adapter and a tunnel in the numbers of IANA.
#: Windows resolves `..` in the name of a pipe, which would lead to any file or device.
_ENDPOINT = re.compile(r'\\\\\.\\pipe\\proxy-workbench-[0-9a-f]{16,64}')


class _Security(c.Structure):
    _fields_ = [('size', w.DWORD), ('descriptor', c.c_void_p), ('inherit', w.BOOL)]


class _Execute(c.Structure):
    _fields_ = [('cbSize', w.DWORD), ('fMask', w.ULONG), ('hwnd', w.HWND), ('lpVerb', w.LPCWSTR),
                ('lpFile', w.LPCWSTR), ('lpParameters', w.LPCWSTR), ('lpDirectory', w.LPCWSTR), ('nShow', c.c_int),
                ('hInstApp', w.HINSTANCE), ('lpIDList', w.LPVOID), ('lpClass', w.LPCWSTR), ('hkeyClass', w.HKEY),
                ('dwHotKey', w.DWORD), ('hIcon', w.HANDLE), ('hProcess', w.HANDLE)]


class _Entry(c.Structure):
    """PROCESSENTRY32W"""
    _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('pid', w.DWORD), ('heap', c.c_size_t), ('module', w.DWORD),
                ('threads', w.DWORD), ('parent', w.DWORD), ('priority', w.LONG), ('flags', w.DWORD),
                ('name', w.WCHAR * 260)]


class _Limits(c.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION for 64 bits."""
    _fields_ = [('times', c.c_int64 * 2), ('flags', w.DWORD), ('working_set', c.c_size_t * 2), ('active', w.DWORD),
                ('affinity', c.c_size_t), ('priority', w.DWORD), ('scheduling', w.DWORD), ('io', c.c_uint64 * 6),
                ('memory', c.c_size_t * 4)]


class _GUID(c.Structure):
    _fields_ = [('raw', c.c_ubyte * 16)]


def _guid(text):
    first, second, third, *rest = text.split('-')
    return _GUID((c.c_ubyte * 16)(*struct.pack('<IHH', int(first, 16), int(second, 16), int(third, 16)),
                                  *bytes.fromhex(''.join(rest))))


_HANDLES = {
    'kernel32': (
        ('CreateNamedPipeW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, c.c_void_p),
        ('CreateFileW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE),
        ('DisconnectNamedPipe', w.BOOL, w.HANDLE), ('CancelIoEx', w.BOOL, w.HANDLE, c.c_void_p),
        ('SetNamedPipeHandleState', w.BOOL, w.HANDLE, c.c_void_p, c.c_void_p, c.c_void_p),
        ('GetNamedPipeClientProcessId', w.BOOL, w.HANDLE, c.c_void_p),
        ('IsWow64Process2', w.BOOL, w.HANDLE, c.c_void_p, c.c_void_p),
        ('CreateDirectoryW', w.BOOL, w.LPCWSTR, c.c_void_p), ('CloseHandle', w.BOOL, w.HANDLE),
        ('OpenProcess', w.HANDLE, w.DWORD, w.BOOL, w.DWORD), ('GetProcessId', w.DWORD, w.HANDLE),
        ('WaitForSingleObject', w.DWORD, w.HANDLE, w.DWORD), ('GetExitCodeProcess', w.BOOL, w.HANDLE, c.c_void_p),
        ('QueryFullProcessImageNameW', w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, c.c_void_p),
        ('GetProcessTimes', w.BOOL, w.HANDLE, c.c_void_p, c.c_void_p, c.c_void_p, c.c_void_p),
        ('CreateToolhelp32Snapshot', w.HANDLE, w.DWORD, w.DWORD), ('Process32FirstW', w.BOOL, w.HANDLE, c.c_void_p),
        ('Process32NextW', w.BOOL, w.HANDLE, c.c_void_p), ('CreateJobObjectW', w.HANDLE, c.c_void_p, w.LPCWSTR),
        ('SetInformationJobObject', w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD),
        ('AssignProcessToJobObject', w.BOOL, w.HANDLE, w.HANDLE), ('LocalFree', c.c_void_p, c.c_void_p),
        ('GetSystemDirectoryW', w.UINT, w.LPWSTR, w.UINT)),
    'advapi32': (
        ('ConvertStringSecurityDescriptorToSecurityDescriptorW', w.BOOL, w.LPCWSTR, w.DWORD, c.c_void_p, c.c_void_p),
        ('ConvertSecurityDescriptorToStringSecurityDescriptorW', w.BOOL, c.c_void_p, w.DWORD, w.DWORD, c.c_void_p,
         c.c_void_p),
        ('GetFileSecurityW', w.BOOL, w.LPCWSTR, w.DWORD, c.c_void_p, w.DWORD, c.c_void_p),
        ('OpenProcessToken', w.BOOL, w.HANDLE, w.DWORD, c.c_void_p),
        ('GetTokenInformation', w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.c_void_p),
        ('GetSecurityInfo', w.DWORD, w.HANDLE, c.c_int, w.DWORD, c.c_void_p, c.c_void_p, c.c_void_p, c.c_void_p,
         c.c_void_p),
        ('ConvertSidToStringSidW', w.BOOL, c.c_void_p, c.c_void_p)),
    'shell32': (('ShellExecuteExW', w.BOOL, c.c_void_p),
                ('SHGetKnownFolderPath', c.c_long, c.c_void_p, w.DWORD, w.HANDLE, c.c_void_p)),
    'ole32': (('CoInitializeEx', c.c_long, c.c_void_p, w.DWORD), ('CoUninitialize', None),
              ('CoTaskMemFree', None, c.c_void_p),
              ('CoCreateInstance', c.c_long, c.c_void_p, c.c_void_p, w.DWORD, c.c_void_p, c.c_void_p)),
    'iphlpapi': (('GetExtendedTcpTable', w.DWORD, c.c_void_p, c.c_void_p, w.BOOL, w.ULONG, c.c_int, w.ULONG),
                 ('GetBestInterfaceEx', w.DWORD, c.c_void_p, c.c_void_p), ('GetIfEntry', w.DWORD, c.c_void_p),
                 ('GetIpForwardTable2', w.DWORD, w.USHORT, c.c_void_p), ('FreeMibTable', None, c.c_void_p),
                 ('ConvertInterfaceAliasToLuid', w.DWORD, w.LPCWSTR, c.c_void_p)),
    'fwpuclnt': (('FwpmEngineOpen0', w.DWORD, w.LPCWSTR, w.UINT, c.c_void_p, c.c_void_p, c.c_void_p),
                 ('FwpmEngineClose0', w.DWORD, w.HANDLE), ('FwpmTransactionBegin0', w.DWORD, w.HANDLE, w.DWORD),
                 ('FwpmTransactionCommit0', w.DWORD, w.HANDLE), ('FwpmTransactionAbort0', w.DWORD, w.HANDLE),
                 ('FwpmSubLayerAdd0', w.DWORD, w.HANDLE, c.c_void_p, c.c_void_p),
                 ('FwpmFilterAdd0', w.DWORD, w.HANDLE, c.c_void_p, c.c_void_p, c.c_void_p),
                 ('FwpmGetAppIdFromFileName0', w.DWORD, w.LPCWSTR, c.c_void_p), ('FwpmFreeMemory0', None, c.c_void_p)),
}
_loaded = {}


def _dll(name):
    """A system library from System32 only, with the types of its calls."""
    if name not in _loaded:
        library = c.WinDLL(name + '.dll', use_last_error=True, winmode=_SYSTEM32)
        for function, result, *arguments in _HANDLES[name]:
            found = getattr(library, function)
            found.restype, found.argtypes = result, arguments
        _loaded[name] = library
    return _loaded[name]


def _check(done):
    if not done:
        raise c.WinError(c.get_last_error())
    return done


def _security(text):
    """SECURITY_ATTRIBUTES for a descriptor in text. The system frees the memory with the process."""
    descriptor = c.c_void_p()
    _check(_dll('advapi32').ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, c.byref(descriptor), None))
    return _Security(c.sizeof(_Security), descriptor, False)


def _token(process, kind, size=1024):
    kernel, security = _dll('kernel32'), _dll('advapi32')
    token, used, data = w.HANDLE(), w.DWORD(), c.create_string_buffer(size)
    _check(security.OpenProcessToken(process, 8, c.byref(token)))
    try:
        _check(security.GetTokenInformation(token, kind, data, size, c.byref(used)))
        return data
    finally:
        kernel.CloseHandle(token)


def _sid(pointer):
    """A SID in text."""
    text = w.LPWSTR()
    _check(_dll('advapi32').ConvertSidToStringSidW(pointer, c.byref(text)))
    try:
        return text.value
    finally:
        _dll('kernel32').LocalFree(text)


def user():
    """The user of this process."""
    return _sid(c.c_void_p.from_buffer(_token(w.HANDLE(-1), 1)))


def _owner(handle):
    """The user who has made a pipe. A program can name only itself there, unless it is an administrator."""
    owner, descriptor = c.c_void_p(), c.c_void_p()
    if error := _dll('advapi32').GetSecurityInfo(handle, 6, 1, c.byref(owner), None, None, None, c.byref(descriptor)):
        raise c.WinError(error)
    try:
        return _sid(owner)
    finally:
        _dll('kernel32').LocalFree(descriptor)


def administrator():
    """Whether this process already has the rights, not only a right to ask for them."""
    with suppress(OSError):
        return bool(struct.unpack_from('=I', _token(w.HANDLE(-1), 20, 4))[0])
    return False


def _pipe(handle, limit, server=False):
    from multiprocessing.connection import PipeConnection
    kernel = _dll('kernel32')

    def abort():
        # Waiting calls of other threads end with an error, and the other side sees the end.
        kernel.DisconnectNamedPipe(handle) if server else kernel.CancelIoEx(handle, None)

    return Channel(PipeConnection(handle), limit, abort)


# -- the side of the application -------------------------------------------

class Listener:
    """A pipe for one client: this user or an administrator of this computer, never the network."""

    def __init__(self, name, access=None):
        self.endpoint = rf'\\.\pipe\{name}'
        # The owner is written down, or the pipe of a program with administrator's rights would belong to them all.
        security = _security(access or 'O:{0}D:P(A;;GA;;;{0})(A;;GRGW;;;BA)(A;;GRGW;;;SY)'.format(user()))
        # Both ways, overlapped, the first of its name; messages, no remote clients; one instance.
        self._handle = _dll('kernel32').CreateNamedPipeW(self.endpoint, 0x40080003, 0xE, 1, 65536, 65536, 0,
                                                         c.byref(security))
        if self._handle in (None, _BAD):
            raise c.WinError(c.get_last_error())
        self._waiting = None

    def accept(self, seconds):
        """The process id of a client, or None. The caller decides whether it is the right one."""
        import _winapi
        if self._waiting is None:
            self._waiting = _winapi.ConnectNamedPipe(self._handle, overlapped=True)
        if _winapi.WaitForMultipleObjects([self._waiting.event], False, int(seconds * 1000)) != 0:
            return None
        self._waiting.GetOverlappedResult(True)
        pid = w.DWORD()
        _check(_dll('kernel32').GetNamedPipeClientProcessId(self._handle, c.byref(pid)))
        return pid.value

    def channel(self, limit):
        handle, self._handle = self._handle, None
        return _pipe(handle, limit, server=True)

    def close(self):
        handle, self._handle = self._handle, None
        if handle is not None:
            if self._waiting is not None:
                self._waiting.cancel()
            _dll('kernel32').CloseHandle(handle)


class Elevation:
    """The question of the system in a thread of its own, because it does not return before the answer."""

    def __init__(self, command, administrator=False):
        self.failed, self.passed, self._process, self._answered = None, False, None, threading.Event()
        self.detail = None
        self._command, self._verb = command, 'open' if administrator else 'runas'
        threading.Thread(target=self._ask, name='unblock-uac', daemon=True).start()

    def _ask(self):
        ole = _dll('ole32')
        started = ole.CoInitializeEx(None, 6) in (0, 1)     # APARTMENTTHREADED | DISABLE_OLE1DDE
        try:
            request = _Execute(cbSize=c.sizeof(_Execute), fMask=0x140, lpVerb=self._verb, lpFile=self._command[0],
                               lpParameters=subprocess.list2cmdline(self._command[1:]), nShow=0,
                               lpDirectory=str(system()))
            if not _dll('shell32').ShellExecuteExW(c.byref(request)):
                error = c.get_last_error()
                self.failed, self.detail = 'device_refused' if error == 1223 else 'device_unavailable', f'error {error}'
            elif not request.hProcess:
                self.failed = 'device_unavailable'
            else:
                self._process, self.passed = request.hProcess, True
        except (OSError, ValueError):
            self.failed = 'device_unavailable'
        finally:
            self._answered.set()
            if started:
                ole.CoUninitialize()

    def poll(self):
        """An error code when nothing will come any more."""
        if self._process is not None and _dll('kernel32').WaitForSingleObject(self._process, 0) == 0:
            code = w.DWORD()
            _dll('kernel32').GetExitCodeProcess(self._process, c.byref(code))
            self.detail = f'exit {code.value}'
            return 'device_failed'
        return self.failed

    def owns(self, pid):
        """Whether a process is the started one or its child: a packaged program starts itself once more."""
        self._answered.wait(20)         # The new process can be faster than the call that has started it.
        if self._process is None:
            return False
        started, parents = _dll('kernel32').GetProcessId(self._process), _parents()
        for _ in range(4):
            if pid == started:
                return True
            pid = parents.get(pid)
        return False

    def cancel(self):
        """The question itself stays until it is answered. What starts after that finds nobody and leaves."""

    def finish(self):
        process, self._process = self._process, None
        if process is not None:
            _dll('kernel32').WaitForSingleObject(process, 5000)
            _dll('kernel32').CloseHandle(process)


def _parents():
    kernel, entry, found = _dll('kernel32'), _Entry(size=c.sizeof(_Entry)), {}
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot in (None, _BAD):
        return found
    try:
        more = kernel.Process32FirstW(snapshot, c.byref(entry))
        while more:
            found[entry.pid] = entry.parent
            more = kernel.Process32NextW(snapshot, c.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return found


def system():
    """The Windows folder, asked from the system and not from a variable."""
    text = c.create_unicode_buffer(32768)
    size = _dll('kernel32').GetSystemDirectoryW(text, len(text))
    if not 0 < size < len(text):
        raise OSError('system directory')
    return Path(text.value).parent


def _environment():
    """Variables from the system itself. Those of the person could lead Windows to libraries of somebody else."""
    windows = system()
    return dict(SystemRoot=str(windows), windir=str(windows), SystemDrive=windows.drive,
                PATH=str(windows / 'System32'))


def _card(index):
    """The kind of an adapter and its description."""
    row = c.create_string_buffer(860)           # MIB_IFROW
    struct.pack_into('=I', row, 512, index)
    if _dll('iphlpapi').GetIfEntry(row):
        return 0, b''
    size = min(struct.unpack_from('=I', row, 600)[0], 256)
    return struct.unpack_from('=I', row, 516)[0], row.raw[604:604 + size]


def _default_links(family):
    """The numbers of the adapters with a default route, those behind the first one included."""
    api, table, size = _dll('iphlpapi'), c.c_void_p(), 104          # MIB_IPFORWARD_ROW2
    if error := api.GetIpForwardTable2(family, c.byref(table)):
        raise c.WinError(error)
    try:
        count = c.c_uint32.from_address(table.value).value
        rows = c.string_at(table.value + 8, size * count)
    finally:
        api.FreeMibTable(table)
    return {struct.unpack_from('=I', rows, place + 8)[0] for place in range(0, len(rows), size) if not rows[place + 40]}


def _line(index, links):
    """Whether PPP is the way to the internet itself, as in `elevated._line`."""
    kinds = {link: _card(link)[0] for link in links if link != index}
    return not [kind for kind in kinds.values() if kind == _PPP or kind not in _VIRTUAL]


def tunnel_name():
    """Only fixed family names from the adapter on the best route."""
    seen = False
    api = _dll('iphlpapi')
    for family, address in ((socket.AF_INET, '8.8.8.8'), (socket.AF_INET6, '2001:4860:4860::8888')):
        raw = ipaddress.ip_address(address).packed
        target = (struct.pack('=HH', family, 0) + (raw + bytes(8) if family == socket.AF_INET
                                                   else bytes(4) + raw + bytes(4)))
        index = w.DWORD()
        if api.GetBestInterfaceEx(c.create_string_buffer(target, len(target)), c.byref(index)):
            continue
        kind, name = _card(index.value)
        seen = seen or bool(kind)
        if b'wireguard' in name.lower():
            return 'WireGuard'
        if (kind in _VIRTUAL or name.lower().startswith((b'tap-', b'wintun'))) and not (
                kind == _PPP and _line(index.value, _default_links(family))):
            return 'VPN'
    return None if seen else ''


def tunnelled():
    return bool(tunnel_name())


def metered():
    """Whether the owner pays for the traffic by volume. None when Windows does not say."""
    ole, manager, cost = _dll('ole32'), c.c_void_p(), w.DWORD()
    started = ole.CoInitializeEx(None, 6)
    try:
        if ole.CoCreateInstance(c.byref(_guid('DCB00C01-570F-4A9B-8D69-199FDBA5723B')), None, 0x17,
                                c.byref(_guid('DCB00008-570F-4A9B-8D69-199FDBA5723B')), c.byref(manager)):
            return None
        table = c.cast(manager, c.POINTER(c.POINTER(c.c_void_p))).contents
        asked = c.WINFUNCTYPE(c.c_long, c.c_void_p, c.c_void_p, c.c_void_p)(table[3])(manager, c.byref(cost), None)
        c.WINFUNCTYPE(w.ULONG, c.c_void_p)(table[2])(manager)
        return None if asked or not cost.value else bool(cost.value & 0x40006)   # FIXED, VARIABLE or ROAMING
    finally:
        if started in (0, 1):
            ole.CoUninitialize()


# -- the side of the administrator -----------------------------------------

class _Blob(c.Structure):
    _fields_ = [('size', w.UINT), ('data', c.c_void_p)]


class _Value(c.Structure):
    """FWP_VALUE0 and FWP_CONDITION_VALUE0: a type and one machine word."""
    _fields_ = [('type', c.c_int), ('word', c.c_uint64)]


class _Condition(c.Structure):
    _fields_ = [('field', _GUID), ('match', c.c_int), ('value', _Value)]


class _Filter(c.Structure):
    """FWPM_FILTER0"""
    _fields_ = [('key', _GUID), ('name', c.c_wchar_p), ('description', c.c_wchar_p), ('flags', w.UINT),
                ('provider', c.c_void_p), ('data', _Blob), ('layer', _GUID), ('sublayer', _GUID), ('weight', _Value),
                ('count', w.UINT), ('conditions', c.c_void_p), ('action', w.UINT), ('callout', _GUID),
                ('context', c.c_uint64 * 2), ('reserved', c.c_void_p), ('id', c.c_uint64), ('effective', _Value)]


class _Session(c.Structure):
    """FWPM_SESSION0"""
    _fields_ = [('key', _GUID), ('name', c.c_wchar_p), ('description', c.c_wchar_p), ('flags', w.UINT),
                ('wait', w.UINT), ('pid', w.DWORD), ('sid', c.c_void_p), ('user', c.c_wchar_p), ('kernel', w.BOOL)]


class _Sublayer(c.Structure):
    """FWPM_SUBLAYER0"""
    _fields_ = [('key', _GUID), ('name', c.c_wchar_p), ('description', c.c_wchar_p), ('flags', w.UINT),
                ('provider', c.c_void_p), ('data', _Blob), ('weight', c.c_uint16)]


_LAYERS = {4: _guid('c38d57d1-05a7-4c33-904f-7fbceee60e82'), 6: _guid('4a72393b-319f-44bc-84c3-ba54dcb3b6b4')}
_APP, _FLAGS, _LINK, _REMOTE, _PORT, _PROTOCOL, _ICMP = map(_guid, (
    'd78e1e87-8644-4ea5-9437-d809ecefc971', '632ce23b-5167-435c-86d7-e903684aa80c',
    '4cd62a49-59c3-4969-b7f3-bda5d32890a4', 'b235ae9a-1d64-49b8-a44c-5ff3d9095045',
    'c35a604d-d22b-4e1a-91b4-68f674ee674b', '3971ef2b-623e-4f9a-8cb1-6e79b806b9a7',
    '0c1ba1af-5765-453f-af22-a8f791ac775b'))
_SUBLAYER = _guid('9fe5f78b-891c-4384-ad56-8ae654465d71')
_REPLACEMENT = _guid('feaaffb3-c272-40e1-a138-cc4a1f2de6fc')
_BLOCK, _PERMIT = 0x1001, 0x1002


class Wall:
    """Filters where a program opens a connection. The kernel removes them with this process, however it ends."""

    def __init__(self, core):
        self._core, self._engine, self._now, self._keep, self._link = str(core), None, None, [], None
        self._layer = _SUBLAYER
        self.dns_guard = False

    def _call(self, name, *arguments):
        if error := getattr(_dll('fwpuclnt'), name)(*arguments):
            raise UnblockError('kill_switch_unavailable', f'{name} {error:#x}')

    def _condition(self, field, match, kind, word):
        return _Condition(field, match, _Value(kind, word))

    def _pointer(self, value):
        self._keep.append(value)                # The engine copies it, but only inside the call.
        return c.addressof(value)

    def _network(self, text):
        network = ipaddress.ip_network(text)
        if network.version == 4:
            raw = (c.c_uint32 * 2)(int(network.network_address), int(network.netmask))
            return self._condition(_REMOTE, 0, 0x100, self._pointer(raw))
        raw = (c.c_ubyte * 17)(*network.network_address.packed, network.prefixlen)
        return self._condition(_REMOTE, 0, 0x101, self._pointer(raw))

    def _add(self, action, weight, family, *conditions):
        rows = (_Condition * max(1, len(conditions)))(*conditions)
        row = _Filter(name='Proxy Workbench kill switch', layer=_LAYERS[family], sublayer=self._layer,
                      weight=_Value(1, weight), count=len(conditions), conditions=c.addressof(rows), action=action)
        self._call('FwpmFilterAdd0', self._engine, c.byref(row), None, None)

    def build(self, outside, lan, _folder, everything=True):
        wanted = tuple(outside), lan, everything, self.dns_guard
        if wanted == self._now:
            return
        # A dynamic session owns its filters. Commit the new ones before releasing a guarded session.
        if not self._now or not self._now[-1]:
            self.clear()
        previous, layer_before = self._engine, self._layer
        engine, session = w.HANDLE(), _Session(name='Proxy Workbench', flags=1, wait=5000)      # Dynamic.
        self._call('FwpmEngineOpen0', None, 0xFFFFFFFF, None, c.byref(session), c.byref(engine))
        self._layer = _REPLACEMENT if previous is not None and layer_before is _SUBLAYER else _SUBLAYER
        self._engine, app = engine, c.c_void_p()
        try:
            self._call('FwpmGetAppIdFromFileName0', self._core, c.byref(app))
            self._call('FwpmTransactionBegin0', engine, 0)
            layer = _Sublayer(key=self._layer, name='Proxy Workbench kill switch', weight=0xFFF0)
            self._call('FwpmSubLayerAdd0', engine, c.byref(layer), None)
            scope = [self._condition(_PORT, 0, 2, 53)] if not everything and not self.dns_guard else []
            for family in _LAYERS:
                if everything:
                    self._add(_BLOCK, 0, family)
                self._add(_PERMIT, 15, family, self._condition(_APP, 0, 12, app.value), *scope)
                self._add(_PERMIT, 14, family, self._condition(_FLAGS, 6, 3, 1), *scope)        # Loopback.
                for protocol in (6, 17):
                    for port in guard.PORTS if self.dns_guard else (53,):
                        self._add(_BLOCK, 9, family, self._condition(_PROTOCOL, 0, 1, protocol),
                                  self._condition(_PORT, 0, 2, port))
                    if self.dns_guard:
                        for ip in guard.BROWSER_IPS:
                            if (':' in ip) == (family == 6):
                                self._add(_BLOCK, 9, family, self._condition(_PROTOCOL, 0, 1, protocol),
                                          self._condition(_PORT, 0, 2, 443), self._network(ip))
                if not everything:
                    continue
                self._add(_PERMIT, 8, family, self._condition(_PROTOCOL, 0, 1, 17),
                          self._condition(_PORT, 0, 2, 67 if family == 4 else 547))
                near = [*outside, *(profile.PRIVATE_NETWORKS if lan else ())]
                for network in (item for item in near if (':' in item) == (family == 6)):
                    self._add(_PERMIT, 7, family, self._network(network))
            # Neighbour discovery. The type of ICMPv6 stands where the local port would, and one of the three is enough.
            if everything:
                self._add(_PERMIT, 8, 6, self._condition(_PROTOCOL, 0, 1, 58),
                          *(self._condition(_ICMP, 0, 2, kind) for kind in (133, 135, 136)))
            self._call('FwpmTransactionCommit0', engine)
        except BaseException:
            self._engine, self._layer = previous, layer_before
            _dll('fwpuclnt').FwpmEngineClose0(engine)
            raise
        finally:
            self._keep.clear()
            if app.value:
                _dll('fwpuclnt').FwpmFreeMemory0(c.byref(app))
        if previous is not None:
            _dll('fwpuclnt').FwpmEngineClose0(previous)
        self._now, self._link = wanted, None

    def opened(self):
        """Let traffic into the adapter of the core. A new core creates another one under the same name."""
        if self._engine is None:
            return
        luid, deadline = c.c_uint64(), time.monotonic() + 10
        while _dll('iphlpapi').ConvertInterfaceAliasToLuid(profile.DEVICE, c.byref(luid)):
            if time.monotonic() > deadline:
                raise UnblockError('tun_failed')
            time.sleep(.1)
        if luid.value != self._link:
            scope = [self._condition(_PORT, 0, 2, 53)] if not self._now[2] and not self._now[3] else []
            for family in _LAYERS:
                self._add(_PERMIT, 13, family, self._condition(_LINK, 0, 4, c.addressof(luid)), *scope)
            self._link = luid.value

    def open(self, _outside):
        # Cover the time before the core installs DNS hijacking, including on an adapter change.
        self.build((), False, None, everything=False)
        return True

    def drop(self):
        self.clear()

    def clear(self, _receipt=None):
        engine, self._engine, self._now, self._link = self._engine, None, None, None
        if engine is not None:
            _dll('fwpuclnt').FwpmEngineClose0(engine)


def program_files():
    """The folder of installed programs, where only administrators may create something."""
    text = w.LPWSTR()
    if _dll('shell32').SHGetKnownFolderPath(c.byref(_guid('905e63b6-c1bf-494e-b29c-65b732d3d21a')), 0, None, c.byref(text)):
        raise UnblockError('device_folder_unavailable')
    try:
        return Path(text.value)
    finally:
        _dll('ole32').CoTaskMemFree(text)


def closed_folder(path, access=_ONLY_ADMINISTRATORS):
    """Whether this folder is a real one with exactly these rights."""
    attributes = os.lstat(path).st_file_attributes
    return not attributes & 0x400 and _descriptor(path).replace('D:PAI', 'D:P') == access.replace('G:BA', '')


def _descriptor(path):
    security, data, used, text = _dll('advapi32'), c.create_string_buffer(65536), w.DWORD(), w.LPWSTR()
    _check(security.GetFileSecurityW(str(path), 5, data, len(data), c.byref(used)))     # Owner and access.
    _check(security.ConvertSecurityDescriptorToStringSecurityDescriptorW(data, 1, 5, c.byref(text), None))
    try:
        return text.value
    finally:
        _dll('kernel32').LocalFree(text)


def _native():
    """The processor of this computer, also under emulation."""
    process, native = w.USHORT(), w.USHORT()
    _check(_dll('kernel32').IsWow64Process2(w.HANDLE(-1), c.byref(process), c.byref(native)))
    return native.value


def _machine(path):
    """The processor that a program is made for, in the same numbers."""
    with path.open('rb') as stream:
        head = stream.read(4096)
    place, = struct.unpack_from('<I', head, 60)
    if head[place:place + 4] != b'PE\0\0':
        raise UnblockError('binary_mismatch')
    return struct.unpack_from('<H', head, place + 4)[0]


class Host:
    """The administrator's process on Windows. The counterpart of `elevated_host.Posix`."""

    def __init__(self):
        self.folder = self.wall = self._lock = self._job = self._child = None

    def prepare(self, _owner):
        if not administrator():
            raise UnblockError('administrator_required')
        os.chdir(system())
        fresh = _environment()
        os.environ.clear()
        os.environ.update(fresh)
        c.windll.kernel32.SetErrorMode(0x8003)      # No window about a crash: a dump would hold the keys.

    def connect(self, endpoint, owner):
        if not _ENDPOINT.fullmatch(endpoint):
            raise UnblockError('not_allowed')
        kernel = _dll('kernel32')
        # Overlapped, and the other side may only learn who we are, not act as we.
        handle = kernel.CreateFileW(endpoint, 0xC0000000, 0, None, 3, 0x40110000, None)
        if handle in (None, _BAD):
            raise c.WinError(c.get_last_error())
        # An ordinary user can type the password of another person here. That one may not look at the processes of
        # the first, but the pipe tells its owner to everybody who may open it.
        if _owner(handle) != owner:
            kernel.CloseHandle(handle)
            raise UnblockError('not_allowed')
        _check(kernel.SetNamedPipeHandleState(handle, c.byref(w.DWORD(2)), None, None))
        return _pipe(handle, MAX_REQUEST)

    def open(self, _channel):
        """A folder below Program Files, where only administrators may create one."""
        kernel, folder = _dll('kernel32'), program_files() / FOLDER
        if not kernel.CreateDirectoryW(str(folder), c.byref(_security(_ONLY_ADMINISTRATORS))):
            if c.get_last_error() != 183:           # ERROR_ALREADY_EXISTS
                raise UnblockError('device_folder_unavailable')
        if not closed_folder(folder):
            raise UnblockError('device_folder_unavailable')     # A link, or somebody else's folder.
        # The open file with no sharing is the only place. It goes with the process.
        self._lock = kernel.CreateFileW(str(folder / 'lock'), 0xC0000000, 0, None, 4, 0x04000000, None)
        if self._lock in (None, _BAD):
            self._lock = None
            raise UnblockError('device_busy')
        self.folder, self.wall = folder, Wall(folder / 'core.exe')
        recover_parts(folder)                       # Nobody does it right after a kill here, only the next start.
        for item in folder.iterdir():
            if item.name != 'lock':
                shutil.rmtree(item, ignore_errors=True) if item.is_dir() else item.unlink()
        self._job = _check(kernel.CreateJobObjectW(None, None))

    def store(self, _size):
        return (self.folder / 'core.exe').open('xb')

    def stored(self):
        """The folder admits administrators only, so the finished file needs nothing but its job.

        The job dies with this process and has one process at a time. A core for another processor than this one
        has two: Wintun installs its driver with a program of the system that this processor runs itself.
        """
        limits = _Limits(flags=0x2008, active=1 if _machine(self.folder / 'core.exe') == _native() else 2)
        _check(_dll('kernel32').SetInformationJobObject(self._job, 9, c.byref(limits), c.sizeof(limits)))

    @staticmethod
    def control(_folder):
        with socket.socket() as probe:
            probe.bind((profile.LOOPBACK, 0))
            place = f'{profile.LOOPBACK}:{probe.getsockname()[1]}'
        return {'external-controller': place, 'external-controller-cors': {      # The core would admit every site.
            'allow-origins': ['http://' + place], 'allow-private-network': False}}

    @staticmethod
    def owns(pid, control):
        """Whether this very process listens at the port. Anybody else would receive the configuration."""
        wanted = int(control['external-controller'].partition(':')[2])
        data, size = c.create_string_buffer(1 << 20), w.DWORD(1 << 20)
        if _dll('iphlpapi').GetExtendedTcpTable(data, c.byref(size), False, socket.AF_INET, 3, 0):  # Listeners.
            return False
        count, = struct.unpack_from('=I', data)
        found = [owner for _, address, port, _, _, owner in struct.iter_unpack(
            '=I4s4sI4sI', data.raw[4:4 + 24 * min(count, 65536)])
            if int.from_bytes(port[:2], 'big') == wanted and address == bytes((127, 0, 0, 1))]
        return found == [pid]

    def spawn(self, folder, payload):
        kernel = _dll('kernel32')
        env = dict(_environment(), **dict.fromkeys(('HOME', 'USERPROFILE', 'TEMP', 'TMP'), str(folder)))
        child = subprocess.Popen([str(self.folder / 'core.exe'), '-d', str(folder), '-f', '-'], cwd=folder, env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            # Without its configuration the core does nothing and ends, so nothing runs outside the job.
            _check(kernel.AssignProcessToJobObject(self._job, int(child._handle)))
            with child.stdin:
                child.stdin.write(payload)
        except OSError:
            child.kill()
            child.wait(5)
            raise UnblockError('core_start_failed') from None
        self._child = child
        return child

    def interrupt(self):
        if self._child is not None:
            self._child.terminate()

    def stopped(self, _pid):
        """The kernel watches this process here, so nobody needs to be told."""

    def guarded(self):
        return True

    def close(self):
        if self.wall is not None:
            self.wall.clear()
        if self._lock is not None:
            _dll('kernel32').CloseHandle(self._lock)
        if self.folder is not None:
            for _ in range(20):                     # The system keeps a program open a little longer than it runs.
                shutil.rmtree(self.folder, ignore_errors=True)
                if not self.folder.exists():
                    return
                time.sleep(.1)
