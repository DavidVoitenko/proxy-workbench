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

    def test_allowed_app_link_schemes_in_parser_and_reader(self):
        sample = (
            '# App links\n\n'
            '<p class="actions"><a class="button" href="sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fprofile.json#Workbench">Add</a></p>\n\n'
            '<p class="actions"><a class="button" href="hiddify://import/https://example.com/fresh.txt">Add</a></p>\n'
        )
        parsed = TOOL['parse_markdown'](sample, path='sample.md', strict=True)
        hrefs = [
            node['href']
            for b in parsed['blocks']
            for node in b.get('in', ())
            if node.get('t') == 'link' and node.get('ext')
        ]
        self.assertEqual(len(hrefs), 2)
        self.assertTrue(hrefs[0].startswith('sing-box://'))
        self.assertTrue(hrefs[1].startswith('hiddify://'))
        for bad in ('javascript:alert(1)', 'data:text/html,hi'):
            with self.assertRaises(TOOL['ParseError']):
                TOOL['parse_markdown'](f'# Bad\n\n[x]({bad})\n', path='bad.md', strict=True)
        code = (UI / 'guide.js').read_text(encoding='utf-8')
        m = re.search(r'(const UNSAFE_HREF_RE = [^;]+;)', code)
        fn = re.search(r'(  function safeHref\(raw\) \{.*?\n  \})', code, re.S)
        self.assertTrue(m and fn)
        web_support.node_ok(
            "const assert = require('node:assert/strict');\n"
            + m.group(1) + '\n' + fn.group(1) + '\n'
            "assert.equal(safeHref('sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fp.json#W'), "
            "'sing-box://import-remote-profile?url=https%3A%2F%2Fexample.com%2Fp.json#W');\n"
            "assert.equal(safeHref('hiddify://import/https://example.com/f.txt'), "
            "'hiddify://import/https://example.com/f.txt');\n"
            "assert.equal(safeHref('javascript:alert(1)'), '');\n"
            "assert.equal(safeHref('data:text/html,hi'), '');\n"
        )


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
        for bad in ('/guide/BAD_NAME', '/guide-data/xx', '/guide/%2e%2e/app.py', '/guide-data/%2e%2e/en'):
            resp = httpx.get(base + bad, trust_env=False)
            self.assertEqual(resp.status_code, 404, bad)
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
            "assert.equal(guideIndexLink('zh'), 'https://proxyworkbench.com/guides.zh-CN.html');\n"
        )
        web_support.node_ok(ws_script)


if __name__ == '__main__':
    unittest.main()
