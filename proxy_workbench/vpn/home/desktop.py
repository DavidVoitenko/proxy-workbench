"""Foreground, opt-in IPv4 web gateway. The host never forwards IP packets or changes routes.

Devices use this computer as DNS and (in gateway mode) as their only default
gateway. Web connections end at ordinary LAN sockets. The only outbound is
a fixed personal server port of Workbench. No system proxy, ARP or NAT.
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
from dataclasses import dataclass
import errno
import ipaddress
from pathlib import Path
import re
import socket
import sys
import time

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.gateway import lan, relay, server
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import handoff_page, share_page
from . import dns as home_dns, night as home_night


_LIMIT, _RATE, _IDLE = 96, 48, 180
_DNS, _HTTPS, _HTTP = 53, 443, 80


def _forwarding(interface):
    """Read only. If the machine already routes traffic, it cannot be a closed gateway."""
    if sys.platform == 'darwin':
        read = ctypes.CDLL(None).sysctlbyname
        read.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                         ctypes.c_void_p, ctypes.c_size_t]
        value = ctypes.c_int()
        size = ctypes.c_size_t(ctypes.sizeof(value))
        if read(b'net.inet.ip.forwarding', ctypes.byref(value), ctypes.byref(size), None, 0) or size.value != 4:
            raise OSError
        return bool(value.value)
    if sys.platform == 'win32':
        # MIB_IPINTERFACE_ROW through ForwardingEnabled. The system writes the whole row.
        class Row(ctypes.Structure):
            _fields_ = [('family', ctypes.c_uint16), ('luid', ctypes.c_uint64), ('index', ctypes.c_uint32),
                        ('reassembly', ctypes.c_uint32), ('identifier', ctypes.c_uint64),
                        ('intervals', ctypes.c_uint32 * 2), ('advertise', ctypes.c_ubyte),
                        ('forward', ctypes.c_ubyte), ('rest', ctypes.c_ubyte * 512)]
        query = ctypes.WinDLL('iphlpapi.dll', winmode=0x800).GetIpInterfaceEntry
        query.argtypes = [ctypes.POINTER(Row)]
        row = Row(family=socket.AF_INET, index=interface.marker[0])
        if query(ctypes.byref(row)):
            raise OSError
        return bool(row.forward)
    if sys.platform == 'linux':
        # A computer with Docker passes packets on, and then the rest of the device would leave past the VPN.
        keys = Path('/proc/sys/net/ipv4')
        return any((keys / name).read_text('ascii').strip() != '0'
                   for name in ('ip_forward', f'conf/{interface.name}/forwarding'))
    raise OSError


def _server(state, number, tv):
    """An ordinary mixed port can acquire DIRECT rules. A fixed personal port cannot."""
    try:
        options, session, shield = state['options'], state['session'], state['shield']
        if (state['ok'] is not True or options['hide_address'] is not False or options['shield'] != 'one'
                or shield['level'] != 'one' or shield['now'] not in (None, 'one')
                or session['way'] not in (None, 'key', 'public') or session['device'] is not False
                or session['phase'] not in ('connected', 'stopped') or session['stopping'] is not False
                or tv and (session['kill_switch'] is not False or options['kill_switch'] is not False)):
            raise ValueError
        rows = state['many']['ports']['rows']
        if type(rows) is not list or len(rows) > 20:
            raise ValueError
        row, = [item for item in rows if type(item) is dict and item.get('port') == number]
        ident = row['id']
        if (row['state'] != 'on' or row['address'] != f'127.0.0.1:{number}'
                or type(ident) is not str or not re.fullmatch('[a-f0-9]{16}', ident)):
            raise ValueError
        node, = [item for item in state['nodes'] if type(item) is dict and item.get('id') == ident]
        if (node['source'] != 'personal' or node['enabled'] is not True or not (
                node['kind'] == 'wireguard' or node['security'] in ('tls', 'reality'))):
            raise ValueError
        return ident
    except (KeyError, TypeError, ValueError):
        raise ValueError from None


def _state():
    from proxy_workbench.unblock.service.service import ask
    return ask(paths.default_data() / 'unblock', {'action': 'state'}, timeout=3)


def bound(host, kind, port, card=None):
    """A socket at this port for the home network only, or the error of the system.

    macOS gives a port below 1024 to an ordinary program only without an address. So the card is named there instead, and
    nobody from another network gets in. Who may be served is decided by the address of the device everywhere.
    """
    sock = socket.socket(socket.AF_INET, kind)
    try:
        if sys.platform == 'win32':
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        if sys.platform == 'darwin' and port < 1024:
            card = card or lan.interfaces().get(host)
            if card is None:
                raise OSError(errno.EADDRNOTAVAIL, 'card')
            sock.setsockopt(socket.IPPROTO_IP, 25, card.marker[0])      # IP_BOUND_IF
            sock.bind(('', port))
        else:
            sock.bind((host, port))
        return sock
    except BaseException:
        sock.close()
        raise


@dataclass(frozen=True)
class Home:
    host: str
    devices: tuple
    port: int
    sites: tuple = ()
    router: str | None = None
    night: bool = False

    def check(self, interface):
        if (not interface or not share_page._is_home(self.host) or share_page._VIRTUAL.search(interface.name)
                or type(self.port) is not int or not 1024 <= self.port <= 65535
                or not 1 <= len(self.devices) <= 16 or len(set(self.devices)) != len(self.devices)):
            raise ValueError
        network = ipaddress.IPv4Network(interface.network)
        taken = {network.network_address, network.broadcast_address}
        if not 22 <= network.prefixlen <= 30:
            raise ValueError
        for item in (self.host, *self.devices, *((self.router,) if self.router else ())):
            address = ipaddress.IPv4Address(item)
            if str(address) != item or address not in network or address in taken:
                raise ValueError
            taken.add(address)
        if (not self.sites and _forwarding(interface) or self.night and self.sites
                or handoff_page.network_state(self.host, interface.network, interface.name)['kind'] == 'public'):
            raise ValueError


async def _http(reader):
    head = await reader.readuntil(b'\r\n\r\n')
    first, *fields = head[:-4].split(b'\r\n')
    if not re.fullmatch(rb'(?:GET|HEAD|POST|OPTIONS|PUT|DELETE|PATCH) /[!-~]* HTTP/1\.[01]', first):
        raise ValueError
    host, = [value for key, value in map(relay._http_field, fields) if key == b'host']
    return home_dns.site(host.decode('ascii').removesuffix(':80')), head


class Gateway(asyncio.DatagramProtocol):
    """Bound TCP and UDP work together. Stop admitting clients before cancelling outstanding work."""

    def __init__(self, home):
        self.home = home
        self.questions = home_dns.Questions(home.host, home.devices, sites=home.sites, router=home.router)
        self.night = home_night.Night(gateway=not home.sites, enabled=home.night)
        self.tcp, self.udp, self.tasks, self._writers = [], None, set(), set()
        self.ready, self._rate = False, {}
        self.seen = {}                          # {device: when the server has answered it last}, no names of sites.

    def _accept(self, peer):
        if not self.ready or peer not in self.questions.devices or len(self.tasks) >= _LIMIT:
            return False
        now = int(time.monotonic())
        since, count = self._rate.get(peer, (now, 0))
        count = count + 1 if since == now else 1
        if count > _RATE:
            return False
        self._rate[peer] = now, count
        return True

    def _start(self, job):
        task = asyncio.create_task(job)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def datagram_received(self, data, addr):
        if 12 <= len(data) <= home_dns.MAX_QUERY and addr[1] >= 1024 and self._accept(addr[0]):
            self._start(self._reply(data, addr))

    async def _reply(self, data, addr):
        try:
            answer = await self.questions.answer(addr[0], data)
            if self.ready and answer and self.udp is not None:
                self.udp.sendto(answer, addr)
        except (ValueError, OSError):
            pass

    def _client(self, port, reader, writer):
        address = writer.get_extra_info('peername')
        if not address or not self._accept(address[0]):
            writer.close()
            return
        self._writers.add(writer)
        self._start(self._serve(port, address[0], reader, writer))

    async def _serve(self, port, peer, reader, writer):
        sink = None
        try:
            async with asyncio.timeout(12):
                if port == _DNS:
                    data = await home_dns.read_frame(reader, home_dns.MAX_QUERY)
                    answer = await self.questions.answer(peer, data, tcp=True)
                    if self.ready and answer:
                        writer.write(home_dns.frame(answer))
                        await writer.drain()
                    return
                name, first = await (home_dns.hello(reader) if port == _HTTPS else _http(reader))
                if not self.ready or not self.questions.permits(peer, name):
                    return
                source, sink = await server.open_tunnel(f'socks5h://127.0.0.1:{self.home.port}', name, port)
                if not self.ready:
                    return
                sink.write(first)
                await sink.drain()
                self.night.transfer(peer, name, up=len(first))
            try:
                async with asyncio.TaskGroup() as group:
                    group.create_task(relay.pipe(reader, sink, _IDLE, state={}, on_chunk=lambda data:
                                                self.night.transfer(peer, name, up=len(data))))
                    group.create_task(relay.pipe(source, writer, _IDLE, state={}, on_chunk=lambda data:
                                                self._answered(peer, name, data)))
            except* (OSError, EOFError):
                pass
        except (ValueError, OSError, EOFError, asyncio.LimitOverrunError, relay.UpstreamError):
            pass
        finally:
            self._writers.discard(writer)
            if sink:
                sink.close()
            writer.close()

    def _answered(self, peer, name, data):
        self.seen[peer] = time.monotonic()
        self.night.transfer(peer, name, down=len(data))

    def _socket(self, kind, port):
        sock = bound(self.home.host, kind, port)
        sock.setblocking(False)
        return sock

    async def open(self):
        try:
            for port in ((_HTTPS, _DNS) if self.home.sites else (_HTTPS, _HTTP, _DNS)):
                sock = self._socket(socket.SOCK_STREAM, port)
                try:
                    listener = await asyncio.start_server(
                        lambda r, w, p=port: self._client(p, r, w), sock=sock, limit=16384, backlog=64)
                except BaseException:
                    sock.close()
                    raise
                self.tcp.append(listener)
            sock = self._socket(socket.SOCK_DGRAM, _DNS)
            try:
                self.udp, _ = await asyncio.get_running_loop().create_datagram_endpoint(lambda: self, sock=sock)
            except BaseException:
                sock.close()
                raise
            self.ready = True
        except BaseException:
            await self.close()
            raise

    async def close(self):
        self.ready = False
        udp, self.udp = self.udp, None
        if udp is not None:
            udp.close()
        listeners, self.tcp = list(self.tcp), []
        for listener in listeners:
            listener.close()
            if hasattr(listener, 'close_clients'):
                listener.close_clients()
        for writer in list(self._writers):
            writer.close()
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for writer in list(self._writers):
            writer.close()
        self._writers.clear()
        for listener in listeners:
            await listener.wait_closed()
        self.questions.tickets.clear()
        self._rate.clear()
        self.night.close()


async def run(home):
    gateway = Gateway(home)
    interface = lan.interfaces().get(home.host)
    await asyncio.to_thread(home.check, interface)
    ident = _server(await asyncio.to_thread(_state), home.port, bool(home.sites))
    await gateway.open()
    try:
        if home.sites:
            print(tr('Только DNS. Остальные сайты открываются напрямую через роутер.',
                     'DNS only. Other sites go directly through the router.'), flush=True)
        else:
            print(tr('Веб-шлюз включён. Поддерживаются HTTP и HTTPS с открытым именем сайта.',
                     'Web gateway on. Supports HTTP and HTTPS with a visible site name.'), flush=True)
        print(tr('Для остановки нажмите Ctrl+C.', 'Press Ctrl+C to stop.'), flush=True)
        while True:
            await asyncio.sleep(1)
            gateway.questions.expire()
            gateway.night.active()
            if (lan.interfaces().get(home.host) != interface or not home.sites and _forwarding(interface)
                    or _server(await asyncio.to_thread(_state), home.port, bool(home.sites)) != ident):
                raise ValueError
    finally:
        try:
            if home.night:
                print(home_night.report(gateway.night.view()), flush=True)
        finally:
            await gateway.close()


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.vpn.home.desktop', allow_abbrev=False,
                                     description=tr('Только для домашней сети.', 'For a home network only.'))
    parser.add_argument('mode', choices=['gateway', 'tv'])
    parser.add_argument('--host', required=True)
    parser.add_argument('--device', action='append', required=True)
    parser.add_argument('--port', required=True, type=int)
    parser.add_argument('--ipv4-only', action='store_true', help=tr('На устройстве выключен IPv6.', 'Device IPv6 is off.'))
    parser.add_argument('--site', action='append', default=[])
    parser.add_argument('--router-dns')
    parser.add_argument('--allow-direct', action='store_true', help=tr(
        'Другие сайты и их DNS идут напрямую.', 'Other sites and their DNS go directly.'))
    parser.add_argument('--night', action='store_true', help=tr(
        'Показать ночной трафик при остановке.', 'Show night totals on stop.'))
    args = parser.parse_args(argv)
    tv = args.mode == 'tv'
    if (tv != bool(args.site) or tv != bool(args.router_dns) or tv != args.allow_direct or tv == args.ipv4_only
            or tv and args.night):
        parser.print_help()
        return 2
    try:
        asyncio.run(run(Home(args.host, tuple(args.device), args.port, tuple(args.site), args.router_dns, args.night)))
    except KeyboardInterrupt:
        pass
    except (UnblockError, OSError, ValueError, AttributeError, ctypes.ArgumentError):
        print(tr('Шлюз остановлен. Проверьте домашние адреса, защиту VPN и порт своего сервера. '
                 'Порты 53 и 443 должны быть свободны, для веб-шлюза также 80. Выключите раздачу интернета.',
                 'Gateway stopped. Check home addresses, VPN protection and your server port. '
                 'Ports 53 and 443 must be free, also 80 for the web gateway. Internet sharing must be off.'),
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
