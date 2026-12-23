"""Desktop entry, approval and export of exact DIRECT names. Loopback only."""
import os
import unittest

from tests.vpn import test_country_browser134 as browser
from tests.vpn.test_vpn_restore_browser import TRUST


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DirectBatch(unittest.TestCase):
    setUp = browser.CountryBrowser.setUp
    button = staticmethod(browser.CountryBrowser.button)
    choose = browser.CountryBrowser.choose
    request = browser.CountryBrowser.request

    def test_batch_is_atomic_and_every_name_requires_approval(self):
        from playwright.sync_api import expect

        save = self.choose('sing-box', 'Save device profile')
        field = self.panel.get_by_label('Country and site')
        base = self.panel.get_by_label('Your domain without www')
        add = self.button(self.panel, 'Add domain and www to DIRECT')
        trust = self.panel.get_by_label(TRUST)
        original = field.input_value()
        for value in ('a.invalid,,b.invalid', 'a.invalid, A.INVALID.', 'a.invalid,*.b.invalid',
                      'a.invalid,www.b.invalid', 'a.invalid,https://b.invalid',
                      ','.join(f'host{i}.invalid' for i in range(129))):
            base.fill(value)
            expect(add).to_be_disabled()
        base.fill('a.invalid,shop.invalid')
        add.click()
        expect(field).to_have_value(original)
        base.fill('A.invalid., b.invalid')
        add.click()
        names = ['a.invalid', 'www.a.invalid', 'b.invalid', 'www.b.invalid']
        expect(field).to_have_value(original + ''.join('\nDIRECT ' + name for name in names))
        expect(trust).not_to_be_checked()
        trust.check()
        prompts = []
        self.page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        with self.request('country-export') as reply, self.page.expect_download():
            save.click()
        self.assertEqual(reply.value.status, 200)
        self.assertEqual(reply.value.request.post_data_json['approved_direct'], names)
        self.assertTrue(any(set(names) <= set(msg.splitlines()) for msg in prompts))
        expect(trust).not_to_be_checked()
