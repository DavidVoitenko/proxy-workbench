"""Playwright tests for the Windows-only one-button Wi-Fi sharing block (#ob-winhot)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub


ROOT = Path(__file__).resolve().parents[2]
WINHOT_IDS = (
    'ob-winhot', 'ob-winhot-toggle', 'ob-winhot-state', 'ob-winhot-details',
    'ob-winhot-network', 'ob-winhot-ssid', 'ob-winhot-pass', 'ob-winhot-password',
)
WINHOT_KEYS = (
    'start', 'stop', 'off', 'on', 'network', 'pass', 'hidden', 'wait',
    'admin', 'vpn', 'adapter', 'busy', 'unsupported', 'failed', 'restore',
)


class WindowsHotspotUiContractTests(unittest.TestCase):
    def test_markup_keys_and_sinks(self):
        src_html = (ROOT / 'frontend/index/unblock.html').read_text(encoding='utf-8')
        built_html = (ROOT / 'proxy_workbench/ui/index.html').read_text(encoding='utf-8')
        for ident in WINHOT_IDS:
            marker = f'id="{ident}"'
            self.assertIn(marker, src_html)
            self.assertIn(marker, built_html)

        en_text = (ROOT / 'frontend/app/en.mjs').read_text(encoding='utf-8')
        ru_text = (ROOT / 'frontend/app/ru.mjs').read_text(encoding='utf-8')
        app_js = (ROOT / 'proxy_workbench/ui/app.js').read_text(encoding='utf-8')
        for suffix in WINHOT_KEYS:
            key = f"'workspace.unblock.winhot.{suffix}'"
            self.assertIn(key, en_text)
            self.assertIn(key, ru_text)
            self.assertIn(key, app_js)
            match = re.search(rf"{re.escape(key)}:\s*\"([^\"]*)\"", ru_text)
            self.assertIsNotNone(match, key)
            self.assertNotIn('—', match.group(1), key)

        home_js = (ROOT / 'proxy_workbench/ui/home-devices.js').read_text(encoding='utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'localStorage'):
            self.assertNotIn(sink, home_js)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_home_devices_hotspot_flow_in_node(self):
        home_js = str(ROOT / 'proxy_workbench/ui/home-devices.js')
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function makeElement(id) {
  const listeners = new Map();
  const attrs = new Map();
  const classes = new Set();
  return {
    id,
    hidden: false,
    disabled: false,
    textContent: '',
    value: '',
    dataset: {},
    childElementCount: 0,
    style: {},
    classList: {
      toggle(name, on) {
        if (on) classes.add(name);
        else classes.delete(name);
      },
      contains(name) { return classes.has(name); },
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    click() {
      for (const fn of listeners.get('click') || []) fn();
    },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k); },
    replaceChildren() {},
    append() {},
    scrollIntoView() {},
    closest() { return { hidden: false }; },
  };
}

const elements = new Map();
const getEl = name => {
  if (!elements.has(name)) elements.set(name, makeElement(name));
  return elements.get(name);
};

let winhotState = undefined;
let currentRoad = 'tv';
let actImpl = async () => ({ status: 'off' });
const calls = [];
let pending = Promise.resolve();

const context = {
  window: {},
  lang: 'en',
  Option: function Option(text, value) { return { text, value }; },
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);

const host = {
  el: getEl,
  label: key => key,
  node: (tag, cls, text) => ({ ...makeElement(tag), textContent: text || '' }),
  button: (key, fn) => { const b = makeElement(key); b.addEventListener('click', fn); return b; },
  write: (node, text) => { node.textContent = text; },
  quoted: text => String(text),
  fault: code => new Error(code),
  saveFile: () => {},
  refresh: async () => {},
  takeRoad: () => {},
  ownApp: async () => null,
  forgetIos: () => {},
  nameOf: item => item.name || '',
  ownKeys: () => [],
  winhot: () => winhotState,
  work: fn => {
    const p = (async () => {
      await fn();
      devices.render();
    })();
    pending = p;
    return p;
  },
  notice: () => {},
  act: async (action, fields) => {
    calls.push({ action, ...fields });
    return actImpl(action, fields);
  },
  inThisNetwork: async () => false,
  render: () => devices.render(),
  busy: () => false,
  wifi: () => ({}),
  road: () => currentRoad,
  iosWay: () => '',
  connected: () => true,
  connectFirst: () => {},
  goodKeys: keys => keys,
  task: async () => ({}),
  jobs: () => [],
};

const devices = context.window.homeDevices(host);

(async () => {
  // 1. Hidden outside Windows and on non-tv road.
  winhotState = undefined;
  currentRoad = 'tv';
  devices.render();
  assert.equal(getEl('winhot').hidden, true);

  winhotState = { status: 'off', running: false };
  currentRoad = 'router';
  devices.render();
  assert.equal(getEl('winhot').hidden, true);

  // 2. Visible on Windows + tv road in off state.
  currentRoad = 'tv';
  devices.render();
  assert.equal(getEl('winhot').hidden, false);
  assert.equal(getEl('winhot-toggle').textContent, 'winhot.start');
  assert.equal(getEl('winhot-details').hidden, true);
  assert.equal(getEl('winhot-state').textContent, 'winhot.off');

  // 3. Backend refuses start with 'vpn'.
  actImpl = async () => ({ status: 'vpn' });
  getEl('winhot-toggle').click();
  await pending;
  assert.equal(getEl('winhot-state').textContent, 'winhot.vpn');
  assert.equal(getEl('winhot-details').hidden, true);

  // 4. Switching to 'restore' clears stale 'vpn' error.
  winhotState = { status: 'restore', running: false };
  devices.render();
  assert.equal(getEl('winhot-state').textContent, 'winhot.restore');
  assert.equal(getEl('winhot-toggle').textContent, 'winhot.stop');

  // 5. Starting cleanly displays SSID/password and 'on' state.
  winhotState = { status: 'off', running: false };
  devices.render();
  actImpl = async (action, fields) => {
    assert.equal(action, 'winhot');
    assert.equal(fields.operation, 'start');
    winhotState = { status: 'on', running: true };
    return { status: 'on', ssid: 'PWB-0123456789', password: 'secret-pass-value-12' };
  };
  getEl('winhot-toggle').click();
  await pending;
  assert.equal(getEl('winhot-details').hidden, false);
  assert.equal(getEl('winhot-ssid').textContent, 'PWB-0123456789');
  assert.equal(getEl('winhot-password').textContent, 'secret-pass-value-12');
  assert.equal(getEl('winhot-state').textContent, 'winhot.on');
  assert.equal(getEl('winhot-toggle').textContent, 'winhot.stop');

  // 6. Leaving wipes credentials; returning while 'on' shows hidden hint.
  devices.leave();
  assert.equal(getEl('winhot-ssid').textContent, '');
  assert.equal(getEl('winhot-password').textContent, '');
  assert.equal(getEl('winhot-details').hidden, true);
  devices.render();
  assert.equal(getEl('winhot-state').textContent, 'winhot.hidden');

  // 7. Leaving while async start is in flight discards late credentials.
  winhotState = { status: 'off', running: false };
  devices.render();
  let release;
  actImpl = () => new Promise(resolve => { release = resolve; });
  getEl('winhot-toggle').click();
  devices.leave();
  winhotState = { status: 'on', running: true };
  release({ status: 'on', ssid: 'PWB-late000000', password: 'late-secret-password' });
  await pending;
  assert.equal(getEl('winhot-ssid').textContent, '');
  assert.equal(getEl('winhot-password').textContent, '');
  assert.equal(getEl('winhot-details').hidden, true);

  // 8. Stopping calls stop and returns to off state.
  actImpl = async (action, fields) => {
    assert.equal(action, 'winhot');
    assert.equal(fields.operation, 'stop');
    winhotState = { status: 'off', running: false };
    return { status: 'off', running: false };
  };
  getEl('winhot-toggle').click();
  await pending;
  assert.equal(getEl('winhot-toggle').textContent, 'winhot.start');
  assert.equal(getEl('winhot-state').textContent, 'winhot.off');
  assert.equal(calls.filter(c => c.action === 'winhot' && c.operation === 'stop').length, 1);
  console.log('OK');
})().catch(err => {
  console.error(err);
  process.exit(1);
});
"""
        done = subprocess.run(['node', '-e', script, home_js], capture_output=True, text=True, timeout=10)
        self.assertEqual(done.returncode, 0, done.stderr or done.stdout)
        self.assertEqual(done.stdout.strip(), 'OK')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WindowsHotspotUiTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        self.context = chrome.new_context(locale='en-US', service_workers='block', viewport=dict(width=1280, height=900))
        self.addCleanup(self.context.close)
        self.context.route('**/*', self._route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.page.on('response', lambda reply: failures.append(reply.url) if reply.status >= 400 and not self.stub.gone else None)
        self.addCleanup(self.assertEqual, failures, [])

    def _route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        route.fulfill(json=self.stub.handle(request.post_data_json))

    def _until(self, condition):
        deadline = time.monotonic() + 8
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), deadline, condition)
            self.page.wait_for_timeout(50)

    def _open_tv(self):
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['core'].update(installed=True)
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.page.goto(self.url + '#unblock')
        self._until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open="phone"]').click()
        self.page.locator('#ob-phone').get_by_role('button', name='TV and console').click()

    def _refresh(self):
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")

    def test_hidden_outside_windows(self):
        from playwright.sync_api import expect
        self._open_tv()
        expect(self.page.locator('#ob-winhot')).to_be_hidden()

    def test_start_hide_on_leave_stop_and_restore_clears_stale_error(self):
        from playwright.sync_api import expect
        self.stub.state['tools']['winhot'] = dict(status='off', running=False)
        self._open_tv()

        box = self.page.locator('#ob-winhot')
        toggle = self.page.locator('#ob-winhot-toggle')
        status = self.page.locator('#ob-winhot-state')
        details = self.page.locator('#ob-winhot-details')

        expect(box).to_be_visible()
        expect(toggle).to_have_text('Share VPN over Wi-Fi')
        expect(details).to_be_hidden()

        # Backend refuses start because VPN settings are not strict enough.
        self.stub.replies['winhot'] = lambda body: dict(ok=True, status='vpn')
        toggle.click()
        expect(status).to_contain_text('Entire computer')
        expect(details).to_be_hidden()

        # If backend enters restore after an earlier start error, stale error must clear.
        self.stub.state['tools']['winhot'] = dict(status='restore', running=False)
        self._refresh()
        expect(status).to_contain_text('previous settings')
        expect(toggle).to_have_text('Turn off Wi-Fi sharing and restore settings')

        # Return to off and start successfully.
        self.stub.state['tools']['winhot'] = dict(status='off', running=False)
        self._refresh()
        expect(toggle).to_have_text('Share VPN over Wi-Fi')

        def handle_winhot(body):
            if body['operation'] == 'start':
                self.stub.state['tools']['winhot'] = dict(status='on', running=True)
                return dict(ok=True, status='on', ssid='PWB-0123456789', password='secret-pass-value-12')
            self.stub.state['tools']['winhot'] = dict(status='off', running=False)
            return dict(ok=True, status='off', running=False)

        self.stub.replies['winhot'] = handle_winhot
        toggle.click()
        expect(details).to_be_visible()
        expect(self.page.locator('#ob-winhot-ssid')).to_have_text('PWB-0123456789')
        expect(self.page.locator('#ob-winhot-password')).to_have_text('secret-pass-value-12')
        expect(toggle).to_have_text('Turn off Wi-Fi sharing and restore settings')

        # Leaving TV road clears credentials from DOM and shows the hidden hint on return.
        self.page.locator('#ob-phone-os-router').click()
        self.page.locator('#ob-phone-os-tv').click()
        expect(details).to_be_hidden()
        expect(self.page.locator('#ob-winhot-ssid')).to_have_text('')
        expect(self.page.locator('#ob-winhot-password')).to_have_text('')
        expect(status).to_contain_text('To see a new password')

        # Stop restores off state and button label.
        toggle.click()
        expect(toggle).to_have_text('Share VPN over Wi-Fi')
        stops = [call for call in self.stub.calls if call['action'] == 'winhot' and call.get('operation') == 'stop']
        self.assertEqual(len(stops), 1)
