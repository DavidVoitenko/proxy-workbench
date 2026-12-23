"""Regression tests for the source login command and GTK-only sessions."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop, platform_tray


class SourceLogin(unittest.TestCase):
    def test_script_imports_stdlib_secrets_from_an_arbitrary_cwd(self):
        # --print-paths alone misses a shadowed secrets module. Constructing
        # DesktopHost uses secrets.token_hex before the GUI can start.
        with tempfile.TemporaryDirectory() as tmp:
            layout = desktop.resolve_layout({desktop.DATA_ENV: str(Path(tmp) / 'data folder')})
            program, script, *_ = desktop.autostart_command(platform='linux', layout=layout)
            code = """
import runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
except SystemExit as result:
    if result.code:
        raise
    import secrets
    secrets.token_hex(16)
"""
            env = dict(os.environ, HOME=tmp)
            env.pop('PYTHONPATH', None)
            for entry in (['-c', code, script], [script], ['-m', 'proxy_workbench.desktop'],
                          ['-m', 'proxy_workbench']):
                with self.subTest(entry=entry):
                    result = subprocess.run(
                        [program, *entry, '--print-paths', '--data', str(layout.data)],
                        cwd=Path(script).parent.parent if entry[0] == '-m' else tmp,
                        capture_output=True, text=True, timeout=20, env=env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)['layout']['data'], str(layout.data))


class GtkFallback(unittest.TestCase):
    def test_missing_ayatana_falls_back_to_gtk_and_restores_environment(self):
        error = ValueError('Namespace AyatanaAppIndicator3 not available')
        for override in (None, 'appindicator'):
            with self.subTest(override=override), patch.dict(os.environ):
                os.environ.pop('PYSTRAY_BACKEND', None)
                if override:
                    os.environ['PYSTRAY_BACKEND'] = override
                calls = []

                def load(name, *args, **kwargs):
                    self.assertEqual(name, 'pystray')
                    calls.append(os.environ.get('PYSTRAY_BACKEND'))
                    if calls[-1] != 'gtk':
                        raise error
                    return object()

                with patch('builtins.__import__', side_effect=load):
                    backend = platform_tray.PystrayBackend('linux')
                    if override:
                        with self.assertRaises(ValueError):
                            backend._import_pystray()
                    else:
                        backend._import_pystray()
                self.assertEqual(calls, [override] if override else [None, 'gtk'])
                self.assertEqual(os.environ.get('PYSTRAY_BACKEND'), override)
