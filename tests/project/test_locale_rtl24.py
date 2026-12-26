"""Tests for the 24-language UI registry, RTL direction, lazy packed loader, and i18n_split.py."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import tempfile
import unittest

from tests.support import web_support as ws


ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'
COVERAGE = run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))
SPLIT = run_path(str(ROOT / 'packaging' / 'i18n_split.py'))
ALL_24 = set('en ru uk de es fr pt it pl tr zh ja fa ar hi id vi ko ur bn uz kk az my'.split())
RTL_3 = {'fa', 'ar', 'ur'}


class LocaleRegistry24Tests(unittest.TestCase):
    def test_app_js_declares_24_languages_with_rtl_on_fa_ar_ur(self):
        script = (UI / 'app.js').read_text(encoding='utf-8')
        block = re.search(r'const LANGS = \[(.*?)\];', script, re.S)
        self.assertIsNotNone(block)
        entries = re.findall(r'\{([^}]*)\}', block[1])
        self.assertEqual(len(entries), 24)
        codes = []
        rtl = set()
        for entry in entries:
            code = re.search(r"code:\s*'([a-z]+)'", entry)[1]
            codes.append(code)
            if re.search(r"dir:\s*'rtl'", entry):
                rtl.add(code)
        self.assertEqual(set(codes), ALL_24)
        self.assertEqual(rtl, RTL_3)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_resolution_direction_fallback_and_packed_loader_in_node(self):
        app_js = (UI / 'app.js').read_text(encoding='utf-8')
        rtl_js = (ROOT / 'frontend' / 'app' / 'rtl-locales.js').read_text(encoding='utf-8')
        menu_js = (UI / 'language-menu.js').read_text(encoding='utf-8')
        langs_slice = ws.js_slice('const LANGS = [', 'function bindLangMenu(', app_js)
        messages_slice = ws.js_slice('const messages = {', '// Built-in languages live', app_js)
        t_slice = ws.js_slice('function t(key, values={})', 'function uiLabel(', app_js)
        failure_slice = ws.js_slice('function failureText(code', 'function failureDescription(', app_js)
        packed_fa = SPLIT['render_compressed']('fa', {
            'lang.currentName': 'فارسی',
            'nav.scan': 'بررسی',
            'shell.blank': '   ',
            'sidebar.data': 'داده‌ها<br>محلی',
        })
        script = (
            "const assert = require('node:assert/strict');\n"
            "const LANG_KEY = 'proxy-workbench-lang';\n"
            "const window = {__PW_LANGS: {}, __PW_LANGS_PACKED: {}};\n"
            "const document = {documentElement: {lang: 'en', dir: 'ltr'}};\n"
            "let stored = null;\n"
            "const localStorage = {getItem: () => stored, setItem: (_, v) => { stored = v; }};\n"
            "let navigator = {language: 'en-US', languages: ['en-US']};\n"
            "const $ = () => null;\n"
            "const resultState = {}; const resultData = null; const detailRow = null; const markEditor = null; const resultBusy = false; const state = {};\n"
            + messages_slice + '\n'
            + rtl_js + '\n'
            + langs_slice + '\n'
            + t_slice + '\n'
            + failure_slice + '\n'
            + menu_js + '\n'
            + packed_fa + '\n'
            + r"""
assert.equal(resolveLangCode('fa-IR'), 'fa');
assert.equal(resolveLangCode('ar_SA'), 'ar');
assert.equal(resolveLangCode('hi-IN'), 'hi');
assert.equal(resolveLangCode('ur-PK'), 'ur');
assert.equal(resolveLangCode('in-ID'), 'id');
assert.equal(resolveLangCode('prs-AF'), 'fa');
assert.equal(resolveLangCode('uz-Latn-UZ'), 'uz');
assert.equal(resolveLangCode('zh-CN'), 'zh');
assert.equal(resolveLangCode('xx-YY'), '');
assert.equal(resolveLangCode('constructor'), '');

stored = null;
navigator = {language: 'fa-IR', languages: ['fa-IR', 'en']};
assert.equal(initialLang(), 'fa');
navigator = {language: 'in-ID', languages: ['in-ID']};
assert.equal(initialLang(), 'id');
navigator = {language: 'xx-YY', languages: ['xx-YY']};
assert.equal(initialLang(), 'en');
stored = 'hi-IN';
assert.equal(initialLang(), 'hi');

for (const rtlCode of ['fa', 'ar', 'ur']) {
  applyLangDirection(rtlCode);
  assert.equal(document.documentElement.lang, rtlCode);
  assert.equal(document.documentElement.dir, 'rtl');
}
for (const ltrCode of ['en', 'ru', 'hi', 'ko', 'bn', 'my']) {
  applyLangDirection(ltrCode);
  assert.equal(document.documentElement.lang, ltrCode);
  assert.equal(document.documentElement.dir, 'ltr');
}

(async () => {
  const ok = await decodeLangPack('fa');
  assert.equal(ok, true);
  assert.equal(window.__PW_LANGS_PACKED.fa, undefined);
  lang = 'fa';
  assert.equal(t('nav.scan'), 'بررسی');
  assert.equal(t('lang.currentName'), 'فارسی');
  assert.equal(langDisplayName('fa'), 'فارسی');
  assert.equal(langDisplayName('ar'), 'العربية');
  // Missing and whitespace entries fall back to English.
  assert.equal(t('nav.results'), messages.en['nav.results']);
  assert.equal(t('shell.blank'), messages.en['shell.blank'] ?? 'shell.blank');
  assert.equal(failureText('DNS_ERROR', 'title'), messages.en['workspace.failure.DNS_ERROR.title']);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        )
        ws.node_ok(script)

    def test_style_and_bootstrap_include_rtl_fonts_mirrors_and_bidi_isolation(self):
        css = (UI / 'style.css').read_text(encoding='utf-8')
        for marker in (
            ':root:lang(fa)',
            ':root:lang(ur)',
            ':root:lang(hi)',
            ':root:lang(bn)',
            ':root:lang(ko)',
            ':root:lang(my)',
            'letter-spacing: 0 !important',
            'html[dir="rtl"] aside.sidebar',
            'calc(-1 * var(--tab-offset, 0%))',
            'unicode-bidi: isolate',
            'transform: scaleX(-1)',
            'background-position: left 14px center !important',
        ):
            self.assertIn(marker, css)
        boot = (UI / 'bootstrap.js').read_text(encoding='utf-8')
        self.assertIn("document.documentElement.dir = 'rtl'", boot)


class I18nSplitToolTests(unittest.TestCase):
    def _copy_ui(self, folder):
        copy = Path(folder) / 'ui'
        copy.mkdir()
        shutil.copyfile(UI / 'app.js', copy / 'app.js')
        shutil.copytree(UI / 'i18n', copy / 'i18n')
        return copy

    def test_split_creates_chunks_of_500_with_en_and_ru(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            (ui / 'i18n' / 'ar.js').write_text(
                '(function () {\n'
                '  const dict = {\n'
                '    "lang.currentName": "العربية",\n'
                '  };\n'
                '  (window.__PW_LANGS = window.__PW_LANGS || {}).ar = dict;\n'
                '})();\n',
                encoding='utf-8',
            )
            out = Path(folder) / 'chunks'
            rc = SPLIT['main'](['split', 'ar', '--out-dir', str(out), '--chunk-size', '500', '--ui', str(ui)])
            self.assertEqual(rc, 0)
            manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['language'], 'ar')
            self.assertEqual(manifest['chunk_size'], 500)
            self.assertEqual(manifest['existing_keys'], 1)
            self.assertGreater(len(manifest['chunks']), 20)
            first = json.loads((out / 'chunk-001.json').read_text(encoding='utf-8'))
            self.assertEqual(len(first), 500)
            sample = next(iter(first.values()))
            self.assertEqual(set(sample), {'en', 'ru'})
            self.assertTrue(sample['en'])

    def test_assemble_dedupes_english_and_roundtrips_compressed(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            chunk = Path(folder) / 'ar-part.json'
            en = COVERAGE['catalogs'](ui)['en'][0]
            chunk.write_text(json.dumps({
                'nav.scan': {'en': en['nav.scan'], 'ru': 'Проверка', 'translation': 'فحص'},
                'nav.results': en['nav.results'],  # identical to English -> omitted
                'sidebar.data': 'البيانات والنتائج<br>في المجلد المحلي.',
                'shell.checkedOf': 'تم فحص {done} من {total}',
            }, ensure_ascii=False), encoding='utf-8')
            rc = SPLIT['main'](['assemble', 'ar', str(chunk), '--format', 'compressed', '--ui', str(ui)])
            self.assertEqual(rc, 0)
            text = (ui / 'i18n' / 'ar.js').read_text(encoding='utf-8')
            self.assertIn("enc: 'deflate-raw+base64'", text)
            parsed, dups = COVERAGE['read_pack'](ui / 'i18n' / 'ar.js', 'ar')
            self.assertEqual(dups, [])
            self.assertEqual(parsed['nav.scan'], 'فحص')
            self.assertEqual(parsed['lang.currentName'], 'العربية')
            self.assertNotIn('nav.results', parsed)
            self.assertEqual(parsed['sidebar.data'], 'البيانات والنتائج<br>في المجلد المحلي.')

    def test_assemble_rejects_bad_placeholders_html_length_bidi_and_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            bad_cases = [
                ('shell.checkedOf', 'تم فحص {wrong}'),
                ('nav.scan', '<script>alert(1)</script>'),
                ('sidebar.data', 'بدون وسم سطر'),
                ('nav.scan', 'x' * 500),
                ('nav.scan', '   '),
                ('nav.scan', 'bad\u202etext'),
                ('no.such.key', 'value'),
            ]
            for index, (key, value) in enumerate(bad_cases):
                with self.subTest(key=key, value=value[:25]):
                    chunk = Path(folder) / f'bad-{index}.json'
                    chunk.write_text(json.dumps({key: value}, ensure_ascii=False), encoding='utf-8')
                    self.assertEqual(SPLIT['main'](['assemble', 'ar', str(chunk), '--ui', str(ui)]), 1)
            target = Path(folder) / 'real.json'
            target.write_text('{"nav.scan": "فحص"}', encoding='utf-8')
            link = Path(folder) / 'link.json'
            os.symlink(target, link)
            self.assertEqual(SPLIT['main'](['assemble', 'ar', str(link), '--ui', str(ui)]), 2)

    def test_compressed_full_pack_size_fits_4mb_installer_budget(self):
        catalogs = COVERAGE['catalogs'](UI)
        en = catalogs['en'][0]
        sizes = []
        for code in ('de', 'es', 'fr', 'it', 'ja', 'pl', 'pt', 'tr', 'uk', 'zh'):
            entries = catalogs[code][0]
            diff = {k: v for k, v in entries.items() if k in en and v != en[k]}
            sizes.append(len(SPLIT['render_compressed'](code, diff).encode('utf-8')))
        projected_12 = 12 * sum(sizes) / len(sizes)
        # 12 full languages projected from all 10 shipped packs (incl. uk/ja/de) stay under 4 MiB.
        self.assertLessEqual(projected_12, 4 * 1024 * 1024)
        self.assertEqual(SPLIT['main'](['size-report', '--ui', str(UI)]), 0)
