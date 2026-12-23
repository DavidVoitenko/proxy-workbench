"""Exercise the real application in an isolated, relocatable source tree."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]


@unittest.skipUnless(os.name == 'posix', 'Linux launcher requires POSIX permissions')
class LinuxPortableTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='portable check ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.home = self.work / 'original home'
        self.home.mkdir()
        self.app = self.work / 'Proxy Workbench'
        (self.app / 'packaging').mkdir(parents=True)
        shutil.copyfile(ROOT / 'packaging/linux_portable.py', self.app / 'packaging/linux_portable.py')
        (self.app / 'proxy_workbench').symlink_to(ROOT / 'proxy_workbench', target_is_directory=True)
        self.data = self.app / 'portable/data'

    def launch(self, *args, expected=0, cwd=None):
        env = os.environ.copy()
        for key in ('HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME',
                    'PROXY_WORKBENCH_DATA', 'PROXY_WORKBENCH_CACHE', 'PROXY_WORKBENCH_LOGS'):
            env[key] = str(self.home)
        result = subprocess.run([sys.executable, str(self.app / 'packaging/linux_portable.py'), *args],
                                env=env, cwd=cwd or self.work, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertNotIn('Traceback', result.stderr)
        return result

    def test_paths_and_cli_in_a_moved_folder(self):
        report = json.loads(self.launch('--print-paths').stdout)
        for key, path in (('data', self.data), ('cache', self.data / 'cache'), ('logs', self.data / 'logs')):
            self.assertEqual(report['layout'][key], str(path))
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
        self.launch('profile', 'list')
        database = self.data / 'proxies.sqlite3'
        self.assertGreater(database.stat().st_size, 0)
        inode = database.stat().st_ino
        self.app = self.app.rename(self.work / 'moved program')
        self.launch('profile', 'list')
        self.assertEqual((self.app / 'portable/data/proxies.sqlite3').stat().st_ino, inode)
        self.assertFalse(self.data.exists())

    def test_required_profile_path_after_move_and_change_of_cwd(self):
        from proxy_workbench.vpn.sharing.usage import DeviceUsageStore

        self.launch('profile', 'list', cwd=self.app)
        DeviceUsageStore(self.data)  # summary requires an existing store
        self.app = self.app.rename(self.work / 'Moved Proxy Workbench')
        data = self.app / 'portable/data'
        elsewhere = self.work / 'other directory'
        elsewhere.mkdir()
        relative = os.path.relpath(data, elsewhere)
        report = self.launch('home-metrics', '--data', relative, cwd=elsewhere)
        self.assertIn('state', json.loads(report.stdout))
        usage = self.launch('device-usage', '--data=' + str(data), '--json', 'summary', cwd=elsewhere)
        self.assertTrue(json.loads(usage.stdout)['ok'])
        self.assertTrue((data / 'proxies.sqlite3').is_file())
        self.assertFalse(self.data.exists())
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_refuses_linked_data_and_database(self):
        self.data.parent.mkdir(mode=0o700)
        self.data.symlink_to(self.home, target_is_directory=True)
        self.launch('--print-paths', expected=2)
        self.data.unlink()
        self.data.mkdir(mode=0o700)
        (self.data / 'proxies.sqlite3').symlink_to(self.home / 'outside.db')
        self.launch('profile', 'list', expected=2)

    def test_refuses_read_only_and_non_directory(self):
        self.data.parent.mkdir(mode=0o700)
        self.data.mkdir(mode=0o700)
        self.data.chmod(0o500)
        try:
            self.launch('--print-paths', expected=2)
        finally:
            self.data.chmod(0o700)
        (self.data / 'cache').write_text('keep')
        self.launch('--print-paths', expected=2)
        self.assertEqual((self.data / 'cache').read_text(), 'keep')

    def test_refuses_redirects_before_creating_data(self):
        alias = self.work / 'alias'
        alias.symlink_to(self.data, target_is_directory=True)
        for args in (('--data',), ('--data=',), ('--data', str(alias)),
                     ('home-metrics', '--data', str(self.data), '--data=' + str(self.home)),
                     ('home-metrics', '--data', str(self.data), '--data=' + str(self.data)),
                     ('--data', str(self.home)), ('profile', 'list', '--dat=' + str(self.home)),
                     ('--portable',), ('--autostart', 'on')):
            with self.subTest(args=args):
                self.launch(*args, expected=2)
        self.assertFalse(self.data.parent.exists())
