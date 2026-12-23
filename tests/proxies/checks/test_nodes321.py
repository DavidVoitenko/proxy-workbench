"""Owner CLI with synthetic nodes, a simulated core and no external network."""
import os
import signal
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import reputation
from proxy_workbench.vpn.wireguard import port as wireguard_port
from tests.vpn.clients import test_node243 as checks, test_nodes201 as nodes


@unittest.skipUnless(checks._POSIX, 'ordinary POSIX login')
class Local(unittest.TestCase):
    setUp = checks.Local.setUp
    cli = checks.Local.cli
    run_plan = checks.Local.run_plan

    def test_completed_name_recovers_final_results_without_spending_selection(self):
        passed = self.probe.return_value
        self.probe.side_effect = [passed, passed, passed, dict(result='timeout'), passed, passed]
        done = self.run_plan(*self.extra, *checks._START, expected=1)
        self.assertEqual(done['available_rows'], [1, 3])
        self.verified.reset_mock()
        files = set(self.home.iterdir())
        saved = self.cli(*self.extra, *checks._RESUME)
        self.assertEqual(saved['state'], 'restored')
        self.assertEqual((saved['rows'], saved['requests']), ([], 0))
        self.assertEqual(saved['completed'], done['rows'])
        for key in ('available_rows', 'checked_receipt', 'expires_at'):
            self.assertEqual(saved[key], done[key])
        self.assertFalse({'confirm', 'resume'} & saved.keys())
        self.verified.assert_not_called()
        self.assertEqual(set(self.home.iterdir()), files)
        self.assertEqual(self.cli(*self.extra, '--from-check', 'morning', '--serve', '2',
                                  expected=2)['code'], 'row_not_passed')
        selection = self.cli(*self.extra, *checks._SERVE)
        self.assertEqual(selection['requests'], 2)
        self.assertFalse(self.run_plan(*self.extra, *checks._RESUME, plan=selection, expected=2)['ok'])
        self.assertEqual(self.probe.call_count, 6)
        self.probe.side_effect = [passed, dict(result='target_refused', http_status=429)]
        with patch.object(wireguard_port, '_password', return_value='temporary-loopback-password'):
            self.run_plan(*self.extra, *checks._SERVE, plan=selection, expected=1)
        self.assertEqual(self.probe.call_count, 8)
        self.assertEqual(self.cli(*self.extra, *checks._RESUME, expected=2)['code'], 'confirmation_used')

    def test_restore_requires_valid_unexpired_named_record(self):
        raw = self.run_plan('--resumable')['checked_receipt']
        self.assertEqual(self.cli('--resume', raw, expected=2)['code'], 'resume_changed')
        self.probe.return_value = dict(result='path_unconfirmed')
        done = self.run_plan(*checks._START, expected=1)
        saved = self.cli(*checks._RESUME)
        self.assertEqual(saved['completed'], done['rows'])
        self.assertEqual(saved['available_rows'], [])
        self.assertNotIn('checked_receipt', saved)
        with patch.object(time, 'time', return_value=saved['expires_at']):
            self.assertEqual(self.cli(*checks._RESUME, expected=2)['code'], 'review_expired')
        self.path.write_bytes(self.path.read_bytes().replace(b'.u,', b'.t,'))
        self.assertEqual(self.cli(*checks._RESUME, expected=2)['code'], 'resume_changed')

    def test_large_batch_parses_unchanged_rules_once_during_live_rechecks(self):
        targets = [f'service-{i}.invalid' for i in range(8)]
        self.args[-1] = ','.join(targets)
        self.conf.write_text('\n'.join(nodes._TROJAN.replace(':443?', f':{440+i}?') for i in range(8)))
        rules = self.home / 'denylist.txt'
        rules.write_text(''.join(f'192.0.2.{i}\n' for i in range(100)))

        def pause(*args):
            if self.probe.call_count == 11:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = pause
        self.run_plan(*checks._START, expected=2)
        plan = self.cli(*checks._RESUME)
        self.assertEqual(plan['requests'], 53)
        with patch.object(reputation.Denylist, 'from_text', wraps=reputation.Denylist.from_text) as parse:
            self.run_plan(*checks._RESUME, plan=plan)
        # One initial approval validation, one parse shared by every live recheck.
        self.assertEqual(parse.call_count, 2)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], targets * 8)
        self.assertEqual(self.start.call_count, 9)
        self.assertEqual(self.cli(*checks._RESUME)['available_rows'], list(range(1, 9)))

    def test_same_size_and_timestamp_change_stops_before_another_service(self):
        rules = self.home / 'denylist.txt'
        rules.write_text('https://unused.invalid:443\n')
        before = rules.stat()

        def change(*args):
            rules.write_text('https://assets.invalid:443\n')
            os.utime(rules, ns=(before.st_atime_ns, before.st_mtime_ns))
            return self.probe.return_value

        self.probe.side_effect = change
        self.assertEqual(self.run_plan(*checks._START, expected=2)['code'], 'local_policy')
        self.assertEqual(rules.stat().st_size, before.st_size)
        self.assertEqual(self.probe.call_count, 1)
        self.assertFalse(self.cli(*checks._RESUME, expected=2)['ok'])


@unittest.skipUnless(checks._POSIX, 'ordinary POSIX login')
class Mixed(unittest.TestCase):
    setUp = checks.Mixed.setUp
    prepare = checks.Mixed.prepare
    cli = checks.Mixed.cli
    apply = checks.Mixed.apply
    download = checks.Mixed.download

    def test_restore_verifies_each_pinned_response_once_and_never_approves_a_node(self):
        done = self.apply(self.apply(self.cli()))
        self.mode = checks._RESUME
        self.get.reset_mock()
        self.verified.reset_mock()
        first = self.cli()
        self.get.assert_not_called()
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.bodies[-1] += b'\n'
        self.assertEqual(self.apply(first, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.apply(first, expected=2)['code'], 'confirmation_used')
        self.bodies[-1] = self.bodies[-1][:-1]
        saved = self.apply(self.cli())
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual((saved['state'], saved['requests'], saved['direct_gets']), ('restored', 0, 2))
        self.assertEqual(saved['completed'], done['rows'])
        self.assertEqual(saved['available_rows'], done['available_rows'])
        self.assertEqual(saved['expires_at'], done['expires_at'])
        self.assertFalse({'confirm', 'resume'} & saved.keys())
        self.verified.assert_not_called()
        self.assertEqual(self.probe.call_count, 6)
