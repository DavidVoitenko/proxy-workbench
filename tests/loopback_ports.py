"""One-use loopback TCP reservations for in-process test listeners."""
import asyncio
import os
import socket
from unittest.mock import patch


class Port:
    def __init__(self, case):
        self.socket = case.enterContext(socket.socket())
        self.socket.bind(('127.0.0.1', 0))
        self.address = self.socket.getsockname()

    def take(self, reuse=None):
        # The listener owns its descriptor. No extra copy keeps it listening
        # after shutdown, and there is no interval when the port is unbound.
        sock = self.socket.dup()
        self.socket.close()
        if reuse or (reuse is None and os.name == 'posix'):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return sock


def async_port(case):
    reserved = Port(case)
    # Covers both stream helpers and listeners that use a protocol factory.
    start = asyncio.BaseEventLoop.create_server

    async def accept(loop, protocol, host=None, port=None, **options):
        if (host, port) != reserved.address or reserved.socket.fileno() == -1:
            return await start(loop, protocol, host, port, **options)
        sock = reserved.take(options.get('reuse_address'))
        try:
            return await start(loop, protocol, sock=sock, **options)
        except BaseException:
            sock.close()
            raise

    case.enterContext(patch.object(asyncio.BaseEventLoop, 'create_server', accept))
    return reserved.address[1]


def share_port(case):
    from proxy_workbench import vpn_share
    port = Port(case)
    bind = vpn_share._Server.server_bind

    def bind_reserved(server):
        if (server.server_address != port.address or server.settings is not case.tls
                or port.socket.fileno() == -1):
            return bind(server)
        server.socket.close()
        server.socket = port.take()
        server.server_address = server.socket.getsockname()
        server.server_name, server.server_port = server.server_address[:2]

    case.enterContext(patch.object(vpn_share._Server, 'server_bind', bind_reserved))
    return port
