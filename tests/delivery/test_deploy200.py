"""Offline Proxmox CLI through the guest journal and release directories."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from integrations.proxmox import deploy
from proxy_workbench.delivery import portable_wheels
from tests.delivery.test_portable_wheels import wheel


class LostConnection(BaseException):
    """Stop the guest helper without entering its normal error handler."""


@unittest.skipUnless(os.name == 'posix', 'guest needs flock')
class Deployment(unittest.TestCase):
    def setUp(self):
        from integrations.proxmox import guest
        self.guest = guest
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base = self.root / 'guest'
        runtime = self.root / 'runtime'
        runtime.mkdir(mode=0o700)
        self.candidate = runtime / 'proxy-workbench.candidate'
        self.running, self.enabled, self.broken = None, False, None
        self.calls, self.events = [], []
        self.enterContext(patch.object(guest, 'BASE', self.base))
        self.enterContext(patch.object(guest, 'RUNTIME', runtime))
        self.enterContext(patch.object(Path, 'is_socket', return_value=True))
        for module in (guest, portable_wheels):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(implementation=sys.implementation,
                                                                         platform='linux')))
            target = SimpleNamespace(machine=lambda: 'x86_64', python_version=platform.python_version)
            self.enterContext(patch.object(module, 'platform', target))
        self.enterContext(patch.object(guest, 'ready', self.ready))
        self.enterContext(patch.object(guest, 'time', SimpleNamespace(monotonic=iter(range(10000)).__next__,
                                                                     sleep=lambda delay: None)))
        self.enterContext(patch.object(subprocess, 'run', self.process))
        self.kit = self.root / 'kit'
        self.kit.mkdir()
        dep = wheel(self.kit, 'synthetic')
        roots = self.kit / 'requirements.txt'
        roots.write_text('synthetic==1.0\n')
        self.lock = self.kit / 'requirements.lock'
        self.lock.write_text(f'# Proxy Workbench offline wheels 1\n# target {sys.implementation.cache_tag}-linux-x86_64\n'
                             f'# roots-sha256 {self.sha(roots)}\n# {dep.name}\nsynthetic==1.0 --hash=sha256:{self.sha(dep)}\n')
        self.first = self.build('1.0')
        self.second = self.build('2.0')

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def cli(self, *args, code=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            rc = deploy.main(list(map(str, args)))
        self.assertEqual(rc, code, log.getvalue())
        return json.loads(log.getvalue())

    def build(self, version):
        app = self.root / f'proxy_workbench-{version}-py3-none-any.whl'
        with zipfile.ZipFile(app, 'w') as archive:
            archive.write(portable_wheels.__file__, 'proxy_workbench/delivery/portable_wheels.py')
        bundle = self.root / (version + '.zip')
        report = self.cli('build', '--wheel', app, '--app-sha256', self.sha(app), '--kit', self.kit,
                          '--lock-sha256', self.sha(self.lock), '--output', bundle)
        bundle.rename(self.root / report['sha256'])
        return report['sha256']

    def process(self, argv, **kwargs):
        # Emulate only the external programs. Never launch pct, systemd, venv or pip.
        if argv[0] == '/usr/sbin/pct':
            output = self.pct(*argv[1:])
        elif argv[0] == '/usr/bin/systemctl':
            self.assertEqual(argv[1:3], ['--user', '--no-pager'])
            output = self.systemctl(argv[3])
        else:
            self.assertEqual(kwargs['cwd'], self.base)
            self.assertEqual(kwargs['env']['PIP_NO_INDEX'], '1')
            if '--kit' in argv:
                self.assertTrue(portable_wheels.verify(argv[-3], argv[-1])['ok'])
            elif 'install' in argv:
                self.assertIn('--no-index', argv)
            else:
                self.assertTrue('venv' in argv or 'check' in argv or '-c' in argv)
            output = ''
        return subprocess.CompletedProcess(argv, 0, stdout=output)

    def pct(self, command, ct, *args):
        self.assertEqual(ct, '105')
        self.calls.append(command)
        if command == 'config':
            return 'ostype: debian\nunprivileged: 1'
        if command == 'status':
            return 'status: running'
        if command == 'push':
            self.assertEqual(args[2:], ('--user', deploy.USER, '--perms', '0600'))
            self.assertEqual(Path(args[1]).parent, Path(deploy.BASE))
            shutil.copyfile(args[0], self.base / Path(args[1]).name)
            return ''
        self.assertEqual(command, 'exec')
        if args[-1] == deploy.CREATE_USER:
            self.base.mkdir(mode=0o700)
            return ''
        if args[1] == '/usr/bin/loginctl':
            self.assertEqual(args[2:], ('enable-linger', deploy.USER))
            return ''
        self.assertEqual(args[:9], ('--', '/usr/sbin/runuser', '-u', deploy.USER, '--',
                                    '/usr/bin/python3', '-I', '-B', '-c'))
        self.assertEqual(args[9], Path(self.guest.__file__).read_text())
        action, digest, argument = args[10:]
        source = Path(argument)
        if action == 'stage':
            source = self.base / source.name
        try:
            return json.dumps(self.guest.dispatch(action, digest, source))
        finally:
            if action == 'stage':
                source.unlink()

    def ready(self, digest, pid):
        return pid == 21 and self.running == digest and digest != self.broken

    def systemctl(self, command):
        if command == 'show':
            state = 'active' if self.running else 'inactive'
            enabled = 'enabled' if self.enabled else 'disabled'
            return (f'FragmentPath={self.guest.unit_file(False)}\nDropInPaths=\nUnitFileState={enabled}\n'
                    f'ActiveState={state}\nMainPID={21 if self.running else 0}')
        if command == 'daemon-reload':
            return ''
        self.events.append(command)
        if command == 'restart':
            self.running = self.candidate.read_text().strip().split('/')[1]
            self.candidate.unlink()
        elif command == 'start':
            self.running = self.guest.current_digest()
        elif command == 'stop':
            self.running = None
        elif command in ('enable', 'disable'):
            self.enabled = command == 'enable'
        else:
            self.fail(command)
        return ''

    def apply(self, action, digest, *args, code=0):
        return self.cli(action, '--ctid', '105', '--sha256', digest, *args, '--apply', code=code)

    def install(self, digest, *flags):
        result = self.apply('deploy', digest, '--bundle', self.root / digest, *flags)
        self.assertTrue(result['deployed'])
        self.assertEqual(self.running, digest)

    def interrupt(self, digest, operation, *args):
        publish = self.guest.publish

        def disconnect(release):
            publish(release)
            raise LostConnection

        with patch.object(self.guest, 'publish', disconnect), self.assertRaises(LostConnection):
            operation(*args)
        state = self.cli('status', '--ctid', '105', '--apply')
        self.assertTrue(state['recovery_pending'])
        self.assertEqual(state['candidate'], digest)

    def test_interrupted_first_install_and_upgrade_recover_without_upload(self):
        self.interrupt(self.first, self.install, self.first, '--create-user')
        self.assertEqual(self.apply('recover', self.second, code=1)['status'], 'refused')
        result = self.apply('recover', self.first)
        self.assertTrue(result['recovered'])
        self.assertIsNone(self.guest.current_digest())
        self.assertFalse(self.running or self.enabled)
        self.install(self.first)
        self.interrupt(self.second, self.install, self.second)
        (self.root / self.second).unlink()
        self.broken = self.first
        failed = self.apply('recover', self.second, code=1)
        self.assertTrue(failed['recovery_pending'])
        self.assertFalse(failed['recovered'])
        self.broken = None
        self.assertTrue(self.apply('recover', self.second)['recovered'])
        self.assertEqual(self.running, self.first)
        self.assertTrue(self.enabled)
        self.assertEqual(self.apply('recover', self.second, code=1)['status'], 'refused')
        self.assertEqual(self.calls.count('push'), 3)

    def test_interrupted_rollback_requires_recovery_before_retry(self):
        self.install(self.first, '--create-user')
        self.install(self.second)
        args = ('rollback', self.first, '--from-sha256', self.second)
        self.interrupt(self.first, self.apply, *args)
        self.assertEqual(self.apply(*args, code=1)['status'], 'refused')
        self.assertEqual(self.apply('recover', self.first)['current'], self.second)
        self.assertEqual(self.running, self.second)
        result = self.apply(*args)
        self.assertTrue(result['rolled_back'] and result['enabled'])
        self.assertEqual(self.running, self.first)
        self.assertEqual(self.calls.count('push'), 2)

    def test_live_rollback_refusal_failed_trial_and_idempotent_retry(self):
        args = ('--from-sha256', self.second)
        plan = self.cli('rollback', '--ctid', '105', '--sha256', self.first, *args)
        self.assertEqual(plan['from_sha256'], self.second)
        self.apply('rollback', self.first, '--from-sha256', '', code=1)
        self.assertFalse(self.calls)
        self.install(self.first, '--create-user')
        data = self.base / 'data/settings'
        data.write_text('saved')
        self.install(self.second)
        self.apply('disable', self.second)
        self.events.clear()
        self.apply('rollback', self.first, '--from-sha256', '0' * 64, code=1)
        self.apply('rollback', '0' * 64, *args, code=1)
        self.assertFalse(self.events)
        self.broken = self.first
        result = self.apply('rollback', self.first, *args, code=1)
        self.assertFalse(result['rolled_back'])
        self.assertEqual(result['status'], 'restored')
        self.assertEqual(result['failure'], 'readiness')
        self.assertEqual(self.running, self.second)
        self.assertEqual(self.events, ['restart', 'stop', 'start'])
        self.broken = None
        for _ in range(2):
            report = self.apply('rollback', self.first, *args)
            self.assertTrue(report['rolled_back'] and report['ready'])
            self.assertFalse(report['enabled'])
            self.assertEqual(self.running, self.first)
        self.assertEqual(self.events, ['restart', 'stop', 'start', 'restart'])
        self.assertEqual(self.calls.count('push'), 2)
        self.assertEqual(data.read_text(), 'saved')
        self.apply('stop', self.first)
        self.apply('rollback', self.second, '--from-sha256', self.first, code=1)
        self.assertIsNone(self.running)
        self.assertEqual(self.guest.current_digest(), self.first)
