"""The single steps of `service_auto`: how each way gets its servers and proves that every needed site opens.

A step returns the settings of its connection. `Skip` says that it cannot be tried here, an `UnblockError` that it
was tried in vain. Nothing is switched on in a step, and whoever cancels it ends everything that it has begun.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import time

from ..diagnosis.blocked_sites import BLOCKED, SITES, domains
from ..nodes.model import UnblockError
from . import afterwards
from .connection import WITHOUT_SERVER, broken_promise
from .jobs import blocking, report
from .rules import allowed


#: Seconds for the tests of one step. What the step needed to get ready ran before that, beside an earlier step.
BUDGET = dict(network=15.0, own=20.0, without_server=20.0, public=25.0, warp=45.0, proxies=60.0, reserve=45.0,
              tor=240.0, double=90.0, sealed=90.0)
#: The same for public servers of one chosen country: most of them are silent, and nothing else will do.
COUNTRY = 60.0
#: Seconds of a search for proxies. What has been found by then is used.
SEARCH = 45
#: Under limits a step that needs a foreign address gets this long: somebody may be waiting at a bus stop.
LIMITED = 20.0
#: Seconds for the first lists. On a cold start only an unranked package gives them a head start.
LISTS = 5.0
COLD_LISTS = .15
#: Seconds that the servers at hand have the line for themselves. The lists are a megabyte or more, and on a phone line
#: they took the time of the very test that made them needless. When nobody at hand works they begin at once.
LISTS_LATER = 3.0
#: With fewer saved servers than this some of the fresh selection are asked beside them. A quick start leaves only one.
LONELY = 3
#: Errors from one packed wave that only mean those servers did not open a site.
_PACKED_MISS = ('sites_not_open', 'no_nodes', 'address_visible', 'address_unknown', 'whitelist_only')
#: Public servers that are taken from the lists. With a choice of a country `Lists.portion` picks them.
LISTED = 600
#: For pairs: each server has one of two roles, and not every one can be the second.
LISTED_FOR_PAIRS = 2000


class _Skip(Exception):
    """This step cannot be tried here. The argument says why."""


class _Limited(Exception):
    """The look has just seen that only approved sites open, and this step needs others."""


async def _surely(work):
    """Finish a step that puts something back. A cancellation meanwhile is not lost: it is raised after that.

    Returns what the step returns, None after a fault.
    """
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
    return None if task.cancelled() or task.exception() else task.result()


class Steps:
    """The part of `Auto` that knows the ways one by one."""

    #: The download that somebody waits for already, and the signal to one that lets others go first, see `LISTS_LATER`.
    _lists_urgent = _lists_due = None

    async def _step_own(self):
        """The keys of the person, and beside them the own entry for limited networks when there is one.

        The entry leads through two servers, so it waits for the keys unless the limits are certain.
        """
        entry = None if self._single or self._settings.get('strict_network') else await self._entry()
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
        from .network import _wizard
        if not (self._service.folder / 'entry.json').exists():
            return None
        try:
            wizard = await blocking(_wizard, self._service)
            return wizard, *await blocking(wizard.connection)
        except UnblockError:                    # Not installed yet, or damaged: its own screen tells.
            return None

    async def _through_entry(self, entry):
        """One request through both servers, and the settings that lead the traffic there."""
        from ..servers import entry_wizard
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
        if reason := broken_promise(self._settings) or (None if self._service.promise.back() else 'address_visible'):
            raise _Skip(reason)                 # However well it opens the sites: they see who asks, or nothing guards.
        if self.network == 'limited':
            raise _Skip('whitelist_only')
        sites = self._service.sites
        needed = sites.ours(self._settings)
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
            self._service.keep_strategy(strategy)
        sites.show(needed, dict.fromkeys(needed))
        return settings

    async def _bypass(self):
        """(strategy that opens every needed site or None, the sites as they were). Shows and saves nothing.

        All sites open and no strategy: nothing is closed here.
        """
        from ..ways.desync import DEFAULTS
        service, busy = self._service, self._downloading
        needed = list(service.sites.ours(self._settings))

        async def probe(strategy):
            return service.sites.lenient(self._settings, await self.probe(strategy, needed))
        saved = service.strategy()
        order = [saved, *(item for item in DEFAULTS if item != saved)]
        chosen, found, opened = None, {}, False
        plain = asyncio.ensure_future(probe(None))
        self._ready['plain'] = plain            # Cancelled together with everything else.
        with suppress(TimeoutError):
            async with asyncio.timeout(BUDGET['without_server']):
                await asyncio.wait({plain}, timeout=3)      # A blocked site is silent for longer than that.
                for start in range(0, len(order), 4):
                    if plain.done() and not any(plain.result().values()):
                        break
                    part = order[start:start + 4]
                    rows = await asyncio.gather(*map(probe, part))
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
        from ..ways import desync
        from .sites import visits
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
        """Public servers that are saved already, then those that are downloaded meanwhile, the first lists first.

        Where no list arrives, the servers that came with the application are left. Nothing fresher is there then. And
        fresh is not alive: most of a public list is dead, and a network can close whole lists by address. So the servers of
        the package, tested before the release, get their turn after half of the time.
        """
        self._agreed()
        self._prepare(['public'])
        budget = self._budget('public')
        cold = self._plain_search() and self._service.connection.session is None
        package = cold                          # Whether the servers of the package still wait for their turn.
        lists, ready = self._ready.get('public'), bool(self._usable(True, only='public'))
        if self._anew and lists is not None:
            ready = False                       # Those of one country alone cannot show which is the fastest of all.
        if self._first_picks and lists is not None and not self._arrived(lists):
            # The first winner died at core start. The store has only that one, so try the rest of the wave.
            ready = False
        if not ready and lists is not None:
            from ..nodes import reliable, seed
            snapshot = await blocking(reliable.current, self._service.folder) if cold else None
            if not snapshot:
                await self._first(lists, cold=cold)
            if cold and not self._arrived(lists):
                starters = snapshot.nodes if snapshot else seed.general()
                if starters:
                    with suppress(UnblockError):
                        return await self._starters(starters, snapshot.alternates if snapshot else ())
            # Under limits the reserve has just tried them.
            ready = not lists.done() if self._arrived(lists) else not self.limits and await self._packed()
            package = package and self._arrived(lists)
        if ready:
            await self._company(lists)
            with suppress(UnblockError):
                return await self._test('public', budget / 2, allow_public=True)
            with suppress(UnblockError):        # Those of yesterday are silent, and the lists are on their way.
                return await self._selection(lists)
        try:
            await self._wait('public', 20)
        except UnblockError as exc:             # One dead list holds up all the others.
            if exc.code != 'timeout' or not self._early.is_set():
                if not self.limits and await self._saved_reserve():
                    with suppress(UnblockError):
                        return await self._test('public', budget / 2, allow_public=True)
                raise                           # The reason stays: after a timeout the lists get a second turn.
        if not package:
            return await self._test('public', budget, allow_public=True, nameless=True)
        begun = time.monotonic()
        try:
            return await self._test('public', budget / 2, allow_public=True, nameless=True)
        except UnblockError as exc:
            if exc.code not in ('sites_not_open', 'no_nodes'):
                raise
            failure, over = exc, time.monotonic() - begun < budget / 2      # Each of them had its turn.
        try:
            return await self._package(budget / 2)
        except UnblockError as exc:
            if exc.code not in _PACKED_MISS:
                raise
        if over:
            raise failure
        return await self._test('public', budget / 2, allow_public=True, nameless=True)

    async def _package(self, seconds):
        """The servers of the package, a small wave after the other. Only those that open the sites are saved.

        Where encrypted DNS is closed a single name holds up the whole wave, so those with an address of their own go first.
        """
        from ..connection.pins import dial_hosts
        from ..nodes import reliable, seed
        from ..nodes.options import literal
        parts, end = ([], []), time.monotonic() + seconds
        for node in await blocking(seed.general):
            parts[not all(map(literal, dial_hosts(node)))].append(node)
        for left in parts:
            while left and time.monotonic() < end:
                wave = reliable.first(left, self.home, self._service.spread_seed())
                left = [node for node in left if node not in wave]
                try:
                    return await self._starters(wave)
                except UnblockError as exc:
                    if exc.code not in _PACKED_MISS:
                        raise
        raise UnblockError('sites_not_open')

    def _budget(self, way):
        return COUNTRY if way == 'public' and self._settings['country'] else BUDGET[way]

    def _plain_search(self):
        """Whether any server will do: then a fresh selection is as good as the lists, and quicker."""
        settings = self._settings
        return not (self.limits or self.shielded or self._anew or settings['country'] or settings.get('weak_link')
                    or settings.get('two_paths') or settings['strategy'] != 'auto' or self._service.private.get('selected'))

    async def _company(self, lists):
        """The one saved server may have died overnight, and nobody should wait for its silence to hear of others."""
        if lists is None or self._arrived(lists) or not self._plain_search() or self._service.connection.session is not None:
            return
        from ..nodes import reliable
        saved = self._usable(True, only='public')
        if not 0 < len(saved) < LONELY:
            return
        if found := await blocking(reliable.current, self._service.folder):
            known = {node.key for node in saved}
            left = allowed(self._service, [node for node in found.nodes if node.key not in known], self._settings)
            some = reliable.first(left, self.home, self._service.spread_seed())[:LONELY]
            if some:
                await blocking(self._service.store.save_public, some, replace=False)

    async def _selection(self, lists):
        """The robot's fresh selection, without the servers that this search has looked at already."""
        from ..nodes import reliable
        if lists is None or self._arrived(lists) or not self._plain_search():
            raise UnblockError('no_nodes')
        found = await blocking(reliable.current, self._service.folder)
        left = [node for node in (*found.nodes, *found.alternates) if self._service.sites._recent(node) is None] if found else []
        if not left:
            raise UnblockError('no_nodes')
        return await self._starters(left)

    def _at_hand(self):
        """Whether there is probably somebody to try. Whoever finds out that there is not calls `_need_lists`."""
        from ..nodes import reliable, seed
        return (bool(self._usable(True, only='public')) or (self._service.folder / reliable.NAME).is_file()
                or seed.shortlist() is not None)

    async def _later(self):
        """Let the servers at hand go first."""
        self._lists_due = due = asyncio.Event()
        if self._lists_urgent is asyncio.current_task() or not self._plain_search() or not await blocking(self._at_hand):
            return
        with suppress(TimeoutError):
            async with asyncio.timeout(LISTS_LATER):
                await due.wait()

    def _need_lists(self):
        """Somebody waits for them. The download may not even have begun to let others go first."""
        self._lists_urgent = self._ready.get('public')
        if self._lists_due is not None:
            self._lists_due.set()

    async def _first(self, lists, *, cold=False):
        """Whether a public list arrived before the package is needed, including for pairs."""
        self._need_lists()
        early = asyncio.ensure_future(self._early.wait())
        try:
            timeout = min(COLD_LISTS, LISTS) if cold else LISTS
            await asyncio.wait({lists, early}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            early.cancel()
            await asyncio.gather(early, return_exceptions=True)
        return self._arrived(lists)

    def _arrived(self, lists):
        return self._early.is_set() or lists.done() and not lists.cancelled() and not lists.exception()

    async def _packed(self):
        """Save the public servers of the package. The first complete download takes their place."""
        from ..nodes import seed
        nodes = await blocking(seed.nodes)
        if nodes:
            await blocking(self._service.store.save_public, nodes, replace=False)
        return bool(nodes)

    async def _saved_reserve(self):
        """No list can be read here, and nothing else has worked. The reserve is still on the disk, perhaps out of a file from
        a USB stick. Its own step is for networks with an approved list, and there it has had its turn."""
        nodes = await blocking(self._service.reserve.nodes)
        if nodes:
            await blocking(self._service.store.save_public, nodes, replace=False)
        return bool(nodes)

    async def _collect(self):
        """Read the lists. For a chosen country its next servers are taken from all of them."""
        from ..nodes import public_nodes
        from . import countries as service_countries
        self._first_picks = ()
        await self._later()
        service, store, country = self._service, self._service.store, self._settings['country']
        pairs = self._settings['shield'] in ('two', 'sealed')
        near = self._settings['entry_country'] if pairs else ''

        def listed():
            # From here on the saved servers are mostly those of this country, or of all again.
            with suppress(UnblockError):
                service.private.set(listed=None if pairs else country or None)

        def portion():
            seed = service.spread_seed()
            if not pairs:
                return service.lists.portion(country, seed=seed)
            # Both servers of a pair have a place of their own, and the first one is never where the second one is.
            return [*(service.lists.portion(country, LISTED_FOR_PAIRS // 2, seed=seed) if country else ()), *(
                service.lists.portion(near, LISTED_FOR_PAIRS // 2, seed=seed) if near else ()), *(
                () if country and near else service.lists.elsewhere({country, near}, LISTED_FOR_PAIRS, seed=seed))]

        begun, recorded = time.monotonic(), False

        async def early(nodes):
            nonlocal recorded
            await blocking(store.save_public, nodes, replace=False)
            if country:
                listed()
            if not recorded:
                recorded = True
                self._phases.record('list_read', time.monotonic() - begun)
            self._early.set()

        async def there():
            await early(await blocking(portion))
        try:
            if country or near:
                await blocking(service_countries.known_places, service)
                await service.lists.read(there)
                for code in dict.fromkeys(filter(None, (country, near))):
                    if (await blocking(service.lists.left, code))[0] < service_countries.FEW_COUNTRY:
                        await service.lists.read_country(code, strict=self._settings['hide_address'])
                nodes, complete = await blocking(portion), True
            else:
                away = await blocking(service_countries._banned_keys, service)
                from proxy_workbench.delivery import fallback_sources
                from ..nodes import opens as opens_mod
                with (public_nodes.seeded(service.spread_seed()),
                      opens_mod.with_opens(service.opens),
                      public_nodes.with_fallback(fallback_sources.list_backup_roots(service.data))):
                    found = await public_nodes.collect(service.fetch(partial=True), consent=True,
                                                       limit=LISTED_FOR_PAIRS if pairs else LISTED,
                                                       exclude=away, early=early)
                fallback_sources.record_collected_lists(service.data, found.reports)
                nodes, complete = found.nodes, found.complete
            # A complete download between the first successful probe and core start must keep its winner.
            async with self._public_write:
                # A server from an early list may have been pinned while the rest was still downloading.
                stay = await blocking(service_countries.kept, service)
                await blocking(store.save_public, [*stay, *self._first_picks, *nodes], replace=complete)
            listed()
            if not (country or near or pairs):
                afterwards.read(service, nodes)
        finally:
            if not recorded:
                self._phases.record('list_read', time.monotonic() - begun)
            self._early.clear()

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
        from . import proxies as service_proxies
        service, generation, country = self._service, self._generation, self._settings['country']
        _, usable, _ = await blocking(service.proxies.rows)
        if not any(not country or row.get('country') == country for row in usable):
            sites = self._settings['must_open'] or [SITES[2]]       # One that asks programs for nothing.
            reserved = {**(self._settings.get('site_countries') or {}), **service.pins._expanded(service.pins.saved())}
            if reserved:
                from .sites import main_sites
                sites = list(main_sites(sites, reserved))
            await service_proxies.search(service, sites, country, 10,
                                         lambda: generation != self._generation, seconds=SEARCH)
        await service_proxies.take(service, None, 60, tested=False, country=country)

    async def _wait(self, way, seconds):
        """Wait for what `_prepare` has begun. In a limited network nothing was begun."""
        task = self._ready.get(way)
        if way == 'public':
            self._need_lists()
        if task is None:
            raise UnblockError('whitelist_only' if self.network == 'limited' else 'no_nodes')
        try:
            async with asyncio.timeout(seconds):
                return await asyncio.shield(task)
        except TimeoutError:
            raise UnblockError('timeout') from None

    async def _step_reserve(self):
        self._agreed()
        if self.network == 'open':
            raise _Skip('not_needed')
        if not self._service.reserve.nodes(packed=True):
            raise UnblockError('reserve_empty')
        # The app knows the approved sites of one country. Elsewhere such a network looks as if there were none.
        return await self._test('reserve', LIMITED if self.network == 'offline' else BUDGET['reserve'],
                                allow_public=True)
