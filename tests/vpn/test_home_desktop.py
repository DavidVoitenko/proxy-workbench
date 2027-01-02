"""Only simulated LAN inventory, real loopback sockets and an echo in place of Workbench."""
import asyncio
from contextlib import redirect_stdout, suppress
from dataclasses import replace
from datetime import datetime
import io
import socket
import unittest
from unittest import mock

from proxy_workbench.gateway import lan
from proxy_workbench.network.dns import lab
from proxy_workbench.vpn.home import desktop, dns, night as home_night
from .test_home_dns import HOST, ROUTER, SITE, TV, flight, query


LOOP = '127.0.0.1'
HOME = desktop.Home(HOST, (TV,), 19101)
CARD = lan.Interface('en1', '192.168.3.0/24', (3,))
IDENT = 'a' * 16


def state():
    return dict(ok=True, options=dict(hide_address=False, shield='one', kill_switch=False),
                session=dict(way=None, device=False, phase='stopped', stopping=False, kill_switch=False),
                shield=dict(level='one', now=None),
                many=dict(ports=dict(rows=[dict(port=19101, id=IDENT, state='on', address='127.0.0.1:19101')])),
                nodes=[dict(id=IDENT, source='personal', enabled=True, kind='vless', security='tls')])


class Admission(unittest.TestCase):
    def setUp(self):
        self.routes = self.enterContext(mock.patch.object(desktop, '_forwarding', return_value=False))
        self.wifi = self.enterContext(mock.patch.object(desktop.handoff_page, 'network_state', return_value={'kind': 'unknown'}))

    def test_only_a_known_private_link_and_explicit_hosts(self):
        HOME.check(CARD)
        replace(HOME, sites=(SITE,), router=ROUTER).check(CARD)
        for changes in (dict(host='0.0.0.0'), dict(host='127.0.0.1'), dict(host='8.8.8.8'), dict(host='192.168.3.0'),
                        dict(devices=()), dict(devices=(TV, TV)), dict(devices=(TV, HOST)), dict(port=True),
                        dict(devices=('192.168.4.8',)), dict(devices=('192.168.3.255',)), dict(devices=('::1',)),
                        dict(devices=tuple(f'192.168.3.{i}' for i in range(10, 27))),
                        dict(port=80), dict(port=70000),
                        dict(devices=(TV + '/32',)), dict(router=TV, sites=(SITE,)), dict(router='8.8.8.8', sites=(SITE,)),
                        dict(night=True, sites=(SITE,), router=ROUTER)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(HOME, **changes).check(CARD)
        for card in (None, replace(CARD, network='192.168.0.0/16'), replace(CARD, name='utun3')):
            with self.assertRaises(ValueError):
                HOME.check(card)
        self.wifi.return_value = dict(kind='public')
        with self.assertRaises(ValueError):
            HOME.check(CARD)
        self.wifi.return_value = dict(kind='unknown')
        self.routes.return_value = True
        with self.assertRaises(ValueError):
            HOME.check(CARD)

    def test_protection_and_an_unavailable_or_wrong_port_win(self):
        self.assertEqual(desktop._server(state(), HOME.port, False), IDENT)
        self.assertEqual(desktop._server(state(), HOME.port, True), IDENT)
        for path, change in [('options', dict(hide_address=True)), ('options', dict(shield='two')),
                             ('session', dict(phase='blocked')), ('session', dict(device=True)),
                             ('session', dict(stopping=True)), ('session', dict(way='without_server')),
                             ('shield', dict(now='tor')), ('shield', dict(now='sealed')), ('shield', dict(now='two')),
                             ('shield', dict(level='tor')), ('node', dict(source='public')), ('node', dict(enabled=False)),
                             ('node', dict(security='none')), ('port', dict(port=7890)), ('port', dict(state='off')),
                             ('port', dict(address='192.168.3.4:19101'))]:
            supplied = state()
            row = dict(supplied, node=supplied['nodes'][0], port=supplied['many']['ports']['rows'][0])[path]
            row.update(change)
            for tv in (True, False):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    desktop._server(supplied, HOME.port, tv)
        for bad in (None, {}, dict(state(), nodes=None), dict(state(), ok=1)):
            with self.assertRaises(ValueError):
                desktop._server(bad, HOME.port, False)
        for key in ('session', 'options'):
            strict = state()
            strict[key]['kill_switch'] = True
            with self.assertRaises(ValueError):
                desktop._server(strict, HOME.port, True)
            self.assertEqual(desktop._server(strict, HOME.port, False), IDENT)

    def test_cli_defaults_no_listeners_no_implicit_consent(self):
        base = ['--host', HOST, '--device', TV, '--port', '19101']
        tv = ['tv', *base, '--site', SITE, '--router-dns', ROUTER]
        with redirect_stdout(io.StringIO()), mock.patch.object(desktop, 'run') as run:
            for args in (['gateway', *base], ['tv', *base], tv, [*tv, '--allow-direct', '--night'],
                         ['gateway', *base, '--ipv4-only', '--allow-direct']):
                self.assertEqual(desktop.main(args), 2)
            run.assert_not_called()
            self.assertEqual(desktop.main(['gateway', *base, '--ipv4-only']), 0)
            run.assert_awaited_once_with(HOME)
            self.assertEqual(desktop.main(tv + ['--allow-direct']), 0)
            run.assert_awaited_with(replace(HOME, router=ROUTER, sites=(SITE,)))


class LocalGateway(desktop.Gateway):
    def __init__(self, home):
        super().__init__(home)
        self.bound = {}

    def _socket(self, kind, port):
        sock = socket.socket(socket.AF_INET, kind)
        sock.bind((LOOP, 0))
        sock.setblocking(False)
        self.bound[kind, port] = sock.getsockname()
        return sock


class Serving(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connected, self.end = asyncio.Event(), asyncio.Event()
        self.requests = []
        self.proxy = await asyncio.start_server(self._echo, LOOP, 0)
        self.addAsyncCleanup(self.proxy.wait_closed)
        self.addCleanup(self.proxy.close)
        self.home = replace(HOME, devices=(LOOP,), port=self.proxy.sockets[0].getsockname()[1])

    async def _echo(self, reader, writer):
        try:
            if await reader.readexactly(3) != b'\5\1\0':
                return
            writer.write(b'\5\0')
            if await reader.readexactly(4) != b'\5\1\0\3':
                return
            host = await reader.readexactly((await reader.readexactly(1))[0])
            port = int.from_bytes(await reader.readexactly(2), 'big')
            self.requests.append((host.decode('ascii'), port))
            writer.write(b'\5\0\0\1' + bytes(6))
            self.connected.set()
            while data := await reader.read(4096):
                writer.write(data)
                await writer.drain()
        except (OSError, EOFError):
            pass
        finally:
            writer.close()
            self.end.set()

    async def open(self, **changes):
        self.gateway = LocalGateway(replace(self.home, **changes))
        self.addAsyncCleanup(self.gateway.close)
        await self.gateway.open()

    async def tcp(self, port):
        address = self.gateway.bound[socket.SOCK_STREAM, port]
        reader, writer = await asyncio.open_connection(*address)
        self.addCleanup(writer.close)
        return reader, writer

    async def udp(self, name=SITE):
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            await loop.sock_sendto(sock, query(name), self.gateway.bound[socket.SOCK_DGRAM, 53])
            data = await asyncio.wait_for(loop.sock_recv(sock, 512), 5)
            self.assertEqual(lab.parse_message(data).answers[0][0], name)

    async def test_real_udp_tcp_dns_and_socks_by_name_with_fragmented_tls(self):
        await self.open(sites=(SITE,), router=ROUTER)
        self.assertNotIn((socket.SOCK_STREAM, 80), self.gateway.bound)
        await self.udp()
        reader, writer = await self.tcp(53)
        writer.write(dns.frame(query('cdn.' + SITE)))
        reply = await asyncio.wait_for(dns.read_frame(reader, 512), 5)
        self.assertEqual(lab.parse_message(reply).answers[0][0], 'cdn.' + SITE)
        reader, writer = await self.tcp(443)
        data = dns.tls_hello.fragment(flight(), (3, 45)) + b'test'
        writer.write(data)
        self.assertEqual(await asyncio.wait_for(reader.readexactly(len(data)), 5), data)
        self.assertEqual(self.requests, [(SITE, 443)])
        self.assertFalse(self.gateway.night.enabled)
        await self.gateway.close()
        await asyncio.wait_for(self.end.wait(), 5)
        self.assertEqual(await reader.read(), b'')
        self.assertFalse(self.gateway.tasks or self.gateway.questions.tickets)

    async def test_gateway_http_host_and_tunnel_only_after_same_device_dns(self):
        await self.open()
        await self.udp()
        for port, message in [(443, flight('other.example')), (80, b'GET / HTTP/1.1\r\nHost: other.example\r\n\r\n'),
                              (80, b'GET / HTTP/1.1\r\nHost: video.example\r\nHost: video.example\r\n\r\n')]:
            reader, writer = await self.tcp(port)
            writer.write(message)
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')
        self.assertFalse(self.requests)
        reader, writer = await self.tcp(80)
        head = b'GET / HTTP/1.1\r\nHost: video.example:80\r\n\r\n'
        writer.write(head)
        self.assertEqual(await asyncio.wait_for(reader.readexactly(len(head)), 5), head)
        self.assertEqual(self.requests, [(SITE, 80)])
        self.assertEqual(self.gateway.night.view()['rows'], [])
        self.assertEqual(list(self.gateway.seen), [LOOP])

    async def test_a_question_for_a_name_is_not_yet_a_way_through_the_vpn(self):
        await self.open()
        await self.udp()
        reader, writer = await self.tcp(80)
        with mock.patch.object(asyncio, 'open_connection', side_effect=ConnectionRefusedError):
            writer.write(b'GET / HTTP/1.1\r\nHost: video.example\r\n\r\n')
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')
        self.assertEqual(self.gateway.seen, {})

    async def test_exit_loss_never_dials_the_site_or_the_router(self):
        await self.open()
        await self.udp()
        reader, writer = await self.tcp(443)
        with mock.patch.object(asyncio, 'open_connection', side_effect=ConnectionRefusedError) as dial, mock.patch.object(
                dns, '_router') as router:
            writer.write(flight())
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')
        self.assertEqual(dial.await_count, 1)
        self.assertEqual(dial.await_args.args, (LOOP, self.home.port))
        router.assert_not_awaited()

    async def test_strangers_and_pressure_are_refused_before_any_work(self):
        gateway = LocalGateway(self.home)
        self.assertFalse(gateway._accept(LOOP))
        gateway.ready = True
        with mock.patch.object(gateway, '_start') as start:
            gateway.datagram_received(query(), (TV, 55555))
            gateway.datagram_received(query(), (LOOP, 53))
            gateway.datagram_received(bytes(1233), (LOOP, 55555))
            start.assert_not_called()
        with mock.patch.object(desktop.time, 'monotonic', return_value=1):
            self.assertTrue(all(gateway._accept(LOOP) for _ in range(desktop._RATE)))
            self.assertFalse(gateway._accept(LOOP))
        gateway.tasks = set(range(desktop._LIMIT))
        self.assertFalse(gateway._accept(LOOP))
        self.assertEqual(len(gateway._rate), 1)

    async def test_cancel_and_partial_failure_release_every_listener(self):
        gateway = LocalGateway(self.home)
        with mock.patch.object(asyncio.get_running_loop(), 'create_datagram_endpoint', side_effect=OSError):
            with self.assertRaises(OSError):
                await gateway.open()
        self.assertFalse(gateway.ready or any(item.is_serving() for item in gateway.tcp))
        await self.open()
        reader, writer = await self.tcp(443)
        await asyncio.wait_for(self.gateway.close(), 5)
        await asyncio.wait_for(self.gateway.close(), 5)
        self.assertFalse(self.gateway.ready or self.gateway.tasks or self.gateway._writers)
        with suppress(ConnectionResetError):
            self.assertEqual(await asyncio.wait_for(reader.read(), 5), b'')
        for (kind, _), address in self.gateway.bound.items():
            with socket.socket(socket.AF_INET, kind) as sock:
                if kind == socket.SOCK_STREAM:
                    with self.assertRaises(OSError):
                        await asyncio.wait_for(asyncio.get_running_loop().sock_connect(self._nonblocking(sock), address), 5)
                else:
                    sock.bind(address)

    async def test_night_records_only_in_gateway_mode_during_night_window(self):
        night_dt = datetime(2026, 1, 2, 2, 30)
        day_dt = datetime(2026, 1, 2, 12, 30)
        for label, enabled, when, expect_rows in (
            ('night_on', True, night_dt, True),
            ('day_on', True, day_dt, False),
            ('night_off', False, night_dt, False),
        ):
            with self.subTest(label), mock.patch.object(home_night, '_is_home', return_value=True):
                self.gateway = LocalGateway(replace(self.home, night=enabled))
                self.gateway.night = home_night.Night(gateway=True, enabled=enabled, now=lambda t=when: t)
                self.addAsyncCleanup(self.gateway.close)
                await self.gateway.open()
                await self.udp()
                reader, writer = await self.tcp(443)
                payload = flight() + b'hello'
                writer.write(payload)
                await writer.drain()
                self.assertEqual(await asyncio.wait_for(reader.readexactly(len(payload)), 5), payload)
                rows = self.gateway.night.view()['rows']
                if expect_rows:
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0][:2], [LOOP, SITE])
                    self.assertEqual(rows[0][2], len(payload))
                    self.assertEqual(rows[0][3], len(payload))
                else:
                    self.assertEqual(rows, [])
                await self.gateway.close()

    async def test_supervisor_prints_night_report_only_when_enabled(self):
        view_data = dict(full=False, rows=[[TV, SITE, 10, 20]])
        for enabled in (True, False):
            gateway = mock.Mock(open=mock.AsyncMock(), close=mock.AsyncMock(),
                                night=mock.Mock(view=mock.Mock(return_value=view_data)))
            out = io.StringIO()
            with mock.patch.object(desktop, 'Gateway', return_value=gateway), redirect_stdout(out), \
                    mock.patch.object(desktop.lan, 'interfaces', return_value={HOST: CARD}), \
                    mock.patch.object(desktop, '_forwarding', return_value=False), \
                    mock.patch.object(desktop.handoff_page, 'network_state', return_value={'kind': 'unknown'}), \
                    mock.patch.object(desktop, '_state', return_value=state()), \
                    mock.patch.object(asyncio, 'sleep', side_effect=asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await desktop.run(replace(HOME, night=enabled))
            text = out.getvalue()
            if enabled:
                self.assertIn(SITE, text)
                self.assertIn(TV, text)
            else:
                self.assertNotIn(SITE, text)
                gateway.night.view.assert_not_called()

    async def test_supervisor_closes_when_forwarding_turns_on(self):
        gateway = mock.Mock(open=mock.AsyncMock(), close=mock.AsyncMock(), night=mock.Mock())
        with mock.patch.object(desktop, 'Gateway', return_value=gateway), redirect_stdout(io.StringIO()), \
                mock.patch.object(desktop.lan, 'interfaces', return_value={HOST: CARD}), \
                mock.patch.object(desktop, '_forwarding', side_effect=[False, True]), \
                mock.patch.object(desktop.handoff_page, 'network_state', return_value={'kind': 'unknown'}), \
                mock.patch.object(desktop, '_state', return_value=state()), \
                mock.patch.object(asyncio, 'sleep', return_value=None):
            with self.assertRaises(ValueError):
                await desktop.run(HOME)
            gateway.open.assert_awaited_once()
            gateway.close.assert_awaited_once()

    @staticmethod
    def _nonblocking(sock):
        sock.setblocking(False)
        return sock

    async def test_supervisor_closes_on_link_change_port_change_or_cancellation(self):
        for loss in ('link', 'port', 'cancel'):
            gateway = mock.Mock(open=mock.AsyncMock(), close=mock.AsyncMock(), night=mock.Mock())
            next_state = state()
            next_state['many']['ports']['rows'][0]['state'] = 'off'
            with mock.patch.object(desktop, 'Gateway', return_value=gateway), redirect_stdout(io.StringIO()), \
                    mock.patch.object(desktop.lan, 'interfaces', side_effect=[{HOST: CARD}, {} if loss == 'link' else {HOST: CARD}]), \
                    mock.patch.object(desktop, '_forwarding', return_value=False), \
                    mock.patch.object(desktop.handoff_page, 'network_state', return_value={'kind': 'unknown'}), \
                    mock.patch.object(desktop, '_state', side_effect=[state(), next_state]), \
                    mock.patch.object(asyncio, 'sleep', side_effect=asyncio.CancelledError if loss == 'cancel' else None):
                with self.assertRaises(asyncio.CancelledError if loss == 'cancel' else ValueError):
                    await desktop.run(HOME)
                gateway.open.assert_awaited_once()
                gateway.close.assert_awaited_once()
