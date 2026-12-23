"""One host receipt through the public CLI and a disposable read-only worker."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import host as ssh_host, host_worker as ssh_host_worker
from tests.vpn.ssh import test_savedhost235 as saved


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class HostClosure(unittest.TestCase):
    setUp = saved.SavedHost.setUp
    save = saved.SavedHost.save
    cli = saved.SavedHost.cli
    approve = saved.SavedHost.approve
    process = saved.SavedHost.process

    def disconnect(self, lines=(b'ready\n', b''), rc=255, manual_profile=False, extra=b''):
        if manual_profile:
            self.args[2:4] = self.manual
        self.launch_review = self.approve()
        proc = self.process()
        proc.stdout.readline.side_effect = lines
        proc.stdout.read.return_value = extra
        proc.wait.return_value = rc
        output, error = io.StringIO(), io.StringIO()
        with patch.object(ssh_host, '_check_subscription'), redirect_stdout(output), redirect_stderr(error):
            self.assertEqual(__main__.main([*self.args, *self.launch_review]), 2)
        self.assertEqual(json.loads(error.getvalue()), {'code': 'cleanup_unconfirmed'})
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(events[-1]['state'], 'cleanup_unconfirmed')
        self.assertIs(events[-1]['cleanup_confirmed'], False)
        self.receipt = events[-1]['receipt']
        self.assertTrue(all(x['receipt'] == self.receipt for x in events))
        self.session = self.receipt.split('.')[1]
        settings = json.loads(proc.stdin.write.call_args_list[0].args[0])
        self.assertEqual(settings['session'], self.session)
        for key in ('path', 'tcp', 'quic', 'body'):
            self.assertNotIn(settings[key], output.getvalue())
        self.args = [*self.args[:self.args.index('--tls-name')], '--data', str(self.base),
                     '--check-closure', self.receipt]
        self.spawn.reset_mock()
        self.spawn.side_effect = AssertionError('no implicit recovery')
        return events

    def inspect(self):
        preview = self.cli()
        self.assertTrue(preview['read_only'])
        self.assertEqual((preview['action'], preview['session']), ('check_closure', self.session))
        return ['--confirm-owner', '--confirm-check', '--confirm', preview['confirm']]

    def response(self, *, status=0, line=None, extra=b''):
        proc = self.process()
        proc.kill = Mock()
        proc.stdout.readline.side_effect = None
        proc.stdout.readline.return_value = line if line is not None else f'closed {self.session}\n'.encode()
        proc.stdout.read.return_value = extra
        proc.wait.return_value = status
        return proc

    def test_disconnect_then_only_one_read_only_command(self):
        before = self.bookmarks.path.read_bytes()
        self.assertEqual(len(self.disconnect()), 2)
        self.file.unlink()  # No archive or installed client required.
        options = self.inspect()
        self.spawn.assert_not_called()
        proc = self.response()
        result = self.cli(*options)
        self.assertEqual(result, dict(state='closed', session=self.session, cleanup_confirmed=True,
                                      read_only=True, system_routes=False))
        self.spawn.assert_called_once()
        cmd = self.spawn.call_args.args
        self.assertIn('StrictHostKeyChecking=yes', cmd)
        self.assertEqual(shlex.split(cmd[-1]), ['exec', '/usr/bin/python3', '-I', '-B', '-u', '-c',
                                              ssh_host_worker.CHECK_CLOSURE])
        self.assertNotIn(self.session, str(cmd))
        proc.stdin.write.assert_called_once_with(self.session.encode())
        self.assertEqual(self.bookmarks.path.read_bytes(), before)

    def test_trailing_output_invalidates_the_original_acknowledgement(self):
        self.disconnect((b'ready\n', b'closed\n'), rc=0, extra=b'!')
        self.inspect()
        self.spawn.assert_not_called()

    def test_missing_ready_does_not_hide_lost_closure(self):
        self.assertEqual(len(self.disconnect((b'',))), 1)
        self.assertFalse((self.base / 'profiles').exists())
        self.inspect()
        self.spawn.assert_not_called()

    def test_dedicated_inspection_approval_and_exact_saved_scope(self):
        self.disconnect()
        options = self.inspect()
        for flag in options[:2]:
            self.assertEqual(self.cli(*(v for v in options if v != flag), expected=2)['code'],
                             'confirmation_required')
        self.assertEqual(self.cli(*options[:-1], self.launch_review[1], expected=2)['code'], 'review_changed')
        for flags in (['--check-nodes'], ['--confirm-deploy'], ['--confirm-credentials'],
                      ['--check-closure', self.receipt], ['--output', str(self.base)], ['--port', '12345']):
            self.assertEqual(self.cli(*flags, expected=2)['code'], 'invalid_arguments')
        self.args[-1] = self.receipt[:-1] + ('a' if self.receipt[-1] != 'a' else 'b')
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_receipt')
        self.args[-1] = self.receipt
        self.save(user='other')
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_receipt')
        self.bookmarks.forget('files')
        self.assertEqual(self.cli(*options, expected=2)['code'], 'profile_not_saved')
        self.spawn.assert_not_called()

    def test_manual_profile_and_pin_must_match(self):
        self.disconnect(manual_profile=True)
        options = self.inspect()
        for flag, value in [('--server', '93.184.216.36'), ('--ssh-port', '2223'), ('--user', 'other')]:
            self.assertEqual(self.cli(flag, value, expected=2)['code'], 'invalid_receipt')
        self.host.write_bytes(b'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_receipt')
        self.assertEqual(self.cli(*options, expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()

    def test_neither_a_wrong_session_nor_a_partial_reply_is_evidence(self):
        self.disconnect((b'ready\n', b'closed\n'), rc=255)
        options = self.inspect()
        for invalid in [dict(status=255), dict(line=b''), dict(line=b'closed\n'),
                        dict(line=b'closed other\n'), dict(extra=b'!')]:
            self.response(**invalid)
            self.assertEqual(self.cli(*options, expected=2)['code'], 'cleanup_unconfirmed')

    def test_changed_profile_while_opening_check_sends_nothing(self):
        self.disconnect()
        options = self.inspect()
        proc = self.response()

        async def revoke(*args, **kwargs):
            self.bookmarks.forget('files')
            return proc

        self.spawn.side_effect = revoke
        self.assertEqual(self.cli(*options, expected=2)['code'], 'review_changed')
        proc.stdin.write.assert_not_called()
        proc.kill.assert_called_once()


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class ReadOnlyWorker(unittest.TestCase):
    def test_exact_empty_private_marker_and_absent_workspace_required(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = home / '.proxy-workbench-host'
        root.mkdir(mode=0o700)
        session = 'a' * 32
        folder = root / ('session-' + session)
        marker = root / ('.closed-' + session)
        other = root / ('session-' + 'b' * 32)
        other.mkdir()
        (other / 'decoy').write_bytes(b'untouched')

        def check(value=session, expected=False):
            # Exercise the fixed command on macOS too with the Linux gate emulated.
            command = "import sys; sys.platform = 'linux'\n" + ssh_host_worker.CHECK_CLOSURE
            proc = subprocess.run([sys.executable, '-I', '-B', '-c', command], input=value.encode(),
                                  capture_output=True, env={'HOME': str(home)}, timeout=5)
            self.assertEqual(proc.returncode, 0 if expected else 1, proc.stderr)
            self.assertEqual(proc.stdout, f'closed {session}\n'.encode() if expected else b'')

        check()
        marker.touch(mode=0o600)
        check(expected=True)
        check('../' + session)
        check('b' * 32)
        folder.symlink_to(root / 'missing')
        check()
        self.assertTrue(folder.is_symlink())
        folder.unlink()
        marker.chmod(0o644)
        check()
        marker.chmod(0o600)
        marker.write_bytes(b'not empty')
        check()
        self.assertEqual(marker.read_bytes(), b'not empty')
        marker.unlink()
        marker.symlink_to(other / 'decoy')
        check()
        self.assertEqual((other / 'decoy').read_bytes(), b'untouched')
