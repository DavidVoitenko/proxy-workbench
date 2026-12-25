"""The VPN turns itself on in a network that the person has not marked as his own.

A laptop meets the Wi-Fi of a café before anybody thinks of a VPN. The phone can do this already, see `AutoNet.java`, and
the rules are the same here:

* It is off until the person wants it, and the application has to run.
* In a network of his list nothing happens. Only by a second wish the VPN that has turned itself on there ends again.
* Never beside another VPN, and not before the sign-in page of a hotel is done.
* Who has pressed "Disconnect" here is left in peace until the computer comes to another network.
* A notice of the system says what has happened.

To turn on is the same as a press: from that moment `service_promise` holds everything that the person has asked for, "stay
offline" and "always hide my address" with it. Until then nothing has changed, and the first seconds in a strange network go
past every server, as without this program.

A network is known by the hardware address of its router, see `trusted.router`, and kept as a salted digest by the policy that
the gateway uses for its trusted networks. Whoever copies the router of a home gets what he would have without all this.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
import re
import time

from proxy_workbench.network.trusted import networks as trusted, router
from proxy_workbench.vpn.exits import VpnError
from ..nodes.model import UnblockError
from ..servers.portmap import load_private, save_private
from . import truth as service_truth
from .jobs import blocking, job, report


#: Seconds between two looks at the addresses of this computer, and between two looks at its router.
LOOK, AGAIN = 3.0, 30.0
#: Without a look for so long the computer has slept, and may be somewhere else.
SLEPT = 15.0
#: Looks in a row that see no router, before a network counts as one without any. Right after the arrival nobody knows it.
BLANK = 4
#: Pauses after an attempt in vain in the same network, and while a sign-in page is still open.
TRIES, SIGN_IN = (60.0, 300.0, 1800.0), 10.0
_LABEL = re.compile(r'([1-9][0-9]*) ([0-9]{4}-[0-9]{2}-[0-9]{2})')


@dataclass(frozen=True)
class Place:
    """The network of now. Without a `snapshot` its router tells nothing, so it can be nobody's own."""
    sign: str
    mine: bool = False
    snapshot: object = field(default=None, compare=False)       # It has the time of the look.


class Strange:
    """What one service does by itself when the network changes."""

    look = LOOK                                 # A test does not wait for it.

    def __init__(self, service):
        self._service, self.path = service, service.folder / 'networks.json'
        self._policy = None                     # The list of the person, read once: only this process writes it.
        self._running = self._calling = False
        self._fresh = False                     # What the person did a moment ago belongs to the network that is found next.
        self._at = None                         # The sign of the network of the last attempts and notices.
        self._forget()

    def _forget(self):
        self._name, self._last, self.place = None, None, None
        self._looked, self._due, self._blank = time.time(), 0.0, 0
        self._tries, self._after, self._told = 0, 0.0, set()

    # The list

    @property
    def policy(self):
        if self._policy is None:
            try:
                self._policy = trusted.TrustPolicy(load_private(self.path))
            except (UnblockError, VpnError):    # No file, or a damaged one: no network is known.
                self._policy = trusted.TrustPolicy.new()
        return self._policy

    def _keep(self, policy):
        save_private(self.path, trusted._strict_json(policy.dumps()))
        self._policy = policy

    def read(self, name=None):
        """The network of now. Asks the system and nobody else. Blocks."""
        found = router.snapshot()
        return Place(self.policy.sign(found, name or self._service.network()),
                     found is not None and self.policy.match(found)[0] is not None, found)

    def mark(self, place):
        """This network belongs to the person from now on."""
        if place.snapshot is None:
            raise UnblockError('network_unclear')
        if place.mine:
            return
        used = {row['label'].split(' ')[0] for row in self.policy.summary()}
        number = next(number for number in range(1, trusted.MAX_NETWORKS + 2) if str(number) not in used)
        try:
            self._keep(self.policy.with_network(place.snapshot, label=f'{number} {time.strftime("%Y-%m-%d")}'))
        except VpnError as exc:
            raise UnblockError('limit_reached' if exc.code == 'too_many_networks' else 'network_unclear') from None

    def forget(self, ident):
        with suppress(VpnError):                # It is gone already.
            self._keep(self.policy.without(ident))

    # Life

    def wanted(self):
        """Whether anybody has to look. A command of the terminal ends too soon for that."""
        return self._service.application is not None and self._service.options()['strange_on']

    def changed(self, before):
        """The choices were saved. In the network where he turns it on the person decides himself, so nothing happens there."""
        if self._service.options()['strange_on'] and not before:
            self._fresh = True
            self._forget()
        self.begin()

    def begin(self):
        if self._running or not self.wanted():
            return
        self._running = True
        try:
            self._service.loop.submit(self._watch())
        except UnblockError:                    # The application is ending.
            self._running = False

    async def _watch(self):
        try:
            while self.wanted() and not self._service._closed:
                try:
                    await self.step()
                except Exception as exc:        # The next look may be a better one.
                    report(exc, 'networks')
                await asyncio.sleep(self.look)
        finally:
            self._running = False

    # What the person does himself

    def asked(self, action):
        """A press of the person counts more than anything here, for the whole time in this network."""
        service = self._service
        if action in ('start', 'auto.start') and not self._calling and service.returning is None:
            self._fresh = False
            self._note(strange_here=None, strange_off=None)
        elif action == 'stop' and (service.private.get('strange_here') or service.options()['strange_on']):
            self._fresh = self.place is None    # He was quicker than the look.
            self._note(strange_here=None, strange_off=self.place and self.place.sign)

    def _note(self, **changes):
        with suppress(UnblockError):            # A full disk must not keep anybody from connecting or disconnecting.
            if any(self._service.private.get(name) != value for name, value in changes.items()):
                self._service.private.set(**changes)

    # The look

    async def step(self):
        """One look. Something happens only in a network that two looks in a row have seen."""
        service, now, wall = self._service, time.monotonic(), time.time()
        name, slept = await blocking(service.network), abs(wall - self._looked) > max(SLEPT, 5 * self.look)
        self._looked = wall
        if slept or name != self._name:
            self._name, self._last, self.place, self._due, self._blank = name, None, None, now, 0
        if not name:
            return                              # No network at all.
        if now >= self._due:
            found, before = await blocking(self.read, name), self._last
            if found.snapshot is None:          # The system forgets its neighbours now and then. That is no other network.
                self._blank += 1
                if self.place is not None or self._blank < BLANK:
                    return
            self._last = found
            if found != before:
                return
            self._due = now + AGAIN
            if found != self.place:
                await blocking(self._arrive, found)
        if self.place is not None:
            await self._decide(now)

    def _arrive(self, place):
        if not self.path.exists():              # Its salt has to be the same after a restart, or no note fits any more.
            with suppress(UnblockError):
                self._keep(self.policy)
        self.place = place
        if place.sign != self._at:              # Else the computer has only slept, or got one more address.
            self._at, self._tries, self._after, self._told = place.sign, 0, 0.0, set()
        if self._fresh:
            self._fresh = False
            return self._note(strange_off=None if place.mine else place.sign)
        if self._service.private.get('strange_off') not in (None, place.sign):
            self._note(strange_off=None)        # He has been somewhere else since then.

    def _busy(self):
        """Whether something is connected, is being connected, or keeps the internet closed."""
        service, connection = self._service, self._service.connection
        return bool(connection.session is not None or connection.starting or connection.stopping or service.auto.active
                    or service.auto.hoping or service.returning is not None or service.coming or service.restoring)

    async def _decide(self, now):
        service, place = self._service, self.place
        if place.mine:
            if service.options()['home_off'] and service.private.get('strange_here') and not (
                    service.connection.starting or service.connection.stopping):
                await self._turn_off(service.connection.session is not None)
            return
        if self._busy() or service.private.get('strange_off') == place.sign or now < self._after:
            return
        if await blocking(service_truth._other_vpn):    # Two of them break each other. That one protects as well.
            self._after = now + AGAIN
            return
        from ..diagnosis import diagnose
        if await diagnose.portal(service.sites.direct()):
            self._after = now + SIGN_IN         # Behind a VPN the page of the hotel would not open.
            return
        if self._busy() or self.place != place or not self.wanted():
            return                              # Somebody was quicker.
        self._after = time.monotonic() + TRIES[min(self._tries, len(TRIES) - 1)]
        self._tries += 1
        await self._turn_on(place)

    # The change

    def way(self):
        """The press that this stands for: (request, whether only the browser can be protected), or None when a person is
        needed. Nothing new happens without one: no component is downloaded, no password window opens, and strangers' servers
        are only for somebody who has said yes to them before.
        """
        service, options = self._service, self._service.options()
        if not service.core()['installed'] or options['apps_mode'] == 'only':
            return None                         # "Only these programs" needs the card, and that one a password.
        own = bool(service.usable(False))
        if not (own or options['allow_public'] and (options['auto'] or service.usable(True))
                or options['shield'] == 'tor' and options['use_tor']):
            return None
        action = 'auto.start' if options['auto'] or options['shield'] != 'one' else 'start'
        partly = options['device']
        return dict(action=action, loyal=own, **(
            dict(remember=False, device=False, system_proxy=True) if partly else {})), partly

    async def _turn_on(self, place):
        from .actions import _stopped
        service, connection = self._service, self._service.connection
        if (found := await blocking(self.way)) is None:
            return self._tell('noticeStrangeAsk', 'network_strange')
        request, partly = found
        self._note(strange_here=True)
        self._calling = True
        try:
            reply = await blocking(service.act, request)
        finally:
            self._calling = False
        task = service.jobs.get(reply['job']) if reply.get('job') else None
        while connection.starting or task is not None and task.state == 'running':
            await asyncio.sleep(.1)
        if task is not None and task.state == 'cancelled' and not service._closed:      # He does not want it here.
            return self._note(strange_here=None, strange_off=place.sign)
        if service.private.get('strange_off') == place.sign:
            return                              # He has pressed "Disconnect" meanwhile.
        view = connection.view()
        if view['phase'] == 'connected' and not connection.settings.get('without_server'):
            if partly:
                service.truth.came_back(True, notice=False)
            return self._tell('noticeStrangePartly' if partly else 'noticeStrange', 'network_turned_on')
        offline = 'offline' in (connection.code, connection.reason, reply.get('code'))
        if service.promise.back():              # Nothing was promised, so nothing of the attempt stays on.
            self._note(strange_here=None)
            await _stopped(service)
        if offline:                             # The network itself is not ready yet, and that is no news.
            self._tries, self._after = 0, time.monotonic() + AGAIN
        else:
            self._tell('noticeStrangeFailed', 'network_strange')

    async def _turn_off(self, on):
        from .actions import _stopped
        self._note(strange_here=None)
        if on:                                  # Else there is nothing left of it to end.
            await _stopped(self._service)
            self._tell('noticeHome', 'network_turned_off')

    def _tell(self, kind, code):
        """Once for each network. The page has the event, and the notice comes also when nobody looks at it."""
        if kind in self._told:
            return
        self._told.add(kind)
        self._service.event(code)
        language = getattr(self._service, 'language', None)
        self._service.loop.submit(blocking(service_truth._notice, kind, language and language()))

    # For the page

    def view(self):
        """No address and no name: a number, a day, and which one is the present network."""
        place, here = self.place, None
        if place is not None and place.mine:
            here = (self.policy.match(place.snapshot)[0] or {}).get('label')
        rows = [(row['label'], _LABEL.fullmatch(row['label'])) for row in self.policy.summary()]
        return dict(here=None if place is None else 'mine' if place.mine else 'unclear' if place.snapshot is None else 'strange',
                    waits=bool(place and not place.mine and self._service.private.get('strange_off') == place.sign),
                    marked=[dict(id=label, number=int(found[1]) if found else None, day=found[2] if found else None,
                                 here=label == here) for label, found in rows])


async def _now(service):
    """The network of this moment, also while nobody watches. A person looks at it, so one look is enough."""
    strange, place = service.strange, await blocking(service.strange.read)
    await blocking(strange._arrive, place)
    return place


@job('networks.look', wait=True)
async def look(service, job):
    """Which network this is, for the page. Nothing is sent."""
    await _now(service)
    return service.strange.view()


@job('networks.mine', wait=True)
async def mine(service, job):
    """"This network is mine". Refused behind the sign-in page of a hotel, and where the router tells nothing."""
    place = await _now(service)
    from ..diagnosis import diagnose
    if service.connection.session is None and await diagnose.portal(service.sites.direct()):
        raise UnblockError('sign_in_first')
    await blocking(service.strange.mark, place)
    await _now(service)
    return service.strange.view()


@job('networks.forget', wait=True, id=str)
async def forget(service, job, id):
    strange = service.strange
    await blocking(strange.forget, id)
    if strange.place is not None:
        strange._fresh = strange.place.mine     # Where he takes the mark away he decides himself, or the VPN would come at once.
        await _now(service)
    return strange.view()
