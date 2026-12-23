"""Reviewed USB groups at the CLI. Synthetic activations and loopback only."""
import asyncio
import io
import json
import queue
import secrets
import signal
import socket
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.network.trusted import modems_port as port, networks as tn
from proxy_workbench.base.secrets import proxy_authorization
from proxy_workbench.vpn.exits import VpnError
from tests.network.trusted import test_modem234 as preflight, test_modems230 as fixture


START = ['modems', '--start-ports', '1', '2', '--confirm-owned-service']
LOCAL = '127.0.0.1'


class Group(unittest.TestCase):
    field = fixture.Modems.field
    route = fixture.Modems.route
    local = fixture.LocalPorts.local
    session = fixture.LocalPorts.session
    fetch = fixture.LocalPorts.fetch
    cli = preflight.Preflight.cli
    check = preflight.Preflight.check
    reviews = preflight.Preflight.reviews
    sock = preflight.Preflight.sock

    def setUp(self):
        preflight.Preflight.setUp(self)
        self.specs = {slot: dict(token=secrets.token_urlsafe(32), review=review, port=0,
                                 seconds=15, max_bytes=65536) for slot, review in self.reviews().items()}
        self.data = dict(self.pin, ports=self.specs)

    def private(self, event):
        for value in (*self.pin.values(), 'wwan', '10.0.', 'private.invalid', '/sys/devices/',
                      *(spec[k] for spec in self.specs.values() for k in ('review', 'token'))):
            self.assertNotIn(value, str(event))
        self.assertIs(event['applied'], False)

    def rejected(self, data, args=START):
        code, (event,) = self.cli(args, data)
        self.assertEqual((code, event.get('outcome')), (3, 'rejected'))
        self.private(event)
        return event['reason']

    def test_private_complete_distinct_configuration_before_reading_routes(self):
        one, two = self.specs.values()
        tty = io.StringIO(json.dumps(self.data))
        tty.isatty = lambda: True
        duplicate = io.StringIO(json.dumps(self.data).replace('"port": 0', '"port": 0, "port": 0'))
        with patch.object(port, '_route', side_effect=AssertionError):
            for args in (START[:-1], START + ['--preflight', '2'], START + ['--select', '1'],
                         START + ['--gateway', '1234'], START + ['--seconds', '12'],
                         START + ['--max-bytes', '42'], START + ['--diagnostic-port', '0'],
                         START[:2] + ['2', '2', START[-1]], START[:2] + ['65', START[-1]]):
                self.rejected(self.data, args)
            for bad in (tty, duplicate, self.pin, dict(self.data, address=LOCAL), dict(self.data, token=one['token']),
                        dict(self.pin, ports={'1': one}), dict(self.pin, ports={**self.specs, '3': two}),
                        dict(self.pin, ports={'1': dict(one, port=9999), '2': dict(two, port=9999)})):
                self.rejected(bad)
            for bad in (dict(token=one['token']), dict(token='weak'), dict(seconds=True), dict(seconds=0),
                        dict(max_bytes=67108865), dict(max_bytes=1.5), dict(port=80), dict(port=False),
                        dict(seconds=901), dict(review=None), dict(host='other.example.test')):
                self.rejected(dict(self.pin, ports={'1': one, '2': dict(two, **bad)}))
            self.rejected(dict(self.pin, ports={'1': one, '2': {k: v for k, v in two.items() if k != 'review'}}))

    def test_reviews_check_every_route_and_service_before_any_bind(self):
        with patch.object(port, '_bound', side_effect=AssertionError):
            with patch.dict(self.specs['2'], review=self.specs['1']['review']):
                self.assertEqual(self.rejected(self.data), 'mobile_path_mismatch')
            self.assertEqual(self.rejected(dict(self.data, host='other.example.test')), 'mobile_path_mismatch')
            with patch.dict(self.rows['wwan2'][0], gateway='10.0.2.5'):
                self.assertEqual(self.rejected(self.data), 'mobile_path_mismatch')
            with patch.dict(self.devices[2], OperatorCode='00105'):
                self.assertEqual(self.rejected(self.data), 'mobile_path_mismatch')
            same = port._route(1, self.pin['address'])
            self.specs['2']['review'] = port._review(2, self.pin['host'], same, secrets.token_hex(16))
            with patch.object(port, '_route', return_value=same):
                self.assertEqual(self.rejected(self.data), 'network_ambiguous')

    def test_failed_binding_or_busy_second_port_rolls_back_whole_group(self):
        with (patch.object(port, '_bound', side_effect=[socket.socket(), VpnError('mobile_bind_unavailable')]),
              patch.object(asyncio, 'start_server', side_effect=AssertionError)):
            self.assertEqual(self.rejected(self.data), 'mobile_bind_unavailable')
        with (socket.socket() as first, socket.socket() as busy,
              patch.object(port, '_bound', side_effect=lambda route: socket.socket())):
            for spec, sock in zip(self.specs.values(), (first, busy)):
                sock.bind((LOCAL, 0))
                spec['port'] = sock.getsockname()[1]
            first.close()
            busy.listen()
            self.assertEqual(self.rejected(self.data), 'mobile_port_unavailable')
            with socket.socket() as retry:
                retry.bind((LOCAL, self.specs['1']['port']))

    def test_second_listen_failure_closes_started_and_reserved_sockets(self):
        real = asyncio.start_server
        reserved = []

        async def reserve(*args, **kwargs):
            self.assertIs(kwargs['start_serving'], False)
            server = await real(*args, **kwargs)
            reserved.append(server)
            if len(reserved) == 2:
                server.start_serving = Mock(side_effect=OSError('private.invalid'))
            return server

        with (patch.object(asyncio, 'start_server', reserve),
              patch.object(port, '_bound', side_effect=lambda route: socket.socket())):
            self.assertEqual(self.rejected(self.data), 'mobile_port_unavailable')
        self.assertEqual(len(reserved), 2)
        self.assertTrue(all(not server.sockets for server in reserved))

    def run_group(self):
        self.local()
        self.events = queue.Queue()
        output = Mock()
        output.write.side_effect = lambda line: self.events.put(json.loads(line))
        source = io.StringIO(json.dumps(self.data))

        def worker():
            self.events.put(tn.main(START, stdin=source, stdout=output))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 4)
        self.addCleanup(self.active.clear)
        event = self.events.get(timeout=5)
        self.private(event)
        self.assertEqual((event['state'], event['host'], event['username']), ('listening', LOCAL, 'workbench'))
        self.assertEqual([row['slot'] for row in event['slots']], [1, 2])
        first, second = event['slots']
        self.assertNotEqual(first['port'], second['port'])
        for row in event['slots']:
            spec = self.specs[str(row['slot'])]
            for key in ('seconds', 'max_bytes'):
                self.assertEqual(row[key], spec[key])
        return [(row['port'], proxy_authorization('workbench', self.specs[str(row['slot'])]['token']))
                for row in event['slots']]

    def stopped(self, slot, reason, number):
        event = self.events.get(timeout=6)
        self.private(event)
        self.assertEqual((event['state'], event['selected'], event['reason']), ('stopped', slot, reason))
        with self.assertRaises(OSError):
            socket.create_connection((LOCAL, number), timeout=1).close()
        return event['used_bytes']

    def test_two_authenticated_ports_one_survives_renumbering(self):
        first, second = self.run_group()
        with self.assertRaisesRegex(OSError, '407'):
            self.fetch(self.session(first[0], second[1]))
        self.assertEqual(self.dials, [])
        left = self.session(*first)
        self.fetch(left)
        self.fetch(self.session(*second))
        self.primary = self.active[1]
        self.active = [self.primary]
        self.assertGreater(self.stopped(1, 'mobile_path_mismatch', first[0]), 0)
        self.assertFalse(left.sock.recv(1))
        self.fetch(self.session(*second))
        self.assertEqual(self.dials, [('wwan1', self.pin['address']), ('wwan2', self.pin['address']),
                                     ('wwan2', self.pin['address'])])
        self.devices[2]['Apn'] = 'changed.invalid'
        self.assertGreater(self.stopped(2, 'mobile_path_mismatch', second[0]), 0)
        self.assertEqual(self.events.get(timeout=3), 3)

    def test_traffic_limit_then_independent_expiry(self):
        self.specs['1']['max_bytes'] = 27
        self.specs['2']['seconds'] = 2
        first, second = self.run_group()
        with self.assertRaises(OSError):
            self.fetch(self.session(*first))
        self.assertEqual(self.stopped(1, 'traffic_limit', first[0]), 27)
        self.fetch(self.session(*second))
        self.assertGreater(self.stopped(2, 'expired', second[0]), 27)
        self.assertEqual(self.events.get(timeout=3), 0)

    def test_slow_route_on_one_port_does_not_block_other_port(self):
        started, release = threading.Event(), threading.Event()
        original = port._route

        def delayed(slot, address, previous=None):
            if slot == 1 and previous is not None:
                started.set()
                if not release.wait(5):
                    raise VpnError('mobile_path_unavailable')
                raise VpnError('mobile_path_mismatch')
            return original(slot, address, previous)

        with patch.object(port, '_route', delayed):
            first, second = self.run_group()
            try:
                self.assertTrue(started.wait(4))
                self.fetch(self.session(*second))
                self.assertTrue(self.events.empty())
            finally:
                release.set()
            self.stopped(1, 'mobile_path_mismatch', first[0])
            self.devices[2]['Apn'] = 'changed.invalid'
            self.stopped(2, 'mobile_path_mismatch', second[0])
            self.assertEqual(self.events.get(timeout=3), 3)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX signals')
    def test_signals_stop_all_ports_and_pending_clients(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            with subprocess.Popen([sys.executable, '-B', '-m', 'tests.network.trusted.test_modems236'],
                                  text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as proc:
                try:
                    with proc.stdin:
                        json.dump(self.data, proc.stdin)
                    ready = json.loads(proc.stdout.readline())
                    self.private(ready)
                    clients = [self.enterContext(socket.create_connection((LOCAL, row['port']), timeout=3))
                               for row in ready['slots']]
                    for client in clients:
                        client.sendall(b'CONNECT ')
                    proc.send_signal(sig)
                    self.assertEqual(proc.wait(timeout=6), 128 + sig, proc.stderr.read())
                    events = [json.loads(line) for line in proc.stdout]
                    self.assertEqual(sorted(event['selected'] for event in events), [1, 2])
                    for event in events:
                        self.private(event)
                        self.assertEqual((event['state'], event['reason']), ('stopped', 'signal'))
                    for client in clients:
                        try:
                            self.assertFalse(client.recv(1))
                        except ConnectionResetError:
                            pass
                finally:
                    if proc.poll() is None:
                        proc.kill()


if __name__ == '__main__':
    # Exercise the public entry point in a child with its own signal handlers.
    case = fixture.Modems()
    try:
        case.setUp()
        with patch.object(port, '_bound', side_effect=lambda route: socket.socket()):
            raise SystemExit(__main__.main(['trusted-networks', *START]))
    finally:
        case.doCleanups()
