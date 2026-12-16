"""Opt-in real Mac -> isolated ARM64 Linux guest, with no external interfaces."""

import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import vpn_lab_runtime as lab, version_notice
from tests import test_personal_browser as browser
from tests.test_vm_console import console


@unittest.skipUnless(
    os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and os.environ.get('PROXY_WORKBENCH_TEST_VM') == '1',
    'requires explicitly prepared guest and local Chrome',
)
class DesktopGuest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)

    def test_confirm_switch_refresh_and_restore_real_guest(self):
        from playwright.sync_api import expect

        actual = self.server.app.vpn_lab
        self.assertIsNotNone(actual)
        self.addCleanup(actual.close)
        serial = bytearray()
        original = lab._Channel._read

        def read(instance):
            start = len(instance.pending)
            result = original(instance)
            serial.extend(instance.pending[start:])
            return result

        self.enterContext(patch.object(lab._Channel, '_read', read))
        page = self.page
        page.locator('.nav[data-tab="gateway"]').click()
        status = page.locator('#vpn-lab-status')
        start = page.locator('#vpn-lab-start')
        apply = page.locator('#vpn-lab-apply')
        stop = page.locator('#vpn-lab-stop')
        expect(start).to_be_enabled()
        page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertEqual(actual.status()['state'], 'off')
        page.on('dialog', lambda dialog: dialog.accept())
        start.click()
        expect(status).to_have_attribute('data-profile', 'A', timeout=65000)
        self.assertTrue(actual.status()['verified'])
        page.reload()
        page.locator('.nav[data-tab="gateway"]').click()
        expect(apply).to_be_enabled()
        apply.click()
        expect(status).to_have_attribute('data-profile', 'B', timeout=25000)
        expect(apply).to_be_disabled()
        self.assertTrue(actual.status()['verified'])
        stop.click()
        expect(status).to_have_attribute('data-restored', 'true', timeout=25000)
        self.assertEqual(actual.status()['state'], 'off')
        self.assertIsNone(actual._process)
        nonce = (actual.directory / 'nonce').read_text(encoding='ascii')
        receipt = console.verify_console(bytes(serial), nonce, service_interactive=True)
        self.assertTrue(receipt.get('service_interactive_verified'), receipt.get('code'))
        self.assertEqual(receipt['markers_delivered'], 2)
        self.assertEqual([cmd for cmd in receipt['commands'] if cmd != 'STATUS'], ['START', 'APPLY', 'STOP'])
        self.assertTrue(receipt['cleanup_confirmed'])
        self.assertEqual(receipt['direct_deliveries'], 0)
        print('DESKTOP_GUEST_RECEIPT', json.dumps(receipt, sort_keys=True))
