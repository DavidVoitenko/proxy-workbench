"""Desktop can require the platform signature before a download leaves staging."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import httpx

from proxy_workbench.desktop.updates import desktop as updates, version_notice
from proxy_workbench.delivery import update_preflight as check
from tests.desktop.updates import (
    test_catalog175 as daily, test_desktop_updates as common, test_windows_update170 as windows,
)
from tests.support.web_support import APP_JS, ServerFixture, node_ok


def bind(server):
    host = SimpleNamespace(quit=Mock(), app=server.app, server=server.server, _quitting=False)
    host.app.version_notice.catalog.bind_installer(host)
    return host


class WindowsDownload(unittest.TestCase):
    issue = windows.WindowsCheck.issue
    result = windows.WindowsCheck.result
    probe = windows.WindowsCheck.probe
    post = windows.WindowsCheck.post

    def setUp(self):
        windows.WindowsCheck.setUp(self)
        common.SignedUpdates.fake_release(self)
        self.post(dict(action='catalog-check'))
        self.selection = dict(common.SignedUpdates.confirmation(self.result(self.service)),
                              action='catalog-download-windows', confirm_signature=True)
        self.post(self.selection, 400)  # The stand-alone server has no Desktop host.
        self.machine = bind(self.server)

    def test_strict_separate_consent_and_no_launch(self):
        for delta in (dict(confirm_signature=1), dict(confirm_signature=False), dict(confirm=False),
                      dict(action='catalog-download-macos'), dict(sha256='0'*64), dict(size=1),
                      dict(key_id='a'*64), dict(url='https://invalid.test/'), dict(path='file.exe')):
            self.post(dict(self.selection, **delta), 400)
        self.post({k: v for k, v in self.selection.items() if k != 'confirm_signature'}, 400)
        self.gh.assert_not_called()
        self.run.assert_not_called()

        def during_check(argv, **kwargs):
            self.assertFalse(self.package.exists())
            self.assertEqual(self.attested, ['SHA256SUMS', self.package.name])
            return self.probe(argv, **kwargs)

        self.run.side_effect = during_check
        self.post(self.selection)
        state = self.result(self.service, code='windows_signature_verified')
        self.assertTrue(state['downloaded'] and state['package_verified'] and state['windows_verified'])
        self.assertEqual(state['certificate_sha256'], windows.CERT.lower())
        self.assertEqual(self.package.read_bytes(), self.assets[self.package.name])
        self.assertEqual(check._stamp(self.package), self.service.catalog._pins[-1])
        self.assertNotIn(state['install_token'], (self.home / updates.STATE_NAME).read_text())
        self.assertNotIn('signature_download', state)
        self.post(self.selection, 400)
        self.machine.quit.assert_not_called()

    def test_reject_signature_and_preserve_existing_files(self):
        self.report[1] = 'FF' * 32
        self.post(self.selection)
        state = self.result(self.service, code='windows_signature_failed')
        self.assertTrue(state['download_failed'])
        self.assertFalse(state['package_verified'] or state['windows_verified'] or self.package.exists())
        self.assertNotIn('install_token', state)
        self.assertFalse(list(self.folder.glob('.download-*')))
        self.package.write_bytes(b'owner')
        self.post(self.selection)
        self.result(self.service, code='output_exists')
        self.assertEqual(self.package.read_bytes(), b'owner')
        self.machine.quit.assert_not_called()

    def test_expiry_during_signature_blocks_publication(self):
        checked = self.now

        def expire(argv, **kwargs):
            self.now = checked + version_notice.DAY
            return self.probe(argv, **kwargs)

        self.run.side_effect = expire
        self.post(self.selection)
        state = self.result(self.service, code='expired', checked_at=checked)
        self.assertFalse(state['available'] or state['package_verified'] or self.package.exists())
        self.machine.quit.assert_not_called()

    def test_changed_staging_file_blocks_publication(self):
        def replace(argv, **kwargs):
            if '-Command' in argv:
                Path(kwargs['env']['PWB_SETUP']).write_bytes(b'changed')
            return self.probe(argv, **kwargs)

        self.run.side_effect = replace
        self.post(self.selection)
        state = self.result(self.service, code='changed_during_check')
        self.assertNotIn('install_token', state)
        self.assertFalse(self.package.exists())


class MacDownload(unittest.TestCase):
    issue = common.SignedUpdates.issue
    result = common.SignedUpdates.result
    metadata = daily.DailyCatalog.metadata
    asset = daily.DailyCatalog.asset
    post = windows.WindowsCheck.post

    def test_live_signed_notification_through_apple_checks(self):
        daily.DailyCatalog.setUp(self)
        common.SignedUpdates.mac_probes(self)
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        service = self.server.app.version_notice
        service.catalog._clock = lambda: self.now
        service.catalog._transport = httpx.MockTransport(self.metadata)
        machine = bind(self.server)
        self.post(daily.ENABLE)
        state = self.result(service, code='available')
        self.assertTrue(state['signature_download'])
        self.gh.assert_not_called()
        self.run.assert_not_called()
        self.https.side_effect = self.package_request
        action = dict(common.SignedUpdates.confirmation(state), action='catalog-download-macos',
                      confirm_signature=True)
        self.failing = 4
        self.post(action)
        self.result(service, code='macos_ticket_failed')
        self.assertFalse(self.package.exists())
        self.failing = None
        self.post(action)
        state = self.result(service, code='macos_image_ready')
        self.assertTrue(state['downloaded'] and state['macos_verified'] and state['install_token'])
        self.assertEqual(state['developer_team'], 'ABC123DE45')
        self.assertEqual(self.package.read_bytes(), self.assets[self.package.name])
        self.assertEqual(check._stamp(self.package), service.catalog._pins[-1])
        self.assertNotIn('/usr/bin/open', [cmd[0] for cmd in self.commands])
        machine.quit.assert_not_called()


class DownloadControls(unittest.TestCase):
    def test_both_confirmations_before_one_request(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text(encoding='utf-8') + r"""
const assert = require('node:assert/strict');
const uiLabel = k => k;
const node = () => ({style:{}, append(){}, setAttribute(){}, addEventListener(){}});
const controls = {}, requests = [], dialogs = [], choices = [false, true, false, true, true];
const window = {confirm(text) {dialogs.push(text); return choices.shift();}};
const button = (key, click) => (controls[key] = {click});
const release = {version:'3.0.0', sha256:'digest', key_id:'key', size:123, artifact:'image.dmg'};
const data = {...release, available:true, publisher_verified:true, signature_download:true};
pwbDesktopUpdates({data, settings:node(), header:node(), node, button, update:v=>requests.push(v)});
const combined = controls['signedUpdate.download + signedUpdate.verifyMac'];
combined.click();
combined.click();
assert.deepEqual(requests, []);
combined.click();
assert.deepEqual(requests, [{...release, action:'catalog-download-macos', confirm:true, confirm_signature:true}]);
assert.ok(dialogs[3].includes('confirmDownload') && dialogs[4].includes('confirmMac'));
for (const prompt of dialogs) for (const value of ['image.dmg','digest','key']) assert.ok(prompt.includes(value));
""")
