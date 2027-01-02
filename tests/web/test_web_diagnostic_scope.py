"""Diagnostics and local bundle previews must describe the same saved profile."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base import diagnostics
from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


NOW = 1_800_000_000
PROFILE = ws.profile_id()
OTHER_CONFIG = dict(ws.PROFILE_CONFIG, attempts=1)
OTHER = ws.profile_id(OTHER_CONFIG)


def measurement(i, age, error=None):
    return ws.measurement(f'http://item{i}.invalid:8080', now=NOW, age=age, error=error)


class DiagnosticScopeTests(unittest.TestCase):
    def start(self, rows, *, publish=True, passed=0):
        status = dict(checked=len(rows), scope_candidates=len(rows), passed=passed)
        self.home = ws.build_data(rows, now=NOW, publish=publish, extra_status=status)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        self.last = self.home / 'last-profile.txt'
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.clock = self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.enterContext(patch.object(diagnostics, 'local_environment', return_value={'platform': 'synthetic'}))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('unexpected probe')))

    def add_other_profile(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            fixture.store_profile(conn, OTHER, OTHER_CONFIG)
            for i in range(1, 8):
                item = measurement(i, i, 'AUTH_FAILED')
                fixture.store_result(conn, (OTHER, item['proxy'], item))
        self.last.write_text(OTHER, encoding='utf-8')

    def read(self):
        report = self.server.client.get('/api/diagnostics', params={'lang': 'en'})
        preview = self.server.client.post('/api/diagnostics/bundle', json={'action': 'preview'})
        for response in (report, preview):
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('PRIVATE-', response.text)
        view, data = report.json(), preview.json()
        self.assertFalse(data['saved'])
        self.assertTrue(data['canary_clean'])
        self.assertFalse((self.home / 'diagnostics').exists())
        payload = json.loads(data['text'])
        self.assertEqual(data['total'], payload['rows']['total'])
        self.assertEqual(data['sample'], len(payload['rows']['items']))
        self.assertEqual(data['sample'], payload['rows']['sampled'])
        if view['truncated']:
            self.assertTrue(data['truncated'])
        return view, payload

    def test_health_includes_limits_and_saved_control_without_probing(self):
        rows = [measurement(1, 10)]
        self.start(rows, passed=1)
        report, _ = self.read()
        checks = {item['name']: item for item in report['health']['checks']}
        self.assertIn('limits', checks)
        self.assertTrue(checks['limits']['ok'])
        self.assertEqual(checks['limits']['detail'], f'control_requests={diagnostics.DEFAULT_CONTROL_LIMITS.total_requests}')
        self.assertNotIn('control', checks)

        with closing(sqlite3.connect(self.path)) as conn, conn:
            job_id = 'a' * 20
            conn.execute(
                'INSERT OR IGNORE INTO job(id, kind, state, scope_json, collection_id, profile_id, profile_revision, created_at) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (job_id, 'run', 'succeeded', '{}', 'public-base', PROFILE, 1, NOW - 5),
            )
            payload_ok = json.dumps({
                'binding': 'test',
                'facts': {'state': 'ok', 'code': None, 'probes': [{'ok': True}, {'ok': True}]},
            })
            conn.execute(
                'INSERT OR REPLACE INTO checkpoint(job_id, name, at, state_json) VALUES (?, ?, ?, ?)',
                (job_id, 'direct_http_v1', NOW - 2, payload_ok),
            )
        report_ok, _ = self.read()
        checks_ok = {item['name']: item for item in report_ok['health']['checks']}
        self.assertIn('control', checks_ok)
        self.assertTrue(checks_ok['control']['ok'])
        self.assertEqual(checks_ok['control']['detail'], 'ok')

        with closing(sqlite3.connect(self.path)) as conn, conn:
            payload_outage = json.dumps({
                'binding': 'test',
                'facts': {'state': 'target_outage', 'code': 'TARGET_OUTAGE', 'probes': [{'ok': False}]},
            })
            conn.execute(
                'UPDATE checkpoint SET at=?, state_json=? WHERE job_id=? AND name=?',
                (NOW - 1, payload_outage, 'a' * 20, 'direct_http_v1'),
            )
        report_outage, _ = self.read()
        checks_outage = {item['name']: item for item in report_outage['health']['checks']}
        self.assertIn('control', checks_outage)
        self.assertFalse(checks_outage['control']['ok'])
        self.assertEqual(checks_outage['control']['code'], 'TARGET_OUTAGE')

        with closing(sqlite3.connect(self.path)) as conn, conn:
            payload_skipped = json.dumps({
                'binding': 'test',
                'facts': {'state': 'skipped', 'code': None, 'probes': []},
            })
            conn.execute(
                'UPDATE checkpoint SET at=?, state_json=? WHERE job_id=? AND name=?',
                (NOW, payload_skipped, 'a' * 20, 'direct_http_v1'),
            )
        report_skipped, _ = self.read()
        checks_skipped = {item['name']: item for item in report_skipped['health']['checks']}
        self.assertNotIn('control', checks_skipped)

    def test_diagnostic_control_does_not_resurrect_stale_row_or_echo_unknown_code(self):
        rows = [measurement(1, 10)]
        self.start(rows, passed=1)
        job_old, job_new = 'a' * 20, 'b' * 20
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for job_id, created_at in ((job_old, NOW - 20), (job_new, NOW - 5)):
                conn.execute(
                    'INSERT OR IGNORE INTO job(id, kind, state, scope_json, collection_id, profile_id, profile_revision, created_at) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                    (job_id, 'run', 'succeeded', '{}', 'public-base', PROFILE, 1, created_at),
                )
            old_payload = json.dumps({
                'binding': 'test',
                'facts': {'state': 'target_outage', 'code': 'TARGET_OUTAGE', 'probes': [{'ok': False}]},
            })
            oversized = json.dumps({
                'binding': 'test',
                'facts': {'state': 'ok', 'code': None, 'probes': [{'ok': True}], 'pad': 'x' * 1200},
            })
            conn.execute(
                'INSERT OR REPLACE INTO checkpoint(job_id, name, at, state_json) VALUES (?, ?, ?, ?)',
                (job_old, 'direct_http_v1', NOW - 10, old_payload),
            )
            conn.execute(
                'INSERT OR REPLACE INTO checkpoint(job_id, name, at, state_json) VALUES (?, ?, ?, ?)',
                (job_new, 'direct_http_v1', NOW - 1, oversized),
            )
        report, _ = self.read()
        checks = {item['name']: item for item in report['health']['checks']}
        self.assertNotIn('control', checks)

        with closing(sqlite3.connect(self.path)) as conn, conn:
            unknown_payload = json.dumps({
                'binding': 'test',
                'facts': {'state': 'target_outage', 'code': 'not_a_real_code_secret', 'probes': [{'ok': False}]},
            })
            conn.execute(
                'UPDATE checkpoint SET at=?, state_json=? WHERE job_id=? AND name=?',
                (NOW, unknown_payload, job_new, 'direct_http_v1'),
            )
        report_unknown, _ = self.read()
        checks_unknown = {item['name']: item for item in report_unknown['health']['checks']}
        self.assertIn('control', checks_unknown)
        self.assertEqual(checks_unknown['control']['detail'], 'TARGET_OUTAGE')
        self.assertNotIn('not_a_real_code_secret', checks_unknown['control']['detail'])

    def test_newer_other_profile_cannot_change_published_failures_or_zero_explanation(self):
        # No successful address entered ranked.json. The failures still belong to this run.
        rows = [dict(measurement(i, 60 + i, 'UNREACHABLE'), published=False) for i in range(1, 4)]
        rows[0]['samples'][0]['headers'] = {'Authorization': 'PRIVATE-test-header'}
        self.start(rows)
        baseline = self.read()
        self.add_other_profile()
        report, bundle = self.read()
        self.assertEqual(report['zero']['code'], 'UNREACHABLE')
        self.assertEqual((report['entry'], report['lost'], report['rows_total']), (3, 3, 3))
        self.assertEqual((report['totals']['checked'], report['totals']['passed']), (3, 0))
        self.assertEqual(bundle['zero_result']['code'], 'UNREACHABLE')
        self.assertEqual(bundle['funnel']['totals'], report['totals'])
        self.assertEqual(bundle['rows']['total'], 3)
        self.assertCountEqual([(r['profile_id'], r['proxy']) for r in bundle['rows']['items']],
                              [(PROFILE, r['proxy']) for r in rows])
        self.assertEqual((report, bundle), baseline)

    def test_address_limit_uses_latest_measurement_before_decoding_and_honors_publication_totals(self):
        rows = [measurement(i, age) for i, age in enumerate((20, 10, 30, 40, 50), 1)]
        self.start(rows, passed=5)
        self.clock.return_value = NOW + 2000  # None of the five published successes is fresh now.
        with closing(sqlite3.connect(self.path)) as conn, conn:
            # An older higher revision loses, a tie prefers the higher revision,
            # and the unreadable newest record must not resurrect its predecessor.
            for i, age in ((1, 25), (2, 10), (3, 1)):
                item = measurement(i, age, 'AUTH_FAILED')
                fixture.store_result(conn, (PROFILE, item['proxy'], item), access_revision=2)
            conn.execute("UPDATE results SET payload='{PRIVATE-broken' WHERE proxy=? AND access_revision=2",
                         (rows[2]['proxy'],))
        with patch.object(self.server.app, 'DIAGNOSTIC_ROWS', 3):
            report, bundle = self.read()
        self.assertEqual((report['rows_total'], report['sampled'], report['entry']), (5, 2, 2))
        self.assertIs(report['truncated'], True)
        self.assertIs(type(report['skipped_invalid']), int)
        self.assertEqual(report['skipped_invalid'], 1)
        self.assertEqual((report['totals']['checked'], report['totals']['passed']), (5, 5))
        self.assertEqual(bundle['funnel']['totals'], report['totals'])
        self.assertEqual(bundle['rows']['total'], 5)
        self.assertCountEqual([(r['proxy'], r['access_revision']) for r in bundle['rows']['items']],
                              [(rows[0]['proxy'], 1), (rows[1]['proxy'], 2)])
        with patch.object(self.server.app, 'DIAGNOSTIC_ROWS', 5):
            full, _ = self.read()
        self.assertEqual((full['rows_total'], full['sampled'], full['skipped_invalid']), (5, 4, 1))
        self.assertFalse(full['truncated'])

    def test_without_publication_an_ambiguous_database_never_combines_profiles(self):
        self.start([measurement(1, 30, 'UNREACHABLE')], publish=False)
        self.last.rename(self.home / 'unused-profile.txt')
        report, bundle = self.read()
        self.assertEqual(report['rows_total'], 1)
        self.assertEqual(bundle['rows']['items'][0]['profile_id'], PROFILE)
        self.add_other_profile()
        report, bundle = self.read()
        self.assertEqual(report['rows_total'], 7)
        self.assertEqual({r['profile_id'] for r in bundle['rows']['items']}, {OTHER})
        self.last.write_text('', encoding='utf-8')
        self.assert_empty_scope()

    def test_broken_publication_never_uses_last_profile_as_fallback(self):
        self.start([measurement(1, 30)], passed=1)
        self.add_other_profile()
        (self.home / 'exports' / 'current.json').write_text('{"generation":".generation-gone"}', encoding='utf-8')
        self.assert_empty_scope()

    def assert_empty_scope(self):
        report, bundle = self.read()
        self.assertEqual((report['rows_total'], report['sampled'], report['entry']), (0, 0, 0))
        self.assertFalse(report['truncated'])
        self.assertEqual(bundle['rows']['total'], 0)
        self.assertEqual(bundle['rows']['items'], [])

    def test_saving_the_preview_keeps_its_profile_and_never_substitutes_for_blank_edits(self):
        self.start([measurement(1, 25)], publish=False)
        client = self.server.client
        route = '/api/diagnostics/bundle'
        original = client.post(route, json=dict(action='preview')).json()['text']
        self.add_other_profile()
        for bad in ('', '  ', 'null', '[]', '{"x":1,"x":2}', '{"x":NaN}',
                    json.dumps({'canary': str(self.server.app.token)})):
            response = client.post(route, json=dict(action='save', text=bad, name='blank.json'))
            self.assertEqual(response.status_code, 400)
            self.assertFalse((self.home / 'diagnostics' / 'blank.json').exists())
        with patch.object(self.server.app, '_diagnostic_report', side_effect=AssertionError('re-read scope')):
            response = client.post(route, json=dict(action='save', text=original, name='checked.json'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total'], 1)
        saved = (self.home / 'diagnostics' / 'checked.json').read_text(encoding='utf-8')
        self.assertEqual(saved, original)
        self.assertNotIn(OTHER, saved)
        self.assertEqual(len(json.loads(saved)['rows']['items']), 1)

    def test_bundle_limits_examples_independently_of_the_address_count(self):
        self.start([measurement(i, i + 10) for i in range(75)], passed=75)
        report, bundle = self.read()
        self.assertEqual(report['sampled'], 75)
        self.assertFalse(report['truncated'])
        self.assertEqual(bundle['rows']['total'], 75)
        self.assertEqual(bundle['rows']['sampled'], diagnostics.DEFAULT_BUNDLE_SAMPLE)
        self.assertEqual(bundle['rows']['items'][0]['proxy'], measurement(0, 10)['proxy'])


@unittest.skipUnless(shutil.which('node'), 'node is required')
class DiagnosticPanelTests(unittest.TestCase):
    def test_only_the_latest_report_is_shown_and_saving_uses_the_reviewed_text(self):
        script = (ws.js_slice('function applyProgressWidths(', 'function jobProgressBar(')
                  + ws.js_slice('function failureText(', 'function serverCodeText(')
                  + ws.js_slice('let diagState =', "// Protection from strangers' servers"))
        ws.node_ok(r"""
const assert = require('node:assert/strict');
const fields={}, lang='en', fmt=String, calls=[], replies=[];
const $=id=>fields[id]??={disabled:false,hidden:false,textContent:'',value:'',checked:false,innerHTML:'',querySelectorAll:()=>[]};
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const messages = {en: {'workspace.failure.UNREACHABLE.title': 'Local failure',
  'workspace.failure.UNREACHABLE.action': 'Local advice'}};
const toast=()=>{}, serverText=s=>s, api=async(url,payload)=>{calls.push({url,payload});return replies.shift()();};
""" + script + r"""
(async()=>{
  setupDiagnosticsListeners();
  let resolve;
  replies.push(()=>new Promise(r=>resolve=r));
  const pending=loadDiagnostics();
  const view={diagnostic_scope:'published',sampled:2,rows_total:5,skipped_invalid:1,truncated:true,
    totals:{checked:5,passed:1,exported:0},zero:{code:'UNREACHABLE',summary:'Offline',action:'Check'},
    stages:[{stage:'tcp',entered:0,lost:3,reasons:{UNREACHABLE:3}}]};
  replies.push(()=>view);
  await loadDiagnostics();
  resolve({diagnostic_scope:'broken'});
  await pending;
  assert.equal($('diag-zero-code').textContent,'UNREACHABLE');
  assert.equal($('diag-zero-summary').textContent,'Local failure');
  assert.equal($('diag-zero-action').textContent,'Local advice');
  const label=$('diag-coverage').textContent;
  assert.match(label,/diag.published/);
  assert.match(label,/diag.sample 2 5/);
  assert.match(label,/diag.truncated 3/);
  assert.match(label,/diag.skipped 1/);
  assert.match(label,/diag.exported 0/);
  assert.doesNotMatch($('diag-funnel').innerHTML,/-3|NaN|Infinity|diag.kept/);
  renderFunnel({diagnostic_scope:'ambiguous'});
  assert.equal($('diag-coverage').textContent,'diag.ambiguous');
  assert.ok($('diag-zero').hidden);
  replies.push(()=>{throw Error('PRIVATE-failure');});
  await loadDiagnostics();
  assert.equal($('diag-funnel').textContent,'diag.readFailed');
  assert.ok($('diag-coverage').hidden);
  const original='{"report":"reviewed"}';
  replies.push(()=>({text:original}),()=>({name:'one.json',path:'/test'}));
  await $('diag-bundle').onclick();
  await $('diag-bundle-save').onclick();
  assert.equal(calls.at(-1).payload.text,original);
  $('diag-bundle-edit').checked=true;
  $('diag-bundle-text').value='{}';
  replies.push(()=>({name:'one.json',path:'/test'}));
  await $('diag-bundle-save').onclick();
  assert.equal(calls.at(-1).payload.text,'{}');
  replies.push(()=>{throw Error('unavailable');});
  await $('diag-bundle').onclick();
  assert.ok($('diag-bundle-save').disabled);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
