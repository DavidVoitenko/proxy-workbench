"""Synthetic admission, queued-apply and explicit failure receipts. No VM execution."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_service136 import SERVICE, prepare
from tests.project.test_vm_service137 import DISCONNECT


FAULTS = (
    b'if_after_pending 102', b'pid_after_pending 41001', b'controller_pending verified',
    b'pending_start active', b'pending_status active', b'rx_pending_start 48', b'tx_pending_start 48',
    b'rx_pending_end 322', b'tx_pending_end 423', b'pending_marker matched', b'pending_put queued',
    b'pending_worker eof', b'pending_revision unconfirmed', b'pending_shutdown clean', b'pending_client 41000',
    b'pending_client_exit sigkill', b'pending_socket hangup', b'pending_ack absent',
    b'pending_tun_removed 1', b'pending_procs clean', b'pending_listeners none',
    b'pending_routes restored', b'pending_dns restored', b'pending_fds 4', b'pending_direct unreachable',
    b'refused_inputs verified',
    b'if_after_refused 104', b'pid_after_refused 42001', b'controller_refused verified',
    b'refused_start active', b'refused_status active', b'rx_refused_start 48', b'tx_refused_start 48',
    b'rx_refused_end 322', b'tx_refused_end 423', b'refused_marker matched', b'refused_http 400',
    b'refused_selection original', b'refused_revision failed', b'refused_shutdown clean',
    b'refused_client 42000', b'refused_ack error',
    b'refused_tun_removed 1', b'refused_procs clean', b'refused_listeners none',
    b'refused_routes restored', b'refused_dns restored', b'refused_fds 4', b'refused_direct unreachable',
    b'restart_inputs verified',
)


def apply_records():
    for line in SERVICE:
        if line.startswith(b'experiment '):
            line = b'experiment tun_service_apply_faults'
        if line.startswith(b'pid_start '):
            yield from FAULTS
        if line.startswith(b'client_uid '):
            yield b'replacement_client 43701'
        yield line


APPLY = tuple(apply_records())


class ServiceApplyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def reject(self, data):
        report = console.verify_console(data, NONCE, service_apply=True)
        self.assertIs(report['service_apply_verified'], False)
        self.assertIs(report['experiment_complete'], False)
        self.assertNotIn('restart', report)

    def test_only_the_fresh_restart_reports_a_successful_apply(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(APPLY, b'\r\n')
        for status, data in ((0, raw), (2, raw + PREFIX + b'fail PRIVATE\n'),
                             (2, raw.replace(b'pending_ack absent', b'pending_ack success'))):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--service-apply', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['service_apply_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '41000', '42000', '43701', '127.0.0.1', 'PWBTEST', '/run/pwb'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                pending, refused = report['pending'], report['refused']
                self.assertTrue(pending['put_queued'] and pending['core_paused_by_fixture'])
                self.assertEqual((pending['revision'], pending['ack']), ('unconfirmed', 'absent'))
                self.assertEqual((refused['revision'], refused['http_status'], refused['ack']), ('failed', 400, 'error'))
                for failure in (pending, refused):
                    self.assertIs(failure['apply_confirmed'], False)
                    self.assertTrue(failure['routes_restored'] and failure['dns_restored'])
                    self.assertTrue(failure['no_leftover_processes'] and failure['no_leftover_listeners'])
                self.assertEqual(report['restart'], console.verify_console(capture(SERVICE), NONCE, service_check=True))

    def test_no_substitution_or_cross_session_evidence(self):
        self.reject(capture(SERVICE))
        self.reject(capture(DISCONNECT))
        raw = capture(APPLY)
        self.reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        self.assertFalse(console.verify_console(raw, NONCE, service_disconnect=True)['experiment_complete'])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, service_disconnect=True, service_apply=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, service_apply=1)
        for i in range(len(APPLY)):
            self.reject(capture(APPLY[:i] + APPLY[i + 1:]))
            self.reject(capture(APPLY[:i + 1] + APPLY[i:]))
            if i:
                swapped = list(APPLY)
                swapped[i - 1], swapped[i] = swapped[i], swapped[i - 1]
                self.reject(capture(swapped))

    def test_ambiguous_dispatch_or_cleanup_fails(self):
        raw = capture(APPLY)
        for old, new in ((b'pending_put queued', b'pending_put partial'),
                         (b'pending_worker eof', b'pending_worker timeout'),
                         (b'pending_socket hangup', b'pending_socket unknown'),
                         (b'pending_revision unconfirmed', b'pending_revision active'),
                         (b'pending_shutdown clean', b'pending_shutdown forced'),
                         (b'refused_http 400', b'refused_http 204'),
                         (b'refused_selection original', b'refused_selection unknown'),
                         (b'refused_revision failed', b'refused_revision active'),
                         (b'refused_ack error', b'refused_ack success'),
                         (b'pending_client 41000', b'pending_client 42000'),
                         (b'pid_after_refused 42001', b'pid_after_refused 43702'),
                         (b'if_after_refused 104', b'if_after_refused 102'),
                         (b'pending_fds 4', b'pending_fds 5'), (b'refused_fds 4', b'refused_fds 5'),
                         (b'pending_routes restored', b'pending_routes unknown'),
                         (b'refused_dns restored', b'refused_dns changed'),
                         (b'pending_procs clean', b'pending_procs orphaned'),
                         (b'refused_listeners none', b'refused_listeners active'),
                         (b'tx_pending_end 423', b'tx_pending_end 49'),
                         (b'rx_refused_end 322', b'rx_refused_end 49'),
                         (b'if_after_apply 107', b'if_after_apply 108'),
                         (b'marker_second matched', b'marker_second absent')):
            with self.subTest(field=old):
                self.reject(raw.replace(old, new))
