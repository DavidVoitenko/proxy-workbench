"""What the page may say about the connection, because somebody has measured it.

`Truth` looks at each new server once: whether sites see another address than that of the person, and whether
datagrams come back, which games and calls need. It also knows what nobody would notice otherwise: another VPN on this
computer, a clock that is wrong, and that after a restart only the browser is protected.

"Always hide my address" is a promise for every moment, so it closes the way past the connection as well: from the
press until the first server answers, and after the last one has died. `sealed` tells which settings ask for that.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from email.utils import parsedate_to_datetime
import os
import socket
import ssl
import struct
import sys
import time

from . import stun
from .model import UnblockError
from .service_jobs import action, blocking, job


#: Who answers a datagram with the address it came from. Three operators: the silence of one proves nothing.
#: The question goes through the server in use, so they see its address and not that of the person.
ECHOES = ('stun.cloudflare.com', 3478), ('stun.l.google.com', 19302), ('stun.nextcloud.com', 3478)
#: Seconds after a new server until each question about datagrams. "They do not pass" takes two silent rounds.
ROUNDS = 1.0, 15.0
#: Seconds for which "nobody knows yet" is honest. After that nobody could find out.
PATIENCE = 40.0
#: Servers of some kinds refuse a clock that is this far off. All others need the right day for their certificates.
SKEW = 90
_CLOCKS = 'www.wikipedia.org', 'www.gstatic.com', '1.1.1.1'
_DATES = 9, 10                                  # OpenSSL: a certificate is not valid yet, or not any more.
_OTHER = 60.0                                   # Seconds between looks for another VPN.
_KNOWN = 600.0                                  # Seconds for which an answer about datagrams needs no new question.
#: A search that ended with one of these found no server. Everything else is a fault that the person has to see.
NO_SERVER = frozenset(('nothing_worked', 'no_working_node', 'node_unavailable', 'sites_not_open', 'no_server_there',
                       'entry_needed', 'auth', 'offline', 'address_visible', 'address_unknown', 'own_silent',
                       'server_forged', 'other_country', 'download_failed', 'download_timeout',
                       # The levels with two servers and with Tor, see `service_shield`.
                       'no_pair', 'no_first_server', 'second_server_seen', 'tor_failed', 'tor_bootstrap_timeout',
                       'tor_missing'))


# -- always hide my address --------------------------------------------------

def sealed(settings):
    """The settings with everything that "always hide my address" promises. Two servers in a row and Tor promise it too.

    A choice of a country hides the address too, but it is no wish to stay offline, so `service_auto` calls this
    with what the person has chosen. `Connection.hold` turns the wish into the lock of the session. `weaker`: one
    server goes on although more is chosen by now. It has to hide the address all the same.
    """
    if settings.get('without_server') or not (
            settings['hide_address'] or settings.get('shield', 'one') != 'one' or settings.get('weaker')):
        return settings
    return {**settings, 'hide_address': True, 'sealed': True}       # The kill switch stays what the person has chosen.


def ask_first(service, agree):
    """For a check that goes past the server. While the address is to stay hidden it needs a yes for this one time."""
    connection = service.connection
    running = connection.session is not None and bool(connection.settings.get('sealed'))
    if agree is not True and (running or sealed(service.options()).get('sealed')):
        raise UnblockError('shows_address')


def keeps_closed(code, reason):
    """Whether the internet stays closed after a search in vain. The page of the network has to open for a sign-in."""
    return code in NO_SERVER and reason != 'sign_in_first'


# -- datagrams ----------------------------------------------------------------

def _exactly(stream, size):
    data = b''
    while len(data) < size:
        if not (piece := stream.recv(size - len(data))):
            raise OSError('closed')
        data += piece
    return data


def _relay(stream):
    """Ask the local port for a relay of datagrams by RFC 1928 and return its address."""
    stream.sendall(b'\5\1\0')
    if _exactly(stream, 2) != b'\5\0':
        raise OSError('login')
    stream.sendall(b'\5\3\0\1' + bytes(6))
    _, code, _, kind = _exactly(stream, 4)
    if code or kind not in (1, 4):
        raise OSError('refused')
    host = _exactly(stream, 4 if kind == 1 else 16)
    port, = struct.unpack('!H', _exactly(stream, 2))
    address = socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, host)
    return ('127.0.0.1' if address in ('0.0.0.0', '::') else address), port


def _payload(packet):
    """What is inside of a relayed datagram."""
    if len(packet) < 5 or packet[:3] != b'\0\0\0' or packet[3] not in (1, 3, 4):
        raise ValueError
    return packet[4 + {1: 4, 3: 1 + packet[4], 4: 16}[packet[3]] + 2:]


def datagrams(port, echoes=ECHOES, *, timeout=3.0):
    """Whether an answer to a datagram comes back through the local port. None when the port itself does not serve.

    Blocks. Nothing goes past the connection: the names are resolved behind the port, too.
    """
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=timeout) as stream:
            relay = _relay(stream)
            with socket.socket(socket.AF_INET6 if ':' in relay[0] else socket.AF_INET, socket.SOCK_DGRAM) as line:
                asked, end = {}, time.monotonic() + timeout
                for turn in range(3):           # A datagram may get lost. That is no answer about the server.
                    for host, number in echoes:
                        ident, name = os.urandom(12), host.encode()
                        asked[ident] = host
                        line.sendto(b'\0\0\0\3' + bytes([len(name)]) + name + struct.pack('!H', number)
                                    + stun.encode(stun.BINDING, stun.REQUEST, transaction=ident), relay)
                    pause = end if turn == 2 else min(end, time.monotonic() + timeout / 4)
                    while (left := pause - time.monotonic()) > 0:
                        line.settimeout(left)
                        with suppress(TimeoutError, ValueError, IndexError, struct.error):
                            found = stun.decode(_payload(line.recvfrom(2048)[0]))
                            if found.transaction in asked and (found.method, found.kind) == (
                                    stun.BINDING, stun.SUCCESS):
                                return True
        return False
    except OSError:
        return None


# -- the clock ------------------------------------------------------------------

async def _time(host, timeout):
    """How a site sees our clock: seconds that it is ahead, 'dates' for a certificate of another time, or None."""
    from .. import tls
    writer = None
    try:
        async with asyncio.timeout(timeout):
            before = time.time()
            reader, writer = await asyncio.open_connection(host, 443, ssl=tls.default_context(), server_hostname=host)
            writer.write(f'HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
            head = await reader.readuntil(b'\r\n\r\n')
        rows = dict(line.lower().split(b':', 1) for line in head.split(b'\r\n')[1:] if b':' in line)
        # A site may answer from a store of its own, with the date of long ago and the age of the page since then.
        told = parsedate_to_datetime(rows[b'date'].strip().decode('ascii')).timestamp() + int(rows.get(b'age', b'0'))
        return (before + time.time()) / 2 - told
    except ssl.SSLCertVerificationError as exc:
        return 'dates' if exc.verify_code in _DATES else None
    except (OSError, ValueError, KeyError, TypeError, EOFError, asyncio.LimitOverrunError):
        return None
    finally:
        if writer is not None:
            writer.close()


async def clock_wrong(skew=3600, hosts=_CLOCKS, *, timeout=4.0):
    """Whether the date or the time of this computer is the reason. Several sites have to say the same.

    The names of the certificates are checked before their dates, so nobody on the way can pretend it.
    """
    rows = await asyncio.gather(*(_time(host, timeout) for host in hosts))
    if any(type(row) is not str and row is not None and abs(row) < skew for row in rows):
        return False
    return sum(row is not None for row in rows) >= 2


#: Where each system sets its clock.
_SETTINGS = dict(darwin=[['/usr/bin/open', 'x-apple.systempreferences:com.apple.Date-Time-Settings.extension']],
                 win32=[['explorer.exe', 'ms-settings:dateandtime']],
                 linux=[['gnome-control-center', 'system', 'datetime'], ['gnome-control-center', 'datetime'],
                        ['systemsettings', 'kcm_clock'], ['timedatectl']])


def open_clock(run=None):
    """Show the page of the system where the clock is set. Changes nothing."""
    import shutil
    import subprocess
    run = run or (lambda command: subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                   stderr=subprocess.DEVNULL))
    for command in _SETTINGS.get(sys.platform, _SETTINGS['linux'])[:3]:
        if shutil.which(command[0]) or command[0] == 'explorer.exe':
            with suppress(OSError):
                run(command)
                return True
    raise UnblockError('program_not_found')


# -- another VPN -----------------------------------------------------------------

def _other_vpn():
    from . import elevated
    return bool(elevated.other_vpn())


def _notice(kind, language=None):
    """A message of the system, because nobody looks at the page right after the computer has started."""
    from .. import i18n, native_alerts
    from ..tray_texts import words
    if program := native_alerts.executable():
        native_alerts.show(program, native_alerts.APP_NAME, words(language or i18n.LANG)(kind))


# -- what the page shows ------------------------------------------------------------

class Truth:
    """The measured facts about the server in use."""

    def __init__(self, service):
        self._service = service
        self.calls, self.other_vpn, self.partly = None, False, False
        self._seen, self._since, self._task, self._rounds, self._tries = None, 0.0, None, [], [0.0]
        self._passes, self._looked, self._quiet_since = {}, 0.0, None

    def view(self):
        connection = self._service.connection
        live = self._seen is not None
        hidden = live and self._service.auto.hidden(self._seen[0]) is not None
        age = time.monotonic() - self._since
        return dict(
            calls={True: 'pass', False: 'blocked'}.get(self.calls, 'unknown' if not self._rounds else None)
            if live and self._asks(connection.settings) else None,
            address=None if not live or hidden else 'checking' if age < PATIENCE else 'unknown',
            other_vpn=live and self.other_vpn,
            partly=live and self.partly and self._service.options()['device'],
            sealed=bool(connection.session is not None and connection.settings.get('sealed')),
            goes_on=connection.goes_on)

    @staticmethod
    def _asks(settings):
        """Whether a question through the port goes through the server. By a list of sites it would go directly."""
        return settings['mode'] != 'blocked' and not settings.get('without_server')

    def came_back(self, partly):
        """After a restart. A person who had the whole computer on hears that only the browser is protected."""
        self.partly = partly and self._service.connection.session is not None
        if self.partly:
            self._service.event('only_browser')
            language = getattr(self._service, 'language', None)
            self._service.loop.submit(blocking(_notice, 'noticePartly', language and language()))

    def forget(self):
        self._seen, self.calls, self._rounds = None, None, []
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def tick(self):
        """Once a second."""
        connection = self._service.connection
        state = connection.session.state() if connection.session is not None else None
        if state is None or state['state'] != 'on' or connection.settings.get('without_server') or not state['current']:
            if state is None or state['state'] in ('off', 'no_node'):
                self.forget()
            return
        now, seen = time.monotonic(), (state['current']['id'], self._service.network())
        if seen != self._seen:
            if self._seen is not None and seen[1] != self._seen[1]:     # The server may stand in this very network.
                self._service.auto.unmeasured()
            self.forget()
            self._seen, self._since = seen, now
            self.calls = self._known(seen)
            self._rounds = [] if self.calls is not None or not self._asks(connection.settings) else [
                now + pause for pause in ROUNDS]
            self._tries = [now + pause for pause in (0, 5, 20)]
        if connection.settings['device']:
            self.partly = False
        if connection.starting or connection.door or self._task is not None and not self._task.done():
            return
        ident = seen[0]
        if now - self._looked > _OTHER and not connection.captured():
            self._looked = now
            self._task = asyncio.ensure_future(self._look_around())
        elif self._tries and now >= self._tries[0] and not self._service.auto.active:
            del self._tries[0]
            if self._service.auto.hidden(ident) is None:
                self._task = asyncio.ensure_future(self._address(ident))
        elif self._rounds and now >= self._rounds[0]:
            self._task = asyncio.ensure_future(self._datagrams(seen))

    async def _look_around(self):
        with suppress(Exception):               # A question about the comfort of the person must break nothing.
            self.other_vpn = await blocking(_other_vpn)

    async def _address(self, ident):
        """The ladder measures its own servers. A connection by hand is measured here."""
        connection, auto = self._service.connection, self._service.auto
        if await auto._measure() is False and connection.settings['hide_address'] and auto._exit[0] == ident:
            self._service.event('address_visible')
            await connection.without(ident, connection.settings, auto._running_nodes())
            connection.code = 'address_visible'

    async def _datagrams(self, seen):
        from .profile import carries_udp
        connection = self._service.connection
        with suppress(UnblockError):            # A server that cannot carry them needs no question.
            if not connection.settings['chain'] and not carries_udp(self._service.find(seen[0])):
                return self._told(seen, False)
        found = await blocking(datagrams, connection.session.port) if connection.session is not None else None
        if self._seen != seen:
            return
        del self._rounds[:1]
        if found or found is False and not self._rounds and connection.steady():
            self._told(seen, found)

    def _known(self, seen):
        found, end = self._passes.get(seen, (None, 0.0))
        return found if time.monotonic() < end else None

    def _told(self, seen, found):
        if self._seen == seen:
            self.calls, self._rounds = found, []
        self._passes[seen] = found, time.monotonic() + _KNOWN
        while len(self._passes) > 200:
            del self._passes[next(iter(self._passes))]

    async def clock(self):
        """Whether the clock of this computer may be why nothing answers. Asked only after everything has failed."""
        strict = any(node.kind == 'vmess' or str(node.options.get('cipher', '')).startswith('2022-')
                     for node in self._service.usable(False, country=''))
        try:
            return await clock_wrong(SKEW if strict else 3600)
        except (OSError, ValueError):
            return False

    async def talking(self):
        """Whether datagrams flow in both directions now: somebody plays or talks, and a new server would cut it."""
        session = self._service.connection.session
        flows = getattr(session, 'datagrams', None)
        if flows is None:
            return False
        try:
            before = await blocking(flows)
            await asyncio.sleep(3)
            after = await blocking(flows)
        except (UnblockError, OSError):
            return False
        return any(up - before[ident][0] > 2000 and down - before[ident][1] > 2000
                   for ident, (up, down) in after.items() if ident in before)


@job('calls.server', key='calls')
async def calls_server(service, job):
    """Another working server that lets games and calls through. Without one the present server stays."""
    from .profile import carries_udp
    connection, truth = service.connection, service.truth
    if connection.session is None or connection.settings['chain'] or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    state, network, nodes = connection.session.state(), service.network(), []
    first = state['current'] and state['current']['id']
    for row in sorted((row for row in state['nodes'] if row['code'] is None and row['id'] != first),
                      key=lambda row: row['delay'] or 9999):
        with suppress(UnblockError):
            node = service.find(row['id'])
            if carries_udp(node) and truth._known((row['id'], network)) is not False:
                nodes.append(row['id'])
    session, pinned, last = connection.session, service.private.get('selected'), [None]

    async def use(ident):
        # The person may end the connection meanwhile or choose a server himself, and that is the last word.
        if connection.session is not session or connection.stopping or last[0] and service.private.get('selected') != last[0]:
            raise asyncio.CancelledError
        await blocking(connection.select, ident)    # It waits for the loop, so it must not run on it.
        last[0] = ident
        while connection.starting or connection._turn.locked():
            await asyncio.sleep(.05)

    async def back():
        if last[0] is None:
            return
        with suppress(UnblockError, asyncio.CancelledError):
            await use(pinned or first)
            if pinned is None:
                await use(None)
        if connection.session is not session and last[0] and service.private.get('selected') == last[0]:
            service.private.set(selected=pinned)    # Our last try is no choice of the person for the next connection.
    try:
        for index, ident in enumerate(nodes[:8]):
            job.progress(index, len(nodes[:8]))
            with suppress(UnblockError):
                await use(ident)
                found = await blocking(datagrams, session.port)
                if found is not None:
                    truth._told((ident, network), found)
                if found:
                    return dict(id=ident)
    except asyncio.CancelledError:
        from .service_steps import _surely
        await _surely(back())
        raise
    await back()
    raise UnblockError('no_calls_server')


@action('clock.open')
def clock_open(service):
    """Show where this computer sets its date and time."""
    open_clock()
