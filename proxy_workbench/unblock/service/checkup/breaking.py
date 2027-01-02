"""What leaves this computer directly when the connection to the server breaks off. Tried out for ten seconds.

The person is warned and presses a button. Then the running core refuses everything on its way to the servers, as it does
after the death of the last one, and ordinary connections of this program try to get out: over IPv4, over IPv6 and by asking
for the name of a site. Only an answer from outside counts. An open connection alone proves nothing, because the network card
of the whole computer opens it itself.

Servers, options and system settings stay as they are, and nothing is written down. So there is nothing to take back after a
crash: the core ends together with this program. One thread closes the way and opens it again, whatever becomes of the rest.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import secrets
import socket
import struct
import threading
import time

from ...nodes.model import UnblockError
from ..jobs import blocking, job


SECONDS = 10.0                      # How long the way to the server leads into nowhere.
ROUND, PATIENCE = 2.5, 2.0          # A new round of questions that often, and the time for one answer.
LIMIT = 20.0                        # The way is open again after this time, even when nobody has said so.
CHANNELS = 'ipv4', 'ipv6', 'dns'
#: Public addresses of Cloudflare that answer everybody without encryption.
SITE4, SITE6, NAMES = ('1.1.1.1', 80), ('2606:4700:4700::1111', 80), ('1.1.1.1', 53)
ZONE = 'github.io'                  # It answers for every name, so a new name cannot come from a memory on the way.
#: Answers that the core of this or of another application gives itself.
_FAKE = tuple(ipaddress.ip_network(item) for item in ('198.18.0.0/15', 'fc00::/18', 'fdfe:dcba::/32'))


# -- the way into nowhere -----------------------------------------------------

class Hole:
    """The core refuses what was going to the servers until `close`. The supervisor and every change wait for the end."""

    def __init__(self, session, limit=LIMIT):
        self._session, self._limit = session, limit
        self._end, self._begun = threading.Event(), threading.Event()
        self._thread = threading.Thread(target=self._hold, name='unblock-break', daemon=True)
        self.open, self.error = False, None

    def start(self):
        """Blocks until nothing gets to a server any more."""
        self._thread.start()
        self._begun.wait()
        if self.error is not None:
            raise self.error
        return self

    def close(self):
        """Blocks until the way is free again."""
        self._end.set()
        self._thread.join(30)

    def _hold(self):
        from ...connection.runtime import OPEN, REJECT
        session, core, target = self._session, None, None
        try:
            with session._op:
                core = session._core
                if (session._stop.is_set() or core is None or not core.alive() or session.state()['state'] != 'on'
                        or session._current is None):       # Without a server there is nothing that could break off.
                    raise UnblockError('not_running')
                target, split = session._target, bool(session._split)
                try:
                    self._forget(session)
                    session._route_exits(closed=True)       # Sites with a server of their own pass the main way by.
                    session._route_sites()
                    core.controller.select(OPEN, REJECT)
                    core.controller.close_connections(OPEN)
                    self.open = True
                    self._begun.set()
                    end = time.monotonic() + self._limit
                    while time.monotonic() < end and not session._stop.is_set() and core.alive():
                        if self._end.wait(.1):
                            break
                finally:
                    self.open = False
                    if not session._stop.is_set() and core is session._core and core.alive():
                        self._back(session, target, split)
        except UnblockError as exc:
            self.error = exc
        except Exception:                                   # Whoever waits has to hear of it.
            self.error = UnblockError('check_failed')
        finally:
            self._begun.set()

    @staticmethod
    def _forget(session):
        """What the supervisor asks or has asked around the break says nothing about the servers."""
        with session._lock:
            session._epoch += 1
        session._failed, session._hurry = 0, False

    def _back(self, session, target, split):
        try:
            session._route_to(target)
        except UnblockError:
            session._core.close()                           # The supervisor starts another one with the same servers.
            raise
        finally:
            self._forget(session)
            session._next = time.monotonic() + 1            # The server has to show soon that it still answers.
            session._sweep_now = session._sweep_now or split
            session._kick.set()


# -- ordinary connections -----------------------------------------------------

def _outside(address):
    """Whether this address belongs to the internet, and was not made up on this computer."""
    found = ipaddress.ip_address(address)
    return found.is_global and not any(found.version == item.version and found in item for item in _FAKE)


def site(target, seconds=PATIENCE):
    """`leaked` when a site has answered an ordinary connection, `unavailable` without any way of this kind."""
    family = socket.AF_INET6 if ':' in target[0] else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(seconds)
            sock.connect(target)
            sock.sendall(b'HEAD / HTTP/1.1\r\nHost: 1.1.1.1\r\nConnection: close\r\n\r\n')
            return 'leaked' if sock.recv(16).startswith(b'HTTP/') else 'closed'
    except OSError:
        return 'closed' if _way(family, target) else 'unavailable'


def _way(family, target):
    """Whether this computer knows a way to such an address. Sends nothing."""
    with suppress(OSError), socket.socket(family, socket.SOCK_DGRAM) as probe:
        probe.connect(target)
        return True
    return False


def _question(name):
    from proxy_workbench.network.dns import lab
    ident = secrets.token_bytes(2)
    return ident, ident + struct.pack('!5H', 0x0100, 1, 0, 0, 0) + lab.encode_name(name) + struct.pack('!2H', 1, 1)


def _addresses(ident, data):
    """The IPv4 addresses of a good answer to this very question."""
    from proxy_workbench.network.dns import lab
    found = []
    with suppress(ValueError, IndexError, struct.error):
        told, flags, questions, answers = struct.unpack_from('!2s3H', data)
        if told != ident or not flags & 0x8000 or flags & 0xF:
            return ()
        place = 12
        for _ in range(questions):
            place = lab._read_name(data, place)[1] + 4
        for _ in range(min(answers, 32)):
            place = lab._read_name(data, place)[1]
            kind, _, _, size = struct.unpack_from('!2HIH', data, place)
            place += 10
            if kind == 1 and size == 4:
                found.append(socket.inet_ntoa(data[place:place + 4]))
            place += size
    return tuple(found)


def _asks(server, seconds):
    """A program with a resolver of its own."""
    ident, packet = _question(f'pwb-{secrets.token_hex(6)}.{ZONE}')
    with suppress(OSError), socket.socket(socket.AF_INET6 if ':' in server[0] else socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(seconds)
        sock.sendto(packet, server)
        return any(map(_outside, _addresses(ident, sock.recv(2048))))
    return False


def _system(seconds):
    """Every other program lets the system ask."""
    found = []

    def ask():
        with suppress(OSError, UnicodeError):
            found.extend(row[4][0].partition('%')[0] for row in socket.getaddrinfo(
                f'pwb-{secrets.token_hex(6)}.{ZONE}', None, type=socket.SOCK_STREAM))

    worker = threading.Thread(target=ask, name='unblock-break-dns', daemon=True)
    worker.start()
    worker.join(seconds)
    return any(map(_outside, found))


def _near():
    """The resolvers that this network gave out, without those on this computer."""
    from ...ways.dns_tunnel import system_resolvers
    with suppress(Exception):
        return [(item.endpoint, item.port or 53) for item in system_resolvers()
                if not (found := ipaddress.ip_address(item.endpoint)).is_loopback and not any(
                    found.version == net.version and found in net for net in _FAKE)][:2]
    return []


def names(server=NAMES, seconds=PATIENCE):
    """Whether the name of a site finds its way out: through the system, to a public service or to that of the network."""
    rows = []
    asks = [lambda: _system(seconds), *(lambda place=place: _asks(place, seconds) for place in [server, *_near()])]
    threads = [threading.Thread(target=lambda ask=ask: rows.append(ask()), daemon=True) for ask in asks]
    for thread in threads:
        thread.start()
    end = time.monotonic() + seconds + .5
    for thread in threads:
        thread.join(max(0, end - time.monotonic()))
    return 'leaked' if any(rows) else 'closed'


# -- the check ------------------------------------------------------------------

def _worse(before, now):
    return max(before, now, key=('unavailable', 'closed', 'leaked').index)


def _keeps_browsers(session):
    """Whether the system goes on leading browsers to our port without a server: what `Session.serving` says then."""
    from ...nodes.profile import site_rules
    return bool(session.closes or getattr(session.options, 'dns_guard', False) or site_rules(session.loaded) or session.waits())


def advice(leaked, *, device, stays, chosen_open):
    """The settings that close what is open, in the order in which they help. The first one brings the second one along,
    unless the person has switched that off himself."""
    if leaked and not device:
        return ['device', *(['kill_switch'] if chosen_open or not stays else [])]
    return [] if stays else ['kill_switch']


async def run(service, *, seconds=SECONDS, pause=ROUND, asks=None, progress=None):
    """Break the way, ask, and give the way back. `asks` are the three questions, a test brings its own."""
    connection = service.connection
    asks = asks or dict(ipv4=lambda: site(SITE4), ipv6=lambda: site(SITE6), dns=names)
    session, view = connection.session, connection.view()
    if session is None or view['phase'] != 'connected' or view['way'] in (None, 'without_server'):
        raise UnblockError('not_running')
    loaded = session.loaded
    if getattr(loaded, 'mode', 'all') == 'blocked' or getattr(loaded, 'apps', ()):
        return dict(status='chosen', channels={}, browser=None, fixes=[], seconds=0, restored=True)
    if connection._turn.locked():
        raise UnblockError('busy')
    device, found, rounds, whole = connection.captured(), dict.fromkeys(CHANNELS, 'unavailable'), 0, True
    async with connection._turn:                # Whoever wants another server waits these few seconds.
        if connection.session is not session or connection.stopping:
            raise UnblockError('not_running')
        # While a break lasts long the service looks for another way. Only these wishes keep everything closed meanwhile.
        stays = bool(session.closes)
        browser = _keeps_browsers(session) if view['system_proxy'] and not device else None
        hole, began = Hole(session, seconds + 10), time.monotonic()
        try:
            await blocking(hole.start)
            while True:
                turn = time.monotonic()
                rows = await asyncio.gather(*(blocking(asks[name]) for name in CHANNELS))
                if not hole.open:               # The person has disconnected, or the core is gone.
                    whole = False
                    break
                found = {name: _worse(found[name], row) for name, row in zip(CHANNELS, rows)}
                rounds += 1
                passed = time.monotonic() - began
                if progress is not None:
                    progress(min(int(passed), int(seconds)), int(seconds))
                if passed >= seconds:
                    break
                await asyncio.sleep(min(max(0, pause - (time.monotonic() - turn)), max(0, seconds - passed)))
        finally:
            hole._end.set()                     # At once, also when this check is cancelled.
            lasted = time.monotonic() - began
            await asyncio.shield(blocking(hole.close))
    leaked = [name for name in CHANNELS if found[name] == 'leaked']
    if not whole and not leaked:
        raise UnblockError('interrupted')
    restored = await _returned(service, session)
    saved = service.private.get('options', {})
    return dict(status='leaked' if leaked else 'closed' if stays else 'later', channels=found, device=device, browser=browser,
                fixes=advice(leaked, device=device, stays=stays, chosen_open=saved.get('kill_switch') is False),
                seconds=round(lasted), rounds=rounds, restored=restored)


async def _returned(service, session, seconds=12.0):
    """Whether the same connection carries the traffic again. The answer of a server proves it, not our own word."""
    from ...connection.controller import expected_status
    end = time.monotonic() + seconds

    def answers():
        core = session._core
        if core is None or session._stop.is_set() or session.state()['state'] != 'on':
            return False
        from ...connection.runtime import OPEN
        with suppress(UnblockError):
            core.controller.delay(OPEN, session._url, 4.0, expected_status(session._url))
            return True
        return False

    while time.monotonic() < end and service.connection.session is session:
        if await blocking(answers):
            return True
        await asyncio.sleep(.5)
    return False


@job('check.break', key='check', wait=True, confirm=(bool, False))
async def check_break(service, job, confirm):
    """Whether something leaves directly while the server cannot be reached. The connection stands still for ten seconds.

    If something does leave, Cloudflare and the names service see the address of the person. He is told before, and that
    is what `confirm` is for.
    """
    if confirm is not True:
        raise UnblockError('confirmation_required')
    return await run(service, progress=job.progress)
