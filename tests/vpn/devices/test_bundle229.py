"""Offline batch rechecks through the ordinary device-bundle command."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from tests.vpn.devices import test_devicecompat199 as installed, test_proof227 as matrix


_FLAG = '--recheck-bundle'


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class BatchTests(unittest.TestCase):
    cli = matrix.MatrixTests.cli
    pin = matrix.MatrixTests.pin
    requirements = matrix.MatrixTests.requirements

    def setUp(self):
        matrix.MatrixTests.setUp(self)
        self.other = self.home / 'PRIVATE-other'
        self.pairs = []
        for directory, options in [
            (self.output, ['--require-client-matrix', *self.export]),
            (self.other, ['--client', self.second, *self.two, '--confirm-client-check',
                          *self.snapshot, '--with-manifest']),
        ]:
            self.base[self.base.index('--output') + 1] = str(directory)
            plan = self.cli(*options)
            self.assertTrue(self.cli(*options, '--confirm', plan['confirmation'])['written'])
            self.pairs.extend([_FLAG, str(directory), plan['manifest_sha256']])
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials']
        self.enterContext(patch.object(checker, 'server_core', side_effect=AssertionError('unexpected probe')))

    def files(self):
        return {p: (p.stat().st_ctime_ns, p.read_bytes())
                for folder in (self.output, self.other) for p in folder.iterdir()}

    def test_shared_target_distinct_matrix_and_policy_verdicts(self):
        before = self.files()
        result = self.cli(*self.pairs, *self.options)
        self.assertEqual(result['schema'], 'device-bundle-batch/1')
        self.assertTrue(result['ok'])
        self.assertFalse(result['written'])
        self.assertNotIn('confirmation', result)
        self.assertNotIn(self.pairs[2], json.dumps(result))
        first, second = result['bundles']
        self.assertEqual([(r['index'], r['code'], len(r['clients'])) for r in result['bundles']],
                         [(1, 'ok', 2), (2, 'ok', 1)])
        self.assertTrue(first['client_matrix_required'])
        self.assertNotIn('client_matrix_required', second)
        self.requirements(**{'sing-box': '1.14.0'})
        report = self.cli(*self.pairs, *self.options, error=True)
        self.assertEqual(report['code'], 'batch_failed')
        self.assertEqual([r['code'] for r in report['bundles']], ['client_incompatible', 'ok'])
        table = self.cli(*self.pairs, *self.options, '--table', error=True)
        for label in ('Bundle 1 client_incompatible', 'version_too_old', 'Bundle 2 ok', 'Batch batch_failed'):
            self.assertIn(label, table)
        self.assertEqual(before, self.files())

    def test_no_downgrade_of_saved_matrix_or_consent(self):
        changed = self.options.copy()
        changed[2:4] = self.two[2:4]
        report = self.cli(*self.pairs, *changed, error=True)
        self.assertEqual([r['code'] for r in report['bundles']], ['duplicate_client', 'ok'])
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            report = self.cli(*self.pairs, *self.options, '--require-client-matrix', error=True)
            self.assertEqual(report['bundles'][1]['code'], 'multiple_clients_required')
            self.base.remove('--confirm-credentials')
            report = self.cli(*self.pairs, *self.options, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], ['credential_confirmation_required'] * 2)
            self.base.remove('--confirm-owner')
            self.assertEqual(self.cli(*self.pairs, *self.options, error=True)['code'], 'confirmation_required')

    def test_reject_write_network_or_ambiguous_options_before_checking(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for extra in (['--reissue', 'PRIVATE'], ['--confirm', '0' * 64], ['--output', 'PRIVATE'],
                          ['--with-manifest'], ['--input', 'PRIVATE'], ['--client', 'clash'],
                          ['--running-server', '123', 'PRIVATE'], ['--confirm-loopback-check'],
                          ['--confirm-running-exchange'], ['--manifest-sha256', '0' * 64], ['--recheck', 'PRIVATE']):
                self.assertEqual(self.cli(*self.pairs, *self.options, *extra, error=True)['code'], 'invalid_arguments')
            for options, code in [
                (self.options[:-2], 'server_probe_required'),
                (self.options[:-3] + self.snapshot, 'client_confirmation_required'),
                (self.options[len(self.one):], 'missing_client_pin'),
                (self.options + self.one, 'invalid_client_pin'),
                (self.options[:4] + self.options[len(self.one):], 'missing_client_minimum'),
                (self.options + self.snapshot, 'invalid_server_requirements'),
            ]:
                self.assertEqual(self.cli(*self.pairs, *options, error=True)['code'], code)

    def test_invalid_later_bundle_prevents_any_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for value, code in [('PRIVATE-hash', 'trusted_sha256_required'), (self.pairs[2], 'manifest_mismatch')]:
                report = self.cli(*self.pairs[:-1], value, *self.options, error=True)
                self.assertEqual([r['code'] for r in report['bundles']], ['not_run', code])
            profile = self.other / 'sing-box-1.14.0.json'
            profile.write_bytes(profile.read_bytes() + b'\n')
            report = self.cli(*self.pairs, *self.options, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], ['not_run', 'profile_mismatch'])
            manifest = self.other / 'bundle.json'
            original = json.loads(manifest.read_bytes())
            for source, code in [('running_core', 'running_server_required'), ('installed_core', 'loopback_confirmation_required')]:
                doc = dict(original, server_source=source) if source == 'running_core' else dict(original, loopback_required=True)
                if source == 'installed_core':
                    del doc['server_source']
                manifest.write_text(json.dumps(doc))
                trusted = hashlib.sha256(manifest.read_bytes()).hexdigest()
                report = self.cli(*self.pairs[:-1], trusted, *self.options, error=True)
                self.assertEqual(report['bundles'][1]['code'], code)

    def test_directory_identity_count_and_profile_budget(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for pairs in (self.pairs[:3], self.pairs[:3] * 17):
                self.assertEqual(self.cli(*pairs, *self.options, error=True)['code'], 'invalid_arguments')
            duplicate = [*self.pairs[:3], _FLAG, str(self.output) + '/.', self.pairs[2]]
            report = self.cli(*duplicate, *self.options, error=True)
            self.assertEqual(report['bundles'][1]['code'], 'duplicate_bundle')
            many = self.pairs[:3]
            for i in range(8):
                folder = shutil.copytree(self.output, self.home / f'PRIVATE-{i}')
                many.extend([_FLAG, str(folder), self.pairs[2]])
            report = self.cli(*many, *self.options, error=True)
            self.assertEqual(report['bundles'][-1]['code'], 'too_many_profiles')

    def test_later_check_cannot_leave_earlier_result_stale(self):
        check = checker.check
        for path, codes in [(self.output / 'bundle.json', ['changed_file', 'ok']),
                            (Path(self.snapshot[-1]), ['plan_changed'] * 2)]:
            def change(*args, **kwargs):
                result = check(*args, **kwargs)
                if calls.call_count == 3:
                    path.write_bytes(path.read_bytes())
                return result

            with patch.object(checker, 'check', side_effect=change) as calls:
                report = self.cli(*self.pairs, *self.options, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], codes)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledBatchTests(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    run_cli = matrix.InstalledMatrixTests.run_cli

    def test_two_bundles_one_installed_core(self):
        pairs = []
        for directory, clients in [(self.output, ['--client', 'clash', *self.mihomo]),
                                   (self.home / 'PRIVATE-other', ['--client', self.target, *self.sing,
                                    '--confirm-client-check', '--server-data', str(self.home / 'local')])]:
            self.base[self.base.index('--output') + 1] = str(directory)
            plan = self.run_cli(*clients)
            self.assertTrue(self.run_cli(*clients, '--confirm', plan['confirmation'])['written'])
            pairs.extend([_FLAG, str(directory), plan['manifest_sha256']])
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials', *pairs]
        report = self.run_cli(*self.mihomo, *self.sing)
        self.assertEqual(report['server_source'], 'installed_core')
        self.assertEqual([r['clients'][0]['client_check']['program'] for r in report['bundles']],
                         ['mihomo', 'sing-box'])
        failed = self.run_cli(*self.mihomo, *self.sing[:-1], '2.0.0', error=True)
        self.assertEqual([r['code'] for r in failed['bundles']], ['ok', 'client_incompatible'])
