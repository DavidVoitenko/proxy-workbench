"""The local port of the program with servers behind it, for datagrams only. Everything is on 127.0.0.1.

Like the core, it knows a datagram by the port it comes from and not by a login. Each socket that asks gets an address of
its own at its server, and what comes to that address goes back to the socket.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, field
import socket
import struct
import threading
import time

from proxy_workbench.unblock.ways import stun

#: Names that this port knows, as a server would look them up.
ECHOES = ('one.stun.test', 1), ('two.stun.test', 1)


@dataclass
class Server:
    """What one server does with datagrams."""
    passes: bool = True             # Whether anything gets through at all.
    opened: bool = True             # Whether somebody may begin from outside.
    one_address: bool = True        # Whether everybody sees the same address of one socket.
    lose: int = 0                   # Each so manieth packet of a stream is lost on the way there.
    greets: float = 0.0             # Seconds for which a server over TCP opens its own line. What was sent before comes then.
    asked: list = field(default_factory=list)


class Port:
    def __init__(self, case, server=None):
        self.server, self.lines, self.login = server or Server(), {}, None
        self._case, self._flows, self._lock = case, {}, threading.Lock()
        self._tcp = self._own(socket.create_server(('127.0.0.1', 0)))
        self._udp, self._stun = self._line(), self._line()
        self.number = self._tcp.getsockname()[1]
        for work in (self._accept, self._relay, self._answer):
            threading.Thread(target=work, daemon=True).start()

    def _own(self, sock):
        self._case.addCleanup(sock.close)
        return sock

    def _line(self):
        line = self._own(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        line.bind(('127.0.0.1', 0))
        return line

    def _accept(self):
        with suppress(OSError):
            while True:
                stream = self._own(self._tcp.accept()[0])       # It holds the relay until the program closes it.
                threading.Thread(target=self._greet, args=(stream,), daemon=True).start()

    def _greet(self, stream):
        with suppress(OSError, IndexError):
            methods = stream.recv(2)
            offered = stream.recv(methods[1])
            if self.login is not None:
                if 2 not in offered:
                    return stream.close()
                stream.sendall(b'\5\2')
                head = stream.recv(2)
                user = stream.recv(head[1])
                secret = stream.recv(stream.recv(1)[0])
                right = (user.decode(), secret.decode()) == self.login
                stream.sendall(b'\1' + (b'\0' if right else b'\1'))
                if not right:
                    return stream.close()
            else:
                stream.sendall(b'\5\0')
            stream.recv(10)
            stream.sendall(b'\5\0\0\1' + socket.inet_aton('127.0.0.1') + struct.pack('!H', self._udp.getsockname()[1]))

    def _relay(self):
        """From the program to the outside."""
        with suppress(OSError):
            while True:
                packet, client = self._udp.recvfrom(4096)
                kind = packet[3]
                size = {1: 4, 3: 1 + packet[4]}[kind]
                where, (number,), inside = packet[4:4 + size], struct.unpack('!H', packet[4 + size:6 + size]), packet[6 + size:]
                target = self._stun.getsockname() if kind == 3 else (socket.inet_ntoa(where), number)
                server = self.lines.get(client[1], self.server)
                if not server.passes:
                    continue
                flow = self._flow(client, server, target)
                flow['count'] += len(inside) > 100
                if server.lose and len(inside) > 100 and flow['count'] % server.lose == 0:
                    continue
                flow['known'].add(target)
                if (wait := flow['ready'] - time.monotonic()) > 0:
                    threading.Timer(wait, flow['line'].sendto, (inside, target)).start()
                else:
                    flow['line'].sendto(inside, target)

    def _flow(self, client, server, target):
        key = client if server.one_address else (client, target)
        if key not in self._flows:
            self._flows[key] = flow = dict(line=self._line(), known=set(), count=0, client=client, server=server,
                                           ready=time.monotonic() + server.greets)
            threading.Thread(target=self._back, args=(flow,), daemon=True).start()
        return self._flows[key]

    def _back(self, flow):
        """From the outside to the program."""
        with suppress(OSError):
            while True:
                inside, sender = flow['line'].recvfrom(4096)
                if flow['server'].opened or sender in flow['known']:
                    self._udp.sendto(b'\0\0\0\1' + socket.inet_aton(sender[0]) + struct.pack('!H', sender[1]) + inside, flow['client'])

    def _answer(self):
        with suppress(OSError):
            while True:
                packet, client = self._stun.recvfrom(2048)
                asked = stun.decode(packet)
                for flow in [*self._flows.values()]:
                    if flow['line'].getsockname() == client:
                        flow['server'].asked.append(client)
                self._stun.sendto(stun.encode(stun.BINDING, stun.SUCCESS, [(stun.ATTR_MAPPED_ADDRESS, client)],
                                              transaction=asked.transaction), client)
