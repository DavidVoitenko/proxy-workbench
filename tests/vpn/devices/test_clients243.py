"""Recheck the same saved target with each recipient's own pinned installation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle
from tests.vpn.devices import test_devicecompat199 as installed, test_kit239 as kit, test_kit240 as selections
from tests.vpn.devices import test_proof227 as matrix


def pairs(first, second, digest):
    return ['--recheck-bundle', str(first), digest, '--recheck-bundle', str(second), digest]


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class SeparateClients(unittest.TestCase):
    cli = selections.ReissueSelections.cli
    pin = selections.ReissueSelections.pin
    requirements = selections.ReissueSelections.requirements

    def setUp(self):
        selections.ReissueSelections.setUp(self)
        other = shutil.copytree(self.output, self.home / 'PRIVATE-other')
        self.pairs = pairs(self.output, other, self.digest)
        self.first_device = 'bundle-01/' + self.second
        self.other_device = 'bundle-02/' + self.second
        self.upgrade = self.pin(self.second, name='upgrade', banner='sing-box version 1.15.0')[-2:]
        self.common = [*self.pairs, *self.one, '--confirm-client-check', *self.snapshot,
                       '--reissue-batch', str(self.new)]
        self.checks = ['--check-client', self.first_device, *self.two[2:4],
                       '--check-client', self.other_device, *self.upgrade]
        self.limits = ['--minimum-client', self.first_device, '1.11.0',
                       '--minimum-client', self.other_device, '1.14.0']

    def test_separate_upgrades_keep_selections_and_bind_each_program(self):
        args = [*self.common, *self.checks, *self.limits, kit._LIMIT, self.other_device, 'https']
        pending = self.cli(*args, error=True)
        approval = kit.approvals(pending['bundles'][1])
        self.assertEqual(approval[:3], [kit._APPROVE, self.other_device, '2'])
        # Changing even the other recipient's pin invalidates the omission.
        changed = args.copy()
        start = changed.index(self.first_device) + 1
        changed[start:start + 2] = self.pin(self.second, name='replacement')[-2:]
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            self.assertEqual(self.cli(*changed, *approval, error=True)['code'], 'invalid_omission_approval')
        plan = self.cli(*args, *approval)
        rows = [bundle['clients'][1] for bundle in plan['bundles']]
        self.assertEqual([r['included_records'] for r in rows], [[2, 3], [3]])
        self.assertEqual([r['filename'] for r in rows], ['sing-box-1.14.0.json', 'sing-box-1.15.0.json'])
        self.assertFalse(self.new.exists())
        done = self.cli(*args, *approval, '--confirm', plan['confirmation'])
        for bundle, label in zip(done['bundles'], [self.second, 'sing-box@1.15.0'], strict=True):
            folder = self.new / bundle['directory']
            manifest = json.loads((folder / 'bundle.json').read_bytes())
            self.assertIn(label, manifest['profiles'])
            self.assertEqual(manifest['per_client_subsets']['client_protocols'][label],
                             bundle['clients'][1]['client_protocols'])
            self.assertTrue(self.cli(*selections.single(folder, bundle['manifest_sha256']), '--verify-files')['ok'])
        self.assertEqual((self.new / 'bundle-01' / rows[0]['filename']).read_bytes(),
                         (self.output / rows[0]['filename']).read_bytes())

    def test_current_server_policy_blocks_only_the_old_installation(self):
        self.requirements(**{'sing-box': '1.14.5'})
        args = [*self.common, *self.checks, *self.two[4:]]
        start = args.index(self.first) + 1
        args[start:start + 2] = self.pin(self.first, name='shared', banner='sing-box version 1.14.9')[-2:]
        result = self.cli(*args, error=True)
        self.assertEqual([row['code'] for row in result['bundles']], ['client_incompatible', 'ok'])
        old, upgraded = [b['clients'][1]['client_check'] for b in result['bundles']]
        self.assertEqual(old['unmet_minimums'], ['server'])
        self.assertNotIn('unmet_minimums', upgraded)
        self.assertFalse(result.get('confirmation'))
        table = self.cli(*args, '--table', error=True)
        self.assertEqual(table.count('Unmet minimums server'), 1)
        self.assertIn('Server minimum 1.11.0 -> 1.14.5', table)
        self.assertFalse(self.new.exists())

    def test_no_overlaps_unknown_or_incomplete_assignments_before_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for checks, limits, code in [
                (self.checks[:4], self.limits, 'missing_client_pin'),
                (self.checks, self.limits[:3], 'missing_client_minimum'),
                (self.checks + self.two[:4], self.limits, 'invalid_client_pin'),
                (self.checks, self.limits + self.two[4:], 'invalid_client_minimum'),
                (self.checks * 2, self.limits, 'invalid_client_pin'),
                (self.checks, self.limits * 2, 'invalid_client_minimum'),
            ]:
                self.assertEqual(self.cli(*self.common, *checks, *limits, error=True)['code'], code)
            for wrong in ['bundle-1/', 'bundle-03/', '/', 'bundle-01/bundle-02/']:
                checks = [wrong + self.second if x == self.first_device else x for x in self.checks]
                self.assertEqual(self.cli(*self.common, *checks, *self.limits, error=True)['code'], 'invalid_client_pin')
            self.assertFalse(self.cli(*self.issue, *self.checks, error=True)['ok'])
        self.assertFalse(self.new.exists())

    def test_recheck_each_pin_at_publication_and_bind_assignment_to_confirmation(self):
        args = [*self.common, *self.checks, *self.two[4:]]
        token = self.cli(*args)['confirmation']
        swapped = [self.other_device if x == self.first_device else self.first_device if x == self.other_device else x
                   for x in args]
        self.assertEqual(self.cli(*swapped, '--confirm', token, error=True)['code'], 'plan_changed')
        publish = device_bundle._publish

        def replace_pin(*args, **kwargs):
            Path(self.upgrade[0]).write_text('changed')
            return publish(*args, **kwargs)

        with patch.object(device_bundle, '_publish', replace_pin):
            self.assertEqual(self.cli(*args, '--confirm', token, error=True)['code'], 'plan_changed')
        self.assertFalse(self.new.exists())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledClients(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    run_cli = matrix.InstalledMatrixTests.run_cli

    def test_local_core_differentiates_policy_rejection_and_unverified_program(self):
        export = ['--require-client-matrix', '--client', 'clash', '--client', self.target, *self.mihomo, *self.sing]
        plan = self.run_cli(*export)
        self.run_cli(*export, '--confirm', plan['confirmation'])
        other = shutil.copytree(self.output, self.home / 'PRIVATE-other')
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials',
                     *pairs(self.output, other, plan['manifest_sha256'])]
        first = 'bundle-01/' + self.target
        second = 'bundle-02/' + self.target
        new = self.home / 'PRIVATE-updated'
        args = [*self.mihomo, '--server-minimum', 'sing-box', '1.14.0', '--reissue-batch', str(new),
                '--check-client', first, *self.sing[2:4], '--check-client', second, *self.sing[2:4],
                '--minimum-client', first, '1.11.0', '--minimum-client', second, '1.14.0']
        plan = self.run_cli(*args)
        self.assertEqual(plan['server_source'], 'installed_core')
        self.assertFalse(new.exists())
        bad = args.copy()
        bad[bad.index(first) + 2] = '0' * 64
        bad[-1] = '1.15.0'
        blocked = self.run_cli(*bad, '--confirm', plan['confirmation'], error=True)
        self.assertEqual([b['code'] for b in blocked['bundles']], ['client_unverified', 'client_incompatible'])
        unknown, old = [b['clients'][1]['client_check'] for b in blocked['bundles']]
        self.assertEqual(unknown['status'], 'wrong_hash')
        self.assertNotIn('unmet_minimums', unknown)
        self.assertEqual(old['previous_server_minimum_version'], '1.11.0')
        self.assertEqual(old['server_minimum_version'], '1.14.0')
        self.assertEqual(old['unmet_minimums'], ['approved'])
        self.assertFalse(new.exists())
        done = self.run_cli(*args, '--confirm', plan['confirmation'])
        self.assertTrue(done['written'])
        for bundle in done['bundles']:
            for row in bundle['clients']:
                self.assertEqual(row['client_check']['status'], 'passed')
                self.assertEqual((new / bundle['directory'] / row['filename']).read_bytes(),
                                 (self.output / row['filename']).read_bytes())
