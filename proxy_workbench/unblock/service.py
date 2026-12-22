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
from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import socket
import threading
import time
from types import SimpleNamespace
import weakref

from .model import Node, UnblockError
from .portmap import load_private, save_private
from .service_jobs import Confirmations, Jobs, Loop, blocking, code_of, failure, report


# The page connects the whole computer unless the person has chosen otherwise: "connected" with a browser
# that goes past the connection would be a lie. The command line asks for it explicitly, see `start`.
OPTIONS = dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True,
               kill_switch=False, allow_public=False, use_desync=False)
_TOOLS = dict(desync=dict(running=False, port=None, strategy=None), telegram=dict(running=False, port=None),
              tor=dict(running=False, progress=0), sharing=dict(running=False, guests=0, used=0))
_LIVE = 200                         # the longest list that a session keeps whole, see `runtime.LIVE_MAX`
_REPORT_FRESH = 3600                # how long a diagnosis may order the nodes
_MAX_REPLY = 64 * 1024 * 1024
# Names of the session's events for the interface. None hides a technical one.
_EVENTS = dict(started=None, online=None, supervisor_error=None, node_found='connected')
_PHASES = dict(off='stopped', on='connected', restarting='reconnecting', offline='reconnecting')
# Why our switch cannot return the settings when somebody else has changed them, or another network is in use.
_FOREIGN = ('settings_changed', 'scope_changed', 'unsupported_settings', 'pac_in_use')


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
        with self._lock:
            return self._load().get(name, default)

    def set(self, **changes):
        """Change some values. None removes one."""
        with self._lock:
            values = {name: value for name, value in {**self._load(), **changes}.items() if value is not None}
            if values != self._values:
                save_private(self.path, values)
                self._values = values


@dataclass
class Tool:
    """A running helper. `view` must answer at once; `close` is a coroutine function; `node` joins the list."""

    view: object
    close: object
    node: Node | None = None
    refresh: object = None          # a blocking call that updates what `view` returns


class Connection:
    """The one session of the service. The steps run one after another in the background."""

    def __init__(self, service):
        self._service, self.session, self._turn = service, None, asyncio.Lock()
        self.generation, self.starting, self.stopping = 0, False, False
        self.settings, self.wants_system, self._retry = dict(OPTIONS), False, 0.0
        self.code = self.reason = None              # Why the last start failed.
        self._refused = False                       # The system or the person said no to the proxy settings.
        self._helper = self._system = self._pinned = self._seen = None
        self._used = frozenset()

    # What a person asked for, checked before anything starts

    def options(self, settings, port=None):
        from .profile import Options
        return Options(strategy=settings['strategy'], mode=settings['mode'], domains=settings['domains'],
                       direct_domains=settings['direct_domains'], chain=settings['chain'],
                       allow_public=settings['allow_public'], desync_port=port, **self._service.extra)

    def prepare(self, settings, port=None):
        """Nodes and options of a start. Raises the reason a person can fix."""
        from . import profile
        if settings['use_desync'] and port is None:
            port = 3
        options = self.options(settings, port)
        nodes = self._service.usable(settings['allow_public'], ordered=settings['strategy'] == 'fallback')
        if not nodes and self._service.usable(True):
            raise UnblockError('public_nodes_need_consent')
        if not nodes and not (settings['use_desync'] and settings['mode'] == 'blocked'):
            raise UnblockError('no_nodes')
        profile.build(nodes, options, mixed_port=1, control_port=2, secret='-')
        return nodes, options

    # Commands, called by request threads

    def start(self, settings, changes=None):
        """Start or replace the settings of a running session. `changes` are the choices to remember."""
        try:
            self.prepare(settings)
        except UnblockError as exc:
            if exc.code != 'public_nodes_need_consent' or self.session is None:
                raise
            # The person took the consent back while strangers' servers carry the traffic.
            self._service.save_options(changes or {})
            self._service.loop.submit(self._withdraw())
            return
        if not self._service.core()['installed']:
            raise UnblockError('core_missing')
        before = self._service.options() if self.session is None else self.settings
        if before['strategy'] == 'manual' != settings['strategy']:
            self._service.private.set(selected=None)
        self._service.save_options(changes or {})
        self.code = self.reason = None
        self._refused = False
        if self.session is None:
            self.settings = dict(settings)
        self.generation += 1
        self.starting = True
        self._service.loop.submit(self._start(self.generation, dict(settings)))
        self._service.wake()

    async def _withdraw(self):
        await self.stop()
        self.code = 'public_nodes_need_consent'
        self._service.event(self.code)

    def select(self, ident):
        """Pin a node, now or for the next start. None returns to the automatic choice."""
        self._service.private.set(selected=ident)
        if self.session is not None and not self.starting:
            self._service.loop.soon(self._choose())

    async def _choose(self):
        async with self._turn:
            await self._pin(self.settings)

    def renew(self):
        """The list of nodes has changed: give the new one to a running session."""
        if self.session is not None and not self.stopping:
            self.generation += 1
            self._service.loop.submit(self._start(self.generation, dict(self.settings)))

    # Steps on the loop

    async def _start(self, generation, settings):
        async with self._turn:
            if generation != self.generation:
                return
            first, before = self.session is None, self.settings
            try:
                port = await self._bypass(settings['use_desync'])
                nodes, options = await blocking(self.prepare, settings, port)
                self.settings, self._used = settings, frozenset(node.key for node in nodes)
                state = await (self._open(nodes, options) if first else self._reload(nodes, options))
                if generation != self.generation:
                    return
                if first and state['state'] != 'on':
                    raise UnblockError(await self._reason(state))
                await self._pin(settings, first)
                if generation != self.generation:
                    return
                # A new list of nodes must not ask again what the system or the person has refused.
                self.wants_system = settings['system_proxy'] and not self._refused
                await self._switch()
                await self._service.connected(self.session.port)
                self.code = self.reason = None
            except Exception as exc:
                code, reason = code_of(exc, 'start')
                if first or code in ('no_nodes', 'public_nodes_need_consent'):
                    await self._end()
                elif generation == self.generation:
                    self.settings = before          # A failed reload keeps the old ones.
                if generation == self.generation:   # Otherwise the person has already asked for something else.
                    self.code, self.reason = code, reason
                    self._service.event(code, reason=reason)
            finally:
                if generation == self.generation:
                    self.starting = False

    async def _open(self, nodes, options):
        self.session = self._service.session(self.settings)
        return await blocking(self.session.start, nodes, options)

    async def _reload(self, nodes, options):
        system, public = self._system, any(node.source != 'personal' for node in nodes)
        if system is not None and system.personal and public:
            await blocking(system.disable)      # It was turned on for the owner's nodes only.
        self.session.kill_switch = self.settings['kill_switch']
        return await blocking(self.session.reload, nodes, options)

    async def _reason(self, state):
        """Why the first start found nothing. A short list is asked once more for the exact reasons."""
        if state['state'] == 'offline':
            return 'offline'
        if state['state'] == 'restarting':
            return 'core_crashed'
        if len(state['nodes']) <= 10:
            with suppress(UnblockError):
                await blocking(self._service.remember, await blocking(self.session.test))
        return 'no_working_node'

    async def _pin(self, settings, first=False):
        """Apply the person's choice of a node to the session."""
        session, chosen = self.session, self._service.private.get('selected')
        if session is None or settings['chain']:
            return
        state, self._pinned = session.state(), chosen
        if chosen is None:
            if state['selected'] != 'auto':
                await blocking(session.select, None)
            return
        row = next((row for row in state['nodes'] if row['id'] == chosen), None)
        if row is None:
            node = next((node for node in self._service.usable(settings['allow_public'])
                         if node.key[:16] == chosen), None)
            if node is None:
                return self._service.private.set(selected=None)
            # A long list was shortened to its working nodes. Continue with those and the chosen one.
            kept = {row['id'] for row in state['nodes'][:_LIVE - 1]}
            nodes = [item for item in self._service.usable(settings['allow_public']) if item.key[:16] in kept]
            await self._reload([node, *nodes], self.options(settings, self._helper and self._helper[1]))
        elif first and row['code'] not in (None, 'not_checked'):
            if settings['strategy'] == 'manual':
                raise UnblockError('node_unavailable')
            return self._service.private.set(selected=None)     # A dead choice must not break an automatic start.
        if state['selected'] != chosen:
            await blocking(session.select, chosen)

    async def _bypass(self, wanted):
        """The local helper that opens sites without a server. It lives as long as the session."""
        if wanted and self._helper is None:
            from . import desync
            proxy = desync.Proxy(self._service.strategy())
            self._helper = proxy, await proxy.start()
        return self._helper[1] if wanted else None

    async def _switch(self):
        """Point the operating system at the port or give back its settings, as the person asked."""
        system = self._system
        if self.wants_system:
            try:
                self._system = system = system or self.session.system_proxy(self._service.manager)
                status = system.status()
                if status['state'] in ('active', 'starting'):
                    return
                if status['state'] == 'off' and not status['available']:
                    raise UnblockError('system_proxy_unsupported')
                if status['state'] == 'recovery':
                    # The record of an earlier connection would refuse this one and every later one.
                    await self._service.give_back(quiet=True)
                    if system.status()['state'] == 'recovery':
                        if not self._service.marks.get('system_proxy'):
                            self._service.marks.set(system_proxy=self.session.port)
                        raise UnblockError('recovery_pending')
                self._retry = time.monotonic() + 5
                self._service.marks.set(system_proxy=self.session.port)
                await blocking(system.enable, confirmed=True, allow_public=self.settings['allow_public'])
            except Exception as exc:
                # The local port goes on working, and the page tells how to use it.
                self.wants_system, self._refused = False, True
                code, reason = code_of(exc, 'system_proxy')
                if not self.stopping:       # A stop also ends an attempt that is still in progress.
                    self._service.event('system_proxy_failed', reason=reason or code)
                await self._settled(told=True)
        elif system is not None and system.status()['state'] not in ('off', 'recovery'):
            await blocking(system.disable)
            await self._settled()

    async def _settled(self, told=False):
        """Forget the note about the system settings, or keep it for `recover` if something of ours is left."""
        from ..system_proxy import ProxyError
        system, marks = self._system, self._service.marks
        if system is None:
            return                          # The note, if there is one, belongs to an earlier connection.
        if system.status()['state'] == 'recovery':
            code = system.status()['code']
            with suppress(ProxyError, OSError):
                await blocking(system._manager.release, port=marks.get('system_proxy'))
            if system.status()['state'] == 'recovery':
                if not told and code and code not in _FOREIGN:
                    self._service.event('system_proxy_failed', reason=code)
                return
        marks.set(system_proxy=None)

    def unsettled(self):
        """Whether no live switch owns the note about the system settings."""
        return self._system is None or self._system.status()['state'] == 'recovery'

    async def tick(self):
        """Once a second: changes made by another process, and the system proxy after an outage."""
        if self.session is None or self._turn.locked() or self.stopping:
            return
        state, entries = self.session.state(), await blocking(self._service.entries)
        if self.session is None or self._turn.locked():
            return
        if entries is not self._seen:
            self._seen = entries
            nodes = self._service.usable(self.settings['allow_public'])
            if state['state'] != 'off' and {node.key for node in nodes} != self._used:
                return self.renew()
        if self._pinned and state['selected'] == 'auto' and self.settings['strategy'] != 'manual':
            # The chosen node died and the session went back to the automatic choice.
            self._pinned = None
            self._service.private.set(selected=None)
        if not self.wants_system or self._system is None or time.monotonic() < self._retry:
            return
        # The switch hands the settings back when no node works. Ask again after that.
        status = self._system.status()
        if status['state'] in ('active', 'starting', 'stopping') or state['state'] != 'on':
            return
        if status['code'] not in ('', 'gateway_unavailable', 'gateway_changed'):
            # A change by somebody else is a decision, and a failure would only repeat itself.
            self.wants_system, self._refused = False, True
            foreign = status['code'] in _FOREIGN
            self._service.event('system_proxy_changed' if foreign else 'system_proxy_failed', reason=status['code'])
            async with self._turn:
                await self._settled(told=True)
            return
        async with self._turn:
            if self.session is not None and self.wants_system:
                await self._switch()

    async def stop(self):
        self.generation += 1
        self.starting, self.stopping, self.code, self.reason = False, True, None, None
        try:
            if (session := self.session) is not None:
                await blocking(self._service.remember, session.state()['nodes'])
                await blocking(session.stop)            # Also ends a start that is still in progress.
            async with self._turn:
                await self._end()
        finally:
            self.stopping = False

    async def _end(self):
        session, helper = self.session, self._helper
        self.wants_system = False
        if session is not None:
            await blocking(session.stop)
            await self._settled()
            if self._service.options()['strategy'] != 'manual':
                self._service.private.set(selected=None)
        self.session = self._helper = self._system = self._pinned = None
        if helper is not None:
            await helper[0].close()
        await self._service.connected(None)

    # What the interface shows

    def view(self):
        session = self.session
        row = session.state() if session is not None else None
        if row is None or row['state'] == 'off' and not self.stopping:
            phase = 'starting' if self.starting else 'stopped'
        elif row['state'] == 'starting' or self.starting and row['state'] in ('no_node', 'offline'):
            phase = 'checking' if row['nodes'] else 'starting'
        else:
            phase = _PHASES.get(row['state']) or ('blocked' if session.kill_switch else 'reconnecting')
        running = phase != 'stopped'
        settings = self.settings if running else self._service.options()
        current, traffic = row and row['current'], row['traffic'] if row else {}
        system = self._system.status() if self._system is not None else dict(state='off', code='')
        # A failed return leaves the computer on our port. A record without a code is not of this connection.
        ours = system['state'] == 'active' or (
            system['state'] == 'recovery' and system['code'] not in ('', *_FOREIGN))
        return dict(
            running=running, phase=phase, code=self.code, reason=self.reason, mode=settings['mode'],
            strategy=settings['strategy'],
            current=dict(id=current['id'], name=current['name'], latency_ms=current['delay']) if current else None,
            port=session.port if running and session is not None else None,
            system_proxy=ours, kill_switch=settings['kill_switch'],
            up=traffic.get('up_total', 0), down=traffic.get('down_total', 0),
            since=int(row['started_at']) if running and row and row['started_at'] else None,
            stopping=self.stopping, selected=self._service.private.get('selected'))

    def health(self):
        """The latest result of each node of the session, by id."""
        rows = self.session.state()['nodes'] if self.session is not None else ()
        return {row['id']: row for row in rows if row['code'] != 'not_checked'}


class Service:
    """The owner of the connection of one data folder. `act` never raises."""

    tick = 1.0                      # seconds between two looks at the connection and the tools
    patience = 5.0                  # for the recovery process of the system proxy after a crash

    def __init__(self, data, *, manager=None, timing=None, extra=None, control=False):
        self.data = Path(data)
        self.folder = self.data / 'unblock'
        self.manager, self._timing, self.extra = manager, timing, dict(extra or {})
        self.private, self.marks = Private(self.folder / 'service.json'), Private(self.folder / 'running.json')
        self.loop, self.confirm = Loop(), Confirmations()
        self.jobs = Jobs(self.loop)
        self.connection = Connection(self)
        self.tools, self.edges, self.finding = {}, {}, None
        self.attempts, self.picked, self.rotator, self.wizard, self.dns_switch = [], None, None, None, None
        self._life, self._lock, self._server = threading.RLock(), None, None
        self._want_control, self._closed, self._watching = control, False, False
        self._events, self._store, self._friend, self._bridge = deque(maxlen=100), None, None, None
        self._list, self._core, self._tor = (None, ()), (None, None), (0.0, False)
        self._giving = asyncio.Lock()

    # Life

    def open(self):
        """Become the owner of the folder. Raises `already_running` when another process is."""
        with self._life:
            if self._closed:
                raise UnblockError('disabled')
            if self._lock is not None:
                return self
            from ..maintenance import exclusive_lock
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            lock = exclusive_lock(self.folder / 'service.lock')
            try:
                lock.__enter__()
            except RuntimeError:
                raise UnblockError('already_running') from None
            self._lock = lock
            atexit.register(_close, weakref.ref(self))
            if self._want_control:
                self._listen()
        if self.marks.get('system_proxy') or self.marks.get('sharing'):
            self.loop.submit(self._recover())
        if self._want_control and (self.folder / 'volunteer.json').exists():
            self.loop.submit(self._volunteer())
        return self

    async def _volunteer(self):
        """A bridge that the person turned on comes back with the application, as its preview said."""
        from .service_actions import bridge_tool
        with suppress(UnblockError):
            bridge = await blocking(self.volunteer)
            if bridge.state()['enabled']:
                await blocking(bridge.start)
                await self.hold('volunteer', bridge_tool(bridge))

    def left_behind(self):
        """Whether an earlier process ended without giving the settings of the computer back."""
        return self.marks.path.exists() and bool(self.marks.get('system_proxy') or self.marks.get('sharing'))

    def waiting(self):
        """Whether the start of the application has something to finish or a consent to follow."""
        return self.left_behind() or (self.folder / 'volunteer.json').exists()

    def _listen(self):
        from ..desktop_control import ControlServer
        layout = SimpleNamespace(data=self.folder, portable=False)
        self._server = ControlServer(layout, lambda request: self.act(request.get('payload')))
        address = self._server.start()
        if address:
            save_private(self.folder / 'owner.json', dict(address=address, token=self._server.token))

    async def _recover(self):
        """Finish what a crash interrupted: the system proxy first, then the router ports."""
        if self.marks.get('system_proxy'):
            await self.give_back()
        await self.close_ports()

    async def close_ports(self):
        with suppress(UnblockError):
            if self.marks.get('sharing'):
                await blocking(self.friend().ports.recover)
                self.marks.set(sharing=None)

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
            self.marks.set(system_proxy=None)
            if done:
                self.event('system_proxy_restored' if done == 'restored' else 'system_proxy_changed')
            return done

    def _give_back(self, port, confirmed, keep):
        from ..system_proxy import ProxyError
        from .runtime import SystemProxy
        system = SystemProxy(None, self.manager)
        manager, end = system._manager, time.monotonic() + (0 if confirmed else self.patience)
        while (waiting := system.status()['state'] == 'recovery') and time.monotonic() < end:
            time.sleep(.1)
        if not waiting:                     # The recovery process of the switch usually finishes first.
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
            server, self._server = self._server, None
        self.jobs.cancel_all()
        self.confirm.clear()
        if self._lock is not None:
            with suppress(Exception):
                self.loop.run(self._shut(), 60)
        self.loop.close()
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
            await self.connection.stop()
        await asyncio.gather(*(self.drop(name) for name in list(self.tools)), return_exceptions=True)

    # Requests

    def act(self, payload):
        """Answer one request of the interface. A failure is `{'ok': False, 'code': ...}`."""
        from . import service_actions, service_jobs as actions      # noqa: F401  (the first one registers them)
        name = payload.get('action') if type(payload) is dict else None
        try:
            action, fields = actions.read(payload)
            if not action.local:
                try:
                    self.open()
                except UnblockError as exc:
                    if exc.code != 'already_running':
                        raise
                    return self._forward(payload, name)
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
            from .store import Store
            self._store = Store(self.data)
        return self._store

    def friend(self):
        with self._life:
            if self._friend is None:
                from .friend import Sharing
                self._friend = Sharing(self.data)
            return self._friend

    def volunteer(self):
        with self._life:
            if self._bridge is None:
                from .volunteer import Volunteer
                self._bridge = Volunteer(self.data)
            return self._bridge

    @staticmethod
    def network():
        """A private name of the current network. The store keeps only its salted hash."""
        from ..local_network import route_addresses
        # The host part of an IPv6 address changes every day.
        return ' '.join(':'.join(item.split(':')[:4]) if ':' in item else item for item in route_addresses())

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

    def usable(self, public, *, ordered=True):
        """Enabled nodes for a session. `ordered` keeps the person's order, otherwise the best come first."""
        entries = [entry for entry, _ in self.entries() if entry.enabled]
        if not ordered:
            entries.sort(key=lambda entry: 1 if entry.check is None else 0 if entry.check['ok'] else 2)
        nodes = [entry.node for entry in entries] + [tool.node for tool in list(self.tools.values()) if tool.node]
        if not public:
            nodes = [node for node in nodes if node.source == 'personal']
        if not ordered and self.finding is not None and time.monotonic() - self.finding[0] < _REPORT_FRESH:
            from .diagnose import rank_nodes
            nodes = rank_nodes(nodes, self.finding[1])
        return nodes

    def find(self, ident):
        """One node by its public id, whether it is saved or belongs to a running tool."""
        tools = [tool.node for tool in list(self.tools.values()) if tool.node]
        for node in (*(entry.node for entry, _ in self.entries()), *tools):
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
        with suppress(UnblockError):
            self.store.record(list(rows), network=self.network())

    def fetch(self):
        """A download for subscriptions and lists: through the connection when there is one, else directly."""
        from . import public_nodes
        direct, view = public_nodes.fetcher(), self.connection.view()
        if view['phase'] != 'connected':
            return direct
        through = public_nodes.fetcher(proxy=f'http://127.0.0.1:{view["port"]}')

        async def fetch(url):
            try:
                return await through(url)
            except UnblockError:
                return await direct(url)
        return fetch

    # The connection and its helpers

    def session(self, settings):
        from .runtime import Session
        return Session(self.data, port=self.private.get('port', 0), kill_switch=settings['kill_switch'],
                       on_event=self._session_event, timing=self._timing)

    def _session_event(self, row):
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
            await blocking(self.remember, self.connection.health().values())

    def strategy(self):
        """The way of sending that worked last, or the lightest one."""
        from .desync import DEFAULTS, Strategy
        saved = self.private.get('desync')
        with suppress(UnblockError):
            return Strategy.from_dict(saved) if saved else DEFAULTS[0]
        return DEFAULTS[0]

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
        due = time.monotonic() + 600
        while True:
            await asyncio.sleep(self.tick)
            for tool in list(self.tools.values()):
                if tool.refresh is not None:
                    with suppress(Exception):
                        await blocking(tool.refresh)
            try:
                await self.connection.tick()
                if time.monotonic() >= due:
                    due = time.monotonic() + 600
                    await self._renew_subscriptions()
            except Exception as exc:
                report(exc, 'watch')
            with self._life:
                if not self.tools and self.connection.session is None and not self.connection.starting:
                    self._watching = False
                    return

    async def _renew_subscriptions(self):
        """While connected, download the subscriptions whose time has come."""
        if self.connection.view()['phase'] == 'connected':
            rows = await self.store.refresh(self.fetch(), due=True)
            if any(row.state == 'updated' for row in rows):
                self.connection.renew()

    # What the interface shows

    def event(self, code, name=None, *, reason=None):
        self._events.append(dict(at=int(time.time()), code=code, name=name, **({'reason': reason} if reason else {})))

    def options(self):
        saved = self.private.get('options', {})
        return {name: saved.get(name, value) if type(saved.get(name, value)) is type(value) else value
                for name, value in OPTIONS.items()}

    def save_options(self, changes):
        """Remember what the person chose, and only that: a default must stay a default."""
        self.connection.options({**self.options(), **changes})      # Refuses what the core would refuse later.
        self.private.set(options={**self.private.get('options', {}), **changes})

    def core(self):
        """The pinned core of this folder. The file is verified again only after it has changed."""
        from .. import vpn_distribution
        try:
            info = os.stat(self.data / 'vpn-core' / 'active.json')
            stamp = info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            stamp = 'none'
        if self._core[0] != stamp:
            status, size = vpn_distribution.status(self.data), 0
            with suppress(OSError, ValueError, KeyError, TypeError):
                manifest = json.loads(Path(vpn_distribution.__file__).with_name('vpn-cores.json').read_text('utf-8'))
                size = manifest['targets'][status['platform']]['archive_size']
            self._core = stamp, dict(installed=status['ok'], version=status['version'], download_bytes=size)
        return dict(self._core[1])

    def tor_available(self):
        from . import tor
        if time.monotonic() >= self._tor[0]:
            self._tor = time.monotonic() + 30, bool(tor.find())
        return self._tor[1]

    def rows(self):
        health, result = self.connection.health(), []
        for entry, public in self.entries():
            row, check = health.get(public['id']), entry.check
            last = check and dict(ok=check['ok'], latency_ms=check['delay'], code=check['code'], at=check['at'])
            if row is not None:
                last = dict(ok=row['code'] is None, latency_ms=row['delay'], code=row['code'], at=int(time.time()))
            result.append(dict(public, subscription=next(iter(entry.subscriptions), None), enabled=entry.enabled,
                               last=last))
        for tool in list(self.tools.values()):
            if tool.node is not None:
                row = health.get(tool.node.key[:16])
                result.append(dict(tool.node.public(), subscription=None, enabled=True, last=row and dict(
                    ok=row['code'] is None, latency_ms=row['delay'], code=row['code'], at=int(time.time()))))
        return result

    def state(self):
        """Everything the page shows. No keys, passwords, links or subscription addresses."""
        tools = {name: dict(values) for name, values in _TOOLS.items()}
        tools['tor']['available'] = self.tor_available()
        for name, tool in list(self.tools.items()):
            tools[name] = {**tools.get(name, {}), 'running': True, **tool.view()}
        subscriptions = [dict(
            id=row['id'], host=row['host'], name=row['name'], count=row['nodes'], updated=row['updated'],
            error=row['error'], used=(row['traffic'] or {}).get('used'), total=(row['traffic'] or {}).get('total'),
            expires=row['expires'], enabled=row['enabled']) for row in self.store.subscriptions()]
        return dict(core=self.core(), session=self.connection.view(), nodes=self.rows(), subscriptions=subscriptions,
                    tools=tools, jobs=self.jobs.rows(), events=list(self._events),
                    options=self.options(),
                    recovery=bool(self.marks.get('system_proxy')) and self.connection.unsettled())


def _close(reference):
    service = reference()
    if service is not None:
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
        self.host, self.closed = host, False
        data = getattr(host.app, 'data', None)
        self.service = Service(data, control=True) if data is not None else None
        if self.service is not None and self.service.waiting():
            threading.Thread(target=self._recover, name='unblock-recover', daemon=True).start()

    def _recover(self):
        with suppress(UnblockError):
            self.service.open()

    def close(self):
        self.closed = True
        if self.service is not None:
            self.service.close()


def handler(app, payload):
    return app._unblock.service.act(payload)
