"""Exercise the real IP Helper tables, process handle and Winsock in Windows CI."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.windows import port as win
from tests.support.offline_guard import offline_network


@unittest.skipUnless(sys.platform == 'win32' and sys.version_info >= (3, 13), 'Windows 3.13+ only')
class WindowsLoopback(unittest.TestCase):
    def probe(self, mode, expected_stage):
        # A venv's python.exe can forward to another process. Launch the base
        # interpreter directly so Popen retains the actual server handle.
        python = Path(sys._base_executable)
        fixture = Path(__file__).resolve().parents[2] / 'fixtures' / 'port_windows195.py'
        popen = subprocess.Popen
        children = []

        def launch(argv, **kwargs):
            self.assertEqual(argv, [str(python), '-d', folder, '-f', '-'])
            child = popen([str(python), '-I', '-S', str(fixture), mode], **kwargs)
            children.append(child)
            return child

        with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
            with patch.object(win.subprocess, 'Popen', launch):
                if mode == 'ok':
                    win._probe(Path(folder), python, 'v1.19.35')
                else:
                    with self.assertRaisesRegex(win.VpnError, '^not_owned$'):
                        win._probe(Path(folder), python, 'v1.19.35')
            self.assertEqual(len(children), 1)
            self.assertIsNotNone(children[0].poll())
            self.assertEqual((Path(folder) / 'stage').read_bytes(), expected_stage)
            self.assertEqual(attempts, [])

    def test_native_authentication_and_stop(self):
        self.probe('ok', b'password')

    def test_same_process_rebind_before_bearer(self):
        self.probe('rebind', b'anonymous')

    def test_unexpected_child_listener_before_bearer(self):
        self.probe('extra', b'anonymous')
