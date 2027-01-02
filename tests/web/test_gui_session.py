"""Browser session isolation and content policies on the real loopback handler."""
import base64
import hashlib
from pathlib import Path
import re
import shutil
import tempfile
import unittest

import httpx

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


class GuiSessionTests(unittest.TestCase):
    def setUp(self):
        server = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        self.app = server.app
        self.origin = f'http://127.0.0.1:{server.server.server_port}'
        self.browser = self.enterContext(httpx.Client(base_url=self.origin, trust_env=False))
        self.headers = {'Origin': self.origin, 'Sec-Fetch-Site': 'same-origin',
                        'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty',
                        'X-Workbench-Request': 'gui'}

    def session(self):
        reply = self.browser.post('/api/session', headers=self.headers)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['Cache-Control'], 'no-store')
        self.assertNotIn('set-cookie', reply.headers)
        self.assertNotIn(self.app.token, reply.text)
        return reply.json()['session']

    def test_public_responses_are_anonymous_and_apply_csp(self):
        grant = self.session()
        routes = ['/', '/app.js', '/style.css', '/favicon.ico', *gui.UI_ASSETS]
        routes.extend('/i18n/' + pack.name for pack in (gui.ROOT / 'ui/i18n').glob('*.js'))
        for route in routes:
            with self.subTest(route=route):
                reply = self.browser.get(route)
                self.assertIn(reply.status_code, (200, 204))
                self.assertNotIn('set-cookie', reply.headers)
                for secret in (self.app.token, self.app.gateway_token, grant, 'workbench-token', '__TOKEN__'):
                    self.assertNotIn(secret, reply.text + str(reply.headers))
                policy = reply.headers['Content-Security-Policy']
                self.assertNotIn('unsafe-inline', policy + reply.text)
                self.assertIn("script-src 'self';", policy)
                self.assertIn("frame-ancestors 'none'", policy)
                if route in ('/', '/demo.html'):
                    self.assertNotRegex(reply.text, r'<script(?![^>]*\bsrc=)|<style\b|\s(?:style|on\w+)=', route)
                if route in ('/quality-report.js', '/share-report.js'):
                    css = re.search('<style>(.*?)</style>', reply.text, re.S)[1].replace('\r\n', '\n').replace('\\r\\n', '\\n')
                    digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
                    self.assertIn('sha256-' + digest, reply.text)
                    self.assertIn('sha256-' + digest, policy)
                if 'etag' in reply.headers:
                    cached = self.browser.get(route, headers={'If-None-Match': reply.headers['etag']})
                    self.assertEqual(cached.status_code, 304)
                    self.assertEqual(cached.headers['Content-Security-Policy'], policy)

    def test_bootstrap_requires_same_origin_browser_post(self):
        for key in self.headers:
            with self.subTest(missing=key):
                headers = self.headers.copy()
                del headers[key]
                self.assertEqual(self.browser.post('/api/session', headers=headers).status_code, 403)
        for key, value in (('Host', 'localhost:8000'), ('Origin', 'null'), ('Origin', self.origin + '0'),
                           ('Sec-Fetch-Site', 'same-site'), ('Sec-Fetch-Site', 'cross-site'),
                           ('Sec-Fetch-Mode', 'navigate'), ('Sec-Fetch-Dest', 'document'),
                           ('X-Workbench-Request', 'other')):
            headers = {**self.headers, key: value}
            self.assertEqual(self.browser.post('/api/session', headers=headers).status_code, 403)
        duplicate = [*self.headers.items(), ('Origin', self.origin)]
        self.assertEqual(self.browser.post('/api/session', headers=duplicate).status_code, 403)
        self.assertEqual(self.browser.get('/api/session', headers=self.headers).status_code, 403)
        self.assertEqual(self.browser.post('/api/session?token=ignored', headers=self.headers).status_code, 403)

    def test_session_is_per_tab_and_cannot_be_replayed_cross_origin_or_after_restart(self):
        first, second = self.session(), self.session()
        self.assertNotEqual(first, second)
        headers = {**self.headers, 'X-Workbench-Session': first}
        get = {key: value for key, value in headers.items() if key != 'Origin'}
        self.assertEqual(self.browser.get('/api/state', headers=get).status_code, 200)
        self.assertEqual(self.browser.post('/api/stop', headers=get, json={}).status_code, 403)
        self.assertEqual(self.browser.post('/api/stop', headers=headers, json={}).status_code, 200)
        for field, value in (('Origin', 'https://other.invalid'), ('Sec-Fetch-Site', 'cross-site'),
                             ('X-Workbench-Session', first[:33] + second[33:]),
                             ('X-Workbench-Token', self.app.token)):
            altered = {**headers, field: value}
            self.assertEqual(self.browser.get('/api/state', headers=altered).status_code, 403)
        self.assertEqual(self.browser.get('/api/state', headers=self.headers).status_code, 403)
        self.app.token = 'new-test-instance'
        denied = self.browser.get('/api/state', headers=headers)
        self.assertEqual((denied.status_code, denied.json()['code']), (403, 'session_required'))
        self.assertEqual(self.browser.get('/api/state', headers={'X-Workbench-Token': self.app.token}).status_code, 200)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class SourceTextTests(unittest.TestCase):
    def test_incoming_names_and_diagnostics_are_escaped_in_comparison(self):
        script = gui.UI_ASSETS['/source-compare.js'][0].read_text(encoding='utf-8')
        ws.node_ok("""
const assert = require('node:assert/strict');
const marker = '<img src=x onerror="globalThis.canary=true">';
const nodes = {};
const document = {getElementById: id => nodes[id] ??= {value:'test',addEventListener(_,fn){this.click=fn;}}};
const api = async path => ({rows:[{source_id:marker,family_id:marker,status:marker,
  measured:marker,notes:[marker]}],warnings:[marker],biases:[{code:marker,detail:marker,sources:[marker]}]});
""" + script + """
nodes['source-compare-run'].click();
setImmediate(() => {
  for (const id of ['source-compare-rows','source-compare-detail']) {
    assert.match(nodes[id].innerHTML,/&lt;img/);
    assert.doesNotMatch(nodes[id].innerHTML,/<img|<script/);
  }
});
""")
