"""Our addresses on the website: one place in _config.yml, the footer and the phone menu of every language,
the first screen of the front page and of the VPN page, the press sheet and schema.org.

The checks read the sources. To check the finished pages as well, build docs/ with Jekyll
and name the folder with the result: PROXY_WORKBENCH_SITE=/path/to/_site
"""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import unittest
from urllib.parse import urljoin

from proxy_workbench.workspace.yaml import loads_own_texts


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
LANGS = sorted(path.stem for path in (DOCS / '_data/site').glob('*.yml'))
SITE = 'https://proxyworkbench.com/'
#: The only right addresses, and the key of _config.yml for each.
ADDRESSES = {
    'url': 'https://proxyworkbench.com',
    'telegram_bot_url': 'https://t.me/ProxyWorkbenchBot',
    'telegram_channel_url': 'https://t.me/ProxyWorkbench',
    'repo_url': 'https://github.com/DavidVoitenko/proxy-workbench',
    'youtube_url': 'https://www.youtube.com/@ProxyWorkbench',
    'tiktok_url': 'https://www.tiktok.com/@proxyworkbench',
    'instagram_url': 'https://www.instagram.com/proxyworkbench/',
}
OUTSIDE = ['telegram_bot_url', 'telegram_channel_url', 'repo_url', 'youtube_url', 'tiktok_url', 'instagram_url']
TEXT_KEYS = {'online', 'bot', 'channel', 'bot_full', 'bot_help', 'releases'}


def read(path):
    return (DOCS / path).read_text(encoding='utf-8')


def page_name(stem, lang):
    return f'{stem}.html' if lang == 'en' else f'{stem}.{lang}.html'


class Links(HTMLParser):
    """The addresses of the links inside the first element that has `css_class`, made absolute."""

    def __init__(self, html, tag, css_class, base):
        super().__init__()
        self.tag, self.css_class, self.base = tag, css_class, base
        self.depth = 0
        self.links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth:
            if tag == self.tag:
                self.depth += 1
            if tag == 'a' and attrs.get('href'):
                self.links.append(urljoin(self.base, attrs['href']))
        elif tag == self.tag and self.css_class in (attrs.get('class') or '').split() and not self.links:
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth and tag == self.tag:
            self.depth -= 1


class SiteLinkSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = loads_own_texts((DOCS / '_config.yml').read_bytes())

    def test_the_addresses_stand_in_one_place(self):
        for key, address in ADDRESSES.items():
            self.assertEqual(self.config[key], address, key)
        # The author stays a contact of his own, never instead of the channel.
        self.assertEqual(self.config['telegram_url'], 'https://t.me/david1799')
        templates = [*DOCS.glob('_layouts/*.html'), *DOCS.glob('_includes/*.html'), *DOCS.glob('pages/*.html'),
                     DOCS / 'index.html']
        for path in templates:
            text = path.read_text(encoding='utf-8')
            for key in OUTSIDE:
                if key == 'repo_url':
                    continue
                self.assertNotIn(f'href="{ADDRESSES[key]}', text, f'{path.name} writes {key} itself')

    def test_footer_and_phone_menu_have_one_group_with_every_address(self):
        group = read('_includes/online.html')
        for key in OUTSIDE:
            self.assertEqual(group.count(f'site.{key} }}}}'), 1, key)
        self.assertIn('tl.channel', group)
        self.assertIn('tl.bot', group)
        self.assertIn('{% include online.html %}', read('_includes/footer.html'))
        self.assertIn('{% include online.html %}', read('_includes/header-frame.html'))
        footer = read('_includes/footer.html')
        for key in ('youtube_url', 'tiktok_url', 'instagram_url', 'telegram_bot_url', 'telegram_channel_url'):
            self.assertNotIn(f'site.{key}', footer, 'the group holds it, the list must not')
        self.assertNotIn('href="{{ repo }}"', footer)
        self.assertNotIn('ProxyWorkbenchBot', footer)
        self.assertNotIn('class="is-repo"', read('_includes/header-frame.html'))

    def test_every_language_names_the_bot_and_the_channel_apart(self):
        for lang in LANGS:
            with self.subTest(lang=lang):
                texts = loads_own_texts((DOCS / f'_data/site/{lang}.yml').read_bytes())['links']
                self.assertEqual(set(texts), TEXT_KEYS)
                for key, value in texts.items():
                    self.assertTrue(isinstance(value, str) and value.strip(), key)
                    self.assertNotIn('—', value, key)
                    self.assertNotIn('!', value, key)
                self.assertNotEqual(texts['bot'], texts['channel'])
                self.assertIn('Telegram', texts['bot_full'])
                self.assertIn('Telegram', texts['bot_help'])
        ru = loads_own_texts((DOCS / '_data/site/ru.yml').read_bytes())['links']
        self.assertEqual((ru['online'], ru['bot'], ru['channel']), ('Мы в сети', 'Настроить через бота', 'Новости в канале'))

    def test_the_first_screens_show_the_bot_and_the_channel(self):
        line = read('_includes/tg-links.html')
        self.assertIn('site.telegram_bot_url', line)
        self.assertIn('site.telegram_channel_url', line)
        home = read('_layouts/home.html')
        hero = home.split('<section class="hero"', 1)[1].split('</section>', 1)[0]
        self.assertLess(hero.index('<p class="actions">'), hero.index('{% include tg-links.html %}'))
        opening = read('_layouts/open.html').split('<section class="entry-hero"', 1)[1].split('</section>', 1)[0]
        self.assertLess(opening.index('<p class="actions">'), opening.index('{% include tg-links.html %}'))
        # On an iPhone or iPad the main button of the VPN page leads to the iPhone page, as on the front page.
        self.assertIn('data-iphone-href="{{ iphone_url }}"', opening)

    def test_the_bot_waits_where_people_get_stuck(self):
        self.assertIn('id="ip-bot" href="{{ site.telegram_bot_url }}"', read('_layouts/iphone.html'))
        self.assertIn('{% include bot-help.html %}', read('_layouts/iphone.html'))
        self.assertIn('href="{{ site.telegram_bot_url }}"', read('_layouts/my.html'))
        download = read('_layouts/download.html')
        iphone = download.split('<section id="iphone">', 1)[1].split('</section>', 1)[0]
        self.assertIn('site.telegram_bot_url', iphone)
        self.assertIn('site.telegram_channel_url }}">{% include service-sign.html id="telegram" %}<span>{{ t.links.releases }}', download)
        for path in DOCS.glob('pages/telegram-proxy*.html'):
            self.assertIn('{% include bot-help.html %}', path.read_text(encoding='utf-8'), path.name)
        doc = read('_layouts/doc.html')
        for stem in ('start/phone-iphone', 'start/phone-android', 'start/it-does-not-work', 'start/connect'):
            self.assertIn(stem, doc.split('assign bot_stems', 1)[1].split('%}', 1)[0])

    def test_press_and_schema_name_every_address(self):
        press = read('press.md')
        for key in OUTSIDE:
            self.assertIn(f'({ADDRESSES[key]})', press, key)
        self.assertIn('(https://proxyworkbench.com/)', press)
        self.assertIn('(https://proxyworkbench.com/iphone.html)', press)
        russian = read('press.ru.md')
        for key in OUTSIDE:
            self.assertIn(f'({ADDRESSES[key]})', russian, key)
        self.assertIn('(https://proxyworkbench.com/index.ru.html)', russian)
        self.assertIn('(https://proxyworkbench.com/iphone.ru.html)', russian)
        same = read('_includes/schema.html').split('"sameAs":[', 1)[1].split(']', 1)[0]
        for key in OUTSIDE:
            # setup.html names repo_url `repo`.
            self.assertIn('{{ repo |' if key == 'repo_url' else f'{{{{ site.{key} |', same, key)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_SITE'), 'needs a built site')
class BuiltSiteLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ['PROXY_WORKBENCH_SITE'])

    def html(self, name):
        return (self.folder / name).read_text(encoding='utf-8')

    def test_every_address_is_in_the_footer_of_every_language(self):
        for lang in LANGS:
            home = SITE if lang == 'en' else SITE + page_name('index', lang)
            for stem in ('index', 'download', 'start/connect'):
                name = page_name(stem, lang)
                with self.subTest(page=name):
                    html = self.html(name)
                    footer = html[html.index('<footer class="site-footer">'):]
                    links = Links(footer, 'footer', 'site-footer', SITE + name).links
                    self.assertIn(home, links)
                    self.assertIn(SITE + page_name('iphone', lang), links)
                    group = Links(footer, 'div', 'site-online', SITE + name).links
                    rest = Links(footer, 'ul', 'site-footer-list', SITE + name).links
                    self.assertTrue(rest)
                    for key in OUTSIDE:
                        # Once in the group. The sentence about a star may name GitHub too, the list does not.
                        self.assertEqual(group.count(ADDRESSES[key]), 1, key)
                        self.assertNotIn(ADDRESSES[key], rest, key)

    def test_the_phone_menu_has_the_group(self):
        for lang in LANGS:
            name = page_name('index', lang)
            with self.subTest(page=name):
                links = Links(self.html(name), 'details', 'site-menu', SITE + name).links
                for key in OUTSIDE:
                    self.assertEqual(links.count(ADDRESSES[key]), 1, key)

    def test_the_bot_and_the_channel_are_on_the_first_screen(self):
        for lang in LANGS:
            for stem, tag, css_class in (('index', 'section', 'hero'), ('open', 'section', 'entry-hero')):
                name = page_name(stem, lang)
                with self.subTest(page=name):
                    links = Links(self.html(name), tag, css_class, SITE + name).links
                    self.assertIn(ADDRESSES['telegram_bot_url'], links)
                    self.assertIn(ADDRESSES['telegram_channel_url'], links)

    def test_schema_names_every_address(self):
        for lang in LANGS:
            name = page_name('index', lang)
            with self.subTest(page=name):
                blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html(name), re.S)
                same = json.loads(blocks[0])['publisher']['sameAs']
                self.assertEqual(sorted(same), sorted(ADDRESSES[key] for key in OUTSIDE))


if __name__ == '__main__':
    unittest.main()
