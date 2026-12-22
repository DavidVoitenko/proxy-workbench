"""One button without a key: find a way by itself, step by step, and go on when it dies.

The ladder goes from what a person owns to the servers of strangers. A step counts only when every needed site
opens through it, tested before anything is switched on; while one step is tested the next one gets ready.
Strangers' servers take one literal consent. Whoever has given it expects a server, so for him the way without one
comes after them. What worked is remembered per network, as a salted hash.

A network that lets only approved sites through cannot download anything. The reserve is for that day: live
public servers, collected while the network is still open. Whether one gets through is only known in that network.

A mobile operator turns such limits on and off several times a day, in one and the same network. So every search
looks at the network again, each state has its own memory, and when the limits end a better server takes over
while the present one still works.

Nobody is shown to the sites behind his back. While connected, a way that hides the address gives way by itself only
to another one that hides it. The way without a server comes after all of them, and then `address_open` says so.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import threading
import time
from types import SimpleNamespace

from .blocked_sites import BLOCKED, SITES, domains
from .model import MAX_NODES, Node, UnblockError
from .service_connection import WITHOUT_SERVER
from .service_countries import clean
from .service_jobs import Reported, blocking, code_of, job, report
from .service_tools import agreed, given


WAYS = ('own', 'without_server', 'public', 'proxies', 'reserve', 'tor')
#: The same after the yes to servers of strangers.
WITH_SERVERS = ('own', 'public', 'without_server', 'proxies', 'reserve', 'tor')
#: Seconds for the tests of one step. What the step needed to get ready ran before that, beside an earlier step.
BUDGET = dict(network=15.0, own=20.0, without_server=20.0, public=25.0, proxies=60.0, reserve=45.0, tor=60.0)
RESERVE_SOURCES = ('igareck-ru-whitelist', 'zieng2-ru-whitelist', 'myappvpn-mobile', 'linspisok-lte', 'igareck-ru-mobile')
RESERVE_SIZE, DAY = 200, 86400
#: Seconds of a search for proxies. What has been found by then is used.
SEARCH = 45
PATIENCE, PAUSE = 10.0, (60.0, 180.0, 600.0)
#: How long a look at the network may serve a search: the limits begin from one minute to the next.
LOOK_FRESH = 60.0
#: Seconds between looks whether the limits have ended, before the second look that has to agree, and after a
#: return that found nothing better.
LOOK_AGAIN, TWICE, NO_RETURN = 120.0, 15.0, 900.0
#: Programs ask through the bypass and not one byte comes back for this long: look at the sites now.
SILENCE = 8.0
#: Under limits a step that needs a foreign address gets this long: somebody may be waiting at a bus stop.
LIMITED = 20.0
#: Public servers that are read from the lists, and with a choice of a country, where most of them are elsewhere.
LISTED, LISTED_FOR_COUNTRY = 600, 5000
_NETWORKS = 20


def _likely(nodes):
    """The nodes in the order in which they may pass under an approved list, and the keys at approved addresses.

    The address decides, then the TLS name and the port. Lists err by whole subnets, and a test has only seconds,
    so the best node of every subnet comes before the second one of any.
    """
    from . import whitelist
    turn, seen, approved, given = [], {}, set(), {node.key: index for index, node in enumerate(nodes)}
    for number, row in enumerate(whitelist.rank(nodes, whitelist.Lists())):
        likely = row.address.code.startswith('listed_')
        if likely:
            approved.add(row.node.key)
            near = row.node.server.rpartition('.')[0]
            seen[near] = seen.get(near, 0) + 1
            turn.append((0, seen[near], number, row.node))
        else:                                   # A few operators look at the name only.
            named = row.name is not None and row.name.code.startswith('listed_')
            turn.append((1, not named, given[row.node.key], row.node))
    return [row[-1] for row in sorted(turn, key=lambda row: row[:3])], approved


async def _pinned(nodes, resolver=None):
    """The nodes with the address in the place of a server name, looked up while the network is still open.

    Under limits the resolver of the operator may know approved names only, and the encrypted ones are closed. An
    address can also be compared with the lists. A name that is not found keeps its node as it is.
    """
    from .desync import Resolver
    from .whitelist_relay import through
    resolver, gate = resolver or Resolver(), asyncio.Semaphore(16)

    async def one(node):
        with suppress(ValueError):
            ipaddress.ip_address(node.server)
            return node
        with suppress(UnblockError):
            async with gate:
                found = await resolver.resolve(node.server)
            address = next((item for item in found if ':' not in item), None)
            if address and ipaddress.ip_address(address).is_global:
                return through(node, address, node.port)
        return node
    try:
        return list({node.key: node for node in await asyncio.gather(*map(one, nodes))}.values())
    finally:
        await resolver.close()


class Reserve:
    """Public servers for a network that lets only approved sites through, collected while downloads still work.

    An approved address is the best sign that a server will open there, but not the only one: some pass for a
    reason nobody here knows. So every live server is kept, and the likely ones only come first.
    """

    def __init__(self, service):
        self._service, self.path, self._cache = service, service.folder / 'reserve.json', (None, ({}, ()))
        self._due = 0.0

    def _read(self):
        """The saved document and its rows as (node, approved)."""
        try:
            info = self.path.stat()
            stamp = info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            return {}, ()
        if self._cache[0] != stamp:
            body, rows = {}, []
            with suppress(OSError, ValueError, KeyError, TypeError):
                body = json.loads(self.path.read_text('utf-8'))
                for row in body['nodes'][:MAX_NODES]:
                    with suppress(UnblockError):
                        rows.append((Node.build(row['options'], row['name'], 'public'), row.get('approved') is True))
            self._cache = stamp, (body if type(body) is dict else {}, tuple(rows))
        return self._cache[1]

    def nodes(self):
        """In the order to try them."""
        return [node for node, _ in self._read()[1]]

    def _worked(self):
        found = self._read()[0].get('worked')
        return [item for item in found if type(item) is str] if type(found) is list else []

    def view(self):
        body, rows = self._read()
        at = body.get('checked_at')
        return dict(count=len(rows), approved=sum(approved for _, approved in rows),
                    checked_at=at if type(at) is int else None) if rows else None

    def save(self, nodes, at, worked=None):
        """Keep the first ones: approved addresses, then those that have worked, then the given order. Blocks."""
        from .portmap import save_private
        worked = self._worked() if worked is None else worked
        (rows, approved), known = _likely(nodes), set(worked)
        rows = sorted(rows, key=lambda node: (node.key not in approved, node.key[:16] not in known))[:RESERVE_SIZE]
        self._service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        save_private(self.path, dict(checked_at=int(at), worked=worked[-RESERVE_SIZE:], nodes=[
            dict(name=node.name, options=node.options, approved=node.key in approved) for node in rows]))

    def mark(self, ident):
        """This server has carried a connection. It goes before the unknown ones from now on. Blocks."""
        body, rows = self._read()
        worked = self._worked()
        if ident not in worked and any(node.key[:16] == ident for node, _ in rows):
            self.save([node for node, _ in rows], body.get('checked_at') or 0, [*worked, ident])

    def merge(self, nodes, at):
        """Take servers from a hand-off file. What is here already stays. Returns the number of new ones."""
        body, rows = self._read()
        mine = [node for node, _ in rows]
        known = {node.key for node in mine}
        fresh = [node for node in nodes if node.source == 'public' and node.key not in known]
        if fresh:
            self.save([*mine, *fresh], body.get('checked_at') or at)
        return len(fresh)

    async def refresh(self, job=None):
        """Collect the lists made for such networks. Raises, and keeps the old reserve, when that is impossible."""
        from . import controller, public_nodes
        service = self._service
        if service.limits():
            raise UnblockError('whitelist_only')        # Nothing can be downloaded or judged in this network.
        found = await public_nodes.collect(service.fetch(), consent=True, sources=RESERVE_SOURCES)
        if not found.nodes:
            raise UnblockError('public_sources_unavailable')
        nodes = await _pinned(found.nodes)
        if job is not None:
            job.progress(0, len(nodes))
        url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
        rows = await blocking(controller.check, service.data, nodes, timeout=5.0,
                              on_result=None if job is None else lambda row: job.progress(job.done + 1),
                              cancelled=None if job is None else job.stopped, **url)
        if job is not None and job.stopped():
            raise UnblockError('cancelled')
        alive = [row.node for row in sorted((row for row in rows if row.ok), key=lambda row: row.delay)]
        if not alive:
            raise UnblockError('no_working_node')
        await blocking(self.save, alive, time.time())
        return dict(count=self.view()['count'])

    def due(self):
        """Whether a day has passed and the person still agrees."""
        service, now = self._service, time.time()
        if not service.reserve_wanted() or service.auto.running or time.monotonic() < self._due:
            return False
        at = (self.view() or {}).get('checked_at')
        return at is None or not 0 <= now - at < DAY

    async def keep(self):
        """The daily refresh of a running application. A failure is not an event: the old reserve is still there."""
        while True:
            await asyncio.sleep(60)
            if self.due() and not self._service.connection.captured():
                self._due = time.monotonic() + 3600
                with suppress(UnblockError):
                    await self.refresh()


class Address(str):
    """An address as sites see it, with the country where they see it."""

    country = None


async def exit_address(proxy=None):
    """The `Address` that sites see, directly or through `proxy`. None when it is not clear.

    Cloudflare's resolver tells it. The search asks that host anyway, so nobody new learns anything. Behind WARP
    the answer proves nothing: Cloudflare knows the real address there. The result is never stored or shown.
    """
    import httpx
    from .. import tls
    with suppress(httpx.HTTPError, OSError, ValueError):
        async with httpx.AsyncClient(proxy=proxy, verify=tls.default_context(), trust_env=False, timeout=5) as client:
            reply = await client.get('https://1.1.1.1/cdn-cgi/trace')
        rows = dict(line.partition('=')[::2] for line in reply.text.splitlines()) if reply.status_code == 200 else {}
        if rows.get('warp', 'off') == 'off':
            found = Address(ipaddress.ip_address(rows.get('ip', '')))
            if re.fullmatch('[A-Z]{2}', place := rows.get('loc', '')) and place != 'XX':
                found.country = place
            return found
    return None


#: Faults of one server that opens every site: it shows the person's own address, or is in another country.
_ONE = ('address_visible', 'other_country')


class _Skip(Exception):
    """This step cannot be tried here. The argument says why."""


class _Limited(Exception):
    """The look has just seen that only approved sites open, and this step needs others."""


class Auto:
    """The ladder of one service, and the watch over the way that it has chosen."""

    def __init__(self, service):
        self._service = service
        self.running, self.way, self.network, self.code = False, None, None, None
        self.steps, self._settings, self._consent, self._last = [], None, False, None
        self._ready, self._generation = {}, 0
        #: One search or one look at a time. The next one begins only when the last has put everything back.
        self._gate, self._task, self._climbing, self._changed = asyncio.Lock(), None, None, False
        self._dead, self._again, self._failures, self._note = 0.0, 0.0, 0, None
        self._own, self._place = frozenset(), None
        self._base = self._waiting = None
        self._direct, self._exit = None, (None, None)       # (network, address), (node id, whether it hides)
        self._installing, self._halt, self._waited = None, threading.Event(), 0.0   # The download of the component.
        self._detour = self._single = False     # The present way was chosen under limits. The own entry is left out.
        self._hid = self.exposed = False        # The way that has died hid the address, and the present one does not.
        self._plain = self._country = None      # Settings without anything where nothing is closed. The exit's country.
        self._doubting = False
        self._peek, self._asked = 0.0, (0, 0, 0.0)  # The next look whether they have ended; signs of a new beginning.

    # What the page shows

    def view(self):
        steps = [dict(row) for row in self.steps]
        if self.running and self._service.sites.busy:
            for row in steps:
                if row['state'] == 'trying':    # An honest count: how many servers have been looked at.
                    row.update(done=self._service.sites.done, total=self._service.sites.total)
        return dict(asked=bool(self._service.private.get('auto_asked')), running=self.running, steps=steps,
                    code=self.code, network=self.network, installing=self.running and self._downloading,
                    address_open=self.exposed and self.way == 'without_server')

    @property
    def _downloading(self):
        return self._installing is not None and not self._installing.done()

    @property
    def active(self):
        return self.running or self.way is not None

    def _mark(self, way, state, code=None):
        for row in self.steps:
            if row['way'] == way:
                row.update(state=state, code=code)

    # Commands

    async def work(self, job, settings):
        """The job behind the button: from the press to a connection. Raises why there is none.

        A cancelled job shows as such at once, while its connection and programs are still being ended here. The
        gate keeps the next search out until then, or the end of this one would take that one down.
        """
        service, connection = self._service, self._service.connection
        base = {**settings, 'chain': [], 'strategy': 'auto', 'ladder': True, 'only': None}
        base.update(service.sites.steady(base))     # AI services end a session whose address keeps changing.
        base['needed'] = list(settings['must_open'] or SITES)
        connection.options(_tuned(base))        # Refuses what the core would refuse later.
        self._waiting = base                    # A setting changed while we wait for the gate gets into it.
        async with self._gate:
            if self._waiting is base:
                self._waiting = None
            if job.stopped():                   # Pressed while the last search was still tidying up.
                raise asyncio.CancelledError
            self._base, self._settings, self._consent = base, _tuned(base), base['allow_public']
            self._last, self._failures, self.running, self.way = job, 0, True, None
            self._hid = self.exposed = False    # A press is the wish of the person, whatever was on before.
            self.code, self.steps = None, _rows(self._order())
            connection.code = connection.reason = None
            service.sites.clear()
            service.wake()
            try:
                if not service.core()['installed']:
                    self._install()
                await self._search()
                if job.stopped():               # The cancellation came with the very last step.
                    raise asyncio.CancelledError
            except BaseException as exc:
                self._quiet(exc)
                await _surely(connection.stop())
                raise
            if self.code:
                raise Reported(self.code, connection.reason)
            return dict(way=self.way)

    def _quiet(self, exc):
        """The search is over for the page at once. What is still being put back here is no search any more."""
        self.running, self.way = False, None
        if isinstance(exc, UnblockError):
            self.code = code_of(exc, 'auto')[0]
        else:
            self.steps = []
            self._drop_install()

    def _install(self):
        """Download the component beside the first looks, which do without it.

        A search that has found nothing leaves the download running, and the next press goes on with it.
        """
        from .service_files import install_core
        if self._downloading:
            return
        self._halt = halt = threading.Event()
        # Its bytes are shown on the job of the search, but it ends only by a signal of its own.
        self._installing = asyncio.ensure_future(blocking(install_core, self._service, SimpleNamespace(
            stopped=halt.is_set, progress=self._bytes, action='auto.start')))
        self._installing.add_done_callback(self._installed)

    def _bytes(self, done, total=None, *_):
        # The download can outlive the search that began it. Then it reports to the one that waits for it now.
        if (last := self._last) is not None and last.state == 'running':
            last.progress(done, total)

    def _installed(self, task):
        if self._last is not None:
            self._last.done, self._last.total = 0, None     # The bytes are not the progress of what comes after them.
        if not task.cancelled() and task.exception() and self._climbing is not None:
            self._climbing.cancel()             # No way works without it. `_search` tells why.

    def _drop_install(self):
        self._halt.set()                        # Whatever its thread still brings is not installed.
        if self._installing is not None:
            self._installing.cancel()
            self._installing = None

    async def _component(self):
        """Wait for the download. Only a step that is about to use the component comes here."""
        if self._installing is not None:
            begun = time.monotonic()
            try:
                await asyncio.shield(self._installing)
            finally:
                self._waited += time.monotonic() - begun

    def _spawn(self, work):
        """A search or a look of our own, without a job."""
        async def alone():
            async with self._gate:
                try:
                    await work()
                except Exception as exc:        # Or the watch would wait for this search for ever.
                    report(exc, 'auto')
                    self.running = False
        self._task = asyncio.ensure_future(alone())

    async def change(self, **changes):
        """A setting of the search has changed. Look again, unless the present way fits it already."""
        if self._waiting is not None:
            self._waiting.update(changes)
        if self._base is None or not self.active and not self._again:
            return
        self._base = {**self._base, **changes}
        self._settings = _tuned(self._base)
        if self.running:
            self._changed = True                # `_search` begins anew, and a job goes on with it.
            if self._climbing is not None:
                self._climbing.cancel()
            return
        if self._service.connection.view()['address_hidden'] and (
                self._settings['hide_address'] or self._service.connection.steady()):
            return                              # It hides already, and to need it no more is no reason to end it.
        if self._task is not None:
            self._task.cancel()
        self.running = True
        self._spawn(self._search)

    async def leave(self):
        """The person has stopped the connection or started another one. Returns when nothing of a search is left."""
        self._service.jobs.cancel_all('auto')
        if self._task is not None:
            self._task.cancel()
        self._generation += 1                   # Threads that are still looking see it.
        self._drop_install()
        self.running, self.way, self._again, self._base = False, None, 0.0, None
        async with self._gate:
            self.running, self.way, self.steps, self.code, self._task = False, None, [], None, None

    # The ladder

    async def _search(self, first=None):
        """Climb until there is an answer. Whoever cancels this coroutine ends everything that it has begun."""
        connection = self._service.connection
        had = connection.session is not None
        while True:
            self._changed = False
            self.running, self.way, self.code, self.steps, self.network = True, None, None, _rows(self._order()), None
            self._plain = None
            self._again = self._dead = 0.0
            climb = self._climbing = asyncio.ensure_future(self._climb(first))
            try:
                await asyncio.wait({climb})     # Unlike `await climb`, this ends early only when we are cancelled.
            except asyncio.CancelledError as exc:
                self._quiet(exc)
                raise
            finally:
                self._climbing = None
                self._generation += 1
                left = {climb, *self._ready.values()}
                self._ready = {}
                for task in left:
                    task.cancel()
                await _surely(asyncio.wait(left))
                for task in left:               # Looked at, so that nothing complains about it later.
                    task.cancelled() or task.exception()
            if self._installing is not None and self._installing.done():
                install, self._installing = self._installing, None
                if not install.cancelled() and install.exception():
                    raise install.exception()
            code, reason = 'cancelled', None
            if not climb.cancelled():
                code, reason = code_of(climb.exception(), 'auto') if climb.exception() else climb.result()
            if code is not None and not had:
                await connection.stop()         # Nothing of a failed attempt stays on.
            if not self._changed:
                break
            first = None
        self.running = False
        self._detour, self._peek = code is None and self.network == 'limited', time.monotonic() + LOOK_AGAIN
        if code is None:
            self._failures = 0
            return
        self.code = connection.code = code
        connection.reason = reason
        if code == 'nothing_worked':
            self._service.sites.reset()         # The rows of a server that died would say that all is well.
        self._service.event(code, reason=reason)
        if connection.session is not None:      # An old way is still held. It may come back, or another may appear.
            self._again = time.monotonic() + PAUSE[min(self._failures, len(PAUSE) - 1)]
            self._failures += 1

    async def _climb(self, first):
        """Returns (None, None) after a connection, else why there is none."""
        self._single = False
        look = asyncio.ensure_future(self._look())
        self._ready['network'] = look
        self._ready['direct'] = asyncio.ensure_future(self._ask_direct())
        remembered, left = self._remembered(), list(self._order())
        if self._consent or self._hid:          # The way without a server is a fallback here, however well it worked.
            remembered, first = (None if way == 'without_server' else way for way in (remembered, first))
        own = self._keys()
        self._own = frozenset(node.key for node in own)
        fresh = not own or self._promising(own)
        if remembered in left and not (own and fresh):
            left.remove(remembered)             # It worked here last time, and nothing of the person's own is new.
            left.insert(0, remembered)
        if first in left:
            left.remove(first)
            left.insert(0, first)
        self._prepare(left)
        while left:
            # The reserve is for some states of the network only, so it always waits for the look.
            if self.network is None and (look.done() or left[0] == 'reserve' or left[0] not in ('own', remembered)):
                self.network = await look
                if self.network == 'limited':
                    left = self._under_limits(left)
                    if (bypass := self._ready.pop('without_server', None)) is not None:
                        bypass.cancel()
            way = left.pop(0)
            self._mark(way, 'trying')
            self._note = None
            self._prepare(left)
            try:
                await self._try(way)
            except _Limited:
                self._mark(way, 'waiting')      # Its turn comes again, after what can work here.
                left.insert(0, way)
            except _Skip as exc:
                self._mark(way, 'skipped', str(exc))
            except UnblockError as exc:
                code = code_of(exc, 'auto')[0]
                self._mark(way, 'failed', code)
                if code in ('core_missing', 'core_crashed', 'device_refused', 'other_vpn'):
                    return code, None           # Another way has the same trouble.
            else:
                return await self._chosen(way, left)
        self.network = self.network or await look
        if self._plain is not None:             # No server works, and the sites open as they are. That is not a failure.
            with suppress(UnblockError):
                await self._connect('without_server', self._plain)
                self._note = 'already_open'
                return await self._chosen('without_server', ())
        if self.network == 'limited':
            return 'entry_needed', None
        failed = {row['code'] for row in self.steps if row['state'] == 'failed'}
        if self.network != 'offline' and self._settings['must_open'] and 'sites_not_open' in failed:
            return 'sites_not_open', None       # Servers answer, and the sites of the person do not open there.
        # With a choice of a country the person can also take back that choice.
        return 'nothing_worked', 'offline' if self.network == 'offline' else (
            'no_server_there' if self._settings['country'] else None)

    async def _chosen(self, way, left):
        service, look = self._service, self._ready.get('network')
        self._mark(way, 'chosen', self._note)
        for item in left:
            self._mark(item, 'skipped')
        self.way, self._place = way, service.network()
        self.exposed, self._hid = way == 'without_server' and self._hid, False
        if self.exposed:
            service.event('address_open')       # The sites see who asks from now on, and nobody has pressed anything.
        if self.network is None and look is not None and look.done():
            self.network = look.result()
        self._remember(way)
        if way in ('public', 'reserve') and (current := service.connection.view()['current']):
            await blocking(service.reserve.mark, current['id'])
        service.sites.soon(20)                  # More nodes for the day when the first ones stop.
        return None, None

    def _order(self):
        order = WITH_SERVERS if self._consent else WAYS
        # After a way that hid the address every other one of that kind has its turn first.
        return (*(way for way in order if way != 'without_server'), 'without_server') if self._hid else order

    @property
    def _hides(self):
        """Whether the sites see another address than that of the person now."""
        return self.way not in (None, 'without_server') and self._exit[1] is not False

    def _at_home(self, node):
        """Whether a server certainly shows the address of the person: it stands beside him."""
        from .public_nodes import public_host
        return not public_host(node.server) or self._direct is not None and node.server == self._direct[1]

    def _under_limits(self, left):
        """The order where only approved sites open. Whatever else is on the list has to be reached from abroad."""
        first = ['own', 'reserve']
        if (kept := self._remembered()) in left and not ('own' in left and self._promising(self._keys())):
            first.insert(0, kept)
        return [way for way in dict.fromkeys((*first, *left)) if way in left]

    async def _step(self, way):
        """The test of one step. One that needs foreign addresses ends the moment the look sees the limits."""
        look = self._ready.get('network')
        if way in ('own', 'reserve') or self.network is not None or look is None:
            return await getattr(self, '_step_' + way)()
        step = asyncio.ensure_future(getattr(self, '_step_' + way)())
        try:
            await asyncio.wait({step, look}, return_when=asyncio.FIRST_COMPLETED)
            if not step.done() and look.result() == 'limited':
                self._generation += 1           # Its thread would go on testing beside the next step.
                raise _Limited
            return await step
        finally:
            step.cancel()
            await _surely(asyncio.wait({step}))

    async def _try(self, way):
        """One step up to a connection. A stranger's server can die right after its test: then take the next ones."""
        begun, waited = time.monotonic(), self._waited
        while True:
            extra = await self._step(way)
            try:
                return await self._connect(way, extra)
            except UnblockError as exc:
                if exc.code not in ('no_working_node', 'auth', 'sites_not_open', *_ONE):
                    raise
                if chain := extra.get('chain'):         # The pair answers, and the sites stay closed behind it.
                    if all(node.key[:16] in chain for node in self._keys()):
                        raise
                    self._single = True                 # A key may still open them.
                    continue
                if not extra.get('only') or time.monotonic() - begun - self._waited + waited > BUDGET[way]:
                    raise
                nodes = self._usable(True, only=extra['only'])
                if exc.code in _ONE:                    # Only this one, the others may be well.
                    nodes = [node for node in nodes if node.key[:16] == exc.detail]
                self._service.sites.drop(nodes, exc.code if exc.code in _ONE else 'site_unreachable')

    def _usable(self, public, **options):
        """The servers of the country that this search looks for, saved or not."""
        return self._service.usable(public, country=self._settings and self._settings['country'], **options)

    def _keys(self):
        return list(self._usable(False, only='keys'))

    def _promising(self, nodes):
        """Whether a key of the person has not failed here at its last test."""
        checks = {entry.node.key: entry.check for entry, _ in self._service.entries()}
        return any(not (check := checks.get(node.key)) or check['ok'] for node in nodes)

    def _prepare(self, ways):
        """Get the coming steps ready, if the person has agreed to them and the network is not known to forbid it."""
        jobs = dict(public=self._collect, proxies=self._find_proxies)
        if not self._settings['hide_address']:
            jobs['without_server'] = self._bypass       # Its look needs no server and takes a while.
        # A search for proxies is work for others too, so it begins only when it is the very next step.
        for way in ways[:1] + [way for way in ways[1:2] if way == 'public']:
            if way in jobs and self._consent and way not in self._ready and self.network not in ('limited', 'offline'):
                self._ready[way] = asyncio.ensure_future(jobs[way]())
                self._ready[way].add_done_callback(lambda task: task.cancelled() or task.exception())

    async def _look(self, fresh=LOOK_FRESH):
        """What kind of network this is: `open`, `limited` to approved sites, `offline` or `unknown`."""
        from . import diagnose
        from .service_sites import Witness
        service = self._service
        if service.limits() is None or time.monotonic() - service.finding[0] >= fresh:
            if service.connection.captured():
                service.finding = None          # A look would go through the VPN, and what was seen is old.
                return 'unknown'
            witness = Witness()
            try:
                async with asyncio.timeout(BUDGET['network']):
                    found = await diagnose.whitelist(witness)
            except TimeoutError:                # A busy router gets a second look, and that may not end in time.
                return 'unknown' if witness.answered else 'offline'
            except UnblockError:
                return 'unknown'
            if found.active is not None:
                service.found(found)
            else:
                service.finding = None          # Neither state is proven now, so an older proof is of no use.
                if not found.names and not found.addresses:
                    return 'offline'
        return {True: 'limited', False: 'open'}.get(service.limits(), 'unknown')

    async def _test(self, only, budget, *, allow_public=False):
        """The nodes of one group that open every site. Those that worked here before come first."""
        service, generation = self._service, self._generation
        settings = {**self._settings, 'only': only, 'allow_public': allow_public}
        nodes = self._usable(allow_public, ordered=False, only=only)
        if nodes and self._installing is not None:
            await self._component()
            nodes = self._usable(allow_public, ordered=False, only=only)      # A minute can have passed.
        if not nodes:
            raise UnblockError('no_nodes')
        last = self._memory().get('node')
        checks = {entry.node.key: entry.check for entry, _ in service.entries()}
        nodes.sort(key=lambda node: node.key[:16] != last)
        head = [node for node in nodes if node.key[:16] == last or (checks.get(node.key) or {}).get('ok')][:12]
        options, end = service.connection.options(settings), time.monotonic() + budget
        first = service.connection.session is None

        def stopped():
            return generation != self._generation
        if head and len(nodes) > len(head):
            with suppress(UnblockError):
                await blocking(service.sites.choose, head, settings, options, stopped, first=first,
                               budget=budget / 3, want=2)
                return dict(only=only, allow_public=allow_public)
        await blocking(service.sites.choose, nodes, settings, options, stopped, first=first,
                       budget=max(5.0, end - time.monotonic()), want=3)
        return dict(only=only, allow_public=allow_public)

    # The steps. Each returns the settings of its connection, or raises why it has none.

    async def _step_own(self):
        """The keys of the person, and beside them the own entry for limited networks when there is one.

        The entry leads through two servers, so it waits for the keys unless the limits are certain.
        """
        entry = None if self._single else await self._entry()
        if entry is None:
            if not self._keys():
                raise _Skip('no_nodes')
            return await self._test('keys', BUDGET['own'])
        both = asyncio.ensure_future(self._through_entry(entry))
        keys = asyncio.ensure_future(self._test('keys', BUDGET['own']))
        try:
            look, network = self._ready.get('network'), self.network
            if network is None and look is not None:
                network = await asyncio.shield(look)
            first, second = (both, keys) if network == 'limited' else (keys, both)
            try:
                found = await first
            except UnblockError:
                found = await second
            if found.get('chain'):              # Only now: a pair that is not needed does not appear in the list.
                saved = {node.key for node in self._keys()}
                if not {node.key for node in entry[1]} <= saved:
                    await blocking(self._service.save_nodes, entry[1])
            return found
        finally:
            self._generation += 1               # The thread of the other one has nothing to look for any more.
            for task in (both, keys):
                task.cancel()
            await _surely(asyncio.wait({both, keys}))
            for task in (both, keys):
                task.cancelled() or task.exception()

    async def _entry(self):
        """The two servers of the wizard that are ready: (wizard, nodes, options), else None."""
        from .service_network import _wizard
        if not (self._service.folder / 'entry.json').exists():
            return None
        try:
            wizard = await blocking(_wizard, self._service)
            return wizard, *await blocking(wizard.connection)
        except UnblockError:                    # Not installed yet, or damaged: its own screen tells.
            return None

    async def _through_entry(self, entry):
        """One request through both servers, and the settings that lead the traffic there."""
        from . import entry_wizard
        wizard, nodes, options = entry
        await self._component()
        url = {'url': self._service.extra['test_url']} if 'test_url' in self._service.extra else {}
        if await blocking(entry_wizard.chain_delay, self._service.data, wizard.relay, timeout=8.0, **url) is None:
            raise UnblockError('no_working_node')
        found = dict(only=None, allow_public=False, chain=[node.key[:16] for node in nodes])
        if not self._settings['hide_address']:  # Approved sites open as they are, and refuse foreign addresses.
            found.update(mode=options.mode, direct_domains=list(options.direct_domains))
        return found

    async def _step_without_server(self):
        """The bypass, if it opens every needed site. A site that opens as it is needs nothing more."""
        if self._settings['hide_address']:
            raise _Skip('address_visible')      # However well it opens the sites, they see who asks.
        if self.network == 'limited':
            raise _Skip('whitelist_only')
        needed, sites = self._settings['needed'], self._service.sites
        strategy, found = await (self._ready.pop('without_server', None) or self._bypass())
        settings = {**WITHOUT_SERVER, 'domains': domains([*needed, *BLOCKED])}
        if strategy is None and any(found.values()):
            sites.show(needed, found)
            raise UnblockError('sites_not_open')
        if strategy is None:                    # Nothing is closed here.
            settings['plain'] = True
            if self._consent:                   # The person has asked for a server all the same.
                self._plain = settings
                raise _Skip('already_open')
            self._note = 'already_open'         # No stranger has to see anything.
        else:
            self._service.private.set(desync=strategy.to_dict())
        sites.show(needed, dict.fromkeys(needed))
        return settings

    async def _bypass(self):
        """(strategy that opens every needed site or None, the sites as they were). Shows and saves nothing.

        All sites open and no strategy: nothing is closed here.
        """
        from .desync import DEFAULTS
        needed, service, busy = self._settings['needed'], self._service, self._downloading
        saved = service.strategy()
        order = [saved, *(item for item in DEFAULTS if item != saved)]
        chosen, found, opened = None, {}, False
        plain = asyncio.ensure_future(self.probe(None, needed))
        self._ready['plain'] = plain            # Cancelled together with everything else.
        with suppress(TimeoutError):
            async with asyncio.timeout(BUDGET['without_server']):
                await asyncio.wait({plain}, timeout=3)      # A blocked site is silent for longer than that.
                for start in range(0, len(order), 4):
                    if plain.done() and not any(plain.result().values()):
                        break
                    part = order[start:start + 4]
                    rows = await asyncio.gather(*(self.probe(item, needed) for item in part))
                    found = found or rows[0]
                    opened = opened or any(code is None for row in rows for code in row.values())
                    chosen = next((item for item, row in zip(part, rows, strict=True) if not any(row.values())), None)
                    if chosen is not None:
                        break
        if plain.done() and not plain.cancelled() and not any(plain.result().values()):
            return None, dict.fromkeys(needed)
        opened = opened or plain.done() and not plain.cancelled() and None in plain.result().values()
        plain.cancel()
        if chosen is None and busy and not opened:
            await self._component()             # Not even an open site came: the download has filled a slow line.
            return await self._bypass()
        if chosen is None:
            return None, found if any(found.values()) else dict.fromkeys(needed, 'site_unreachable')
        return chosen, dict.fromkeys(needed)

    async def probe(self, strategy, sites):
        """The sites through a bypass of its own: {site: None or code}. None as the strategy changes nothing."""
        from . import desync
        from .service_sites import visits
        proxy = desync.Proxy(strategy)
        port = await proxy.start()
        try:
            return await visits(self._service.sites.network(port), sites, 5.0)
        finally:
            await proxy.close()

    def _agreed(self):
        if not self._consent:
            raise _Skip('consent_required')

    async def _step_public(self):
        """Public servers that are saved already, then those that were downloaded meanwhile."""
        self._agreed()
        self._prepare(['public'])
        if self._usable(True, only='public'):
            with suppress(UnblockError):
                return await self._test('public', BUDGET['public'] / 2, allow_public=True)
        await self._wait('public', 20)
        return await self._test('public', BUDGET['public'], allow_public=True)

    async def _collect(self):
        from . import public_nodes
        store = self._service.store
        away = await blocking(store.unwanted)
        limit = LISTED_FOR_COUNTRY if self._settings['country'] else LISTED
        found = await public_nodes.collect(self._service.fetch(), consent=True, limit=limit, exclude=away)
        await blocking(store.save_public, found.nodes, replace=found.complete)

    async def _step_proxies(self):
        self._agreed()
        self._prepare(['proxies'])
        if self._usable(True, only='found'):
            with suppress(UnblockError):
                return await self._test('found', BUDGET['proxies'] / 5, allow_public=True)
        await self._wait('proxies', BUDGET['proxies'])
        return await self._test('found', BUDGET['proxies'] / 3, allow_public=True)

    async def _find_proxies(self):
        """The found proxies of a fresh publication, or of a new quick search."""
        from . import service_proxies
        service, generation = self._service, self._generation
        _, usable, _ = await blocking(service.proxies.rows)
        if not usable:
            sites = self._settings['must_open'] or list(SITES[:1])
            await service_proxies.search(service, sites, self._settings['country'], 10,
                                         lambda: generation != self._generation, seconds=SEARCH)
        await service_proxies.take(service, None, 60, tested=False)

    async def _wait(self, way, seconds):
        """Wait for what `_prepare` has begun. In a limited network nothing was begun."""
        task = self._ready.get(way)
        if task is None:
            raise UnblockError('whitelist_only' if self.network == 'limited' else 'no_nodes')
        try:
            async with asyncio.timeout(seconds):
                await asyncio.shield(task)
        except TimeoutError:
            raise UnblockError('timeout') from None

    async def _step_reserve(self):
        self._agreed()
        if self.network not in ('limited', 'unknown'):
            raise _Skip('not_needed')
        if not self._service.reserve.nodes():
            raise UnblockError('reserve_empty')
        return await self._test('reserve', BUDGET['reserve'], allow_public=True)

    async def _step_tor(self):
        """The installed Tor. It is not started in advance: a connection to Tor can be noticed."""
        from .service_programs import tor_start
        service = self._service
        if not service.tor_available():
            raise _Skip('tor_missing')
        mine, began, good = 'tor' not in service.tools, None, False
        if (country := self._settings['country'] or None) and not mine:
            raise _Skip('other_country')        # It runs already, and its exits are anywhere.
        try:
            if mine:
                began = asyncio.ensure_future(blocking(
                    tor_start, service, country=country, path=None, approve=False,
                    bridges='saved' if service.private.get('bridges') else None))
                await asyncio.shield(began)
            # Without bridges Tor has no chance under limits. With them it needs its time.
            hopeless = self.network == 'limited' and not service.private.get('bridges')
            async with asyncio.timeout(LIMITED if hopeless else BUDGET['tor']):
                while (tool := service.tools.get('tor')) is not None and tool.node is None:
                    await asyncio.sleep(.2)
            if tool is None:
                raise UnblockError('tor_failed')
            found = await self._test('tor', 30.0)
            good = True
            return found
        except TimeoutError:
            raise UnblockError('tor_bootstrap_timeout') from None
        finally:
            if mine and not good:               # Also after a cancellation, and when the start was still under way.
                await _surely(self._end_tor(began))

    async def _end_tor(self, began):
        await asyncio.wait({began}, timeout=30)
        began.cancelled() or not began.done() or began.exception()
        await self._service.drop('tor')

    async def _connect(self, way, extra):
        """Switch the connection on, or over to the new way. Until now nothing has been changed."""
        connection = self._service.connection
        settings = {**self._settings, 'without_server': False, **extra}
        await self._component()
        await blocking(connection.check, settings)      # A thread that outlives a cancellation has started nothing.
        if way == 'without_server' and connection._helper is not None:
            connection._helper[0].use(None if extra.get('plain') else self._service.strategy())
        switched = connection.session is not None
        connection.begin(settings)
        while connection.starting or connection._turn.locked():
            await asyncio.sleep(.05)
        if connection.code or connection.session is None:
            code, connection.code = connection.code or 'no_working_node', None
            raise UnblockError(code)
        if switched and settings['chain'] and any(
                (await self._service.sites.live(settings['needed'], connection.session.port)).values()):
            raise UnblockError('sites_not_open')    # Two servers can only be tried together. A start does it itself.
        if settings['hide_address'] and await self._measure() is False:
            ident = self._exit[0]
            await connection.stop()             # It works, but not for what the person has asked for.
            raise UnblockError('address_visible', ident)
        if await self._elsewhere():
            raise UnblockError('other_country', self._exit[0])

    # Whose address the sites see

    async def _ask_direct(self):
        """The address of this computer, once for each network and never through the connection itself."""
        place, connection = self._service.network(), self._service.connection
        if (self._direct is None or self._direct[0] != place) and not connection.captured():
            found = await exit_address()
            self._direct = (place, found) if found else None

    async def _measure(self):
        """Whether the present node shows another address: True, False, or None when nobody can tell."""
        view = self._service.connection.view()
        ident, task = view['current'] and view['current']['id'], self._ready.get('direct')
        self._exit, self._country = (ident, None), None
        if view['way'] in (None, 'without_server') or ident is None:
            return None
        if task is not None:
            with suppress(Exception):
                await asyncio.shield(task)
        await self._ask_direct()                # Nothing to do when it is known for this network.
        known = self._direct is not None and self._direct[0] == self._service.network()
        if not known and not self._settings['country']:
            return None
        found = await exit_address(f'http://127.0.0.1:{view["port"]}')
        if self._exit[0] == ident:
            self._exit = ident, None if found is None or not known else found != self._direct[1]
            self._country = getattr(found, 'country', None)
        return self._exit[1]

    async def _elsewhere(self):
        """Whether the sites see the present server in another country than the chosen one. Its list learns that."""
        ident, wanted = self._exit[0], self._settings['country']
        if ident is None or not wanted or self._country in (None, wanted):
            return False
        await blocking(self._service.private.merge, 'seen', **{ident: self._country})
        return True

    def hidden(self, ident):
        """What was measured for this node, or None."""
        return self._exit[1] if ident is not None and self._exit[0] == ident else None

    async def _follow(self):
        """The connection has moved to another node. It has to hide the address as well, if that was asked for."""
        code = 'address_visible' if await self._measure() is False and self._settings['hide_address'] else None
        if code or await self._elsewhere():
            with suppress(UnblockError):
                self._service.sites.drop([self._service.find(self._exit[0])], code or 'other_country')
            await self._search(self.way)

    # Memory of networks

    def _hash(self):
        salt = self._service.private.get('auto_salt')
        if not salt:
            salt = secrets.token_hex(16)
            self._service.private.set(auto_salt=salt)
        # Without a server is a fine way only while the address may be seen, so each wish has its own memory.
        wish = ' hidden' if self._settings and self._settings['hide_address'] else ''
        # What opens under limits is a detour without them, and what opens without them is closed then.
        wish += ' limited' if self.network == 'limited' else ''
        return hmac.new(salt.encode(), (self._service.network() + wish).encode(), hashlib.sha256).hexdigest()[:32]

    def _memory(self):
        return self._service.private.get('auto_ways', {}).get(self._hash(), {})

    def _remembered(self):
        way = self._memory().get('way')
        return way if way in WAYS else None

    def _remember(self, way):
        current = self._service.connection.view()['current']
        rows = {**self._service.private.get('auto_ways', {}),
                self._hash(): dict(way=way, at=int(time.time()), node=current and current['id'])}
        keep = sorted(rows, key=lambda name: rows[name]['at'])[-_NETWORKS:]
        with suppress(UnblockError):            # A full disk must not end a connection that works.
            self._service.private.set(auto_ways={name: rows[name] for name in keep})

    # The watch

    def lost(self):
        """The bypass no longer opens a needed site."""
        self._dead = self._dead or time.monotonic() - PATIENCE

    async def doubt(self):
        """The server has not answered once. The network is looked at now, before two more failures condemn it.

        When only approved sites open any more, the way for that begins at once and not after half a minute.
        """
        if self.running or self.way is None or self.network == 'limited' or self._doubting:
            return
        self._doubting = True
        try:
            if await self._look(0) == 'limited' and not self.running and self.way is not None:
                self.lost()
        finally:
            self._doubting = False

    def tick(self):
        """Once a second. Goes on with the ladder when the chosen way has died."""
        connection, now = self._service.connection, time.monotonic()
        if self._last is not None and self._last.state != 'running':
            last, self._last = self._last, None
            if last.state == 'cancelled' and self.way is not None and not self.running:
                generation = self._generation   # Pressed between the last step and the end of the job.
                return self._spawn(lambda: self._undo(generation))
        if self.running or not self.active and not self._again:
            return
        if self._again:
            if now >= self._again:
                self._again = 0.0
                self._resume()
            return
        if connection.starting or connection.stopping or connection._turn.locked():
            return
        state = connection.session.state()['state'] if connection.session is not None else 'off'
        if state == 'offline':                  # Without any network every way looks dead.
            self._dead = 0.0
            return
        if self._place != (place := self._service.network()):
            self._place = place                 # Another network: what opened there may be closed here.
            self._service.sites.clear()
            self._service.sites.soon(3)
        dead = state in ('off', 'no_node') or connection.code in ('sites_not_open', 'no_working_node', 'auth')
        if state == 'on' and not dead and self._dead > now - PATIENCE:
            self._dead = 0.0
        elif dead and not self._dead:
            self._dead = now
        if self._dead and now - self._dead >= PATIENCE:
            return self._resume()
        busy = self._task is not None and not self._task.done()
        if self.way == 'without_server' and self._unanswered(now):
            self._service.sites.soon(0)
        if self._detour and not busy and now >= self._peek and not connection.captured():
            self._peek = now + LOOK_AGAIN
            self._spawn(self._go_back)
            return
        current = connection.session.state()['current'] if state == 'on' else None
        if not busy and current and current['id'] != self._exit[0]:
            self._exit = current['id'], None
            self._spawn(self._follow)
            return
        own = frozenset(node.key for node in self._usable(False, only='keys'))
        if own - self._own and self.way != 'own' and not busy:
            self._own = own
            self._spawn(self._prefer_own)

    def _resume(self):
        if self._task is not None:              # It looks for something better, and now nothing works at all.
            self._task.cancel()
            self._generation += 1
        self._service.sites.clear()             # What passed before may be exactly what has died.
        self._service.finding = None            # The network itself may have changed a minute ago.
        self._hid = self._hid or self._hides
        self.running, self._dead = True, 0.0
        self._service.connection.code = None
        self._service.event('looking_for_another_way')
        way = self.way
        self._spawn(lambda: self._search(way))

    async def _undo(self, generation):
        if generation == self._generation:      # Else a newer search or a stop has come first.
            self.way, self.steps = None, []
            await self._service.connection.stop()

    def _unanswered(self, now):
        """Whether programs keep asking through the bypass and nothing comes back: the limits may have begun.

        The ordinary look comes every five minutes. That is long for somebody who waits for a page.
        """
        if self._service.connection._helper is None:
            return False
        seen, (total, down, since) = self._service.connection._helper[0].state(), self._asked
        if seen['bytes_down'] != down or seen['total'] < total + 3:
            self._asked = (total if seen['bytes_down'] == down else seen['total']), seen['bytes_down'], now
            return False
        if now - since < SILENCE:
            return False
        self._asked = seen['total'], down, now
        return True

    async def _go_back(self):
        """The limits may be over. Two looks have to agree, then a better server takes over from the detour.

        The present way carries the traffic until the other one has opened everything, and stays when none does.
        The core cuts what is open at the moment of the change, and for some milliseconds new connections too.
        """
        for pause in (0, TWICE):
            await asyncio.sleep(pause)
            if await self._look(0) != 'open':
                return
        self.network = 'open'
        self._service.sites.clear()             # What did not open under the limits may open now.
        if self.way == 'own' and not self._service.connection.settings['chain']:
            self._detour = False                # A key that works under limits is the ordinary way already.
            return
        self._single = True                     # The way back leads to one server or to none, not to the pair.
        try:
            # Not the way without a server: the present one hides the address and works.
            for way in ('own', 'public') if self._consent else ('own',):
                if way != self.way and await self._prefer(way):
                    self._detour = False
                    return self._service.event('whitelist_off')
        finally:
            for task in self._ready.values():
                task.cancel()
            self._ready = {}
        self._peek = time.monotonic() + NO_RETURN

    async def _prefer(self, way):
        """Change over to a better way while the present one works. False when it does not open everything."""
        connection, hid = self._service.connection, self._hides
        before = connection.settings
        if hid and way == 'own' and all(map(self._at_home, self._keys())):
            return False                        # It would open the address of the person to every site.
        try:
            with self._service.sites.aside():
                await self._connect(way, await getattr(self, '_step_' + way)())
                if hid and await self._measure() is False:
                    raise UnblockError('address_visible')
        except (UnblockError, _Skip):
            connection.code = None
            if connection.settings is not before and connection.settings != before:
                self.lost()                     # It opened in the test and not in use. The ladder goes on.
            return False
        connection.code, self.way = None, way
        self.steps = [dict(way=item, state='chosen' if item == way else 'skipped', code=None) for item in self._order()]
        self._remember(way)
        return True

    async def _prefer_own(self):
        """A key of the person has appeared. It takes over from a stranger's server if it opens everything."""
        self._single = self.network != 'limited'        # Two servers are a detour where one is enough.
        await self._prefer('own')


async def _surely(work):
    """Finish a step that puts something back. A cancellation meanwhile is not lost: it is raised after that."""
    task, cancelled = asyncio.ensure_future(work), False
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            cancelled = True
    if not task.cancelled() and task.exception():
        report(task.exception(), 'auto')
    if cancelled:
        raise asyncio.CancelledError


def _tuned(settings):
    """To hide the address everything has to go through the server, not only the listed sites."""
    hidden = settings['hide_address'] or bool(settings['country'])      # Another country is another address.
    return {**settings, 'hide_address': hidden, 'mode': 'all' if hidden and settings['mode'] == 'blocked' else settings['mode']}


def _rows(order=WAYS):
    return [dict(way=way, state='waiting', code=None) for way in order]


@job('auto.start', key='auto', allow_public=(bool, None), remember=(bool, True), must_open=(list, None),
     system_proxy=(bool, None), device=(bool, None), kill_switch=(bool, None), hide_address=(bool, None),
     country=(str, None))
async def auto_start(service, job, remember, **changes):
    """Connect without a key. `allow_public` is the yes to servers and proxies of strangers, and is saved as such.

    The component is installed when it is missing: the button says its size. With `hide_address` only a way
    counts that shows the sites another address, also where nothing is blocked.
    """
    changes = given(changes)
    if 'must_open' in changes:
        changes['must_open'] = service.sites.clean(changes['must_open'])
    if not remember and 'system_proxy' not in {**service.private.get('options', {}), **changes}:
        changes['system_proxy'] = False
    if 'country' in changes:
        changes['country'] = clean(changes['country'])
    if remember:
        await blocking(service.save_options, {**changes, 'auto': True})
        service.private.set(auto_asked=True)
    return await service.auto.work(job, {**service.options(), **changes})


@job('reserve.refresh', key='reserve')
async def reserve_refresh(service, job):
    """Live public servers for a day when nothing can be downloaded. Alive is all that is known of them."""
    agreed(service.options()['allow_public'])
    return await service.reserve.refresh(job)
