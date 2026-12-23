"""Reissue approved per-client selections through the public bundle command."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn.devices import bundle_check as checker
from tests.vpn.devices import test_devicecompat199 as installed, test_kit239 as kit, test_proof227 as matrix


def single(folder, digest):
    return ['--recheck', str(folder), '--manifest-sha256', digest]


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class ReissueSelections(unittest.TestCase):
    cli = kit.ClientSelections.cli
    pin = kit.ClientSelections.pin
    requirements = kit.ClientSelections.requirements

    def setUp(self):
        kit.ClientSelections.setUp(self)
        export = [*self.args, *kit.approvals(self.cli(*self.args, error=True))]
        plan = self.cli(*export)
        self.cli(*export, '--confirm', plan['confirmation'])
        self.digest = plan['manifest_sha256']
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials']
        self.new = self.home / 'PRIVATE-new'
        self.issue = [*single(self.output, self.digest), *self.options, '--reissue', str(self.new)]
        self.change = [kit._LIMIT, self.second, 'https']

    def test_reissue_after_upgrade_then_narrow_and_reissue_again(self):
        args = self.issue.copy()
        i = args.index(self.second) + 1
        args[i:i + 2] = self.pin(self.second, name='upgrade', banner='sing-box version 1.15.0')[-2:]
        plan = self.cli(*args)
        self.assertEqual([r['included_records'] for r in plan['clients']], [[3], [2, 3]])
        self.assertEqual(plan['omissions'], [])
        done = self.cli(*args, '--confirm', plan['confirmation'])
        upgraded = 'sing-box@1.15.0'
        self.assertEqual((self.new / 'sing-box-1.15.0.json').read_bytes(),
                         (self.output / 'sing-box-1.14.0.json').read_bytes())
        next_dir = self.home / 'next'
        options = [upgraded if arg == self.second else arg for arg in args[4:-2]]
        args = [*single(self.new, done['manifest_sha256']), *options, '--reissue', str(next_dir),
                kit._LIMIT, upgraded, 'https']
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected checker')):
            pending = self.cli(*args, error=True)
            self.assertEqual(pending['code'], 'omission_approval_required')
            self.assertEqual([r['client_check']['status'] for r in pending['clients']], ['not_run'] * 2)
            self.assertEqual(pending['clients'][1]['previous_included_records'], [2, 3])
            self.assertEqual(pending['clients'][1]['omitted_records'], [2])
            approval = kit.approvals(pending)
            self.assertEqual(approval[:3], [kit._APPROVE, upgraded, '2'])
            self.assertIn(' '.join(approval), self.cli(*args, '--table', error=True))
            for bad in ([*args, *approval, *approval], [*args, *approval[:-1], '0' * 64],
                        [*args, '--reissue-batch', 'PRIVATE', *approval]):
                self.assertFalse(self.cli(*bad, error=True)['ok'])
        args.extend(approval)
        plan = self.cli(*args)
        self.assertTrue(plan['omissions'][0]['approved'])
        with patch.object(checker, 'check', wraps=checker.check) as calls:
            done = self.cli(*args, '--confirm', plan['confirmation'])
        checked = [c.args[3] for c in calls.call_args_list if c.args[3] is not None]
        self.assertEqual(checked, [(next_dir / r['filename']).read_bytes() for r in done['clients']])
        self.assertEqual([r['server_port'] for r in json.loads(checked[1])['outbounds'][1:]], [8443])
        self.assertEqual([r['output_records'] for r in done['clients']], [[3], [3]])
        args = [*single(next_dir, done['manifest_sha256']), *options, '--reissue', str(self.home / 'again')]
        again = self.cli(*args)
        self.assertEqual(again['omissions'], [])
        self.assertEqual([r['client_protocols'] for r in again['clients']], [['https']] * 2)
        self.assertEqual(again['manifest_sha256'], done['manifest_sha256'])

    def test_reject_invalid_limits_and_inconsistent_manifest_before_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected checker')):
            for flags, code in (([kit._LIMIT, self.first, 'https,socks5'], 'invalid_client_protocols'),
                                ([kit._LIMIT, self.second, 'http'], 'empty_client_subset'),
                                (self.change * 2, 'invalid_client_protocols')):
                self.assertEqual(self.cli(*self.issue, *flags, error=True)['code'], code)
            path = self.output / 'bundle.json'
            original = path.read_bytes()
            for key, value in [('record_order', [1, 2, 2]), ('record_order', [True, 2, 3]),
                               ('record_protocols', ['socks5h', 'http', 'https']),
                               ('client_protocols', {self.first: ['https'], self.second: ['https']})]:
                doc = json.loads(original)
                doc['per_client_subsets'][key] = value
                path.write_text(json.dumps(doc))
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                args = single(self.output, digest)
                self.assertEqual(self.cli(*args, *self.issue[4:], error=True)['code'], 'invalid_manifest')
                self.assertFalse(self.cli(*args, '--verify-files', error=True)['ok'])
            self.assertEqual(self.cli(*self.issue, error=True)['code'], 'manifest_mismatch')
        self.assertFalse(self.new.exists())

    def test_batch_approval_is_scoped_to_recipient_and_entire_batch(self):
        other = self.home / 'PRIVATE-other'
        shutil.copytree(self.output, other)
        pairs = ['--recheck-bundle', str(self.output), self.digest, '--recheck-bundle', str(other), self.digest]
        options = [*self.options, '--reissue-batch', str(self.new), kit._LIMIT, 'bundle-02/' + self.second, 'https']
        args = pairs + options
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected checker')):
            pending = self.cli(*args, error=True)
            self.assertIsNone(pending['confirmation'])
            self.assertEqual(pending['bundles'][0]['omissions'], [])
            approval = kit.approvals(pending['bundles'][1])
            self.assertEqual(approval[1], 'bundle-02/' + self.second)
            self.assertIn(' '.join(approval), self.cli(*args, '--table', error=True))
            for changed in (pairs[3:] + pairs[:3] + options, args[:-4] + [str(self.home / 'else')] + args[-3:]):
                self.assertEqual(self.cli(*changed, *approval, error=True)['code'], 'invalid_omission_approval')
        args.extend(approval)
        plan = self.cli(*args)
        args.extend(['--confirm', plan['confirmation']])
        profile = other / 'sing-box-1.14.0.json'
        old = profile.read_bytes()
        profile.write_bytes(old + b' ')
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected checker')):
            self.assertEqual(self.cli(*args, error=True)['bundles'][1]['code'], 'profile_mismatch')
        self.assertFalse(self.new.exists())
        profile.write_bytes(old)
        with patch.object(corporate_bundle, '_publish', wraps=corporate_bundle._publish) as publish:
            done = self.cli(*args)
        publish.assert_called_once()
        for index, bundle in enumerate(done['bundles']):
            folder = self.new / bundle['directory']
            self.assertTrue(self.cli(*single(folder, bundle['manifest_sha256']), '--verify-files')['ok'])
            self.assertEqual(bundle['clients'][1]['included_records'], [3] if index else [2, 3])
            self.assertEqual((folder / profile.name).read_bytes() == old, index == 0)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledReissue(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    run_cli = matrix.InstalledMatrixTests.run_cli

    def test_pinned_clients_recheck_each_changed_profile_at_publication(self):
        source = Path(self.base[2])
        source.write_text(source.read_text() + kit._SOCKS + kit._REMOTE)
        options = [*self.mihomo, *self.sing]
        args = [kit._MATRIX, kit._MODE, '--client', 'clash', '--client', self.target,
                *options, kit._LIMIT, self.target, 'http']
        args.extend(kit.approvals(self.run_cli(*args, error=True)))
        plan = self.run_cli(*args)
        self.run_cli(*args, '--confirm', plan['confirmation'])
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials']
        original = plan['manifest_sha256']
        new = self.home / 'new'
        args = [*single(self.output, plan['manifest_sha256']), *options, '--reissue', str(new),
                kit._LIMIT, 'clash', 'http']
        refused = self.run_cli(*args, error=True)
        self.assertEqual(kit.approvals(refused)[:3], [kit._APPROVE, 'clash', '2'])
        args.extend(kit.approvals(refused))
        plan = self.run_cli(*args)
        self.assertFalse(new.exists())
        done = self.run_cli(*args, '--confirm', plan['confirmation'])
        self.assertEqual([c['client_check']['status'] for c in done['clients']], ['passed'] * 2)
        rows = json.loads((new / done['clients'][0]['filename']).read_bytes())['proxies']
        self.assertEqual([r['port'] for r in rows], [8443])
        self.assertTrue(self.run_cli(*single(new, done['manifest_sha256']), '--verify-files')['ok'])

        batch = self.home / 'batch'
        args = ['--recheck-bundle', str(self.output), original, '--recheck-bundle', str(new), done['manifest_sha256'],
                *options, '--reissue-batch', str(batch), kit._LIMIT, 'bundle-01/clash', 'http']
        pending = self.run_cli(*args, error=True)
        args.extend(kit.approvals(pending['bundles'][0]))
        plan = self.run_cli(*args)
        done = self.run_cli(*args, '--confirm', plan['confirmation'])
        self.assertTrue(done['written'])
        self.assertEqual([r['client_check']['status'] for b in done['bundles'] for r in b['clients']], ['passed'] * 4)
        for bundle in done['bundles']:
            manifest = batch / bundle['directory'] / 'bundle.json'
            self.assertEqual(bundle['manifest_sha256'], hashlib.sha256(manifest.read_bytes()).hexdigest())
