"""Find the service of a saved Mac proxy by its journal digest, only during restoration."""
from __future__ import annotations

import hashlib
import re
import unicodedata

from .system_proxy import ProxyError


def folded(name):
    if (type(name) is not str or not name or len(name) > 1024
            or any(c in name for c in '\0\r\n')):
        raise ProxyError('ambiguous_service')
    return unicodedata.normalize('NFC', name).casefold()


def services(session):
    api = session.api
    current = session._own(api.SCNetworkSetCopyCurrent(session.prefs))
    items = session._own(api.SCNetworkSetCopyServices(current))
    count = api.CFArrayGetCount(items)
    if not 0 < count <= 512:
        raise ProxyError('ambiguous_service')
    return [api.CFArrayGetValueAtIndex(items, index) for index in range(count)]


class SavedService:
    def __init__(self, digest):
        self.digest = digest

    def matches(self, scope):
        return (type(scope) is str and re.fullmatch('[a-zA-Z0-9_-]{1,128}', scope)
                and hashlib.sha256(scope.encode('ascii')).hexdigest() == self.digest)

    def locate(self, session, primary):
        """Do not follow a reused interface, a service in another location or a split default route."""
        if len(primary) > 1:
            raise ProxyError('ambiguous_service')
        if primary:
            scope, interface = next(iter(primary))
            if self.matches(scope):
                return scope, interface
        api = session.api
        for service in services(session):
            scope = session._scalar(api.SCNetworkServiceGetServiceID(service))
            if not self.matches(scope):
                continue
            device = api.SCNetworkServiceGetInterface(service)
            if device:
                name = session._scalar(api.SCNetworkInterfaceGetBSDName(device))
                if type(name) is str and name and not any(name == dev for _, dev in primary):
                    return scope, name
            break
        raise ProxyError('scope_changed')
