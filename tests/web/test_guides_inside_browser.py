"""Opt-in Chrome checks for built-in offline guides (/guide/)."""
import json
import os
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GuidesInsideBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fixture = web_support.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)
        self.url = f'http://127.0.0.1:{self.fixture.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = os.environ.get('PROXY_WORKBENCH_TEST_CHROME_PATH')
        args = [
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
        ]
        if chrome:
            args.extend(['--single-process', '--disable-gpu'])
        self.browser = playwright.chromium.launch(
            channel=None if chrome else 'chrome', executable_path=chrome, headless=True, args=args,
        )
        self.addCleanup(self.browser.close)
        self.context = self.browser.new_context(locale='ru-RU', viewport=dict(width=1280, height=900), service_workers='block')
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(15000)
        self.failures = []
        self.page.on('pageerror', lambda error: self.failures.append(str(error)))
        self.addCleanup(self.assertEqual, self.failures, [])

    def test_help_door_offline_search_navigation_and_print(self):
        from playwright.sync_api import expect
        self.page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'ru')")
        self.page.goto(self.url + '#help')
        door = self.page.locator('#help-guides-link')
        expect(door).to_be_visible()
        expect(door).to_have_attribute('href', '/guide/?lang=ru')
        expect(self.page.locator('#help-guides-inside h2')).to_have_text('Инструкции без интернета')

        # Help tree links to a packed guide inside the app.
        tree = self.page.locator('#help-tree')
        tree.locator('[data-help="computer"] > summary').click()
        tree.locator('[data-help="not-yet"] > summary').click()
        cafe = tree.locator('[data-help="not-yet-cafe"]')
        cafe.locator(':scope > summary').click()
        expect(cafe.locator('a')).to_have_attribute('href', '/guide/hotel-wifi?lang=ru')

        # Load /guide/?lang=ru, then cut the network completely.
        self.page.goto(self.url + 'guide/?lang=ru')
        expect(self.page.locator('#guide-search')).to_be_visible()
        expect(self.page.locator('#guide-list .g-card')).not_to_have_count(0)
        self.context.set_offline(True)

        # Search "отель" offline and open hotel-wifi.
        self.page.locator('#guide-search').fill('отель')
        hit = self.page.locator('#guide-list .g-card-link', has_text='Wi-Fi').first
        expect(hit).to_be_visible()
        hit.click()
        expect(self.page.locator('.g-article h1')).to_be_visible()
        self.assertIn('/guide/hotel-wifi', self.page.url)

        # External links have target=_blank, rel=noopener noreferrer, and arrow mark.
        ext = self.page.locator('.g-article a.g-ext').first
        expect(ext).to_have_attribute('target', '_blank')
        expect(ext).to_have_attribute('rel', 'noopener noreferrer')
        expect(ext.locator('.g-ext-mark')).to_have_text('↗')

        # Internal link stays inside /guide/ offline.
        internal = self.page.locator('.g-article a:not(.g-ext)[href^="/guide/"]').first
        if internal.count():
            internal.click()
            expect(self.page.locator('.g-article h1')).to_be_visible()
            self.assertIn('/guide/', self.page.url)

        # Print media hides top bar and print button calls window.print().
        self.page.emulate_media(media='print')
        expect(self.page.locator('#guide-top')).to_be_hidden()
        self.page.emulate_media(media='screen')
        self.page.evaluate('() => { window.__printed = 0; window.print = () => { window.__printed++; }; }')
        self.page.locator('#guide-print').click()
        self.assertEqual(self.page.evaluate('window.__printed'), 1)

    def test_rtl_and_english_fallback(self):
        from playwright.sync_api import expect
        for code in ('ar', 'fa', 'ur'):
            self.page.goto(f'{self.url}guide/?lang={code}')
            expect(self.page.locator('#guide-search')).to_be_visible()
            self.assertEqual(self.page.evaluate('[document.documentElement.lang, document.documentElement.dir]'), [code, 'rtl'])

        # program/everyday-help is absent in German, so it falls back to English with one sentence.
        self.page.goto(f'{self.url}guide/program/everyday-help?lang=de')
        expect(self.page.locator('.g-fallback')).to_be_visible()
        expect(self.page.locator('.g-fallback')).to_contain_text('Englisch')
        self.assertEqual(self.page.locator('.g-content').get_attribute('lang'), 'en')
        expect(self.page.locator('.g-article h1')).to_be_visible()

    def test_hostile_payload_renders_text_only(self):
        from playwright.sync_api import expect
        hostile = {
            'evil': {
                'title': '<script>window.__xss=1</script>Title',
                'blocks': [
                    {'t': 'h', 'l': 1, 'id': 'evil', 'in': [{'t': 'text', 'v': '<script>window.__xss=2</script>'}]},
                    {'t': 'p', 'in': [
                        {'t': 'text', 'v': '<img src=x onerror="window.__xss=3">'},
                        {'t': 'link', 'href': 'javascript:window.__xss=4', 'ext': True, 'in': [{'t': 'text', 'v': 'badjs'}]},
                        {'t': 'link', 'href': 'https://example.com/"onclick="window.__xss=5', 'ext': True, 'in': [{'t': 'text', 'v': 'badquote'}]},
                        {'t': 'link', 'href': '/guide/../api/state', 'ext': False, 'in': [{'t': 'text', 'v': 'badtraversal'}]},
                        {'t': 'link', 'href': 'sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fp.json#W', 'ext': True, 'in': [{'t': 'text', 'v': 'singbox'}]},
                    ]},
                ],
            }
        }
        self.page.route('**/guide-data/en', lambda route: route.fulfill(
            status=200, content_type='application/json', body=json.dumps(hostile),
        ))
        self.page.goto(f'{self.url}guide/evil?lang=en')
        expect(self.page.locator('.g-article')).to_be_visible()
        self.assertIsNone(self.page.evaluate('window.__xss ?? null'))
        self.assertEqual(self.page.locator('.g-article script').count(), 0)
        self.assertEqual(self.page.locator('.g-article img').count(), 0)
        self.assertEqual(self.page.locator('.g-article a').count(), 1)
        expect(self.page.locator('.g-article a')).to_have_attribute('href', 'sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fp.json#W')
        expect(self.page.locator('.g-article')).to_contain_text('<script>window.__xss=2</script>')
        expect(self.page.locator('.g-article')).to_contain_text('badjs')
        expect(self.page.locator('.g-article')).to_contain_text('badquote')
        expect(self.page.locator('.g-article')).to_contain_text('badtraversal')

    def test_ordered_list_start_arabic_search_hash_switch_and_dark_print(self):
        from playwright.sync_api import expect
        self.page.add_init_script('delete AbortSignal.timeout;')
        self.page.goto(f'{self.url}guide/hotel-wifi?lang=ru')
        expect(self.page.locator('.g-article ol').first).to_be_visible()
        starts = self.page.evaluate("Array.from(document.querySelectorAll('.g-article ol')).map(el => el.start)")
        self.assertEqual(starts, [1, 3, 4], starts)

        # Arabic search without hamza finds إنترنت.
        self.page.goto(f'{self.url}guide/?lang=ar')
        expect(self.page.locator('#guide-search')).to_be_visible()
        self.page.locator('#guide-search').fill('انترنت')
        expect(self.page.locator('#guide-list .g-card')).not_to_have_count(0)

        # Language switch must not double-encode Cyrillic hash.
        self.page.goto(f'{self.url}guide/without-internet?lang=ru#%D1%87%D0%B8%D1%82%D0%B0%D1%82%D1%8C-%D0%B8%D0%BD%D1%81%D1%82%D1%80%D1%83%D0%BA%D1%86%D0%B8%D0%B8-%D0%B1%D0%B5%D0%B7-%D0%B8%D0%BD%D1%82%D0%B5%D1%80%D0%BD%D0%B5%D1%82%D0%B0')
        expect(self.page.locator('#guide-lang')).to_be_visible()
        self.page.locator('#guide-lang').select_option('en')
        self.page.wait_for_function("location.search.includes('lang=en')")
        self.assertNotIn('%25', self.page.evaluate('location.hash'))

        # Print in OS dark mode with no stored theme renders black ink on white paper,
        # and beforeprint/afterprint expand and restore collapsed <details>.
        dark_ctx = self.browser.new_context(color_scheme='dark', viewport={'width': 1280, 'height': 900}, service_workers='block')
        self.addCleanup(dark_ctx.close)
        dark_page = dark_ctx.new_page()
        dark_page.on('pageerror', lambda error: self.failures.append(str(error)))
        dark_page.goto(f'{self.url}guide/it-does-not-work?lang=ru')
        expect(dark_page.locator('.g-details').first).to_be_visible()
        dark_page.emulate_media(media='print', color_scheme='dark')
        colors = dark_page.evaluate("() => { const s = getComputedStyle(document.body); return [s.backgroundColor, s.color]; }")
        self.assertEqual(colors, ['rgb(255, 255, 255)', 'rgb(0, 0, 0)'])
        self.assertFalse(dark_page.evaluate("document.querySelector('.g-details').open"))
        dark_page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        self.assertTrue(dark_page.evaluate("document.querySelector('.g-details').open"))
        dark_page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        self.assertFalse(dark_page.evaluate("document.querySelector('.g-details').open"))

        # Main app works with AbortSignal.timeout deleted.
        self.page.goto(self.url)
        expect(self.page.locator('body')).to_be_visible()


if __name__ == '__main__':
    unittest.main()
