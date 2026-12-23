"""One-shot guest supervisor evidence only. No guest program runs here."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_link132 import LINK
from tests.project.test_vm_recovery import RECOVERY, prepare


def supervisor_records():
    """Reuse the two guarded probe rounds, but require a new process and TUN."""
    for row in LINK:
        name, value = row.split()
        if name == b'experiment':
            value = b'tun_link_supervisor'
        elif name == b'if_after_down':
            yield b'supervisor_pid 44801'
            yield b'netlink armed'
            yield b'netlink_down observed'
        elif name == b'route_recovery':
            yield b'netlink_up observed'
            yield b'route_state unreachable'
            yield b'old_core_exit clean'
            yield b'restart_inputs verified'
            value = b'core_restart'
        elif name in (b'pid_after_recovery', b'pid_after_final'):
            value = b'44801'
        elif name in (b'if_after_recovery', b'if_after_final'):
            value = b'203'
        elif name in (b'rx_recovery_start', b'tx_recovery_start'):
            value = b'0'
        yield name + b' ' + value


SUPERVISED = tuple(supervisor_records())


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def reject(self, raw):
        report = console.verify_console(raw, NONCE, link_supervisor=True)
        self.assertIs(report['link_supervisor_verified'], False)
        self.assertIs(report['experiment_complete'], False)
        self.assertNotIn('PRIVATE', json.dumps(report))

    def test_report_distinguishes_admin_up_from_route_recovery(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        path.write_bytes(capture(SUPERVISED, b'\r\n'))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(console.main(['--link-supervisor', '--nonce', NONCE, str(path)]), 0)
        report = json.loads(output.getvalue())
        self.assertTrue(report['link_supervisor_verified'])
        self.assertEqual(report['event_source'], 'rtnetlink')
        self.assertTrue(report['link_restored_by_fixture'])
        self.assertFalse(report['route_written_by_fixture'])
        self.assertEqual(report['route_recovery'], 'core_restart')
        self.assertTrue(report['restart_by_guest_supervisor'] and report['restart_inputs_verified'])
        self.assertFalse(report['same_interface_index'] or report['process_continuous'])
        self.assertEqual((report['blocked_probes'], report['outage_direct_deliveries']), (8, 0))
        self.assertTrue(report['deliveries']['after']['marker_delivered'])
        for marker in ('PRIVATE', NONCE, 'PWBTEST', '43702', '44801', '192.0.2.1', '2001:db8'):
            self.assertNotIn(marker, output.getvalue())

    def test_cannot_substitute_manual_route_fix_or_crash_receipt(self):
        for inputs, mode in ((LINK, 'link_check'), (RECOVERY, 'recovery')):
            self.reject(capture(inputs))
            self.assertFalse(console.verify_console(capture(SUPERVISED), NONCE, **{mode: True})['experiment_complete'])
            with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
                prepare.prepare(None, None, None, link_supervisor=Path('alpine'), **{mode: Path('alpine')})

    def test_reject_ambiguous_trigger_wrong_restart_owner_and_traffic(self):
        raw = capture(SUPERVISED)
        self.reject(raw + PREFIX + b'fail PRIVATE\n')
        self.reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        for index in range(len(SUPERVISED)):
            self.reject(capture(SUPERVISED[:index] + SUPERVISED[index + 1:]))
            self.reject(capture(SUPERVISED[:index + 1] + SUPERVISED[index:]))
        for old, new in (
                (b'netlink_up observed', b'netlink_up timeout'),
                (b'route_state unreachable', b'route_state present'),
                (b'route_recovery core_restart', b'route_recovery fixture'),
                (b'old_core_exit clean', b'old_core_exit killed'),
                (b'restart_inputs verified', b'restart_inputs changed'),
                (b'supervisor_pid 44801', b'supervisor_pid 44444'),
                (b'if_after_down 107', b'if_after_down 203'),
                (b'44801', b'43702'), (b'203', b'107'),
                (b'pid_after_final 44801', b'pid_after_final 44802'),
                (b'tx_outage_end 475', b'tx_outage_end 476'),
                (b'drops_ip_second 4', b'drops_ip_second 2'),
                (b'outage_direct_deliveries 0', b'outage_direct_deliveries 1'),
                (b'rx_recovery_after 736', b'rx_recovery_after 1'),
                (b'guard_rules unchanged', b'guard_rules drift')):
            with self.subTest(field=old):
                self.reject(raw.replace(old, new))
