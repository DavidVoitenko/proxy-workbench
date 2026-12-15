"""Public result stability through the real loopback routes and a synthetic database."""
from contextlib import closing
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench import db, gui, proxytool, quality
from tests import web_support as ws
from tests.offline_guard import offline_network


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
                                                 score=70, limited=False))
        self.assertEqual(data['history'], self.row['history'])
        history = self.client.post('/api/result-history', json=self.ticket).json()
        self.assertEqual(set(history), {'checks', 'has_more', 'limited'})
        self.assertEqual(len(history['checks']), 38)
        legacy = self.client.get('/api/result-detail', params={'proxy': PROXY}).json()
        self.assertEqual(legacy['stability'], data['stability'])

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
        with patch.object(quality, 'HISTORY_CANDIDATES', 2):
            short = self.detail()['stability']
        self.assertEqual((short['limited'], short['score'], short['last_ok']), (True, 0, None))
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
