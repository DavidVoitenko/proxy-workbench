"""Opt-in real Mac -> isolated ARM64 Linux guest, with no external interfaces."""

import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import lab_runtime as lab
from tests.proxies.checks import test_personal_browser as browser
from tests.project.test_vm_console import console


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
        self.assertIsNotNone(actual, 'Prepare the guest and set both VPN_LAB variables per docs/development/vpn-lab-desktop.md')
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

        def confirm(button, *, accept):
            dialogs = []

            def answer(dialog):
                dialogs.append(dialog.type)
                if accept:
                    dialog.accept()
                else:
                    dialog.dismiss()

            page.once('dialog', answer)
            button.click()
            self.assertEqual(dialogs, ['confirm'])

        expect(start).to_be_enabled()
        confirm(start, accept=False)
        self.assertEqual(actual.status()['state'], 'off')
        self.assertIsNone(actual._process)
        confirm(start, accept=True)
        expect(status).to_have_attribute('data-profile', 'A', timeout=65000)
        self.assertTrue(actual.status()['verified'])
        process = actual._process
        self.assertIsNotNone(process)
        page.reload()
        page.locator('.nav[data-tab="gateway"]').click()
        expect(status).to_have_attribute('data-profile', 'A')
        expect(apply).to_be_enabled()
        confirm(apply, accept=False)
        self.assertEqual(actual.status()['profile'], 'A')
        confirm(apply, accept=True)
        expect(status).to_have_attribute('data-profile', 'B', timeout=25000)
        expect(apply).to_be_disabled()
        self.assertTrue(actual.status()['verified'])
        self.assertIs(actual._process, process)
        stop.click()
        expect(status).to_have_attribute('data-restored', 'true', timeout=25000)
        expect(status).to_have_attribute('data-state', 'off')
        expect(status).to_have_attribute('data-profile', '')
        expect(start).to_be_enabled()
        expect(stop).to_be_disabled()
        self.assertEqual(actual.status()['state'], 'off')
        self.assertEqual(process.returncode, 0)
        self.assertIsNone(actual._process)
        nonce = (actual.directory / 'nonce').read_text(encoding='ascii')
        receipt = console.verify_console(bytes(serial), nonce, service_interactive=True)
        self.assertTrue(receipt.get('service_interactive_verified'), receipt.get('code'))
        self.assertEqual(receipt['markers_delivered'], 2)
        # Each change must be followed by a fresh guest status. Allow periodic heartbeats.
        self.assertRegex(' '.join(receipt['commands']), r'^START( STATUS)+ APPLY( STATUS)+ STOP$')
        self.assertTrue(receipt['cleanup_confirmed'])
        self.assertEqual(receipt['direct_deliveries'], 0)
        print('DESKTOP_GUEST_RECEIPT', json.dumps(receipt, sort_keys=True))
