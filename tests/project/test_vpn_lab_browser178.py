"""Opt-in local guest loss through the real Desktop panel, with no external NIC."""
import os
import unittest

from tests.vpn import test_vpn_lab_browser139 as guest


@unittest.skipUnless(
    os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and os.environ.get('PROXY_WORKBENCH_TEST_VM') == '1',
    'requires explicitly prepared guest and local Chrome',
)
class LostGuest(unittest.TestCase):
    setUp = guest.DesktopGuest.setUp

    def test_loss_of_confirmed_b_restarts_only_after_approval(self):
        from playwright.sync_api import expect

        lab = self.server.app.vpn_lab
        self.assertIsNotNone(lab)
        self.addCleanup(lab.close)
        page = self.page
        page.locator('.nav[data-tab="gateway"]').click()
        status = page.locator('#vpn-lab-status')
        recover = page.locator('#vpn-lab-recover')

        def approve(action, accepted=True):
            def answer(dialog):
                self.assertEqual(dialog.type, 'confirm')
                dialog.accept() if accepted else dialog.dismiss()
            page.once('dialog', answer)
            page.locator('#vpn-lab-' + action).click()

        approve('start')
        expect(status).to_have_attribute('data-profile', 'A', timeout=65000)
        approve('apply')
        expect(status).to_have_attribute('data-profile', 'B', timeout=25000)
        self.assertTrue(lab.status()['verified'])
        process = lab._process
        self.assertIsNotNone(process)
        # Terminate only this test's newly created, disconnected guest launcher.
        self.assertIsNone(process.poll())
        process.kill()
        expect(recover).to_be_visible(timeout=30000)
        expect(status).to_have_attribute('data-profile', '')
        self.assertFalse(lab.status()['verified'])
        self.assertIsNone(lab._process)
        approve('recover', accepted=False)
        self.assertIsNone(lab._process)
        self.assertEqual(lab.status()['recovery']['profile'], 'B')
        approve('recover')
        expect(status).to_have_attribute('data-profile', 'B', timeout=85000)
        self.assertIsNot(lab._process, process)
        self.assertTrue(lab.status()['verified'])
        self.assertIsNone(lab.status()['recovery'])
        expect(recover).to_be_hidden()
        page.locator('#vpn-lab-stop').click()
        expect(status).to_have_attribute('data-restored', 'true', timeout=25000)
        expect(status).to_have_attribute('data-state', 'off')
        self.assertIsNone(lab._process)

    def test_one_preapproved_recovery_restores_b_and_never_rearms_itself(self):
        from playwright.sync_api import expect

        lab = self.server.app.vpn_lab
        self.assertIsNotNone(lab)
        self.addCleanup(lab.close)
        page = self.page
        page.locator('.nav[data-tab="gateway"]').click()
        status = page.locator('#vpn-lab-status')

        def approve(action):
            prompts = []
            def answer(dialog):
                prompts.append(dialog.type)
                dialog.accept()
            page.once('dialog', answer)
            page.locator('#vpn-lab-' + action).click()
            self.assertEqual(prompts, ['confirm'])

        approve('start')
        expect(status).to_have_attribute('data-profile', 'A', timeout=65000)
        approve('arm')
        expect(page.locator('#vpn-lab-disarm')).to_be_visible()
        approve('apply')
        expect(status).to_have_attribute('data-profile', 'B', timeout=25000)
        original = lab._process
        self.assertEqual(lab.status()['automatic']['state'], 'armed')
        original.kill()
        # Wait on the guest state, not the last rendered label from the old VM.
        with lab._changed:
            self.assertTrue(lab._changed.wait_for(
                lambda: lab._state == 'active' and lab._process is not original, timeout=85))
        self.assertTrue(lab.status()['verified'])
        self.assertEqual(lab.status()['profile'], 'B')
        self.assertEqual(lab.status()['automatic']['state'], 'used')
        page.locator('#vpn-lab-refresh').click()
        expect(page.locator('#vpn-lab-disarm')).to_be_hidden()
        expect(page.locator('#vpn-lab-arm')).to_be_hidden()
        expect(status).to_have_attribute('data-profile', 'B')
        lab._process.kill()
        expect(status).to_have_attribute('data-state', 'error', timeout=30000)
        self.assertIsNone(lab._process)
        self.assertFalse(lab.status()['verified'])
        self.assertIsNone(lab.status()['recovery'])
