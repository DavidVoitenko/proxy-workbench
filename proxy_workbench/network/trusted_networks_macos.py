"""Passive macOS Wi-Fi observations. No scanning, location requests or network probes."""
from __future__ import annotations

from contextlib import ExitStack
import ctypes as ct
import hashlib
import ipaddress
import os
import plistlib
import re
import sys
import time

from proxy_workbench.vpn.exits import VpnError


def _require(value, code='network_ambiguous'):
    if not value:
        raise VpnError(code)
    return value


class _Reader:
    def __init__(self, resources):
        # Reuse the typed CoreFoundation and SystemConfiguration signatures
        # only. Do not construct a preferences session or read saved networks.
        from .system_proxy_macos import _bindings
        self.api = _bindings()
        self.resources = resources
        self.framework = ct.CDLL('/System/Library/Frameworks/CoreWLAN.framework/CoreWLAN')
        self.objc = ct.CDLL('/usr/lib/libobjc.A.dylib')
        p = ct.c_void_p
        self.objc.objc_getClass.argtypes = [ct.c_char_p]
        self.objc.objc_getClass.restype = p
        self.objc.sel_registerName.argtypes = [ct.c_char_p]
        self.objc.sel_registerName.restype = p
        self.objc.object_getClass.argtypes = [p]
        self.objc.object_getClass.restype = p
        self.objc.class_respondsToSelector.argtypes = [p, p]
        self.objc.class_respondsToSelector.restype = ct.c_bool
        pool = self._send(self.objc.objc_getClass(b'NSAutoreleasePool'), b'alloc')
        pool = _require(self._send(pool, b'init'))
        resources.callback(self._send, pool, b'drain', returns=None)
        self.client = _require(self._send(self.objc.objc_getClass(b'CWWiFiClient'), b'sharedWiFiClient'))

    def _send(self, receiver, selector, *args, returns=ct.c_void_p):
        objc, p = self.objc, ct.c_void_p
        method = _require(objc.sel_registerName(selector))
        cls = _require(objc.object_getClass(_require(receiver)))
        _require(objc.class_respondsToSelector(cls, method))
        function = ct.CFUNCTYPE(returns, p, p, *([p] * len(args)))(('objc_msgSend', objc))
        return function(receiver, method, *args)

    def _own(self, ref):
        self.resources.callback(self.api.CFRelease, _require(ref))
        return ref

    def _cf(self, value):
        raw = plistlib.dumps(value, fmt=plistlib.FMT_BINARY)
        data = self._own(self.api.CFDataCreate(None, raw, len(raw)))
        return self._own(self.api.CFPropertyListCreateWithData(None, data, 0, None, None))

    def _decode(self, ref):
        data = self._own(self.api.CFPropertyListCreateData(None, _require(ref), 200, 0, None))
        size = self.api.CFDataGetLength(data)
        _require(0 < size <= 65536)
        return plistlib.loads(ct.string_at(_require(self.api.CFDataGetBytePtr(data)), size))

    def _state(self, keys):
        reply = self._own(self.api.SCDynamicStoreCopyMultiple(None, self._cf(keys), None))
        data = self._decode(reply)
        _require(type(data) is dict and data and data.keys() <= set(keys))
        return data

    def current(self):
        # Require a single primary service across the available IP families.
        routes = self._state(['State:/Network/Global/IPv4', 'State:/Network/Global/IPv6'])
        primary, routers = set(), []
        for key, route in sorted(routes.items()):
            interface, service = route['PrimaryInterface'], route['PrimaryService']
            _require(type(interface) is str and re.fullmatch('en[0-9]{1,4}', interface)
                     and type(service) is str and re.fullmatch('[a-zA-Z0-9_-]{1,128}', service))
            primary.add((interface, service))
            router = ipaddress.ip_address(route['Router'])
            _require(key.endswith(str(router.version)) and not router.is_unspecified
                     and not router.is_loopback and not router.is_multicast)
            routers.append(str(router))
        _require(len(primary) == 1)
        interface, service = primary.pop()
        link = f'State:/Network/Interface/{interface}/Link'
        _require(self._state([link])[link].get('Active') is True)
        wifi = _require(self._send(self.client, b'interfaceWithName:', self._cf(interface)))
        _require(self._decode(self._send(wifi, b'interfaceName')) == interface)
        _require(self._send(wifi, b'powerOn', returns=ct.c_bool))
        _require(self._send(wifi, b'interfaceMode', returns=ct.c_long) == 1)  # Station only.
        # Missing or masked CoreWLAN values are final. No alternate identifier
        # sources, location authorization requests, keychain or fallback probes.
        visible = self._decode(_require(self._send(wifi, b'ssid'), 'wifi_hidden'))
        _require(type(visible) is str and visible.isprintable()
                 and visible.strip().casefold() not in ('', '<redacted>', 'redacted', '<unknown ssid>'),
                 'wifi_hidden')
        raw = self._decode(_require(self._send(wifi, b'ssidData'), 'wifi_hidden'))
        bssid = self._decode(_require(self._send(wifi, b'bssid'), 'wifi_hidden'))
        _require(type(raw) is bytes and 1 <= len(raw) <= 32 and type(bssid) is str, 'wifi_hidden')
        name = raw.decode('utf-8')
        _require(name == visible
                 and bssid.lower().replace('-', ':') not in ('02:00:00:00:00:00', '00:00:00:00:00:00'),
                 'wifi_hidden')
        # An opaque change detector for the current review, never a rule anchor.
        path = hashlib.sha256('\0'.join([service, interface, *routers]).encode('ascii')).digest()
        return name, bssid, path


def snapshot(seq):
    """Internal event plus a transient path binding. No claim about internet or portal access."""
    from .trusted_networks import parse_event

    if sys.platform != 'darwin':
        raise VpnError('unsupported_platform')
    if os.getuid() != os.geteuid() or os.geteuid() == 0 or os.getgid() != os.getegid():
        raise VpnError('ordinary_user_required')
    at, start = time.time(), time.monotonic()
    try:
        with ExitStack() as resources:
            reader = _Reader(resources)
            first = reader.current()
            _require(first == reader.current())
        _require(0 <= time.monotonic() - start <= 8 and 0 <= time.time() - at <= 8)
        name, bssid, path = first
        event = dict(type='snapshot', seq=seq, observed_at=at, medium='wifi',
                     name=name, anchors=[bssid], online=None, captive='unknown')
        parse_event(event)
        return event, path
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, LookupError, OverflowError, AttributeError, ct.ArgumentError):
        raise VpnError('network_ambiguous') from None
