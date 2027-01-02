"""What a person with many servers and proxies of his own needs: an address that changes by itself, a check by the
clock and a port for each browser profile (`service_ports`).

The service knows this module by one object, `Many`. Own servers always come first here: the address moves to a
stranger's server only when the person has none of his own that works.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import time

from proxy_workbench.base import i18n
from ..nodes.model import MAX_NAME, Node, UnblockError
from .jobs import action, blocking, report
from .ports import Ports, _online


DAY = 1440                          # minutes


class Many:
    """The three helpers of one service, and the only thing the rest of the service calls."""

    def __init__(self, service):
        self._service, self.turn, self.watch, self.ports = service, Turn(service), Watch(service), Ports(service)

    def wanted(self):
        """Whether the start of the application has something to go on with."""
        return self.watch.on or bool(self.ports.saved())

    def opened(self):
        self.watch.begin()
        if self._service.application is not None:       # A short command of the terminal opens nothing by itself.
            self.ports.left()
            self.ports.begin()

    async def tick(self):
        await self.turn.tick()

    async def close(self):
        await self.ports.close()

    def view(self):
        return dict(turn=self.turn.view(), watch=self.watch.view(), ports=self.ports.view())


# The address changes by itself ------------------------------------------------

class Turn:
    """Every N minutes the running connection goes on through the next server that works."""

    soon = 20                       # seconds until the one after it, when the next server does not answer

    def __init__(self, service, clock=time.monotonic):
        self._service, self._clock = service, clock
        self._current = self._due = self._pace = self._asked = None
        self._vain = {}             # id -> until when it is left out: it answers, but the connection did not take it.

    @property
    def minutes(self):
        return self._service.private.get('turn', 0)

    def set(self, minutes):
        if not 0 <= minutes <= DAY:
            raise UnblockError('invalid_minutes')
        self._service.private.set(turn=minutes or None)
        self._due = None

    def among(self):
        """The ids to go through, in the order of the list, and why there is nothing to change."""
        service = self._service
        connection = service.connection
        settings = connection.settings if connection.session is not None else service.options()
        for wrong, code in ((settings.get('without_server'), 'without_server'), (settings['chain'], 'chain'),
                            (service.options()['shield'] != 'one' or settings.get('shield', 'one') != 'one', 'shield'),
                            (settings['strategy'] == 'manual', 'constant')):
            if wrong:
                return [], code
        allowed, health = {node.key for node in connection.candidates(settings)}, connection.health()
        parts = dict(personal=[], public=[])
        for entry, public in service.entries():     # Helpers of this computer are not in the list, so they stay out.
            if entry.node.key in allowed:
                row, check = health.get(public['id']), entry.check
                works = row['code'] is None if row else check and check['ok']
                if works is not False:
                    parts['personal' if entry.node.source == 'personal' else 'public'].append((public['id'], works))
        rows = parts['personal'] or parts['public']
        good = [ident for ident, works in rows if works]
        good = good if len(good) > 1 else [ident for ident, _ in rows]
        return good, None if len(good) > 1 else 'one_server'

    async def tick(self):
        """Once a second while a connection runs."""
        minutes, connection = self.minutes, self._service.connection
        current = connection.view()['current'] if minutes and connection.steady() else None
        if current is None:
            self._due = None
            return
        now, ident = self._clock(), current['id']
        if self._due is None or ident != self._current or minutes != self._pace:
            self._current, self._pace, self._due, self._asked = ident, minutes, now + minutes * 60, None
            self._vain.pop(ident, None)
            return
        if now < self._due:
            return
        ids, why = await blocking(self.among)
        self._due = now + (min(60, minutes * 60) if why else self.soon)
        others = ids[ids.index(ident) + 1:] + ids[:ids.index(ident)] if ident in ids else ids
        if self._asked:             # The address is still the same, so that one did not take over. The next one may.
            self._vain[self._asked] = now + 3600
        left = [other for other in others if self._vain.get(other, now) <= now]
        if others and not left:     # Once around in vain. All of them get another chance with the next turn.
            self._vain.clear()
            self._asked, self._due = None, now + minutes * 60
        elif not why and left:
            self._asked = left[0]
            connection.select(left[0])

    def view(self):
        minutes = self.minutes
        ids, why = self.among() if minutes else ([], None)
        on = minutes and not why and self._due is not None
        return dict(minutes=minutes, among=len(ids), why=why,
                    at=int(time.time() + max(0, self._due - self._clock())) if on else None)


@action('address.every', minutes=int)
def address_every(service, minutes):
    """Change the address every so many minutes, from now on and after a restart. 0 ends it, and the address stays."""
    service.many.turn.set(minutes)


# A check by the clock ---------------------------------------------------------

class Watch:
    """Asks the person's own proxies every N minutes and says it on the screen when fewer than M of them work.

    It works while the application runs. Without internet nothing is said about the proxies.
    """

    step, again, retry = 5.0, 20.0, 300     # seconds: a look at the clock, the second try, and after "no internet"

    def __init__(self, service):
        self._service, self._going, self._not_before = service, False, 0.0
        self.running, self.offline, self.done, self.total = False, False, 0, 0

    def _settings(self):
        saved = self._service.private.get('watch', {})
        minutes, least = saved.get('minutes'), saved.get('least')
        return (minutes, least) if type(minutes) is int and type(least) is int and 1 <= minutes <= DAY else (0, 0)

    @property
    def on(self):
        return bool(self._settings()[0])

    def set(self, minutes, least):
        if not (minutes == 0 or 10 <= minutes <= DAY) or not 1 <= least <= 100_000:
            raise UnblockError('invalid_minutes')
        self._service.private.set(watch=dict(minutes=minutes, least=least) if minutes else None)
        self._not_before = 0.0
        if minutes:                         # Pressing the button is a question about now.
            self._service.private.merge('watched', at=None, low=None)
            self.begin()

    def begin(self):
        """A terminal ends with its command, so only the application keeps the clock."""
        if self.on and not self._going and self._service.application is not None:
            self._going = True
            self._service.loop.submit(self._work())

    async def _work(self):
        try:
            while self.on:
                if not self.running and time.time() >= max(self._due(), self._not_before):
                    try:
                        await self.look()
                    except Exception as exc:
                        report(exc, 'watch')
                        self._not_before = time.time() + self.retry
                await asyncio.sleep(self.step)
        finally:
            self._going = False

    def _due(self):
        last = self._service.private.get('watched', {}).get('at')
        # A clock that was set back must not switch the check off for a year.
        return last + self._settings()[0] * 60 if type(last) is int and last <= time.time() else 0

    async def look(self):
        """One check of everything, and the message when it is due."""
        service, least = self._service, self._settings()[1]
        self.running, self.done, self.total = True, 0, 0
        try:
            nodes, skipped = await blocking(own_proxies, service)
            self.total = len(nodes)
            found = await self._ask(nodes)
            silent = [node for node in nodes if node.key in found and found[node.key].code]
            if silent and len(nodes) - len(silent) < min(least, len(nodes)):
                await asyncio.sleep(self.again)     # One bad moment is no reason to wake a person up.
                found.update(await self._ask(silent))
            if not self.on or len(found) < len(nodes):      # Switched off meanwhile: no result and no message.
                return
            least = self._settings()[1]             # The number may have changed as well.
            working = sum(row.code is None for row in found.values())
            self.offline = bool(nodes) and not working and not await blocking(_online)
            if self.offline:
                self._not_before = time.time() + self.retry
                return
            saved = {public['id'] for _, public in service.entries()}
            await blocking(service.remember, [dict(id=node.key[:16], delay=found[node.key].ms, code=found[node.key].code)
                                              for node in nodes if node.key[:16] in saved])
            before = service.private.get('watched', {}).get('low')
            low = bool(nodes) and working < min(least, len(nodes))
            service.private.set(watched=dict(at=int(time.time()), working=working, total=len(nodes), skipped=skipped,
                                             low=low))
            if low != bool(before) or low and not working and before != 'none':
                self._tell('proxiesFew' if low else 'proxiesBack', working, len(nodes))
            if low and not working:
                service.private.merge('watched', low='none')
        finally:
            self.running = False

    async def _ask(self, nodes):
        from .proxies import _examine
        self.done = 0

        def one():
            self.done += 1
        return await _examine(self._service, nodes, one, lambda: not self.on)

    def _tell(self, key, working, total):
        from proxy_workbench.desktop.tray_texts import words
        language = getattr(self._service, 'language', None) or (lambda: i18n.LANG)
        self._service.loop.submit(blocking(self._show, words(language())(key, count=working, total=total)))

    @staticmethod
    def _show(text):
        from proxy_workbench.gateway.rotation import native_alerts
        if program := native_alerts.executable():
            native_alerts.show(program, native_alerts.APP_NAME, text)

    def view(self):
        from proxy_workbench.gateway.rotation import native_alerts
        minutes, least = self._settings()
        last, due = self._service.private.get('watched', {}), max(self._due(), self._not_before)
        return dict(minutes=minutes, least=least, running=self.running, done=self.done, total=self.total,
                    offline=self.offline, messages=native_alerts.executable() is not None,
                    last=dict(last, low=bool(last.get('low'))) if type(last.get('at')) is int else None,
                    next=int(due) if minutes and due and not self.running else None)


def own_proxies(service):
    """Every proxy of the person once, from the servers of this page and from "My proxies", and how many cannot be asked.

    An ended term is no failure, and the logins of a locked store cannot be read. Blocks.
    """
    from .proxies import KINDS, _desk
    from proxy_workbench.proxies.own import own_exits
    nodes = {}
    for entry, _ in service.entries():
        node = entry.node
        if entry.enabled and node.source == 'personal' and node.kind in ('http', 'socks5'):
            nodes[node.server, node.port, node.options.get('username') or ''] = node
    skipped = 0
    with suppress(UnblockError), _desk(service) as desk:
        # What failed the last time is asked again: the seller may have repaired it.
        rows = [dict(item, status='unchecked') if item['status'] in ('unavailable', 'auth_failed', 'auth_required') else item
                for item in own_exits.listing(desk) if item['status'] not in ('expired', 'delete_pending')]
        found, refused = own_exits.resolve(desk, rows)
        skipped = len(refused)
        for item in found:
            point = item.endpoint
            if (kind := KINDS.get(point.scheme)) is None:
                skipped += 1
                continue
            options = dict(type=kind, server=point.host, port=point.port)
            options.update({name: value for name, value in (('username', item.username), ('password', item.password))
                            if value})
            if point.scheme == 'https':
                options['tls'] = True
            try:
                node = Node.build(options, point.host[:MAX_NAME], 'personal')
            except UnblockError:
                skipped += 1
            else:
                nodes.setdefault((node.server, node.port, item.username), node)
    return list(nodes.values()), skipped


@action('watch.every', minutes=int, least=(int, 5))
def watch_every(service, minutes, least):
    """Check the person's own proxies every so many minutes, and say it on the screen when fewer than `least` work."""
    service.many.watch.set(minutes, least)


@action('many.state')
def many_state(service):
    """Only this part of the state, for the page about schedules."""
    return dict(many=service.many.view())
