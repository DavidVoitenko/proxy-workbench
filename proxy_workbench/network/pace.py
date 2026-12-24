"""One pace of new connections for the whole application, chosen by what this network takes.

Two things have an end. A home router keeps a row for every connection that passes it: 512 rows in an old one, tens
of thousands in a good one, and an address that never answers holds its row for about two minutes after we have
given up on it. And a router or a provider lets only so many new connections through in a second: on a real line
60 a second lost one in eleven, 80 lost four in ten and 200 two of three. Above either limit everybody at home is
refused or waits in vain, and a fast check calls living proxies dead.

So there is an account of the rows we have left behind, and a rate. Both rise while addresses answer: rows only as
fast as others come back, the rate quickly up to the last loss and slowly beyond it. Signs of trouble are a refusal
faster than the way out, far more refusals than usual, and far fewer answers than usual. Then the witnesses are
asked, addresses that have answered twice. If most of them are silent, new connections stop until they answer again
and go on slower. What failed at such a moment says nothing about the address: `lost` tells so, and it is asked again.
If the witnesses are well, the many refusals come from the addresses themselves, and nobody waits for them any more.
Addresses inside the home pass no router. For them nothing here waits or counts.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from concurrent.futures import Future
from contextlib import asynccontextmanager, contextmanager, suppress
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import socket
import struct
import threading
import time
from weakref import WeakKeyDictionary

from .pace_line import (
    LINGER, _later, _numeric, answer_time, attempt_of as attempt_of, knock, outside, proxy_outside as proxy_outside,
    surroundings,
)


#: Seconds that a row stays: after an attempt without an answer or an ordinary end, and after a reset (Linux).
SILENT, RESET = 120.0, 10.0
#: Rows without any knowledge of this router. An old one with 1024 keeps a third of them for the family.
START, LEAST = 600, 120
#: No table is smaller. Below it a loss is never taken for a full one.
SMALLEST = 300
#: New connections per second. The half-open ones follow from it: a silent address is given up after 2 or 3 seconds.
RATE, RATE_LEAST, RATE_MOST = 45.0, 15.0, 75.0       # Above 75 a home line lost half of what others at home began.
#: Quickly up to this part of the rate that got through at the last loss, slowly beyond it. Seconds between two steps.
KNEE, FAST, SLOW, STEP, LONG = .8, 1.25, 1.06, 1.0, 3.0
#: While the person's own connection is on, on battery, or in a network paid by volume.
QUIET = dict(room=400, rate=12.0, half=24)
#: Rise only when this many rows come back within `RESET` seconds.
RETURNING = 20
REPEATS, KEPT_S = 3, 7 * 86400
#: Whoever answers does it within `SOON` seconds. So many of the last attempts are compared with the usual share.
SOON, WINDOW, FEWER, REFUSED = .7, 40, .5, .45
#: Ask so many witnesses, and believe them when this part is lost, or half of fewer. One alone has no say.
ASKED, LOST = 8, .3
#: They answer everywhere and always, so they are asked first whether this line keeps up. A connection is opened and
#: closed at once, and nothing is sent. Asked only when many connections are made, see `WATCHED`.
CONTROL = tuple((host, port) for port in (443, 853) for host in ('1.1.1.1', '8.8.8.8', '1.0.0.1', '8.8.4.4'))
#: A smaller loss shows only in several looks: more than LIGHT of the last SURE questions. The pace then goes back to
#: what gets through and stays there for HOLD seconds. While it is fast there is a look every GLANCE seconds.
#: The addresses of `CONTROL` never refuse by themselves, so two refusals are enough.
LIGHT, SURE, HOLD, GLANCE = .1, 40, 300.0, 2.0
#: Seconds between two looks. A line that is well again at one of the first `BRIEFLY` looks was too fast and not full.
ROUND, BRIEFLY = .5, 2
#: Give up on witnesses that stay silent with no new connections at all.
PATIENCE = 45.0
#: From this rate on a refusal is asked once more: some come from the line, and nobody can tell which.
DOUBT, SETTLE = 30.0, 1.0
#: A few connections cannot fill anything. From this number on the router and the battery are watched.
WATCHED = 20
_SLOTS, _ROW = 64, struct.Struct('<IddddB')         # pid, time, rows, half-open, speed, flags
_QUIET, _FULL, _URGENT = 1, 2, 4


class Pace:
    """Used by every thread and loop of the process. `threads` off answers the witnesses in place, for a test."""

    def __init__(self, clock=time.monotonic, sleep=asyncio.sleep, threads=True):
        self._clock, self._sleep, self._threads = clock, sleep, threads
        self._lock, self._turns = threading.RLock(), WeakKeyDictionary()
        self._folder = self._slot = self._watcher = None
        self._shared, self._own_salt = float('-inf'), secrets.token_hex(16)
        self._forget()

    def _forget(self):
        """Another network has another router."""
        self.half, self.open, self._ends = 0, 0, {SILENT: deque(), RESET: deque()}
        self.room, self.rate, self.proven, self.limit, self.knee = float(START), RATE, 0, None, None
        self.quiet_here = self.quiet_there = self.quiet_power = False
        self.full = False                               # Nothing gets through at this moment.
        self.falls = self._count = 0
        self._troubles = deque(maxlen=16)               # [from, to] of such moments. `to` is None in the present one.
        self._next = self._proof = self._raised = self._faster = self._asked = float('-inf')
        self._good, self._near = OrderedDict(), deque(maxlen=8)         # {address: how often it has answered}
        self._last, self._usual, self._starts = deque(maxlen=WINDOW), dict(all=0, refused=0, answered=0), OrderedDict()
        self._speeds, self._again, self._accepted, self._fell = deque(maxlen=900), 0.0, 0.0, None
        self._looks, self._fell_before = 0, None
        self._control, self._sure, self._held = list(CONTROL), False, float('-inf')
        self._few, self._refused = deque(maxlen=SURE // ASKED), 0.0     # The witnesses that were lost or refused.
        self._guess = None                              # when `limit` was only concluded and not told by the router
        self._others = 0.0, 0, False                    # rows, half-open and "full" of the other processes
        self._beside = 0.0                              # their new connections a second
        # The traffic of the person, which is counted above as well: rows that stay, half-open, open, latest beginnings.
        self._own, self._own_half, self._own_open, self._own_began = deque(), 0, 0, deque()
        self._urgent_at, self._urgent_there = float('-inf'), False      # Somebody waits, here or in another process.
        self._looking, self._gateway, self._answers = None, None, deque(maxlen=3)
        self._best, self._router, self._used_at = None, None, float('-inf')

    # The account

    def _rows(self, now):
        for row in self._ends.values():
            while row and row[0] <= now:
                row.popleft()
        return self.open + self.half + sum(map(len, self._ends.values()))

    def _own_rows(self, now):
        while self._own and self._own[0] <= now:
            self._own.popleft()
        while self._own_began and self._own_began[0] <= now - 2:
            self._own_began.popleft()
        return self._own_half + self._own_open + len(self._own)

    def begin(self, own=False):
        """A connection to the outside starts now. Returns its time for `end` and `lost`.

        `own` is the traffic of the person. It never waits, and the checks take less then, but never nothing.
        """
        with self._lock:
            self.half += 1
            self._count += 1
            self._used_at = now = self._clock()
            while now in self._starts:          # The clock of Windows makes steps of 16 ms.
                now += 1e-6
            if own:
                self._own_half += 1
                self._own_began.append(now)
            else:
                self._starts[now] = 'silent'
            self._speeds.append(now)
        self._watch()
        return now

    def end(self, began, how, address=None, own=False):
        """How it went: `open`, `refused`, `silent` or `ended`. True when it was the router that refused."""
        with self._lock:
            now, near = self._clock(), False
            self.half -= 1
            if own:
                self._own_half -= 1
                self._own_open += how == 'open'
                if how != 'open':
                    self._own.append(now + SILENT)
            if how == 'open':
                self.open += 1
                if address:
                    self._answered(address)
            elif how == 'refused':
                # An answer that is faster than the way to the internet comes from the router itself.
                near = now - began <= self.nearness
                if near:
                    self._near.append(now)
                else:
                    self._ends[RESET].append(now + RESET)
            else:
                self._ends[SILENT].append(now + SILENT)
            # An address that is known to refuse by itself has let the connection pass the line as well.
            if how == 'open' or how == 'refused' and not near and self._accepted > REFUSED:
                self._proof = max(self._proof, began)
            if how == 'ended' and now - began < SOON:       # Cancelled so early, it says nothing.
                self._starts.pop(began, None)
            elif began in self._starts:
                self._starts[began] = 'silent' if how == 'ended' else how
            return near

    def closed(self, reset=True, own=False):
        with self._lock:
            self.open -= 1
            if own:
                self._own_open -= 1
                self._own.append(self._clock() + SILENT)
            life = RESET if reset else SILENT
            self._ends[life].append(self._clock() + life)

    def _answered(self, address):
        self._good[address] = self._good.get(address, 0) + 1
        self._good.move_to_end(address)
        while len(self._good) > 64:
            self._good.popitem(last=False)

    @property
    def nearness(self):
        return .006 if self._best is None else min(.02, 2 * self._best + .003)

    @property
    def quiet(self):
        return self.quiet_here or self.quiet_there or self.quiet_power

    @property
    def speed(self):
        """New connections a second just now."""
        with self._lock:                        # Other threads add their beginnings at this very moment.
            now = self._clock()
            recent = list(_later(self._speeds, now - 2))
        return len(recent) / max(.5, now - recent[-1]) if recent else 0.0

    # The signs

    def _ripe(self):
        """Move the attempts that have had time to answer into the window."""
        ripe = self._clock() - SOON
        while self._starts and next(iter(self._starts)) <= ripe:
            how = self._starts.popitem(last=False)[1]
            self._last.append(how)
            usual = self._usual
            usual['all'] += 1
            usual['refused'] += how == 'refused'
            usual['answered'] += how != 'silent'
            if usual['all'] >= 1000:            # The present list counts more than an earlier one.
                self._usual = {name: count / 2 for name, count in usual.items()}

    def _share(self, *kinds):
        return sum(how in kinds for how in self._last) / WINDOW

    @property
    def strange(self):
        """Far more refusals or far fewer answers than usual. The addresses have nothing in common but this line."""
        with self._lock:
            self._ripe()
            count, usual = self._usual['all'], self._usual
            if len(self._last) < WINDOW:
                return False
            refused = self._share('refused')
            if refused < self._accepted / 2:
                self._accepted = refused  # Another list, whose addresses do not refuse by themselves.
            if refused > max(REFUSED, 1.5 * self._accepted):
                return True
            return count >= 2 * WINDOW and self._share('open', 'refused') < FEWER * usual['answered'] / count

    def _loss(self, unknown):
        """The part of the last attempts that the line has lost, by the counts."""
        usual = self._usual
        if len(self._last) < WINDOW or not usual['answered']:
            return min(1.0, unknown)
        refused = (self._share('refused') - self._accepted) / (1.01 - self._accepted)
        silent = 1 - self._share('open', 'refused') * usual['all'] / usual['answered']
        return min(1.0, max(0.0, refused, silent))

    # Waiting for a turn

    def _ask(self, count, first=False, urgent=False):
        """0 when `count` more connections may start, else the seconds until it is worth asking again.

        `urgent` is a search that a person waits for, a few hundred connections at most. The rows of others and of the
        search before it do not hold it up, only the rate and a limit that the router has shown. Checks step back.
        """
        with self._lock:
            now = self._clock()
            if urgent:
                self._urgent_at = now
            self._exchange(now)
            rows, half, stopped = self._others
            if self.full:
                if now >= self._again:
                    self._look()                # Whoever waits asks whether it is over.
                return .05 if self.full else .001
            if stopped:
                return .1
            if self.strange and self._asked < now - 1:
                self._look()                    # Better to wait for its answer than to lose more.
                if self.full or self._looking is not None:
                    return .02
            if first:                           # Who has answered already goes ahead of those who may be nobody.
                self._next = max(self._next, now - .5) + count / self.rate
                return 0
            # Two processes share the rate with each other and with the traffic of the person, and none of them starves.
            beside = self._beside + len(self._own_began) / 2
            waited = self._urgent_there or now - self._urgent_at < 3
            least = self.rate * (2 / 3 if urgent else 1 / 3)
            rate, most = least if waited and not urgent else max(self.rate - beside, least), max(16, 3 * self.rate)
            # The rows that are there without any trouble are no reason to refuse a start.
            room = self.room if self.limit or self.quiet else max(self.room, rows + START)
            if self.quiet and not (urgent and self.quiet_power and not (self.quiet_here or self.quiet_there)):
                room, rate, most = min(room, QUIET['room']), min(rate, QUIET['rate']), QUIET['half']
            mine, here = self.half - self._own_half, self._rows(now)
            if mine >= (most if urgent else most / 3) and mine + half * (not urgent) >= most:
                return .01
            if urgent:
                if self.limit is not None and rows + here + count > self.limit and here + count > LEAST:
                    return .05
            elif rows + here + count > room and here - self._own_rows(now) + count > min(LEAST, room) and (
                    waited or not self._rise(now, rows + here + count)):
                return .05
            if self._next > now:
                return self._next - now
            if self.rate >= DOUBT and self._asked < now - GLANCE and self._known and self._count >= WATCHED:
                self._look()
            near = self.knee is not None and self.rate > KNEE * self.knee
            if now < self._held and near:
                self._faster = now
            if self._next > now - .5 and now - self._faster >= (LONG if near else STEP):
                # The rate is what holds us. It rises when the witnesses have just answered, and not on hope.
                if self._proof > now - 2 and not self.strange and not self._slow() and self.rate < RATE_MOST:
                    if self.rate >= DOUBT and self._asked < self._faster + .5 and self._known:
                        self._look()
                    if not self.full and (self.rate < DOUBT or self._asked > self._faster or not self._known):
                        self._faster, self.rate = now, min(RATE_MOST, self.rate * (SLOW if near else FAST))
                if self.full:
                    return .05
            self._next = max(self._next, now - .5) + count / rate
            if self._proof > now - 1:
                self.proven = max(self.proven, int(min(rows + here, room)))
            return 0

    def _rise(self, now, wanted):
        """One step more, if an address has answered at the present height and rows are about to come back."""
        if self.quiet or self.strange or self._slow() or self._proof <= self._raised or now - self._proof > 2:
            return False
        if self._guess is not None and now - self._guess > 30:
            self._guess, self.limit = now, 1.25 * self.limit    # A wrong conclusion must not hold for ever.
        if self.limit is not None and wanted > .8 * self.limit:
            return False
        returning = sum(len(row) - sum(1 for _ in _later(row, now + RESET)) for row in self._ends.values())
        if returning < RETURNING and wanted > self.proven:
            return False
        self.room, self._raised = max(self.room, wanted) + max(10, .03 * wanted), now
        return True

    async def turn(self, count=1, check=None, first=False, urgent=False):
        """Wait until `count` more connections fit. `check` may raise to give up. `first` goes ahead of the queue."""
        if first:
            while delay := self._ask(count, True):
                if check is not None:
                    check()
                await self._sleep(min(delay, .25))
            return
        loop = asyncio.get_running_loop()
        with self._lock:
            lock = self._turns.get(loop) or self._turns.setdefault(loop, asyncio.Lock())
        self._watch()
        async with lock:
            if check is not None:
                check()
            while delay := self._ask(count, urgent=urgent):
                await self._sleep(min(delay, .25))
                if check is not None:
                    check()

    def turn_blocking(self, count=1, stopped=None, first=False, urgent=False):
        """The same for a thread. False when `stopped()` came first."""
        self._watch()
        while delay := self._ask(min(count, LEAST), first, urgent):
            if stopped is not None and stopped():
                return False
            time.sleep(min(delay, .25))
        return True

    @contextmanager
    def batch(self, count, stopped=None):
        """`count` connections that somebody else opens, such as a core. Each leaves a row. `stopped` makes it wait."""
        if count and stopped is not None:
            self.turn_blocking(count, stopped)
        with self._lock:
            began = self._used_at = self._clock()
            self.open += count
            self._count += count
        self._watch()
        try:
            yield began
        finally:
            with self._lock:
                self.open -= count
                self._ends[SILENT].extend([self._clock() + SILENT] * count)

    # Whose fault it was

    async def connect(self, dial, check=None):
        """`dial()` answers True or an address, False for silence, None for a refusal, and closes what it has opened.

        Repeated while the line is at fault. Raises `RouterFull` when it never is well.
        """
        losses = doubts = 0
        while True:
            await self.turn(check=check)
            began, how, answer = self.begin(), 'silent', False
            doubtful = self.speed >= DOUBT and self._accepted <= REFUSED
            try:
                answer = await dial()
                how = 'open' if answer else 'refused' if answer is None else 'silent'
            except asyncio.CancelledError:
                how = 'ended'
                raise
            finally:
                near = self.end(began, how, answer if type(answer) is tuple else None)
            if answer:
                self.closed()
                return True
            if await self.lost(began, near, check):
                losses += 1
                if losses > REPEATS:
                    raise RouterFull
            elif how == 'refused' and doubtful and not doubts:
                doubts = 1                      # Some of these come from a busy line. Nobody can tell which.
                await self._sleep(SETTLE)
            else:
                return answer

    async def lost(self, began, near=False, check=None):
        """Whether the line has lost the connection that was begun at `began`. Returns when it is well again.

        `check` may raise to give up. Whoever gives up or is cancelled leaves the question to the others who wait.
        """
        ended = self._clock()
        while True:
            verdict = self._judge(began, near, ended)
            if verdict is None:
                future = self._look()
                while future is not None and not future.done():
                    await asyncio.sleep(.05)    # Not awaited itself: a cancelled task would cancel it for all.
                    if check is not None:
                        check()
                continue
            while verdict and (self.full or self._others[2]):
                await self._sleep(.05)
                if check is not None:
                    check()
                self._attend_trouble()
            return verdict

    def lost_blocking(self, began, near=False, stopped=None):
        ended = self._clock()
        while (verdict := self._judge(began, near, ended)) is None:
            if (future := self._look()) is not None:
                future.result()
        while verdict and self.full and not (stopped is not None and stopped()):
            time.sleep(.05)
            self._attend_trouble()
        return verdict

    def lost_since(self, began):
        """What is already known about the time since `began`, without a wait."""
        with self._lock:
            return any(end is None or end >= began for _, end in self._troubles)

    def _attend_trouble(self):
        with self._lock:
            now = self._clock()
            self._exchange(now)
            if self.full and now >= self._again:
                self._look()

    def _judge(self, began, near, ended):
        """True or False when it is known, None when the witnesses have to say it."""
        with self._lock:
            if any(start <= ended and (end is None or end >= began) for start, end in self._troubles):
                return True
            if self._asked >= began:
                return False                    # The witnesses answered after it.
            if near:
                if len(self._good) >= 2 or self._sure:
                    return None
                if len(self._near) >= 4 and self._near[-4] > max(self._proof, self._clock() - 1):
                    self._fall(1.0, True)       # Nobody has answered yet, so there is nobody to ask.
                    return True
                return False
            if self.strange:
                return None
            return False

    def _look(self):
        """One question to the witnesses for everybody who waits. Returns a future, or None when it is done."""
        with self._lock:
            if self._looking is not None:
                return self._looking
            self._looking = future = Future()

        def work():
            began, answer = self._clock(), None
            try:
                answer = self._witnesses()
            finally:
                with self._lock:
                    self._looking = None
                    self._said(began, answer)
                future.set_result(None)
        if self._threads:
            threading.Thread(target=work, name='pace-look', daemon=True).start()
            return future
        work()
        return None

    @property
    def _known(self):
        """Whether there is somebody to ask."""
        return bool(self._controls()) or len(self._good) >= ASKED

    def _controls(self):
        many = self._count >= WATCHED and len(self._control) >= ASKED // 2
        return list(self._control) if many else []

    def _witnesses(self, timeout=1.2):
        """(the part that is lost, whether the router itself refused), or None when nobody can tell.

        Where `CONTROL` is blocked these are proxies that have answered twice. They come and go. So whoever is silent
        is asked once more: one that has gone stays silent, and a busy line loses now these and now those. Of `heard`
        that answered at once and `late` that answered the second time the line has lost late / heard.
        """
        with self._lock:
            near, names = self.nearness, self._controls()
            if not (control := bool(names)):
                twice = [name for name, count in self._good.items() if count > 1]
                names = random.sample(twice, min(ASKED, len(twice)))
                if len(names) < ASKED:          # The latest that have answered once. This is their second time.
                    names += [name for name, count in reversed(self._good.items()) if count == 1][:ASKED - len(names)]
            self._next = max(self._next, self._clock()) + len(names) / self.rate        # They take part in the pace.
        if len(names) < 2:
            return None
        answers = knock(names, timeout)
        silent = [name for name in names if answers[name][0] != 'open']
        again = knock(silent, timeout) if silent else {}
        if any(how == 'refused' and took <= near for how, took in (*answers.values(), *again.values())):
            return 1.0, True
        late = [name for name in silent if again[name][0] == 'open']
        refusals = sum(how == 'refused' for how, _ in (*answers.values(), *again.values()))
        heard = len(names) - len(silent)
        if control and not self._sure:          # The first time: who is silent now is blocked in this network.
            self._control = [name for name in names if name not in silent or name in late]
            self._sure = len(self._control) >= ASKED // 2
            if not self._sure or not heard:
                self._control, self._sure = [], False
                return self._witnesses(timeout)
            names = self._control
        lost = min(1.0, len(late) / heard) if heard > len(names) / 4 else 1 - heard / len(names)
        fine = lost <= (LOST if len(names) >= ASKED // 2 else .5)
        with self._lock:
            if len(names) >= ASKED // 2:
                self._few.append(lost)
            self._refused = self._refused / 2 + (refusals if control else 0)
            for name in () if control else names:
                if answers[name][0] == 'open' or name in late:
                    self._answered(name)
                elif fine:
                    self._good.pop(name, None)  # It has gone by itself.
        return 0.0 if fine else lost, False

    def _forgive(self):
        self._few.clear()
        self._refused = 0.0

    def _said(self, began, answer):
        """What the witnesses said, together with the signs."""
        now = self._clock()
        if self.full:
            self._again, self._looks = now + ROUND, self._looks + 1
            if answer is None or not answer[0]:
                self._recover(now)
            elif now - self._fell[0] > (PATIENCE if self._known else 10):
                self._good.clear()              # They may have gone for good. Go on slowly and find others.
                self._recover(now)
            return
        if answer is None:                      # Nobody to ask. Many refusals at once are enough of a sign.
            if self._share('refused') > max(REFUSED, 1.5 * self._accepted) and len(self._last) == WINDOW:
                if self.rate <= 1.5 * RATE_LEAST:
                    # Going slowly has not changed it, so it was never the line.
                    self._accepted, self.knee, self.rate = self._share('refused'), None, RATE
                    self._last.clear()
                else:
                    return self._fall(self._share('refused'), False)
            self._asked = max(self._asked, began)
            return
        if answer[0]:
            return self._fall(*answer, began)
        light = sum(self._few) / max(1, len(self._few))
        if self._refused >= 2 or len(self._few) == self._few.maxlen and light > LIGHT:
            # Nobody stops for that. What failed meanwhile is asked again.
            self.knee = max(RATE_LEAST, (1 - light) * self.speed)
            self.rate, self._held = min(self.rate, max(RATE_LEAST, .9 * self.knee)), now + HOLD
            self._troubles.append([now - GLANCE, now])
            self._forgive()
        if self.strange:
            if self._share('refused') > REFUSED:
                self._accepted = max(self._accepted, self._share('refused'))    # These addresses refuse by themselves.
            self._last.clear()
        self._asked = max(self._asked, began)

    def _fall(self, lost, router, asked=None):
        """Stop, and remember where it was. How it goes on is decided when the line is well again."""
        if self.full:
            return
        now, speed = self._clock(), self.speed
        # It was lost before somebody asked, and the question itself takes a moment.
        start = min(now, max(now - 2 if asked is None else asked - 1, self._proof if router else float('-inf')))
        # What was begun since then may have no row. The account still keeps it: too low would fill the router again.
        rows = self._rows(now) + self._others[0] - sum(at >= start for at in tuple(self._speeds))
        self.full, self.falls = True, self.falls + 1
        self._again, self._looks = now + ROUND, 0
        self._troubles.append([start, None])
        self._fell = now, speed, self._loss(lost), int(rows), router
        self._shared = float('-inf')
        self._exchange(now)

    def _recover(self, now):
        _, speed, lost, rows, router = self._fell
        before, self._fell_before = self._fell_before, (speed, rows)
        # A full table ends at the same number of rows also when it is filled more slowly. A line that was only too
        # fast is well at once, and the next time there are other numbers.
        again = (before is not None and rows > SMALLEST and speed < .8 * before[0]
                 and abs(rows - before[1]) < .2 * before[1])
        if router or rows > SMALLEST and (again or self._looks > BRIEFLY):
            self.limit = max(LEAST, min(rows, self.limit or rows))
            self.room, self._guess = max(LEAST, .8 * self.limit), None if router else now
        elif self._guess is not None and rows < .7 * self.limit:
            self.limit = self._guess = None     # It was no table: the line is lost much earlier now.
        through = 1.1 * (1 - lost) * speed
        if not again:
            self.knee = max(RATE_LEAST, through)
        self.rate = max(RATE_LEAST, min(self.rate / 1.4, max(through, self.rate / 2)))
        self.proven = min(self.proven, int(self.room))
        self.full, self._troubles[-1][1] = False, now
        self._forgive()
        self._last.clear()
        self._starts.clear()
        self._asked = self._proof = self._raised = self._faster = now
        self._next, self._shared = max(self._next, now), float('-inf')
        self._exchange(now)
        self.flush()

    # The router and the computer

    def _slow(self):
        """The router itself answers much later than it can: it is busy."""
        return len(self._answers) == 3 and self._best is not None and min(self._answers) > max(
            5 * self._best, self._best + .15)

    def _watch(self):
        """A thread that lives while there are connections: the router, the battery and the kind of the network."""
        with self._lock:
            if self._watcher is not None or self._count < WATCHED:
                return
            self._watcher = threading.Thread(target=self._attend, name='pace-watch', daemon=True)
            self._used_at = max(self._used_at, self._clock())
        self._watcher.start()

    def _attend(self):
        looked = float('-inf')
        try:
            while self._clock() - self._used_at < 30:
                if time.monotonic() - looked >= 60:
                    looked = time.monotonic()
                    self._place(*surroundings())
                if self._gateway:
                    took = answer_time(self._gateway)
                    with self._lock:
                        if took is not None:
                            self._answers.append(took)
                            self._best = min(took, took if self._best is None else self._best)
                time.sleep(2)
        finally:
            with self._lock:
                self._watcher = None

    def _place(self, gateway, power):
        with self._lock:
            router = gateway and hashlib.sha256(f'{self._salt()} {gateway}'.encode()).hexdigest()[:16]
            if self._router is not None and router != self._router:
                here = self.quiet_here
                half, opened = self.half, self.open
                self._forget()
                self.quiet_here, self.half, self.open = here, half, opened
                self._used_at, self._count = self._clock(), WATCHED
            fresh, self._router, self._gateway, self.quiet_power = self._router is None, router, gateway, power
            if fresh and router and (known := self._memory().get(router)):
                self.proven, self.limit, self.knee = known['proven'], known['limit'], known['knee']
                self.rate = min(RATE_MOST, max(RATE_LEAST, .9 * known['rate']))
                # Straight to what this router has carried before, and never near to where it was full.
                self.room = max(self.room, self.proven)
                if self.limit:
                    self.room = min(self.room, max(LEAST, .8 * self.limit))

    # Memory and the other processes

    def share(self, folder):
        """Keep one account with the other processes of this data folder, and remember routers in it."""
        with self._lock:
            if self._folder is None or not self._folder.is_dir():
                self._folder, self._slot = Path(folder), None

    def _salt(self, saved=None):
        saved = (self._read() if saved is None else saved).get('salt')
        return saved if type(saved) is str and saved else self._own_salt

    def _read(self, *, strict=False):
        if self._folder is not None:
            try:
                saved = json.loads((self._folder / 'pace.json').read_text('utf-8'))
                if type(saved) is dict:
                    return saved
            except PermissionError:
                if strict:
                    raise
            except (OSError, ValueError):
                pass
        return {}

    def _memory(self, saved=None):
        """{router: {proven, limit, rate, knee, at}} of the last week."""
        rows, numbers = (self._read() if saved is None else saved).get('routers'), (int, float)
        return {name: row for name, row in rows.items() if type(row) is dict
                and all(type(row.get(key)) in numbers for key in ('proven', 'rate', 'at'))
                and all(type(row.get(key)) in (*numbers, type(None)) for key in ('limit', 'knee'))
                and 0 <= time.time() - row['at'] < KEPT_S} if type(rows) is dict else {}

    def flush(self):
        """Remember what this router has carried. For the end of a search, and called at every fall."""
        with self._lock:
            if self._router is None or self._folder is None or not self._folder.is_dir():
                return
            try:
                saved = self._read(strict=True)
            except PermissionError:
                if os.name == 'nt':
                    return
                saved = {}
            rows = self._memory(saved)
            knee = self.knee and round(self.knee, 1)
            rows[self._router] = dict(proven=self.proven, limit=self.limit and int(self.limit),
                                      rate=round(self.rate, 1), knee=knee, at=int(time.time()))
            rows = dict(sorted(rows.items(), key=lambda row: row[1]['at'])[-20:])
            text = json.dumps(dict(salt=self._salt(saved), routers=rows))
        temporary = self._folder / f'.pace-{secrets.token_hex(6)}'
        try:
            with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as out:
                out.write(text)
            os.replace(temporary, self._folder / 'pace.json')
        except OSError:
            with suppress(OSError):
                temporary.unlink()

    def tell(self):
        """Let the other processes know how it is here, also when nobody waits for a turn."""
        with self._lock:
            self._exchange(self._clock())

    def _exchange(self, now):
        """Write our numbers and read those of the others, at most five times a second. Each writes only its own."""
        if self._folder is None or now - self._shared < .2:
            return
        self._shared = now
        try:
            if not self._folder.is_dir():
                return
            # Never held open: Windows would not let anybody move or clear the folder.
            flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
            with os.fdopen(os.open(self._folder / 'pace.bin', flags, 0o600), 'r+b', buffering=0) as file:
                self._swap(file, now)
        except (OSError, ValueError, struct.error):
            self._others = 0.0, 0, False

    def _swap(self, file, now):
        raw = (file.read(_SLOTS * _ROW.size) or b'').ljust(_SLOTS * _ROW.size, b'\0')
        rows, stamp = list(_ROW.iter_unpack(raw)), time.time()
        if self._slot is None:
            free = [index for index, row in enumerate(rows) if not 0 <= stamp - row[1] < SILENT]
            if not free:
                return
            self._slot = min(free, key=lambda index: (index - os.getpid()) % _SLOTS)
        there, half, beside, full, quiet, urgent = 0.0, 0, 0.0, False, False, False
        for index, (_, at, count, open_now, speed, flags) in enumerate(rows):
            age = stamp - at
            if index == self._slot or not 0 <= age < SILENT:
                continue
            # A process that has ended leaves its rows in the router. They go one after another.
            there += min(max(count, 0), 1e6) * (1 if age < 2 else 1 - age / SILENT)
            if age < 2:
                half += int(min(max(open_now, 0), 1e4))
                beside += min(max(speed, 0), 1e4)
                full, quiet = full or bool(flags & _FULL), quiet or bool(flags & _QUIET)
                urgent = urgent or bool(flags & _URGENT)
        self._others, self._beside, self.quiet_there, self._urgent_there = (there, half, full), beside, quiet, urgent
        file.seek(self._slot * _ROW.size)
        file.write(_ROW.pack(os.getpid(), stamp, self._rows(now), self.half - self._own_half, self.speed,
                             _QUIET * self.quiet_here | _FULL * self.full | _URGENT * (now - self._urgent_at < 3)))

    def state(self):
        """For a page or a log: numbers only."""
        with self._lock:
            return dict(rows=self._rows(self._clock()), half_open=self.half, room=int(self.room), rate=round(self.rate),
                        knee=self.knee and round(self.knee), limit=self.limit and int(self.limit), full=self.full,
                        falls=self.falls, quiet=self.quiet, known=len(self._good))


#: The pace of this process.
CURRENT = Pace()


# Points of contact ------------------------------------------------------------------

class RouterFull(OSError):
    """The router had no room at each attempt. It says nothing about the address."""


async def reach(host, port, timeout, *, check=None, pace=None):
    """Whether anything accepts a connection there, None after a refusal by the address itself.

    Waits for its turn, closes at once, and repeats what the line has lost.
    """
    async def dial():
        try:
            async with asyncio.timeout(timeout):
                _, writer = await asyncio.open_connection(host, port)
        except TimeoutError:
            return False
        except ConnectionRefusedError:
            return None
        with suppress(OSError, AttributeError):
            writer.get_extra_info('socket').setsockopt(*LINGER)
        writer.transport.abort()
        return _numeric(host, port) or tuple((writer.get_extra_info('peername') or ())[:2]) or True
    if outside(host):
        return await (pace or CURRENT).connect(dial, check)
    answer = await dial()
    return answer and True


def through_core(work, server, how, stopped, count=1):
    """`work()` makes a core open `count` connections to the server. In a thread, repeated when the line lost them.

    `how(result)` is `open`, `refused` or `silent`: the core knows it, and the account learns from it.
    """
    if not outside(server):
        return work()
    losses = doubts = 0
    while True:
        if not CURRENT.turn_blocking(count, stopped, urgent=True):
            raise InterruptedError              # Whoever waited for this has ended, so nobody is asked any more.
        with CURRENT.batch(count - 1):
            began, said = CURRENT.begin(), 'silent'
            doubtful = CURRENT.speed >= DOUBT and CURRENT._accepted <= REFUSED
            try:
                found = work()
                said = how(found)
            finally:
                CURRENT.end(began, said)
                if said == 'open':
                    CURRENT.closed(reset=False)
        if said == 'open' or stopped():
            return found
        lost = CURRENT.lost_blocking(began, stopped=stopped)
        if stopped():
            return found
        if lost and losses < REPEATS:
            losses += 1
        elif said == 'refused' and doubtful and not doubts:
            doubts = 1
            time.sleep(SETTLE)
        else:
            return found


@asynccontextmanager
async def dialing(host, pace=None, own=False):
    """Count one connection that is opened inside, for code with sockets of its own. Its end counts as an ordinary one.

    With `own` it is the traffic of the person, such as that of the gateway.
    """
    if not outside(host):
        yield
        return
    pace, how = pace or CURRENT, 'silent'
    began = pace.begin(own)
    try:
        yield
        how = 'open'
    except (ConnectionRefusedError, asyncio.CancelledError) as exc:
        how = 'refused' if isinstance(exc, ConnectionRefusedError) else 'ended'
        raise
    finally:
        pace.end(began, how, own=own)
        if how == 'open':
            pace.closed(reset=False, own=own)


def connect(address, timeout, pace=None):
    """`socket.create_connection` for a thread, in its turn. The socket is closed with a reset."""
    if not outside(address[0]):
        return socket.create_connection(address, timeout)
    pace, how, sock = pace or CURRENT, 'silent', None
    pace.turn_blocking(urgent=True)
    began = pace.begin()
    try:
        sock = socket.create_connection(address, timeout)
        sock.setsockopt(*LINGER)
        how = 'open'
        return sock
    except ConnectionRefusedError:
        how = 'refused'
        raise
    finally:
        pace.end(began, how, sock and sock.getpeername()[:2])
        if sock is not None:
            pace.closed()


def paced(client, pace=None):
    """Count the connections of an HTTPX client or transport and close them at once. Returns the same object."""
    from .pace_http import wrap
    return wrap(client, pace or CURRENT)
