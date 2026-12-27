"""Wait for the system resolver of a whole-computer session, without looking up any site."""
from __future__ import annotations

import ipaddress
import secrets
import socket
import threading
import time

from ..nodes.model import UnblockError


TIMEOUT = 3.0
# getaddrinfo has no timeout. A blocked call must neither hold a session nor collect workers on repeated starts.
_slots = threading.BoundedSemaphore(4)


def _lookup(name):
    return [row[4][0] for row in socket.getaddrinfo(name, None, socket.AF_INET, socket.SOCK_STREAM)]


def _ask(network, ready, stop, deadline, slots):
    try:
        if stop.is_set() or ready.is_set() or time.monotonic() >= deadline:
            return
        # A previous adapter's cached answer would look just like this one's. Never append a local search suffix.
        answers = _lookup(secrets.token_hex(12) + '.example.com.')
        if 0 < len(answers) <= 16 and all(type(item) is str and ipaddress.IPv4Address(item) in network
                                           for item in answers):
            ready.set()
    except (OSError, ValueError):
        pass
    finally:
        slots.release()


def confirm(addresses, stop, *, deadline=None):
    """Only the fake addresses of this profile count. A stale resolver can time out instead of answering."""
    network = ipaddress.IPv4Network(addresses, strict=False)
    limit = time.monotonic() + TIMEOUT
    deadline = limit if deadline is None else min(deadline, limit)
    ready = threading.Event()
    pause = .025
    while not stop.is_set():
        left = deadline - time.monotonic()
        if left <= 0:
            raise UnblockError('tun_failed', 'DNS')
        if ready.is_set():
            return
        if _slots.acquire(blocking=False):
            try:
                threading.Thread(target=_ask, args=(network, ready, stop, deadline, _slots),
                                 name='device-dns', daemon=True).start()
            except (OSError, RuntimeError):
                _slots.release()
                raise UnblockError('tun_failed', 'DNS') from None
            except BaseException:
                _slots.release()
                raise
        ready.wait(min(max(0, deadline - time.monotonic()), pause))
        pause = min(.1, pause * 2)
    raise UnblockError('interrupted')
