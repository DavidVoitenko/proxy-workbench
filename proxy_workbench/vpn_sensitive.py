"""Private, local suffixes requiring profile-bound VPN admission. No DNS or catalog downloads."""
from __future__ import annotations

import unicodedata

from . import route_policy


CATEGORIES = frozenset(('mail', 'finance', 'accounts', 'passwords', 'government', 'health', 'crypto', 'organization'))
MAX_DOMAINS = 1024


def _name(value):
    if type(value) is not str or not 1 <= len(value) <= 254:
        raise ValueError
    labels = unicodedata.normalize('NFC', value.lower()).removesuffix('.').split('.')
    if len(labels) < 2:
        raise ValueError
    canonical = []
    for label in labels:
        # Keep only unambiguous IDNA round trips. In particular, do not
        # silently map a Unicode label to a different ASCII name.
        encoded = label.encode('idna')
        decoded = encoded.decode('idna')
        if (not label or b'.' in encoded or decoded.encode('idna') != encoded
                or (not label.isascii() and decoded != label)):
            raise ValueError
        canonical.append(encoded.decode('ascii'))
    host = route_policy._host('.'.join(canonical))
    if type(host) is not str:
        raise ValueError
    return host


def parse(groups):
    """Produce canonical groups for the policy hash and an immutable lookup."""
    if type(groups) is not dict or not groups or groups.keys() - CATEGORIES:
        raise ValueError
    canonical, seen = {}, set()
    for category, names in groups.items():
        if type(names) is not list or not names or len(seen) + len(names) > MAX_DOMAINS:
            raise ValueError
        domains = sorted(_name(name) for name in names)
        if len(set(domains)) != len(domains) or seen.intersection(domains):
            raise ValueError
        seen.update(domains)
        canonical[category] = domains
    return canonical, frozenset(seen)


def matches(host, domains):
    """Match the canonical ASCII host from route_policy at whole-label boundaries."""
    while host:
        if host in domains:
            return True
        host = host.partition('.')[2]
    return False
