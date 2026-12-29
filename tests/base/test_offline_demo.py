"""The demo in docs/ is the app itself with an in-memory service. It must stay honest and offline.

packaging/readme/demo/build.py makes it from the files of the app. The demo belongs to a release: with a new
version it has to be built again, and this file says so.
"""
from html.parser import HTMLParser
import http.server
import ipaddress
import json
import os
from pathlib import Path
import re
from runpy import run_path
import threading
import unittest

from proxy_workbench.base.branding import PRODUCT_VERSION


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
FOLDER = ROOT / 'packaging' / 'readme' / 'demo'
BUILD = run_path(str(FOLDER / 'build.py'))
HTML = (DOCS / 'demo.html').read_text(encoding='utf-8')
JS = (DOCS / 'demo.js').read_text(encoding='utf-8')
CSS = (DOCS / 'demo.css').read_text(encoding='utf-8')
SERVICE = (FOLDER / 'service.js').read_text(encoding='utf-8')


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.feed(HTML)

    def handle_starttag(self, name, attrs):
        self.tags.append((name, dict(attrs)))


class OfflineDemoTests(unittest.TestCase):
    def test_the_page_loads_only_its_own_files_and_may_not_connect(self):
        tags = Page().tags
        self.assertEqual([attrs['src'] for name, attrs in tags if name in {'script', 'img', 'iframe'} and attrs.get('src')], ['demo.js'])
        links = [attrs for name, attrs in tags if name == 'link']
        # The sign in the tab is written into the page itself; canonical points to /try.html.
        self.assertEqual([attrs['href'] for attrs in links if attrs['rel'] == 'canonical'],
                         ['https://proxyworkbench.com/try.html'])
        self.assertEqual([attrs['href'] for attrs in links if attrs['rel'] != 'canonical' and not (attrs['rel'] == 'icon' and attrs['href'].startswith('data:image/svg+xml,'))],
                         ['demo.css'])
        self.assertFalse(any(key.startswith('on') for _, attrs in tags for key in attrs))
        policy = next(attrs['content'] for _, attrs in tags if attrs.get('http-equiv') == 'Content-Security-Policy')
        rules = dict(rule.strip().split(' ', 1) for rule in policy.split(';'))
        self.assertEqual((rules['default-src'], rules['connect-src'], rules['script-src'], rules['form-action']),
                         ("'none'", "'none'", "'self'", "'none'"))
        self.assertLess(HTML.index('Content-Security-Policy'), HTML.index('demo.js'))
        self.assertNotIn('@import', CSS)
        for address in re.findall(r'url\(([^)]+)\)', CSS):
            self.assertRegex(address.strip('\'"'), r'^(?:art/[\w-]+\.webp|data:image/|#)')
        for name in re.findall(r'\bart/([\w-]+\.webp)', CSS):
            self.assertTrue((DOCS / 'art' / name).is_file(), name)

    def test_the_service_answers_from_memory_and_stands_before_the_app(self):
        self.assertNotRegex(SERVICE, r'\b(XMLHttpRequest|WebSocket|EventSource|sendBeacon|innerHTML|import)\b')
        self.assertEqual(re.findall(r'\bfetch\b.*', SERVICE), ['fetch = async (address, init = {}) => {'])
        self.assertLess(JS.index(SERVICE), JS.index('// ---- app.js'))
        self.assertIn("name of ['localStorage', 'sessionStorage']", SERVICE)

    def test_addresses_are_reserved_for_documentation(self):
        networks = [ipaddress.ip_network(cidr) for cidr in ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24', '127.0.0.0/8')]
        # The list of proxies puts its addresses together from the beginnings of these networks.
        starts = re.search(r'NETS = \[([^]]+)\]', SERVICE)[1]
        addresses = re.findall(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', SERVICE) + [part + '.1' for part in re.findall(r"'([\d.]+)'", starts)]
        self.assertGreaterEqual(len(addresses), 6)
        for address in addresses:
            self.assertTrue(any(ipaddress.ip_address(address) in net for net in networks), address)

    def test_the_demo_belongs_to_this_version_and_speaks_every_language(self):
        self.assertIn(f"const PRODUCT_VERSION = '{PRODUCT_VERSION}';", JS,
                      'run python packaging/readme/demo/build.py: the demo shows another version')
        # keys.js holds the keys that the compressed packs share; it is not a language.
        languages = {'en', 'ru'} | {path.stem for path in (ROOT / 'proxy_workbench/ui/i18n').glob('*.js')} - {'keys'}
        self.assertEqual(set(BUILD['NOTE']), languages)
        self.assertEqual({path.stem for path in (DOCS / 'i18n').glob('*.js')} - {'keys'}, languages - {'en', 'ru'})
        data = json.loads(JS.partition('const DEMO = ')[2].partition(';\n')[0])
        self.assertEqual((data['note'], set(data['download'])), (BUILD['NOTE'], languages))

    def test_a_dictionary_keeps_what_the_pages_can_ask_for(self):
        text = "  const dict = {\n    'shell.find': 'Find',\n    'workspace.unblock.why.gone': \"Gone\",\n    'workspace.old.panel': 'x',\n  };\n"
        kept = BUILD['slim'](text, {'shell.find'}, {'unblock.why.'})
        self.assertEqual(kept, text.replace("    'workspace.old.panel': 'x',\n", ''))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_connect_countries_and_search_play_without_a_request(self):
        from playwright.sync_api import expect, sync_playwright

        class Files(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(DOCS), **kwargs)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Files)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        home = f'http://127.0.0.1:{server.server_port}/'
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)
        context = chrome.new_context(viewport=dict(width=1280, height=900), locale='en-US')
        page, asked, errors = context.new_page(), [], []
        page.on('request', lambda request: asked.append(request.url))
        page.on('pageerror', lambda error: errors.append(str(error)))
        for code, note in BUILD['NOTE'].items():
            with self.subTest(language=code):
                page.goto(f'{home}demo.html?lang={code}')
                expect(page.locator('.demo-bar')).to_contain_text(note)
                expect(page.locator('html')).to_have_attribute('lang', re.compile('^' + code))
                self.assertNotRegex(page.locator('body').inner_text(), r'\b(?:workspace|shell|unblock|common)\.[a-z][\w.]+')
        page.goto(home + 'demo.html?lang=en')
        page.locator('#ob-connect').click()
        page.locator('#ob-find-agree').click()
        expect(page.locator('#ob-place')).to_contain_text('Netherlands', timeout=20000)
        expect(page.locator('#ob-connect')).to_contain_text('Disconnect')
        page.locator('#ob-place').click()
        page.locator('.ob-line').filter(has_text='Japan').click()
        expect(page.locator('#ob-place')).to_contain_text('Japan', timeout=20000)
        page.locator('.nav[data-tab=scan]').click()
        page.locator('#shell-submit button').first.click()
        expect(page.locator('#shell-number')).to_have_text('20', timeout=20000)
        self.assertEqual(errors, [])
        self.assertEqual([url for url in asked if not url.startswith((home, 'data:', 'blob:'))], [])
        self.assertEqual([url for url in asked if '/api/' in url], [])
        self.assertEqual(context.storage_state()['origins'], [])


if __name__ == '__main__':
    unittest.main()
