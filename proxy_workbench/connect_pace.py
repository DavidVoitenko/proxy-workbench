"""Find how many new connections a second this network carries without losing them.

A home router or a provider lets only so many new connections through. Above
that it drops them or refuses them itself. A quick check then calls live
proxies dead, and every other program of this computer loses the internet too.

The proxies that have answered twice are the witnesses. While they keep
answering, the pace grows. When most of them fall silent at once, the network is
at fault: new connections stop until they answer again, the pace is halved, and
what seemed dead meanwhile is tried once more.
"""
from __future__ import annotations

import asyncio
import ipaddress
import random
import time
from collections import deque

START_RATE = 45.0
#: On one home line half of all other connections were lost at 100 a second,
#: and none in the first half a minute at 75. Looking for the limit up there
#: cuts off every other program each time, so do not go that far.
MOST_RATE = 75.0
#: Nothing is won below this. A jam that lasts at this pace is somebody else's.
LEAST_RATE = 15.0
#: Wait this long between two looks at the network.
ROUND_S = 0.7
#: How long one proxy that has already answered may take to answer again.
WITNESS_TIMEOUT_S = 2.0
#: Ask this many at once, and judge only with a few more to choose from.
ASKED = 4
WITNESSES = 6
#: Give up on witnesses that stay silent with no new connections at all.
RECOVERY_S = 5.0
#: At the least pace connections go on meanwhile, so wait longer.
PATIENCE_S = 30.0
RETRIES = 3


def passes_router(proxy):
    """Whether a connection to this address leaves the local network."""
    host = proxy.partition('://')[2].rpartition(':')[0].strip('[]')
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


class ConnectPace:
    def __init__(self, reach, *, start=START_RATE, clock=time.monotonic):
        self.rate = float(start)
        self.losses = 0
        self._reach = reach
        self._clock = clock
        self._next = 0.0
        self._limited = False
        self._knee = None
        self._turn = asyncio.Lock()
        self._open = asyncio.Event()
        self._open.set()
        # A proxy that answered once may serve one client at a time or be gone
        # already. It has a say only after a second answer.
        self._recent = deque(maxlen=64)
        self._witnesses = deque(maxlen=64)
        self._round = None
        self._good_from = self._ended = self._bad_until = float('-inf')
        self._silent_from = None

    def spent(self, count=1):
        """Count connections opened by the checks themselves."""
        self._next = max(self._clock(), self._next) + count / self.rate

    async def turn(self, stopped=None):
        """Wait until one more connection fits, in the order of asking.

        Hundreds may wait here. Once ``stopped()`` is true they all leave at once.
        """
        async with self._turn:
            while stopped is None or not stopped():
                await self._open.wait()
                delay = self._next - self._clock()
                if delay <= 0:
                    break
                self._limited = True
                await asyncio.sleep(min(delay, 0.25))
            self.spent()

    async def opened(self):
        """A request of a check goes ahead of the queue, but not into a jam."""
        await self._open.wait()
        self.spent()

    def lost_since(self, started):
        """What is already known about the time since ``started``, without a wait."""
        return self._bad_until >= started

    def answered(self, proxy):
        if proxy not in self._witnesses and proxy not in self._recent:
            self._recent.append(proxy)

    async def lost(self, started):
        """Whether the network itself may have lost a connection begun at ``started``."""
        while True:
            if self.lost_since(started):
                return True
            if self._good_from >= started or not (self._recent or self._witnesses):
                return False
            if self._round is None or self._round.done():
                self._round = asyncio.ensure_future(self._look())
            await asyncio.shield(self._round)

    async def _look(self):
        await asyncio.sleep(max(0.0, self._ended + ROUND_S - self._clock()))
        began = self._clock()
        await self._try_recent()
        judged = len(self._witnesses) >= WITNESSES
        good = await self._witnesses_answer()
        self._ended = self._clock()
        if good:
            self._good_from = began
            self._silent_from = None
            if self._limited and judged:
                # Quickly to the pace of the last loss, slowly beyond it.
                near = self._knee is not None and self.rate > 0.7 * self._knee
                self.rate = min(MOST_RATE, self.rate * (1.02 if near else 1.25))
            self._limited = False
            return
        self.losses += 1
        self._bad_until = self._ended
        if self._silent_from is None:
            self._silent_from = began
        if self.rate <= LEAST_RATE:
            if self._ended - self._silent_from >= PATIENCE_S:
                # Every dead address would be tried four times for nothing.
                self._witnesses.clear()
            return
        self._knee = self.rate
        self.rate = max(LEAST_RATE, self.rate / 2)
        self._open.clear()
        try:
            while not good and self._clock() < began + RECOVERY_S:
                self._bad_until = self._clock()
                await asyncio.sleep(ROUND_S)
                good = await self._witnesses_answer()
            if not good:
                # They may have closed for good. Go on slowly and find others.
                self._witnesses.clear()
        finally:
            self._bad_until = self._ended = self._clock()
            self._next = max(self._next, self._ended)
            self._open.set()

    async def _try_recent(self):
        names = [self._recent.popleft() for _ in range(min(ASKED, len(self._recent)))]
        for name, alive in zip(names, await asyncio.gather(*map(self._ask, names))):
            if alive:
                self._witnesses.append(name)

    async def _witnesses_answer(self):
        """Whether the witnesses answer as usual. Too few of them prove nothing."""
        if len(self._witnesses) < WITNESSES:
            return True
        names = random.sample(tuple(self._witnesses), min(2 * ASKED, len(self._witnesses)))
        asked = answered = 0
        silent = []
        while names:
            part, names = names[:ASKED], names[ASKED:]
            for name, alive in zip(part, await asyncio.gather(*map(self._ask, part))):
                asked += 1
                answered += alive
                if not alive:
                    silent.append(name)
            if answered * 4 >= asked * 3 or answered * 4 <= asked:
                break
        good = answered * 2 > asked
        if good:
            for name in silent:
                if name in self._witnesses:
                    self._witnesses.remove(name)
        return good

    async def _ask(self, proxy):
        try:
            return bool(await self._reach(proxy, WITNESS_TIMEOUT_S))
        except OSError:
            return False
