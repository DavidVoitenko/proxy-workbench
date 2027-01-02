"""Opt-in Chrome checks for the in-app What is new page."""
import json
import os
import unittest

from proxy_workbench.base import branding
from proxy_workbench.web import project_desk
from tests.support.web_support import ROOT
from tests.unblock.servers import test_unblock_ui as ui


WHATS_NEW = json.loads((ROOT / 'proxy_workbench' / 'data' / 'whats-new.json').read_text(encoding='utf-8'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WhatsNewBrowserTests(unittest.TestCase):
    open, until, home, section, last = ui.Desktop.open, ui.Desktop.until, ui.Desktop.home, ui.Desktop.section, ui.Desktop.last

    def setUp(self):
        self.outside = []
        ui.Desktop.setUp(self)
        self.page.add_init_script("try { localStorage.setItem('proxy-workbench-advanced-v1', 'no') } catch {}")
        self.stub.state.update(
            auto=dict(asked=False, running=False, steps=[], code=None),
            capabilities=dict(device=True),
            options=dict(device=False, system_proxy=True),
            game=dict(enabled=False, active=False, silent=None, holds=False),
        )

    def route(self, route):
        if not route.request.url.startswith(self.url):
            self.outside.append(route.request.url)
        return ui.Desktop.route(self, route)

    def remember(self, **state):
        (self.server.app.data / project_desk.STATE_NAME).write_text(
            json.dumps(dict(version=branding.PRODUCT_VERSION, **state)), encoding='utf-8'
        )

    def open_whats_new_from_update_line(self):
        from playwright.sync_api import expect
        self.remember(updated=True)
        self.page.goto(self.url + '#scan')
        line = self.page.locator('#gh-updated')
        expect(line).to_be_visible()
        line.get_by_role('button', name='what is new').click()
        dialog = self.page.locator('#wn-dialog')
        expect(dialog).to_be_visible()
        expect(dialog.locator('.wn-card')).to_have_count(len(WHATS_NEW['items']))
        return dialog

    def test_after_update_line_leads_to_page_and_each_show_opens_its_place(self):
        from playwright.sync_api import expect
        dialog = self.open_whats_new_from_update_line()
        expect(dialog.locator('#wn-title')).to_have_text(f"What is new in {WHATS_NEW['version']}")
        expect(dialog.locator('#wn-all')).to_have_attribute(
            'href', f"{branding.PROJECT_URL}/releases/tag/v{WHATS_NEW['version']}"
        )
        expect(dialog.locator('#wn-tell')).to_be_visible()
        self.assertEqual(self.outside, [])

        # "Tell a friend" switches cleanly to the share view of About the project.
        dialog.locator('#wn-tell').click()
        expect(dialog).to_be_hidden()
        expect(self.page.locator('#gh-about')).to_be_visible()
        expect(self.page.locator('#gh-about-title')).to_have_text('Tell a friend')
        self.page.keyboard.press('Escape')

        for item in WHATS_NEW['items']:
            with self.subTest(item=item['id']):
                self.page.locator('#sidebar-about').click()
                self.page.locator('#gh-whats-new').click()
                expect(dialog).to_be_visible()
                card = dialog.locator(f'.wn-card[data-wn-item="{item["id"]}"]')
                expect(card).to_be_visible()
                card.locator('.wn-show').click()
                expect(dialog).to_be_hidden()

                tab = item['open']['tab']
                place = item['open'].get('place', '')
                focus_id = item['open'].get('focus', '')
                self.until(f"currentTab === '{tab}'")
                if place.startswith('ob='):
                    self.until("document.querySelector('#ob-panel')?.open === true")
                    expect(self.page.locator('#ob-' + place[3:])).to_be_visible()
                elif place:
                    expect(self.page.locator('#' + place)).to_be_visible()
                if focus_id:
                    self.until(f"Boolean(document.getElementById('{focus_id}')?.checkVisibility?.())")
                    expect(self.page.locator('#' + focus_id)).to_be_visible()

                self.page.keyboard.press('Escape')
                self.until("!document.querySelector('#ob-panel')?.open")
                # Nothing is switched on by visiting the item.
                self.assertEqual(self.stub.state['options']['device'], False)
        self.assertEqual(self.outside, [])

    def test_dot_persists_until_seen_then_second_start_shows_no_dot(self):
        from playwright.sync_api import expect
        self.remember(updated=True)
        self.page.goto(self.url + '#scan')
        line = self.page.locator('#gh-updated')
        about_btn = self.page.locator('#sidebar-about')
        expect(line).to_be_visible()
        expect(about_btn).to_have_attribute('data-wn-dot', 'true')

        # Dismiss the line without opening What is new: dot remains on About.
        line.get_by_role('button', name='Close').click()
        expect(line).to_be_hidden()
        self.page.wait_for_timeout(300)
        self.page.reload()
        self.page.wait_for_timeout(500)
        expect(line).to_be_hidden()
        expect(about_btn).to_have_attribute('data-wn-dot', 'true')

        # Open What is new once through About -> dot clears.
        about_btn.click()
        expect(self.page.locator('#gh-whats-new')).to_have_attribute('data-wn-dot', 'true')
        self.page.locator('#gh-whats-new').click()
        expect(self.page.locator('#wn-dialog')).to_be_visible()
        expect(about_btn).not_to_have_attribute('data-wn-dot', 'true')

        # Second start: no line and no dot.
        self.page.reload()
        self.page.wait_for_timeout(500)
        expect(line).to_be_hidden()
        expect(about_btn).not_to_have_attribute('data-wn-dot', 'true')

    def test_update_line_keeps_what_is_new_visible_at_390px(self):
        from playwright.sync_api import expect
        self.page.set_viewport_size(dict(width=390, height=844))
        self.remember(updated=True)
        self.page.goto(self.url + '#scan')
        line = self.page.locator('#gh-updated')
        expect(line).to_be_visible()
        btn = line.locator('.wn-updated-btn')
        expect(btn).to_be_visible()
        btn.click()
        expect(self.page.locator('#wn-dialog')).to_be_visible()

    def test_new_installation_shows_nothing(self):
        from playwright.sync_api import expect
        self.page.goto(self.url + '#scan')
        self.page.wait_for_timeout(800)
        expect(self.page.locator('#gh-updated')).to_be_hidden()
        expect(self.page.locator('#wn-dialog')).to_be_hidden()
        expect(self.page.locator('#sidebar-about')).not_to_have_attribute('data-wn-dot', 'true')

    def test_needs_hides_items_that_system_cannot_do(self):
        from playwright.sync_api import expect
        custom = {
            'version': WHATS_NEW['version'],
            'items': [
                {'id': 'pause', 'icon': 'clock', 'tone': 'amber', 'open': {'tab': 'unblock', 'place': 'ob=pause'}},
                {'id': 'helper', 'icon': 'cpu', 'tone': 'green', 'open': {'tab': 'unblock', 'place': 'ob-reach-device'}, 'needs': 'device'},
                {'id': 'wifi', 'icon': 'wifi', 'tone': 'blue', 'open': {'tab': 'unblock', 'place': 'ob=wifi'}, 'needs': 'tray'},
            ],
        }
        self.page.route('**/whats-new.json', lambda route: route.fulfill(json=custom))
        self.page.route('**/api/tray-settings', lambda route: route.fulfill(json={'ok': True, 'supported': False, 'enabled': False, 'status': 'off'}))
        self.stub.state['capabilities'] = {'device': False}
        self.page.goto(self.url + '#scan')
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-whats-new').click()
        dialog = self.page.locator('#wn-dialog')
        expect(dialog.locator('.wn-card[data-wn-item="pause"]')).to_be_visible()
        self.page.wait_for_timeout(500)
        expect(dialog.locator('.wn-card[data-wn-item="helper"]')).to_have_count(0)
        expect(dialog.locator('.wn-card[data-wn-item="wifi"]')).to_have_count(0)

    def test_keyboard_navigation_and_escape(self):
        from playwright.sync_api import expect
        self.page.goto(self.url + '#scan')
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-whats-new').click()
        dialog = self.page.locator('#wn-dialog')
        expect(dialog).to_be_visible()
        expect(dialog.locator('#wn-title')).to_be_focused()

        self.page.keyboard.press('Shift+Tab')
        self.assertTrue(self.page.evaluate("document.querySelector('#wn-dialog').contains(document.activeElement)"))
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'wn-tell')
        self.page.keyboard.press('Tab')
        self.assertTrue(self.page.evaluate("document.querySelector('#wn-dialog').contains(document.activeElement)"))
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'wn-close')

        self.page.keyboard.press('Escape')
        expect(dialog).to_be_hidden()
        expect(self.page.locator('#sidebar-about')).to_be_focused()

    def test_right_to_left_and_narrow_390px_fit_in_ru_de_my(self):
        from playwright.sync_api import expect
        self.page.set_viewport_size(dict(width=390, height=844))
        for code in ('ru', 'de', 'my', 'ar'):
            with self.subTest(lang=code):
                self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{code}') }} catch {{}}")
                self.page.goto('about:blank')
                self.page.goto(self.url + '#scan')
                self.until(f"lang === '{code}' && Boolean(langDict('{code}'))")
                self.page.locator('#shell-gear').click()
                self.page.locator('#shell-row-about').click()
                self.page.locator('#gh-whats-new').click()
                dialog = self.page.locator('#wn-dialog')
                expect(dialog).to_be_visible()
                if code == 'ar':
                    expect(self.page.locator('html')).to_have_attribute('dir', 'rtl')
                else:
                    expect(self.page.locator('html')).to_have_attribute('dir', 'ltr')
                report = self.page.evaluate("""() => {
                    const dialog = document.querySelector('#wn-dialog');
                    const overflowPage = document.documentElement.scrollWidth > innerWidth + 1;
                    const overflowDialog = dialog.scrollWidth > dialog.clientWidth + 1;
                    const bad = [];
                    const range = document.createRange();
                    for (const card of dialog.querySelectorAll('.wn-card')) {
                        const box = card.getBoundingClientRect();
                        if (card.scrollWidth > card.clientWidth + 1) bad.push(['card', card.dataset.wnItem, card.scrollWidth, card.clientWidth]);
                        for (const el of card.querySelectorAll('b, p, button')) {
                            const rect = el.getBoundingClientRect();
                            if (rect.left < box.left - 1.5 || rect.right > box.right + 1.5) bad.push(['rect', card.dataset.wnItem, el.tagName, rect.left, rect.right, box.left, box.right]);
                            const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
                            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                                if (!node.data.trim()) continue;
                                range.selectNodeContents(node);
                                for (const line of range.getClientRects()) {
                                    if (line.left < box.left - 1.5 || line.right > box.right + 1.5) {
                                        bad.push(['line', card.dataset.wnItem, node.data.slice(0, 30), line.left, line.right, box.left, box.right]);
                                    }
                                }
                            }
                        }
                    }
                    return {overflowPage, overflowDialog, bad};
                }""")
                self.assertEqual(report, {'overflowPage': False, 'overflowDialog': False, 'bad': []})

    def test_show_and_tell_a_friend_do_not_steal_focus_back_to_about(self):
        from playwright.sync_api import expect
        self.page.goto(self.url + '#scan')
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-whats-new').click()
        dialog = self.page.locator('#wn-dialog')
        expect(dialog).to_be_visible()

        dialog.locator('#wn-tell').click()
        expect(dialog).to_be_hidden()
        self.page.wait_for_timeout(100)
        in_about = self.page.evaluate("Boolean(document.querySelector('#gh-about')?.contains(document.activeElement))")
        active_id = self.page.evaluate("document.activeElement?.id || ''")
        self.assertTrue(in_about, f'Focus left #gh-about (active={active_id!r})')
        self.assertNotEqual(active_id, 'sidebar-about')

        self.page.keyboard.press('Escape')
        self.page.locator('#sidebar-about').click()
        self.page.locator('#gh-whats-new').click()
        expect(dialog).to_be_visible()
        dialog.locator('.wn-card[data-wn-item="spare"] .wn-show').click()
        expect(dialog).to_be_hidden()
        self.page.wait_for_timeout(150)
        active_id = self.page.evaluate("document.activeElement?.id || ''")
        self.assertNotEqual(active_id, 'sidebar-about', 'Show stole focus back to #sidebar-about')

    def test_transient_catalog_failure_retries_on_reopen_and_no_empty_flash_while_loading(self):
        from playwright.sync_api import expect
        attempts = {'n': 0}

        def handle_catalog(route):
            attempts['n'] += 1
            if attempts['n'] == 1:
                return route.fulfill(status=500, content_type='application/json', body='{}')
            return route.fulfill(json=WHATS_NEW)

        # Use a fresh page so the intentional HTTP 500 does not trip the shared fixture's >=400 cleanup check.
        err_page = self.context.new_page()
        try:
            err_page.set_default_timeout(8000)
            err_page.route('**/whats-new.json', handle_catalog)
            err_page.goto(self.url + '#scan')
            err_page.locator('#sidebar-about').click()
            err_page.locator('#gh-whats-new').click()
            dialog = err_page.locator('#wn-dialog')
            expect(dialog).to_be_visible()
            err_page.wait_for_timeout(200)
            expect(dialog.locator('.wn-card')).to_have_count(0)
            expect(dialog.locator('#wn-empty')).to_be_visible()
            err_page.keyboard.press('Escape')
            expect(dialog).to_be_hidden()

            err_page.locator('#sidebar-about').click()
            err_page.locator('#gh-whats-new').click()
            expect(dialog).to_be_visible()
            expect(dialog.locator('.wn-card')).to_have_count(len(WHATS_NEW['items']))
            self.assertGreaterEqual(attempts['n'], 2)
        finally:
            err_page.close()

        # Fresh page with delayed catalog fetch: #wn-empty must stay hidden while loading.
        page2 = self.context.new_page()
        try:
            page2.set_default_timeout(8000)
            def delayed_catalog(route):
                page2.wait_for_timeout(250)
                return route.fulfill(json=WHATS_NEW)
            page2.route('**/whats-new.json', delayed_catalog)
            page2.goto(self.url + '#scan')
            page2.locator('#sidebar-about').click()
            page2.locator('#gh-whats-new').click()
            dlg2 = page2.locator('#wn-dialog')
            expect(dlg2).to_be_visible()
            empty_hidden = dlg2.locator('#wn-empty').evaluate("el => el.hidden")
            self.assertTrue(empty_hidden, '#wn-empty flashed visible while catalog was still loading')
            expect(dlg2.locator('.wn-card')).to_have_count(len(WHATS_NEW['items']))
        finally:
            page2.close()


if __name__ == '__main__':
    unittest.main()
