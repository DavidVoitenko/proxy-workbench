"""Saved SSH batch progress via the normal CLI, disposable profiles and local TLS."""

import json
import os
import signal
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import maintenance
from proxy_workbench.vpn.ssh import (
    port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.ssh import test_sshbatch212 as fixture


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Progress(unittest.TestCase):
    call = fixture.Batch.call

    def setUp(self):
        fixture.Batch.setUp(self)
        self.start = [*self.names, '--checkpoint', 'morning']
        self.resume = [*self.names, '--resume', 'morning']
        self.path = self.home / 'ssh-batch-morning.json'

    def approve(self, args, expected=1, token=None):
        token = token or self.call(args)['confirm']
        return self.call([*args, '--confirm-owner', '--confirm', token], expected)

    def partial(self):
        def measure(review, bookmarks, guard):
            guard()
            name = review.selection[0]
            if name == self.names[0]:
                return {'profile': name, 'result': 'passed', 'checked_at': 100, 'status': 200, 'bytes': 1, 'ms': 1}
            return {'profile': name, 'result': 'deadline'}

        with patch.object(ssh_port_batch, '_measure', measure):
            return self.approve(self.start)

    def test_cli_resume_runs_only_remaining_tls_request(self):
        ca = fixture.issue('Temporary batch CA')
        (self.home / 'ca.pem').write_bytes(fixture.pem(ca))
        for name in self.names:
            leaf = fixture._leaf_cert(ca, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(fixture.pem(leaf))
            (self.home / f'{name}.key').write_bytes(fixture.private_key(leaf))
        saved = self.bookmarks.path.read_bytes()
        initial = self.approve(self.start)
        self.assertTrue(initial['resumable'])
        self.assertEqual([r['status'] for r in initial['results']], [200, 403, 200])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        raw = self.path.read_text()
        self.assertEqual(set(json.loads(raw)), {'passed', 'clean', 'revision', 'seal'})
        for secret in [*self.names, '93.184.', 'test', str(self.home), 'identity', 'PRIVATE',
                       'sp1.', 'sb1.', 'SHA256:', 'ssh-ed25519']:
            self.assertNotIn(secret, raw)
        for name in self.names:
            (self.home / f'{name}.get').unlink()
        preview = self.call(self.resume)
        self.assertEqual([r['action'] for r in preview['profiles']],
                         ['previously_passed', 'check', 'previously_passed'])
        resumed = self.approve(self.resume, token=preview['confirm'])
        self.assertEqual([r['profile'] for r in resumed['results']], self.names)
        for index in (0, 2):
            original = initial['results'][index]
            self.assertEqual(resumed['results'][index], {
                'profile': self.names[index], 'result': 'previously_passed', 'checked_at': original['checked_at'],
            })
        self.assertEqual(resumed['results'][1]['status'], 403)
        self.assertEqual(sorted(p.name for p in self.home.glob('*.get')), ['archive.get'])
        self.assertEqual(self.bookmarks.path.read_bytes(), saved)

    def test_sigint_then_new_approval_and_complete(self):
        recorded = threading.Event()
        writes = ssh_port_saved.write_private
        launched = []

        def persist(path, state):
            writes(path, state)
            if path == self.path and state['passed'][0] and not state['clean']:
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                recorded.set()

        class Worker:
            def launch(self, review, password, guard, *, monitor):
                name = review.selection[0]
                launched.append(name)
                if name != 'files' and not recorded.wait(3):
                    raise AssertionError('first pass missing')
                self.events = iter([None])

            def check(self):
                self.https = {'result': 'passed', 'checked_at': 100, 'status': 200, 'bytes': 1, 'ms': 1}

            def close(self):
                return True

        with patch.object(ssh_port_panel, '_Child', Worker):
            with patch.object(ssh_port_saved, 'write_private', persist):
                row = self.approve(self.start)
            self.assertTrue(row['resumable'])
            self.assertEqual([r['result'] for r in row['results']], ['passed', 'cancelled', 'cancelled'])
            launched.clear()
            row = self.approve([*self.resume, '--deadline', '90'], 0)
        self.assertCountEqual(launched, ['archive', 'web'])
        self.assertFalse(row['resumable'])
        self.assertTrue(row['ok'])
        self.assertEqual([r['result'] for r in row['results']], ['previously_passed', 'passed', 'passed'])
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_complete')
        self.command.assert_not_called()

    def test_review_binds_mode_slot_order_deadline_and_revision(self):
        for tail in (['--checkpoint', '../bad'], ['--resume', ''], ['--resume', 'a', '--checkpoint', 'a']):
            self.assertEqual(self.call(self.names + tail, 2)['code'], 'invalid_arguments')
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_missing')
        ticket = self.call(self.start)['confirm']
        self.assertFalse(self.path.exists())
        self.assertEqual(self.approve(self.names, 2, ticket)['code'], 'review_changed')
        self.assertEqual(self.approve([*self.names, '--checkpoint', 'other'], 2, ticket)['code'], 'review_changed')
        self.partial()
        self.assertEqual(self.call(self.start, 2)['code'], 'checkpoint_exists')
        self.assertEqual(self.approve(self.resume, 2, ticket)['code'], 'review_changed')
        self.assertEqual(self.call([*reversed(self.names), '--resume', 'morning'], 2)['code'], 'checkpoint_changed')
        token = self.call(self.resume)['confirm']
        self.assertEqual(self.approve([*self.resume, '--deadline', '20'], 2, token)['code'], 'review_changed')
        with maintenance.exclusive_lock(self.path.with_suffix('.lock')):
            self.assertEqual(self.approve(self.resume, 2, token)['code'], 'checkpoint_busy')
        with patch.object(ssh_port_batch, 'launcher_alive', return_value=lambda: False):
            self.approve(self.resume, token=token)
        self.assertEqual(self.approve(self.resume, 2, token)['code'], 'review_changed')
        self.command.assert_not_called()

    def test_changed_service_even_if_resaved(self):
        self._change_skipped_profile('profile.json')

    def test_changed_host_key_even_if_resaved(self):
        self._change_skipped_profile('host.pub')

    def test_changed_identity_even_if_resaved(self):
        self._change_skipped_profile('identity')

    def _change_skipped_profile(self, file):
        self.partial()
        name = self.names[0]
        token = self.call(self.resume)['confirm']
        folder = self.root / name
        (folder / file).write_bytes((self.root / 'archive' / file).read_bytes())
        self.bookmarks.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name)))
        self.assertEqual(self.approve(self.resume, 2, token)['code'], 'checkpoint_changed')
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_changed')
        self.command.assert_not_called()

    def test_no_resume_after_unconfirmed_close_or_abrupt_exit(self):
        class Worker:
            def launch(self, review, password, guard, *, monitor):
                self.events = iter([None])

            def check(self):
                self.https = {'result': 'passed', 'checked_at': 100, 'status': 200, 'bytes': 1, 'ms': 1}

            def close(self):
                return False

        with patch.object(ssh_port_panel, '_Child', Worker):
            row = self.approve(self.start)
        self.assertFalse(row['resumable'])
        self.assertEqual(row['code'], 'cleanup_unconfirmed')
        self.assertEqual(json.loads(self.path.read_text())['passed'], [None] * 3)
        self.assertEqual(self.call(self.resume, 2)['code'], 'cleanup_unconfirmed')
        with patch.object(ssh_port_batch, 'measure_all', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.approve([*self.names, '--checkpoint', 'evening'])
        self.assertEqual(self.call([*self.names, '--resume', 'evening'], 2)['code'], 'cleanup_unconfirmed')
        self.command.assert_not_called()

    def test_interrupted_final_write_leaves_cleanup_unconfirmed(self):
        write = ssh_port_saved.write_private

        def fault(path, state):
            if state['clean']:
                raise VpnError('ssh_storage')
            write(path, state)

        with patch.object(ssh_port_saved, 'write_private', fault):
            row = self.partial()
        self.assertFalse(row['resumable'])
        self.assertEqual(row['code'], 'ssh_storage')
        self.assertEqual(self.call(self.resume, 2)['code'], 'cleanup_unconfirmed')
        self.command.assert_not_called()

    def test_reject_tampering_links_and_error_writing_dirty_state(self):
        with patch.object(ssh_port_saved, 'write_private', side_effect=VpnError('ssh_storage')):
            self.assertEqual(self.approve(self.start, 2)['code'], 'ssh_storage')
        self.partial()
        state = json.loads(self.path.read_text())
        state['passed'][1] = 123
        self.path.write_text(json.dumps(state))
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_changed')
        self.path.write_text('{"passed":[],"passed":[]}')
        self.assertEqual(self.call(self.resume, 2)['code'], 'ssh_storage')
        self.path.unlink()
        self.path.symlink_to(self.bookmarks.path)
        self.assertEqual(self.call(self.resume, 2)['code'], 'ssh_storage')
        self.command.assert_not_called()
