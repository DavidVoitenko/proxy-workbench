"""Integration contracts for the hosted bot, with no network or Telegram account."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOT = ROOT / 'packaging/telegram-bot'
LINKS = {
    'channel': 'https://t.me/ProxyWorkbench', 'site': 'https://proxyworkbench.com/',
    'github': 'https://github.com/DavidVoitenko/proxy-workbench',
    'youtube': 'https://www.youtube.com/@ProxyWorkbench', 'tiktok': 'https://www.tiktok.com/@proxyworkbench',
    'instagram': 'https://www.instagram.com/proxyworkbench/',
}


class TelegramServerless(unittest.TestCase):
    def test_generated_sources_and_app_budget(self):
        subprocess.run([sys.executable, str(BOT / 'serverless.py'), '--check'], cwd=ROOT, timeout=30, check=True)
        static = BOT / 'serverless/static'
        sizes = [p.stat().st_size for p in static.iterdir() if p.suffix not in {'.webp', '.png', '.jpg'}]
        self.assertLess(sum(sizes), 200000)
        html = (static / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(html.count('https://'), 1)
        self.assertIn('https://telegram.org/js/telegram-web-app.js', html)
        self.assertNotIn('sing-box://', (static / 'app.js').read_text(encoding='utf-8'))

    def test_the_app_does_not_load_the_words_of_the_chat(self):
        def words(path):
            source = (BOT / 'serverless' / path).read_text(encoding='utf-8')
            return json.loads(re.search(r'^export const DIALOG = (.*);$', source, re.M)[1])

        chat, app = words('tgcloud/lib/dialog.js'), words('static/common.js')
        source = (BOT / 'app/app.js').read_text(encoding='utf-8')
        self.assertEqual(chat.keys(), app.keys())
        for lang in chat:
            only = chat[lang].keys() - app[lang].keys()
            self.assertIn('askNet', only)
            self.assertEqual({key: chat[lang][key] for key in app[lang]}, app[lang])
            for key in only:
                self.assertNotRegex(source, rf'\bu\.{key}\b')

    def test_handlers_settings_and_endpoints(self):
        for name in ('telegram_serverless.mjs', 'telegram_app.mjs'):
            with self.subTest(name):
                script = Path(__file__).with_name(name)
                subprocess.run(['node', '--experimental-vm-modules', '--no-warnings', str(script)], cwd=ROOT,
                               timeout=40, check=True)

    def test_links_are_the_right_addresses_with_buttons_in_all_languages(self):
        sources = {name: (BOT / name).read_text(encoding='utf-8') for name in ('botpro.js', 'app/app.js', 'app/lists.js')}
        block = re.search(r'export const LINKS = \{(.*?)\};', sources['app/lists.js'], re.S)[1]
        found = dict(re.findall(r"(\w+): '(https://[^']+)'", block))
        found['github'] = re.search(r"GITHUB = '([^']+)'", sources['app/lists.js'])[1]
        self.assertEqual(found, LINKS)
        # The author's personal address and the bot never stand in for the channel.
        for name, source in sources.items():
            self.assertNotIn('david1799', source, name)
            for address in re.findall(r'https://t\.me/[A-Za-z0-9_]+', source):
                self.assertIn(address, {'https://t.me/ProxyWorkbench', 'https://t.me/ProxyWorkbenchBot',
                                        'https://t.me/share', 'https://t.me/socks', 'https://t.me/proxy'}, name)
        copy = json.loads((BOT / 'copy.json').read_text(encoding='utf-8'))
        self.assertEqual(len(copy), 24)
        for lang, words in copy.items():
            for key in ('online', 'news', 'site', 'links'):
                self.assertTrue(words[key].strip(), f'{lang}.{key}')
            # Two buttons share a row, and a command description is 3 to 256 characters.
            self.assertLessEqual(len(words['news']), 24, lang)
            self.assertLessEqual(len(words['site']), 16, lang)
            self.assertTrue(3 <= len(words['links']) <= 256, lang)
            # The fastest countries and the name of the language share a row, and an answer is one or two words.
            self.assertLessEqual(len(words['fast']), 20, lang)
            for key in ('yes', 'no'):
                self.assertLessEqual(len(words[key]), 12, lang)
            for key in ('askNet', 'askOn', 'askSite', 'tryNet', 'tryOn', 'tryCountry', 'tryProxy'):
                self.assertRegex(words[key], r'(?:[?？؟]|လား။)$', f'{lang}.{key}')
        static = BOT / 'serverless/static'
        self.assertIn('export const LINKS', (static / 'common.js').read_text(encoding='utf-8'))
        app = (static / 'app.js').read_text(encoding='utf-8')
        for key in LINKS:
            self.assertRegex(app, rf'LINKS\.{key}\b')
        self.assertIn("url.startsWith('https://t.me/')", app)
        self.assertIn('tg.openTelegramLink(url)', app)
        self.assertIn('tg.openLink(url)', app)
