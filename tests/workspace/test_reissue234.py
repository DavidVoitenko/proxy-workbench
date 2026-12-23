"""All-or-nothing batch reissue through the ordinary device-bundle CLI."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn.devices import bundle as device_bundle
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.vpn.devices import test_bundle229 as batch, test_bundle232 as live


_FLAG = '--reissue-batch'


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class BatchReissue(unittest.TestCase):
    cli = batch.BatchTests.cli
    pin = batch.BatchTests.pin
    requirements = batch.BatchTests.requirements
    files = batch.BatchTests.files

    def setUp(self):
        batch.BatchTests.setUp(self)
        self.new = self.home / 'PRIVATE-new'
        self.issue = [_FLAG, str(self.new)]
        self.args = [*self.pairs, *self.options, *self.issue]

    def assert_unpublished(self):
        self.assertFalse(self.new.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_one_approval_and_rename_for_distinct_profiles_with_same_target(self):
        # Give the second fixture a different endpoint for the shared label.
        old = 'sing-box-1.14.0.json'
        profile = self.other / old
        profile.write_bytes(profile.read_bytes().replace(b'8443', b'9443'))
        self.assertNotEqual(profile.read_bytes(), (self.output / old).read_bytes())
        manifest = self.other / 'bundle.json'
        doc = json.loads(manifest.read_bytes())
        doc['profiles'][self.second]['sha256'] = sha256(profile)
        manifest.write_text(json.dumps(doc))
        self.args[5] = sha256(manifest)
        pos = self.args.index(self.second) + 1
        self.args[pos:pos + 2] = self.pin(self.second, name='upgrade', banner='sing-box version 1.15.0')[-2:]
        before = self.files()
        plan = self.cli(*self.args)
        self.assertFalse(plan['written'])
        self.assertTrue(plan['reissue_batch'])
        self.assertEqual([b['directory'] for b in plan['bundles']], ['bundle-01', 'bundle-02'])
        self.assertFalse(any('confirmation' in b for b in plan['bundles']))
        table = self.cli(*self.args, '--table')
        self.assertEqual(table.count('--confirm ' + plan['confirmation']), 1)
        self.assert_unpublished()
        confirm = ['--confirm', plan['confirmation']]
        with patch.object(corporate_bundle, '_publish', wraps=corporate_bundle._publish) as publish, \
                patch.object(device_bundle, '_render', side_effect=AssertionError('must retain exact bytes')):
            result = self.cli(*self.args, *confirm)
        publish.assert_called_once()
        self.assertTrue(result['written'])
        self.assertEqual(self.files(), before)
        self.assertEqual({p.name for p in self.new.iterdir()}, {'bundle-01', 'bundle-02'})
        for path in [self.new, *self.new.rglob('*')]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
        pairs = []
        for index, original in enumerate((self.output, self.other)):
            row = plan['bundles'][index]
            folder = self.new / row['directory']
            self.assertIn(row['directory'], table)
            self.assertIn(row['manifest_sha256'], table)
            self.assertEqual(row['manifest_sha256'], sha256(folder / 'bundle.json'))
            self.assertEqual(result['bundles'][index]['manifest_sha256'], row['manifest_sha256'])
            self.assertTrue(result['bundles'][index]['written'])
            self.assertEqual((folder / 'server.json').read_bytes(), Path(self.snapshot[-1]).read_bytes())
            self.assertEqual((folder / 'sing-box-1.15.0.json').read_bytes(), (original / old).read_bytes())
            saved = json.loads((folder / 'bundle.json').read_bytes())
            self.assertEqual(saved['profiles']['sing-box@1.15.0']['installed'], '1.15.0')
            self.assertEqual(saved.get('client_matrix_required', False), index == 0)
            pairs.extend(['--recheck-bundle', str(folder), row['manifest_sha256']])
        self.assertTrue(self.cli(*pairs, '--verify-files')['ok'])
        self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], 'output_exists')

    def test_approval_binds_order_paths_pins_and_current_policy(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        swapped = self.pairs[3:] + self.pairs[:3] + self.args[6:]
        pins = self.args.copy()
        pins[8:10] = self.pin(self.first, name='another', banner='sing-box version 1.13.5')[-2:]
        for changed in (swapped, pins, [*self.args[:-1], str(self.home / 'elsewhere')]):
            self.assertEqual(self.cli(*changed, *confirm, error=True)['code'], 'plan_changed')
        policy = Path(self.snapshot[-1])
        policy.write_bytes(policy.read_bytes() + b'\n')
        self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], 'plan_changed')
        self.assert_unpublished()

    def test_no_checker_without_valid_inputs_and_explicit_consent(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for extra in (self.issue, ['--verify-files'], ['--reissue', 'PRIVATE'], ['--with-manifest'],
                          ['--confirm', 'PRIVATE', '--confirm', '0' * 64]):
                self.assertEqual(self.cli(*self.args, *extra, error=True)['code'], 'invalid_arguments')
            single = ['--recheck', str(self.output), '--manifest-sha256', self.pairs[2]]
            self.assertEqual(self.cli(*single, *self.options, *self.issue, error=True)['code'], 'invalid_arguments')
            for source in (self.output, self.other):
                error = self.cli(*self.args[:-1], str(source / 'new'), error=True)
                self.assertEqual(error['code'], 'invalid_arguments')
            bad = self.args.copy()
            bad[5] = '0' * 64
            report = self.cli(*bad, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], ['not_run', 'manifest_mismatch'])
            self.base.remove('--confirm-credentials')
            report = self.cli(*self.args, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], ['credential_confirmation_required'] * 2)
            self.base.remove('--confirm-owner')
            self.assertEqual(self.cli(*self.args, error=True)['code'], 'confirmation_required')
        self.assert_unpublished()

    def test_failed_matrix_withholds_entire_batch_even_after_preview(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        self.requirements(**{'sing-box': '1.14.0'})
        for extra in ([], confirm):
            report = self.cli(*self.args, *extra, error=True)
            self.assertEqual([r['code'] for r in report['bundles']], ['client_incompatible', 'ok'])
            self.assertNotIn('confirmation', report)
            self.assertNotIn('manifest_sha256', json.dumps(report))
            self.assert_unpublished()

    def test_staging_failure_or_late_change_cannot_publish_first_bundle(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        write = workspace_transfer._write_exclusive
        for failure, expected in [('write', 'bundle_failed'), ('source', 'changed_file'), ('stage', 'changed_file')]:
            def interfere(fd, folder, name, data, created):
                write(fd, folder, name, data, created)
                if folder.name == 'bundle-02' and name == 'bundle.json':
                    if failure == 'write':
                        raise OSError('PRIVATE')
                    first = self.output if failure == 'source' else folder.parent / 'bundle-01'
                    file = first / 'server.json'
                    content = file.read_bytes()
                    file.write_bytes(bytes([content[0] ^ 1]) + content[1:])

            # Model a volume on which both writes fall in the same clock tick.
            stamp = workspace_transfer._stat_stamp
            original = (self.output / 'server.json').read_bytes()
            with (self.subTest(failure=failure), patch.object(workspace_transfer, '_write_exclusive', interfere),
                  patch.object(workspace_transfer, '_stat_stamp', lambda info: stamp(info)[:4])):
                self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], expected)
                self.assert_unpublished()
            if failure == 'source':
                (self.output / 'server.json').write_bytes(original)

    def test_racing_empty_directory_is_never_replaced(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        publish = corporate_bundle._publish

        def race(fd, source, target):
            os.mkdir(target, 0o700, dir_fd=fd)
            publish(fd, source, target)

        with patch.object(corporate_bundle, '_publish', race):
            self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], 'output_exists')
        self.assertEqual(list(self.new.iterdir()), [])
        self.assertFalse(list(self.home.glob('.pwb-device-*')))


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class RunningReissue(unittest.TestCase):
    cli = batch.BatchTests.cli
    pin = batch.BatchTests.pin
    requirements = batch.BatchTests.requirements
    setUp = live.BatchExchangeGuards.setUp

    def test_live_exchange_and_final_server_identity_cannot_be_skipped(self):
        output = self.home / 'PRIVATE-new'
        args = [*self.pairs, *self.live, _FLAG, str(output)]
        confirm = ['--confirm', self.cli(*args)['confirmation']]
        self.exchange.side_effect = ['passed', 'passed', 'running_exchange_failed']
        report = self.cli(*args, *confirm, error=True)
        self.assertEqual([r['code'] for r in report['bundles']], ['ok', 'client_unverified'])
        self.assertFalse(output.exists())
        self.exchange.side_effect = None
        self.probe.side_effect = [self.instance, self.instance, replace(self.instance, fingerprint=b'b' * 32)]
        self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(output.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))
        self.probe.side_effect = None
        report = self.cli(*args, *confirm)
        for row in report['bundles']:
            doc = json.loads((output / row['directory'] / 'bundle.json').read_bytes())
            self.assertEqual(doc['server_source'], 'running_core')
            self.assertTrue(doc['running_exchange_required'])
