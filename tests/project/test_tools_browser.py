"""Opt-in Chrome checks of the tools: the advanced mode and what stands behind "More settings"."""
import os
import unittest

from tests.proxies.checks import test_personal_browser as personal
from tests.support.gateway_support import write_export
from tests.support.web_support import folded

PAGES = ('scan', 'results', 'gateway', 'mobile', 'sources', 'pools', 'keys', 'help')
FOLDS = dict(scan='check-options', results='results-more', gateway='gateway-more', sources='sources-more')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Tools(unittest.TestCase):
    def setUp(self):
        self.enterContext(folded())
        personal.PersonalBrowser.setUp(self)
        write_export(self.server.app.data, ['http://192.0.2.1:80', 'socks5://192.0.2.2:1080'])
        self.server.app.gateway_bind = dict(host='127.0.0.1', port=0)
        self.assertEqual(self.server.client.post('/api/gateway/start', json={}).status_code, 200)

    def show(self, tab, width, height=900, advanced=True, lang='en'):
        self.page.evaluate("""([mode, lang]) => {
            localStorage.setItem('proxy-workbench-advanced-v1', mode); localStorage.setItem(LANG_KEY, lang);
        }""", ['yes' if advanced else 'no', lang])
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server.server_port}/#{tab}')
        self.page.locator(f'#page-{tab}.active').wait_for()
        self.page.wait_for_timeout(500)
        fold = self.page.locator(f'#shell-{FOLDS.get(tab, tab)}:not([open]) > summary')
        if fold.count() and fold.is_visible():                          # Narrow windows fold the tools in both modes.
            fold.click()
            self.page.wait_for_timeout(300)

    def look(self, width):
        """Text that is too small, parts that stick out and hidden parts that show, on the page in front."""
        return self.page.evaluate("""width => {
            const page = document.querySelector('.page.active'), all = [...page.querySelectorAll('*')].filter(item => item.checkVisibility());
            const name = item => `${item.closest('[id]').id} ${item.tagName}.${item.className?.baseVal ?? item.className}`;
            const text = item => [...item.childNodes].some(node => node.nodeType === 3 && node.textContent.trim());
            const size = item => parseFloat(getComputedStyle(item).fontSize);
            return {
                small: [...new Set(all.filter(item => text(item) && size(item) > 0 && size(item) < 13).map(name))],
                shown: all.filter(item => item.hidden).map(name),
                wide: document.documentElement.scrollWidth > width ? document.documentElement.scrollWidth : 0,
            };
        }""", width)

    def test_no_page_of_the_advanced_mode_scrolls_sideways(self):
        for width in (1440, 1024, 768, 390, 320):
            for tab in PAGES:
                with self.subTest(width=width, tab=tab):
                    self.show(tab, width, lang='ru')
                    self.assertEqual(self.look(width), dict(small=[], shown=[], wide=0))

    def test_the_folded_settings_have_the_same_hand(self):
        for width in (1440, 768, 390):
            for tab in ('scan', 'results', 'gateway', 'sources') if width > 700 else ('scan', 'gateway', 'sources'):
                with self.subTest(width=width, tab=tab):
                    self.show(tab, width, advanced=False, lang='ru')
                    self.assertEqual(self.look(width), dict(small=[], shown=[], wide=0))

    def test_fields_stand_apart_and_the_start_is_in_sight(self):
        for tab, area in (('scan', '#step-params-card, #step-identity-card, #step-targets-card'), ('results', '.results-compact-toolbar'),
                          ('gateway', '#exit-rotation'), ('sources', '#import-card, #collections'), ('pools', '#pools-card, #schedules-card'),
                          ('keys', '#keys-bootstrap-card')):
            for width in (1440, 390) if tab != 'results' else (1440, 1024):
                with self.subTest(tab=tab, width=width):
                    self.show(tab, width, lang='ru')
                    boxes = self.page.locator(area).evaluate_all("""areas => areas.flatMap(area => [...area.querySelectorAll('input, select, button')])
                        .filter(item => item.checkVisibility() && !item.closest('.country-input-box, .file-drop, .code-editor-frame')).map(item => {
                            const box = item.getBoundingClientRect(); return [box.left, box.top, box.right, box.bottom, item.id || item.className];
                        })""")
                    self.assertGreater(len(boxes), 2)
                    for at, one in enumerate(boxes):
                        for other in boxes[at + 1:]:
                            apart = one[2] <= other[0] + 1 or other[2] <= one[0] + 1 or one[3] <= other[1] + 1 or other[3] <= one[1] + 1
                            self.assertTrue(apart, (one, other))
        self.show('scan', 1440)
        start = self.page.locator('#start')
        start.scroll_into_view_if_needed()
        self.assertTrue(start.evaluate("""item => { const box = item.getBoundingClientRect(), card = item.closest('.card').getBoundingClientRect();
            return box.bottom <= card.bottom && item.contains(document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2)); }"""))

    def test_tools_stand_in_named_groups(self):
        for tab, names in (('gateway', ['Connect an app', 'Change of address and ports', 'What goes through the gateway', 'For administrators and developers']),
                           ('sources', ['Lists of addresses', 'Your proxies and providers', 'Catalogue of public lists', 'Databases and further tools']),
                           ('results', ['Reports and comparisons']), ('help', ['The application', 'Your data', 'How it works'])):
            with self.subTest(tab=tab):
                self.show(tab, 1440)
                groups = self.page.locator(f'#page-{tab} .tool-group')
                self.assertEqual(groups.locator('> .tool-group-title').all_inner_texts(), names)
                loose = self.page.locator(f'#page-{tab}').evaluate("""page => [...page.querySelectorAll('.card, details.advanced-accordion')]
                    .filter(item => item.checkVisibility() && !item.closest('.tool-group, .results-compact-toolbar')).map(item => item.id || item.className)""")
                self.assertEqual(loose, [])                              # A tool that a script adds later also finds its group.

    def test_a_set_of_the_catalogue_has_a_name_in_the_language_of_the_page(self):
        for lang, name in (('en', 'All supported lists'), ('ru', 'Все поддерживаемые')):
            with self.subTest(lang=lang):
                self.show('sources', 1440, lang=lang)
                self.page.locator('#catalog-sets strong').first.wait_for()
                self.assertIn(name, self.page.locator('#catalog-sets strong').all_inner_texts())

    def test_the_catalogue_shows_apart_what_the_application_never_reads(self):
        from playwright.sync_api import expect
        self.show('sources', 1440)
        rows = self.server.client.get('/api/source-catalog?limit=500').json()['sources']
        names = {row['name'] for row in rows if not row['collectable']}
        self.assertTrue(names)
        self.page.locator('#catalog-state').select_option(label='Other services the app does not read')
        expect(self.page.locator('#catalog-list .catalog-link')).to_have_count(len(names))
        # The first page of the whole catalogue may hold as many rows; only the chosen state gives each one a reason.
        expect(self.page.locator('#catalog-list .catalog-cell-state .text-muted-warn')).to_have_count(len(names))
        self.assertEqual(set(self.page.locator('#catalog-list .catalog-link').all_inner_texts()), names)
        reasons = self.page.locator('#catalog-list .catalog-cell-state .text-muted-warn').all_inner_texts()
        self.assertEqual(len(reasons), len(names))
        self.assertFalse([text for text in reasons if not text.isascii()])       # The words of the page, not of the service.

    def test_a_refused_clash_file_says_why_in_the_language_of_the_page(self):
        from playwright.sync_api import expect
        self.show('results', 1440, lang='ru')
        self.page.evaluate("""() => {
            delete window.showSaveFilePicker;                            // The answer is put in here: the fixture allows no refusal on the wire.
            const real = window.fetch;
            window.fetch = (url, ...rest) => String(url?.url ?? url).includes('clash.yaml')
                ? Promise.resolve(new Response(JSON.stringify({code: 'clash_unsupported', error: 'x'}), {status: 409})) : real(url, ...rest);
            return downloadFile('clash.yaml', null);
        }""")
        expect(self.page.locator('.pw-toast')).to_contain_text('Clash понимает только HTTP и SOCKS5')


if __name__ == '__main__':
    unittest.main()
