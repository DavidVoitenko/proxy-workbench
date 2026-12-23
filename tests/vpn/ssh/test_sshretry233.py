"""Exercise saved CLI checks with local placeholders, no SSH clients or usable keys."""

import base64
import json
import os
import signal
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import paths
from proxy_workbench.vpn.ssh import (
    port as ssh_port, port_batch as ssh_port_batch, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
)
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class ConnectAttempts(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / 'profiles'
        self.root.mkdir(mode=0o700)
        self.enterContext(patch.object(paths, 'default_data', return_value=self.home))
        self.enterContext(patch.object(ssh_port_panel, '_root', return_value=self.root))
        self.enterContext(patch.object(os, 'access', return_value=True))
        self.enterContext(patch.object(ssh_port.browser_origin, 'public_ipv4', side_effect=str))
        self.enterContext(patch.object(ssh_port.wireguard_port, '_destinations', return_value=[('service', 443, '')]))
        self.enterContext(patch.object(paths, 'worker_command', side_effect=AssertionError))
        self.names = ['first', 'second', 'third']
        self.options = [*self.names, '--workers', '1', '--connect-attempts', '3']
        saved = ssh_port_saved.Bookmarks(self.home)
        for name in self.names:
            folder = self.root / name
            folder.mkdir(mode=0o700)
            (folder / 'profile.json').write_text(json.dumps(dict(
                server=name, ssh_port=22, user='test', seconds=30, allow='service')))
            (folder / 'identity').write_bytes(
                b'-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----')
            (folder / 'host.pub').write_bytes(b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32)))
            for path in folder.iterdir():
                path.chmod(0o600)
            saved.save(name, ssh_port_saved.binding(*ssh_port_panel._read(name)))
        self.launched, self.requests, self.closed = [], [], []
        self.outcomes = {}
        case = self

        class Worker:
            def launch(self, review, password, check, *, monitor):
                self.name = review.selection[0]
                args, _ = ssh_port_panel._read(self.name, review.token)
                # The Unix supervisor verifies the ticket again on its own.
                args.connect_attempts = 99
                plan = ssh_port._plan(args)
                with tempfile.TemporaryDirectory(dir=case.home) as tmp:
                    command = ssh_port._command(args, plan, Path(tmp))
                case.launched.append((self.name, command))
                self.events = iter([None])
                if case.outcomes.get(self.name) == 'ssh_unavailable':
                    raise VpnError('ssh_unavailable')
                check()

            def check(self):
                case.requests.append(self.name)
                result = case.outcomes.get(self.name, 'passed')
                self.https = dict(result=result, status=200 if result == 'passed' else None,
                                  checked_at=100, bytes=0, ms=1)

            def close(self):
                case.closed.append(self.name)
                return True

        self.enterContext(patch.object(ssh_port_panel, '_Child', Worker))

    def call(self, args, expected=0):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(['ssh-port', 'check-saved', *args])
        self.assertEqual(code, expected, output.getvalue())
        self.assertNotIn('sp1.', output.getvalue())
        return json.loads(output.getvalue())

    def approve(self, args, expected=0, token=None):
        token = token or self.call(args)['confirm']
        return self.call([*args, '--confirm-owner', '--confirm', token], expected)

    def assert_limits(self, limits):
        self.assertEqual(len(self.launched), len(limits))
        for (_, command), count in zip(self.launched, limits):
            self.assertEqual([v for v in command if v.startswith('ConnectionAttempts=')],
                             [f'ConnectionAttempts={count}'])
            self.assertIn(f'ConnectTimeout={10 // count}', command)
            self.assertIn('StrictHostKeyChecking=yes', command)
            self.assertIn('BatchMode=yes', command)
            self.assertIn('PreferredAuthentications=publickey', command)

    def test_default_and_explicit_limits_bound_to_approval(self):
        for tail in (['0'], ['4'], ['-1'], ['2', '--connect-attempts', '3'], ['1', '--status', 'daily']):
            self.assertEqual(self.call([*self.names, '--connect-attempts', *tail], 2)['code'], 'invalid_arguments')
        preview = self.call(self.options)
        self.assertEqual((preview['connect_attempts'], preview['max_tcp_attempts']), (3, 9))
        for changed in (self.options[:-2], [*self.options[:-1], '2']):
            self.assertEqual(self.approve(changed, 2, preview['confirm'])['code'], 'review_changed')
        plain = self.options[:-2]
        self.assertEqual(self.approve(self.options, 2, self.call(plain)['confirm'])['code'], 'review_changed')
        self.assertEqual(self.launched, [])
        self.assertTrue(self.approve(plain)['ok'])
        self.assert_limits([1] * 3)
        self.assertEqual(self.requests, self.names)

    def test_worker_ticket_rejects_modified_limit_and_profile_drift(self):
        _, plan = ssh_port_panel._read('first', connect_attempts=2)
        for token in (plan['review'][:-2], plan['review'][:-1] + '3', plan['review'][:-1] + '4'):
            with self.assertRaises(VpnError):
                ssh_port_panel._read('first', token)
        preview = self.call(self.options)
        (self.root / 'third' / 'host.pub').write_bytes(b'invalid')
        refused = self.approve(self.options, 2, preview['confirm'])
        self.assertEqual([r['result'] for r in refused['results']], ['not_started', 'not_started', 'invalid_host_key'])
        self.assertEqual(self.launched, [])

    def test_failed_login_or_https_never_relaunches_worker_or_repeats_request(self):
        self.outcomes.update(first='ssh_unavailable', second='auth_failed', third='timeout')
        report = self.approve(self.options, 1)
        self.assertEqual([r['result'] for r in report['results']], list(self.outcomes.values()))
        self.assert_limits([3] * 3)
        self.assertEqual(self.requests, self.names[1:])
        self.assertEqual(self.closed, self.names)

    def test_pause_exact_then_new_limit_only_for_unfinished_profile(self):
        start = [*self.options, '--checkpoint', 'daily', '--exact']
        self.outcomes['second'] = 'ssh_unavailable'
        write = ssh_port_saved.write_private

        def pause(path, state):
            write(path, state)
            if not state['clean'] and state['outcomes'][1]:
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)

        with patch.object(ssh_port_saved, 'write_private', pause):
            first = self.approve(start, 1)
        self.assertTrue(first['resumable'])
        self.assertEqual([r['result'] for r in first['results']], ['passed', 'ssh_unavailable', 'cancelled'])
        status = self.call([*self.names, '--status', 'daily', '--exact'])
        self.assertEqual(status['remaining'], 1)
        resume = [*self.names, '--resume', 'daily', '--exact', '--connect-attempts', '2']
        preview = self.call(resume)
        self.assertEqual(preview['max_tcp_attempts'], 2)
        self.assertEqual([r['action'] for r in preview['profiles']], ['reuse', 'reuse', 'check'])
        report = self.approve(resume, 1, preview['confirm'])
        self.assertFalse(report['resumable'])
        self.assertEqual([r['reused'] for r in report['results']], [True, True, False])
        self.assert_limits([3, 3, 2])
        self.assertEqual(self.requests, ['first', 'third'])
        self.assertEqual(self.closed, self.names)

    def test_deadline_while_connecting_closes_worker_and_skips_queue(self):
        clock = SimpleNamespace(time=time.time, monotonic=lambda: 2 if self.launched else 0)
        with patch.object(ssh_port_batch, 'time', clock):
            row = self.approve([*self.options, '--deadline', '1', '--checkpoint', 'slow'], 1)
        self.assertTrue(row['resumable'])
        self.assertEqual([r['result'] for r in row['results']], ['deadline'] * 3)
        self.assert_limits([3])
        self.assertEqual(self.closed, ['first'])
        self.assertEqual(self.requests, [])
