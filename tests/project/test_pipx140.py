"""Offline pipx smoke checks. The integration case uses explicitly supplied local artifacts only."""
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

from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'packaging/check_pipx.py'
PREFIX = 'PWB_TEST_PIPX_'
REQUIRED = ('wheelhouse', 'lock_sha256', 'wheel', 'sha256')


class PipxSmoke(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def module(self):
        spec = importlib.util.spec_from_file_location('offline_pipx_check', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', [str(SCRIPT.parent), *sys.path]):
            spec.loader.exec_module(module)
        return module

    def test_isolated_home_search_path_and_configuration(self):
        smoke = self.module()
        with patch.dict(os.environ, {'PIPX_HOME': '/ignored', 'PIP_CONFIG_FILE': '/ignored',
                                     'PIP_INDEX_URL': 'https://unused.invalid/', 'PIPX_GLOBAL_HOME': '/ignored'}):
            env = smoke._environment(self.temp)
            self.assertEqual(os.environ['PIPX_HOME'], '/ignored')
        self.assertNotIn('PIP_INDEX_URL', env)
        self.assertNotIn('PIPX_GLOBAL_HOME', env)
        self.assertEqual(env['PIP_NO_INDEX'], '1')
        self.assertEqual(env['PIP_CONFIG_FILE'], os.devnull)
        self.assertEqual(env['PATH'].split(os.pathsep)[0], str(self.temp / 'bin'))
        for key in ('HOME', 'TMPDIR', 'PIPX_HOME', 'PIPX_BIN_DIR', 'PIPX_MAN_DIR', 'PIPX_SHARED_LIBS',
                    'PROXY_WORKBENCH_DATA', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME'):
            self.assertTrue(Path(env[key]).is_relative_to(self.temp), key)

    def test_bad_digest_stops_before_pipx(self):
        smoke = self.module()
        wheel = self.temp / 'fake.whl'
        wheel.write_bytes(b'wrong input')
        with patch.object(subprocess, 'run', side_effect=AssertionError('unexpected process')):
            with self.assertRaisesRegex(RuntimeError, 'wheel digest mismatch'):
                smoke._wheel(wheel, '0' * 64)
            reason = 'wheel digest mismatch' if os.name == 'posix' else 'POSIX process and symlink checks required'
            with self.assertRaisesRegex(RuntimeError, reason):
                smoke.check('pipx', self.temp, '0' * 64, wheel, '0' * 64)

    @unittest.skipUnless(os.name == 'posix' and all(os.environ.get(PREFIX + k.upper()) for k in REQUIRED),
                         'set PWB_TEST_PIPX_ artifact variables for the isolated integration check')
    def test_real_install_cli_loopback_gui_and_optional_upgrade(self):
        executable = os.environ.get(PREFIX + 'EXECUTABLE') or shutil.which('pipx')
        self.assertTrue(executable)
        args = [sys.executable, '-B', str(SCRIPT), '--pipx', executable]
        for field in (*REQUIRED, 'previous', 'previous_sha256'):
            value = os.environ.get(PREFIX + field.upper())
            if value:
                args.extend(['--' + field.replace('_', '-'), value])
        result = subprocess.run(args, cwd=self.temp, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr[-1200:])
        report = json.loads(result.stdout)
        self.assertTrue(report['ok'])
        self.assertEqual(report['wheel_sha256'], os.environ[PREFIX + 'SHA256'])
        self.assertGreater(report['dependency_wheels'], 0)
        self.assertEqual(report['environments'], 1)
        self.assertEqual((report['gui_http'], report['gui_exit']), (200, 0))
        self.assertFalse(report['api'] or report['gateway'] or report['browser'])
        if os.environ.get(PREFIX + 'PREVIOUS'):
            self.assertTrue(report['previous'])
            self.assertNotEqual(report['previous'], report['version'])
        self.assertNotIn(str(self.temp), result.stdout)
