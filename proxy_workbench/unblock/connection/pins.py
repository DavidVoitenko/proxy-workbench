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

from ..nodes.model import UnblockError

#: Seconds for which an answer counts, and those until a name without one is asked again.
FRESH, LOST = 1800.0, 30.0
KEPT, TOGETHER = 20000, 32
_TRANSLATED = ipaddress.ip_network('64:ff9b::/96')

_known, _lock = {}, threading.Lock()        # name -> (until, addresses)


def public(text):
    """Whether this address is a single one of the internet. A group of receivers in the network at home is none, and
    neither is an address that only carries a private one inside.
    """
    address = ipaddress.ip_address(text)
    if address.version == 6:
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


def names(node):
    """The names that the core would look up for this server: its own, and that of the second one for its replies."""
    if node.source == 'personal':
        return ()
    download = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    return tuple(dict.fromkeys(name.rstrip('.').lower() for name in (node.server, download.get('server'))
                               if name and _is_name(name)))


async def _ask(wanted):
    from ..ways.desync import Resolver
    # The resolver of the network answers only while every encrypted one is closed.
    resolver, gate = Resolver(system='closed', mixed=False), asyncio.Semaphore(TOGETHER)

    async def one(name):
        try:
            async with gate:
                return name, await resolver.resolve(name)
        except UnblockError:
            return name, ()
    try:
        return await asyncio.gather(*map(one, wanted))
    finally:
        await resolver.close()


def look(nodes):
    """Those that may go to a core. Blocks while a name is new, so it is never called on an event loop."""
    nodes, now = list(nodes), time.monotonic()
    wanted = {name for node in nodes for name in names(node)}
    with _lock:
        fresh = {name for name in wanted if _known.get(name, (0.0,))[0] > now}
    if missing := sorted(wanted - fresh):
        found = asyncio.run(_ask(missing))
        with _lock:
            for name, addresses in found:
                before = _known.pop(name, (0.0, ()))[1]     # Without an answer now the last good one goes on.
                _known[name] = time.monotonic() + (FRESH if addresses else LOST), addresses or before
            while len(_known) > KEPT:
                del _known[next(iter(_known))]
    known = table(nodes)
    return [node for node in nodes if all(name in known for name in names(node))]


def table(nodes):
    """name -> addresses, as the last look has found them. Nobody is asked."""
    with _lock:
        found = {name: list(_known[name][1]) for node in nodes for name in names(node) if _known.get(name, (0.0, ()))[1]}
        for name in found:                      # What is in use is forgotten last.
            _known[name] = _known.pop(name)
    return found


def forget():
    with _lock:
        _known.clear()
