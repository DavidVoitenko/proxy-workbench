"""Guard against hardcoded Russian/English strings in source-compare, compare, scan-presets, and SOURCE_COMPARE_SECTION."""
from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'
CYRILLIC_RE = re.compile(r'[\u0400-\u04FF]')


def _load_dict(code: str) -> dict[str, str]:
    text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
    entries: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^\s*'([^']+)':\s*(.+?),?\s*$", line)
        if not match:
            continue
        key, raw = match.group(1), match.group(2)
        if raw.startswith('"'):
            try:
                entries[key] = json.loads(raw)
                continue
            except ValueError:
                pass
        if raw.startswith("'") and raw.endswith("'"):
            entries[key] = raw[1:-1]
    return entries


class UiDictionariesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = _load_dict('en')
        cls.ru = _load_dict('ru')

    def test_no_cyrillic_or_inline_lang_maps_in_target_js(self):
        for name in ('source-compare.js', 'compare.js', 'scan-presets.js'):
            with self.subTest(file=name):
                text = (UI / name).read_text(encoding='utf-8')
                self.assertIsNone(CYRILLIC_RE.search(text), f'Cyrillic literal found in {name}')
                self.assertNotRegex(text, r"lang\s*===\s*['\"](?:ru|en)['\"]", f'Inline lang branch in {name}')
                self.assertNotRegex(text, r'const\s+labels\s*=\s*\{\s*en\s*:', f'Inline labels map in {name}')

    def test_source_compare_markup_has_no_cyrillic_and_uses_data_i18n(self):
        from proxy_workbench.web import assets
        section = assets.SOURCE_COMPARE_SECTION
        self.assertIsNone(CYRILLIC_RE.search(section))
        keys = re.findall(r'data-i18n="([^"]+)"', section)
        self.assertGreaterEqual(len(keys), 15)
        for key in keys:
            with self.subTest(key=key):
                self.assertIn(key, self.en)
                self.assertIn(key, self.ru)

    def test_both_languages_hold_the_same_keys_and_the_same_places_for_values(self):
        names = ('programExport.', 'openNetwork.', 'proxyCompare.', 'sourceCompare.', 'scanPresets.')
        keys = {key for key in self.en | self.ru if key.startswith(names)}
        self.assertGreater(len(keys), 90)
        for key in sorted(keys):
            with self.subTest(key=key):
                places = [sorted(re.findall(r'\{\w+\}', words.get(key, 'missing'))) for words in (self.en, self.ru)]
                self.assertEqual(*places)
                self.assertTrue(CYRILLIC_RE.search(self.ru[key]) or self.ru[key] == self.en[key])
                self.assertIsNone(CYRILLIC_RE.search(self.en[key]))

    def test_the_comparison_has_words_for_every_answer_of_the_server(self):
        from proxy_workbench.proxies.sources import desk
        for code in desk.BIAS_CODES:
            self.assertIn('sourceCompare.bias.' + code, self.en)
        for status in (desk.STATUS_MEASURED, desk.STATUS_NO_DATA, desk.STATUS_NOT_COLLECTED):
            self.assertIn('sourceCompare.status.' + status, self.en)
        # The sentences of the server are written in one language, so the page must not print them.
        text = (UI / 'source-compare.js').read_text(encoding='utf-8')
        for field in ('.detail)', 'r.notes', 'data.warnings', 'c.reason', 'suppliers.warnings'):
            self.assertNotIn(field, text)

    def test_every_word_of_the_menu_for_another_program_exists(self):
        for name in ('program-export.js', 'open-network.js'):
            text = (ROOT / 'frontend' / 'app' / name).read_text(encoding='utf-8')
            self.assertIsNone(CYRILLIC_RE.search(text))
            for key in set(re.findall(r"'((?:programExport|openNetwork|error|activity)\.\w+)'", text)):
                self.assertIn(key, self.en)

    def test_referenced_keys_in_js_exist_in_en_and_ru(self):
        sc_text = (UI / 'source-compare.js').read_text(encoding='utf-8')
        sc_keys = {'sourceCompare.' + k for k in re.findall(r"\btr\('([^']+)'", sc_text)}
        self.assertTrue(sc_keys)
        cmp_text = (UI / 'compare.js').read_text(encoding='utf-8')
        cmp_keys = {'proxyCompare.' + k for k in re.findall(r"\bword\('([^']+)'", cmp_text)}
        self.assertTrue(cmp_keys)
        sp_text = (UI / 'scan-presets.js').read_text(encoding='utf-8')
        sp_keys = set(re.findall(r"\bt\('([^']+)'", sp_text))
        self.assertTrue(sp_keys)
        for key in sorted(sc_keys | cmp_keys | sp_keys):
            with self.subTest(key=key):
                self.assertIn(key, self.en, f'Missing in en.mjs: {key}')
                self.assertIn(key, self.ru, f'Missing in ru.mjs: {key}')

    def test_no_post_export_command_ui_in_results(self):
        # Promised in #17: post-export command execution is NOT configured in the window.
        results_html = (ROOT / 'frontend' / 'index' / 'results.html').read_text(encoding='utf-8').lower()
        result_actions = ''.join((ROOT / 'frontend' / 'app' / name).read_text(encoding='utf-8').lower()
                                 for name in ('result-actions.js', 'program-export.js'))
        for forbidden in ('post-export', 'post_export', 'on-export', 'on_export', 'after-export', 'hook-command'):
            pattern = rf'(?<![a-z0-9]){re.escape(forbidden)}(?![a-z0-9])'
            self.assertIsNone(re.search(pattern, results_html), f'{forbidden} found in results.html')
            self.assertIsNone(re.search(pattern, result_actions), f'{forbidden} found in result-actions.js')


if __name__ == '__main__':
    unittest.main()
