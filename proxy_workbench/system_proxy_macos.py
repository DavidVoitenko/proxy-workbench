"""One primary macOS service, accessed only on explicit Operations calls."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as ct
import plistlib
import re
import sys
import time
from types import SimpleNamespace

from .system_proxy import MacOS, ProxyError, RecoveryReadError, Snapshot, pending_peer


_OWNED = frozenset(MacOS.target(1))
_AUTOMATIC = {'ProxyAutoConfigEnable', 'ProxyAutoDiscoveryEnable'}
# These documented SCSchemaDefinitions keys stay in the native dictionary.
_PRESERVE = {'ExceptionsList', 'ExcludeSimpleHostnames', 'FTPPassive'} | {
    prefix + suffix for prefix in ('FTP', 'Gopher', 'RTSP', 'SOCKS') for suffix in ('Enable', 'Proxy', 'Port')
}
_GLOBALS = ['State:/Network/Global/IPv4', 'State:/Network/Global/IPv6']


def _require(value):
    if not value:
        raise ProxyError('native_operation_failed')
    return value


def _bindings():
    if sys.platform != 'darwin':
        raise ProxyError('unsupported_platform')
    p, b, n, u = ct.c_void_p, ct.c_ubyte, ct.c_long, ct.c_ulong
    # Public SDK signatures. CF Create/Copy results are owned, Get results borrowed.
    definitions = {
        'CoreFoundation': {
            'CFRelease': (None, p), 'CFGetTypeID': (u, p), 'CFDictionaryGetTypeID': (u,),
            'CFDataCreate': (p, p, ct.c_char_p, n), 'CFDataGetLength': (n, p), 'CFDataGetBytePtr': (p, p),
            'CFPropertyListCreateData': (p, p, p, n, u, p),
            'CFPropertyListCreateWithData': (p, p, p, u, p, p),
            'CFDictionaryGetCount': (n, p), 'CFDictionaryGetKeysAndValues': (None, p, p, p),
            'CFDictionaryCreateMutableCopy': (p, p, n, p), 'CFDictionaryRemoveValue': (None, p, p),
            'CFDictionarySetValue': (None, p, p, p), 'CFPreferencesAppValueIsForced': (b, p, p),
        },
        'SystemConfiguration': {
            'SCPreferencesCreate': (p, p, p, p), 'SCPreferencesLock': (b, p, b),
            'SCPreferencesUnlock': (b, p), 'SCPreferencesSynchronize': (None, p),
            'SCPreferencesCommitChanges': (b, p), 'SCPreferencesApplyChanges': (b, p),
            'SCPreferencesPathGetValue': (p, p, p), 'SCDynamicStoreCopyMultiple': (p, p, p, p),
            'SCDynamicStoreCopyProxies': (p, p), 'SCNetworkServiceCopy': (p, p, p),
            'SCNetworkServiceGetEnabled': (b, p), 'SCNetworkServiceGetInterface': (p, p),
            'SCNetworkInterfaceGetBSDName': (p, p), 'SCNetworkServiceCopyProtocol': (p, p, p),
            'SCNetworkProtocolGetEnabled': (b, p), 'SCNetworkProtocolGetConfiguration': (p, p),
            'SCNetworkProtocolSetConfiguration': (b, p, p),
        },
    }
    api = {}
    for framework, functions in definitions.items():
        library = ct.CDLL(f'/System/Library/Frameworks/{framework}.framework/{framework}')
        for name, (result, *args) in functions.items():
            fn = getattr(library, name)
            fn.restype, fn.argtypes = result, args
            api[name] = fn
    return SimpleNamespace(**api)


class _Native:
    """One short-lived preferences session. Never query the keychain."""

    def __init__(self, api, resources):
        self.api = api
        self.resources = resources
        self.prefs = self._own(api.SCPreferencesCreate(None, self._cf('Proxy Workbench'), None))

    def _own(self, ref):
        self.resources.callback(self.api.CFRelease, _require(ref))
        return ref

    def _cf(self, value):
        raw = plistlib.dumps(value, fmt=plistlib.FMT_BINARY)
        data = self._own(self.api.CFDataCreate(None, raw, len(raw)))
        return self._own(self.api.CFPropertyListCreateWithData(None, data, 0, None, None))

    def _scalar(self, ref):
        data = self._own(self.api.CFPropertyListCreateData(None, _require(ref), 200, 0, None))
        size = self.api.CFDataGetLength(data)
        _require(0 < size <= 4096)
        return plistlib.loads(ct.string_at(_require(self.api.CFDataGetBytePtr(data)), size))

    def _items(self, ref):
        api = self.api
        _require(api.CFGetTypeID(_require(ref)) == api.CFDictionaryGetTypeID())
        count = api.CFDictionaryGetCount(ref)
        _require(0 <= count <= 128)
        keys, values = (ct.c_void_p * count)(), (ct.c_void_p * count)()
        api.CFDictionaryGetKeysAndValues(ref, keys, values)
        # Keep opaque values native. In particular do not decode user fields,
        # authentication data, PAC scripts, exclusions or interface settings.
        return {self._scalar(key): value for key, value in zip(keys, values)}

    def primary(self):
        state = self._own(self.api.SCDynamicStoreCopyMultiple(None, self._cf(_GLOBALS), None))
        pairs = set()
        for value in self._items(state).values():
            fields = self._items(value)
            pairs.add((self._scalar(fields.get('PrimaryService')), self._scalar(fields.get('PrimaryInterface'))))
        if len(pairs) != 1:
            raise ProxyError('ambiguous_service')
        scope, interface = pairs.pop()
        if (type(scope) is not str or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', scope)
                or type(interface) is not str or not interface):
            raise ProxyError('ambiguous_service')
        return scope, interface

    def managed(self, scope):
        service = self.api.SCPreferencesPathGetValue(self.prefs, self._cf('/NetworkServices/' + scope))
        if any(re.search('managed|profile|payload|forced', key, re.I) for key in self._items(service)):
            return True
        for domain, keys in (
                ('com.apple.SystemConfiguration', _OWNED | _AUTOMATIC | {'NetworkServices', 'Proxies'}),
                ('com.apple.proxy.http.global', ('ProxyType', 'ProxyServer', 'ProxyServerPort', 'ProxyPACURL'))):
            app = self._cf(domain)
            if any(self.api.CFPreferencesAppValueIsForced(self._cf(key), app) for key in keys):
                return True
        return False

    def _project(self, values):
        if values.keys() - _OWNED - _AUTOMATIC - _PRESERVE:
            raise ProxyError('unsupported_settings')
        return {key: self._scalar(ref) for key, ref in values.items() if key not in _PRESERVE}

    def configured(self, scope, interface):
        api = self.api
        service = self._own(api.SCNetworkServiceCopy(self.prefs, self._cf(scope)))
        _require(api.SCNetworkServiceGetEnabled(service))
        device = _require(api.SCNetworkServiceGetInterface(service))
        _require(self._scalar(api.SCNetworkInterfaceGetBSDName(device)) == interface)
        self.protocol = self._own(api.SCNetworkServiceCopyProtocol(service, self._cf('Proxies')))
        _require(api.SCNetworkProtocolGetEnabled(self.protocol))
        self.config = _require(api.SCNetworkProtocolGetConfiguration(self.protocol))
        return self._project(self._items(self.config))

    def effective(self, interface):
        proxies = self._items(self._own(self.api.SCDynamicStoreCopyProxies(None)))
        result = [self._project({k: v for k, v in proxies.items() if k != '__SCOPED__'})]
        if '__SCOPED__' in proxies:
            scoped = self._items(proxies['__SCOPED__'])
            if scoped.keys() != {interface}:
                raise ProxyError('ambiguous_service')
            result.append(self._project(self._items(scoped[interface])))
        return result

    def stage(self, fields):
        api = self.api
        edited = self._own(api.CFDictionaryCreateMutableCopy(None, 0, self.config))
        for key in _OWNED:
            if key in fields:
                api.CFDictionarySetValue(edited, self._cf(key), self._cf(fields[key]))
            else:
                api.CFDictionaryRemoveValue(edited, self._cf(key))
        _require(api.SCNetworkProtocolSetConfiguration(self.protocol, edited))

    def commit(self):
        return bool(self.api.SCPreferencesCommitChanges(self.prefs))

    def apply(self):
        return bool(self.api.SCPreferencesApplyChanges(self.prefs))

    def sync(self):
        self.api.SCPreferencesSynchronize(self.prefs)


@contextmanager
def _session():
    with ExitStack() as resources:
        api = _bindings()
        native = _Native(api, resources)
        _require(api.SCPreferencesLock(native.prefs, False))
        try:
            native.sync()
            yield native
        finally:
            _require(api.SCPreferencesUnlock(native.prefs))


def _manual(config):
    if type(config) is not dict or config.keys() - _OWNED - _AUTOMATIC - _PRESERVE:
        raise ProxyError('unsupported_settings')
    for key in _AUTOMATIC:
        if key in config and (type(config[key]) is not int or config[key] != 0):
            raise ProxyError('unsupported_settings')
    fields = {key: config[key] for key in _OWNED if key in config}
    MacOS.validate(fields)
    return fields


def _active(fields):
    # The dynamic store can omit disabled keys that must be restored on disk.
    return {scheme: (fields[scheme + 'Proxy'], fields[scheme + 'Port'])
            for scheme in ('HTTP', 'HTTPS') if fields.get(scheme + 'Enable')}


def _live(session, interface):
    active = [_active(_manual(item)) for item in session.effective(interface)]
    if not active or any(item != active[0] for item in active):
        raise ProxyError('settings_changed')
    return active[0]


def _views(session):
    scope, interface = session.primary()
    if session.managed(scope) is not False:
        raise ProxyError('unsupported_settings')
    fields = _manual(session.configured(scope, interface))
    live = _live(session, interface)
    if session.primary() != (scope, interface):
        raise ProxyError('scope_changed')
    return Snapshot(scope, fields, False, False, False, False), live


def _snapshot(session):
    state, live = _views(session)
    if live != _active(state.fields):
        raise ProxyError('settings_changed')
    return state


def _stage(session, scope, fields, live):
    session.stage(fields)
    primary, interface = session.primary()
    if primary != scope or session.managed(scope) is not False or _live(session, interface) != live:
        session.sync()  # Discard the edit staged in this disposable session.
        return False
    return True


def _publish(session, before, replacement, live, *, rollback):
    wanted = Snapshot(before.scope, replacement, False, False, False, False)
    # If restore already committed, only publication is missing.
    commit = before != wanted
    if commit and not _stage(session, before.scope, replacement, live):
        return False
    try:
        if commit:
            _require(session.commit())
        session.sync()
        current, active = _views(session)
        if current != wanted or active not in (live, _active(replacement)):
            raise ProxyError('settings_changed')
        _require(session.apply())
        session.sync()
        for attempt in range(6):
            try:
                if _snapshot(session) == wanted:
                    return True
                break
            except ProxyError as error:
                if str(error) != 'settings_changed' or attempt == 5:
                    raise
                time.sleep(0.05)
        raise ProxyError('write_unverified')
    except Exception:
        # Only a failed activation can roll back. On exit the gateway can
        # already be gone, even if both views matched when restore began.
        if rollback:
            session.sync()
            current, active = _views(session)
            if current == wanted and active in (live, _active(replacement)):
                _require(_stage(session, before.scope, before.fields, active))
                _require(session.commit())
                _require(session.apply())
        raise ProxyError('write_unverified') from None


class Operations:
    """Native operations for Switch. Construction performs no I/O."""

    watch_required = True

    def read(self) -> Snapshot:
        try:
            with _session() as session:
                return _snapshot(session)
        except Exception:
            raise ProxyError('read_failed') from None

    def read_for_restore(self, before, port):
        entered = False
        try:
            with _session() as session:
                entered = True
                state, live = _views(session)
                if live == _active(state.fields):
                    return state, False
                if live != _active(pending_peer(state.fields, before, MacOS.target(port))):
                    raise ProxyError('settings_changed')
                return state, True
        except Exception as exc:
            if entered:
                raise RecoveryReadError(exc) from None
            raise ProxyError('read_failed') from None

    def restore_exchange(self, expected: Snapshot, replacement: dict, *, pending_port=None) -> bool:
        return self.compare_exchange(expected, replacement, pending_port=pending_port, rollback=False)

    def compare_exchange(self, expected: Snapshot, replacement: dict, *, pending_port=None, rollback=True) -> bool:
        try:
            if (type(expected) is not Snapshot or type(expected.scope) is not str or not expected.scope
                    or any(flag is not False for flag in
                           (expected.managed, expected.pac, expected.auto_detect, expected.authenticated))):
                raise ProxyError('unsupported_settings')
            if type(expected.fields) is not dict or type(replacement) is not dict:
                raise ProxyError('unsupported_settings')
            expected = Snapshot(expected.scope, expected.fields.copy(), False, False, False, False)
            replacement = replacement.copy()
            MacOS.validate(expected.fields)
            MacOS.validate(replacement)
            with _session() as session:
                current, live = _views(session)
                if current != expected:
                    return False
                if pending_port is None:
                    _require(live == _active(current.fields))
                    if current.fields == replacement:
                        return True
                else:
                    peer = pending_peer(current.fields, replacement, MacOS.target(pending_port))
                    _require(live != _active(current.fields) and live == _active(peer))
                return _publish(session, current, replacement, live, rollback=rollback and pending_port is None)
        except Exception:
            raise ProxyError('write_failed') from None
