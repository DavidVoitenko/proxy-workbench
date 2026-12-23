"""CLI over a disposable encrypted vault. Every socket is constrained to loopback."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import socket
import struct
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, udp as personal_udp
from proxy_workbench.vpn import udp as vpn_udp
from tests.proxies.own import test_broker_serve168 as broker


LOCAL = '127.0.0.1'
# Only carried inside SOCKS frames. The offline guard forbids dialing these.
TARGET = '93.184.216.34'
KEY = bytes(range(32))
HEADER = b'\x00\x00\x00\x01' + socket.inet_aton(TARGET)
APP = HEADER + struct.pack('!H', 4321)
ECHO = HEADER + struct.pack('!H', 4322)
ASSOCIATE = b'\x05\x03\x00\x01'
SUCCESS = b'\x05\x00\x00\x01'


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class UdpServe(unittest.TestCase):
    free_port = staticmethod(broker.Serve.free_port)
    command = broker.Serve.command

    def setUp(self):
        broker.Serve.setUp(self)
        self.http = self.select
        with self.open_desk() as desk:
            text = f'socks5://test:local-test-secret@owned.invalid:{self.upstream.getsockname()[1]}'
            ticket = desk.handle('preview', dict(text=text))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='file', provider='Local'))['items']
            row, = [item for item in rows if item['proxy'].startswith('socks5:')]
            with patch.object(personal_check, 'check_one', return_value=broker.PASSED):
                desk.handle('check', dict(ids=[row['id']], target=broker.TARGET))
                desk.worker.join(3)
            self.select = ['--account', row['id'], '--revision', str(row['revision']), '--confirm-owner']
        self.options = ['--udp-target', f'{TARGET}:4321', '--confirm-udp']
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_UDP_ECHO=f'{TARGET}:4322',
                                     PROXY_WORKBENCH_UDP_ECHO_KEY=KEY.hex()))
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value=LOCAL))
        self.relay = self.datagram()

    def open_desk(self):
        desk = personal.PersonalDesk(self.data, file_only=True)
        desk.handle('vault-unlock', dict(password=broker.PASSWORD))
        return closing(desk)

    def datagram(self):
        sock = self.enterContext(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        sock.bind((LOCAL, 0))
        sock.settimeout(2)
        return sock

    def upstream_control(self, *, host=LOCAL):
        conn = self.enterContext(self.upstream.accept()[0])
        conn.settimeout(3)
        with conn.makefile('rb') as lines:
            self.assertEqual(lines.read(3), b'\x05\x01\x02')
            conn.sendall(b'\x05\x02')
            auth = b'\x01\x04test\x11local-test-secret'
            self.assertEqual(lines.read(len(auth)), auth)
            conn.sendall(b'\x01\x00')
            self.assertEqual(lines.read(10), ASSOCIATE + bytes(6))
            conn.sendall(SUCCESS + socket.inet_aton(host) + struct.pack('!H', self.relay.getsockname()[1]))
        return conn

    def measure(self, *, bad=False):
        with self.upstream_control() as conn:
            data, source = self.relay.recvfrom(1024)
            self.assertEqual(data[:10], ECHO)
            reply = vpn_udp._reply(data[10:], KEY, time.time())
            self.assertIsNotNone(reply)
            self.relay.sendto(data if bad else ECHO + reply, source)
            self.assertEqual(conn.recv(1), b'')

    def associate(self, port, address, *, upstream=LOCAL):
        control = self.enterContext(socket.create_connection((LOCAL, port), timeout=3))
        control.sendall(b'\x05\x01\x00')
        self.assertEqual(control.recv(2), b'\x05\x00')
        control.sendall(ASSOCIATE + socket.inet_aton(address[0]) + struct.pack('!H', address[1]))
        peer = self.upstream_control(host=upstream) if upstream else None
        with control.makefile('rb') as stream:
            reply = stream.read(10)
        if upstream != LOCAL:
            self.assertEqual(reply[1], 1 if upstream else 2)
            return
        self.assertEqual(reply[:8], SUCCESS + socket.inet_aton(LOCAL))
        return control, peer, (LOCAL, int.from_bytes(reply[8:], 'big'))

    def serve(self, client):
        class Output(StringIO):
            called = False

            def flush(self):
                if not self.called and self.getvalue():
                    self.called = True
                    address = json.loads(self.getvalue())['address']
                    self_test.assertTrue(address.startswith('socks5://127.0.0.1:'))
                    client(int(address.rpartition(':')[-1]))

        self_test = self
        with (ThreadPoolExecutor(1) as pool, patch.object(sys, 'stdin', StringIO(broker.PASSWORD+'\n')),
              redirect_stdout(Output()) as output, redirect_stderr(StringIO()) as errors):
            attempt = pool.submit(self.measure)
            code = __main__.main([*self.args, *self.select, *self.options, '--seconds', '1', '--json'])
            attempt.result()
        self.assertEqual((code, output.called, errors.getvalue()), (0, True, ''))
        self.resolve.assert_awaited_once()

    def test_exact_application_frames_and_usage(self):
        client, rogue = self.datagram(), self.datagram()
        request, response = APP + b'client query', APP + b'server reply'

        def run(port):
            control, peer, addr = self.associate(port, client.getsockname())
            rogue.sendto(request, addr)
            for packet in (ECHO + b'wrong port', APP[:2]+b'\1'+APP[3:]+b'fragment',
                           APP + bytes(1201), APP, b'\0\0\0\3\1x\1\1data', request):
                client.sendto(packet, addr)
            packet, source = self.relay.recvfrom(4096)
            self.assertEqual(packet, request)
            rogue.sendto(APP + b'spoofed', source)
            for packet in (APP + bytes(1201), ECHO + b'wrong peer', response, APP + b'extra'):
                self.relay.sendto(packet, source)
            self.assertEqual(client.recvfrom(4096), (response, addr))
            client.settimeout(.1)
            with self.assertRaises(TimeoutError):
                client.recvfrom(4096)
            control.close()
            self.assertEqual(peer.recv(1), b'')
            client.sendto(request, addr)
            self.relay.settimeout(.1)
            with self.assertRaises(TimeoutError):
                self.relay.recvfrom(4096)

        self.serve(run)
        with self.open_desk() as desk:
            item, = desk._items(access_ids=(self.select[1],))
            self.assertEqual(item['traffic_bytes'], len(request) + len(response))

    def test_default_listener_refuses_udp(self):
        replies = []

        class Output(StringIO):
            def flush(self):
                if replies or not self.getvalue():
                    return
                port = int(json.loads(self.getvalue())['address'].rpartition(':')[-1])
                with socket.create_connection((LOCAL, port), timeout=2) as control:
                    control.sendall(b'\x05\x01\x00' + ASSOCIATE + socket.inet_aton(LOCAL) + b'\x10\x01')
                    with control.makefile('rb') as lines:
                        replies.append(lines.read(12))

        with (patch.object(sys, 'stdin', StringIO(broker.PASSWORD+'\n')), redirect_stdout(Output()),
              redirect_stderr(StringIO()) as errors):
            code = __main__.main([*self.args, *self.select, '--seconds', '1', '--json'])
        self.assertEqual((code, errors.getvalue()), (0, ''))
        self.assertEqual(replies, [b'\x05\x00\x05\x07\x00\x01' + bytes(6)])
        self.resolve.assert_not_called()

    def test_refusals_before_probe(self):
        self.command(*self.select, *self.options[:-1], error='udp_confirmation_required')
        self.command(*self.select, '--confirm-udp', error='invalid_arguments')
        self.command(*self.select, *self.options, *self.options, error='invalid_arguments')
        self.command(*self.http, *self.options, error='udp_unavailable')
        self.command(*self.select, *self.options, '--dns-profile', 'a', 'b', error='invalid_arguments')
        for host in (LOCAL, 'other.invalid', '93.184.216.35'):
            self.command(*self.select, '--confirm-udp', '--udp-target', f'{host}:4321', error='udp_unavailable')
        (self.data / 'denylist.txt').write_text(f'socks5://{TARGET}:4321\n')
        self.command(*self.select, *self.options, error='udp_unavailable')
        self.resolve.assert_not_called()

    def test_invalid_probe_never_announces(self):
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.measure, bad=True)
            self.command(*self.select, *self.options, error='udp_unavailable')
            result.result()

    def test_bound_port_control_idle_and_denial(self):
        client = self.datagram()

        def run(port):
            self.associate(port, (LOCAL, 0), upstream=None)
            self.associate(port, ('127.0.0.2', 4181), upstream=None)
            self.associate(port, client.getsockname(), upstream='127.0.0.2')
            control, peer, _ = self.associate(port, client.getsockname())
            peer.close()
            self.assertEqual(control.recv(1), b'')
            control, peer, _ = self.associate(port, client.getsockname())
            self.assertEqual(control.recv(1), b'')
            self.assertEqual(peer.recv(1), b'')
            control, peer, addr = self.associate(port, client.getsockname())
            (self.data / 'denylist.txt').write_text(f'socks5://{TARGET}:4321\n')
            client.sendto(APP + b'denied', addr)
            self.assertEqual(control.recv(1), b'')
            self.assertEqual(peer.recv(1), b'')
            self.relay.settimeout(.1)
            with self.assertRaises(TimeoutError):
                self.relay.recvfrom(1024)

        with patch.object(personal_udp, '_IDLE', .15):
            self.serve(run)

    def test_provider_budget_does_not_send_a_prefix(self):
        client = self.datagram()
        query = APP + b'budget'
        account = dict(provider='Local', storage='file')
        with self.open_desk() as desk:
            desk.handle('provider-budget', dict(account, limit_bytes=len(query)+3, period='day', confirm=True))

        def run(port):
            control, peer, addr = self.associate(port, client.getsockname())
            client.sendto(query, addr)
            data, source = self.relay.recvfrom(1024)
            self.assertEqual(data, query)
            self.relay.sendto(APP + b'too much', source)
            self.assertEqual(control.recv(1), b'')
            self.assertEqual(peer.recv(1), b'')
            client.settimeout(.1)
            with self.assertRaises(TimeoutError):
                client.recvfrom(1024)

        self.serve(run)
        with self.open_desk() as desk:
            budget = desk.handle('provider-budget', account)['budget']
            self.assertEqual((budget['remaining_bytes'], budget['used_bytes']), (3, len(query)))

    def test_expired_evidence_and_no_tcp_fallback(self):
        client = self.datagram()

        def run(port):
            with socket.create_connection((LOCAL, port), timeout=2) as tcp:
                tcp.sendall(b'CONNECT service.invalid:443 HTTP/1.1\r\n\r\n')
                self.assertEqual(tcp.recv(1), b'')
            with socket.create_connection((LOCAL, port), timeout=2) as tcp:
                tcp.sendall(b'\x05\x01\x00' + b'\x05\x01' + APP[2:])
                with tcp.makefile('rb') as lines:
                    self.assertEqual(lines.read(4), b'\x05\x00\x05\x07')
            control, peer, addr = self.associate(port, client.getsockname())
            with patch.object(personal_udp, 'time', wraps=time) as clock:
                clock.time.return_value = time.time() + vpn_udp.MAX_AGE + 1
                client.sendto(APP + b'too late', addr)
                self.assertEqual(control.recv(1), b'')
                self.assertEqual(peer.recv(1), b'')
            self.relay.settimeout(.1)
            with self.assertRaises(TimeoutError):
                self.relay.recvfrom(1024)

        self.serve(run)

    def test_listener_expiry_closes_active_controls(self):
        controls = []

        def run(port):
            client = self.datagram()
            control, peer, _ = self.associate(port, client.getsockname())
            controls.extend((control, peer))

        self.serve(run)
        for control in controls:
            self.assertEqual(control.recv(1), b'')
