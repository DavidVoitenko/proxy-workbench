"""The page with all tools: every tile has its words and its picture, and leads to a control that is really there."""
import json
import os
import re
import unittest
from unittest import mock

from tests import test_unblock_ui as internet
from tests.web_support import ROOT, folded, node_ok

SOURCE = (ROOT / 'frontend' / 'app' / 'all-tools.js').read_text(encoding='utf-8')
STATE = re.compile(r'/api/state(?:/stream)?(?:\?.*)?$')
# A panel that is not in this build takes the tile over with data-tool-for. Until then there is no tile.
WITHOUT_A_PLACE = {'leaks'}
LANDED = """() => {
    const node = document.activeElement, box = node.getBoundingClientRect(), bar = document.getElementById('tool-return');
    const over = document.elementFromPoint(box.left + box.width / 2, Math.min(box.top + Math.min(box.height / 2, 40), innerHeight - 100));
    return {tab: currentTab, body: node === document.body, seen: node.checkVisibility() && box.top >= 0 && box.top < innerHeight - 90,
        free: Boolean(over && (node.contains(over) || over.contains(node))), bar: bar.checkVisibility(), hint: document.getElementById('tool-return-hint').textContent,
        id: node.id, sideways: document.documentElement.scrollWidth > innerWidth};
}"""


def tiles():
    index = SOURCE[SOURCE.index('const TOOL_TILES = {'):SOURCE.index('// What only the service knows')]
    return json.loads(node_ok(index + '\nprocess.stdout.write(JSON.stringify(TOOL_TILES));'))


class Words(unittest.TestCase):
    def test_every_tile_has_words_in_both_languages_and_a_picture(self):
        icons = set(re.findall(r"^  (\w+): '<", (ROOT / 'frontend' / 'app' / 'kit-micro.js').read_text(encoding='utf-8'), re.M))
        style = (ROOT / 'frontend' / 'style' / 'all-tools.css').read_text(encoding='utf-8')
        names = [name for group in tiles().values() for name in group]
        self.assertEqual(len(names), len(set(names)))
        for code in ('en', 'ru'):
            text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
            keys = set(re.findall(r"^    'alltools\.([\w.]+)':", text, re.M))
            for group, entries in tiles().items():
                self.assertIn('g.' + group, keys)
                for name, (icon, tone, *_) in entries.items():
                    with self.subTest(language=code, tile=name):
                        self.assertLessEqual({f'{name}.title', f'{name}.line', f'{name}.words'}, keys)
                        self.assertIn(icon, icons)
                        self.assertTrue(tone == 'green' or f'data-tone="{tone}"' in style, tone)

    def test_each_name_is_short(self):
        for code in ('en', 'ru'):
            text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
            for name, title in re.findall(r"^    'alltools\.(\w+)\.title': \"(.*)\",$", text, re.M):
                self.assertLessEqual(len(title), 30, (code, name))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Tools(unittest.TestCase):
    route, until = internet.Desktop.route, internet.Desktop.until

    def setUp(self):
        self.enterContext(folded())
        self.enterContext(mock.patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'))
        internet.Desktop.setUp(self)
        self.stub.state.update(auto=dict(asked=False, running=False, steps=[], code=None), capabilities=dict(device=True),
                               options=dict(device=False, system_proxy=True))
        self.context.add_init_script("""if (location.protocol === 'http:' && !localStorage.getItem('proxy-workbench-advanced-v1')) {
            localStorage.setItem('proxy-workbench-advanced-v1', 'no'); localStorage.setItem('proxy-workbench-start-tab-v1', 'unblock'); }""")

    def tools(self, width=1440, height=900):
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.goto('about:blank')
        self.page.goto(self.url + '#tools')
        self.until("document.querySelector('[data-tool=games]') && document.querySelector('[data-tool=autostart]')")

    def tile(self, name):
        return self.page.locator(f'#tools-groups [data-tool="{name}"]')

    def every_tile(self, width, height):
        self.tools(width, height)
        shown = self.page.locator('#tools-groups [data-tool]').evaluate_all('nodes => nodes.map(node => node.dataset.tool)')
        self.assertEqual({name for group in tiles().values() for name in group} - set(shown) - {'autostart', 'api'}, WITHOUT_A_PLACE)
        for name in shown:
            with self.subTest(tile=name, width=width):
                self.tile(name).click()
                self.until("currentTab !== 'tools' && document.activeElement !== document.body")
                self.page.wait_for_timeout(700)
                there = self.page.evaluate(LANDED)
                self.assertEqual({key: there[key] for key in ('body', 'seen', 'free', 'bar', 'sideways')},
                                 dict(body=False, seen=True, free=True, bar=True, sideways=False), there)
                self.assertTrue(there['hint'])
                self.page.locator('#tool-return-back').click()
                self.until(f"currentTab === 'tools' && document.activeElement.dataset.tool === '{name}'")
                self.assertEqual(self.page.locator('html').get_attribute('data-shell-mode'), 'simple')
                self.assertEqual(self.page.locator('.page .shell-fold[open], dialog[open]').count(), 0)

    def test_every_tile_leads_to_its_place_and_back_in_a_wide_window(self):
        self.every_tile(1440, 900)

    def test_every_tile_leads_to_its_place_and_back_in_a_narrow_window(self):
        self.every_tile(390, 844)

    def test_the_page_and_the_finder_know_the_same_tools(self):
        from playwright.sync_api import expect
        self.tools()
        self.page.locator('#tools-query').fill('playstation')
        expect(self.page.locator('#tools-groups [data-tool]')).to_have_count(1)
        expect(self.tile('devices')).to_be_visible()
        # A whole sentence finds what shares words with it.
        self.page.locator('#tools-query').fill('I would like to watch my television')
        expect(self.tile('devices')).to_be_visible()
        self.page.locator('#tools-query').fill('qqqq')
        expect(self.page.locator('#tools-none')).to_contain_text('Nothing found')
        self.page.locator('#tools-query').press('Escape')
        expect(self.tile('one')).to_be_visible()
        self.page.keyboard.press('Control+k')
        self.page.locator('#tool-finder-query').fill('playstation')
        expect(self.page.locator('#tool-finder-results button')).to_have_count(1)
        self.page.locator('#tool-finder-query').press('Enter')
        expect(self.page.locator('#tool-return')).to_contain_text('Other devices at home')

    def test_the_browser_goes_back_too_and_the_advanced_view_was_only_borrowed(self):
        from playwright.sync_api import expect
        self.tools()
        self.tile('backup').click()
        expect(self.page.locator('html')).to_have_attribute('data-shell-mode', 'advanced')
        expect(self.page.locator('#backup-create')).to_be_focused()
        self.page.go_back()
        expect(self.page.locator('html')).to_have_attribute('data-shell-mode', 'simple')
        expect(self.tile('backup')).to_be_focused()
        self.tile('backup').click()
        self.page.locator('.nav[data-tab=scan]').click()
        expect(self.page.locator('html')).to_have_attribute('data-shell-mode', 'simple')
        expect(self.page.locator('#tool-return')).to_be_hidden()
        self.assertEqual(self.page.evaluate("localStorage.getItem('proxy-workbench-advanced-v1')"), 'no')

    def test_a_tool_that_needs_the_gateway_goes_on_when_it_is_on(self):
        from playwright.sync_api import expect
        answer = self.server.client.get('/api/state').json()
        self.page.route(STATE, lambda route: route.fulfill(json=answer) if 'stream' not in route.request.url else route.abort())
        answer['gateway'] = None
        self.tools()
        self.tile('devices').click()
        expect(self.page.locator('#shell-gateway-switch-row .pw-switch')).to_be_focused()
        expect(self.page.locator('#tool-return-hint')).to_contain_text('First turn on the gateway')
        answer['gateway'] = dict(address='127.0.0.1:8899', listen_host='127.0.0.1', proxies=1, available=1, active=0, connections=0,
                                 lan=False, binding={}, username=None, password=None)
        expect(self.page.locator('#gateway-lan-toggle')).to_be_focused()
        expect(self.page.locator('#tool-return-hint')).to_contain_text('Press')

    def test_a_panel_can_take_a_tile_over(self):
        from playwright.sync_api import expect
        self.tools()
        self.page.evaluate("""() => { const own = document.createElement('button'); own.id = 'own-leaks'; own.textContent = 'Look'; own.dataset.toolFor = 'leaks';
            document.querySelector('#shell-sources').append(own); drawTools(); }""")
        self.tile('leaks').click()
        expect(self.page.locator('#own-leaks')).to_be_focused()

    def test_two_more_things_to_try_on_each_simple_page(self):
        from playwright.sync_api import expect
        self.tools()
        for tab in ('unblock', 'scan', 'results', 'gateway', 'sources'):
            with self.subTest(tab=tab):
                self.page.evaluate('name => showTab(name)', tab)
                expect(self.page.locator(f'#page-{tab} .try-more-tile:visible')).to_have_count(2)


if __name__ == '__main__':
    unittest.main()
