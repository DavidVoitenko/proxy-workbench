"""Read-only device-bundle batches through an existing isolated Linux server."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker
from proxy_workbench.vpn.devices import bundle_loopback as loopback, bundle_running as running
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_bundle229 as batch
from tests.vpn import test_servercheck214 as live


_FLAG = '--confirm-running-exchange'


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class BatchExchangeGuards(unittest.TestCase):
    cli = batch.BatchTests.cli
    pin = batch.BatchTests.pin
    requirements = batch.BatchTests.requirements
    files = batch.BatchTests.files

    def setUp(self):
        batch.BatchTests.setUp(self)
        self.enterContext(patch.object(device_bundle, 'sys', Mock(platform='linux')))
        self.instance = running.Running(42, self.home / 'PRIVATE-config', b'a' * 32, 7890)
        self.probe = self.enterContext(patch.object(running, 'probe', return_value=self.instance))
        self.exchange = self.enterContext(patch.object(loopback, 'running_exchange', return_value='passed'))
        self.install = self.enterContext(patch.object(checker, 'server_core', return_value=(
            checker.Pin(str(self.home / 'PRIVATE-server'), 'a' * 64), '1.19.35')))
        self.local = ['--server-data', str(self.home), '--server-minimum', 'sing-box', '1.11.0']
        self.process = ['--running-server', '42', str(self.instance.config)]
        self.live = [*self.options, *self.local, *self.process, _FLAG]

    def test_every_profile_must_pass_its_own_exchange(self):
        before = self.files()
        self.exchange.side_effect = ['passed', 'running_exchange_failed', 'passed']
        report = self.cli(*self.pairs, *self.live, error=True)
        self.assertEqual(report['code'], 'batch_failed')
        self.assertTrue(report['running_exchange_required'])
        self.assertEqual(report['server_source'], 'running_core')
        self.assertEqual([b['code'] for b in report['bundles']], ['client_unverified', 'ok'])
        checks = [r['client_check'] for b in report['bundles'] for r in b['clients']]
        self.assertEqual([r['running_exchange'] for r in checks], ['passed', 'running_exchange_failed', 'passed'])
        self.assertEqual([r['compatibility'] for r in checks], ['compatible', 'unverified', 'compatible'])
        self.assertEqual([c.args[2] for c in self.exchange.call_args_list], ['1.13.5', '1.14.0', '1.14.0'])
        self.assertTrue(all(c.args[3].running is self.instance for c in self.exchange.call_args_list))
        self.assertEqual(self.files(), before)

    def test_live_probe_error_preserves_other_pairs(self):
        self.exchange.side_effect = ['passed', VpnError('running_server_unverified'), 'passed']
        report = self.cli(*self.pairs, *self.live, error=True)
        self.assertEqual([b['code'] for b in report['bundles']], ['client_unverified', 'ok'])
        self.assertEqual([r['client_check']['running_exchange'] for b in report['bundles'] for r in b['clients']],
                         ['passed', 'running_server_unverified', 'passed'])

    def test_offline_rejection_skips_only_that_exchange(self):
        options = self.live.copy()
        options[3] = '0' * 64
        table = self.cli(*self.pairs, *options, '--table', error=True)
        self.assertEqual(table.count('Running HTTP CONNECT'), 2)
        self.assertIn('wrong_hash | unverified | not_run', table)
        self.assertEqual(table.count('passed | compatible | passed'), 2)
        self.assertIn('Batch batch_failed', table)
        self.assertEqual(self.exchange.call_count, 2)

    def test_incomplete_or_ambiguous_consent_and_bad_later_digest_block_all_probes(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError):
            for flags, code in [
                (self.live[:-1], 'invalid_arguments'),
                (self.live + ['--confirm-loopback-check'], 'invalid_arguments'),
                (self.live + self.process, 'invalid_running_server'),
                (self.live + ['--reissue', 'PRIVATE'], 'invalid_arguments'),
                ([*self.options, *self.process, _FLAG], 'server_probe_required'),
            ]:
                self.assertEqual(self.cli(*self.pairs, *flags, error=True)['code'], code)
            doc = self.cli(*self.pairs[:-1], '0' * 64, *self.live, error=True)
            self.assertEqual([b['code'] for b in doc['bundles']], ['not_run', 'manifest_mismatch'])
        self.install.assert_not_called()
        self.probe.assert_not_called()
        self.exchange.assert_not_called()

    def test_unsafe_probe_cannot_fall_back_to_installed_or_snapshot(self):
        self.probe.side_effect = [VpnError('running_exchange_unsafe'), replace(self.instance, exchange_port=None)]
        with patch.object(checker, 'check', side_effect=AssertionError):
            for _ in range(2):
                doc = self.cli(*self.pairs, *self.live, error=True)
                self.assertEqual(doc['code'], 'running_exchange_unsafe')
                self.assertEqual([b['code'] for b in doc['bundles']], ['not_run'] * 2)
        self.exchange.assert_not_called()

    def test_final_process_or_config_change_invalidates_both_results(self):
        self.probe.side_effect = [self.instance, replace(self.instance, fingerprint=b'b' * 32)]
        report = self.cli(*self.pairs, *self.live, error=True)
        self.assertEqual(report['code'], 'plan_changed')
        self.assertEqual([b['code'] for b in report['bundles']], ['plan_changed'] * 2)
        self.assertFalse(any(b['ok'] for b in report['bundles']))
        self.assertEqual(self.exchange.call_count, 3)
        for call in self.probe.call_args_list:
            self.assertTrue(call.kwargs['exchange'])
            self.assertEqual(call.args[0], 42)
            self.assertEqual(Path(call.args[1]), self.instance.config)


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get(live._ARCHIVE) and os.environ.get(live._SING)
                     and socket.if_nameindex() == [(1, 'lo')], 'isolated Linux with both local cores')
class RunningBatch(unittest.TestCase):
    setUp = live.RunningExchange.setUp
    start = live.RunningExchange.start

    def cli(self, *extra, error=False):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'device-bundle', *self.args, *extra],
                                capture_output=True, timeout=60)
        self.assertIsNone(self.child.poll())
        self.assertEqual(result.stderr, b'')
        for marker in (b'PRIVATE', b'private-host', self.secret, str(self.home).encode()):
            self.assertNotIn(marker, result.stdout)
        self.assertEqual(result.returncode, 2 if error else 0, result.stdout)
        return json.loads(result.stdout)

    def test_two_bundles_through_one_running_core(self):
        config = self.start()
        original = config.read_bytes()
        other = self.home / 'PRIVATE-other'
        pairs = []
        for directory, flags in [(self.bundle, ['--require-client-matrix', _FLAG]), (other, [])]:
            self.export[self.export.index('--output') + 1] = str(directory)
            plan = self.cli(*self.export, *flags)
            self.assertTrue(self.cli(*self.export, *flags, '--confirm', plan['confirmation'])['written'])
            pairs.extend(['--recheck-bundle', str(directory), plan['manifest_sha256']])

        def files():
            return {p: (p.stat().st_ctime_ns, p.read_bytes()) for d in (self.bundle, other) for p in d.iterdir()}

        before = files()
        self.assertEqual(self.cli(*pairs, error=True)['code'], 'invalid_arguments')
        report = self.cli(*pairs, _FLAG)
        self.assertEqual(report['server_source'], 'running_core')
        self.assertEqual(report['code'], 'ok')
        self.assertFalse(report['written'])
        self.assertNotIn('confirmation', report)
        self.assertTrue(report['bundles'][0]['client_matrix_required'])
        self.assertEqual(len(report['bundles']), 2)
        for item in report['bundles']:
            self.assertTrue(item['ok'])
            self.assertEqual(item['previous_server_source'], 'running_core')
            self.assertTrue(item['running_exchange_required'])
            self.assertEqual([(r['client_check']['program'], r['client_check']['running_exchange'])
                              for r in item['clients']], [('mihomo', 'passed'), ('sing-box', 'passed')])
        destination = self.home / 'PRIVATE-set'
        reissue = [*pairs, _FLAG, '--reissue-batch', str(destination)]
        plan = self.cli(*reissue)
        self.assertFalse(destination.exists())
        self.assertEqual([b['directory'] for b in plan['bundles']], ['bundle-01', 'bundle-02'])
        result = self.cli(*reissue, '--confirm', plan['confirmation'])
        self.assertTrue(result['written'])
        renewed = []
        for row in result['bundles']:
            folder = destination / row['directory']
            manifest = (folder / 'bundle.json').read_bytes()
            self.assertEqual(hashlib.sha256(manifest).hexdigest(), row['manifest_sha256'])
            self.assertTrue(json.loads(manifest)['running_exchange_required'])
            renewed.extend(['--recheck-bundle', str(folder), row['manifest_sha256']])
        rechecked = self.cli(*renewed, _FLAG)
        self.assertEqual(rechecked['server_source'], 'running_core')
        self.assertTrue(rechecked['ok'])
        self.assertEqual(len(rechecked['bundles']), 2)
        for bundle in rechecked['bundles']:
            self.assertEqual([r['client_check']['running_exchange'] for r in bundle['clients']], ['passed'] * 2)
        self.assertEqual(files(), before)
        self.assertEqual(config.read_bytes(), original)
