"""A TV or a console goes online through this computer: the service behind the card in "Other devices".

Two ways, and nothing of either happens before the person has started it:

* `everything`: the whole computer is behind the VPN, and its system passes the packets of the chosen devices into it, see
  `unblock.connection.elevated_home`. Games and voice work too. The VPN may end, come back or change its server: until it
  works again the devices have no internet, and then they get it back by themselves.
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
#: The devices ask this address for names. Nothing goes there: the VPN of this computer answers such questions itself.
DNS = '1.1.1.1'
PORTS = (53, 80, 443)


def home():
    """(own address, card) in the home network, or (None, None)."""
    cards = lan.interfaces()
    for row in share_page.addresses():
        card = cards.get(row['host'])
        if card and share_page._is_home(row['host']) and not share_page._VIRTUAL.search(card.name):
            return row['host'], card
    return None, None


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
        self._task = self._gateway = self._added = None
        self._clear()

    def _clear(self):
        self.on, self.mode, self.devices, self.server = False, None, (), None
        self.own = self.card = self.sign = None
        self.strangers, self.open, self.reason = False, False, ''
        self._blank, self._seen, self._read = 0, {}, {}

    # What the page shows

    def status(self):
        """Answers at once: everything that takes time is in `discover` and in the watch."""
        connection, saved = self._service.connection, self._service.private.get(NAME) or {}
        # Another thread asks this while the loop may be ending it.
        on, own, card, mode, gateway, rows = self.on, self.own, self.card, self.mode, self._gateway, []
        on = on and card is not None
        for device in self.devices if on else ():
            at = (gateway.seen if gateway else self._seen).get(device)
            rows.append(dict(numbers(own, card, device, mode), seen=None if at is None else max(0, int(time.monotonic() - at))))
        return dict(on=on, mode=mode, open=self.open, reason=self.reason, devices=rows, server=self.server,
                    everything=elevated_home.supported(), web=sys.platform != 'linux', captured=connection.captured(),
                    protected=bool(nearby._protected(self._service)), strangers=self._strangers(),
                    servers=own_servers(self._service),
                    saved={key: saved.get(key) for key in ('mode', 'devices', 'server')} if type(saved) is dict else {})

    def _strangers(self):
        connection = self._service.connection
        return connection.captured() and bool((connection.settings or {}).get('allow_public'))

    def discover(self, stopped):
        """Who is in this home network. Asks the table of neighbours, and the devices themselves with one question."""
        own, card = home()
        if own is None:
            return dict(devices=[], issues=[dict(code='no_home_network')])
        router = default_gateways().get(4)
        found = [row for row in discovery.discover_devices(own, card.network, card.name, probe_lan=True, stopped=stopped)
                 if row['address'] != router]
        return dict(devices=found, issues=self._network_issues(own, card))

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
        router = default_gateways().get(4)
        for device in devices:
            try:
                numbers(own, card, device, mode)
                if device == router:
                    issues.append(dict(code='device_is_router'))
            except ValueError:
                issues.append(dict(code='invalid_device'))
        if not 1 <= len(devices) <= elevated_home.MAX_DEVICES:
            issues.append(dict(code='invalid_device'))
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
        if not connection.captured() or not connection.steady():
            return [dict(code='vpn_needed')]
        if (connection.settings or {}).get('without_server'):
            return [dict(code='vpn_needed')]
        if not (connection._card and connection._card.direct_private):
            return [dict(code='home_closed')]
        return [dict(code='stranger_server')] if self._strangers() and not accept else []

    def _web_issues(self, card, own, server):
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
            own, card = await blocking(home)
            issues = await blocking(self._hindrances, own, card, devices, mode, server, ipv6_off, accept_strangers)
            if issues:
                return dict(started=False, issues=issues)
            self.own, self.card, self.devices, self.mode, self.server = own, card, devices, mode, server
            self.strangers = bool(accept_strangers)
            self.sign = await blocking(self._sign)
            try:
                if mode == EVERYTHING:
                    await self._ask('home.open', host=own, devices=list(devices))
                else:
                    await self._open_pages()
            except (UnblockError, OSError) as exc:
                await self._end()
                code = 'forwarding_on' if getattr(exc, 'detail', None) == 'forwarding' else (
                    'vpn_needed' if getattr(exc, 'code', '') == 'controller_unavailable' else 'failed')
                return dict(started=False, issues=[dict(code=code)])
            self.on = self.open = True
            self._service.private.set(**{NAME: dict(mode=mode, devices=list(devices), server=server)})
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

    async def _open_pages(self):
        ports = self._service.many.ports
        known = {row['id'] for row in ports.saved()}
        row = await blocking(ports.add, self.server)
        self._added = None if self.server in known else self.server
        try:
            desktop._server(await blocking(self._state), row['port'], False)
        except ValueError:
            raise UnblockError('controller_unavailable') from None
        self._gateway = desktop.Gateway(desktop.Home(self.own, self.devices, row['port']))
        await self._gateway.open()

    def _state(self):
        return dict(self._service.state(), ok=True)

    # While it runs

    async def _watch(self):
        while self.on:
            await asyncio.sleep(LOOK if self.mode == EVERYTHING else 1.0)
            async with self._turn:
                if not self.on:
                    return
                try:
                    self.reason = await (self._look_everything() if self.mode == EVERYTHING else self._look_pages())
                except Exception as exc:
                    report(exc, 'home_gateway.watch')
                    self.reason = 'failed'
                self.open = not self.reason
                if self.reason and self.mode == WEB:
                    # The ports belong to other programs again. What was told on the page stays there.
                    reason = self.reason
                    await self._end(task=False)
                    self.reason = reason
                    return

    async def _same_network(self):
        own, card = await blocking(home)
        # The rest of the marker of a card changes with every route, also with one that is not of this network.
        if own != self.own or (card.name, card.network, card.marker[0]) != (self.card.name, self.card.network, self.card.marker[0]):
            return False
        sign = await blocking(self._sign)
        self._blank = self._blank + 1 if sign is None else 0    # The system forgets the router for a moment now and then.
        return self.sign is None or sign == self.sign or 0 < self._blank < BLANK

    async def _look_everything(self):
        """Why the devices have no way at this moment, or an empty text. Opens it as soon as nothing speaks against it."""
        connection = self._service.connection
        if not connection.captured():           # The session is over, and its end has closed the way.
            return 'vpn_needed'
        if nearby._protected(self._service):
            reason = 'protected'
        elif (connection.settings or {}).get('without_server'):
            reason = 'vpn_needed'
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
        """Who has received something through the VPN since the last look: by the connections of the core itself."""
        core = getattr(self._service.connection.session, '_core', None)
        found = core.controller.received(self.devices) if core is not None else {}
        for device, now in found.items():
            if now != self._read.get(device):
                self._seen[device] = time.monotonic()
        self._read = found

    async def _look_pages(self):
        if nearby._protected(self._service):
            return 'protected'
        if not await self._same_network():
            return 'other_network'
        try:
            if await blocking(desktop._forwarding, self.card):
                return 'forwarding_on'
            if desktop._server(await blocking(self._state), self._gateway.home.port, False) != self.server:
                return 'server_gone'
        except (ValueError, OSError, AttributeError):
            return 'server_gone'
        self._gateway.questions.expire()
        return ''

    # The end

    async def stop(self):
        """Everything on this computer is as before. The devices need their own settings back, and the page says so."""
        async with self._turn:
            await self._end()
        return dict(stopped=True)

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
        added, self._added = self._added, None
        if added is not None:                   # A port that this gateway has opened for itself.
            with suppress(UnblockError):
                await blocking(self._service.many.ports.remove, added)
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
