"""Check simple mode and tool finder transitions against a disposable local workspace."""

import os
import unittest
from unittest import mock

from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.proxies.checks import test_personal_browser as browser
from tests.support.web_support import folded, unfold


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class AdvancedToolsBrowser(unittest.TestCase):
    def setUp(self):
        # As in the desktop application: without its host the menu has no Open internet.
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.enterContext(folded())
        browser.PersonalBrowser.setUp(self)

    button = staticmethod(browser.PersonalBrowser.button)

    def test_find_hidden_diagnostics_confirm_or_cancel_and_remember_mode(self):
        from playwright.sync_api import expect

        page = self.page
        # The finder asks once what this system can do. There is no service behind this page.
        for name in ('unblock', 'desktop', 'tray-settings'):
            page.route('**/api/' + name, lambda route: route.fulfill(json=dict(ok=False, code='disabled')))
        mode = page.locator('#workspace-mode')
        visible_tabs = page.locator('.nav[data-tab]:visible')
        expect(mode).to_be_visible()
        expect(mode).to_have_attribute('aria-pressed', 'false')
        expect(visible_tabs).to_have_count(6)
        expect(self.button(page.locator('#personal-proxies'), 'My proxies')).to_be_hidden()
        unfold(page, 'sources')
        expect(self.button(page.locator('#personal-proxies'), 'My proxies')).to_be_visible()
        expect(self.button(page.locator('#provider-comparison'), 'Review a purchase')).to_be_visible()
        expect(page.locator('#collection-comparison')).to_be_hidden()
        finder = page.locator('#tool-finder-query')

        def find(title):
            page.keyboard.press('Control+k')
            finder.fill(title)
            expect(page.locator('#tool-finder-results button').first).to_contain_text(title)
            finder.press('Enter')

        find('Compare my providers')
        expect(page.locator('#provider-comparison')).to_be_focused()
        page.locator('.nav[data-tab=results]').click()
        unfold(page, 'results')
        hidden = ('open-target-health', 'report-comparison', 'redirect-review-panel', 'activity-open')
        for control in hidden:
            expect(page.locator('#' + control)).to_be_hidden()
        for control in ('result-search', 'personal-filters', 'history-undo-last', 'region-report-panel'):
            expect(page.locator('#' + control)).to_be_visible()

        prompts = []

        def confirm(dialog):
            prompts.append(dialog.message)
            if len(prompts) == 1:
                dialog.dismiss()
            else:
                dialog.accept()

        page.on('dialog', confirm)
        find('Regional redirect review (HAR)')
        expect(finder).to_be_visible()
        expect(mode).to_have_attribute('aria-pressed', 'false')
        finder.press('Enter')
        expect(page.locator('#redirect-review-panel[open] > summary')).to_be_focused()
        self.assertEqual(prompts, ['Enable advanced mode?'] * 2)
        for control in hidden:
            expect(page.locator('#' + control)).to_be_visible()
        page.reload()
        expect(mode).to_have_attribute('aria-pressed', 'true')
        expect(page.locator('#activity-open')).to_be_visible()
        mode.click()
        page.reload()
        expect(mode).to_be_visible()
        expect(mode).to_have_attribute('aria-pressed', 'false')
        expect(visible_tabs).to_have_count(6)
        expect(page.locator('#activity-open')).to_be_hidden()

        find('Journal of the background layer')
        expect(page.locator('#desk-journal-box[open] > summary')).to_be_focused()
        self.assertEqual(prompts, ['Enable advanced mode?'] * 3)
        for title, selector in [('Local database backups', '#backup-list-heading'),
                                ('Back up personal marks', '#marks-transfer h3'),
                                ('Diagnostic package for a bug report', '[data-i18n="diag.bundleTitle"]'),
                                ('Report a problem', '#issue-report')]:
            find(title)
            expect(page.locator(selector)).to_be_focused()
        mode.click()
        expect(page.locator('#page-help')).to_be_hidden()
        expect(page.locator('#page-scan')).to_be_visible()
