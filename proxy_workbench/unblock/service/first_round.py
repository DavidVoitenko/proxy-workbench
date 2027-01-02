"""The first round of a search on a slow line: all servers greet at once, and the pages come one server after another.

A server counts when every needed site opens through it, and each of these visits loads 40 KB, because some networks stop
a connection after the first kilobytes. Twelve servers at once are three megabytes. On a phone line of 2 Mbit/s all of
them were ready after twelve seconds, although any single one needs one.

Nothing is left out here and nothing counts that did not count before. Every server still has to show every site. Only
the order of the bytes is another one: the first server that has greeted a site loads its pages, and the others wait with
their greetings done. When it fails the next one goes on at once, and when it takes long the next one begins beside it,
so a server that is quick to answer and slow to load holds up nobody.
"""
from __future__ import annotations

import asyncio
import threading
import time


#: Seconds until the next server loads beside the ones before: as long as the greeting took, within these limits. Pages
#: of a good server need about as long as its greetings.
LEAST, MOST = .5, 2.0
#: Seconds for servers that worked here before. When not one of them has greeted by then the others begin. A greeting takes
#: less than the whole answer that was measured then, so for a known server the wait is `SLOWER` times that answer.
SILENT, SOON, SLOWER = 2.5, 1.0, 1.5


def patience(checks):
    """Seconds for the first greeting of these servers, by the last check of each: dict(ok, delay in ms) or None."""
    delays = [check['delay'] for check in checks if check and check.get('ok') and type(check.get('delay')) is int]
    return min(SILENT, max(SOON, SLOWER * min(delays) / 1000)) if delays else SILENT


class Turns:
    """Who may load pages now. The servers of one look are in threads of their own, each with a loop of its own."""

    def __init__(self, clock=time.monotonic, *, greeted=None):
        self._clock, self._lock, self._greeted = clock, threading.Lock(), greeted
        self._began = clock()
        self._loading, self._waiting = {}, []   # key -> since when; (key, loop, future) in the order of the greetings
        self._over, self._last = set(), None
        self._pause = MOST

    def paced(self, network, key):
        """The same way to the sites. What comes after the greeting waits for the turn of this server."""
        greet = getattr(network, '_handshake', None)
        if greet is None:                       # A network that is only a script.
            return network

        async def handshake(*args, **options):
            found = await greet(*args, **options)
            if found == 'ok':                   # Everything else is an answer already.
                if self._greeted is not None:
                    self._greeted()
                await self.turn(key)
            return found
        network._handshake = handshake
        return network

    def _let_in(self, key):
        self._loading[key] = self._last = self._clock()

    async def turn(self, key):
        """Return when this server may load. Its other visits go with the first one."""
        loop = asyncio.get_running_loop()
        with self._lock:
            if key in self._loading or key in self._over:
                return
            if self._last is None:
                self._pause = min(MOST, max(LEAST, self._clock() - self._began))
            if not self._loading:
                return self._let_in(key)
            place = next((item for item in self._waiting if item[0] == key), None)
            if place is None:
                place = key, loop, loop.create_future()
                self._waiting.append(place)
        while not place[2].done():
            with self._lock:
                left = self._last + self._pause - self._clock()
                if left <= 0 and self._waiting and self._waiting[0] is place:
                    self._waiting.remove(place)
                    self._let_in(key)
                    place[2].done() or place[2].set_result(None)
                    return
            # Whoever is not the next one looks again a little later, when the one before him has gone on.
            await asyncio.wait({place[2]}, timeout=max(.02, left))

    def over(self, key):
        """This server has shown what it can, or has failed. The next one goes on."""
        with self._lock:
            self._over.add(key)
            self._loading.pop(key, None)
            gone = [item for item in self._waiting if item[0] == key]
            self._waiting = [item for item in self._waiting if item[0] != key]
            if not self._loading and self._waiting:
                gone.append(following := self._waiting.pop(0))
                self._let_in(following[0])
        for _, loop, future in gone:
            _wake(loop, future)


def _wake(loop, future):
    def done():
        if not future.done():
            future.set_result(None)
    try:
        loop.call_soon_threadsafe(done)
    except RuntimeError:                        # The look at that server has ended meanwhile.
        pass
