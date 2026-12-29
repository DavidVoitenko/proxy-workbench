"""Opt-in Chrome check of "Three questions, one step" on the page "How it works"."""
import os
import unittest

from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HelpTreePage(unittest.TestCase):
    setUp, route, until = ui.Desktop.setUp, ui.Desktop.route, ui.Desktop.until

    def fold(self, name):
        """Open one answer the way a person does."""
        node = self.page.locator(f'#help-tree [data-help="{name}"]')
        node.locator(':scope > summary').click()
        return node.locator(':scope > .faq-answer')

    def test_three_answers_lead_to_one_step_and_every_message_is_found(self):
        from playwright.sync_api import expect
        self.page.goto(self.url + '#help')
        tree = self.page.locator('#help-tree')
        expect(tree.locator('h2')).to_have_text('Three questions, one step')
        expect(self.page.get_by_role('region', name='Three questions, one step')).to_have_id('help-tree')
        # Nothing but the four devices is there until somebody asks.
        self.assertEqual(tree.locator('details').count(), 4)
        self.fold('computer')
        self.fold('not-yet')
        cafe = self.fold('not-yet-cafe')
        expect(cafe).to_contain_text('Open any site in the browser and do that: the search goes on by itself.')
        link = cafe.locator('a')
        expect(link).to_have_attribute('href', 'https://proxyworkbench.com/start/hotel-wifi.html')
        expect(link).to_have_attribute('rel', 'noopener noreferrer')
        # The words of the screen find the message, in any case and in any order.
        everything = self.fold('all')
        everything.locator('input').fill('DISK space')
        expect(everything.locator('li:visible')).to_contain_text(['There is not enough space on the disk. Free some and try again.'])
        everything.locator('input').fill('Address accepts no connection')
        expect(everything.locator('li:visible')).to_have_count(1)
        expect(everything.locator('li:visible')).to_contain_text('Check that the port is open')
        everything.locator('input').fill('no such words at all')
        expect(everything.locator('li')).to_have_count(0)
        expect(everything.locator('.faq-accordion > p')).to_have_text('Nothing found. Try one simple word.')
        # The step opens its place in the program.
        self.fold('site').get_by_role('button', name='A site does not open').click()
        expect(self.page.locator('#page-unblock')).to_be_visible()
        # Other devices also offer an in-app button alongside the guide link.
        self.page.goto(self.url + '#help')
        iphone = self.fold('iphone')
        expect(iphone.get_by_role('button', name='Connect a phone')).to_be_visible()
        expect(iphone.locator('a')).to_have_attribute('href', 'https://proxyworkbench.com/start/it-does-not-work.html#iphone')
        tv = self.fold('tv')
        expect(tv.get_by_role('button', name='TV and console')).to_be_visible()
        expect(tv.locator('a')).to_have_attribute('href', 'https://proxyworkbench.com/start/tv-console-router.html')

    def test_the_tree_changes_its_language(self):
        from playwright.sync_api import expect
        self.page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'de')")
        self.page.goto(self.url + '#help')
        expect(self.page.locator('#help-tree h2')).to_have_text('Drei Fragen, ein Schritt')
        self.fold('computer')
        offline = self.fold('offline')
        expect(offline).to_contain_text('Welches Netz?')
        expect(self.fold('offline-home').locator('a')).to_have_attribute('href', 'https://proxyworkbench.com/start/connected-but-nothing-opens.de.html')
        everything = self.fold('all')
        everything.locator('input').fill('Kein Internet')
        rows = [text.strip() for text in everything.locator('[data-help="m-offline"] li:visible').all_inner_texts()]
        self.assertEqual(rows.count('Kein Internet'), 1, rows)


if __name__ == '__main__':
    unittest.main()
