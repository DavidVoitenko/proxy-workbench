"""Append one local gateway using a trusted ZeroOmega snapshot and no browser."""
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
import zipfile

from proxy_workbench import __main__
from proxy_workbench.gateway import omega_profile
from tests.support.offline_guard import offline_network
from tests.gateway.test_omega_profile139 import ARCHIVE, SHA256


class OmegaBackup(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder / 'private-input.bak'
        self.output = self.folder / 'private-output.bak'
        self.original = json.loads(omega_profile.render(8899, confirm_local=True))
        self.original.update({'-quickSwitchProfiles': ['Workbench', 'direct'],
                              '-startupProfileName': 'Workbench', '-enableQuickSwitch': True})
        self.source.write_text(json.dumps(self.original))
        self.args = ['omega-profile', '--confirm-local', '--port', '9999',
                     '--base-backup', str(self.source), '--output', str(self.output)]

    def invoke(self, *extra, code=2, args=None):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = __main__.main([*(self.args if args is None else args), *extra])
        message = output.getvalue()
        self.assertEqual(result, code, message)
        for word in ('secret-value', 'private-input', 'private-output', str(self.folder), '9999', '127.0.0.1'):
            self.assertNotIn(word, message)
        return message

    def test_existing_name_never_overwrites_or_retargets(self):
        before = self.source.read_bytes()
        self.assertIn('profile_exists', self.invoke())
        self.assertIn('profile_exists', self.invoke('--profile-name', 'workbench'))
        self.assertFalse(self.output.exists())
        self.assertIn('suffix 2', self.invoke('--on-conflict', 'rename', code=0))
        data = json.loads(self.output.read_bytes())
        new = data.pop('+Workbench 2')
        self.assertEqual(data, self.original)
        self.assertEqual(new['name'], 'Workbench 2')
        self.assertEqual(new['fallbackProxy'], {'host': '127.0.0.1', 'scheme': 'http', 'port': 9999})
        self.assertEqual(self.source.read_bytes(), before)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
        saved = self.output.read_bytes()
        self.invoke('--profile-name', 'Other')
        self.assertEqual(self.output.read_bytes(), saved)
        self.invoke('--profile-name', 'Other', args=[*self.args[:-1], str(self.source)])
        self.assertEqual(self.source.read_bytes(), before)

    def test_rename_skips_used_suffixes_and_reports_no_label(self):
        self.original['+Workbench 2'] = {**self.original['+Workbench'], 'name': 'Workbench 2'}
        self.source.write_text(json.dumps(self.original))
        message = self.invoke('--profile-name', 'workbench', '--on-conflict', 'rename', code=0)
        self.assertIn('suffix 3', message)
        self.assertNotIn('workbench', message.lower())
        merged = json.loads(self.output.read_bytes())
        self.assertEqual(merged.pop('+workbench 3')['name'], 'workbench 3')
        self.assertEqual(merged, self.original)

    def test_invalid_or_ambiguous_arguments(self):
        for name in ('', 'direct', 'SYSTEM', '__proto__', 'a' * 65, 'Bearer secret-value',
                     'user:secret-value@host', 'https://secret-value.invalid/', 'a\nb'):
            self.invoke('--profile-name', name)
        for extra in (['--base-backup', str(self.source)], ['--profile-name', 'A', '--profile-name', 'B'],
                      ['--on-conflict', 'replace'], ['--on-conflict', 'rename', '--on-conflict', 'fail']):
            self.invoke(*extra)
        self.invoke('--profile-name', 'A', args=[self.args[0], *self.args[2:]])
        self.invoke('--profile-name', 'A', args=[*self.args[:-1], str(self.folder / 'non-backup.json')])
        self.assertFalse(self.output.exists())

    def test_no_silent_removal_of_auth_rules_or_unsupported_settings(self):
        old = self.original['+Workbench']
        for change in (
                {'schemaVersion': 1}, {'schemaVersion': 2.0}, {'-startupProfileName': 'New'},
                {'-enableQuickSwitch': 1}, {'-quickSwitchProfiles': [['secret-value']]},
                {'-customCss': 'url(https://secret-value.invalid/)'}, {'-unknown': 'secret-value'},
                {'+Workbench': {**old, 'name': 'Different'}},
                {'+Workbench': {**old, 'auth': {'fallbackProxy': {'password': 'secret-value'}}}},
                {'+Workbench': {**old, 'fallbackProxy': {**old['fallbackProxy'], 'host': 'user:secret-value@host'}}},
                {'+Workbench': {**old, 'profileType': 'PacProfile', 'pacScript': 'secret-value'}},
                {'+Workbench': {**old, 'ruleListUrl': 'https://secret-value.invalid/'}},
                {'+Workbench': {**old, 'bypassList': [{'conditionType': 'BypassCondition', 'pattern': 'x@y'}]}},
                {'+Switch': dict(name='Switch', profileType='SwitchProfile', rules=[], defaultProfileName='New')}):
            self.source.write_text(json.dumps({**self.original, **change}))
            self.assertIn('invalid_or_unsupported_backup', self.invoke('--profile-name', 'New'))
        for data in (b'{', b'\xff', b'[]', b'{"schemaVersion":1,"schemaVersion":2,"-downloadInterval":0}',
                     b'{"schemaVersion":2,"-downloadInterval":NaN}', b'[' * 5000,
                     json.dumps(self.original).encode() + b' ' * (1024 * 1024)):
            self.source.write_bytes(data)
            self.assertIn('invalid_or_unsupported_backup', self.invoke('--profile-name', 'New'))
        self.assertFalse(self.output.exists())

    def test_path_boundaries(self):
        def refused(path):
            self.assertIn('invalid_or_unsupported_backup', self.invoke(
                '--profile-name', 'New', args=[*self.args[:5], str(path), *self.args[6:]]))
        refused('https://secret-value.invalid/file.bak')
        refused(self.folder / '..' / self.folder.name / self.source.name)
        refused(self.folder / 'missing.bak')
        if os.name == 'posix':
            alias = self.folder / 'alias.bak'
            alias.symlink_to(self.source)
            refused(alias)
            fifo = self.folder / 'fifo.bak'
            os.mkfifo(fifo)
            refused(fifo)
            link = self.folder / 'link.bak'
            os.link(self.source, link)
            refused(link)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(os.environ.get(ARCHIVE) and shutil.which('node'), 'requires pinned local release and Node')
    def test_zeroomega_default_backup_cli_and_official_restore(self):
        raw = Path(os.environ[ARCHIVE]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), SHA256)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            scripts = [archive.read(f'js/omega_{name}.min.js').decode('utf-8') for name in ('pac', 'target')]

        def upstream(data=None):
            # No browser APIs, installation, network permission or persistent state.
            program = """
const vm = require('node:vm');
let input = '';
process.stdin.setEncoding('utf8').on('data', chunk => input += chunk).on('end', async () => {
  const [pac, target, data] = JSON.parse(input);
  const c = vm.createContext({setTimeout, clearTimeout, setImmediate, clearImmediate});
  c.window = c;
  c.self = c;
  for (const code of [pac, target]) vm.runInContext(code, c, {timeout: 2000});
  const opts = new c.OmegaTarget.Options(new c.OmegaTarget.Storage(), new c.OmegaTarget.Storage());
  // Initializing fills in defaults such as -monitorWebRequests before backup.
  await opts.reset(data);
  if (!data) return console.log(JSON.stringify(opts.getAll()));
  const restored = JSON.stringify(opts.getAll());
  const profile = opts.profile('Локальный 2');
  const decisions = ['http://site.invalid/', 'https://site.invalid/', 'http://localhost/',
                     'http://127.0.0.1/', 'http://[::1]/'].map(url =>
    c.OmegaPac.Profiles.match(profile, c.OmegaPac.Conditions.requestFromUrl(url))[0]);
  console.log(JSON.stringify([JSON.parse(restored), decisions]));
});
"""
            result = subprocess.run([shutil.which('node'), '--permission', '-e', program],
                                    input=json.dumps([*scripts, data]), capture_output=True, timeout=10,
                                    text=True, cwd=self.folder, env={'PATH': os.environ['PATH']})
            self.assertEqual(result.returncode, 0)
            return json.loads(result.stdout)

        original = upstream()
        self.source.write_text(json.dumps(original))
        self.assertIn('+auto switch', original)
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *self.args,
                                 '--profile-name', 'Локальный 2'], capture_output=True, timeout=10, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        merged = self.output.read_text(encoding='utf-8')
        restored, decisions = upstream(merged)
        self.assertEqual(restored, json.loads(merged))
        restored.pop('+Локальный 2')
        self.assertEqual(restored, original)
        self.assertEqual(decisions, ['PROXY 127.0.0.1:9999'] * 2 + ['DIRECT'] * 3)
