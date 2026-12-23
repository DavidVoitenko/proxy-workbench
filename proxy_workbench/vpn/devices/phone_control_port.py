"""Stop accepting TCP on one metered session without retiring its grant guard."""
from __future__ import annotations

import asyncio
import socket
import threading
import time

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own.gateway import _ClientReader


def state(listener):
    server = listener.server
    try:
        sockets = server.sockets
        if (server is not listener.gateway._grant_server or len(sockets) != 1
                or sockets[0].getsockname() != ('127.0.0.1', listener.port)):
            return None
    except OSError:  # The grant monitor closed the server during the snapshot.
        return None
    if server.is_serving():
        return 'paused' if listener.phone_paused else 'running'
    # Never restart an arbitrary closed server, even on the same grant.
    if listener.phone_paused and getattr(server, 'phone_stopped', False):
        return 'stopped'
    return None


async def _switch(listener, start, live):
    service = listener.gateway
    server = listener.server
    if not live() or state(listener) != ('stopped' if start else 'running'):
        return False

    if start:
        # Keep admission closed through both the preflight and the normal
        # resume check. No transfer can reach the gateway between the two.
        if (not await service._check_grant(fresh=True) or service.traffic_budget.exhausted
                or not live()):
            return False
        try:
            # Linux rechecks old connections at listen(), not only at bind().
            # Keep the paused socket exclusive until admission is approved.
            if server.phone_reuse:
                server.sockets[0].setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            await server.start_serving()
            if await service.set_phone_pause(False, live):
                server.phone_stopped = False
                return True
            return False
        finally:
            if service._phone_paused:
                service._revoke_now()

    if not await service.set_phone_pause(True, live) or not live():
        return False

    def protocol():
        return asyncio.StreamReaderProtocol(_ClientReader(limit=gateway.MAX_HEAD), service.handle)

    # Replace just the listening socket with a bound, non-listening socket.
    # The same loop, meter, deadline, provider slots and all filters stay live.
    server.close()
    reserved = None
    try:
        reserved = await asyncio.get_running_loop().create_server(
            protocol, '127.0.0.1', listener.port, start_serving=False)
        # Match the original listener's reuse setting at bind time to cope
        # with just-disconnected clients. Keep the reservation exclusive
        # while it is not listening, including on Linux.
        sock, = reserved.sockets
        reserved.phone_reuse = sock.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR)
        if reserved.phone_reuse:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        if not live():
            return False
        reserved.gateway = service
        reserved.phone_stopped = True
        listener.server = service._grant_server = reserved
        return True
    finally:
        if listener.server is server:
            # A bind failure or interrupted stop must never open another port.
            if reserved is not None:
                reserved.close()
            service._revoke_now()


def set_power(listener, start, authorized):
    """Run on the original event loop, bounded like PersonalListener.set_phone_pause."""
    if listener.loop.is_closed() or threading.current_thread() is listener.thread:
        return False
    end = time.monotonic() + gateway.LIVE_CONTROL_TIMEOUT

    def live():
        return (not listener._closed and not listener.gateway.shutting_down
                and authorized() and time.monotonic() < end)

    operation = _switch(listener, start, live)
    try:
        future = asyncio.run_coroutine_threadsafe(operation, listener.loop)
    except RuntimeError:
        operation.close()
        return False
    try:
        return future.result(max(0.0, end - time.monotonic()))
    except TimeoutError:
        future.cancel()
        return False
