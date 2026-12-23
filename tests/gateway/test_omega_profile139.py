"""One loopback-only ZeroOmega profile. No browser, profile directory or network calls."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.gateway import omega_profile
from tests.support.offline_guard import offline_network


ARCHIVE = 'PROXY_WORKBENCH_TEST_ZEROOMEGA_ZIP'
# Upstream release v3.5.2, chromium-release.zip. Never fetch or install during tests.
SHA256 = '8e662c1ebc5b4ddb63e65a7c8664709c15cedf27c933c8ba8ff6d99b0c037ab0'


class OmegaProfile(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'private-profile.bak'
        self.args = ['--port', '8899', '--output', str(self.path), '--confirm-local']

    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = omega_profile.main(args)
        messages = out.getvalue() + err.getvalue()
        for value in (str(self.home), self.path.name, 'private-secret', '127.0.0.1'):
            self.assertNotIn(value, messages)
        return code, messages

    def test_module_entry_writes_one_owner_only_fixed_profile(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.gateway.omega_profile', *self.args],
                                capture_output=True, timeout=10, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn('replaces extension settings', result.stdout)
        data = self.path.read_bytes()
        self.assertTrue(data.startswith(b'{'))
        self.assertEqual(data, omega_profile.render(8899, confirm_local=True))
        doc = json.loads(data)
        self.assertEqual(doc['schemaVersion'], 2)
        self.assertEqual(doc['-startupProfileName'], '')
        self.assertEqual(doc['-downloadInterval'], 0)
        self.assertEqual([key for key in doc if key.startswith('+')], ['+Workbench'])
        self.assertEqual(doc['+Workbench'], dict(name='Workbench', profileType='FixedProfile', color='#99ccee',
            fallbackProxy=dict(scheme='http', host='127.0.0.1', port=8899),
            bypassList=[dict(conditionType='BypassCondition', pattern=host)
                        for host in ('127.0.0.1', '::1', 'localhost')]))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_consent_exact_port_and_no_credentials_or_nonlocal_configuration(self):
        self.assertEqual(self.run_cli(self.args[:-1])[0], 2)
        for port in ('0', '65536', '0001', '12.3', ' 8899', '+8899', 'private-secret', '127.0.0.1:8899'):
            self.assertEqual(self.run_cli(['--port', port, *self.args[2:]])[0], 2)
        self.assertEqual(self.run_cli([*self.args, '--port', '9999'])[0], 2)
        for flag in ('--host', '--auth', '--password', '--name', '--url'):
            self.assertEqual(self.run_cli([*self.args, flag, 'private-secret'])[0], 2)
        for invalid in (False, None, 1, 'true'):
            with self.assertRaisesRegex(ValueError, 'confirmation_required'):
                omega_profile.render(8899, confirm_local=invalid)
        for invalid in (True, 1.0, '1234', 0, 65536):
            with self.assertRaisesRegex(ValueError, 'invalid_port'):
                omega_profile.render(invalid, confirm_local=True)
        self.assertFalse(self.path.exists())

    def test_no_overwrite_unsafe_paths_or_partial_file(self):
        with patch.object(corporate_bundle, '_publish', side_effect=OSError('private-secret')):
            self.assertEqual(self.run_cli(self.args)[0], 2)
        self.assertEqual(list(self.home.iterdir()), [])
        self.path.write_bytes(b'original')
        self.assertEqual(self.run_cli(self.args)[0], 2)
        self.assertEqual(self.path.read_bytes(), b'original')
        for path in ('https://private-secret.invalid/file.bak', '../private-secret.bak'):
            self.assertEqual(self.run_cli(['--port', '8899', '--output', path, '--confirm-local'])[0], 2)
        if os.name == 'posix':
            alias = self.home / 'alias.bak'
            alias.symlink_to(self.path)
            self.assertEqual(self.run_cli(['--port', '8899', '--output', str(alias), '--confirm-local'])[0], 2)
            self.assertEqual(self.path.read_bytes(), b'original')

    @unittest.skipUnless(os.environ.get(ARCHIVE) and shutil.which('node'), 'requires the pinned local release and Node')
    def test_official_in_memory_restore_and_request_matching(self):
        raw = Path(os.environ[ARCHIVE]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), SHA256)
        self.assertEqual(self.run_cli(self.args)[0], 0)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            scripts = [archive.read(f'js/omega_{name}.min.js').decode('utf-8') for name in ('pac', 'target')]
        # Pass only the two verified parser bundles and generated text.
        # No extension startup code, Chrome APIs or persistent storage.
        program = """
const vm = require('node:vm');
let input = '';
process.stdin.on('data', chunk => input += chunk).on('end', async () => {
  const [pac, target, data] = JSON.parse(input);
  const c = vm.createContext({setTimeout, clearTimeout, setImmediate, clearImmediate});
  c.window = c;
  c.self = c;
  for (const code of [pac, target]) vm.runInContext(code, c, {timeout: 2000});
  const opts = new c.OmegaTarget.Options(new c.OmegaTarget.Storage(), new c.OmegaTarget.Storage());
  await opts.reset(data);
  const profile = opts.profile('Workbench');
  const results = ['https://site.invalid/', 'http://site.invalid/', 'http://localhost/',
                   'http://127.0.0.1:8000/', 'http://[::1]/'].map(url => {
    const request = c.OmegaPac.Conditions.requestFromUrl(url);
    return c.OmegaPac.Profiles.match(profile, request)[0];
  });
  console.log(JSON.stringify([opts.getAll().schemaVersion, profile.name, results]));
});
"""
        result = subprocess.run([shutil.which('node'), '--permission', '-e', program],
                                input=json.dumps([*scripts, self.path.read_text()]), capture_output=True,
                                text=True, timeout=10, cwd=self.home, env={'PATH': os.environ['PATH']})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), [2, 'Workbench',
                         ['PROXY 127.0.0.1:8899'] * 2 + ['DIRECT'] * 3])
