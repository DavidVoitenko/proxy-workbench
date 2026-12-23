"""Approved loopback selection to a private, versioned sing-box copy."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab_profile as dns_lab_profile, lab_sing_box as dns_lab_sing_box
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.network.dns import test_dns_lab_encrypted as tls
from tests.network.corporate.test_corporate_ca import issue, pem


class SingBoxExport(unittest.TestCase):
    setUp = tls.EncryptedComparisonTests.setUp
    serve = tls.EncryptedComparisonTests.serve
    private = tls.EncryptedComparisonTests.private
    profile_cli = tls.EncryptedComparisonTests.profile_cli

    def command(self, transport='dot', *, restricted=False):
        slow, winner, save, _ = tls.EncryptedComparisonTests.profile_commands(self, transport)
        if restricted:
            pool = [vpn_exits.parse_exit(address, source=vpn_exits.Source.OWNER_APPROVED)
                    for address in ('https://alice:secret@proxy.test:8443', 'socks5://other.test:1080')]
            options = dict(include_credentials=True, confirm=True,
                           destination_policy=dict(schema=1, rules=[dict(match='site.test', action='allow'),
                                                                    dict(match='block.test', action='block')]))
            self.source.write_bytes(vpn_devices.render_clash(pool, **options).to_bytes())
            self.source.chmod(0o600)
            self.expected = json.loads(vpn_devices.render_sing_box(pool, **options).to_bytes())
            save.append('--confirm-credentials')
        self.profile_cli(save, 0)
        choice = json.loads(self.saved.read_bytes())
        self.assertEqual(choice['server'], winner.address)
        self.binding = choice['binding_sha256']
        self.output = self.directory / f'sing-{transport}.json'
        command = ['export-sing-box', '--profile', str(self.source), str(self.saved),
                   '--ca-file', str(self.ca_file), '--output', str(self.output),
                   '--client-version', '1.14.0', '--confirm-owner', '--binding-sha256', self.binding]
        if restricted:
            command.append('--confirm-credentials')
        return command, slow, winner

    def preview(self, args):
        plan = self.profile_cli(args, 0)['profile']
        self.assertEqual(plan['status'], 'preview')
        self.assertEqual(plan['client_check'], 'not_run')
        self.assertFalse(plan['fallback'])
        self.assertEqual(plan['trust'], 'dns_server_ca')
        self.assertFalse(self.output.exists())
        for marker in ('secret', 'alice', 'site.test', self.binding, 'CERTIFICATE'):
            self.assertNotIn(marker, json.dumps(plan))
        return ['--confirm-export', plan['preview_sha256']]

    def test_cli_reuses_bound_choice_with_only_one_dns_server_and_no_new_queries(self):
        for transport in ('dot', 'doh'):
            with self.subTest(transport=transport):
                args, slow, winner = self.command(transport, restricted=True)
                files = {path: path.read_bytes() for path in (self.source, self.ca_file, self.saved)}
                self.assertEqual(self.profile_cli(args[:-1], 2)['reason'], 'credentials_confirmation_required')
                write = args + self.preview(args)
                result = self.profile_cli(write, 0)['profile']
                self.assertEqual((result['status'], result['target'], result['transport']),
                                 ('written', 'sing-box', transport))
                self.assertTrue(result['credentials'] and result['destination_restricted'])
                self.assertEqual(self.profile_cli(write, 2)['reason'], 'output_exists')
                self.assertEqual((len(slow.received), len(winner.received)), (2, 2))
                self.assertEqual(files, {path: path.read_bytes() for path in files})
                if os.name == 'posix':
                    self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
                doc = json.loads(self.output.read_bytes())
                server = dict(type='tls' if transport == 'dot' else 'https', tag='dns-lab',
                              server='127.0.0.1', server_port=winner.server_address[1],
                              tls=dict(enabled=True, server_name='127.0.0.1', insecure=False,
                                       min_version='1.2', certificate=[pem(self.ca).decode()]))
                if transport == 'doh':
                    server['path'] = '/dns-query'
                self.assertEqual(doc.pop('dns'), dict(servers=[server], final='dns-lab'))
                self.assertEqual(doc['route'].pop('default_domain_resolver'), 'dns-lab')
                self.assertEqual(doc, self.expected)

    def test_requires_exact_supported_version_independent_binding_and_same_plan(self):
        args, _, _ = self.command()
        confirm = self.preview(args)
        for version in ('1.11.9', '1.15.1', 'latest', '1.14', 'bad'):
            command = [version if part == '1.14.0' else part for part in args]
            self.assertEqual(self.profile_cli(command + confirm, 2)['reason'], 'incompatible_target')
        for command, reason in (
            (args[:-2], 'lab_binding_required'),
            (args[:-1] + ['0' * 64], 'lab_binding_mismatch'),
            ([part for part in args if part != '--confirm-owner'], 'profile_confirmation_required'),
            (args + confirm * 2, 'invalid_option'),
            (args + ['--confirm-export', '0' * 64], 'plan_changed'),
            (['1.12.0' if part == '1.14.0' else part for part in args] + confirm, 'plan_changed'),
            ([str(self.directory / 'different.json') if part == str(self.output) else part
              for part in args] + confirm, 'plan_changed'),
        ):
            self.assertEqual(self.profile_cli(command, 2)['reason'], reason)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.directory / 'different.json').exists())
        self.profile_cli(args + confirm, 0)
        doc = json.loads(self.output.read_bytes())
        self.assertEqual(doc['route']['final'], 'Personal')
        self.assertEqual(doc['route']['rules'], [dict(network='udp', action='reject')])

    def test_refuses_changed_trust_source_or_rebound_endpoint_and_failed_publication(self):
        args, slow, _ = self.command('doh')
        write = args + self.preview(args)
        original = self.saved.read_bytes()
        rebound = dns_lab_profile._selection(slow.address, 'dot', hashlib.sha256(self.source.read_bytes()).hexdigest(),
                                            dns_lab_profile._pin(self.ca_file))
        self.saved.write_text(json.dumps(rebound))
        self.assertEqual(self.profile_cli(write, 2)['reason'], 'lab_binding_mismatch')
        self.saved.write_bytes(original)
        source = self.source.read_bytes()
        self.source.write_bytes(source + b'\n')
        self.assertEqual(self.profile_cli(write, 2)['reason'], 'invalid_lab_profile')
        self.source.write_bytes(source)
        ca = self.ca_file.read_bytes()
        self.ca_file.write_bytes(pem(issue('Unrelated CA')))
        self.assertEqual(self.profile_cli(write, 2)['reason'], 'invalid_lab_profile')
        self.ca_file.write_bytes(ca)
        with patch.object(dns_lab_sing_box.corporate_bundle, '_publish', side_effect=OSError):
            self.assertEqual(self.profile_cli(write, 2)['reason'], 'output_unwritable')
        self.assertFalse(list(self.directory.glob('.pwb-write-*')))
        render = dns_lab_sing_box._render

        def change(*values):
            data = render(*values)
            self.saved.write_text(json.dumps(rebound))
            return data

        with patch.object(dns_lab_sing_box, '_render', side_effect=change):
            self.assertEqual(self.profile_cli(write, 2)['reason'], 'lab_binding_mismatch')
        self.assertFalse(self.output.exists())
