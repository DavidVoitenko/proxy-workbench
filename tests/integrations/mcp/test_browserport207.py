"""One real Desktop port and two TLS-over-CONNECT fixtures. Only network readings are simulated."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import ssl
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from proxy_workbench.integrations.mcp import browser_use as mcp_browser_use, playwright_stdio as stdio
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn import personal as vpn_personal
from tests.integrations.mcp import test_browseruse203 as bu, test_directbrowser202 as mcp, test_tooling200 as fixture
from tests.network import test_network_trust_panel162 as readings
from tests.vpn.sharing import test_network_trust_port164 as ports
from tests.project import test_trust_selection169 as networks


@unittest.skipUnless(os.name == 'posix', 'local browser probes require POSIX')
class BrowserPort(unittest.TestCase):
    _serve = fixture.MeteredBrowser._serve
    connect = fixture.MeteredBrowser.connect
    post = ports.PortFixture.post
    action = ports.PortFixture.action
    observe = ports.PortFixture.observe
    wait_for = ports.PortFixture.wait_for

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1', PROXY_WORKBENCH_NETWORK_WATCH=''))
        self.enterContext(patch.object(network_trust_panel, 'sys', SimpleNamespace(platform='linux')))
        self.link = {}
        self.enterContext(patch.object(trusted_networks, 'current_network', side_effect=lambda seq, with_path:
                                       (readings.snapshot(seq, time.time(), **self.link), None)))
        # The inherited setup exports once before network assignment. Download
        # both profiles for the final listener only after reviewing both exits.
        fixture.MeteredBrowser.setUp(self)
        self.ids = [self.access]
        self.desk = self.server.app.personal
        watched = self.action('watch-live', confirm=True)
        trusted = self.action('trust', confirm=True, revision=watched['revision'], vpn='optional')
        self.action('save-exit', confirm=True, revision=trusted['revision'], port=self.desk.listener.port)
        self.post('personal/disconnect')
        networks.PortSelection.trust(self, networks.OFFICE)
        self.other = self._serve([(200, b'ok'), (200, b'{}'), (200, b'{}')])
        text = f'http://other:private-pass@private.invalid:{self.other.server_port}'
        preview = self.post('personal/preview', text=text)
        items = self.post('personal/import', storage='session', ticket=preview['ticket'], provider='Second')['items']
        item, = [entry for entry in items if entry['id'] != self.access]
        self.office = item['id']
        self.post('personal/check', ids=[self.office], target=fixture.tls.ECHO_URL)
        self.desk.worker.join(5)
        grant = vpn_grants.GrantStore(self.home).issue(
            [{k: item[k] for k in ('id', 'revision', 'storage')}],
            available=vpn_personal.PersonalPool(self.desk).candidates(), confirm=True,
            destination_policy=dict(schema=1, rules=[dict(match=fixture.OWNER, action='allow')]))
        self.office_device = grant.grant['id']
        self.usage.set_policy(self.office_device, limit_bytes=49152, confirm=True)
        self.post('personal/connect', ids=[self.office], device_id=self.office_device, confirm=True)
        self.port = self.desk.listener.port
        saved = self.action('save-exit', confirm=True, revision=self.action('status')['revision'], port=self.port)
        limited = self.action('limit-port', confirm=True, revision=saved['revision'], port=self.port, rules=[0, 1])
        consent = dict(revision=limited['revision'], port=self.port, rules=[0, 1], exits=[1, 2])
        self.action('route-port', status=400, confirm=False, **consent)
        self.action('route-port', confirm=True, **consent)
        self.limit = self.desk.listener.gateway.network_limit
        self.exports = {}
        for tool in ('playwright-mcp', 'browser-use'):
            export = self.post('developer-export', tool=tool, gateway='personal')
            self.assertEqual(export['port'], self.port)
            path = self.home / export['filename']
            path.write_text(export['content'])
            self.exports[tool] = path, export['content']

    def run_probe(self, tool, access, path='/probe'):
        self.config, original = self.exports[tool]
        self.assertEqual(self.config.read_text(), original)
        self.access = access
        client = mcp.DirectBrowser if tool == 'playwright-mcp' else bu.BrowserUse
        return client.probe(self, path)

    def switch(self, link, number):
        row = self.observe(**link)
        self.assertEqual((row['number'], row['exit']), (self.port, number))
        self.wait_for(lambda: not self.limit.paused)
        self.assertIs(self.desk.listener.gateway.network_limit, self.limit)

    def meter(self, **args):
        return self.post('developer-export', access_id=self.desk.listener.access_id, **args)

    def test_denial_and_incomplete_navigation_block_all_clients(self):
        for tool in self.exports:
            self.assertEqual(self.run_probe(tool, self.office, '/elsewhere')['error'], 'robots_refused')
        self.assertTrue(self.observe(name='unknown')['paused'])
        self.meter(action='playwright-meter', status=400)
        self.switch(networks.OFFICE, 2)
        original = self.meter(action='playwright-meter')
        self.meter(action='browser-begin', revision=original['revision'])
        self.switch({}, 1)
        for tool in self.exports:
            self.assertEqual(self.run_probe(tool, self.ids[0])['error'], 'desktop_unavailable')
        self.assertEqual([len(s.tunnels) for s in (self.other, self.upstream)], [1, 1])

    def test_move_exported_port_between_two_tls_peers_and_account_for_each_connection(self):
        # Exercise the actual exported addresses even in a guest without a browser.
        tls = ssl.create_default_context(cafile=str(self.ca))
        left = 49152
        for number, peer in ((2, self.other), (1, self.upstream)):
            if number == 1:
                self.switch({}, number)
            for tool, (path, initial) in self.exports.items():
                self.assertEqual(path.read_text(), initial)
                cfg = json.loads(initial)
                proxy = (cfg['proxy']['server'] if tool == 'browser-use' else
                         cfg['mcpServers']['workbench-browser']['args'][2])
                self.assertEqual(proxy, 'http://127.0.0.1:' + str(self.port))
                grant = self.meter(action='playwright-meter')
                self.assertEqual(grant['remaining_bytes'], left)
                ticket = self.meter(action='browser-begin', revision=grant['revision'])
                with httpx.Client(proxy=proxy, verify=tls, timeout=5, trust_env=False) as client:
                    response = client.get('https://' + fixture.OWNER + '/probe')
                self.assertEqual(response.status_code, 429 if number == 1 and tool == 'browser-use' else 200)
                result = self.server.client.post('/api/developer-export', json=dict(
                    action='browser-finish', access_id=self.desk.listener.access_id, ticket=ticket['ticket'],
                    revision=grant['revision'], status=response.status_code))
                self.assertEqual(result.status_code, 200)
                after = result.json()
                self.assertLess(after['remaining_bytes'], left)
                left = after['remaining_bytes']
            self.assertEqual([url for url, _ in peer.requests], ['/ip', '/probe', '/probe'])
        self.switch(networks.OFFICE, 2)
        self.meter(action='playwright-meter', status=400)
        self.post('personal/disconnect')
        self.assertEqual(sum(r['total_bytes'] for r in self.usage.sessions(state='settled')), 49152 - left)

    @unittest.skipUnless(bu.CLIENT and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                         and any((Path(p) / 'lib/node_modules/@playwright/mcp').exists() for p in stdio._PREFIXES),
                         'requires local Playwright MCP, Chrome opt-in and PROXY_WORKBENCH_TEST_BROWSER_USE_PYTHON')
    def test_two_official_clients_reuse_original_files_and_remaining_bytes(self):
        leaf = x509.load_pem_x509_certificate((self.home / 'echo.pem').read_bytes())
        key = leaf.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        flag = '--ignore-certificate-errors-spki-list=' + base64.b64encode(hashlib.sha256(key).digest()).decode()
        chrome = self.home / 'chrome'
        chrome.write_text('#!/bin/sh\nexec ' + shlex.quote(mcp_browser_use._chrome()) + ' "$@" ' + flag + '\n')
        chrome.chmod(0o700)
        self.enterContext(patch.object(mcp_browser_use, '_chrome', return_value=str(chrome)))
        options = stdio._settings()
        options['browser']['launchOptions']['args'].append(flag)
        self.enterContext(patch.object(stdio, '_settings', return_value=options))
        left = 49152
        for access, upstream in ((self.office, self.other), (self.ids[0], self.upstream)):
            if upstream is self.upstream:
                self.switch({}, 1)
                for tool in self.exports:
                    self.assertEqual(self.run_probe(tool, self.office)['error'], 'desktop_unavailable')
            ceiling = left
            for tool in self.exports:
                result = self.run_probe(tool, access)
                expected = 429 if tool == 'browser-use' and upstream is self.upstream else 200
                self.assertEqual(result.get('http_status'), expected, result)
                self.assertEqual(result['ok'], expected == 200)
                self.assertEqual(result['limit_bytes'], ceiling)
                self.assertGreater(result['measured_bytes'], 0)
                left -= result['measured_bytes']
                self.assertEqual(result['remaining_bytes'], left)
            self.assertEqual([path for path, _ in upstream.requests], ['/ip', '/probe', '/probe'])
        self.assertEqual(self.desk.listener.access_id, self.ids[0])
        for tool in self.exports:
            self.post('developer-export', status=400, tool=tool, gateway='personal')
        self.switch(networks.OFFICE, 2)
        for tool in self.exports:
            self.assertEqual(self.run_probe(tool, self.office)['error'], 'desktop_unavailable')
        self.post('personal/disconnect')
        self.assertEqual([len(s.tunnels) for s in (self.other, self.upstream)], [3, 3])
        self.assertEqual(sum(r['total_bytes'] for r in self.usage.sessions(state='settled')), 49152 - left)
