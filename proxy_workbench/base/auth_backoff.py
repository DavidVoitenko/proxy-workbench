"""Short-lived, per-listener limits on failed remote authentication."""
from collections import OrderedDict, deque
from contextlib import nullcontext
import ipaddress
import logging
import math
import threading
import time


def _address(host):
    # Only the socket peer is trusted. Normalize dual-stack listeners and
    # keep arbitrary hostnames or IPv6 zone labels out of the log.
    try:
        address = ipaddress.ip_address(host.split('%', 1)[0])
    except (ValueError, AttributeError):
        return 'unknown'
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return None if address.is_loopback else str(address)


class AuthBackoff:
    """Ten failures in a sliding minute start a 1–15 minute cooldown."""

    def __init__(self, service, *, clock=time.monotonic, capacity=4096):
        self.service = service
        self.clock = clock
        self.capacity = capacity
        self._peers = OrderedDict()
        self._lock = threading.Lock()
        # Serialize expensive API verification per peer even under a burst.
        # A fixed number of locks also bounds state for successful logins.
        self._locks = [threading.Lock() for _ in range(64)]

    def verification(self, host):
        peer = _address(host)
        return nullcontext() if peer is None else self._locks[hash(peer) % len(self._locks)]

    def retry_after(self, host):
        peer = _address(host)
        with self._lock:
            entry = self._peers.get(peer)
            return max(0, math.ceil(entry[1] - self.clock())) if entry else 0

    def failed(self, host):
        peer = _address(host)
        if peer is None:
            return
        paused = False
        with self._lock:
            now = self.clock()
            hits, until, delay = self._peers.pop(peer, (deque(), 0, 0))
            if now >= until:
                while hits and hits[0] <= now - 60:
                    hits.popleft()
                hits.append(now)
                if len(hits) == 10:
                    hits.clear()
                    delay = 60 if now - until >= 3600 else min(900, max(60, delay * 2))
                    until = now + delay
                    paused = True
            self._peers[peer] = hits, until, delay
            if len(self._peers) > self.capacity:
                self._peers.popitem(last=False)
        if paused:
            logging.getLogger(__name__).warning(
                '%s blocked authentication from %s for %d seconds after repeated failures',
                self.service, peer, delay)
