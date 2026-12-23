"""Named checks through the ordinary CLI. Synthetic nodes with no external network."""
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port_resume
from tests.vpn.clients import (
    test_nodes201 as nodes, test_nodes242 as mixed, test_remote231 as remote, test_resumeprofile213 as local,
)


_START = ['--checkpoint', 'morning']
_RESUME = ['--resume', 'morning']
_SERVE = ['--from-check', 'morning', '--serve', '1']
_TARGET = 'status.invalid,assets.invalid'
_POSIX = sys.platform in ('darwin', 'linux') and os.geteuid() != 0


@unittest.skipUnless(_POSIX, 'ordinary POSIX login')
class Local(unittest.TestCase):
    cli = nodes.Commands.cli
    run_plan = local.Resume.run_plan

    def setUp(self):
        local.Resume.setUp(self)
        self.args[-1] = _TARGET
        self.path = self.home / '.pwb-node-check-morning.conf'
        duplicate = self.home / 'duplicate.conf'
        duplicate.write_text(nodes._TROJAN)
        duplicate.chmod(0o600)
        self.extra = ['--add-conf', str(duplicate)]

    def test_restart_without_stdout_then_reject_prior_approval_and_rollback(self):
        first = self.cli(*self.extra, *_START)
        self.assertFalse(self.path.exists())
        # Exit the CLI before its interrupted report, immediately after service 1.
        command = """
from contextlib import nullcontext
import os, sys
from types import SimpleNamespace
from proxy_workbench import __main__; from proxy_workbench.base import local_network; from proxy_workbench.vpn.clients import node_port, node_port_resume; from proxy_workbench.vpn.wireguard import port_runtime as wireguard_port_runtime
local_network.route_addresses = lambda: ('192.0.2.44',)
node_port.vpn_distribution.resolve_pinned = lambda folder: (folder / 'core', '1'*64, 'v1.19.35')
wireguard_port_runtime.verified_core = lambda *args: nullcontext('core')
wireguard_port_runtime.start = lambda *args: nullcontext(SimpleNamespace(poll=lambda: None))
node_port._probe = lambda *args: dict(result='passed', http_status=204, elapsed_ms=8)
save = node_port_resume._Checkpoint.save
def stop(self, value):
    save(self, value)
    os._exit(73)
node_port_resume._Checkpoint.save = stop
sys.exit(__main__.main(sys.argv[1:]))
"""
        result = subprocess.run([sys.executable, '-B', '-c', command, *self.args, *self.extra, *_START,
                                 '--confirm-owner', '--confirm', first['confirm']], timeout=30, capture_output=True)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertFalse(result.stdout)
        old = self.path.read_bytes()
        plan = self.cli(*self.extra, *_RESUME)
        self.assertEqual((plan['requests'], plan['partial']['next_service']), (5, 2))
        self.assertEqual(self.cli(*self.extra, *_SERVE, expected=2)['code'], 'row_not_passed')
        self.assertEqual(self.run_plan(*self.extra, *_RESUME, plan=first, expected=2)['code'], 'review_changed')
        done = self.run_plan(*self.extra, *_RESUME, plan=plan)
        self.assertEqual(done['available_rows'], [1, 2, 3])
        self.assertEqual(done['checked_receipt'], 'morning')
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _TARGET.split(',')[1:] + _TARGET.split(',') * 2)
        self.path.write_bytes(old)
        self.assertEqual(self.cli(*self.extra, *_RESUME, expected=2)['code'], 'confirmation_used')

    def test_invalid_label_modes_and_file_cannot_be_overwritten(self):
        for flags in (['--checkpoint', '../x'], ['--checkpoint', ''], [*_START, '--resumable'],
                      [*_START, *_RESUME], [*_START, '--serve', '1']):
            self.assertFalse(self.cli(*flags, expected=2)['ok'])
        plan = self.cli(*_START)
        self.assertEqual(self.run_plan('--checkpoint', 'other', plan=plan, expected=2)['code'], 'review_changed')
        self.path.symlink_to(self.conf)
        self.assertEqual(self.run_plan(*_START, plan=plan, expected=2)['code'], 'checkpoint_exists')
        self.assertEqual(self.cli(*_RESUME, expected=2)['code'], 'checkpoint_changed')
        self.assertEqual(self.conf.read_bytes(), nodes._LIST)
        self.probe.assert_not_called()

    def test_uncertain_outcome_or_changed_input_cannot_leave_a_reusable_prefix(self):
        self.probe.side_effect = [self.probe.return_value, OSError()]
        self.assertEqual(self.run_plan(*_START, expected=2)['code'], 'local_runtime_error')
        self.assertEqual(self.cli(*_RESUME, expected=2)['code'], 'confirmation_used')

        def change(*args):
            self.conf.write_bytes(nodes._LIST + b'\n')
            return self.probe.return_value

        self.probe.side_effect = change
        self.assertEqual(self.run_plan('--checkpoint', 'next', expected=2)['code'], 'profile_changed')
        self.assertFalse(self.cli('--resume', 'next', expected=2)['ok'])
        self.assertEqual(self.probe.call_count, 3)

    def test_repeated_interruptions_and_refusal_retire_checked_and_unfinished_rows(self):
        def pause(*args):
            signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = pause
        first = self.run_plan(*_START, expected=2)
        self.assertEqual(first['partial']['next_service'], 2)
        second = self.run_plan(*_RESUME, expected=2)
        self.assertEqual(second['available_rows'], [1])
        older = self.cli(*_SERVE)
        third = self.run_plan(*_RESUME, expected=2)
        self.assertEqual(third['partial']['row'], 2)
        self.assertEqual(self.run_plan(*_SERVE, plan=older, expected=2)['code'], 'review_changed')
        self.probe.side_effect = [dict(result='target_refused', http_status=429)]
        result = self.run_plan(*_RESUME, expected=1)
        self.assertFalse({'resume', 'checked_receipt'} & result.keys())
        for flags in (_RESUME, _SERVE):
            self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 4)

    def test_storage_failure_stops_before_next_probe(self):
        with patch.object(node_port_resume._Checkpoint, 'save', side_effect=OSError()):
            self.assertEqual(self.run_plan(*_START, expected=2)['code'], 'local_runtime_error')
        self.assertFalse(self.cli(*_RESUME, expected=2)['ok'])
        self.assertEqual(self.probe.call_count, 1)


@unittest.skipUnless(_POSIX, 'ordinary POSIX login')
class Mixed(unittest.TestCase):
    prepare = mixed.CLI.prepare
    cli = mixed.CLI.cli
    apply = mixed.CLI.apply
    interrupt = mixed.CLI.interrupt
    download = mixed.CLI.download

    def setUp(self):
        mixed.CLI.setUp(self)
        self.mode = _START
        self.path = self.home / '.pwb-node-check-morning.conf'

    def test_two_approvals_each_time_full_port_recheck_and_refusal(self):
        saved = self.interrupt()
        self.assertEqual(saved['resume'], 'morning')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        raw = self.path.read_text()
        self.assertRegex(raw, r'^nr2\.\d{10}\.[0-9a-f]{32}\.204-8\.[0-9a-f]{64}$')
        self.mode = ['--resume', 'other']
        self.assertEqual(self.cli(expected=2)['code'], 'checkpoint_missing')
        self.mode = _RESUME
        first = self.cli()
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        review = self.apply(first)
        self.assertEqual((review['partial'], review['requests']), (saved['partial'], 5))
        done = self.apply(review)
        self.assertEqual(done['expires_at'], saved['expires_at'])
        self.assertEqual(self.get.call_count, 8)
        self.mode = _SERVE
        port = self.apply(self.cli())
        self.assertEqual(port['requests'], 2)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        blocked = self.apply(port, expected=1)
        self.assertEqual(blocked['state'], 'checked')
        self.assertEqual(self.start.call_count, 5)
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], mixed._NAMES * 4)
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')

    def test_tamper_expiry_or_changed_selection_rejected_before_get(self):
        saved = self.interrupt()
        raw = self.path.read_text()
        self.path.write_text(raw.replace('204-8', '200-7'))
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.path.write_text(raw)
        self.path.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'checkpoint_changed')
        self.path.chmod(0o600)
        with patch.object(time, 'time', return_value=saved['expires_at']):
            self.assertEqual(self.cli(expected=2)['code'], 'review_expired')
        self.args[-1] = ','.join(reversed(mixed._NAMES))
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.args[-1] = mixed._TARGET
        old = self.options[-1]
        self.options[-1] = 'f' * 64
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.options[-1] = old
        self.paths[2].write_bytes(self.paths[2].read_bytes() + b'\n')
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual(self.probe.call_count, 1)

    def test_changed_response_cannot_start_a_probe_with_stale_consent(self):
        self.interrupt()
        plan = self.apply(self.cli())
        self.bodies[-1] += b'\n'
        self.assertEqual(self.apply(plan, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 1)


@unittest.skipUnless(_POSIX, 'ordinary POSIX login')
class Subscriptions(unittest.TestCase):
    prepare = remote.PrivateLists.prepare
    cli = remote.PrivateLists.cli
    apply = remote.PrivateLists.apply
    interrupt = remote.PrivateLists.interrupt

    def test_four_pinned_lists_resume_and_spend_receipt_before_second_download_round(self):
        remote.PrivateLists.setUp(self)
        get = remote.PrivateLists.mock_get(self)
        self.args[-1] = _TARGET
        self.mode = _START
        self.interrupt()
        next_plan = self.apply(self.cli())
        self.assertEqual((next_plan['requests'], next_plan['direct_gets']), (5, 4))
        stop = self.interrupt(next_plan)
        self.assertEqual(stop['available_rows'], [1])
        self.assertEqual(stop['resume'], 'morning')
        final = self.apply(self.cli())
        self.bodies[-1] += b'\n'
        self.assertEqual(self.apply(final, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.mode = _SERVE
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertEqual(get.call_count, 24)
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], _TARGET.split(','))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(mixed.native._ARCHIVE)
                     and os.environ.get(mixed.native._SING), 'requires pinned Mac cores')
class Loopback(unittest.TestCase):
    cli = mixed.Loopback.cli
    apply = mixed.Loopback.apply

    def test_named_mixed_check_and_real_port(self):
        mixed.Loopback.setUp(self)
        self.mode = _START
        mixed.Loopback.test_cli_mihomo_resume_and_recheck_only_the_selected_trojan(self)
        self.assertEqual(self.mode[:2], ['--from-check', 'morning'])
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
