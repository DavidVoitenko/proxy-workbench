"""The countries that were used last, and those with a working server, for the page and for the menu next to the clock.

The last ones stay in the private file of this computer and are sent to nobody. They are written down when a check has
seen the country of the server, not when somebody has only chosen it. One press erases them, and another one stops the
list for good.
"""
from __future__ import annotations

import re
import threading
import time

from ..jobs import action


SHOWN, KEPT = 3, 4                  # As on the phone: the present one is left out, so one more is kept.
FRESH = 60.0                        # seconds that the list of countries with a working server is good for the menu
MOST = 12


class Visited:
    def __init__(self, service, *, clock=time.monotonic):
        self._service, self._clock = service, clock
        self._seen = self._reading = None
        self._working, self._at = (), float('-inf')

    # The last ones

    def rows(self):
        """Up to four codes, the newest first."""
        found = self._service.private.get('recent', [])
        return [code for code in found if type(code) is str and re.fullmatch('[A-Z]{2}', code)][:KEPT]

    @property
    def kept(self):
        return not self._service.private.get('recent_off', False)

    def tick(self):
        """Once a second while a connection is on."""
        connection = self._service.connection
        if connection.session is None or not self.kept or connection.settings.get('without_server'):
            return
        current = connection.session.state()['current']
        if current is None or current['id'] == self._seen or not connection.steady():
            return
        code = self._service.private.get('seen', {}).get(current['id'])
        if code is None:
            return                              # Nobody has looked yet, and a title is only a claim.
        self._seen = current['id']
        before = self.rows()
        if before[:1] != [code]:
            self._service.private.set(recent=[code, *(row for row in before if row != code)][:KEPT])

    def forget(self, keep=True):
        """`keep` False: no list from now on."""
        connection = self._service.connection
        current = connection.session.state()['current'] if connection.session is not None else None
        self._seen = current and current['id']  # The present one does not come back a second later.
        self._service.private.set(recent=None, recent_off=None if keep else True)

    # The menu

    def working(self):
        """Codes of the countries with a server that answered, the person's own first. It never waits: another thread counts."""
        if self._clock() - self._at >= FRESH and self._reading is None:
            self._at = self._clock()
            self._reading = threading.Thread(target=self._count, name='unblock-countries', daemon=True)
            self._reading.start()
        return self._working

    def _count(self):
        from ..countries import _rows
        try:
            self._working = tuple(row['country'] for row in _rows(self._service) if row['working'] or row['own'])[:MOST]
        except Exception as exc:                # The menu goes on with what it had.
            from ..jobs import report
            report(exc, 'countries.menu')
        finally:
            self._reading = None

    def menu(self, current):
        """What the menu offers: (the last ones, the others). `current` is the country of now."""
        recent = [code for code in self.rows() if code != current][:SHOWN]
        return recent, [code for code in self.working() if code not in recent]


@action('countries.forget', keep=(bool, True))
def forget(service, keep):
    """Erase the list of the last countries. With `keep` false there is none from now on."""
    service.visited.forget(keep)


@action('countries.remember')
def remember(service):
    service.private.set(recent_off=None)
