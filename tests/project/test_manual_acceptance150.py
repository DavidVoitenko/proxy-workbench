"""Entrances to the bilingual manual and contextual help in the installed desktop."""
import os
from pathlib import Path
import re
import unittest
from urllib.parse import unquote

from tests.proxies.checks import test_personal_browser as browser


ROOT = Path(__file__).resolve().parents[2]
PUBLISHED = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/'


class UserGuides(unittest.TestCase):
    def test_bilingual_navigation_and_local_destinations(self):
        for lang in ('en', 'ru'):
            readme = ROOT / ('README.md' if lang == 'en' else 'docs/readme/README.ru.md')
            guide = ROOT / 'docs' / 'program' / f'manual.{lang}.md'
            self.assertIn(f'/{guide.stem}.html)', readme.read_text(encoding='utf-8'))
            source = guide.read_text(encoding='utf-8')
            anchors = re.findall(r'<a id="([^"]+)"></a>', source)
            self.assertEqual(anchors, ['install', 'open', 'phone-settings', 'site-rules', 'check', 'gateway', 'api', 'export', 'faq', 'help'])
            # GitHub Pages assigns its own ID to a heading, even when it
            # immediately follows a language-independent section anchor.
            headings = re.findall(r'^#{1,6} (.*?)\s*$', source, re.M)
            generated = {re.sub(r'[^\w -]', '', label.lower()).replace(' ', '-') for label in headings}
            self.assertFalse(set(anchors) & generated, (lang, anchors, generated))
            for page in (readme, guide):
                text = page.read_text(encoding='utf-8')
                for url in re.findall(r'!?\[[^\]]+\]\(([^ )]+)\)', text):
                    base = page.parent
                    if url.startswith(PUBLISHED):
                        url = url.removeprefix(PUBLISHED)
                        base = ROOT
                    if '://' in url:
                        continue
                    name, _, anchor = unquote(url).partition('#')
                    target = base / name if name else page
                    self.assertTrue(target.exists(), (page.name, url))
                    if anchor:
                        body = target.read_text(encoding='utf-8')
                        ids = re.findall(r'<a (?:id|name)="([^"]+)"', body)
                        headings = re.findall(r'^#{1,6} (.*?)\s*$', body, re.M)
                        ids.extend(re.sub(r'[^\w -]', '', label.lower()).replace(' ', '-') for label in headings)
                        self.assertIn(anchor, ids, (page.name, url))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ContextualHelp(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_keyboard_opens_translated_terms_without_changing_the_setting(self):
        from playwright.sync_api import expect
        page = self.page
        mode = page.locator('#workspace-mode')
        page.on('dialog', lambda prompt: prompt.accept())
        mode.click()
        expect(mode).to_have_attribute('aria-pressed', 'true')
        buttons = page.locator('[data-glossary]')
        expect(buttons).to_have_count(6)
        self.assertCountEqual(buttons.evaluate_all('buttons => buttons.map(b => b.dataset.glossary)'),
                              ['anonymity','anonymity','judge','dnsbl','pac','session'])
        title = page.locator('#term-title')
        description = page.locator('#term-description')
        dialog = page.locator('dialog[aria-labelledby=term-title]')
        old = {}
        for lang in ('en', 'ru'):
            if lang != 'en':
                page.locator('#lang-toggle').click()
                page.locator('#lang-menu [data-code=ru]').click()
            expect(page.locator('html')).to_have_attribute('lang', lang)
            for i in range(6):
                button = buttons.nth(i)
                parent = button.evaluate("b => b.closest('[id^=page-]').id.slice(5)")
                tab = page.locator(f'.nav[data-tab="{parent}"]')
                if tab.get_attribute('aria-current') != 'page':
                    tab.press('Enter')
                expect(page.locator(f'#page-{parent}')).to_have_class(re.compile(r'\bactive\b'))
                button.evaluate("""b => {
                    for (let e = b.parentElement; e; e = e.parentElement)
                        if (e.tagName === 'DETAILS') e.open = true;
                }""")
                settings = page.locator('#min_anonymity,#judge-url,#dnsbl-enabled,#result-anon')
                values = 'rows => rows.map(e => e.type === "checkbox" ? e.checked : e.value)'
                before = settings.evaluate_all(values)
                expect(button).to_be_visible()
                expect(button).to_be_enabled()
                button.focus()
                expect(button).to_be_focused()
                page.keyboard.press('Enter')
                expect(dialog).to_be_visible()
                expect(title).not_to_be_empty()
                expect(description).to_have_text(button.get_attribute('title'))
                message = description.inner_text()
                self.assertGreater(len(message), 20)
                self.assertNotIn('workspace.glossary.', message)
                if lang == 'ru':
                    self.assertNotEqual(message, old[i])
                old[i] = message
                if i == 5:
                    dialog.get_by_role('button').last.press('Enter')
                    expect(page.locator('#page-help')).to_have_class(re.compile(r'\bactive\b'))
                else:
                    page.keyboard.press('Escape')
                expect(dialog).not_to_be_visible()
                self.assertEqual(before, settings.evaluate_all(values))
