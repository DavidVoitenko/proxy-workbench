"""A trial call: ten seconds of something as large as voice, both ways at once, between two channels of our own.

Both channels begin and end in this process, so one clock tells how long each packet was on the way, and nobody else has
to take part. The second one goes through another server when there is one: then the first server has to let in somebody
from outside, as in a call with a friend. The servers of others are asked once or twice for the address of each channel
and never get the stream.

What was measured is the way of the voice. Whether an app lets this account call is another question, and the window
says that nobody has tried it.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import os
import socket
import struct
import threading
import time

from ..nodes.model import UnblockError
from ..ways import stun
from . import loss as service_loss
from .jobs import blocking, job


SECONDS, AGAIN = 10.0, 5.0      # The stream, and the shorter one that tells whose fault a bad result is.
EVERY = 0.02                    # Seconds between two packets, as in every usual call.
VOICE = 160                     # Bytes of one packet: 64 kbit/s, the most that a voice takes.
EXTRA = 60                      # IP, UDP and the cipher of the server take about so many bytes of the line on top.
MOST = 1_000_000                # Bytes of the line in one trial, sent and received.
MEETING = 3.0                   # Seconds until both channels hear each other. A slow server has to open its own line first.
LATE = 1.0                      # Seconds after which a packet is of no use for a talk.
ASKING = 2.5                    # Seconds for the address of one channel.

#: One way, in milliseconds and percent. 150 ms: ITU-T G.114. One percent and 30 ms: the usual demands on a line for calls.
CLEAN = dict(loss=1.0, delay=150, jitter=30)
#: Above this nobody understands the other one any more.
LOST, SLOW = 20.0, 1000

_HEAD = struct.Struct('!4s8sBIQ')       # mark, trial, kind and side, number, microseconds of this process
_MARK, _HELLO, _DATA = b'PWVC', 0, 2    # The side, 0 or 1, is added to the kind.


def word(loss, delay, jitter):
    """`clean`, `rough` or `broken`."""
    if loss is None or delay is None or loss > LOST or delay > SLOW:
        return 'broken'
    clean = loss <= CLEAN['loss'] and delay <= CLEAN['delay'] and (jitter is None or jitter <= CLEAN['jitter'])
    return 'clean' if clean else 'rough'


def own_line():
    """A socket for datagrams to the local port. For a server beside the connection its number has to be known before."""
    line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        line.bind(('127.0.0.1', 0))
    except BaseException:
        line.close()
        raise
    return line


def _opened(packet):
    """(who has sent it, what is inside) of a datagram from the local port."""
    if len(packet) < 10 or packet[:3] != b'\0\0\0' or packet[3] not in (1, 4):
        raise ValueError
    size = 4 if packet[3] == 1 else 16
    port, = struct.unpack('!H', packet[4 + size:6 + size])
    return (str(ipaddress.ip_address(packet[4:4 + size])), port), packet[6 + size:]


class Channel:
    """One end: a socket, the relay of the local port that it uses, and where the other end is."""

    def __init__(self, line, relay=None, stream=None):
        self.line, self.relay, self.stream = line, relay, stream
        self.address = self.peer = None         # As others see this end, and where its packets go.

    def send(self, payload, to=None):
        from .truth import _udp_frame
        to = to or self.peer
        with suppress(OSError):                 # A full buffer loses the packet, as on any line.
            if self.relay is None:
                self.line.sendto(payload, to)
            else:
                self.line.sendto(_udp_frame(*to, payload), self.relay)
            return len(payload)
        return 0

    def receive(self, limit):
        """(from whom, payload), or None when nothing comes in time. Foreign and broken packets count as nothing."""
        self.line.settimeout(max(.001, limit))
        try:
            packet, sender = self.line.recvfrom(4096)
            return (sender[:2], packet) if self.relay is None else _opened(packet)
        except (TimeoutError, BlockingIOError, ConnectionResetError, ValueError, struct.error):
            return None                         # Windows tells a refused packet to whoever listens next.

    def close(self):
        for sock in (self.line, self.stream):
            if sock is not None:
                with suppress(OSError):
                    sock.close()


def _open_socks_udp(port, login=None, line=None, timeout=3.0):
    """(the connection that holds the relay, the socket, the relay) of the local port."""
    from .truth import _relay
    stream = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    try:
        relay = _relay(stream, login=login)
        if line is None:
            line = socket.socket(socket.AF_INET6 if ':' in relay[0] else socket.AF_INET, socket.SOCK_DGRAM)
        return stream, line, relay
    except BaseException:
        stream.close()
        raise


def open_channel(port, login=None, line=None):
    stream, line, relay = _open_socks_udp(port, login, line)
    return Channel(line, relay, stream)


def discover_reflexive(line, relay, echoes=None, *, timeout=ASKING):
    """The address that others see for this socket, or None. Each operator gets one question and, when nobody answers, one more."""
    from .truth import ECHOES
    channel, asked = Channel(line, relay), set()
    end, echoes = time.monotonic() + timeout, list(echoes or ECHOES[:2])
    for turn in range(2):
        for place, echo in enumerate(echoes):
            ident = os.urandom(12)
            asked.add(ident)
            channel.send(stun.encode(stun.BINDING, stun.REQUEST, transaction=ident), echo)
            last = turn and place == len(echoes) - 1
            pause = end if last else min(end, time.monotonic() + timeout / (2 * len(echoes)))
            while (left := pause - time.monotonic()) > 0:
                found = channel.receive(left)
                with suppress(stun.StunError, ValueError, struct.error, TypeError):
                    told = stun.decode(found[1])
                    if told.transaction in asked and (told.method, told.kind) == (stun.BINDING, stun.SUCCESS):
                        if address := stun.mapped_address(told):
                            return address
    return None


def _middle(ordered, part):
    """The value below which `part` of the ordered ones are."""
    place = (len(ordered) - 1) * part
    low = int(place)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (place - low)


class Direction:
    """What came of the packets of one side."""

    def __init__(self):
        self.sent, self.came, self.jitter, self._last, self._lock = 0, {}, 0.0, None, threading.Lock()

    def note(self, number, late):
        with self._lock:
            if number in self.came or late > LATE * 1000:
                return
            self.came[number] = late
            if self._last is not None:              # RFC 3550, the unevenness as a phone counts it.
                self.jitter += (abs(late - self._last) - self.jitter) / 16
            self._last = late

    def facts(self):
        ordered = sorted(self.came.values())
        return dict(
            sent=self.sent, got=len(ordered), loss_pct=round(100 * (self.sent - len(ordered)) / self.sent, 1) if self.sent else None,
            delay_ms=round(_middle(ordered, .5), 1) if ordered else None, jitter_ms=round(self.jitter, 1) if ordered else None,
            spread_ms=round(_middle(ordered, .95) - _middle(ordered, .05), 1) if ordered else None)


class Talk:
    """Two channels that talk with each other, until `stop` is set or so many bytes have passed."""

    def __init__(self, one, other, *, stop=None, most=MOST):
        self.ends, self.stop, self.most = (one, other), stop or threading.Event(), most
        self.bytes, self._trial, self._over = 0, os.urandom(8), threading.Event()
        self._lock, self._heard = threading.Lock(), (threading.Event(), threading.Event())
        self.ways = Direction(), Direction()        # What the first one has said, and what the second one has.

    def _count(self, size):
        with self._lock:
            self.bytes += size + EXTRA if size else 0

    def _pack(self, kind, side, number, size):
        head = _HEAD.pack(_MARK, self._trial, kind + side, number, time.perf_counter_ns() // 1000)
        return head + bytes(max(0, size - len(head)))

    def _say(self, side, payload):
        self._count(self.ends[side].send(payload))

    def _listen(self, side):
        """What this end hears comes from the other one."""
        end = self.ends[side]
        while not self._over.is_set():
            try:
                found = end.receive(.2)
            except OSError:                         # Closed meanwhile.
                return
            if found is None or len(found[1]) < _HEAD.size:
                continue
            mark, trial, kind, number, at = _HEAD.unpack_from(found[1])
            if mark != _MARK or trial != self._trial or kind % 2 == side:
                continue
            self._count(len(found[1]))
            if kind < _DATA:
                # Some servers show every receiver another address. Then the packet itself tells where the answer goes.
                end.peer = found[0]
                self._heard[side].set()
            else:
                self.ways[kind % 2].note(number, max(0.0, (time.perf_counter_ns() // 1000 - at) / 1000))

    def run(self, seconds, *, meeting=MEETING, progress=None):
        """Whether both have heard each other. What came of it is in `ways`."""
        for end, other in zip(self.ends, reversed(self.ends)):
            end.peer = other.address
        threads = [threading.Thread(target=self._listen, args=(side,), name='unblock-trial', daemon=True) for side in (0, 1)]
        for thread in threads:
            thread.start()
        try:
            until, number = time.monotonic() + meeting, 0
            while not all(heard.is_set() for heard in self._heard):
                if time.monotonic() > until or self.stop.wait(.1 if number else 0):
                    return False
                for side in (0, 1):
                    self._say(side, self._pack(_HELLO, side, number, _HEAD.size))
                number += 1
            began = time.perf_counter()
            for number in range(int(seconds / EVERY)):
                # A packet that is late goes out at once, so the whole does not get longer.
                if (pause := began + number * EVERY - time.perf_counter()) > 0:
                    time.sleep(pause)
                if self.stop.is_set() or self.bytes + 4 * (VOICE + EXTRA) > self.most:
                    break
                for side in (0, 1):
                    self.ways[side].sent += 1
                    self._say(side, self._pack(_DATA, side, number, VOICE))
                if progress is not None and number % 10 == 0:
                    progress(time.perf_counter() - began)
            self._last_ones(time.monotonic() + LATE)
            return True
        finally:
            self._over.set()
            for thread in threads:
                thread.join(1)

    def _last_ones(self, until):
        while time.monotonic() < until and not self.stop.wait(.05) and any(
                len(way.came) < way.sent for way in self.ways):
            pass


def _told(talk, mode):
    """The worse one of both directions decides: a talk needs both."""
    rows = [way.facts() for way in talk.ways]

    def worst(name):
        values = [row[name] for row in rows if row[name] is not None]
        return max(values) if values else None
    silent = not all(row['got'] for row in rows)
    found = {name: worst(name) for name in ('loss_pct', 'delay_ms', 'jitter_ms', 'spread_ms')}
    return dict(found, mode=mode, ways=rows, sent=sum(row['sent'] for row in rows), got=sum(row['got'] for row in rows),
                verdict='broken' if silent else word(found['loss_pct'], found['delay_ms'], found['jitter_ms']))


def short_check(port, login=None, echoes=None):
    """Twenty questions to a public server, when nobody gets in from outside. The answers say less than a stream."""
    stats = service_loss.probe_loss(port, echoes=echoes or service_loss.ECHOES, login=login)
    if stats is None:
        raise UnblockError('connection_failed')         # Not even the local port has taken the question.
    found = dict(mode='short', loss_pct=stats['loss_pct'], delay_ms=None, jitter_ms=None, spread_ms=None,
                 sent=stats['sent'], got=stats['got'], verdict='broken')
    if stats['ok']:
        found['delay_ms'], found['spread_ms'] = round(stats['delay_ms'] / 2, 1), stats['spread_ms']     # There and back.
        found['verdict'] = word(stats['loss_pct'], found['delay_ms'], None)
    return found


def trial(port, login=None, *, guest=None, echoes=None, seconds=SECONDS, again=AGAIN, stop=None, progress=None, meeting=MEETING):
    """The whole trial. `guest` is (port, login, line) of a second server, or None. Blocks.

    `closed` in the answer: packets come back from whom they were sent to, but nobody gets in from outside.
    """
    stop, total, spent = stop or threading.Event(), seconds, 0
    began = time.monotonic()

    def address(channel):
        if channel.address is None and not stop.is_set():
            channel.address = discover_reflexive(channel.line, channel.relay, echoes)
        return channel.address

    def talk(other, seconds):
        nonlocal spent
        found = Talk(mine, other, stop=stop, most=MOST - spent)
        # The second, shorter stream leaves the bar where it is: at its end.
        met = found.run(seconds, meeting=meeting, progress=progress and (
            lambda done: progress(min(done, total) if seconds == total else total, total)))
        spent += found.bytes
        return found if met and not stop.is_set() else None

    def result(found, **more):
        return dict(found, closed=False, bytes_total=spent, seconds=round(time.monotonic() - began, 1), **more)

    channels = []
    try:
        mine = open_channel(port, login)
        channels.append(mine)
        known, best = address(mine) is not None, None
        if known and guest is not None:
            with suppress(OSError):                     # The second server says nothing about the first one.
                channels.append(theirs := open_channel(*guest))
                if address(theirs) and (met := talk(theirs, seconds)):
                    best = _told(met, 'two_servers')
                    if best['verdict'] == 'clean':
                        return result(best)
        if known and not stop.is_set():
            # Without a second server, or to know whose fault it is: a bad second one must not be held against this one.
            channels.append(second := open_channel(port, login))
            if address(second) and (met := talk(second, seconds if best is None else again)):
                alone = _told(met, 'one_server')
                if best is None or _order(alone) < _order(best):
                    best = alone
        if best is not None:
            return result(best)
        if stop.is_set():
            raise UnblockError('cancelled')
        found = result(short_check(port, login, echoes))
        found['closed'] = found['got'] > 0
        return found
    except OSError:
        raise UnblockError('connection_failed') from None
    finally:
        for channel in channels:
            channel.close()


def _order(found):
    return ('clean', 'rough', 'broken').index(found['verdict']), found['loss_pct'] if found['loss_pct'] is not None else 100


async def _second(service, session, current):
    """The best other server for the far end: one that works, carries datagrams and is allowed to carry anything."""
    from . import purpose as service_purpose
    if not service_purpose.may_choose(service):
        return None
    here = service.find(current)
    nodes = [node for node in service_purpose.working(service, session) if node.key[:16] != current and node.server != here.server]
    nodes = [node for node in nodes if service_purpose.talks(service, node)]
    found = await service_purpose.permitted(service, nodes[:4])
    return found[0] if found else None


@job('calls.trial', key='calls', two_servers=(bool, True))
async def calls_trial(service, job, two_servers):
    """Ten seconds of voice through the server in use. `offer_other`: another one could be tried."""
    from . import purpose as service_purpose
    connection, truth = service.connection, service.truth
    session = connection.session
    state = session.state() if session is not None else {}
    if not state.get('current') or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    if not truth._asks(connection.settings):
        raise UnblockError('invalid_mode')          # Only listed sites go through the server, so this would go past it.
    current, network, stop = state['current']['id'], service.network(), threading.Event()
    login, other = session.credentials(), await _second(service, session, current) if two_servers else None

    def progress(done, total):
        job.progress(int(done * 10), int(total * 10))

    def beside(line):
        def ask(rows):
            guest = next(((port, (user, password), line) for way, port, user, password in rows if way[0].key == other.key), None)
            return trial(session.port, login, guest=guest, stop=stop, progress=progress)
        return session.beside([(other,)], ask, {other.key: line})

    async def watch():
        while not job.stopped():
            await asyncio.sleep(.1)
        stop.set()
    job.progress(0, int(SECONDS * 10))
    watcher, line = asyncio.ensure_future(watch()), None
    try:
        found = None
        if other is not None:
            line = own_line()
            found = await blocking(beside, line)        # None: the connection was changed meanwhile.
        if found is None and not stop.is_set():
            found = await blocking(trial, session.port, login, stop=stop, progress=progress)
    finally:
        stop.set()
        watcher.cancel()
        if line is not None:
            line.close()
    now = session.state()['current'] if connection.session is session else None
    if found is None or job.stopped() or not now or now['id'] != current:
        raise UnblockError('cancelled')                 # It belongs to a server that is not in use any more.
    offer = found['verdict'] != 'clean' and service_purpose.may_choose(service) and any(
        node.key[:16] != current and service_purpose.talks(service, node) for node in service_purpose.working(service, session))
    found.update(offer_other=offer, real_call_tried=False)
    truth.record_trial((current, network), found)
    return found
