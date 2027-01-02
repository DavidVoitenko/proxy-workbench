"""The order of a start: the page first, then everything that works behind it.

A connection, the ports and the local API load most of the program. The page needs none of that to appear. So the
desktop host only offers its parts (`base.offers`), the page is served at once, and a request that needs more waits at
the gate until the rest of the start is done. Nobody sees an answer that is not final yet.
"""
from __future__ import annotations

import threading

#: What the first screen asks for. These answers do not depend on the ports or on a connection.
#: Everything else of `/api/` waits for the end of the start.
FIRST_SCREEN = frozenset((
    ('GET', '/api/settings'), ('GET', '/api/geoip'), ('GET', '/api/collections'), ('GET', '/api/sources/scope'),
    ('GET', '/api/version-notice'),
))
#: The page gives up after 25 seconds. On a very slow disk it gets the state of that moment before that, and the ports
#: follow in the next one.
PATIENCE = 20.0
#: Another copy of the application asks who is there and waits two seconds for the word.
IDENTITY = 2.5


def waits(path):
    """Whether this address has to do with more than the files of the page."""
    return path.startswith('/api/') or path in ('/connection-review-frame', '/licences.txt')


class Gate:
    """Two moments of a start: the first screen can be answered, and everything can."""

    def __init__(self):
        self.screen, self.ready = threading.Event(), threading.Event()

    def open(self):
        self.screen.set()
        self.ready.set()

    def wait(self, method, path):
        (self.screen if (method, path) in FIRST_SCREEN else self.ready).wait(PATIENCE)


def load_first_screen():
    """Load what the answers of `FIRST_SCREEN` need, in one thread and before any of them runs."""
    from proxy_workbench.base.storage import db
    from proxy_workbench.delivery import fallback_sources, spare_note
    from proxy_workbench.proxies.checks import anonymity, candidate_selection, probe_config
    from proxy_workbench.proxies.export import selection
    from proxy_workbench.proxies.sources import catalog, catalog_settings, collection_inputs, http
    return (db, fallback_sources, spare_note, anonymity, candidate_selection, probe_config, selection, catalog, catalog_settings,
            collection_inputs, http)
