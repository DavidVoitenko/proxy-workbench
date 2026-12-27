"""One macOS service, accessed only on explicit Operations calls.

Reading needs neither the preferences lock nor any right. For writing,
`Operations(directory)` first runs networksetup, which asks an administrator
for nothing. If macOS refuses that, the same change goes through SystemConfiguration
as one commit after the system password window. `Operations()` always writes that
way, without a window, and succeeds only in a process that may take the lock.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import ctypes as ct
import hashlib
import plistlib
import re
import sys
import time
from types import SimpleNamespace

from .system_proxy import MacOS, ProxyError, RecoveryReadError, Snapshot, pending_peer
from .system_proxy_macos_service import SavedService, folded, services
from .system_proxy_networksetup import NetworkSetup, Refused, Trail, View, active as _active, canonical


_OWNED = frozenset(MacOS.target(1))
_AUTOMATIC = {'ProxyAutoConfigEnable', 'ProxyAutoDiscoveryEnable'}
# These documented SCSchemaDefinitions keys stay in the native dictionary.
_PRESERVE = {'ExceptionsList', 'ExcludeSimpleHostnames', 'FTPPassive'} | {
    prefix + suffix for prefix in ('FTP', 'Gopher', 'RTSP', 'SOCKS') for suffix in ('Enable', 'Proxy', 'Port')
}
_GLOBALS = ['State:/Network/Global/IPv4', 'State:/Network/Global/IPv6']
# The dynamic store follows a commit with a short delay.
_LAG = (0, 0.05, 0.1, 0.2)
_RIGHT = b'system.services.systemconfiguration.network'
_ASK = 0x01 | 0x02 | 0x10  # InteractionAllowed, ExtendRights, PreAuthorize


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
            'CFArrayGetCount': (n, p), 'CFArrayGetValueAtIndex': (p, p, n),
        },
        'SystemConfiguration': {
            'SCPreferencesCreate': (p, p, p, p), 'SCPreferencesLock': (b, p, b),
            'SCPreferencesCreateWithAuthorization': (p, p, p, p, p),
            'SCNetworkSetCopyCurrent': (p, p), 'SCNetworkSetCopyServices': (p, p),
            'SCNetworkServiceGetName': (p, p), 'SCNetworkServiceGetServiceID': (p, p),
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


class _Item(ct.Structure):
    _fields_ = [('name', ct.c_char_p), ('length', ct.c_size_t), ('value', ct.c_void_p), ('flags', ct.c_uint32)]


class _Rights(ct.Structure):
    _fields_ = [('count', ct.c_uint32), ('items', ct.POINTER(_Item))]


def _security():
    library = ct.CDLL('/System/Library/Frameworks/Security.framework/Security')
    p, u = ct.c_void_p, ct.c_uint32
    for name, args in (('AuthorizationCreate', (p, p, u, p)), ('AuthorizationCopyRights', (p, p, p, u, p)),
                       ('AuthorizationFree', (p, u))):
        function = getattr(library, name)
        function.restype, function.argtypes = ct.c_int32, args
    return library


@contextmanager
def _authorization(flags=_ASK):
    """Show the system password window. Nothing is locked while it is open.

    The right is never shared with other programs, and macOS forgets the
    password after 30 seconds, so every later change asks again.
    """
    api, ref = _security(), ct.c_void_p()
    _require(api.AuthorizationCreate(None, None, 0, ct.byref(ref)) == 0)
    try:
        item = _Item(_RIGHT, 0, None, 0)
        rights = _Rights(1, ct.pointer(item))
        if api.AuthorizationCopyRights(ref, ct.byref(rights), None, flags, None) != 0:
            raise ProxyError('authorization_denied')
        yield ref
    finally:
        api.AuthorizationFree(ref, 0x08)  # DestroyRights


class _Native:
    """One short-lived preferences session. Never query the keychain."""

    def __init__(self, api, resources, authorization=None, known=None):
        self.api = api
        self.resources = resources
        self.known, self.online, self.secondary = known, True, False
        name = self._cf('Proxy Workbench')
        self.prefs = self._own(
            api.SCPreferencesCreate(None, name, None) if authorization is None
            else api.SCPreferencesCreateWithAuthorization(None, name, None, authorization))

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
            if 'PrimaryService' not in fields and 'PrimaryInterface' not in fields:
                continue
            pairs.add((self._scalar(fields.get('PrimaryService')), self._scalar(fields.get('PrimaryInterface'))))
        self.online = bool(pairs)
        if isinstance(self.known, SavedService):
            pair = self.known.locate(self, pairs)
            self.secondary = bool(pairs and pair not in pairs)
            pairs = {pair}
        if not pairs and self.known:
            return self.known
        if len(pairs) != 1:
            raise ProxyError('ambiguous_service')
        scope, interface = pairs.pop()
        if (type(scope) is not str or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', scope)
                or type(interface) is not str or not interface):
            raise ProxyError('ambiguous_service')
        return scope, interface

    def labels(self, scope):
        """The names of the service, as this process shows it and as it is saved, and of the whole set."""
        api = self.api
        shown = self._scalar(api.SCNetworkServiceGetName(
            self._own(api.SCNetworkServiceCopy(self.prefs, self._cf(scope)))))
        entry = self._items(api.SCPreferencesPathGetValue(self.prefs, self._cf('/NetworkServices/' + scope)))
        saved = self._scalar(entry['UserDefinedName']) if 'UserDefinedName' in entry else shown
        refs = [api.SCNetworkServiceGetName(item) for item in services(self)]
        every = tuple(sorted(self._scalar(ref) for ref in refs if ref))
        # networksetup takes the first match and ignores case.
        if [folded(name) for name in every].count(folded(shown)) != 1:
            raise ProxyError('ambiguous_service')
        return (shown, saved), every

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
        self.interface = interface
        self.protocol = self._own(api.SCNetworkServiceCopyProtocol(service, self._cf('Proxies')))
        _require(api.SCNetworkProtocolGetEnabled(self.protocol))
        self.config = _require(api.SCNetworkProtocolGetConfiguration(self.protocol))
        return self._project(self._items(self.config))

    def effective(self, interface):
        proxies = self._items(self._own(self.api.SCDynamicStoreCopyProxies(None)))
        if self.secondary:
            # The global proxy belongs to somebody else. An inactive device has no live view.
            scoped = self._items(proxies['__SCOPED__']) if '__SCOPED__' in proxies else {}
            return [self._project(self._items(scoped.get(interface, self.config)))]
        result = [self._project({k: v for k, v in proxies.items() if k != '__SCOPED__'})]
        if '__SCOPED__' in proxies:
            # Every active network has an entry here, used only by connections bound to it.
            scoped = self._items(proxies['__SCOPED__'])
            if interface not in scoped:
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
def _session(*, write=False, authorization=None, known=None):
    """`known` is the service to use while the computer has no active network."""
    with ExitStack() as resources:
        api = _bindings()
        native = _Native(api, resources, authorization, known)
        if not write:
            yield native
            return
        _require(api.SCPreferencesLock(native.prefs, False))
        try:
            native.sync()
            yield native
        finally:
            _require(api.SCPreferencesUnlock(native.prefs))


def _manual(config, *, complete=True):
    if type(config) is not dict or config.keys() - _OWNED - _AUTOMATIC - _PRESERVE:
        raise ProxyError('unsupported_settings')
    for key in _AUTOMATIC:
        if key in config and (type(config[key]) is not int or config[key] != 0):
            raise ProxyError('unsupported_settings')
    fields = canonical(config)
    if complete:
        MacOS.validate(fields)
    return fields


def _live(session, interface):
    # The dynamic store can omit disabled keys that must be restored on disk.
    active = [_active(_manual(item, complete=False)) for item in session.effective(interface)]
    if not active or any(item != active[0] for item in active):
        raise ProxyError('settings_changed')
    return active[0]


def _views(session, *, complete=True):
    """Only an exchange in progress may look at fields that are not a complete setting."""
    scope, interface = session.primary()
    if session.managed(scope) is not False:
        raise ProxyError('unsupported_settings')
    fields = _manual(session.configured(scope, interface), complete=complete)
    # Without a network no application has a route. The saved one is used on return.
    online, secondary = session.online, session.secondary
    live = _live(session, interface) if online else _active(fields)
    if session.primary() != (scope, interface) or (session.online, session.secondary) != (online, secondary):
        raise ProxyError('scope_changed')
    return Snapshot(scope, fields, False, False, False, False), live


def _observe(writer, known=None, *, expected_scope=None):
    with _session(known=known) as session:
        state, live = _views(session, complete=False)
        # Another service can have an ambiguous name. No command should even be planned for it.
        if expected_scope is not None and state.scope != expected_scope:
            return None
        return View(state.scope, _name(writer, session, state.scope), state.fields, live)


def _name(writer, session, scope):
    return writer.service(*session.labels(scope), session.interface)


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


def _recovery(state, live, before, target):
    """Match one of the two settings of an interrupted commit, or refuse."""
    if live == _active(state.fields):
        return state, False
    if live != _active(pending_peer(state.fields, before, target)):
        raise ProxyError('settings_changed')
    return state, True


def _resume(writer, guard, before, target, known):
    """Describe what a killed session left. A half-written pair still has to be restored."""
    view = _observe(writer, known)
    trail = Trail(before, target)
    if not guard.holds(trail.mark(view.scope)):
        with _session(known=known) as session:
            return _recovery(*_views(session), before, target)
    for delay in _LAG:
        if delay:
            time.sleep(delay)
            view = _observe(writer, known)
        if not guard.holds(trail.mark(view.scope)):
            raise ProxyError('scope_changed')
        if not trail.covers(view):
            raise ProxyError('settings_changed')
        if view.live == _active(view.stored):
            break
    fields = before if view.stored == before else target
    pending = fields == before and view.live != _active(before)
    return Snapshot(view.scope, fields.copy(), False, False, False, False), pending


class Operations:
    """Native operations for Switch. Construction performs no I/O."""

    watch_required = True

    def __init__(self, directory=None):
        self.writer = None if directory is None else NetworkSetup(directory)
        self.denied = False
        self._known = None

    def read(self) -> Snapshot:
        try:
            previous = None
            for delay in _LAG:
                if delay:
                    time.sleep(delay)
                with _session(known=self._known) as session:
                    state, live = _views(session)
                    if self.writer is not None:
                        # Refuse now what could not be put back later.
                        _name(self.writer, session, state.scope)
                        Trail(state.fields, state.fields)
                        # Sleep or lost Wi-Fi must not keep this service from being restored.
                        self._known = state.scope, session.interface
                if previous not in (None, state):
                    break
                if live == _active(state.fields):
                    return state
                previous = state
            raise ProxyError('settings_changed')
        except Exception:
            raise ProxyError('read_failed') from None

    def read_saved_service(self, digest, before, port, *, verify):
        if self.writer is None:
            return (self.read(), False) if verify else self.read_for_restore(before, port)
        known = SavedService(digest)
        if verify:
            with _session(known=known) as session:
                return _snapshot(session), False
        return self.read_for_restore(before, port, known=known)

    def read_for_restore(self, before, port, *, known=None):
        entered = False
        target = MacOS.target(port)
        try:
            # Both ways in wait for a write that a killed process left behind.
            if self.writer is None:
                with _session(write=True) as session:
                    entered = True
                    return _recovery(*_views(session), before, target)
            with self.writer.exclusive() as guard:
                entered = True
                return _resume(self.writer, guard, before, target, known or self._known)
        except Exception as exc:
            if entered:
                raise RecoveryReadError(exc) from None
            raise ProxyError('read_failed') from None

    def restore_exchange(self, expected: Snapshot, replacement: dict, *, pending_port=None) -> bool:
        return self.compare_exchange(expected, replacement, pending_port=pending_port, rollback=False)

    def compare_exchange(self, expected: Snapshot, replacement: dict, *, pending_port=None, rollback=True) -> bool:
        self.denied = False
        try:
            if (type(expected) is not Snapshot or type(expected.scope) is not str or not expected.scope
                    or any(flag is not False for flag in
                           (expected.managed, expected.pac, expected.auto_detect, expected.authenticated))):
                raise ProxyError('unsupported_settings')
            if type(expected.fields) is not dict or type(replacement) is not dict:
                raise ProxyError('unsupported_settings')
            MacOS.validate(expected.fields)
            MacOS.validate(replacement)
            expected = Snapshot(expected.scope, canonical(expected.fields), False, False, False, False)
            replacement = canonical(replacement)
            if self.writer is None:
                with _session(write=True) as session:
                    return self._locked(session, expected, replacement, pending_port, rollback)
            with self.writer.exclusive() as guard:
                return self._staged(guard, expected, replacement, pending_port, rollback)
        except Exception as exc:
            self.denied = isinstance(exc, ProxyError) and str(exc) == 'authorization_denied'
            raise ProxyError('write_failed') from None

    @staticmethod
    def _ready(current, live, replacement, pending_port):
        """True if nothing is left to do. Raise if the route in use is unexpected."""
        if pending_port is None:
            _require(live == _active(current))
            return current == replacement
        peer = pending_peer(current, replacement, MacOS.target(pending_port))
        _require(live != _active(current) and live == _active(peer))
        return False

    def _locked(self, session, expected, replacement, pending_port, rollback):
        current, live = _views(session)
        if current != expected:
            return False
        if self._ready(current.fields, live, replacement, pending_port):
            return True
        return _publish(session, current, replacement, live, rollback=rollback and pending_port is None)

    def _staged(self, guard, expected, replacement, pending_port, rollback):
        other = expected.fields if pending_port is None else MacOS.target(pending_port)
        # A new route is never set without a network.
        known = None if rollback else SavedService(hashlib.sha256(expected.scope.encode()).hexdigest())
        def observe():
            return _observe(self.writer, known, expected_scope=expected.scope)

        view = observe()
        if view is None:
            return False
        trail = Trail(other, replacement)
        # Only a restoration continues an exchange that was cut short.
        if rollback or not guard.holds(trail.mark(view.scope)) or not trail.covers(view):
            if view.stored != expected.fields:
                return False
            if self._ready(view.stored, view.live, replacement, pending_port):
                return True
        try:
            return self.writer.exchange(guard, observe, view, replacement, trail)
        except Refused:
            if _observe(self.writer, expected_scope=expected.scope) is None:
                return False  # Never request a password for another service.
        # No command ran, and one commit changes both protocols. A mark of its own is not needed.
        with _authorization() as authorization, _session(write=True, authorization=authorization) as session:
            current, live = _views(session, complete=False)
            if (current.scope, current.fields, live) != (view.scope, view.stored, view.live):
                return False
            if not _publish(session, current, replacement, live, rollback=rollback):
                return False
        guard.write(b'')
        return True
