"""One port of this computer for one person, by one invitation, until a named hour.

The server is the one that serves the friends (`friend`): a personal key, the pinned core and a port on the router.
Kept in a folder of its own, like `home_exit`. Two things are turned around here: the guest gets no internet and no
home network, and what he may reach is exactly the chosen port on 127.0.0.1. `DoorRelay` judges every connection and
every destination of a packet, and the rules of the core say the same once more.

A door never opens by itself. After a restart its owner opens it again with one press, and the invitations still fit.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from contextvars import ContextVar
import json
import math
from pathlib import Path
import time

from ..nodes.model import UnblockError, port as _port
from . import door_invite, friend
from .friend import Limits, Settings, _Denied
from .home_exit import Forwarded, HomeExit, by_hand_port


LOOPBACK = '127.0.0.1'
#: The relay itself answers here, so the other computer learns that the way works and how long it stays open.
HELLO = 'door.invalid', 80
#: What people open. The ports are the ones that the programs use by themselves.
KINDS = {
    'minecraft_java': (('tcp', 25565),),
    'minecraft_bedrock': (('udp', 19132),),
    'desktop': (('tcp', 3389),),
    'screen': (('tcp', 5900),),
    'files': (('tcp', 22),),
    'folders': (('tcp', 445),),
    'moonlight': (('tcp', 47984), ('tcp', 47989), ('tcp', 48010), ('udp', 47998), ('udp', 47999), ('udp', 48000)),
    'other': (),
}
FIXED = ('moonlight',)                  # The program at the other end knows only these numbers.
MIN_SECONDS, MAX_SECONDS = 60, 30 * 86400
#: Two addresses at a time: some providers send one computer out through several.
ONE_PERSON = Limits(mb_per_day=None, mbit=None, days=None, devices=2)
_HERE = 30.0                            # Seconds after the last greeting in which the other computer counts as connected.

_LINE = ContextVar('home_door_line', default=(None, None))      # (guest, protocol) of the connection that is served.


def ports_of(kind, port=None, protocol='tcp'):
    """The ports of one choice. A game may use another number than usual, for example a world opened to the LAN."""
    if kind not in KINDS:
        raise UnblockError('invalid_preset')
    usual = KINDS[kind]
    if port is None:
        if not usual:
            raise UnblockError('invalid_port')
        return usual
    if kind in FIXED:
        raise UnblockError('invalid_port')
    if usual:
        return ((usual[0][0], _port(port)),)
    if protocol not in ('tcp', 'udp', 'both'):
        raise UnblockError('invalid_protocol')
    return tuple((item, _port(port)) for item in (('tcp', 'udp') if protocol == 'both' else (protocol,)))


class DoorRelay(friend.Relay):
    """The relay of `friend` with another permit: nothing outside and nothing in the home, only the chosen ports here."""

    def __init__(self, clock=time.time):
        super().__init__(permit=lambda *_: False)
        self.clock, self.doors, self.met, self.silent = clock, {}, {}, set()

    def start(self):
        super().start()
        asyncio.run_coroutine_threadsafe(self._until(), self._loop)     # `close` ends it with everything else.

    async def _until(self):
        """End the open lines at the named moment. The watch of `friend` may be waiting for the router just then."""
        while True:
            await asyncio.sleep(.5)
            for ident, account in tuple(self.accounts.items()):
                if account.tasks and not self._open(ident):
                    for task in tuple(account.tasks):
                        task.cancel()

    def _open(self, ident, protocol=None, number=None):
        """Asked by the clock on the wall: after a sleep the time may have run out before the watch wakes up."""
        until, ports = self.doors.get(ident, (0, ()))
        return self.clock() < until and (protocol is None or (protocol, number) in ports)

    async def _login(self, reader, writer):
        account = await super()._login(reader, writer)
        if not self._open(account.id):
            raise ValueError
        _LINE.set((account.id, 'udp'))          # The packets of this connection are received in its context.
        return account

    async def _connect(self, account, name, number, reader, writer):
        if (name, number) == HELLO:
            return await self._greet(account, reader, writer)
        _LINE.set((account.id, 'tcp'))
        await super()._connect(account, name, number, reader, writer)

    async def _addresses(self, name, number):
        ident, protocol = _LINE.get()
        if name != LOOPBACK or ident is None or not self._open(ident, protocol, number):
            raise _Denied(2)
        return [LOOPBACK]

    async def _dial(self, addresses, number):
        try:
            found = await friend.Relay._dial(addresses, number)
        except _Denied:
            self.silent.add(number)             # The game is not started yet. Both sides are told so.
            raise
        self.silent.discard(number)
        return found

    async def _greet(self, account, reader, writer):
        writer.write(b'\5\0\0\1' + bytes(6))
        try:
            async with asyncio.timeout(10):
                head = await reader.readuntil(b'\r\n\r\n')
        except asyncio.LimitOverrunError:
            raise ValueError from None
        self.met[account.id], account.seen = time.monotonic(), time.time()
        until, ports = self.doors.get(account.id, (0, ()))
        body = json.dumps(dict(left=max(0, math.ceil(until - self.clock())), silent=sorted(
            {number for protocol, number in ports if protocol == 'tcp' and number in self.silent}))).encode()
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: %d\r\n\r\n'
                     % len(body) + (b'' if head.startswith(b'HEAD ') else body))
        await writer.drain()


def rules(doors):
    """The same limits in the words of the core. It judges only the first packet of a UDP session, the relay every one."""
    here = f'(IP-CIDR,{LOOPBACK}/32,no-resolve)'
    return [*(f'AND,((IN-USER,{ident}),(NETWORK,TCP),(DOMAIN,{HELLO[0]}),(DST-PORT,{HELLO[1]})),{ident}' for ident in doors),
            *(f'AND,((IN-USER,{ident}),(NETWORK,{protocol.upper()}),{here},(DST-PORT,{number})),{ident}'
              for ident, (_, ports) in doors.items() for protocol, number in ports), 'MATCH,REJECT']


def _folder(data):
    return Path(data) / 'unblock' / 'home-door'


def kept(data):
    """Whether this computer has invitations of its own. Reads nothing and creates nothing."""
    return (_folder(data) / 'unblock' / 'friend.json').exists()


def invited(data, now=None):
    """Whether some invitation of this computer is still good. Starts nothing."""
    with suppress(UnblockError, AttributeError, KeyError, TypeError):
        rows = friend.portmap.load_private(_folder(data) / 'unblock' / 'friend.json', {}).get('guests', ())
        return any(row['expires'] > (time.time() if now is None else now) for row in rows)
    return False


class HomeDoor(HomeExit):
    """`friend.Sharing` whose guests reach one port of this computer. `admit` → a text; `stop` ends every open line."""

    def __init__(self, data, *, by_hand=None, clock=time.time, **more):
        more.setdefault('core', lambda _: friend._start_core(Path(data)))
        more.setdefault('relay', lambda: DoorRelay(clock))
        make, self._terms = more.pop('core'), None
        friend.Sharing.__init__(self, _folder(data), core=lambda _: self._narrow(make(data)), clock=clock,
                                **{'tick': 1.0, **more})
        self._router, self._by_hand = self.ports, by_hand or Forwarded()

    def _narrow(self, core):
        load = core.load

        def only_doors(payload):
            config = json.loads(payload)
            config['rules'] = rules(self._doors())
            return load(json.dumps(config, ensure_ascii=False).encode())
        core.load = only_doors
        return core

    def _doors(self):
        return {ident: (row['expires'], tuple(map(tuple, row['ports']))) for ident, row in self.guests.items()}

    def _read(self):
        super()._read()
        try:
            for row in self.guests.values():
                if row['kind'] not in KINDS or type(row['expires']) is not int:
                    raise ValueError
                row['ports'] = [[{'tcp': 'tcp', 'udp': 'udp'}[protocol], _port(number)] for protocol, number in row['ports']]
        except (KeyError, TypeError, ValueError, UnblockError):
            raise UnblockError('storage_failed') from None

    def _load(self):
        self._relay.doors = self._doors()
        super()._load()

    def _create(self, name, limits):
        ident = super()._create(name, limits)
        self.guests[ident].update(self._terms)
        return ident

    def _valid(self, row):
        return self.clock() < row['expires']

    def _clear(self):
        """Take out the invitations whose time is over. Their keys go with them."""
        for ident in [ident for ident, row in self.guests.items() if not self._valid(row)]:
            del self.guests[ident]
            # The relay forgets the account next, and whoever it does not know it cannot hang up on.
            if self._relay is not None and (account := self._relay.accounts.get(ident)) is not None:
                account.closed = 'expired'
                self._relay.drop(account)
            if self.plan is not None and any(user.name == ident for user in self.plan.users):
                self.plan = friend.server.remove_user(friend.server.add_user(self.plan, friend._ident()), ident)

    def admit(self, name, kind, ports, seconds, *, forwarded=False, host=None, cover=None):
        """One more person. Opens the door when it is closed. Returns the invitation."""
        if type(seconds) is not int or not MIN_SECONDS <= seconds <= MAX_SECONDS:
            raise UnblockError('invalid_ttl')
        if not 1 <= len(ports) <= door_invite.MAX_PORTS:
            raise UnblockError('invalid_ports')
        with self._lock:
            before = dict(self.guests), self.plan, self.settings, dict(self.internal)
            self._terms = dict(kind=kind, ports=[list(item) for item in ports], expires=int(self.clock()) + seconds)
            try:
                self._clear()
                if self._stack is not None:
                    ident = self._create(name, ONE_PERSON)
                    self._apply()
                else:
                    known = self.settings.port if self.settings and self.settings.forwarded else None
                    self.settings = Settings(
                        title='Door', guests=('Guest',), limits=ONE_PERSON, forwarded=forwarded,
                        port=by_hand_port(known) if forwarded else 443, public_host=host or None,
                        cover=cover or (self.settings.cover if self.settings else friend.COVERS[0]))
                    ident = self._create(name, ONE_PERSON)
                    self._stopping.clear()
                    self._start()
            except BaseException:               # The keys of earlier invitations survive a failed attempt.
                if self._stack is None:
                    self.guests, self.plan, self.settings, self.internal = before
                raise
            finally:
                self._terms = None
            return self.invite(ident)

    def again(self):
        """Open with the invitations that are still good, for example after a restart of this computer."""
        with self._lock:
            if self._stack is not None:
                raise UnblockError('already_running')
            if self.settings is None or not any(self._valid(row) for row in self.guests.values()):
                raise UnblockError('invite_expired')
            self._clear()
            self._stopping.clear()
            self._start()

    def invite(self, ident):
        found = super().invite(ident)
        row = self.guests[ident]
        return dict(guest=ident, name=row['name'], expires=row['expires'], kind=row['kind'],
                    ports=[dict(protocol=protocol, port=number) for protocol, number in row['ports']],
                    code=door_invite.write(row['kind'], row['ports'], row['expires'], found['links']))

    def check(self):
        """The round of `friend`, and the door closes behind the last guest whose time is over."""
        super().check()
        if self._stack is not None and not any(self._valid(row) for row in self.guests.values()):
            self.enabled, over = False, bool(self.guests)
            self._shut()
            if over:
                self._event('time_over')
            with suppress(UnblockError):
                self._save()

    def recover(self):
        return self._router.recover()

    @property
    def wanted(self):
        """It was open when the application ended, and some invitation is still good."""
        return self._stack is None and self.enabled and any(self._valid(row) for row in self.guests.values())

    def view(self):
        """For the state of the service: who may come in, who is here now, until when. No key, link or address."""
        found, relay, now = self.state(), self._relay, time.monotonic()
        running, guests, rule = found['running'], [], next(iter(self.ports.mappings), None)
        for shown in found['guests']:
            row = self.guests.get(shown['id'])
            if row is None:
                continue
            met = relay.met.get(row['id']) if relay is not None else None
            guests.append(dict(
                id=row['id'], name=row['name'], kind=row['kind'], ports=[dict(protocol=p, port=n) for p, n in row['ports']],
                expires=row['expires'], over=not self._valid(row), seen=shown['seen'],
                connected=bool(running and self._valid(row) and (shown['connections'] or met is not None and now - met < _HERE)),
                lines=shown['connections'], outdated=shown['invite_outdated'],
                silent=sorted({n for p, n in row['ports'] if p == 'tcp' and relay is not None and n in relay.silent})))
        return dict(
            running=running, phase=found['phase'], waiting=self.wanted, by_hand=bool(self.settings and self.settings.forwarded),
            only_ipv6=bool(rule and ':' in rule.address), vpn=bool(running and rule and friend.portmap.tunnelled(
                rule.handle.get('local') or (rule.address if ':' not in rule.address else None))), guests=guests, connected=sum(row['connected'] for row in guests),
            again=not running and any(not row['over'] for row in guests))


__all__ = ['DoorRelay', 'HELLO', 'HomeDoor', 'KINDS', 'invited', 'kept', 'ports_of', 'rules']
