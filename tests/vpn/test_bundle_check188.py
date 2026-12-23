"""Offline sing-box checks for the exact DNS Lab candidate, through the ordinary CLI."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.network.dns import lab_profile as dns_lab_profile
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.vpn.devices import test_client_versions149 as clients
from tests.network.dns import test_dns_export179 as exports
from tests.network.corporate.test_corporate_ca import issue, pem


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX client checker')
class CheckedExport(unittest.TestCase):
    pin = clients.ClientVersions.pin

    def setUp(self):
        clients.ClientVersions.setUp(self)
        source = self.home / 'PRIVATE-file'
        node = vpn_exits.parse_exit(source.read_text().strip(), source=vpn_exits.Source.OWNER_APPROVED)
        source.write_bytes(vpn_devices.render_clash([node], include_credentials=True, confirm=True).to_bytes())
        ca = self.home / 'PRIVATE-ca.pem'
        ca.write_bytes(pem(issue('PRIVATE CA')))
        choice = dns_lab_profile._selection('127.0.0.1:8853', 'dot', hashlib.sha256(source.read_bytes()).hexdigest(),
                                            dns_lab_profile._pin(ca))
        self.selection = self.home / 'PRIVATE-selection.json'
        self.selection.write_text(json.dumps(choice))
        self.selection.chmod(0o600)
        self.binding = choice['binding_sha256']
        self.base = ['dns-lab', 'export-sing-box', '--profile', str(source), str(self.selection),
                     '--ca-file', str(ca), '--binding-sha256', self.binding, '--client-version', '1.14.0',
                     '--output', str(self.output), '--confirm-owner', '--confirm-credentials']
        self.target = 'sing-box@1.14.0'
        self.args = [*self.pin(self.target)[2:], '--confirm-client-check']

    def cli(self, *args, status=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            result = __main__.main([*self.base, *args])
        self.assertEqual(err.getvalue(), '')
        data = out.getvalue()
        self.assertEqual(result, status, data)
        for marker in ('PRIVATE', 'private-host', 'CERTIFICATE', '127.0.0.1', str(self.home),
                       self.binding, self.args[3]):
            self.assertNotIn(marker, data)
        return json.loads(data)

    def test_exact_checked_bytes_and_pin_are_bound_to_approval(self):
        preview = self.cli(*self.args)['profile']
        self.assertEqual(preview['client_check'], 'passed')
        detail = preview['client_check_details']
        self.assertEqual(detail['profile_minimum_version'], '1.12.0')
        self.assertEqual(detail['minimum_version'], '1.12.0')
        self.assertIn('dns.servers[].type', detail['versioned_fields'])
        self.assertIn('route.default_domain_resolver', detail['versioned_fields'])
        confirm = ['--confirm-export', preview['preview_sha256']]
        self.assertEqual(self.cli(*confirm, status=2)['reason'], 'plan_changed')
        copy = self.home / 'PRIVATE-copy'
        copy.write_bytes(Path(self.args[2]).read_bytes())
        copy.chmod(0o700)
        changed = [*self.args[:2], str(copy), *self.args[3:]]
        self.assertEqual(self.cli(*changed, *confirm, status=2)['reason'], 'plan_changed')
        replacement = self.pin(self.target, case='replacement')[2:] + ['--confirm-client-check']
        self.assertEqual(self.cli(*replacement, *confirm, status=2)['reason'], 'plan_changed')
        Path(self.args[2]).write_bytes(copy.read_bytes())
        self.assertFalse(self.output.exists())
        receipt = self.home / 'client.sha256'
        checked = receipt.read_text()
        receipt.unlink()
        self.assertEqual(self.cli(*self.args, *confirm)['profile']['status'], 'written')
        self.assertEqual(checked, receipt.read_text())
        self.assertEqual(checked, hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(json.loads(self.output.read_bytes())['dns']['servers'][0]['type'], 'tls')

    def test_no_client_before_consent_and_binding(self):
        pin = self.args[:-1]
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected client')):
            self.assertEqual(self.cli()['profile']['client_check'], 'not_run')
            for args, reason in [(pin, 'client_confirmation_required'),
                                 (self.args[-1:], 'client_confirmation_required'),
                                 (self.args + pin, 'invalid_option'),
                                 ([pin[0], 'clash', *self.args[2:]], 'invalid_client_pin'),
                                 ([*pin[:2], 'relative', *self.args[3:]], 'invalid_client_pin')]:
                self.assertEqual(self.cli(*args, status=2)['reason'], reason)
            self.base.remove('--confirm-credentials')
            self.assertEqual(self.cli(*self.args, status=2)['reason'], 'credentials_confirmation_required')
            self.base.append('--confirm-credentials')
            self.selection.write_text('{}')
            self.assertEqual(self.cli(*self.args, status=2)['reason'], 'invalid_lab_profile')

    def test_failed_checks_block_preview_and_publication(self):
        confirm = ['--confirm-export', self.cli(*self.args)['profile']['preview_sha256']]
        for opts, reason in [({'banner': 'sing-box version 1.11.9'}, 'version_too_old'),
                             ({'banner': 'sing-box version 1.13.5'}, 'version_mismatch'),
                             ({'case': 'reject'}, 'invalid_config')]:
            args = self.pin(self.target, **opts)[2:] + ['--confirm-client-check']
            result = self.cli(*args, status=1)
            self.assertEqual(result['reason'], reason)
            self.assertEqual(result['profile']['status'], 'refused')
            self.assertNotIn('preview_sha256', result['profile'])
            self.assertEqual(self.cli(*args, *confirm, status=1)['reason'], reason)
        self.assertEqual(self.cli(*self.args, *confirm, status=1)['reason'], 'wrong_hash')
        self.assertFalse(self.output.exists())

    def test_selection_rechecked_after_client_returns(self):
        check = device_bundle_check.check

        def replace(*args, **kwargs):
            result = check(*args, **kwargs)
            self.selection.write_text('{}')
            return result

        with patch.object(device_bundle_check, 'check', side_effect=replace):
            self.assertEqual(self.cli(*self.args, status=2)['reason'], 'invalid_lab_profile')
        self.assertFalse(self.output.exists())


_CLIENT = 'PROXY_WORKBENCH_TEST_SING_BOX'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(_CLIENT),
                     'requires explicitly pinned local sing-box, SHA-256 and exact version')
class InstalledSingBox(unittest.TestCase):
    setUp = exports.SingBoxExport.setUp
    serve = exports.SingBoxExport.serve
    private = exports.SingBoxExport.private
    profile_cli = exports.SingBoxExport.profile_cli
    command = exports.SingBoxExport.command

    def test_client_accepts_both_transports_without_new_queries(self):
        version = os.environ[_CLIENT + '_VERSION']
        for transport in ('dot', 'doh'):
            with self.subTest(transport=transport):
                args, slow, winner = self.command(transport, restricted=True)
                args[args.index('--client-version') + 1] = version
                args.extend(['--check-client', 'sing-box@' + version, os.environ[_CLIENT],
                             os.environ[_CLIENT + '_SHA256'], '--confirm-client-check'])
                preview = self.profile_cli(args, 0)['profile']
                self.assertEqual(preview['client_check'], 'passed')
                self.assertEqual(preview['client_check_details']['installed_version'], version)
                written = self.profile_cli([*args, '--confirm-export', preview['preview_sha256']], 0)
                self.assertEqual(written['profile']['client_check'], 'passed')
                self.assertEqual(written['profile']['status'], 'written')
                self.assertEqual((len(slow.received), len(winner.received)), (2, 2))
                doc = json.loads(self.output.read_bytes())
                self.assertEqual(doc['dns']['servers'][0]['server_port'], winner.server_address[1])
                doc.pop('dns')
                self.assertEqual(doc['route'].pop('default_domain_resolver'), 'dns-lab')
                self.assertEqual(doc, self.expected)
