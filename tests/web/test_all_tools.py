"""The page with all tools: every tile has its words and its picture, and leads to a control that is really there."""
import json
import os
import re
import unittest
from unittest import mock

from tests.unblock.servers import test_unblock_ui as internet
from tests.support.web_support import ROOT, folded, node_ok

SOURCE = (ROOT / 'frontend' / 'app' / 'all-tools.js').read_text(encoding='utf-8')
STATE = re.compile(r'/api/state(?:/stream)?(?:\?.*)?$')
# These depend on the system, on the running service or on a panel that is not in every build.
# One name for one thing: the tile and the switch or the panel it opens.
SAME = dict(whole='home.deviceTitle', check='check.title', kill='routes.kill', blocklist='ads.title', move='move.title', undo='undo.title', ownvpn='buy.title', devices='devices.tv')
MAY_BE_MISSING = {'autostart', 'api', 'torrents', 'move', 'undo', 'tray', 'spare'}
LANDED = """() => {
    const node = document.activeElement, box = node.getBoundingClientRect(), bar = document.getElementById('tool-return');
    const over = document.elementFromPoint(box.left + box.width / 2, Math.min(box.top + Math.min(box.height / 2, 40), innerHeight - 100));
    const shown = bar.getBoundingClientRect();
    return {tab: currentTab, body: node === document.body, seen: node.checkVisibility() && box.top >= 0 && box.top < innerHeight - 90,
        free: Boolean(over && (node.contains(over) || over.contains(node))), bar: bar.checkVisibility() && shown.top >= 0 && shown.bottom < innerHeight, hint: document.getElementById('tool-return-hint').textContent,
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
                if name not in SAME:
                    self.assertLessEqual(len(title), 30, (code, name))

    def test_a_tile_has_the_name_that_the_thing_has_on_its_own_page(self):
        for code in ('en', 'ru'):
            text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
            words = dict(re.findall(r"^    '([\w.-]+)': [\"'](.*)[\"'],$", text, re.M))
            for name, key in SAME.items():
                with self.subTest(language=code, tile=name):
                    self.assertEqual(words[f'alltools.{name}.title'], words['workspace.unblock.' + key])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Tools(unittest.TestCase):
    route, until = internet.Desktop.route, internet.Desktop.until

    def setUp(self):
        self.enterContext(folded())
        self.enterContext(mock.patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'))
        internet.Desktop.setUp(self)
        self.stub.state.update(auto=dict(asked=False, running=False, steps=[], code=None), capabilities=dict(device=True),
                               options=dict(device=False, system_proxy=True), game=dict(enabled=False, active=False, silent=None, holds=False))
        self.context.add_init_script("""if (location.protocol === 'http:' && !localStorage.getItem('proxy-workbench-advanced-v1')) {
            localStorage.setItem('proxy-workbench-advanced-v1', 'no'); localStorage.setItem('proxy-workbench-start-tab-v1', 'unblock'); }""")

    def tools(self, width=1440, height=900):
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.goto('about:blank')
        self.page.goto(self.url + '#tools', timeout=30000)
        self.until("document.querySelector('[data-tool=games]')")

    def tile(self, name):
        return self.page.locator(f'#tools-groups [data-tool="{name}"]')

    def every_tile(self, width, height):
        self.tools(width, height)
        shown = self.page.locator('#tools-groups [data-tool]').evaluate_all('nodes => nodes.map(node => node.dataset.tool)')
        self.assertLessEqual({name for group in tiles().values() for name in group} - set(shown), MAY_BE_MISSING)
        for name in shown:
            if name == 'handoff':       # The link to GitHub opens over the page, and the way without internet stands behind it.
                self.tile(name).click()
                self.until("document.querySelector('#gh-about').open && !document.querySelector('[data-gh-view=share]').hidden")
                self.page.keyboard.press('Escape')
                continue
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

    def test_the_tile_against_ads_leads_to_the_switch_where_there_is_one(self):
        self.stub.state['saved'] = dict(rules=dict(programs=[], waits=None, names=0))
        for width, height in ((1440, 900), (390, 844)):
            with self.subTest(width=width):
                self.tools(width, height)
                self.until("toolFacts.ads")
                self.tile('blocklist').click()
                self.until("document.activeElement.id === 'ob-ads'")
                self.page.wait_for_timeout(500)
                there = self.page.evaluate(LANDED)
                self.assertEqual((there['tab'], there['seen'], there['free'], there['bar']), ('unblock', True, True, True), there)
                self.page.locator('#tool-return-back').click()
                self.until("currentTab === 'tools' && document.activeElement.dataset.tool === 'blocklist'")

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
        expect(self.page.locator('#tool-return')).to_contain_text('TV and console')

    def test_everyday_words_find_the_tool(self):
        self.tools()
        found = "[...document.querySelectorAll('#tools-groups section:first-child [data-tool]')].map(node => node.dataset.tool)"
        for word, name in {'youtube': 'site', 'turn off': 'computer', 'hide my address': 'computer', 'kill switch': 'kill', 'smart tv': 'devices',
                           'minecraft': 'games', 'games': 'games', 'mirror': 'spare', 'spare place': 'spare', 'pause': 'pause', 'all programs': 'whole',
                           'tor': 'tor', 'in Japan': 'country', 'usa': 'country', 'proxy Germany': 'bycountry', 'port': 'ports'}.items():
            with self.subTest(word=word):
                self.page.locator('#tools-query').fill(word)
                self.assertEqual((self.page.evaluate(found) or [''])[0], name)
        # "Port" is no beginning of Portugal, "canal" is not Canada.
        self.assertEqual(self.page.evaluate("['port', 'canal', 'canada', 'south'].map(namesCountry)"), [False, False, True, True])

    def test_russian_words_find_them_too(self):
        self.page.add_init_script("if (location.protocol === 'http:') localStorage.setItem('proxy-workbench-lang', 'ru')")
        self.tools()
        for word, name in {'майнкрафт': 'games', 'для игр': 'games', 'зеркало': 'spare', 'запасное место': 'spare', 'пауза': 'pause'}.items():
            with self.subTest(word=word):
                self.page.locator('#tools-query').fill(word)
                self.assertEqual(self.page.evaluate("document.querySelector('#tools-groups [data-tool]')?.dataset.tool"), name)

    def test_games_open_the_page_of_games(self):
        from playwright.sync_api import expect
        self.tools()
        self.tile('games').click()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Games')
        expect(self.page.locator('#ob-game-mode')).to_be_visible()

    def test_no_place_has_two_names(self):
        self.tools()
        self.assertEqual(self.page.evaluate("""() => { const all = findToolDestinations(), tiles = all.filter(entry => entry.name);
            return all.filter(entry => !entry.name && entry.target && tiles.some(tile => tile.target === entry.target)).map(entry => entry.title); }"""), [])
        # Its own name finds the tile all the same.
        self.page.locator('#tools-query').fill('Exit through your home while travelling')
        self.assertEqual(self.page.evaluate("[...document.querySelectorAll('#tools-groups [data-tool]')].map(node => node.dataset.tool)"), ['homeexit'])

    def test_the_bar_says_what_is_true_now(self):
        from playwright.sync_api import expect
        hint = self.page.locator('#tool-return-hint')
        self.tools()
        self.tile('changeip').click()
        expect(hint).to_contain_text('Press')
        # The button went away with its panel, and the words about it too.
        self.page.locator('#ob-close').click()
        expect(hint).to_be_empty()
        self.page.locator('#tool-return-back').click()
        self.tile('program').click()
        expect(hint).to_have_text('Choose “Only programs that I set up myself” and press “Save”')
        self.page.locator('#tool-return-back').click()
        self.stub.state['nodes'] = [internet.node(1)]
        self.stub.connected()
        self.tile('computer').click()
        expect(hint).to_have_text('This computer is already connected.')

    def test_who_went_elsewhere_is_not_called_back(self):
        self.page.add_init_script("""{ const ask = window.fetch; window.fetch = (...all) => String(all[0]?.url || all[0]).includes('/api/schedules')
            ? new Promise(done => { window.answer = () => done(ask(...all)); }) : ask(...all); }""")
        self.tools()
        self.tile('schedule').click()
        self.until('Boolean(window.answer)')
        self.page.locator('.nav[data-tab=scan]').click()
        self.page.evaluate('window.answer()')
        self.page.wait_for_timeout(800)
        self.assertEqual(self.page.evaluate('currentTab'), 'scan')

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
        self.tile('browser').click()
        expect(self.page.locator('#shell-gateway-switch-row .pw-switch')).to_be_focused()
        expect(self.page.locator('#tool-return-hint')).to_contain_text('First turn on the gateway')
        answer['gateway'] = dict(address='127.0.0.1:8899', listen_host='127.0.0.1', proxies=1, available=1, active=0, connections=0,
                                 lan=False, binding={}, username=None, password=None)
        # The tab with the browsers is open already.
        expect(self.page.locator('[data-gw-tab=browser]')).to_be_focused()
        expect(self.page.locator('#tool-return-hint')).to_have_text('What to enter in its proxy settings')

    def test_a_panel_can_take_a_tile_over(self):
        from playwright.sync_api import expect
        self.tools()
        self.page.evaluate("""() => { const own = document.createElement('button'); own.id = 'own-leaks'; own.textContent = 'Look'; own.dataset.toolFor = 'check';
            document.querySelector('#shell-sources').append(own); drawTools(); }""")
        self.tile('check').click()
        expect(self.page.locator('#own-leaks')).to_be_focused()
        # It does not need the gateway either, which the old place asked for first.
        self.page.locator('#tool-return-back').click()
        self.page.evaluate("document.getElementById('own-leaks').dataset.toolFor = 'browser'")
        self.tile('browser').click()
        expect(self.page.locator('#own-leaks')).to_be_focused()
        expect(self.page.locator('#tool-return-hint')).to_have_text('Press “Look”')

    def test_search_finds_core_48_destinations_and_help_health_is_compact(self):
        from playwright.sync_api import expect
        self.tools(1280, 900)
        for query, expected_title in (
            ('contacted', 'What the program contacted'),
            ('usual', 'What you have changed'),
            ('trial call', 'Trial call'),
            ('what is new', 'What is new'),
            ('language', 'Language'),
            ('theme', 'Theme'),
        ):
            with self.subTest(query=query):
                self.page.locator('#tools-query').fill(query)
                expect(self.page.locator('#tools-groups')).to_contain_text(expected_title)
        self.page.evaluate("showTab('help')")
        self.until("document.querySelector('#help-health')?.checkVisibility?.()")
        height = self.page.evaluate("document.querySelector('#help-health').getBoundingClientRect().height")
        self.assertLess(height, 180, f'#help-health too tall ({height}px)')

    def test_two_more_things_to_try_on_each_simple_page(self):
        from playwright.sync_api import expect
        self.tools()
        self.page.evaluate("showTab('unblock')")
        self.assertEqual(self.page.locator('#page-unblock .try-more').count(), 0)        # The start page stays one button.
        for tab in ('scan', 'results', 'gateway', 'sources'):
            with self.subTest(tab=tab):
                self.page.evaluate('name => showTab(name)', tab)
                expect(self.page.locator(f'#page-{tab} .try-more-tile:visible')).to_have_count(2)


if __name__ == '__main__':
    unittest.main()
