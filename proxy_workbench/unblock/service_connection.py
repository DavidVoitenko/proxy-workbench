"""The one connection of the service: start, changes, the choice of a node, the system proxy and the end.

The steps run one after another on the loop of the service. Request threads only check
what a person asked for and leave, so a slow network never holds a request.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import time

from .model import UnblockError
from .service_jobs import blocking, code_of


# The page connects the whole computer unless the person has chosen otherwise: "connected" with a browser
# that goes past the connection would be a lie. The command line asks for it explicitly, see `start`.
OPTIONS = dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True,
               kill_switch=False, allow_public=False, use_desync=False)
_LIVE = 200                         # the longest list that a session keeps whole, see `runtime.LIVE_MAX`
_PHASES = dict(off='stopped', on='connected', restarting='reconnecting', offline='reconnecting')
# Why our switch cannot return the settings when somebody else has changed them, or another network is in use.
_FOREIGN = ('settings_changed', 'scope_changed', 'unsupported_settings', 'pac_in_use')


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
                    # Another part of the application may be using the proxy settings now.
                    raise UnblockError(status['code'] or 'system_proxy_unsupported')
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
        # Until the settings are back, and after a failed return, the computer is on our port. A record without
        # a code is not of this connection.
        ours = system['state'] in ('active', 'stopping') or (
            system['state'] == 'recovery' and system['code'] not in ('', *_FOREIGN))
        # The system may be asking for a password now. That is neither a success nor a refusal.
        if not ours and running and (system['state'] == 'starting' or self.starting and not self._refused
                                     and settings['system_proxy']):
            ours = None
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
