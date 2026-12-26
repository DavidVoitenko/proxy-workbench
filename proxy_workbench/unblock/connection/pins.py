"""Where the names of strangers' servers lead, known before any core gets them.

A public list can name a server that stands anywhere, also a name whose address is the printer at home. The writing does
not show that, and the core would look the name up by itself and connect. So every name of a stranger's server is
looked up here first. One that leads into a private network, or nowhere, does not get into a core at all. The others get
there together with their addresses: the core takes those from its own `hosts` table and asks nobody, so an answer that
changes a moment later changes nothing.

A server that the person has added himself may be anywhere, also in his own network. Nothing is looked up for it.
"""
from __future__ import annotations

import asyncio
import ipaddress
import threading
import time
from urllib.parse import urlsplit

from ..nodes.model import UnblockError

#: Seconds for which an answer counts, and those until a name without one is asked again.
FRESH, LOST = 1800.0, 30.0
KEPT, TOGETHER = 20000, 32
#: Seconds for the names of a list where enough servers are ready without the rest. A dead name takes much longer.
PATIENCE = 0.4
_TRANSLATED = ipaddress.ip_network('64:ff9b::/96')
_LOCAL_TRANSLATED = ipaddress.ip_network('64:ff9b:1::/48')
_TEST_NETS = tuple(map(ipaddress.ip_network, ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24')))

_known, _lock = {}, threading.Lock()        # name -> (until, addresses)


def public(text):
    """Whether this address is a single one of the internet. A group of receivers in the network at home is none, and
    neither is an address that only carries a private one inside.
    """
    address = ipaddress.ip_address(text)
    if address.version == 6:
        if address in _LOCAL_TRANSLATED:
            return False
        inside = address.ipv4_mapped or address.sixtofour or (
            ipaddress.ip_address(int(address) & 0xffffffff) if address in _TRANSLATED else None)
        if inside is not None:
            return public(str(inside))
    return address.is_global and not address.is_multicast


def _is_name(text):
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return True
    return False


def dial_hosts(node):
    """Every host the core can dial for this server: its own, XHTTP download, and Hysteria2 realm endpoints."""
    hosts = [node.server]
    download = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    if download.get('server'):
        hosts.append(download['server'])
    realm = node.options.get('realm-opts') or {}
    if realm.get('enable'):
        url = realm.get('server-url') or ''
        try:
            if parsed_host := urlsplit(url).hostname:
                hosts.append(parsed_host)
        except ValueError:
            hosts.append(url)
        for stun in realm.get('stun-servers') or ():
            try:
                if parsed_host := urlsplit(f'//{stun}').hostname:
                    hosts.append(parsed_host)
            except ValueError:
                hosts.append(str(stun))
    return tuple(dict.fromkeys(h.rstrip('.').lower() for h in hosts if h))


def _literal_allowed(text):
    if public(text):
        return True
    address = ipaddress.ip_address(text)
    return address.version == 4 and any(address in net for net in _TEST_NETS)


def _literals_ok(node):
    if node.source == 'personal':
        return True
    return all(_literal_allowed(h) for h in dial_hosts(node) if not _is_name(h))


def names(node):
    """The names that the core would look up for this server: its own, and any secondary endpoints."""
    if node.source == 'personal':
        return ()
    return tuple(h for h in dial_hosts(node) if _is_name(h))


def scope(options):
    """Keep earlier answers from the system or another operator out of a guarded session."""
    if not getattr(options, 'dns_guard', False):
        return {}
    from ..nodes.profile import resolver
    return {'encrypted': tuple(map(resolver, options.dns))}


def _key(name, encrypted):
    return (encrypted, name) if encrypted else name


def _resolver(encrypted):
    from ..ways.desync import DnsServer, Resolver
    if not encrypted:
        return Resolver(system='closed', mixed=False)
    servers = []
    for item in encrypted:
        # The preflight client speaks HTTP/1.1 or TLS. Quad9 requires HTTP/2 for DoH.
        use_tls = item.scheme in ('tls', 'quic') or item.host in (
            '9.9.9.9', '149.112.112.112', '2620:fe::fe', '2620:fe::9')
        port = 853 if use_tls and item.scheme in ('https', 'h3') else item.port
        servers.append(DnsServer(item.host, kind='dot' if use_tls else 'doh', port=port))
    return Resolver(servers, system=False, mixed=False)


async def _ask(wanted, enough=None, encrypted=()):
    """(name, addresses) of each. `enough` gets the names that lead somewhere and tells whether the others may wait."""
    resolver, gate = _resolver(encrypted), asyncio.Semaphore(TOGETHER)

    async def one(name):
        try:
            async with gate:
                return name, await resolver.resolve(name)
        except UnblockError:
            return name, ()
    tasks = [asyncio.ensure_future(one(name)) for name in wanted]
    try:
        done, late = await asyncio.wait(tasks, timeout=None if enough is None else PATIENCE)
        if late and not enough({name for name, addresses in (task.result() for task in done) if addresses}):
            done, late = await asyncio.wait(tasks)
        return [task.result() for task in tasks if task in done]
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await resolver.close()


def look(nodes, enough=0, *, encrypted=()):
    """Those that may go to a core. Blocks while a name is new, so it is never called on an event loop.

    `enough`: with so many servers ready nobody waits for the names of the rest, see `unasked`.
    """
    nodes, now = list(nodes), time.monotonic()
    wanted = {name for node in nodes for name in names(node)}
    with _lock:
        fresh = {name for name in wanted if _known.get(_key(name, encrypted), (0.0,))[0] > now}
    if missing := sorted(wanted - fresh):
        def ready(found):
            return sum(found.union(fresh).issuperset(names(node)) for node in nodes) >= enough
        found = asyncio.run(_ask(missing, ready if enough else None, encrypted))
        with _lock:
            for name, addresses in found:
                key = _key(name, encrypted)
                before = _known.pop(key, (0.0, ()))[1]     # Without an answer now the last good one goes on.
                _known[key] = time.monotonic() + (FRESH if addresses else LOST), addresses or before
            while len(_known) > KEPT:
                del _known[next(iter(_known))]
    known = table(nodes, encrypted=encrypted)
    return [node for node in nodes if _literals_ok(node) and all(name in known for name in names(node))]


def unasked(node, *, encrypted=()):
    """Whether a name of this server never had an answer, not even that it leads nowhere."""
    with _lock:
        return any(_key(name, encrypted) not in _known for name in names(node))


def table(nodes, *, encrypted=()):
    """name -> addresses, as the last look has found them. Nobody is asked."""
    with _lock:
        found = {name: list(row[1]) for node in nodes for name in names(node)
                 if (row := _known.get(_key(name, encrypted))) and row[1]}
        for name in found:                      # What is in use is forgotten last.
            key = _key(name, encrypted)
            _known[key] = _known.pop(key)
    return found


def forget():
    with _lock:
        _known.clear()
