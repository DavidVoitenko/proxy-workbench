"""Verify quick-start.js enables Find as soon as settings arrive, before pwb:state."""
import json
import shutil
import unittest

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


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
  // Case 1: settings already present, state.running undefined, schedules/keys pending.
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

  // Case 2: settings arrive later via pwb:settings without pwb:state.
  const b = createEnv(undefined);
  assert.equal(b.$('quick-run').disabled, true);
  b.context.settings = {denylist: ''};
  b.context.document.dispatchEvent({type: 'pwb:settings'});
  assert.equal(b.$('quick-run').disabled, false);
  assert.equal(b.$('quick-customize').disabled, false);

  // Case 3: settings arrive later via pwb:collection without pwb:state.
  const c = createEnv(undefined);
  assert.equal(c.$('quick-run').disabled, true);
  c.context.settings = {denylist: ''};
  c.context.document.dispatchEvent({type: 'pwb:collection'});
  assert.equal(c.$('quick-run').disabled, false);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""


class QuickStartFastEnableTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_quick_run_enables_from_first_settings(self):
        source = json.dumps(gui.UI_ASSETS['/quick-start.js'][0].read_text(encoding='utf-8'))
        ws.node_ok(ws.words_js('quickStart.') + 'const source = ' + source + ';\n' + HARNESS)


if __name__ == '__main__':
    unittest.main()
