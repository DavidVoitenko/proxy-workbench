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
NEW_PACKS = set('fa ar hi id vi ko ur bn uz kk az my'.split())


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

    def test_wheel_and_frozen_builds_ship_all_lazy_packs(self):
        packages = run_path(str(ROOT / 'packaging' / 'package_files.py'))
        expected = {f'proxy_workbench/ui/i18n/{code}.js' for code in ALL_24 - {'en', 'ru'}}
        for kind in ('data_files', 'frozen_files'):
            files = packages[kind]()
            self.assertEqual({name for name in files if name.startswith('proxy_workbench/ui/i18n/')}, expected)
            self.assertTrue(all(files[name].is_file() for name in expected))

    def test_connect_matches_hint_and_other_buttons(self):
        for code, label in [('az', 'Qoşul'), ('kk', 'Қосылу')]:
            pack, _ = COVERAGE['read_pack'](UI / 'i18n' / f'{code}.js', code)
            for key in ('alltools.g.connect', 'workspace.unblock.connect', 'workspace.unblock.entry.b.connect',
                        'workspace.unblock.check.connect', 'workspace.familySteps.connect'):
                self.assertEqual(pack[key], label, (code, key))
            self.assertIn(label, pack['workspace.unblock.home.helloHint'])
            self.assertIn(label, pack['workspace.unblock.keyReady'])

    def test_translations_keep_connection_details_and_consent_prompts(self):
        catalog = COVERAGE['catalogs'](UI)
        english = catalog['en'][0]
        for code, (pack, _) in catalog.items():
            with self.subTest(language=code):
                for key, details in {
                    'workspace.unblock.tvinstall.ip': ('5555',),
                    'workspace.unblock.tvinstall.empty': ('5555',),
                    'workspace.unblock.tvinstall.download': ('GitHub', 'SHA-256'),
                    'workspace.unblock.winhot.on': ('1.1.1.1', '1.0.0.1'),
                    'workspace.unblock.winhot.wait': ('Windows',),
                    'workspace.gameUi.mc.hint': ('Minecraft',),
                }.items():
                    for detail in details:
                        self.assertIn(detail, pack[key], key)
                if code != 'en':
                    for key in ('pageCountries.ext.ownerDirect', 'workspace.unblock.family.local',
                                'workspace.gameUi.ping.agree', 'workspace.gameUi.mc.agree'):
                        self.assertNotEqual(pack[key], english[key], key)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_focus_follows_narrow_layout_without_covering_the_connection_label(self):
        kit = ws.js_slice('function createFocusRing(', '\nreturn {\n  DUR, EASE_POINTS')
        ws.node_ok(kit + r"""
const assert = require('node:assert/strict');
const events = {};
let edge;
const context = new Proxy({
  clearRect() { edge = null; },
  moveTo(x) { edge = x; }
}, {get: (obj, key) => obj[key] || (() => {})});
const window = {innerWidth: 1440, innerHeight: 900, addEventListener(k, fn) { events[k] = fn; }};
const document = {
  documentElement: {classList: {add() {}}, contains: () => true},
  body: {appendChild() {}},
  createElement: () => ({setAttribute() {}, getContext: () => context}),
  addEventListener: window.addEventListener
};
const isReducedMotion = () => true, clamp = x => x;
const getComputedStyle = () => ({borderRadius: '4px', getPropertyValue: () => ''});
class HTMLElement {
  constructor(lens) { this.classList = {contains: name => lens && name === 'pw-lens'}; }
  getBoundingClientRect() { return {left: window.innerWidth - 100, top: 5, width: 80, height: 40}; }
}
createFocusRing(document, {alwaysShow: true});
events.focusin({target: new HTMLElement(false)});
assert.ok(edge > 390);
window.innerWidth = 390;
events.resize();
assert.ok(edge > 0 && edge < 390);
events.focusin({target: new HTMLElement(true)});
assert.equal(edge, null);
""")
        self.assertIn('.pw-lens:focus-visible::after', (UI / 'style.css').read_text(encoding='utf-8'))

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
            "const mode = {}, goal = {};\n"
            "const $ = id => ({'workspace-mode': mode, 'start-guide': {querySelector: () => goal}})[id];\n"
            "function renderLang() { applyLangDirection(lang); }\n"
            "function renderState() {} function renderLiveFeedItems() {}\n"
            "const resultState = {}; const resultData = null; const detailRow = null; const markEditor = null; const resultBusy = false; const state = {};\n"
            + messages_slice + '\n'
            + rtl_js + '\n'
            + langs_slice + '\n'
            + t_slice + '\n'
            + failure_slice + '\n'
            + menu_js + '\n'
            + packed_fa + '\n'
            + r"""
for (const [format, input] of [['grouped', {nav: {scan:'Scan'}}], ['flat', {'nav.scan':'Scan'}],
                               ['columns', [['nav scan'], ['Scan']]]]) {
  assert.equal(flattenLangPack(input, format)['nav.scan'], 'Scan');
}
for (const bad of [[['a b'], []], [['a b'], ['x','y']], [['a b b'], ['x','y']], [['x'], ['v']], [['a b'], [5]]]) {
  assert.equal(flattenLangPack(bad, 'columns'), null);
}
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
  const native = window.__PW_LANGS.fa;
  native['shell.modeAdvanced'] = 'پیشرفته';
  native['workspace.unblock.first.title'] = 'چه کاری می‌خواهید انجام دهید؟';
  mode.textContent = 'Advanced mode';
  goal.textContent = messages.en['workspace.unblock.first.title'];
  repaintLanguage();
  assert.equal(mode.title, native['shell.modeAdvanced']);
  assert.equal(mode.textContent, mode.title);
  assert.equal(goal.textContent, native['workspace.unblock.first.title']);
  lang = 'ru';
  mode.textContent = 'Расширенный режим';
  goal.textContent = 'С чего начать?';
  repaintLanguage();
  assert.equal(mode.textContent, 'Расширенный режим');
  assert.equal(goal.textContent, 'С чего начать?');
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
            'html[dir="rtl"] .ob-promo img',
            '.shell-setting-chev',
            '.ob-country-open svg',
            'translate: -30% -50%',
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
            (ui / 'i18n' / 'ar.js').write_text(
                SPLIT['render_plain']('ar', {'lang.currentName': 'العربية'}), encoding='utf-8')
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

    def test_updating_a_full_pack_preserves_identical_units_and_names(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            # Exercise a complete pack even while translations for new English keys are pending.
            en = COVERAGE['catalogs'](ui)['en'][0]
            target = ui / 'i18n' / 'ar.js'
            original, duplicates = COVERAGE['read_pack'](target, 'ar')
            self.assertFalse(duplicates)
            complete = {**en, **original}
            target.write_text(SPLIT['render_compressed']('ar', complete), encoding='utf-8')
            chunk = Path(folder) / 'update.json'
            chunk.write_text('{"nav.scan": "فحص"}', encoding='utf-8')
            self.assertEqual(SPLIT['main'](['assemble', 'ar', str(chunk), '--ui', str(ui)]), 0)
            pack, duplicates = COVERAGE['read_pack'](ui / 'i18n' / 'ar.js', 'ar')
            self.assertFalse(duplicates)
            self.assertEqual(pack['nav.scan'], 'فحص')
            self.assertEqual(pack.keys(), COVERAGE['catalogs'](ui)['en'][0].keys())
            self.assertEqual(pack, {**complete, 'nav.scan': 'فحص'})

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
        # Use the actual twelve packs, including identical labels, instead of extrapolating.
        shipped = [(UI / 'i18n' / f'{code}.js').read_bytes() for code in NEW_PACKS]
        self.assertTrue(all(b"enc: 'deflate-raw+base64'" in pack for pack in shipped))
        self.assertLessEqual(sum(map(len, shipped)), 4 * 1024 * 1024)
        self.assertEqual(SPLIT['main'](['size-report', '--ui', str(UI)]), 0)
        self.assertEqual(SPLIT['main'](['size-report', '--ui', str(UI), '--limit-mb', '1']), 1)
