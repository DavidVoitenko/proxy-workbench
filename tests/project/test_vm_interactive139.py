"""Offline transcript checks only. The guest owns command parsing and network state."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.project.test_vm_service136 import SERVICE, prepare


def control(state):
    return b'PWBCTRL/1 ' + NONCE.encode() + b' ' + state + b'\n'


READY = capture(SERVICE[:4] + (b'experiment tun_service_interactive',) + SERVICE[5:12]) + control(b'READY')
START = capture((
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401', b'start active',
    b'rx_start 48', b'tx_start 48', b'rx_a 322', b'tx_a 423', b'marker_first matched',
    b'if_after_active_a 107', b'pid_after_active_a 43702',
)) + control(b'ACTIVE_A')
APPLY = capture((
    b'if_after_apply 107', b'pid_after_apply 43702', b'controller_apply verified', b'apply active',
    b'rx_provider 322', b'tx_provider 423', b'rx_b 596', b'tx_b 798', b'marker_second matched',
    b'if_after_active_b 107', b'pid_after_active_b 43702',
)) + control(b'ACTIVE_B')
CLEAN = (b'client_uid 1200', b'other_uid denied', b'direct_deliveries 0')
STOP = capture((b'stop confirmed',) + CLEAN + SERVICE[-10:]) + control(b'STOPPED')
IDLE = capture((b'stop idle',) + CLEAN + (b'idle_cleanup verified', b'done 1')) + control(b'STOPPED')


def status(name):
    return capture((b'status_checked ' + name[-1:] if name != b'READY' else b'status_checked R',)) + control(name)


class InteractiveTests(unittest.TestCase):
    def reject(self, raw):
        report = console.verify_console(raw, NONCE, service_interactive=True)
        self.assertFalse(report['service_interactive_verified'])
        self.assertFalse(report['experiment_complete'])

    def test_idle_early_and_full_stop_are_distinct(self):
        for raw, commands, markers in (
                (READY + IDLE, ['STOP'], 0),
                (READY + START + STOP, ['START', 'STOP'], 1),
                (READY + status(b'READY') + START + status(b'ACTIVE_A') + APPLY + status(b'ACTIVE_B') * 2 + STOP,
                 ['STATUS', 'START', 'STATUS', 'APPLY', 'STATUS', 'STATUS', 'STOP'], 2)):
            report = console.verify_console(raw.replace(b'\n', b'\r\n'), NONCE, service_interactive=True)
            self.assertTrue(report['service_interactive_verified'])
            self.assertEqual((report['commands'], report['markers_delivered']), (commands, markers))
            self.assertEqual(report['final_status'], 'STOPPED')

    def test_refuse_errors_reordered_commands_and_incomplete_cleanup(self):
        raw = READY + START + APPLY + STOP
        for bad in (capture(SERVICE), READY + APPLY + STOP, READY + START + START + STOP,
                    READY + START + IDLE, READY + STOP, raw + control(b'ERROR'), raw + control(b'STOPPED'),
                    raw + PREFIX + b'fail PRIVATE\n', raw[:-1], raw.replace(b'marker_second matched', b'marker_second absent'),
                    raw.replace(b'if_after_active_a 107', b'if_after_active_a 108'),
                    raw.replace(b'tx_a 423', b'tx_a 49'), raw.replace(b'fds_after 4', b'fds_after 5'),
                    raw.replace(b'dns_restored 1', b'dns_restored 0'),
                    raw.replace(control(b'ACTIVE_A'), control(b'ACTIVE_B')),
                    raw.replace(control(b'READY'), b'junk ' + control(b'READY')),
                    raw.replace(control(b'READY'), control(b'READY').replace(NONCE.encode(), b'0'*32))):
            self.reject(bad)
        lines = raw.splitlines(keepends=True)
        for i in range(len(lines)):
            self.reject(b''.join(lines[:i] + lines[i+1:]))

    def test_cli_and_exclusive_preparation(self):
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, service_check=True, service_interactive=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, service_interactive=1)
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        for status_code, raw in ((0, READY + START + APPLY + STOP), (2, READY + control(b'ERROR'))):
            path.write_bytes(raw)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--service-interactive', '--nonce', NONCE, str(path)]), status_code)
            self.assertNotIn(NONCE, output.getvalue())
            self.assertNotIn('43702', output.getvalue())
            self.assertEqual(json.loads(output.getvalue())['service_interactive_verified'], status_code == 0)
