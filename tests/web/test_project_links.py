"""Our addresses outside the program: one table, the Help screen, the iPhone road and the news of a version."""
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import runpy
import unittest

from proxy_workbench.base import branding
from tests.support import web_support
from tests.unblock.servers import test_unblock_ui as ui


ROOT = web_support.ROOT
LINKS = (ROOT / 'frontend' / 'app' / 'project-links.js').read_text(encoding='utf-8')
HELP = (ROOT / 'frontend' / 'index' / 'help.html').read_text(encoding='utf-8')
APPLE = (ROOT / 'frontend' / 'index' / 'apple-home.html').read_text(encoding='utf-8')
UNBLOCK = (ROOT / 'frontend' / 'index' / 'unblock.html').read_text(encoding='utf-8')
GITHUB = (ROOT / 'frontend' / 'app' / 'github.js').read_text(encoding='utf-8')
NOTICE = (ROOT / 'proxy_workbench' / 'ui' / 'version-notice.js').read_text(encoding='utf-8')
UI = ROOT / 'proxy_workbench' / 'ui'
LANGUAGES = 'en ru uk de es fr it ja ko pl pt tr zh ar fa ur hi bn id vi kk uz az my'.split()
# The table of the owner. These and no others; the author's own address is not one of them.
TABLE = {
    'site': 'https://proxyworkbench.com/',
    'iphone': 'https://proxyworkbench.com/iphone.html',
    'bot': 'https://t.me/ProxyWorkbenchBot',
    'channel': 'https://t.me/ProxyWorkbench',
    'github': 'https://github.com/DavidVoitenko/proxy-workbench',
    'youtube': 'https://www.youtube.com/@ProxyWorkbench',
    'tiktok': 'https://www.tiktok.com/@proxyworkbench',
    'instagram': 'https://www.instagram.com/proxyworkbench/',
}


def iphone_page(code):
    """What the site calls the iPhone page in this language."""
    return TABLE['iphone'] if code == 'en' else TABLE['iphone'].replace('.html', f".{'zh-CN' if code == 'zh' else code}.html")


class Anchors(HTMLParser):
    """Each `data-project-link` inside the element with `ident`, with the tag that carries it."""

    def __init__(self, ident):
        super().__init__()
        self.ident, self.depth, self.found, self.qr = ident, 0, [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth:
            self.depth += tag not in ('img', 'br', 'input', 'circle', 'path', 'rect')
        elif attrs.get('id') == self.ident:
            self.depth = 1
        if self.depth and 'data-project-link' in attrs:
            self.found.append((tag, attrs['data-project-link'], attrs.get('href')))
        if self.depth and 'data-project-qr' in attrs:
            self.qr.append(attrs['data-project-qr'])

    def handle_endtag(self, tag):
        if self.depth and tag not in ('img', 'br', 'input', 'circle', 'path', 'rect'):
            self.depth -= 1


def anchors(page, ident):
    parser = Anchors(ident)
    parser.feed(page)
    return parser


def table_of_the_program():
    found = dict(re.findall(r"^  (\w+): '(https://[^']+)',$", LINKS, re.M))
    if re.search(r'^  github: GITHUB_PROJECT,$', LINKS, re.M):
        found['github'] = re.search(r"^const GITHUB_PROJECT = '([^']+)';$", GITHUB, re.M)[1]
    return found


class OneTable(unittest.TestCase):
    def test_the_program_holds_exactly_the_table(self):
        self.assertEqual(table_of_the_program(), TABLE)
        self.assertEqual(branding.PROJECT_URL, TABLE['github'])
        # The channel tells news, the bot sets things up, and the author is somebody else again.
        self.assertNotIn('david1799', LINKS)
        self.assertEqual(len(set(TABLE.values())), len(TABLE))

    def test_every_address_of_the_table_is_on_the_help_screen(self):
        for page in (HELP, (UI / 'index.html').read_text(encoding='utf-8')):
            found = anchors(page, 'help-online').found
            self.assertEqual(sorted(name for _, name, _ in found), sorted(TABLE))
            # Every one is a link and gets its address from the table, never a copy of its own.
            self.assertEqual({(tag, href) for tag, _, href in found}, {('a', None)})

    def test_the_iphone_road_offers_the_bot_and_the_page_with_its_code(self):
        found = anchors(APPLE, 'ob-apple-alone')
        self.assertEqual([name for _, name, _ in found.found], ['bot', 'iphone'])
        self.assertEqual(found.qr, ['iphone'])
        built = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="ob-apple-alone"', built)
        for page in (UNBLOCK, built):
            step = anchors(page, 'ob-ios-alone')
            self.assertEqual(step.found, [('a', 'bot', None), ('a', 'iphone', None)])
        block = HELP[HELP.index('id="help-online"'):HELP.index('</section>', HELP.index('id="help-online"'))]
        self.assertNotIn('<b dir="ltr"', block)

    def test_the_iphone_page_exists_in_every_language_of_the_program(self):
        pages = set(re.findall(r'"(https://proxyworkbench\.com/iphone(?:\.[\w-]+)?\.html)"',
                               (ROOT / 'packaging' / 'readme' / 'common.yml').read_text(encoding='utf-8')))
        self.assertEqual({iphone_page(code) for code in LANGUAGES} - pages, set())
        listed = set(re.search(r"const IPHONE_PAGES = new Set\('([a-z ]+)'", LINKS)[1].split())
        self.assertEqual(listed, set(LANGUAGES) - {'en'})

    def test_news_of_a_version_point_to_the_channel(self):
        self.assertIn("projectLink(PROJECT_LINKS.channel, '', uiLabel('links.channel'))", GITHUB)
        self.assertIn("uiLabel('links.channel')", NOTICE)
        self.assertIn('PROJECT_LINKS?.channel', NOTICE)
        # A page without app.js, as in its own test, simply has no link.
        self.assertIn("typeof PROJECT_LINKS === 'object'", NOTICE)

    def test_the_program_never_goes_there_by_itself(self):
        for word in ('fetch(', 'XMLHttpRequest', 'sendBeacon', 'window.open', 'WebSocket', 'location.'):
            self.assertNotIn(word, LINKS)
        self.assertIn("link.target = '_blank';", LINKS)
        self.assertIn("link.rel = 'noopener noreferrer';", LINKS)

    def test_the_build_holds_the_sources(self):
        script = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertIn(LINKS, script)
        self.assertIn('encodeQrMatrix, createStateCard', script)

    def test_every_word_exists_in_every_language(self):
        catalogs = runpy.run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs'](UI, include_partial=True)
        block = HELP[HELP.index('id="help-online"'):HELP.index('</section>', HELP.index('id="help-online"'))]
        used = set(re.findall(r'data-i18n="(workspace\.links\.\w+)"', block + APPLE))
        used |= {'workspace.links.' + key for key in re.findall(r"uiLabel\('links\.(\w+)'\)", LINKS + GITHUB + NOTICE)}
        self.assertGreaterEqual(len(used), 15)
        for language in LANGUAGES:
            words = catalogs[language][0]
            self.assertEqual([key for key in sorted(used) if not words.get(key, '').strip()], [], language)
        russian = catalogs['ru'][0]
        self.assertEqual(russian['workspace.links.noComputer'], 'Без этого компьютера: настроить через бота')
        self.assertIn('ё', russian['workspace.links.botText'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class OnTheScreen(unittest.TestCase):
    """The shipped page against the test server. Every address outside it is refused and counted."""

    open, until, home, way = ui.Desktop.open, ui.Desktop.until, ui.Desktop.home, ui.Desktop.way

    def setUp(self):
        self.outside = []
        ui.Desktop.setUp(self)

    def route(self, route):
        if not route.request.url.startswith(self.url):
            self.outside.append(route.request.url)
        return ui.Desktop.route(self, route)

    def test_the_help_screen_shows_every_address_and_opens_none(self):
        from playwright.sync_api import expect
        for code in ('en', 'ru', 'zh', 'ar'):
            self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{code}') }} catch {{}}")
            self.page.goto('about:blank')       # Otherwise only the hash changes and the page keeps its language.
            self.page.goto(self.url + '#help')
            box = self.page.locator('#help-online')
            expect(box).to_be_visible()
            expect(box.locator('a[data-project-link="iphone"]')).to_have_attribute('href', iphone_page(code))
            found = box.evaluate("""node => [...node.querySelectorAll('a')].map(link =>
                [link.dataset.projectLink, link.href, link.target, link.rel, link.textContent.trim().length > 0])""")
            self.assertEqual({row[0]: row[1] for row in found}, TABLE | {'iphone': iphone_page(code)})
            self.assertEqual({tuple(row[2:]) for row in found}, {('_blank', 'noopener noreferrer', True)})
            if code == 'ar':
                aligned = box.evaluate("""node => [...node.querySelectorAll('.gh-door')].every(card => {
                    const b = card.querySelector('b').getBoundingClientRect();
                    const s = card.querySelector('small').getBoundingClientRect();
                    return Math.abs(b.right - s.right) <= 2;
                })""")
                self.assertTrue(aligned, 'Arabic RTL brand headings should align flush right with descriptions')
        self.assertEqual(self.outside, [])

    def test_the_iphone_road_has_the_bot_and_a_code_of_the_page(self):
        from playwright.sync_api import expect
        self.home()
        self.way('phone')
        self.page.locator('#ob-phone-os-ios').click()
        alone = self.page.locator('#ob-apple-alone')
        expect(alone).to_be_visible()
        expect(alone.locator('a[data-project-link="bot"]')).to_have_attribute('href', TABLE['bot'])
        expect(alone.locator('a[data-project-link="bot"]')).to_have_text('Without this computer: set up via the bot')
        expect(alone.locator('a[data-project-link="iphone"]')).to_have_attribute('href', TABLE['iphone'])
        code = alone.locator('[data-project-qr] img')
        expect(code).to_be_hidden()                 # One code at a time: the one of the profile stands above.
        alone.locator('summary').click()
        expect(code).to_be_visible()
        self.assertTrue(code.evaluate('image => image.complete && image.naturalWidth > 0'))
        self.page.locator('#ob-apple-manual').click()
        self.page.locator('#ob-ios-free').click()
        step_alone = self.page.locator('#ob-ios-alone')
        expect(step_alone).to_be_visible()
        expect(step_alone.locator('a[data-project-link="bot"]')).to_have_attribute('href', TABLE['bot'])
        expect(step_alone.locator('a[data-project-link="iphone"]')).to_have_attribute('href', TABLE['iphone'])
        self.assertEqual(self.outside, [])

    def test_version_notice_and_settings_link_to_the_channel(self):
        import json
        from playwright.sync_api import expect
        payload = {
            'enabled': True,
            'available': True,
            'version': '9.9.9',
            'current_version': '4.6.0',
            'url': f"{TABLE['github']}/releases/tag/v9.9.9",
            'notes': 'Release notes.',
        }
        self.page.route('**/api/version-notice', lambda route: route.fulfill(
            status=200, content_type='application/json', body=json.dumps(payload)))
        self.page.goto('about:blank')
        self.page.goto(self.url + '#help')
        settings_link = self.page.locator(f'#version-settings a[href="{TABLE["channel"]}"]')
        expect(settings_link).to_be_visible()
        self.page.locator('#version-settings').get_by_role('button', name=re.compile(r'9\.9\.9')).click()
        dialog_link = self.page.locator(f'#version-details a[href="{TABLE["channel"]}"]')
        expect(dialog_link).to_be_visible()
        self.assertEqual(self.outside, [])


if __name__ == '__main__':
    unittest.main()
