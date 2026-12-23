"""Constrain Chrome's own connection attempts to one confirmed HTTPS authority.

Page interception cannot see browser-internal requests such as connectivity
checks triggered by TLS errors. A temporary loopback socket rejects them
before touching the selected group. No TLS termination or generic routing.
"""
from __future__ import annotations

import asyncio
import ipaddress
from concurrent.futures import Future
from contextlib import contextmanager, suppress
import threading
import time


_LOCAL = '127.0.0.1'
_REFUSED = b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'


async def _copy(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()


def public_ipv4(value):
    """Canonical public unicast pin. Never resolve a supplied name at an exit."""
    if type(value) is not str:
        raise ValueError('invalid pin')
    ip = ipaddress.IPv4Address(value)
    if (str(ip) != value or value == '168.63.129.16' or not ip.is_global or ip.is_multicast or ip.is_reserved
            or ip in ipaddress.IPv4Network('192.0.0.0/24')
            or ip in ipaddress.IPv4Network('192.88.99.0/24')):
        raise ValueError('invalid pin')
    return value


async def _exchange(reader, writer, authority, group_port, destination):
    head = await reader.readuntil(b'\r\n\r\n')
    line = head.split(b'\r\n', 1)[0]
    if line not in (b'CONNECT ' + authority + b' HTTP/1.1', b'CONNECT ' + authority + b' HTTP/1.0'):
        writer.write(_REFUSED)
        await writer.drain()
        return
    upstream, remote = await asyncio.open_connection(_LOCAL, group_port, limit=16384)
    tasks = []
    try:
        # Never pass client headers, credentials, or a pipelined second
        # request to the group. Only the fixed authority crosses this hop.
        remote.write(b'CONNECT ' + destination + b' HTTP/1.1\r\nHost: ' + destination + b'\r\n\r\n')
        await remote.drain()
        reply = await upstream.readuntil(b'\r\n\r\n')
        fields = reply.split(b'\r\n', 1)[0].split(b' ', 2)
        if len(fields) < 2 or fields[0] not in (b'HTTP/1.0', b'HTTP/1.1') or fields[1] != b'200':
            writer.write(_REFUSED)
            await writer.drain()
            return
        writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
        await writer.drain()
        tasks = [asyncio.create_task(_copy(reader, remote)), asyncio.create_task(_copy(upstream, writer))]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        remote.close()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


@contextmanager
def confirmed_origin(group_port, host, port, deadline, *, pin=None):
    """Expose the current page's validated authority for one context lifetime."""
    from proxy_workbench.sites.browser_check import normalize_domain
    if (normalize_domain(host) != host or type(group_port) is not int or not 1 <= group_port <= 65535
            or type(port) is not int or not 1 <= port <= 65535):
        raise ValueError('invalid origin')
    authority = f'{host}:{port}'.encode('ascii')
    # Keep the original authority for inbound CONNECT and end-to-end TLS/SNI.
    # Only the group sees the fixed, operator-approved numeric destination.
    destination = authority if pin is None else f'{public_ipv4(pin)}:{port}'.encode('ascii')
    ready = Future()

    async def serve():
        loop = asyncio.get_running_loop()
        stop = asyncio.Event()
        clients = set()

        async def handle(reader, writer):
            try:
                await asyncio.wait_for(_exchange(reader, writer, authority, group_port, destination),
                                       max(0, deadline - time.monotonic()))
            except (OSError, EOFError, asyncio.TimeoutError, asyncio.LimitOverrunError):
                pass
            finally:
                writer.close()

        def accept(reader, writer):
            if len(clients) >= 32 or stop.is_set() or time.monotonic() >= deadline:
                writer.close()
                return
            task = asyncio.create_task(handle(reader, writer))
            clients.add(task)
            task.add_done_callback(clients.discard)

        server = await asyncio.start_server(accept, _LOCAL, 0, limit=16384)
        try:
            ready.set_result((server.sockets[0].getsockname()[1], loop, stop))
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop.wait(), max(0, deadline - time.monotonic()))
        finally:
            stop.set()
            if isinstance(loop, asyncio.SelectorEventLoop):
                # Selector loops attach accepted sockets to the server on
                # the next tick. Stop accepting first, then let outstanding
                # transports attach before close() invalidates the server.
                for sock in server.sockets:
                    loop.remove_reader(sock.fileno())
                await asyncio.sleep(0)
            server.close()
            for task in list(clients):
                task.cancel()
            await asyncio.gather(*clients, return_exceptions=True)
            await server.wait_closed()

    def worker():
        try:
            asyncio.run(serve())
        except Exception as exc:
            if not ready.done():
                ready.set_exception(exc)

    thread = threading.Thread(target=worker, name='pwb-page-origin', daemon=True)
    thread.start()
    try:
        local_port, loop, stop = ready.result(timeout=max(0, deadline - time.monotonic()))
        yield local_port
    finally:
        if ready.done() and not ready.exception():
            _, loop, stop = ready.result()
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(stop.set)
        thread.join(timeout=2)
        if thread.is_alive():
            raise TimeoutError('origin listener did not stop')
