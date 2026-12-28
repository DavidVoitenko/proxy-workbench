"""Quality history tests, using only local synthetic observations."""
import json
from pathlib import Path
import shutil
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality
from tests.support import web_support as ws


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

    def save(self, age=0, index=0, passed=True, provider_of=None, **changes):
        at = self.now - age
        row = dict(self.rows[index], checked_at=at, history={'last_ok': at if passed else at - 90},
                   note='private note', samples=[])
        row.update(changes)
        return proxytool.record_observation(
            self.conn, row, job_id=None, endpoint_id=db.endpoint_id(row['proxy']),
            access=proxytool.PUBLIC_ACCESS, profile=row['profile_id'], profile_revision=row['profile_revision'],
            provider_of=provider_of)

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

    def test_failure_breakdown_counts_each_failed_check_once_and_hides_raw_text(self):
        samples = [{'ok': True, 'status': 503}, {'ok': False, 'error': 'private note'},
                   {'ok': False, 'error': 'DNS_ERROR'}, {'ok': False, 'error': 'HTTP_502'}]
        self.save(age=1900, passed=False, samples=samples)
        self.save(age=3700, passed=False, samples=samples)
        self.save(age=7200, index=1, passed=False, error_code='DNS_TIMEOUT', samples=samples)
        self.save(age=0, passed=True, samples=samples)
        self.save(age=0, index=1, passed=False, error='SOURCE_PRIVATE_MARKER')
        self.save(age=0, passed=False, error={'code': 'HTTP_503', 'private': 'private data'})
        self.save(age=0, passed=False, samples=[{'ok': False, 'status': 429}])
        self.save(age=0, passed=False, samples=[{'ok': False, 'status': 200, 'error': 'HASH_MISMATCH'}])
        data = self.read(days=1)
        reasons = data['failure_reasons']
        self.assertEqual(set(reasons), {'dns', 'other', 'http5', 'rate_limit', 'assertion'})
        self.assertEqual(reasons['dns']['count'], 3)
        self.assertEqual(reasons['dns']['unique'], 2)
        self.assertEqual(reasons['dns']['buckets'][-2:], [2, 1])
        self.assertEqual(sum(r['count'] for r in reasons.values()), data['totals']['failed'])
        self.assertEqual(sum(data['failures'].values()), data['totals']['failed'])
        for i, slot in enumerate(data['buckets']):
            self.assertEqual(sum(r['buckets'][i] for r in reasons.values()), slot['failed'])
        for marker in ('private', 'SOURCE_', '192.0.2', '2001:db8', '503', 'HTTP_502'):
            self.assertNotIn(marker, json.dumps(reasons))

    def test_prior_failure_shares_use_all_scoped_checks_once_across_boundary(self):
        self.save(age=2 * quality.DAY, passed=False, error='HTTP_404')
        self.save(age=quality.DAY + 1, passed=False, error='TLS_CERT_INVALID')
        self.save(age=quality.DAY + 1, passed=True)
        self.save(age=quality.DAY + 1, passed=False, error='DNS_ERROR', network_id='unrelated')
        self.save(age=quality.DAY, passed=False, samples=[{'ok': False, 'status': 401}])
        self.save(age=0, passed=False, samples=[{'ok': False, 'status': 503}])
        self.save(age=0, index=1, passed=False, error='CONTENT_TRUNCATED')
        db.add_scope_exclusion(self.conn, self.rows[1]['proxy'])
        data = self.read(days=1, compare='previous')
        self.assertEqual(data['comparison']['previous_checks'], 3)
        self.assertEqual(data['comparison']['previous_failures'], {'http4': 1, 'tls': 1})
        self.assertEqual(set(data['failure_reasons']), {'auth', 'http5'})
        self.assertEqual(data['failure_reasons']['auth']['buckets'][0], 1)
        self.assertEqual(data['failure_reasons']['http5']['buckets'][-1], 1)
        self.assertEqual(self.read(days=1)['failure_reasons'], data['failure_reasons'])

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

    def test_adjacent_windows_use_latest_check_per_address_and_matching_latencies(self):
        day = quality.DAY
        # Late arrival of an older measurement must not overwrite the latest.
        self.save(age=day + 1, passed=False)
        self.save(age=day + 10, latency_ms=300)
        self.save(age=day, latency_ms=120)
        self.save(age=2 * day, index=1, latency_ms=100)
        self.save(age=1, index=1, latency_ms=300)
        self.save(age=0, index=1, latency_ms=0)
        for host in (8, 9, 10):
            db.upsert_endpoint(self.conn, f'http://203.0.113.{host}:8080')
        self.save(age=day + 5, proxy='http://203.0.113.8:8080', latency_ms=200)
        self.save(age=0, proxy='http://203.0.113.8:8080', passed=False)
        self.save(age=day + 10, proxy='http://203.0.113.9:8080')
        self.save(age=0, proxy='http://203.0.113.10:8080')
        self.save(age=2 * day + 1, proxy='http://203.0.113.10:8080')
        result = self.read(days=1, compare='previous')
        previous = result.pop('comparison')
        self.assertEqual(result, self.read(days=1))
        self.assertEqual(previous['start'], self.now - 2 * day)
        self.assertEqual(previous['matched'], 3)
        self.assertEqual((previous['previous_unique'], previous['current_unique']), (4, 4))
        self.assertEqual((previous['recovered'], previous['regressed']), (1, 1))
        for key, latency in [('before', 100), ('after', 0)]:
            data = previous[key]
            self.assertEqual((data['passed'], data['checks'], data['latency_count']), (2, 3, 1))
            self.assertEqual((data['median_ms'], data['p95_ms']), (latency, latency))
        body = json.dumps(previous, allow_nan=False)
        for marker in ('private', '192.0.2', '2001:db8', '203.0.113', db.endpoint_id(self.rows[0]['proxy'])):
            self.assertNotIn(marker, body)

    def test_comparison_respects_scope_and_does_not_infer_missing_results(self):
        for days in (1, 7, 30):
            self.assertEqual(self.read(days=days, compare='previous')['comparison']['matched'], 0)
        self.save(age=8 * quality.DAY, network_id='unrelated')
        self.save(age=8 * quality.DAY, access_revision=2)
        self.save(age=8 * quality.DAY, index=1)
        self.save(age=1)
        self.save(index=1, passed=False)
        summary = self.read(compare='previous')['comparison']
        self.assertEqual((summary['matched'], summary['regressed'], summary['recovered']), (1, 1, 0))
        group = db.create_collection(self.conn, 'One address')
        db.add_member(self.conn, group, db.endpoint_id(self.rows[0]['proxy']))
        selected = self.read(compare='previous', collection=group)['comparison']
        self.assertEqual((selected['matched'], selected['current_unique'], selected['previous_unique']), (0, 1, 0))
        db.add_scope_exclusion(self.conn, self.rows[1]['proxy'])
        self.assertEqual(self.read(compare='previous')['comparison']['matched'], 0)
        for invalid in (['1'], ['previous', 'previous']):
            with self.assertRaises(ValueError):
                quality.dashboard(self.app, {'compare': invalid})

    def test_prior_cap_cannot_consume_the_current_window_budget(self):
        self.save(age=0)
        self.save(age=8 * quality.DAY, note='x' * 8192)
        with patch.object(quality, 'BYTE_LIMIT', 4096):
            data = self.read(compare='previous')
        self.assertFalse(data['limited'])
        self.assertEqual(data['totals']['checks'], 1)
        self.assertTrue(data['comparison']['limited'])
        self.assertEqual(data['comparison']['matched'], 0)

    def test_networks_use_observed_asn_only_once_per_address_and_never_relabel(self):
        def network(asn):
            return lambda _: {'asn': asn, 'org': 'private network label'}

        self.save(age=8 * quality.DAY, provider_of=network(64500), passed=False)
        self.save(age=8 * quality.DAY, provider_of=network(64500), index=1)
        self.save(age=1, provider_of=network(64500), latency_ms=0)
        self.save(age=60, provider_of=network(64500), latency_ms=500)
        self.save(age=10, provider_of=network(64501), index=1, passed=False)
        # A change of ASN is not a failure of the original network.
        with patch.object(self.app, 'provider_resolver', side_effect=AssertionError('no re-attribution')):
            result = self.read(compare='previous', networks=1)
        networks = result.pop('networks')
        self.assertEqual(result, self.read(compare='previous'))
        self.assertEqual((networks['unknown'], networks['total']), (0, 2))
        a, b = networks['rows']
        self.assertEqual((a['asn'], a['checks'], a['median_ms'], a['matched'], a['recovered']),
                         (64500, 1, 0, 1, 1))
        self.assertEqual((b['asn'], b['failed'], b['latency_count'], b['matched'], b['regressed']),
                         (64501, 1, 0, 0, 0))
        self.assertEqual(result['comparison']['regressed'], 1)
        for marker in ('private', '192.0.2', '2001:db8', 'http:', self.rows[0]['profile_id']):
            self.assertNotIn(marker, json.dumps(networks))
        # Only the newest measurement is relevant, even when it lacks an ASN.
        self.save(observed_asn=64500, provider='old', asn=64500)
        self.assertEqual(self.read(networks=1)['networks']['unknown'], 1)

    def test_network_coverage_limits_membership_and_missing_or_invalid_asn(self):
        for asn in (0, -1, 2**32, '64500', True, None, 1.5):
            self.save(provider_of=lambda _: {'asn': asn})
        self.assertEqual(self.read(networks=1)['networks'], dict(unknown=1, total=0, rows=[]))
        self.save(index=1, provider_of=lambda _: {'asn': 64501})
        self.save(provider_of=lambda _: {'asn': 64500})
        addr = 'http://203.0.113.11:8080'
        db.upsert_endpoint(self.conn, addr)
        self.save(proxy=addr, provider_of=lambda _: {'asn': 64501})
        with patch.object(quality, 'NETWORK_LIMIT', 1):
            data = self.read(networks=1)['networks']
        self.assertEqual(data['total'], 2)
        self.assertEqual([item['asn'] for item in data['rows']], [64501])
        group = db.create_collection(self.conn, 'One network')
        db.add_member(self.conn, group, db.endpoint_id(self.rows[0]['proxy']))
        rows = self.read(networks=1, collection=group)['networks']['rows']
        self.assertEqual([item['asn'] for item in rows], [64500])
        db.add_scope_exclusion(self.conn, self.rows[0]['proxy'])
        self.assertEqual(self.read(networks=1, collection=group)['networks']['total'], 0)
        for invalid in (['1', '1'], ['other']):
            with self.assertRaises(ValueError):
                quality.dashboard(self.app, {'networks': invalid})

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
        script = Path(quality.__file__).parents[2].joinpath('ui').joinpath('quality.js').read_text(encoding='utf-8')
        ws.node_ok(ws.words_js('quality.') + """
const assert = require('node:assert/strict');
const elements = {};
function element(key) {
  return elements[key] ??= {value: '', querySelector: element,
    addEventListener(event, callback) { this[event] = callback; }};
}
const $ = element, document = element('document'), fmt = String, esc = String, ms = String;
let lang = 'en';
const t = (key, values) => wordsIn(lang)(key, values);
const requests = [], previews = [];
const previewQualityHistory = data => previews.push(data);
const api = url => new Promise((resolve, reject) => requests.push({url, resolve, reject}));
""" + script + r"""
(async () => {
  const panel = $('details'), button = $('button'), status = $('[role="status"]');
  await $('result-collection').change();
  assert.equal(requests.length, 0);
  panel.open = true;
  const first = panel.toggle();
  const report = $('#quality-report-preview');
  assert.equal(report.disabled, true);
  assert.equal(requests[0].url, '/api/quality?days=7');
  $('select').value = '1';
  const next = $('select').change();
  assert.equal(requests[1].url, '/api/quality?days=1');
  requests[1].resolve({totals: {checks: 0}, limited: true});
  await next;
  requests[0].reject(new Error('stale'));
  await first;
  assert.equal(report.disabled, true);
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
  const compare = $('#quality-compare');
  compare.checked = true;
  const previous = compare.change();
  assert.equal(requests[4].url, '/api/quality?days=1&collection=one+%26+two&compare=previous');
  const result = {start: 86400, end: 172800, totals, failures: {}, buckets: [],
    comparison: {start: 0, matched: 2, recovered: 1, regressed: 0, current_unique: 3, previous_unique: 2,
      before: totals, after: {...totals, passed: 2, median_ms: 0, p95_ms: 0}}};
  result.buckets = [{start: 86400, ...totals}];
  result.interval = 3600;
  result.failure_reasons = {http5: {count: 1, unique: 1, buckets: [1]}};
  result.comparison.previous_checks = 4;
  result.comparison.previous_failures = {http5: 1, timeout: 1};
  requests[4].resolve(result);
  await previous;
  const content = $('.quality-content');
  assert.equal(report.disabled,false);
  report.click();
  assert.equal(previews.length,1);
  assert.equal(previews[0],result);
  assert.match(content.innerHTML, /Восстановились/);
  assert.match(content.innerHTML, /\+50 п\. п\./);
  assert.match(content.innerHTML, /-10/);
  assert.match(content.innerHTML, /Разбор сбоев/);
  assert.match(content.innerHTML, /HTTP 5xx/);
  assert.match(content.innerHTML, /\+25 п\. п\./);
  assert.match(content.innerHTML, /-25 п\. п\./);
  lang = 'en';
  document['pwb:language']();
  assert.equal(requests.length, 5);
  assert.match(content.innerHTML, /Recovered/);
  assert.match(content.innerHTML, /Failure analysis/);
  assert.match(content.innerHTML, /server error/);
  result.comparison.limited = true;
  document['pwb:language']();
  assert.doesNotMatch(content.innerHTML, /[+-]25 pp/);
  result.comparison.limited = false;
  const networks = $('#quality-networks');
  networks.checked = true;
  const split = networks.change();
  assert.equal(requests[5].url, '/api/quality?days=1&collection=one+%26+two&compare=previous&networks=1');
  result.networks = {unknown: 1, total: 1, rows: [{...totals, asn: 64500, matched: 1, recovered: 1, regressed: 0}]};
  requests[5].resolve(result);
  await split;
  assert.match(content.innerHTML, /AS64500/);
  assert.match(content.innerHTML, /Without a recorded ASN/);
  assert.match(content.innerHTML, /same network/);
  lang = 'ru';
  document['pwb:language']();
  assert.equal(requests.length, 6);
  assert.match(content.innerHTML, /Без записанного ASN/);
  lang = 'en';
  result.comparison.matched = 0;
  result.comparison.limited = true;
  result.totals = {checks: 0};
  result.failure_reasons = {};
  document['pwb:language']();
  assert.match(content.innerHTML, /No addresses/);
  assert.match(status.textContent, /Partial history/);
  assert.match(content.innerHTML, /Failure analysis/);
  assert.doesNotMatch(content.innerHTML, /Recovered|NaN|undefined|private|0 \/ 0/);
  $('result-collection').value = 'another collection';
  document['pwb:collection']();
  assert.equal(report.disabled,true);
  report.click();
  assert.equal(previews.length,1);
  assert.equal(requests[6].url,'/api/quality?days=1&collection=another+collection&compare=previous&networks=1');
  requests[6].resolve({totals:{checks:0}});
  await Promise.resolve();
  assert.equal(report.disabled,true);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
