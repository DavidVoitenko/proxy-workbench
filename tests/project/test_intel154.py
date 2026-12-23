"""Both launches of the macOS artifact must use the same isolated profile."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging'))

import build_macos as build


class MacLaunchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(tempfile, 'tempdir', str(self.root)))
        self.bundle = self.root / 'Proxy Workbench.app'

    def test_second_launch_keeps_gateway_disabled_and_ephemeral_ports(self):
        with patch.object(build, 'verify_local_explanation'), \
                patch.object(build, 'wait_for_gui_page', return_value=(12345, b'page')), \
                patch.object(build, 'verify_service_catalog', return_value={}), \
                patch.object(build, 'verify_component', return_value={}), \
                patch.object(build, '_wait_no_helper', return_value=[]), \
                patch.object(build, '_instances', return_value=1), \
                patch.object(subprocess, 'Popen') as first, \
                patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as second:
            first.return_value.poll.return_value = None
            build.verify_launch(self.bundle, want_tray=False)
        first.assert_called_once()
        first.return_value.poll.assert_called_once()
        second.assert_called_once()
        command = [str(build.bundle_executable(self.bundle)), '--no-browser', '--port', '0',
                   '--api-port', '0', '--no-gateway', '--no-tray']
        self.assertEqual(first.call_args.args[0], command)
        self.assertEqual(second.call_args.args[0], command)
        env = first.call_args.kwargs['env']
        self.assertEqual(second.call_args.kwargs['env'], env)
        self.assertEqual(env['HOME'], env['CFFIXED_USER_HOME'])
        self.assertEqual(Path(env['HOME']).parent, self.root)
        self.assertFalse(Path(env['HOME']).exists())

    def test_status_check_has_its_own_temporary_home_even_on_failure(self):
        with patch.object(subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'helper')) as status, \
                self.assertRaises(build.BuildError):
            build.verify_local_explanation(self.bundle)
        env = status.call_args.kwargs['env']
        self.assertEqual(env['HOME'], env['CFFIXED_USER_HOME'])
        self.assertEqual(Path(env['HOME']).parent, self.root)
        self.assertFalse(Path(env['HOME']).exists())
