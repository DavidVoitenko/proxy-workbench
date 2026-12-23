"""One integrated profile, two isolated loopback fixtures."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import group_network_lab as groups
from proxy_workbench.network import lab
from tests.support.offline_guard import offline_network


class CompareCheckTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_group_profile_exercises_both_transports_from_package_cli(self):
        child = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'network-lab', '--compare-check',
             '--profile', 'poor-wifi'], capture_output=True, timeout=35)
        self.assertEqual((child.returncode, child.stderr), (0, b''), child.stdout)
        self.assertNotIn(b'127.0.0.1', child.stdout)
        report = json.loads(child.stdout)
        self.assertEqual(report['verdict'], 'pass')
        self.assertEqual(report['settings'], groups._settings_dict(groups.build_settings(1, profile='poor-wifi')))
        tcp, udp = report['tcp'], report['udp']
        self.assertEqual([row['observed'] for row in tcp['attempts']],
                         ['cut', 'complete', 'complete', 'failed', 'complete'])
        self.assertEqual(tcp['counters']['bytes_up'], 4 * 65536)
        self.assertEqual(tcp['echo_bytes'], sum(row['echo_bytes'] for row in tcp['attempts']))
        self.assertGreaterEqual(tcp['echo_bytes'], 3 * 65536)
        self.assertLess(tcp['echo_bytes'], 4 * 65536)
        pauses = tcp['counters']['tcp_recovery_pauses']
        self.assertGreater(pauses, 0)
        self.assertEqual(tcp['counters']['tcp_recovery_ms'], 200 * pauses)
        self.assertEqual(udp['settings'], dict(delay_ms=60, jitter_ms=80, rate_kib_s=512, loss_percent=5))
        self.assertEqual(set(udp['unsupported']), {'outage_cycle', 'disconnect_after_bytes', 'disconnect_connections'})
        self.assertEqual((udp['datagrams'], udp['intentional_losses'], udp['delivered']), (20, 1, 19))
        self.assertEqual((udp['request_bytes'], udp['reply_bytes']), (420, 399))
        self.assertEqual(udp['attempts'][-1]['observed'], 'dropped')

    def check(self, *args, expected=1):
        with redirect_stdout(io.StringIO()) as out:
            code = __main__.main(['network-lab', '--compare-check', *args])
        self.assertEqual(code, expected, out.getvalue())
        self.assertNotIn('private-marker', out.getvalue())
        return json.loads(out.getvalue())

    def test_tcp_unavailable_preserves_real_udp_and_overrides(self):
        with patch.object(lab.asyncio, 'start_server', side_effect=OSError('private-marker')):
            report = self.check('--profile', '3g', '--delay-ms', '0', '--jitter-ms', '0',
                                '--shared-rate-kib-s', '64', '--disconnect-after-bytes', '0')
        self.assertEqual(report['verdict'], 'partial')
        self.assertEqual(report['tcp']['reason'], 'socket_error')
        self.assertEqual(report['tcp']['attempts'], [])
        self.assertEqual(report['settings']['disconnect_connections'], 0)
        udp = report['udp']
        self.assertEqual(udp['settings']['rate_kib_s'], 64)
        self.assertEqual((udp['datagrams'], udp['delivered'], udp['intentional_losses']), (50, 49, 1))

    def test_udp_socket_error_preserves_real_tcp_without_fabricated_bytes(self):
        with patch.object(lab, '_udp_probe', side_effect=OSError('private-marker')):
            report = self.check('--delay-ms', '1', '--disconnect-after-bytes', '44', '--datagrams', '2')
        self.assertEqual(report['verdict'], 'partial')
        self.assertEqual(report['tcp']['counters']['bytes_up'], 44)
        udp = report['udp']
        self.assertEqual((udp['unexpected_failures'], udp['request_bytes'], udp['reply_bytes']), (2, 0, 0))
        self.assertEqual(udp['attempts'][0]['observed'], 'socket_error')

    def test_tcp_only_and_unreached_cutoff_are_explicit(self):
        report = self.check('--disconnect-after-bytes', '65537')
        self.assertEqual(report['verdict'], 'partial')
        self.assertEqual(report['tcp']['untested'], ['disconnect_after_bytes'])
        self.assertEqual(report['udp']['verdict'], 'unavailable')
        self.assertNotIn('delivered', report['udp'])

    def test_no_attempt_is_not_a_confirmed_reset(self):
        with patch.object(lab, '_attempt', return_value=b''):
            report = self.check('--fail-first-connections', '1', '--delay-ms', '1', '--datagrams', '1')
        self.assertEqual(report['verdict'], 'partial')
        self.assertEqual(report['tcp']['attempts'][0]['observed'], 'unavailable')
        self.assertEqual(report['tcp']['counters']['connections_accepted'], 0)

    def test_exhausted_budgets_are_not_completed_attempts(self):
        with patch.object(lab, 'SELF_CHECK_SECONDS', .02):
            report = self.check('--delay-ms', '200', '--datagrams', '2')
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['tcp']['reason'], 'budget_exhausted')
        self.assertEqual(report['tcp']['attempts'], [])
        self.assertEqual(report['udp']['unexpected_failures'], 2)
        self.assertEqual(report['udp']['intentional_losses'], 0)

    def test_invalid_combinations_rejected_before_binding(self):
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')):
            for extra in (['--group', 'DE'], ['--data', '.'], ['--group-port', '1111'],
                          ['--gateway-port', '1111'], ['--listen-port', '0'], ['--self-check'],
                          ['--udp'], ['--recovery-check'], ['--loss-percent', '101'],
                          ['--datagrams', '0'], ['--datagrams', '101']):
                with self.subTest(extra=extra), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    lab.main(['--compare-check', '--profile', '3g', *extra])
                self.assertEqual(exc.exception.code, 2)
