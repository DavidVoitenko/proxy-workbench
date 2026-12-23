"""Batch loopback checks with independent protocol selections and policy updates."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker, bundle_loopback as loopback
from tests.vpn.devices import test_bundle229 as batch, test_devicecompat199 as installed
from tests.vpn.devices import test_kit239 as kit, test_proof227 as matrix


_LOCAL = '--confirm-loopback-check'
_BUNDLE = '--recheck-bundle'


class PairGuards(unittest.TestCase):
    def test_middle_hop_needs_one_client_socket_and_the_exact_server_peer(self):
        prefix = b'p41\nf7\n'
        endpoint = b'n127.0.0.1:49153->127.0.0.1:49154\n'
        result = subprocess.CompletedProcess([], 0, prefix + endpoint, b'')
        with (patch.object(subprocess, 'run', return_value=result),
              patch.object(loopback.mac, '_owns', return_value=True) as owns):
            self.assertTrue(loopback._mac_linked(41, 42, 49154))
            owns.assert_called_once_with(42, 49154, 49153, strict=True)
            owns.return_value = False
            self.assertFalse(loopback._mac_linked(41, 42, 49154))
            owns.reset_mock()
            for output in (b'', prefix + endpoint[:-1], b'p42\nf7\n' + endpoint,
                           prefix + endpoint + b'f8\n' + endpoint, prefix + endpoint.replace(b'49154', b'49155'),
                           prefix + endpoint.replace(b'127.0.0.1:', b'192.0.2.1:', 1)):
                result.stdout = output
                self.assertFalse(loopback._mac_linked(41, 42, 49154))
            owns.assert_not_called()

    def test_staged_version_drift_stops_before_listeners(self):
        pin = checker.Pin(str(Path.cwd() / 'test-pin'), 'a' * 64)
        server = device_bundle._Server(dict(serverVersion='1.19.35'), None, None, None, pin, None)
        with (patch.object(sys, 'platform', 'darwin'), patch.object(os, 'geteuid', return_value=503, create=True),
              patch.object(loopback, '_pair', side_effect=AssertionError('unexpected launch'))):
            for versions in (((1, 19, 34), (1, 14, 9)), ((1, 19, 35), (1, 14, 8))):
                binaries = [nullcontext((None, None, version)) for version in versions]
                with patch.object(checker, '_versioned_binary', side_effect=binaries):
                    self.assertEqual(loopback.check('sing-box', pin, server, 'https', client_version='1.14.9'),
                                     'loopback_version_mismatch')


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class BatchGuards(unittest.TestCase):
    cli = batch.BatchTests.cli
    pin = batch.BatchTests.pin
    requirements = batch.BatchTests.requirements

    def setUp(self):
        batch.BatchTests.setUp(self)
        self.server = checker.Pin(str(self.home / 'PRIVATE-server'), 'a' * 64)
        self.install = self.enterContext(patch.object(checker, 'server_core', return_value=(self.server, '1.19.35')))
        self.exchange = self.enterContext(patch.object(loopback, 'check', return_value='passed'))
        self.output_batch = self.home / 'PRIVATE-updated'
        self.issue = [*self.pairs, *self.options, '--server-data', str(self.home),
                      '--server-minimum', 'sing-box', '1.11.0', '--reissue-batch', str(self.output_batch)]

    def test_one_failed_pair_blocks_every_write_even_after_preview(self):
        plan = self.cli(*self.issue, _LOCAL)
        self.assertEqual(self.exchange.call_count, 3)
        self.assertTrue(plan['loopback_required'])
        self.exchange.side_effect = ['passed', 'passed', 'loopback_mismatch']
        rejected = self.cli(*self.issue, _LOCAL, '--confirm', plan['confirmation'], error=True)
        self.assertEqual([row['code'] for row in rejected['bundles']], ['ok', 'client_unverified'])
        self.assertEqual(rejected['bundles'][1]['clients'][0]['client_check']['loopback_protocols'],
                         {'https': 'loopback_mismatch'})
        self.assertNotIn('confirmation', rejected)
        self.assertNotIn('manifest_sha256', json.dumps(rejected))
        self.assertFalse(self.output_batch.exists())
        self.exchange.side_effect = None
        self.assertEqual(self.cli(*self.issue, '--confirm', plan['confirmation'], error=True)['code'], 'plan_changed')
        self.assertFalse(self.output_batch.exists())

    def test_preflight_validates_every_digest_before_any_exchange(self):
        changed = self.issue.copy()
        changed[5] = 'a' * 64
        report = self.cli(*changed, _LOCAL, error=True)
        self.assertEqual([row['code'] for row in report['bundles']], ['not_run', 'manifest_mismatch'])
        self.install.assert_not_called()
        self.exchange.assert_not_called()
        self.assertFalse(self.output_batch.exists())

    def test_server_change_invalidates_prior_protocol_results(self):
        self.install.side_effect = [(self.server, '1.19.35'), (self.server, '1.19.36')]
        report = self.cli(*self.issue, _LOCAL, error=True)
        self.assertEqual([row['code'] for row in report['bundles']], ['plan_changed'] * 2)
        self.assertEqual(self.exchange.call_count, 3)
        self.assertFalse(self.output_batch.exists())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledBatch(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    run_cli = matrix.InstalledMatrixTests.run_cli

    def assert_exchanges(self, report, expected):
        self.assertTrue(report['ok'])
        self.assertTrue(report['loopback_required'])
        self.assertEqual(report['server_source'], 'installed_core')
        checks = [row['client_check'] for row in report['clients']]
        self.assertEqual([(check['program'], check['loopback_protocols']) for check in checks],
                         [(name, dict.fromkeys(protocols, 'passed')) for name, protocols in expected])
        for check in checks:
            self.assertEqual(check['installed_version'], report['server_version'] if check['program'] == 'mihomo'
                             else self.target.split('@')[1])
            self.assertEqual(check['loopback_status'], 'passed')

    def test_exchanges_before_and_after_policy_update(self):
        # Retain different members for the two clients. The remote DNS
        # marker must never be treated as an ordinary SOCKS5 exchange.
        source = Path(self.base[2])
        plain = source.read_text()
        source.write_text(plain + kit._SOCKS + plain.replace('http:', 'https:') + kit._REMOTE)
        options = [*self.mihomo, *self.sing]
        args = [_LOCAL, '--require-client-matrix', '--per-client-subsets', '--client', 'clash',
                '--client', self.target, *options, '--client-protocols', 'clash', 'https',
                '--client-protocols', self.target, 'http,socks5']
        pending = self.run_cli(*args, error=True)
        self.assertEqual(pending['code'], 'omission_approval_required')
        self.assertEqual([(i['target'], i['record']) for i in pending['omissions']],
                         [('clash', 1), ('clash', 2), ('clash', 4), (self.target, 3), (self.target, 4)])
        self.assertEqual([r['client_check']['loopback_status'] for r in pending['clients']], ['not_run'] * 2)
        args.extend(kit.approvals(pending))
        initial = [('mihomo', ['https']), ('sing-box', ['http', 'socks5'])]
        first = self.run_cli(*args)
        self.assert_exchanges(first, initial)
        self.assert_exchanges(self.run_cli(*args, '--confirm', first['confirmation']), initial)

        # An older offline bundle can opt in while the first already requires exchanges.
        source.write_text(plain)
        other = self.home / 'PRIVATE-other'
        self.base[self.base.index('--output') + 1] = str(other)
        args = ['--client', 'clash', *self.mihomo]
        second = self.run_cli(*args)
        self.assertTrue(self.run_cli(*args, '--confirm', second['confirmation'])['written'])
        originals = {p: p.read_bytes() for folder in (self.output, other) for p in folder.iterdir()}
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials']
        pairs = [_BUNDLE, str(self.output), first['manifest_sha256'], _BUNDLE, str(other), second['manifest_sha256']]
        output = self.home / 'PRIVATE-updated'
        issue = ['--reissue-batch', str(output)]
        # The newer server minimum blocks sing-box before any exchange for that client.
        blocked = self.run_cli(*pairs, _LOCAL, *options[:-1], '2.0.0', *issue, error=True)
        self.assertEqual([b['code'] for b in blocked['bundles']], ['client_incompatible', 'ok'])
        rejected = blocked['bundles'][0]['clients'][1]['client_check']
        self.assertEqual(rejected['unmet_minimums'], ['server'])
        self.assertEqual(rejected['loopback_protocols'], {'http': 'not_run', 'socks5': 'not_run'})
        self.assertFalse(output.exists())

        release = self.target.split('@')[1]
        options[-1] = release
        args = [*pairs, _LOCAL, *options, *issue, '--client-protocols', 'bundle-01/' + self.target, 'socks5']
        pending = self.run_cli(*args, error=True)
        self.assertEqual(pending['code'], 'omission_approval_required')
        approval = kit.approvals(pending['bundles'][0])
        self.assertEqual(approval[:3], ['--approve-client-omission', 'bundle-01/' + self.target, '1'])
        args.extend(approval)
        plan = self.run_cli(*args)
        self.assertTrue(plan['loopback_required'])
        self.assertFalse(output.exists())
        done = self.run_cli(*args, '--confirm', plan['confirmation'])
        self.assertTrue(done['written'])
        renewed = []
        for row in done['bundles']:
            folder = output / row['directory']
            raw = (folder / 'bundle.json').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['manifest_sha256'])
            self.assertTrue(json.loads(raw)['loopback_required'])
            self.assertEqual(json.loads((folder / 'server.json').read_bytes())['minClientVer']['sing-box'], release)
            renewed.extend([_BUNDLE, str(folder), row['manifest_sha256']])
        saved = self.run_cli(*renewed, *options, _LOCAL)
        for report in (plan, done, saved):
            self.assert_exchanges(report['bundles'][0], [('mihomo', ['https']), ('sing-box', ['socks5'])])
            self.assert_exchanges(report['bundles'][1], [('mihomo', ['http'])])
            self.assertEqual([r['included_records'] for r in report['bundles'][0]['clients']], [[3], [2]])
        refused = self.run_cli(*renewed, *options, error=True)
        self.assertEqual([b['code'] for b in refused['bundles']], ['loopback_confirmation_required'] * 2)
        self.assertEqual({p: p.read_bytes() for p in originals}, originals)
