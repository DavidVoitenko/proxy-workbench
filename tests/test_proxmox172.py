"""Run the real deploy CLI and guest switch against a temporary, simulated CT."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from integrations.proxmox import deploy


class Interrupted(BaseException):
    """Leave the guest's files and manager exactly where the helper stopped."""


@unittest.skipUnless(os.name == 'posix', 'Debian guest emulator')
class ManagedRecovery(unittest.TestCase):
    def setUp(self):
        from integrations.proxmox import guest
        self.guest = guest
        self.enterContext(patch.object(deploy.subprocess, 'run', side_effect=AssertionError('unexpected process')))
        self.enterContext(patch.object(deploy, 'pct', self.pct))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        runtime = self.base / 'runtime'
        runtime.mkdir(mode=0o700)
        self.enterContext(patch.object(guest, 'BASE', self.base))
        self.enterContext(patch.object(guest, 'RUNTIME', runtime))
        self.enterContext(patch.object(Path, 'is_socket', return_value=True))
        self.enterContext(patch.object(guest, 'run'))  # No interpreter or package operations.
        self.enterContext(patch.object(guest, 'control', self.control))
        self.enterContext(patch.object(guest, 'ready', lambda digest, pid: digest == self.running and pid == 21))
        self.enterContext(patch.object(guest, 'wait_ready', self.wait_ready))
        self.candidate = runtime / 'proxy-workbench.candidate'
        self.bundle = self.base / 'bundle'
        self.bundle.write_bytes(b'pre-staged test release')
        self.old = 'a' * 64
        self.new = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        self.running, self.enabled = self.old, False
        for digest in (self.old, self.new):
            release = self.base / 'releases' / digest
            release.parent.mkdir(mode=0o700, exist_ok=True)
            release.mkdir(mode=0o700)
            (release / '.version').write_text('3.2')
        guest.publish(self.old)
        self.unit = guest.unit_file(True)
        self.data = self.base / 'data'
        self.data.mkdir(mode=0o700)
        (self.data / 'settings').write_text('keep')
        self.commands = []

    def pct(self, command, ct, *args):
        self.assertEqual(ct, '105')
        if command == 'config':
            return 'ostype: debian\nunprivileged: 1'
        if command == 'status':
            return 'status: running'
        if command == 'push':
            self.assertEqual(Path(args[0]), self.bundle)
            return ''
        self.assertEqual(command, 'exec')
        if args[1] == '/usr/bin/loginctl':
            self.assertEqual(args[2:], ('enable-linger', 'proxy-workbench'))
            return ''
        self.assertEqual(args[1:4], ('/usr/sbin/runuser', '-u', 'proxy-workbench'))
        self.assertEqual(args[-4], Path(self.guest.__file__).read_text())
        action, digest, name = args[-3:]
        return json.dumps(self.guest.dispatch(action, digest, self.base / Path(name).name))

    def control(self, command, *args):
        if command == 'show':
            state = 'active' if self.running else 'inactive'
            enabled = 'enabled' if self.enabled else 'disabled'
            return (f'FragmentPath={self.unit}\nDropInPaths=\nUnitFileState={enabled}\n'
                    f'ActiveState={state}\nMainPID={21 if self.running else 0}')
        if command == 'daemon-reload':
            return
        self.assertEqual(args, (self.guest.UNIT,))
        self.commands.append(command)
        if command == 'restart':
            self.assertEqual(self.candidate.read_text(), f'PWB_RELEASE=releases/{self.new}\n')
            self.candidate.unlink()
            self.running = self.new
            (self.data / 'work').write_text('new work')
        elif command == 'stop':
            self.running = None
        elif command == 'start':
            self.assertFalse(self.candidate.exists())
            self.running = self.guest.current_digest()
        elif command in ('enable', 'disable'):
            self.enabled = command == 'enable'
        else:
            self.fail(command)

    def wait_ready(self, unit, digest):
        self.assertEqual(self.running, digest)

    def cli(self, action='deploy', code=0):
        args = [action, '--ctid', '105', '--apply']
        if action != 'status':
            args.extend(['--sha256', self.new])
        if action == 'deploy':
            args.extend(['--bundle', str(self.bundle)])
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(deploy.main(args), code, output.getvalue())
        return json.loads(output.getvalue())

    def interrupt_after_switch(self):
        publish = self.guest.publish

        def interrupted(digest):
            publish(digest)
            raise Interrupted

        with patch.object(self.guest, 'publish', interrupted), self.assertRaises(Interrupted):
            self.cli()
        self.assertEqual(self.guest.current_digest(), self.new)
        self.assertTrue(self.enabled)

    def test_interrupted_switch_restores_before_next_deploy(self):
        self.interrupt_after_switch()
        self.assertTrue(self.cli('status')['recovery_pending'])
        self.assertEqual(self.running, self.new)
        self.assertEqual(self.cli('disable', 1)['status'], 'refused')
        self.assertEqual(self.cli(code=1), dict(status='restored', previous=self.old, current=self.old,
                                                enabled=False, ready=True, requested=self.new, deployed=False,
                                                candidate=self.new, failure='pending'))
        self.assertEqual(self.commands, ['restart', 'enable', 'stop', 'disable', 'start'])
        self.assertEqual((self.data / 'settings').read_text(), 'keep')
        self.assertEqual((self.data / 'work').read_text(), 'new work')
        self.assertEqual(self.unit.read_text(), self.guest.SERVICE)
        self.assertNotIn('recovery_pending', self.cli('status'))
        self.assertEqual(self.cli()['current'], self.new)
        self.assertNotIn('recovery_pending', self.cli('status'))

    def test_bad_release_restores_running_service_then_accepts_fixed_bundle(self):
        broken = self.new
        self.enabled = True

        def wait(unit, digest):
            self.wait_ready(unit, digest)
            if digest == broken:
                raise TimeoutError('private guest error')

        with patch.object(self.guest, 'wait_ready', wait):
            self.assertEqual(self.cli(code=1), dict(status='restored', previous=self.old, current=self.old,
                                                    enabled=True, ready=True, requested=broken, deployed=False,
                                                    candidate=broken, failure='readiness'))
            self.assertEqual(self.commands, ['restart', 'stop', 'start'])
            self.assertEqual(self.cli('status')['current'], self.old)
            self.assertFalse((self.base / '.deploy.pending').exists())
            self.assertFalse(self.candidate.exists())
            self.bundle.write_bytes(b'corrected release')
            self.new = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
            release = self.base / 'releases' / self.new
            release.mkdir(mode=0o700)
            (release / '.version').write_text('3.3')
            self.assertEqual(self.cli(), dict(status='active', previous=self.old, current=self.new,
                                              enabled=True, ready=True, requested=self.new, deployed=True))
        self.assertEqual(self.running, self.new)
        self.assertEqual((self.data / 'settings').read_text(), 'keep')

    def test_recovery_only_identifies_interrupted_candidate_without_staging_requested_release(self):
        self.interrupt_after_switch()
        interrupted = self.new
        self.bundle.write_bytes(b'not staged yet')
        self.new = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        with patch.object(self.guest, 'prepare', wraps=self.guest.prepare) as prepare:
            result = self.cli(code=1)
            prepare.assert_called_once_with(self.old)
        self.assertEqual(result['status'], 'restored')
        self.assertEqual(result['candidate'], interrupted)
        self.assertEqual(result['requested'], self.new)
        self.assertFalse(result['deployed'])
        self.assertEqual(self.running, self.old)

    def test_failed_first_start_clears_candidate_without_selecting_a_release(self):
        self.running = None
        (self.base / 'current').unlink()

        def fail_start(cmd, *args):
            if cmd == 'restart':
                raise OSError('cannot start')
            return self.control(cmd, *args)

        with patch.object(self.guest, 'control', fail_start):
            result = self.cli(code=1)
        self.assertEqual(result, dict(status='restored', current=None, previous=None, enabled=False,
                                      ready=False, requested=self.new, deployed=False,
                                      candidate=self.new, failure='start'))
        self.assertFalse(self.candidate.exists())
        self.assertFalse(self.commands)

    def test_failed_activation_after_publish_restores_pointer_and_autostart(self):
        publish = self.guest.publish

        def fail_activation(digest):
            publish(digest)
            if digest == self.new:
                raise OSError('activation failed after switching')

        with patch.object(self.guest, 'publish', fail_activation):
            result = self.cli(code=1)
        self.assertEqual(result['status'], 'restored')
        self.assertFalse(result['deployed'])
        self.assertEqual(result['failure'], 'activation')
        self.assertEqual(self.guest.current_digest(), self.old)
        self.assertEqual(self.running, self.old)
        self.assertFalse(self.enabled)

    def test_deploy_requires_exact_active_ready_enabled_release_without_pending_recovery(self):
        active = dict(status='active', previous=self.old, current=self.new, ready=True, enabled=True)
        for change in (dict(current=self.old), dict(ready=False), dict(enabled=False),
                       dict(status='activating'), dict(recovery_pending=True)):
            with self.subTest(change=change), patch.object(self.guest, 'managed', return_value=active | change):
                result = self.cli(code=1)
                self.assertEqual(result, active | change | dict(requested=self.new, deployed=False))

    def test_stopped_but_enabled_stays_stopped(self):
        self.running, self.enabled = None, True
        self.interrupt_after_switch()
        result = self.cli(code=1)
        self.assertEqual(result['status'], 'restored')
        self.assertEqual(result['current'], self.old)
        self.assertTrue(result['enabled'])
        self.assertIsNone(self.running)
        self.assertEqual(self.commands, ['restart', 'stop'])

    def test_interrupted_before_restart_clears_only_known_candidate(self):
        def interrupt(cmd, *args):
            if cmd == 'restart':
                raise Interrupted
            return self.control(cmd, *args)

        with patch.object(self.guest, 'control', interrupt), self.assertRaises(Interrupted):
            self.cli()
        record = self.candidate.read_bytes()
        self.candidate.write_bytes(b'unknown selection')
        self.assertEqual(self.cli(code=1)['status'], 'recovery_failed')
        self.assertEqual(self.candidate.read_bytes(), b'unknown selection')
        self.candidate.write_bytes(record)
        self.assertEqual(self.cli(code=1)['status'], 'restored')
        self.assertFalse(self.candidate.exists())
        self.assertFalse(self.commands)

    def test_failure_during_rollback_keeps_record_for_retry(self):
        with patch.object(self.guest, 'wait_ready', side_effect=TimeoutError):
            result = self.cli(code=1)
        self.assertEqual(result['status'], 'recovery_failed')
        self.assertTrue(result['recovery_pending'])
        self.assertFalse(result['deployed'])
        self.assertEqual(result['failure'], 'readiness')
        self.assertEqual(self.cli(code=1)['status'], 'restored')
        self.assertEqual(self.running, self.old)
        self.assertEqual(self.commands, ['restart', 'stop', 'start'])

    def test_unrelated_current_is_preserved(self):
        self.interrupt_after_switch()
        self.guest.publish('b' * 64)
        self.assertEqual(self.cli(code=1)['status'], 'refused')
        self.assertEqual(self.guest.current_digest(), 'b' * 64)
        self.assertEqual(self.commands, ['restart', 'enable'])
