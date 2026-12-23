"""A single reviewed set of URI records for every pinned device client."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_devicecompat199 as installed, test_proof227 as matrix


_MATRIX = '--require-client-matrix'
_SKIP = '--approve-omission'
_REMOTE = 'socks5h://PRIVATE-login:PRIVATE-password@private-host.invalid:1080\n'
_REASON = 'remote_dns_marker_not_representable'


def approval(row):
    return [_SKIP, str(row['record']), row['approval_sha256']]


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class MatrixSubset(unittest.TestCase):
    cli = matrix.MatrixTests.cli
    pin = matrix.MatrixTests.pin
    requirements = matrix.MatrixTests.requirements

    def setUp(self):
        matrix.MatrixTests.setUp(self)
        self.source = Path(self.base[2])
        self.kept = self.source.read_text()
        self.original = _REMOTE + self.kept + _REMOTE.replace('1080', '1081')
        self.source.write_text(self.original)
        self.args = [_MATRIX, *self.export]

    def preview(self):
        report = self.cli(*self.args, error=True)
        self.assertEqual(report['code'], 'omission_approval_required')
        self.assertFalse(report['written'])
        self.assertIsNone(report['confirmation'])
        self.assertNotIn('manifest_sha256', report)
        for row in report['clients']:
            self.assertEqual(row['rejected'], {_REASON: [1, 3]})
            self.assertEqual(row['client_check']['status'], 'not_run')
        rows = report['omissions']
        self.assertEqual([(r['record'], r['reason'], r['protocol'], r['approved']) for r in rows],
                         [(1, _REASON, 'socks5h', False), (3, _REASON, 'socks5h', False)])
        self.assertNotEqual(rows[0]['approval_sha256'], rows[1]['approval_sha256'])
        return [approval(r) for r in rows]

    def test_partial_duplicate_extra_wrong_and_reused_approvals_fail_before_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            one, three = self.preview()
            table = self.cli(*self.args, '--table', error=True)
            for line in (one, three):
                self.assertIn(' '.join(line), table)
            report = self.cli(*self.args, *one, '--confirm', '0' * 64, error=True)
            self.assertEqual([r['approved'] for r in report['omissions']], [True, False])
            self.assertIsNone(report['confirmation'])
            for bad in (one, [_SKIP, '2', one[-1]], [_SKIP, '3', one[-1]], [_SKIP, '01', one[-1]],
                        [_SKIP, '0', one[-1]], [_SKIP, '*', 'PRIVATE']):
                self.assertEqual(self.cli(*self.args, *one, *bad, error=True)['code'], 'invalid_omission_approval')
            self.assertEqual(self.cli(*self.export, *one, *three, error=True)['code'], 'invalid_arguments')
            for extra in (['--recheck', 'PRIVATE'], ['--verify-files'], ['--recheck-bundle', 'PRIVATE', '0' * 64]):
                self.assertEqual(self.cli(*self.args, *one, *extra, error=True)['code'], 'invalid_arguments')
            changed = self.args.copy()
            changed[changed.index('1.11.0')] = '1.12.0'
            for args in (changed, self.args[:-1], [*self.args, '--output', str(self.home / 'elsewhere')]):
                self.assertEqual(self.cli(*args, *one, *three, error=True)['code'], 'invalid_omission_approval')
            self.source.write_text(self.original.replace('1080', '1082'))
            self.assertEqual(self.cli(*self.args, *one, *three, error=True)['code'], 'invalid_omission_approval')
        self.assertFalse(self.output.exists())

    def test_every_client_checks_only_the_common_subset_again_before_publication(self):
        self.base[4] = 'base64'
        self.source.write_bytes(base64.b64encode(self.original.encode()) + b'\n')
        one, three = self.preview()
        options = [*self.args, *three, *one]
        plan = self.cli(*options)
        self.assertEqual(plan['entries'], 3)
        self.assertEqual(plan['included_records'], [2])
        self.assertTrue(all(r['approved'] for r in plan['omissions']))
        self.assertFalse(self.output.exists())
        for receipt in self.home.glob('*.sha256'):
            receipt.write_text('must run again')
        with patch.object(checker, 'check', wraps=checker.check) as checks:
            done = self.cli(*self.args, *one, *three, '--confirm', plan['confirmation'])
        self.assertTrue(done['written'])
        self.assertEqual(done['omissions'], plan['omissions'])
        self.assertEqual([c.kwargs['protocols'] for c in checks.call_args_list if c.args[3]], [['https']] * 2)
        for name, row in zip(('first', 'second'), done['clients'], strict=True):
            self.assertEqual(row['supported_input_types'], ['https'])
            data = (self.output / row['filename']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), (self.home / (name + '.sha256')).read_text())
            out, = json.loads(data)['outbounds'][1:]
            self.assertEqual(out['server_port'], 8443)
            self.assertIs(out['tls']['enabled'], True)
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        self.assertTrue(self.cli(*self.options)['client_matrix_required'])

    def test_minimum_and_changed_source_keep_original_numbers_and_block_write(self):
        self.requirements(**{'sing-box': '1.14.0'})
        one, three = self.preview()
        report = self.cli(*self.args, *one, *three, error=True)
        self.assertEqual(report['code'], 'client_incompatible')
        self.assertEqual(report['clients'][0]['rejected'], {'version_too_old': [2]})
        self.assertEqual(report['clients'][1]['client_check']['status'], 'passed')
        self.assertIsNone(report['confirmation'])
        self.requirements(**{'sing-box': '1.11.0'})
        one, three = self.preview()
        options = [*self.args, *one, *three]
        token = self.cli(*options)['confirmation']
        publish = device_bundle._publish

        def change(*args):
            self.source.write_text(self.original.replace('1081', '1083'))
            return publish(*args)

        with patch.object(device_bundle, '_publish', side_effect=change):
            self.assertEqual(self.cli(*options, '--confirm', token, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_another_group_failure_is_never_treated_as_a_dns_omission(self):
        render = vpn_devices.RENDERERS['sing-box']

        def broken(pool, **options):
            if len(pool) > 1:
                raise VpnError('render_failed')
            return render(pool, **options)

        with patch.dict(vpn_devices.RENDERERS, {'sing-box': broken}):
            report = self.cli(*self.args, error=True)
        self.assertNotIn('omissions', report)
        self.assertEqual(report['clients'][0]['rejected'], {'render_failed': [1, 2, 3], _REASON: [1, 3]})
        self.assertIsNone(report['confirmation'])

    def test_empty_unknown_malformed_duplicate_and_compatible_rows_cannot_be_skipped(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            one, three = self.preview()
            self.source.write_text(_REMOTE)
            self.assertNotIn('omissions', self.cli(*self.args, error=True))
            for text in (_REMOTE, self.kept, self.original + 'unknown://PRIVATE:8443\n',
                         self.original + 'PRIVATE\n', self.original + _REMOTE):
                self.source.write_text(text)
                self.assertFalse(self.cli(*self.args, *one, *three, error=True).get('confirmation'))
        self.assertFalse(self.output.exists())


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(installed._ARCHIVE) and os.environ.get(installed._SING),
                     'requires local pinned Mihomo and sing-box')
class LocalMatrix(unittest.TestCase):
    cli = installed.InstalledPairTests.cli
    setUp = installed.InstalledPairTests.setUp

    def test_two_local_clients_keep_socks5_and_refuse_stale_or_failed_checks(self):
        source = Path(self.base[2])
        source.write_text(source.read_text() + _REMOTE + 'socks5://second.invalid:1081\n')
        args = [_MATRIX, '--client', 'clash', '--client', self.target, *self.mihomo, *self.sing]
        omitted, = self.cli(*args, error=True)['omissions']
        args.extend(approval(omitted))
        plan = self.cli(*args)
        self.assertEqual(plan['included_records'], [1, 3])
        confirm = ['--confirm', plan['confirmation']]
        bad = args.copy()
        bad[bad.index(self.target, 5) + 2] = '0' * 64
        self.assertEqual(self.cli(*bad, *confirm, error=True)['code'], 'invalid_omission_approval')
        validate = checker._check

        def reject(kind, *args, **kwargs):
            if kind == 'sing-box':
                raise VpnError('invalid_config')
            return validate(kind, *args, **kwargs)

        with patch.object(checker, '_check', side_effect=reject):
            refused = self.cli(*args, *confirm, error=True)
        self.assertEqual(refused['code'], 'client_incompatible')
        self.assertEqual(refused['clients'][1]['rejected'], {'invalid_config': [1, 3]})
        self.assertEqual(refused['omissions'], plan['omissions'])
        self.assertIsNone(refused['confirmation'])
        self.assertFalse(self.output.exists())
        done = self.cli(*args, *confirm)
        self.assertTrue(done['written'])
        clash, sing = [json.loads((self.output / r['filename']).read_bytes()) for r in done['clients']]
        self.assertEqual({p['port']: p['type'] for p in clash['proxies']}, {8443: 'http', 1081: 'socks5'})
        self.assertEqual({p['server_port']: p['type'] for p in sing['outbounds'][1:]}, {8443: 'http', 1081: 'socks'})
