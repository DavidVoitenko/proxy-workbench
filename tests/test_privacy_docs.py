"""Offline inventory of bundled destinations and the two local privacy links."""
import ast
import ipaddress
import json
from pathlib import Path
import re
import shutil
import unittest

from proxy_workbench import diagnostics, gui, personal, source_catalog
from tests import web_support as ws


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'proxy_workbench'
PAGES = ('privacy.md', 'privacy.ru.md')
HOST = re.compile(r'(?:https?|wss?)://((?:[a-z0-9-]+\.)+[a-z0-9-]+)', re.I)


def external_hosts(text):
    for name in HOST.findall(text):
        try:
            if not ipaddress.ip_address(name).is_global:
                continue
        except ValueError:
            pass
        yield name.lower()


class PrivacyDocs(unittest.TestCase):
    def assert_documented(self, hosts):
        self.assertTrue(hosts)
        for page in PAGES:
            body = (ROOT / 'docs' / page).read_text(encoding='utf-8')
            mentioned = set(re.findall(r'`([^`\n]+)`', body))
            with self.subTest(page=page):
                self.assertEqual(hosts - mentioned, set(), 'Explain new destinations and their controls')

    def test_selected_catalog_candidates_mirrors_legacy_lists_and_service_targets(self):
        # Exclude reference pages, vendor documentation and non-collectable
        # records. They are never downloaded as lists by the collector.
        catalog = source_catalog.load_bundled()
        feeds = [entry for entry in catalog['sources'] if source_catalog.collectable_source(entry)]
        urls = [entry[field] for entry in feeds
                for field in ('endpoints', 'fallback_urls', 'data_urls', 'legacy_specs')]
        urls.extend(json.loads((PACKAGE / 'sources.json').read_text(encoding='utf-8')))
        services = json.loads((PACKAGE / 'data/service_sets.json').read_text(encoding='utf-8'))
        urls.extend(preset['probes'] for preset in services['presets'])
        self.assert_documented(set(external_hosts(json.dumps(urls))))

    def test_fixed_runtime_hosts_and_non_http_diagnostics(self):
        # Static HTTP(S) and WS(S) literals catch destinations added outside
        # the catalogs. Runtime input, DNS aliases and redirects are variable.
        files = [*PACKAGE.glob('*.py'), *(PACKAGE / 'ui').glob('*.js'), PACKAGE / 'ui/index.html']
        hosts = set()
        for file in files:
            text = file.read_text(encoding='utf-8')
            if file.suffix == '.py':
                # Ignore Python comments and docstring examples. Keep the
                # actual literals, including formatting templates.
                tree = ast.parse(text)
                documentation = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
                text = '\n'.join(node.value for node in ast.walk(tree)
                                 if isinstance(node, ast.Constant) and isinstance(node.value, str)
                                 and id(node) not in documentation)
            hosts.update(external_hosts(text))
        hosts -= {'www.w3.org', 'db-ip.com', 'example.org'}  # SVG namespace, attribution and placeholders
        fields = ws.APP_JS.read_text(encoding='utf-8')
        for zones in re.findall(r"'dnsbl-zones'[:,]\s*'([^']+)'", fields):
            hosts.update(zones.split(r'\n'))
        hosts.add(diagnostics.CONTROL_RESOLVE_HOST)
        hosts.add('%s:%s' % diagnostics.CONTROL_CONNECT_ADDRESS)
        self.assert_documented(hosts)

    def test_local_routes_readmes_and_linked_manifests(self):
        for page, readme in zip(PAGES, ('README.md', 'README.ru.md')):
            path, mime = gui.UI_ASSETS['/' + page]
            self.assertEqual(mime, 'text/plain')
            self.assertEqual(path.resolve(), (ROOT / 'docs' / page).resolve())
            self.assertIn(f'](docs/{page})', (ROOT / readme).read_text(encoding='utf-8'))
            body = path.read_text(encoding='utf-8')
            for name in (personal.PRIVATE_DB, 'proxies.sqlite3', '--no-sources', 'diagnose control',
                         'PROXY_WORKBENCH_SOURCES_URL', '--no-gateway', 'clear-data --yes',
                         'source-catalog.json', 'sources.json', 'data/service_sets.json'):
                self.assertIn(name, body)
            for relative in re.findall(r'\]\(([^)]+)\)', body):
                self.assertTrue((path.parent / relative).is_file(), relative)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_wizard_and_help_link_locally_without_loading_remote_content(self):
        script = gui.UI_ASSETS['/quick-start.js'][0].read_text(encoding='utf-8')
        ws.node_ok(r"""
const assert = require('node:assert/strict');
const boxes = {'#quick-form .button-row': [], '#page-help .help-hero-actions': []};
const events = {};
const document = {
  querySelector(selector) { return { append(link) { boxes[selector].push(link); } }; },
  createElement(name) { assert.equal(name, 'a'); return {}; },
  addEventListener(name, fn) {events[name]=fn;}
};
const $ = () => ({value:'',addEventListener(){}});
const state={}, settings=null;
const api = () => assert.fail('unexpected API call');
const fetch = () => assert.fail('unexpected request');
let lang='en';
""" + script + r"""
for (const [language, path] of [['en','/privacy.md'],['ru','/privacy.ru.md'],['fr','/privacy.md']]) {
  lang=language;
  events['pwb:language']();
  for (const links of Object.values(boxes)) {
    assert.equal(links.length,1);
    assert.equal(links[0].href,path);
    assert.match(links[0].rel,/noreferrer/);
    assert.ok(links[0].textContent);
  }
}
""")
