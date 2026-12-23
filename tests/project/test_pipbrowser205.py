"""Exercise the installed pipx GUI in Chrome without a scan or an external package index."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / 'packaging/offline_index.py'
PREFIX = 'PWB_TEST_PIPX_'
INPUTS = ('wheelhouse', 'lock_sha256', 'wheel', 'sha256')


class PipxBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('offline_index', SCRIPT)
        cls.index = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', sys.path.copy()):
            spec.loader.exec_module(cls.index)

    def test_browser_allows_only_local_reads_and_session(self):
        allowed = self.index.smoke._browser_request_allowed
        base = 'http://127.0.0.1:4321/'
        self.assertTrue(allowed(base, 'GET', base + 'bootstrap.js?v=1'))
        self.assertTrue(allowed(base, 'POST', base + 'api/session'))
        self.assertTrue(allowed(base, 'POST', base + 'api/eco', '{}'))
        self.assertFalse(allowed(base, 'POST', base + 'api/eco', '{"enabled":true}'))
        self.assertTrue(allowed(base, 'POST', base + 'api/renewal-panel', '{"action":"status"}'))
        self.assertFalse(allowed(base, 'POST', base + 'api/renewal-panel', '{"action":"dismiss"}'))
        for method, url in [('GET', 'http://127.0.0.1:43210/'),
                            ('GET', 'http://127.0.0.1:4321@example.invalid/'),
                            ('GET', 'https://example.invalid/'),
                            ('POST', base + 'api/start'), ('POST', base + 'api/settings'),
                            ('POST', base + 'api/session?x'), ('DELETE', base + 'api/session')]:
            with self.subTest(method=method, url=url):
                self.assertFalse(allowed(base, method, url))

    def test_opt_in_requires_pipx_and_preserves_guest_mode(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            args = [sys.executable, '-IB', SCRIPT, '--index', root / 'simple',
                    '--wheelhouse', root, '--wheel', root / 'dummy.whl', '--sha256', '0',
                    '--lock-sha256', '0', '--check-chrome']
            for flags, message in [([], 'requires --check-pipx'), (['--check-gui'], 'not allowed')]:
                result = subprocess.run([*args, *flags], cwd=root, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(message, result.stderr)
                self.assertFalse((root / 'simple').exists())

    def test_missing_browser_support_does_not_pass_as_http_only(self):
        if os.name == 'posix':
            with self.assertRaisesRegex(ValueError, 'verified GUI wheel'):
                self.index.check(None, None, False, chrome=True)
        with patch.dict(sys.modules, {'playwright.sync_api': None}):
            with self.assertRaisesRegex(RuntimeError, 'requires Playwright'):
                self.index.smoke._chrome(None, {}, 'http://127.0.0.1:4321/')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                         and all(os.environ.get(PREFIX + field.upper()) for field in INPUTS),
                         'set the Chrome opt-in and PWB_TEST_PIPX_ wheel inputs for a real installation')
    def test_install_by_name_open_chrome_and_configure(self):
        pipx = os.environ.get(PREFIX + 'EXECUTABLE') or shutil.which('pipx')
        self.assertTrue(pipx)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            args = [sys.executable, '-IB', SCRIPT, '--index', root / 'simple index', '--check-pipx', pipx,
                    '--include-preview', '--check-chrome']
            for field in INPUTS:
                args.extend(['--' + field.replace('_', '-'), os.environ[PREFIX + field.upper()]])
            result = subprocess.run(args, cwd=root, env=dict(os.environ, TMPDIR=name),
                                    capture_output=True, text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            self.assertEqual([p.name for p in root.iterdir()], ['simple index'])
            report = json.loads(result.stdout)
            self.assertTrue(report['ok'])
            self.assertEqual(report['wheel_sha256'], os.environ[PREFIX + 'SHA256'].lower())
            checks = report['checks']
            self.assertRegex(checks['chrome'], r'^\d+\.')
            self.assertTrue(all(checks[k] for k in ('cli', 'pip_check', 'browser_handoff', 'gui_state',
                                                     'quick_start', 'configure_in_scan')))
            self.assertEqual((checks['gui_http'], checks['gui_exit'], checks['tray']), (200, 0, False))
            for private in (name, '127.0.0.1', 'session', 'example.invalid'):
                self.assertNotIn(private, result.stdout)


if __name__ == '__main__':
    unittest.main()
