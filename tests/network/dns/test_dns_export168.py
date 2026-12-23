"""Fresh encrypted DNS selection for an already provisioned Mihomo client."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from tests.network.dns import test_dns_lab_encrypted as tls
from tests.proxies.own.test_ca_integration import service_cert
from tests.network.corporate.test_corporate_ca import issue, pem


class EncryptedExport(unittest.TestCase):
    # Share the loopback fixtures, subprocess CLI and report privacy checks.
    setUp = tls.EncryptedComparisonTests.setUp
    serve = tls.EncryptedComparisonTests.serve
    private = tls.EncryptedComparisonTests.private
    profile_cli = tls.EncryptedComparisonTests.profile_cli

    def command(self, transport):
        slow, winner, save, _ = tls.EncryptedComparisonTests.profile_commands(self, transport)
        save[save.index('--save-lab-profile')] = '--apply-to-clash'
        self.digest = hashlib.sha256(self.ca_file.read_bytes()).hexdigest()
        return slow, winner, [*save, '--confirm-mihomo-ca-sha256', self.digest]

    def test_cli_writes_only_encrypted_upstreams_and_preserves_input(self):
        for transport in ('dot', 'doh'):
            with self.subTest(transport=transport):
                slow, winner, command = self.command(transport)
                original = self.source.read_bytes()
                report = self.profile_cli(command, 0)
                self.assertEqual(report['profile'], dict(status='written', target='mihomo',
                                                         trust='client_store', server='server_2',
                                                         transport=transport))
                self.assertNotIn(self.digest, json.dumps(report))
                self.assertEqual((len(slow.received), len(winner.received)), (2, 2))
                self.assertEqual(self.source.read_bytes(), original)
                if os.name == 'posix':
                    self.assertEqual(self.saved.stat().st_mode & 0o777, 0o600)
                doc = json.loads(self.saved.read_bytes())
                dns = doc.pop('dns')
                self.assertEqual(doc, json.loads(original))
                upstream = ('tls://' + winner.address if transport == 'dot'
                            else 'https://' + winner.address + '/dns-query')
                self.assertEqual(dns, {
                    'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
                    'use-hosts': False, 'use-system-hosts': False,
                    'nameserver': [upstream], 'proxy-server-nameserver': [upstream],
                    'default-nameserver': [upstream], 'fallback': [],
                })
                self.assertEqual(self.profile_cli(command, 2)['reason'], 'output_exists')
                self.assertEqual((len(slow.received), len(winner.received)), (2, 2))

    def test_pair_is_not_published_if_the_second_file_fails(self):
        from proxy_workbench.workspace import transfer as workspace_transfer
        _, _, command = self.command('dot')
        command[command.index('--apply-to-clash')] = '--save-client-pair'
        write = workspace_transfer._write_exclusive
        names = []

        def partial(fd, stage, name, content, created):
            names.append(name)
            if name == 'gateway.json':
                raise OSError('synthetic write failure')
            write(fd, stage, name, content, created)

        with patch.object(workspace_transfer, '_write_exclusive', side_effect=partial):
            self.assertEqual(self.profile_cli(command, 2)['reason'], 'output_unwritable')
        self.assertEqual(names, ['mihomo.json', 'gateway.json'])
        self.assertFalse(self.saved.exists())
        self.assertFalse(list(self.directory.glob('.pwb-device-*')))

    def test_no_queries_without_matching_approval(self):
        slow, winner, command = self.command('dot')
        for args, reason in (
            (command[:-2], 'unsupported_profile_transport'),
            (command[:-1] + ['0' * 64], 'mihomo_ca_mismatch'),
            (command + command[-2:], 'mihomo_ca_mismatch'),
            (['tcp' if arg == 'dot' else arg for arg in command], 'invalid_option'),
            (['--save-lab-profile' if arg == '--apply-to-clash' else arg for arg in command], 'invalid_option'),
            ([arg for arg in command if arg != '--confirm-owner'], 'profile_confirmation_required'),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(self.profile_cli(args, 2)['reason'], reason)
        self.assertEqual((slow.received, winner.received), ([], []))
        self.assertFalse(self.saved.exists())

    def test_wrong_identity_and_untrusted_ca_never_send_dns_or_downgrade(self):
        for transport in ('dot', 'doh'):
            with self.subTest(transport=transport):
                first, second, command = self.command(transport)
                first.context = self.serve(leaf=service_cert(self.ca)).context
                second.context = self.serve(leaf=issue('Untrusted', is_ca=False)).context
                with patch.object(lab, '_exchange_udp', side_effect=AssertionError), \
                        patch.object(lab, '_exchange_tcp', side_effect=AssertionError):
                    report = self.profile_cli(command, 1)
                self.assertEqual(report['profile'], dict(status='refused', reason='no_eligible_server'))
                for server in report['servers'].values():
                    self.assertEqual(server['summary']['outcomes'], {'certificate_error': 2})
                self.assertEqual((first.received, second.received), ([], []))
                self.assertFalse(self.saved.exists())

    def test_new_export_measures_again_after_winners_certificate_changes(self):
        slow, winner, command = self.command('dot')
        self.assertEqual(self.profile_cli(command, 0)['profile']['server'], 'server_2')
        first = self.saved.read_bytes()
        winner.context = self.serve(leaf=service_cert(self.ca)).context
        second = self.directory / 'next.yaml'
        command[command.index(str(self.saved))] = str(second)
        report = self.profile_cli(command, 1)
        self.assertEqual(report['profile']['server'], 'server_1')
        self.assertEqual(report['servers']['server_2']['summary']['outcomes'], {'certificate_error': 2})
        self.assertEqual((len(slow.received), len(winner.received)), (4, 2))
        self.assertEqual(json.loads(second.read_bytes())['dns']['nameserver'], ['tls://' + slow.address])
        self.assertEqual(first, self.saved.read_bytes())

    def test_ca_or_reviewed_export_changed_after_measurement(self):
        _, _, command = self.command('doh')
        measure = lab.compare_servers
        for path, addition in ((self.ca_file, pem(issue('New CA'))), (self.source, b'\n')):
            original = path.read_bytes()

            def swap(*args, **kwargs):
                report = measure(*args, **kwargs)
                path.write_bytes(original + addition)
                return report

            with patch.object(lab, 'compare_servers', side_effect=swap):
                self.assertEqual(self.profile_cli(command, 2)['reason'], 'profile_input_changed')
            self.assertFalse(self.saved.exists())
            path.write_bytes(original)
