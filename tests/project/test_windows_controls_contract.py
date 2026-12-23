"""Contract tests for the Windows ARM64 tray-to-window fallback."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import verify_windows_runtime as runtime

CMD = [sys.executable, '-B', str(runtime.HERE / 'verify_tray_windows.py')]
RUN_KW = dict(stdout=subprocess.PIPE, timeout=270, check=True)
REFUSED = b'WINDOWS_EXPLORER_REFUSED\n'
WINDOW_PASS = b'WINDOWS_STATUS_WINDOW_PASS\n'
WINDOW_CMD = [*CMD, '--status-window']


class WindowsTrayWindowFallback(unittest.TestCase):
    def setUp(self):
        self.shell = self.enterContext(patch.object(runtime.ctypes, 'WinDLL', create=True))
        self.shell.return_value.GetShellWindow.return_value = 1
        self.probe = self.enterContext(patch.object(runtime, '_probe_shell'))
        self.launch = self.enterContext(patch.object(runtime.subprocess, 'run'))

    def _refusal(self, code=78, output=REFUSED):
        return subprocess.CalledProcessError(code, CMD, output=output)

    def _window_done(self, stdout=WINDOW_PASS):
        return subprocess.CompletedProcess(WINDOW_CMD, 0, stdout=stdout)

    def test_arm64_refusal_runs_window_check_with_reconfirmed_shell_error(self):
        self.launch.side_effect = [self._refusal(), self._window_done()]
        self.probe.side_effect = ['0x80004005', '0x80004005']

        with redirect_stdout(io.StringIO()) as output:
            verdict = runtime._tray(False, verify_window=True)
        self.assertIn("Tray unverified", output.getvalue())

        self.assertIn('unverified', verdict)
        self.assertIn('window', verdict)
        self.assertEqual(self.probe.call_args_list, [call(), call()])
        self.assertEqual(self.launch.call_args_list, [
            call(CMD, **RUN_KW),
            call(WINDOW_CMD, **RUN_KW),
        ])

    def test_fallback_rejected_when_initial_proof_or_policy_fails(self):
        err = runtime.build.BuildError
        cases = [
            ('default_off', False, {}, 78, REFUSED, '0x80004005', err),
            ('required', True, {'verify_window': True}, 78, REFUSED, '0x80004005', err),
            ('exit_code', False, {'verify_window': True}, 1, REFUSED, '0x80004005', err),
            ('empty_output', False, {'verify_window': True}, 78, b'', '0x80004005', err),
            ('extra_line', False, {'verify_window': True}, 78, REFUSED + b'extra\n', '0x80004005', err),
            ('prefix', False, {'verify_window': True}, 78, b'note ' + REFUSED, '0x80004005', err),
            ('duplicate', False, {'verify_window': True}, 78, REFUSED * 2, '0x80004005', err),
            ('other_error', False, {'verify_window': True}, 78, REFUSED, '0x80070005', err),
            ('no_error', False, {'verify_window': True}, 78, REFUSED, None, subprocess.CalledProcessError),
        ]
        for label, required, kw, code, output, probe_err, exc_type in cases:
            with self.subTest(case=label):
                self.launch.reset_mock()
                self.probe.reset_mock()
                self.launch.side_effect = self._refusal(code=code, output=output)
                self.probe.side_effect = [probe_err]
                with self.assertRaises(exc_type):
                    runtime._tray(required, **kw)
                self.assertEqual(self.launch.call_count, 1)
                self.assertEqual(self.probe.call_args_list, [call()])

    def test_fallback_rejected_when_window_check_or_reprobe_fails(self):
        err = runtime.build.BuildError
        cases = [
            ('missing_marker', self._window_done(b'partial\n'), '0x80004005', err, False),
            ('window_error', subprocess.CalledProcessError(1, WINDOW_CMD), '0x80004005',
             (err, subprocess.CalledProcessError), False),
            ('reprobe_none', self._window_done(), None, err, True),
            ('reprobe_other', self._window_done(), '0x80070005', err, True),
        ]
        for label, second, second_probe, exc_type, check_reprobe in cases:
            with self.subTest(case=label):
                self.launch.reset_mock()
                self.probe.reset_mock()
                self.launch.side_effect = [self._refusal(), second]
                self.probe.side_effect = ['0x80004005', second_probe]
                with self.assertRaises(exc_type):
                    runtime._tray(False, verify_window=True)
                self.assertEqual(self.launch.call_count, 2)
                if check_reprobe:
                    self.assertEqual(self.probe.call_args_list, [call(), call()])
