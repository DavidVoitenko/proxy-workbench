"""Owner-reviewed regional sing-box refresh, including failed and superseded updates."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.network.dns import lab_profile as dns_lab_profile
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.network.dns import test_dns_lab_encrypted as tls, test_region_dns185 as desktop


class RegionalSingBox(unittest.TestCase):
    serve = tls.EncryptedComparisonTests.serve

    def setUp(self):
        tls.EncryptedComparisonTests.setUp(self)  # temporary CA, local-only socket guard
        self.data = self.directory
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.target = self.directory / 'client.json'
        self.source = self.directory / 'personal.yaml'
        node = vpn_exits.parse_exit('https://proxy.test:8443', source=vpn_exits.Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash([node]).to_bytes())
        self.pins = {}
        for transport, port in (('dot', 8853), ('doh', 8443)):
            document = dns_lab_profile._selection(
                f'127.0.0.1:{port}', transport, hashlib.sha256(self.source.read_bytes()).hexdigest(),
                dns_lab_profile._pin(self.ca_file))
            selection = self.directory / f'{transport}.json'
            selection.write_text(json.dumps(document))
            selection.chmod(0o600)
            self.pins[transport] = document['binding_sha256']

    def cli(self, command, status=0):
        with redirect_stdout(StringIO()) as out:
            result = __main__.main(['dns-lab', *map(str, command)])
        text = out.getvalue()
        self.assertEqual(result, status, text)
        for marker in ('proxy.test', str(self.directory), '127.0.0.1', 'CERTIFICATE', *self.pins.values()):
            self.assertNotIn(marker, text)
        return json.loads(text)

    def install(self, revision, transport, name):
        desktop.RegionalDesktopPair.install(self, revision, transport, name)
        digest = hashlib.sha256((self.directory / 'package.json').read_bytes()).hexdigest()
        return ['export-region-sing-box', '--data', self.data, '--region-preset', 'DE', '--region-key', self.key,
                '--region-revision', revision, '--region-sha256', digest, '--confirm-region', '--confirm-owner',
                '--local-profile', name, self.source, self.directory / f'{transport}.json', self.pins[transport],
                '--ca-file', self.ca_file, '--client-version', '1.14.9', '--output', self.target]

    def preview(self, command):
        plan = self.cli(command)['profile']
        self.assertEqual(plan['status'], 'preview')
        return ['--confirm-export', plan['preview_sha256']]

    def prepare(self):
        first = self.install(7, 'dot', 'office')
        self.assertEqual(self.cli(first + self.preview(first))['profile']['status'], 'written')
        self.original = self.target.read_bytes()
        self.previous = ['--refresh-from', 7, 'office', self.directory / 'dot.json', self.pins['dot']]
        return self.install(8, 'doh', 'branch') + self.previous

    def unchanged(self):
        self.assertEqual(self.target.read_bytes(), self.original)
        self.assertEqual(list(self.directory.glob('.pwb-dns-*')), [])

    def test_real_selections_and_client_retain_routes_without_more_queries(self):
        servers = []
        for transport in ('dot', 'doh'):
            (self.directory / f'{transport}.json').unlink()
            slow, winner, save, _ = tls.EncryptedComparisonTests.profile_commands(self, transport)
            self.cli(save)
            servers.extend((slow, winner))
            self.pins[transport] = json.loads(self.saved.read_bytes())['binding_sha256']
        command = self.prepare()
        client = 'PROXY_WORKBENCH_TEST_SING_BOX'
        if os.environ.get(client):
            version = os.environ[client + '_VERSION']
            command[command.index('--client-version') + 1] = version
            command += ['--check-client', 'sing-box@' + version, os.environ[client],
                        os.environ[client + '_SHA256'], '--confirm-client-check']
        approval = self.preview(command)
        self.unchanged()
        report = self.cli(command + approval)['profile']
        self.assertEqual(report['status'], 'updated')
        self.assertEqual((report['previous_revision'], report['revision']), (7, 8))
        if os.environ.get(client):
            self.assertEqual(report['client_check'], 'passed')
        before, after = json.loads(self.original), json.loads(self.target.read_bytes())
        self.assertEqual(before.pop('dns')['servers'][0]['type'], 'tls')
        server, = after.pop('dns')['servers']
        self.assertEqual((server['type'], server['server_port']), ('https', winner.server_address[1]))
        self.assertEqual(before, after)
        self.assertEqual([len(s.received) for s in servers], [2] * 4)
        self.assertEqual(self.cli(command + approval, 2)['reason'], 'invalid_previous_profile')
        if os.name == 'posix':
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)

    def test_same_choice_new_revision_revokes_old_preview_and_requires_old_and_new_pins(self):
        command = self.prepare()
        approval = self.preview(command)
        current = self.install(9, 'doh', 'branch') + self.previous
        for args, reason in (
                (command, 'release_digest_mismatch'),
                (current, 'plan_changed'),
                (current[:-5], 'output_exists'),
                (current[:-1] + ['0' * 64], 'lab_binding_mismatch'),
                (current[:-4] + [9] + current[-3:], 'invalid_previous_profile'),
                (current[:-3] + ['different'] + current[-2:], 'invalid_previous_release'),
                ([x for x in current if x != '--confirm-region'], 'confirmation_required'),
                ([x for x in current if x != '--confirm-owner'], 'profile_confirmation_required'),
                (['0' * 64 if x == self.pins['doh'] else x for x in current], 'lab_binding_mismatch')):
            with self.subTest(reason=reason):
                self.assertEqual(self.cli(args + approval, 2)['reason'], reason)
                self.unchanged()
        self.assertEqual(self.cli(current + self.preview(current))['profile']['status'], 'updated')

    def test_interruption_during_staging_and_failed_rename_leave_last_good_copy(self):
        command = self.prepare()
        confirmed = command + self.preview(command)
        with patch.object(os, 'replace', side_effect=OSError):
            self.assertEqual(self.cli(confirmed, 2)['reason'], 'output_unwritable')
        self.unchanged()
        lock = region_presets._install_lock

        def supersede(folder, *, blocking):
            if not blocking:  # Both Windows and POSIX have completed staging here.
                self.install(9, 'doh', 'branch')
            return lock(folder, blocking=blocking)

        with patch.object(region_presets, '_install_lock', side_effect=supersede):
            self.assertEqual(self.cli(confirmed, 2)['reason'], 'release_digest_mismatch')
        self.unchanged()

    def test_modified_or_recreated_destination_loses_approval(self):
        command = self.prepare()
        confirmed = command + self.preview(command)
        self.target.write_bytes(self.original + b'\n')
        self.assertEqual(self.cli(confirmed, 2)['reason'], 'invalid_previous_profile')
        self.assertEqual(self.target.read_bytes(), self.original + b'\n')
        replacement = self.target.with_suffix('.new')
        replacement.write_bytes(self.original)
        replacement.chmod(0o600)
        replacement.replace(self.target)
        self.assertEqual(self.cli(confirmed, 2)['reason'], 'plan_changed')
        self.unchanged()
