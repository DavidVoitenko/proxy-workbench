"""Share this computer's open internet with people the owner knows.

The pinned Mihomo core accepts each guest by a personal key (VLESS with Reality,
Hysteria 2 as the second way) and hands every connection to `Relay`, a SOCKS5
server on 127.0.0.1. The relay resolves the name, refuses the home network and
mail port 25, counts, limits the speed and then connects. So there is one place
through which a guest's traffic can leave, and a limit cannot be bypassed.

Visited addresses are never stored or shown. `portmap` opens the router port. A home that has none can wait at a
meeting point instead, see `meeting`: only when its owner has chosen that, with Hysteria 2 alone and no open port.
"""
from __future__ import annotations

import asyncio
from collections import deque
from contextlib import ExitStack, suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
import hmac
import ipaddress
import json
import math
from pathlib import Path
import secrets
import socket
import struct
import sys
import threading
import time
from types import SimpleNamespace
from urllib.parse import quote

from proxy_workbench.base.socket_address import socket_address
from proxy_workbench.vpn.exits import VpnError
from ..nodes import links
from ..servers import portmap, server
from ..nodes.model import UnblockError, host as _host, port as _port
from ..servers.portmap import allowed
from . import meeting


SCHEMA = 1
MAX_GUESTS = 32
#: `server.check_cover` had nothing against these on 2026-12-22 and verifies any other. Xray-core warns that names
#: with apple, icloud or microsoft get an address blocked sooner (infra/conf/transport_security.go).
COVERS = ('www.samsung.com', 'www.lg.com', 'www.sony.com', 'www.debian.org')
STUN = ('stun.cloudflare.com', 3478)
_LOOPBACK = '127.0.0.1'
_BLOCKED_PORTS = frozenset({25})
_CHUNK = 64 * 1024
_CONNECT = 5.0                      # The core itself gives up after the same time.
_IDLE = 900.0
_LAST = 1.0                         # For the last bytes of a connection that was ended on purpose or has failed.
_PROOF = 8.0                        # For the listeners of the core to open.
_UDP_IDLE = 120.0
_MAX_STREAMS = 256                  # Connections of one guest at a time.
_MAX_FILES = 800                    # Descriptors of all guests: `select` elsewhere needs numbers below 1024.
_RESERVE = 4                        # Accounts made in advance.
_SLOT_IDLE = 30.0                   # A silent device frees its place, so a phone can change networks.
_REGRET = 600                       # Seconds in which changed limits can be taken back.

_SEES = [*(dict(who=who, sees=sees.split()) for who, sees in (
    ('guest', 'your_ip'), ('websites', 'your_ip guest_looks_like_you'),
    ('your_provider', 'guest_destinations traffic_volume'), ('guest_provider', 'your_ip cover_name traffic_volume'),
    ('you', 'guest_ip traffic_volume time_online'), ('port_scanner', 'cover_site'))),
    dict(who='stun_server', sees=['your_ip'], name=STUN[0])]
_WARNINGS = ('you_answer_for_guests', 'provider_terms', 'traffic_counts_twice', 'computer_must_stay_on',
             'router_rule', 'system_firewall_prompt', 'destinations_not_recorded')


def _within(value, low, high, kinds=(int,)):
    return value is None or type(value) in kinds and low <= value <= high


@dataclass(frozen=True)
class Limits:
    """None removes a limit. Megabytes count both directions of the guest's own traffic."""

    mb_per_day: int | None = 5000
    mbit: float | None = 25             # Each direction, all devices of the guest together.
    days: int | None = 30
    devices: int | None = 2             # Different network addresses at the same moment.

    def __post_init__(self):
        if not (_within(self.mb_per_day, 1, 10**8) and _within(self.mbit, .1, 10**5, (int, float))
                and _within(self.days, 1, 3650) and _within(self.devices, 1, 100)):
            raise UnblockError('invalid_limits')


@dataclass(frozen=True)
class Settings:
    """`public_host` is an optional DNS name that follows the home address, for example from a DDNS service."""

    cover: str = COVERS[0]
    port: int = 443                     # Preferred port on the router. The router may choose another.
    hysteria: bool = True
    public_host: str | None = None
    title: str = 'Friend'               # The name guests see in their application.
    guests: tuple = ('Guest 1',)        # Created at the first start.
    limits: Limits = Limits()
    autostart: bool = False
    forwarded: bool = False             # The owner has opened the port on the router by hand, see `home_exit`.

    def __post_init__(self):
        _port(self.port)
        if (any(type(value) is not bool for value in (self.hysteria, self.autostart, self.forwarded))
                or type(self.limits) is not Limits
                or not 1 <= len(self.guests) <= MAX_GUESTS):
            raise UnblockError('invalid_settings')
        vars(self).update(cover=server._cover(self.cover), title=_label(self.title),
                          guests=tuple(map(_label, self.guests)),
                          public_host=self.public_host and _host(self.public_host))


def _ident():
    return 'g' + secrets.token_hex(4)


def _label(value):
    text = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(value)).split())[:40]
    if not text:
        raise UnblockError('invalid_name')
    return text


async def resolve(name, number):
    """System DNS. The caller filters the answer and connects to exactly what was filtered."""
    rows = await asyncio.get_running_loop().getaddrinfo(name, number, type=socket.SOCK_STREAM)
    return [row[4][0].partition('%')[0] for row in rows]


class _Denied(Exception):
    """The argument is a closed SOCKS5 reply code, RFC 1928 section 6."""


class Pace:
    """The speed limit of one direction, kept as the time when the line is free again."""

    def __init__(self, account, clock=time.monotonic):
        self.account, self.clock, self.free = account, clock, 0.0

    def delay(self, size, drop=False):
        mbit, now = self.account.limits.mbit, self.clock()
        if mbit is None:
            return 0.0
        if drop and self.free - now > .25:
            return None
        # A quarter of a second in advance keeps pages quick after a pause.
        self.free = max(self.free, now - .25) + size / (mbit * 125_000)
        return max(0.0, self.free - now)


@dataclass(eq=False)
class Account:
    """One guest as the relay sees it. Only the relay thread moves traffic, others set `closed` and a new day."""

    id: str
    limits: Limits
    used: int = 0                       # Bytes of the current day.
    total: int = 0
    closed: str | None = None           # 'expired', 'revoked' or 'stopped'.
    seen: float | None = None
    password: str = field(default_factory=lambda: secrets.token_urlsafe(24), repr=False)
    tasks: dict = field(default_factory=dict, repr=False)      # Open connections and their descriptors.
    lock: object = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self):
        self.pace = Pace(self), Pace(self)      # To the site, to the guest.

    @property
    def left(self):
        limit = self.limits.mb_per_day
        return math.inf if limit is None else limit * 1_000_000 - self.used

    @property
    def refusal(self):
        return self.closed or ('daily_limit' if self.left <= 0 else None)

    def take(self, size):
        """Count a block before it is forwarded, or refuse it."""
        with self.lock:
            if self.closed or size > self.left:
                if not self.closed:
                    self.used += self.left  # The day is over even if a smaller block would still fit.
                raise _Denied(2)
            self.used, self.total, self.seen = self.used + size, self.total + size, time.time()


class Relay:
    """SOCKS5 with a password per guest, on 127.0.0.1 only. Runs in its own thread."""

    def __init__(self, *, resolver=resolve, permit=allowed):
        self.accounts, self.own = {}, ()
        self._resolve, self._permit = resolver, permit
        self._loop = self._thread = self.port = None
        self._ending = set()                # Connections that wait for their last bytes.

    def start(self):
        ready = threading.Event()
        with suppress(ImportError, OSError, ValueError):
            import resource
            soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
            if soft < 1024:                 # A macOS application starts with 256.
                resource.setrlimit(resource.RLIMIT_NOFILE, (1024, hard))

        async def main():
            self._loop, self._stop = asyncio.get_running_loop(), asyncio.Event()
            try:
                server = await asyncio.start_server(self._serve, _LOOPBACK, 0, limit=_CHUNK)
                self.port = server.sockets[0].getsockname()[1]
            finally:
                ready.set()
            await self._stop.wait()
            server.close()
            # Every connection that ends here leaves one more task, for its last bytes.
            while tasks := [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await asyncio.sleep(0)

        self._thread = threading.Thread(target=lambda: asyncio.run(main()), name='unblock-friend-relay', daemon=True)
        self._thread.start()
        ready.wait(10)
        if self.port is None:
            raise UnblockError('relay_start_failed')

    def close(self):
        if self._thread is not None and self._thread.is_alive():
            with suppress(RuntimeError, AttributeError):
                self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(10)

    def drop(self, account):
        """End every connection of one guest now."""
        with suppress(RuntimeError):
            self._loop.call_soon_threadsafe(lambda: [task.cancel() for task in tuple(account.tasks)])

    async def _serve(self, reader, writer):
        task, account = asyncio.current_task(), None
        try:
            async with asyncio.timeout(10):
                account = await self._login(reader, writer)
                command, name, number = await self._request(reader)
            files = 4 if command == 3 else 2
            if (account.refusal or len(account.tasks) >= _MAX_STREAMS
                    or files + sum(sum(a.tasks.values()) for a in self.accounts.values()) > _MAX_FILES):
                raise _Denied(2)
            account.tasks[task] = files
            if command == 1:
                await self._connect(account, name, number, reader, writer)
            elif command == 3:
                await _Datagrams(self, account).run(reader, writer)
            else:
                raise _Denied(7)
        except _Denied as exc:
            with suppress(OSError):
                writer.write(b'\5' + bytes(exc.args) + b'\0\1' + bytes(6))
                await writer.drain()
        except (OSError, EOFError, ValueError, TimeoutError, asyncio.CancelledError):
            # A cancelled connection was closed on purpose: a limit, a removal or the end of sharing.
            pass
        finally:
            if account is not None:
                account.tasks.pop(task, None)
            self._end(writer, account is None or not (account.refusal or task.cancelling()))

    def _end(self, writer, whole):
        """Close after the last bytes. Whoever does not take them must not hold the connection for ever."""
        async def last():
            try:
                writer.transport.set_write_buffer_limits(0)     # `drain` waits for the very last byte now.
                async with asyncio.timeout(_IDLE if whole else _LAST):
                    await writer.drain()
            except (OSError, TimeoutError):
                pass
            finally:
                writer.transport.abort()        # Not `close` first: after it Python 3.11 on Windows ignores this.
        task = asyncio.ensure_future(last())
        self._ending.add(task)
        task.add_done_callback(self._ending.discard)

    async def _login(self, reader, writer):
        version, count = await reader.readexactly(2)
        if version != 5 or 2 not in await reader.readexactly(count):
            raise ValueError                # Without a password nothing works, even on this computer.
        writer.write(b'\5\2')
        version, size = await reader.readexactly(2)
        name = (await reader.readexactly(size)).decode('ascii')
        secret = await reader.readexactly((await reader.readexactly(1))[0])
        account = self.accounts.get(name)
        if version != 1 or account is None or not hmac.compare_digest(account.password.encode(), secret):
            writer.write(b'\1\1')
            await writer.drain()
            raise ValueError
        writer.write(b'\1\0')
        return account

    @staticmethod
    async def _request(reader):
        version, command, _, kind = await reader.readexactly(4)
        if version != 5 or kind not in (1, 3, 4):
            raise _Denied(8)
        size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
        raw = await reader.readexactly(size)
        name = raw.decode('ascii') if kind == 3 else str(ipaddress.ip_address(raw))
        return command, name, int.from_bytes(await reader.readexactly(2), 'big')

    async def _addresses(self, name, number):
        """Public addresses behind a destination. A name that also points home keeps only the public ones."""
        if number in _BLOCKED_PORTS or not number:
            raise _Denied(2)
        try:
            found = [str(ipaddress.ip_address(name))]
        except ValueError:
            try:
                async with asyncio.timeout(_CONNECT):
                    found = await self._resolve(name, number)
            except (OSError, UnicodeError, TimeoutError):
                raise _Denied(4) from None
        safe = [value for value in dict.fromkeys(found) if self._permit(value, self.own)]
        if not safe:
            raise _Denied(2 if found else 4)
        return safe[:4]

    @staticmethod
    async def _dial(addresses, number):
        """The first connection that opens. The next address starts a moment later, as in RFC 8305."""
        found = []

        async def attempt(place, address):
            await asyncio.sleep(place * .25)
            with suppress(OSError):
                found.append(await asyncio.open_connection(address, number, limit=_CHUNK))
        tasks = [asyncio.create_task(attempt(*item)) for item in enumerate(addresses)]
        try:
            with suppress(TimeoutError):
                for done in asyncio.as_completed(tasks, timeout=_CONNECT):
                    await done
                    if found:
                        return found.pop(0)
            raise _Denied(5)
        finally:
            for task in tasks:
                task.cancel()
            for _, writer in found:
                writer.close()

    async def _connect(self, account, name, number, reader, writer):
        remote, whole = await self._dial(await self._addresses(name, number), number), False
        try:
            writer.write(b'\5\0\0\1' + bytes(6))
            moved = [time.monotonic()]
            async with asyncio.TaskGroup() as group:
                group.create_task(self._pump(reader, remote[1], account, account.pace[0], moved))
                group.create_task(self._pump(remote[0], writer, account, account.pace[1], moved))
            whole = True
        except* (OSError, EOFError, TimeoutError, _Denied):
            pass
        finally:
            self._end(remote[1], whole)

    @staticmethod
    async def _pump(reader, writer, account, pace, moved):
        while True:
            limit = asyncio.timeout(_IDLE)
            try:
                async with limit:
                    if not (data := await reader.read(_CHUNK)):
                        break
            except TimeoutError:
                if time.monotonic() - moved[0] >= _IDLE or not limit.expired():     # Or the system has given it up.
                    raise
                continue                    # A long download is silent in the other direction.
            moved[0] = time.monotonic()
            account.take(len(data))
            if (delay := pace.delay(len(data))) > 0:
                await asyncio.sleep(delay)
            writer.write(data)
            await asyncio.wait_for(writer.drain(), _IDLE)
        if writer.can_write_eof():
            writer.write_eof()


class _Side(asyncio.DatagramProtocol):
    """The base class ignores ICMP errors, so one dead destination does not end the others."""

    def __init__(self, received):
        self.datagram_received = received


class _Datagrams:
    """One UDP association, RFC 1928 section 7: a loopback socket for the core and two outside."""

    def __init__(self, relay, account):
        self.relay, self.account, self.used = relay, account, time.monotonic()
        self.core = self.peer = None
        self.sides, self.names, self.contacts, self.jobs = {}, {}, set(), set()

    async def run(self, reader, writer):
        """The control connection ends the association."""
        opened, create = [], asyncio.get_running_loop().create_datagram_endpoint
        try:
            self.core, _ = await create(lambda: _Side(self._outgoing), (_LOOPBACK, 0))
            opened.append(self.core)
            for family, local in ((4, '0.0.0.0'), (6, '::')):
                with suppress(OSError):
                    self.sides[family], _ = await create(lambda: _Side(self._incoming), (local, 0))
                    opened.append(self.sides[family])
            number = self.core.get_extra_info('sockname')[1]
            writer.write(b'\5\0\0\1' + socket.inet_aton(_LOOPBACK) + number.to_bytes(2, 'big'))
            while not (reader.at_eof() or self.account.refusal or time.monotonic() - self.used > _UDP_IDLE):
                with suppress(TimeoutError):
                    async with asyncio.timeout(_UDP_IDLE / 4):
                        await reader.read(256)
        finally:
            for job in self.jobs:
                job.cancel()
            for transport in opened:
                transport.close()

    def _outgoing(self, data, source):
        self.peer = self.peer or source
        # Fragments are optional in RFC 1928 and the core never sends them.
        if source != self.peer or len(data) < 10 or data[2] or data[3] not in (1, 3, 4) or len(self.jobs) >= 64:
            return
        start, size = (5, data[4]) if data[3] == 3 else (4, 4 if data[3] == 1 else 16)
        raw, end = data[start:start + size], start + size
        with suppress(ValueError, struct.error):
            number, = struct.unpack_from('!H', data, end)
            name = raw.decode('ascii') if data[3] == 3 else str(ipaddress.ip_address(raw))
            if (name, number) in self.names:
                self._send(data[end + 2:], self.names[name, number])
            else:
                job = asyncio.get_running_loop().create_task(self._first(name, number, data[end + 2:]))
                self.jobs.add(job)
                job.add_done_callback(self.jobs.discard)

    async def _first(self, name, number, body):
        with suppress(_Denied, OSError):
            found = await self.relay._addresses(name, number)
            # Without IPv6 on this computer the IPv4 address of the same name is used.
            address = next((value for value in found if (6 if ':' in value else 4) in self.sides), found[0])
            if len(self.names) >= 1024:         # Start over: active names come back with the next packet.
                self.names.clear()
                self.contacts.clear()
            self.names[name, number] = address, number
            self._send(body, (address, number))

    def _pass(self, size, pace):
        # Calls and games prefer a lost packet to a late one.
        if pace.delay(size, drop=True) is None:
            return False
        with suppress(_Denied):
            self.account.take(size)
            self.used = time.monotonic()
            return True

    def _send(self, body, target):
        side = self.sides.get(6 if ':' in target[0] else 4)
        if side is not None and self._pass(len(body), self.account.pace[0]):
            self.contacts.add(target[0])
            side.sendto(body, socket_address(*target[:2]))

    def _incoming(self, data, source):
        address = source[0].partition('%')[0]
        # Only hosts the guest has written to may answer.
        if address in self.contacts and self._pass(len(data), self.account.pace[1]):
            head = (b'\0\0\0\4' if ':' in address else b'\0\0\0\1') + ipaddress.ip_address(address).packed
            self.core.sendto(head + source[1].to_bytes(2, 'big') + data, self.peer)


def core_config(plan, accounts, relay_port, internal, point=None):
    """The server document of `server.render_server` with its exits replaced by the relay. `point`: where to wait for guests."""
    config = json.loads(server.render_server(plan)['config.yaml'])
    for listener in config['listeners']:
        listener['port'] = internal.get('udp' if listener['type'] == 'hysteria2' else 'tcp')
    if point is not None:
        meeting.listen(config, point, internal['udp'])
    config['proxies'] = [dict(name=a.id, type='socks5', server=_LOOPBACK, port=relay_port, username=a.id,
                              password=a.password, udp=True) for a in accounts]
    # Literal home addresses stop here already. Names are resolved once, by the relay.
    literal = [rule + ',no-resolve' for rule in config['rules'] if rule.startswith('IP-CIDR')]
    config['rules'] = [*(f'DST-PORT,{number},REJECT' for number in sorted(_BLOCKED_PORTS)), *literal,
                       *(f'IN-USER,{a.id},{a.id}' for a in accounts), 'MATCH,REJECT']
    config['log-level'] = 'silent'
    return json.dumps(config, ensure_ascii=False).encode()


class Sharing:
    """The whole service. `preview` → `start(confirm)` → `invite(guest)`; `stop` closes the port."""

    def __init__(self, data, *, ports=None, relay=None, core=None, clock=time.time, tick=2.0, door=meeting.Door):
        self.data, self.path = Path(data), Path(data) / 'unblock' / 'friend.json'
        self.ports = self._router = ports or portmap.PortMap(self.data / 'unblock' / 'ports.json', stun=STUN)
        self._new_door, self._door = door, None
        self._new_relay, self._new_core = relay or Relay, core or _start_core
        self.clock, self._tick = clock, tick
        self._lock, self._ended, self._stopping = threading.RLock(), None, threading.Event()
        self._events, self._offer, self._outside, self._last = deque(maxlen=50), None, None, None
        self._loaded = self._choice = self._kept = None
        self._earlier = {}                  # Guest: the limits and the term before the last change, and until when.
        self._reset()
        self._read()

    def _reset(self):
        self._stack = self._core = self._relay = self._opened = None
        self._phase, self._devices, self._away = 'stopped', {}, {}
        self._failures, self._retry, self._look, self._written, self._beat = 0, 0.0, 0.0, 0.0, None
        self._earlier.clear()

    def _read(self):
        saved = portmap.load_private(self.path, {})
        try:
            if saved and saved['schema'] != SCHEMA:
                raise ValueError
            row, inside = saved.get('settings'), saved.get('internal', {})
            self.settings = row and Settings(**dict(row, limits=Limits(**row['limits'])))
            self.plan = server.Plan.from_dict(saved['plan']) if saved.get('plan') else None
            self.internal = {key: _port(inside[key]) for key in ('tcp', 'udp') if key in inside}
            self.enabled = saved.get('enabled') is True
            self.guests = {row['id']: dict(row, limits=Limits(**row['limits'])) for row in saved.get('guests', ())}
            # In a file of its own: an earlier version does not know it and simply asks the router.
            self.point, self.meets = self._kept = meeting.load(self.path.with_name('meeting.json'))
        except (AttributeError, KeyError, TypeError, ValueError, UnblockError):
            raise UnblockError('storage_failed') from None

    @property
    def _met(self):
        """The meeting point in use, None while a port of the router is."""
        return self.point if self.meets else None

    @property
    def next_point(self):
        """The meeting point of the next `preview`, None for a port of the router."""
        return self._choice[0] if self._choice else self._met

    def meet(self, point):
        """The way in of the next `preview`: this meeting point, or None for a port of the router. Not saved before a start."""
        with self._lock:
            if self._stack is not None:
                raise UnblockError('already_running')
            self._offer, self._choice = None, (point,)

    def _save(self):
        for account in (self._relay.accounts.values() if self._relay else ()):
            if account.id in self.guests:
                self.guests[account.id].update(used=account.used, total=account.total, seen=account.seen)
        self._written = time.monotonic()
        if self.point is not None and (self.point, self.meets) != self._kept:
            meeting.save(self.path.with_name('meeting.json'), self.point, self.meets)
            self._kept = self.point, self.meets
        portmap.save_private(self.path, dict(
            # An earlier version refuses a field that it does not know, so this one is written only where it is used.
            schema=SCHEMA, enabled=self.enabled, settings=self.settings and {
                key: value for key, value in asdict(self.settings).items() if key != 'forwarded' or value},
            plan=self.plan and self.plan.to_dict(), internal=self.internal,
            guests=[dict(row, limits=asdict(row['limits'])) for row in self.guests.values()]))

    def _event(self, code, name=None):
        if self._events and (self._events[-1]['code'], self._events[-1]['name']) == (code, name):
            self._events.pop()                  # A repeated event only gets a new time.
        self._events.append(dict(at=int(self.clock()), code=code, name=name))

    def preview(self, settings=None):
        """What will be opened and who will see what. Nothing is changed. Codes, the interface has the words."""
        settings = settings or self.settings or Settings()
        with self._lock:
            self._stopping.clear()
            point = self.next_point
            protocols = ('udp',) if point else ('tcp', 'udp') if settings.hysteria else ('tcp',)
            self.internal = {p: portmap.free_port(p) for p in protocols} | self.internal
            # The token belongs to this answer only: another preview replaces it.
            self._offer = settings, secrets.token_urlsafe(24), point
            return dict(
                confirm=self._offer[1], settings=asdict(settings), sees=_SEES if point is None else [
                    *(row for row in _SEES if row['who'] not in ('port_scanner', 'stun_server')),
                    *(dict(who='stun_server', sees=['your_ip'], name=name.rpartition(':')[0]) for name in point.stun),
                    dict(who='meeting_point', sees=['your_ip', 'guest_ip', 'time_online'], name=point.place[0])],
                blocked=['home_network', 'this_computer', 'mail_port_25'],
                ports=[dict(where=where, protocol=p, port=settings.port if where == 'router' else self.internal[p])
                       for where in (('this_computer',) if point else ('router', 'this_computer')) for p in protocols],
                guests=[row['name'] for row in self.guests.values()] or list(settings.guests),
                warnings=[*(name for name in _WARNINGS if not (point and name == 'router_rule')),
                          *(['starts_with_application'] if settings.autostart else [])])

    def start(self, confirm):
        """Open the port and accept guests. Returns `state()` with `invites` for the guests created now."""
        with self._lock:
            offer, self._offer = self._offer, None
            if offer is None or confirm != offer[1]:
                raise UnblockError('confirmation_required')
            if self._stack is not None:
                raise UnblockError('already_running')
            before = self.settings, self.plan, dict(self.guests), dict(self.internal), self.point, self.meets
            self.settings, last = offer[0], self.settings
            self.point, self.meets = offer[2] or self.point, offer[2] is not None
            if last and self.settings.cover != last.cover:
                self.plan = None                # The cover name is inside every link and certificate.
            # Keep the port of earlier links unless the owner asked for another one.
            self._outside = self.settings.port if last and self.settings.port != last.port else None
            try:
                found = self._start()
            except BaseException as exc:        # The keys behind earlier links must survive a failed attempt.
                self.settings, self.plan, self.guests, self.internal, self.point, self.meets = before
                if getattr(exc, 'code', None) == 'meeting_taken' and self.point is not None and (
                        self.point.url, self.point.name) == (offer[2].url, offer[2].name):
                    # Somebody else has the name, so no code leads here any more. The next attempt takes another one.
                    self.point = meeting.renamed(offer[2])
                    self._choice = (self.point,)
                    with suppress(UnblockError):
                        self._save()
                raise
            self._choice = None
            return found

    def resume(self):
        """At application start: continue only when the owner agreed to `autostart` in a preview."""
        with self._lock:
            if not self.enabled or not self.settings or not self.settings.autostart or self._stack is not None:
                return None
            self._stopping.clear()
            return self._start()

    def _proceed(self):
        if self._stopping.is_set():
            raise UnblockError('cancelled')

    def _start(self):
        from proxy_workbench.base.maintenance import exclusive_lock

        for name in () if self.guests else self.settings.guests:
            self._create(name, self.settings.limits)
        stack, enabled = ExitStack(), self.enabled
        try:
            stack.enter_context(exclusive_lock(self.data / 'unblock' / 'friend.lock'))
        except RuntimeError:
            raise UnblockError('already_running') from None
        try:
            if self.ports is self._door:
                self.ports = self._router       # It also takes back a rule that a crash has left.
            self._phase, self._relay = 'starting', self._new_relay()
            stack.callback(self._relay.close)
            self._relay.start()
            self.ports.recover()
            self._proceed()
            stack.callback(self._close_ports)
            self._open()
            self._proceed()
            self._core = self._new_core(self.data)
            stack.callback(self._end_core)
            self._load()
            self._prove()
            self._proceed()
            self._stack, self._phase, self.enabled, self._ended = stack, 'running', True, threading.Event()
            self._save()
            invites = [self.invite(ident) for ident, row in self.guests.items() if not row['invited']]
        except BaseException:
            self.enabled = enabled
            try:
                stack.close()
            finally:
                self._reset()
            raise
        self._event('started')
        threading.Thread(target=self._watch, args=(self._ended,), name='unblock-friend', daemon=True).start()
        return dict(self.state(), invites=invites)

    def _open(self):
        """Ask the router for the ports, or the meeting point for a place."""
        wanted, plan = [], self.plan
        if self.meets:
            self.ports = self._door = self._new_door(self.point)
            self._proceed()                     # A cancel in this moment has only reached the router.
        for protocol in ('udp',) if self.meets else ('tcp', 'udp') if self.settings.hysteria else ('tcp',):
            if self._core is None:              # A running core holds these ports itself.
                self.internal[protocol] = portmap.free_port(protocol, (self.internal.get(protocol),))
            last = plan and (plan.port if protocol == 'tcp' else plan.hysteria_port)
            wanted.append((protocol, self.internal[protocol], self._outside or last or self.settings.port))
        self._opened = self.ports.open(wanted)
        for note in self._opened.notes:
            self._event(note)
        self._adopt()

    def _adopt(self):
        """Put the outside address and ports into the plan, so new links use them."""
        address = self.settings.public_host or self._opened.address
        outside = {rule.protocol: rule.external_port for rule in self._opened.mappings}
        if self.plan is None:
            # Accounts without a guest reach nothing. With a few in reserve a new guest
            # needs no other listener, and Hysteria 2 sessions of the others go on.
            self.plan = server.create_plan(address, cover=self.settings.cover,
                                           users=[*self.guests, *(_ident() for _ in range(_RESERVE))])
        if self.meets:                          # The links for a port of the router stay as they were.
            self.plan = replace(self.plan, hysteria_port=self.plan.hysteria_port or self.plan.port)
        else:
            self.plan = replace(self.plan, address=address, port=outside['tcp'], hysteria_port=outside.get('udp'))
        self._relay.own = portmap.own_networks(self._opened.address)
        self._look = time.monotonic() + self._pace

    @property
    def _pace(self):
        """Seconds between two looks at the way in."""
        return getattr(self.ports, 'pace', 300)

    def _close_ports(self):
        if self.ports.close():
            self._event('port_left_open')       # The journal keeps the rule for the next start.

    def _load(self):
        """Give the core and the relay the current list of guests. A core that fails is replaced by the watch."""
        accounts = {}
        for ident, row in self.guests.items():
            # Open connections count on the same object, so it is changed and not replaced.
            account = accounts[ident] = self._relay.accounts.get(ident) or Account(
                ident, row['limits'], self._today_used(row), row['total'], seen=row['seen'])
            account.limits = row['limits']
            if account.closed != 'revoked':     # `revoke` marks it before it can take the lock.
                account.closed = 'expired' if row['expires'] is not None and self.clock() >= row['expires'] else None
        self._relay.accounts = accounts
        plan = self.plan
        if ':' in self._opened.address and ':' not in plan.address:
            plan = replace(plan, address='::')  # A DNS name, but the listener must accept IPv6.
        try:
            self._loaded = core_config(plan, list(accounts.values()), self._relay.port, self.internal, self._met)
            self._core.load(self._loaded)
            deadline = time.monotonic() + _PROOF
            while not self._listening():
                if time.monotonic() >= deadline:
                    raise UnblockError('listener_unverified')
                time.sleep(.05)
        except UnblockError:
            self._drop_core()
            raise

    def _prove(self):
        """A home that waits at a meeting point is open only when it can be found there."""
        if self.meets:
            self.ports.prove()

    def _leave(self):
        """Tell the meeting point that the home is gone. Without that it keeps the address for one more minute."""
        if self.meets and self._core is not None and self._loaded:
            with suppress(UnblockError):
                self._core.load(json.dumps(dict(json.loads(self._loaded), listeners=[])).encode())

    def _end_core(self):
        self._leave()
        if self._core is not None:
            self._core.close()

    def _drop_core(self):
        core, self._core, self._phase = self._core, None, 'restarting'
        self._devices.clear()
        self._event('core_stopped')
        core.close()

    def _listening(self):
        """The core only logs a listener that could not start, so look at the ports themselves."""
        if not self.meets:
            with socket.socket() as probe:
                probe.settimeout(1)
                if probe.connect_ex((_LOOPBACK, self.internal['tcp'])):
                    return False
        if not self.plan.hysteria_port:
            return True
        if sys.platform == 'win32':             # No guess there: Windows names the process that has the port.
            with suppress(VpnError, OSError):
                return self._core.pid in portmap.udp_holders(self.internal['udp'])
        return not portmap.is_free('udp', self.internal['udp'])

    def _create(self, name, limits):
        if len(self.guests) >= MAX_GUESTS:
            raise UnblockError('too_many_guests')
        spare = [user.name for user in self.plan.users if user.name not in self.guests] if self.plan else []
        ident = spare[0] if spare else _ident()
        self.guests[ident] = dict(id=ident, name=_label(name), limits=limits, expires=self._term(limits),
                                  day=self._today(), used=0, total=0, seen=None, invited=None)
        if self.plan is not None and not spare:
            for user in (ident, *(_ident() for _ in range(_RESERVE))):
                self.plan = server.add_user(self.plan, user)
        return ident

    def _guest(self, ident):
        if ident in self.guests:
            return self.guests[ident]
        raise UnblockError('guest_not_found')

    def _term(self, limits):
        return int(self.clock()) + limits.days * 86400 if limits.days else None

    def _apply(self):
        try:
            self._save()                        # First of all, so a removal holds whatever happens next.
        finally:
            if self._core is not None:
                self._load()

    def add_guest(self, name, limits=None):
        """A new personal key. Works while sharing runs, other guests stay connected."""
        with self._lock:
            ident = self._create(name, limits or (self.settings or Settings()).limits)
            self._apply()
            return ident

    def set_limits(self, ident, limits, *, undo=False):
        """New limits start now. The term counts again from today. With `undo` they can be taken back for a while."""
        with self._lock:
            row = self._guest(ident)
            self._earlier.pop(ident, None)
            if undo:
                self._earlier[ident] = row['limits'], row['expires'], self.clock() + _REGRET
            row.update(limits=limits, expires=self._term(limits))
            self._apply()

    def _regret(self, ident):
        limits, expires, until = self._earlier.get(ident, (None, None, 0))
        return (limits, expires) if self.clock() < until else None

    def restore_limits(self, ident):
        """The limits and the term from before the last change. What the guest has used since then stays counted."""
        with self._lock:
            row, earlier = self._guest(ident), self._regret(ident)
            if earlier is None:
                raise UnblockError('nothing_to_restore')
            del self._earlier[ident]
            row.update(limits=earlier[0], expires=earlier[1])
            self._apply()

    def revoke(self, ident):
        """Delete the key and end the guest's connections at once. Others on Hysteria 2 connect again."""
        relay = self._relay                     # Not under the lock: the watch may be waiting for the router.
        account = relay.accounts.get(ident) if relay else None
        if account is not None:
            account.closed = 'revoked'
            relay.drop(account)
        with self._lock:
            self._event('revoked', self._guest(ident)['name'])
            del self.guests[ident]
            self._earlier.pop(ident, None)
            if self.plan is not None:
                self.plan = server.remove_user(server.add_user(self.plan, _ident()), ident)
            if self.point is not None and not self.guests:
                self._rename()                  # Nobody needs the old name, and whoever had it cannot ask for the home.
            self._apply()

    def _rename(self):
        self.point = meeting.renamed(self.point)
        if self.meets and self._stack is not None:
            self.ports.point = self.point

    def invite(self, ident):
        """Links for one guest. Whoever has a link has the access: send it over a private channel."""
        with self._lock:
            row = self._guest(ident)
            if self.plan is None:
                raise UnblockError('not_started_yet')
            nodes = [meeting.node(self.point, self.plan, ident).replace(name=self.settings.title)] if self.meets else [
                node.replace(name=self.settings.title + ('' if node.kind == 'vless' else ' UDP'))
                for node in server.client_nodes(self.plan, ident)]
            row['invited'] = self._place()
            self._save()
            texts = [links.to_link(node) for node in nodes]
            return dict(guest=ident, name=row['name'], link=texts[0], links=texts, expires=row['expires'])

    def address_message(self):
        """One text that brings the present address to every guest whose key is still good. See `family_address`."""
        from . import family_address

        with self._lock:
            if self.plan is None or self._stack is None:
                raise UnblockError('not_started_yet')
            if self.meets:                      # The links do not hold the address of the home.
                raise UnblockError('nothing_to_share')
            place = self._place()
            # A message moves the address. Another cover or other keys need a new invitation.
            rows = [row for row in self.guests.values() if row['invited'] and list(row['invited'][3:]) == place[3:]
                    and (row['expires'] is None or self.clock() < row['expires'])]
            text = family_address.write(self.plan, {row['id'] for row in rows}, now=self.clock())
            for row in rows:
                row['invited'] = place
            self._save()
            return dict(text=text, guests=len(rows), left=len(self.guests) - len(rows))

    def _place(self):
        """What a link depends on. When it changes, earlier links stop working."""
        if self.meets:
            return [self.point.url, self.point.name, self.point.token,
                    *(getattr(self.plan, name) for name in ('cover', 'rotation', 'created'))]
        return [getattr(self.plan, name) for name in
                ('address', 'port', 'hysteria_port', 'cover', 'rotation', 'created')]

    def _today(self):
        return datetime.fromtimestamp(self.clock()).toordinal()

    def _today_used(self, row):
        if row.get('day') != self._today():
            row.update(day=self._today(), used=0)
        return row['used']

    def _watch(self, ended):
        while not ended.wait(self._tick):
            with self._lock:
                if ended.is_set():
                    return
                try:
                    self.check()
                except Exception as exc:        # The terms and limits of the guests depend on this thread.
                    self._event(exc.code if isinstance(exc, UnblockError) else 'internal_error')

    def check(self):
        """One round of the watch: the core, days and terms, devices and the router rule."""
        if self._core is None or not self._core.alive():
            return self._restart()
        if time.monotonic() > self._retry + 300:
            self._failures = 0
        if self._beat is not None and self.clock() - self._beat > 60:
            self._look = 0                      # The computer slept and may have woken up elsewhere.
        self._beat = self.clock()
        for ident, row in self.guests.items():
            account = self._relay.accounts[ident]
            if row['day'] != self._today():
                with account.lock:
                    account.used = self._today_used(row)
            if account.closed is None and row['expires'] is not None and self.clock() >= row['expires']:
                account.closed = 'expired'
                self._event('expired', row['name'])
            if account.refusal and account.tasks:
                self._relay.drop(account)
        with suppress(UnblockError):            # A busy core must not delay the router rule.
            self._limit_devices(self._core.rows())
        if self.ports.renewal_due and self.ports.renew():
            self._relocate()
        if time.monotonic() >= self._look:
            self._look = time.monotonic() + 30  # A failed attempt is repeated sooner.
            if self.ports.moved():
                self._reopen()
            elif self._phase == 'reconnecting' and getattr(self.ports, 'met', False):
                self._phase = 'running'         # The home is at the meeting point after all, later than `_prove` has waited.
                self._event('ports_reopened')
            self._look = time.monotonic() + self._pace
        if time.monotonic() - self._written > 30:
            self._save()

    def _restart(self):
        """The core ended by itself. Try again with a growing pause."""
        now = time.monotonic()
        if self._core is not None:
            self._drop_core()
        elif now < self._retry:
            return
        else:
            with suppress(UnblockError):
                self._core = self._new_core(self.data)
                self._load()
                self._phase = 'running' if self.ports.mappings else 'reconnecting'
                self._event('core_restarted')
                return
        self._retry = now + min(2 ** self._failures, 60)
        self._failures += 1

    def _relocate(self):
        """The router gave another address or port. The core keeps its own port."""
        address = self.ports.mappings[0].address
        if portmap.address_kind(address) != 'public':
            return self._reopen()               # Perhaps IPv6 is left.
        self._opened = replace(self._opened, address=address, mappings=tuple(self.ports.mappings))
        self._away.clear()
        self._adopt()
        self._event('address_changed')
        self._save()

    def _reopen(self):
        """This computer moved to another network, or the router lost the rule."""
        address = self._opened.address
        self._leave()                           # An unchanged listener would not begin again.
        self._close_ports()
        self._away.clear()
        self._phase = 'reconnecting'
        self._open()
        self._load()
        self._prove()
        self._phase = 'running'
        self._event('address_changed' if self._opened.address != address else 'ports_reopened')
        self._save()

    def _limit_devices(self, rows):
        """Places go to the addresses that came first. A silent address gives its place back."""
        now, current, devices = time.monotonic(), {}, {}
        for row in rows:
            meta = row.get('metadata') or {}
            with suppress(ValueError):
                address = ipaddress.ip_address(meta.get('sourceIP', ''))
                if allowed(getattr(address, 'ipv4_mapped', None) or address, self._relay.own):
                    self._away[meta.get('inboundUser')] = self.clock()      # Not over the Wi-Fi of this home.
                # One device changes its IPv6 address inside a /64.
                place = str(address if address.version == 4 else ipaddress.ip_network((address, 64), strict=False))
                current.setdefault((meta.get('inboundUser'), place), []).append(row)
        for ident, guest in self.guests.items():
            places = devices[ident] = {}
            limit, taken = guest['limits'].devices, 0
            for (user, place), items in current.items():
                if user == ident:
                    amounts = sorted((row['id'], row.get('upload', 0), row.get('download', 0)) for row in items)
                    first, active, last = self._devices.get(ident, {}).get(place, (now, now, amounts))
                    places[place] = first, active if amounts == last else now, amounts
            for place, (_, active, amounts) in sorted(places.items(), key=lambda item: item[1][0]):
                if limit is not None and taken >= limit:
                    del places[place]
                    self._event('too_many_devices', guest['name'])
                    for connection, *_ in amounts:
                        self._core.drop(connection)
                elif now - active < _SLOT_IDLE:
                    taken += 1
        self._devices = devices

    def stop(self):
        """Disconnect everybody and close the router port. The keys stay for the next start."""
        self.cancel()
        with self._lock:
            self.enabled = False
            self._shut()
            self._save()

    def close(self):
        """The application ends. `autostart` still applies at the next start."""
        self.cancel()
        with self._lock:
            self._shut()

    def _shut(self):
        if self._stack is None:
            return
        self._ended.set()
        for account in self._relay.accounts.values():
            account.closed = 'stopped'
        with suppress(UnblockError):            # A full disk must not keep the port open.
            self._save()
        stack, self._stack = self._stack, None
        try:
            stack.close()
        finally:
            self._reset()
            self._event('stopped')

    def cancel(self):
        """End a `start` that is under way, also one that is only about to begin. Safe from another thread."""
        self._stopping.set()
        self.ports.cancel()

    def state(self):
        """For the interface. No keys, links or visited addresses. Does not wait for a slow `start`."""
        if self._lock.acquire(timeout=.3):
            try:
                self._last = self._view()
            finally:
                self._lock.release()
        return dict(self._last or self._view(), phase=self._phase)

    def _view(self):
        guests, relay, opened = [], self._relay, self._opened
        running, place = self._stack is not None, self.plan and self._place()
        for ident, row in tuple(self.guests.items()):
            account = relay and relay.accounts.get(ident)
            used = account.used if account else row['used'] if row['day'] == self._today() else 0
            expired = row['expires'] is not None and self.clock() >= row['expires']
            guests.append(dict(
                id=ident, name=row['name'], limits=asdict(row['limits']), expires=row['expires'], used_today=used,
                used_total=account.total if account else row['total'], seen=account.seen if account else row['seen'],
                status='expired' if expired else account and account.refusal or 'active',
                devices=len(self._devices.get(ident, ())), connections=len(account.tasks) if account else 0,
                away=self._away.get(ident),
                invite_outdated=bool(row['invited'] and place and row['invited'] != place),
                undo=self._regret(ident) is not None))
        return dict(
            running=running, phase=self._phase,
            address=(opened.address if self.meets and opened else self.plan.address) if running and self.plan else None,
            meeting=meeting.shown(self), ports=[rule.public() for rule in opened.mappings] if opened else [],
            notes=list(opened.notes) if opened else [], guests=guests,
            online=sum(bool(guest['devices']) for guest in guests),
            used=sum(guest['used_today'] for guest in guests), events=list(self._events))


def _start_core(data):
    """The pinned core with only its controller open. The guests' document is loaded into it."""
    from ..connection.controller import Core, Cores

    try:
        with ExitStack() as stack:
            core = Core(stack.enter_context(Cores(data)))
            stack.callback(core.close)
            api = core.controller
            return SimpleNamespace(
                alive=core.alive, pid=core._child.pid, load=api.load, close=stack.pop_all().close,
                # `Controller.connections` leaves out the account and the address, which this module needs.
                rows=lambda: api._object('/connections').get('connections') or [],
                drop=lambda ident: api._done('DELETE', '/connections/' + quote(ident, safe='')))
    except UnblockError as exc:
        raise UnblockError('core_not_installed' if exc.code == 'not_installed' else exc.code) from None
