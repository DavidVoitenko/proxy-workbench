"""Fresh signed DNS choice to a Desktop preview and Mihomo, with only local TLS stands."""
import base64
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
import sys
import time
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.network.dns import lab_refresh as dns_lab_refresh
from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.base import test_personal_dns182 as desktop
from tests.proxies.own.test_ca_integration import service_cert
from tests.network.dns.test_dns_lab import case, cases


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class RegionalDesktopPair(unittest.TestCase):
    free_port = staticmethod(desktop.DesktopDNS.free_port)
    serve = desktop.DesktopDNS.serve
    answers = staticmethod(desktop.DesktopDNS.answers)
    select_dns = desktop.DesktopDNS.select_dns
    post = desktop.DesktopDNS.post

    def setUp(self):
        desktop.DesktopDNS.setUp(self)  # temporary vault, loopback guard, no system DNS
        self.folder.rmdir()
        if os.name == 'nt':
            from proxy_workbench.network.dns import lab as dns_lab, lab_windows as win
            from proxy_workbench.vpn.ssh import port_windows as ssh_port_windows
            from proxy_workbench.proxies.export.events_live_windows import current_user_sid
            from proxy_workbench.base.storage.private_windows import _Windows
            # A hosted runner may have a full administrator token. First prove
            # the real guard denies it. For the positive case model only token
            # elevation, retaining the actual user SID, ACLs and sharing flags.
            if win.c.WinDLL('shell32.dll', winmode=0x800).IsUserAnAdmin():
                with self.assertRaisesRegex(ValueError, '^ordinary_user_required$'):
                    ssh_port_windows._user(win.c.WinDLL('advapi32.dll', winmode=0x800),
                                           win.c.WinDLL('kernel32.dll', winmode=0x800))
                with self.assertRaisesRegex(dns_lab.LabInputError, '^unsafe_storage$'):
                    with win._pin(self.data):
                        self.fail('accepted elevated user')
                self.enterContext(patch.object(ssh_port_windows, '_user',
                                               lambda security, kernel: current_user_sid(kernel, security)))
            with win._pin(self.data):
                with self.assertRaises(PermissionError):
                    self.data.rename(self.data.with_suffix('.moved'))
            # A full token can default new objects to the Administrators group.
            # Give the synthetic inputs the same explicit owner as the workspace.
            _Windows(self.data)._mkdir(self.data / 'region-presets')
            win.publish_file(self.ca_file, self.data.lstat(), self.ca_file.read_bytes(), lambda: None,
                             previous_stamp=workspace_transfer._stat_stamp(self.ca_file.lstat()))
            win.publish_file(self.source, self.data.lstat(), b'', lambda: None)
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())

    def install(self, revision, transport, name='office'):
        options = dict(rate=5, workers=4, timeout=1, max_bytes=1024, request_profile='minimal')
        country = dict(options=options, warning=dict(en='Review', ru='Проверьте'),
                       dns_lab=dict(profile=name, transport=transport))
        doc = dict(schema=1, issued_at=self.now - 60, expires_at=self.now + 600,
                   revision=revision, countries=dict(DE=country))
        signature = self.signer.sign(region_presets.signing_bytes(doc))
        doc['signature'] = base64.b64encode(signature).decode()
        package = self.data / 'package.json'
        package.write_text(json.dumps(doc))
        region_presets.install(self.data, package, self.key, confirmed=True)

    def prepare(self, transport):
        self.select_dns(transport, credentials=True)
        self.install(7, transport)
        self.binding = json.loads(self.saved.read_bytes())['binding_sha256']
        self.ca_hash = hashlib.sha256(self.ca_file.read_bytes()).hexdigest()
        self.run_args = ['dns-lab', 'run-region', '--data', self.data, '--region-preset', 'DE',
                         '--region-key', self.key, '--region-revision', '7', '--confirm-region',
                         '--local-profile', 'office', self.source, self.saved, self.binding,
                         '--ca-file', self.ca_file, '--cases', self.questions, '--rounds', '2',
                         '--confirm-owner', '--confirm-credentials']
        self.trust = ['--confirm-mihomo-ca-sha256', self.ca_hash]
        self.export = ['--save-desktop-pair', self.source, self.data]
        return self.run_args + self.trust + self.export

    def cli(self, command, status=0):
        with redirect_stdout(StringIO()) as out:
            code = __main__.main(list(map(str, command)))
        self.assertEqual(code, status, out.getvalue())
        for marker in ('local-test-secret', str(self.data), self.server.address, self.binding, self.ca_hash,
                       'private.invalid', 'BEGIN CERTIFICATE'):
            self.assertNotIn(marker, out.getvalue())
        return json.loads(out.getvalue())

    def check_pair(self, transport):
        command = self.prepare(transport)
        self.assertNotIn('profile', self.cli(self.run_args))
        self.assertFalse(self.folder.exists())
        report = self.cli(command)
        self.assertEqual(report['profile'], dict(status='written', target='mihomo_and_desktop',
                                                 transport=transport, trust='client_store_and_pinned_ca'))
        self.assertEqual({p.name for p in self.folder.iterdir()},
                         {'device.yaml', 'lab-ca.pem', 'mihomo.json', 'gateway.json'})
        for path in self.folder.iterdir():
            if path.name != 'mihomo.json':
                self.assertNotIn(b'local-test-secret', path.read_bytes())
        client = json.loads((self.folder / 'mihomo.json').read_bytes())
        self.assertEqual(client['proxies'][0]['password'], 'local-test-secret')
        expected = ('tls://' + self.server.address if transport == 'dot'
                    else 'https://' + self.server.address + '/dns-query')
        for field in ('nameserver', 'proxy-server-nameserver', 'default-nameserver'):
            self.assertEqual(client['dns'][field], [expected])
        self.assertEqual(client['dns']['fallback'], [])
        selection = json.loads((self.folder / 'gateway.json').read_bytes())
        self.assertNotEqual(selection['binding_sha256'], self.binding)
        account, = self.post(dict(action='status'))['accounts']
        preview = self.post(dict(action='preview', ids=[account['id']],
                                 expected_accesses=[['file', account['revision']]],
                                 binding_sha256=selection['binding_sha256']))
        self.assertEqual(preview['candidate']['server'], self.server.address)
        self.assertEqual(preview['candidate']['transport'], transport)
        self.assertEqual(self.cli(command, 2)['reason'], 'output_exists')
        self.assertEqual(len(self.server.received), 4)

    def test_dot(self):
        self.check_pair('dot')

    def test_doh(self):
        self.check_pair('doh')

    def test_approval_is_specific_to_one_source_data_directory_and_client_ca(self):
        command = self.prepare('dot')
        for args, reason in (
                (self.run_args + self.export, 'unsupported_profile_transport'),
                (self.run_args + self.trust, 'invalid_option'),
                (command + self.trust, 'mihomo_ca_mismatch'),
                (command + self.export, 'profile_confirmation_required'),
                (command[:-2] + [self.saved, self.data], 'invalid_local_profile'),
                (command[:-1] + [self.data.parent], 'invalid_local_profile'),
                ([v for v in command if v != '--confirm-credentials'], 'credentials_confirmation_required'),
                (['0' * 64 if v == self.ca_hash else v for v in command], 'mihomo_ca_mismatch'),
                (['0' * 64 if v == self.binding else v for v in command], 'lab_binding_mismatch')):
            with self.subTest(reason=reason):
                self.assertEqual(self.cli(args, 2)['reason'], reason)
        self.assertEqual(self.server.received, [])
        self.assertFalse(self.folder.exists())

    def test_every_answer_must_match_and_include_positive_ipv4(self):
        command = self.prepare('doh')
        single = ['1' if v == '2' else v for v in command]
        self.assertEqual(self.cli(single, 1)['profile']['reason'], 'insufficient_data')
        original = self.questions.read_bytes()
        self.questions.write_text(json.dumps(cases(case('private.invalid', 'AAAA', []))))
        self.assertEqual(self.cli(command, 1)['profile']['reason'], 'insufficient_data')
        self.questions.write_bytes(original)
        self.server.zone = self.answers(A=[])
        self.assertEqual(self.cli(command, 1)['profile']['reason'], 'no_eligible_server')
        self.server.context = self.serve(leaf=service_cert(self.ca)).context
        self.assertEqual(self.cli(command, 1)['summary']['outcomes'], {'certificate_error': 2})
        self.assertFalse(self.folder.exists())

    def test_staged_pair_is_discarded_on_input_or_release_change(self):
        command = self.prepare('dot')
        write = workspace_transfer._write_exclusive

        def staged(change, reason):
            def write_then_change(fd, stage, name, content, created):
                write(fd, stage, name, content, created)
                if name == 'lab-ca.pem':
                    change()

            with patch.object(workspace_transfer, '_write_exclusive', side_effect=write_then_change):
                self.assertEqual(self.cli(command, 2)['reason'], reason)
            self.assertFalse(self.folder.exists())
            self.assertFalse(list(self.data.glob('.pwb-device-*')))
            self.assertFalse(list(self.data.glob('.pwb-dns-*')))

        for path, replacement, code in ((self.source, self.source.read_bytes() + b'\n', 'invalid_lab_profile'),
                                        (self.saved, b'{}', 'invalid_lab_profile'),
                                        (self.ca_file, b'bad', 'invalid_ca')):
            previous = path.read_bytes()
            if os.name == 'nt':
                # Windows holds the input against writes for the whole operation.
                # A sharing violation during the injected edit must abort staging.
                def blocked_edit():
                    with self.assertRaises(PermissionError) as caught:
                        path.write_bytes(replacement)
                    raise caught.exception

                staged(blocked_edit, 'output_unwritable')
                self.assertEqual(path.read_bytes(), previous)
            else:
                staged(lambda: path.write_bytes(replacement), code)
            path.write_bytes(previous)

        clock = [self.now]
        with patch.object(region_presets, '_clock', side_effect=lambda now: clock[-1]):
            staged(lambda: clock.append(self.now + 600), 'expired')
        staged(lambda: self.install(8, 'dot'), 'revision_changed')

    def refresh_args(self):
        self.cli(self.prepare('dot'))
        first_server = self.server
        self.addCleanup(self.assertEqual, first_server.received, first_server.received.copy())
        self.before = {path.name: path.read_bytes() for path in self.folder.iterdir()}
        self.old_binding = json.loads(self.before['gateway.json'])['binding_sha256']
        self.select_dns('doh', credentials=True)
        self.install(8, 'doh', 'branch')
        old = self.binding
        self.binding = json.loads(self.saved.read_bytes())['binding_sha256']
        changes = {'7': '8', 'office': 'branch', self.data / 'dot.json': self.saved, old: self.binding}
        command = [changes.get(v, v) for v in self.run_args]
        return command + self.trust + ['--refresh-desktop-pair', '7', self.old_binding]

    def assert_original(self):
        self.assertEqual(self.before, {path.name: path.read_bytes() for path in self.folder.iterdir()})
        self.assertFalse(list(self.data.glob('.pwb-dns-*')))

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_signed_refresh_switches_both_clients_together(self):
        command = self.refresh_args()
        original = self.folder.stat().st_ino
        report = self.cli(command)
        self.assertEqual(report['profile'], dict(status='updated', target='mihomo_and_desktop',
                                                 transport='doh', trust='client_store_and_pinned_ca',
                                                 previous_revision=7, revision=8))
        self.assertEqual(len(self.server.received), 2)
        self.assertNotEqual(self.folder.stat().st_ino, original)
        self.assertFalse(list(self.data.glob('.pwb-dns-*')))
        after = {path.name: path.read_bytes() for path in self.folder.iterdir()}
        self.assertEqual(self.before.keys(), after.keys())
        for name in ('device.yaml', 'lab-ca.pem'):
            self.assertEqual(self.before[name], after[name])
        client = json.loads(after['mihomo.json'])
        self.assertEqual(client['proxies'][0]['password'], 'local-test-secret')
        for field in ('nameserver', 'proxy-server-nameserver', 'default-nameserver'):
            self.assertEqual(client['dns'][field], ['https://' + self.server.address + '/dns-query'])
        selection = json.loads(after['gateway.json'])
        self.assertNotEqual(selection['binding_sha256'], self.old_binding)
        self.assertNotEqual(selection['binding_sha256'], self.binding)
        account, = self.post(dict(action='status'))['accounts']
        preview = self.post(dict(action='preview', ids=[account['id']],
                                 expected_accesses=[['file', account['revision']]],
                                 binding_sha256=selection['binding_sha256']))
        self.assertEqual(preview['candidate']['server'], self.server.address)
        self.assertEqual(preview['candidate']['transport'], 'doh')
        self.assertEqual(self.cli(command, 2)['reason'], 'lab_binding_mismatch')
        self.assertEqual(len(self.server.received), 2)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_refresh_requires_signed_history_owner_and_intact_pair_before_queries(self):
        command = self.refresh_args()
        for args, reason in (
                (command + self.export, 'invalid_option'),
                (command + command[-3:], 'profile_confirmation_required'),
                (command[:-2] + ['8', self.old_binding], 'invalid_previous_pair'),
                (command[:-2] + ['6', self.old_binding], 'invalid_previous_release'),
                (command[:-1] + ['0' * 64], 'lab_binding_mismatch'),
                (command + ['--output', self.folder / 'report'], 'output_unwritable'),
                ([v for v in command if v != '--confirm-region'], 'confirmation_required'),
                ([v for v in command if v != '--confirm-owner'], 'profile_confirmation_required'),
                ([v for v in command if v != '--confirm-credentials'], 'credentials_confirmation_required'),
                (['0' * 64 if v == self.ca_hash else v for v in command], 'mihomo_ca_mismatch'),
                (['0' * 64 if v == self.binding else v for v in command], 'lab_binding_mismatch')):
            with self.subTest(reason=reason):
                self.assertEqual(self.cli(args, 2)['reason'], reason)
                self.assert_original()
        client = self.folder / 'mihomo.json'
        client.write_bytes(self.before['mihomo.json'].replace(b'local-test-secret', b'other-login'))
        self.assertEqual(self.cli(command, 2)['reason'], 'invalid_previous_pair')
        self.assertIn(b'other-login', client.read_bytes())
        client.write_bytes(self.before['mihomo.json'])
        extra = self.folder / 'extra'
        extra.symlink_to(self.source)
        self.assertEqual(self.cli(command, 2)['reason'], 'invalid_previous_pair')
        self.assertTrue(extra.is_symlink())
        extra.unlink()
        for revision in (7, 8):
            path, = (self.data / 'region-presets').glob(f'{revision:016d}-*.json')
            previous = path.read_bytes()
            path.write_bytes(previous.replace(b'Review', b'Edited'))
            self.cli(command, 2)
            path.write_bytes(previous)
        self.assert_original()
        self.assertEqual(self.server.received, [])

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_refresh_fails_closed_during_measurement_and_publication(self):
        command = self.refresh_args()
        self.server.zone = self.answers(A=[])
        self.assertEqual(self.cli(command, 1)['profile']['reason'], 'no_eligible_server')
        self.assert_original()
        self.server.zone = self.zone
        with patch.object(dns_lab_refresh, '_exchange_operation', return_value=Mock(return_value=-1)):
            self.assertEqual(self.cli(command, 2)['reason'], 'atomic_refresh_failed')
            self.assert_original()
        with patch.object(workspace_transfer, '_write_exclusive', side_effect=OSError):
            self.assertEqual(self.cli(command, 2)['reason'], 'output_unwritable')
            self.assert_original()
        with region_presets._install_lock(self.data / 'region-presets', blocking=False):
            self.assertEqual(self.cli(command, 2)['reason'], 'storage_error')
            self.assert_original()
        write = workspace_transfer._write_exclusive

        def staged(change, reason):
            def write_then_change(fd, stage, name, content, created):
                write(fd, stage, name, content, created)
                if name == 'lab-ca.pem':
                    change()

            with patch.object(workspace_transfer, '_write_exclusive', side_effect=write_then_change):
                self.assertEqual(self.cli(command, 2)['reason'], reason)
            self.assert_original()

        staged(lambda: (self.folder / 'mihomo.json').write_bytes(self.before['mihomo.json']), 'pair_changed')
        clock = [self.now]
        with patch.object(region_presets, '_clock', side_effect=lambda now: clock[-1]):
            staged(lambda: clock.append(self.now + 600), 'expired')
        staged(lambda: self.install(9, 'doh', 'branch'), 'revision_changed')
