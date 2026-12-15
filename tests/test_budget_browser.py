"""Use the normal Sources controls with temporary local stores only."""
import os
import unittest
from tests import test_personal_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class BudgetBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_select_provider_review_and_remove_without_rounding_or_storage_crossover(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        def add(label, text):
            ticket = desk.handle('preview',dict(text=text))['ticket']
            desk.handle('import',dict(ticket=ticket,provider=label,storage='session'))

        add('Alpha', 'http://user:Private-Marker@one.invalid:8080')
        add('alpha', 'http://user:Private-Marker@two.invalid:8080')
        add('Beta', 'http://user:Private-Marker@three.invalid:8080')
        area = self.page.locator('#personal-providers')
        self.button(area,'Provider traffic budget').click()
        provider = area.get_by_role('combobox',name='Provider',exact=True)
        expect(provider.locator('option')).to_have_count(2)
        provider.select_option(label='Alpha')
        amount = area.locator('[name=provider-limit-gb]')
        expect(amount).to_be_visible()
        expect(area).to_contain_text('No shared budget set')
        expected = dict(provider='Alpha',storage='session')
        def read(**fields):
            return desk.handle('provider-budget',dict(expected,**fields))['budget']
        save = self.button(area,'Save traffic budget')
        remove = self.button(area,'Disable traffic budget')
        for bad in ['0.0000000001', '1e3', '-1', '9007199.254740992']:
            amount.fill(bad)
            save.click()
            expect(area).to_contain_text('9 decimal places')
            self.assertIsNone(read())
        amount.fill('0,000000301')
        area.get_by_role('combobox',name='Billing period',exact=True).select_option('month')
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        save.click()
        self.assertIsNone(read())
        self.page.on('dialog',lambda dialog:dialog.accept())
        save.click()
        expect(remove).to_be_enabled()
        expect(amount).to_have_value('0.000000301')
        self.assertEqual((read()['limit_bytes'],read()['period']),(301,'month'))
        self.assertIsNone(read(provider='Beta'))
        self.assertIsNone(read(storage='system'))
        provider.select_option(label='Beta')
        expect(remove).to_be_disabled()
        expect(amount).to_have_value('')
        amount.fill('0')
        save.click()
        expect(area).to_contain_text('The traffic limit has been reached')
        self.assertTrue(read(provider='Beta')['exhausted'])
        provider.select_option(label='Alpha')
        expect(amount).to_have_value('0.000000301')
        remove.click()
        expect(area).to_contain_text('No shared budget set')
        self.assertIsNone(read())
        self.assertTrue(read(provider='Beta')['exhausted'])
        for marker in ('Private-Marker','one.invalid','two.invalid','three.invalid'):
            self.assertNotIn(marker,area.inner_html())
        self.page.locator('button.nav[data-tab=gateway]').click()
        expect(area.locator('#provider-budget-form')).to_have_count(0)
        self.assertNotIn('Alpha',area.inner_html())
