"""Where a server comes out, found out before anything is sent through it.

"Hide my address" is a promise about every byte. A server that shows the address of the person, one at home for
example, breaks it with the first page, and a look at it after the switch comes too late. So nothing gets into a
connection that hides the address before sites have seen it: through the server itself, in a core of its own or
beside the running connection, see `runtime_guests`. A server without an answer is not taken. Not to know is no proof.

`Connection` asks `proven` at its only two doors, the start of a session and every new list for it. So the way there
does not matter: a press, a better server, the reserve, the way back after a restart of the computer.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, replace
import secrets
import time

from proxy_workbench.network import pace
from ..connection import controller
from . import promise as service_promise
from ..nodes.model import Node, UnblockError
from .promise import CLOSED
from .jobs import blocking


#: How long an answer counts for a server that is not in use, and how long an own address that did not answer.
FRESH, SILENT = 600.0, 60.0
#: Servers that are asked at once, enough of them for one connection, and seconds for one of them.
TOGETHER, ENOUGH, PATIENCE = 12, 12, 8.0
CODES = ('address_visible', 'address_unknown')


def hides(node, seen, own):
    """Whether sites see another address behind this server than that of the person: True, False, or None for not known."""
    from .connection import is_warp
    if seen is None or is_warp(node):           # Cloudflare may tell its own sites who uses WARP, whatever one of them shows.
        return None
    if own is not None and (':' in seen) == (':' in own):
        return seen != own                      # An address of the other kind can belong to the same line.
    return node.source != 'personal' and node.server == seen or None    # Sites see the stranger's server itself.


def refusal(hidden, country=None, *, country_only=False):
    """Why that is not enough for the promise, or None. Not to know is no proof.

    `country_only`: the person has chosen a country and not to be hidden. A measured `country` is enough then.
    """
    if hidden or hidden is None and country_only and country is not None:
        return None
    return 'address_unknown' if hidden is None else 'address_visible'


def judge(node, seen, own, *, country_only=False):
    """The one rule for every look at an exit, before a server is taken and while it is in use."""
    return refusal(hides(node, seen, own), getattr(seen, 'country', None), country_only=country_only)


def closed(node):
    """The placeholder that lets nothing through."""
    return node.key == CLOSED.key


async def look(address, port, login, password):
    """What sites see behind this login. One lost answer is no answer, the second one counts."""
    for _ in range(2):
        with suppress(TimeoutError):
            async with asyncio.timeout(PATIENCE):
                if (seen := await address(f'http://{login}:{password}@{controller.LOOPBACK}:{port}')) is not None:
                    return seen
    return None


async def look_fast(address, port, login, password, timeout):
    """Single-attempt exit probe with a short timeout for the first concurrent round."""
    with suppress(TimeoutError):
        async with asyncio.timeout(timeout):
            return await address(f'http://{login}:{password}@{controller.LOOPBACK}:{port}')
    return None


@dataclass(frozen=True)
class Found:
    node: Node                                  # The last one of the way, where it comes out.
    seen: object = None
    code: str | None = 'address_unknown'

    @property
    def ok(self):
        return self.code is None


class _Look(controller._Scan):
    """Temporary cores as for the ordinary test, with the one question. `via` is the way to the last server."""

    def __init__(self, cores, *, via, address, verdict, **options):
        super().__init__(cores, url=controller.TEST_URL, timeout=PATIENCE, parallel=TOGETHER, **options)
        self.via, self.address, self.verdict = via, address, verdict

    def _proxies(self, users, nodes):
        rows, before = [], []
        for user, node in zip(users, nodes):
            via = None
            for place, link in enumerate(self.via.get(node.key, ())):
                before.append(controller.with_own_dns(link.outbound(f'{user}-{place}', via)))
                via = before[-1]['name']
            rows.append(controller.with_own_dns(node.outbound(user, via)))
        return rows + before                    # The core names a node that it refuses by its place in this list.

    def _links(self, node):
        return *self.via.get(node.key, ()), node

    def _run(self, core, nodes):
        password = secrets.token_urlsafe(24)
        named = self._load(core, nodes, password)
        port = controller._free_port()
        core.listen(port)

        def work(user):
            seen = asyncio.run(look(self.address, port, user, password))
            return Found(named[user], seen, self.verdict(named[user], seen))

        def paced(user):
            first = (*self.via.get(named[user].key, ()), named[user])[0]
            return pace.through_core(lambda: work(user), first.server, lambda found: 'open' if found.seen else 'silent',
                                     self.stopped)
        controller.measure(list(named), paced, parallel=self.parallel, stopped=self.stopped, found=self.found,
                           stop_event=self._stop_event)


class Exits:
    """What is known about the exits of the servers of one service. Kept in memory: it is true here and now only."""

    def __init__(self, service):
        self._service = service
        self._seen = {}                         # (network, way) -> (time, address)
        self._mute = None                       # (network, time) when the own address was not to be had
        self.asked = 0                          # Answers so far. A search sees by it whether there was anybody new.
        self._elsewhere = False                 # Another network, so what was said about the servers in use is old.
        self._epoch, self._proving = 0, None    # Another network can have the same name. The question about servers in use.
        self.untold = 0                         # Servers of a long list that nobody has asked yet.
        self._dead = set()                      # Those of it that are no longer enough. They may come back.

    # What is known

    @staticmethod
    def _name(way):
        return '>'.join(node.key for node in way)

    def here(self):
        """The network of now. An answer to a question that was asked in another one says nothing about this one."""
        return self._service.network(), self._epoch

    def moved(self):
        """The computer was without a network, or slept. What comes now may look the same and be another one."""
        self._epoch += 1
        self._mute, self._elsewhere, self._soon, self._again = None, True, 0.0, 0.0

    def keep(self, way, seen, asked=None):
        """Sites have seen this address behind the way, or nothing."""
        if asked is not None and asked != self.here():
            return
        self.asked += 1
        self._seen[self.here(), self._name(way)] = time.monotonic(), seen
        while len(self._seen) > 2000:
            del self._seen[next(iter(self._seen))]

    def _known(self, way, old=False):
        """(whether there is an answer that still counts, the address)."""
        at, seen = self._seen.get((self.here(), self._name(way)), (None, None))
        if at is None or seen is None:          # A lost answer is worth a new question soon.
            return at is not None and time.monotonic() - at < SILENT, None
        return old or time.monotonic() - at < FRESH, seen

    def lately(self, node):
        """What sites saw behind this server at its proof, while that still counts. None when nobody has looked."""
        return self._known((node,))[1] if self._known((node,))[0] else None

    def lately_fresh(self, node, max_age=30.0):
        """Recent non-None exit address seen behind `node` within `max_age` seconds in this network."""
        at, seen = self._seen.get((self.here(), self._name((node,))), (None, None))
        if at is None or seen is None or time.monotonic() - at > max_age:
            return None
        return seen

    def seen_behind(self, node, options, route=(), pairs=False):
        """For the rule: what sites see behind this server of the session, in this network. One word of `service_promise`."""
        level, tor = options.get('shield', 'one'), self._service.tools.get('tor')
        if closed(node):
            return service_promise.LEVEL        # It lets nothing through.
        if pairs:
            return service_promise.LEVEL if self._service.shield.proven(node) else service_promise.UNKNOWN
        try:
            way = tuple(self._service.find(item[:16]) for item in route) or (node,)
        except UnblockError:
            return service_promise.UNKNOWN
        found = hides(way[-1], self._known(way, True)[1], self._service.auto.known_address())
        if found and (level == 'two' and len(way) > 1 or level == 'tor' and not route and (
                tor is not None and tor.node is not None and tor.node.key == node.key)):
            return service_promise.LEVEL
        return {True: service_promise.OTHER, False: service_promise.OWN}.get(found, service_promise.UNKNOWN)

    def hidden(self, settings, ident):
        """Whether the server in use has shown another address when it was let in, or None when nobody has asked."""
        if settings.get('pairs') or settings.get('without_server'):
            return None
        with suppress(UnblockError):            # One of them may have been deleted meanwhile.
            way = tuple(map(self._service.find, settings['chain'] or [ident]))
            return hides(way[-1], self._known(way, True)[1], self._service.auto.known_address())
        return None

    def forget(self):
        """A press asks anew. What is in use stays proved: its session watches the network, and nobody does without one."""
        session, self._mute = self._service.connection.session, None
        if session is None:
            self._seen, self._service.auto._direct = {}, None
        else:
            used = {node.key for node in self._service.auto._running_nodes()}
            self._seen = {name: row for name, row in self._seen.items() if used.issuperset(name[1].split('>'))}

    async def own(self):
        """The address of the person, asked directly and at most once a minute."""
        place, here = self._service.network(), self.here()
        if self._mute is not None and self._mute[0] == place and time.monotonic() - self._mute[1] < SILENT:
            return None
        found, connection = await self._service.auto.own_address(), self._service.connection
        if found is None and connection.captured():     # Only the core gets past its own card.
            with suppress(UnblockError):
                found = await blocking(self._own_beside, connection.session)
            if found is not None and here == self.here():
                self._service.auto._direct = place, found
        self._mute = (place, time.monotonic()) if found is None else None
        return found

    def needed(self, settings):
        """Whether these settings promise another address. A pair of `service_shield` proves itself: its second server
        must never hear from this computer.
        """
        return bool(settings.get('hide_address') or self._service.promise.hidden()) and not (
            settings.get('without_server') or settings.get('only') in ('double', 'sealed') or settings.get('pairs'))

    def verdict(self, settings, own):
        only = bool(settings.get('country_only')) and not self._service.promise.hidden()
        return lambda node, seen: judge(node, seen, own, country_only=only)

    def beside_the_sites(self, settings):
        """For the test of the sites, which asks through the same login: (address, code) of a server. None: no need."""
        if not self.needed(settings):
            return None
        known = self._service.auto.known_address()

        def ask(node, port, login, password):
            seen = asyncio.run(look(self._address(), port, login, password))
            code = self.verdict(settings, known)(node, seen)
            # Without the own address `proven` decides, which asks for it.
            return seen, code if known is not None or seen is None else None
        return ask

    def beside_the_sites_async(self, settings, *, first=False):
        """Async counterpart to `beside_the_sites` for running exit proof alongside site visits."""
        if not self.needed(settings):
            return None
        from . import fast as service_fast

        known = self._service.auto.known_address()
        use_fast = bool(first and service_fast.SHORT_FIRST_ROUND)
        timeout = service_fast.FIRST_EXIT_TIMEOUT

        async def ask(node, port, login, password):
            address = self._address()
            if use_fast:
                seen = await look_fast(address, port, login, password, timeout)
            else:
                seen = await look(address, port, login, password)
            code = self.verdict(settings, known)(node, seen)
            return seen, code if known is not None or seen is None else None
        return ask

    # The question

    async def proven(self, nodes, settings, options, stopped, *, cached_address=False):
        """Those of the nodes that keep the promise. Raises why there is none.

        A server in use has been asked before it was taken, so its answer counts as long as the network is the same.
        Of a long list only as many are asked as a connection needs; `tick` goes on when they have died.
        """
        nodes = tuple(nodes)
        if not self.needed(settings) or not nodes:
            return nodes
        # A site retry has no consent for a direct probe, even when restoring the previous route.
        own = self._service.auto.known_address() if cached_address else await self.own()
        if cached_address and own is None:
            raise UnblockError('address_unknown')
        verdict, here = self.verdict(settings, own), self._in_use()
        if settings['chain']:
            way = self._chain(nodes, settings['chain'])
            await self._ask([way], options, stopped, verdict, 1)
            if code := verdict(way[-1], self._known(way, True)[1]):
                raise UnblockError(code)
            return nodes
        good, left, codes = [], [], set()
        for node in nodes:
            known, seen = self._known((node,), node.key in here)
            if closed(node) or known and verdict(node, seen) is None:
                good.append(node)
            elif known:
                codes.add(self._refuse(node, verdict(node, seen)))
            else:
                left.append(node)
        for start in range(0, len(left), 2 * TOGETHER):
            need = ENOUGH - sum(node.key not in self._dead for node in good)
            if need <= 0 or stopped():
                break
            part = left[start:start + 2 * TOGETHER]
            await self._ask([(node,) for node in part], options, stopped, verdict, need)
            for node in part:
                known, seen = self._known((node,))
                if known and verdict(node, seen) is None:
                    good.append(node)
                elif known:
                    codes.add(self._refuse(node, verdict(node, seen)))
        if stopped():
            raise UnblockError('cancelled')
        taken = {node.key for node in good}
        self.untold = sum(not self._known((node,), True)[0] and not closed(node) for node in nodes)
        if not taken:
            raise UnblockError(next((code for code in CODES if code in codes), 'address_unknown'))
        return tuple(node for node in nodes if node.key in taken)

    def _in_use(self):
        """Keys of the servers of the running session."""
        session = self._service.connection.session
        return {node.key for node in self._service.auto._running_nodes()} if session is not None else frozenset()

    def _refuse(self, node, code):
        self._service.sites.refuse(node, code)  # The search takes others now.
        return code

    @staticmethod
    def _chain(nodes, chain):
        way = [next((node for node in nodes if item in (node.key, node.key[:16])), None) for item in chain]
        if None in way:
            raise UnblockError('chain_unknown_node')
        return tuple(way)

    async def _ask(self, ways, options, stopped, verdict, want):
        """Fill `_seen` for these ways, or for as many as it takes."""
        connection = self._service.connection
        session, shield = connection.session, self._service.shield
        ways = [way for way in ways if not self._known(way)[0] and shield.unseen([way[0]])]
        if not ways:
            return
        await blocking(shield.met.ask, [way[0] for way in ways])    # It sees from here on who asks. The next ones do not.
        with suppress(UnblockError):            # Without an answer they are not taken. That is reason enough.
            if session is not None and (connection.captured() or getattr(session, 'whole', False)):
                for start in range(0, len(ways), 2 * TOGETHER):
                    await blocking(self._beside, session, ways[start:start + 2 * TOGETHER])
            else:
                await blocking(self._apart, ways, options, stopped, verdict, want)
        if not stopped():
            for way in ways:
                if not self._known(way)[0] and want >= len(ways):
                    self.keep(way, None)

    def _address(self):
        from . import auto as service_auto
        return service_auto.exit_address

    def _apart(self, ways, options, stopped, verdict, want):
        """In a core of its own. The traffic of this computer goes on as it is."""
        from ..nodes import profile
        from ..connection import runtime
        last, here = [way[-1] for way in ways], self.here()
        dns = None
        with suppress(UnblockError):            # The servers are found the way the connection will find them.
            probe_options = replace(options, lan=False) if options.lan else options
            dns = runtime.Session._resolver(profile.build(
                [node for way in ways for node in way], probe_options, mixed_port=1, control_port=2, secret='-'))
        via = {way[-1].key: way[:-1] for way in ways if len(way) > 1}

        def done(row):
            self.keep((*via.get(row.node.key, ()), row.node), getattr(row, 'seen', None), here)
        with controller.Cores(self._service.data) as cores:
            _Look(cores, via=via, address=self._address(), verdict=verdict, want=want, dns=dns, cancelled=stopped,
                  on_result=done).run(last)

    def _own_beside(self, session):
        """The same question by a guest without any server. It leaves the core directly, and nothing else does."""
        return session.beside([()], lambda rows: next(
            (asyncio.run(look(self._address(), *login)) for _, *login in rows), None))

    def _beside(self, session, ways):
        """As guests of the running core, see there why."""
        address, here = self._address(), self.here()

        async def all_of(rows):
            return [*zip([way for way, *_ in rows], await asyncio.gather(*(look(address, *login) for _, *login in rows)))]
        for _ in range(3):                      # None: the connection has changed, and nobody knows whose answer it was.
            if (seen := session.beside(ways, lambda rows: asyncio.run(all_of(rows)))) is not None:
                break
        for way, found in seen or ():
            self.keep(way, found, here)

    # Once a second

    _again = _soon = 0.0

    def proving(self):
        return self._soon == 0 or self._proving is not None and not self._proving.done()

    async def _prove(self, session):
        """The servers in use answer, and in this network nobody knows what sites see behind them. The session lets nothing
        through until then. Without a good answer the ordinary way goes on: a search, or a start that says why.
        """
        connection, settings = self._service.connection, self._service.connection.settings
        alive = {row['id'] for row in session.state()['nodes'] if row['delay'] is not None}
        nodes = self._service.auto._running_nodes()
        ways = [self._chain(nodes, settings['chain'])] if settings['chain'] else [
            (node,) for node in nodes if node.key[:16] in alive]
        verdict = self.verdict(settings, await self.own())
        await self._ask(ways, connection.options(settings, connection.bypass_port(), nodes),
                        lambda: connection.session is not session, verdict, ENOUGH)
        if connection.session is not session or connection.settings is not settings:
            return
        if any(verdict(way[-1], self._known(way, True)[1]) is None for way in ways):
            session.look()
        elif settings.get('ladder'):
            self._service.auto.lost()
        elif not (connection.starting or self._service.auto.running):
            connection.generation += 1
            self._service.loop.submit(connection._start(connection.generation, dict(settings)))

    def tick(self):
        """Ask the next servers of a long list when all that were taken have died. `Auto` looks after its own search."""
        connection, now = self._service.connection, time.monotonic()
        if connection.session is None or connection.starting or connection.stopping or connection._turn.locked():
            return
        state = connection.session.state()
        if state['state'] == 'no_node' and state['code'] == 'exit_unproven' and not (
                connection.holding or connection.settings.get('pairs')):
            if connection.code in CODES and not self._elsewhere and not self._soon:
                self._soon = now + SILENT       # A start has just asked, and the page says what it found.
            if now >= self._soon and (self._proving is None or self._proving.done()):
                self._elsewhere = False
                self._soon = now + SILENT       # Until then `keep` or a start brings the answer.
                self._proving = asyncio.ensure_future(self._prove(connection.session))
            return
        self._soon = 0.0
        if (self.untold and now >= self._again
                and self.needed(connection.settings) and not connection.settings.get('ladder')
                and state['state'] == 'no_node'):
            self._again = now + 20
            self._dead = {*self._in_use(), *(self._dead if len(self._dead) < 5000 else ())}
            connection.renew()
