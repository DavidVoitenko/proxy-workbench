"""Notice that the network next to this computer refuses new connections, and wait instead of blaming the proxies.

Home routers and providers allow only so many new connections. Above that they answer for the other side with a
refusal within a few hops. On a real line one address in thirteen refused at 20 new connections a second and two of
three at 200, so a fast search threw away most of the proxies that work. A refusal therefore counts only while the
share of refusals is an ordinary one, or when going slowly has not changed it: then the servers themselves refuse,
or a firewall does, and waiting would only cost minutes.
"""
from __future__ import annotations

import asyncio
from collections import deque
import time


WINDOW = 40                 # the last answers that are looked at
CROWDED = .45               # so many of them refused: that is this network, not forty servers
SETTLE = .4                 # seconds a refusal waits to learn whether others were refused too
PAUSE = .5
SLOWEST, FASTEST = 25.0, 2000.0
TRIES = 3
VAIN = 3                    # so many times in a row slowing down to the slowest did not help


class ConnectionPace:
    """Shared by all checks of one run. `attempt()` says True, False or None for "refused".

    A refusal is tried again when others were refused at the same time.
    """

    def __init__(self, clock=time.monotonic, sleep=asyncio.sleep):
        self._clock, self._sleep = clock, sleep
        self._recent, self._starts = deque(maxlen=WINDOW), deque(maxlen=200)
        self._next = self._until = 0.0
        self.crowded_at, self.pauses, self.rate = None, 0, None
        self._vain, self.off = 0, False

    async def _turn(self, check):
        """Wait for a turn and return when it came. `check` raises when the run has ended meanwhile."""
        while True:
            now = self._clock()
            due = max(now, self._until)
            if self.rate is not None:
                due = max(due, self._next)
                self._next = due + 1 / self.rate
                self.rate += .05                        # a twentieth faster each second
                if self.rate > FASTEST:
                    self.rate = None
            while (now := self._clock()) < due and not self.off:
                await self._sleep(min(1, due - now))
                check()
            if now >= self._until or self.off:          # Otherwise a new pause began in the meantime.
                self._starts.append(now)
                return now

    def _speed(self, now):
        """New connections a second just before `now`."""
        first = next((at for at in self._starts if now - at <= 2), now)
        count = sum(at >= first for at in self._starts)
        return count / max(.5, now - first)

    def _note(self, refused, began):
        if self.off or self.crowded_at is not None and began <= self.crowded_at:
            return                                  # It began before the pause and says nothing new.
        self._recent.append(refused)
        if len(self._recent) < WINDOW:
            return
        if sum(self._recent) < CROWDED * WINDOW:
            self._vain = 0
            return
        self._vain = self._vain + 1 if self.rate is not None and self.rate < SLOWEST + 5 else 0
        if self._vain == VAIN:
            self.off, self.rate, self.crowded_at = True, None, None
            return
        now = self._clock()
        # What got through is what the line carries. Going faster brings only refusals.
        through = 1.1 * (1 - sum(self._recent) / WINDOW) * self._speed(now)
        self.rate = max(SLOWEST, min(through, self.rate or FASTEST))
        self.crowded_at = now
        self._until = self._next = now + PAUSE
        self.pauses += 1
        self._recent.clear()

    async def connect(self, attempt, check=lambda: None):
        for left in reversed(range(TRIES)):
            began = await self._turn(check)
            answer = await attempt()
            self._note(answer is None, began)
            if answer is not None:
                return answer
            await self._sleep(SETTLE)
            if not left or self.crowded_at is None or self.crowded_at < began - SETTLE:
                return False                        # The server itself refused.
        return False
