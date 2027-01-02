"""A TV or a console goes online through this computer: the service behind the card in "Other devices".

Two ways, and nothing of either happens before the person has started it:

* `everything`: the whole computer is behind the VPN, and its system passes the packets of the chosen devices into it, see
  `unblock.connection.elevated_home`. Games and voice work too. The VPN may end, pause, come back or change its server: until
  it works again the devices have no internet, and then they get it back by themselves.
* `web`: pages and video. An ordinary program answers here on the ports 53, 80 and 443 and sends what comes through the
  fixed port of an own server, see `desktop`. It needs neither rights nor the VPN for the whole computer.

The choice is remembered, the start is not: after the application has ended, the devices wait for the next press. What hides
the address of this computer is stronger than both ways, and a network that is not a home never gets a gateway.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import sys
import time

from proxy_workbench.gateway import lan
from proxy_workbench.unblock.connection import elevated_home, nearby
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.jobs import action, blocking, job, report
from proxy_workbench.unblock.service.tools import Tool
from proxy_workbench.unblock.servers.portmap import default_gateways
from proxy_workbench.unblock.sharing import handoff_page, share_page
from . import desktop, discovery


EVERYTHING, WEB = 'everything', 'web'
NAME = 'home_gateway'                   # Of the tool, of the saved choice and of the actions.
LOOK = 2.0                              # Seconds between two looks at the way of the devices.
BLANK = 5                               # Looks in a row that see no router, before this may be another network.
RARELY = 30.0                           # Seconds between two looks at IPv6, which a router can begin to give out any day.
#: The devices ask this address for names. Nothing goes there: the VPN of this computer answers such questions itself.
DNS = '1.1.1.1'
PORTS = (53, 80, 443)


def homes():
    """[(own address, card)] of the home networks of this computer. The first one leads to the internet."""
    cards, found = lan.interfaces(), []
    for row in share_page.addresses():
        card = cards.get(row['host'])
        if card and share_page._is_home(row['host']) and not share_page._VIRTUAL.search(card.name):
            found.append((row['host'], card))
    return found


def _inside(card, *addresses):
    """Whether all of these are addresses of the network of this card."""
    with suppress(ValueError):
        network = ipaddress.IPv4Network(card.network)
        return all(ipaddress.IPv4Address(item) in network for item in addresses)
    return False


def home(devices=()):
    """(own address, card) of the home network with these devices, else of the first one, or (None, None)."""
    found = homes()
    return next((row for row in found if _inside(row[1], *devices)), found[0] if found else (None, None))


def numbers(own, card, device, mode):
    """What a person types into the device. Raises `ValueError` for an address that cannot be its own."""
    network, address = ipaddress.IPv4Network(card.network), ipaddress.IPv4Address(device)
    if (str(address) != device or address not in network
            or address in (network.network_address, network.broadcast_address, ipaddress.IPv4Address(own))):
        raise ValueError
    return dict(address=device, mask=str(network.netmask), gateway=own, dns=own if mode == WEB else DNS)


def own_servers(service):
    """Encrypted servers of the person. Only they get a fixed port. A locked vault shows none of them."""
    try:
        rows = list(service.entries())
    except UnblockError:
        return []
    return [dict(id=public['id'], name=public.get('name') or public['id']) for entry, public in rows
            if entry.enabled and entry.node.source == 'personal'
            and (entry.node.kind == 'wireguard' or public.get('security') in ('tls', 'reality'))]


class Manager:
    """One service has one gateway. Everything here runs in its loop, and the system is asked in threads."""

    def __init__(self, service):
        self._service, self._turn = service, asyncio.Lock()
        self._task, self._gateway, self._lent = None, None, False
        self._clear()

    def _clear(self):
        self.on, self.mode, self.devices, self.server = False, None, (), None
        self.own = self.card = self.sign = None
        self.strangers, self.open, self.reason, self.ipv6_off, self.ipv6 = False, False, '', False, False
        self._seen, self._read, self._past = {}, {}, {}
        self._blank, self._shared, self._due, self._ours = 0, 0, 0.0, False     # The last one: our way is there, open or not.

    # What the page shows

    def status(self):
        """Answers at once: everything that takes time is in `discover` and in the watch."""
        connection, saved = self._service.connection, self._service.private.get(NAME) or {}
        # Another thread asks this while the loop may be ending it.
        on, own, card, mode, gateway = self.on, self.own, self.card, self.mode, self._gateway
        devices, seen, past = self.devices, (dict(gateway.seen) if gateway else dict(self._seen)), set(self._past)
        on = on and card is not None
        rows = []
        for device in devices if on else ():
            at = seen.get(device)
            rows.append(dict(numbers(own, card, device, mode), past=at is None and device in past,
                             seen=None if at is None else max(0, int(time.monotonic() - at))))
        return dict(on=on, mode=mode, open=self.open, reason=self.reason, devices=rows, server=self.server, ipv6=self.ipv6,
                    everything=elevated_home.supported(), web=sys.platform != 'linux', captured=connection.captured(),
                    protected=bool(nearby._protected(self._service)), strangers=self._strangers(),
                    servers=own_servers(self._service),
                    saved={key: saved.get(key) for key in ('mode', 'devices', 'server')} if type(saved) is dict else {})

    def _strangers(self):
        connection = self._service.connection
        return connection.captured() and bool((connection.settings or {}).get('allow_public'))

    def discover(self, stopped):
        """Who is in the home networks. Asks the table of neighbours, and the devices themselves with one question.

        In a network of strangers nobody is asked and nobody is shown.
        """
        places, found, issues = homes(), {}, []
        if not places:
            return dict(devices=[], issues=[dict(code='no_home_network')])
        others = {default_gateways().get(4), *(own for own, _ in places)}
        for own, card in places:
            if strange := self._network_issues(own, card):
                issues += strange
                continue
            for row in discovery.discover_devices(own, card.network, card.name, probe_lan=True, stopped=stopped):
                if row['address'] not in others:
                    found.setdefault(row['address'], row)
        return dict(devices=list(found.values()), issues=issues if len(issues) == len(places) else [])

    @staticmethod
    def _network_issues(own, card):
        found = handoff_page.network_state(own, card.network, card.name)
        return [dict(code='foreign_wifi', reasons=found['reasons'])] if found['kind'] == 'public' else []

    # The start

    def _hindrances(self, own, card, devices, mode, server, ipv6_off, accept):
        """Everything that speaks against the start, each with a text of its own on the page. Blocks."""
        if own is None:
            return [dict(code='no_home_network')]
        issues = self._network_issues(own, card)
        router, mine = default_gateways().get(4), lan.interfaces()
        for device in devices:
            try:
                numbers(own, card, device, mode)
                if device == router:
                    issues.append(dict(code='device_is_router'))
                elif device in mine:
                    raise ValueError
            except ValueError:
                issues.append(dict(code='invalid_device'))
        if not devices:
            issues.append(dict(code='invalid_device'))
        elif len(devices) > elevated_home.MAX_DEVICES:
            issues.append(dict(code='too_many_devices'))
        # The router tells a device about IPv6 by itself, and that way does not lead through this computer.
        if not ipv6_off and discovery.check_ipv6_on(card):
            issues.append(dict(code='ipv6_enabled'))
        if nearby._protected(self._service):
            issues.append(dict(code='protected'))
        elif mode == EVERYTHING:
            issues += self._vpn_issues(accept)
        else:
            issues += self._web_issues(card, own, server)
        return issues

    def _vpn_issues(self, accept):
        connection = self._service.connection
        if not elevated_home.supported():
            return [dict(code='system')]
        if not connection.captured() or not connection.steady() or self._direct():
            return [dict(code='vpn_needed')]
        if (connection.settings or {}).get('without_server'):
            return [dict(code='vpn_needed')]
        if connection._card and elevated_home.past(connection._card):
            return [dict(code='only_programs')]
        if not (connection._card and connection._card.direct_private):
            return [dict(code='home_closed')]
        return [dict(code='stranger_server')] if self._strangers() and not accept else []

    def _direct(self):
        """Whether the core leads everything past the servers: in a pause, and when an ordinary connection has lost them all."""
        session = self._service.connection.session
        return session is not None and bool(session.paused or session.forsaken or session.state()['direct'])

    def _web_issues(self, card, own, server):
        if sys.platform == 'linux':
            return [dict(code='system')]
        if self._service.connection.captured():
            return [dict(code='use_everything')]
        if server not in {row['id'] for row in own_servers(self._service)}:
            return [dict(code='no_server')]
        try:
            if desktop._forwarding(card):
                return [dict(code='forwarding_on')]
        except (OSError, AttributeError):       # Not known is not closed.
            return [dict(code='forwarding_on')]
        ports = discovery.check_ports_free(own, PORTS, card=card)
        return [dict(code=code, ports=ports[key]) for code, key in (('port_taken', 'taken'), ('needs_rights', 'needs_rights'))
                if ports[key]]

    async def start(self, devices, *, mode, server=None, ipv6_off=False, accept_strangers=False):
        if mode not in (EVERYTHING, WEB):
            raise UnblockError('invalid_mode')
        devices = tuple(dict.fromkeys(item.strip() for item in devices if type(item) is str and item.strip()))
        async with self._turn:
            await self._end()
            own, card = await blocking(home, devices)
            issues = await blocking(self._hindrances, own, card, devices, mode, server, ipv6_off, accept_strangers)
            if issues:
                return dict(started=False, issues=issues)
            self.own, self.card, self.devices, self.mode, self.server = own, card, devices, mode, server
            self.strangers, self.ipv6_off = bool(accept_strangers), bool(ipv6_off)
            self.sign = None if await blocking(self._elsewhere) else await blocking(self._sign)
            try:
                if mode == EVERYTHING:
                    await self._ask('home.open', host=own, devices=list(devices))
                else:
                    await self._open_pages()
            except (UnblockError, OSError) as exc:
                await self._end()
                if mode == WEB and isinstance(exc, UnblockError):
                    raise                       # Such as a component that is not here yet. The page knows these words.
                code = 'forwarding_on' if getattr(exc, 'detail', None) == 'forwarding' else (
                    'vpn_needed' if getattr(exc, 'code', '') == 'controller_unavailable' else 'failed')
                return dict(started=False, issues=[dict(code=code)])
            self.on = self.open = True
            saved_server = server if mode == WEB else (self._service.private.get(NAME) or {}).get('server')
            self._service.private.set(**{NAME: dict(mode=mode, devices=list(devices), server=saved_server)})
            await self._service.hold(NAME, Tool(view=self.status, close=self.stop))
            self._task = asyncio.create_task(self._watch())
            return dict(started=True, issues=[])

    async def _ask(self, op, **fields):
        session = self._service.connection.session
        device = getattr(session, '_device', None)
        if device is None:
            raise UnblockError('controller_unavailable')
        answer = await blocking(device.request, op, **fields)
        if op == 'home.open' and answer.get('open') is not True:
            raise UnblockError('controller_unavailable')
        return answer

    def _sign(self):
        """The network by its router, or None when that one tells nothing."""
        place = self._service.strange.read()
        return place.sign if place.snapshot is not None else None

    def _elsewhere(self):
        """Whether the way to the internet leads through another card. Its router tells nothing about the home network then."""
        router = default_gateways().get(4)
        return router is not None and not _inside(self.card, router)

    async def _open_pages(self):
        self._lent = True
        row = await blocking(self._service.many.ports.lend, self.server)
        if not await blocking(self._served, row['port']):
            raise UnblockError('no_working_node')
        self._gateway = desktop.Gateway(desktop.Home(self.own, self.devices, row['port']))
        await self._gateway.open()

    def _served(self, port):
        """Whether the fixed port leads to the chosen server. It has a core of its own and no other way out, so whatever the
        connection of this computer does meanwhile changes nothing for it."""
        return self.server in {row['id'] for row in own_servers(self._service)} and any(
            (row['id'], row['port'], row['state']) == (self.server, port, 'on') for row in self._service.many.ports.view()['rows'])

    # While it runs

    async def _watch(self):
        while self.on:
            await asyncio.sleep(LOOK if self.mode == EVERYTHING else 1.0)
            async with self._turn:
                if not self.on:
                    return
                try:
                    reason = await (self._look_everything() if self.mode == EVERYTHING else self._look_pages())
                except Exception as exc:
                    report(exc, 'home_gateway.watch')
                    reason = 'failed'
                if reason and self.mode == WEB:
                    # The ports belong to other programs again. What was told on the page stays there.
                    await self._end(task=False)
                    self.reason = reason
                    return
                self.reason = reason
                self.open = not reason
                with suppress(OSError, AttributeError):   # Two lines of the page depend on it, and nothing else.
                    await self._look_around()

    async def _look_around(self):
        """What a person has to know, although nothing here can be closed for it: IPv6 past this computer, and another program
        that lets the system pass packets on while our way is closed."""
        if self.card is None:
            return
        now = time.monotonic()
        if now >= self._due:
            self._due = now + RARELY
            self.ipv6 = not self.ipv6_off and await blocking(discovery.check_ipv6_on, self.card)
        if self.mode == EVERYTHING:
            # Our own permission can still be there for a moment.
            passing = not self._ours and await blocking(desktop._forwarding, self.card)
            self._shared = self._shared + 1 if passing else 0
            if self._shared > 2:
                self.reason, self.open = 'forwarding_on', False

    async def _same_network(self):
        card = (await blocking(lan.interfaces)).get(self.own)
        # The rest of the marker of a card changes with every route, also with one that is not of this network.
        if card is None or (card.name, card.network, card.marker[0]) != (self.card.name, self.card.network, self.card.marker[0]):
            return False
        sign = await blocking(self._sign)
        if sign is not None and sign == self.sign:
            self._blank = 0
            return True
        if await blocking(self._elsewhere):     # A cable to another network, for example. This one is still there.
            self._blank = 0
            return True
        if self.sign is None:                   # Nobody knew the router at the start.
            self.sign = sign
            return True
        self._blank = self._blank + 1 if sign is None else 0    # The system forgets the router for a moment now and then.
        return 0 < self._blank < BLANK

    async def _look_everything(self):
        """Why the devices have no way at this moment, or an empty text. Opens it as soon as nothing speaks against it."""
        connection, self._ours = self._service.connection, False
        if not connection.captured():           # The session is over, and its end has closed the way.
            return 'vpn_needed'
        if nearby._protected(self._service):
            reason = 'protected'
        elif (connection.settings or {}).get('without_server') or self._direct():
            reason = 'vpn_needed'
        elif connection._card and elevated_home.past(connection._card):
            reason = 'only_programs'
        elif not (connection._card and connection._card.direct_private):
            reason = 'home_closed'
        elif self._strangers() and not self.strangers:
            reason = 'stranger_server'
        elif not await self._same_network():
            reason = 'other_network'
        else:
            try:
                answer = await self._ask('home.look')
                if not answer.get('known'):
                    answer = await self._ask('home.open', host=self.own, devices=list(self.devices))
            except UnblockError as exc:
                return 'forwarding_on' if exc.detail == 'forwarding' else 'vpn_needed' if (
                    exc.code == 'controller_unavailable') else 'failed'
            self._ours = bool(answer.get('known') or answer.get('open'))
            # While the server changes, the way stays: the core refuses what it cannot send.
            if not answer.get('open') or not connection.steady():
                return 'vpn_needed'
            with suppress(UnblockError):        # Only the line "last seen" depends on it.
                await blocking(self._notice_traffic)
            return ''
        with suppress(UnblockError):            # The VPN can work and must not carry them all the same.
            await self._ask('home.close')
        return reason

    def _notice_traffic(self):
        """Who has received something through the VPN since the last look, and who only past it, as the rules of the person for
        sites want it: by the connections of the core itself."""
        core = getattr(self._service.connection.session, '_core', None)
        found, past = core.controller.received(self.devices) if core is not None else ({}, {})
        for device, now in found.items():
            if now != self._read.get(device):
                self._seen[device] = time.monotonic()
        self._read, self._past = found, {**self._past, **past}

    async def _look_pages(self):
        if nearby._protected(self._service):
            return 'protected'
        if not await self._same_network():
            return 'other_network'
        if self._service.connection.captured():
            return 'use_everything'             # The other way carries the games too, and two of them only hinder each other.
        try:
            if await blocking(desktop._forwarding, self.card):
                return 'forwarding_on'
        except (OSError, AttributeError):       # Not known is not closed.
            return 'forwarding_on'
        if not await blocking(self._served, self._gateway.home.port):
            return 'server_gone'
        self._gateway.questions.expire()
        return ''

    # The end

    async def stop(self):
        """Everything on this computer is as before. The devices need their own settings back, and the page says so.

        `passing`: another program has begun to let the system pass packets on meanwhile, so they have a way past the VPN.
        """
        async with self._turn:
            card = self.card if self.mode == EVERYTHING else None
            await self._end()
            passing = False
            with suppress(OSError, AttributeError):
                passing = card is not None and await blocking(desktop._forwarding, card)
        return dict(stopped=True, passing=passing)

    async def _end(self, task=True):
        self._service.tools.pop(NAME, None)     # First: whoever registers the next one would close this and wait for ever.
        watch, self._task = self._task, None
        if task and watch is not None and watch is not asyncio.current_task():
            watch.cancel()
            with suppress(asyncio.CancelledError):
                await watch
        gateway, self._gateway = self._gateway, None
        if gateway is not None:
            await gateway.close()
        elif self.mode == EVERYTHING:
            with suppress(UnblockError):
                await self._ask('home.close')
        lent, self._lent = self._lent, False
        if lent:
            with suppress(UnblockError):
                await blocking(self._service.many.ports.give_back)
        self._clear()


def manager(service):
    found = getattr(service, '_home_gateway', None)
    if found is None:
        found = service._home_gateway = Manager(service)
    return found


@action('home_gateway.status')
def home_gateway_status(service):
    return manager(service).status()


@job('home_gateway.discover', key=NAME, wait=True)
async def home_gateway_discover(service, job):
    return await blocking(manager(service).discover, job.stopped)


@job('home_gateway.start', key=NAME, wait=True, devices=list, mode=str, server=(str, None), ipv6_off=(bool, False),
     accept_strangers=(bool, False))
async def home_gateway_start(service, job, devices, mode, server, ipv6_off, accept_strangers):
    return await manager(service).start(devices, mode=mode, server=server, ipv6_off=ipv6_off,
                                        accept_strangers=accept_strangers)


@job('home_gateway.stop', key=NAME, wait=True)
async def home_gateway_stop(service, job):
    return await manager(service).stop()
