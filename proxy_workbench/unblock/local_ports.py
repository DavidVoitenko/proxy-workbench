"""Ports on 127.0.0.1: a free one, and a refusing holder of the session port between two cores."""
from __future__ import annotations

from contextlib import suppress
import os
import selectors
import socket
import threading

from .model import UnblockError


LOOPBACK = '127.0.0.1'


def bind(port=0):
    """A TCP and a UDP socket on one loopback port. The mixed listener needs both."""
    if port:
        with socket.socket() as probe:
            probe.settimeout(.5)
            # Address reuse below would also accept a port that another program serves on every interface.
            if probe.connect_ex((LOOPBACK, port)) == 0:
                raise UnblockError('port_unavailable')
    tcp, udp = socket.socket(), socket.socket(type=socket.SOCK_DGRAM)
    try:
        if os.name == 'nt':
            tcp.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        tcp.bind((LOOPBACK, port))
        udp.bind((LOOPBACK, tcp.getsockname()[1]))
        return tcp, udp
    except OSError:
        tcp.close()
        udp.close()
        raise UnblockError('port_unavailable') from None


def free_port():
    for _ in range(20):
        with suppress(UnblockError):
            tcp, udp = bind()
            with tcp, udp:
                return tcp.getsockname()[1]
    raise UnblockError('port_unavailable')


class Barrier:
    """Holds the session port and refuses every request while no core serves it.

    Applications keep pointing at the port, so nothing leaves the computer
    directly and no other program can take the port and receive their traffic.
    """

    def __init__(self, port=0):
        self._tcp, self._udp = bind(port)
        self.port = self._tcp.getsockname()[1]
        self._wake, self._bell = socket.socketpair()
        self._tcp.listen(64)
        self._tcp.setblocking(False)    # A client can leave between the event and `accept`.
        self._thread = threading.Thread(target=self._run, name='unblock-barrier', daemon=True)
        self._thread.start()

    def _run(self):
        # Not select(): a scan in the same application may hold more than 1024 descriptors.
        with selectors.DefaultSelector() as ready:
            ready.register(self._tcp, selectors.EVENT_READ)
            ready.register(self._wake, selectors.EVENT_READ)
            while all(key.fileobj is not self._wake for key, _ in ready.select()):
                self._accept()

    def _accept(self):
        with suppress(OSError):
            client, _ = self._tcp.accept()
            with client:
                self._refuse(client)

    @staticmethod
    def _refuse(client):
        client.settimeout(.1)
        head = client.recv(4096)
        if head[:1] == b'\x05':
            client.sendall(b'\x05\xff')
        elif head and head[:1] != b'\x04':
            client.sendall(b'HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')

    def close(self):
        if self._tcp.fileno() < 0:
            return
        self._bell.send(b'x')
        self._thread.join(2)
        for sock in (self._tcp, self._udp, self._wake, self._bell):
            sock.close()
