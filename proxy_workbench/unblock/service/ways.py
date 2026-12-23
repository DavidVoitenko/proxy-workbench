"""The ways that come after everything faster: WARP in a disguise, and Tor with its bridges.

Each one has a yes of its own. For WARP that is the acceptance of Cloudflare's terms, and only the person gives it.
Tor costs a download, and a network can notice it. Both are prepared while there is an open network, because the
places from which they come are closed first: the registration at Cloudflare, the program and the bridges of Tor.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import partial
from pathlib import Path
import shutil
import threading
import time

from ..nodes.model import UnblockError
from .jobs import blocking
from .steps import BUDGET, LIMITED, _Skip, _surely
from .tools import through


#: Seconds for the download of Tor at its turn, and for the bridges after it. Meanwhile the page counts the bytes.
DOWNLOAD, ADVICE = 240.0, 45.0
#: Seconds for the bridges when Tor itself is here already. After that the common ones have to do.
NAMED = 15.0
#: An answer of the Tor Project about bridges is asked for again after this. An older one still helps where nobody answers.
FRESH, OLD = 3 * 86400, 60 * 86400
#: Addresses of WARP in one round, handshakes in a second and the wait for each of them.
ROUND, RATE, ANSWER = 24, 15.0, 1.2
#: How WARP hides its handshake: random packets before it, or the beginning of an ordinary QUIC connection as well.
DISGUISES = ('junk', 'quic', 'plain')
#: Between two attempts to get ready in the background.
AGAIN = 3600.0


# Tor -------------------------------------------------------------------------------------------------

async def get_tor(service, progress=lambda done, total: None):
    """The program and the bridges, so that Tor can start in a network that closes the way to both. Starts no Tor."""
    advice = asyncio.ensure_future(_advise(service))
    try:
        async with service.fetching:
            if not await blocking(_capable, service):
                await _download(service, progress)
        with suppress(TimeoutError):
            async with asyncio.timeout(ADVICE):
                if not await asyncio.shield(advice):        # Closed here as well. Tor Browser asks through a front.
                    await _advise(service, front=True)
    finally:
        advice.cancel()
        await _surely(asyncio.wait({advice}))


async def _download(service, progress):
    """The pinned bundle by any way that works now. A cancellation ends the download, and what has come stays."""
    from ..ways import desync, tor_bundle
    from .files import _detours
    halt, port = threading.Event(), service.connection.view()['port'] if through(service) else None

    def bytes_(done, total):
        if halt.is_set():
            raise UnblockError('cancelled')
        progress(done, total)

    def work():
        forms = list(dict.fromkeys((service.strategy(), *desync.DEFAULTS[::3])))[:2]
        with _detours(service, forms) as found:
            return tor_bundle.install(service.data, bytes_, tor_bundle.ways(found, port))
    try:
        await blocking(work)
    except asyncio.CancelledError:
        halt.set()
        raise
    service._tor = 0.0, False                   # The next question finds it.


def _capable(service):
    """Whether there is a Tor here with a program for bridges, the component or the person's own. Runs nothing."""
    from ..ways import tor, tor_bundle
    if tor_bundle.installed(service.data):      # An old version gives way in an open network and works until then.
        return tor_bundle.current(service.data) or service.limits() is not False
    return any(tor._programs(Path(path)) for path in tor.find()[:1])


def installation(service, path, approve, cancel, auto=False):
    """The Tor that was approved, still the same files, or the one the person starts for the first time.

    A program that has changed since then is not run until the person says so. In a search (`auto`) our own component
    stands in for a Tor that has changed or has no program for bridges.
    """
    from ..ways import tor, tor_bundle
    ours, failure = tor_bundle.installed(service.data) if path is None else None, None
    try:
        saved = service.private.get('tor')
        if saved and path is None and not approve:
            known = tor.Installation.from_dict(saved)
            if Path(known.path).is_file():
                known.verify()
                if known.transports or not (auto and ours):
                    return known
        if places := [path] if path else tor.find():
            found = tor.connect(places[0], cancel=cancel)
            service.private.set(tor=found.to_dict())
            if found.transports or not (auto and ours):
                return found
    except UnblockError as exc:
        if exc.code == 'cancelled' or ours is None or not auto and exc.code != 'tor_missing':
            raise
        failure = exc
    if ours is None:
        raise failure or UnblockError('tor_missing')
    return _component(service, ours, cancel)


def _component(service, path, cancel):
    from ..ways import tor
    saved = service.private.get('tor_component')
    try:
        if saved and saved.get('path') == str(path):
            known = tor.Installation.from_dict(saved)
            known.verify()
            return known
        found = tor.connect(path, cancel=cancel)
    except UnblockError as exc:
        if exc.code in ('tor_changed', 'tor_missing', 'invalid_tor_settings'):
            # An antivirus or a full disk has damaged our own copy. The next time a whole one is downloaded.
            shutil.rmtree(path.parent.parent, ignore_errors=True)
            service.private.forget('tor_component')
        raise
    service.private.set(tor_component=found.to_dict())
    return found


async def _advise(service, front=False):
    """Ask the Tor Project which bridges work in this country, once in some days. True when there is a fresh answer."""
    saved = service.private.get('tor_advice', {})
    if saved.get('place') == service.place() and 0 <= time.time() - saved.get('at', 0) < FRESH:
        return True
    country, proxy, cancel = _country(service), through(service), threading.Event()
    if proxy is not None and country is None:   # The service would answer for the country of the server.
        return False
    try:
        advice = await blocking(ask_bridges, service, country, proxy, cancel, front=front)
    except UnblockError:
        return False
    finally:
        cancel.set()
    with suppress(UnblockError):
        service.private.set(tor_advice=dict(at=int(time.time()), place=service.place(), country=advice.country, offers=[
            [bridge.line for bridge in offer.bridges] for offer in advice.offers]))
    return True


def _country(service):
    """Where the computer is, as Cloudflare saw it at the last look, or None."""
    found = service.auto.home
    return found.lower() if found else None


def ask_bridges(service, country, proxy, cancel, *, front=False, always=False, tools=None):
    """The advice for a country, directly or through a content network with the program of an installed Tor. Blocks.

    No offers mean that Tor works there without a bridge. With `always` the common bridges are named then. `tools` is
    the Tor that will use them: without it the answer may name bridges for which that one has no program.
    """
    from ..ways import tor_bridges
    kinds = (*tools.transports, 'vanilla') if tools else ()

    def ask(fetch):
        if always:
            return tor_bridges.recommend(fetch, country, kinds)
        try:
            return tor_bridges.settings(fetch, country)
        except UnblockError as exc:
            if exc.code not in ('moat_country_unknown', 'moat_no_transport'):
                raise
            return tor_bridges.defaults(fetch)
    if not front:
        return ask(tor_bridges.fetcher(proxy, 10))
    plugin = tools and tools.plugin('meek_lite') or installation(service, None, False, cancel, auto=True).plugin('meek_lite')
    if plugin is None:
        raise UnblockError('moat_unavailable')
    with tor_bridges.Front(plugin.path, plugin.sha256, cancel=cancel) as way:
        return ask(way.fetch)


def tor_rounds(service, found):
    """What to try with this Tor: [(transport, bridges)], the likely one first.

    A bridge hides Tor from the network. Without one Tor starts only where the Tor Project says that none is needed,
    or when the person's own Tor has no program for them. An answer for another country says nothing of the kind here.
    """
    from ..ways import tor_bridges, tor_bundle, tor_way
    advice, mine, asked = service.private.get('tor_advice', {}), [], []
    if not 0 <= time.time() - advice.get('at', 0) < OLD:
        advice = {}
    with suppress(UnblockError):
        mine = tor_way.grouped(tor_bridges.parse_many('\n'.join(service.private.get('bridges', ()))))
    for lines in advice.get('offers', ()):
        with suppress(UnblockError, TypeError):
            asked += tor_way.grouped(tor_bridges.parse_many('\n'.join(lines)))
    rounds = [row for row in tor_way.merged(mine, asked, tor_bundle.builtin(service.data, getattr(found, 'path', None)))
              if row[0] == tor_bridges.VANILLA or row[0] in found.transports]
    rounds = tor_way.first(rounds, service.passing.known('tor'))
    plain = (tor_bridges.VANILLA, ())
    here = advice.get('place') == service.place() or advice.get('country') and advice['country'] == _country(service)
    if here and not advice.get('offers') and not mine:
        return [plain, *rounds]
    return rounds or [plain]


# WARP ------------------------------------------------------------------------------------------------

def _shape(disguise):
    """The value of `amnezia` for the functions of `warp`."""
    from ..diagnosis import diagnose, diagnose_net
    if disguise == 'plain':
        return None
    if disguise == 'junk':
        return True
    packet = diagnose_net._initial(diagnose.NEUTRAL)[0]
    return dict(i1=f'<b 0x{packet.hex()}>')


def _server_proxy(service):
    """Loopback proxy of a running server connection, or None if not connected through a server."""
    view = service.connection.view()
    if view['phase'] != 'connected' or view['way'] in (None, 'without_server') or not view['port']:
        return None
    if view['current'] and view['current'].get('tool') == 'warp':
        return None
    return f'http://127.0.0.1:{view["port"]}'


async def warp_account(service, proxy=None):
    """The registration of this computer. A new one only after the yes to the terms, also through the bypass.

    When hiding the address or using sealed protection, registration never leaves this computer directly.
    """
    from ..ways import warp
    account, _ = await blocking(warp.pick_account, service.folder)
    if account is not None:
        return account
    if service.auto.wishes('use_warp') is not True:
        raise UnblockError('terms_required')
    strict = service.promise.hidden_wish()
    chosen = proxy or _server_proxy(service)
    if strict and chosen is None:
        raise UnblockError('shows_address')
    # Whoever ends the search meanwhile must not leave a registration that nobody can delete any more.
    return await asyncio.shield(_register(service, proxy=chosen, strict=strict))


async def _register(service, *, proxy=None, strict=False):
    from dataclasses import replace
    from ..ways import desync, warp
    path = service.folder / 'warp.json'
    async with service.registering:
        if (account := await blocking(warp.load, path)) is not None:
            return account                      # The quiet hour and a search have asked at the same time.
        account, via = await _new_account(service, warp, desync, proxy=proxy, strict=strict)
        account = replace(account, via_server=via)
        await blocking(warp.save, account, path)
        return account


async def _new_account(service, warp, desync, *, proxy=None, strict=False):
    async def register(target=None):
        return await warp.register(partial(warp.http_fetch, proxy=target, timeout=10.0), accept_terms=True)
    target = proxy if strict else (proxy or through(service))
    if strict:
        if target is None:
            raise UnblockError('shows_address')
        return await register(target), True
    try:
        return await register(target), bool(target)
    except UnblockError as exc:
        if exc.code not in ('warp_unreachable', 'warp_unavailable'):
            raise
        async with desync.Proxy(service.strategy()) as bypass:
            return await register(f'http://127.0.0.1:{bypass.port}'), False


class WarpSearch:
    """Addresses of WARP that answer a real handshake, one after another, with one disguise after another."""

    def __init__(self, service):
        self._service, self._found = service, []
        known = service.passing.known('warp')
        self._known = known if type(known) is list and len(known) == 3 and known[2] in DISGUISES else None
        first = self._known[2] if self._known else DISGUISES[0]
        order = (first, *(item for item in DISGUISES if item != first))
        # The four documented ports first, then those that answer where the documented ones are closed.
        self._plan = [(disguise, extended) for extended in (False, True) for disguise in order]

    async def next(self):
        """(address, disguise, node). Raises `warp_no_endpoint` when everything has been tried."""
        from ..ways import warp
        account = await warp_account(self._service)
        while not self._found:
            if self._known:
                host, port, disguise = self._known
                self._known, options = None, dict(endpoints=[(host, port)], wanted=1)
            elif self._plan:
                disguise, extended = self._plan.pop(0)
                options = dict(limit=ROUND, extended=extended, wanted=2)
            else:
                raise UnblockError('warp_no_endpoint')
            shape = _shape(disguise)
            with suppress(UnblockError):
                found = await warp.find_endpoints(account, amnezia=shape, rate=RATE, timeout=ANSWER, **options)
                self._found = [(endpoint, disguise, shape) for endpoint in found]
        endpoint, disguise, shape = self._found.pop(0)
        return endpoint, disguise, warp.node(account, endpoint, amnezia=shape)


# The steps -------------------------------------------------------------------------------------------

class FarWays:
    """The part of `Auto` for these two ways."""

    def about(self, way):
        """What the page says about a step that is no test of servers: its stage and how far it is, or None."""
        if way == 'tor':
            tool = self._service.tools.get('tor')
            if tool is None:
                done, total = self._tor_bytes
                return dict(stage='download', done=done, total=total) if total else dict(stage='prepare')
            if tool.node is None:
                return dict(stage='connect', done=tool.view().get('progress', 0), total=100)
        if way == 'warp' and self._service.warp is None:
            return dict(stage='search')
        return None

    def _bring_tor(self):
        """Prepare Tor beside the steps before it."""
        def count(done, total):
            self._tor_bytes = done, total
        self._tor_bytes = 0, 0
        return get_tor(self._service, count)

    def _seek_warp(self):
        self._warp = WarpSearch(self._service)
        return self._warp.next()

    async def _step_warp(self):
        """WARP in a disguise. Cloudflare sees who asks and may tell its own sites, so it never hides the address."""
        if not self._settings['use_warp']:
            raise _Skip('warp_not_allowed')
        if self._settings['hide_address'] or self._hid:
            raise _Skip('address_visible')
        if self.network == 'limited':
            raise _Skip('whitelist_only')
        if getattr(self._service.recent(), 'udp', None) == 'closed':
            raise _Skip('quic_blocked')         # All of its traffic is UDP.
        service, end = self._service, time.monotonic() + BUDGET['warp']
        self._prepare(['warp'])
        good = False
        try:
            while True:
                address, disguise, node = await self._wait('warp', max(5.0, end - time.monotonic()))
                service.warp = node
                try:
                    found = await self._test('warp', 10.0)
                    service.passing.note(warp=[address.host, address.port, disguise])
                    good = True
                    return found
                except UnblockError as exc:     # A handshake is not yet a connection.
                    if exc.code in ('core_missing', 'core_crashed') or time.monotonic() > end:
                        raise
                service.warp = None
                self._ready['warp'] = asyncio.ensure_future(self._warp.next())
        finally:
            if not good:
                service.warp = None

    async def _step_tor(self):
        """Tor, the one of the person or the component. It is not started in advance: a connection to it can be noticed."""
        from . import programs as service_programs
        service, country = self._service, self._settings['country'] or None
        if self.shielded and (dead := service.tools.get('tor')) is not None and dead.node is not None and (
                dead.view().get('status') in ('failed', 'off')):
            await service.drop('tor')           # Its program has ended, and nothing else may take over at this level.
        mine, began, good = 'tor' not in service.tools, None, False
        if country and not mine:
            raise _Skip('other_country')        # It runs already, and its exits are anywhere.
        if mine and self._settings['use_tor']:
            await self._tor_ready()
        if mine and not service.tor_available():
            raise _Skip('tor_missing' if self._settings['use_tor'] or self.shielded else 'tor_not_allowed')
        # Under limits hardly any bridge can be reached. Those that the person has chosen get their whole time.
        limit = 2 * LIMITED if self.network == 'limited' and not service.private.get('bridges') else BUDGET['tor']
        try:
            if mine:
                began = asyncio.ensure_future(blocking(
                    service_programs.tor_start, service, country=country, path=None, approve=False, bridges='auto'))
                await asyncio.shield(began)
            tool = service.tools.get('tor')
            async with asyncio.timeout(limit):
                while service.tools.get('tor') is tool and tool is not None and tool.node is None:
                    await asyncio.sleep(.2)
            if tool is None or tool.node is None:
                raise UnblockError(getattr(tool, 'holder', {}).get('code') or 'tor_failed')
            found = await self._through_tor(tool)
            good = True
            return found
        except TimeoutError:
            raise UnblockError('tor_bootstrap_timeout') from None
        finally:
            if mine and not good:               # Also after a cancellation, and when the start was still under way.
                await _surely(self._end_tor(began))

    async def _tor_ready(self):
        """Wait for the download, and a moment for the bridges when nobody has named any before."""
        self._prepare(['tor'])
        here = self._service.tor_available()
        if 'tor' in self._ready and not (here and self._service.private.get('tor_advice')):
            try:
                await self._wait('tor', NAMED if here else DOWNLOAD)
            except UnblockError:
                if not self._service.tor_available():
                    raise

    async def _through_tor(self, tool):
        """The sites through Tor. Many of them refuse one exit and let the next one in, so three have a try."""
        client = getattr(tool, 'holder', {}).get('client')
        for left in (2, 1, 0):
            try:
                return await self._test('tor', 30.0)
            except UnblockError as exc:
                if exc.code != 'sites_not_open' or not left or client is None:
                    raise
            await blocking(client.new_identity, wait=True)
            self._service.sites.again(tool.node)

    async def _end_tor(self, began):
        if began is not None:
            await asyncio.wait({began}, timeout=30)
            began.cancelled() or not began.done() or began.exception()
        await self._service.drop('tor')


# In advance ------------------------------------------------------------------------------------------

def wanted(service):
    """What the person has agreed to and is not here yet: names of `ready`."""
    from ..ways import tor_bundle, warp
    options, found = service.options(), []
    if options['use_tor'] and not (tor_bundle.current(service.data) or _capable(service)):
        found.append('tor')
    if options['use_warp'] and not any(path.exists() for path in warp.account_paths(service.folder)):
        if not service.promise.hidden_wish() or _server_proxy(service) is not None:
            found.append('warp')
    return found


async def ready(service, names):
    """Get these ways ready for a day on which the network closes the way to them."""
    for name in names:
        with suppress(UnblockError):
            await (get_tor(service) if name == 'tor' else warp_account(service))


async def keep(service):
    """The same for a running application: once an hour, while connected or in a network that nobody limits."""
    due = 0.0
    while True:
        await asyncio.sleep(20)
        if (time.monotonic() >= due and not service.auto.running and (through(service) or service.limits() is False)
                and (names := await blocking(wanted, service))):
            due = time.monotonic() + AGAIN
            await ready(service, names)
