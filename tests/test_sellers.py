"""The facts about sellers: young enough, complete, without a word for one of them, and the same in both guides."""
from datetime import date
from runpy import run_path
import math
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
TOOL = run_path(str(ROOT / 'packaging' / 'sellers.py'))
FACTS = TOOL['load']()
NO_MONEY = {'ru': 'Мы не получаем за это денег и не советуем кого-то одного', 'en': 'We get no money for this and recommend nobody in particular'}


class Sellers(unittest.TestCase):
    def test_the_prices_are_not_older_than_120_days(self):
        age = (date.today() - date.fromisoformat(FACTS['checked'])).days
        self.assertGreaterEqual(age, -1, 'the date of the check lies in the future')
        self.assertLessEqual(age, TOOL['MAX_DAYS'], (
            f'The prices in docs/_data/sellers.json are {age} days old. Read the pages in "sources" again, correct the numbers, '
            'set "checked" to that day and run: python packaging/sellers.py --write'))

    def test_both_guides_show_exactly_these_facts(self):
        for lang, path in TOOL['GUIDES'].items():
            text = path.read_text(encoding='utf-8')
            with self.subTest(guide=path.name):
                self.assertEqual(TOOL['render'](text, FACTS, lang), text, 'run: python packaging/sellers.py --write')
                self.assertEqual(text.count(NO_MONEY[lang]), 2)         # Before the servers and before the proxies.

    def test_every_seller_meets_the_written_criteria(self):
        self.assertTrue(8 <= len(FACTS['servers']) <= 12)
        self.assertTrue(6 <= len(FACTS['proxies']) <= 8)
        for row in FACTS['servers']:
            with self.subTest(seller=row['name']):
                self.assertLessEqual(row['price'], 7)
                self.assertEqual(row['term_months'], 1, 'the price for people who promise a year is not the price of a month')
                self.assertGreaterEqual(row['memory_mb'], 512)
                self.assertTrue(row['hourly'] is None or row['hourly'] * 24 * 28 <= row['price'] * 1.2)
        self.assertGreaterEqual(len({row['country']['en'] for row in FACTS['servers']}), 5)

    def test_nobody_stands_first_for_money(self):
        for kind in ('servers', 'proxies'):
            names = [row['name'] for row in FACTS[kind]]
            self.assertEqual(names, sorted(names, key=str.casefold))
            for row in FACTS[kind]:
                hosts = set()
                for url in row['sources']:
                    parts = urlsplit(url)
                    hosts.add('.'.join(parts.hostname.split('.')[-2:]))
                    with self.subTest(url=url):
                        self.assertEqual(parts.scheme, 'https')
                        self.assertFalse(parts.fragment)
                        self.assertIsNone(re.search(r'(?:^|[?&/_-])(?:ref|aff|affiliate|partner|promo|coupon|utm_\w+|clickid)(?:[=/_-]|$)', url, re.I))
                self.assertLessEqual(len(hosts), 2, 'only the own pages of the seller')

    def test_every_text_is_there_in_both_languages(self):
        def texts(value):
            if isinstance(value, dict) and set(value) == {'en', 'ru'}:
                yield value
            elif isinstance(value, (dict, list)):
                for item in value.values() if isinstance(value, dict) else value:
                    yield from texts(item)
        found = list(texts(FACTS))
        self.assertGreater(len(found), 60)
        for item in found:
            self.assertTrue(item['en'].strip() and item['ru'].strip())
            self.assertNotRegex(item['en'], '[а-яё]')
            for text in item.values():
                self.assertNotIn('|', text)                             # It would break the table.

    def test_the_words_about_the_price_agree_with_the_table(self):
        prices = [row['price'] for row in FACTS['servers']]
        low, high = str(math.floor(min(prices))), str(math.ceil(max(prices)))
        for lang, path in TOOL['GUIDES'].items():
            page = (ROOT / 'frontend' / 'app' / f'{lang}.mjs').read_text(encoding='utf-8')
            hint = re.search(r"'workspace\.unblock\.buy\.hint': \"(.*)\"", page)[1]
            for text in (hint, path.read_text(encoding='utf-8').split('\n## ')[0]):
                self.assertEqual(re.search(r'(\d+)\s*(?:–|to)\s*(\d+)', text).groups(), (low, high), text)
        for lang, path in TOOL['GUIDES'].items():
            text = path.read_text(encoding='utf-8')
            for word in dict(ru=('чистая Ubuntu', 'сверх предела', 'узнавать вас по нему', 'Обновляйте систему', 'Продавец видит'),
                             en=('plain Ubuntu', 'above the limit', 'recognize you by it', 'Update the system', 'The seller sees'))[lang]:
                self.assertIn(word, text)                               # What costs money or safety stays in the guide.
        homes = [row['home_gb'] for row in FACTS['proxies'] if row['home_gb']]
        for path in TOOL['GUIDES'].values():
            self.assertIn(f'{math.floor(min(homes))}–{math.ceil(max(homes))}', path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
