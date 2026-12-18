"""The offline name install must exercise the installed package on a fresh Linux guest."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / 'packaging/offline_index.py'


class GuestInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('offline_index', SCRIPT)
        cls.index = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', sys.path.copy()):
            spec.loader.exec_module(cls.index)
        cls.smoke = cls.index.smoke

    def test_guest_requires_nonroot_and_loopback_only(self):
        with patch.object(sys, 'platform', 'linux'), patch.object(os, 'geteuid', create=True) as uid, \
                patch.object(Path, 'iterdir') as interfaces:
            uid.return_value = 0
            with self.assertRaisesRegex(RuntimeError, 'unprivileged'):
                self.index._guest()
            uid.return_value = 1000
            interfaces.return_value = [Path('lo'), Path('eth0')]
            with self.assertRaisesRegex(RuntimeError, 'loopback'):
                self.index._guest()
            interfaces.return_value = [Path('lo')]
            self.index._guest()

    def test_rejects_external_script_and_missing_bootstrap_before_fetch(self):
        with patch.object(self.smoke, '_http') as fetch:
            for page in (b'<script src="//example.invalid/a.js"></script>',
                         b'<script src="/app.js"></script>'):
                with self.assertRaisesRegex(RuntimeError, 'asset'):
                    self.smoke._check_assets(1234, page, b'', '1')
            fetch.assert_not_called()

    def test_verifies_actual_page_including_versioned_and_extra_assets(self):
        wheel = io.BytesIO()
        page = (b'<script src="/app.js?v=100"></script><script src="/bootstrap.js"></script>'
                b'<link rel="stylesheet" href="/style.css"><script src="/extra.js"></script>')
        files = {'/app.js': b'__PRODUCT_VERSION__', '/bootstrap.js': b'boot',
                 '/style.css': b'css', '/extra.js': b'extra'}
        with zipfile.ZipFile(wheel, 'w') as archive:
            for path, content in files.items():
                archive.writestr('proxy_workbench/ui' + path, content)
        files['/app.js?v=100'] = b'3.1'
        with patch.object(self.smoke, '_http', side_effect=lambda p, m, url: (None, files[url])):
            self.assertEqual(self.smoke._check_assets(1234, page, wheel.getvalue(), '3.1'), 4)
            files['/extra.js'] = b'stale'
            with self.assertRaisesRegex(RuntimeError, 'extra.js'):
                self.smoke._check_assets(1234, page, wheel.getvalue(), '3.1')

    def test_empty_session_or_uninitialized_state_is_not_success(self):
        for replies in ([(None, b'{}')], [(None, b'{"session":"test"}'), (None, b'{}')]):
            with patch.object(self.smoke, '_http', side_effect=replies):
                with self.assertRaisesRegex(RuntimeError, 'GUI'):
                    self.smoke._check_startup(1234)

    @unittest.skipUnless(os.environ.get('PWB_TEST_PIPX_GUEST') == '1',
                         'requires the disconnected Linux guest and trusted wheels')
    def test_install_by_name_open_gui_and_clean_up(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            executable = os.environ['PWB_TEST_PIPX_EXECUTABLE']
            args = [sys.executable, '-IB', SCRIPT, '--index', root / 'simple index',
                    '--include-preview', '--check-pipx', executable, '--check-gui']
            for field in ('wheelhouse', 'lock_sha256', 'wheel', 'sha256'):
                args.extend(['--' + field.replace('_', '-'), os.environ['PWB_TEST_PIPX_' + field.upper()]])
            result = subprocess.run(args, cwd=root, env=dict(os.environ, TMPDIR=name),
                                    capture_output=True, timeout=300, text=True)
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            self.assertEqual([p.name for p in root.iterdir()], ['simple index'])
            report = json.loads(result.stdout)
            self.assertTrue(report['ok'])
            checks = report['checks']
            self.assertEqual((checks['uid'], checks['gui_http'], checks['gui_exit']), (os.geteuid(), 200, 0))
            self.assertGreaterEqual(checks['gui_assets'], 3)
            self.assertTrue(checks['browser_handoff'] and checks['gui_state'] and checks['pip_check'])
            self.assertFalse(checks['tray'])
            for value in (name, '127.0.0.1', 'session'):
                self.assertNotIn(value, result.stdout)


if __name__ == '__main__':
    unittest.main()
