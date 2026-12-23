"""Static project profiles. Neither a client nor a project script is run."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import profile as dev_profile


@unittest.skipUnless(os.name == 'posix', 'POSIX project profiles')
class BuildToolProfileTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / 'home'
        self.home.mkdir()
        self.project = self.base / 'project with spaces'
        self.project.mkdir()
        self.profile = self.base / 'settings'
        self.env = {name: os.environ[name] for name in ('PYTHONPATH', 'WORKBENCH_TEST_OFFLINE_LOG')
                    if name in os.environ}
        self.env.update(HOME=str(self.home), TMPDIR=str(self.base), PATH=str(self.home),
                        PYTHONDONTWRITEBYTECODE='1', GRADLE_USER_HOME=str(self.home / 'cache'),
                        PYTHONPATH=os.pathsep.join((str(Path(__file__).resolve().parents[3]),
                                                   self.env.get('PYTHONPATH', ''))))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))

    def cli(self, command, *args, success=True):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'dev-clients', command,
                                 '--directory', str(self.profile), '--project', str(self.project),
                                 '--json', *args], env=self.env, cwd=self.home, text=True,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.assertNotIn('private-marker', result.stdout + result.stderr)
        if success:
            return json.loads(result.stdout)

    def test_create_verify_plan_and_remove_from_separate_processes(self):
        self.cli('project-create', '--port', '9999', success=False)
        self.assertFalse(self.profile.exists())
        self.cli('project-create', '--port', '9999', '--confirm')
        apt = self.profile / 'apt.conf'
        gradle = self.profile / 'gradle.properties'
        self.assertEqual(apt.read_text().splitlines(), [
            'Acquire::http::Proxy "http://127.0.0.1:9999";',
            'Acquire::https::Proxy "http://127.0.0.1:9999";'])
        self.assertEqual(gradle.read_text().splitlines(), [
            'systemProp.http.proxyHost=127.0.0.1', 'systemProp.http.proxyPort=9999',
            'systemProp.https.proxyHost=127.0.0.1', 'systemProp.https.proxyPort=9999'])
        for path in self.profile.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(str(self.project), path.read_text())
        self.assertFalse(self.cli('project-check')['executed'])
        for tool, target, flag in (('apt', 'hello', 'Acquire::https::Proxy=http://127.0.0.1:9999'),
                                   ('gradle', 'build', '-Dhttps.proxyPort=9999')):
            preview = self.cli('project', '--tool', tool, '--target', target)
            self.assertIn(flag, preview['argv'])
            self.assertFalse(preview['executed'])
        self.cli('project-rollback', success=False)
        self.assertTrue(self.profile.exists())
        self.assertTrue(self.cli('project-rollback', '--confirm')['removed'])
        self.assertFalse(self.profile.exists())
        self.assertFalse(list(self.home.iterdir()))
        self.assertFalse(list(self.project.iterdir()))

    def manage(self, action, kind='project', root=None):
        return dev_profile.manage(action, root or self.profile, self.project, confirm=True,
                                  port=8899, kind=kind)

    def test_tampering_and_path_replacement_block_check_and_removal(self):
        self.manage('create')
        config = self.profile / 'apt.conf'
        saved = config.read_bytes()
        config.write_bytes(b'private-marker')
        self.cli('project-check', success=False)
        self.cli('project', '--tool', 'apt', '--target', 'hello', success=False)
        self.cli('project-rollback', '--confirm', success=False)
        self.assertEqual(config.read_bytes(), b'private-marker')
        config.write_bytes(saved)
        self.project.rename(self.base / 'moved')
        self.project.mkdir()
        with self.assertRaises(ValueError):
            self.manage('rollback')
        self.assertTrue(config.exists())

    def test_links_and_cross_profile_access_are_refused(self):
        self.manage('create')
        with self.assertRaises((OSError, ValueError)):
            self.manage('rollback', 'developer')
        with self.assertRaises(ValueError):
            self.manage('create', 'developer', self.profile / 'nested')
        with self.assertRaises(ValueError):
            self.manage('create', root=self.home / 'cache')
        other = self.base / 'other'
        self.manage('create', 'developer', other)
        for action in ('check', 'rollback'):
            with self.assertRaises((OSError, ValueError)):
                self.manage(action, root=other)
        self.assertTrue((other / 'gitconfig').exists())
        with self.assertRaises(ValueError):
            self.manage('create', root=other / 'nested')
        config = self.profile / 'gradle.properties'
        saved = self.base / 'saved'
        config.rename(saved)
        for link in (config.hardlink_to, config.symlink_to):
            link(saved)
            with self.assertRaises((OSError, ValueError)):
                self.manage('rollback')
            config.unlink()
        self.assertTrue(saved.exists())
        self.assertTrue((self.profile / 'apt.conf').exists())
