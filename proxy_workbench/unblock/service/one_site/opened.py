"""Which servers have opened the sites that the person needs, so that the next search begins with them.

Only for sites of the person's own list, and only while they stand there: a site that leaves the list is forgotten with
everything about it. For each of them a few servers are kept, by their short id and the time. That is an order and no
result: every server is asked again before the traffic goes there, and one that a site refuses is taken out at once.

It lies in the private file of the service on this computer, goes nowhere, and goes with "Remove everything".
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import re
import threading
import time

from proxy_workbench.unblock.diagnosis.blocked_sites import REFUSALS
from proxy_workbench.unblock.nodes.model import UnblockError
from ..jobs import blocking


#: Servers for one site, and how long an opened site says anything about a server.
EACH, AGE = 12, 14 * 86400
#: A result that is younger than this one is not written again: the file is not touched with every look.
AGAIN = 3600
#: The site itself does not want this server, or its country. Silence is another matter: tomorrow the server may be back.
UNWELCOME = REFUSALS | {'site_country', 'block_page', 'tls_intercepted'}
_ID = re.compile('[0-9a-f]{16}')


class Opened:
    """The memory of one service."""

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()

    def _rows(self):
        """{site: {id of the server: when it opened the site}}, the needed sites only. Damaged and old rows are none."""
        now, needed, result = time.time(), self._service.options()['must_open'], {}
        saved = self._service.private.get('opened', {})
        for site in needed:
            row = saved.get(site)
            row = {ident: at for ident, at in row.items() if type(ident) is str and _ID.fullmatch(ident)
                   and type(at) is int and 0 <= now - at < AGE} if type(row) is dict else {}
            if row:
                result[site] = row
        return result

    def _save(self, rows):
        with suppress(UnblockError):            # A full disk must not end a search.
            self._service.private.set(opened={site: row for site, row in rows.items() if row} or None)

    def learn(self, results):
        """Take the looks at some servers: (node, {site: None or why it did not open})."""
        with self._lock:
            rows, now, changed = self._rows(), int(time.time()), False
            needed = self._service.options()['must_open']
            for node, found in results:
                ident = node.key[:16]
                for site, code in found.items():
                    if site not in needed:
                        continue                # Our own choice of sites, or a wish for one time.
                    row = rows.setdefault(site, {})
                    if code is None and now - row.get(ident, 0) >= AGAIN:
                        row[ident], changed = now, True
                    elif code in UNWELCOME and row.pop(ident, None) is not None:
                        changed = True
            if changed:
                self._save({site: dict(sorted(row.items(), key=lambda item: -item[1])[:EACH]) for site, row in rows.items()})

    def clean(self):
        """Take out of the file what does not count any more: sites that have left the list, and what has grown old."""
        with self._lock:
            rows = self._rows()
            if rows != self._service.private.get('opened', {}):
                self._save(rows)

    async def keep(self):
        """Once an hour in a running application. Nobody may search or change anything for months."""
        while True:
            await asyncio.sleep(3600)
            await blocking(self.clean)
            await blocking(self._service.hours.clean)

    def drop(self, idents):
        """The person has deleted these servers."""
        with self._lock:
            gone, rows = {*idents}, self._rows()
            if any(gone & row.keys() for row in rows.values()):
                self._save({site: {ident: at for ident, at in row.items() if ident not in gone} for site, row in rows.items()})

    def order(self, sites=None):
        """{id: place} for those that opened most of these sites, the latest first. Empty when nobody is known.

        Equal ones share a place, and whoever sorts by it keeps his own order among them: the country where an AI service
        opens, or the seed that gives every computer another server.
        """
        count, last = {}, {}
        for site, row in self._rows().items():
            if sites is None or site in sites:
                for ident, at in row.items():
                    count[ident], last[ident] = count.get(ident, 0) + 1, max(last.get(ident, 0), at)
        found = {ident: (-count[ident], -(last[ident] // AGAIN)) for ident in count}
        places = {value: place for place, value in enumerate(sorted({*found.values()}))}
        return {ident: places[value] for ident, value in found.items()}

    def view(self):
        """For the page: how many servers are known for each site."""
        return {site: len(row) for site, row in self._rows().items()}
