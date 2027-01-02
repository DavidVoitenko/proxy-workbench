"""Integrated bad-network lab tests bound strictly to in-process GroupPorts."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
import contextlib
import io
import json
from pathlib import Path
import random
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_network_lab as gnl, group_ports
from proxy_workbench.base import maintenance
from proxy_workbench.network import lab
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network


# No supported system hands out these ports by itself: Linux starts at 32768,
# macOS and Windows at 49152.
QUIET_PORTS = range(20_000, 32_768)


def _free_port():
    """A free port that stays free until its owner binds it, possibly seconds later.

    A port chosen with bind(0) returns to the common pool at once. Any other
    socket of this or a parallel test process can receive it in the meantime.
    """
    for port in random.sample(QUIET_PORTS, 64):
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', port))
            except OSError:
                continue
            return port
    raise OSError('no quiet loopback port')


class GroupNetworkLabTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.addCleanup(self.guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = self.home / 'exports'
        self.exports.mkdir()
        self.manager = group_ports.GroupPorts(self.home)
        self.addCleanup(self.manager.close)
        self.lab = gnl.GroupNetworkLab(self.manager)
        self.addCleanup(self.lab.close)

    def _start_upstream(self, body, *, visits=None):
        class FakeProxy(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(3)
                line = self.rfile.readline()
                if visits is not None:
                    visits.append(line.decode('ascii', 'replace').strip())
                while self.rfile.readline() not in (b'\r\n', b''):
                    pass
                self.wfile.write(
                    b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % len(body)
                    + body
                )

        server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), FakeProxy)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_address[1]}'

    def _publish(self, rows, **status):
        (self.exports / 'ranked.json').write_text(json.dumps(rows), encoding='utf-8')
        (self.exports / 'status.json').write_text(json.dumps(status), encoding='utf-8')

    def _save_group(self, **fields):
        payload = dict(action='save', name='GroupA', port=_free_port())
        payload.update(fields)
        return self.manager.action(payload)['groups'][-1]

    def _http_get(self, port, path='/item', *, timeout=5):
        data = bytearray()
        with socket.create_connection(('127.0.0.1', port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(f'GET http://fixture.invalid{path} HTTP/1.1\r\nHost: fixture.invalid\r\nConnection: close\r\n\r\n'.encode())
            while chunk := sock.recv(16384):
                data.extend(chunk)
        return bytes(data)

    def _wait_idle(self, timeout=2.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.lab.status()
            if not state['running'] or state['session']['counters']['connections_active'] == 0:
                return state
            time.sleep(0.01)
        return self.lab.status()

    def _wait_for_lab_stop(self, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.lab.status()
            if not state['running']:
                return state
            time.sleep(0.02)
        self.fail('Group network lab did not stop in time')

    def test_udp_echo_package_cli_one_client_exact_loss_and_release(self):
        visits = []
        upstream = self._start_upstream(b'unused', visits=visits)
        self._publish([export_row(upstream, country='DE')])
        group = self._save_group(country='DE', limit_bytes=8192)
        self.manager.close()
        child = subprocess.Popen(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'group-network-lab', 'run',
             '--group', group['name'], '--data', str(self.home), '--group-port', str(group['port']),
             '--udp-echo', '--profile', 'poor-wifi', '--datagrams', '22', '--udp-seconds', '20', '--json'],
            cwd=Path(__file__).resolve().parents[2], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            opening = child.stdout.readline()
            started = json.loads(opening)
            self.assertEqual(started['transport_scope'], 'udp_loopback_echo')
            self.assertFalse(started['ip_packet_loss_emulated'])
            session = started['session']
            self.assertEqual(session['group_id'], group['id'])
            self.assertEqual(session['settings'], dict(delay_ms=60, jitter_ms=80, rate_kib_s=512, loss_percent=5))
            endpoint = session['host'], session['listen_port']
            self.assertEqual(endpoint[0], '127.0.0.1')
            self.assertNotEqual(endpoint[1], group['port'])
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client, \
                    socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
                client.bind((gnl.HOST, 0))
                other.bind((gnl.HOST, 0))
                client.settimeout(1)
                other.settimeout(.1)
                client.sendto(b'x' * 1201, endpoint)
                for sequence in range(1, 21):
                    payload = b'private-marker' + bytes([sequence])
                    before = time.monotonic()
                    client.sendto(payload, endpoint)
                    if sequence == 20:
                        with self.assertRaises(TimeoutError):
                            client.recvfrom(2048)
                    else:
                        self.assertEqual(client.recvfrom(2048), (payload, endpoint))
                        self.assertGreaterEqual(time.monotonic() - before, .10)
                    if sequence == 1:
                        other.sendto(b'other', endpoint)
                        with self.assertRaises(TimeoutError):
                            other.recvfrom(2048)
            out, err = child.communicate(timeout=5)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=5)
        self.assertEqual((child.returncode, err, visits), (0, b'', []))
        summary = json.loads(out)['summary']
        self.assertEqual(summary['stop_reason'], 'datagram_limit')
        counts = summary['counters']
        self.assertEqual((counts['received'], counts['rejected'], counts['intentional_losses'],
                          counts['delivered'], counts['unfinished']), (22, 2, 1, 19, 0))
        self.assertEqual((counts['request_bytes'], counts['reply_bytes']), (20 * len(payload), 19 * len(payload)))
        for marker in (b'private-marker', upstream.encode(), str(self.home).encode(), b'tcp_recovery'):
            self.assertNotIn(marker, opening + out)
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'), \
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, socket.socket() as tcp:
            udp.bind(endpoint)
            tcp.bind((gnl.HOST, group['port']))
            reopened = group_ports.GroupPorts(self.home)
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.status()['groups'][0]['budget']['used_bytes'], 0)

    def test_health_poll_does_not_discard_a_received_datagram(self):
        self._publish([export_row(self._start_upstream(b'unused'), country='DE')])
        group = self._save_group(country='DE')
        self.lab.close()
        self.lab = gnl.GroupNetworkLab(self.manager, udp_echo=gnl.UdpEchoLimits(1, 5))
        self.addCleanup(self.lab.close)
        with contextlib.closing(asyncio.new_event_loop()) as loop:
            cls = type(loop)
        receive = cls.sock_recvfrom

        async def late(loop, sock, size):
            # The kernel has consumed the packet, but a status poll runs
            # before the coroutine returns it to the lab.
            item = await receive(loop, sock, size)
            await asyncio.sleep(.15)
            return item

        with patch.object(cls, 'sock_recvfrom', late):
            session = self.lab.start(group['id'], start_group=True, overrides={'delay_ms': 1})['session']
            endpoint = gnl.HOST, session['listen_port']
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.settimeout(2)
                client.sendto(b'delayed', endpoint)
                self.assertEqual(client.recvfrom(2048), (b'delayed', endpoint))
            counts = self._wait_for_lab_stop()['last_summary']['counters']
            self.assertEqual((counts['received'], counts['delivered'], counts['unfinished']), (1, 1, 0))

    def test_udp_echo_group_stop_and_deadline_cancel_pending_reply(self):
        self._publish([export_row(self._start_upstream(b'unused'), country='DE')])
        group = self._save_group(country='DE')
        self.lab.close()
        self.lab = gnl.GroupNetworkLab(self.manager, udp_echo=gnl.UdpEchoLimits(2, 1))
        self.addCleanup(self.lab.close)
        for reason in ('group_stopped', 'time_limit', 'config_changed'):
            session = self.lab.start(group['id'], start_group=True, overrides={'delay_ms': 5000})['session']
            endpoint = gnl.HOST, session['listen_port']
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.sendto(b'pending', endpoint)
                deadline = time.monotonic() + 0.8
                while not self.lab.status()['session']['counters']['request_bytes']:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.01)
                if reason == 'group_stopped':
                    self.manager.action({'action': 'stop', 'id': group['id']})
                elif reason == 'config_changed':
                    self.manager.path.write_text('{corrupt', encoding='utf-8')
                summary = self._wait_for_lab_stop()['last_summary']
                self.assertEqual(summary['stop_reason'], reason)
                counts = summary['counters']
                self.assertEqual((counts['intentional_losses'], counts['delivered'], counts['unfinished']), (0, 0, 1))
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                    udp.bind(endpoint)

    def test_udp_echo_reject_invalid_flags_before_group_start(self):
        with patch.object(gnl, 'open_stopped_group_lab', side_effect=AssertionError('unexpected group')):
            for options in (['--datagrams', '2'], ['--udp-seconds', '5'], ['--udp-echo', '--datagrams', '0'],
                            ['--udp-echo', '--datagrams', '101'], ['--udp-echo', '--udp-seconds', '0'],
                            ['--udp-echo', '--udp-seconds', '121'], ['--udp-echo', '--profile', 'stream-stalls'],
                            ['--udp-echo', '--outage-cycle', '5:2'], ['--udp-echo', '--listen-host', '0.0.0.0'],
                            ['--udp-echo', '--gateway-port', '1111'], ['--udp-echo', '--loss-percent', '101']):
                with self.subTest(options=options), contextlib.redirect_stderr(io.StringIO()), \
                        self.assertRaises(SystemExit) as exc:
                    gnl.main(['run', '--group', 'DE', *options])
                self.assertEqual(exc.exception.code, 2)

    def test_two_synthetic_clients_rotate_and_share_aggregate_bandwidth(self):
        visits_a, visits_b = [], []
        body_a = b'A' * 16384
        body_b = b'B' * 16384
        self._publish([
            export_row(self._start_upstream(body_a, visits=visits_a), country='DE'),
            export_row(self._start_upstream(body_b, visits=visits_b), country='DE'),
        ])
        group = self._save_group(name='DE-Group', country='DE')
        self.manager.action({'action': 'start', 'id': group['id']})

        # Two concurrent clients share 64 KiB/s across two 16 KiB responses (~0.5s total vs ~0.25s solo).
        state = self.lab.action({
            'action': 'start',
            'group_id': group['id'],
            'delay_ms': 10,
            'rate_kib_s': 0,
            'shared_rate_kib_s': 64,
        })
        listen_port = state['session']['listen_port']
        self.assertNotEqual(listen_port, group['port'])

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(self._http_get, listen_port, '/c1')
            f2 = pool.submit(self._http_get, listen_port, '/c2')
            r1, r2 = f1.result(timeout=5), f2.result(timeout=5)
        elapsed = time.monotonic() - started

        bodies = {r1.split(b'\r\n\r\n', 1)[1], r2.split(b'\r\n\r\n', 1)[1]}
        self.assertEqual(bodies, {body_a, body_b})
        self.assertEqual(len(visits_a) + len(visits_b), 2)
        self.assertGreaterEqual(elapsed, 0.40)

        status = self._wait_idle()
        counters = status['session']['counters']
        self.assertEqual(counters['connections_accepted'], 2)
        self.assertEqual(counters['connections_completed'], 2)
        self.assertEqual(counters['connections_active'], 0)
        self.assertGreater(counters['bytes_up'], 0)
        self.assertGreaterEqual(counters['bytes_down'], 32768)
        self.assertEqual(counters['bytes_total'], counters['bytes_up'] + counters['bytes_down'])

    def test_integrated_3g_and_poor_wifi_profiles_jitter_partial_drop_outage_and_recovery(self):
        visits = []
        body = bytes(range(256)) * 280  # 71680 bytes (> 32 KiB and > 64 KiB cutoffs)
        self._publish([export_row(self._start_upstream(body, visits=visits), country='DE')])
        group = self._save_group(name='Mobile-Check', country='DE')
        self.manager.action({'action': 'start', 'id': group['id']})

        # 3g profile: cutoff 32768 on 1st forwarded connection, outage cycle 5:1 (5th conn resets),
        # jitter +0..60 ms, delay 120 ms.
        state = self.lab.start(group['id'], profile='3g', overrides={'rate_kib_s': 2048, 'shared_rate_kib_s': 2048})
        self.assertFalse(state['ip_packet_loss_emulated'])
        self.assertEqual(state['transport_scope'], 'tcp_connection_level')
        listen_port = state['session']['listen_port']

        # Attempt 1: cut mid-stream around 32768 wire bytes (partial response < full body).
        first = self._http_get(listen_port, '/a1')
        self.assertLess(len(first), len(body))
        # Attempts 2, 3, 4: complete full 71680-byte response.
        for idx in (2, 3, 4):
            resp = self._http_get(listen_port, f'/a{idx}')
            self.assertEqual(resp.split(b'\r\n\r\n', 1)[1], body)
        # Attempt 5: outage slot (5:1) resets before contacting group listener.
        before_outage = len(visits)
        with self.assertRaises((OSError, AssertionError)):
            resp5 = self._http_get(listen_port, '/a5')
            if resp5 == b'':
                raise ConnectionResetError('closed')
        self.assertEqual(len(visits), before_outage)
        # Attempt 6: recovers cleanly with full body.
        resp6 = self._http_get(listen_port, '/a6')
        self.assertEqual(resp6.split(b'\r\n\r\n', 1)[1], body)

        counters = self._wait_idle()['session']['counters']
        self.assertEqual(counters['connections_accepted'], 6)
        self.assertEqual(counters['connections_cut_planned'], 1)
        self.assertEqual(counters['connections_reset_planned'], 1)
        self.assertEqual(counters['connections_completed'], 4)
        self.assertGreaterEqual(counters['delay_ms_min'], 120)
        self.assertLessEqual(counters['delay_ms_max'], 180)
        self.assertGreater(counters['delay_ms_max'], counters['delay_ms_min'])

        # Switch to poor-wifi on same running group (outage cycle 4:1, cutoff 65536 on 1st conn).
        switched = self.lab.switch(
            group['id'],
            profile='poor-wifi',
            overrides={'rate_kib_s': 2048, 'shared_rate_kib_s': 2048},
        )
        self.assertEqual(switched['last_summary']['stop_reason'], 'group_switched')
        self.assertEqual(switched['session']['profile'], 'poor-wifi')
        wifi_port = switched['session']['listen_port']
        # Attempt 1 cut, 2 & 3 complete, 4 reset, 5 recovers.
        self.assertLess(len(self._http_get(wifi_port, '/w1')), len(body))
        self.assertEqual(self._http_get(wifi_port, '/w2').split(b'\r\n\r\n', 1)[1], body)
        self.assertEqual(self._http_get(wifi_port, '/w3').split(b'\r\n\r\n', 1)[1], body)
        before_wifi_outage = len(visits)
        with self.assertRaises(OSError):
            if self._http_get(wifi_port, '/w4') == b'':
                raise ConnectionResetError('closed')
        self.assertEqual(len(visits), before_wifi_outage)
        self.assertEqual(self._http_get(wifi_port, '/w5').split(b'\r\n\r\n', 1)[1], body)

    def test_binding_checks_stop_sync_config_drift_and_loop_prevention(self):
        upstream = self._start_upstream(b'secret-payload-body')
        self._publish([export_row(upstream, country='DE')])
        group = self._save_group(name='BoundGroup', country='DE')

        # Stopped group rejected unless start_group=True.
        with self.assertRaises(gnl.GroupNetworkLabError) as err:
            self.lab.start(group['id'], profile='3g')
        self.assertEqual(err.exception.code, 'group_not_running')

        self.manager.action({'action': 'start', 'id': group['id']})
        live_binding = self.manager.route_binding(group['id'])

        with self.assertRaises(gnl.GroupNetworkLabError) as err:
            self.lab.start(group['id'], profile='3g', expected_port=group['port'] + 1)
        self.assertEqual(err.exception.code, 'port_mismatch')

        with self.assertRaises(gnl.GroupNetworkLabError) as err:
            self.lab.start(group['id'], profile='3g', expected_binding='0' * 32)
        self.assertEqual(err.exception.code, 'binding_mismatch')

        with self.assertRaises(gnl.GroupNetworkLabError) as err:
            self.lab.start(group['id'], profile='3g', listen_port=group['port'])
        self.assertEqual(err.exception.code, 'same_port')

        state = self.lab.start(group['id'], profile='3g', expected_port=group['port'],
                               expected_binding=live_binding)
        lab_port = state['session']['listen_port']

        # Loop prevention: lab port is reserved in GroupPorts so an export entry pointing to it is blocked.
        self._publish([export_row(f'http://127.0.0.1:{lab_port}', country='DE')])
        self.assertEqual(self.manager.status()['groups'][0]['available'], 0)
        self._publish([export_row(upstream, country='DE')])

        # Stopping the group listener immediately stops the attached lab and closes its port.
        self.manager.action({'action': 'stop', 'id': group['id']})
        stopped_state = self._wait_for_lab_stop()
        self.assertEqual(stopped_state['last_summary']['stop_reason'], 'group_stopped')
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', lab_port), timeout=0.5)

        # Restarting the group produces a new route_binding; old binding is rejected.
        self.manager.action({'action': 'start', 'id': group['id']})
        new_binding = self.manager.route_binding(group['id'])
        self.assertNotEqual(new_binding, live_binding)
        with self.assertRaises(gnl.GroupNetworkLabError) as err:
            self.lab.start(group['id'], profile='3g', expected_binding=live_binding)
        self.assertEqual(err.exception.code, 'binding_mismatch')

        # External config modification on disk causes fail-closed rejection on next attempt.
        state2 = self.lab.start(group['id'], profile='slow-response',
                                overrides={'delay_ms': 1, 'rate_kib_s': 0})
        lab_port2 = state2['session']['listen_port']
        self.manager.path.write_text('{corrupt', encoding='utf-8')
        with contextlib.suppress(OSError):
            resp = self._http_get(lab_port2, '/after-corrupt')
            self.assertEqual(resp, b'')
        drift_state = self._wait_for_lab_stop()
        self.assertEqual(drift_state['last_summary']['stop_reason'], 'config_changed')
        self.assertGreaterEqual(drift_state['last_summary']['counters']['connections_rejected_binding'], 1)

    def test_switch_groups_privacy_and_resource_release(self):
        visits_de, visits_us = [], []
        self._publish([
            export_row(self._start_upstream(b'from-de', visits=visits_de), country='DE'),
            export_row(self._start_upstream(b'from-us', visits=visits_us), country='US'),
        ])
        g_de = self._save_group(name='DE-Only', country='DE', limit_bytes=8192)
        g_us = self._save_group(name='US-Only', country='US')

        # Start from stopped DE group with start_group=True.
        s1 = self.lab.start(g_de['id'], profile='slow-response', start_group=True,
                            overrides={'delay_ms': 5, 'rate_kib_s': 0})
        port1 = s1['session']['listen_port']
        self.assertTrue(s1['session']['owns_group_listener'])
        self.assertTrue(self._http_get(port1, '/de').endswith(b'from-de'))

        # Invalid switch keeps current lab alive.
        with self.assertRaises(gnl.GroupNetworkLabError):
            self.lab.switch('0' * 16, profile='3g')
        self.assertTrue(self.lab.status()['running'])

        # Switch to stopped US group; old lab port & DE group listener close, US starts.
        s2 = self.lab.switch(g_us['id'], profile='slow-response', start_group=True,
                             overrides={'delay_ms': 5, 'rate_kib_s': 0})
        port2 = s2['session']['listen_port']
        self.assertNotEqual(port1, port2)
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port1), timeout=0.5)
        self.assertTrue(self._http_get(port2, '/us').endswith(b'from-us'))
        self.assertEqual(len(visits_de), 1)
        self.assertEqual(len(visits_us), 1)
        self.assertEqual(s2['last_summary']['group_id'], g_de['id'])
        self.assertEqual(s2['last_summary']['stop_reason'], 'group_switched')

        # DE group listener was stopped and its metered budget checkpointed cleanly.
        de_status = next(item for item in self.manager.status()['groups'] if item['id'] == g_de['id'])
        self.assertFalse(de_status['running'])
        self.assertGreater(de_status['budget']['used_bytes'], 0)

        # Privacy: no proxy URLs, paths, or private payloads appear in status/form/summary.
        serialized = json.dumps(s2)
        self.assertNotIn('from-de', serialized)
        self.assertNotIn('from-us', serialized)
        self.assertNotIn(str(self.home), serialized)
        self.assertEqual(s2['form']['actions'], ['status', 'start', 'switch', 'stop'])

        stopped = self.lab.stop()
        self.assertFalse(stopped['running'])
        self.assertEqual(stopped['last_summary']['stop_reason'], 'manual')
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port2), timeout=0.5)
        us_status = next(item for item in self.manager.status()['groups'] if item['id'] == g_us['id'])
        self.assertFalse(us_status['running'])

    def test_cli_group_mode_stopped_folder_lock_and_validation(self):
        upstream = self._start_upstream(b'cli-ok')
        self._publish([export_row(upstream, country='DE')])
        group = self._save_group(name='CliGroup', country='DE', limit_bytes=16384)
        self.manager.close()

        # Held gui-instance.lock fails closed without opening any socket.
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            proc = subprocess.run(
                [sys.executable, '-B', '-m', 'proxy_workbench.network.lab',
                 '--group', 'CliGroup', '--data', str(self.home), '--profile', '3g', '--json'],
                cwd=Path(__file__).resolve().parents[2],
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn(b'gui_busy', proc.stderr)

        # Incompatible CLI options fail with exit code 2 before binding.
        for argv in (
            ['--group', 'CliGroup', '--gateway-port', '8899'],
            ['--group', 'CliGroup', '--udp'],
            ['--recovery-check', '--group', 'CliGroup'],
            ['--gateway-port', '8899', '--data', str(self.home)],
            ['--gateway-port', '8899', '--group-port', str(group['port'])],
            ['--gateway-port', '8899', '--json'],
            ['--group', 'CliGroup', '--data', str(self.home), '--group-port', str(group['port'] + 1)],
            ['--group', 'CliGroup', '--data', str(self.home), '--listen-port', str(group['port'])],
        ):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as stopped:
                lab.main(argv)
            self.assertEqual(stopped.exception.code, 2)

        # Real CLI run against stopped data folder via network_lab --group.
        child = subprocess.Popen(
            [sys.executable, '-B', '-u', '-m', 'proxy_workbench.network.lab',
             '--group', 'CliGroup', '--data', str(self.home),
             '--group-port', str(group['port']),
             '--profile', 'slow-response', '--delay-ms', '5', '--rate-kib-s', '0', '--json'],
            cwd=Path(__file__).resolve().parents[2],
            creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            started_line = child.stdout.readline().decode('utf-8')
            if not started_line:
                self.fail('no started event: ' + child.communicate(timeout=10)[1].decode('utf-8', 'replace'))
            started = json.loads(started_line)
            self.assertEqual(started['event'], 'started')
            self.assertFalse(started['ip_packet_loss_emulated'])
            listen_port = started['session']['listen_port']
            self.assertTrue(self._http_get(listen_port, '/cli').endswith(b'cli-ok'))
            child.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == 'win32' else signal.SIGINT)
            out, err = child.communicate(timeout=10)
            self.assertEqual((child.returncode, err), (0, b''))
            stopped = json.loads(out.decode('utf-8').strip())
            self.assertEqual(stopped['event'], 'stopped')
            self.assertEqual(stopped['summary']['counters']['connections_completed'], 1)
            self.assertNotIn(str(self.home), started_line + out.decode('utf-8'))
            self.assertNotIn(upstream, started_line + out.decode('utf-8'))
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)

        # Both ports and gui-instance.lock are released after exit.
        for port in (listen_port, group['port']):
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', port), timeout=0.5)
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            reopened = group_ports.GroupPorts(self.home)
            try:
                st = reopened.status()['groups'][0]
                self.assertFalse(st['running'])
                self.assertGreater(st['budget']['used_bytes'], 0)
            finally:
                reopened.close()

        # Also check group_network_lab CLI subcommands (`groups` and `profiles`).
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = gnl.main(['groups', '--data', str(self.home), '--json'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())['groups'][0]['id'], group['id'])

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            code2 = gnl.main(['profiles', '--json'])
        self.assertEqual(code2, 0)
        schema = json.loads(buf2.getvalue())
        self.assertEqual([p['id'] for p in schema['profiles'][:2]], ['3g', 'poor-wifi'])
        self.assertFalse(schema['ip_packet_loss_emulated'])

    def test_a_failed_switch_stops_the_group_that_the_lab_started(self):
        self._publish([export_row(self._start_upstream(b'unused'), country='DE')])
        group = self._save_group(country='DE')
        self.lab.start(group['id'], profile='3g', start_group=True)
        with socket.create_server((gnl.HOST, 0)) as busy, self.assertRaises(gnl.GroupNetworkLabError) as caught:
            self.lab.switch(group['id'], profile='poor-wifi', listen_port=busy.getsockname()[1])
        self.assertEqual(caught.exception.code, 'port_unavailable')
        self.assertIsNone(self.manager.get_listener_binding(group['id']))


if __name__ == '__main__':
    unittest.main()
