"""The collection button must show durable progress at the point of action."""
import unittest

from tests.support import web_support as ws


PRELUDE = r"""
const assert = require('node:assert/strict');
const nodes = {
  'collect-status': {hidden: true, textContent: '', classList: {toggle(){}}},
  'collect-report': {hidden: true},
};
const $ = id => nodes[id] || null;
const t = (key, values={}) => key + JSON.stringify(values);
const fmt = value => String(value);
const serverText = value => value;
let settings = {targets: [{url: 'https://example.com/'}]};
let state = {};
let stateTag = 'old';
let polling = false;
const document = {hidden: false, querySelector(){return null;}};
const numeric = [];
const zones = () => [];
const statuses = value => [200];
const syncResultControls = () => {};
const setBusy = () => {};
const toast = () => {};
const showTab = () => {};
let __api = async () => ({id: 'new'});
const api = (...args) => __api(...args);
let __poll = async () => {};
const poll = () => __poll();
const UNCHANGED = Symbol('unchanged');
function renderState(value) { renderCollectStatus(value); }
"""


class CollectionFeedbackTests(unittest.TestCase):
    def run_js(self, body, *, polling=False):
        source = ws.js_slice('function getSettings(', 'function updateIdentity()')
        source += ws.js_slice('const collectFeedback =', 'function setBusy(active)')
        if polling:
            source += ws.js_slice('let stateRevision =', 'async function readStateStream(')
        prelude = PRELUDE.replace('const poll = () => __poll();', '') if polling else PRELUDE
        ws.node_ok(prelude + source + '\n(async () => {\n' + body + '\n})().catch(error => { console.error(error); process.exitCode = 1; });')

    def test_start_is_visible_before_request_and_ignores_previous_success(self):
        self.run_js(r"""
state = {job: {id: 'old', action: 'collect'}, progress: {phase: 'complete', candidates: 99}};
renderCollectStatus(state);
let release;
__api = (path, body) => {
  assert.equal(path, '/api/start');
  assert.equal(body.action, 'collect');
  assert.match(nodes['collect-status'].textContent, /^collect.starting/);
  return new Promise(resolve => release = resolve);
};
const pending = start('collect');
renderCollectStatus(state);
assert.match(nodes['collect-status'].textContent, /^collect.starting/);
release({id: 'new'});
await pending;
renderCollectStatus(state);
assert.match(nodes['collect-status'].textContent, /^collect.starting/);
""")

    def test_finished_stream_event_can_arrive_before_start_returns(self):
        self.run_js(r"""
__api = async () => {
  state = {job: {id: 'new', action: 'collect'}, progress: {phase: 'complete', candidates: 7}};
  renderCollectStatus(state);
  return {id: 'new'};
};
await start('collect');
assert.match(nodes['collect-status'].textContent, /collect.complete.*"count":"7"/);
""")

    def test_live_and_complete_counts_ignore_stale_export(self):
        self.run_js(r"""
await start('collect');
renderCollectStatus({running: true, job: {id: 'new', action: 'collect'}, progress: {phase: 'collecting', sources_done: 2, sources_total: 3, candidates: 8}, export: {passed: 100, candidates: 100}});
assert.match(nodes['collect-status'].textContent, /collect.live.*"done":"2".*"total":"3".*"count":"8"/);
renderCollectStatus({running: false, job: {id: 'new', action: 'collect', exit_code: 0}, progress: {phase: 'complete', candidates: 8}, export: {state: 'error', candidates: 100}});
assert.match(nodes['collect-status'].textContent, /collect.complete.*"count":"8"/);
assert.equal(nodes['collect-report'].hidden, false);
""")

    def test_empty_and_failed_sources_are_explicit_even_with_previous_addresses(self):
        self.run_js(r"""
renderCollectStatus({job: {action: 'collect', id: 'empty'}, progress: {phase: 'complete', candidates: 0}});
assert.match(nodes['collect-status'].textContent, /^collect.empty/);
renderCollectStatus({job: {action: 'collect', id: 'empty'}, progress: {phase: 'complete', candidates: 12}, sources: {sources: [{rows: 0, complete: false, error: 'SOURCE_TIMEOUT'}]}});
assert.match(nodes['collect-status'].textContent, /collect.empty.*"count":"12".*collect.sourceErrors.*"count":"1"/);
""")

    def test_start_failure_survives_old_success_poll(self):
        self.run_js(r"""
__api = async () => {throw new Error('bad source');};
await start('collect');
renderCollectStatus({job: {id: 'old', action: 'collect'}, progress: {phase: 'complete', candidates: 10}});
assert.match(nodes['collect-status'].textContent, /collect.failed.*bad source/);
assert.equal(nodes['collect-status'].hidden, false);
""")

    def test_worker_error_and_stop_are_visible(self):
        self.run_js(r"""
renderCollectStatus({job: {id: 'broken', action: 'collect', exit_code: 2}, progress: {phase: 'error'}});
assert.match(nodes['collect-status'].textContent, /collect.failed.*collect.workerError/);
renderCollectStatus({job: {id: 'broken', action: 'collect', exit_code: 130}, progress: {phase: 'stopped', candidates: 2}});
assert.match(nodes['collect-status'].textContent, /collect.stopped.*"count":"2"/);
""")

    def test_terminal_uses_current_source_rows_before_previous_report(self):
        self.run_js(r"""
const old = {sources: [{rows: 99, complete: true}]};
renderCollectStatus({job: {id: 'current', action: 'collect'}, progress: {phase: 'complete', candidates: 99, sources: [{rows: 3, accepted: 0, complete: true}]}, sources: old});
assert.match(nodes['collect-status'].textContent, /^collect.empty/);
renderCollectStatus({job: {id: 'current', action: 'collect', exit_code: 130}, progress: {phase: 'stopped', candidates: 99, sources: [{rows: 0, complete: false, error: 'SOURCE_TIMEOUT'}]}, sources: old});
assert.match(nodes['collect-status'].textContent, /collect.stopped.*collect.sourceErrors/);
""")

    def test_poll_disconnect_is_visible_and_recovers(self):
        self.run_js(r"""
await start('collect');
__api = async () => {throw new Error('network lost');};
await poll();
assert.match(nodes['collect-status'].textContent, /collect.disconnected.*network lost/);
assert.equal(stateTag, null);
__api = async () => ({etag: 'new', value: {running: true, job: {id: 'new', action: 'collect'}, progress: {phase: 'collecting', candidates: 3}}});
await poll();
assert.match(nodes['collect-status'].textContent, /^collect.live/);
""", polling=True)

    def test_collection_uses_saved_targets_while_scan_validates_draft(self):
        self.run_js(r"""
let headers = '{}';
const draft = {querySelector(selector) {return {value: selector.includes('headers') ? headers : ''};}};
nodes.targets = {children: [draft]};
assert.deepEqual(getSettings({collectOnly: true}).targets, settings.targets);
assert.throws(() => getSettings(), /error.urlRequired/);
headers = '{broken';
assert.deepEqual(getSettings({collectOnly: true}).targets, settings.targets);
assert.throws(() => getSettings(), /error.headersJson/);
assert.equal(headers, '{broken');
let posted;
__api = async (path, body) => {posted = body; return {id: 'new'};};
await start('collect');
assert.deepEqual(posted.settings.targets, [{url: 'https://example.com/'}]);
""")


if __name__ == '__main__':
    unittest.main()
