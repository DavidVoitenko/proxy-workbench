"""POSIX user setup via the application CLI, with a disposable HOME and fake clients."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.dev import user_check as dev_user_check, user_profile as dev_user_profile
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.name == 'posix' and os.getuid() != 0, 'unprivileged POSIX only')
class UserActivation(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / 'home $ with spaces'
        self.home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PATH='/bin:/usr/bin', clear=True))
        attempts = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(list(attempts), []))
        self.enterContext(patch.object(dev_user_check, '_SEARCH', str(root)))
        self.profile = self.home / '.profile'
        self.marker = self.home / dev_user_profile.MARKER
        self.apt = self.home / dev_user_profile.TARGETS['apt']
        self.args = ['--tool', 'apt', '--port', '8899', '--shell-profile', 'profile']

    def cli(self, action, *options, code=0):
        output = io.StringIO()
        with redirect_stdout(output):
            status = __main__.main(['dev-clients', 'setup', action, '--scope', 'user', '--json', *options])
        self.assertEqual(status, code, output.getvalue())
        return json.loads(output.getvalue())

    def apply(self, args):
        plan = self.cli('plan', *args)
        self.cli('apply', *args, '--confirm', '--revision', plan['revision'])
        return plan

    def test_all_tools_and_new_shell(self):
        root = self.home.parent
        compose = root / 'compose.json'
        compose.write_text(json.dumps({
            'services': {'egress': {'labels': {'proxy-workbench.local/docker-proxy': 'enabled'},
                                    'expose': [8899], 'networks': ['isolated']}},
            'networks': {'isolated': {'internal': True}},
        }))
        project = ['--project', str(root)]
        args = ['--tool', 'all', *self.args[2:], *project, '--base-compose', str(compose),
                '--service', 'egress', '--network', 'isolated']
        original = b'# retained\r\nexport CUSTOM=unchanged'
        self.profile.write_bytes(original)
        self.profile.chmod(0o640)
        plan = self.cli('plan', *args)
        self.assertEqual(list(self.home.iterdir()), [self.profile])
        self.assertEqual(self.profile.read_bytes(), original)
        self.assertEqual(plan['shell_profile']['file'], '~/.profile')
        self.assertNotIn('CUSTOM', json.dumps(plan))
        self.assertEqual(len(plan['tools']), 6)
        self.cli('apply', *args, '--confirm', '--revision', plan['revision'])
        self.assertNotIn('CUSTOM', self.marker.read_text())
        self.assertEqual(self.profile.read_bytes(), original + b'\n' + plan['shell_profile']['settings'].encode())
        self.assertIsNone(os.getenv('APT_CONFIG'))
        self.assertIsNone(os.getenv('DOCKER_CONFIG'))
        self.assertFalse(self.cli('check', *project, '--tool', 'apt', '--confirm', code=1)['executed'])

        # Source only this synthetic file. Confirm the settings reach a child of a fresh shell.
        def exported(**overrides):
            command = '. "$HOME/.profile" && . "$HOME/.profile" && /usr/bin/env'
            result = subprocess.run(['/bin/sh', '-eu', '-c', command], env=dict(os.environ, **overrides),
                                    cwd=root, capture_output=True, check=True, text=True)
            return dict(line.split('=', 1) for line in result.stdout.splitlines())

        env = exported()
        self.assertEqual(env['CUSTOM'], 'unchanged')
        self.assertEqual(env['APT_CONFIG'], str(self.apt))
        self.assertEqual(env['DOCKER_CONFIG'], str(self.home / '.proxy-workbench-docker'))
        self.assertEqual(exported(APT_CONFIG='')['APT_CONFIG'], '')
        self.assertEqual(exported(DOCKER_CONFIG='other')['DOCKER_CONFIG'], 'other')
        for name, script in {
            'apt-config': '[ "$1" = dump ] && /bin/cat "$APT_CONFIG"',
            'docker': '[ "$1" = --version ] && [ -f "$DOCKER_CONFIG/config.json" ] && echo "Docker version fixture"',
        }.items():
            path = root / name
            path.write_text('#!/bin/sh\n[ -z "${CUSTOM+x}" ] || exit 1\n' + script + '\n')
            path.chmod(0o700)
        with patch.dict(os.environ, env):
            status = self.cli('status', *project)
            self.assertEqual([i['session'] for i in status['preview'] if 'session' in i], ['active', 'active'])
            for name in ('apt', 'docker'):
                check = self.cli('check', *project, '--tool', name, '--confirm')
                self.assertEqual(check['state'], 'checked')
                self.assertFalse(check['connectivity_verified'])
        self.cli('restore', '--confirm')
        self.assertEqual(self.profile.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(self.profile.stat().st_mode), 0o640)
        self.assertFalse(self.marker.exists())
        for path in dev_user_profile.TARGETS.values():
            self.assertFalse((self.home / path).exists())

    def test_opt_in_and_revision(self):
        manual = self.args[:4]
        plan = self.cli('plan', *manual)
        self.assertNotIn('shell_profile', plan)
        self.assertIn('APT_CONFIG', plan['preview'][0]['activation'])
        self.cli('apply', *self.args, '--revision', plan['revision'], '--confirm', code=1)
        rev = self.cli('plan', *self.args)['revision']
        self.cli('apply', *self.args[:-1], 'bashrc', '--revision', rev, '--confirm', code=1)
        self.assertEqual(list(self.home.iterdir()), [])
        self.apply(manual)
        self.assertFalse(self.profile.exists())
        self.assertEqual(json.loads(self.marker.read_text())['schema'], 1)
        self.cli('restore', '--confirm')
        self.cli('plan', '--tool', 'git', *self.args[2:], code=2)
        for name in ('profile', 'bashrc', 'zshrc'):
            plan = self.apply([*self.args[:-1], name])
            self.assertNotIn('DOCKER_CONFIG', plan['shell_profile']['settings'])
            self.assertTrue((self.home / ('.' + name)).is_file())
            self.cli('restore', '--confirm')
            self.assertEqual(list(self.home.iterdir()), [])

    def test_conflicts_preflight_before_any_write(self):
        with patch.dict(os.environ, APT_CONFIG=''):
            self.cli('plan', *self.args, code=1)
        for raw in (b'export APT_CONFIG=other\n', b'# >>> proxy-workbench dev-clients setup >>>\n', b'other\\'):
            self.profile.write_bytes(raw)
            self.cli('plan', *self.args, code=1)
            self.assertEqual(self.profile.read_bytes(), raw)
        self.profile.unlink()
        self.profile.symlink_to(self.home / 'elsewhere')
        self.cli('plan', *self.args, code=1)
        self.profile.unlink()
        rev = self.cli('plan', *self.args)['revision']
        self.profile.write_bytes(b'# edited after preview\n')
        self.cli('apply', *self.args, '--revision', rev, '--confirm', code=1)
        self.assertEqual(list(self.home.iterdir()), [self.profile])
        self.apply(self.args)
        with self.assertRaises(dev_user_profile.Conflict):
            dev_user_profile.manage('restore', desktop=True, confirm=True)
        with patch.dict(os.environ, APT_CONFIG='other'):
            result = self.cli('check', '--confirm', code=1)
            self.assertEqual(result['checks'][0]['result'], 'conflict')
            self.assertFalse(result['executed'])
        saved = self.profile.read_bytes()
        self.profile.write_bytes(saved + b'# unrelated edit\n')
        self.cli('status', code=1)
        self.cli('restore', '--confirm', code=1)
        self.cli('restore', '--recover', '--confirm', code=1)
        self.assertTrue(self.apt.exists())
        self.assertEqual(self.profile.read_bytes(), saved + b'# unrelated edit\n')
        self.profile.write_bytes(saved)
        self.cli('restore', '--confirm')
        self.assertEqual(self.profile.read_bytes(), b'# edited after preview\n')

    def test_recover_after_interrupted_apply_and_reject_wrong_path(self):
        original_change = dev_user_profile._change

        def interrupt(home, path, old, new):
            if path == '.profile':
                raise OSError
            original_change(home, path, old, new)

        rev = self.cli('plan', *self.args)['revision']
        with patch.object(dev_user_profile, '_change', interrupt):
            self.cli('apply', *self.args, '--revision', rev, '--confirm', code=1)
        self.assertEqual(list(self.home.iterdir()), [self.marker])
        raw = self.marker.read_bytes()
        journal = json.loads(raw)
        journal['shell']['path'] = '../other'
        self.marker.write_text(json.dumps(journal))
        self.cli('restore', '--confirm', '--recover', code=1)
        self.marker.write_bytes(raw)
        self.cli('restore', '--confirm', '--recover')
        self.assertEqual(list(self.home.iterdir()), [])
