"""Issue drafts expose only fixed labels, verified codes and bounded counts."""
import json
import shutil
import sqlite3
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import branding, diagnostics
from proxy_workbench.reports import issue_report
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


PRIVATE = 'PRIVATE-REPORT-CANARY'
UNSAFE = f'/Users/{PRIVATE}/test.log https://{PRIVATE}@192.0.2.7:8080/?token={PRIVATE}'


class ReportTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('unexpected probe')))
        self.enterContext(patch.object(diagnostics, 'local_environment', side_effect=AssertionError('host details')))

    def test_a_text_full_of_backslashes_is_read_at_once(self):
        # Each pair once doubled the time: 26 of them without a closing quote took 20 seconds.
        line = "    'workspace.unblock.err.long': \"" + '\\\\a' * 24
        catalog = 'const messages = {\n  en: {\n    \'workspace.unblock.err.good\': "Said \\"so\\"",\n' + line + '\n  },\n};\n'
        self.addCleanup(issue_report._unblock_sentences.cache_clear)
        issue_report._unblock_sentences.cache_clear()
        began = time.monotonic()
        with patch.object(issue_report, '_APP_JS', Mock(read_text=lambda encoding: catalog)):
            self.assertEqual(issue_report._unblock_sentences('en'), {'good': 'Said \\"so\\"'})
        self.assertLess(time.monotonic() - began, 2)

    def test_strict_projection_cannot_copy_unsafe_text_or_untrusted_numeric_fields(self):
        app = Mock()
        coverage = dict(diagnostic_scope=UNSAFE, sampled=8, rows_total=11, truncated=True, skipped_invalid=True)
        funnel = diagnostics.Funnel(set_state=UNSAFE, stop_reason=UNSAFE,
                                     totals=dict(checked='55', passed=UNSAFE, pending=-2, exported=10**30,
                                                 api_key=UNSAFE, headers=UNSAFE))
        losses = [dict(code='TCP_TIMEOUT', count=2, stage=UNSAFE, title=UNSAFE, action=UNSAFE),
                  dict(code=UNSAFE, count=3), dict(code='UNREACHABLE', count=True),
                  dict(code='TIMEOUT', count=UNSAFE)]
        app._diagnostic_report.return_value = (dict(profile=UNSAFE), coverage, [UNSAFE], funnel, UNSAFE, losses)
        with patch.object(issue_report.sys, 'platform', UNSAFE):
            result = issue_report.preview(app)
        self.assertEqual(list(result), ['summary'])
        lines = result['summary'].splitlines()
        self.assertEqual(lines[:2], [f'Proxy Workbench {branding.PRODUCT_VERSION}', 'OS: Other'])
        self.assertRegex(lines[2], r'^Python: \d+\.\d+\.\d+$')
        self.assertEqual(lines[3:], ['sampled: 8', 'rows_total: 11', 'Sample truncated', 'tcp / TCP_TIMEOUT: 2'])
        app._diagnostic_report.assert_called_once_with(sample=0)
        app.state.assert_not_called()
        app.diagnostics_bundle.assert_not_called()

    def test_database_error_leaves_a_useful_nonidentifying_preview(self):
        app = Mock()
        app._diagnostic_report.side_effect = sqlite3.DatabaseError(UNSAFE)
        report = issue_report.preview(app)['summary']
        self.assertNotIn(PRIVATE, report)
        self.assertIn(branding.PRODUCT_VERSION, report)
        self.assertIn('Diagnostics unavailable', report)

    def test_local_route_requires_auth_and_never_includes_rows_or_log(self):
        row = ws.measurement('http://192.0.2.7:8080', error='TCP_TIMEOUT')
        row['note'] = UNSAFE
        folder = ws.build_data([row], extra_status={'checked': 1, 'passed': 0, 'stop_reason': 'TARGET_UNAVAILABLE',
                                                    'source': UNSAFE, 'notes': UNSAFE})
        self.addCleanup(shutil.rmtree, folder)
        (folder / 'gui-run.log').write_text(UNSAFE, encoding='utf-8')
        server = ws.ServerFixture(folder)
        self.addCleanup(server.close)
        client = server.client
        page = client.get('/').text
        self.assertIn('src="/issue-report.js"', page)
        self.assertIn('id="issue-report"', page.split('id="page-help"', 1)[1])
        self.assertEqual(client.get('/issue-report.js').status_code, 200)
        endpoint = '/api/issue-report'
        self.assertEqual(client.post(endpoint, json={}, headers={'X-Workbench-Token': ''}).status_code, 403)
        for route, payload in ((endpoint, {'text': UNSAFE}), (endpoint + '?body=ignored', {})):
            rejected = client.post(route, json=payload)
            self.assertEqual(rejected.status_code, 400)
            self.assertNotIn(PRIVATE, rejected.text)
        with patch.object(server.app, 'state', side_effect=AssertionError('raw log')):
            response = client.post(endpoint, json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {'summary'})
        text = response.json()['summary']
        for expected in ('Diagnostic scope: published', 'checked: 1', 'passed: 0', 'Stop: TARGET_UNAVAILABLE'):
            self.assertIn(expected, text)
        for marker in (PRIVATE, '192.0.2.', 'http:', '/Users/', str(folder), server.app.token,
                       server.app.gateway_token, ws.profile_id()):
            self.assertNotIn(marker, response.text)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_editor_copy_and_clean_external_navigation_are_separate_actions(self):
        script = ws.panel_script(ws.APP_JS.parent / 'issue-report.js')
        ws.node_ok(HARNESS + script + r"""
(async () => {
  assert.deepEqual([requests.length, copied.length, opened.length], [0,0,0]);
  const dialog = node('dialog'), draft = node('textarea');
  pending.push(async () => ({summary:'Proxy Workbench 3.1.0', secret:'unapproved-field'}));
  await click('Report a problem');
  assert.equal(dialog.open, true);
  assert.equal(draft.disabled, false);
  assert.equal(draft.spellcheck, false);
  assert.match(draft.value, /Steps to reproduce/);
  assert.match(draft.value, /Proxy Workbench 3.1.0/);
  assert.doesNotMatch(draft.value,/unapproved-field/);
  assert.deepEqual(requests,[['/api/issue-report',{}]]);
  const edited = 'repro & body=PRIVATE-EDIT <img src=private> ?title=x';
  draft.value = edited;
  draft.events.input();
  lang = 'ru';
  document.events['pwb:language']();
  assert.equal(draft.value, edited);
  assert.deepEqual([copied,opened],[[],[]]);
  await click('Скопировать отчёт');
  assert.deepEqual(copied, [edited]);
  assert.deepEqual(opened, []);
  await click('Открыть пустую форму GitHub ↗');
  assert.deepEqual(opened, [['https://github.com/DavidVoitenko/proxy-workbench/issues/new',
                            '_blank','noopener,noreferrer']]);
  assert.deepEqual(copied, [edited]);
  assert.equal(requests.length, 1);
  dialog.close();
  assert.equal(draft.value,'');
  let finish;
  pending.push(() => new Promise(resolve => {finish = resolve;}));
  const first = click('Сообщить о проблеме');
  assert.equal(draft.disabled,true);
  dialog.close();
  pending.push(async () => { throw Error('private-error'); });
  await click('Сообщить о проблеме');
  assert.match(draft.value, /Как повторить/);
  assert.doesNotMatch(draft.value, /private-error/);
  draft.value = 'new draft';
  finish({summary:'old draft'});
  await first;
  assert.equal(draft.value,'new draft');
  navigator.clipboard.writeText = async () => {throw Error('private-error');};
  await click('Скопировать отчёт');
  assert.equal(draft.selected, true);
  assert.equal(opened.length, 1);
  assert.equal(requests.length, 3);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")


HARNESS = r"""
const assert = require('node:assert/strict');
let lang = 'en';
const requests = [], pending = [], copied = [], opened = [], elements = [];
const api = (path, body) => { requests.push([path,body]); return pending.shift()(); };
const t = key => key;
const window = {open(...args) {opened.push(args);}};
const navigator = {clipboard:{async writeText(value) {copied.push(value);}}};
const element = tag => ({
  tag, events:{}, open:false, textContent:'', disabled:false, value:'',
  append() {}, setAttribute() {}, setSelectionRange() {}, focus() {},
  select() {this.selected=true;},
  addEventListener(name,fn) {this.events[name]=fn;},
  showModal() {this.open=true;}, close() {this.open=false;this.events.close();},
  set innerHTML(text) {assert.fail('report parsed as HTML');}
});
const node = tag => elements.find(item => item.tag===tag);
const document = element('document');
document.getElementById = id => id === 'issue-report' ? element('div') : null;
document.createElement = tag => { const el=element(tag); elements.push(el); return el; };
function click(label) {
  const button = elements.find(item => item.tag==='button' && item.textContent===label);
  assert.ok(button && !button.disabled, label);
  return button.events.click();
}
"""
