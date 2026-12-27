"""The devices of the home behind this computer: which way each of them went, and what the lists do for them.

Only the container of `vpn/container.py` has it. What was seen stays in the memory of this process for ten minutes: the
address of a device, the way and the time. Which site a connection leads to is dropped before anything arrives here.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import threading
import time

from ..connection.runtime_apart import ours
from ..nodes.model import UnblockError
from ..nodes.profile import DESYNC, STOPPED
from . import rules
from .jobs import action, blocking


KEEP = 600.0                        # seconds that a device stays in the list
EVERY = 10.0                        # seconds between two looks at the connections that go on for long
MOST = 256                          # devices; a home has fewer, and a stranger must not fill the memory
WAYS = ('vpn', 'direct', 'refused')
#: Every outbound of `profile` that is no server. `STOPPED` is our own port that ends what a stranger could read.
_NO_SERVER = {'DIRECT': 'direct', DESYNC: 'direct', 'REJECT': 'refused', 'REJECT-DROP': 'refused', STOPPED: 'refused'}


class Seen:
    """When each device last went each way."""

    def __init__(self, clock=time.monotonic):
        self._clock, self._lock, self._rows = clock, threading.Lock(), {}

    def note(self, address, way, ago=0.0):
        at = self._clock() - ago
        with self._lock:
            row = self._rows.setdefault(address, {})
            row[way] = max(at, row.get(way, at))
            if len(self._rows) > MOST:
                del self._rows[min(self._rows, key=lambda item: max(self._rows[item].values()))]

    def rows(self):
        """[{address, vpn, direct, refused}] with the seconds since then, or None for a way that was not taken."""
        now = self._clock()
        with self._lock:
            self._rows = {address: ways for address, ways in self._rows.items() if now - max(ways.values()) <= KEEP}
            return [dict(address=address, **{way: round(now - ways[way]) if way in ways and now - ways[way] <= KEEP else None
                                             for way in WAYS}) for address, ways in sorted(self._rows.items(), key=_order)]


def _order(item):
    address = ipaddress.ip_address(item[0])
    return address.version, int(address)


class Home:
    """`Service.home`. `gate` is the wall of the gateway, see `runtime_apart`; it also knows whom it has refused."""

    def __init__(self, service, folder, *, gate=None, kids=False, ads=False):
        self._service, self.gate, self.kids, self.ads = service, gate, bool(kids), bool(ads)
        self.names = rules.Names(folder, 'kids', rules.KIDS, below=True)
        self.seen, self._due, self._task = Seen(), 0.0, None

    def arrived(self, visit):
        """Called for each new connection, from the thread that hears of it."""
        if not ours(visit.source):
            self.seen.note(visit.source, _NO_SERVER.get(visit.way, 'vpn'))

    def look(self):
        """What goes on for long announces itself only once, and the wall says nothing by itself. Blocks."""
        session = self._service.connection.session
        with suppress(UnblockError):
            for visit in session.visits() if session is not None else ():
                if _NO_SERVER.get(visit.way) != 'refused':      # Such a one is over already, and `arrived` has heard of it.
                    self.arrived(visit)
        with suppress(OSError):
            for address, ago in (self.gate.refused() if self.gate is not None else {}).items():
                self.seen.note(address, 'refused', ago)

    def tick(self):
        """Once a second."""
        if time.monotonic() >= self._due and (self._task is None or self._task.done()):
            self._due = time.monotonic() + EVERY
            self._task = asyncio.ensure_future(blocking(self.look))

    def view(self):
        """For the page and the commands of the container. No names of servers and no sites."""
        self.look()
        service = self._service
        connection, truth = service.connection, service.truth
        shown, session = connection.view(), connection.session
        current, on = shown['current'] or {}, shown['phase'] == 'connected'
        country = None
        if on and current:
            from .countries import of
            with suppress(UnblockError):
                country = of(service, service.find(current['id']))
        udp = truth.view() if on else {}
        return dict(
            phase=shown['phase'], country=country or None, delay=current.get('latency_ms') if on else None,
            udp=udp.get('calls'), udp_delay=(udp.get('calls_loss') or {}).get('delay_ms'),
            spared=session is not None and session.spared, card=session is not None and session.whole, tells=self.gate is not None and self.gate.tells,
            ads=len(service.names.rows()) if self.ads else None,
            kids=len(self.names.rows()) if self.kids else None, devices=self.seen.rows())


@action('home.view')
def home_view(service):
    if service.home is None:
        raise UnblockError('not_running')
    return service.home.view()
