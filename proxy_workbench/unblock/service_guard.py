"""Protection from bad servers: what a stranger who owns a server could do, and what is measured against it.

Four things are looked at while a connection runs, and each keeps the time of its last answer:

* `address`: whether sites see another address, measured by the search or here.
* `sites`: whether the server leaves certificates alone. Two well-known sites, chosen by chance, are asked every few
  minutes. A server that forges both is left at once and never taken again, unless this computer or its network is to
  blame. Not caught: a server that forges only one chosen site. There the warning of the browser remains.
* `server`: whether somebody on the way to the server could pretend to be it. That follows from the working node.
* `plain`: whether traffic without encryption really ends on this computer, see `plain_gate`. Asked with a name that
  nobody has.

A person with a server of his own is asked before strangers replace it. Until he answers, the connection stays closed.

Points of contact: `Connection` takes `options`, `ready`, `may`, `helps` and `closed` of this object, `Auto` takes `may`,
`helps`, `note` and `proved`, `Service` takes `bad`, `completed`, `tick`, `over`, `view` and `close`.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
import hashlib
import secrets
import time

from .model import UnblockError
from .plain_gate import Gate
from .profile import proven
from .service_jobs import action, blocking


#: Large sites of different owners that have had their own valid certificates for many years.
KNOWN = ('www.wikipedia.org', 'www.mozilla.org', 'www.microsoft.com', 'www.apple.com', 'github.com', 'www.debian.org',
         'www.python.org', 'letsencrypt.org', 'archive.org', 'www.eff.org', 'www.cloudflare.com', 'www.gnu.org')
#: An expired certificate is not here: a wrong clock on this computer looks the same.
FORGED = frozenset({'untrusted', 'mismatch'})
#: Seconds between two looks, after a new server, after an unclear one, and for one site.
PERIOD, FIRST, AGAIN, PATIENCE = 420.0, 2.0, 60.0, 8.0
#: Asked without the connection. The search asks it as well, so nobody new learns anything.
WITNESS = '1.1.1.1'
MOST = 500
#: Transports behind which one address may belong to very many servers.
_SHARED = frozenset({'ws', 'grpc', 'xhttp', 'httpupgrade', 'h2', 'http'})


def _place(node):
    """A private mark of the address of a server, or None where many servers share one."""
    if node.transport in _SHARED:
        return None
    return hashlib.sha256(f'{node.server.lower()}:{node.port}'.encode()).hexdigest()[:16]


class Guard:
    """The protection of one service."""

    known = KNOWN                               # A test brings its own sites.

    def __init__(self, service):
        self._service, self.gate = service, Gate()
        self._bad = (None, frozenset())
        self._reset(None)

    def _reset(self, session):
        """Another connection: what was allowed until the end of the last one is over."""
        self._session, self._ident, self._wish, self._due, self._task = session, None, None, 0.0, None
        self.seen, self.sites, self._strangers = {}, (), (None, False)
        self.allowed = self.waiting = False     # Strangers may replace the own server; the person waits for his own.
        # The own server that is of no use now: (name, time, why). None: it does not answer. 'sites': it does, and a
        # needed site stays closed. 'address': the wish to hide the address is not kept.
        self.silent = None
        self.left = None                        # When a server was left because it forged certificates.
        self.gate.forget()

    # For `profile.Options`

    async def ready(self, settings, stopped=lambda: False):
        """Before a start. Without this port the traffic is refused all the same, only without a word.

        The address of this computer can only be asked before a connection takes the whole computer.
        """
        with suppress(OSError):
            await self.gate.start()
        connection = self._service.connection
        if connection._whole(settings) and not connection.captured():
            asked = asyncio.ensure_future(self._service.auto._ask_direct())
            asked.add_done_callback(lambda task: task.cancelled() or task.exception())
            end = time.monotonic() + (12.0 if settings['hide_address'] else 1.5)
            while not asked.done() and time.monotonic() < end and not stopped():
                await asyncio.wait({asked}, timeout=.1)

    def options(self):
        return dict(plain_port=self.gate.port, plain_sites=self.sites)

    @staticmethod
    def completed(chosen):
        """The whole computer without "stay offline" can be led around the connection by a strange Wi-Fi.

        So the one brings the other, unless the person has chosen. Nothing is saved: with the whole computer it ends.
        """
        return dict(kill_switch=True) if chosen.get('device') is True and 'kill_switch' not in chosen else {}

    # Servers that have forged certificates

    def _known_bad(self):
        found = self._service.private.get('forged', {})
        if self._bad[0] != found:
            self._bad = dict(found), frozenset(found) | {row for row in found.values() if type(row) is str}
        return self._bad[1]

    def bad(self, node):
        known = self._known_bad()
        return bool(known) and node.source != 'personal' and (node.key[:16] in known or _place(node) in known)

    async def _condemn(self, node):
        """Never again, also when a list brings it back or the person restores what he has removed."""
        rows = {**self._service.private.get('forged', {}), node.key[:16]: _place(node) or ''}
        with suppress(UnblockError):
            await blocking(self._service.private.set, forged=dict(list(rows.items())[-MOST:]))
        with suppress(UnblockError):            # One of the reserve is in no list.
            await blocking(self._service.store.remove, node.key[:16])

    # What was measured

    def note(self, name, ok, ident=None):
        """`ident` is the server it was measured for. An answer about another one says nothing about this one."""
        if ident is None or ident == self._ident or self._ident is None:
            self.seen[name] = dict(ok=ok, at=int(time.time()), id=ident or self._ident)

    def tick(self):
        """Once a second."""
        connection, now = self._service.connection, time.monotonic()
        session = connection.session
        if self._session is None:
            self._session = session             # What the start has measured already stays.
        elif session is not self._session:
            self.over()
        if session is None:
            if self.gate.port and not connection.starting and not connection._turn.locked():
                asyncio.ensure_future(self.gate.close())
            return
        state = session.state()
        current = state['current'] if state['state'] == 'on' else None
        if current is not None:
            own = current['source'] == 'personal'
            # "Always hide" would be no such thing if the browser went on by itself when the server dies.
            session.held = connection.settings['hide_address'] or own and self._asks(connection)
            if own and self.silent and self.silent[2] != 'sites':
                self._back()
            if own and connection.alone(self.may()):
                return
        else:
            self._ident = None                  # Also the same server is looked at again when it is back.
            if self.silent and self.silent[2] == 'sites' and state['state'] == 'no_node':
                self.silent = *self.silent[:2], None
        if not connection.steady() or current is None:
            return
        wish = tuple(connection.settings[name] for name in ('mode', 'hide_address', 'device'))
        if (current['id'], wish) != (self._ident, self._wish):      # The same server can be asked for more than before.
            self._stop()
            self._ident, self._wish = current['id'], wish
            self._due = now + (0 if connection.settings['hide_address'] else FIRST)
            self.seen = {name: row for name, row in self.seen.items() if row['id'] == self._ident}
        if now >= self._due and (self._task is None or self._task.done()):
            self._due = now + PERIOD
            self._task = asyncio.ensure_future(self._look(self._ident))

    def over(self):
        """The connection has ended, and with it everything that was allowed until then."""
        self._stop()
        self._reset(None)

    def _stop(self):
        if self._task is not None:
            self._task.cancel()

    async def _look(self, ident):
        connection = self._service.connection
        with suppress(UnblockError, OSError):
            node = self._service.find(ident)
            self.note('server', proven(node), ident)
            if self._guards():
                self.note('plain', await self._stops(connection.session), ident)
            await self._address(ident)
            if self._ident == ident:
                await self.certificates(node)

    def _guards(self):
        """Whether the running configuration sends traffic without encryption to our port."""
        options = getattr(self._service.connection.session, '_options', None)
        nodes = getattr(self._service.connection.session, '_live', ())
        return getattr(options, 'plain_port', None) is not None and any(node.source == 'public' for node in nodes)

    async def _stops(self, session):
        """Send a page request without encryption into the connection, like any program, and see where it ends."""
        name, login = f'{secrets.token_hex(8)}.invalid', session.credentials()

        async def ask():
            reader, writer = await asyncio.open_connection('127.0.0.1', session.port)
            try:
                extra = '' if login is None else (
                    f'Proxy-Authorization: Basic {base64.b64encode(":".join(login).encode()).decode()}\r\n')
                writer.write(f'CONNECT {name}:80 HTTP/1.1\r\nHost: {name}:80\r\n{extra}\r\n'.encode())
                await writer.drain()
                await reader.read(256)
            finally:
                writer.close()
        return await self.gate.expect(name, ask)

    async def _address(self, ident):
        """A start without the search measures the address here. The search does it itself, and more often."""
        auto, connection = self._service.auto, self._service.connection
        settings, known = connection.settings, auto.hidden(ident)
        if auto.active or 'address' in self.seen and (known or known is False and not settings['hide_address']):
            return
        hides = await self.proved(auto._measure)
        while connection.session is not None and (connection.starting or connection._turn.locked()):
            await asyncio.sleep(.05)            # The system proxy is being set, for example. That is no reason to let go.
        session, settings = connection.session, connection.settings
        if session is None or hides or not settings['hide_address']:
            return
        if auto._exit[0] != ident or (session.state()['current'] or {}).get('id') != ident:
            self._due = 0.0                     # The answer was about something else. `tick` asks again.
            return
        code = 'address_unknown' if hides is None else 'address_visible'
        # Two servers in a row have only this way out, so nothing is left of them.
        nodes = [] if settings['chain'] else auto._running_nodes()
        self._service.event(code)
        self._ident = None                      # Another press can bring it back at once, and then it is asked again.
        await connection.without(ident, {**settings, 'chain': []}, nodes)
        if not any(node.key[:16] != ident for node in nodes):
            connection.code = code              # Nothing is left, and the page has to say why.

    @staticmethod
    async def proved(measure):
        """One lost answer is no proof. The second one counts."""
        found = await measure()
        if found is None:
            await asyncio.sleep(1)
            found = await measure()
        return found

    async def certificates(self, node):
        """Ask two well-known sites through the running connection whether their certificates arrive untouched."""
        service, ident = self._service, node.key[:16]
        connection = service.connection
        network, forged, good = service.sites.network(connection.session.port), [], 0
        for name in secrets.SystemRandom().sample(self.known, min(4, len(self.known))):
            tls = (await network.visit(name, 443, name, fetch=False, timeout=PATIENCE)).tls
            good += tls == 'ok'
            if tls in FORGED:
                forged.append(name)
            if 2 in (good, len(forged)):
                break
        if len(forged) < 2:
            # One forged site: its country may close it this way. Silence is no proof, nor is an expired certificate.
            self.note('sites', None if not good and not forged else not forged, ident)
            if forged or not good:
                self._due = time.monotonic() + AGAIN
            return None
        self.note('sites', False, ident)
        if node.source == 'personal':           # A filter of the owner's own company is possible. He decides.
            return service.event('own_server_forges', node.name)
        others = [item for item in service.auto._running_nodes() if item.key != node.key]
        here = await self._honest(others, forged)
        if here is False or (connection.session is None or (
                connection.session.state()['current'] or {}).get('id') != ident):
            return                              # This computer sees no true certificate anywhere, or the server has changed.
        self.left = int(time.time())
        service.event('server_forged')
        if here:
            await self._condemn(node)
        service.sites.drop([node], 'tls_intercepted')
        settings = connection.settings
        await connection.without(ident, {**settings, 'chain': []}, [] if settings['chain'] else others)
        if service.auto.active and not others:
            service.auto.lost()

    async def _honest(self, others, names):
        """Whether true certificates reach this computer another way: True, False, or None when nobody can tell."""
        service = self._service
        if not service.connection.captured():
            tls = (await service.sites.direct().visit(WITNESS, 443, WITNESS, fetch=False, timeout=PATIENCE)).tls
            if tls == 'ok':
                return True
        found = await blocking(self._through, others[:3], names) if others else set()
        return True if None in found else False if 'tls_intercepted' in found else None

    def _through(self, nodes, names):
        """The same sites through other servers, in a core of its own. Blocks."""
        from . import controller, service_sites
        found = set()
        with suppress(UnblockError, OSError), controller.Cores(self._service.data) as cores:
            scan = service_sites._Scan(cores, list(names), timeout=PATIENCE, want=1, dns=None, cancelled=lambda: False,
                                       on_result=None, on_site=lambda node, site, code: found.add(code),
                                       network=self._service.sites.network)
            scan.run(list(nodes))
        return found

    # The own server and strangers

    def _asks(self, connection):
        """Whether the person has to be asked before strangers replace his server."""
        auto, settings = self._service.auto, connection.settings
        if self.may() or settings['chain'] or settings.get('only') not in (None, 'keys'):
            return False
        if auto.active:
            return bool(auto._consent)
        if self._strangers[0] is not connection._used:      # Asked once for each list, which can be a long one.
            self._strangers = connection._used, len(connection._order(connection.candidates(settings), settings)) > 1
        return self._strangers[1]

    def may(self):
        """Whether the person has already said that strangers may take over."""
        return self.allowed or bool(self._service.private.get('helpers'))

    def helps(self, why=None):
        """Whether strangers may take over now. If not, the question is on the page and the connection stays closed."""
        connection = self._service.connection
        if self.may():
            return True
        if self.silent is None:
            name = next((node.name for node in self._service.auto._running_nodes() if node.source == 'personal'), None)
            self.silent = name, int(time.time()), why
            if why is None:                     # The other reasons have been told already.
                self._service.event('own_silent', name)
        if connection.session is not None:
            connection.session.held = True
        return False

    def answers(self):
        """Whether the own server carries the traffic now, although it is not good enough for a needed site."""
        session = self._service.connection.session
        state = session.state() if session is not None else {}
        return state.get('state') == 'on' and (state['current'] or {}).get('source') == 'personal'

    def settled(self):
        """An own server opens everything again."""
        self.silent, self.waiting = None, False

    def opens(self):
        """Every needed site opens through the present server. The search finds that out by itself."""
        connection = self._service.connection
        if self.silent and self.silent[2] == 'sites' and not connection.settings.get('ladder'):
            self.settled()
            connection.code = connection.reason = None

    def _back(self):
        """The own server answers again."""
        self.settled()
        self._service.auto.hurry()

    def closed(self, session):
        """Whether the page may say that nothing goes past a connection that does not work now."""
        return session.kill_switch or getattr(session, 'held', False)

    # For the page

    def view(self):
        connection, gate = self._service.connection, self.gate
        session = connection.session
        rows = {name: dict(ok=row['ok'], at=row['at']) for name, row in list(self.seen.items())} if session else {}
        return dict(
            seen=rows, guards=session is not None and self._guards(),
            stopped=dict(total=gate.total, pages=[dict(site=site, at=at) for site, at in reversed(gate.pages.items())][:3],
                         kinds={kind: count for kind, (count, _) in gate.kinds.items()}) if session else None,
            opened=list(self.sites), silent=None if self.silent is None or session is None else dict(
                name=self.silent[0], at=self.silent[1], why=self.silent[2], waiting=self.waiting),
            helpers=bool(self._service.private.get('helpers')), forged=len(self._service.private.get('forged', {})),
            left=self.left)

    async def close(self):
        self._stop()
        await self.gate.close()

    # Commands

    async def open(self, site):
        """Let the pages of one site through without encryption until the connection ends."""
        connection, sites = self._service.connection, tuple(dict.fromkeys((*self.sites, site)))
        async with connection._turn:
            if connection.session is None:
                raise UnblockError('not_running')
            await blocking(connection.session.adjust, plain_sites=sites)
            self.sites = sites
            self.gate.pages.pop(site, None)


@action('guard.open', site=str)
def guard_open(service, site):
    """The person has read that the owner of the server can read and change this page."""
    from .service_sites import typed
    site = typed(site).rstrip('.').lower()
    if site not in service.guard.gate.pages:    # Only what was stopped can be opened, so no page can ask for more.
        raise UnblockError('invalid_domain')
    service.loop.run(service.guard.open(site), 30)


@action('guard.answer', connect=bool, always=(bool, False))
def guard_answer(service, connect, always):
    """The own server is silent. Take strangers' servers now, `always` without a question, or wait for the own one."""
    guard = service.guard
    if connect and not service.options()['allow_public']:
        raise UnblockError('public_nodes_need_consent')
    if connect and always:
        service.private.set(helpers=True)
    if guard.silent is None:
        return
    guard.waiting = not connect
    if connect:
        guard.allowed, guard.silent = True, None
        service.auto.hurry()
        if service.connection.code == 'sites_not_open' and not service.connection.settings.get('ladder'):
            service.loop.submit(service.connection.replace())


@action('guard.save', helpers=bool)
def guard_save(service, helpers):
    """Whether strangers' servers may replace a silent own one without a question."""
    service.private.set(helpers=True if helpers else None)


@action('guard.look')
def guard_look(service):
    """Measure again now."""
    if service.connection.session is None:
        raise UnblockError('not_running')
    service.guard._due = 0.0
