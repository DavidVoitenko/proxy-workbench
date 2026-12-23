"""Public host CLI with a disposable saved profile and simulated SSH processes."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import host as ssh_host, host_worker as ssh_host_worker, port_saved as ssh_port_saved
from tests.vpn.ssh import test_host_closure159 as single


# Run the approved CLI in a separate process. Exit after the last upload
# chunk, before the first acknowledgement, stdout event or finally block.
_CRASH = """
import hashlib, json, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from proxy_workbench import __main__; from proxy_workbench.vpn.ssh import host as ssh_host, host_worker as ssh_host_worker

base, argv = json.load(sys.stdin)
tempfile.tempdir = base
raw = (Path(base) / 'release.tar.gz').read_bytes()
ssh_host_worker.ARCHIVES = {'arm64': (len(raw), hashlib.sha256(raw).hexdigest())}
proc = SimpleNamespace(stdin=Mock(), stdout=AsyncMock(), returncode=None)
proc.stdin.drain = AsyncMock()
def crash():
    settings, blob = [call.args[0] for call in proc.stdin.write.call_args_list]
    assert blob == raw
    assert json.loads(settings)['session'] in (Path(base) / 'ssh-host-demo.json').read_text()
    os._exit(79)
proc.stdout.readline.side_effect = crash
with patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=base)), patch('os.access', return_value=True), \\
     patch.object(ssh_host.asyncio, 'create_subprocess_exec', return_value=proc):
    sys.exit(__main__.main(argv))
"""


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class HostJournal(unittest.TestCase):
    save = single.HostClosure.save
    cli = single.HostClosure.cli
    approve = single.HostClosure.approve
    process = single.HostClosure.process
    response = single.HostClosure.response

    def setUp(self):
        single.HostClosure.setUp(self)
        self.launch = [*self.args, '--journal', 'demo']
        self.check = [*self.args[:4], '--data', str(self.base), '--check-journal', 'demo']
        self.path = self.base / 'ssh-host-demo.json'
        self.args = self.launch

    def lost(self):
        self.args = self.launch
        self.launch_review = self.approve()
        proc = self.process()
        proc.stdout.readline.side_effect = [b'']
        proc.wait.return_value = 255
        self.assertEqual(self.cli(*self.launch_review, expected=2)['code'], 'cleanup_unconfirmed')
        settings = json.loads(proc.stdin.write.call_args_list[0].args[0])
        self.session = settings['session']
        data = self.path.read_text()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        for key in ('server', 'site', 'destination', 'path', 'quic', 'tcp', 'authority', 'body'):
            self.assertNotIn(settings[key], data)
        for secret in ('PRIVATE KEY', str(self.identity), self.launch_review[1], 'invite', 'ssh-ed25519', 'files'):
            self.assertNotIn(secret, data)
        self.spawn.reset_mock()
        self.spawn.side_effect = AssertionError('unexpected SSH')
        self.args = self.check
        return self.session

    def review(self, *pending):
        before = self.spawn.call_count
        self.args = self.check
        info = self.cli()
        self.assertEqual(self.spawn.call_count, before)
        self.assertTrue(info['read_only'])
        self.assertEqual((info['action'], info['profile'], info['journal']), ('check_journal', 'files', 'demo'))
        self.assertEqual(info['check_rows'], list(pending))
        self.assertNotIn('hc1.', str(info))
        if pending:
            return ['--confirm-owner', '--confirm-check', '--confirm', info['confirm']]
        self.assertTrue(info['cleanup_confirmed'])
        self.assertNotIn('confirm', info)

    def report(self, approval, status):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(__main__.main([*self.check, *approval]), status, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(report['journal'], 'demo')
        self.assertNotIn('retry', report)
        self.assertNotIn('hc1.', str(report))
        return report

    def test_process_loss_before_first_reply_then_recovery_without_launch_files(self):
        before = self.bookmarks.path.read_bytes()
        args = [*self.launch, *self.approve()]
        self.assertFalse(list(self.base.glob('ssh-host-*')))
        child = subprocess.run([sys.executable, '-B', '-c', _CRASH], capture_output=True,
                               input=json.dumps([str(self.base), args]).encode(), timeout=20)
        self.assertEqual((child.returncode, child.stdout), (79, b''), child.stderr)
        self.assertFalse((self.base / 'profiles').exists())
        self.file.unlink()
        approved = self.review(1)
        self.session = self.cli()['rows'][0]['session']
        proc = self.response()
        result = self.report(approved, 0)
        self.assertTrue(result['cleanup_confirmed'])
        proc.stdin.write.assert_called_once_with(self.session.encode())
        self.assertEqual(shlex.split(self.spawn.call_args.args[-1]),
                         ['exec', '/usr/bin/python3', '-I', '-B', '-u', '-c', ssh_host_worker.CHECK_CLOSURE])
        self.review()
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.spawn.assert_called_once()
        self.assertEqual(before, self.bookmarks.path.read_bytes())

    def test_normal_close_and_lost_acknowledgements_resume_only_remaining(self):
        self.lost()
        self.args = self.launch
        self.process()
        with patch.object(ssh_host, '_check_subscription'), redirect_stdout(io.StringIO()):
            self.assertEqual(__main__.main([*self.launch, *self.approve()]), 0)
        self.launch[self.launch.index('--output') + 1] = str(self.base / 'new')
        third = self.lost()
        approved = self.review(1, 3)
        first = self.cli()['rows'][0]['session']
        self.spawn.side_effect = [self.response(line=f'closed {first}\n'.encode()), KeyboardInterrupt()]
        interrupted = self.report(approved, 130)
        self.assertEqual([row['state'] for row in interrupted['rows']], ['closed', 'closed', 'unconfirmed'])
        fresh = self.review(3)
        self.response(line=b'')
        self.assertFalse(self.report(fresh, 2)['cleanup_confirmed'])
        self.assertEqual(self.cli(*fresh, expected=2)['code'], 'review_changed')
        final = self.response()
        self.report(self.review(3), 0)
        final.stdin.write.assert_called_once_with(third.encode())
        self.review()
        self.assertEqual(self.spawn.call_count, 4)

    def test_preview_binding_and_confirmation(self):
        self.assertEqual(self.cli()['journal_row'], 1)
        approved = self.approve()
        self.assertEqual(self.cli(*approved[:-1], expected=2)['code'], 'confirmation_required')
        self.assertFalse(list(self.base.glob('ssh-host-*')))
        self.args = self.launch[:-2]
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.args = [*self.args, '--journal', 'another']
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.args = self.check
        self.assertEqual(self.cli(expected=2)['code'], 'journal_missing')
        self.lost()
        fresh = self.review(1)
        for flag in fresh[:2]:
            self.assertEqual(self.cli(*(v for v in fresh if v != flag), expected=2)['code'], 'confirmation_required')
        self.assertEqual(self.cli(*fresh[:-1], self.launch_review[1], expected=2)['code'], 'review_changed')
        for options in (['--check-closures', str(self.path)], ['--retry-unconfirmed', 'x'],
                        ['--check-closure', 'x'], ['--check-journal', 'demo'], ['--journal', 'demo'],
                        ['--confirm-credentials'], ['--confirm-deploy'], ['--check-nodes'], ['--sing-box']):
            self.assertEqual(self.cli(*options, expected=2)['code'], 'invalid_arguments')
        self.args = [*self.check[:2], *self.manual, *self.check[4:]]
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_arguments')
        self.args = self.launch
        self.assertEqual(self.cli(*self.launch_review, expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()

    def test_wrong_profile_forged_status_or_insecure_file_refused(self):
        self.lost()
        original = self.path.read_bytes()
        for bad in (original.replace(b'unconfirmed', b'closed'), original[:-1], original + b'{}', b'{}'):
            self.path.write_bytes(bad)
            self.cli(expected=2)
        self.path.write_bytes(original)
        self.path.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'ssh_storage')
        self.path.chmod(0o600)
        other = self.base / 'ssh-host-other.json'
        other.hardlink_to(self.path)
        self.cli(expected=2)
        other.unlink()
        shutil.copy2(self.path, other)
        self.args = [*self.check[:-1], 'other']
        self.assertEqual(self.cli(expected=2)['code'], 'journal_changed')
        self.args = self.check
        self.path.unlink()
        self.path.symlink_to(other)
        self.cli(expected=2)
        self.path.unlink()
        other.rename(self.path)
        self.save(user='another')
        self.assertEqual(self.cli(expected=2)['code'], 'journal_changed')
        self.args = self.launch
        self.assertEqual(self.cli(expected=2)['code'], 'journal_changed')
        self.assertEqual(self.path.read_bytes(), original)
        self.spawn.assert_not_called()

    def test_storage_errors_do_not_start_or_overwrite_previous_receipts(self):
        self.lost()
        before = self.path.read_bytes()
        self.args = self.launch
        approval = self.approve()
        with patch.object(ssh_port_saved.os, 'replace', side_effect=OSError):
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
        self.assertEqual(before, self.path.read_bytes())
        self.review(1)
        self.args = self.launch
        with patch.object(ssh_port_saved.os, 'fsync', side_effect=[None, OSError]):
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
        self.review(1, 2)
        self.spawn.assert_not_called()

    def test_busy_or_replaced_journal_stops_checks(self):
        import fcntl

        self.lost()
        approval = self.review(1)
        with self.path.with_suffix('.lock').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'journal_busy')
        self.spawn.assert_not_called()
        proc = self.response()

        async def change(*args, **kwargs):
            self.path.write_bytes(b'{}')
            return proc

        self.spawn.side_effect = change
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        proc.stdin.write.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b'{}')

    def test_limit_never_discards_unconfirmed_sessions(self):
        for _ in range(8):
            self.lost()
        self.review(*range(1, 9))
        before = self.path.read_bytes()
        self.args = self.launch
        self.assertEqual(self.cli(expected=2)['code'], 'journal_full')
        self.assertEqual(before, self.path.read_bytes())
        self.spawn.assert_not_called()

    def test_interrupted_status_write_leaves_last_committed_snapshot(self):
        self.lost()
        self.lost()
        approved = self.review(1, 2)
        first = self.cli()['rows'][0]['session']
        self.spawn.side_effect = [self.response(line=f'closed {first}\n'.encode()), self.response()]
        replace = os.replace
        count = 0

        def interrupt(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 3:  # Approval, first successful check, second successful check.
                raise OSError
            return replace(*args, **kwargs)

        with patch.object(ssh_port_saved.os, 'replace', side_effect=interrupt):
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'ssh_storage')
        self.review(2)
        self.response()
        self.report(self.review(2), 0)
        self.review()
        self.assertEqual(self.spawn.call_count, 3)
