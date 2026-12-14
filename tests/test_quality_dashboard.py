"""Quality history tests, using only local synthetic observations."""
import json
from pathlib import Path
import shutil
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench import db, gui, proxytool, quality
from tests import web_support as ws


class QualityDashboardTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.rows = [ws.measurement(proxy, now=self.now, age=0) for proxy in
                     ('http://192.0.2.1:8080', 'socks5://[2001:db8::1]:8080')]
        self.home = ws.build_data(self.rows, now=self.now)
        self.addCleanup(shutil.rmtree, self.home)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        self.conn = proxytool.open_db(self.home / 'proxies.sqlite3')
        self.addCleanup(self.conn.close)

    def save(self, age=0, index=0, passed=True, **changes):
        at = self.now - age
        row = dict(self.rows[index], checked_at=at, history={'last_ok': at if passed else at - 90},
                   note='private note', samples=[])
        row.update(changes)
        return proxytool.record_observation(
            self.conn, row, job_id=None, endpoint_id=db.endpoint_id(row['proxy']),
            access=proxytool.PUBLIC_ACCESS, profile=row['profile_id'], profile_revision=row['profile_revision'])

    def read(self, **params):
        self.conn.commit()
        with patch.object(quality, 'time') as clock:
            clock.time.return_value = self.now
            return quality.dashboard(self.app, {k: [str(v)] for k, v in params.items()})

    def test_recorded_outcomes_unique_endpoints_and_success_latency(self):
        self.save(age=500, latency_ms=0, min_target_reliability=0)
        self.save(age=400, latency_ms=150)
        self.save(age=300, latency_ms=None)
        self.save(age=200, passed=False, latency_ms=9000, error='UNREACHABLE')
        self.save(age=100, index=1, passed=False, history={'last_ok': None},
                  samples=[{'ok': False, 'error_code': 'TCP_TIMEOUT'}])
        self.save(age=10, passed=False, error='HTTP_502')
        self.save(age=0, passed=False, error='private error')
        result = self.read()
        self.assertEqual(result['totals'], dict(checks=7, passed=3, failed=4, unique=2,
                                              latency_count=2, median_ms=75, p95_ms=150))
        self.assertEqual(result['failures'], dict(timeout=1, connection=1, http=1, other=1))
        self.assertEqual(result['days'], 7)
        self.assertEqual(len(result['buckets']), 7)
        self.assertEqual(result['buckets'][-1]['checks'], 7)
        self.assertFalse(result['limited'])
        body = json.dumps(result, allow_nan=False)
        for marker in ('private', '192.0.2.1', '2001:db8', 'proxy', self.rows[0]['profile_id'],
                       db.endpoint_id(self.rows[0]['proxy'])):
            self.assertNotIn(marker, body)

    def test_rolling_periods_include_both_edges_and_do_not_double_count(self):
        day = quality.DAY
        for age in (-1, 0, 3600, day, day + 1, 7 * day, 30 * day, 30 * day + 1):
            self.save(age)
        for days, interval, length, checks in ((1, 3600, 24, 3), (7, day, 7, 5), (30, day, 30, 6)):
            result = self.read(days=days)
            self.assertEqual(len(result['buckets']), length)
            self.assertEqual(result['start'], self.now - days * day)
            self.assertEqual(result['interval'], interval)
            self.assertEqual(result['totals']['checks'], checks)
            self.assertEqual(sum(b['checks'] for b in result['buckets']), checks)
            self.assertEqual(result['buckets'][0]['checks'], 1)
        self.assertEqual(self.read(days=1)['buckets'][-1]['checks'], 2)
        for invalid in ('2', '1.0', '7d', '-1'):
            with self.assertRaises(ValueError):
                self.read(days=invalid)
        with self.assertRaises(ValueError):
            quality.dashboard(self.app, {'days': ['1', '7']})

    def test_profile_revision_network_collection_and_consumer_identity(self):
        ws.publish_generation(self.home, self.rows, ws.profile_id(), now=self.now,
                              extra={'profile_revision': 3, 'network_id': 'lab'})
        for change in ({}, {'network_id': 'default'}, {'collection_id': 'other'},
                       {'access_id': 'other'}, {'access_revision': 2},
                       {'profile_revision': 1}, {'profile_id': 'other'}):
            scope = {'profile_revision': 3, 'network_id': 'lab', **change}
            self.save(**scope)
        self.assertEqual(self.read()['totals']['checks'], 1)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM observations WHERE access_id='default'").fetchone()[0], 0)

    def test_selected_membership_exclusions_and_missing_collection(self):
        self.save()
        self.save(index=1)
        group = db.create_collection(self.conn, 'Selected')
        db.add_member(self.conn, group, db.endpoint_id(self.rows[0]['proxy']))
        self.assertEqual(self.read()['totals']['checks'], 2)
        self.assertEqual(self.read(collection=group)['totals']['checks'], 1)
        db.add_scope_exclusion(self.conn, self.rows[0]['proxy'])
        self.assertEqual(self.read(collection=group)['totals']['checks'], 0)
        with self.assertRaises(ValueError):
            self.read(collection='unknown')

    def test_bad_rows_do_not_become_failures_or_latency_samples(self):
        wrong_time = self.save()
        self.conn.execute('UPDATE observations SET started_at=started_at-1 WHERE id=?', (wrong_time,))
        for history in ({}, None, {'last_ok': True}, {'last_ok': self.now + 1}):
            self.save(history=history)
        for raw in ('not json', '[]', '{}', 'null'):
            bad = self.save()
            self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (raw, bad))
        mismatch = self.save()
        self.conn.execute('UPDATE observations SET endpoint_id=? WHERE id=?',
                          (db.endpoint_id(self.rows[1]['proxy']), mismatch))
        for bad_latency in (None, float('inf'), 10 ** 400, -1, True, '10'):
            self.save(latency_ms=bad_latency)
        result = self.read()
        self.assertEqual(result['totals']['checks'], 6)
        self.assertIsNone(result['totals']['median_ms'])
        self.assertIsNone(result['totals']['p95_ms'])
        json.dumps(result, allow_nan=False)

    def test_profile_digest_and_non_publication_checks_are_historical(self):
        # A failed check for an address missing from ranked.json still counts.
        ws.publish_generation(self.home, [], ws.profile_id(), now=self.now,
                              extra={'request_profile_digest': 'digest'})
        self.save(network_id='digest', passed=False)
        self.save()
        result = self.read()
        self.assertEqual(result['totals']['checks'], 1)
        self.assertEqual(result['totals']['failed'], 1)

    def test_cap_applies_before_scope_filter_and_uses_write_order(self):
        self.save()
        self.save(age=60, passed=False)
        self.save(profile_id='other')
        with patch.object(quality, 'ROW_LIMIT', 2):
            result = self.read()
            self.assertTrue(result['limited'])
            self.assertEqual(result['totals']['checks'], 1)
            self.assertEqual(result['totals']['failed'], 1)
        with patch.object(quality, 'BYTE_LIMIT', 1):
            self.assertTrue(self.read()['limited'])
        with patch.object(quality, 'VERDICT_LIMIT', 1):
            self.assertTrue(self.read()['limited'])

    def test_empty_legacy_and_no_publication(self):
        result = self.read()
        self.assertEqual(result['totals']['checks'], 0)
        self.assertIsNone(result['totals']['median_ms'])
        self.assertFalse(result['limited'])
        with patch.object(self.app, 'read_connection', return_value=sqlite3.connect(':memory:')):
            self.assertEqual(self.read()['totals']['checks'], 0)
        self.save()
        plan = dict(self.app.result_plan({}), published=False)
        with patch.object(self.app, 'result_plan', return_value=plan):
            self.assertEqual(self.read()['totals']['checks'], 0)


class QualityScriptTests(unittest.TestCase):
    def test_lazy_load_language_change_and_stale_response(self):
        script = Path(quality.__file__).with_name('ui').joinpath('quality.js').read_text(encoding='utf-8')
        ws.node_ok("""
const assert = require('node:assert/strict');
const elements = {};
function element(key) {
  return elements[key] ??= {value: '', querySelector: element,
    addEventListener(event, callback) { this[event] = callback; }};
}
const $ = element, document = element('document'), fmt = String, esc = String, ms = String, t = String;
let lang = 'en';
const requests = [];
const api = url => new Promise((resolve, reject) => requests.push({url, resolve, reject}));
""" + script + """
(async () => {
  const panel = $('details'), button = $('button'), status = $('[role="status"]');
  await $('result-collection').change();
  assert.equal(requests.length, 0);
  panel.open = true;
  const first = panel.toggle();
  assert.equal(requests[0].url, '/api/quality?days=7');
  $('select').value = '1';
  const next = $('select').change();
  assert.equal(requests[1].url, '/api/quality?days=1');
  requests[1].resolve({totals: {checks: 0}, limited: true});
  await next;
  requests[0].reject(new Error('stale'));
  await first;
  assert.match(status.textContent, /Partial history/);
  lang = 'ru';
  document['pwb:language']();
  assert.match(status.textContent, /История неполная/);
  assert.equal(requests.length, 2);
  assert.equal($('select').value, '1');
  $('result-collection').value = 'one & two';
  const change = $('result-collection').change();
  assert.equal(requests[2].url, '/api/quality?days=1&collection=one+%26+two');
  requests[2].reject(new Error('private'));
  await change;
  assert.match(status.textContent, /Не удалось/);
  assert.equal(button.disabled, false);
  const retry = button.click();
  const totals = {checks: 2, passed: 1, failed: 1, unique: 1, latency_count: 1, median_ms: 10, p95_ms: 10};
  requests[3].resolve({totals, failures: {timeout: 1}, interval: 3600, buckets: [{start: 500, ...totals}]});
  await retry;
  assert.match($('.quality-content').innerHTML, /Таймаут 1/);
  assert.match($('.quality-content').innerHTML, /<progress/);
  assert.doesNotMatch($('.quality-content').innerHTML, /NaN|undefined|private/);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
