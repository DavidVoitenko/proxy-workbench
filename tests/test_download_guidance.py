"""Offline checks for the instructions a visitor sees before a release link."""
import hashlib
import os
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from proxy_workbench.branding import PRODUCT_VERSION
from tests.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'docs' / 'index.html'
WINDOWS = "(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash"
MAC = "shasum -a 256 'FILE'"
GUIDANCE = {
    'en': ('no publisher signature', 'trusted source', 'Do not open the file',
           'missing or differs', 'does not verify the publisher'),
    'ru': ('без подписи издателя', 'доверенного источника', 'Не открывайте файл',
           'суммы нет, она отличается', 'не подтверждает издателя'),
}


class DownloadGuidance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def check_guidance(self, text, languages):
        # Include linked release badges, even when they precede the download button.
        before, link, _ = text.partition('/proxy-workbench/releases')
        self.assertTrue(link)
        for marker in (PRODUCT_VERSION, 'SHA-256', '64', WINDOWS, MAC, 'download-warnings.md'):
            self.assertIn(marker, before)
        for lang in languages:
            for marker in GUIDANCE[lang]:
                self.assertIn(marker, before)

    def test_readmes_include_the_commands_before_the_first_release_badge(self):
        for lang, name in [('en', 'README.md'), ('ru', 'README.ru.md')]:
            with self.subTest(lang=lang):
                self.check_guidance((ROOT / name).read_text(encoding='utf-8'), [lang])
        guide = (ROOT / 'docs' / 'download-warnings.md').read_text(encoding='utf-8')
        for command in (WINDOWS, MAC):
            self.assertEqual(guide.count(command), 2)
        self.assertIn('# If your system warns about a download', guide)

    def test_both_languages_precede_release_links_even_on_install_deep_link(self):
        html = PAGE.read_text(encoding='utf-8')
        for section in (html, html.split('id="install"', 1)[1]):
            self.check_guidance(section, ['en', 'ru'])

    def test_examples_hash_an_inert_file_with_spaces_where_commands_are_available(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        sample = home / 'local sample.txt'
        sample.write_bytes(b'local sample only')
        expected = hashlib.sha256(sample.read_bytes()).hexdigest()
        # Run fixed commands only, never interpolate page content into a shell.
        commands = [['shasum', '-a', '256', sample.name],
                    ['pwsh', '-NoProfile', '-NonInteractive', '-Command', WINDOWS.replace('FILE', sample.name)]]
        for args in commands:
            with self.subTest(command=args[0]):
                executable = shutil.which(args[0])
                if not executable or (os.name == 'nt' and not executable.lower().endswith('.exe')):
                    self.skipTest(f'{args[0]} unavailable')
                result = subprocess.run([executable, *args[1:]], cwd=home, capture_output=True, text=True, timeout=15, check=True)
                self.assertEqual(result.stdout.strip().split()[0].lower(), expected)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in offline Chrome check')
    def test_visible_in_chrome_before_both_sets_of_buttons(self):
        from playwright.sync_api import sync_playwright
        pw = self.enterContext(sync_playwright())
        chrome = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:1'])
        self.addCleanup(chrome.close)
        for locale, width in [('en-US', 1280), ('ru-RU', 390)]:
            context = chrome.new_context(locale=locale, service_workers='block', offline=True,
                                         viewport={'width': width, 'height': 850})
            self.addCleanup(context.close)
            context.route('**/*', lambda route: route.abort())
            page = context.new_page()
            page.set_content(PAGE.read_text(encoding='utf-8'))
            for selector in ('.hero', '#install'):
                section = page.locator(selector)
                button = section.locator('a[href*="/releases/"]').first
                self.assertTrue(button.is_visible())
                for marker in (WINDOWS, MAC, *GUIDANCE['en'], *GUIDANCE['ru']):
                    line = section.get_by_text(marker).first
                    self.assertTrue(line.is_visible(), marker)
                    box = line.bounding_box()
                    self.assertLessEqual(box['y'] + box['height'], button.bounding_box()['y'], marker)
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
