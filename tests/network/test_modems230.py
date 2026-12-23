"""Two independent modem listeners. All packets stay on TCP loopback."""
import asyncio
import io
import json
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import queue
import secrets
import socket
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from proxy_workbench import __main__
from proxy_workbench.network import (
    trusted_modems_port as port, trusted_networks as tn, trusted_networks_linux as linux,
)
from proxy_workbench.base.secrets import proxy_authorization
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert


_HOST = 'files.example.test'
_IP = '9.9.9.20'  # synthetic route only
_LOCAL = '127.0.0.1'


def arguments(slot=1, seconds=15, maximum=65536):
    return ['modems', '--select', str(slot), '--diagnostic-port', '0', '--seconds', str(seconds),
            '--max-bytes', str(maximum), '--confirm-owned-service']


class Modems(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.service = dict(host=_HOST, address=_IP, token=secrets.token_urlsafe(32))
        self.primary = linux.nm._ROOT + '/ActiveConnection/1'
        self.active = [self.primary, linux.nm._ROOT + '/ActiveConnection/2']
        self.devices = {}
        for n in (1, 2):
            self.devices[n] = dict(
                Type='gsm', DeviceType=8, Device=f'/sys/devices/platform/a/usb1/1-{n}',
                Devices=[linux.nm._ROOT + f'/Devices/{n}'], IpInterface=f'wwan{n}',
                ActiveConnection=self.active[n - 1], DeviceId=str(n) * 40, DeviceIdentifier=str(n) * 40,
                Udi=f'/org/freedesktop/ModemManager1/Modem/{n}', Uuid=f'{n}2345678-9abc-4def-8123-456789012345',
                OperatorCode='00101', Apn='private.invalid', RegistrationState=1, Ip4Connectivity=4)
        cls = linux._Reader

        def reader():
            obj = object.__new__(cls)
            obj.deadline = time.monotonic() + 8
            obj.identity = linux.nm.Identity('a' * 32, ':1.8')
            obj._identity = lambda: obj.identity
            obj._get = self.field
            return obj

        self.enterContext(patch.object(linux, '_Reader', reader))
        self.enterContext(patch.object(linux.nm, '_bus', return_value=':1.9'))
        self.enterContext(patch.object(linux.nm, '_run', side_effect=self.route))
        self.enterContext(patch.object(socket, 'if_nametoindex', lambda name: int(name[-1]) + 8, create=True))
        self.rows = {f'wwan{n}': [dict(dev=f'wwan{n}', dst=_IP, prefsrc=f'10.0.{n}.2', gateway=f'10.0.{n}.1')]
                     for n in (1, 2)}

    def field(self, path, interface, name, signature, **options):
        if path == linux.nm._ROOT:
            return dict(PrimaryConnection=self.primary, ActiveConnections=self.active,
                        ConnectivityCheckEnabled=True)[name]
        if name == 'State':
            return {linux.nm._ACTIVE: 2, linux._DEVICE: 100, linux._MM + '.Modem': 11}[interface]
        return self.devices[int(path[-1])][name]

    def route(self, *args, timeout):
        self.assertEqual(args[:-1], ('ip', '-j', '-4', 'route', 'get', _IP, 'oif'))
        return json.dumps(self.rows[args[-1]])

    def test_consent_private_input_and_limits_before_any_reads(self):
        with patch.object(linux, '_Reader', side_effect=AssertionError):
            for args in (arguments()[:-1], arguments(0), arguments(seconds=0), arguments(maximum=-1),
                         arguments(seconds=901), arguments(maximum=2 ** 27), arguments() + ['--gateway', '8080']):
                self.assertEqual(tn.main(args, stdin=io.StringIO(), stdout=io.StringIO()), 3)
            for change in (dict(host='a.example.test:80'), dict(host='127.0.0.1'), dict(token='x' * 43),
                           dict(address='169.254.169.254'), dict(address='127.0.0.1'), dict(other=True)):
                output = io.StringIO()
                raw = json.dumps(dict(self.service, **change))
                self.assertEqual(tn.main(arguments(), stdin=io.StringIO(raw), stdout=output), 3)
                self.assertEqual(json.loads(output.getvalue())['reason'], 'invalid_mobile_service')
                self.assertNotIn(self.service['token'], output.getvalue())

    def test_product_entry_point_refuses_unsupported_binding_before_readiness(self):
        output = io.StringIO()
        with (patch('sys.stdin', io.StringIO(json.dumps(self.service))), patch('sys.stdout', output),
              patch.object(port, '_bound', side_effect=VpnError('mobile_bind_unavailable'))):
            code = __main__.main(['trusted-networks', *arguments(2)])
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(output.getvalue())['reason'], 'mobile_bind_unavailable')

    def test_tcp_connection_rechecks_device_and_numeric_peer(self):
        route = port._route(2, _IP)

        async def dial():
            sock = Mock()
            sock.getsockopt.return_value = b'wwan2\0'
            sock.getsockname.return_value = (route.source, 5555)
            sock.getpeername.return_value = (_IP, 443)
            loop = asyncio.get_running_loop()
            with (patch.object(port, '_bound', return_value=sock),
                  patch.object(socket, 'SO_BINDTODEVICE', 25, create=True),
                  patch.object(loop, 'sock_connect', AsyncMock()) as connect,
                  patch.object(asyncio, 'open_connection', AsyncMock(return_value=('reader', 'writer'))) as streams):
                self.assertEqual(await port._connect(route, _IP), ('reader', 'writer'))
                connect.assert_awaited_once_with(sock, (_IP, 443))
                streams.assert_awaited_once_with(sock=sock, limit=16384)
                sock.getpeername.return_value = ('10.0.2.4', 443)
                with self.assertRaises(VpnError):
                    await port._connect(route, _IP)
                sock.getpeername.return_value = (_IP, 443)
                sock.getsockname.return_value = ('10.0.1.2', 5000)
                with self.assertRaises(VpnError):
                    await port._connect(route, _IP)
                self.assertEqual(sock.close.call_count, 2)
                self.assertEqual(streams.await_count, 1)

        asyncio.run(dial())

    def test_secondary_has_its_own_route_and_reactivation_does_not_inherit(self):
        one, two = (port._route(n, _IP) for n in (1, 2))
        self.assertEqual((one.interface, two.interface), ('wwan1', 'wwan2'))
        self.assertEqual((one.source, two.source), ('10.0.1.2', '10.0.2.2'))
        for change in (dict(IpInterface='wwan1'), dict(Apn='changed'), dict(Ip4Connectivity=2),
                       dict(OperatorCode='00123'), dict(Device='/sys/devices/platform/a/usb1/1-4')):
            with patch.dict(self.devices[2], change), self.assertRaises(VpnError):
                port._route(2, _IP, two)
        row, = self.rows['wwan2']
        for change in (dict(dev='eth0'), dict(prefsrc='10.0.2.8'), dict(flags=['linkdown']),
                       dict(gateway='10.0.2.3'), dict(nexthops=[]), dict(dst='0.0.0.0')):
            with patch.dict(row, change), self.assertRaises(VpnError):
                port._route(2, _IP, two)
        self.rows['wwan2'].append(row)
        with self.assertRaises(VpnError):
            port._route(2, _IP)
        self.assertEqual(port._route(1, _IP, one), one)

    def test_device_and_source_binding_no_unbound_fallback(self):
        route = port._route(2, _IP)
        fake = Mock()
        fake.getsockopt.return_value = b'wwan2\0'
        fake.getsockname.return_value = (route.source, 5555)
        with patch.object(socket, 'SO_BINDTODEVICE', 25, create=True), patch.object(socket, 'socket', return_value=fake):
            self.assertIs(port._bound(route), fake)
            fake.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 25, b'wwan2\0')
            fake.bind.assert_called_once_with((route.source, 0))
            fake.getsockopt.return_value = b'wwan1\0'
            with self.assertRaises(VpnError):
                port._bound(route)
            fake.setsockopt.side_effect = PermissionError
            with self.assertRaises(VpnError):
                port._bound(route)
            self.assertEqual(fake.close.call_count, 2)
            fake.connect.assert_not_called()


class Service(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.observed.append(dict(self.headers))
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'ok')


class LocalPorts(unittest.TestCase):
    setUp = Modems.setUp
    field = Modems.field
    route = Modems.route

    def local(self):
        root = issue('Temporary modem test CA')
        leaf = _leaf_cert(root, _HOST)
        cert = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'test.pem'
        cert.write_bytes(private_key(leaf) + pem(leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert)
        self.trust = ssl.create_default_context(cadata=pem(root).decode())
        service = self.enterContext(ThreadingHTTPServer((_LOCAL, 0), Service))
        self.observed = service.observed = []
        service.socket = tls.wrap_socket(service.socket, server_side=True)
        worker = threading.Thread(target=service.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(service.shutdown)
        self.dials = []

        async def connect(route, address):
            self.dials.append((route.interface, address))
            return await asyncio.open_connection(_LOCAL, service.server_port)

        self.enterContext(patch.object(port, '_bound', side_effect=lambda route: socket.socket()))
        self.enterContext(patch.object(port, '_connect', connect))

    def start(self, slot, **opts):
        events = queue.Queue()
        output = Mock()
        output.write.side_effect = lambda data: events.put(json.loads(data))
        secret = secrets.token_urlsafe(32)
        source = io.StringIO(json.dumps(dict(self.service, token=secret)))
        worker = threading.Thread(target=tn.main, args=(arguments(slot, **opts),),
                                  kwargs=dict(stdin=source, stdout=output), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 4)
        self.addCleanup(self.devices[slot].update, Ip4Connectivity=1)
        ready = events.get(timeout=5)
        self.assertEqual(ready.get('state'), 'listening', ready)
        self.assertEqual(ready['host'], _LOCAL)
        for value in (secret, _HOST, _IP, 'wwan', 'private.invalid'):
            self.assertNotIn(value, str(ready))
        return ready['port'], proxy_authorization('workbench', secret), events

    def session(self, number, auth):
        conn = HTTPSConnection(_LOCAL, number, context=self.trust, timeout=5)
        self.addCleanup(conn.close)
        conn.set_tunnel(_HOST, 443, {'Proxy-Authorization': auth})
        return conn

    def fetch(self, conn):
        conn.request('GET', '/')
        with conn.getresponse() as result:
            self.assertEqual(result.read(), b'ok')

    def test_two_live_cli_ports_secondary_survives_primary_removal(self):
        self.local()
        a, password, first = self.start(1)
        b, other, second = self.start(2)
        self.assertNotEqual(a, b)
        left, right = self.session(a, password), self.session(b, other)
        self.fetch(left)
        self.fetch(right)
        self.assertEqual(self.dials, [('wwan1', _IP), ('wwan2', _IP)])
        self.primary = self.active[1]
        self.active = [self.primary]
        self.assertEqual(first.get(timeout=5)['reason'], 'mobile_path_mismatch')
        self.assertFalse(left.sock.recv(1))
        self.fetch(right)
        self.assertEqual(len(self.observed), 3)
        self.assertTrue(all('Proxy-Authorization' not in headers for headers in self.observed))
        self.devices[2]['Apn'] = 'changed.invalid'
        self.assertEqual(second.get(timeout=5)['reason'], 'mobile_path_mismatch')
        self.assertFalse(right.sock.recv(1))

    def test_bad_auth_destination_and_sni_are_denied(self):
        self.local()
        number, auth, _ = self.start(2)
        for value, name, status in (('', _HOST, 407), (auth + 'x', _HOST, 407), (auth, 'other.test', 403),
                                    (auth, _IP, 403), (auth, _HOST, 200)):
            with socket.create_connection((_LOCAL, number), timeout=4) as sock:
                sock.sendall((f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}:443\r\n'
                              f'Proxy-Authorization: {value}\r\n\r\n').encode())
                self.assertEqual(int(sock.recv(2048).split()[1]), status)
                if status == 200:
                    with self.assertRaises(OSError):
                        self.trust.wrap_socket(sock, server_hostname='other.test')
        self.assertEqual(self.dials, [('wwan2', _IP)])
        self.assertFalse(self.observed)

    def test_hard_traffic_and_lifetime_limits(self):
        self.local()
        a, auth, first = self.start(1, maximum=27)
        b, _, second = self.start(2, seconds=1)
        with self.assertRaises(OSError):
            self.fetch(self.session(a, auth))
        event = first.get(timeout=5)
        self.assertEqual((event['reason'], event['used_bytes']), ('traffic_limit', 27))
        self.assertEqual(second.get(timeout=5)['reason'], 'expired')
        for number in (a, b):
            with self.assertRaises(OSError):
                socket.create_connection((_LOCAL, number), timeout=1).close()
