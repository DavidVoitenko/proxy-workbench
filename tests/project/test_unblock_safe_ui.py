"""The page "How safe is it?" in Chrome: from the consent, from all ways, from the list of proxies and from the help."""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_SAFE_SHOTS')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SafeTests(unittest.TestCase):
    setUp, route, until, needs, home, looking = (getattr(base.Desktop, name) for name in ('setUp', 'route', 'until', 'needs', 'home', 'looking'))
    open = base.Desktop.open

    def shot(self, name, whole=None):
        if SHOTS:
            self.page.wait_for_timeout(500)
            if whole:
                whole.screenshot(path=str(Path(SHOTS) / f'{name}.png'))
            else:
                self.page.screenshot(path=str(Path(SHOTS) / f'{name}.png'))

    def complete(self, area):
        """Five kinds of servers with three answers each, and every other part of the page."""
        from playwright.sync_api import expect
        expect(area.locator('.pw-safe-way h4')).to_have_text(['Free server', 'Free proxy', 'Paid proxy or VPN', 'Your own server', 'Without a server'])
        expect(area.locator('.pw-safe-way dd')).to_have_count(15)
        for number in (0, 1):
            expect(area.locator('.pw-safe-way').nth(number).locator('[data-kind=never] dd')).to_have_text('Passwords, your bank, work, documents, torrents')
        expect(area.locator('.pw-safe-part > h3')).to_have_text(['Who sees which sites you open', 'What protects you', 'What the app cannot do',
                                                                'If you have already entered something through a stranger’s server', 'What is up to you'])
        expect(area.locator('ol li')).to_have_count(5)
        expect(area).to_contain_text('A key that somebody posts for everyone in a chat or a channel is a free server too')
        self.assertNotRegex(area.inner_text(), r'workspace\.|undefined')

    def test_the_question_waits_while_the_person_reads(self):
        from playwright.sync_api import expect
        self.needs('auto.start')
        self.looking(('own', 'skipped', 'no_nodes'), ('public', 'chosen', None))
        self.open()
        self.page.locator('#ob-connect').click()
        sheet, panel = self.page.locator('#ob-find'), self.page.locator('#ob-panel')
        expect(sheet).to_contain_text('The owner sees which sites you open')
        self.shot('consent')
        for close in ('Escape', 'back'):
            sheet.get_by_role('button', name='How safe is it?').click()
            expect(self.page.locator('#ob-panel-title')).to_have_text('How safe is it?')
            self.complete(panel.locator('#ob-safe'))
            self.shot('panel')
            if close == 'Escape':
                self.page.keyboard.press('Escape')
            else:
                self.page.go_back()
            expect(panel).to_be_hidden()
            expect(sheet).to_be_visible()
            expect(sheet.get_by_role('button', name='How safe is it?')).to_be_focused()
        self.assertNotIn('auto.start', self.stub.actions())
        sheet.get_by_role('button', name='Got it, connect').click()
        expect(sheet).to_be_hidden()
        self.assertIn('auto.start', self.stub.actions())

    def test_from_all_ways_to_an_own_server(self):
        from playwright.sync_api import expect
        self.home()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=safe]').click()
        area = self.page.locator('#ob-safe')
        self.complete(area)
        for name, theme in (('dark', 'dark'), ('light', 'light')):
            self.page.evaluate('theme => { document.documentElement.dataset.theme = theme; }', theme)
            for part in range(5):
                area.locator('.pw-safe-part').nth(part).scroll_into_view_if_needed()
                self.shot(f'panel-{name}-{part}', area.locator('.pw-safe-part').nth(part))
        self.assertEqual(area.evaluate('node => node.scrollWidth - node.clientWidth'), 0)
        area.locator('[data-ob-open=own]').click()
        expect(self.page.locator('#ob-own')).to_be_visible()
        self.page.locator('#ob-back').click()
        expect(area).to_be_visible()

    def test_a_dialog_over_the_list_and_the_help(self):
        from playwright.sync_api import expect
        self.home()
        self.page.evaluate("showTab('results')")
        self.page.locator('#shell-results > [data-safe-open]').click()
        dialog = self.page.locator('.pw-safe-dialog')
        self.complete(dialog)
        expect(dialog.locator('h2')).to_be_focused()
        self.shot('dialog')
        self.page.keyboard.press('Escape')
        expect(dialog).to_be_hidden()
        expect(self.page.locator('#shell-results > [data-safe-open]')).to_be_focused()
        self.page.set_viewport_size(dict(width=360, height=740))
        self.page.locator('#shell-results > [data-safe-open]').click()
        self.assertEqual(dialog.evaluate('node => node.scrollWidth - node.clientWidth'), 0)
        self.shot('dialog-small')
        # From here an own server is one press away, on its own page.
        dialog.locator('[data-ob-open=own]').click()
        expect(dialog).to_be_hidden()
        expect(self.page.locator('#ob-own')).to_be_visible()

    def test_one_sentence_after_the_whole_list_was_copied(self):
        from playwright.sync_api import expect
        self.open()
        self.page.evaluate('pwbSafeCopied()')
        toast = self.page.locator('#pw-toaster')
        expect(toast).to_contain_text('Strangers run free proxies: do not enter passwords through them.')
        self.page.evaluate("document.querySelector('#pw-toaster').replaceChildren(); pwbSafeCopied()")
        self.page.wait_for_timeout(300)
        expect(toast).not_to_contain_text('Strangers')

    def test_the_words_follow_the_language(self):
        from playwright.sync_api import expect
        self.home()
        self.page.locator('#lang-toggle').click()
        self.page.locator('.lang-menu-item[data-code=ru]').click()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=safe]').click()
        area = self.page.locator('#ob-safe')
        expect(self.page.locator('#ob-panel-title')).to_have_text('Насколько это безопасно?')
        expect(area.locator('.pw-safe-way h4').first).to_have_text('Бесплатный сервер')
        for part in range(5):
            area.locator('.pw-safe-part').nth(part).scroll_into_view_if_needed()
            self.shot(f'ru-{part}', area.locator('.pw-safe-part').nth(part))


if __name__ == '__main__':
    unittest.main()
