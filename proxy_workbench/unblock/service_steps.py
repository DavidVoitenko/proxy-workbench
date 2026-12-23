"""The single steps of `service_auto`: how each way gets its servers and proves that every needed site opens.

A step returns the settings of its connection. `Skip` says that it cannot be tried here, an `UnblockError` that it
was tried in vain. Nothing is switched on in a step, and whoever cancels it ends everything that it has begun.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress

from .blocked_sites import BLOCKED, SITES, domains
from .model import UnblockError
from .service_connection import WITHOUT_SERVER, broken_promise
from .service_jobs import blocking, report


#: Seconds for the tests of one step. What the step needed to get ready ran before that, beside an earlier step.
BUDGET = dict(network=15.0, own=20.0, without_server=20.0, public=25.0, proxies=60.0, reserve=45.0, tor=60.0,
              double=90.0)
#: The same for public servers of one chosen country: most of them are silent, and nothing else will do.
COUNTRY = 60.0
#: Seconds of a search for proxies. What has been found by then is used.
SEARCH = 45
#: Under limits a step that needs a foreign address gets this long: somebody may be waiting at a bus stop.
LIMITED = 20.0
#: Seconds for the first public lists. After that the servers that came with the application are tried meanwhile.
LISTS = 5.0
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
        if reason := broken_promise(self._settings):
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
            self._service.private.set(desync=strategy.to_dict())
        sites.show(needed, dict.fromkeys(needed))
        return settings

    async def _bypass(self):
        """(strategy that opens every needed site or None, the sites as they were). Shows and saves nothing.

        All sites open and no strategy: nothing is closed here.
        """
        from .desync import DEFAULTS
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
        """Public servers that are saved already, then those that are downloaded meanwhile, the first lists first.

        Where no list arrives, the servers that came with the application are left. Nothing fresher is there then.
        """
        self._agreed()
        self._prepare(['public'])
        budget = self._budget('public')
        lists, ready = self._ready.get('public'), bool(self._usable(True, only='public'))
        if self._anew and lists is not None:
            ready = False                       # Those of one country alone cannot show which is the fastest of all.
        if not ready and lists is not None:
            # Under limits the reserve has just tried them.
            ready = not lists.done() if await self._first(lists) else not self._limits and await self._packed()
        if ready:
            with suppress(UnblockError):
                return await self._test('public', budget / 2, allow_public=True)
        try:
            await self._wait('public', 20)
        except UnblockError as exc:             # One dead list holds up all the others.
            if exc.code != 'timeout' or not self._early.is_set():
                raise
        return await self._test('public', budget, allow_public=True, nameless=True)

    def _budget(self, way):
        return COUNTRY if way == 'public' and self._settings['country'] else BUDGET[way]

    async def _first(self, lists):
        """Whether the servers of some lists have come. Waits a moment for them."""
        early = asyncio.ensure_future(self._early.wait())
        try:
            await asyncio.wait({lists, early}, timeout=LISTS, return_when=asyncio.FIRST_COMPLETED)
        finally:
            early.cancel()
        return self._early.is_set() or lists.done() and not lists.cancelled() and not lists.exception()

    async def _packed(self):
        """Save the public servers of the package. The first complete download takes their place."""
        from . import seed
        nodes = await blocking(seed.nodes)
        if nodes:
            await blocking(self._service.store.save_public, nodes, replace=False)
        return bool(nodes)

    async def _collect(self):
        """Read the lists. For a chosen country its next servers are taken from all of them."""
        from . import public_nodes, service_countries
        service, store, country = self._service, self._service.store, self._settings['country']
        pairs = self._settings['shield'] == 'two'
        near = self._settings['entry_country'] if pairs else ''
        stay = await blocking(service_countries.kept, service)

        def listed():
            # From here on the saved servers are mostly those of this country, or of all again.
            with suppress(UnblockError):
                service.private.set(listed=None if pairs else country or None)

        def portion():
            if not pairs:
                return service.lists.portion(country)
            # Both servers of a pair have a place of their own, and the first one is never where the second one is.
            return [*(service.lists.portion(country, LISTED_FOR_PAIRS // 2) if country else ()), *(
                service.lists.portion(near, LISTED_FOR_PAIRS // 2) if near else ()), *(
                () if country and near else service.lists.elsewhere({country, near}, LISTED_FOR_PAIRS))]

        async def early(nodes):
            await blocking(store.save_public, nodes, replace=False)
            if country:
                listed()
            self._early.set()

        async def there():
            await early(await blocking(portion))
        try:
            if country or near:
                await blocking(service_countries.known_places, service)
                await service.lists.read(there)
                nodes, complete = await blocking(portion), True
            else:
                away = await blocking(store.unwanted)
                found = await public_nodes.collect(service.fetch(partial=True), consent=True,
                                                   limit=LISTED_FOR_PAIRS if pairs else LISTED,
                                                   exclude=away, early=early)
                nodes, complete = found.nodes, found.complete
            await blocking(store.save_public, [*stay, *nodes], replace=complete)
            listed()
        finally:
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
        from . import service_proxies
        service, generation, country = self._service, self._generation, self._settings['country']
        _, usable, _ = await blocking(service.proxies.rows)
        if not any(not country or row.get('country') == country for row in usable):
            sites = self._settings['must_open'] or [SITES[2]]       # One that asks programs for nothing.
            await service_proxies.search(service, sites, country, 10,
                                         lambda: generation != self._generation, seconds=SEARCH)
        await service_proxies.take(service, None, 60, tested=False, country=country)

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
        if self.network == 'open':
            raise _Skip('not_needed')
        if not self._service.reserve.nodes(packed=True):
            raise UnblockError('reserve_empty')
        # The app knows the approved sites of one country. Elsewhere such a network looks as if there were none.
        return await self._test('reserve', LIMITED if self.network == 'offline' else BUDGET['reserve'],
                                allow_public=True)

    async def _step_tor(self):
        """The installed Tor. It is not started in advance: a connection to Tor can be noticed."""
        from .service_programs import tor_start
        service = self._service
        if not service.tor_available():
            raise _Skip('tor_missing')
        if self.shielded and (dead := service.tools.get('tor')) is not None and dead.node is not None and (
                dead.view().get('status') in ('failed', 'off')):
            await service.drop('tor')           # Its program has ended, and nothing else may take over at this level.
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
