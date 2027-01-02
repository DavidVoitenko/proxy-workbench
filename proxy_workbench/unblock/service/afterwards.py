"""What a quick start has put off: the public lists, read once the person has his page.

A search that finds a server at once needs no list. It used to download them all the same and threw them away at the
moment of success, and on a slow line they took the time of the first page. But the lists are the servers of tomorrow,
and the first one of a quick start has nobody beside it. So they come now: some seconds later, through the connection,
and twice a day at most. After that the ordinary look at the connection finds its spare servers there.
"""
from __future__ import annotations

from contextlib import suppress
import time

from ..nodes.model import UnblockError
from .jobs import blocking


#: A reading that has brought fewer servers than this does not count, and one older than this is too old.
FEW, OLD = 30, 12 * 3600
#: Seconds until the next try when no list has answered.
AGAIN = 1800.0
#: Seconds of a connection before that. The person opens his first pages in them.
SETTLED = 20.0


def read(service, nodes):
    """Somebody has read the lists. Some of them are always silent, and that is no reason to ask all of them again."""
    if len(nodes) >= FEW:
        with suppress(UnblockError):
            service.private.set(lists_read=int(time.time()))


def due(service, now=None):
    """Whether the lists were not read lately, and this connection may do it."""
    now, connection, settings = time.time() if now is None else now, service.connection, service.connection.settings
    if (service.auto.running or not connection.steady() or service.auto.way not in ('public', 'reserve')
            or service.limits() or not settings.get('allow_public')
            or any(settings.get(name) for name in ('weak_link', 'strict_network', 'country', 'pairs', 'game_mode'))):
        return False
    return not 0 <= now - service.private.get('lists_read', 0) < OLD


class Afterwards:
    """One reading at a time, and none soon after one in vain."""

    def __init__(self, service):
        self._service, self._next = service, 0.0
        self._since = None, 0.0                 # (session, when it was seen first)

    async def tick(self):
        """Called every few seconds."""
        service, now = self._service, time.monotonic()
        session = service.connection.session
        if session is not self._since[0]:
            self._since = session, now
        if session is None or now < max(self._next, self._since[1] + SETTLED) or not await blocking(due, service):
            return False
        self._next = time.monotonic() + AGAIN
        from proxy_workbench.delivery import fallback_sources
        from ..nodes import opens, public_nodes
        from . import countries
        from .steps import LISTED
        away = await blocking(countries._banned_keys, service)
        with (public_nodes.seeded(service.spread_seed()), opens.with_opens(service.opens),
              public_nodes.with_fallback(fallback_sources.list_backup_roots(service.data))):
            # `strict`: nobody waits for this, so it never goes past the connection.
            found = await public_nodes.collect(service.fetch(partial=True, strict=True), consent=True, limit=LISTED, exclude=away)
        fallback_sources.record_collected_lists(service.data, found.reports)
        if service.connection.session is not session or service.auto.running:
            return False                        # A new search has lists of its own.
        stay = await blocking(countries.kept, service)
        await blocking(service.store.save_public, [*stay, *found.nodes], replace=found.complete)
        read(service, found.nodes)
        service.sites.soon(1)                   # The look at the sites also finds the spare servers, when there are too few.
        return True
