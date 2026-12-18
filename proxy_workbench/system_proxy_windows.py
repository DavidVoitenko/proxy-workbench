"""Transactional current-user Windows LAN proxy adapter for system_proxy.Switch.

Only Switch owns confirmation, gateway checks and the durable recovery journal.
Import and construction are inert. Native resources never outlive an operation.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import sys
import time

from .system_proxy import ProxyError, RecoveryReadError, Snapshot, Windows, pending_peer


_SETTINGS = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
_POLICIES = (
    (r'Software\Policies\Microsoft\Windows\CurrentVersion\Internet Settings',
     ('ProxySettingsPerUser', 'ProxyEnable', 'ProxyServer', 'ProxyOverride', 'AutoConfigURL', 'AutoDetect')),
    (r'Software\Policies\Microsoft\Internet Explorer\Control Panel', ('Proxy', 'Autoconfig')),
)
_AUTH = ('ProxyUser', 'ProxyUsername', 'ProxyPassword', 'ProxyCredentials', 'ProxyAuthentication')
_DWORD, _STRING = 4, 1
_OWNED = ('ProxyEnable', 'ProxyServer')


def _require(ok):
    if not ok:
        raise ProxyError('unsupported_settings')


def _decode(name, value):
    kind, raw = value
    if name == 'ProxyEnable' or name == 'AutoDetect':
        _require(kind == _DWORD and len(raw) == 4)
        number = int.from_bytes(raw, 'little')
        _require(number in (0, 1))
        return number
    _require(name == 'ProxyServer' and kind == _STRING and raw.endswith(b'\0\0'))
    # Reject unterminated strings, embedded NULs and extra padding. Restoring
    # a normalized version of another application's data would lose bytes.
    try:
        text = raw.decode('utf-16-le', 'strict')
    except UnicodeError:
        raise ProxyError('unsupported_settings') from None
    _require(text.endswith('\0') and '\0' not in text[:-1])
    return text[:-1]


def _active(fields):
    return fields.get('ProxyServer') if fields.get('ProxyEnable') else None


def _views(tx) -> tuple[Snapshot, str | None]:
    """Read the guarded registry snapshot and WinINet's active manual route."""
    fields = {}
    for name in _OWNED:
        raw = tx.read(name)
        if raw is not None:
            fields[name] = _decode(name, raw)
    Windows.validate(fields)
    auto = tx.read('AutoDetect')
    flags, server = tx.lan()
    _require(type(flags) is int and flags > 0 and not flags & ~15)
    pac = bool(flags & 4) or tx.has('AutoConfigURL')
    detect = bool(flags & 8) or (auto is not None and _decode('AutoDetect', auto) == 1)
    state = Snapshot(tx.scope, fields, tx.managed(), pac, detect, any(tx.has(name) for name in _AUTH))
    enabled = bool(flags & 2)
    if enabled and not (pac or detect):
        _require(type(server) is str and server)
    return state, server if enabled else None


def _supported(state):
    return (type(state) is Snapshot and type(state.scope) is str and bool(state.scope)
            and all(value is False for value in (state.pac, state.managed, state.auto_detect, state.authenticated)))


def _loopback_target(fields):
    server = fields.get('ProxyServer', '')
    # Windows.validate has already checked the port syntax and range.
    return bool(server) and fields == Windows.target(int(server.rsplit(':', 1)[1]))


class Operations:
    watch_required = True

    def read(self) -> Snapshot:
        state, _ = self._read()
        return state

    def read_for_restore(self, before, port):
        return self._read((before, Windows.target(port)))

    def _read(self, recovery=None):
        entered = False
        try:
            native = _Native()
            previous = None
            # WinINet may still report the last route after a registry commit.
            # Release every handle before waiting and recheck all guards. Never
            # adopt a different snapshot or retry a write during propagation.
            for delay in (0, 0.05, 0.1, 0.2):
                if delay:
                    time.sleep(delay)
                with native.transaction(write=False) as tx:
                    entered = True
                    state, active = _views(tx)
                if previous is not None:
                    prior, live = previous
                    if state.scope != prior.scope:
                        raise ProxyError('scope_changed')
                    if state.fields != prior.fields:
                        raise ProxyError('settings_changed')
                    _require(state == prior)
                    # WinINet can catch up with the registry. Accept that
                    # transition only from the other side of this session.
                    if recovery is not None and live != _active(pending_peer(prior.fields, *recovery)):
                        raise ProxyError('settings_changed')
                if state.pac or state.auto_detect or active == _active(state.fields):
                    return state, False
                _require(_supported(state))
                if previous is not None and active != previous[1]:
                    raise ProxyError('settings_changed')
                previous = state, active
            if recovery is not None:
                if active != _active(pending_peer(state.fields, *recovery)):
                    raise ProxyError('settings_changed')
                return state, True
            raise ProxyError('read_failed')
        except Exception as exc:
            if recovery is not None and entered:
                raise RecoveryReadError(exc) from None
            raise ProxyError('read_failed') from None

    def compare_exchange(self, expected: Snapshot, replacement: dict, *, pending_port=None) -> bool:
        try:
            if not _supported(expected):
                return False
            Windows.validate(expected.fields)
            Windows.validate(replacement)
            before, after = expected.fields.copy(), replacement.copy()
            if pending_port is None:
                if not (_loopback_target(before) or _loopback_target(after)):
                    return False
                peer = before
            else:
                peer = pending_peer(before, after, Windows.target(pending_port))
                _require(_active(peer) != _active(before))
            native = _Native()
            with native.transaction(write=before != after) as tx:
                current, active = _views(tx)
                if not _supported(current) or current.scope != expected.scope or current.fields != before:
                    return False
                _require(active == _active(peer))
                if before != after:
                    for name in _OWNED:
                        if name not in after:
                            if name in before:
                                tx.delete(name)
                        elif name not in before or before[name] != after[name]:
                            tx.set(name, after[name])
                    # WinINet is outside the registry transaction. A new
                    # route or policy while staging must abort the commit.
                    staged, live = _views(tx)
                    if staged != Snapshot(expected.scope, after, False, False, False, False) or live != active:
                        return False
                    tx.commit()
                elif pending_port is None:
                    return True
                # A crash during restore can leave only notification pending.
            # Returning False after commit would discard Switch's recovery
            # journal. A missed notification or an uncertain result must raise.
            native.notify()
            if self.read() != Snapshot(expected.scope, after, False, False, False, False):
                raise ProxyError('write_failed')
            return True
        except Exception:
            raise ProxyError('write_failed') from None


class _OptionValue(c.Union):
    _fields_ = [('number', w.DWORD), ('text', c.c_void_p), ('time', w.FILETIME)]


class _Option(c.Structure):
    _fields_ = [('code', w.DWORD), ('value', _OptionValue)]


class _Options(c.Structure):
    _fields_ = [('size', w.DWORD), ('connection', w.LPWSTR), ('count', w.DWORD),
                ('error', w.DWORD), ('items', c.POINTER(_Option))]


def _bind(lib, name, result, *args):
    func = getattr(lib, name)
    func.restype = result
    func.argtypes = args
    return func


class _Native:
    """Load system DLLs only on Windows and only after the caller requests a read."""
    def __init__(self):
        _require(sys.platform == 'win32')
        import winreg
        self.registry = winreg
        kernel, advapi, ktm, inet = (
            c.WinDLL(name + '.dll', use_last_error=True, winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
            for name in ('kernel32', 'advapi32', 'ktmw32', 'wininet'))
        ptr, handle, dword = c.c_void_p, w.HANDLE, w.DWORD
        self.close = _bind(kernel, 'CloseHandle', w.BOOL, handle)
        self.free = _bind(kernel, 'GlobalFree', ptr, ptr)
        self.local_free = _bind(kernel, 'LocalFree', ptr, ptr)
        self.thread_token = _bind(advapi, 'OpenThreadToken', w.BOOL, handle, dword, w.BOOL, ptr)
        self.process_token = _bind(advapi, 'OpenProcessToken', w.BOOL, handle, dword, ptr)
        self.token_info = _bind(advapi, 'GetTokenInformation', w.BOOL, handle, dword, ptr, dword, ptr)
        self.sid_string = _bind(advapi, 'ConvertSidToStringSidW', w.BOOL, ptr, ptr)
        self.start = _bind(ktm, 'CreateTransaction', handle, ptr, ptr, dword, dword, dword, dword, w.LPCWSTR)
        self.commit = _bind(ktm, 'CommitTransaction', w.BOOL, handle)
        self.abort = _bind(ktm, 'RollbackTransaction', w.BOOL, handle)
        self.open = _bind(advapi, 'RegOpenKeyTransactedW', w.LONG, handle, w.LPCWSTR, dword,
                          dword, ptr, handle, ptr)
        self.query = _bind(advapi, 'RegQueryValueExW', w.LONG, handle, w.LPCWSTR, ptr, ptr, ptr, ptr)
        self.get_option = _bind(inet, 'InternetQueryOptionW', w.BOOL, handle, dword, ptr, ptr)
        self.set_option = _bind(inet, 'InternetSetOptionW', w.BOOL, handle, dword, ptr, dword)

    def sid(self):
        token = w.HANDLE()
        if self.thread_token(-2, 8, True, c.byref(token)):
            self.close(token)
            raise ProxyError('unsupported_settings')
        _require(c.get_last_error() == 1008)  # ERROR_NO_TOKEN: no impersonation
        _require(self.process_token(-1, 8, c.byref(token)))  # TOKEN_QUERY
        try:
            # TOKEN_USER begins with SID_AND_ATTRIBUTES. A Windows SID is
            # bounded, so one buffer covers the structure and the SID.
            user, size = c.create_string_buffer(256), w.DWORD()
            _require(self.token_info(token, 1, user, len(user), c.byref(size)))
            string = c.c_void_p()
            _require(self.sid_string(c.c_void_p.from_buffer(user), c.byref(string)))
            try:
                sid = c.wstring_at(string)
                _require(sid.startswith(('S-1-5-21-', 'S-1-12-1-')))
                return sid
            finally:
                self.local_free(string)
        finally:
            self.close(token)

    @contextmanager
    def transaction(self, *, write):
        with ExitStack() as stack:
            sid = self.sid()
            handle = self.start(None, None, 0, 0, 0, 5000, None)
            _require(handle and handle != c.c_void_p(-1).value)
            stack.callback(self.close, handle)
            tx = _Transaction(self, stack, handle, sid, write)
            try:
                yield tx
            finally:
                if not tx.committed:
                    self.abort(handle)

    def notify(self):
        # INTERNET_OPTION_SETTINGS_CHANGED, INTERNET_OPTION_REFRESH
        _require(self.set_option(None, 39, None, 0))
        _require(self.set_option(None, 37, None, 0))


class _Transaction:
    def __init__(self, native, stack, handle, sid, write):
        self.native, self.stack, self.handle, self.sid = native, stack, handle, sid
        self.committed = False
        self.scope = 'windows:' + sid + ':default-lan'
        self.settings = self._key(False, _SETTINGS, write=write)
        _require(self.settings is not None)
        # Enlist the connection settings in the same transaction. The binary
        # WinINet format is never parsed or rewritten.
        connections = self._key(False, _SETTINGS + r'\Connections')
        _require(connections is not None)
        _require(self._present(connections, 'DefaultConnectionSettings'))

    def _key(self, machine, path, *, write=False):
        root = -2147483646 if machine else -2147483645  # HKLM / HKU, sign-extended HKEY
        key = w.HANDLE()
        access = 1 | (2 if write else 0) | 0x100  # QUERY_VALUE, SET_VALUE, 64-bit view
        name = path if machine else self.sid + '\\' + path
        rc = self.native.open(root, name, 0, access, c.byref(key), self.handle, None)
        if rc == 2:  # ERROR_FILE_NOT_FOUND
            return None
        _require(rc == 0 and key.value)
        self.stack.callback(self.native.registry.CloseKey, key.value)
        return key.value

    def _present(self, key, name):
        size = w.DWORD()
        rc = self.native.query(key, name, None, None, None, c.byref(size))
        _require(rc in (0, 2))
        return rc == 0

    def has(self, name):
        return self._present(self.settings, name)

    def managed(self):
        for machine in (False, True):
            for path, names in _POLICIES:
                key = self._key(machine, path)
                if key is not None and any(self._present(key, name) for name in names):
                    return True
        return False

    def read(self, name):
        data, kind = c.create_string_buffer(2050), w.DWORD()
        size = w.DWORD(len(data))
        rc = self.native.query(self.settings, name, None, c.byref(kind), data, c.byref(size))
        if rc == 2:
            return None
        _require(rc == 0 and size.value <= len(data))
        return kind.value, data.raw[:size.value]

    def lan(self):
        # NULL connection selects LAN. Read both configured UI and runtime
        # flags so an automatically suppressed discovery mode cannot slip by.
        items = (_Option * 3)()
        items[0].code, items[1].code, items[2].code = 10, 1, 2
        options = _Options(c.sizeof(_Options), None, len(items), 0, items)
        size = w.DWORD(options.size)
        try:
            _require(self.native.get_option(None, 75, c.byref(options), c.byref(size)))
            flags = items[0].value.number
            _require(flags == items[1].value.number)
            address = items[2].value.text
            return flags, c.wstring_at(address) if address else None
        finally:
            if items[2].value.text:
                self.native.free(items[2].value.text)

    def set(self, name, value):
        _require(name in _OWNED)
        kind = _DWORD if name == 'ProxyEnable' else _STRING
        self.native.registry.SetValueEx(self.settings, name, 0, kind, value)

    def delete(self, name):
        _require(name in _OWNED)
        self.native.registry.DeleteValue(self.settings, name)

    def commit(self):
        _require(self.native.sid() == self.sid)
        _require(self.native.commit(self.handle))
        self.committed = True
