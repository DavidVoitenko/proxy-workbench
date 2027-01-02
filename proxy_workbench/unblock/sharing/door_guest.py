"""The other side of `door`: the invitation becomes a port of this computer that leads to the one at home.

The pinned core listens on 127.0.0.1 and carries every connection through the personal key. For Minecraft Java the
world is also announced to the game on this very computer, so it shows up in the list by itself. The announcement does
not leave the computer (TTL 0), and `Doorstep` lets nobody else of the Wi-Fi in.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import json
import math
import secrets
import socket
import threading
import time

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.peer_tunnel import format_minecraft_lan_motd
from ..nodes.model import UnblockError
from ..servers import portmap
from . import door, door_invite, friend


LOOPBACK = door.LOOPBACK
#: Where every Minecraft Java listens for worlds that are open to the local network.
GAMES = '224.0.2.60', 4445
_CHUNK = 64 * 1024
_REST = 10000                       # 22 becomes 10022: a port below 1024 needs an administrator on some systems.


def local_port(number, protocols, *, fixed=False, taken=()):
    """The same number where that is possible, so that people can type what they know."""
    def free(value):
        return value not in taken and all(portmap.is_free(protocol, value) for protocol in protocols)
    if fixed:
        if free(number):
            return number
        raise UnblockError('port_busy')
    # The remote desktop of Windows refuses 127.0.0.1:3389 as "this very computer".
    first = number + _REST if number < 1024 or number == 3389 else number
    for value in (first, number + 2 * _REST, *(20000 + secrets.randbelow(40000) for _ in range(20))):
        if value < 65536 and free(value):
            return value
    raise UnblockError('port_busy')


def core_config(invitation, ports, hello):
    """`ports`: {(protocol, port at home): port here}. The TCP way is tried first for TCP, the UDP way for UDP."""
    ways = {node.kind: node.outbound(node.kind) for node in invitation.nodes}
    names = list(ways)

    def group(name, order):
        return dict(name=name, type='fallback', proxies=order, url=f'http://{door.HELLO[0]}/', interval=30, lazy=False,
                    timeout=5000)

    def tunnel(protocol, here, target, way):
        return dict(network=[protocol], address=f'{LOOPBACK}:{here}', target=target, proxy=way)
    return {
        'mode': 'rule', 'log-level': 'silent', 'allow-lan': False, 'bind-address': LOOPBACK, 'ipv6': True,
        'find-process-mode': 'off', 'geo-auto-update': False, 'tun': {'enable': False}, 'dns': {'enable': False},
        'profile': {'store-selected': False, 'store-fake-ip': False},
        'proxies': list(ways.values()),
        'proxy-groups': [group('tcp', sorted(names, key=lambda kind: kind != 'vless')),
                         group('udp', sorted(names, key=lambda kind: kind == 'vless'))],
        'tunnels': [*(tunnel(protocol, here, f'{LOOPBACK}:{number}', protocol) for (protocol, number), here in ports.items()),
                    tunnel('tcp', hello, '%s:%d' % door.HELLO, 'tcp')],
        'rules': ['MATCH,REJECT'],
    }


def greet(port, timeout=8.0):
    """What the home computer says about the door, or None when it cannot be reached."""
    with suppress(OSError, ValueError, KeyError, TypeError):
        with socket.create_connection((LOOPBACK, port), timeout=timeout) as line:
            line.settimeout(timeout)
            line.sendall(b'GET / HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n' % door.HELLO[0].encode())
            raw = b''
            while len(raw) < 8192 and (data := line.recv(4096)):
                raw += data
        head, _, body = raw.partition(b'\r\n\r\n')
        if head.startswith(b'HTTP/1.1 200'):
            found = json.loads(body)
            return dict(left=int(found['left']), silent=[int(number) for number in found['silent']][:door_invite.MAX_PORTS])
    return None


class Doorstep:
    """The game connects to the address that has announced the world, and that is the one of the network card.

    So the port has to be open there as well, but only for this computer: a connection from another device has
    another address and ends at once.
    """

    def __init__(self, address, port):
        self.address, self.port, self._loop, self._stop = address, port, None, None
        ready, self._error = threading.Event(), None

        async def main():
            self._loop, self._stop = asyncio.get_running_loop(), asyncio.Event()
            try:
                server = await asyncio.start_server(self._serve, address, port, limit=_CHUNK)
            except OSError as exc:
                self._error = exc
                return
            else:
                self.listens = server.sockets[0].getsockname()[1]
            finally:
                ready.set()
            await self._stop.wait()
            server.close()
            tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        self._thread = threading.Thread(target=lambda: asyncio.run(main()), name='unblock-doorstep', daemon=True)
        self._thread.start()
        ready.wait(10)
        if self._error is not None:
            raise UnblockError('port_busy')

    async def _serve(self, reader, writer):
        other = None
        try:
            if writer.get_extra_info('peername')[0] not in (self.address, LOOPBACK):
                return
            other = await asyncio.open_connection(LOOPBACK, self.port, limit=_CHUNK)
            async with asyncio.TaskGroup() as group:
                group.create_task(self._pump(reader, other[1]))
                group.create_task(self._pump(other[0], writer))
        except* (OSError, asyncio.CancelledError):
            pass
        finally:
            for line in filter(None, (writer, other and other[1])):
                line.transport.abort()

    @staticmethod
    async def _pump(reader, writer):
        while data := await reader.read(_CHUNK):
            writer.write(data)
            await writer.drain()
        if writer.can_write_eof():
            writer.write_eof()

    def close(self):
        if self._thread.is_alive():
            with suppress(RuntimeError, AttributeError):
                self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(5)


def announce(address, port, title):
    """One announcement for the game on this computer. TTL 0 keeps it inside.

    False when the system refuses it. Since version 15 macOS asks the person whether an application may use the local
    network, and until the yes every such packet ends with "No route to host".
    """
    with suppress(OSError, VpnError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        sock.bind((address, 0))
        sock.sendto(format_minecraft_lan_motd(title, port), GAMES)
        return True
    return False


def worlds(seconds=3.5, *, stopped=lambda: False):
    """Ports of the Minecraft worlds that are open on this computer now. The game names them twice in three seconds."""
    found, own = [], {LOOPBACK, portmap.local_address(GAMES[0]), portmap.local_address('192.0.2.1')}
    with suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, 'SO_REUSEPORT'):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.bind(('', GAMES[1]))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GAMES[0]) + bytes(4))
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0 and not stopped():
            sock.settimeout(min(left, .3))
            with suppress(TimeoutError, UnicodeError, ValueError):
                data, (address, _) = sock.recvfrom(1024)
                text = data.decode('utf-8')
                number = int(text.partition('[AD]')[2].partition('[/AD]')[0].rpartition(':')[2])
                title = text.partition('[MOTD]')[2].partition('[/MOTD]')[0]
                # Ours are the worlds of friends, and those of other people in the network are not here.
                if address in own and 0 < number < 65536 and title != TITLE and number not in found:
                    found.append(number)
    return found


TITLE = 'Proxy Workbench'


class Visit:
    """One opened invitation. `open` → local addresses; `close` ends them. The time of the invitation ends them too."""

    def __init__(self, data, code, *, core=None, clock=time.time, pause=10.0):
        self.invitation = door_invite.read(code, now=clock())
        self._data, self._make, self._clock, self._pause = data, core or friend._start_core, clock, pause
        self._lock, self._ended = threading.RLock(), threading.Event()
        self.ports, self.reached, self.silent, self.until = {}, None, [], self.invitation.until
        self.listed = None                      # Whether the game hears about the world. None: not tried yet.
        self._core = self._step = self._hello = None
        self._retry, self._failures = 0.0, 0

    @property
    def running(self):
        return bool(self.ports) and not self._ended.is_set()

    def open(self):
        with self._lock:
            chosen = {}
            for _, number in self.invitation.ports:
                protocols = tuple(p for p, n in self.invitation.ports if n == number)
                if number not in chosen:
                    chosen[number] = local_port(number, protocols, fixed=self.invitation.kind in door.FIXED,
                                                taken=chosen.values())
            self._hello = local_port(20000 + secrets.randbelow(40000), ('tcp',), taken=chosen.values())
            self.ports = {(protocol, number): chosen[number] for protocol, number in self.invitation.ports}
            try:
                self._launch()
            except BaseException:
                self.close()
                raise
        self._ask()
        threading.Thread(target=self._watch, name='unblock-visit', daemon=True).start()
        return self

    def _launch(self):
        self._core = self._make(self._data)
        self._core.load(json.dumps(core_config(self.invitation, self.ports, self._hello), ensure_ascii=False).encode())
        # The core only logs a port that it could not open.
        deadline = time.monotonic() + friend._PROOF
        while any(portmap.is_free(protocol, here) for (protocol, _), here in self.ports.items()):
            if time.monotonic() >= deadline:
                raise UnblockError('port_busy')
            time.sleep(.05)

    def _ask(self):
        found = greet(self._hello)
        self.reached = found is not None
        if found is not None:
            # By the clock of the home computer: the one here may be wrong. Rounded up, so that the home ends it and not we.
            self._failures = 0
            self.until, self.silent = math.ceil(self._clock() + found['left']), found['silent']

    def _watch(self):
        due = time.monotonic() + self._pause
        while not self._ended.wait(1.5):
            if self._clock() >= self.until:
                return self.close()
            with suppress(Exception):
                self._world()
            if time.monotonic() >= due:             # Also when the world cannot be shown, for example on a busy port.
                due = time.monotonic() + self._pause
                with suppress(Exception):
                    if self._core is not None and self._core.alive():
                        self._ask()
                    else:
                        self._restart()

    def _restart(self):
        with self._lock:
            if self._ended.is_set() or time.monotonic() < self._retry:
                return
            self.reached = False
            if self._core is not None:
                self._core.close()
                self._core = None
            self._retry = time.monotonic() + min(2 ** self._failures, 60)
            self._failures += 1
            try:
                self._launch()
            except BaseException:               # A core that runs without our document would never be replaced.
                core, self._core = self._core, None
                if core is not None:
                    core.close()
                raise

    def _world(self):
        """Show the world to the game while the home computer answers."""
        if self.invitation.kind != 'minecraft_java':
            return
        here = next(iter(self.ports.values()))
        address = portmap.local_address(GAMES[0]) or portmap.local_address('192.0.2.1')
        with self._lock:
            if self._ended.is_set():
                return
            if self._step is not None and self._step.address != address:
                self._step.close()
                self._step = None
            if address in (None, LOOPBACK) or not self.reached:
                self.listed = None
                return
            if self._step is None:
                self.listed = False                 # Until the door for the game stands.
                self._step = Doorstep(address, here)
        self.listed = announce(address, here, TITLE)

    def close(self):
        self._ended.set()
        with self._lock:
            step, core, self._step, self._core = self._step, self._core, None, None
            self.reached = False
        for item in filter(None, (step, core)):
            with suppress(Exception):
                item.close()

    def view(self):
        """For the state of the service. The keys of the invitation stay here."""
        return dict(running=self.running, kind=self.invitation.kind, until=self.until, reached=self.reached,
                    silent=list(self.silent), listed=self.listed,
                    ports=[dict(protocol=protocol, port=number, here=here, address=f'{LOOPBACK}:{here}')
                           for (protocol, number), here in self.ports.items()])


__all__ = ['Doorstep', 'GAMES', 'Visit', 'announce', 'core_config', 'greet', 'local_port', 'worlds']
