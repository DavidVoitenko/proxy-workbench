"""One pace of new connections for the whole application, chosen by what the home router takes.

A router keeps a row for every connection that passes it, and the table has an end: 512 rows in an old one, tens
of thousands in a good one. An address that never answers holds its row for about two minutes after we have given
up on it, and most addresses of public lists never answer. When the table is full, the router refuses everybody at
home, not only us. So what counts is not how many connections are open but how many rows they have left behind.

The pace keeps an account of these rows. It starts with a moderate number that fits an old router and goes on
while addresses keep answering. It rises only when the next seconds give rows back, so a router that turns out to
be full has room again at once. It stops when the router refuses, or when many addresses fall silent at once and
those that have just answered are silent too.
What failed at such a moment says nothing about the address: `lost` tells so, and the caller asks again.

Addresses inside the home do not pass the router. For them nothing here waits or counts.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from contextlib import asynccontextmanager, contextmanager, suppress
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import selectors
import socket
import struct
import sys
import threading
import time
from weakref import WeakKeyDictionary


#: Seconds that a row stays: after an attempt without an answer or an ordinary end, and after a reset (Linux).
SILENT, RESET = 120.0, 10.0
#: Rows without any knowledge of this router. An old one with 1024 keeps a third of them for the family.
START, LEAST = 600, 120
#: New connections per second. The half-open ones follow from it: a silent address is given up after 2 or 3 seconds.
RATE, RATE_LEAST, RATE_MOST = 40.0, 5.0, 200.0
#: While the person's own connection is on, on battery, or in a network paid by volume.
QUIET = dict(room=400, rate=12.0, half=24)
#: Rise only when this many rows come back within `RESET` seconds.
RETURNING = 20
REPEATS, CONTROLS, KEPT_S = 3, 3, 7 * 86400
#: Whoever answers does it within `SOON` seconds. So many of the last attempts are compared with the usual share.
SOON, WINDOW, FEWER = .7, 40, .4
#: A few connections cannot fill anything. From this number on the router and the battery are watched.
WATCHED = 20
_SLOTS, _ROW = 64, struct.Struct('<IdddB')                  # pid, time, rows, half-open, flags
_QUIET, _FULL = 1, 2
#: A closed socket sends a reset: the row of the router and our own port are free again at once.
LINGER = (socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('HH' if sys.platform == 'win32' else 'ii', 1, 0))


def outside(host):
    """Whether a connection to this address passes the home router."""
    try:
        return ipaddress.ip_address(host.strip('[]').partition('%')[0]).is_global
    except ValueError:
        return host.lower() != 'localhost'


def proxy_outside(proxy):
    host = proxy.partition('://')[2].rpartition('@')[2].rpartition(':')[0]
    return bool(host) and outside(host)


def _numeric(host, port):
    with suppress(ValueError):
        return str(ipaddress.ip_address(host.strip('[]'))), int(port)
    return None


class Pace:
    def __init__(self, clock=time.monotonic):
        self._clock, self._lock, self._turns = clock, threading.RLock(), WeakKeyDictionary()
        self._folder = self._slot = self._watcher = None
        self._shared, self._own_salt = float('-inf'), secrets.token_hex(16)
        self._forget()

    def _forget(self):
        """Another network has another router."""
        self.half, self.open, self._ends = 0, 0, {SILENT: deque(), RESET: deque()}
        self.room, self.rate, self.proven, self.limit = float(START), RATE, 0, None
        self.quiet_here = self.quiet_there = self.quiet_power = False
        self.full = False                               # The router has no room at this moment.
        self.falls = self._count = 0
        self._troubles = deque(maxlen=16)               # [from, to] of such moments. `to` is None in the present one.
        self._next = self._proof = self._raised = self._faster = float('-inf')
        self._good, self._near = OrderedDict(), deque(maxlen=8)
        self._last, self._seen, self._hits, self._starts = deque(maxlen=WINDOW), 0, 0, OrderedDict()
        self._others = 0.0, 0, False                    # rows, half-open and "full" of the other processes
        self._looking, self._gateway, self._answers = None, None, deque(maxlen=3)
        self._best, self._router, self._used_at, self._asked = None, None, float('-inf'), float('-inf')

    # The account

    def _rows(self, now):
        for row in self._ends.values():
            while row and row[0] <= now:
                row.popleft()
        return self.open + self.half + sum(map(len, self._ends.values()))

    def begin(self):
        """A connection to the outside starts now. Returns its time for `end` and `lost`."""
        with self._lock:
            self.half += 1
            self._count += 1
            self._used_at = now = self._clock()
            while now in self._starts:          # The clock of Windows makes steps of 16 ms.
                now += 1e-6
            self._starts[now] = False
        self._watch()
        return now

    def end(self, began, how, address=None):
        """How it went: `open`, `refused`, or `silent` for everything without an answer. True when it was the router."""
        with self._lock:
            now, near = self._clock(), False
            self.half -= 1
            if how == 'open':
                self.open += 1
                if address:
                    self._good[address] = now
                    self._good.move_to_end(address)
                    while len(self._good) > 16:
                        self._good.popitem(last=False)
            elif how == 'refused':
                # An answer that is faster than the way to the internet comes from the router itself.
                near = now - began <= self.nearness
                if near:
                    self._near.append(now)
                else:
                    self._ends[RESET].append(now + RESET)
            else:
                self._ends[SILENT].append(now + SILENT)
            answered = how == 'open' or how == 'refused' and not near
            if answered:
                self._proof = max(self._proof, began)
                if began in self._starts:
                    self._starts[began] = True
            return near

    @property
    def _hush(self):
        """Far fewer addresses answer than usual, and they have nothing in common but the router."""
        while self._starts and next(iter(self._starts)) <= self._clock() - SOON:
            answered = self._starts.popitem(last=False)[1]
            self._last.append(answered)
            self._seen, self._hits = self._seen + 1, self._hits + answered
            if self._seen >= 1000:              # The present list counts more than an earlier one.
                self._seen, self._hits = self._seen / 2, self._hits / 2
        return len(self._last) == WINDOW and self._seen >= 2 * WINDOW and (
            sum(self._last) / WINDOW < FEWER * self._hits / self._seen)

    def closed(self, reset=True):
        with self._lock:
            self.open -= 1
            life = RESET if reset else SILENT
            self._ends[life].append(self._clock() + life)

    @property
    def nearness(self):
        return .006 if self._best is None else min(.02, 2 * self._best + .003)

    @property
    def quiet(self):
        return self.quiet_here or self.quiet_there or self.quiet_power

    # Waiting for a turn

    def _ask(self, count):
        """0 when `count` more connections may start, else the seconds until it is worth asking again."""
        with self._lock:
            now = self._clock()
            self._exchange(now)
            rows, half, stopped = self._others
            if self.full or stopped:
                return .1
            if self._hush and self._asked < now - 1 and self._good:
                self._look()                    # Better to wait for its answer than to fill the router further.
                return .02
            room, rate, most = self.room, self.rate, max(16, 3 * self.rate)
            if self.quiet:
                room, rate, most = min(room, QUIET['room']), min(rate, QUIET['rate']), QUIET['half']
            if self.half + half >= most:
                return .01
            rows += self._rows(now)
            if rows + count > room and rows and not self._rise(now, rows + count):
                return .05
            if self._next > now:
                return self._next - now
            if self._next > now - .5 and now - self._faster >= 1:
                # The rate is what holds us, and everything answers as before.
                self.rate, self._faster = min(RATE_MOST, self.rate * (1.3 if self._proof > now - 2 else 1)), now
            self._next = max(self._next, now - .1) + count / rate
            self.proven = max(self.proven, int(min(rows, room))) if self._proof > now - 1 else self.proven
            return 0

    def _rise(self, now, wanted):
        """One step more, if an address has answered at the present height and rows are about to come back."""
        if self.quiet or self._hush or self._slow() or self._proof <= self._raised or now - self._proof > 2:
            return False
        if self.limit is not None and wanted > .8 * self.limit:
            return False
        returning = sum(len(row) - sum(1 for _ in _later(row, now + RESET)) for row in self._ends.values())
        if returning < RETURNING and wanted > self.proven:
            return False
        self.room, self._raised = max(self.room, wanted) + max(10, .03 * wanted), now
        return True

    async def turn(self, count=1, check=None):
        """Wait until `count` more connections fit, in the order of asking. `check` may raise to give up."""
        loop = asyncio.get_running_loop()
        with self._lock:
            lock = self._turns.get(loop) or self._turns.setdefault(loop, asyncio.Lock())
        self._watch()
        async with lock:
            while delay := self._ask(count):
                if check is not None:
                    check()
                await asyncio.sleep(min(delay, .25))

    def turn_blocking(self, count=1, stopped=None):
        """The same for a thread. False when `stopped()` came first."""
        self._watch()
        while delay := self._ask(min(count, LEAST)):
            if stopped is not None and stopped():
                return False
            time.sleep(min(delay, .25))
        return True

    @contextmanager
    def batch(self, count, stopped=None):
        """`count` connections that somebody else opens, such as a core. Each leaves a row behind."""
        if count and self.turn_blocking(count, stopped):
            self._watch()
        with self._lock:
            began = self._used_at = self._clock()
            self.open += count
            self._count += count
        try:
            yield began
        finally:
            with self._lock:
                self.open -= count
                self._ends[SILENT].extend([self._clock() + SILENT] * count)

    # Whose fault it was

    async def lost(self, began, near=False):
        """Whether the router has lost the connection that was begun at `began`. Returns when it has room again."""
        ended = self._clock()
        while True:
            verdict = self._judge(began, near, ended)
            if verdict is not None:
                while verdict and (self.full or self._others[2]):
                    await asyncio.sleep(.05)
                    with self._lock:
                        self._exchange(self._clock())
                return verdict
            await asyncio.wrap_future(self._look())

    def lost_blocking(self, began, near=False, stopped=None):
        ended = self._clock()
        while (verdict := self._judge(began, near, ended)) is None:
            self._look().result()
        while verdict and self.full and not (stopped is not None and stopped()):
            time.sleep(.05)
        return verdict

    def _judge(self, began, near, ended):
        with self._lock:
            if any(start <= ended and (end is None or end >= began) for start, end in self._troubles):
                return True
            if self._proof >= began and not near and not self._hush:
                return False                    # Somebody who started later has got an answer.
            if self._asked >= began:
                return False                    # The controls answered after it.
            if not self._good:                  # Nobody has answered yet, so there is nobody to ask.
                if near and len(self._near) >= 4 and self._near[-4] > max(self._proof, self._clock() - 1):
                    self._fall()
                    return True
                return False
            return None

    def _look(self):
        """One question to the controls for everybody who waits. Its answer changes what `_judge` says."""
        from concurrent.futures import Future
        with self._lock:
            if self._looking is not None:
                return self._looking
            self._looking = future = Future()

        def work():
            began = self._clock()
            try:
                fine = self._controls()
                with self._lock:
                    if fine:
                        self._asked = max(self._asked, began)
                    else:
                        self._fall()
            finally:
                with self._lock:
                    self._looking = None
                future.set_result(None)
        threading.Thread(target=work, name='pace-look', daemon=True).start()
        return future

    def _controls(self, timeout=1.5):
        """Whether addresses that have just answered still do."""
        with self._lock:
            names, near = list(self._good)[-2 * CONTROLS:], self.nearness
        answers = {}
        for part in (names[-CONTROLS:], names[:-CONTROLS]):
            answers.update(knock(part, timeout) if part else {})
            if any(how == 'refused' and took <= near for how, took in answers.values()):
                return False
            if all(how != 'silent' for how, _ in answers.values()):
                break
        silent = [name for name, (how, _) in answers.items() if how == 'silent']
        fine = 2 * len(silent) < len(answers) or len(answers) < 2       # One alone can have gone by itself.
        with self._lock:
            for name in silent if fine else ():
                self._good.pop(name, None)
        return fine

    def _fall(self):
        """The router is full. Stop, remember the height, and go on lower when it answers again."""
        with self._lock:
            if self.full:
                return
            now = self._clock()
            start = now - 2 if self._hush else min(now, max(self._proof, now - 2))
            # What was begun since then may have no row. The account still keeps it: too low would fill the router again.
            rows = self._rows(now) + self._others[0] - sum(at >= start for at in self._starts)
            self.full, self.falls = True, self.falls + 1
            self._troubles.append([start, None])
            self._last.clear()
            self._starts.clear()
            self.limit = max(LEAST, int(min(rows, self.limit or rows)))
            self.room, self.rate = max(LEAST, .8 * self.limit), max(RATE_LEAST, self.rate / 2)
            self.proven = min(self.proven, int(self.room))
            self._shared = float('-inf')
            self._exchange(now)
        self.flush()
        threading.Thread(target=self._recover, name='pace-recover', daemon=True).start()

    def _recover(self):
        began, fine = time.monotonic(), 0
        while fine < 2:
            time.sleep(.5)
            if self._controls():
                fine += 1
            else:
                fine = 0
                if time.monotonic() - began > (45 if len(self._good) >= CONTROLS else 10):
                    # They may have gone for good. Go on slowly and find others.
                    with self._lock:
                        self._good.clear()
                    break
        with self._lock:
            self.full = False
            if self._troubles:
                self._troubles[-1][1] = self._clock()
            self._proof = self._raised = self._clock()
            self._shared = float('-inf')
            self._exchange(self._clock())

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
                self.proven, self.limit = known['proven'], known['limit']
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

    def _salt(self):
        saved = self._read().get('salt')
        return saved if type(saved) is str and saved else self._own_salt

    def _read(self):
        if self._folder is not None:
            with suppress(OSError, ValueError):
                saved = json.loads((self._folder / 'pace.json').read_text('utf-8'))
                if type(saved) is dict:
                    return saved
        return {}

    def _memory(self):
        """{router: {proven, limit, at}} of the last week."""
        rows = self._read().get('routers')
        return {name: row for name, row in rows.items() if type(row) is dict and type(row.get('proven')) is int
                and type(row.get('limit')) in (int, type(None)) and type(row.get('at')) in (int, float)
                and 0 <= time.time() - row['at'] < KEPT_S} if type(rows) is dict else {}

    def flush(self):
        """Remember what this router has carried. For the end of a search, and called at every fall."""
        with self._lock:
            if self._router is None or self._folder is None or not self._folder.is_dir():
                return
            rows = self._memory()
            rows[self._router] = dict(proven=self.proven, limit=self.limit, at=int(time.time()))
            rows = dict(sorted(rows.items(), key=lambda row: row[1]['at'])[-20:])
            text = json.dumps(dict(salt=self._salt(), routers=rows))
        temporary = self._folder / f'.pace-{secrets.token_hex(6)}'
        try:
            with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as out:
                out.write(text)
            os.replace(temporary, self._folder / 'pace.json')
        except OSError:
            with suppress(OSError):
                temporary.unlink()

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
        there, half, full, quiet = 0.0, 0, False, False
        for index, (_, at, count, open_now, flags) in enumerate(rows):
            age = stamp - at
            if index == self._slot or not 0 <= age < SILENT:
                continue
            # A process that has ended leaves its rows in the router. They go one after another.
            there += min(max(count, 0), 1e6) * (1 if age < 2 else 1 - age / SILENT)
            if age < 2:
                half += int(min(max(open_now, 0), 1e4))
                full, quiet = full or bool(flags & _FULL), quiet or bool(flags & _QUIET)
        self._others, self.quiet_there = (there, half, full), quiet
        file.seek(self._slot * _ROW.size)
        file.write(_ROW.pack(os.getpid(), stamp, self._rows(now), self.half,
                             _QUIET * self.quiet_here | _FULL * self.full))

    def state(self):
        """For a page or a log: numbers only."""
        with self._lock:
            return dict(rows=self._rows(self._clock()), half_open=self.half, room=int(self.room), rate=round(self.rate),
                        limit=self.limit, full=self.full, falls=self.falls, quiet=self.quiet)


def _later(row, moment):
    """The rows from the end that stay longer than `moment`."""
    for end in reversed(row):
        if end <= moment:
            return
        yield end


#: The pace of this process.
CURRENT = Pace()


# What the router and the computer say -----------------------------------------------

def knock(addresses, timeout):
    """{address: (`open`, `refused` or `silent`, seconds)}. All at once, and every connection is closed at once."""
    found, began = {address: ('silent', timeout) for address in addresses}, time.monotonic()
    with selectors.DefaultSelector() as waiting:
        try:
            for address in found:
                sock = socket.socket(socket.AF_INET6 if ':' in address[0] else socket.AF_INET, socket.SOCK_STREAM)
                waiting.register(sock, selectors.EVENT_WRITE, address)
                sock.setblocking(False)
                sock.setsockopt(*LINGER)
                code = sock.connect_ex(address)
                if code and code not in _PENDING:
                    found[address] = _outcome(code), time.monotonic() - began
                    waiting.unregister(sock)
                    sock.close()
            while waiting.get_map() and (left := began + timeout - time.monotonic()) > 0:
                for key, _ in waiting.select(left):
                    code = key.fileobj.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    found[key.data] = _outcome(code), time.monotonic() - began
                    waiting.unregister(key.fileobj)
                    key.fileobj.close()
        except OSError:
            pass
        finally:
            for key in list(waiting.get_map().values()):
                key.fileobj.close()
    return found


_PENDING = {code for name in ('EINPROGRESS', 'EWOULDBLOCK', 'EAGAIN', 'WSAEWOULDBLOCK', 'WSAEINPROGRESS')
            if (code := getattr(__import__('errno'), name, None)) is not None}


def _outcome(code):
    import errno
    if not code:
        return 'open'
    return 'refused' if code in (errno.ECONNREFUSED, 10061) else 'silent'


def answer_time(gateway, timeout=.7):
    """Seconds until the router answers on its own address, also by a refusal. None when it says nothing."""
    times = [took for how, took in knock([(gateway, port) for port in (53, 80, 443)], timeout).values() if how != 'silent']
    return min(times, default=None)


def surroundings():
    """(address of the router, whether to be quiet for the battery or a network paid by volume)."""
    from .unblock import portmap, volunteer
    gateway = power = None
    with suppress(Exception):
        gateway = portmap.default_gateways().get(4)
    with suppress(Exception):
        power = bool(volunteer.on_battery() or volunteer.metered())
    return gateway, bool(power)


# Points of contact ------------------------------------------------------------------

class RouterFull(OSError):
    """The router had no room at each attempt. It says nothing about the address."""


async def reach(host, port, timeout, *, check=None, pace=None):
    """Whether anything accepts a connection there, None after a refusal by the address itself.

    Waits for its turn, closes at once, and repeats what the router has lost.
    """
    pace = pace or CURRENT
    away = outside(host)
    for _ in range(REPEATS + 1):
        if away:
            await pace.turn(check=check)
        began, how, name = pace.begin() if away else 0.0, 'silent', None
        try:
            async with asyncio.timeout(timeout):
                _, writer = await asyncio.open_connection(host, port)
            how, name = 'open', _numeric(host, port) or writer.get_extra_info('peername')
        except TimeoutError:
            pass
        except ConnectionRefusedError:
            how = 'refused'
        finally:
            near = away and pace.end(began, how, name and name[:2])
        if how == 'open':
            with suppress(OSError, AttributeError):
                writer.get_extra_info('socket').setsockopt(*LINGER)
            writer.transport.abort()
            if away:
                pace.closed()
            return True
        if not away or not await pace.lost(began, near):
            return None if how == 'refused' else False
    raise RouterFull


def through_core(work, server, count, stopped):
    """`work()` makes a core open `count` connections to the server. In a thread; repeated when the router lost them."""
    if not outside(server):
        return work()
    for _ in range(REPEATS):
        with CURRENT.batch(count, stopped) as began:
            found = work()
        if found.ok or stopped() or not CURRENT.lost_blocking(began, stopped=stopped):
            break
    return found


@asynccontextmanager
async def dialing(host, pace=None):
    """Count one connection that is opened inside, for code with sockets of its own. Its end counts as an ordinary one."""
    if not outside(host):
        yield
        return
    pace, how = pace or CURRENT, 'silent'
    began = pace.begin()
    try:
        yield
        how = 'open'
    except ConnectionRefusedError:
        how = 'refused'
        raise
    finally:
        pace.end(began, how)
        if how == 'open':
            pace.closed(reset=False)


def connect(address, timeout, pace=None):
    """`socket.create_connection` for a thread, in its turn. The socket is closed with a reset."""
    if not outside(address[0]):
        return socket.create_connection(address, timeout)
    pace, how, sock = pace or CURRENT, 'silent', None
    pace.turn_blocking()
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
    import httpcore

    pace = pace or CURRENT
    transports = [getattr(client, '_transport', client), *getattr(client, '_mounts', {}).values()]
    for pool in (getattr(item, '_pool', None) for item in transports):
        backend = getattr(pool, '_network_backend', None)
        if backend is None:
            continue
        if isinstance(getattr(backend, 'inner', None), httpcore.AsyncNetworkBackend):
            backend.inner = _backend(backend.inner, pace)       # SOCKS4 speaks inside of its own.
        else:
            pool._network_backend = _backend(backend, pace)
    return client


def attempt_of(exc):
    """(time, near) of the connection attempt that this HTTPX exception is about, or None."""
    while exc is not None:
        if (found := getattr(exc, 'pace', None)) is not None:
            return found
        exc = exc.__cause__ or exc.__context__
    return None


def _backend(inner, pace):
    import httpcore

    class Stream(httpcore.AsyncNetworkStream):
        def __init__(self, stream, ended=None):
            self.stream, self.ended = stream, ended or []

        async def read(self, *args, **options):
            return await self.stream.read(*args, **options)

        async def write(self, *args, **options):
            return await self.stream.write(*args, **options)

        async def start_tls(self, *args, **options):
            return Stream(await self.stream.start_tls(*args, **options), self.ended)

        def get_extra_info(self, info):
            return self.stream.get_extra_info(info)

        async def aclose(self):
            try:
                await self.stream.aclose()
            finally:
                if not self.ended:
                    self.ended.append(True)
                    pace.closed()

    class Backend(httpcore.AsyncNetworkBackend):
        async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
            if not outside(host):
                return await inner.connect_tcp(host, port, timeout=timeout, local_address=local_address,
                                               socket_options=socket_options)
            began, how, name, failure = pace.begin(), 'silent', None, None
            try:
                stream = await inner.connect_tcp(host, port, timeout=timeout, local_address=local_address,
                                                 socket_options=[*(socket_options or ()), LINGER])
                how, name = 'open', _numeric(host, port) or stream.get_extra_info('server_addr')
            except httpcore.ConnectError as exc:
                failure, cause = exc, exc
                while cause is not None and how == 'silent':
                    if isinstance(cause, ConnectionRefusedError):
                        how = 'refused'
                    cause = cause.__cause__ or cause.__context__
                raise
            except httpcore.ConnectTimeout as exc:
                failure = exc
                raise
            finally:
                near = pace.end(began, how, name and tuple(name[:2]))
                if failure is not None:
                    failure.pace = began, near
            return Stream(stream)

        async def connect_unix_socket(self, path, timeout=None, socket_options=None):
            return await inner.connect_unix_socket(path, timeout=timeout, socket_options=socket_options)

        async def sleep(self, seconds):
            await inner.sleep(seconds)
    return Backend()
