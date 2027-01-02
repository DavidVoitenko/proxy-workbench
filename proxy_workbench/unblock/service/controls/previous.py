"""The server before the last change by hand, for two minutes: the new one may open less, or be slower.

Only a change that the person has made himself can be taken back: another server, or another country. When the application
changes the server, the one before it did not work, and nobody is asked to go back to that. The offer ends with every such
change, with the connection and with the two minutes. Before anything moves the server is asked again, and the protection
that is wanted now has the last word about it: a server that has died or shows the address stays where it is.
"""
from __future__ import annotations

import asyncio
import time

from ...nodes.model import UnblockError
from ..jobs import blocking, job


LASTS = 120.0                       # seconds that the offer stands
ARRIVES = 20.0                      # and that a change may take


class Previous:
    def __init__(self, service, *, clock=time.monotonic):
        self._service, self._clock, self._row = service, clock, None

    def _current(self):
        session = self._service.connection.session
        current = session.state()['current'] if session is not None else None
        return current and current['id']

    def before(self):
        """The server of now, to be told to `changed` after the change. None where no single server can be named."""
        connection = self._service.connection
        settings = connection.settings
        if connection.session is None or connection.holding or settings.get('pairs') or settings['chain'] or settings.get('without_server'):
            return None
        return self._current()

    def changed(self, before, after):
        """The person has chosen another server. `after` is None when he leaves the choice to the application."""
        if after is None and self._row is not None and self._row['after'] is None:
            return                              # That belongs to the choice of a country, which is on its way.
        self._row = None if not before or not after or before == after else dict(
            id=before, after=after, at=self._clock(), arrived=False)

    def changing(self, country):
        """The person has chosen another country. Which server that brings is known only when one there works."""
        was = self._service.options()['country']
        if country is not None and country != was and (before := self.before()) is not None:
            self._row = dict(id=before, after=None, at=self._clock(), arrived=False, country=was)

    def forget(self):
        self._row = None

    def tick(self):
        """Once a second."""
        row = self._row
        if row is None:
            return
        connection, age = self._service.connection, self._clock() - row['at']
        if row['after'] is None:                # A search may take its time, and the present server goes on meanwhile.
            if connection.starting or connection._turn.locked() or self._service.auto.running:
                row['at'] = self._clock()
            elif (now := self._current()) is not None and now != row['id']:
                row.update(after=now, at=self._clock(), arrived=True)
            elif connection.session is None or age >= ARRIVES:
                self._row = None
            return
        if connection.session is None or connection.stopping or age >= LASTS:
            self._row = None
        elif connection.starting or connection._turn.locked():
            return
        elif self._current() == row['after']:
            row['arrived'] = True
        elif row['arrived'] or age >= ARRIVES:
            self._row = None                    # The application has changed it by itself, or the choice came to nothing.

    def offer(self):
        """The id of the server to go back to, or None."""
        row = self._row
        if row is None or not row['arrived'] or self._clock() - row['at'] >= LASTS or self._service.pause.active:
            return None
        if self._service.options()['shield'] != 'one' or self._current() != row['after'] or not self._service.connection.steady():
            return None
        return row['id']

    def view(self):
        from .. import countries as service_countries
        if (ident := self.offer()) is None:
            return None
        try:
            node = self._service.find(ident)
        except UnblockError:
            return None
        return dict(id=ident, own=node.source == 'personal', name=node.name if node.source == 'personal' else None,
                    country=service_countries.of(self._service, node), left=int(LASTS - (self._clock() - self._row['at'])))


def _take_country(service, country):
    """The country of the connection that runs and of the next one, as `Connection.select` does it."""
    connection, auto = service.connection, service.auto
    connection.settings = {**connection.settings, 'country': country}
    if connection._wanted is not None:
        connection._wanted = {**connection._wanted, 'country': country}
    for name in ('_base', '_settings'):
        if (held := getattr(auto, name)) is not None:
            setattr(auto, name, {**held, 'country': country})
    if not connection.settings.get('once'):
        service.save_options(dict(country=country))


async def _answers(service, node):
    """Whether this server works now. The present one carries the traffic meanwhile."""
    from ...connection import controller
    from ..exit import look
    connection, session = service.connection, service.connection.session
    if any(row['id'] == node.key[:16] for row in session.state()['nodes']):
        rows = await blocking(session.test, [node.key[:16]])
        await connection.note(rows)
        return rows[0].ok and session.permitted(node, session.options)
    await blocking(service.shield.met.ask, [node])
    if connection.captured():                   # A question from a core of its own would go through the very card.
        seen = await blocking(session.beside, [(node,)], lambda rows: next(
            (asyncio.run(look(service.exits._address(), *login)) for _, *login in rows), None))
        if seen is not None:
            service.exits.keep((node,), seen)
        return seen is not None
    url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
    rows = await blocking(controller.check, service.data, [node], **url)
    await blocking(service.remember, rows)
    return bool(rows) and rows[0].ok


@job('countries.back', key='other', wait=True)
async def back(service, job):
    """Return to the server before the last change by hand. The present one stays when that one does not answer."""
    from .. import rules as service_rules
    connection, ident = service.connection, service.previous.offer()
    if ident is None:
        raise UnblockError('no_other_server')
    node, session = service.find(ident), connection.session
    settings = connection.settings
    fits = service_rules.allowed(service, service.usable(settings['allow_public'], country=''), settings)
    if all(row.key != node.key for row in fits):
        service.previous.forget()
        raise UnblockError('node_unavailable')      # Turned off, removed, or in a country that he leaves out.
    if not await _answers(service, node):
        service.previous.forget()
        raise UnblockError('node_unavailable')
    if service.previous.offer() != ident:
        raise UnblockError('no_other_server')       # Something newer was chosen during the question.
    country, before = connection.settings.get('country', ''), service.previous._row.get('country', settings.get('country', ''))
    service.previous.forget()
    if before != country:
        _take_country(service, before)
    connection.select(ident)
    end = time.monotonic() + 15
    while time.monotonic() < end and not job.stopped():
        if not (connection.starting or connection._turn.locked()) and service.previous._current() == ident:
            return dict(id=ident, latency_ms=next((
                item['delay'] for item in session.state()['nodes'] if item['id'] == ident), None))
        await asyncio.sleep(.05)
    if before != country and connection.session is session:
        _take_country(service, country)
    raise UnblockError('node_unavailable')

