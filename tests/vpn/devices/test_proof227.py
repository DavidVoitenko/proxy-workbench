"""Require the full offline client matrix before the first export and after upgrades."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from tests.vpn import test_bundle_compat168 as policy
from tests.vpn.devices import test_client_versions149 as clients
from tests.vpn.devices import test_devicecompat199 as installed


_FLAG = '--require-client-matrix'


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class MatrixTests(unittest.TestCase):
    cli = clients.ClientVersions.cli
    pin = clients.ClientVersions.pin
    requirements = policy.BundleMinimumTests.requirements

    def setUp(self):
        clients.ClientVersions.setUp(self)
        self.first = 'sing-box@1.13.5'
        self.second = 'sing-box@1.14.0'
        self.snapshot = self.requirements(**{'sing-box': '1.11.0'})
        self.one = [*self.pin(self.first, name='first', banner='sing-box version 1.13.5')[2:],
                    '--minimum-client', self.first, '1.11.0']
        self.two = [*self.pin(self.second, name='second')[2:], '--minimum-client', self.second, '1.11.0']
        self.options = [*self.one, *self.two, '--confirm-client-check', *self.snapshot]
        self.export = ['--client', self.first, '--client', self.second, *self.options, '--with-manifest']

    def test_matrix_requires_pins_and_one_server_policy_before_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for args, code in [
                (['--client', self.first, *self.one, '--confirm-client-check', *self.snapshot],
                 'multiple_clients_required'),
                (self.export[:4] + self.options[:-2], 'server_probe_required'),
                (self.export[:4] + self.one + ['--confirm-client-check', *self.snapshot], 'missing_client_pin'),
                (self.export + ['--client', 'links'], 'missing_client_pin'),
                (self.export[:4] + self.snapshot, 'missing_client_pin'),
            ]:
                self.assertEqual(self.cli(_FLAG, *args, error=True)['code'], code)

    def test_failed_preview_and_confirm_keep_every_row_but_no_partial_approval(self):
        token = self.cli(_FLAG, *self.export)['confirmation']
        self.assertEqual(self.cli(*self.export, '--confirm', token, error=True)['code'], 'plan_changed')
        self.requirements(**{'sing-box': '1.14.0'})
        self.assertTrue(self.cli(*self.export)['confirmation'])
        for extra in ([], ['--confirm', token]):
            report = self.cli(_FLAG, *self.export, *extra, error=True)
            self.assertEqual(report['code'], 'client_incompatible')
            self.assertEqual([r['client_check']['status'] for r in report['clients']], ['version_too_old', 'passed'])
            self.assertIsNone(report['confirmation'])
            self.assertNotIn('manifest_sha256', report)
            self.assertFalse(self.output.exists())
        table = self.cli(_FLAG, *self.export, '--table', error=True)
        self.assertIn('Bundle withheld', table)
        self.assertIn('version_too_old', table)
        self.assertIn('passed, compatible', table)

    def test_stale_snapshot_or_profile_cannot_pass_ci_preview(self):
        check = checker.check
        for path in (Path(self.snapshot[-1]), Path(self.base[2])):
            def change(*args, **kwargs):
                result = check(*args, **kwargs)
                if args[1] == '1.14.0':
                    path.write_bytes(path.read_bytes())
                return result

            with patch.object(checker, 'check', side_effect=change):
                self.assertEqual(self.cli(_FLAG, *self.export, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())

    def test_recheck_cannot_count_a_single_upgraded_release_twice(self):
        plan = self.cli(_FLAG, *self.export)
        self.assertTrue(self.cli(_FLAG, *self.export, '--confirm', plan['confirmation'])['written'])
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        changed = self.options.copy()
        changed[2:4] = self.pin(self.first, name='upgraded')[-2:]
        new = self.home / 'new'
        for extra in ([], ['--reissue', str(new)]):
            result = self.cli(*changed, *extra, error=True)
            self.assertEqual(result['code'], 'duplicate_client')
            self.assertTrue(result['client_matrix_required'])
            self.assertEqual([row['client_check']['installed_version'] for row in result['clients']], ['1.14.0'] * 2)
            self.assertFalse(result.get('confirmation'))
            self.assertFalse(new.exists())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledMatrixTests(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp

    def run_cli(self, *options, error=False):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *self.base, *options],
                                capture_output=True, text=True, timeout=65)
        self.assertEqual(result.stderr, '')
        self.assertNotIn('PRIVATE', result.stdout)
        self.assertNotIn('private-host', result.stdout)
        self.assertEqual(result.returncode, 2 if error else 0, result.stdout)
        return json.loads(result.stdout)

    def test_installed_server_two_installed_clients_and_reissue(self):
        options = [*self.mihomo, *self.sing]
        export = [_FLAG, '--client', 'clash', '--client', self.target]
        plan = self.run_cli(*export, *options)
        self.assertEqual(plan['server_source'], 'installed_core')
        self.assertEqual([(r['client_check']['program'], r['client_check']['installed_version'],
                           r['client_check']['compatibility']) for r in plan['clients']],
                         [('mihomo', plan['server_version'], 'compatible'),
                          ('sing-box', self.target.split('@')[1], 'compatible')])
        self.assertFalse(self.output.exists())
        wrong = options.copy()
        wrong[wrong.index(self.target) + 2] = '0' * 64
        refused = self.run_cli(*export, *wrong, '--confirm', plan['confirmation'], error=True)
        self.assertEqual(refused['code'], 'client_unverified')
        self.assertEqual([row['client_check']['status'] for row in refused['clients']], ['passed', 'wrong_hash'])
        self.assertFalse(self.output.exists())
        self.assertTrue(self.run_cli(*export, *options, '--confirm', plan['confirmation'])['written'])
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        old = {p.name: p.read_bytes() for p in self.output.iterdir()}
        self.assertTrue(json.loads(old['bundle.json'])['client_matrix_required'])
        downgrade = [*self.mihomo[:-5], *self.sing[:-3], '--server-requirements', str(self.output / 'server.json')]
        self.assertEqual(self.run_cli(*downgrade, error=True)['code'], 'server_probe_required')
        new = self.home / 'new'
        issue = ['--reissue', str(new)]
        upgraded = self.run_cli(*issue, *options)
        self.assertTrue(upgraded['client_matrix_required'])
        failure = self.run_cli(*issue, *options[:-1], '2.0.0', '--confirm', upgraded['confirmation'], error=True)
        self.assertEqual(failure['code'], 'client_incompatible')
        self.assertFalse(new.exists())
        self.assertTrue(self.run_cli(*issue, *options, '--confirm', upgraded['confirmation'])['written'])
        self.assertEqual(old, {p.name: p.read_bytes() for p in new.iterdir()})
        self.assertEqual(old, {p.name: p.read_bytes() for p in self.output.iterdir()})
