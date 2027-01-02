""""Find" works as soon as the settings are there. It does not wait for the first state of the service."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const turn = () => new Promise(resolve => setImmediate(resolve));

function createEnv(initialSettings) {
  const nodes = {}, events = {}, calls = [];
  const $ = id => nodes[id] ??= {
    value: '', dataset: {}, textContent: '', attributes: {}, disabled: true, hidden: false,
    setAttribute(k, v) { this.attributes[k] = v; },
    getAttribute(k) { return this.attributes[k]; },
    removeAttribute(k) { delete this.attributes[k]; },
    hasAttribute(k) { return k in this.attributes; },
    addEventListener(name, fn) { this[name] = fn; },
    reportValidity() { return true; },
    focus() {},
  };
  const nav = ['scan', 'results', 'gateway', 'sources', 'keys'].map(tab => ({dataset: {tab}}));
  const context = {
    $, state: {}, currentTab: 'scan', lang: 'en', settings: initialSettings, URL,
    presets: {quick: {attempts: 1}},
    TARGET_PRESETS: [{name: 'Telegram', url: 'https://service.invalid/', statuses: [200]}],
    t: (key, values) => wordsIn('en')(key, values),
    poll: () => {}, toast: () => {},
    getSettings: () => ({source_timeout: 60, watch: 10, denylist: ''}),
    window: {confirm: () => false},
    navigator: {clipboard: {writeText: async () => {}}},
    localStorage: {getItem: () => null, setItem: () => {}},
    document: {
      querySelectorAll: () => nav,
      addEventListener: (name, fn) => { (events[name] ??= []).push(fn); },
      dispatchEvent: evt => { (events[evt.type] || []).forEach(fn => fn(evt)); },
    },
    api: async (path, body) => {
      calls.push({path, body});
      if (path === '/api/schedules') return new Promise(() => {}); // Never resolves yet.
      if (path === '/api/api-keys') return new Promise(() => {});
      if (path === '/api/start') return {id: 'fast-job'};
      assert.fail('unexpected api call: ' + path);
    },
  };
  vm.runInNewContext(source, context);
  return {context, $, events, calls};
}

(async () => {
  // The state has not come yet, and neither have the schedules and keys.
  const a = createEnv({denylist: ''});
  assert.equal(a.$('quick-run').disabled, false);
  assert.equal(a.$('quick-customize').disabled, false);
  a.$('quick-goal').value = 'telegram';
  a.$('quick-count').value = '20';
  await a.$('quick-form').submit({preventDefault() {}});
  await turn();
  const startCall = a.calls.find(c => c.path === '/api/start');
  assert.ok(startCall, 'submit must proceed once settings arrived');
  assert.equal(startCall.body.quick_start, true);

  // The settings come after the script.
  const b = createEnv(undefined);
  assert.equal(b.$('quick-run').disabled, true);
  b.context.settings = {denylist: ''};
  b.context.document.dispatchEvent({type: 'pwb:settings'});
  assert.equal(b.$('quick-run').disabled, false);
  assert.equal(b.$('quick-customize').disabled, false);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""


class QuickStartEarly(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_find_needs_only_the_settings(self):
        page = (ws.ROOT / 'frontend/app/entry.js').read_text(encoding='utf-8')
        self.assertIn("fill(initialSettings);\n    document.dispatchEvent(new Event('pwb:settings'));", page)
        source = json.dumps(gui.UI_ASSETS['/quick-start.js'][0].read_text(encoding='utf-8'))
        ws.node_ok(ws.words_js('quickStart.') + 'const source = ' + source + ';\n' + HARNESS)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RealPage(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.server = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=['--no-proxy-server'])
        self.addCleanup(self.browser.close)

    def page(self, language='en', width=1280):
        page = self.browser.new_page(viewport=dict(width=width, height=844), service_workers='block')
        page.set_default_timeout(90000)           # A busy computer needs a while for the first page.
        self.addCleanup(page.close)
        page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{language}'); localStorage.setItem('proxy-workbench-start-tab', 'scan')")
        return page

    def test_find_can_be_pressed_before_the_first_state(self):
        from playwright.sync_api import expect
        page, waiting = self.page(), []
        page.route('**/api/state*', lambda route: waiting.append(route))
        page.goto(self.url + '#scan')
        expect(page.locator('#quick-run')).to_be_enabled(timeout=20000)
        for route in waiting:
            route.continue_()
        page.unroute('**/api/state*')
        page.wait_for_timeout(1500)
        expect(page.locator('#quick-run')).to_be_enabled()

    def test_the_sign_of_the_address_never_lies_on_the_words(self):
        for language, width in (('ar', 390), ('ar', 1280), ('ru', 390)):
            page = self.page(language, width)
            page.goto(self.url + '#scan')
            page.locator('#quick-url').wait_for()
            for typed in ('', 'https://example.org/a/long/address'):
                with self.subTest(language=language, width=width, typed=typed):
                    page.fill('#quick-url', typed)
                    self.assertTrue(page.evaluate('''() => {
                        const field = document.querySelector('#quick-url'), box = field.getBoundingClientRect(), style = getComputedStyle(field);
                        const sign = document.querySelector('#shell-site svg').getBoundingClientRect();
                        return sign.right <= box.left + parseFloat(style.paddingLeft) || sign.left >= box.right - parseFloat(style.paddingRight); }'''))


if __name__ == '__main__':
    unittest.main()
