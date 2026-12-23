"""One reviewed URI source, independently checked selections, one publication."""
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


_MODE = '--per-client-subsets'
_LIMIT = '--client-protocols'
_APPROVE = '--approve-client-omission'
_MATRIX = '--require-client-matrix'
_REMOTE = 'socks5h://PRIVATE-login:PRIVATE-password@private-host.invalid:1080\n'
_SOCKS = _REMOTE.replace('socks5h', 'socks5').replace('1080', '1081')


def approval(item):
    return [_APPROVE, item['target'], str(item['record']), item['approval_sha256']]


def approvals(report):
    return [arg for item in report['omissions'] for arg in approval(item)]


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class ClientSelections(unittest.TestCase):
    cli = matrix.MatrixTests.cli
    pin = matrix.MatrixTests.pin
    requirements = matrix.MatrixTests.requirements

    def setUp(self):
        matrix.MatrixTests.setUp(self)
        self.source = Path(self.base[2])
        self.https = self.source.read_text()
        self.original = _REMOTE + _SOCKS + self.https
        self.source.write_text(self.original)
        self.args = [_MATRIX, _MODE, *self.export, _LIMIT, self.first, 'https']

    def preview(self):
        report = self.cli(*self.args, error=True)
        self.assertEqual(report['code'], 'omission_approval_required')
        self.assertTrue(report['per_client_subsets'])
        self.assertIsNone(report['confirmation'])
        self.assertFalse(report['written'])
        self.assertNotIn('manifest_sha256', report)
        self.assertEqual([(i['target'], i['record'], i['reason']) for i in report['omissions']],
                         [(self.first, 1, 'remote_dns_marker_not_representable'),
                          (self.first, 2, 'excluded_by_client_protocols'),
                          (self.second, 1, 'remote_dns_marker_not_representable')])
        self.assertEqual(len({i['approval_sha256'] for i in report['omissions']}), 3)
        self.assertEqual([r['included_records'] for r in report['clients']], [[3], [2, 3]])
        self.assertTrue(all(r['client_check']['status'] == 'not_run' for r in report['clients']))
        return report

    def test_approvals_require_exact_pairs_and_whole_plan_before_client_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            report = self.preview()
            one, two, three = [approval(i) for i in report['omissions']]
            table = self.cli(*self.args, '--table', error=True)
            for option in (one, two, three):
                self.assertIn(' '.join(option), table)
            partial = self.cli(*self.args, *two, '--confirm', '0' * 64, error=True)
            self.assertEqual([i['approved'] for i in partial['omissions']], [False, True, False])
            self.assertIsNone(partial['confirmation'])
            for bad in (one, [*three[:-1], one[-1]], [_APPROVE, self.second, '2', two[-1]],
                        [_APPROVE, self.first, '03', two[-1]], [_APPROVE, self.first, '3', two[-1]],
                        [_APPROVE, 'PRIVATE', '*', 'PRIVATE']):
                self.assertEqual(self.cli(*self.args, *one, *bad, error=True)['code'], 'invalid_omission_approval')
            for change in ([*self.args[:-1], 'http,https'], [*self.args, '--output', str(self.home / 'else')],
                           [arg if arg != '1.11.0' else '1.12.0' for arg in self.args]):
                self.assertEqual(self.cli(*change, *one, error=True)['code'], 'invalid_omission_approval')
            self.source.write_text(self.original.replace('1080', '1082'))
            self.assertEqual(self.cli(*self.args, *one, error=True)['code'], 'invalid_omission_approval')
        self.assertFalse(self.output.exists())

    def test_invalid_options_empty_duplicate_and_malformed_sources_never_enter_checks(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for bad in (self.args[1:], self.args[:1] + self.args[2:], [*self.args, '--approve-omission', '1', '0'],
                        [*self.args, '--verify-files'], [*self.args, '--recheck', 'PRIVATE'],
                        [*self.args, '--input-format', 'clash']):
                self.assertEqual(self.cli(*bad, error=True)['code'], 'invalid_arguments')
            for bad in (['socks5h'], ['http,'], ['https,https'], ['PRIVATE'], ['https', _LIMIT, self.first, 'http']):
                self.assertEqual(self.cli(*self.args[:-1], *bad, error=True)['code'], 'invalid_client_protocols')
            empty = self.cli(*self.args[:-1], 'http', error=True)
            self.assertEqual(empty['code'], 'empty_client_subset')
            self.assertNotIn('omissions', empty)
            for bad in (_REMOTE, self.original + _SOCKS, self.original + 'PRIVATE\n'):
                self.source.write_text(bad)
                self.assertNotIn('omissions', self.cli(*self.args, error=True))
        self.assertFalse(self.output.exists())

    def test_base64_published_bytes_order_and_manifest_recheck(self):
        self.base[4] = 'base64'
        self.source.write_bytes(base64.b64encode(self.original.encode()) + b'\n')
        report = self.preview()
        options = [*self.args, *approvals(report)]
        plan = self.cli(*options)
        self.assertFalse(self.output.exists())
        self.assertTrue(all(i['approved'] for i in plan['omissions']))
        self.assertIn('Records in file order', self.cli(*options, '--table'))
        for receipt in self.home.glob('*.sha256'):
            receipt.write_text('must check again')
        with patch.object(checker, 'check', wraps=checker.check) as checks:
            done = self.cli(*options, '--confirm', plan['confirmation'])
        self.assertTrue(done['written'])
        self.assertEqual([c.kwargs['protocols'] for c in checks.call_args_list if c.args[3]],
                         [['https'], ['https', 'socks5']])
        self.assertEqual([r['included_records'] for r in done['clients']], [[3], [2, 3]])
        self.assertEqual(done['clients'], plan['clients'])
        for name, row in zip(('first', 'second'), done['clients'], strict=True):
            data = (self.output / row['filename']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), (self.home / (name + '.sha256')).read_text())
            members = json.loads(data)['outbounds'][1:]
            self.assertEqual([r['server_port'] for r in members],
                             [{2: 1081, 3: 8443}[i] for i in row['output_records']])
            self.assertEqual(sorted(row['output_records']), row['included_records'])
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        self.assertTrue(self.cli(*self.options)['client_matrix_required'])

    def test_group_failure_never_becomes_an_omission(self):
        render = vpn_devices.RENDERERS['sing-box']

        def broken(pool, **options):
            if len(pool) > 1:
                raise VpnError('render_failed')
            return render(pool, **options)

        with patch.dict(vpn_devices.RENDERERS, {'sing-box': broken}):
            report = self.cli(*self.args, error=True)
        self.assertNotIn('omissions', report)
        self.assertEqual(report['clients'][0]['rejected']['render_failed'], [1, 2, 3])
        self.assertIsNone(report['confirmation'])

    def test_removing_logins_must_leave_distinct_accesses(self):
        self.source.write_text(self.https + self.https.replace('PRIVATE-login', 'PRIVATE-other'))
        self.base.remove('--include-credentials')
        self.base.remove('--confirm-credentials')
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            self.assertEqual(self.cli(*self.args, error=True)['code'], 'duplicate_exit')
        self.assertFalse(self.output.exists())

    def test_unrestricted_source_needs_no_omissions_and_binds_the_mode(self):
        self.source.write_text(self.https)
        plan = self.cli(*self.args)
        self.assertEqual(plan['omissions'], [])
        self.assertEqual([r['output_records'] for r in plan['clients']], [[1], [1]])
        confirm = ['--confirm', plan['confirmation']]
        self.assertEqual(self.cli(_MATRIX, *self.export, *confirm, error=True)['code'], 'plan_changed')
        self.assertEqual(self.cli(*self.args[:-3], *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())

    def test_failed_check_reports_original_numbers_and_source_race_blocks_publication(self):
        options = [*self.args, *approvals(self.preview())]
        token = self.cli(*options)['confirmation']
        validate = checker._check

        def reject(kind, requested, *args, **kwargs):
            if requested == '1.14.0':
                raise VpnError('invalid_config')
            return validate(kind, requested, *args, **kwargs)

        with patch.object(checker, '_check', side_effect=reject):
            failed = self.cli(*options, '--confirm', token, error=True)
        self.assertEqual(failed['code'], 'client_incompatible')
        self.assertEqual(failed['clients'][1]['rejected'], {'invalid_config': [2, 3]})
        self.assertIsNone(failed['confirmation'])
        self.assertFalse(self.output.exists())
        publish = device_bundle._publish

        def change(*args):
            self.source.write_text(self.original.replace('1080', '1082'))
            return publish(*args)

        with patch.object(device_bundle, '_publish', side_effect=change):
            self.assertEqual(self.cli(*options, '--confirm', token, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class LocalClients(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    run_cli = matrix.InstalledMatrixTests.run_cli

    def test_cli_preserves_extra_protocol_only_for_the_client_accepting_it(self):
        source = Path(self.base[2])
        source.write_text(source.read_text() + _SOCKS + _REMOTE)
        args = [_MATRIX, _MODE, '--client', 'clash', '--client', self.target, *self.mihomo, *self.sing,
                _LIMIT, 'clash', 'http,https']
        pending = self.run_cli(*args, error=True)
        self.assertEqual([(i['target'], i['record']) for i in pending['omissions']],
                         [('clash', 2), ('clash', 3), (self.target, 3)])
        args.extend(approvals(pending))
        plan = self.run_cli(*args)
        self.assertEqual([r['included_records'] for r in plan['clients']], [[1], [1, 2]])
        self.assertEqual([r['client_check']['status'] for r in plan['clients']], ['passed'] * 2)
        args.extend(['--confirm', plan['confirmation']])
        bad = args.copy()
        bad[bad.index(self.target, 6) + 2] = '0' * 64
        self.assertEqual(self.run_cli(*bad, error=True)['code'], 'invalid_omission_approval')
        self.assertFalse(self.output.exists())
        done = self.run_cli(*args)
        self.assertTrue(done['written'])
        clash, sing = [json.loads((self.output / r['filename']).read_bytes()) for r in done['clients']]
        self.assertEqual([r['port'] for r in clash['proxies']], [8443])
        self.assertEqual({r['server_port']: r['type'] for r in sing['outbounds'][1:]}, {8443: 'http', 1081: 'socks'})
