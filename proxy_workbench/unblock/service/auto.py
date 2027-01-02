"""One button without a key: find a way by itself, step by step, and go on when it dies.

The ladder goes from what a person owns to the servers of strangers. A step counts only when every needed site
opens through it, tested before anything is switched on; while one step is tested the next one gets ready.
Strangers' servers take one literal consent. Whoever has given it expects a server, so for him the way without one
comes after them. WARP and Tor come after the quick ways, each with a yes of its own, see `service_ways`. What worked
is remembered per network, as a salted hash, and so are the kinds of servers that pass there, see `passing`.

A network that lets only approved sites through can hardly download anything. The reserve is for that day: live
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
from functools import partial
import ipaddress
import re
import secrets
import threading
import time
from types import SimpleNamespace

from ..connection import controller
from ..diagnosis.blocked_sites import SITES
from ..nodes.model import UnblockError
from .connection import REACHED, broken_promise
from .countries import clean, of, only as in_country
from .exit import hides, refusal
from . import fast as service_fast
from .jobs import Reported, blocking, code_of, job, report
from .rules import APPS, allowed, avoided, clean_apps_mode, clean_programs, left_out
from .shield import LATER, SEALED, Double, checked
from .steps import BUDGET, Steps, _Limited, _Skip, _surely
from .tools import agreed, given
from .ways import FarWays
from .promise import hidden as promised


WAYS = ('own', 'without_server', 'public', 'warp', 'proxies', 'reserve', 'tor')
#: The same after the yes to servers of strangers.
WITH_SERVERS = ('own', 'public', 'without_server', 'warp', 'proxies', 'reserve', 'tor')
#: These take their time. Whatever is quicker has its turn before them, also when it comes late.
_LONG = ('warp', 'proxies', 'tor')
#: Seconds for the servers that worked here before. A slow computer needs half of that to start its test.
KNOWN = 9.0
PATIENCE, PAUSE = 10.0, (60.0, 180.0, 600.0, 600.0, 900.0, 1800.0)
#: Lightweight probes on the same network after an outage or shutdown.
SHUTDOWN_RETRY = (120.0, 300.0, 600.0, 900.0)
#: How long a look at the network may serve a search: the limits begin from one minute to the next.
LOOK_FRESH = 60.0
#: Seconds between looks whether the limits have ended, before the second look that has to agree, and after a
#: return that found nothing better.
LOOK_AGAIN, TWICE, NO_RETURN = 120.0, 15.0, 900.0
#: After a search in vain: for how long another network starts the next one by itself, how long the new one has to
#: stay, and how often to ask whether somebody has signed in meanwhile.
HOPE, SETTLED, SIGNED_IN = 5400.0, 3.0, 10.0
#: Programs ask through the bypass and not one byte comes back for this long: look at the sites now.
SILENCE = 8.0
#: Seconds after a change of the server when its country is asked, until there is an answer.
LEARN = (0, 5, 20)
_NETWORKS = 20
#: A search ended with one of these because of the network, so another network is worth a new one.
_NO_WAY = ('nothing_worked', 'entry_needed', 'download_failed', 'download_timeout', *LATER)
#: What the person can end himself, and then the search goes on without a press.
_WAITS = ('sign_in_first', 'clock_wrong')


#: Two doors of one company that tell who asks.
_TRACES = ('1.1.1.1', 'www.cloudflare.com')
#: Seconds of silence at one door before the next one is asked too, through a server only.
_NEXT_DOOR = 1.0


class Address(str):
    """An address as sites see it, with the country where they see it."""

    country = None
    warp = False


async def _door(host, proxy, allow_warp):
    """What one door says: (address,), (None,) behind WARP, or None when it is closed."""
    import httpx
    from proxy_workbench.base import tls
    with suppress(httpx.HTTPError, OSError, ValueError):
        async with service_fast.trace_client(proxy, tls.default_context(), 5) as client:
            reply = await client.get(f'https://{host}/cdn-cgi/trace')
        rows = dict(line.partition('=')[::2] for line in reply.text.splitlines()) if reply.status_code == 200 else {}
        warp_state = rows.get('warp', 'off')
        if rows and warp_state != 'off' and not allow_warp:
            return (None,)
        found = Address(ipaddress.ip_address(rows.get('ip', '')))
        found.warp = warp_state in ('on', 'plus')
        if re.fullmatch('[A-Z]{2}', place := rows.get('loc', '')) and place != 'XX':
            found.country = place
        return (found,)
    return None


async def exit_address(proxy=None, *, allow_warp=False):
    """The `Address` that sites see, directly or through `proxy`. None when it is not clear.

    Cloudflare's resolver tells it. The search asks that host anyway, so nobody new learns anything. Behind WARP
    the answer proves nothing unless `allow_warp=True` (sealed protection): Cloudflare knows the real address there.
    The address is never stored or shown.

    The first door has IPv4 only, the second one IPv6 as well, and addresses of two kinds cannot be compared. So the
    question about the person's own address never hurries, and an IPv6 answer waits for what the first door says.
    """
    doors, waiting, other = list(_TRACES), set(), None      # Many networks and servers close the first one, some without a word.
    try:
        while doors or waiting:
            if doors:
                waiting.add(asyncio.ensure_future(_door(doors.pop(0), proxy, allow_warp)))
            done, waiting = await asyncio.wait(waiting, timeout=_NEXT_DOOR if doors and proxy else None,
                                               return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if (answer := task.result()) is None:
                    continue
                if answer[0] is None or ':' not in answer[0]:
                    return answer[0]
                other = answer[0]
        return other
    finally:
        for task in waiting:
            task.cancel()
        await asyncio.gather(*waiting, return_exceptions=True)


#: Faults of one server that opens every site: it shows the person's own address, nobody can tell whether it does, or
#: it is in another country.
_ONE = ('address_visible', 'address_unknown', 'other_country')


class Auto(Double, Steps, FarWays):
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
        self._where = None                      # The network in which `_exit` was measured.
        self._address = None                    # What sites saw at the last look. Private.
        self._installing, self._halt, self._waited = None, threading.Event(), 0.0   # The download of the component.
        self._detour = self._single = False     # The present way was chosen under limits. The own entry is left out.
        self._hid = self.exposed = False        # The way that has died hid the address, and the present one does not.
        self._plain = self._country = None      # Settings without anything where nothing is closed. The exit's country.
        self._doubting, self._learn, self._proving = False, [], None
        self._loyal = False                     # A server of the person carried the traffic: strangers only after a yes.
        self._hurried = False                   # Somebody has answered while the question was being asked.
        self._faithful = False                  # So this search looks at the servers of the person only.
        self._peek, self._asked = 0.0, (0, 0, 0.0)  # The next look whether they have ended; signs of a new beginning.
        self.looked = None                      # What the last search has seen of a chosen country.
        self._before = None                     # The connection that stays until another country is proven.
        self._anew = False                      # The fastest one is wanted, and the saved servers are those of one country.
        self._early = asyncio.Event()           # The servers of the first lists are saved, others are on their way.
        self._public_write, self._first_picks = asyncio.Lock(), ()
        self._warp, self._tor_bytes = None, (0, 0)      # The search for WARP, and the download of Tor.
        self._cause = self._vain = None         # Why nothing opened at all. After a press in vain: where it was.
        self._until = None                      # The end of the half hour in which another network is worth a search.
        self._stuck = None                      # The network in which a held connection has found no other way.
        self._calm = 0.0                        # Somebody talks or plays: no better server before this moment.
        self._upgrade = 0.0                     # Next look for a checked server beside an unchecked one.
        self._phase, self._timings = None, {}
        self._phases = service_fast.PhaseTimer()

    def _mark_time(self, phase):
        """Charge overlapping work only once, to the phase the press is waiting for."""
        if self._phase is None:
            return
        previous, since, elapsed = self._phase
        now = time.monotonic()
        elapsed[previous] += now - since
        if phase is None:
            self._phase = None
            ms = {name: round(seconds * 1000) for name, seconds in elapsed.items()}
            self._timings = dict(ms, total=sum(ms.values()))
        else:
            self._phase = phase, now, elapsed

    # What the page shows

    def view(self):
        steps = [dict(row) for row in self.steps]
        stage = self._service.shield.stage
        for row in steps if self.running else ():
            if row['state'] != 'trying':
                continue
            if stage:
                row.update(done=self._service.shield.done, total=self._service.shield.total, stage=stage)
            elif self._service.sites.busy:      # An honest count: how many servers have been looked at.
                row.update(done=self._service.sites.done, total=self._service.sites.total)
            elif (far := self.about(row['way'])) is not None:
                row.update(far)
        return dict(asked=bool(self._service.private.get('auto_asked')), running=self.running, steps=steps,
                    more=not self._service.private.get('more_asked'),      # Nobody has asked about Tor and WARP yet.
                    code=self.code, network=self.network, installing=self.running and self._downloading,
                    address_open=self.exposed and self.way == 'without_server', country=self.looked,
                    keeps=self.running and self._before is not None, timings_ms=dict(self._timings),
                    phases_ms=self._phases.snapshot())

    @property
    def home(self):
        """The country in which Cloudflare has seen this computer without a server, in the present network."""
        return self._direct[1].country if self._direct and self._direct[0] == self._service.network() else None

    def wishes(self, name):
        """A setting as the present search has it, else the saved one."""
        return (self._settings if self.running and self._settings else self._service.options())[name]

    @property
    def _downloading(self):
        return self._installing is not None and not self._installing.done()

    @property
    def active(self):
        return self.running or self.way is not None

    @property
    def waits(self):
        """Whether the port has to stay as it is while its server is silent: the address was hidden, and another way
        is being looked for. Without a word nothing goes past it. The session asks this from a thread of its own.

        A network that wants a sign-in first has to be able to show its page."""
        return (self._hides or self.running and self._hid) and self._cause != 'sign_in_first'

    @property
    def hoping(self):
        """Nothing works in this network, and the watch waits for another one."""
        return self._vain is not None

    def _mark(self, way, state, code=None):
        for row in self.steps:
            if row['way'] == way:
                row.update(state=state, code=code)

    # Commands

    async def work(self, job, settings):
        """The job behind the button: from the press to a connection. Raises why there is none.

        A cancelled job shows as such at once, while its connection and programs are still being ended here. The
        gate keeps the next search out until then, or the end of this one would take that one down.

        A search for another country leaves the present connection on until a server there is proven, and goes back to
        it when there is none. `saved` in the settings: this press has saved its choice of a country, so that goes back too.
        """
        service, connection = self._service, self._service.connection
        settings = dict(settings)
        saved, undo = settings.pop('saved', False), settings.pop('undo', None)
        base = self._based(settings)
        self._release(base['country'])
        tuned = _tuned(base)
        connection.check_apps(tuned)
        connection.options(tuned)               # Refuses what the core would refuse later.
        self._waiting = base                    # A setting changed while we wait for the gate gets into it.
        async with self._gate:
            if self._waiting is base:
                self._waiting = None
            # The choice that belongs to the present connection. What is saved can be that of a search just cancelled.
            before = self._present(base['country'] or connection.settings.get('country'))
            if job.stopped():                   # Pressed while the last search was still tidying up.
                if saved and before is not None:
                    await _surely(self._keep_country(before.settings.get('country', '')))
                raise asyncio.CancelledError
            # A stronger level may have closed the old connection already. It is still there, should the change be given up.
            level, held = connection.settings.get('shield', 'one'), self.way is not None and (
                connection.session is not None and not (connection.holding or connection.settings.get('without_server')))
            strong, given_up = held and level != 'one', before
            if held and (strong or base['shield'] != level):
                given_up = before or self._snapshot()
                if base['shield'] != level:
                    # A change of the level that finds nothing leaves the old connection on and goes on looking.
                    before = None
            self._hid, self.exposed = strong and self._hides, False
            self._before = given_up
            self._anew = not base['country'] and bool(service.private.get('listed'))
            if saved:                           # The search before this one has just put its own choice back.
                await self._keep_country(base['country'])
            self._base, self._settings, self._consent = base, _tuned(base), base['allow_public']
            # A press is the wish of the person, whatever was on before. Only a stronger way does not end unseen.
            self._last, self._failures, self.running, self.way, self._until = job, 0, True, None, None
            self._loyal = bool(settings.get('loyal'))       # A return after a restart is no press.
            self.code, self.steps = None, _rows(self._order())
            connection.code = connection.reason = None
            pressed = getattr(job, 'pressed', time.monotonic())
            self._phase = ('prepare', pressed,
                           dict.fromkeys(('prepare', 'search', 'connect', 'verify', 'finish'), 0.0))
            self._phases.reset(pressed)
            service.sites.clear()
            service.exits.forget()
            service.wake()
            try:
                if not service.core()['installed']:
                    self._install()
                await self._search()
                if job.stopped():               # The cancellation came with the very last step.
                    raise asyncio.CancelledError
            except BaseException as exc:
                self._quiet(exc)
                if isinstance(exc, asyncio.CancelledError) and getattr(job, 'given_up', False):
                    service.promise.take_back()
                    if undo and given_up is not None:       # The level that this very press has chosen is given up with it.
                        await _surely(blocking(service.save_options, undo))
                back = given_up if isinstance(exc, asyncio.CancelledError) else before
                if back is None or not await _surely(self._go_on(back, saved)):
                    await _surely(connection.give_up())
                    if not isinstance(exc, asyncio.CancelledError):
                        self._try_later()       # Closed by the rule, and perhaps nobody looks.
                raise
            finally:
                self._mark_time(None)
                self._phases.finish()
                self._before, self._anew, service.lists.skip = None, False, frozenset()
            if code := self.code:
                reason = connection.reason
                if before is not None:
                    await _surely(self._go_on(before, saved))
                raise Reported(code, reason)
            return dict(way=self.way)

    def _based(self, settings):
        """What the person wants, as the settings of a search."""
        from . import purpose as service_purpose
        base = {**settings, 'chain': [], 'strategy': 'auto', 'ladder': True, 'only': None}
        purpose_name = service_purpose.clean(settings.get('purpose')) if settings.get('purpose') else service_purpose.current(self._service)
        base['purpose'] = purpose_name
        needed = list(settings['must_open'] or SITES)
        ai_added = False
        if purpose_name == 'ai':
            from proxy_workbench.proxies.checks import ai_services
            if not ai_services.chosen(needed):
                needed = list(dict.fromkeys([*needed, *ai_services.expand(ai_services.ALL)]))
                ai_added = True
            base.update(strategy='fallback', steady_ai=True)
        else:
            base.update(self._service.sites.steady(base))       # AI services end a session whose address keeps changing.
        if base['strategy'] == 'auto' and in_country(self._service, self._favourites(), base['country']):
            base['strategy'] = 'fallback'       # The core takes the first that works, and the favourites come first.
        if ai_added:
            base['_purpose_ai_added'] = True
        return {**base, 'needed': needed}

    # Another country

    def _favourites(self):
        stars = self._service.private.get('stars', {})
        return [entry.node for entry, public in self._service.entries() if public['id'] in stars and entry.enabled]

    def _release(self, country):
        """A server that was chosen by hand must not come along to another country."""
        if country and (chosen := self._service.private.get('selected')) and not any(
                of(self._service, entry.node) == country for entry, public in self._service.entries()
                if public['id'] == chosen):
            self._service.private.forget('selected')

    def _present(self, country):
        """What has to go on when the search for another `country` fails, or None when nothing would be lost."""
        connection = self._service.connection
        if not (country or self._service.lists.skip) or not connection.steady() or connection.view()['way'] == 'without_server':
            return None                         # Whoever asks for a country wants another address than now.
        return self._snapshot()

    def _snapshot(self):
        connection = self._service.connection
        return SimpleNamespace(session=connection.session, settings=connection.settings, nodes=self._running_nodes(),
                               values={name: getattr(self, name) for name in (
                                   'way', 'steps', 'network', 'exposed', '_base', '_settings', '_consent', '_exit',
                                   '_country', '_place', '_detour', '_hid', '_where')})

    async def _keep_country(self, country):
        if self._service.options()['country'] != country:
            with suppress(UnblockError):
                await blocking(self._service.save_options, dict(country=country))

    async def _go_on(self, before, saved):
        """Back to the connection before the search, with its choice of a country. False when it has died meanwhile.

        A computer that has lost its network has lost no server: the connection comes back together with the network.
        """
        service, connection = self._service, self._service.connection
        if connection.session is not before.session:
            return False
        connection.generation += 1              # A start that still waits belongs to the search.
        connection.starting = False
        if connection.settings is not before.settings:
            await connection.without(None, before.settings, before.nodes)
        state = connection.session.state() if connection.session is not None else {}
        if connection.session is not before.session or not (
                state['state'] in ('on', 'offline') or state['code'] == 'exit_unproven' and connection.closes()):
            return False
        connection.code = connection.reason = None
        for name, value in before.values.items():
            setattr(self, name, value)
        self.running, self.code, self._again, self._dead, self._failures = False, None, 0.0, 0.0, 0
        self._last = self._vain = self._until = None        # The watch has nothing to undo and nothing to wait for.
        if saved:
            await self._keep_country(before.settings.get('country', ''))
        service.sites.soon(3)
        return True

    def _quiet(self, exc):
        """The search is over for the page at once. What is still being put back here is no search any more."""
        self.running, self.way, self._vain = False, None, None
        self._reset_lists_progress()
        if isinstance(exc, UnblockError):
            self.code = code_of(exc, 'auto')[0]
            self._expect()
        else:
            self.steps = []
            self._drop_install()

    def _reset_lists_progress(self):
        if self._service._lists is not None:
            lists = self._service._lists
            lists._step = ''
            lists._widened = False
            lists._last_done = lists._last_total = 0

    def _install(self):
        """Download the component beside the first looks, which do without it.

        A search that has found nothing leaves the download running, and the next press goes on with it.
        """
        from .files import install_core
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
            await self._obey()

    def _spawn(self, work):
        """A search or a look of our own, without a job."""
        async def alone():
            async with self._gate:
                try:
                    await work()
                except Exception as exc:        # Or the watch would wait for this search for ever.
                    if self.running and isinstance(exc, UnblockError):
                        self._quiet(exc)        # A look beside a working way ends without a word, and the way stays.
                    else:
                        report(exc, 'auto')
                        self.running = False
                    self._try_later()
        self._task = asyncio.ensure_future(alone())

    def _try_later(self):
        """A closed internet waits for a server, also after a fault that no search has expected."""
        if self._service.connection.holding and not self._again and self._base is not None:
            self._again = time.monotonic() + PAUSE[min(self._failures, len(PAUSE) - 1)]
            self._failures += 1

    async def change(self, **changes):
        """A setting of the search has changed. Look again, unless the present way fits it already."""
        if self._waiting is not None:
            self._waiting.update(changes)
        if self.hoping and not self.running:    # The next search begins without a press, so it asks for nothing older.
            self._base = self._based({**self._base, **changes})
            self._settings, self._consent = _tuned(self._base), self._base['allow_public']
            return
        if self._base is None or not self.active and not self._again:
            return                              # The rule itself reaches a connection that no search has made.
        before, self._base = self._base, {**self._base, **changes}
        self._settings, self._consent = _tuned(self._base), self._base['allow_public']
        if not self.running and self.way != 'without_server' and changes.keys() <= {'kill_switch', 'device'}:
            return                              # A server can keep both. The card itself comes with the next start.
        if self._base == before:
            return
        if self.running:
            self._changed = True                # `_search` begins anew, and a job goes on with it.
            if self._climbing is not None:
                self._climbing.cancel()
            return
        if self._service.connection.presumed() and (
                self._settings['hide_address'] or self._service.connection.steady()):
            return                              # It hides already, and to need it no more is no reason to end it.
        if self._task is not None:
            self._task.cancel()
        self.running = True
        self._spawn(self._search)

    def _read_wishes(self):
        """What the person wants now, for what is looked for. Whether anything may be open is the business of the rule."""
        now = self._service.promise.options()
        self._base = {**self._base, 'hide_address': now['hide_address'], 'shield': now['shield']}
        if not self._base.get('once'):
            saved = self._service.options()
            self._base.update(use_warp=saved['use_warp'], site_countries=saved['site_countries'])
        if now['shield'] != 'one' and not self._base.get('once'):
            self._base.update({name: self._service.options()[name] for name in ('entry_country', 'own_place')})
        self._settings = _tuned(self._base)

    async def leave(self):
        """The person has stopped the connection or started another one. Returns when nothing of a search is left."""
        self._service.jobs.cancel_all('auto')
        if self._task is not None:
            self._task.cancel()
        self._generation += 1                   # Threads that are still looking see it.
        self._drop_install()
        self.running, self.way, self._again, self._base = False, None, 0.0, None
        self._loyal, self._vain = False, None
        self._reset_lists_progress()
        async with self._gate:
            self.running, self.way, self.steps, self.code, self._task = False, None, [], None, None

    # The ladder

    async def _search(self, first=None):
        """Climb until there is an answer. Whoever cancels this coroutine ends everything that it has begun."""
        connection = self._service.connection
        self.running = True
        while True:
            self._reset_lists_progress()
            self._changed = False
            self._read_wishes()
            await self._obey()                  # Also for a wish that came while we were looking.
            if self._changed:
                continue                        # And for one that came just now.
            had = connection.session is not None
            self.running, self.way, self.code, self.steps, self.network = True, None, None, _rows(self._order()), None
            self._plain = self._cause = self._vain = None
            country = self._settings['country']
            self.looked = dict(country=country, known=None, left=None, more=False) if country else None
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
                await _surely(self._end(climb))
            code, reason, signing = 'cancelled', None, False
            if self._installing is not None and self._installing.done():
                install, self._installing = self._installing, None
                if not install.cancelled() and install.exception():
                    if self._cause not in _WAITS:
                        raise install.exception()
                    code, reason, signing = 'nothing_worked', self._cause, True     # The network or the clock stopped it.
            await blocking(self._tell_country)
            if not climb.cancelled() and not signing:
                code, reason = code_of(climb.exception(), 'auto') if climb.exception() else climb.result()
                if code == 'nothing_worked' and reason is None and left_out(self._service, self._consent):
                    reason = 'countries_avoided'
            if (code in ('sites_not_open', 'nothing_worked')
                    and reason not in ('offline', 'clock_wrong', 'sign_in_first', 'no_server_there')
                    and self._base.get('purpose') == 'ai'
                    and self._base.get('_purpose_ai_added')
                    and not self._base.get('_purpose_ai_retried')):
                # Nothing opened AI services: fall back to the usual sites and say so honestly.
                self._base = {**self._base, 'needed': list(self._base['must_open'] or SITES),
                              '_purpose_ai_retried': True}
                self._base.pop('steady_ai', None)
                if self._base.get('strategy') == 'fallback' and not in_country(self._service, self._favourites(), self._base['country']):
                    self._base['strategy'] = 'auto'
                self._settings = _tuned(self._base)
                self._service.truth.set_purpose_note('ai', matched=False, note='fallback', ranks={})
                continue
            again = self._changed and not signing
            strangers = not self._consent and any(node.source != 'personal' for node in self._running_nodes())
            # A session without any server waits for another one. Without a yes to strangers there is none to wait for.
            nothing = connection.holding or not self._consent and connection.session is not None and connection._empty
            if code is not None and (not had or strangers or nothing) and not (again and connection.closes()):
                await connection.give_up()      # Nothing of a failed attempt stays on, and no stranger without a yes.
                again = self._changed and not signing   # A wish that came meanwhile has not been looked for.
            if not again:
                break
            first = None
        self.running = False
        self._reset_lists_progress()
        self._detour, self._peek = code is None and self.limits, time.monotonic() + LOOK_AGAIN
        if code is None:
            self._failures, self._until = 0, None
            return
        self.code = connection.code = code
        connection.reason = reason
        if code == 'nothing_worked':
            self._service.sites.reset()         # The rows of a server that died would say that all is well.
        if code != 'own_silent':                # That one is a question, asked once.
            self._service.event(code, reason=reason)
        why = dict(own_silent=None, sites_not_open='sites', address_visible='address', address_unknown='address')
        asks = self._faithful and self.network != 'offline' and code in why
        self._hurried = False
        if asks and (connection.session is None or connection.holding):     # After a restart. The way stays closed until the answer.
            with suppress(UnblockError):
                await connection.wait({**self._settings, 'only': 'keys'})
            connection.code = code
        if self._hid and not connection.closes() and not connection.captured():
            self._service.event('address_open')     # The search is over, and nothing keeps the sites closed any more.
        if connection.session is not None:      # An old way is still held. It may come back, or another may appear.
            self._stuck = self._service.network()
            self._again = time.monotonic() + PAUSE[min(self._failures, len(PAUSE) - 1)]
            self._failures += 1
            if code == 'device_refused':
                self._again = 0.0               # Another window for the password has to be the answer to a press.
            if asks and (self._hurried or self._service.guard.helps(why[code])):
                self._again = time.monotonic()  # Answered already, by the person or by his server, while it was being asked.
        else:
            self._expect()

    def _tell_country(self):
        """How much of the chosen country was looked at. The page says it, and offers the rest."""
        if self._settings['country']:
            lists, country = self._service.lists, self._settings['country']
            known, left = lists.left(country)
            self.looked = dict(country=country, known=known, left=left, more=bool(lists.portion(country, 1)))

    async def _end(self, climb):
        """Cancel a climb and all that it has begun. A step that was about to start may begin something more before."""
        left = {climb}
        while left:
            left |= {*self._ready.values()}
            self._ready = {}
            for task in left:
                task.cancel()
            await asyncio.wait(left)
            for task in left:                   # Looked at, so that nothing complains about it later.
                task.cancelled() or task.exception()
            left = {*self._ready.values()}
        self._first_picks = ()

    async def _climb(self, first):
        """Returns (None, None) after a connection, else why there is none."""
        with controller.one_copy(self._service.data):
            if self._installing is None:        # While the lists arrive the core gets ready.
                self._ready['core'] = asyncio.ensure_future(blocking(self._warm))
            return await self._ladder(first)

    def _warm(self):
        if self._service.warm.enabled and self._service.warm.ensure():
            return
        with suppress(UnblockError), controller.Cores(self._service.data):
            pass

    async def _ladder(self, first):
        self._mark_time('search')
        if self.walled():
            step = 'sealed' if self._settings['shield'] == 'sealed' else 'double'
            self._mark(step, 'failed', 'no_pair')
            return 'no_pair', None
        self._single, begun = False, time.monotonic()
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
            # Tor is slow: where it was the only way, the quick ones still get their short turn before it.
            quick = [left.index(way) + 1 for way in ('own', 'public') if way in left] if remembered == 'tor' else ()
            left.insert(max(quick, default=0), remembered)
        if first in left:
            left.remove(first)
            left.insert(0, first)
        self._faithful = self._loyal and self._consent and not self._service.guard.may()
        if self._faithful:                      # The own server is of no use. It is tried again, and nobody replaces it.
            left = ['own']
        self._prepare(left)
        await asyncio.sleep(0)                  # Let a cached answer or an immediate refusal take precedence.
        late = True
        while left or late:
            if late and (not left or left[0] in _LONG):     # A slow line may have brought the lists after their turn.
                again = self._late()
                late, left = bool(left) and not again, [*again, *left]
                if not left:
                    break
            # The reserve is for some states of the network only, so it always waits for the look.
            # Public lists are already arriving. _step interrupts their test if the look finds limits.
            wait_public = left[0] == 'public' and (self._installing is not None or self._cause == 'offline')
            if self.network is None and (look.done() or wait_public or left[0] == 'reserve'
                                         or left[0] not in ('own', 'public', remembered)):
                self.network = await look
                if self.limits:
                    left = self._under_limits(left)
                if self.network == 'limited':
                    if (bypass := self._ready.pop('without_server', None)) is not None:
                        bypass.cancel()
            way = left.pop(0)
            self._mark(way, 'trying')
            self._note = None
            if self.network is not None or way != 'public':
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
        if self._faithful and self.network != 'offline':
            failed = {row['code'] for row in self.steps if row['state'] == 'failed'}
            return next((code for code in _ONE[:2] if code in failed), None) or (
                'sites_not_open' if self._service.guard.answers() else 'own_silent'), None
        if self._plain is not None:             # No server works, and the sites open as they are. That is not a failure.
            with suppress(UnblockError):
                await self._connect('without_server', self._plain)
                self._note = 'already_open'
                return await self._chosen('without_server', ())
        if self.shielded and self.network != 'offline':
            return self._vainly(self.steps[0]['code'])
        if self.network == 'limited':
            return 'entry_needed', None
        if country := self._settings['country']:
            if self.network != 'offline' and await self._look(0) == 'offline':
                self.network = 'offline'        # It was lost on the way, and that is the reason to name.
            if self.network == 'offline':       # Nobody has answered here, so that says nothing about the servers.
                self._service.lists.forgive(begun)
        failed = {row['code'] for row in self.steps if row['state'] == 'failed'}
        if self.network != 'offline' and self._settings['must_open'] and 'sites_not_open' in failed:
            # Servers answer, and the sites of the person do not open there. Perhaps one of them refuses everybody.
            return 'sites_not_open', 'site_refuses_all' if self._service.sites.suspects() else None
        if self.network != 'offline' and failed and await self._service.truth.clock():
            self._cause = 'clock_wrong'
            return 'nothing_worked', self._cause
        # With a choice of a country the person can also take back that choice.
        return 'nothing_worked', (self._cause or 'offline') if self.network == 'offline' else (
            'no_server_there' if country else None)

    async def _chosen(self, way, left):
        self._mark_time('finish')
        service, look = self._service, self._ready.get('network')
        self._mark(way, 'chosen', self._note)
        for item in left:
            self._mark(item, 'skipped')
        self.way, self._place = way, service.network()
        self.exposed, self._hid, self._loyal = way == 'without_server' and self._hid, False, way == 'own'
        if self._loyal:
            service.guard.settled()
        if self.exposed:
            service.event('address_open')       # The sites see who asks from now on, and nobody has pressed anything.
        if self.network is None and look is not None and look.done():
            self.network = look.result()
        self._remember(way)
        if way in ('public', 'reserve') and (current := service.connection.view()['current']):
            with suppress(UnblockError):        # A full disk or a held file must not end a connection that works.
                await blocking(service.reserve.mark, current['id'])
        # More nodes for the day when the first ones stop. A quick start has one server only, and those of strangers often
        # die in their first minute, so the search for a second one begins as soon as the first site has had its turn.
        alone = way in ('public', 'reserve') and len(service.connection.health()) < 2
        if not self._settings.get('weak_link'):
            service.sites.soon(2 if alone else 20)
        purpose_name = (self._base or {}).get('purpose', 'everything')
        if purpose_name in ('video', 'calls', 'games') and way in ('own', 'public', 'reserve'):
            from . import purpose as service_purpose
            with suppress(Exception):
                await service_purpose.apply_after_connect(service, purpose_name)
        elif purpose_name == 'ai' and not (self._base or {}).get('_purpose_ai_retried'):
            service.truth.set_purpose_note('ai', matched=True, note=None, ranks={})
        return None, None

    def _late(self):
        """The public servers once more, when their lists were still on their way at their turn."""
        lists, row = self._ready.get('public'), next((row for row in self.steps if row['way'] == 'public'), {})
        found = lists is not None and lists.done() and not lists.cancelled() and not lists.exception()
        return ['public'] if found and row.get('code') == 'timeout' else []

    def _order(self):
        if self.shielded:                       # Whatever else opens the sites is less than the person has chosen.
            if self._settings['shield'] == 'two':
                return ('double',)
            if self._settings['shield'] == SEALED:
                return ('sealed',)
            return ('tor',)
        if self._settings.get('strict_network'):
            return ('own', 'public', 'reserve')
        order = WITH_SERVERS if self._consent else WAYS
        if self._settings.get('two_paths') or self._settings.get('site_countries') or self._service.pins.saved():
            return tuple(way for way in order if way != 'without_server')
        # After a way that hid the address every other one of that kind has its turn first.
        return (*(way for way in order if way != 'without_server'), 'without_server') if self._hid else order

    @property
    def limits(self):
        """Whether only approved sites seem to open here. Where they are not known, nothing seems to."""
        return self.network in ('limited', 'offline')

    @property
    def _shut(self):
        """Whether nothing can be downloaded here. Some networks with an approved list have GitHub on it."""
        found = self._service.recent()
        return self.limits and 'github.com' not in getattr(getattr(found, 'whitelist', found), 'opened', ())

    @property
    def _hides(self):
        """Whether the sites see another address than that of the person now."""
        return self.way not in (None, 'without_server') and self._exit[1] is not False

    def _at_home(self, node):
        """Whether a server certainly shows the address of the person: it stands beside him."""
        from ..nodes.public_nodes import public_host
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
            if not step.done() and look.result() in ('limited', 'offline'):
                self._generation += 1           # Its thread would go on testing beside the next step.
                raise _Limited
            return await step
        finally:
            step.cancel()
            await _surely(asyncio.wait({step}))

    async def _try(self, way):
        """One step up to a connection. A stranger's server can die right after its test: then take the next ones."""
        begun, waited, asked = time.monotonic(), self._waited, None
        while True:
            self._mark_time('search')
            extra = await self._step(way)
            try:
                return await self._patiently(lambda: self._connect(way, extra))
            except UnblockError as exc:
                if exc.code not in ('no_working_node', 'auth', 'sites_not_open', *_ONE):
                    raise
                if extra.get('pairs'):                  # What was proved in the test is not so in use: others then.
                    if time.monotonic() - begun - self._waited + waited > BUDGET[way] / 2:
                        raise
                    for ident in extra['pairs']:
                        self._service.shield.send_away(ident)
                    continue
                if chain := extra.get('chain'):         # The pair answers, and the sites stay closed behind it.
                    if all(node.key[:16] in chain for node in self._keys()):
                        raise
                    self._single = True                 # A key may still open them.
                    continue
                if not extra.get('only') or time.monotonic() - begun - self._waited + waited > self._budget(way):
                    raise
                if exc.code in _ONE and exc.detail is None:     # Nobody of this round was taken at all.
                    if asked == (asked := self._service.exits.asked):
                        raise                           # And nobody new was asked in it, so the next one ends the same.
                nodes = self._usable(True, only=extra['only'])
                if exc.code in _ONE:                    # Only this one, the others may be well.
                    nodes = [node for node in nodes if node.key[:16] == exc.detail]
                self._service.sites.drop(nodes, exc.code if exc.code in _ONE else 'site_unreachable')
                connection = self._service.connection
                if connection.captured() and exc.code not in _ONE:
                    # Beside a VPN for the whole computer nothing is tested first. What has failed in it is known now.
                    tried = connection.tried | {row['id'] for row in connection.session.state()['nodes']}
                    for node in nodes:
                        if node.key[:16] in tried:
                            self._service.sites.keep(node, {})

    def _usable(self, public, **options):
        """The servers of the country that this search looks for, saved or not."""
        return allowed(self._service, self._service.usable(
            public, country=self._settings and self._settings['country'], **options), self._settings)

    def _keys(self):
        return list(self._usable(False, only='keys'))

    def _promising(self, nodes):
        """Whether a key of the person has not failed here at its last test."""
        checks = {entry.node.key: entry.check for entry, _ in self._service.entries()}
        return any(not (check := checks.get(node.key)) or check['ok'] for node in nodes)

    def _prepare(self, ways):
        """Get the coming steps ready, if the person has agreed to them and the network is not known to forbid it."""
        jobs = dict(public=self._collect, proxies=self._find_proxies)
        if broken_promise(self._settings) is None:
            jobs['without_server'] = self._bypass       # Its look needs no server and takes a while.
        # A search for proxies is work for others too, so it begins only when it is the very next step.
        soon = ways[:1] + [way for way in ways[1:2] if way == 'public']
        may = dict.fromkeys(('public', 'proxies', 'without_server'), self._consent)
        if self._settings['use_warp'] and not self._settings['hide_address']:
            may['warp'], jobs['warp'] = True, self._seek_warp
        if 'tor' in ways and self._settings['use_tor'] and not any(
                row['way'] == 'public' and row['state'] in ('waiting', 'trying') for row in self.steps):
            # The download is long, so it begins as soon as the quickest way of all has failed.
            may['tor'], jobs['tor'], soon = True, self._bring_tor, [*soon, *(way for way in ways[1:] if way == 'tor')]
        for way in dict.fromkeys(soon):
            if way in jobs and may[way] and way not in self._ready and not self._shut:
                self._ready[way] = asyncio.ensure_future(jobs[way]())
                self._ready[way].add_done_callback(lambda task: task.cancelled() or task.exception())

    async def _look(self, fresh=LOOK_FRESH):
        """What kind of network this is: `open`, `limited` to approved sites, `offline` or `unknown`."""
        from ..diagnosis import diagnose
        from .sites import Witness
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
                return 'unknown' if witness.answered else await self._silence(witness)
            except UnblockError:
                return 'unknown'
            if found.active is not None:
                service.found(found)
            else:
                service.finding = None          # Neither state is proven now, so an older proof is of no use.
                if not found.names and not found.addresses and not found.opened:
                    return await self._silence(witness)
        return {True: 'limited', False: 'open'}.get(service.limits(), 'unknown')

    async def _silence(self, witness):
        """Nothing has opened. A network that wants a sign-in, or that lets names through and no site, is not dead."""
        from ..diagnosis import diagnose
        self._cause = 'offline'                 # The reserve has priority until the sign-in check finishes.
        portal, names = await asyncio.gather(diagnose.portal(witness), diagnose.names_answer(witness))
        self._cause = 'sign_in_first' if portal else 'clock_wrong' if witness.dated else 'names_only' if names else None
        return 'offline'

    async def _starters(self, nodes, alternates=()):
        """Probe a small first wave with the usual site and exit checks. Only winners enter the store."""
        from ..nodes import reliable
        from .countries import _banned_keys
        service, generation = self._service, self._generation
        settings = {**self._settings, 'only': 'public', 'allow_public': True}
        excluded = _banned_keys(service) | {entry.node.key for entry, _ in service.entries()}
        candidates = [node for node in (*nodes, *alternates) if node.key not in excluded and node.key[:16] not in service.lists.skip
                      and not service.guard.bad(node)]
        wave = reliable.first(allowed(service, candidates, settings), self.home, service.spread_seed(),
                              preferred={node.key for node in nodes} if alternates else ())
        if not wave:
            raise UnblockError('no_nodes')
        await self._component()
        chosen = await blocking(service.sites.choose, wave, settings, service.connection.options(settings),
                                lambda: generation != self._generation, first=True, budget=3.0, want=3)
        async with self._public_write:
            await blocking(service.store.save_public, chosen, replace=False)
            self._first_picks = chosen
        return dict(only='public', allow_public=True, strategy='fallback')

    async def _test(self, only, budget, *, allow_public=False, nameless=False, checked_only=False):
        """The nodes of one group that open every site. Those that worked here before come first.

        `nameless`: with a choice of a country also public servers that name none. The test sees where they are.
        """
        from ..nodes.profile import proven
        service, generation = self._service, self._generation
        settings = {**self._settings, 'only': only, 'allow_public': allow_public,
                    **({'checked_only': True} if checked_only else {})}

        def there():
            found = self._usable(allow_public, ordered=False, only=only)
            if checked_only:
                found = [node for node in found if proven(node)]
            if nameless and self._settings['country']:
                extra = [node for node in service.usable(True, ordered=False, only=only, country='')
                         if of(service, node) is None]
                if self._settings.get('strict_network'):
                    extra = allowed(service, extra, self._settings)
                found += [node for node in extra if not checked_only or proven(node)]
            found = [node for node in found if node.key[:16] not in service.lists.skip]
            # The next search for a country does not begin with the servers that were silent a moment ago.
            return service.lists.untried(found) if self._settings['country'] and only == 'public' else found
        nodes = there()
        if nodes and self._settings['country'] and only == 'public':
            lists, country = service.lists, self._settings['country']
            has_named = any(of(service, node) == country and service.sites._recent(node) is None for node in nodes)
            has_nameless = any(of(service, node) is None and service.sites._recent(node) is None for node in nodes)
            if has_named:
                lists._step = 'named'
                lists._widened = False
            elif has_nameless:
                if not lists._widened:
                    lists._widened = True
                    lists._last_done = lists._last_total = 0
                lists._step = 'rest'
        if nodes and self._installing is not None:
            await self._component()
            nodes = there()                     # A minute can have passed.
        if not nodes:
            raise UnblockError('no_nodes')
        last = self._memory().get('node')
        before = service.opened.order(self._settings['must_open'])
        hours = service.hours.order()
        country_ranks = service.country_hours.order() if service_fast.COUNTRY_HOUR_ORDER else {}
        stars = service.private.get('stars', {})
        purpose_ranks = getattr(service.truth, '_purpose_ranks', None) or None
        nodes = service_fast.rank_nodes(
            service, nodes, only=only, last=last, before=before, hours=hours,
            country_ranks=country_ranks, stars=stars, seed=service.spread_seed() if only == 'public' else None,
            purpose_ranks=purpose_ranks,
        )
        checks = {entry.node.key: entry.check for entry, _ in service.entries()}
        refused = service.sites.declined(service.sites.wanted(settings))
        head = [node for node in nodes if node.key not in refused and (
            node.key[:16] == last or node.key[:16] in stars or node.key[:16] in before
            or hours.get(node.key[:16], 0) < 0
            or (checks.get(node.key) or {}).get('ok'))][:12]
        if self._anew and only == 'public':
            head = []                           # They have worked, and in one country only. All have the same chance now.
        options, end = service.connection.options(settings), time.monotonic() + budget
        first = service.connection.session is None
        result = dict(only=only, allow_public=allow_public)
        if (only == 'public' and self._settings['strategy'] == 'auto' and not service.private.get('selected')
                and not options.two_paths):
            result['strategy'] = 'fallback'

        def stopped():
            return generation != self._generation
        if head and len(nodes) > len(head) and (len(head) >= 2 or not options.two_paths):
            with suppress(UnblockError):
                known = await blocking(service.sites.choose, head, settings, options, stopped, first=first,
                                       budget=max(min(KNOWN, budget), budget / 3), want=2)
                if not options.two_paths or len(known) >= 2:
                    return result
        await blocking(service.sites.choose, nodes, settings, options, stopped, first=first,
                       budget=max(5.0, end - time.monotonic()), want=3)
        return result

    async def _connect(self, way, extra):
        """Switch the connection on, or over to the new way. Until now nothing has been changed."""
        self._mark_time('connect')
        connection = self._service.connection
        settings = {**self._settings, 'without_server': False, **extra}
        await self._component()
        await blocking(connection.check, settings)      # A thread that outlives a cancellation has started nothing.
        if way == 'without_server' and connection._helper is not None:
            connection._helper[0].use(None if extra.get('plain') else self._service.strategy())
        switched = connection.session is not None
        before, nodes = connection.settings, self._running_nodes()
        if settings.get('pairs'):
            self._service.shield.proved = None
            # No program gets into two servers before they are proved in use.
            settings['proving'] = f'proof-{secrets.token_hex(12)}'
        starting = connection.begin(settings)
        core_started = time.monotonic()
        # A cancellation must still let the start return the system settings under its own lock.
        await asyncio.shield(asyncio.wrap_future(starting))
        self._phases.record('core_start', time.monotonic() - core_started)
        self._mark_time('verify')
        if connection.code or connection.session is None:
            code, connection.code = connection.code or 'no_working_node', None
            raise UnblockError(code)
        if way != 'without_server' and connection.session.state()['state'] == 'no_node':
            raise UnblockError('no_working_node')       # A running session takes the new servers also when none answers.
        if switched and settings['chain'] and any(
                (await self._service.sites.live(self._service.sites.ours(settings), connection.session.port)).values()):
            raise UnblockError('sites_not_open')    # Two servers can only be tried together. A start does it itself.
        if settings.get('pairs'):
            try:
                return await self._proved()
            except UnblockError as exc:
                await (connection.without(exc.detail, before, nodes) if switched else connection.give_up())
                raise
        away = way != 'without_server' and self._service.options()['avoid_countries']
        verify_started = time.monotonic()
        hidden = await self._service.guard.proved(self._measure) if settings['hide_address'] or away else None
        if settings['hide_address'] or away:
            self._phases.record('exit_proof', time.monotonic() - verify_started)
        if settings['hide_address'] and (code := self._refused(hidden)):
            ident = self._exit[0]               # It works, but not for what the person has asked for.
            await (connection.without(ident, before, nodes) if switched else connection.give_up())
            raise UnblockError(code, ident)
        if self._elsewhere():
            raise UnblockError('other_country', self._exit[0])

    def _running_nodes(self):
        """The servers of the connection that runs now."""
        session, nodes = self._service.connection.session, []
        # A rollback resolves the auxiliary servers again, separately from the main pool.
        exits = getattr(getattr(session, 'options', None), 'country_exits', ())
        extras = {key[1:17] for item in exits if (key := item.partition('>')[2]).startswith('!')}
        for row in session.state()['nodes'] if session is not None else ():
            if row['id'] in extras:
                continue
            with suppress(UnblockError):        # It may have been deleted meanwhile.
                nodes.append(self._service.find(row['id']))
        return nodes

    # Whose address the sites see

    async def _ask_direct(self):
        """The address of this computer, once for each network and never through the connection itself."""
        asking = self._ready.get('direct')
        if asking is not None and asking is not asyncio.current_task() and not asking.done():
            await asyncio.shield(asking)
        place, connection = self._service.network(), self._service.connection
        if (self._direct is None or self._direct[0] != place) and not connection.captured():
            here = self._service.exits.here()
            started = time.monotonic()
            found = await exit_address()
            self._phases.record('own_address', time.monotonic() - started)
            # A card has begun meanwhile, so this may be the address of the server, or the computer is somewhere else now.
            if connection.captured() or here != self._service.exits.here():
                return
            self._direct = (place, found) if found else None

    def known_address(self):
        """The address of this computer, if somebody has asked for it in this network."""
        return self._direct[1] if self._direct is not None and self._direct[0] == self._service.network() else None

    async def own_address(self):
        """The address of this computer for a check that the person asks for, or None when it is not known."""
        await self._ask_direct()
        return self.known_address()

    async def _measure(self, again=False):
        """Whether the present node shows another address: True, False, or None when nobody can tell.

        `again`: the person wants to know it once more. The last answer stands until there is a new one.
        """
        view = self._service.connection.view()
        ident, task = view['current'] and view['current']['id'], self._ready.get('direct')
        if not again or self._exit[0] != ident:
            self._exit, self._country = (ident, None), None
        self._address = None
        if view['way'] in (None, 'without_server') or ident is None:
            return None
        if task is not None:
            with suppress(Exception):
                await asyncio.shield(task)
        await self._ask_direct()                # Nothing to do when it is known for this network.
        if self._service.connection.session is None:
            return None                         # It has ended during the question before.
        place, here = self._service.network(), self._service.exits.here()
        connection = self._service.connection
        sealed = connection.settings.get('only') == 'sealed'
        if (not again and not sealed and not connection.settings.get('pairs') and not connection.settings.get('chain')
                and service_fast.REUSE_FRESH_EXIT):
            own = self.known_address()
            if own is not None:
                with suppress(UnblockError):
                    node = self._service.find(ident)
                    fresh = self._service.exits.lately_fresh(node, service_fast.FRESH_PROOF_AGE)
                    need_country = bool((self._settings or {}).get('country')
                                        or self._service.options()['avoid_countries'])
                    if (fresh is not None and hides(node, fresh, own) is True
                            and (not need_country or getattr(fresh, 'country', None) is not None)):
                        self._exit, self._where = (ident, True), place
                        self._country = getattr(fresh, 'country', None)
                        self._address = fresh
                        self._service.guard.note('address', True, ident)
                        if self._country and self._service.private.get('seen', {}).get(ident) != self._country:
                            with suppress(UnblockError):
                                await blocking(self._service.private.merge, 'seen', **{ident: self._country})
                        return True
        found = self._address = await (exit_address(connection.through(), allow_warp=True) if sealed
                                       else exit_address(connection.through()))
        if found is not None and place == self._service.network() and (connection.view()['current'] or {}).get('id') == ident and not (
                connection.settings.get('pairs')):
            with suppress(UnblockError):        # The rule goes by the last answer, also when it is a worse one.
                self._service.exits.keep(tuple(map(self._service.find, connection.settings['chain'] or [ident])), found, here)
            connection.look()
        if self._exit[0] == ident and here == self._service.exits.here():
            self._exit, self._where = (ident, None), place
            if sealed:
                pair = self._service.shield.current()
                own = self.known_address()
                if found is None:
                    hidden = None
                elif not getattr(found, 'warp', False):
                    hidden = False
                elif own is not None and (':' in found) == (':' in own) and found == own:
                    hidden = False
                elif pair is not None and found in (pair.first.address, pair.first.node.server):
                    hidden = False
                else:
                    hidden = True
                self._exit = ident, hidden
            else:
                with suppress(UnblockError):        # Deleted meanwhile, and then nobody can tell.
                    node = self._service.find(ident)
                    if found is None and not again:     # It has answered before it was taken, some minutes ago at most.
                        found = self._service.exits.lately(node)
                    self._exit = ident, hides(node, found, self.known_address())
            self._country = getattr(found, 'country', None)
            if connection.settings.get('pairs') and self._exit[1] is False:
                self._service.shield.proved = None      # Two servers and one address: that is no pair any more.
                connection.look()
            self._service.guard.note('address', self._exit[1], ident)
            if self._country and self._service.private.get('seen', {}).get(ident) != self._country:
                with suppress(UnblockError):    # The list and the card name the country that sites see.
                    await blocking(self._service.private.merge, 'seen', **{ident: self._country})
        return self._exit[1]

    def _refused(self, hidden):
        """Why the present server does not keep the wish for another address, or None. Not to know is no proof."""
        return None if not self._settings['hide_address'] else refusal(
            hidden, self._country, country_only=self._settings['country_only'])

    async def place(self, ident):
        """The country where sites see this server. None when it is not clear or another one runs.

        What this connection has measured already is not asked for a second time.
        """
        if self._exit[0] != ident or self._country is None:
            await self._measure()
        return self._country if self._exit[0] == ident else None

    def _elsewhere(self):
        """Whether the sites see the present server in another country than the chosen one."""
        wanted = self._settings['country']
        return self._exit[0] is not None and (bool(wanted) and self._country not in (None, wanted)
                                              or avoided(self._service, self._exit[0], self._country, self._settings))

    def unmeasured(self):
        """What was seen behind a server is true for that connection, or in that network, and not for the next one."""
        self._exit, self._country, self._address = (None, None), None, None

    def hidden(self, ident):
        """What was measured for this node in the present network, or None. In another one it may stand at home."""
        return self._exit[1] if ident is not None and self._exit[0] == ident and (
            self._where == self._service.network()) else None

    def again(self):
        """The person wants the address to be measured once more. The answer counts like that about a new server."""
        if not self.running and self.way not in (None, 'without_server') and (self._task is None or self._task.done()):
            if self.way in ('double', 'sealed'):
                return self._service.shield.invalidate()        # `tick` proves the whole pair anew.
            self._learn = []
            self._spawn(lambda: self._follow(again=True))

    async def _follow(self, again=False):
        """The connection has moved to another node. It has to hide the address as well, if that was asked for."""
        if self.way in ('double', 'sealed'):
            return await self._take_over()
        measure = self._service.guard.proved(partial(self._measure, True)) if again else self._measure()
        code = self._refused(await measure)
        if code == 'address_unknown' and self._learn:
            code = None                         # The last of three questions decides.
        if code or self._elsewhere():
            with suppress(UnblockError):
                self._service.sites.drop([self._service.find(self._exit[0])], code or 'other_country')
            connection = self._service.connection
            if code:
                await connection.without(self._exit[0])
            await self._search(self.way)

    # Memory of networks

    def _hash(self):
        # Without a server is a fine way only while the address may be seen, so each wish has its own memory.
        return self._service.place(' hidden' if self._settings and self._settings['hide_address'] else '')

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
        if self._vain is not None and not self.running and not self.active:
            return self._hope(now)
        if self.running or not self.active and not self._again:
            return
        if self._unproved():                    # Before anything else: its traffic is on the way already.
            if self._proving is None or self._proving.done():
                if self._task is not None and not self._task.done():
                    self._task.cancel()         # It looks for spare pairs, and that can wait.
                    self._generation += 1
                self._spawn(self._take_over)
                self._proving = self._task
            return
        if self._again:
            if (place := self._service.network()) and place != self._stuck:
                self._stuck, self._again = place, min(self._again, now + SETTLED)   # Another network may let us out.
            if now >= self._again and not self.walled():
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
            self.unmeasured()                   # And a server that hid the address may stand in it.
            self._service.sites.clear()
            if self._service._lists is not None:
                self._service._lists._found.clear()
            self._service.sites.soon(3)
        dead = state in ('off', 'no_node') or connection.code in ('sites_not_open', 'no_working_node', 'auth')
        if state == 'on' and not dead:
            self._cause = None                  # The network lets us through, whatever was seen before.
        if state == 'on' and not dead and self._dead > now - PATIENCE:
            self._dead = 0.0
        elif dead and not self._dead:
            self._dead = now
        if connection.settings.get('game_mode') and (state == 'on' or self._service.game.holds):
            if dead and not self._service.game.holds:
                self._dead = 0.0
            return
        if self._dead and now - self._dead >= PATIENCE:
            return self._resume()
        busy = self._task is not None and not self._task.done()
        if self.way == 'without_server' and self._unanswered(now):
            self._service.sites.soon(0)
        if not busy and self._spare_wanted(now):
            self._spawn(self._more_pairs)
            return
        if self._detour and not busy and now >= self._peek and not (connection.captured() or self.shielded):
            self._peek = now + LOOK_AGAIN
            self._spawn(self._go_back)
            return
        current = connection.session.state()['current'] if state == 'on' else None
        if current and current['id'] != self._exit[0]:
            self._learn = [now + pause for pause in LEARN]      # One lost answer must not leave a server without its country.
        if not busy and current and self._learn and now >= self._learn[0]:
            if current['id'] != self._exit[0]:
                self._exit, self._country = (current['id'], None), None
            del self._learn[0]
            if self._country is None or self._exit[1] is None and self._settings['hide_address']:
                self._spawn(self._follow)
                return
        own = frozenset(node.key for node in self._usable(False, only='keys'))
        if own - self._own and self.way != 'own' and not busy and now >= self._calm and not self.shielded:
            self._own = own
            self._spawn(self._prefer_own)
            return
        if (state == 'on' and current and not busy and not self.shielded
                and self.way in ('public', 'own', 'reserve')
                and not connection.settings.get('chain')
                and connection.settings.get('strategy') != 'manual'
                and not self._service.private.get('selected')
                and now >= self._upgrade and now >= self._calm):
            from ..nodes.profile import proven
            with suppress(UnblockError):
                if not proven(self._service.find(current['id'])):
                    self._upgrade = now + LOOK_AGAIN
                    self._spawn(self._prefer_checked)

    def parted(self):
        """The person has no server of his own any more, by his own act."""
        self._loyal = False

    def hurry(self):
        """The person has answered, or his own server has. The next try begins now, or as soon as it has its time."""
        self._hurried = True
        if self._again:
            self._again = time.monotonic()

    async def _obey(self):
        """Nothing goes past the connection from the press on, if that was promised, before anything is looked for."""
        connection = self._service.connection
        if not connection.starting:
            connection._wanted = dict(self._settings)
        obeying = asyncio.ensure_future(connection.obey(dict(self._settings)))
        await asyncio.shield(obeying)           # Whoever cancels us ends the connection, and that waits for it.

    def _expect(self):
        """This press was in vain. `_hope` goes on from here when the network changes or recovers, ninety minutes in all."""
        if self.code in _NO_WAY:
            now = time.monotonic()
            self._until = self._until or time.time() + HOPE     # The other clock stands still while a laptop sleeps.
            self._vain = SimpleNamespace(place=self._service.network(), new=None, ask=now + SIGNED_IN,
                                         probe=now + SHUTDOWN_RETRY[0], probes=0)

    def _hope(self, now):
        """The last press found no way. Another network, a sign-in, or an outage ending is worth the same search again."""
        vain, place = self._vain, self._service.network()
        if self._cause == 'clock_wrong' and not 0 < self._until - time.time() <= HOPE:
            self._until, vain.ask = time.time() + HOPE, now     # The person has set it.
        if not 0 < self._until - time.time() <= HOPE or self._base is None:
            self._vain = None
        elif not place or place == vain.place:
            vain.new = None
            if self._cause in _WAITS and now >= vain.ask and (self._task is None or self._task.done()):
                vain.ask = now + SIGNED_IN
                self._spawn(self._signed_in)
            elif self._cause not in _WAITS and now >= vain.probe and (self._task is None or self._task.done()):
                vain.probes += 1
                vain.probe = now + SHUTDOWN_RETRY[min(vain.probes, len(SHUTDOWN_RETRY) - 1)]
                self._spawn(self._check_back)
        elif vain.new is None or vain.new[0] != place:
            vain.new = place, now + SETTLED     # An address can change twice while a network comes up.
        elif now >= vain.new[1]:
            self._again_with_core()
            self._resume()

    async def _check_back(self):
        """Lightweight check on the same network after an outage or shutdown."""
        from ..diagnosis import diagnose
        network = self._service.sites.direct()
        if self._vain is None or await diagnose.portal(network):
            return
        if self.network == 'limited':
            found = await diagnose.whitelist(network)
            if found.active is not False:
                return
        elif not await diagnose.names_answer(network):
            return
        if self._vain is not None and not self.running:
            self._service.finding, self.running = None, True
            self._service.sites.clear()
            self._again_with_core()
            await self._search()

    def _again_with_core(self):
        if not self._service.core()['installed']:
            self._install()                     # It could not be downloaded before.

    async def _signed_in(self):
        """The network has stopped to answer with its own page: go on from where the search had to end."""
        from ..diagnosis import diagnose
        network = self._service.sites.direct()
        if self._cause == 'clock_wrong' and await self._service.truth.clock():
            return
        if self._vain is None or await diagnose.portal(network) or not await diagnose.names_answer(network):
            return
        if self._vain is not None and not self.running:
            self._service.finding, self.running = None, True
            self._service.sites.clear()         # What was seen through a wrong clock or a closed door is no result.
            self._again_with_core()
            await self._search()

    def _resume(self):
        if self._task is not None:              # It looks for something better, and now nothing works at all.
            self._task.cancel()
            self._generation += 1
        self._service.sites.clear()             # What passed before may be exactly what has died.
        self._service.finding = None            # The network itself may have changed a minute ago.
        self._hid = self._hid or self._hides
        self._service.shield.proved = None      # A pair that comes back has to show again what it does.
        self.running, self._dead = True, 0.0
        self._service.connection.code = None
        self._service.event('looking_for_another_way')
        way = self.way
        self._spawn(lambda: self._search(way))

    async def _undo(self, generation):
        if generation == self._generation:      # Else a newer search or a stop has come first.
            self.way, self.steps = None, []
            await self._service.connection.give_up()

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
        if await self._service.truth.talking():
            return                              # It would cut a call or a game. The next look comes soon.
        for pause in (0, TWICE):
            await asyncio.sleep(pause)
            if await self._look(0) != 'open':
                return
        self.network = 'open'
        self._service.sites.clear()             # What did not open under the limits may open now.
        if self.way == 'own' and not self._service.connection.settings['chain']:
            self._detour = False                # A key that works under limits is the ordinary way already.
            return self._service.event('whitelist_off')     # The person still wants to know that they are over.
        self._single = True                     # The way back leads to one server or to none, not to the pair.
        try:
            # Not the way without a server: the present one hides the address and works.
            for way in ('own', 'public') if self._consent else ('own',):
                if await self._prefer(way):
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
        connection.code, self.way, self._loyal = None, way, way == 'own'
        self.steps = [dict(way=item, state='chosen' if item == way else 'skipped', code=None) for item in self._order()]
        self._remember(way)
        return True

    async def _prefer_own(self):
        """A key of the person has appeared. It takes over from a stranger's server if it opens everything."""
        if await self._service.truth.talking():
            self._own, self._calm = frozenset(), time.monotonic() + 60      # Not in the middle of a call or a game.
            return
        self._single = self.network != 'limited'        # Two servers are a detour where one is enough.
        await self._prefer('own')

    async def _prefer_checked(self):
        """Leave an unchecked server when a checked one is found beside it."""
        if await self._service.truth.talking():
            self._calm = time.monotonic() + 60
            return
        connection, hid = self._service.connection, self._hides
        before = connection.settings
        ways = ('own', 'public') if self._consent else ('own',)
        if self.way == 'reserve' and self._consent:
            ways = ('own', 'reserve', 'public')
        for way in ways:
            only = 'keys' if way == 'own' else way
            allow_public = way != 'own'
            if hid and way == 'own' and all(map(self._at_home, self._keys())):
                continue
            try:
                with self._service.sites.aside():
                    found = await self._test(only, BUDGET.get(way, 20.0), allow_public=allow_public, checked_only=True)
                    await self._connect(way, found)
                    if hid and await self._measure() is False:
                        raise UnblockError('address_visible')
            except (UnblockError, _Skip):
                connection.code = None
                if connection.settings is not before and connection.settings != before:
                    self.lost()
                    return
                continue
            connection.code, self.way, self._loyal = None, way, way == 'own'
            self.steps = [dict(way=item, state='chosen' if item == way else 'skipped', code=None) for item in self._order()]
            self._remember(way)
            return
        self._upgrade = time.monotonic() + NO_RETURN


def _tuned(settings):
    """To hide the address everything has to go through the server, not only the listed sites."""
    wish = promised(settings)
    hidden = wish or bool(settings['country'])      # Another country is another address.
    return {**settings, 'hide_address': hidden, 'country_only': hidden and not wish,
            'mode': 'all' if wish or hidden and settings['mode'] == 'blocked' else settings['mode']}


def _rows(order=WAYS):
    return [dict(way=way, state='waiting', code=None) for way in order]


def reached(service, wish, answer_ports, listen):
    """How others may reach this computer during a connection, checked: see `start` in `service_actions`.

    A connection that runs keeps both when it is changed from elsewhere, for example on the page: the administrator
    at the other end of SSH must not lose his terminal by that. `wish` are the settings of the new one.
    """
    from ..connection import remote_access
    from ..nodes.model import port
    running = service.connection.session is not None and not wish.get('without_server')
    now = service.connection.settings if running else {}
    found = {name: now[name] for name in REACHED if now.get(name)}
    if answer_ports:
        found['answer_ports'] = [port(item) for item in answer_ports]
    elif 'answer_ports' not in found and wish['device'] and (ports := remote_access.kept((), wish['kill_switch'])):
        found['answer_ports'] = ports
        if wish['kill_switch']:                 # The terminal has said it. The page tells it in its list of events.
            service.event('way_in_open', ', '.join(map(str, ports)))
    if listen is not None:
        password = listen.get('password')
        if listen.keys() != {'port', 'password'} or type(password) is not str:
            raise UnblockError('lan_needs_password')
        if not (12 <= len(password) <= 255 and password.isascii() and password.isprintable() and ' ' not in password):
            raise UnblockError('weak_secret')
        found['listen'] = dict(port=port(listen['port']), password=password)
    return found


def _pressed(service, remember, **fields):
    service.promise.press(fields, once=not remember)


@job('auto.start', key='auto', begun=_pressed, allow_public=(bool, None), remember=(bool, True), must_open=(list, None),
     system_proxy=(bool, None), device=(bool, None), kill_switch=(bool, None), hide_address=(bool, None),
     country=(str, None), use_tor=(bool, None), use_warp=(bool, None), loyal=(bool, False), shield=(str, None),
     entry_country=(str, None), own_place=(str, None), checked_only=(bool, None), direct_apps=(list, None),
     apps_mode=(str, None), answer_ports=(list, None), listen=(dict, None), weak_link=(bool, None),
     strict_network=(bool, None), two_paths=(bool, None), site_countries=(dict, None),
     game_mode=(bool, None), purpose=(str, None))
async def auto_start(service, job, remember, loyal, answer_ports, listen, purpose=None, **changes):
    """Connect without a key. `allow_public` is the yes to servers and proxies of strangers, and is saved as such.
    `use_tor` lets the search download and use Tor when everything faster has failed, and `use_warp` is the acceptance
    of Cloudflare's terms (`warp.TERMS_URL`) by the person.

    The component is installed when it is missing: the button says its size. With `hide_address` only a way
    counts that shows the sites another address, also where nothing is blocked. `loyal` is explained at `start`.
    """
    from . import purpose as service_purpose
    job.pressed = time.monotonic()
    changes = given(changes)
    purpose_val = service_purpose.clean(purpose) if purpose is not None else None
    if purpose_val is not None and remember:
        service.private.set(purpose=purpose_val)
    others = await blocking(reached, service, {**service.options(), **changes}, answer_ports, listen)
    if 'must_open' in changes:
        changes['must_open'] = service.sites.clean(changes['must_open'])
    if 'direct_apps' in changes:
        changes['direct_apps'] = clean_programs(changes['direct_apps'], service.options()['direct_apps'])
    if 'apps_mode' in changes:
        changes['apps_mode'] = clean_apps_mode(changes['apps_mode'])
    if 'site_countries' in changes:
        from .rules import clean_site_countries
        changes['site_countries'] = clean_site_countries(changes['site_countries'])
    if not remember and 'system_proxy' not in {**service.private.get('options', {}), **changes}:
        changes['system_proxy'] = False
    if 'country' in changes:
        changes['country'] = clean(changes['country'])
        if not changes['country']:              # The fastest one is not the one that was picked by hand.
            service.private.forget('selected')
    changes = checked(service.options(), changes)
    before = service.options()
    undo = {'shield': before['shield']} if remember and changes.get('shield', before['shield']) != before['shield'] else None
    if remember:
        await blocking(service.save_options, {**changes, 'auto': True})
        service.private.set(auto_asked=True, more_asked=service.private.get('more_asked') or (
            True if changes.keys() & {'use_tor', 'use_warp'} else None))
    extra = {'purpose': purpose_val} if purpose_val is not None else {}
    return await service.auto.work(job, {**service.options(changes), **others, **extra, 'saved': remember, 'undo': undo,
                                         'once': not remember, 'loyal': loyal,
                                         'apps_once': [name for name in APPS if name in changes]})


@job('reserve.refresh', key='reserve')
async def reserve_refresh(service, job):
    """Live public servers for a day when nothing can be downloaded. Alive is all that is known of them."""
    agreed(service.options()['allow_public'])
    return await service.reserve.refresh(job)
