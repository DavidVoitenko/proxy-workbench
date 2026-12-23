"""Private UDP self-check. No running gateway, user traffic or external services."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.network import lab
from tests.support.offline_guard import offline_network


class UdpLabTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def cli(self, *args):
        process = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'network-lab', '--self-check', '--udp', *args],
            cwd=Path(__file__).resolve().parents[2], timeout=15, capture_output=True)
        self.assertEqual((process.returncode, process.stderr), (0, b''))
        self.assertNotIn(b'127.0.0.1', process.stdout)
        return json.loads(process.stdout)

    def test_cli_reuses_profile_with_exact_loss_positions_and_delivery_times(self):
        report = self.cli('--profile', 'periodic-outage')
        self.assertEqual(report['verdict'], 'pass')
        self.assertEqual((report['transport'], report['datagrams']), ('udp', 10))
        self.assertEqual((report['delivered'], report['planned_losses'], report['intentional_losses'],
                          report['unexpected_failures']), (6, 4, 4, 0))
        settings = lab.Settings(1, **lab.SCENARIOS['periodic-outage'])
        samples = []
        for number, row in enumerate(report['attempts'], 1):
            self.assertEqual(row['sequence'], number)
            self.assertEqual(row['observed'], row['planned'])
            self.assertEqual(row['delay_ms'], settings.latency_ms(number - 1))
            if number in (4, 5, 9, 10):
                self.assertEqual(row['observed'], 'dropped')
                self.assertIsNone(row['rtt_ms'])
            else:
                self.assertEqual(row['observed'], 'delivered')
                self.assertGreaterEqual(row['rtt_ms'], 1.6 * row['delay_ms'])
                samples.append(row['rtt_ms'])
        self.assertEqual(report['rtt_ms'], dict(samples=6, min=min(samples), max=max(samples),
                                                 mean=round(sum(samples) / len(samples), 3)))

    def test_custom_cycle_incomplete_tail_and_independent_overrides(self):
        args = ('--profile', 'poor-wifi', '--outage-cycle', '3:1', '--delay-ms', '2',
                '--jitter-ms', '5', '--datagrams', '7')
        one, two = self.cli(*args), self.cli(*args)
        for key in ('delay_ms', 'observed'):
            self.assertEqual([row[key] for row in one['attempts']], [row[key] for row in two['attempts']])
        self.assertEqual([r['sequence'] for r in one['attempts'] if r['observed'] == 'dropped'], [3, 6])
        self.assertEqual(one['delivered'], 5)
        clean = self.cli('--profile', 'periodic-outage', '--outage-cycle', '0:0', '--datagrams', '1')
        self.assertEqual((clean['delivered'], clean['intentional_losses']), (1, 0))

    def test_two_connected_loopback_sockets_equal_size_and_no_marker_disclosure(self):
        peers = []
        original = lab._udp_probe

        def observe(client, peer, *args):
            self.assertEqual(client.getpeername(), peer.getsockname())
            self.assertEqual(peer.getpeername(), client.getsockname())
            for sock in (client, peer):
                self.assertEqual((sock.family, sock.type, sock.getsockname()[0]),
                                 (socket.AF_INET, socket.SOCK_DGRAM, '127.0.0.1'))
            peers.extend((client, peer))
            return original(client, peer, *args)

        with patch.object(lab, '_udp_probe', observe), patch.object(lab.secrets, 'token_bytes', return_value=b'X'*16):
            output = json.dumps(lab._udp_check(lab.Settings(1, delay_ms=1), 2))
        self.assertTrue(peers and all(sock.fileno() == -1 for sock in peers))
        self.assertNotIn('X'*16, output)
        self.assertNotIn('127.0.0.1', output)

        marker = bytes(20)
        client, peer = Mock(), Mock()
        peer.recv.return_value = b'Q' + marker
        client.recv.return_value = b'R' + marker
        result, _ = lab._udp_probe(client, peer, marker, False, 0, time.monotonic()+1)
        self.assertEqual(result, 'delivered')
        client.send.assert_called_once_with(b'Q' + marker)
        peer.send.assert_called_once_with(b'R' + marker)

    def test_foreign_replayed_or_oversized_markers_get_no_reply(self):
        marker = b'X'*16 + b'\0\0\0\2'
        for incoming in (b'Y'*16 + marker[-4:], marker[:-1] + b'\1', marker + b'x', b''):
            client, peer = Mock(), Mock()
            peer.recv.return_value = b'Q' + incoming
            outcome, _ = lab._udp_probe(client, peer, marker, False, 0, time.monotonic()+1)
            self.assertEqual(outcome, 'invalid_request')
            peer.send.assert_not_called()
        for drop, expected in ((True, 'unexpected_reply'), (False, 'invalid_reply')):
            client, peer = Mock(), Mock()
            peer.recv.return_value = b'Q' + marker
            client.recv.return_value = b'R' + marker[:-1] + b'\1'
            result, _ = lab._udp_probe(client, peer, marker, drop, 0, time.monotonic()+1)
            self.assertEqual(result, expected)
            if drop:
                peer.send.assert_not_called()

    def test_expected_loss_cannot_hide_a_timeout_or_unexpected_reply(self):
        for fault in (TimeoutError(), ('unexpected_reply', None)):
            output = io.StringIO()
            with patch.object(lab, '_udp_probe', side_effect=[('delivered', 1.0), fault]), redirect_stdout(output):
                code = __main__.main(['network-lab', '--self-check', '--udp', '--datagrams', '2',
                                      '--outage-cycle', '2:1'])
            result = json.loads(output.getvalue())
            self.assertEqual((code, result['verdict']), (1, 'fail'))
            self.assertEqual((result['planned_losses'], result['intentional_losses'],
                              result['unexpected_failures']), (1, 0, 1))

    def test_timeout_and_socket_failure_produce_a_bounded_anonymous_report(self):
        settings = lab.Settings(1, delay_ms=10000, outage_cycle=(2, 1))
        with patch.object(lab, 'SELF_CHECK_SECONDS', 0.01):
            expired = lab._udp_check(settings, 4)
        with patch.object(socket, 'socket', side_effect=OSError('private-marker')) as factory:
            unavailable = lab._udp_check(settings, 4)
            self.assertEqual(factory.call_count, 1)
        for report, reason in ((expired, 'budget_exhausted'), (unavailable, 'socket_error')):
            self.assertEqual(report['verdict'], 'fail')
            self.assertEqual(report['unexpected_failures'], 4)
            self.assertEqual(report['intentional_losses'], 0)
            self.assertEqual(report['rtt_ms']['samples'], 0)
            self.assertEqual({row['observed'] for row in report['attempts']}, {reason})
            self.assertNotIn('private-marker', json.dumps(report))

    def test_reject_destinations_unbounded_counts_and_tcp_only_options_before_binding(self):
        base = ['network-lab', '--self-check', '--udp', '--profile', 'periodic-outage']
        invalid = [base + ['--datagrams', value] for value in ('0', '101', '-1', '1.5')]
        invalid += [base + [flag, '0'] for flag in ('--listen-port', '--gateway-port', '--disconnect-connections',
                                                     '--disconnect-after-bytes', '--fail-first-connections')]
        invalid += [['network-lab', '--gateway-port', '8899', '--udp', '--profile', '3g'],
                    ['network-lab', '--self-check', '--datagrams', '2', '--profile', '3g'],
                    ['network-lab', '--self-check', '--udp', '--profile', 'recover-after-failures'],
                    ['network-lab', '--self-check', '--udp', '--profile', 'mid-stream-drop'],
                    base + ['--listen-host', '127.0.0.1'], base + ['--outage-cycle', '2:2']]
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected bind')):
            for argv in invalid:
                with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    __main__.main(argv)
                self.assertEqual(exc.exception.code, 2)
