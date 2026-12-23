"""Bring Tor up where the network may close the way to it: one kind of bridge after another, the likely ones first.

Tor waits a whole minute for each silent bridge among its first ones. Measured with two bridges of which one was dead:
78 seconds, and 8 to 16 without it. So every bridge is knocked at before the start, and one that turns out to be
silent only later is left out by a quick second start, which goes on with everything that Tor has loaded so far.
"""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import suppress
import socket
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.base import tls
from ..nodes.model import UnblockError
from .tor_bridges import VANILLA


#: Seconds without any progress after which the next kind has its turn. Snowflake looks for a volunteer first, and
#: meek asks a slow road.
STALL = {VANILLA: 15.0, 'obfs4': 20.0, 'webtunnel': 20.0, 'snowflake': 40.0, 'meek_lite': 40.0}
#: From here on Tor loads its directory, and its own patience with a lost answer is about a minute.
LOADING, LOADING_STALL = 45, 65.0
#: Seconds of silence in the directory after which the bridges that have never answered are left out.
SPLIT = 4.0
KNOCK, TOGETHER = 5.0, 4                # seconds for one knock, and bridges for one start
LATE = 1.0                              # seconds for the others after the first open door


def grouped(bridges):
    """[(transport, bridges)] in the given order."""
    found = {}
    for bridge in bridges:
        rows = found.setdefault(bridge.transport, [])
        if bridge not in rows:
            rows.append(bridge)
    return list(found.items())


def merged(*groups):
    """One list of rounds. A kind that comes again adds its bridges where it came first."""
    return grouped(bridge for rounds in groups for _, bridges in rounds for bridge in bridges)


def first(rounds, transport):
    """The same rounds, beginning with the kind that has worked here before."""
    return sorted(rounds, key=lambda row: row[0] != transport)


def _doors(bridge):
    """Where the first connection of this bridge goes: [(host, port, TLS name or None)]."""
    values = dict(bridge.arguments)
    if bridge.transport in (VANILLA, 'obfs4'):
        return [(bridge.address, bridge.port, None)]
    names = [name for key in ('fronts', 'front') for name in values.get(key, '').split(',') if name]
    if bridge.transport == 'webtunnel' or not names:
        names = [urlsplit(values.get('url', '')).netloc]
    doors = []
    for name in filter(None, names):
        with suppress(ValueError):
            parts = urlsplit('//' + name)
            doors.append((parts.hostname, parts.port or 443, parts.hostname))
    return doors


def _knock(bridge):
    """Seconds until the door of a bridge opened, or None. What cannot be asked this way counts as open."""
    doors, begun = _doors(bridge), time.monotonic()
    for host, port, name in doors[:3]:
        with suppress(OSError, ValueError):
            with socket.create_connection((host, port), KNOCK) as sock:
                if name is not None:
                    sock.settimeout(KNOCK)
                    tls.default_context().wrap_socket(sock, server_hostname=name).close()
                return time.monotonic() - begun
    return None if doors else 0.0


def answering(bridges, knock=_knock):
    """The bridges behind an open door, the quickest first. Asks all of them at once and waits for no late one."""
    pool, found = ThreadPoolExecutor(min(12, max(1, len(bridges))), thread_name_prefix='tor-knock'), []
    waiting, end = {pool.submit(knock, bridge): bridge for bridge in bridges}, None
    try:
        while waiting and len(found) < TOGETHER and (end is None or time.monotonic() < end):
            done, _ = wait(waiting, None if end is None else max(0, end - time.monotonic()), FIRST_COMPLETED)
            for task in done:
                bridge = waiting.pop(task)
                if task.result() is not None:
                    found.append((task.result(), bridge))
                    end = end or time.monotonic() + LATE
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return [bridge for _, bridge in sorted(found, key=lambda row: row[0])]


class Climb:
    """`run()` returns the ready client. `close()` ends it at any time and from any thread."""

    def __init__(self, make, rounds, *, knock=answering, stall=None, pause=.25):
        """`make(bridges)` builds a client that has not started. `rounds` is [(transport, bridges)]."""
        self._make, self._rounds, self._knock, self._pause = make, list(rounds), knock, pause
        self._stall = STALL if stall is None else stall
        self.client = self.transport = None
        self.cancel, self._lock = threading.Event(), threading.Lock()

    def state(self):
        """What the page shows: the state of the client, or a start that is still under way."""
        client = self.client
        found = client.state() if client is not None else dict(status='starting', progress=0, reason=None)
        return dict(found, transport=self.transport)

    def run(self):
        failure = UnblockError('tor_bootstrap_timeout')
        for transport, bridges in self._rounds:
            self._check()
            self.transport = transport
            if bridges and not (bridges := self._knock(bridges)[:TOGETHER]):
                failure = UnblockError('tor_bootstrap_timeout', 'connection_timeout')
                continue
            try:
                return self._round(transport, bridges)
            except UnblockError as exc:
                if exc.code in ('cancelled', 'no_exit_in_country', 'tor_changed', 'tor_missing', 'tor_geoip_missing',
                                'tor_signature_invalid', 'tor_already_running'):
                    raise                       # Another bridge has the same trouble.
                failure = exc
        raise failure

    def _check(self):
        if self.cancel.is_set():
            raise UnblockError('cancelled')

    def _start(self, bridges):
        client = self._make(bridges)
        with self._lock:
            self._check()
            self.client = client
        client.start()
        return client

    def _round(self, transport, bridges):
        client = self._start(bridges)
        try:
            best, since, split = -1, time.monotonic(), len(bridges) > 1
            while True:
                self._check()
                state, now = client.state(), time.monotonic()
                if state['status'] == 'ready':
                    return client
                if state['status'] in ('failed', 'off') or state['reason'] == 'no_exit_in_country':
                    raise UnblockError(state['reason'] or 'tor_not_running')
                if state['progress'] > best:
                    best, since = state['progress'], now
                limit = LOADING_STALL if best >= LOADING else self._stall[transport]
                if split and best >= LOADING and now - since >= SPLIT:
                    split = False
                    if 0 < len(live := client.answering()) < len(bridges):
                        client.stop()
                        client, best, since = self._start(live), -1, time.monotonic()
                        continue
                if now - since >= limit:
                    raise UnblockError('tor_bootstrap_timeout', state['reason'])
                self.cancel.wait(self._pause)
        except BaseException:
            client.stop()
            raise

    def close(self):
        self.cancel.set()
        with self._lock:
            client = self.client
        if client is not None:
            client.stop()
