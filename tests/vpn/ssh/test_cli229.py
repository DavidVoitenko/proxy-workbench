"""Read saved SSH progress through the CLI, using only disposable local profiles."""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base import maintenance
from proxy_workbench.vpn.ssh import (
    port as ssh_port, port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from tests.vpn.ssh import test_ssh221 as progress
from tests.vpn.ssh import test_sshbatch212 as fixture


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Status(unittest.TestCase):
    call = fixture.Batch.call
    approve = progress.Progress.approve

    def setUp(self):
        progress.Progress.setUp(self)
        self.status = [*self.names, '--status', 'morning']
        self.addCleanup(self.command.assert_not_called)

    def start_batch(self, *, exact=False, last='deadline'):
        def measure(review, bookmarks, guard):
            name = review.selection[0]
            if name == 'web':
                return {'profile': name, 'result': last}
            passed = name == 'files'
            return {'profile': name, 'result': 'passed' if passed else 'blocked', 'checked_at': 100,
                    'status': 200 if passed else 403, 'bytes': 10, 'ms': 2}

        with patch.object(ssh_port_batch, '_measure', measure):
            self.approve([*self.start, '--workers', '1'] + (['--exact'] if exact else []))

    def test_local_status_without_tickets_writes_or_openssh(self):
        self.start_batch()
        self.path.with_suffix('.lock').unlink()

        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.home.rglob('*') if p.is_file()}

        before = snapshot()
        with (
            patch.object(ssh_port.secrets, 'token_hex', side_effect=AssertionError),
            patch.object(os, 'access', return_value=False),
            patch.object(ssh_port_saved, 'write_private', side_effect=AssertionError),
            patch.object(maintenance, 'exclusive_lock', side_effect=AssertionError),
            patch.object(ssh_port_batch, 'measure_all', side_effect=AssertionError),
        ):
            row = self.call(self.status)
        self.assertEqual(snapshot(), before)
        self.assertEqual(row, {
            'state': 'status', 'exact': False, 'completed': 1, 'remaining': 2, 'resumable': True,
            'profiles': [{'profile': 'files', 'action': 'previously_passed', 'checked_at': 100},
                         {'profile': 'archive', 'action': 'check'}, {'profile': 'web', 'action': 'check'}],
        })
        self.assertEqual([r['action'] for r in self.call(self.resume)['profiles']],
                         [r['action'] for r in row['profiles']])

    def test_exact_counts_and_completed_failure(self):
        self.start_batch(exact=True)
        resume = [*self.resume, '--exact']
        token = self.call(resume)['confirm']
        self.assertEqual(self.call(self.status, 2)['code'], 'checkpoint_changed')
        status = [*self.status, '--exact']
        report = self.call(status)
        self.assertEqual((report['completed'], report['remaining'], report['resumable']), (2, 1, True))
        self.assertEqual([r['action'] for r in report['profiles']], ['reuse', 'reuse', 'check'])
        self.assertEqual(report['profiles'][1], {
            'profile': 'archive', 'action': 'reuse',
            'previous': {'result': 'blocked', 'checked_at': 100, 'status': 403, 'bytes': 10, 'ms': 2},
        })
        with patch.object(ssh_port_batch, '_measure', return_value={'profile': 'web', 'result': 'ssh_closed'}):
            self.approve(resume, token=token)
        report = self.call(status)
        self.assertEqual(report['profiles'][2]['previous'], {'result': 'ssh_closed'})
        self.assertEqual(report['code'], 'checkpoint_complete')
        self.assertEqual((report['completed'], report['remaining'], report['resumable']), (3, 0, False))
        self.assertEqual(self.call(resume, 2)['code'], 'checkpoint_complete')

    def test_cleanup_pending_shows_recorded_slots_but_blocks_resume(self):
        self.start_batch(last='cleanup_unconfirmed')
        report = self.call(self.status)
        self.assertFalse(report['resumable'])
        self.assertEqual(report['code'], 'cleanup_unconfirmed')
        self.assertEqual([p['action'] for p in report['profiles']], ['previously_passed', 'blocked', 'blocked'])
        self.assertEqual(self.call(self.resume, 2)['code'], 'cleanup_unconfirmed')

    def test_status_rejects_approval_or_run_options_and_missing_files(self):
        for extra in (['--confirm-owner'], ['--confirm', 'secret'], ['--confirm-owner', '--confirm', 'secret'],
                      ['--checkpoint', 'another'], ['--resume', 'morning'], ['--workers', '1'],
                      ['--deadline', '60'], ['--quote', 'ignored.json']):
            self.assertEqual(self.call([*self.status, *extra], 2), {'code': 'invalid_arguments'})
        self.assertEqual(self.call([*self.names, '--status', '../bad'], 2), {'code': 'invalid_arguments'})
        self.assertEqual(self.call(self.status, 2), {'code': 'checkpoint_missing'})
        self.assertEqual(list(self.home.glob('ssh-batch-*')), [])

    def test_rebind_every_slot_including_resaved_passes(self):
        self.start_batch()
        self.assertEqual(self.call([*reversed(self.names), '--status', 'morning'], 2), {'code': 'checkpoint_changed'})
        source = self.root / 'archive' / 'identity'
        (self.root / 'files' / 'identity').write_bytes(source.read_bytes())
        self.assertEqual(self.call(self.status, 2)['results'][0]['result'], 'review_changed')
        self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files')))
        self.assertEqual(self.call(self.status, 2), {'code': 'checkpoint_changed'})
        self.bookmarks.forget('files')
        self.assertEqual(self.call(self.status, 2)['results'][0]['result'], 'profile_not_saved')

    def test_tampering_permissions_and_symlinks(self):
        self.start_batch(exact=True)
        status = [*self.status, '--exact']
        state = json.loads(self.path.read_text())
        state['outcomes'][0]['bytes'] += 1
        self.path.write_text(json.dumps(state))
        self.assertEqual(self.call(status, 2), {'code': 'checkpoint_changed'})
        self.path.chmod(0o644)
        self.assertEqual(self.call(status, 2), {'code': 'ssh_storage'})
        self.path.unlink()
        self.path.symlink_to(self.bookmarks.path)
        self.assertEqual(self.call(status, 2), {'code': 'ssh_storage'})

    def test_simulated_windows_reads_same_binding_without_an_executable(self):
        from proxy_workbench.vpn.ssh import port_windows as ssh_port_windows
        from tests.vpn.ssh.test_sshdesktop198 import _windows

        for name in self.names:
            path = self.root / name / 'host.pub'
            path.write_bytes(b'93.184.216.34 ' + path.read_bytes())
        platform = SimpleNamespace(platform='win32')

        def session(*, checkpoint_only=False):
            ctx = _windows(self.root)
            if checkpoint_only:
                del ctx.enter_result.exe
            return ctx

        with (patch.object(ssh_port_windows, 'session', session),
              patch.object(ssh_port_panel, 'sys', platform),
              patch.object(ssh_port_batch, 'sys', platform)):
            for name in self.names:
                with session() as windows:
                    self.bookmarks.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name, windows=windows)))
            self.start_batch(exact=True)
            self.assertEqual(self.call([*self.status, '--exact'])['remaining'], 1)
