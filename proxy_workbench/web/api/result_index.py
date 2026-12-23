"""Find a published result without materializing another set of host:port strings."""
from __future__ import annotations

import threading


class ResultIndex:
    """One lazy prefix of a generation, including expired and unknown rows.

    Only row positions are retained. Views on either side of an expiration
    have the same identifiers, but may have different row objects and ages.
    No lookup keys, principals or access decisions are cached.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._end = 0
        self._ids = {}
        self._addresses = {}

    def find(self, rows, name):
        size = len(rows)
        if not size:
            return None
        # The three historical aliases are query-local. SOCKS4 only matches
        # by ID or full URL. Always choose the earliest *published* occurrence
        # before the caller enforces access, including on an ID/URL collision.
        alternatives = ('http://' + name, 'https://' + name, 'socks5://' + name)
        ids, addresses = self._ids, self._addresses
        while True:
            # This lock is independent of page filtering and ordering. Allow
            # competing lookups to use a completed prefix during a deep read.
            with self._lock:
                if self._end:
                    position = min(ids.get(name, size), addresses.get(name, size),
                                   addresses.get(alternatives[0], size),
                                   addresses.get(alternatives[1], size),
                                   addresses.get(alternatives[2], size))
                    if position < size:
                        return rows[position]
                if self._end == size:
                    return None
                # Opening a card from the first page needs very little work.
                end = min(size, self._end + (2048 if self._end else 128))
                for position in range(self._end, end):
                    row = rows[position]
                    endpoint = row.get('endpoint_id')
                    if isinstance(endpoint, str) and endpoint:
                        ids.setdefault(endpoint, position)
                    addresses.setdefault(row['proxy'], position)
                self._end = end
