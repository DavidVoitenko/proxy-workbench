"""Protection from bad servers: what a stranger who owns a server could do, and what is measured against it.

Four things are looked at while a connection runs, and each keeps the time of its last answer:

* `address`: whether sites see another address, measured by the search or here.
* `sites`: whether the server leaves certificates alone. Two well-known sites, chosen by chance, or one of them and one
  that the person needs, are asked every few minutes. A server that forges both is left at once and never taken again,
  unless this computer or its network is to blame. What arrived forged once is asked first from then on. Not caught: an
  owner who leaves these sites alone and forges others. There the warning of the browser remains.
* `server`: whether somebody on the way to the server could pretend to be it. That follows from the working node.
* `plain`: whether traffic without encryption really ends on this computer, see `plain_gate`. Asked with a name that
  nobody has.

Tor and Psiphon run on this computer, but the last computer of their way belongs to a stranger. So both are treated like
strangers' servers here.

A person with a server of his own is asked before strangers replace it. Until he answers, the connection stays closed.

Points of contact: `Connection` takes `options`, `ready`, `may`, `helps` and `closed` of this object, `Auto` takes `may`,
`helps`, `note` and `proved`, `Service` takes `bad`, `completed`, `tick`, `over`, `view` and `close`.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from functools import partial
import hashlib
import secrets
import time

from proxy_workbench.proxies.checks import ai_services
from ..nodes.model import UnblockError
from ..connection.plain_gate import Gate
from ..nodes.profile import country_names, plan, proven, targets, transport_quality
from .jobs import action, blocking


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
#: Helpers on this computer whose traffic leaves through a computer of somebody unknown.
STRANGERS = ('tor', 'psiphon')
#: Transports behind which one address may belong to very many servers.
_SHARED = frozenset({'ws', 'grpc', 'xhttp', 'httpupgrade', 'h2', 'http'})


def _place(node):
    """A private mark of the address of a server, or None where many servers share one."""
    if node.transport in _SHARED:
        return None
    return hashlib.sha256(f'{node.server.lower()}:{node.port}'.encode()).hexdigest()[:16]


def _covers(names, site):
    """Whether a list of names holds this site or a domain above it."""
    parts = site.split('.')
    return any('.'.join(parts[index:]) in names for index in range(len(parts)))


class Guard:
    """The protection of one service."""

    known = KNOWN                               # A test brings its own sites.

    def __init__(self, service):
        self._service, self.gate = service, Gate()
        self._bad = (None, frozenset())
        self._true = None                       # The network in which this computer has seen a true certificate by itself.
        self._read = (None, None, False)        # Whether strangers can read this configuration: (nodes, options, answer)
        self._reset(None)

    def _reset(self, session):
        """Another connection: what was allowed until the end of the last one is over."""
        self._session, self._ident, self._wish, self._due, self._task = session, None, None, 0.0, None
        self.seen, self.sites, self._strangers = {}, (), (None, False)
        self._lies, self._fresh = {}, False     # Server -> sites that it has forged. The person wants a new look.
        self.allowed = self.waiting = False     # Strangers may replace the own server; the person waits for his own.
        # The own server that is of no use now: (name, time, why). None: it does not answer. 'sites': it does, and a
        # needed site stays closed. 'address': the wish to hide the address is not kept.
        self.silent = None
        self.holds = False                      # The protection keeps the connection closed, see `service_promise.Promise.back`.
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
            asked = asyncio.ensure_future(asyncio.gather(self._service.auto._ask_direct(), self._compare()))
            asked.add_done_callback(lambda task: task.cancelled() or task.exception())
            end = time.monotonic() + (12.0 if settings['hide_address'] else 1.5)
            while not asked.done() and time.monotonic() < end and not stopped():
                await asyncio.wait({asked}, timeout=.1)

    async def _compare(self):
        """Whether a true certificate reaches this computer without any server. True, or None when that is not clear."""
        place, connection = self._service.network(), self._service.connection
        if not self.known or connection.captured():
            return None
        tls = (await self._service.sites.direct().visit(WITNESS, 443, WITNESS, fetch=False, timeout=PATIENCE)).tls
        if tls != 'ok' or connection.captured():        # Began meanwhile, so this may be the way through the server.
            return None
        self._true = place
        return True

    def options(self):
        return dict(plain_port=self.gate.port, plain_sites=self.sites, strangers=self.strangers())

    def strangers(self):
        """Keys of the nodes that stand on this computer and lead out through somebody unknown."""
        return tuple(tool.node.key for name, tool in list(self._service.tools.items())
                     if name in STRANGERS and tool.node is not None)

    def own(self, node):
        """Whether the person himself answers for this server."""
        from .connection import is_warp
        return node.source == 'personal' and node.key not in self.strangers() and not is_warp(node)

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

    def note(self, name, ok, ident=None, sites=(), **extra):
        """`ident` is the server it was measured for. An answer about another one says nothing about this one."""
        if ident is None or ident == self._ident or self._ident is None:
            row = dict(ok=ok, at=int(time.time()), id=ident or self._ident, sites=list(sites))
            if extra.get('quality') is not None:
                row['quality'] = extra['quality']
            self.seen[name] = row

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
            # "Always hide" would be no such thing if the browser went on by itself when the server dies. In the middle of
            # a change the session still names a server that is being left, and what holds then goes on holding.
            if connection.steady():
                self.holds = own and self._asks(connection)
            connection.look()
            if own and self.silent and self.silent[2] != 'sites':
                self._back()
            if own and connection.alone(self.may()):
                return
        else:
            self._ident = None                  # Also the same server is looked at again when it is back.
            if self.silent and self.silent[2] == 'sites' and state['state'] == 'no_node':
                self.silent = *self.silent[:2], None
        if not connection.steady() or current is None or connection.door:
            return                              # Two servers are proved first, and until then nobody else gets in.
        # In another network the same server may stand at home, and then sites see the address of the person.
        hide = connection.settings['hide_address'] or self._service.promise.hidden()
        wish = (self._service.network(), hide, *(connection.settings[name] for name in ('mode', 'device')))
        if (current['id'], wish) != (self._ident, self._wish):      # The same server can be asked for more than before.
            self._stop()
            self._ident, self._wish = current['id'], wish
            self._due = now + (0 if hide else FIRST)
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
        connection, (again, self._fresh) = self._service.connection, (self._fresh, False)
        with suppress(UnblockError, OSError):
            node = self._service.find(ident)
            pair = self._service.shield.current() if connection.settings.get('pairs') else None
            target = pair.first.node if pair is not None else node
            if pair is not None or all(tool.node != node for tool in list(self._service.tools.values())):
                self.note('server', proven(target), ident, quality=transport_quality(target))
            if self._guards():
                self.note('plain', await self._stops(connection.session), ident)
            await self._address(ident, again)
            if self._ident == ident:
                await self.certificates(node)

    def _guards(self):
        """Whether the running configuration sends traffic without encryption to our port."""
        options = getattr(self._service.connection.session, '_options', None)
        nodes = getattr(self._service.connection.session, '_live', ())
        if getattr(options, 'plain_port', None) is None or not nodes:
            return False
        if self._read[0] is not nodes or self._read[1] is not options:
            readable = False
            with suppress(UnblockError):
                readable = plan(nodes, options).readable and not options.allow_plain_http
            self._read = nodes, options, readable
        return self._read[2]

    def _names(self):
        """Which sites the server is asked for now: (those with a certificate that is known to be good, others, a test
        whether a site goes through the server).

        A site that does not go through the server says nothing about it. Where only listed sites do, the list itself
        is asked. Nobody knows whether each of its names has a good certificate, so only a good answer counts there.
        """
        connection = self._service.connection
        settings, pick = connection.settings, secrets.SystemRandom()
        options = connection.options(settings)
        tunnel, direct = targets(options.domains)[0], (*targets(options.direct_domains)[0],
                                                       *country_names(options.direct_countries))

        def through(site):
            if options.mode == 'blocked':
                return _covers(tunnel, site) and not _covers(direct, site)
            return options.mode == 'all' or _covers(tunnel, site) or not _covers(direct, site)
        needed = [site for site in settings['must_open'] or ()
                  if self.known and ai_services.service(site) is None and through(site)]
        known = [site for site in self.known if through(site)]
        sure = [*pick.sample(needed, min(1, len(needed))), *pick.sample(known, min(4, len(known)))]
        listed = [name for name in tunnel if through(name)] if options.mode == 'blocked' and self.known else []
        return sure, pick.sample(listed, min(4, len(listed))), through

    async def _stops(self, session):
        """Send a page request without encryption into the connection, like any program, and see where it ends."""
        name, login, settings = f'{secrets.token_hex(8)}.invalid', session.credentials(), self._service.connection.settings
        options = self._service.connection.options(settings)
        if options.mode == 'blocked':           # Another name would go past the server and prove nothing.
            listed = targets(tuple(options.domains))[0]
            if not listed:
                return None
            name = f'{secrets.token_hex(8)}.{listed[0]}'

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

    async def _address(self, ident, again=False):
        """A start without the search measures the address here. The search does it itself, and more often."""
        auto, connection = self._service.auto, self._service.connection
        known, hide = auto.hidden(ident), connection.settings['hide_address'] or self._service.promise.hidden()
        if auto.active:
            return auto.again() if again else None
        if not again and 'address' in self.seen and (known or known is False and not hide):
            return
        hides = await self.proved(partial(auto._measure, again))
        while connection.session is not None and (connection.starting or connection._turn.locked()):
            await asyncio.sleep(.05)            # The system proxy is being set, for example. That is no reason to let go.
        session, settings = connection.session, connection.settings
        if session is None or hides or not (settings['hide_address'] or self._service.promise.hidden()):
            return
        if auto._exit[0] != ident or (session.state()['current'] or {}).get('id') != ident:
            self._due = 0.0                     # The answer was about something else. `tick` asks again.
            return
        code = 'address_unknown' if hides is None else 'address_visible'
        # Two servers in a row have only this way out, so nothing is left of them.
        nodes = [] if settings['chain'] else auto._running_nodes()
        self._service.event(code)
        self._ident = None                      # Another press can bring it back at once, and then it is asked again.
        await connection.without(ident, settings, nodes)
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

    async def certificates(self, node, doubted=()):
        """Ask sites through the running connection whether their certificates arrive untouched.

        `doubted`: sites that have opened and do not any more, because of their certificate. They are asked first, like
        every site that this server has forged before: other sites prove nothing about them.
        """
        service, ident = self._service, node.key[:16]
        connection = service.connection
        lies = self._lies.setdefault(ident, {})
        sure, others, through = self._names()
        first = (*lies, *doubted)
        network, forged, good = service.sites.network(connection.session.port), [], []
        for name in dict.fromkeys((*first, *sure, *others)):
            if len(forged) > 1 or len(good) > 1 and name not in first:
                break
            if not through(name):
                continue
            tls = (await network.visit(name, 443, name, fetch=False, timeout=PATIENCE)).tls
            if tls == 'ok':
                good.append(name)
                lies.pop(name, None)
            elif tls in FORGED and (name in sure or name in first):
                forged.append(name)
                lies[name] = None
        if len(forged) < 2:
            # One forged site: its country may close it this way. Silence is no proof, nor is an expired certificate.
            self.note('sites', False if lies else True if good else None, ident, lies or good)
            if lies or not good:
                self._due = time.monotonic() + AGAIN
            if not doubted and set(forged) & {*(connection.settings['must_open'] or ())}:
                service.sites.soon(0)           # A needed site. Another server may open it as it is.
            return None
        self.note('sites', False, ident, forged)
        if self.own(node):                      # A filter of the owner's own company is possible. He decides.
            return service.event('own_server_forges', node.name)
        others = [item for item in service.auto._running_nodes() if item.key != node.key]
        here = await self._honest(others, forged)
        if here is False or (connection.session is None or (
                connection.session.state()['current'] or {}).get('id') != ident):
            return                              # This computer sees no true certificate anywhere, or the server has changed.
        self.left = int(time.time())
        service.event('server_forged')
        if here and node.source != 'personal':
            await self._condemn(node)
        service.sites.drop([node], 'tls_intercepted')
        settings, client = connection.settings, self._client(node)
        others = [] if settings['chain'] else others
        self._ident = None                      # Should it come back, it is asked again.
        if not others:                          # We end it, so nothing goes on past it until the person decides.
            self.holds = True
            connection.look()
        await connection.without(ident, settings, others)
        if not others:
            connection.code = 'server_forged'   # Nothing is left, and the page has to say why.
        if client is not None:                  # Another last computer, or the same one would come back at once.
            with suppress(UnblockError):
                await blocking(client.new_identity, True)
                self.seen, _ = {}, self._lies.pop(ident, None)      # They were about the one that is left.
        if others:
            return
        if service.auto.active:
            service.auto.lost()
        elif client is not None and connection.code == 'server_forged':
            connection.renew()

    def _client(self, node):
        """The Tor behind this node, which can leave through another computer, or None."""
        tool = self._service.tools.get('tor')
        if tool is None or tool.node is None or tool.node.key != node.key:
            return None
        return getattr(tool, 'holder', {}).get('client')

    async def _honest(self, others, names):
        """Whether true certificates reach this computer another way: True, False, or None when nobody can tell."""
        captured = self._service.connection.captured()
        if self._true == self._service.network() if captured else await self._compare():
            return True
        found = await blocking(self._through, others[:3], names) if others else set()
        # Inside the connection of the whole computer these answers have passed the very server that is in doubt.
        return True if None in found else False if 'tls_intercepted' in found and not captured else None

    def _through(self, nodes, names):
        """The same sites through other servers, in a core of its own. Blocks."""
        from ..connection import controller
        from . import sites as service_sites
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
        self.holds = True
        connection.look()
        return False

    def answers(self):
        """Whether the own server carries the traffic now, although it is not good enough for a needed site."""
        session = self._service.connection.session
        state = session.state() if session is not None else {}
        return state.get('state') == 'on' and (state['current'] or {}).get('source') == 'personal'

    def parted(self):
        """The person has taken a server away. After the last one there is nobody to wait for, and nothing to ask about.

        Only an act of the person counts. A subscription that comes back empty still ends in the question.
        """
        service = self._service
        if not service.connection.keys():
            service.auto.parted()
            service.connection.parted()
            self.settled()
            self.holds = False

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
        return session.closes

    # For the page

    def _server_quality(self):
        connection = self._service.connection
        view = connection.view()
        if view['phase'] != 'connected' or view['way'] in (None, 'without_server') or not view['current']:
            return None
        return view['current'].get('identity')

    def view(self):
        connection, gate = self._service.connection, self.gate
        session = connection.session
        rows = {name: {key: row[key] for key in ('ok', 'at', 'sites', 'quality') if key in row}
                for name, row in list(self.seen.items())} if session else {}
        return dict(
            seen=rows, server_quality=self._server_quality(), guards=session is not None and self._guards(),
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
    from .sites import typed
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
    service.guard._due, service.guard._fresh = 0.0, True


# Register health package actions without editing shared actions.py.
from . import health as _service_health  # noqa: E402, F401
from . import sign_in as _service_sign_in  # noqa: E402, F401
from . import outside as _service_outside  # noqa: E402, F401
