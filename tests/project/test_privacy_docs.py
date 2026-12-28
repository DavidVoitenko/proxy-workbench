"""Offline inventory of bundled destinations and the two local privacy links."""
import ast
from contextlib import closing
import ipaddress
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import probes, engine as proxytool, service_catalog as servicecatalog
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.support.offline_guard import offline_network
from tests.support import web_support as ws


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'proxy_workbench'
PAGES = ('privacy.md', 'privacy.ru.md')
COMPANIONS = {'privacy.md': ('privacy-technical.md',), 'privacy.ru.md': ('privacy-technical.ru.md',)}
HOST = re.compile(r'(?:https?|wss?|socks[45][ah]?|tcp|udp)://(?:[^/\s@\x22\x27]+@)?'
                  r'(\[[0-9a-f:]+\]|(?:[a-z0-9-]+\.)+[a-z0-9-]+)', re.I)
HOST_SETTING = re.compile(r'(?:^|_)(?:hosts?|address|domains?|zones?|servers?)$', re.I)
BARE = re.compile(r'(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+(?::[0-9]+)?')
#: The last labels that mark a word as a name of a host. `entry.json` and `cloud.rotate` are none.
TLDS = frozenset('ae by com eu id io ir me mk net org ru su tv uk us uz'.split())
NETWORK_CALLS = {'HTTPSConnection', 'HTTPConnection', 'getaddrinfo', 'gethostbyname', 'open_connection',
                 'create_connection', 'connect', 'connect_ex'}


def python_literals(text):
    """Include nested modules, f-string parts and bare hosts in network arguments."""
    tree = ast.parse(text)
    documentation = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in documentation:
            yield node.value
        # A separate hostname argument never contains a scheme. Also check
        # named host constants used in URL templates and redirect allowlists.
        candidates = []
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [target.id for target in targets if isinstance(target, ast.Name)]
            # SOURCE_METADATA_HOSTS contains names the collector must block.
            if any(name != 'SOURCE_METADATA_HOSTS' and HOST_SETTING.search(name) for name in names):
                candidates.append(node.value)
        elif isinstance(node, ast.Call):
            if getattr(node.func, 'attr', getattr(node.func, 'id', '')) in NETWORK_CALLS:
                candidates.extend(node.args[:1])
            candidates.extend(k.value for k in node.keywords if k.arg and HOST_SETTING.search(k.arg))
        elif isinstance(node, ast.Dict):
            candidates.extend(value for key, value in zip(node.keys, node.values)
                              if isinstance(key, ast.Constant) and HOST_SETTING.search(str(key.value)))
        for value in candidates:
            for literal in ast.walk(value):
                if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                    for name in literal.value.splitlines():
                        if BARE.fullmatch(name):
                            yield 'https://' + name


def destinations(text):
    for name in HOST.findall(text.replace(r'\/', '/')):
        name = name.lower().strip('[]').rstrip('.')
        try:
            if not ipaddress.ip_address(name).is_global:
                continue
        except ValueError:
            if '.' not in name:
                continue
        yield name


def alone(text):
    """Names and single addresses among the words of a literal, without their ports and paths."""
    for word in text.split():
        name = re.sub(r':[0-9]+$', '', word) if word.count(':') == 1 else word
        try:
            address = ipaddress.ip_address(name)
            if address.is_global and not address.is_multicast and not name.endswith('::'):      # A bare prefix is a network.
                yield name
        except ValueError:
            name = name.partition('/')[0].lower()
            if BARE.fullmatch(name) and name.rpartition('.')[2] in TLDS:
                yield name


def file_destinations(path):
    text = path.read_text(encoding='utf-8')
    if path.suffix == '.py':
        text = '\n'.join(python_literals(text))
    elif path.suffix == '.json':
        # Decode escaped URLs and include bare names in settings templates.
        document = json.loads(text)
        text = json.dumps(document, ensure_ascii=False)
        if isinstance(document, dict):
            yield from document.get('reputation', {}).get('dnsbl_zones', [])
    elif path.suffix in {'.html', '.js'}:
        for zones in re.findall(r"""["']dnsbl-zones["'][:,]\s*["']([^"']+)["']""", text):
            yield from zones.split(r'\n')
    # The namespace of SVG is a name, wherever it stands. Nothing contacts it.
    text = re.sub(r"""["']http://www\.w3\.org/2000/svg["']""", '', text)
    # The text of the AGPL names its publisher. Nobody contacts that address.
    text = text.replace('Free Software Foundation, Inc. <https://fsf.org/>', '')
    yield from destinations(text)


class PrivacyDocs(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def assert_documented(self, hosts):
        self.assertTrue(hosts)
        missing = {}
        for page in PAGES:
            body = '\n'.join((ROOT / 'docs' / name).read_text(encoding='utf-8') for name in (page, *COMPANIONS.get(page, ())))
            named = set(re.findall(r'`([^`\n]+)`', body))
            networks = [ipaddress.ip_network(name) for name in named if re.fullmatch(r'[0-9.]+/[0-9]+', name)]
            absent = {host for host in hosts - named if not (re.fullmatch(r'[0-9.]+', host) and any(
                ipaddress.ip_address(host) in network for network in networks))}
            if absent:
                missing[page] = sorted(absent)
        self.assertFalse(missing, f'Explain new destinations and controls: {missing}')

    def test_selected_catalog_candidates_mirrors_legacy_lists_and_service_targets(self):
        catalog = source_catalog.load_bundled()
        feeds = source_catalog.eligible_sources(catalog)
        urls = [entry[field] for entry in feeds
                for field in ('endpoints', 'fallback_urls', 'data_urls', 'legacy_specs')]
        # Ask each real selection path for its effective endpoints. Never fetch one.
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        service = api.WorkbenchService(home)
        for settings in (gui.defaults(), service._catalog_settings(), source_catalog.default_settings(catalog)):
            plans, _ = proxytool.catalog_source_plans(settings, catalog, include_disabled=True)
            urls.extend([plan.url, *plan.fallbacks, *plan.legacy_specs] for plan in plans)
        services = servicecatalog.load_catalog()
        for preset in services.presets:
            if preset.probes:
                urls.extend(servicecatalog.build_targets([preset]))
        for path in (ROOT / 'examples/gallery').glob('*.json'):
            entry = profile_gallery.validate_entry(profile_gallery.load_entry(path), catalog=services)
            if entry.presets:
                urls.extend(servicecatalog.build_targets(servicecatalog.select_presets(services, list(entry.presets))))
            else:
                urls.append(entry.probes)
        urls.extend(json.loads((PACKAGE / 'sources.json').read_text(encoding='utf-8')))
        self.assert_documented(set(destinations(json.dumps(urls))))

    def test_catalog_links_are_separate_from_selected_feeds(self):
        sources = source_catalog.load_bundled()['sources']
        links = [source_management.terms_url(source) for source in sources]
        self.assert_documented(set(destinations(json.dumps(links))))

    def test_fixed_runtime_hosts_and_non_http_diagnostics(self):
        files = [ROOT / 'examples' / 'service.example.json', ROOT / 'gui.py', ROOT / 'proxytool.py']
        files.extend(ROOT / 'docs' / ('demo.' + ext) for ext in ('js', 'html', 'css'))
        files.extend(path for path in PACKAGE.rglob('*') if path.suffix in {'.py', '.js', '.html', '.json', '.css'}
                     and path != PACKAGE / 'source-catalog.json')
        self.assert_documented({name for path in files for name in file_destinations(path)})

    def test_open_internet_names_also_the_hosts_that_stand_alone_in_its_code(self):
        """A name in a list, beside a port or for TLS has no scheme, and an address may lie in a network of the page."""
        found = set()
        for path in (PACKAGE / 'unblock').rglob('*.py'):
            if path.name == 'blocked_sites.py':     # The pages name this file: its names only choose a way.
                continue
            tree = ast.parse(path.read_text(encoding='utf-8'))
            documentation = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
            found.update(name for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
                         and id(node) not in documentation for name in alone(node.value))
        self.assertLessEqual({'stun.cloudflare.com', 'common.dot.dns.yandex.net', 'ozon.ru', '149.112.112.112'}, found)
        # The name of an operator, the package of an application and examples of an address.
        self.assert_documented(found - {'dom.ru', 'app.hiddify.com', 'turn.example.org', 'vpn.example.org'})

    def test_cli_gui_settings_and_actual_diagnostic_choices(self):
        defaults = gui.defaults()
        cli = proxytool.target_config(proxytool.parser(defaults=False).parse_args(['run']))
        values = [defaults, cli, probes.BASIC_PROBES, geoip.DOWNLOAD_URL.format(month='2026-01'),
                  geoip.ASN_URL.format(month='2026-01')]
        hosts = set(destinations(json.dumps(values)))
        hosts.update(defaults['reputation']['dnsbl_zones'])
        hosts.update(vpn_distribution._ASSET_HOSTS)
        observed = []

        def record(probe, limits):
            observed.append(probe.target)
            return {'ok': True}

        diagnostics.check_control(checker=record)
        self.assertEqual(observed, [p.target for p in diagnostics.CONTROL_CHECKS])
        hosts.update(observed)
        self.assert_documented(hosts)

    def test_new_unlisted_host_is_detected_in_each_language(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / 'client.py').write_text("""
url = 'https://feed.privacy-test.invalid/{page}'
portal = f'wss://ws.privacy-test.invalid/{name}'
vendor_host = 'api.privacy-test.invalid'
socket.create_connection(('tcp.privacy-test.invalid', 443))
""", encoding='utf-8')
        (home / 'settings.json').write_text(
            '{"reputation":{"dnsbl_zones":["zone.privacy-test.invalid"]}}', encoding='utf-8')
        (home / 'control.js').write_text('fetch("https://ui.privacy-test.invalid/")', encoding='utf-8')
        found = {name for path in home.iterdir() for name in file_destinations(path)}
        self.assertEqual(found, {f'{key}.privacy-test.invalid' for key in ('feed','ws','api','tcp','zone','ui')})
        with self.assertRaisesRegex(AssertionError, 'feed.privacy-test.invalid') as caught:
            self.assert_documented(found)
        for page in PAGES:
            self.assertIn(page, str(caught.exception))

    def test_privacy_pages_are_served_from_the_local_gui_without_external_requests(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ws.ServerFixture(home)))
        server.app.personal._factory = lambda: None
        for page in PAGES:
            response = server.client.get('/' + page)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.headers['content-type'].startswith('text/plain'))
            self.assertEqual(response.content, (ROOT / 'docs' / page).read_bytes())
        settings = server.client.get('/api/settings')
        self.assertEqual(settings.status_code, 200)
        self.assert_documented(set(destinations(settings.text)))

    def test_local_routes_readmes_and_linked_manifests(self):
        for page, readme in zip(PAGES, ('README.md', 'docs/readme/README.ru.md')):
            path, mime = gui.UI_ASSETS['/' + page]
            self.assertEqual(mime, 'text/plain')
            self.assertEqual(path.resolve(), (ROOT / 'docs' / page).resolve())
            self.assertIn('](docs/privacy.md)' if readme == 'README.md' else '](../privacy.ru.md)', (ROOT / readme).read_text(encoding='utf-8'))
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
        ws.node_ok(ws.words_js('quickStart.') + r"""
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
const t = (key, values) => wordsIn(lang)(key, values);
""" + script + r"""
for (const [language, path] of [['en','/privacy.md'],['ru','/privacy.ru.md'],['fr','/privacy.md']]) {
  lang=language;
  events['pwb:language']();
  for (const links of Object.values(boxes)) {
    assert.equal(links.length,1);
    assert.equal(links[0].href,path);
    assert.match(links[0].rel,/noreferrer/);
    assert.equal(links[0].textContent, t('quickStart.privacy') + (language === 'fr' ? ' (EN)' : ''));
  }
}
""")
