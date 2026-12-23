"""Fake pct and guest commands only. No package installation or system changes."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from integrations.proxmox import deploy
from proxy_workbench.delivery import portable_wheels
from tests.support.offline_guard import offline_network
from tests.delivery.test_portable_wheels import wheel


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(os.name == 'posix', 'Debian guest emulator')
class PortableContainer(unittest.TestCase):
    def setUp(self):
        from integrations.proxmox import guest
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base = self.home / 'guest'
        self.base.mkdir(mode=0o700)
        self.guest = guest
        self.enterContext(patch.object(guest, 'BASE', self.base))
        self.enterContext(patch.object(guest, 'sys', type('Debian', (), dict(implementation=sys.implementation,
                                                                           platform='linux'))))
        self.enterContext(patch.object(guest.platform, 'machine', return_value='x86_64'))
        self.calls, self.commands = [], []
        self.enterContext(patch.object(guest, 'run', self.fake_command))
        self.enterContext(patch.object(deploy, 'pct', self.pct))
        self.enterContext(patch.object(deploy.subprocess, 'run', side_effect=AssertionError('unexpected process')))
        self.config = 'ostype: debian\nunprivileged: 1'
        self.fail = False
        self.kit = self.home / 'kit'
        self.kit.mkdir()
        dep = wheel(self.kit, 'synthetic')
        roots = self.kit / 'requirements.txt'
        roots.write_text('synthetic==1.0\n')
        self.lock = self.kit / 'requirements.lock'
        self.lock.write_text(f'# Proxy Workbench offline wheels 1\n# target {sys.implementation.cache_tag}-linux-x86_64\n'
                             f'# roots-sha256 {sha(roots)}\n# {dep.name}\nsynthetic==1.0 --hash=sha256:{sha(dep)}\n')
        self.app = self.home / 'proxy_workbench-3.2.0b5-py3-none-any.whl'
        with zipfile.ZipFile(self.app, 'w') as archive:
            archive.write(portable_wheels.__file__, 'proxy_workbench/delivery/portable_wheels.py')

    def fake_command(self, *args):
        self.commands.append(tuple(map(str, args)))
        if 'install' in args:
            for flag in ('--no-index', '--no-deps', '--only-binary=:all:', '--isolated'):
                self.assertIn(flag, args)
            if self.fail:
                raise OSError('synthetic install failure')

    def pct(self, command, ct, *args, foreground=False):
        self.assertEqual(ct, '105')
        self.calls.append(command)
        if command == 'config':
            return self.config
        if command == 'status':
            return 'status: running'
        if command == 'push':
            self.assertEqual(args[2:], ('--user', 'proxy-workbench', '--perms', '0600'))
            shutil.copyfile(args[0], self.base / Path(args[1]).name)
            return ''
        self.assertEqual(command, 'exec')
        self.assertEqual(args[:9], ('--', '/usr/sbin/runuser', '-u', 'proxy-workbench', '--',
                                   '/usr/bin/python3', '-I', '-B', '-c'))
        self.assertEqual(args[9], Path(self.guest.__file__).read_text())
        action, digest, name = args[10:]
        self.assertEqual(foreground, action == 'serve')
        return json.dumps(self.guest.activate(action, digest, self.base / Path(name).name))

    def cli(self, *args, expected=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            rc = deploy.main(list(map(str, args)))
        self.assertEqual(rc, expected, log.getvalue())
        return json.loads(log.getvalue())

    def build(self, name, expected=0):
        path = self.home / name
        report = self.cli('build', '--wheel', self.app, '--app-sha256', sha(self.app), '--kit', self.kit,
                          '--lock-sha256', sha(self.lock), '--output', path, expected=expected)
        if expected == 0:
            self.assertEqual(sha(path), report['sha256'])
        return path

    def test_preview_install_replay_upgrade_failure_and_repeatable_rollback(self):
        first = self.build('first.zip')
        self.assertEqual(sha(first), sha(self.build('again.zip')))
        args = ('install', '--ctid', '105', '--bundle', first, '--sha256', sha(first))
        self.assertEqual(self.cli(*args)['status'], 'preview')
        self.assertFalse(self.calls)
        self.assertEqual(self.cli(*args, '--apply')['status'], 'activated')
        data = self.base / 'data' / 'fixture.txt'
        data.write_text('saved user data')
        self.assertEqual(self.cli(*args, '--apply')['status'], 'unchanged')
        self.assertEqual(sum('install' in row for row in self.commands), 1)
        self.app = self.app.rename(self.app.with_name(self.app.name.replace('b5', 'b6')))
        second = self.build('second.zip')
        update = ('install', '--ctid', '105', '--bundle', second, '--sha256', sha(second), '--apply')
        self.fail = True
        self.cli(*update, expected=1)
        self.assertEqual((self.base / 'current').resolve().name, sha(first))
        self.fail = False
        self.assertEqual(self.cli(*update)['previous'], sha(first))
        rollback = ('rollback', '--ctid', '105', '--sha256', sha(first), '--apply')
        self.assertEqual(self.cli(*rollback)['previous'], sha(second))
        self.assertEqual(self.cli(*rollback)['status'], 'unchanged')
        self.assertEqual(data.read_text(), 'saved user data')
        self.assertEqual(stat.S_IMODE(data.parent.stat().st_mode), 0o700)

    def test_explicit_foreground_command_pins_release_directory_and_loopback(self):
        first = self.build('first.zip')
        self.cli('install', '--ctid', '105', '--bundle', first, '--sha256', sha(first), '--apply')
        args = ('serve', '--ctid', '105', '--sha256')
        with patch.object(os, 'execve') as execute:
            self.cli(*args, sha(first))
            self.cli(*args, '0' * 64, '--apply', expected=1)
            execute.assert_not_called()
            self.cli(*args, sha(first), '--apply')
            executable, argv, env = execute.call_args.args
            self.assertEqual(executable, str(self.base / 'releases' / sha(first) / 'bin/python'))
            self.assertEqual(argv[-6:], ['--data', str(self.base / 'data'), '--host', '127.0.0.1', '--port', '8765'])
            self.assertEqual(env['PIP_NO_INDEX'], '1')

    def test_refuse_privileged_mount_or_wrong_hash_before_upload(self):
        path = self.build('one.zip')
        args = ('install', '--ctid', '105', '--bundle', path, '--apply', '--sha256')
        self.cli(*args, '0' * 64, expected=1)
        self.assertEqual(self.calls, [])
        for bad in ('ostype: debian\nunprivileged: 0', self.config + '\nmp0: /fixture', 'ostype: other\nunprivileged: 1'):
            self.config = bad
            self.cli(*args, sha(path), expected=1)
        self.assertNotIn('push', self.calls)
        self.assertNotIn('exec', self.calls)

    def test_darwin_or_modified_wheels_are_not_packaged(self):
        original = self.lock.read_bytes()
        self.lock.write_bytes(original.replace(b'linux-x86_64', b'darwin-arm64'))
        self.assertFalse(self.build('wrong.zip', expected=1).exists())
        self.lock.write_bytes(original)
        next(self.kit.glob('*.whl')).write_bytes(b'changed')
        self.assertFalse(self.build('tampered.zip', expected=1).exists())
