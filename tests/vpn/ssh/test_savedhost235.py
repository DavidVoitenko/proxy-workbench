"""Saved temporary host via the public CLI with disposable files and simulated SSH."""
from contextlib import redirect_stdout
import base64
import hashlib
import io
import json
import os
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import (
    host as ssh_host, port as ssh_port, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from tests.vpn.ssh import test_host232 as manual


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX owner')
class SavedHost(unittest.TestCase):
    cli = manual.HostReview.cli
    approve = manual.HostReview.approve

    def setUp(self):
        manual.HostReview.setUp(self)
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(self.base))))
        self.root = self.base / '.proxy-workbench-ssh'
        self.root.mkdir(mode=0o700)
        self.folder = self.root / 'files'
        self.folder.mkdir(mode=0o700)
        self.identity = self.identity.rename(self.folder / 'identity')
        self.host = self.host.rename(self.folder / 'host.pub')
        self.profile = self.folder / 'profile.json'
        self.spec = dict(server='93.184.216.34', user='test', ssh_port=2222, seconds=75,
                         allow='service.example.test=93.184.216.35:443')
        self.bookmarks = ssh_port_saved.Bookmarks(self.base)
        self.save()
        self.args = ['ssh-port', 'host', '--saved', 'files', *manual.extra(self.base)]
        self.manual = ['--server', self.spec['server'], '--user', self.spec['user'], '--ssh-port', '2222',
                       '--seconds', '75', '--identity', str(self.identity), '--server-key', str(self.host),
                       '--allow', self.spec['allow']]

    def save(self, **updates):
        self.profile.write_text(json.dumps(dict(self.spec, **updates)))
        self.profile.chmod(0o600)
        self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))

    def test_preview_requires_one_exact_saved_profile(self):
        info = self.cli()
        self.assertEqual(info['profile'], 'files')
        for key, value in self.spec.items():
            self.assertEqual(info['destination' if key == 'allow' else key], value)
        self.assertEqual(info['host_fingerprint'], ssh_port_panel._read('files')[1]['fingerprint'])
        for flag, value in zip(self.manual[::2], self.manual[1::2]):
            with self.subTest(flag=flag):
                self.assertEqual(self.cli(flag, value, expected=2)['code'], 'invalid_arguments')
        for extra in (['--saved', 'files'], ['--saved', 'other'], ['other'], ['--seconds', '600'],
                      ['--ssh-port', '22']):
            self.cli(*extra, expected=2)
        self.args[3] = '../files'
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_arguments')
        self.args[3] = 'files'
        self.bookmarks.forget('files')
        self.assertEqual(self.cli(expected=2)['code'], 'profile_not_saved')
        self.spawn.assert_not_called()

    def test_host_approval_separate_from_forwarding_manual_and_other_bookmark(self):
        shutil.copytree(self.folder, self.root / 'other')
        self.bookmarks.save('other', ssh_port_saved.binding(*ssh_port_panel._read('other')))
        approved = self.approve()
        for flag in approved[2:]:
            self.assertEqual(self.cli(*[v for v in approved if v != flag], expected=2)['code'],
                             'confirmation_required')
        ticket = ssh_port_panel._read('files')[1]['review']
        self.assertEqual(self.cli('--confirm', ticket, *approved[2:], expected=2)['code'], 'review_changed')
        self.args[3] = 'other'
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.args[2:4] = self.manual
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        regular = self.approve()
        self.args = ['ssh-port', 'host', '--saved', 'files', *manual.extra(self.base)]
        self.assertEqual(self.cli(*regular, expected=2)['code'], 'review_changed')
        with patch.object(ssh_host.time, 'time', return_value=int(approved[1].split('.')[1]) + 300):
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_expired')
        self.spawn.assert_not_called()

    def test_refuse_profile_drift_even_after_desktop_resaves(self):
        for path in (self.profile, self.host, self.identity, self.file, self.bookmarks.path):
            with self.subTest(file=path.name):
                approved = self.approve()
                shutil.copy2(path, self.base / 'replacement')
                (self.base / 'replacement').replace(path)
                self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
                if path.parent == self.folder:
                    self.assertEqual(self.cli(expected=2)['code'], 'review_changed')
                    self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
                    self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        approved = self.approve()
        self.save(user='other')
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()

    def test_no_extended_lifetime_or_additional_service(self):
        for change in (dict(seconds=29), dict(seconds=3601), dict(ssh_port=18443),
                       dict(allow='93.184.216.35:443'), dict(allow='site.example.test=93.184.216.35:8443'),
                       dict(allow='site.example.test=93.184.216.34:443')):
            with self.subTest(change=change):
                self.save(**change)
                self.cli(expected=2)
        self.spawn.assert_not_called()

    def test_changed_host_pin_needs_desktop_save_and_new_host_review(self):
        first = self.cli()
        approved = self.approve()
        self.host.write_bytes(b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32)))
        self.assertEqual(self.cli(expected=2)['code'], 'review_changed')
        self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        self.assertNotEqual(first['host_fingerprint'], self.cli()['host_fingerprint'])
        self.spawn.assert_not_called()

    def process(self):
        proc = SimpleNamespace(returncode=None, stdin=Mock(), stdout=AsyncMock(), wait=AsyncMock(return_value=0))
        proc.stdin.drain = AsyncMock()
        proc.stdout.readline.side_effect = [b'ready\n', b'closed\n']
        self.spawn.side_effect = None
        self.spawn.return_value = proc
        return proc

    def test_session_uses_reviewed_login_and_closes_without_changing_bookmark(self):
        before = self.bookmarks.path.read_bytes()
        proc = self.process()
        output = io.StringIO()
        approved = self.approve()
        with patch.object(ssh_host, '_check_subscription') as check, redirect_stdout(output):
            self.assertEqual(__main__.main([*self.args, *approved]), 0)
        cmd = self.spawn.call_args.args
        self.assertIn('StrictHostKeyChecking=yes', cmd)
        self.assertEqual(cmd[-2], self.spec['server'])
        self.assertEqual(cmd[cmd.index('-p') + 1], '2222')
        self.assertEqual(cmd[cmd.index('-i') + 1], str(self.identity))
        self.assertEqual(cmd[cmd.index('-l') + 1], self.spec['user'])
        settings, name = check.await_args.args
        self.assertEqual(name, 'node.example.test')
        self.assertEqual(settings['site'] + '=' + settings['destination'] + ':443', self.spec['allow'])
        self.assertEqual(settings['seconds'], self.spec['seconds'])
        self.assertEqual([json.loads(line)['state'] for line in output.getvalue().splitlines()], ['serving', 'closed'])
        self.assertTrue((self.base / 'profiles' / 'nodes.conf').is_file())
        self.assertEqual(before, self.bookmarks.path.read_bytes())
        proc.stdin.close.assert_called_once()

    def test_revoked_during_launch_or_subscription_check(self):
        approved = self.approve()
        proc = self.process()

        async def revoke(*args, **kwargs):
            self.bookmarks.forget('files')
            return proc

        self.spawn.side_effect = revoke
        self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        proc.stdin.write.assert_not_called()
        proc.stdin.close.assert_called_once()
        self.save()
        proc = self.process()
        with patch.object(ssh_host, '_check_subscription', side_effect=revoke):
            self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'review_changed')
        proc.stdin.close.assert_called_once()
        self.assertFalse((self.base / 'profiles').exists())

    def test_changed_identity_interrupts_archive_transfer(self):
        raw = b'x' * (256 * 1024 + 1)
        self.file.write_bytes(raw)
        self.enterContext(patch.object(ssh_host.ssh_host_worker, 'ARCHIVES',
                                       {'arm64': (len(raw), hashlib.sha256(raw).hexdigest())}))
        proc = self.process()
        proc.stdin.drain.side_effect = lambda: self.identity.chmod(0o400)
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'review_changed')
        self.assertEqual(proc.stdin.write.call_count, 2)  # Settings and one incomplete chunk.
        proc.stdin.close.assert_called_once()
        self.assertFalse((self.base / 'profiles').exists())
