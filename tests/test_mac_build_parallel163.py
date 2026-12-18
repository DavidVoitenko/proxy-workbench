"""A concurrent Mac build must not be mistaken for an instance or surviving tray."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packaging'))
import build_macos as build


class ParallelLaunch(unittest.TestCase):
    def test_only_the_built_app_is_counted(self):
        app = Path('/Private Builds/Proxy Workbench.app')
        exe = build.bundle_executable(app)
        rows = [f' {exe} --no-browser', f'{exe}.old --no-browser', f'codesign --verify {exe}',
                f'{exe} asset-catalog publishers', f'{exe} --status', f'{exe} scan --help',
                f'swift-driver -o {exe.parent}/tray/proxy-workbench-tray',
                f'python other.py --app {exe}']
        with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '\n'.join(rows))):
            self.assertEqual(build._instances(app, ['--no-browser']), 1)

    def test_persistent_duplicates_are_an_error(self):
        app = Path('/Private Builds/Proxy Workbench.app')
        command = [str(build.bundle_executable(app)), '--no-browser']
        with patch.object(build, '_instances', return_value=2), \
                patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)), \
                self.assertRaisesRegex(build.BuildError, 'instances=2->2'):
            build._second_launch(app, command, {}, 2)

    def test_own_tray_pid_only_even_after_a_relaunch(self):
        log = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'tray.log'
        log.write_text(''.join(f'ready {json.dumps({"pid": p})}\n' for p in (33, 99)) + 'ready {\n')
        report = build._tray_report(log)
        with patch.object(subprocess, 'run', side_effect=AssertionError), \
                patch.object(build, '_alive', return_value=True) as alive:
            self.assertEqual(build._wait_no_helper(report, 0), 99)
            for bad in (None, {}, {'pid': -3}, {'pid': True}, {'pid': 'private'}):
                self.assertIsNone(build._wait_no_helper(bad, 0))
            alive.assert_called_once_with(99)
        with patch.object(build, '_alive', side_effect=[True, False]), patch.object(build.time, 'sleep'):
            self.assertIsNone(build._wait_no_helper(report, 10))
