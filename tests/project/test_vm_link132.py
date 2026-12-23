"""Synthetic link-down receipts. No VM, network changes or guest programs here."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_per_exit import _exit_lines
from tests.project.test_vm_recovery import RECOVERY, prepare


LINK = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_link_down',
    b'local_ip_before received', b'local_udp_ip_before received',
    b'local_ip6_before received', b'local_udp_ip6_before received', b'guard armed',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_a 414', b'tx_a 475', b'provider_before 1',
    *_exit_lines('a', 200, 39, 55, 58, 1, 58), b'guard_before intact',
    b'if_after_down 107', b'pid_after_down 43702', b'controller_down verified',
    b'interface_down 1', b'outage_listeners controller_and_fixtures',
    b'rx_outage_start 414', b'tx_outage_start 475',
    b'fallback_ip loopback', b'fallback_ip6 loopback',
    b'drops_ip_start 0', b'drops_ip6_start 0', b'drops_udp_ip_start 0', b'drops_udp_ip6_start 0',
    b'drops_ip_first 2', b'drops_ip6_first 1', b'drops_udp_ip_first 1', b'drops_udp_ip6_first 1',
    b'link_first down',
    b'drops_ip_second 4', b'drops_ip6_second 2', b'drops_udp_ip_second 2', b'drops_udp_ip6_second 2',
    b'link_second down', b'outage_direct_deliveries 0', b'rx_outage_end 414', b'tx_outage_end 475',
    b'controller_outage verified', b'route_recovery fixture', b'interface_up 1',
    b'if_after_recovery 107', b'pid_after_recovery 43702', b'controller_recovery verified',
    b'guard_after_recovery armed', b'rx_recovery_start 462', b'tx_recovery_start 523',
    b'rx_recovery_after 736', b'tx_recovery_after 898', b'provider_after_recovery 1',
    *_exit_lines('r', 200, 39, 55, 58, 1, 58), b'guard_during_delivery intact',
    b'if_after_final 107', b'pid_after_final 43702', b'controller_final verified',
    b'guard_rules unchanged', b'guard_removed 1', b'recovered_core_exit clean',
    b'local_ip_after received', b'local_udp_ip_after received',
    b'local_ip6_after received', b'local_udp_ip6_after received', b'cleanup_listeners none',
    b'cleanup 1', b'done 1',
)


class LinkCheckTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def reject(self, raw):
        report = console.verify_console(raw, NONCE, link_check=True)
        self.assertIs(report['link_check_verified'], False)
        self.assertIs(report['experiment_complete'], False)
        self.assertNotIn('PRIVATE', json.dumps(report))

    def test_explicit_repair_and_existing_route_have_distinct_receipts(self):
        for route in ('fixture', 'present'):
            raw = capture(LINK, b'\r\n').replace(b'route_recovery fixture', b'route_recovery ' + route.encode())
            report = console.verify_console(raw, NONCE, link_check=True)
            self.assertTrue(report['link_check_verified'] and report['link_restored_by_fixture'])
            self.assertEqual(report['route_recovery'], route)
            self.assertEqual(report['blocked_probes'], 8)
            self.assertEqual(report['outage_direct_deliveries'], 0)
            self.assertEqual(report['outage_tun_bytes'], 0)
            self.assertEqual(report['drop_packets'], dict(drops_ip=4, drops_ip6=2, drops_udp_ip=2, drops_udp_ip6=2))
            self.assertEqual(report['deliveries']['after'], dict(tun_rx_bytes=274, tun_tx_bytes=375,
                                                               marker_delivered=True))

    def test_reject_ambiguous_routes_counters_identity_and_delivery(self):
        raw = capture(LINK)
        for old, new in (
                (b'link_first down', b'link_first up'), (b'link_second down', b'link_second unknown'),
                (b'route_recovery fixture', b'route_recovery automatic'),
                (b'if_after_down 107', b'if_after_down 108'), (b'pid_after_final 43702', b'pid_after_final 3'),
                (b'fallback_ip6 loopback', b'fallback_ip6 unreachable'),
                (b'drops_ip_second 4', b'drops_ip_second 2'), (b'drops_udp_ip6_second 2', b'drops_udp_ip6_second 3'),
                (b'outage_direct_deliveries 0', b'outage_direct_deliveries 1'),
                (b'tx_outage_end 475', b'tx_outage_end 476'), (b'rx_outage_end 414', b'rx_outage_end 415'),
                (b'rx_recovery_start 462', b'rx_recovery_start 0'), (b'tx_recovery_after 898', b'tx_recovery_after 524'),
                (b'guard_rules unchanged', b'guard_rules replaced'), (b'cleanup_listeners none', b'cleanup_listeners live')):
            with self.subTest(field=old):
                self.reject(raw.replace(old, new))
        for index in range(len(LINK)):
            self.reject(capture(LINK[:index] + LINK[index + 1:]))
            self.reject(capture(LINK[:index + 1] + LINK[index:]))

    def test_crash_and_link_modes_cannot_substitute_for_each_other(self):
        self.reject(capture(RECOVERY))
        self.assertFalse(console.verify_console(capture(LINK), NONCE, recovery=True)['experiment_complete'])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, link_check=Path('alpine'), recovery=Path('alpine'))
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, link_check=Path('alpine'), socks_check=True)

    def test_cli_rejects_late_failure_wrong_run_and_missing_cleanup(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(LINK)
        for expected, data in ((0, raw), (2, raw + PREFIX + b'fail PRIVATE\n'),
                               (2, raw.replace(NONCE.encode(), b'0' * 32, 1)), (2, capture(LINK[:-2]))):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--link-check', '--nonce', NONCE, str(path)]), expected)
            self.assertIs(json.loads(output.getvalue())['link_check_verified'], expected == 0)
            for marker in ('PRIVATE', NONCE, 'PWBTEST', '43702', '192.0.2.1', '2001:db8'):
                self.assertNotIn(marker, output.getvalue())
