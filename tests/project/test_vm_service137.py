"""Owner loss and clean re-admission. Synthetic evidence only, no guest execution."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_service136 import SERVICE, prepare


def disconnect_records():
    for line in SERVICE:
        if line == b'experiment tun_service':
            line = b'experiment tun_service_disconnect'
        if line.startswith(b'pid_start '):
            yield from (
                b'if_after_original 102', b'pid_after_original 41001', b'controller_original verified',
                b'original_start active', b'original_status active', b'rx_original_start 48', b'tx_original_start 48',
                b'rx_original_end 322', b'tx_original_end 423', b'original_marker matched',
                b'worker_channel eof', b'automatic_stop clean', b'original_client 41000',
                b'owner_exit sigkill', b'owner_socket hangup', b'stop_request absent',
                b'loss_tun_removed 1', b'loss_procs clean', b'loss_listeners none',
                b'loss_routes restored', b'loss_dns restored', b'loss_fds 4', b'loss_direct unreachable',
                b'restart_inputs verified',
            )
        if line.startswith(b'client_uid '):
            yield b'replacement_client 43701'
        yield line


DISCONNECT = tuple(disconnect_records())


class OwnerDisconnectTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def reject(self, raw):
        report = console.verify_console(raw, NONCE, service_disconnect=True)
        self.assertIs(report['service_disconnect_verified'], False)
        self.assertIs(report['experiment_complete'], False)
        self.assertNotIn('restart', report)

    def test_disconnect_and_normal_service_are_separate_experiments(self):
        self.reject(capture(SERVICE))
        raw = capture(DISCONNECT)
        self.assertFalse(console.verify_console(raw, NONCE, service_check=True)['experiment_complete'])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, service_check=True, service_disconnect=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, service_disconnect=1)

    def test_clean_stop_without_request_then_fresh_session(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(DISCONNECT, b'\r\n')
        for status, data in ((0, raw), (2, raw + PREFIX + b'fail PRIVATE\n'),
                             (2, raw.replace(b'owner_exit sigkill', b'owner_exit clean'))):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--service-disconnect', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['service_disconnect_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '41000', '43701', '43702', '127.0.0.1', 'PWBTEST', '/run/pwb'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                loss, restarted = report['interrupted'], report['restart']
                self.assertEqual(loss['commands'], ['start', 'status'])
                self.assertFalse(loss['stop_requested'])
                self.assertTrue(loss['automatic_stop'] and loss['owner_socket_hangup'] and loss['worker_eof'])
                self.assertEqual(loss['client_exit'], 'SIGKILL')
                self.assertEqual((loss['guest_tun_rx_bytes'], loss['guest_tun_tx_bytes']), (274, 375))
                self.assertTrue(report['fresh_client'] and report['restart_by_fixture'])
                self.assertTrue(report['core_recreated'] and report['tun_recreated'])
                self.assertEqual(restarted, console.verify_console(capture(SERVICE), NONCE, service_check=True))

    def test_no_missing_reordered_or_mixed_sessions(self):
        self.reject(capture(DISCONNECT).replace(NONCE.encode(), b'0' * 32, 1))
        for i in range(len(DISCONNECT)):
            self.reject(capture(DISCONNECT[:i] + DISCONNECT[i + 1:]))
            self.reject(capture(DISCONNECT[:i + 1] + DISCONNECT[i:]))
            if i:
                swapped = list(DISCONNECT)
                swapped[i - 1], swapped[i] = swapped[i], swapped[i - 1]
                self.reject(capture(swapped))

    def test_reject_ambiguous_eof_incomplete_restore_or_reused_identity(self):
        raw = capture(DISCONNECT)
        for old, new in ((b'worker_channel eof', b'worker_channel timeout'),
                         (b'owner_socket hangup', b'owner_socket error'),
                         (b'stop_request absent', b'stop_request present'),
                         (b'automatic_stop clean', b'automatic_stop forced'),
                         (b'loss_direct unreachable', b'loss_direct reachable'),
                         (b'loss_dns restored', b'loss_dns changed'),
                         (b'loss_fds 4', b'loss_fds 5'), (b'fds_after 4', b'fds_after 5'),
                         (b'loss_listeners none', b'loss_listeners active'),
                         (b'original_client 41000', b'original_client 43701'),
                         (b'pid_after_original 41001', b'pid_after_original 43702'),
                         (b'if_after_original 102', b'if_after_original 107'),
                         (b'if_after_apply 107', b'if_after_apply 108'),
                         (b'tx_original_end 423', b'tx_original_end 49'),
                         (b'original_marker matched', b'original_marker absent'),
                         (b'marker_second matched', b'marker_second absent')):
            with self.subTest(field=old):
                self.reject(raw.replace(old, new))
