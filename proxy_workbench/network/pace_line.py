"""What the pace of new connections has to know about this line: a knock at an address, and the home router."""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import selectors
import socket
import struct
import sys
import time

#: A closed socket sends a reset: the row of the router and our own port are free again at once.
LINGER = (socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('HH' if sys.platform == 'win32' else 'ii', 1, 0))


def outside(host):
    """Whether a connection to this address passes the home router."""
    try:
        return ipaddress.ip_address(host.strip('[]').partition('%')[0]).is_global
    except ValueError:
        return host.lower() != 'localhost'


def proxy_outside(proxy):
    host = proxy.partition('://')[2].rpartition('@')[2].rpartition(':')[0]
    return bool(host) and outside(host)


def _numeric(host, port):
    with suppress(ValueError):
        return str(ipaddress.ip_address(host.strip('[]'))), int(port)
    return None


def knock(addresses, timeout):
    """{address: (`open`, `refused` or `silent`, seconds)}. All at once, and every connection is closed at once."""
    found, began = {address: ('silent', timeout) for address in addresses}, time.monotonic()
    with selectors.DefaultSelector() as waiting:
        try:
            for address in found:
                sock = socket.socket(socket.AF_INET6 if ':' in address[0] else socket.AF_INET, socket.SOCK_STREAM)
                waiting.register(sock, selectors.EVENT_WRITE, address)
                sock.setblocking(False)
                sock.setsockopt(*LINGER)
                code = sock.connect_ex(address)
                if code and code not in _PENDING:
                    found[address] = _outcome(code), time.monotonic() - began
                    waiting.unregister(sock)
                    sock.close()
            while waiting.get_map() and (left := began + timeout - time.monotonic()) > 0:
                for key, _ in waiting.select(left):
                    code = key.fileobj.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    found[key.data] = _outcome(code), time.monotonic() - began
                    waiting.unregister(key.fileobj)
                    key.fileobj.close()
        except OSError:
            pass
        finally:
            for key in list(waiting.get_map().values()):
                key.fileobj.close()
    return found


_PENDING = {code for name in ('EINPROGRESS', 'EWOULDBLOCK', 'EAGAIN', 'WSAEWOULDBLOCK', 'WSAEINPROGRESS')
            if (code := getattr(__import__('errno'), name, None)) is not None}


def _outcome(code):
    import errno
    if not code:
        return 'open'
    return 'refused' if code in (errno.ECONNREFUSED, 10061) else 'silent'


def answer_time(gateway, timeout=.7):
    """Seconds until the router answers on its own address, also by a refusal. None when it says nothing."""
    found = knock([(gateway, port) for port in (53, 80, 443)], timeout).values()
    times = [took for how, took in found if how != 'silent']
    return min(times, default=None)


def surroundings():
    """(address of the router, whether to be quiet for the battery or a network paid by volume)."""
    from proxy_workbench.unblock.servers import portmap
    from proxy_workbench.unblock.ways import volunteer
    gateway = power = None
    with suppress(Exception):
        gateway = portmap.default_gateways().get(4)
    with suppress(Exception):
        power = bool(volunteer.on_battery() or volunteer.metered())
    return gateway, bool(power)


def attempt_of(exc):
    """(time, near) of the connection attempt that this HTTPX exception is about, or None."""
    while exc is not None:
        if (found := getattr(exc, 'pace', None)) is not None:
            return found
        exc = exc.__cause__ or exc.__context__
    return None


def _later(row, moment):
    """The rows from the end that stay longer than `moment`."""
    for end in reversed(row):
        if end <= moment:
            return
        yield end
