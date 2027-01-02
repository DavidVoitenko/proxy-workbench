"""Offline built-in guides: pack integrity, parser safety, routes, laziness, and link helper."""
from __future__ import annotations

import json
import lzma
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.support import web_support

ROOT = Path(__file__).resolve().parents[2]
TOOL = runpy.run_path(str(ROOT / 'packaging' / 'guides_inside.py'))
GUIDES_DIR = ROOT / 'proxy_workbench' / 'guides'
UI = ROOT / 'proxy_workbench' / 'ui'


def _count_nodes(blocks, kind):
    total = 0
    for blk in blocks:
        if blk.get('t') == kind:
            total += 1
        elif kind == 'li' and blk.get('t') == 'list':
            for item in blk.get('items', ()):
                total += 1
                total += _count_nodes(item.get('blocks', ()), kind)
            continue
        if 'blocks' in blk:
            total += _count_nodes(blk['blocks'], kind)
        if 'items' in blk:
            for item in blk['items']:
                total += _count_nodes(item.get('blocks', ()), kind)
    return total


def _collect_anchors(blocks, out=None):
    if out is None:
        out = set()
    for blk in blocks:
        if blk.get('t') in ('h', 'anchor') and blk.get('id'):
            out.add(blk['id'])
        if 'in' in blk:
            for node in blk['in']:
                if node.get('t') == 'anchor' and node.get('id'):
                    out.add(node['id'])
        if 'blocks' in blk:
            _collect_anchors(blk['blocks'], out)
        if 'items' in blk:
            for item in blk['items']:
                for node in item.get('in', ()):
                    if node.get('t') == 'anchor' and node.get('id'):
                        out.add(node['id'])
                _collect_anchors(item.get('blocks', ()), out)
    return out


def _count_source_headings_and_items(text):
    """Count ATX headings and list items in Markdown source (outside fences & front matter)."""
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip() == '---':
        i = 1
        while i < len(lines) and lines[i].strip() != '---':
            i += 1
        i += 1
    headings = 0
    items = 0
    in_fence = False
    fence_char = ''
    fence_len = 0
    skip_section_depth = 0
    skip_div_depth = 0
    for raw in lines[i:]:
        s = raw.strip()
        if skip_section_depth:
            if re.match(r'^<section\b', s):
                skip_section_depth += 1
            elif s == '</section>':
                skip_section_depth -= 1
            continue
        if skip_div_depth:
            if re.match(r'^<div\b', s):
                skip_div_depth += 1
            elif s == '</div>':
                skip_div_depth -= 1
            continue
        fm = TOOL['FENCE_RE'].match(raw)
        if fm:
            if not in_fence:
                in_fence = True
                fence_char = fm.group('fence')[0]
                fence_len = len(fm.group('fence'))
            elif fm.group('fence')[0] == fence_char and len(fm.group('fence')) >= fence_len and not fm.group('info').strip():
                in_fence = False
            continue
        if in_fence:
            continue
        if TOOL['IPHONE_PICKER_OPEN_RE'].fullmatch(s):
            skip_section_depth = 1
            continue
        if TOOL['IPHONE_FALLBACK_OPEN_RE'].fullmatch(s):
            skip_div_depth = 1
            continue
        if TOOL['HEADING_RE'].match(s):
            headings += 1
        elif TOOL['UL_ITEM_RE'].match(raw) or TOOL['OL_ITEM_RE'].match(raw):
            items += 1
    return headings, items


class GuidesPackTests(unittest.TestCase):
    def test_packs_are_current(self):
        self.assertEqual(TOOL['main'](['--check']), 0, 'run: python packaging/guides_inside.py --write')

    def test_check_fails_when_a_source_guide_changes_without_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            docs = base / 'docs'
            out = base / 'guides'
            (docs / 'start').mkdir(parents=True)
            (docs / 'program').mkdir(parents=True)
            shutil.copy2(ROOT / 'docs' / '_config.yml', docs / '_config.yml')
            for name in TOOL['NAMES']:
                src = TOOL['source_path'](name, 'en', ROOT / 'docs')
                dst = TOOL['source_path'](name, 'en', docs)
                shutil.copy2(src, dst)
            # Only test with en pack by patching LANGS.
            orig_langs = TOOL['LANGS']
            try:
                TOOL['build_packs'].__globals__['LANGS'] = ('en',)
                code, _ = TOOL['run'](write=True, docs=docs, out_dir=out)
                self.assertEqual(code, 0)
                code, issues = TOOL['run'](write=False, docs=docs, out_dir=out)
                self.assertEqual((code, issues), (0, []))
                target = TOOL['source_path']('hotel-wifi', 'en', docs)
                target.write_text(target.read_text(encoding='utf-8') + '\nExtra sentence.\n', encoding='utf-8')
                code, issues = TOOL['run'](write=False, docs=docs, out_dir=out)
                self.assertEqual(code, 1)
                self.assertEqual(issues, ['stale en.xz'])
            finally:
                TOOL['build_packs'].__globals__['LANGS'] = orig_langs

    def test_repeatable_build_matches_on_disk_and_frontend_list(self):
        guide_link_js = (ROOT / 'frontend' / 'app' / 'guide-link.js').read_text(encoding='utf-8')
        js_names = re.findall(r"'((?:program/)?[a-z0-9-]+)'", guide_link_js.split('const PACKED_GUIDES = new Set([', 1)[1].split(']);', 1)[0])
        self.assertEqual(set(js_names), set(TOOL['NAMES']))
        self.assertEqual(len(js_names), len(TOOL['NAMES']))
        # Check deterministic encoding on a sample guide pack.
        raw_en = json.loads(lzma.decompress((GUIDES_DIR / 'en.xz').read_bytes()).decode('utf-8'))
        self.assertEqual(TOOL['encode_pack'](raw_en), TOOL['encode_pack'](raw_en))
        self.assertEqual(TOOL['encode_pack'](raw_en), (GUIDES_DIR / 'en.xz').read_bytes())

    def test_every_guide_in_every_language_matches_markdown_counts_and_anchors(self):
        for lang in TOOL['LANGS']:
            pack_path = GUIDES_DIR / f'{lang}.xz'
            self.assertTrue(pack_path.is_file(), pack_path)
            pack = json.loads(lzma.decompress(pack_path.read_bytes()).decode('utf-8'))
            self.assertGreaterEqual(len(pack), 40, lang)
            for name, doc in pack.items():
                with self.subTest(lang=lang, guide=name):
                    self.assertTrue(doc['title'].strip())
                    self.assertTrue(doc['blocks'])
                    src = TOOL['source_path'](name, lang).read_text(encoding='utf-8')
                    src_h, src_li = _count_source_headings_and_items(src)
                    self.assertEqual(_count_nodes(doc['blocks'], 'h'), src_h)
                    self.assertEqual(_count_nodes(doc['blocks'], 'li'), src_li)
                    self.assertLessEqual(_count_nodes(doc['blocks'], 'pictures'), 1)

        # Every anchor that the program itself points to must exist.
        help_tree = (ROOT / 'frontend' / 'app' / 'help-tree-data.js').read_text(encoding='utf-8')
        en_pack = json.loads(lzma.decompress((GUIDES_DIR / 'en.xz').read_bytes()).decode('utf-8'))
        ru_pack = json.loads(lzma.decompress((GUIDES_DIR / 'ru.xz').read_bytes()).decode('utf-8'))
        self.assertIn('program/everyday-help', en_pack)
        self.assertIn('program/when-something-breaks', en_pack)
        self.assertIn('program/everyday-help', ru_pack)
        self.assertIn('program/when-something-breaks', ru_pack)
        for anchor in ('tree', 'computer', 'android', 'iphone', 'tv', 'not-yet', 'health'):
            self.assertIn(anchor, _collect_anchors(en_pack['it-does-not-work']['blocks']))
        self.assertIn('read-the-guides-without-internet', _collect_anchors(en_pack['without-internet']['blocks']))
        self.assertIn('читать-инструкции-без-интернета', _collect_anchors(ru_pack['without-internet']['blocks']))
        self.assertIn('hotel-wifi', help_tree)

    def test_hostile_markdown_rejected_strict_and_text_only_lenient(self):
        hostile = (
            '# Test\n\n'
            '<script>alert(1)</script>\n\n'
            'See [bad](javascript:alert(1)) and [quote](https://example.com/"onclick="x).\n\n'
            'Also <iframe src="https://evil.example"></iframe> inside.\n'
        )
        with self.assertRaisesRegex(TOOL['ParseError'], r'hostile\.md:3:'):
            TOOL['parse_markdown'](hostile, path='hostile.md', strict=True)
        with self.assertRaisesRegex(TOOL['ParseError'], r'hostile\.md:5:'):
            TOOL['parse_markdown']('# T\n\n\n\n[x](javascript:alert(1))\n', path='hostile.md', strict=True)
        with self.assertRaisesRegex(TOOL['ParseError'], r'hostile\.md:2:'):
            TOOL['parse_markdown']('# T\n[x](https://example.com/"bad)\n', path='hostile.md', strict=True)

        parsed = TOOL['parse_markdown'](hostile, path='hostile.md', strict=False)
        dumped = json.dumps(parsed, ensure_ascii=False)
        self.assertNotIn('"t": "link"', dumped)
        self.assertIn('alert(1)', dumped)
        self.assertIn('bad', dumped)
        self.assertIn('quote', dumped)

    def test_reader_js_uses_no_html_sinks(self):
        code = (UI / 'guide.js').read_text(encoding='utf-8')
        for forbidden in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval('):
            self.assertNotIn(forbidden, code)
        self.assertIn('textContent', code)

    def test_flattened_website_urls_and_no_folder_prefixes_in_packs(self):
        excluded = TOOL['load_excluded_prefixes'](ROOT / 'docs')
        flattened = TOOL['load_flattened_scopes'](ROOT / 'docs')
        self.assertIn('vpn', flattened)
        self.assertIn('program', flattened)
        md = '# T\n\n[Review](../vpn/connection-control.md#s) and [Warn](../program/download-warnings.md).\n'
        parsed = TOOL['parse_markdown'](md, name='hotel-wifi', lang='en', excluded=excluded, flattened=flattened)
        links = [n['href'] for n in parsed['blocks'][1]['in'] if n.get('t') == 'link']
        self.assertEqual(links, [
            'https://proxyworkbench.com/connection-control.html#s',
            'https://proxyworkbench.com/download-warnings.html',
        ])
        bad_prefix = re.compile(r'^https://proxyworkbench\.com/(?:automation|development|gateway|pages|phone|program|proxies|vpn)/')
        for lang in ('en', 'ru'):
            pack = json.loads(lzma.decompress((GUIDES_DIR / f'{lang}.xz').read_bytes()).decode('utf-8'))
            found = []
            def walk(blks, name):
                for b in blks:
                    for n in b.get('in', ()):
                        if n.get('t') == 'link' and bad_prefix.match(n.get('href', '')):
                            found.append((name, n['href']))
                    for key in ('summary',):
                        for n in b.get(key, ()):
                            if n.get('t') == 'link' and bad_prefix.match(n.get('href', '')):
                                found.append((name, n['href']))
                    if 'blocks' in b:
                        walk(b['blocks'], name)
                    for it in b.get('items', ()):
                        for n in it.get('in', ()):
                            if n.get('t') == 'link' and bad_prefix.match(n.get('href', '')):
                                found.append((name, n['href']))
                        walk(it.get('blocks', ()), name)
                    for cell in b.get('head', ()):
                        for n in cell:
                            if n.get('t') == 'link' and bad_prefix.match(n.get('href', '')):
                                found.append((name, n['href']))
                    for row in b.get('rows', ()):
                        for cell in row:
                            for n in cell:
                                if n.get('t') == 'link' and bad_prefix.match(n.get('href', '')):
                                    found.append((name, n['href']))
            for name, doc in pack.items():
                walk(doc['blocks'], name)
            self.assertEqual(found, [], f'broken flattened URLs in {lang}: {found[:5]}')

    def test_ordered_list_start_inline_image_sing_box_and_decoded_anchor(self):
        md = (
            '# T\n\n'
            '1. First\n2. Second\n\n'
            '<!-- screenshot: a.png -->\n\n'
            '3. Third\n\n'
            'See ![alt](pic.png) here.\n\n'
            '<p class="actions"><a class="button" href="sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fp.json#W">Add</a></p>\n\n'
            '[Jump](without-internet.ru.md#%D1%87%D0%B8%D1%82%D0%B0%D1%82%D1%8C)\n'
        )
        parsed = TOOL['parse_markdown'](md, name='hotel-wifi', lang='ru', strict=True)
        lists = [b for b in parsed['blocks'] if b['t'] == 'list']
        self.assertEqual(len(lists), 2)
        self.assertNotIn('start', lists[0])
        self.assertEqual(lists[1].get('start'), 3)
        self.assertEqual(_count_nodes(parsed['blocks'], 'pictures'), 1)
        link_nodes = [n for b in parsed['blocks'] if b['t'] == 'p' for n in b['in'] if n.get('t') == 'link']
        self.assertTrue(any(n.get('href', '').startswith('sing-box://') for n in link_nodes))
        self.assertTrue(any(n.get('guide') == 'without-internet' and n.get('anchor') == 'читать' for n in link_nodes))

    def test_linux_appimage_includes_guides_data(self):
        from unittest import mock
        with mock.patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
            appimage = runpy.run_path(str(ROOT / 'packaging' / 'build_linux_appimage.py'))
        captured = {}

        def fake_build(payload, **kwargs):
            (payload / 'packaging').mkdir(parents=True)
            (payload / 'packaging' / 'linux_portable.py').write_text('def frozen_main(): pass\n', encoding='utf-8')
            (payload / 'proxy_workbench' / 'tray').mkdir(parents=True)
            (payload / 'proxy_workbench' / 'tray' / 'app-icon.png').write_bytes(b'png')
            (payload / 'proxy_workbench' / 'ui').mkdir(parents=True)
            (payload / 'proxy_workbench' / 'guides').mkdir(parents=True)
            (payload / 'LICENSE').write_text('AGPL', encoding='utf-8')
            return {'files': 1}

        def fake_run(cmd, **kwargs):
            captured['cmd'] = list(cmd)
            out_dir = Path(cmd[cmd.index('--distpath') + 1])
            (out_dir / 'proxy-workbench').write_bytes(b'\x7fELF\x02\x01\x01' + b'\x00' * 11 + (62).to_bytes(2, 'little'))

        src = appimage['frozen_appdir'].__globals__['source']
        pack_core = appimage['frozen_appdir'].__globals__['pack_core']
        notices = appimage['frozen_appdir'].__globals__['notices']
        pf = appimage['frozen_appdir'].__globals__['package_files']
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / 'stage'
            stage.mkdir()
            appdir = Path(tmp) / 'out.AppDir'
            with mock.patch.dict(appimage['frozen_appdir'].__globals__, {
                'freezer_available': lambda _arch: True,
                'check_dependencies': lambda _payload: None,
            }), mock.patch.object(src, 'build', side_effect=fake_build), \
                mock.patch.object(pf, 'frozen_imports', return_value=[]), \
                mock.patch.object(pack_core, 'pack'), \
                mock.patch.object(notices, 'appimage', return_value='ok'), \
                mock.patch.object(subprocess, 'run', side_effect=fake_run):
                appimage['frozen_appdir'](appdir, stage, 'x86_64')
        cmd = captured['cmd']
        expected_guides = f'{stage / "source" / "proxy_workbench/guides"}:proxy_workbench/guides'
        self.assertIn(expected_guides, cmd)


class GuidesRouteAndHelperTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fixture = web_support.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)

    def test_routes_need_no_session_send_csp_and_etag(self):
        import httpx
        from proxy_workbench.web.http import _GUI_CSP
        base = f'http://127.0.0.1:{self.fixture.server.server_port}'
        for route in ('/guide', '/guide/', '/guide/hotel-wifi', '/guide/program/everyday-help', '/guide.js', '/guide.css'):
            resp = httpx.get(base + route, trust_env=False)
            self.assertEqual(resp.status_code, 200, route)
            self.assertEqual(resp.headers.get('content-security-policy'), _GUI_CSP)
            etag = resp.headers.get('etag')
            self.assertTrue(etag, route)
            cached = httpx.get(base + route, headers={'If-None-Match': etag}, trust_env=False)
            self.assertEqual(cached.status_code, 304, route)
        for lang in ('ru', 'zh-CN'):
            resp = httpx.get(f'{base}/guide-data/{lang}', trust_env=False)
            self.assertEqual(resp.status_code, 200, lang)
            self.assertEqual(resp.headers.get('content-security-policy'), _GUI_CSP)
            data = resp.json()
            self.assertIn('hotel-wifi', data)
        for bad in ('/guide/BAD_NAME', '/guide-data/xx', '/guide/%2e%2e/app.py', '/guide-data/%2e%2e/en',
                    '/guide-data/ru%0a', '/guide-data/%20ru', '/guide/' + 'a' * 85):
            resp = httpx.get(base + bad, trust_env=False)
            self.assertEqual(resp.status_code, 404, bad)
        for route in ('/guide/', '/guide-data/en'):
            resp = httpx.post(base + route, trust_env=False)
            self.assertIn(resp.status_code, (403, 404, 405), route)
        for normalized in ('/guide/../app.py', '/guide-data/../en'):
            resp = httpx.get(base + normalized, trust_env=False)
            self.assertIn(resp.status_code, (403, 404), normalized)

    def test_startup_does_not_import_guides_or_read_packs(self):
        script = """
import sys, tempfile, threading
from http.client import HTTPConnection
from pathlib import Path
from proxy_workbench.web import app
with tempfile.TemporaryDirectory() as folder:
    server = app.make_server(Path(folder), 0, execute_jobs=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request('GET', '/')
        assert conn.getresponse().status == 200
        conn.close()
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
        conn.request('GET', '/api/state', headers={'X-Workbench-Token': server.app.token})
        assert conn.getresponse().status == 200
        conn.close()
    finally:
        server.shutdown()
        server.app.close()
        server.server_close()
assert 'proxy_workbench.web.guides' not in sys.modules
print('ok')
"""
        run = subprocess.run([sys.executable, '-c', script], cwd=ROOT, text=True, capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), 'ok')

    def test_guide_link_helper_and_demo_mode(self):
        src = (ROOT / 'frontend' / 'app' / 'guide-link.js').read_text(encoding='utf-8')
        ws_script = (
            "const assert = require('node:assert/strict');\n"
            "let lang = 'ru';\n"
            "const $ = () => null;\n"
            "const document = {addEventListener(){}};\n"
            + src
            + "\n"
            "assert.equal(guideLink('hotel-wifi'), '/guide/hotel-wifi?lang=ru');\n"
            "assert.equal(guideLink('it-does-not-work', '#iphone', 'en'), '/guide/it-does-not-work?lang=en#iphone');\n"
            "assert.equal(guideLink('program/everyday-help', '', 'de'), '/guide/program/everyday-help?lang=de');\n"
            "assert.equal(guideLink('apple-tv', '', 'ru'), 'https://proxyworkbench.com/start/apple-tv.ru.html');\n"
            "assert.equal(guideLink('apple-tv', '', 'zh'), 'https://proxyworkbench.com/start/apple-tv.zh-CN.html');\n"
            "assert.equal(guideIndexLink('ru'), '/guide/?lang=ru');\n"
            "global.DEMO = {};\n"
            "assert.equal(guideLink('hotel-wifi', '', 'ru'), 'https://proxyworkbench.com/start/hotel-wifi.ru.html');\n"
            "assert.equal(guideLink('hotel-wifi', '#x', 'en'), 'https://proxyworkbench.com/start/hotel-wifi.html#x');\n"
            "assert.equal(guideLink('program/everyday-help', '', 'de'), 'https://proxyworkbench.com/everyday-help.html');\n"
            "assert.equal(guideLink('program/everyday-help', '', 'ru'), 'https://proxyworkbench.com/everyday-help.ru.html');\n"
            "assert.equal(guideIndexLink('zh'), 'https://proxyworkbench.com/guides.zh-CN.html');\n"
        )
        web_support.node_ok(ws_script)


if __name__ == '__main__':
    unittest.main()
