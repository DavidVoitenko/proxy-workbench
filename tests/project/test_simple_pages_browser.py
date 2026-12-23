"""Opt-in Chrome checks of the simple pages: what the second review found, one test for each finding."""
import os
import re
import unittest

from tests.proxies.checks import test_personal_browser as personal
from tests.support.web_support import folded

RESULTS = re.compile(r'/api/results(?:/query)?(?:\?.*)?$')
STATE = re.compile(r'/api/state(?:/stream)?(?:\?.*)?$')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SimplePages(unittest.TestCase):
    def setUp(self):
        self.enterContext(folded())
        personal.PersonalBrowser.setUp(self)
        self.page.evaluate("localStorage.setItem('proxy-workbench-advanced-v1', 'no')")

    def show(self, tab, width=1440, height=900):
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server.server_port}/#{tab}')
        self.page.locator(f'#shell-{tab}').wait_for()

    def proxies(self):
        """Three proxies. The search and the filters of the page find nothing among them."""
        rows = [dict(proxy=f'http://192.0.2.{n}:80', protocol='http', country=code, latency_ms=40 * n, score=90, freshness='fresh',
                     min_target_reliability=1, detail_token=str(n)) for n, code in enumerate(('DE', 'NL', 'FR'), 1)]

        def answer(route):
            text = route.request.url + (route.request.post_data or '')
            found = [] if re.search(r'10\.20|BR', text) else rows
            route.fulfill(json=dict(rows=found, total=len(found), offset=0, targets=[], profile='default', scope_digest='one', published=True,
                                    counts=dict(fresh=len(found), stale=0, failed=0, rejected=0, unknown=0, all=len(found))))
        self.page.route(RESULTS, answer)

    def gateway(self, **state):
        """The state of the application with a gateway in it."""
        answer = self.server.client.get('/api/state').json()
        answer['gateway'] = dict(dict(address='127.0.0.1:8899', listen_host='127.0.0.1', proxies=0, available=0, active=0, connections=0,
                                      lan=False, binding={}, username=None, password=None), **state)
        self.page.route(STATE, lambda route: route.fulfill(json=answer) if 'stream' not in route.request.url else route.abort())

    def test_a_search_without_a_match_keeps_the_search(self):
        from playwright.sync_api import expect
        self.proxies()
        self.show('results')
        expect(self.page.locator('.shell-proxy')).to_have_count(3)
        search = self.page.locator('#result-search')
        search.click()
        self.page.keyboard.type('10.20')
        card = self.page.locator('.shell-state-slot')
        expect(card).to_contain_text('Nothing matches')
        expect(search).to_be_focused()
        expect(self.page.locator('#shell-filter')).to_be_visible()
        card.get_by_role('button', name='Show all again').click()
        expect(self.page.locator('.shell-proxy')).to_have_count(3)
        expect(search).to_have_value('')
        expect(search).to_be_focused()

    def test_the_language_is_chosen_in_the_sheet_of_a_narrow_window(self):
        from playwright.sync_api import expect
        self.show('scan', 390, 844)
        for press in (lambda row: row.click(), lambda row: row.press('Enter')):
            self.page.locator('#shell-gear').click()
            press(self.page.locator('#shell-row-lang'))
            expect(self.page.locator('#lang-menu')).to_be_visible()
            self.page.locator('#lang-menu [data-code=de]').click()
            expect(self.page.locator('html')).to_have_attribute('lang', 'de')
            self.page.evaluate("localStorage.setItem(LANG_KEY, 'en')")
            self.show('scan', 390, 844)

    def test_a_gateway_without_a_working_proxy_does_not_call_itself_ready(self):
        from playwright.sync_api import expect
        self.gateway()
        self.show('gateway')
        hint = self.page.locator('#shell-gateway-hint')
        expect(hint).to_have_text('There are no working proxies now, so sites will not open')
        self.assertLess(hint.evaluate('item => item.offsetHeight'), 60)       # The words keep their room beside the switch.
        self.page.set_viewport_size(dict(width=390, height=844))
        self.page.wait_for_timeout(300)
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 390)
        self.page.locator('#shell-gateway-find').click()
        expect(self.page.locator('#shell-scan')).to_be_visible()
        self.page.unroute(STATE)
        self.gateway(proxies=4, available=4)
        self.show('gateway')
        expect(hint).to_have_text('Ready for apps and browsers')
        expect(self.page.locator('#shell-gateway-find')).to_be_hidden()

    def test_only_connections_of_this_moment_count(self):
        from playwright.sync_api import expect
        self.gateway(proxies=4, available=4, connections=7, active=0)
        self.show('gateway')
        users = self.page.locator('#shell-gateway-users-text')
        expect(users).to_have_text('No apps connected right now')
        self.page.unroute(STATE)
        self.gateway(proxies=4, available=4, connections=7, active=2)
        self.show('gateway')
        expect(users).to_have_text('2 active connections')

    def test_the_switch_of_all_lists_is_saved_and_groups_wait_for_it(self):
        from playwright.sync_api import expect
        self.show('sources')
        whole = self.page.locator('[data-group=public] .pw-switch')
        group = self.page.locator('[data-group=http] .pw-switch')
        expect(group).to_be_enabled()
        before = self.server.client.get('/api/settings').json()
        self.page.locator('#shell-sources-more > summary').click()
        self.page.locator('#source_timeout').fill('17')                    # An unsaved change of the form below stays unsaved.
        with self.page.expect_response(lambda reply: reply.url.endswith('/api/settings') and reply.request.method == 'POST'):
            whole.click()
        expect(self.page.locator('#shell-sources-summary')).to_have_text('Public lists paused')
        expect(group).to_be_disabled()
        self.assertEqual(self.server.client.get('/api/settings').json(), dict(before, use_sources=False))
        expect(self.page.locator('#source_timeout')).to_have_value('17')
        self.show('sources')
        expect(whole).not_to_be_checked()
        whole.click()
        expect(group).to_be_enabled()
        self.assertTrue(self.server.client.get('/api/settings').json()['use_sources'])

    def test_a_switch_keeps_the_keyboard(self):
        from playwright.sync_api import expect
        self.show('sources')
        group = self.page.locator('[data-group=socks4] .pw-switch')
        expect(group).to_be_checked()
        group.focus()
        for checked in (False, True):
            with self.page.expect_response(re.compile('/api/sources/toggle')):
                self.page.keyboard.press('Space')
            expect(group).to_be_checked(checked=checked)
            self.page.wait_for_timeout(300)
            expect(group).to_be_focused()

    def test_the_fields_of_the_filter_sheet_stand_apart(self):
        self.proxies()
        for width, height in ((1440, 900), (768, 1024), (390, 844)):
            with self.subTest(width=width):
                self.show('results', width, height)
                self.page.locator('#shell-filter').click()
                boxes = self.page.locator('#shell-filters').evaluate("""sheet => [...sheet.querySelectorAll('input, select, button')]
                    .filter(item => item.checkVisibility() && !item.closest('.shell-sheet-head, .country-input-box, #shell-tools')).map(item => {
                        const box = item.getBoundingClientRect(); return [box.left, box.top, box.right, box.bottom, item.id];
                    })""")
                self.assertGreater(len(boxes), 6)
                for at, one in enumerate(boxes):
                    for other in boxes[at + 1:]:
                        apart = one[2] <= other[0] + 1 or other[2] <= one[0] + 1 or one[3] <= other[1] + 1 or other[3] <= one[1] + 1
                        self.assertTrue(apart, (one, other))
                empty = self.page.locator('#shell-tools').evaluate('item => !item.children.length && item.parentElement.checkVisibility()')
                self.assertFalse(empty)                                  # A line that opens nothing is not shown.

    def test_a_short_message_leaves_the_menu_free(self):
        self.proxies()
        for tab in ('results', 'gateway'):
            with self.subTest(tab=tab):
                self.show(tab, 390, 844)
                self.page.evaluate("toast('Copied')")
                self.page.locator('.pw-toast').wait_for()
                self.page.wait_for_timeout(400)
                covered = self.page.evaluate("""() => [...document.querySelectorAll('aside.sidebar nav .nav')].filter(item => item.checkVisibility()).map(item => {
                    const box = item.getBoundingClientRect();
                    return item.contains(document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2));
                })""")
                self.assertGreaterEqual(len(covered), 4)
                self.assertTrue(all(covered), covered)

    def test_only_a_chosen_country_has_a_tick(self):
        self.proxies()
        self.show('results')
        self.page.locator('#result-country-toggle-btn').click()
        self.page.locator('#result-country-list-scroll [role=option]').first.wait_for()
        ticks = """items => items.map(item => [item.classList.contains('checked'), getComputedStyle(item).color])"""
        looks = self.page.locator('#result-country-list-scroll .country-checkbox').evaluate_all(ticks)
        self.assertGreater(len(looks), 5)
        self.assertEqual({tuple(look) for look in looks}, {(False, 'rgba(0, 0, 0, 0)')})


if __name__ == '__main__':
    unittest.main()
