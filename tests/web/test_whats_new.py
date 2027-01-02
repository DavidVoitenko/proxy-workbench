"""Checks for the in-app What is new page: data, wording, icons, targets, and packaging."""
import json
from pathlib import Path
import re
import runpy
import tomllib
import unittest

from proxy_workbench.web import assets
from tests.support.web_support import ROOT


DATA_PATH = ROOT / 'proxy_workbench' / 'data' / 'whats-new.json'
SCRIPT = (ROOT / 'frontend' / 'app' / 'whats-new.js').read_text(encoding='utf-8')
HTML = (ROOT / 'frontend' / 'index' / 'whats-new.html').read_text(encoding='utf-8')
CSS = (ROOT / 'frontend' / 'style' / 'whats-new.css').read_text(encoding='utf-8')
CHROME_KEYS = ('title', 'lead', 'door', 'doorText', 'show', 'allChanges', 'empty', 'dot')
FORBIDDEN_WORDS = ('теперь', 'пакет', 'лучший в мире', 'самый лучший', 'мы гордимся', 'package ')
DYNAMIC_IDS = {'self-fallback-box'}


def _load_data():
    return json.loads(DATA_PATH.read_text(encoding='utf-8'))


def _catalogs():
    return runpy.run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs'](ROOT / 'proxy_workbench' / 'ui')


def _index_markup():
    return '\n'.join(path.read_text(encoding='utf-8') for path in sorted((ROOT / 'frontend' / 'index').glob('*.html')))


def _known_icons():
    kit = (ROOT / 'frontend' / 'app' / 'kit-micro.js').read_text(encoding='utf-8')
    return set(re.findall(r"^  (\w+): '<", kit, re.M))


def _dict_entries(code):
    text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
    return dict(re.findall(r"^    '(whatsNew\.[\w.]+)': \"((?:[^\"\\]|\\.)*)\",$", text, re.M))


class WhatsNewDataTests(unittest.TestCase):
    def test_structure_limit_and_version(self):
        data = _load_data()
        items = data.get('items')
        waiting = data.get('waiting', [])
        self.assertIsInstance(items, list)
        self.assertIsInstance(waiting, list)
        self.assertTrue(1 <= len(items) <= 12, len(items))
        ids = [row['id'] for row in [*items, *waiting]]
        self.assertEqual(len(ids), len(set(ids)), ids)

        pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        project_version = pyproject['project']['version']
        # While 4.8.0 is still [Unreleased], pyproject.toml carries 4.7.0 until finish480.py bumps it.
        if project_version == '4.7.0':
            changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
            self.assertIn('## [Unreleased]', changelog)
            self.assertEqual(data['version'], '4.8.0')
        else:
            self.assertEqual(data['version'], project_version)

    def test_every_item_has_words_and_clean_copy_in_en_and_ru(self):
        data = _load_data()
        en = _dict_entries('en')
        ru = _dict_entries('ru')
        expected = {f'whatsNew.{key}' for key in CHROME_KEYS}
        for row in [*data['items'], *data.get('waiting', [])]:
            expected.add(f"whatsNew.{row['id']}.title")
            expected.add(f"whatsNew.{row['id']}.text")
        self.assertEqual(sorted(expected - set(en)), [])
        self.assertEqual(sorted(expected - set(ru)), [])

        texts_path = ROOT / '.loop' / 'texts.json'
        if texts_path.is_file():
            queued = json.loads(texts_path.read_text(encoding='utf-8'))
            cats = _catalogs()
            untranslated = {
                key for key in expected
                if any(key not in words[0] for code, words in cats.items() if code not in ('en', 'ru'))
            }
            self.assertEqual(sorted(untranslated - set(queued)), [])
            for key in expected & set(queued):
                self.assertEqual(queued[key]['en'], en[key], key)
                self.assertEqual(queued[key]['ru'], ru[key], key)

        for code, words in (('en', en), ('ru', ru)):
            for row in [*data['items'], *data.get('waiting', [])]:
                title = words[f"whatsNew.{row['id']}.title"].strip()
                text = words[f"whatsNew.{row['id']}.text"].strip()
                with self.subTest(lang=code, item=row['id']):
                    self.assertTrue(title)
                    self.assertTrue(text.endswith('.'), text)
                    self.assertNotIn('. ', text, text)
                    low = (title + ' ' + text).lower()
                    for word in FORBIDDEN_WORDS:
                        self.assertNotIn(word, low)
                    self.assertIsNone(re.search(r'\b(?:n48|new48|4\.8\.0)\b', low))

    def test_every_icon_and_target_exists(self):
        data = _load_data()
        icons = _known_icons()
        markup = _index_markup()
        sheets = set(re.findall(r'id="(ob-[\w-]+)"[^>]*data-ob-sheet', markup))
        ids = set(re.findall(r'id="([\w-]+)"', markup))
        tabs = set(re.findall(r'id="page-([\w-]+)"', markup))

        for row in [*data['items'], *data.get('waiting', [])]:
            with self.subTest(item=row['id']):
                self.assertIn(row['icon'], icons)
                self.assertIn(row['open']['tab'], tabs)

        for row in data['items']:
            place = row['open'].get('place', '')
            focus = row['open'].get('focus', '')
            with self.subTest(active=row['id'], place=place, focus=focus):
                if place.startswith('ob='):
                    target_id = 'ob-' + place[3:]
                    self.assertTrue(target_id in sheets or target_id in ids, target_id)
                elif place:
                    self.assertTrue(place in ids or place in DYNAMIC_IDS, place)
                if focus:
                    self.assertTrue(focus in ids or focus in DYNAMIC_IDS, focus)

    def test_no_single_word_is_too_wide_for_390px_card(self):
        data = _load_data()
        en = _dict_entries('en')
        ru = _dict_entries('ru')
        catalogs = _catalogs()
        for code, words in (('en', en), ('ru', ru), ('de', catalogs['de'][0]), ('my', catalogs['my'][0])):
            for row in data['items']:
                for part in ('title', 'text'):
                    value = words.get(f"whatsNew.{row['id']}.{part}", en[f"whatsNew.{row['id']}.{part}"])
                    for word in value.split():
                        with self.subTest(lang=code, item=row['id'], part=part, word=word):
                            self.assertLessEqual(len(word), 34, (code, row['id'], word))

    def test_asset_is_served_and_packaged_and_dialog_uses_gh_look(self):
        self.assertEqual(assets.UI_ASSETS['/whats-new.json'], (DATA_PATH, 'application/json'))
        self.assertIn('"data/whats-new.json"', (ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        self.assertIn('class="gh-dialog wn-dialog"', HTML)
        self.assertIn('id="wn-all"', HTML)
        self.assertIn('id="wn-tell"', HTML)
        self.assertIn('.wn-card', CSS)
        self.assertIn('localStorage', SCRIPT)
        # github.js stays free of localStorage (enforced by test_project_desk.py).
        gh_script = (ROOT / 'frontend' / 'app' / 'github.js').read_text(encoding='utf-8')
        self.assertNotIn('localStorage', gh_script)


if __name__ == '__main__':
    unittest.main()
