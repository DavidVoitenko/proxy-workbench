"""Tests for the 24-language UI registry, RTL direction, lazy packed loader, and i18n_split.py."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
import tempfile
import unittest
import zlib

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
        expected = {f'proxy_workbench/ui/i18n/{code}.js' for code in ALL_24 - {'en', 'ru'} | {'keys'}}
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
  constructor(lens, heading = false) {
    this.heading = heading;
    this.classList = {contains: name => lens && name === 'pw-lens'};
  }
  closest(selector) { return this.heading && selector === '#page-unblock > .page-heading' ? this : null; }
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
events.focusin({target: new HTMLElement(false)});
assert.ok(edge > 0 && edge < 390);
events.focusin({target: new HTMLElement(false, true)});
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
            "const $ = () => null;\n"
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
                               ['columns', [['nav scan'], ['Scan']]], ['joined', ['nav scan', 'Scan']]]) {
  assert.equal(flattenLangPack(input, format)['nav.scan'], 'Scan');
}
for (const bad of [[['a b'], []], [['a b'], ['x','y']], [['a b b'], ['x','y']], [['x'], ['v']], [['a b'], [5]]]) {
  assert.equal(flattenLangPack(bad, 'columns'), null);
}
assert.deepEqual({...flattenLangPack(['a b c\x7fd e', '1\x7f2\x7f3'], 'joined')}, {'a.b':'1', 'a.c':'2', 'd.e':'3'});
for (const bad of [['a b', '1\x7f2'], ['a b c', '1'], ['a', '1'], ['a b'], ['a b', 5], 'a b']) {
  assert.equal(flattenLangPack(bad, 'joined'), null);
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
  // The widgets paint themselves at this event. Nothing looks for English words in the page afterwards.
  let painted = 0;
  document.dispatchEvent = event => { painted += event.type === 'pwb:language'; };
  repaintLanguage();
  assert.equal(painted, 1);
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

    def test_compressed_packs_keep_their_keys_once_and_older_layouts_still_read(self):
        self.assertEqual(SPLIT['main'](['share', '--check', '--ui', str(UI)]), 0)
        ident, keys = COVERAGE['read_shared_keys'](UI / 'i18n')
        for code in NEW_PACKS:
            text = (UI / 'i18n' / f'{code}.js').read_text(encoding='utf-8')
            self.assertIn("format: 'shared',", text)
            self.assertIn(f"keys: '{ident}',", text)
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            farsi, _ = COVERAGE['read_pack'](ui / 'i18n' / 'fa.js', 'fa')
            # The previous layout with its own keys reads beside the shared ones, and `share` moves it over.
            (ui / 'i18n' / 'fa.js').write_text(SPLIT['render_compressed']('fa', farsi), encoding='utf-8')
            self.assertEqual(COVERAGE['read_pack'](ui / 'i18n' / 'fa.js', 'fa'), (farsi, []))
            self.assertEqual(SPLIT['main'](['share', '--check', '--ui', str(ui)]), 1)
            self.assertEqual(SPLIT['main'](['share', '--ui', str(ui)]), 0)
            self.assertIn("format: 'shared',", (ui / 'i18n' / 'fa.js').read_text(encoding='utf-8'))
            self.assertEqual(COVERAGE['read_pack'](ui / 'i18n' / 'fa.js', 'fa'), (farsi, []))
            self.assertEqual((ui / 'i18n' / 'keys.js').read_bytes(), (UI / 'i18n' / 'keys.js').read_bytes())
            # Keys outside the shared list and empty texts keep columns of their own.
            entries = {'nav.scan': 'فحص', 'lang.currentName': 'العربية', 'only.here': 'خاص', 'shell.blank': ''}
            (ui / 'i18n' / 'ar.js').write_text(SPLIT['render_shared']('ar', entries, ident, keys), encoding='utf-8')
            self.assertEqual(COVERAGE['read_pack'](ui / 'i18n' / 'ar.js', 'ar'), (entries, []))
            # A pack reads only with the very keys it was written for.
            other, _, _ = SPLIT['render_keys'](['nav.scan', 'lang.currentName'])
            (ui / 'i18n' / 'keys.js').write_text(other, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'keys.js'):
                COVERAGE['read_pack'](ui / 'i18n' / 'ar.js', 'ar')
            (ui / 'i18n' / 'keys.js').write_text(re.sub(r"id: '[0-9a-f]{16}'", "id: '0123456789abcdef'", other), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'keys.js'):
                COVERAGE['read_shared_keys'](ui / 'i18n')
            (ui / 'i18n' / 'keys.js').unlink()
            with self.assertRaisesRegex(ValueError, 'keys.js'):
                COVERAGE['read_pack'](ui / 'i18n' / 'ar.js', 'ar')

    def test_another_build_of_zlib_does_not_make_a_pack_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = self._copy_ui(folder)
            for name in ('fa', 'keys'):
                path = ui / 'i18n' / f'{name}.js'
                text = path.read_text(encoding='utf-8')
                data = re.search(r"data: '([^']+)'", text)[1]
                packer = zlib.compressobj(1, zlib.DEFLATED, -15)
                other = packer.compress(COVERAGE['inflate'](data, name).encode('utf-8')) + packer.flush()
                self.assertNotEqual(base64.b64encode(other).decode('ascii'), data)
                path.write_text(text.replace(data, base64.b64encode(other).decode('ascii')), encoding='utf-8')
            self.assertEqual(SPLIT['main'](['share', '--check', '--ui', str(ui)]), 0)
            path.write_text(text.replace(data, data[:-8]), encoding='utf-8')
            self.assertEqual(SPLIT['main'](['share', '--check', '--ui', str(ui)]), 2)

    @unittest.skipUnless(shutil.which('git'), 'git is required')
    def test_an_unfinished_merge_joins_the_packs_of_both_sides_key_by_key(self):
        def git(*args, code=0):
            done = subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.org', '-c', 'commit.gpgsign=false',
                                   '-c', 'core.autocrlf=false', *args], cwd=folder, capture_output=True, text=True)
            self.assertEqual(done.returncode, code, done.stdout + done.stderr)

        def write(shared, packs):
            keys = set().union(*packs.values())
            text, ident, ordered = SPLIT['render_keys'](keys)
            if shared:
                (packs_dir / 'keys.js').write_text(text, encoding='utf-8')
            for code, entries in packs.items():
                (packs_dir / f'{code}.js').write_text(SPLIT['render_shared'](code, entries, ident, ordered) if shared
                                                      else SPLIT['render_compressed'](code, entries), encoding='utf-8')
            git('add', '-A')
            git('commit', '-q', '-m', 'packs')

        old = {'a.one': '1', 'a.two': '2', 'a.gone': 'x'}
        with tempfile.TemporaryDirectory() as folder:
            packs_dir = Path(folder) / 'ui' / 'i18n'
            packs_dir.mkdir(parents=True)
            git('init', '-q', '-b', 'main')
            write(False, {'fa': old, 'ar': old})
            git('checkout', '-q', '-b', 'side')              # Still the layout with its own keys.
            write(False, {'fa': {**old, 'b.side': 'S', 'a.two': '2s'}, 'ar': {'a.one': '1', 'a.two': '2', 'b.side': 'S'}})
            git('checkout', '-q', 'main')
            write(True, {'fa': {**old, 'b.main': 'M'}, 'ar': {**old, 'b.main': 'M'}})
            git('merge', '-q', 'side', code=1)
            ui = packs_dir.parent
            self.assertEqual(SPLIT['main'](['share', '--merge', '--ui', str(ui)]), 0)
            self.assertEqual(COVERAGE['read_pack'](packs_dir / 'fa.js', 'fa')[0],
                             {**old, 'a.two': '2s', 'b.main': 'M', 'b.side': 'S'})
            self.assertEqual(COVERAGE['read_pack'](packs_dir / 'ar.js', 'ar')[0],
                             {'a.one': '1', 'a.two': '2', 'b.main': 'M', 'b.side': 'S'})
            git('add', '-A')
            git('commit', '-q', '-m', 'merged')
            # Both sides have keys.js now, each with other keys, and one text differs.
            git('checkout', '-q', '-b', 'next')
            write(True, {'fa': {'a.one': 'theirs', 'c.next': 'N'}, 'ar': {'a.one': '1', 'c.next': 'N'}})
            git('checkout', '-q', 'main')
            write(True, {'fa': {'a.one': 'ours', 'c.main': 'M'}, 'ar': {'a.one': '1', 'c.main': 'M'}})
            git('merge', '-q', 'next', code=1)
            before = (packs_dir / 'fa.js').read_bytes()
            self.assertEqual(SPLIT['main'](['share', '--merge', '--ui', str(ui)]), 2)
            self.assertEqual((packs_dir / 'fa.js').read_bytes(), before)
            for side in ('ours', 'theirs'):
                self.assertEqual(SPLIT['main'](['share', '--merge', '--prefer', side, '--ui', str(ui)]), 0)
                self.assertEqual(COVERAGE['read_pack'](packs_dir / 'fa.js', 'fa')[0], {'a.one': side, 'c.main': 'M', 'c.next': 'N'})
            self.assertEqual(COVERAGE['read_shared_keys'](packs_dir)[1], ['a.one', 'c.main', 'c.next'])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_shared_keys_decode_in_node_and_a_pack_refuses_other_keys(self):
        decoder = ws.js_slice('function flattenLangPack(', 'function ensureLangPack(',
                              (UI / 'language-menu.js').read_text(encoding='utf-8'))
        ident, keys = COVERAGE['read_shared_keys'](UI / 'i18n')
        farsi, _ = COVERAGE['read_pack'](UI / 'i18n' / 'fa.js', 'fa')
        own = {'nav.scan': 'فحص', 'only.here': 'خاص', 'shell.blank': ''}
        _, other_id, other_keys = SPLIT['render_keys'](['nav.scan', 'nav.results'])
        ws.node_ok(
            "const assert = require('node:assert/strict');\n"
            "const window = {__PW_LANGS: {}, __PW_LANGS_PACKED: {}};\n"
            + decoder
            + (UI / 'i18n' / 'keys.js').read_text(encoding='utf-8')
            + (UI / 'i18n' / 'fa.js').read_text(encoding='utf-8')
            + SPLIT['render_shared']('ar', own, ident, keys)
            + SPLIT['render_shared']('ur', {'nav.scan': 'جانچ'}, other_id, other_keys)
            + f'const FARSI = {json.dumps(farsi, ensure_ascii=False)};\nconst OWN = {json.dumps(own, ensure_ascii=False)};\n'
            + r"""
(async () => {
  assert.equal(await decodeLangPack('fa'), true);
  assert.deepEqual({...window.__PW_LANGS.fa}, FARSI);
  assert.equal(await decodeLangPack('ar'), true);
  assert.deepEqual({...window.__PW_LANGS.ar}, OWN);
  // Its keys never came: the pack stays unread and the page keeps English.
  assert.equal(await decodeLangPack('ur'), false);
  assert.equal(window.__PW_LANGS.ur, undefined);
  assert.equal(unshareLangPack(['a\x7fb', '', ''], ['x']), null);
  assert.equal(unshareLangPack(['a', '', 'stray'], ['x']), null);
  assert.equal(unshareLangPack(['a', 'p x', 'b'], ['p.x']), null);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_the_keys_load_once_and_only_for_compressed_packs(self):
        loader = ws.js_slice('function flattenLangPack(', 'async function setLang(', (UI / 'language-menu.js').read_text(encoding='utf-8'))
        plain = json.loads(re.search(r'const PLAIN_LANG_PACKS = (\[.*?\]);', loader)[1].replace("'", '"'))
        self.assertEqual(set(plain), ALL_24 - NEW_PACKS - {'en', 'ru'})
        packs = {f'/i18n/{code}.js': (UI / 'i18n' / f'{code}.js').read_text(encoding='utf-8') for code in ('fa', 'ar', 'keys')}
        packs['/i18n/de.js'] = "window.__PW_LANGS.de = {'nav.scan': 'Prüfen'};"
        ident, _ = COVERAGE['read_shared_keys'](UI / 'i18n')
        old, _, _ = SPLIT['render_keys'](['nav.scan'])
        ws.node_ok(
            "const assert = require('node:assert/strict');\n"
            + f'const FILES = {json.dumps(packs, ensure_ascii=False)}, ID = {json.dumps(ident)}, OLD = {json.dumps(old)};\n'
            + 'const PAGE = ' + json.dumps(loader, ensure_ascii=False) + ';\n'
            + r"""
// A page whose scripts come from FILES; `broken` maps an address to nothing (it fails) or to another text.
function open(broken = {}) {
  const asked = [], window = {__PW_LANGS: {}};
  const document = {
    querySelector: selector => null,
    createElement: () => ({dataset: {}, on: {}, addEventListener(name, fn) { this.on[name] = fn; }, remove() {}}),
    head: {appendChild(el) {
      asked.push(el.src);
      setTimeout(() => {
        const text = el.src in broken ? broken[el.src] : FILES[el.src.split('?')[0]];
        if (text) new Function('window', text)(window);
        el.on[text ? 'load' : 'error']();
      });
    }},
  };
  const langDict = code => window.__PW_LANGS[code] || null;
  const ensure = new Function('window', 'document', 'langDict', PAGE + '\nreturn ensureLangPack;')(window, document, langDict);
  return {asked, window, ensure, broken};
}
(async () => {
  let page = open();
  assert.equal(await page.ensure('de'), true);
  assert.deepEqual(page.asked, ['/i18n/de.js']);
  assert.deepEqual(await Promise.all([page.ensure('fa'), page.ensure('ar')]), [true, true]);
  assert.equal(await page.ensure('fa'), true);
  assert.deepEqual(page.asked.sort(), ['/i18n/ar.js', '/i18n/de.js', '/i18n/fa.js', '/i18n/keys.js']);
  assert.ok(Object.keys(page.window.__PW_LANGS.ar).length > 10000);

  // Without its keys a pack is refused, so the page stays in English. The next try asks again.
  page = open({'/i18n/keys.js': '', ['/i18n/keys.js?' + ID]: ''});
  assert.equal(await page.ensure('fa'), false);
  assert.equal(page.window.__PW_LANGS.fa, undefined);
  delete page.broken['/i18n/keys.js'];
  assert.equal(await page.ensure('fa'), true);

  // The keys of an older version: one more request for the right ones.
  page = open({'/i18n/keys.js': OLD});
  assert.equal(await page.ensure('fa'), true);
  assert.deepEqual(page.asked, ['/i18n/keys.js', '/i18n/fa.js', '/i18n/keys.js?' + ID]);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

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
        # Use the actual twelve packs, including identical labels, and the keys they share instead of extrapolating.
        shipped = [(UI / 'i18n' / f'{code}.js').read_bytes() for code in [*NEW_PACKS, 'keys']]
        self.assertTrue(all(b"enc: 'deflate-raw+base64'" in pack for pack in shipped))
        self.assertLessEqual(sum(map(len, shipped)), 4 * 1024 * 1024)
        self.assertEqual(SPLIT['main'](['size-report', '--ui', str(UI)]), 0)
        self.assertEqual(SPLIT['main'](['size-report', '--ui', str(UI), '--limit-mb', '1']), 1)
