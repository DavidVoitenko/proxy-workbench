"""Transactional current-user Windows LAN proxy adapter for system_proxy.Switch.

Only Switch owns confirmation, gateway checks and the durable recovery journal.
Import and construction are inert. Native resources never outlive an operation.

The proxy itself is changed in one registry transaction. "Automatically detect
settings" is a flag that only WinINet can change, and that call may also rewrite
the registry values it keeps for older programs. The flag therefore changes only
while the session's own proxy is saved, which such a rewrite leaves as it is:

    on:   proxy, then detection off        off:  detection on, then proxy

The transaction comes last on the way back and restores the values exactly. A
crash in between leaves the session's proxy with detection on, and recovery
continues from there.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
from dataclasses import replace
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
_DETECT = 'AutoDetect'
# PROXY_TYPE_* of WinINet
_TYPE_DIRECT, _TYPE_PROXY, _TYPE_SCRIPT, _TYPE_DETECT = 1, 2, 4, 8
_LAG = (0, 0.05, 0.1, 0.2)


def _require(ok):
    if not ok:
        raise ProxyError('unsupported_settings')


def _decode(name, value):
    kind, raw = value
    if name in ('ProxyEnable', _DETECT):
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


def _manual(fields):
    return {name: fields[name] for name in _OWNED if name in fields}


def _views(tx, *, detected=False) -> tuple[Snapshot, str | None]:
    """Read the guarded registry snapshot and WinINet's active manual route.

    `detected` says that detection was on before the session and is being given back.
    """
    fields = {}
    for name in _OWNED:
        raw = tx.read(name)
        if raw is not None:
            fields[name] = _decode(name, raw)
    Windows.validate(fields)
    auto = tx.read(_DETECT)
    auto = None if auto is None else _decode(_DETECT, auto)
    flags, server = tx.lan()
    _require(type(flags) is int and flags > 0 and not flags & ~15)
    if flags & _TYPE_DETECT:
        fields[_DETECT] = auto
    pac = bool(flags & _TYPE_SCRIPT) or tx.has('AutoConfigURL')
    # An entry that asks for detection while WinINet has it off could turn it on at any moment.
    unclear = auto == 1 and _DETECT not in fields and not detected
    state = Snapshot(tx.scope, fields, tx.managed(), pac, unclear, any(tx.has(name) for name in _AUTH))
    enabled = bool(flags & _TYPE_PROXY)
    if enabled and not pac:
        _require(type(server) is str and server)
    return state, server if enabled else None


def _supported(state):
    return (type(state) is Snapshot and type(state.scope) is str and bool(state.scope)
            and all(value is False for value in (state.pac, state.managed, state.auto_detect, state.authenticated)))


def _side(state, active, before, target):
    """Describe an interrupted change by the side whose proxy is saved, and say whether something is missing.

    A state that no step of the session leaves behind is returned as it is, and Switch refuses it.
    """
    manual = _manual(state.fields)
    if _DETECT in state.fields and _DETECT not in before:
        return state, False
    if manual == target:
        return replace(state, fields=target.copy()), active != _active(target)
    if manual == _manual(before):
        return (replace(state, fields=before.copy()),
                active != _active(before) or not Windows.same(state.fields, before))
    return state, False


def _route(fields):
    """The saved proxy without the difference between an absent and an empty or disabled value."""
    return fields.get('ProxyEnable', 0), fields.get('ProxyServer', '')


def _loopback_target(fields):
    server = fields.get('ProxyServer', '')
    # Windows.validate has already checked the port syntax and range.
    return bool(server) and fields == Windows.target(int(server.rsplit(':', 1)[1]))


class Operations:
    watch_required = True
    data = None                     # the folder of the application whose session this is, None for the usual one
    closes = False                  # whether this session was asked to let nothing past a server

    def record_kept(self):
        from proxy_workbench.desktop import return_proxy
        if not self.closes:
            return_proxy.keep(_Native().registry, self.data)

    def record_gone(self):
        from proxy_workbench.desktop import return_proxy
        return_proxy.forget(_Native().registry)

    def read(self) -> Snapshot:
        state, _ = self._read()
        return state

    def read_for_restore(self, before, port):
        return self._read((before, Windows.target(port)))

    def remains(self, before, port):
        """The account and how much of a session is left. Accepts whatever another program has set."""
        with _Native().transaction(write=False) as tx:
            flags, server = tx.lan()
            enabled, saved = tx.read('ProxyEnable'), tx.read('ProxyServer')
            fields = dict(ProxyServer='' if saved is None else saved[1].decode('utf-16-le', 'replace'),
                          ProxyEnable=enabled is not None and any(enabled[1]))
            live = dict(ProxyServer=server or '', ProxyEnable=flags & _TYPE_PROXY)
            if flags & _TYPE_DETECT:
                fields[_DETECT] = live[_DETECT] = None
            found = {Windows.remains(view, before, port) for view in (fields, live)}
            return tx.scope, next(level for level in ('active', 'saved', 'none') if level in found)

    def _read(self, recovery=None):
        entered = False
        try:
            native = _Native()
            previous = None
            # WinINet may still report the last route after a registry commit.
            # Release every handle before waiting and recheck all guards. Never
            # adopt a different snapshot or retry a write during propagation.
            for delay in _LAG:
                if delay:
                    time.sleep(delay)
                with native.transaction(write=False) as tx:
                    entered = True
                    state, active = _views(tx, detected=recovery is not None and _DETECT in recovery[0])
                if previous is not None:
                    prior, live = previous
                    if state.scope != prior.scope:
                        raise ProxyError('scope_changed')
                    if _manual(state.fields) != _manual(prior.fields):
                        raise ProxyError('settings_changed')
                    # The detection flag may still follow the call that changed it.
                    _require(replace(state, fields=prior.fields) == prior)
                    # WinINet can catch up with the registry. Accept that
                    # transition only from the other side of this session.
                    if recovery is not None and live != self._other(prior, *recovery):
                        raise ProxyError('settings_changed')
                if state.pac or state.auto_detect:
                    return state, False
                if active == _active(state.fields):
                    return (state, False) if recovery is None else _side(state, active, *recovery)
                _require(_supported(state))
                if previous is not None and active != previous[1]:
                    raise ProxyError('settings_changed')
                previous = state, active
            if recovery is not None:
                if active != self._other(state, *recovery):
                    raise ProxyError('settings_changed')
                return _side(state, active, *recovery)
            raise ProxyError('read_failed')
        except Exception as exc:
            if recovery is not None and entered:
                raise RecoveryReadError(exc) from None
            raise ProxyError('read_failed') from None

    @staticmethod
    def _other(state, before, target):
        return _active(pending_peer(_manual(state.fields), _manual(before), target))

    @staticmethod
    def _expected(tx, expected, after, pending_port):
        """The current settings if the change may start or go on from them, otherwise None."""
        state, active = _views(tx, detected=_DETECT in after)
        if (not _supported(state) or state.scope != expected.scope
                or _manual(state.fields) != _manual(expected.fields)):
            return None
        if pending_port is not None:
            target = Windows.target(pending_port)
            side, pending = _side(state, active, after, target)
            _require(side.fields == expected.fields and pending and active in (_active(after), _active(target)))
            return state, active
        # On the way back, detection may be on again after a crash. That step is then done.
        if state.fields != expected.fields and not (_DETECT in state.fields and _DETECT in after
                                                    and _loopback_target(expected.fields)):
            return None
        _require(active == _active(state.fields))
        return state, active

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
            else:
                pending_peer(_manual(before), _manual(after), Windows.target(pending_port))
            native, detect = _Native(), _DETECT in after
            called = False
            if detect:
                with native.transaction(write=False) as tx:
                    found = self._expected(tx, expected, after, pending_port)
                if found is None:
                    return False
                if _DETECT not in found[0].fields:
                    # If WinINet refuses, the proxy still goes back below, and the read-back reports it.
                    native.detect(_manual(found[0].fields), True)
                    called = True
            with native.transaction(write=detect or before != after) as tx:
                if called:
                    # The flag was the first write. From here on False would lose the journal.
                    current, active = _views(tx, detected=True)
                    _require(_supported(current) and current.scope == expected.scope
                             and _route(current.fields) == _route(before) and active in (found[1], _active(before)))
                else:
                    found = self._expected(tx, expected, after, pending_port)
                    if found is None:
                        return False
                    current, active = found
                if not self._publish(tx, current, active, after):
                    if called:
                        raise ProxyError('settings_changed')
                    return False
                if pending_port is None and before == after:
                    return True
                # A crash during restore can leave only notification pending.
            # Returning False after commit would discard Switch's recovery
            # journal. A missed notification or an uncertain result must raise.
            native.notify()
            if not detect and _DETECT in current.fields:
                # This call replaces the whole connection. Another program may have set its own meanwhile.
                with native.transaction(write=False) as tx:
                    now, _ = _views(tx)
                _require(_supported(now) and now.scope == expected.scope and _manual(now.fields) == after)
                _require(native.detect(after, False))
                native.notify()
            if not self._reached(Snapshot(expected.scope, after, False, False, False, False)):
                raise ProxyError('write_failed')
            return True
        except Exception:
            raise ProxyError('write_failed') from None

    @staticmethod
    def _publish(tx, current, active, after):
        """Write the difference in one commit. False if something else changed meanwhile."""
        saved, entry = _manual(current.fields), tx.read(_DETECT)
        if entry is not None:
            saved[_DETECT] = _decode(_DETECT, entry)
        wanted = {**saved, **dict.fromkeys(_OWNED), **_manual(after)}       # None deletes a value.
        if _DETECT in after:
            wanted[_DETECT] = after[_DETECT]
        elif saved.get(_DETECT) == 1:
            wanted[_DETECT] = 0         # Otherwise a notification could turn detection on again.
        changes = {name: value for name, value in wanted.items() if saved.get(name) != value}
        for name, value in changes.items():
            if value is None:
                tx.delete(name)
            else:
                tx.set(name, value)
        if changes:
            # WinINet is outside the registry transaction. A new
            # route or policy while staging must abort the commit.
            staged, live = _views(tx, detected=_DETECT in after)
            wanted = Snapshot(current.scope, _manual(after), False, False, False, False)
            if replace(staged, fields=_manual(staged.fields)) != wanted or live != active:
                return False
            tx.commit()
        return True

    def _reached(self, wanted):
        for delay in _LAG:
            if delay:
                time.sleep(delay)
            state = self.read()
            if state.scope == wanted.scope and Windows.same(state.fields, wanted.fields):
                return replace(state, fields=wanted.fields) == wanted
            if _manual(state.fields) != _manual(wanted.fields):
                break
        return False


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

    def lan(self):
        # NULL connection selects LAN. INTERNET_PER_CONN_FLAGS_UI (10) is what
        # the owner chose. INTERNET_PER_CONN_FLAGS (1) leaves out detection that
        # WinINet suspended because the network did not answer it.
        items = (_Option * 3)()
        items[0].code, items[1].code, items[2].code = 10, 1, 2
        options = _Options(c.sizeof(_Options), None, len(items), 0, items)
        size = w.DWORD(options.size)
        try:
            _require(self.get_option(None, 75, c.byref(options), c.byref(size)))
            flags, used = items[0].value.number, items[1].value.number
            _require(used in (flags, flags & ~_TYPE_DETECT))
            address = items[2].value.text
            return flags, c.wstring_at(address) if address else None
        finally:
            if items[2].value.text:
                self.free(items[2].value.text)

    def detect(self, fields, on):
        """Set the flags of the LAN connection like Internet Options. False if WinINet refused.

        INTERNET_PER_CONN_FLAGS is the one to write in every version. The saved
        proxy goes with it, so that WinINet cannot write back an older copy.
        """
        try:
            flags = self.lan()[0] & _TYPE_DIRECT
        except ProxyError:
            return False
        flags |= (_TYPE_PROXY if _active(fields) else 0) | (_TYPE_DETECT if on else 0)
        text = c.create_unicode_buffer(fields.get('ProxyServer', ''))
        items = (_Option * 2)()
        items[0].code, items[0].value.number = 1, flags
        items[1].code, items[1].value.text = 2, c.addressof(text)
        options = _Options(c.sizeof(_Options), None, 2 if 'ProxyServer' in fields else 1, 0, items)
        return bool(self.set_option(None, 75, c.byref(options), options.size))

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
        return self.native.lan()

    def set(self, name, value):
        _require(name in (*_OWNED, _DETECT))
        kind = _STRING if name == 'ProxyServer' else _DWORD
        self.native.registry.SetValueEx(self.settings, name, 0, kind, value)

    def delete(self, name):
        _require(name in (*_OWNED, _DETECT))
        self.native.registry.DeleteValue(self.settings, name)

    def commit(self):
        _require(self.native.sid() == self.sid)
        _require(self.native.commit(self.handle))
        self.committed = True
