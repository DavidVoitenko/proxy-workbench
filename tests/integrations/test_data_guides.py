"""Tests for n8n workflow JSON (idea-203) and bilingual automation guides (idea-201/203/204/205)."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
DOCS_AUTO = ROOT / 'docs' / 'automation'
WORKFLOW = DOCS_AUTO / 'n8n-proxy-workflow.json'

EN_END = 'Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'
RU_END = 'Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'

GUIDE_PAIRS = (
    ('osm-places', '31'),
    ('polite-data', '32'),
    ('data-collection-tools', '33'),
    ('n8n-proxy-workflow', '34'),
)


class _ProxyHandler(BaseHTTPRequestHandler):
    seen_auth: list[str] = []
    seen_url: list[str] = []

    def log_message(self, format, *args):
        return

    def do_GET(self):
        self.__class__.seen_auth.append(self.headers.get('Proxy-Authorization', ''))
        self.__class__.seen_url.append(self.path)
        if self.path.endswith('/forbidden'):
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b'forbidden')
            return
        body = b'<html><head><title>Proxy OK</title></head><body>ok</body></html>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class DataGuidesTests(unittest.TestCase):
    def test_n8n_workflow_json_structure_and_safety(self):
        data = json.loads(WORKFLOW.read_text(encoding='utf-8'))
        self.assertIs(data['active'], False)
        self.assertEqual(data['settings']['executionOrder'], 'v1')
        self.assertEqual(data['settings']['saveDataErrorExecution'], 'none')
        self.assertEqual(data['settings']['saveDataSuccessExecution'], 'none')
        self.assertIs(data['settings']['saveManualExecutions'], False)
        self.assertIs(data['settings']['saveExecutionProgress'], False)

        nodes = data['nodes']
        names = [n['name'] for n in nodes]
        self.assertEqual(len(names), len(set(names)))
        ids = [UUID(n['id']) for n in nodes]
        self.assertEqual(len(ids), len(set(ids)))

        by_name = {n['name']: n for n in nodes}
        for node in nodes:
            self.assertNotIn('credentials', node)
            self.assertEqual(len(node['position']), 2)
            self.assertTrue(node['type'].startswith('n8n-nodes-base.'))
            self.assertFalse(node.get('retryOnFail'))

        # The port and the page live in one place: the Settings node.
        settings = {a['name']: a for a in by_name['Settings']['parameters']['assignments']['assignments']}
        self.assertEqual(set(settings), {'pageUrl', 'gatewayPort'})
        self.assertEqual(settings['gatewayPort']['value'], 8899)
        self.assertEqual(settings['pageUrl']['value'], 'https://example.org/')

        status_node = by_name['Check gateway status']
        self.assertEqual(status_node['parameters']['url'],
                         "={{ 'http://127.0.0.1:' + $json.gatewayPort + '/status' }}")
        self.assertEqual(status_node['parameters']['authentication'], 'none')
        self.assertIs(status_node['parameters']['options']['allowUnauthorizedCerts'], False)
        self.assertIs(status_node['parameters']['options']['redirect']['redirect']['followRedirects'], False)

        fetch_node = by_name['Fetch page via proxy']
        self.assertEqual(fetch_node['parameters']['url'], "={{ $('Settings').first().json.pageUrl }}")
        self.assertEqual(fetch_node['parameters']['options']['proxy'],
                         "={{ 'http://127.0.0.1:' + $('Settings').first().json.gatewayPort }}")
        self.assertIs(fetch_node['parameters']['options']['allowUnauthorizedCerts'], False)
        self.assertIs(fetch_node['parameters']['options']['redirect']['redirect']['followRedirects'], False)
        self.assertIs(fetch_node['parameters']['options']['response']['response']['fullResponse'], True)
        self.assertIs(fetch_node['parameters']['options']['response']['response']['neverError'], True)

        # Verify all connections reference existing nodes and start reaches Response is 2xx.
        conns = data['connections']
        for source, outputs in conns.items():
            self.assertIn(source, by_name)
            for branch in outputs.get('main', []):
                for target in branch:
                    self.assertIn(target['node'], by_name)

        visited = set()
        stack = ['Manual start']
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            for branch in conns.get(current, {}).get('main', []):
                for target in branch:
                    stack.append(target['node'])
        self.assertEqual(visited, {'Manual start', 'Settings', 'Check gateway status', 'Gateway has proxies',
                                   'Stop: no proxies', 'Fetch page via proxy', 'Response is 2xx',
                                   'Page fetched', 'Stop: refused or failed'})
        # Both refusals end the run with a visible error instead of a silent stop.
        for name in ('Stop: no proxies', 'Stop: refused or failed'):
            self.assertEqual(by_name[name]['type'], 'n8n-nodes-base.stopAndError')
        self.assertEqual(conns['Gateway has proxies']['main'][1][0]['node'], 'Stop: no proxies')
        self.assertEqual(conns['Response is 2xx']['main'][1][0]['node'], 'Stop: refused or failed')

    def test_new_guides_front_matter_style_and_unique_orders(self):
        for stem, order in GUIDE_PAIRS:
            for suffix, lang, footer in (('.md', 'en', EN_END), ('.ru.md', 'ru', RU_END)):
                path = DOCS_AUTO / f'{stem}{suffix}'
                with self.subTest(guide=path.name):
                    text = path.read_text(encoding='utf-8')
                    self.assertNotIn('\u2014', text)
                    self.assertTrue(text.rstrip().endswith(footer))
                    fm = text.split('---', 2)[1]
                    self.assertIn('layout: guide', fm)
                    self.assertIn(f'lang: {lang}', fm)
                    self.assertIn('entrance: proxies', fm)
                    self.assertIn(f'order: {order}', fm)
                    if lang == 'ru':
                        self.assertIn('ё', text)

        # Ensure orders are unique across docs/ for entrance: proxies and each language.
        for stem, order in GUIDE_PAIRS:
            for suffix, lang in (('.md', 'en'), ('.ru.md', 'ru')):
                matches = []
                for doc in (ROOT / 'docs').rglob('*.md'):
                    raw = doc.read_text(encoding='utf-8')
                    if not raw.startswith('---\n'):
                        continue
                    fm = dict(re.findall(r'^(lang|entrance|order):\s*(.+?)\s*$', raw.split('---', 2)[1], re.M))
                    if (fm.get('lang'), fm.get('entrance'), fm.get('order')) == (lang, 'proxies', order):
                        matches.append(doc.name)
                self.assertEqual(matches, [f'{stem}{suffix}'])

    def test_five_new_collection_tools_present_and_urllib3_config_works(self):
        for suffix in ('.md', '.ru.md'):
            text = (DOCS_AUTO / f'data-collection-tools{suffix}').read_text(encoding='utf-8')
            for tool in ('BeautifulSoup4', 'Trafilatura', 'Cheerio', 'Colly', 'rvest'):
                self.assertIn(tool, text)

        # Test the urllib3 ProxyManager config against a local loopback mock HTTP proxy.
        try:
            import urllib3
        except ImportError:
            self.skipTest('urllib3 unavailable')

        _ProxyHandler.seen_auth = []
        _ProxyHandler.seen_url = []
        server = ThreadingHTTPServer(('127.0.0.1', 0), _ProxyHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            token = 'demo-secret'
            headers = urllib3.make_headers(proxy_basic_auth=f'workbench:{token}')
            http = urllib3.ProxyManager(
                f'http://127.0.0.1:{server.server_port}',
                proxy_headers=headers,
                timeout=urllib3.Timeout(connect=5.0, read=5.0),
                retries=False,
            )
            try:
                resp = http.request('GET', 'http://example.org/ok', redirect=False)
                self.assertEqual(resp.status, 200)
                self.assertIn(b'Proxy OK', resp.data)
                expected = 'Basic ' + base64.b64encode(f'workbench:{token}'.encode()).decode('ascii')
                self.assertEqual(_ProxyHandler.seen_auth[0], expected)

                resp_403 = http.request('GET', 'http://example.org/forbidden', redirect=False)
                self.assertEqual(resp_403.status, 403)
                # No automatic retry on 403.
                self.assertEqual(len(_ProxyHandler.seen_url), 2)
            finally:
                http.clear()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_cheerio_js_snippet_syntax(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node unavailable')
        text = (DOCS_AUTO / 'data-collection-tools.md').read_text(encoding='utf-8')
        match = re.search(r'```js\n(.*?)\n```', text, re.S)
        self.assertIsNotNone(match)
        with tempfile.TemporaryDirectory() as tmp:
            js_file = Path(tmp) / 'cheerio_proxy.mjs'
            js_file.write_text(match.group(1), encoding='utf-8')
            run = subprocess.run([node, '--check', str(js_file)], capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
