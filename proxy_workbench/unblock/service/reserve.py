"""The reserve for a network that lets only approved sites through: public servers collected while it is open."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import json
import time

from ..nodes.model import MAX_NODES, Node, UnblockError
from ..nodes.store import _patiently
from .afterwards import Afterwards
from .jobs import blocking


RESERVE_SOURCES = ('igareck-ru-whitelist', 'zieng2-ru-whitelist', 'myappvpn-mobile', 'linspisok-lte', 'igareck-ru-mobile')
RESERVE_SIZE, DAY = 200, 86400


def _likely(nodes):
    """The nodes in the order in which they may pass under an approved list, and the keys at approved addresses.

    The address decides, then the TLS name and the port. Lists err by whole subnets, and a test has only seconds,
    so the best node of every subnet comes before the second one of any.
    """
    from ..ways import whitelist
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
    from ..ways.desync import Resolver
    from ..ways.whitelist_relay import through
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
        self._due, self._packed = 0.0, None
        self._afterwards = Afterwards(service)

    def _read(self, sure=False):
        """The saved document and its rows as (node, approved). `sure` waits for a file that is held, before it is changed.

        Windows refuses a file that is being replaced at this moment. That does not make it empty: a reserve that seems to
        have gone would end the connection that goes through it.
        """
        try:
            info = self.path.stat()
            stamp = info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            return {}, ()
        if self._cache[0] != stamp:
            body, rows = {}, []
            try:
                data = _patiently(self.path.read_bytes) if sure else self.path.read_bytes()
            except OSError:
                if sure:
                    raise UnblockError('storage_failed') from None
                return self._cache[1]           # What was read last. Nothing is remembered, so the next look reads.
            with suppress(ValueError, KeyError, TypeError):
                body = json.loads(data)
                for row in body['nodes'][:MAX_NODES]:
                    with suppress(UnblockError):
                        rows.append((Node.build(row['options'], row['name'], 'public'), row.get('approved') is True))
            self._cache = stamp, (body if type(body) is dict else {}, tuple(rows))
        return self._cache[1]

    def nodes(self, *, packed=False):
        """In the order to try them. `packed` adds the public servers that came with the application, until the first
        collection. Nobody has tested those, so they are for a search here and never for somebody else.
        """
        body, rows = self._read()
        nodes = [node for node, _ in rows]
        if packed and not body.get('checked_at'):
            if self._packed is None:
                from ..nodes import seed
                self._packed = _likely(seed.nodes(limited=True))[0]
            known = {node.key for node in nodes}
            nodes += [node for node in self._packed if node.key not in known]
        return [node for node in nodes if not self._service.guard.bad(node)]    # Neither here nor for somebody else.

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
        from ..servers.portmap import save_private
        if worked is None:
            self._read(sure=True)
            worked = self._worked()
        (rows, approved), known = _likely(nodes), set(worked)
        rows = sorted(rows, key=lambda node: (node.key not in approved, node.key[:16] not in known))[:RESERVE_SIZE]
        self._service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        save_private(self.path, dict(checked_at=int(at), worked=worked[-RESERVE_SIZE:], nodes=[
            dict(name=node.name, options=node.options, approved=node.key in approved) for node in rows]))

    def mark(self, ident):
        """This server has carried a connection. It goes before the unknown ones from now on. Blocks."""
        self._read(sure=True)
        nodes, worked = self.nodes(), self._worked()
        found = next((node for node in self.nodes(packed=True) if node.key[:16] == ident), None)
        if ident not in worked and found is not None:
            nodes += [found] if all(node.key != found.key for node in nodes) else []
            self.save(nodes, self._read()[0].get('checked_at') or 0, [*worked, ident])

    def merge(self, nodes, at, *, first=False):
        """Take servers from a hand-off file. What is here already stays. Returns the number of new ones that were kept.

        With `first` they come from a list of the time `at`. Is that later than the reserve, a full one keeps them and lets old
        ones go. Servers that were tested here after that list stay.
        """
        body, rows = self._read(sure=True)
        first = first and at > (body.get('checked_at') or 0)
        mine = [node for node, _ in rows]
        known = {node.key for node in mine}
        fresh = [node for node in nodes if node.source == 'public' and node.key not in known]
        if fresh:
            self.save([*fresh, *mine] if first else [*mine, *fresh], body.get('checked_at') or at)
            kept = {node.key for node, _ in self._read(sure=True)[1]}
            return sum(node.key in kept for node in fresh)
        return 0

    async def refresh(self, job=None, *, strict=False):
        """Collect the lists made for such networks. Raises, and keeps the old reserve, when that is impossible.

        `strict` never goes past a connection. That is for the renewal that nobody has asked for.
        """
        from proxy_workbench.delivery import fallback_sources
        from ..connection import controller
        from ..nodes import public_nodes
        service = self._service
        if service.limits():
            raise UnblockError('whitelist_only')        # Nothing can be downloaded or judged in this network.
        with public_nodes.with_fallback(fallback_sources.list_backup_roots(service.data)):
            found = await public_nodes.collect(service.fetch(partial=True, strict=strict), consent=True, sources=RESERVE_SOURCES)
        fallback_sources.record_collected_lists(service.data, found.reports)
        if not found.nodes:
            raise UnblockError('public_sources_unavailable')
        nodes = service.shield.unseen(await _pinned(found.nodes))
        await blocking(service.shield.met.ask, nodes)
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
        """Whether a day (plus per-device jitter up to 30 min) has passed and the person still agrees."""
        service, now = self._service, time.time()
        if not service.reserve_wanted() or service.auto.running or time.monotonic() < self._due:
            return False
        settings = service.connection.settings if service.connection.session is not None else service.options()
        if settings.get('weak_link') or settings.get('strict_network'):
            return False
        at = (self.view() or {}).get('checked_at')
        from ..nodes import spread
        jitter = spread.jitter_seconds(service.spread_seed(), 'reserve', spread.JITTER_SECONDS)
        return at is None or not 0 <= now - at < DAY + jitter

    def _may_update_seeds(self):
        service, connection = self._service, self._service.connection
        if (service._closed or not service.reserve_wanted() or service.restoring or service.coming
                or service.auto.running or service.limits() or connection.starting or connection.stopping):
            return False
        settings = connection.settings if connection.session is not None else service.options()
        if settings.get('weak_link') or settings.get('strict_network') or not settings.get('allow_public'):
            return False
        if connection.session is not None:
            return connection.steady() and not settings.get('without_server') and connection.view()['phase'] == 'connected'
        return not service.promise.closed_wish() and service.promise.back()

    async def keep(self):
        """The daily refresh of a running application. A failure is not an event: the old reserve is still there."""
        seeds_due = True
        while True:
            # One update per launch. Wait for saved consent and a permitted route, even on a first install.
            if seeds_due and self._may_update_seeds():
                from ..nodes import reliable

                session = self._service.connection.session

                def permitted():
                    return self._service.connection.session is session and self._may_update_seeds()

                with suppress(UnblockError, OSError):
                    await reliable.refresh(self._service.folder, self._service.fetch(strict=True), permitted)
                seeds_due = False
            for _ in range(6):
                await asyncio.sleep(10)
                with suppress(UnblockError, OSError):
                    await self._afterwards.tick()
            hidden = self._service.promise.hidden_wish()
            if hidden and self._service.connection.view()['phase'] != 'connected':
                continue        # The sites with the lists would see the address that has to stay hidden.
            if self.due() and not self._service.connection.captured():
                self._due = time.monotonic() + 3600
                with suppress(UnblockError):
                    await self.refresh(strict=hidden)
