"""Owner-only DNS import. Synthetic data, private temp storage and loopback HTTP only."""
import base64
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle, file_vault
from proxy_workbench.network.dns import lab_profile as dns_lab_profile
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.base import test_personal_dns182 as desktop


def encode(raw):
    return base64.b64encode(raw).decode('ascii')


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DNSImport(unittest.TestCase):
    free_port = staticmethod(desktop.DesktopDNS.free_port)
    answers = staticmethod(desktop.DesktopDNS.answers)
    post = desktop.DesktopDNS.post

    def setUp(self):
        desktop.DesktopDNS.setUp(self)  # includes the offline socket guard
        self.folder.rmdir()  # empty legacy fixture directory
        state = self.post(dict(action='status'))
        self.assertTrue(state['import_available'])
        account, = state['accounts']
        self.exit = vpn_exits.Exit(self.entry, vpn_exits.Source.OWNER_APPROVED)
        self.export = vpn_devices.render_clash([self.exit], include_credentials=False, confirm=False).to_bytes()
        self.ca = self.ca_file.read_bytes()
        selection = dns_lab_profile._selection('127.0.0.1:8853', 'dot', hashlib.sha256(self.export).hexdigest(),
                                               dns_lab_profile._pin(self.ca_file))
        self.selection = json.dumps(selection).encode()
        self.base = dict(ids=[account['id']], expected_accesses=[['file', account['revision']]],
                         binding_sha256=selection['binding_sha256'])
        self.preview = dict(self.base, action='import-preview', source=encode(self.export),
                            selection=encode(self.selection), pem=encode(self.ca))

    def approve(self):
        result = self.post(self.preview)
        self.assertFalse(self.folder.exists())
        self.assertEqual(result['import_candidate']['server'], '127.0.0.1:8853')
        self.assertEqual(result['import_candidate']['ca_sha256'], hashlib.sha256(self.ca).hexdigest())
        self.assertEqual(result['import_candidate']['binding_sha256'], self.base['binding_sha256'])
        return dict(self.preview, action='import-save', review=result['review'], confirm=True)

    def test_new_private_files_then_separate_normal_start(self):
        save = self.approve()
        saved = self.post(save)
        self.assertTrue(saved['saved'])
        self.assertNotEqual(saved['review'], save['review'])
        self.assertFalse(self.post(dict(action='status'))['import_available'])
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()},
                         {'device.yaml': self.export, 'gateway.json': self.selection, 'lab-ca.pem': self.ca})
        if os.name == 'posix':
            for path in [self.folder, *self.folder.iterdir()]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        start = dict(self.base, action='start', review=saved['review'], confirm=True, confirm_dns=True)
        active = self.post(start)['active']
        self.assertTrue(active['current'])
        self.post(self.preview, 409)
        self.post(dict(action='stop', listener=active['listener'], confirm=True))
        self.assertEqual(self.post(save, 400)['code'], 'dns_folder_exists')
        self.assertEqual(self.post(dict(self.base, action='preview'))['candidate'], saved['candidate'])

    def test_reject_paths_secrets_changed_ca_and_unapproved_binding(self):
        private = vpn_devices.render_clash([self.exit], include_credentials=True, confirm=True).to_bytes()
        other = desktop.fixture.pem(desktop.fixture.issue('Other synthetic CA'))
        for change in (dict(path='/denied'), dict(ca_file='lab.pem'), dict(selection='../other.json'),
                       dict(source=encode(private)), dict(source=encode(self.export + b' ')),
                       dict(pem=encode(self.ca + b'-----BEGIN PRIVATE KEY-----')),
                       dict(pem=encode(other)), dict(pem=encode(self.ca + b'\n')), dict(pem=True),
                       dict(binding_sha256='0'*64), dict(selection=encode(self.selection.ljust(1025))),
                       dict(selection=encode(b'{"schema":1,' + self.selection[1:]))):
            self.post(dict(self.preview, **change), 400)
        self.assertFalse(self.folder.exists())

    def test_current_review_one_use_same_vault_and_exact_uploads(self):
        for change in (dict(confirm=1), dict(review='wrong'), dict(expected_accesses=[['file', 999]]),
                       dict(selection=encode(self.selection + b' ')), dict(pem=encode(self.ca + b' '))):
            save = self.approve()
            self.post(dict(save, **change), 400)
            self.post(save, 400)
        save = self.approve()
        self.post({}, route='vault-lock')
        self.post(dict(password=desktop.fixture.broker.PASSWORD), route='vault-unlock')
        self.post(save, 400)
        save = self.approve()
        desk = self.web.app.personal
        desk._dns_review = (*desk._dns_review[:2], 0)
        self.post(save, 400)
        save = self.approve()
        self.post(dict(self.base, action='start', review=save['review'], confirm=True, confirm_dns=True), 400)
        self.assertFalse(self.folder.exists())

    def test_interrupted_write_and_racing_destination(self):
        original = workspace_transfer._write_exclusive

        def fail_second(fd, stage, name, raw, created):
            if name == 'gateway.json':
                raise OSError
            original(fd, stage, name, raw, created)

        save = self.approve()
        with patch.object(workspace_transfer, '_write_exclusive', fail_second):
            self.post(save, 400)
        self.assertFalse(self.folder.exists())
        self.assertFalse(list(self.data.glob('.pwb-device-*')))
        publish = corporate_bundle._publish

        def race(*args):
            self.folder.mkdir()
            publish(*args)

        save = self.approve()
        with patch.object(corporate_bundle, '_publish', race):
            self.assertEqual(self.post(save, 400)['code'], 'dns_folder_exists')
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertFalse(list(self.data.glob('.pwb-device-*')))

    def test_change_during_readback_never_issues_start_review(self):
        save = self.approve()
        publish = corporate_bundle._publish

        def replace_selection(*args):
            publish(*args)
            # Semantically identical JSON, but different from the reviewed bytes.
            (self.folder / 'gateway.json').write_bytes(self.selection + b' ')

        with patch.object(corporate_bundle, '_publish', replace_selection):
            self.post(save, 400)
        self.assertIsNone(self.web.app.personal._dns_review)
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
        self.assertEqual(len(list(self.folder.iterdir())), 3)

    @unittest.skipUnless(os.name == 'posix', 'POSIX link')
    def test_existing_link_is_never_followed(self):
        save = self.approve()
        other = self.data / 'other'
        other.mkdir()
        self.folder.symlink_to(other, target_is_directory=True)
        self.post(save, 400)
        self.assertTrue(self.folder.is_symlink())
        self.assertEqual(list(other.iterdir()), [])
