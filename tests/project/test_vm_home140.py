"""Offline transcript tests for the separate guest client network namespace."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_recovery import RECOVERY, prepare


HOME = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_home', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'namespace separate', b'transport veth', b'forwarding_guard armed', b'client_route target_only',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_a 322', b'tx_a 423', b'forward_in_a 6', b'forward_out_a 4',
    b'marker_a matched', b'core_exit killed', b'tun_removed_during 1', b'fallback listening',
    b'drops_home_start 0', b'drops_home_first 1', b'drops_home_second 3', b'client_direct_deliveries 0',
    b'gateway_local_control received', b'fallback_cleanup clear',
    b'if_after_recovery 109', b'pid_after_recovery 44908', b'controller_recovery verified',
    b'rx_recovery_start 48', b'tx_recovery_start 48', b'rx_recovery_after 322', b'tx_recovery_after 423',
    b'forward_in_recovery_after 12', b'forward_out_recovery_after 8', b'marker_recovery_after matched',
    b'forwarding_guard_after intact', b'client_removed 1', b'forwarding_guard_removed 1',
    b'core_exit clean', b'tun_removed 1', b'procs_after clean', b'listeners_after none',
    b'routes_restored 1', b'dns_restored 1', b'fds_after 4', b'direct_after unreachable',
    b'cleanup 1', b'done 1',
)


class HomeTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def reject(self, data):
        report = console.verify_console(data, NONCE, home_check=True)
        self.assertFalse(report['home_check_verified'])
        self.assertFalse(report['experiment_complete'])
        self.assertNotIn('deliveries', report)

    def test_isolated_mode(self):
        self.reject(capture(RECOVERY))
        self.assertFalse(console.verify_console(capture(HOME), NONCE, recovery=True)['experiment_complete'])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, service_interactive=True, home_check=Path('alpine'))

    def test_two_probes_and_gateway_local_control_have_distinct_meanings(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(HOME, b'\r\n')
        for status, data in ((0, raw), (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--home-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['home_check_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '43702', '44908', '127.0.0.1', 'PWBTEST', '192.0.2.1'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertTrue(report['second_client_namespace'])
                self.assertEqual(report['transport'], 'veth')
                self.assertTrue(report['gateway_local_control'])
                self.assertEqual(report['client_direct_deliveries'], 0)
                self.assertEqual((report['blocked_probes'], report['dropped_packets']), (2, 3))
                self.assertTrue(report['restart_by_fixture'] and report['cleanup_confirmed'])
                for phase in ('before', 'after'):
                    self.assertTrue(report['deliveries'][phase]['marker_delivered'])

    def test_no_missing_or_ambiguous_evidence(self):
        raw = capture(HOME)
        self.reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        for i in range(len(HOME)):
            self.reject(capture(HOME[:i] + HOME[i + 1:]))
            self.reject(capture(HOME[:i + 1] + HOME[i:]))
            if i:
                swapped = list(HOME)
                swapped[i - 1], swapped[i] = swapped[i], swapped[i - 1]
                self.reject(capture(swapped))

    def test_reject_stale_forwarding_missing_recovery_and_direct_leaks(self):
        raw = capture(HOME)
        for old, new in ((b'namespace separate', b'namespace shared'),
                         (b'client_route target_only', b'client_route default'),
                         (b'forward_in_a 6', b'forward_in_a 0'),
                         (b'drops_home_first 1', b'drops_home_first 0'),
                         (b'drops_home_second 3', b'drops_home_second 1'),
                         (b'client_direct_deliveries 0', b'client_direct_deliveries 1'),
                         (b'gateway_local_control received', b'gateway_local_control timeout'),
                         (b'forward_in_recovery_after 12', b'forward_in_recovery_after 6'),
                         (b'forward_out_recovery_after 8', b'forward_out_recovery_after 4'),
                         (b'pid_after_recovery 44908', b'pid_after_recovery 43702'),
                         (b'if_after_recovery 109', b'if_after_recovery 107'),
                         (b'rx_recovery_after 322', b'rx_recovery_after 49'),
                         (b'forwarding_guard_removed 1', b'forwarding_guard_removed 0'),
                         (b'client_removed 1', b'client_removed 0'),
                         (b'fds_after 4', b'fds_after 5')):
            with self.subTest(field=old):
                self.reject(raw.replace(old, new))
