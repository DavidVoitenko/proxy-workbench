"""The open-internet service of one data folder: one connection, its tools and its jobs.

`Service.act` answers the requests of the desktop page and of the command line.
Nothing starts with the import or with the object. The first request takes the
lock of the folder, so one process owns the connection; another process of the
same person passes its requests to that owner over a private local channel.

Closing stops everything in the order that protects the owner: first the system
proxy returns to its previous settings, then the core and the tools stop. The
core and the helper programs also end with this process after a crash, and the
next start gives back what a crash left behind.
"""
from __future__ import annotations

import asyncio
import atexit
from collections import deque
from contextlib import suppress
from dataclasses import replace
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
import weakref

from proxy_workbench.base import i18n
from proxy_workbench.network import pace
from ..nodes.model import UnblockError
from ..servers.portmap import load_private, save_private
from .connection import OPTIONS, Connection, broken_promise
from .promise import Promise, background_press, by_itself
from .exit import Exits
from .jobs import ACTIONS, Confirmations, Jobs, Loop, blocking, code_of, failure, report
from .many import Many
from .notices import Notices
from .controls.pause import Pause
from .controls.previous import Previous
from .controls.visited import Visited
from .strange import Strange
from . import rules as service_rules, stay as service_stay
from .truth import Truth


_TOOLS = dict(desync=dict(running=False, port=None, strategy=None), telegram=dict(running=False, port=None),
              tor=dict(running=False, progress=0), sharing=dict(running=False, guests=0, used=0),
              homeexit=dict(running=False, waiting=False),
              homepc=dict(enabled=False, running=False, stopped_by_protection=False,
                          counts=dict(pending=0, active=0, revoked=0, expired=0, connected=0), peers=[]))
_REPORT_FRESH = 3600                # how long a diagnosis describes the network
_MAX_REPLY = 64 * 1024 * 1024
#: Failures of a download that a block of the host looks like.
_BLOCKED = ('source_unreachable', 'source_timeout', 'source_tls_error', 'source_dns_error', 'source_private_address')
#: Seconds without an answer until a download is also tried through the bypass.
_PATIENT = 4.0
# Names of the session's events for the interface. None hides a technical one.
_EVENTS = dict(started=None, online=None, supervisor_error=None, node_found='connected')
_owners = weakref.WeakValueDictionary()
_owners_lock = threading.Lock()


class Private:
    """A small private JSON file. A damaged one counts as empty and is replaced by the next change."""

    def __init__(self, path):
        self.path, self._lock, self._values = Path(path), threading.RLock(), None

    def _load(self):
        if self._values is None:
            try:
                values = load_private(self.path, {})
            except UnblockError:
                values = {}
            self._values = values if type(values) is dict else {}
        return self._values

    def get(self, name, default=None):
        """A value of another type than the default is damaged too. JSON knows a tuple only as a list."""
        with self._lock:
            value, kind = self._load().get(name, default), list if type(default) is tuple else type(default)
            return value if default is None or type(value) is kind else default

    def set(self, **changes):
        """Change some values. None removes one."""
        with self._lock:
            values = {name: value for name, value in {**self._load(), **changes}.items() if value is not None}
            if values != self._values:
                save_private(self.path, values)
                self._values = values

    def forget(self, name):
        """Remove a value. On a full disk the file catches up with the next change, but nothing here stops."""
        with self._lock:
            if name in self._load():
                self._values = {key: value for key, value in self._values.items() if key != name}
                with suppress(UnblockError):
                    save_private(self.path, self._values)

    def merge(self, name, **changes):
        """Change some entries of one saved object. None removes one, and an empty object disappears."""
        with self._lock:
            values = {**self.get(name, {}), **changes}
            self.set(**{name: {key: value for key, value in values.items() if value is not None} or None})


def _place(promised, seen):
    """The country of a server: what a check has seen, and until then what the seller promises."""
    return dict(country=seen or promised, country_checked=seen is not None, promised=promised,
                other_country=bool(seen and promised and seen != promised))


def _kept(values):
    """One line for the interface about each program of the person. The rest of the record is private."""
    return {name: dict(path=values[name]['path']) if name in values else None
            for name in ('psiphon', 'tunnel', 'volunteer')}


class Service:
    """The owner of the connection of one data folder. `act` never raises."""

    tick = 1.0                      # seconds between two looks at the connection and the tools
    patience = 5.0                  # for the recovery process of the system proxy after a crash
    returns = 0, 15, 60, 300        # pauses before the attempts to connect again after a restart

    def __init__(self, data, *, manager=None, timing=None, extra=None, control=False):
        self.data = Path(data)
        self.folder = self.data / 'unblock'
        pace.CURRENT.share(self.data)   # One account of the home router with the process that checks proxies.
        self.manager, self._timing, self.extra = manager, timing, dict(extra or {})
        self.private, self.marks = Private(self.folder / 'service.json'), Private(self.folder / 'running.json')
        self.loop, self.confirm = Loop(), Confirmations()
        self.jobs = Jobs(self.loop)
        self.promise = Promise(self)    # the one rule about what may be open
        self.pause = Pause(self)        # some minutes without the VPN, or an end after an hour
        self.previous = Previous(self)  # the server before the last change by hand
        self.visited = Visited(self)    # the countries that were used last
        self.connection, self.truth, self.exits = Connection(self), Truth(self), Exits(self)
        self.tools, self.edges, self.finding = {}, {}, None
        self.picked, self.rotator, self.wizard, self.dns_switch = None, None, None, None
        self._tries, self._uploads, self.dns_recovery = deque(maxlen=500), None, False
        self.returning = None           # how `_come_back` connects, until it is done or the person presses Stop
        self._presses = 0               # incremented on every manual start/stop so background attempts step aside
        self._press_lock = threading.RLock()
        self._retire_pending = False
        self._retire_task = None
        self.restoring = False          # The start is giving back the settings of a run that was cut off.
        self.coming = False             # A connection that was on is about to come back for the first time.
        self._cloud_environment = None
        self.application = None         # the proxy part of the desktop application, see `service_proxies`
        self._sites = self._found = self._approved = self._auto = self._reserve = self._lists = self._passing = None
        self._guard = self._shield = self._opens = self._opened = self._hours = None
        self._game = self._pins = self._country_hours = self._first_way = None
        from ..connection.warm import WarmCore
        self.warm = WarmCore(self.data)
        self.strange = Strange(self)    # the VPN turns itself on in a network that is not the person's
        self.many = Many(self)          # an address by the clock, a check by the clock, a port for each profile
        self.warp = None                # the WARP node that the search tries or uses, see `service_ways`
        self.essential = set()          # tasks that must end by themselves, such as a modem that comes back
        self._life, self._lock, self._server = threading.RLock(), None, None
        self._want_control, self._closed, self._watching = control, False, False
        self._events, self._store, self._friend, self._bridge = deque(maxlen=100), None, None, None
        self._home_exit = self._peers = None
        self._core_held = None                  # Since when the core cannot be read.
        self._list, self._core, self._tor, self._network = (None, ()), (None, None), (0.0, False), (float('-inf'), '')
        self._spread_seed = None
        self._giving = asyncio.Lock()
        self.notices, self.names, self.exit = Notices(self), service_rules.Names(self.folder), service_rules.Exit()
        self.language = lambda: i18n.LANG   # The desktop application knows which one the page speaks.
        #: One download of Tor and one registration at WARP at a time, whether a search needs it or a quiet hour.
        self.fetching, self.registering = asyncio.Lock(), asyncio.Lock()
        self.home = None                # the devices of the home behind this computer, see `home`; only in the container

    # Life

    def open(self):
        """Become the owner of the folder. Raises `already_running` when another process is."""
        with self._life:
            if self._closed:
                raise UnblockError('disabled')
            if self._lock is not None:
                return self
            from proxy_workbench.base.maintenance import exclusive_lock
            lock = exclusive_lock(self.folder / 'service.lock')
            try:
                self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                lock.__enter__()
            except RuntimeError:
                raise UnblockError('already_running') from None
            except OSError:
                raise UnblockError('store_unwritable') from None
            self._lock = lock
            with _owners_lock:
                _owners[id(self)] = self
            if self._want_control:
                self._listen()
        with suppress(UnblockError):        # Without free space the next start does it.
            if self.store.repair():
                self.event('keys_recovered')
        if self._left_marks() or self._left_connected() or self.connection.adopted:
            self.restoring, self.coming = bool(self.marks.get('system_proxy')), self._left_connected()
            self.loop.submit(self._recover())
        if self._want_control and (self.folder / 'volunteer.json').exists():
            self.loop.submit(self._volunteer())
        if self._want_control and self.home_exit_wanted():
            from ..sharing.home_exit_actions import come_back as open_home_exit
            self.loop.submit(open_home_exit(self))
        self.uploads.sweep()
        self.opened.clean()
        self.hours.clean()
        self.country_hours.clean()
        if self._want_control:
            self.loop.submit(service_stay.retire(self))
            self.loop.submit(self.opened.keep())
            from .devices import come_back
            self.loop.submit(come_back(self))
            self.loop.submit(self._look_at_dns())
            self.loop.submit(self.reserve.keep())
            from . import ways as service_ways
            self.loop.submit(service_ways.keep(self))
        self.many.opened()
        if self._want_control:
            self.strange.begin()
        return self

    async def _look_at_dns(self):
        """An interrupted change of the DNS settings can leave the computer without names at all."""
        from .network import dns_left
        with suppress(UnblockError):
            self.dns_recovery = await blocking(dns_left, self)
            if self.dns_recovery:
                self.event('dns_recovery')

    async def _volunteer(self):
        """A bridge that the person turned on comes back with the application, as its preview said."""
        from .programs import bridge_tool
        with suppress(UnblockError):
            bridge = await blocking(self.volunteer)
            if bridge.state()['enabled']:
                await blocking(bridge.start)
                await self.hold('volunteer', bridge_tool(bridge))

    def left_behind(self):
        """Whether an earlier process ended without giving the settings of the computer back."""
        return self.marks.path.exists() and self._left_marks()

    def _left_marks(self):
        return any(self.marks.get(name) for name in ('system_proxy', 'sharing', 'homeexit', 'door'))

    def home_exit_wanted(self):
        from ..sharing.home_exit import wanted
        return wanted(self.data)

    def waiting(self):
        """Whether the start of the application has something to finish or a consent to follow."""
        return (self.left_behind() or (self.folder / 'volunteer.json').exists() or self.home_exit_wanted() or self.reserve_wanted()
                or self._left_connected() or self.many.wanted() or self.strange.wanted()
                or (service_stay.ALLOWED and service_stay.elevated_helper.outdated()))

    def _listen(self):
        from proxy_workbench.desktop import host as desktop
        from proxy_workbench.desktop.control import ControlServer
        # A portable copy refuses to start again while a socket lies in its folder, also one that a crash left there.
        layout = SimpleNamespace(data=self.folder, portable=desktop._portable_session is not None)
        self._server = ControlServer(layout, lambda request: self.act(request.get('payload')))
        address = self._server.start()
        if address:
            with suppress(UnblockError):    # On a full disk only the command line does not find us.
                save_private(self.folder / 'owner.json', dict(address=address, token=self._server.token))

    async def _recover(self):
        """Finish what a crash interrupted: the system proxy first, then the router ports."""
        try:
            if self.marks.get('system_proxy'):
                await self.give_back()
        finally:
            self.restoring, self.coming = False, self._left_connected()
        try:
            await self.connection.take_over()
            await self.close_ports()
            if self._left_connected():
                await self._come_back()
        finally:
            self.coming = False

    def _left_connected(self):
        """Whether the application ended while connected."""
        return self.application is not None and (
            bool(self.private.get('resume')) or self.pause.kind == 'pause' or not self.promise.back())

    def _noted(self):
        """How to connect again. The note is a file that any program of the account can write. So it can name one of our two
        ways to connect and nothing else, least of all a yes to a window of the system.
        """
        way = self.private.get('resume')
        if type(way) is not dict or way.get('action') not in ('start', 'auto.start'):
            return dict(action='start')
        return {name: way[name] for name in ('action', 'only', 'without_server', 'loyal') if name in way}

    async def _come_back(self):
        """Connect again after a restart of the application or of the computer, as the person left it.

        After a login the network appears a little later than the application, so a few attempts follow.
        Any command of the person ends them. A VPN card for the whole computer needs the person, because the system
        asks for a password, unless he has allowed the lasting helper. Without it at least the browser is protected,
        and `truth` says that it is no more.
        """
        from .shield import LATER
        from . import wake as service_wake
        # What was closed by the rule comes back closed, and looks for a server with the saved choices.
        if not await self.pause.over():
            return
        connection, self.returning = self.connection, self._noted()
        whole, pauses, presses = True, deque(self.returns), self._presses

        def obsolete():
            return (self._closed or self.returning is None or self._presses != presses
                    or not self._left_connected() or connection.starting or self.auto.active
                    or (connection.session is not None and not connection.holding and (whole or not self.promise.alone)))

        await connection.obey()
        try:
            while pauses:
                await service_wake.wait(self, pauses.popleft())
                for _ in range(120):
                    if await blocking(self.network):
                        break
                    await service_wake.wait(self, 1)
                if obsolete():
                    return
                partly = self.options()['device'] and not (whole and await blocking(service_stay.comes_back, self))
                if obsolete():
                    return
                if self.returning.get('without_server') and not self.promise.back():
                    self.returning = dict(action='start')
                reply = await by_itself(self, {**self.returning, **(
                    dict(remember=False, device=False, system_proxy=True) if partly else {})}, presses=presses)
                self.coming = False         # From here on the connection itself says what it does.
                if self.options()['device']:
                    reply = service_stay.with_search(self, reply)
                job = self.jobs.get(reply['job']) if 'job' in reply else None
                while connection.starting or job is not None and job.state == 'running':
                    await asyncio.sleep(.2)
                self.truth.came_back(partly)
                if job is not None and job.state == 'cancelled' and not self._closed:
                    self.private.set(resume=None)       # By the person, not by the end of the application.
                if (not partly and whole and self.options()['device'] and self.promise.alone
                        and service_stay.card_failed(self, reply)):
                    if self._closed or self.returning is None or self._presses != presses:
                        return
                    whole = False           # The helper did not manage it. At least the browser, as without one.
                    pauses.appendleft(0)
                    continue
                if not reply['ok'] or connection.session is not None or connection.code not in (
                        'no_working_node', 'nothing_worked', 'offline', *LATER):
                    return
        finally:
            self.returning = None

    async def close_ports(self):
        with suppress(UnblockError):
            if self.marks.get('sharing'):
                await blocking(self.friend().ports.recover)
                self.marks.forget('sharing')
        with suppress(UnblockError):
            # One that comes back takes its old rule away by itself.
            if self.marks.get('homeexit') and 'homeexit' not in self.tools and not self.home_exit().wanted:
                home = self.home_exit()
                await blocking(home.recover)
                if not home.left_open:
                    self.marks.forget('homeexit')
        with suppress(UnblockError):
            if self.marks.get('door'):
                from ..sharing.door_actions import recover
                await blocking(recover, self)

    async def give_back(self, *, confirmed=False, keep=False, quiet=False):
        """Return the system settings of an interrupted connection, or give up the claim to them.

        Settings that somebody else has changed stay as they are, only our record is closed. If
        something of ours is left in them, the person has to ask (`confirmed`), and if our address
        is still in use, to insist (`keep`). Returns `restored`, `released` or None.
        """
        async with self._giving:
            if not self.connection.unsettled():
                return None                 # A working switch returns them by itself.
            try:
                done = await blocking(self._give_back, self.marks.get('system_proxy'), confirmed, keep)
            except Exception as exc:
                if not quiet:
                    self.event('system_proxy_failed', reason=code_of(exc, 'recover')[0])
                if confirmed:
                    raise UnblockError('system_proxy_failed') from None
                return None
            self.marks.forget('system_proxy')
            if done:
                self.event('system_proxy_restored' if done == 'restored' else 'system_proxy_changed')
            return done

    def _give_back(self, port, confirmed, keep):
        from proxy_workbench.network.system_proxy import ProxyError
        from proxy_workbench.network.system_proxy_watch import standing_by
        from ..connection.runtime import SystemProxy
        system = SystemProxy(None, self.manager)
        manager = system._manager
        # After a power cut nobody is left who would do it, and then every second here is one without internet.
        helped = not confirmed and standing_by(manager.switch.directory)
        end = time.monotonic() + (self.patience if helped else 0)
        while (waiting := system.status()['state'] == 'recovery') and time.monotonic() < end:
            time.sleep(.1)
        if not waiting:                     # The recovery process of the switch usually finishes first.
            if port and system.status().get('holder') == manager.owner:
                raise UnblockError('session_busy')      # Our last switch still waits for a password.
            return 'restored' if port else None
        with suppress(ProxyError):          # Not every system can look without changing anything.
            if not confirmed and manager.action({'action': 'inspect'}).get('port') not in (None, port):
                return None                 # The journal of another feature of the application.
        with suppress(UnblockError):        # A person may have to type a password.
            system.recover(confirmed=True, timeout=120.0 if confirmed else 15.0)
        if (state := system.status())['state'] != 'recovery':
            if state['state'] == 'stopping':
                raise UnblockError('session_busy')
            return 'restored'
        try:
            manager.release(confirmed=confirmed, keep=keep, port=None if confirmed else port)
        except ProxyError as exc:
            if str(exc) == 'recovery_available':        # It can still be restored, only this attempt failed.
                raise UnblockError(state['code'] or 'recovery_pending') from None
            raise
        return 'released'

    def close(self):
        """Stop everything this object started. Safe to repeat and from any thread."""
        with self._life:
            if self._closed:
                return
            self._closed = True
            with _owners_lock:
                _owners.pop(id(self), None)
            server, self._server = self._server, None
        self.jobs.cancel_all()
        self.confirm.clear()
        self.warm.close()
        if self._lock is not None:
            with suppress(Exception):
                self.loop.run(self._shut(), 210 if self.essential else 60)
        self.loop.close()
        pace.CURRENT.quiet_here = False     # The rest of the application has the network for itself again.
        if server is not None:
            with suppress(OSError):
                (self.folder / 'owner.json').unlink()
            server.stop()
        with self._life:
            if self._lock is not None:
                self._lock.__exit__(None, None, None)
                self._lock = None

    async def _shut(self):
        with suppress(Exception):
            await self.auto.leave()
        with suppress(Exception):
            await self.connection.stop()
        self.warm.close()
        from . import fast as service_fast
        with suppress(Exception):
            await service_fast.close_trace_clients()
        await self.guard.close()
        with suppress(Exception):
            self.game.close()
        with suppress(Exception):
            await self.many.close()
        await asyncio.gather(*(self.drop(name) for name in list(self.tools)), return_exceptions=True)
        self.uploads.drop()
        if self.essential:
            await asyncio.wait(set(self.essential), timeout=140)

    # Requests

    def accept_launch(self, accept):
        """Commit a launch only if no manual start/stop superseded the current background attempt."""
        expected = background_press()
        with self._press_lock:
            if expected is not None and (self._closed or self._presses != expected):
                return False
            accept()
            return True

    def act(self, payload):
        """Answer one request of the interface. A failure is `{'ok': False, 'code': ...}`."""
        from . import actions as service_actions, jobs as actions      # noqa: F401  (the first one registers them)
        name = payload.get('action') if type(payload) is dict else None
        try:
            action, fields = actions.read(payload)
            if name in ('start', 'auto.start', 'stop') and background_press() is None:
                with self._press_lock:
                    self._presses += 1
            self.notices.asked(name)
            self.strange.asked(name)
            if not action.local:
                try:
                    self.open()
                except UnblockError as exc:
                    if exc.code != 'already_running':
                        raise
                    return self._forward(payload, name)
            self.pause.asked(name)              # Only here, where the connection is. Another process would begin one of its own.
            return dict(ok=True, **actions.perform(self, action, fields))
        except Exception as exc:
            return failure(exc, name if type(name) is str and name in actions.ACTIONS else 'request')

    def _forward(self, payload, name):
        """Another process owns the folder. Without an answer from it the saved list is still readable."""
        try:
            return ask(self.folder, payload)
        except UnblockError:
            if name != 'state':
                raise
        return dict(ok=True, **self.state())

    # Nodes

    @property
    def store(self):
        if self._store is None:
            from ..nodes.store import Store
            self._store = Store(self.data)
        return self._store

    @property
    def uploads(self):
        with self._life:
            if self._uploads is None:
                from .files import Uploads
                self._uploads = Uploads(self.folder)
            return self._uploads

    @property
    def sites(self):
        with self._life:
            if self._sites is None:
                from .sites import Sites
                self._sites = Sites(self)
            return self._sites

    @property
    def proxies(self):
        with self._life:
            if self._found is None:
                from .proxies import Found
                self._found = Found(self)
            return self._found

    def friend(self):
        with self._life:
            if self._friend is None:
                from ..sharing.friend import Sharing
                self._friend = Sharing(self.data)
            return self._friend

    def home_exit(self):
        with self._life:
            if self._home_exit is None:
                from ..sharing.home_exit import HomeExit
                self._home_exit = HomeExit(self.data)
            return self._home_exit

    def peers(self):
        """The one list of devices that may come in, for the computer at home and for Minecraft with a friend.

        Both windows write the same file. With a copy for each of them a removed device would come back.
        """
        from proxy_workbench.vpn.peers import PeerStore
        with self._life:
            if self._peers is None or not self._peers.in_use and not self._peers.path.exists():
                self._peers = PeerStore(self.data)
            store = self._peers
        store.sync()
        return store

    def volunteer(self):
        with self._life:
            if self._bridge is None:
                from ..ways.volunteer import Volunteer
                self._bridge = Volunteer(self.data)
            return self._bridge

    def network(self):
        """A private name of the current network. The store keeps only its salted hash."""
        at, name = self._network
        if time.monotonic() - at > .5:          # A long list asks once for each of its nodes.
            from proxy_workbench.base.local_network import route_addresses
            # The host part of an IPv6 address changes every day.
            name = ' '.join(':'.join(item.split(':')[:4]) if ':' in item else item for item in route_addresses())
            self._network = time.monotonic(), name
        return name

    def place(self, more=''):
        """The current network as a salted hash. What opens under limits and without them is remembered apart."""
        salt = self.private.get('auto_salt', '')
        if not salt:
            salt = secrets.token_hex(16)
            with suppress(UnblockError):
                self.private.set(auto_salt=salt)
        name = self.network() + more + (' limited' if self.auto.limits else '')
        return hmac.new(salt.encode(), name.encode(), hashlib.sha256).hexdigest()[:32]

    def spread_seed(self):
        """A random 53-bit seed made once on this device and kept locally. Never sent anywhere."""
        if self._spread_seed is None:
            saved = self.private.get('spread_seed')
            if type(saved) is int and 1 <= saved < (1 << 53):
                self._spread_seed = saved
            else:
                from ..nodes import spread
                self._spread_seed = spread.new_seed()
                with suppress(UnblockError):
                    self.private.set(spread_seed=self._spread_seed)
        return self._spread_seed

    @property
    def passing(self):
        with self._life:
            if self._passing is None:
                from ..diagnosis.passing import Passing
                self._passing = Passing(self)
            return self._passing

    def entries(self):
        """Saved nodes under the names the person gave them. Read again only after a change."""
        try:
            info = os.stat(self.store.path)
            stamp = info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            stamp = None
        names, network = self.private.get('names', {}), self.network()
        key = stamp, tuple(names.items()), network
        if self._list[0] != key or stamp is None:
            rows = []
            for entry in self.store.entries(network=network):
                label = names.get(entry.node.key[:16])
                rows.append(replace(entry, node=replace(entry.node, name=label)) if label else entry)
            self._list = key, tuple((entry, entry.node.public()) for entry in rows)
        return self._list[1]

    def ranked(self, nodes, settings):
        """In a network with an approved list the nodes at approved addresses come first. The reserve is in order."""
        nodes = list(nodes)
        if not self.limits() or settings['strategy'] in ('fallback', 'manual') or settings.get('only') == 'reserve':
            return nodes
        from ..ways import whitelist
        if self._approved is None:
            self._approved = whitelist.Lists()
        return [row.node for row in whitelist.rank(nodes, self._approved)]

    @property
    def auto(self):
        with self._life:
            if self._auto is None:
                from .auto import Auto
                self._auto = Auto(self)
            return self._auto

    @property
    def game(self):
        with self._life:
            if self._game is None:
                from .game import Game
                self._game = Game(self)
            return self._game

    @property
    def guard(self):
        with self._life:
            if self._guard is None:
                from .guard import Guard
                self._guard = Guard(self)
            return self._guard

    @property
    def shield(self):
        with self._life:
            if self._shield is None:
                from .shield import Shield
                self._shield = Shield(self)
            return self._shield

    @property
    def reserve(self):
        with self._life:
            if self._reserve is None:
                from .reserve import Reserve
                self._reserve = Reserve(self)
            return self._reserve

    @property
    def lists(self):
        with self._life:
            if self._lists is None:
                from .countries import Lists
                self._lists = Lists(self)
            return self._lists

    @property
    def opens(self):
        with self._life:
            if self._opens is None:
                from ..nodes.opens import Opens
                self._opens = Opens(self)
            return self._opens

    @property
    def opened(self):
        with self._life:
            if self._opened is None:
                from .one_site.opened import Opened
                self._opened = Opened(self)
            return self._opened

    @property
    def hours(self):
        with self._life:
            if self._hours is None:
                from .one_site.fit import Hours
                self._hours = Hours(self)
            return self._hours

    @property
    def pins(self):
        with self._life:
            if self._pins is None:
                from .one_site.fit_more import Pins
                self._pins = Pins(self)
            return self._pins

    @property
    def first_way(self):
        with self._life:
            if self._first_way is None:
                from .one_site.first_way import FirstWay
                self._first_way = FirstWay(self)
            return self._first_way

    @property
    def country_hours(self):
        with self._life:
            if self._country_hours is None:
                from .fast import CountryMemory
                self._country_hours = CountryMemory(self)
            return self._country_hours

    def warm_up(self):
        """Pre-warm an idle core in the background when the window opens and no session runs yet."""
        if (self.warm.enabled and not self._closed and self.connection.session is None
                and self.core()['installed']):
            self.warm.schedule()

    def reserve_wanted(self):
        """Whether the reserve is renewed by itself: only while the consent to public servers stands."""
        return self.options()['allow_public'] and bool(
            self.private.get('auto_asked') or (self.folder / 'reserve.json').exists())

    def usable(self, public, *, ordered=True, only=None, country=None):
        """Enabled nodes for a session. `ordered` keeps the person's order, otherwise the best come first.

        `only` is one group: `found`, `own` or `public` of the store, `keys` for everything of the person,
        `reserve`, `tor` for the running Tor or `warp` for the WARP of the search. `country` is the choice of a search or a connection that is not
        saved, "" for every country. By default it is the saved one.
        """
        from . import countries as service_countries
        banned = service_countries._banned_keys(self)
        if only == 'reserve':
            return service_countries.only(
                self, [node for node in self.reserve.nodes(packed=True) if node.key not in banned], country) if public else []
        if only == 'warp':
            return [self.warp] if self.warp is not None else []
        if only == 'tor':
            return [tool.node for name, tool in list(self.tools.items()) if name == 'tor' and tool.node]
        entries = [entry for entry, _ in self.entries() if entry.enabled and (
            only is None or only in entry.groups or only == 'keys' and entry.node.source == 'personal')]
        if not ordered:
            entries.sort(key=lambda entry: 1 if entry.check is None else 0 if entry.check['ok'] else 2)
        else:                               # Strangers are the reserve, whenever somebody added a key of his own.
            entries.sort(key=lambda entry: entry.node.source != 'personal')
        nodes = [entry.node for entry in entries if not self.guard.bad(entry.node) and (
            entry.node.source == 'personal' or entry.node.key not in banned)] + [
            tool.node for name, tool in list(self.tools.items())
            if tool.node and (only is None or only == 'keys' and name != 'tor')]
        if not public:
            nodes = [node for node in nodes if node.source == 'personal']
        if not ordered and (found := self.recent()) is not None:
            from ..diagnosis.diagnose import rank_nodes
            nodes = rank_nodes(nodes, found)
        return service_countries.only(self, nodes, country)

    def find(self, ident):
        """One node by its public id, whether it is saved or belongs to a running tool."""
        tools = [tool.node for tool in list(self.tools.values()) if tool.node]
        reserve = self.reserve.nodes(packed=True) if self.connection.settings.get('only') == 'reserve' else ()
        for node in (*(entry.node for entry, _ in self.entries()), *tools, *reserve, *filter(None, [self.warp]), *self.shield.nodes()):
            if node.key[:16] == ident:
                return node
        raise UnblockError('unknown_node')

    def save_nodes(self, nodes):
        """Add derived nodes to the person's list. Returns the ids. The format keeps every setting."""
        nodes = list(nodes)
        self.store.add_text(json.dumps(dict(proxies=[node.outbound() for node in nodes])))
        return [node.key[:16] for node in nodes]

    def remember(self, rows):
        """Keep test results for the list. A failed write must not break a connection."""
        rows = list(rows)
        with suppress(UnblockError):
            self.store.record(rows, network=self.network())
        with suppress(UnblockError):
            self.hours.learn(rows)
        from . import countries as service_countries
        with suppress(UnblockError):
            self.country_hours.learn(rows, lambda node: service_countries.of(self, node))

    # What was measured in this network

    def found(self, report):
        """Remember a diagnosis together with the network it describes."""
        self.finding = time.monotonic(), report, self.network()

    def recent(self):
        """The last diagnosis if it is fresh and of the current network, else None."""
        if self.finding is None or time.monotonic() - self.finding[0] >= _REPORT_FRESH:
            return None
        return self.finding[1] if self.finding[2] == self.network() else None

    def limits(self):
        """Whether only approved sites open here: True, False or None when nobody has looked lately."""
        found = self.recent()
        return getattr(getattr(found, 'whitelist', found), 'active', None)

    def tried(self, method, worked, *, latency=None, target=''):
        """Note whether a way out worked, for a field report about this network and week."""
        from ..diagnosis.field_report import METHODS, Attempt, week_of
        if method in METHODS:
            self._tries.append((self.network(), week_of(), Attempt(method, int(worked), latency_ms=latency,
                                                                   target=target)))

    def tries(self):
        """Attempts of this network and week, with the helpers that carry traffic now."""
        from ..diagnosis.field_report import Attempt, week_of
        place, health = (self.network(), week_of()), self.connection.health()
        rows = [item for *where, item in self._tries if tuple(where) == place]
        for tool in list(self.tools.values()):
            row = health.get(tool.node.key[:16]) if tool.node is not None and tool.way else None
            if row is not None and row['code'] in (None, 'timeout', 'tls'):
                rows.append(Attempt(tool.way, int(row['code'] is None), latency_ms=row['delay'], target=tool.node.key))
        telegram = self.tools.get('telegram')
        if telegram is not None and telegram.proxy.state()['routes']['web']:
            rows.append(Attempt('telegram_ws', 1))
        return rows

    def fetch(self, *, partial=False, strict=False):
        """A download for subscriptions and lists: through the connection when there is one, else directly.

        A network that blocks the host by its name gets one more try through the bypass without a server. For a list,
        whose time is short, it begins beside a silent first one. A subscription is never asked for twice at once.
        `partial` is for lists: it takes what came of one that was cut. `strict`: never past a connection that is on. That
        is also so while the address has to stay hidden, or nothing may go past the connection: the next renewal tries again.
        """
        from ..ways import desync
        from ..nodes import public_nodes
        view = self.connection.view()
        if view['phase'] == 'paused' and self.promise.hidden_wish():
            async def later(url):
                raise UnblockError('download_failed')       # He agreed that his sites see him, not that we ask around.
            return later

        async def bypass(url):                  # Its names come over encrypted DNS and never lead into this network.
            async with desync.Proxy(self.strategy()) as proxy:
                return await public_nodes.fetcher(proxy=f'http://127.0.0.1:{proxy.port}', partial=partial)(url)

        async def direct(url):
            ear, second = public_nodes.Ear.of_this_task(), None
            first = asyncio.ensure_future(public_nodes.fetcher(partial=partial)(url))
            try:
                await (public_nodes.silence({first}, _PATIENT, [ear]) if partial else asyncio.wait({first}))
                if first.done() and first.exception() is None:
                    return first.result()
                blocked = not first.done() or getattr(first.exception(), 'code', None) in _BLOCKED
                if not blocked or not public_nodes.public_host(urlsplit(url).hostname or ''):
                    return await first
                second = asyncio.ensure_future(bypass(url))
                await asyncio.wait({first, second}, return_when=asyncio.FIRST_COMPLETED)
                for one, other in ((first, second), (second, first)):
                    if one.done() and one.exception() is None:
                        return one.result()
                    if one.done():
                        with suppress(UnblockError):
                            return await other
                return await first                  # Both have failed. The plain one tells why.
            finally:
                running = [task for task in (first, second) if task is not None]
                for task in running:
                    task.cancel()
                await asyncio.gather(*running, return_exceptions=True)
        if self.connection.session is not None and self.connection.settings.get('shield', 'one') != 'one':
            # A failed update must not reveal this computer to a list or subscription publisher.
            strict = True
            if self.shield.shown(view)['phase'] != 'connected':
                async def closed(url):
                    raise UnblockError('download_failed')
                return closed
        if view['phase'] != 'connected':
            if strict and (self.connection.session is not None or self.promise.hidden_wish()):
                async def closed(url):
                    raise UnblockError('download_failed')
                return closed
            return direct
        through = public_nodes.fetcher(proxy=f'http://127.0.0.1:{view["port"]}', partial=partial)

        async def fetch(url):
            try:
                return await through(url)
            except UnblockError:
                # A server can refuse on purpose, and the site of the list would then see who asks.
                if strict or self.connection.session is not None and not self.promise.back():
                    raise
                return await direct(url)
        return fetch

    # The connection and its helpers

    def session(self, settings):
        from ..connection.runtime import Session
        listen = settings.get('listen') or {}       # Other devices use the port, with a password.
        session = Session(self.data, port=listen.get('port') or self.private.get('port', 0),
                          password=listen.get('password'), kill_switch=False,      # The rule decides, see `Ruled`.
                          on_event=self._session_event, timing=self._timing,
                          device=False if self.extra.get('gateway') else None, warm=self.warm)
        session.waits, session.prefers = lambda: self.auto.waits, self._prefers
        session.quiet = lambda: self.promise.alone                                       # No window for an empty chair.
        if self.home is not None:
            session.gate, session.seen = self.home.gate, self.home.arrived
        return session

    def _prefers(self, node):
        """Whether the person wants this server rather than another one that works: his own, a favourite, or the first of
        an order that he has chosen. Among servers of strangers the order is ours, and whoever carries the traffic keeps it:
        a site that sees another address every minute asks for the password again.
        """
        with suppress(UnblockError):
            settings = self.connection.settings if self.connection.session is not None else self.options()
            if settings.get('game_mode'):
                return False
            if self._chosen_order(settings):
                return True
            stars, selected = self.private.get('stars', {}), self.private.get('selected')
            first = self._pair_first(node, settings)
            return any(
                item.source == 'personal' or item.key[:16] in stars or item.key[:16] == selected
                for item in (node, first) if item is not None
            )
        return False

    @staticmethod
    def _chosen_order(settings):
        """Whether the person asked for the list order in this session, not an internal fallback."""
        return (settings.get('strategy') == 'fallback'
                and not settings.get('ladder')
                and settings.get('only') != 'public'
                and not settings.get('pairs')
                and not settings.get('steady_ai'))

    def _pair_first(self, node, settings):
        """The first server of the pair whose exit is `node`, or None."""
        for ident in settings.get('pairs') or ():
            first_id, _, second_id = ident.partition(':')
            if second_id in (node.key, node.key[:16]):
                if (pair := self.shield.pair(ident)) is not None:
                    return pair.first.node
                with suppress(UnblockError):
                    return self.find(first_id)
        return None

    def _session_event(self, row):
        if row['event'] in ('offline', 'core_stopped', 'core_restarted'):
            if self._shield is not None:
                self._shield.invalidate()
            if row['event'] == 'offline':
                if self._lists is not None:
                    self._lists._found.clear()
                if self._auto is not None:
                    self._auto._direct = None       # The next network can have the same local address.
                    self.exits.moved()
                    self._auto.unmeasured()
                    self.guard.seen.pop('address', None)
        if row['event'] in ('online', 'network_changed', 'woke'):
            from . import wake as service_wake
            service_wake.on_session_event(self, row['event'])
        if row['event'] == 'device_lost':       # Other programs go directly already. The browser is closed now, not in a second.
            from . import wake as service_wake
            service_wake.nudge(self)
        if row['event'] == 'probe_failed':
            return None if self.pause.active else self.loop.submit(self.auto.doubt())
        if row['event'] == 'node_rejected' and row.get('node'):
            # The session may end at once, and then nobody would tell which key the core refused.
            self.remember([dict(id=row['node'], code='invalid')])
        code = _EVENTS.get(row['event'], row['event'])
        if code is not None:
            self.event(code, row['name'])

    async def connected(self, port):
        """Called after each change of the connection. Telegram uses the port as its last way out."""
        telegram = self.tools.get('telegram')
        if telegram is not None and hasattr(telegram, 'proxy'):
            telegram.proxy.upstream = f'socks5://127.0.0.1:{port}' if port else None
        if port:
            with suppress(UnblockError):        # Programs keep the address, so the next start asks for it again.
                self.private.set(port=port)
            service_stay.used(self, self.connection.settings)
            self._keep_way(self.connection.settings)
            await self.connection.note(self.connection.health().values())
            current = self.connection.view()['current']
            if current and self.connection.settings['chain']:
                self.tried('chain', True, latency=current['latency_ms'], target=current['id'])
            from .network import entry_follow
            await entry_follow(self)
        else:
            self.guard.over()
            self._keep_way(None)
            await self.drop('entry')
            if self._retire_pending:
                from . import wake as service_wake
                service_wake.nudge(self)

    def _keep_way(self, settings):
        """Note how to connect again if the application ends now. The end of the connection (None) removes the note,
        unless the application is what ends it. A connection for one time and one of the terminal are not repeated.
        """
        if self.application is None or settings is None and self._closed or settings is not None and self.promise.disconnected:
            return
        saved = self._noted() if self.private.get('resume') else None
        if settings is None:
            way = self.returning
        elif settings.get('once'):          # Only the browser after a restart: the next one asks for the same again.
            way = self.returning or (saved if self.truth.partly else None)
        elif settings.get('ladder'):
            options = self.options()
            way = dict(action='auto.start') if options['auto'] or options['shield'] != 'one' else None
        elif settings.get('without_server'):
            way = dict(action='start', without_server=True)
        else:
            way = dict(action='start', only=settings.get('only'))
        if way is not None and settings is not None and not settings.get('without_server'):
            # A return is no press: strangers' servers do not replace a silent own one then without a question.
            current = self.connection.view()['current']
            if (current['source'] == 'personal' if current else bool(saved and saved.get('loyal'))):
                way = dict(way, loyal=True)
        with suppress(UnblockError):
            self.private.set(resume=way)

    def strategy(self):
        """The way of sending that worked last in this network, else the last one anywhere, or the lightest one."""
        from ..ways.desync import DEFAULTS, Strategy
        for saved in (self.passing.known('form'), self.private.get('desync')):
            if saved:
                with suppress(UnblockError):
                    return Strategy.from_dict(saved)
        return DEFAULTS[0]

    def keep_strategy(self, strategy):
        form = strategy.to_dict()
        self.private.set(desync=form)
        self.passing.note(form=form)

    async def hold(self, name, tool):
        """Register a running tool. An earlier one of the same name is closed first."""
        await self.drop(name)
        self.tools[name] = tool
        self.wake()

    async def drop(self, name):
        tool = self.tools.pop(name, None)
        if tool is None:
            return False
        try:
            async with asyncio.timeout(20):
                await tool.close()
        except Exception as exc:
            report(exc, f'{name}.stop')
        if tool.node is not None and tool.node.key[:16] in self.connection.health():
            self.connection.renew()
        return True

    def wake(self):
        """Watch the connection and the tools while any of them runs."""
        with self._life:
            if self._watching or self._closed:
                return
            self._watching = True
        self.loop.submit(self._watch())

    async def _watch(self):
        from . import wake as service_wake
        due = time.monotonic() + 600
        while True:
            await service_wake.wait(self, self.tick)
            for tool in list(self.tools.values()):
                if tool.refresh is not None:
                    with suppress(Exception):
                        await blocking(tool.refresh)
            try:
                paused = await self.pause.tick()
                await self.connection.tick()
                self._yield()
                if paused:                      # Every question through our port would go directly now, and say something else.
                    self.game.tick()            # Whoever may come in from outside still loses it in time.
                    await self.notices.tick()
                    continue
                self.previous.tick()
                self.visited.tick()
                self.sites.tick()
                self.auto.tick()
                self.exits.tick()
                self.guard.tick()
                await self.notices.tick()
                await service_rules.follow(self)
                await self.truth.tick()
                self.game.tick()
                await self.pins.tick()
                await self.first_way.tick()
                await self.proxies.tick()
                await self.many.tick()
                if self.home is not None:
                    self.home.tick()
                if time.monotonic() >= due:
                    due = time.monotonic() + 600
                    await self._renew_subscriptions()
            except Exception as exc:
                report(exc, 'watch')
            with self._life:
                if (not self.tools and self.connection.session is None and not self.connection.starting
                        and not self.auto.active and not self.auto.hoping and not self.notices.pending and not self.pause.pending
                        and not self.game.inviting):
                    self._watching = False
                    pace.CURRENT.quiet_here = False
                    return

    def _yield(self):
        """A working connection keeps its room in the home router. A dead one is what the search has to replace."""
        session = self.connection.session
        pace.CURRENT.quiet_here = not self.auto.running and session is not None and session.state()['state'] == 'on'
        pace.CURRENT.tell()                     # A check runs in a process of its own.

    async def _renew_subscriptions(self):
        """While connected, download the subscriptions whose time has come."""
        if self.connection.view()['phase'] == 'connected':
            rows = await self.store.refresh(self.fetch(), due=True)
            if any(row.state == 'updated' for row in rows):
                self.connection.renew()

    # What the interface shows

    def event(self, code, name=None, **more):
        """`more` is a `reason` or the `site` the person asked for."""
        self._events.append(dict(at=int(time.time()), code=code, name=name,
                                 **{key: value for key, value in more.items() if value}))

    def options(self, changes=None):
        """The saved choices of the person, with `changes` for one connection."""
        saved = {**self.private.get('options', {}), **(changes or {})}
        saved.update(self.guard.completed(saved))
        result = {**(changes or {})}
        for name, value in OPTIONS.items():
            raw = saved.get(name, value)
            if type(raw) is not type(value):
                raw = value
            result[name] = dict(raw) if type(raw) is dict else raw
        return result

    def save_options(self, changes):
        """Remember what the person chose, and only that: a default must stay a default."""
        if 'must_open' in changes:
            changes = dict(changes, must_open=self.sites.clean(changes['must_open']))
        if 'country' in changes:
            from .countries import clean
            changes = dict(changes, country=clean(changes['country']))
        from .shield import checked
        changes = checked(self.options(), changes)
        if 'direct_apps' in changes:
            changes = dict(changes, direct_apps=service_rules.clean_programs(changes['direct_apps'], self.options()['direct_apps']))
        if 'apps_mode' in changes:
            changes = dict(changes, apps_mode=service_rules.clean_apps_mode(changes['apps_mode']))
        if 'avoid_countries' in changes:
            changes = dict(changes, avoid_countries=service_rules.clean_countries(changes['avoid_countries']))
        if 'site_countries' in changes:
            changes = dict(changes, site_countries=service_rules.clean_site_countries(changes['site_countries']))
        changes = service_rules.one_wish(self.options(), changes)
        self.connection.options(self.options(changes))      # Refuses what the core would refuse later.
        strange = self.options()['strange_on']
        self.private.set(options={**self.private.get('options', {}), **changes})
        if 'strange_on' in changes:
            self.strange.changed(strange)
        if 'must_open' in changes:
            self.opened.clean()
        self.hours.clean()
        self.country_hours.clean()
        if changes.get('use_warp') is False:
            from ..ways import warp
            warp.delete_accounts(self.folder)
            if self._shield is not None:
                self._shield._warp_cache = (None, None)
        self.promise.changed()

    def core(self):
        """The pinned core of this folder. It is verified again only after a file has changed or disappeared.

        An antivirus can take the program away while the application runs. Then it has to be offered again.
        """
        from proxy_workbench.vpn import distribution as vpn_distribution
        try:
            with os.scandir(self.data / 'vpn-core') as files:
                stamp = sorted((item.name, info.st_mtime_ns, info.st_size, info.st_ino, info.st_mode) for item in files
                               if not item.name.startswith('.') and (info := item.stat(follow_symlinks=False)))
        except OSError:
            stamp = 'none'
        if self._core[0] != stamp:
            status, size, name = vpn_distribution.status(self.data), 0, None
            if status.get('code') != 'storage_error':
                self._core_held = None
            elif self._core[1]:                 # An antivirus looks at it for a moment. What was seen last counts until then.
                self._core_held = self._core_held or time.monotonic()
                if time.monotonic() - self._core_held < 10:
                    return dict(self._core[1])
            with suppress(OSError, ValueError, KeyError, TypeError):
                manifest = json.loads(Path(vpn_distribution.__file__).parents[1].joinpath('vpn-cores.json').read_text('utf-8'))
                target = manifest['targets'][status['platform']]
                name = target['archive']
                size = 0 if vpn_distribution.packed(name) else target['archive_size']
            self._core = stamp, dict(installed=status['ok'], version=status['version'], download_bytes=size,
                                     platform=status['platform'], archive=name)
        return dict(self._core[1])

    def cloud_keys(self):
        """Providers with an access key. The keychain is not asked: that can open a window of the system."""
        if self._cloud_environment is None:
            from ..servers.cloud_ip import ENVIRONMENT
            self._cloud_environment = {provider for provider, names in ENVIRONMENT.items()
                                       if any(os.environ.get(name) for name in names[0])}
        return sorted({*self._cloud_environment, *self.private.get('cloud_keys', {})})

    def tor_available(self):
        """Whether a Tor can be started here: the one of the person or our own component."""
        from ..ways import tor, tor_bundle
        if time.monotonic() >= self._tor[0]:
            self._tor = time.monotonic() + 30, bool(tor_bundle.installed(self.data) or tor.find())
        return self._tor[1]

    @staticmethod
    def _tor_size():
        from ..ways import tor_bundle
        with suppress(Exception):               # An unknown computer has no such component.
            return tor_bundle.pin().archive_size
        return 0

    def rows(self):
        from . import countries as service_countries
        from ..nodes.store import exact
        health, result = self.connection.health(), []
        promised, seen = self.private.get('promised', {}), {**self.private.get('countries', {}), **self.private.get('seen', {})}
        place, stars = self.network(), self.private.get('stars', {})
        for entry, public in self.entries():
            row, check = health.get(public['id']), entry.check
            last = check and dict(ok=check['ok'], latency_ms=check['delay'], code=check['code'], at=check['at'])
            if row is not None:
                last = dict(ok=row['code'] is None, latency_ms=row['delay'], code=exact(row['code'], check and check['code']),
                            at=int(time.time()))
            result.append(dict(public, subscription=next(iter(entry.subscriptions), None), enabled=entry.enabled,
                               last=last, group=next((item for item in entry.groups if item != 'public'), None),
                               **{**_place(promised.get(public['id']), seen.get(public['id'])), 'country': service_countries.of(self, entry.node)},
                               star=public['id'] in stars, checks=self.sites.about(entry.node, place)))
        for tool in list(self.tools.values()):
            if tool.node is not None:
                row = health.get(tool.node.key[:16])
                result.append(dict(tool.node.public(), subscription=None, enabled=True, last=row and dict(
                    ok=row['code'] is None, latency_ms=row['delay'], code=row['code'], at=int(time.time())),
                    group=None, **_place(None, None), checks=self.sites.about(tool.node, place)))
        return result

    @staticmethod
    def capabilities():
        """What this computer can do besides the system proxy."""
        try:
            from ..connection import elevated
        except ImportError:
            return dict(device=False)
        return dict(device=bool(elevated.available()))

    def state(self):
        """Everything the page shows. No keys, passwords, links or subscription addresses."""
        # Read before the connection. The list of thousands of servers between them takes long enough for it to begin.
        restoring, returning = (self.restoring or self.coming) and not self.pause.active, self.returning is not None
        tools = {name: dict(values) for name, values in _TOOLS.items()}
        tools['tor'].update(available=self.tor_available(), download_bytes=0 if self.tor_available() else self._tor_size())
        from proxy_workbench.base.vault import ProfileVault
        vault_info = ProfileVault(self.data).status(probe=False)
        vault_error = None
        try:
            tools['proxies'] = self.proxies.view()
        except UnblockError as exc:
            if exc.code not in ('vault_locked', 'vault_key_lost'):
                raise
            vault_error = exc.code
            tools['proxies'] = {}
        # A computer that has just started waits for its network and its router.
        tools['homeexit']['waiting'] = 'homeexit' not in self.tools and self._home_exit is not None and self._home_exit.wanted
        from ..sharing import homepc as service_homepc
        tools['homepc'] = service_homepc.view(self, safe=True)
        for name, tool in list(self.tools.items()):
            tools[name] = {**tools.get(name, {}), 'running': True, **tool.view(),
                           **({'id': tool.node.key[:16]} if tool.node is not None else {})}
        try:
            if vault_error is not None:
                raise UnblockError(vault_error)
            nodes = self.rows()
            subscriptions = [dict(
                id=row['id'], host=row['host'], name=row['name'], count=row['nodes'], updated=row['updated'],
                error=row['error'], used=(row['traffic'] or {}).get('used'), total=(row['traffic'] or {}).get('total'),
                expires=row['expires'], enabled=row['enabled']) for row in self.store.subscriptions()]
            pins_view = self.pins.view()
            game_view = self.game.view()
        except UnblockError as exc:
            if exc.code not in ('vault_locked', 'vault_key_lost'):
                raise
            nodes, subscriptions = [], []
            pins_view = dict(enabled=False, paused=None, items=[], waiting=[])
            opts = self.options()
            game_view = dict(
                enabled=bool(opts.get('game_mode')),
                active=False,
                nat=None,
                ping=None,
                baseline=None,
                silent=None,
                holds=False,
                minecraft=dict(
                    enabled=bool(opts.get('minecraft_direct')),
                    apps=[],
                    servers=[],
                    waits=None,
                    active=False,
                ),
                invite=dict(
                    running=False,
                    stopped_by_protection=False,
                    blocked_by_protection=[],
                    host_tunnel_ip='10.66.0.1',
                    listen_port=51820,
                    gate_tcp_port=None,
                    gate_udp_port=None,
                    counts=dict(pending=0, active=0, revoked=0, expired=0),
                    connected_count=0,
                    peers=[],
                ),
                unsuitable=[],
            )
            vault_info = dict(vault_info, state=exc.code.removeprefix('vault_'))
        return dict(core=self.core(), session=self.shield.shown(self.connection.view()), nodes=nodes, subscriptions=subscriptions,
                    tools=tools, jobs=self.jobs.rows(), events=list(self._events),
                    options=self.options(), capabilities=self.capabilities(),
                    without_server=self.private.get('without_server'),
                    auto=self.auto.view(), guard=self.guard.view(), reserve=self.reserve.view(), many=self.many.view(),
                    pause=self.pause.view(), previous=self.previous.view(), recent=self.visited.rows(),
                    networks=self.strange.view(),
                    truth=self.truth.view(), pins=pins_view, first_way=self.first_way.view(), shield=self.shield.view(), game=game_view,
                    vault=vault_info,
                    saved=dict(address_link=self.private.get('mobile') is not None, cloud=self.cloud_keys(),
                               programs=_kept(self.private.get('programs', {})), rules=service_rules.view(self),
                               opened=len(self.opened.order())),
                    # The start does it alone in a few seconds. Until then there is nothing to report or to press.
                    recovery=not self.restoring and bool(self.marks.get('system_proxy')) and self.connection.unsettled(),
                    # A page that sees neither this nor a connection stops asking, and would miss the one that comes back.
                    restoring=restoring, returning=returning,
                    dns_recovery=self.dns_recovery, stay=service_stay.view(self))


@atexit.register
def _close_owners():
    # One handler for the process. Closing a folder can also close other services.
    with _owners_lock:
        owners = list(_owners.values())
    for service in reversed(owners):
        with suppress(Exception):
            service.close()


def ask(folder, payload, *, timeout=90.0):
    """Send one request to the process that owns the folder."""
    owner = load_private(Path(folder) / 'owner.json')
    connection = None
    try:
        address, token = owner['address'], owner['token']
        if address.startswith('unix://'):
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            target = address.removeprefix('unix://')
        else:
            connection = socket.socket()
            host, _, number = address.removeprefix('tcp://').rpartition(':')
            target = host, int(number)
        connection.settimeout(timeout)
        connection.connect(target)
        connection.sendall(json.dumps(dict(token=token, payload=payload)).encode() + b'\n')
        raw = bytearray()
        while b'\n' not in raw and len(raw) < _MAX_REPLY:
            chunk = connection.recv(65536)
            if not chunk:
                break
            raw += chunk
        reply = json.loads(raw.partition(b'\n')[0])
        if type(reply) is not dict or type(reply.get('ok')) is not bool or not reply['ok'] and 'code' not in reply:
            raise ValueError
        return reply
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise UnblockError('busy') from None
    finally:
        if connection is not None:
            connection.close()


class Panel:
    """The service of one desktop application, reachable only through its own page."""

    def __init__(self, host):
        self.host, self.closed, self.moving = host, False, False
        data = getattr(host.app, 'data', None)
        self.service = Service(data, control=True) if data is not None else None
        if self.service is not None:
            self.service.application = host.app
            self.service.language = lambda: getattr(host, 'language', None) or i18n.LANG
        if self.service is not None and self.service.waiting():
            threading.Thread(target=self._recover, name='unblock-recover', daemon=True).start()

    def _recover(self):
        with suppress(UnblockError):
            self.service.open()

    def brief(self):
        """For the menu of the computer: the phase, and whether one click there is enough to connect."""
        if self.service is None or self.closed:
            return None
        service, view = self.service, self.service.shield.shown(self.service.connection.view())
        server = view['phase'] == 'connected' and view['way'] in ('key', 'public', 'chain')
        options = service.options()
        ready = bool(options['auto'] or service.usable(True) or service.private.get('without_server'))
        country = self._seen(view['current']) if server else None
        pause = service.pause.view()
        # A chain is a choice of its own, and only the page can ask whether it is given up.
        places = ready and service.core()['installed'] and not options['chain'] and not service.extra.get('gateway')
        recent, others = service.visited.menu(country) if places else ([], [])
        return dict(phase=view['phase'], stopping=view['stopping'], failed=view['code'] is not None, ready=ready,
            server=server, country=country, moving=self.moving,
            other=server and view['way'] != 'chain' and 'countries.other' in ACTIONS and service.connection.steady(),
            pause=dict(kind=pause['kind'], until=pause['until'], can=pause['can']), previous=service.previous.view() is not None,
            places=dict(chosen=options['country'], recent=recent, others=others) if places else None)

    def _seen(self, current):
        """The country that a check through this server has seen, or None. What its owner says is no answer."""
        auto = self.service.auto
        if current is None:
            return None
        return (auto._country if auto._exit[0] == current['id'] else None) or self.service.private.get('seen', {}).get(current['id'])

    def other(self):
        """Go on through another server. The page does the same with its own button."""
        self.moving = True
        try:
            return self.service.act(dict(action='countries.other'))
        finally:
            self.moving = False

    def back(self):
        """Return to the server before the last change by hand."""
        self.moving = True
        try:
            reply = self.service.act(dict(action='countries.back'))
        finally:
            self.moving = False
        if not reply['ok'] and not self.service.notices.watched():
            from .truth import _notice
            _notice('noticePreviousGone', self.service.language())
        return reply

    def rest(self, minutes, later=False):
        """A pause of so many minutes, 0 for its end, or with `later` the end of the connection then. Refused when the
        person has to agree first: the page can ask that and a menu cannot.
        """
        name = 'pause.later' if later else 'pause.start'
        return self.service.act(dict(action=name, minutes=minutes) if minutes else dict(
            action='pause.cancel' if later else 'pause.resume'))

    def go(self, country):
        """A country from the menu, "" for the fastest one. The page does the same with its list: a search keeps the
        present connection, and its country as the choice, until a server there is proven.
        """
        service = self.service
        if (options := service.options())['chain']:
            return dict(ok=False, code='not_allowed')
        if options['shield'] != 'one' or options['auto'] and not service.usable(False, country=country):
            return service.act(dict(action='auto.start', country=country))
        if not country and service.private.get('selected'):     # The fastest one is not the one that was picked by hand.
            service.act(dict(action='select', id='auto'))
        return service.act(dict(action='start', country=country))

    def switch(self, on):
        """Connect as the last time, or stop. Returns the reply of the service."""
        service = self.service
        if not on:
            return service.act(dict(action='stop'))
        if service.options()['auto'] or service.options()['shield'] != 'one':
            return service.act(dict(action='auto.start'))
        # Without a server only when nothing that the person has asked for is lost by it.
        alone = not service.usable(True) and broken_promise(service.options()) is None
        return service.act(dict(action='start', without_server=alone))

    def close(self):
        self.closed = True
        if self.service is not None:
            self.service.close()


def handler(app, payload):
    return app._unblock.service.act(payload)
