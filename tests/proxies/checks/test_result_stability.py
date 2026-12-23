"""Public result stability through the real loopback routes and a synthetic database."""
from contextlib import closing
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
DAY = quality.DAY
PROXY = 'http://192.0.2.1:8080'
PASS = dict(target=0, attempt=1, ok=True, status=200)
REFUSED = dict(target=0, attempt=1, ok=False, error_code='TCP_REFUSED')
AUTH = dict(target=0, attempt=1, ok=False, status=407, error='HTTP_407')


class StabilityTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.row = ws.measurement(PROXY, now=NOW, age=2, history=dict(checks=500, passes=490, last_ok=NOW - 2))
        self.home = ws.build_data([self.row], now=NOW, case=self)
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.client = self.server.client
        self.conn = self.enterContext(closing(proxytool.open_db(self.home / 'proxies.sqlite3')))
        response = self.client.get('/api/results', params=dict(view='all', detail_tokens=1))
        self.assertEqual(response.status_code, 200)
        row, = response.json()['rows']
        self.assertNotIn('stability', row)
        self.ticket = dict(proxy=PROXY, detail_token=row['detail_token'])

    def save(self, age, sample=PASS, *, profile=None, revision=1, **fields):
        at = NOW - age
        saved = dict(self.row, checked_at=at, history={'last_ok': at if sample['ok'] else None},
                     note='PRIVATE-note', samples=[sample])
        saved.update(fields)
        return proxytool.record_observation(
            self.conn, saved, job_id=None, endpoint_id=db.endpoint_id(PROXY), access=proxytool.PUBLIC_ACCESS,
            profile=profile or self.row['profile_id'], profile_revision=revision)

    def detail(self):
        response = self.client.post('/api/result-detail', json=dict(self.ticket, query={'view': 'all'}))
        self.assertEqual(response.status_code, 200, response.text[:150])
        self.assertNotIn('PRIVATE-', response.text)
        return response.json()

    def select_history(self, history):
        """Use a fresh detail token after changing the selected row's lifetime counters."""
        with self.conn:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.history',json(?))",
                              (json.dumps(history),))
        page = self.client.get('/api/results', params=dict(view='all', detail_tokens=1))
        self.assertEqual(page.status_code, 200)
        self.ticket['detail_token'] = page.json()['rows'][0]['detail_token']

    def test_windows_and_ten_confirmed_checks_are_independent_of_the_chart(self):
        with self.conn:
            for age in range(2, 26):
                self.save(age, dict(REFUSED, error_code='DNS_TIMEOUT'))
            for age in range(26, 36):
                self.save(age, AUTH if age in (26, 27, 30) else PASS)
            self.save(DAY, REFUSED)
            self.save(DAY + 1)
            self.save(7 * DAY)
            self.save(7 * DAY + 1)
        data = self.detail()
        self.assertEqual(len(data['recent_checks']), 20)
        self.assertFalse(any(c['passed'] for c in data['recent_checks']))
        self.assertEqual(data['stability'], dict(checks_24h=11, passed_24h=7, checks_7d=13, passed_7d=9,
                                                 last_ok=NOW - 28, recent_checks=10, recent_passed=7,
                                                 score=70, limited=False, first_seen=None, failure_streak=2, stable=False,
                                                 avg_latency_ms_24h=120, latency_samples_24h=7,
                                                 avg_latency_ms_7d=120, latency_samples_7d=9))
        self.assertEqual(data['history'], self.row['history'])
        history = self.client.post('/api/result-history', json=self.ticket).json()
        self.assertEqual(set(history), {'checks', 'has_more', 'limited'})
        self.assertEqual(len(history['checks']), 38)
        legacy = self.client.get('/api/result-detail', params={'proxy': PROXY}).json()
        self.assertEqual(legacy['stability'], data['stability'])

    def test_latency_denominators_first_seen_and_streak_share_one_history_read(self):
        with self.conn:
            self.save(9 * DAY, REFUSED, latency_ms=3000)
            self.save(7 * DAY + 1, latency_ms=3000)
            self.save(7 * DAY, latency_ms=70)
            self.save(DAY + 1, latency_ms=31.1)
            self.save(DAY, latency_ms=12.25)
            self.save(90, latency_ms=0)
            self.save(80, latency_ms=None)
            self.save(70, REFUSED)
            self.save(60, dict(REFUSED, error_code='DEVICE_NETWORK_DOWN'))
            self.save(50, AUTH)
            self.save(40, dict(REFUSED, error_code='HTTP_503', status=503))
            self.save(30, REFUSED)
            self.save(20, dict(REFUSED, error_code='TIMEOUT'))
            self.save(10, dict(REFUSED, error_code='HTTP_429', status=429))
            self.save(1, latency_ms=77)  # newer than the displayed measurement
            self.save(15, profile='another', latency_ms=77)
            self.save(15, generation='PRIVATE-old', latency_ms=77)
        self.select_history(dict(checks=14, passes=6, first_checked=NOW-9*DAY, last_ok=NOW-80))
        reads = []
        original = self.server.app.read_connection

        def trace():
            conn = original()
            conn.set_trace_callback(lambda sql: reads.append(sql) if 'FROM observations' in sql else None)
            return conn

        with patch.object(self.server.app, 'read_connection', side_effect=trace):
            report = self.detail()['stability']
        self.assertEqual(len(reads), 1)
        self.assertEqual(report['first_seen'], NOW - 9*DAY)
        self.assertEqual((report['failure_streak'], report['last_ok']), (3, NOW - 80))
        self.assertEqual((report['passed_24h'], report['latency_samples_24h'], report['avg_latency_ms_24h']),
                         (3, 2, 6.12))
        self.assertEqual((report['passed_7d'], report['latency_samples_7d'], report['avg_latency_ms_7d']),
                         (5, 4, 28.34))

    def test_measurement_counts_once_and_excludes_invalid_durations_and_unverified_attempts(self):
        with self.conn:
            for age, invalid in enumerate((True, False, None, '65', -1, 10**300, 8001), 5):
                self.save(age, latency_ms=invalid)
            self.save(15, samples=[PASS, dict(PASS, attempt=2)], latency_ms=37.125)
            for changes in (dict(confirmed=False), dict(aborted=True), dict(evidence='tcp_open'),
                            dict(is_working=False), dict(samples=[dict(PASS, attempt=4)]),
                            dict(samples=[dict(PASS, proxy_status=407)])):
                self.save(13, latency_ms=200, **changes)
            self.save(4, dict(AUTH, error_code='TLS_ERROR'))
            self.save(3, REFUSED, aborted=True)
            self.save(2, dict(AUTH, error='HTTP_503'))
            self.save(2, dict(REFUSED, error='DNS_TIMEOUT'))
            self.save(2, dict(REFUSED, outcome='forbidden'))
        self.select_history(dict(checks=19, passes=8, last_ok=NOW-5))
        report = self.detail()['stability']
        self.assertEqual((report['failure_streak'], report['first_seen']), (0, NOW-15))
        for suffix in ('24h', '7d'):
            self.assertEqual(report['checks_' + suffix], 8)
            self.assertEqual(report['latency_samples_' + suffix], 1)
            self.assertEqual(report['avg_latency_ms_' + suffix], 37.12)

    def test_unknown_start_and_missing_or_ambiguous_streak_are_not_zero(self):
        empty = self.detail()['stability']
        self.assertIsNone(empty['first_seen'])
        self.assertIsNone(empty['failure_streak'])
        for suffix in ('24h', '7d'):
            self.assertIsNone(empty['avg_latency_ms_' + suffix])
            self.assertEqual(empty['latency_samples_' + suffix], 0)
        with self.conn:
            for age in range(2, 15):
                self.save(age, REFUSED)
        self.select_history(dict(checks=13, passes=0, first_checked=NOW - 14, last_ok=None))
        full = self.detail()['stability']
        self.assertEqual((full['first_seen'], full['failure_streak']), (NOW - 14, 13))
        self.assertEqual(full['recent_checks'], 10)
        self.select_history(dict(checks=13, first_checked=NOW - 3600, last_ok=None))
        missing = self.detail()['stability']
        self.assertIsNone(missing['first_seen'])
        self.assertIsNone(missing['failure_streak'])
        with self.conn:
            self.save(10)
        self.assertIsNone(self.detail()['stability']['failure_streak'])

    def test_generation_change_invalidates_the_selected_measurement(self):
        with self.conn:
            self.save(3)
        ws.publish_generation(self.home, [self.row], self.row['profile_id'], name='.generation-new', now=NOW)
        self.assertEqual(self.client.post('/api/result-detail', json=dict(self.ticket, query={})).status_code, 409)

    def test_only_confirmed_observations_in_the_exact_scope_count(self):
        with self.conn:
            self.save(-1)
            self.save(1)
            for change in (dict(profile='foreign'), dict(revision=2), dict(collection_id='another'),
                           dict(profile_id='other'), dict(profile_revision=2), dict(access_revision=2),
                           dict(network_id='other'), dict(access_id='other'), dict(access_revision=True),
                           dict(proxy='http://192.0.2.2:8080'), dict(history={'last_ok': True}),
                           dict(evidence='tcp_open'), dict(last_observation_state='preserved'),
                           dict(samples=[PASS, PASS]), dict(samples=[]), dict(samples=[dict(PASS, ok='yes')])):
                self.save(10, **change)
            for error in ('HTTP_403', 'HTTP_429', 'HTTP_503', 'TIMEOUT', 'TCP_TIMEOUT', 'DNS_ERROR',
                          'UNREACHABLE', 'TLS_ERROR', 'DEVICE_NETWORK_DOWN', 'UNKNOWN_FAILURE'):
                self.save(5, dict(REFUSED, error_code=error))
            self.save(5, dict(REFUSED, status=401, error='HTTP_401', error_code='AUTH_FAILED'))
            self.save(5, REFUSED, samples=[REFUSED, dict(REFUSED, target=1, error_code='TIMEOUT')])
            self.save(6, AUTH, samples=[AUTH, dict(AUTH, target=1)])
            self.save(7)
        data = self.detail()['stability']
        self.assertEqual((data['checks_24h'], data['passed_24h'], data['score'], data['last_ok']),
                         (2, 1, 50, NOW - 7))
        with self.conn:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.access_revision',2)")
        self.assertEqual(self.client.post('/api/result-detail', json=dict(self.ticket, query={})).status_code, 409)
        self.assertIsNone(self.client.get('/api/result-detail', params={'proxy': PROXY}).json()['stability'])

    def test_missing_transfer_profile_or_unverified_row_never_invents_score(self):
        with self.conn:
            self.save(3, REFUSED, samples=[], error_code='TCP_REFUSED')
            self.save(4, AUTH, samples=[], error_code='UNREACHABLE')
            self.save(5, REFUSED, error_code='DEVICE_NETWORK_DOWN')
            self.save(6, AUTH, samples=[dict(AUTH, error='HTTP_401')])
        report = self.detail()['stability']
        self.assertEqual((report['recent_checks'], report['score'], report['last_ok']), (1, 0, None))
        with self.conn:
            self.conn.execute('UPDATE profiles SET config=? WHERE id=?',
                              (json.dumps(dict(ws.PROFILE_CONFIG, mode='tcp')), self.row['profile_id']))
        data = self.client.get('/api/result-detail', params={'proxy': PROXY}).json()
        self.assertIsNone(data['stability'])
        self.assertEqual(len(data['recent_checks']), 4)

    def test_gaps_old_success_and_bounded_reads(self):
        self.assertIsNone(self.detail()['stability']['score'])
        with self.conn:
            self.save(9 * DAY)
            self.save(30, REFUSED)
            self.save(20, REFUSED, note='PRIVATE-' + 'x' * quality.VERDICT_LIMIT)
        data = self.detail()['stability']
        self.assertEqual((data['checks_7d'], data['passed_7d'], data['last_ok']), (1, 0, NOW - 9 * DAY))
        self.assertTrue(data['limited'])
        self.assertIsNone(data['first_seen'])
        self.assertIsNone(data['failure_streak'])
        with patch.object(quality, 'HISTORY_CANDIDATES', 2):
            short = self.detail()['stability']
        self.assertEqual((short['limited'], short['score'], short['last_ok']), (True, 0, None))
        self.assertIsNone(short['first_seen'])
        self.assertIsNone(short['failure_streak'])
        with self.conn:
            self.conn.execute('DROP TABLE observations')
        empty = self.detail()['stability']
        self.assertEqual((empty['checks_24h'], empty['score'], empty['last_ok']), (0, None, None))

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_card_renders_server_summary_and_missing_values(self):
        with self.conn:
            self.save(3, REFUSED)
            self.save(4)
        checks = json.dumps(self.detail()['stability'])
        ws.node_ok("""
const assert = require('node:assert/strict');
const lang = 'en', esc = String, fmt = String, ms = String, t = key => key, latencyBadge = String;
""" + ws.js_slice('function checkRatio(', 'function renderResultsError(')
            + ws.js_slice('function renderCheckHistory(', 'function renderDetails(')
            + 'const stability = ' + checks + ';' + r"""
const html = renderCheckHistory({stability});
assert.match(html, /workspace.stability.day/);
assert.match(html, /workspace.stability.week/);
assert.match(html, /50 \(1 \/ 2\)/);
assert.match(html, /workspace.stability.last/);
assert.match(renderCheckHistory({stability:{...stability,limited:true}}), /workspace.stability.partial/);
const empty = renderCheckHistory({stability:null});
assert.match(empty, /workspace.stability.empty/);
assert.doesNotMatch(empty, /NaN|1970|0 \/ 0/);
""")
