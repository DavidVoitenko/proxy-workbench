"""One private proxy host, one DNS snapshot, at most one successful TCP dial."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import errno
import ipaddress
import socket
import ssl
import sys
from typing import Callable, NamedTuple

import httpcore

from .socket_address import socket_address


# Only unambiguous routing or address-family errors before the TCP handshake.
# EINTR, timeouts, resets, refusals and local resource pressure are not eligible.
_UNROUTABLE = frozenset((errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EAFNOSUPPORT,
                          10051, 10065, 10047))  # Winsock equivalents


def _no_ipv6_address():
    # Linux can report EADDRNOTAVAIL for a disabled IPv6 stack. Never
    # infer this from errno alone: it also signals ephemeral-port pressure.
    if sys.platform != 'linux':
        return False
    try:
        with open('/proc/net/if_inet6', 'rb') as table:
            return table.read(1) == b''
    except OSError:
        return False


def unreachable(error, *, first=None):
    """Unwrap typed TCP transport errors without parsing OS or server text."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, (TimeoutError, ConnectionError, socket.gaierror, ssl.SSLError)):
            return False
        if isinstance(error, OSError):
            code = getattr(error, 'winerror', None) or error.errno
            if code == errno.EADDRNOTAVAIL and first and ':' in first:
                return _no_ipv6_address()
            if code is not None:
                return code in _UNROUTABLE
        elif not isinstance(error, httpcore.ConnectError):
            return False
        error = error.__cause__
    return False


class Pair(NamedTuple):
    """Only these two numeric addresses from the same lookup can be tried."""
    first: str
    other: str


def select(endpoint, addresses, rules, recheck):
    """The first address always has to pass. Never use a second IP to bypass a deny."""
    def denied(ip):
        numeric = f'[{ip}]' if ':' in ip else ip
        return rules.match(f'{endpoint.scheme}://{numeric}:{endpoint.port}')

    if isinstance(addresses, Pair):
        if denied(addresses.first):
            return None
        if denied(addresses.other):
            return addresses.first
        return Route(addresses, recheck)
    return None if denied(addresses) else addresses


@dataclass(repr=False)
class Route:
    """Per access, even if several concurrent users shared the DNS lookup."""
    pair: Pair
    recheck: Callable[[], None]
    used_other: bool = False
    dial_limit: int = 2

    @property
    def address(self):
        return self.pair.other if self.used_other else self.pair.first

    def _advance(self, error):
        if self.used_other or not unreachable(error, first=self.pair.first):
            return False
        self.recheck()
        self.used_other = True
        return True

    async def connect_tcp(self, base, port, **kwargs):
        # HTTPcore runs TLS and authentication only after this method returns.
        loop = asyncio.get_running_loop()
        timeout = kwargs.get('timeout')
        started = loop.time()
        try:
            return await base.connect_tcp(host=self.address, port=port, **kwargs)
        except (OSError, httpcore.ConnectError) as error:
            if kwargs.get('local_address') is not None or not self._advance(error):
                raise
        if timeout is not None:
            remaining = timeout - (loop.time() - started)
            if remaining <= 0:
                raise httpcore.ConnectTimeout()
            kwargs['timeout'] = remaining
        return await base.connect_tcp(host=self.address, port=port, **kwargs)

    async def open_stream(self, port, **options):
        # The gateway already bounds the entire tunnel by one deadline.
        # Separate the TCP dial from TLS: no fallback after any bytes are sent.
        loop = asyncio.get_running_loop()
        remaining = self.dial_limit
        while True:
            remaining -= 1
            ip = ipaddress.ip_address(self.address)
            family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
            sock = None
            try:
                sock = socket.socket(family, socket.SOCK_STREAM)
                sock.setblocking(False)
                await loop.sock_connect(sock, socket_address(str(ip), port))
            except OSError as error:
                if sock is not None:
                    sock.close()
                if remaining <= 0:
                    raise
                if not self.used_other:
                    if not self._advance(error):
                        raise
                elif self.dial_limit != 3 or not unreachable(error, first=self.address):
                    raise
                # A third attempt can only revisit the last approved IP.
                # Yield to shutdown and recheck before opening another socket.
                if self.dial_limit > 2:
                    await asyncio.sleep(.05)
                    self.recheck()
                continue
            except BaseException:
                if sock is not None:
                    sock.close()
                raise
            try:
                self.recheck()
                return await asyncio.open_connection(sock=sock, **options)
            except BaseException:
                sock.close()
                raise
