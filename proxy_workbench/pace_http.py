"""The network backend that lets HTTPX clients take part in the pace of new connections."""
from __future__ import annotations

import asyncio

import httpcore

from .pace import LINGER, _numeric, outside


def wrap(client, pace):
    """Count the connections of a client or a transport and close them at once. Returns the same object."""
    transports = [getattr(client, '_transport', client), *getattr(client, '_mounts', {}).values()]
    for pool in (getattr(item, '_pool', None) for item in transports):
        backend = getattr(pool, '_network_backend', None)
        if backend is None:
            continue
        if isinstance(getattr(backend, 'inner', None), httpcore.AsyncNetworkBackend):
            backend.inner = Backend(backend.inner, pace)        # SOCKS4 speaks inside of its own.
        else:
            pool._network_backend = Backend(backend, pace)
    return client


class Stream(httpcore.AsyncNetworkStream):
    def __init__(self, stream, pace, ended=None):
        self.stream, self.pace, self.ended = stream, pace, [] if ended is None else ended

    async def read(self, *args, **options):
        return await self.stream.read(*args, **options)

    async def write(self, *args, **options):
        return await self.stream.write(*args, **options)

    async def start_tls(self, *args, **options):
        try:
            return Stream(await self.stream.start_tls(*args, **options), self.pace, self.ended)
        except BaseException:
            await self.aclose()                 # Below a SOCKS proxy httpcore closes only the stream inside of this one.
            raise

    def get_extra_info(self, info):
        return self.stream.get_extra_info(info)

    async def aclose(self):
        try:
            await self.stream.aclose()
        finally:
            if not self.ended:                  # The stream inside of TLS is the same connection.
                self.ended.append(True)
                self.pace.closed()


class Backend(httpcore.AsyncNetworkBackend):
    def __init__(self, inner, pace):
        self._within, self._pace = inner, pace

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if not outside(host):
            return await self._within.connect_tcp(host, port, timeout=timeout, local_address=local_address,
                                                  socket_options=socket_options)
        pace, how, name, failure = self._pace, 'silent', None, None
        began = pace.begin()
        try:
            stream = await self._within.connect_tcp(host, port, timeout=timeout, local_address=local_address,
                                                    socket_options=[*(socket_options or ()), LINGER])
            how, name = 'open', _numeric(host, port) or stream.get_extra_info('server_addr')
        except httpcore.ConnectError as exc:
            failure = cause = exc
            while cause is not None and how == 'silent':
                if isinstance(cause, ConnectionRefusedError):
                    how = 'refused'
                cause = cause.__cause__ or cause.__context__
            raise
        except httpcore.ConnectTimeout as exc:
            failure = exc
            raise
        except asyncio.CancelledError:
            how = 'ended'
            raise
        finally:
            near = pace.end(began, how, name and tuple(name[:2]))
            if failure is not None:
                failure.pace = began, near      # For `attempt_of`.
        return Stream(stream, pace)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        return await self._within.connect_unix_socket(path, timeout=timeout, socket_options=socket_options)

    async def sleep(self, seconds):
        await self._within.sleep(seconds)
