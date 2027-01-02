"""What the page may say about the connection, because somebody has measured it.

`Truth` looks at each new server once: whether sites see another address than that of the person, and whether
datagrams come back, which games and calls need. It also knows what nobody would notice otherwise: another VPN on this
computer, a clock that is wrong, and that after a restart only the browser is protected.

"Always hide my address" is a promise for every moment, so it closes the way past the connection as well: from the
press until the first server answers, and after the last one has died. `service_promise` has the rule for that.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from email.utils import parsedate_to_datetime
import ipaddress
import os
import socket
import ssl
import struct
import sys
import time

from ..ways import stun
from ..nodes.model import UnblockError
from . import loss as service_loss
from .jobs import action, blocking, job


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


# -- always hide my address --------------------------------------------------

def ask_first(service, agree):
    """For a check that goes past the server. While the address is to stay hidden it needs a yes for this one time."""
    if agree is not True and (service.promise.closed_wish() or service.guard.holds):
        raise UnblockError('shows_address')


# -- datagrams ----------------------------------------------------------------

def _exactly(stream, size):
    data = b''
    while len(data) < size:
        if not (piece := stream.recv(size - len(data))):
            raise OSError('closed')
        data += piece
    return data


def _relay(stream, login=None):
    """Ask the local port for a relay of datagrams by RFC 1928 and return its address."""
    if login is None:
        stream.sendall(b'\5\1\0')
        if _exactly(stream, 2) != b'\5\0':
            raise OSError('login')
    else:
        user, password = login
        raw_user, raw_pass = str(user).encode('utf-8'), str(password).encode('utf-8')
        if len(raw_user) > 255 or len(raw_pass) > 255:
            raise OSError('login')
        stream.sendall(b'\5\1\2')
        if _exactly(stream, 2) != b'\5\2':
            raise OSError('login')
        stream.sendall(b'\1' + bytes([len(raw_user)]) + raw_user + bytes([len(raw_pass)]) + raw_pass)
        if _exactly(stream, 2)[1] != 0:
            raise OSError('login')
    stream.sendall(b'\5\3\0\1' + bytes(6))
    _, code, _, kind = _exactly(stream, 4)
    if code or kind not in (1, 4):
        raise OSError('refused')
    host = _exactly(stream, 4 if kind == 1 else 16)
    port, = struct.unpack('!H', _exactly(stream, 2))
    address = socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, host)
    return ('127.0.0.1' if address in ('0.0.0.0', '::') else address), port


def _udp_frame(host, port, payload):
    """Wrap `payload` in a SOCKS5 UDP header (ATYP=1 IPv4, ATYP=4 IPv6, or ATYP=3 domain)."""
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        name = str(host).encode('ascii')
        if len(name) > 255:
            raise ValueError('domain_too_long') from None
        return b'\0\0\0\3' + bytes([len(name)]) + name + struct.pack('!H', port) + payload
    atyp = b'\1' if addr.version == 4 else b'\4'
    return b'\0\0\0' + atyp + addr.packed + struct.pack('!H', port) + payload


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
    from proxy_workbench.base import tls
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
    from ..connection import elevated
    return bool(elevated.other_vpn())


def _notice(kind, language=None):
    """A message of the system, because nobody looks at the page right after the computer has started."""
    from proxy_workbench.base import i18n
    from proxy_workbench.gateway.rotation import native_alerts
    from proxy_workbench.desktop.tray_texts import words
    if program := native_alerts.executable():
        native_alerts.show(program, native_alerts.APP_NAME, words(language or i18n.LANG)(kind))


# -- what the page shows ------------------------------------------------------------

class Truth:
    """The measured facts about the server in use."""

    def __init__(self, service):
        self._service = service
        self.calls, self.calls_loss, self.other_vpn, self.partly = None, None, False, False
        self._seen, self._since, self._task, self._rounds, self._tries = None, 0.0, None, [], [0.0]
        self._passes, self._loss, self._trials, self._looked, self._quiet_since = {}, {}, {}, 0.0, None
        self._purpose_ranks, self._purpose_note, self._purpose_matched = {}, None, None
        self._purpose_for, self._purpose_at, self._purpose_session = None, None, None
        self._faster_busy = False

    def set_purpose_note(self, purpose_name, *, matched=None, note=None, ranks=None):
        self._purpose_for = purpose_name
        self._purpose_matched = matched
        self._purpose_note = note
        self._purpose_at = int(time.time())
        session = getattr(getattr(self._service, 'connection', None), 'session', None)
        if session is not None:
            self._purpose_session = session
        if ranks is not None:
            self._purpose_ranks = dict(ranks)
            if session is not None and hasattr(session, '_purpose_ranks'):
                session._purpose_ranks = dict(ranks)

    def clear_purpose_note(self, purpose_name=None):
        self._purpose_for = purpose_name
        self._purpose_matched = None
        self._purpose_note = None
        self._purpose_at = None
        self._purpose_ranks = {}
        session = getattr(getattr(self._service, 'connection', None), 'session', None)
        if session is not None and hasattr(session, '_purpose_ranks'):
            session._purpose_ranks = {}

    def record_trial(self, seen, result):
        if type(result) is not dict:
            return
        self._trials[seen] = dict(result)
        while len(self._trials) > 50:
            del self._trials[next(iter(self._trials))]

    def _trial_view(self):
        if self._seen is None:
            return None
        found = self._trials.get(self._seen)
        return dict(found) if found is not None else None

    def _faster_view(self):
        from . import purpose as service_purpose
        connection = getattr(self._service, 'connection', None)
        session = getattr(connection, 'session', None) if connection is not None else None
        if session is None or not hasattr(session, 'faster_offer'):
            return None
        settings = getattr(connection, 'settings', {}) or {}
        if settings.get('chain') or settings.get('pairs') or settings.get('without_server') or settings.get('game_mode'):
            return None
        if service_purpose._shield_active(self._service):
            return None
        private = getattr(self._service, 'private', None)
        if private is not None and private.get('selected'):
            return None
        if settings.get('strategy') == 'manual':
            return None
        offer = session.faster_offer()
        return dict(offer) if offer is not None else None

    def _purpose_view(self):
        private = getattr(self._service, 'private', None)
        purpose_name = private.get('purpose', 'everything') if private is not None else 'everything'
        if purpose_name not in ('everything', 'video', 'calls', 'games', 'ai'):
            purpose_name = 'everything'
        faster_auto = bool(private.get('faster_auto', False)) if private is not None else False
        connection = getattr(self._service, 'connection', None)
        session = getattr(connection, 'session', None) if connection is not None else None
        state = session.state() if (session is not None and callable(getattr(session, 'state', None))) else {}
        metered = state.get('metered') is True
        same = self._purpose_for == purpose_name
        return dict(
            purpose=purpose_name,
            matched=self._purpose_matched if same else None,
            note=self._purpose_note if same else None,
            metered_skipped=bool(same and self._purpose_note == 'metered_skipped' or (purpose_name == 'video' and metered)),
            faster_auto=faster_auto,
            measured_at=self._purpose_at if same else None,
        )

    def view(self):
        connection = self._service.connection
        live = self._seen is not None
        hidden = live and self._service.auto.hidden(self._seen[0]) is not None
        age = time.monotonic() - self._since
        asks = live and self._asks(connection.settings)
        return dict(
            calls={True: 'pass', False: 'blocked'}.get(self.calls, 'unknown' if not self._rounds else None)
            if asks else None,
            calls_loss=self._loss_view() if asks else None,
            test_call=self._trial_view() if asks else None,
            purpose=self._purpose_view(),
            faster=self._faster_view(),
            address=None if not live or hidden else 'checking' if age < PATIENCE else 'unknown',
            other_vpn=live and self.other_vpn,
            partly=live and self.partly and self._service.options()['device'],
            sealed=connection.session is not None and self._service.promise.hidden(),
            goes_on=connection.goes_on)

    @staticmethod
    def _asks(settings):
        """Whether a question through the port goes through the server. By a list of sites it would go directly."""
        return settings['mode'] != 'blocked' and not settings.get('without_server')

    def came_back(self, partly, notice=True):
        """After a restart. A person who had the whole computer on hears that only the browser is protected."""
        self.partly = partly and self._service.connection.session is not None
        if self.partly:
            self._service.event('only_browser')
            if not notice:                      # Somebody else says it in his own words.
                return
            language = getattr(self._service, 'language', None)
            self._service.loop.submit(blocking(_notice, 'noticePartly', language and language()))

    def forget(self):
        self._seen, self.calls, self.calls_loss, self._rounds = None, None, None, []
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
            self.calls_loss = self._known_loss(seen) if self.calls is True else None
            self._rounds = [] if self.calls is not None or not self._asks(connection.settings) else [
                now + pause for pause in ROUNDS]
            self._tries = [now + pause for pause in (0, 5, 20)]
        if connection.settings['device']:
            self.partly = False
        if connection.starting or connection.door or self._task is not None and not self._task.done():
            return
        from . import purpose as service_purpose
        session = connection.session
        current_purpose = service_purpose.current(self._service)
        if session is not None:
            if (self._purpose_ranks and self._purpose_for == current_purpose
                    and getattr(session, '_purpose_ranks', None) == {}):
                session._purpose_ranks = dict(self._purpose_ranks)
            if (current_purpose in ('video', 'calls', 'games')
                    and self._purpose_session is not session
                    and not self._service.auto.active
                    and self._asks(connection.settings)):
                self._purpose_session = session
                self._task = asyncio.ensure_future(service_purpose.apply_after_connect(self._service, current_purpose))
                return
        private = getattr(self._service, 'private', None)
        if private is not None and private.get('faster_auto', False) is True and not self._faster_busy:
            offer = self._faster_view()
            if offer is not None:
                self._task = asyncio.ensure_future(self._auto_switch_faster(offer))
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

    async def _auto_switch_faster(self, offer):
        """Opt-in automatic switch when the person explicitly enabled faster_auto."""
        from . import purpose as service_purpose
        self._faster_busy = True
        try:
            settings = getattr(getattr(self._service, 'connection', None), 'settings', None) or {}
            if settings.get('game_mode') or await self.talking():
                return
            await service_purpose.switch_to_faster(self._service, offer)
        except Exception:
            pass
        finally:
            self._faster_busy = False

    async def _look_around(self):
        with suppress(Exception):               # A question about the comfort of the person must break nothing.
            self.other_vpn = await blocking(_other_vpn)

    async def _address(self, ident):
        """The ladder measures its own servers. A connection by hand is measured here."""
        connection, auto = self._service.connection, self._service.auto
        if await auto._measure() is False and self._service.promise.hidden() and auto._exit[0] == ident:
            self._service.event('address_visible')
            await connection.without(ident)
            connection.code = 'address_visible'

    async def _datagrams(self, seen):
        from ..nodes.profile import carries_udp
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
            if not found:
                self.calls_loss = None
        self._passes[seen] = found, time.monotonic() + _KNOWN
        while len(self._passes) > 200:
            del self._passes[next(iter(self._passes))]

    def _known_loss(self, seen):
        found, end = self._loss.get(seen, (None, 0.0))
        return found if time.monotonic() < end else None

    def record_loss(self, seen, stats):
        if type(stats) is not dict or not stats.get('ok'):
            return
        if self._seen == seen:
            self.calls_loss = stats
        self._loss[seen] = stats, time.monotonic() + _KNOWN
        while len(self._loss) > 200:
            del self._loss[next(iter(self._loss))]

    def _loss_view(self):
        if type(self.calls_loss) is not dict or not self.calls_loss.get('ok'):
            return None
        return dict(
            loss_pct=self.calls_loss.get('loss_pct'),
            delay_ms=self.calls_loss.get('delay_ms'),
            spread_ms=self.calls_loss.get('spread_ms'),
            level=self.calls_loss.get('level'),
            sent=self.calls_loss.get('sent'),
            got=self.calls_loss.get('got'),
        )

    async def clock(self):
        """Whether the clock of this computer may be why nothing answers. Asked only after everything has failed."""
        strict = any(node.kind == 'vmess' or str(node.options.get('cipher', '')).startswith('2022-')
                     for node in self._service.usable(False, country=''))
        try:
            return await clock_wrong(SKEW if strict else 3600)
        except Exception:       # It only explains another error. Without that one a start would never end.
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


@job('calls.server', key='calls', quickest=(bool, False))
async def calls_server(service, job, quickest):
    """Another working server that lets games and calls through. Without one the present server stays.

    `quickest` asks all candidates, the present one too, and takes the one whose datagrams are back soonest. Each has to
    carry the traffic for a moment, so nothing is asked while somebody plays or talks.
    """
    from ..nodes.profile import carries_udp
    connection, truth = service.connection, service.truth
    if connection.session is None or connection.settings['chain'] or connection.settings.get('without_server'):
        raise UnblockError('not_running')
    if connection.settings.get('pairs') or service.options()['shield'] != 'one':
        raise UnblockError('shield_on')
    state, network, nodes = connection.session.state(), service.network(), []
    first = state['current'] and state['current']['id']
    if quickest and await truth.talking():
        raise UnblockError('busy')
    for row in sorted((row for row in state['nodes'] if row['code'] is None and (quickest or row['id'] != first)),
                      key=lambda row: row['delay'] or 9999):
        with suppress(UnblockError):
            node = service.find(row['id'])
            if carries_udp(node) and truth._known((row['id'], network)) is not False:
                nodes.append(row['id'])
    session, pinned, last = connection.session, service.private.get('selected'), [None]
    delays = {row['id']: row['delay'] for row in state['nodes']}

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
    best_fallback = None
    try:
        for index, ident in enumerate(nodes[:8]):
            job.progress(index, len(nodes[:8]))
            with suppress(UnblockError):
                await use(ident)
                found = await blocking(datagrams, session.port)
                if found is not None:
                    truth._told((ident, network), found)
                if found:
                    stats = None
                    with suppress(Exception):
                        stats = await blocking(service_loss.probe_loss, session.port, probes=10, window=1.2)
                    good = stats is None or type(stats) is dict and stats.get('ok') and stats.get('loss_pct', 100) <= service_loss.GOOD_MAX
                    if good and not quickest:
                        if stats is not None:
                            truth.record_loss((ident, network), stats)
                        return dict(id=ident)
                    if stats is None or type(stats) is dict and stats.get('ok'):
                        truth.record_loss((ident, network), stats)
                        candidate = (service_loss.score(stats.get('delay_ms'), stats.get('loss_pct')) if stats else
                                     service_loss.score(delays[ident], 0), ident, stats)
                        if best_fallback is None or candidate[0] < best_fallback[0]:
                            best_fallback = candidate
    except asyncio.CancelledError:
        from .steps import _surely
        await _surely(back())
        raise
    if best_fallback is not None:
        _, best_id, best_stats = best_fallback
        with suppress(UnblockError):
            await use(best_id)
            truth.record_loss((best_id, network), best_stats)
            return dict(id=best_id)
    await back()
    raise UnblockError('no_calls_server')


@action('clock.open')
def clock_open(service):
    """Show where this computer sets its date and time."""
    open_clock()


def _foreign_proxy(manager):
    """Only live settings count. A saved port number alone proves no ownership."""
    from proxy_workbench.network import system_proxy_runtime
    if sys.platform == 'win32':
        from proxy_workbench.network import system_proxy_windows as windows
        if manager is None or isinstance(manager.switch.operations, windows.Operations):
            # WinINet can use proxies which the reversible switch cannot represent, including SOCKS.
            flags, server = windows._Native().lan()
            if type(flags) is not int or not 1 <= flags <= 15:
                return None
            if flags & (windows._TYPE_SCRIPT | windows._TYPE_DETECT):
                return True
            if not flags & windows._TYPE_PROXY:
                return False
            if manager is not None:
                status = manager.status()
                if status.get('state') == 'active' and status.get('port'):
                    return server != windows.Windows.target(status['port'])['ProxyServer']
            return True
    if manager is None and sys.platform == 'linux':
        # The reversible GNOME switch refuses third-party proxies. Only the effective mode is needed.
        from proxy_workbench.network import system_proxy_gnome as desktop
        desktop._desktop_scope()
        env, _ = desktop.CommandOperations._environment()
        mode = desktop._command('get', 'mode', env=env)
        return {"'none'": False, "'manual'": True, "'auto'": True}.get(mode)
    if manager is None and sys.platform == 'darwin':
        # The reversible switch rejects PACs and leaves SOCKS alone. Only read their enable flags here.
        from proxy_workbench.network import system_proxy_macos
        with system_proxy_macos._session() as native:
            fields = native._items(native._own(native.api.SCDynamicStoreCopyProxies(None)))
            flags = ('HTTPEnable', 'HTTPSEnable', 'SOCKSEnable', 'ProxyAutoConfigEnable', 'ProxyAutoDiscoveryEnable')
            values = [native._scalar(fields[key]) for key in flags if key in fields]
            if any(type(value) not in (int, bool) or value not in (0, 1) for value in values):
                return None
            return any(values)
    if manager is not None:
        adapter, operations = manager.switch.adapter, manager.switch.operations
    else:
        adapter, operations = system_proxy_runtime.native()
    if operations is None:
        return None
    snapshot = operations.read()
    fields = snapshot.fields
    if snapshot.pac or snapshot.auto_detect or fields.get('mode') == 'auto':
        return True
    if adapter.name == 'windows':
        enabled = fields.get('ProxyEnable', 0)
        if type(enabled) is not int or enabled not in (0, 1):
            return None
    else:
        adapter.validate(fields)
    if not (fields.get('HTTPEnable') or fields.get('HTTPSEnable') or fields.get('ProxyEnable')
            or fields.get('mode') == 'manual'):
        return False
    if manager is not None:
        status = manager.status()
        if status.get('state') == 'active' and status.get('port') and fields == adapter.target(status['port']):
            return False
    return True


@job('network.conflicts', wait=True)
async def conflicts(service, job):
    """Read the selected routes and proxy before a connection, only on request."""
    from ..connection import elevated

    def idle():
        connection = service.connection
        if connection.session is not None or connection.starting or connection.stopping or service.auto.running:
            raise UnblockError('already_running')

    def read():
        name, proxy = '', None
        with suppress(OSError, ValueError, IndexError):
            name = elevated.tunnel_name()
        with suppress(Exception):               # Some desktops have no adapter, or will not disclose their settings.
            manager = service.manager
            gateway = getattr(service.application, 'system_proxy', None)
            if manager is None and gateway is not None and gateway.status()['state'] == 'active':
                manager = gateway
            proxy = _foreign_proxy(manager)
        return name, proxy

    idle()
    generation = service.connection.generation
    name, proxy = await blocking(read)
    idle()
    if generation != service.connection.generation:
        raise UnblockError('busy')
    code = 'other_vpn' if name else 'other_proxy' if proxy else 'unknown' if name == '' or proxy is None else None
    return dict(code=code, name=name if name and name != 'VPN' else None, proxy=proxy,
                next={'other_vpn': 'vpn_settings', 'other_proxy': 'proxy_settings', 'unknown': 'retry'}.get(code))


# Register purpose selection, trial call and faster-server actions without touching actions.py.
from . import purpose as _service_purpose  # noqa: E402,F401
from . import test_call as _service_test_call  # noqa: E402,F401
