"""Fresh signed DNS choice to a Desktop preview and Mihomo, with only local TLS stands."""
import base64
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__, file_vault, region_presets, workspace_transfer
from tests import test_personal_dns182 as desktop
from tests.test_ca_integration import service_cert
from tests.test_dns_lab import case, cases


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
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())

    def install(self, revision, transport):
        options = dict(rate=5, workers=4, timeout=1, max_bytes=1024, request_profile='minimal')
        country = dict(options=options, warning=dict(en='Review', ru='Проверьте'),
                       dns_lab=dict(profile='office', transport=transport))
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

        for path, replacement, code in ((self.source, self.source.read_bytes() + b'\n', 'invalid_lab_profile'),
                                        (self.saved, b'{}', 'invalid_lab_profile'),
                                        (self.ca_file, b'bad', 'invalid_ca')):
            previous = path.read_bytes()
            staged(lambda: path.write_bytes(replacement), code)
            path.write_bytes(previous)

        clock = [self.now]
        with patch.object(region_presets, '_clock', side_effect=lambda now: clock[-1]):
            staged(lambda: clock.append(self.now + 600), 'expired')
        staged(lambda: self.install(8, 'dot'), 'revision_changed')
