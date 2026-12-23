"""Owner-approved CLI batches with isolated local workers and no OpenSSH."""

import json
import os
import signal
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import paths
from proxy_workbench.vpn.ssh import (
    port as ssh_port, port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.ssh import test_ssh221 as progress
from tests.vpn.ssh import test_sshbatch212 as fixture
from tests.support.offline_guard import offline_network


def _command(home, *args):
    bootstrap = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
                 "runpy.run_module('tests.vpn.ssh.test_ssh226', run_name='__main__')")
    return [sys.executable, '-B', '-c', bootstrap, str(Path(__file__).resolve().parents[3]), str(home), *args]


def _worker(home, argv):
    def refused(args, plan, folder):
        with (home / 'attempts').open('a') as stream:
            stream.write(Path(args.identity).parent.name + '\n')
        return [sys.executable, '-B', '-c', 'raise SystemExit(255)']

    with (
        offline_network(),
        patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(home))),
        patch.object(os, 'access', return_value=True),
        patch.object(paths, 'worker_command', lambda *args: _command(home, *args)),
        patch.object(ssh_port, '_command', refused),
    ):
        return __main__.main(argv)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Exact(unittest.TestCase):
    call = fixture.Batch.call
    approve = progress.Progress.approve

    def setUp(self):
        progress.Progress.setUp(self)
        self.start += ['--exact', '--workers', '1']
        self.resume += ['--exact']

    def test_cli_interrupt_then_reuse_both_http_outcomes(self):
        ca = fixture.issue('Disposable SSH batch test')
        (self.home / 'ca.pem').write_bytes(fixture.pem(ca))
        for name in self.names:
            leaf = fixture._leaf_cert(ca, f'{name}.example.test')
            (self.home / f'{name}.pem').write_bytes(fixture.pem(leaf))
            (self.home / f'{name}.key').write_bytes(fixture.private_key(leaf))
        bookmarks = self.bookmarks.path.read_bytes()
        write = ssh_port_saved.write_private

        def interrupt(path, state):
            write(path, state)
            if state['outcomes'][1] and not state['clean']:
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)

        preview = self.call(self.start)
        self.assertTrue(preview['exact'])
        self.assertEqual(preview['concurrency'], 1)
        self.command.assert_not_called()
        with patch.object(ssh_port_saved, 'write_private', interrupt):
            first = self.approve(self.start, token=preview['confirm'])
        self.assertEqual([r.get('status', r['result']) for r in first['results']], [200, 403, 'cancelled'])
        self.assertEqual(first['remaining'], 1)
        self.assertTrue(first['resumable'])
        self.assertEqual(self.command.call_count, 2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        for secret in (*self.names, str(self.home), 'example.test', '93.184.', 'SHA256:', 'sb1.', 'sp1.', 'password'):
            self.assertNotIn(secret, self.path.read_text())
        self.assertEqual(self.call(self.resume[:-1], 2)['code'], 'checkpoint_changed')
        preview = self.call(self.resume)
        self.assertEqual([p['action'] for p in preview['profiles']], ['reuse', 'reuse', 'check'])
        self.assertEqual(preview['profiles'][1]['previous']['status'], 403)
        self.command.reset_mock()
        final = self.approve(self.resume, token=preview['confirm'])
        self.command.assert_called_once()
        self.assertEqual([r['profile'] for r in final['results']], self.names)
        self.assertEqual([r['ready'] for r in final['results']], [True, False, True])
        self.assertEqual([r['reused'] for r in final['results']], [True, True, False])
        for i in (0, 1):
            self.assertEqual(final['results'][i], dict(first['results'][i], reused=True))
        self.assertEqual(final['remaining'], 0)
        self.assertFalse(final['resumable'])
        self.assertFalse(final['ok'])
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_complete')
        self.assertEqual(bookmarks, self.bookmarks.path.read_bytes())
        for name in self.names:
            self.assertFalse(Path((self.home / f'{name}.dir').read_text()).exists())

    def test_startup_refusal_after_reap_does_not_cancel_queued_work(self):
        self.command.side_effect = lambda *args: _command(self.home, *args)
        row = self.approve(self.start)
        self.assertEqual([r['result'] for r in row['results']], ['ssh_unavailable'] * 3)
        self.assertEqual((self.home / 'attempts').read_text().splitlines(), self.names)
        self.assertFalse(row['resumable'])
        self.assertTrue(json.loads(self.path.read_text())['clean'])
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_complete')

    def test_mode_limits_and_confirmation_bind_concurrency_and_revision(self):
        for extra in (['--exact'], ['--workers', '3'], ['--workers', '0']):
            self.assertEqual(self.call(self.names + extra, 2)['code'], 'invalid_arguments')
        token = self.call(self.start)['confirm']
        for changed in (self.start[:-2], self.start[:-3] + self.start[-2:]):
            self.assertEqual(self.approve(changed, 2, token)['code'], 'review_changed')
        self.assertFalse(self.path.exists())
        with patch.object(ssh_port_batch, 'launcher_alive', return_value=lambda: False):
            self.assertEqual(self.approve(self.start)['remaining'], 3)
            preview = self.call(self.resume)
            self.approve(self.resume)
        self.assertEqual(self.approve(self.resume, 2, preview['confirm'])['code'], 'review_changed')
        state = json.loads(self.path.read_text())
        state['outcomes'][0] = {'result': 'ssh_unavailable'}
        self.path.write_text(json.dumps(state))
        self.assertEqual(self.call(self.resume, 2)['code'], 'checkpoint_changed')
        self.command.assert_not_called()

    def test_two_windows_workers_close_and_auth_failure_is_never_repeated(self):
        barrier = threading.Barrier(2, timeout=5)
        launched, closed = [], []

        class Worker:
            def launch(self, review, password, guard, *, monitor):
                self.name = review.selection[0]
                launched.append(self.name)
                self.events = iter([None])
                if self.name != 'web':
                    barrier.wait()
                elif len(launched) == 3:
                    raise VpnError('deadline')

            def check(self):
                self.https = {'result': 'auth_failed', 'checked_at': 100, 'status': None, 'bytes': 0, 'ms': 1}

            def close(self):
                closed.append(self.name)
                return True

        with (patch.object(ssh_port_batch, 'sys', SimpleNamespace(platform='win32')),
              patch('proxy_workbench.vpn.ssh.port_desktop_windows.WindowsChild', Worker)):
            row = self.approve(self.start[:-2])
            self.assertEqual(row['remaining'], 1)
            self.assertEqual([r['result'] for r in row['results']], ['auth_failed', 'auth_failed', 'deadline'])
            final = self.approve(self.resume)
        self.assertFalse(final['resumable'])
        self.assertCountEqual(launched, self.names + ['web'])
        self.assertCountEqual(closed, launched)
        self.command.assert_not_called()

    def test_uncertain_cleanup_stops_and_blocks_resume(self):
        class Worker:
            def launch(self, review, password, guard, *, monitor):
                raise OSError('private output')

            def close(self):
                return False

        with patch.object(ssh_port_panel, '_Child', Worker):
            row = self.approve(self.start)
        self.assertEqual([r['result'] for r in row['results']], ['cleanup_unconfirmed', 'cancelled', 'cancelled'])
        self.assertFalse(row['resumable'])
        self.assertEqual(self.call(self.resume, 2)['code'], 'cleanup_unconfirmed')
        self.command.assert_not_called()


if __name__ == '__main__':
    raise SystemExit(_worker(Path(sys.argv[1]), sys.argv[2:]))
