"""Access stability from retained, local observations and the private desk list."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


NOW = 1_800_000_000
TARGET = 'https://service.invalid/check?test=private-marker'
OTHER = 'https://service.invalid/other'
ENDPOINT = 'http://example.invalid:8001'


class StabilityWindow(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.conn.execute('INSERT INTO endpoints VALUES(?,?)', (db.endpoint_id(ENDPOINT), ENDPOINT))
        for key in ('one', 'two'):
            self.conn.execute("INSERT INTO accesses VALUES(?,?,'none',NULL,1,?,NULL)",
                              (key, db.endpoint_id(ENDPOINT), NOW - 10 * history.DAY))
            self.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                              "VALUES(?,1,'Test','private-note','',0)", (key,))

    def observe(self, seconds_ago, status, key='one', target=TARGET, revision=1):
        self.assertTrue(history.record(self.conn, key, revision, target, status, 12, NOW - seconds_ago))

    def read(self, key='one'):
        return history.summary(self.conn, now=NOW)[key]

    def test_idle_time_between_samples_is_not_counted_as_an_outage(self):
        self.observe(15, 'dns_error')
        self.observe(10_000, 'auth_failed')
        self.observe(6400, 'proxy_error')
        self.observe(2799, 'connect_refused')
        self.observe(2500, 'passed')
        self.observe(90, 'service_error')
        row = self.read()
        # A one-hour interval joins samples. Even one second more separates them.
        self.assertEqual(row['stability_7d'], dict(
            observations=6, access_failures=3, site_failures=1, inconclusive=1,
            last_check_at=NOW - 15, last_definite_at=NOW - 2500,
            median_interval_s=2410, max_gap_s=3601, gaps_over_1h=1, failure_period_count=2,
            failure_periods=[
                dict(first_at=NOW - 2799, last_at=NOW - 2799, failures=1, next_success_at=NOW - 2500),
                dict(first_at=NOW - 10000, last_at=NOW - 6400, failures=2, next_success_at=NOW - 2500),
            ]))
        self.assertEqual((row['score'], row['unknown_7d'], row['failure_streak']), (25, 2, 0))

    def test_site_and_neutral_outcomes_break_periods_but_keep_the_existing_streak(self):
        for age, status in ((90, 'proxy_timeout'), (80, 'blocked'), (70, 'proxy_error'),
                            (60, 'network_down'), (50, 'auth_required'), (40, 'target_unavailable')):
            self.observe(age, status)
        row = self.read()
        window = row['stability_7d']
        self.assertEqual((row['failure_streak'], row['quarantined'], row['score']), (3, True, 0))
        self.assertEqual((window['access_failures'], window['site_failures'], window['inconclusive']), (3, 1, 2))
        self.assertEqual(window['failure_period_count'], 3)
        self.assertTrue(all(period['next_success_at'] is None for period in window['failure_periods']))
        self.assertEqual(window['last_definite_at'], NOW - 50)

    def test_equal_timestamps_are_one_sampling_instant_and_no_order_is_invented(self):
        for key, order in [('one', ('passed', 'proxy_error')), ('two', ('proxy_error', 'passed'))]:
            self.observe(140, 'proxy_error', key)
            self.observe(100, order[0], key)
            self.observe(100, order[1], key, OTHER)
            self.observe(90, 'proxy_error', key)
        window = self.read()['stability_7d']
        self.assertEqual(self.read('two')['stability_7d'], window)
        self.assertEqual((window['observations'], window['median_interval_s'], window['max_gap_s']), (4, 25, 40))
        self.assertEqual(window['failure_period_count'], 3)
        self.assertEqual([p['next_success_at'] for p in window['failure_periods']], [None, None, NOW - 100])

    def test_week_boundaries_no_data_and_no_definite_results(self):
        self.observe(history.WEEK + 1, 'passed')
        self.observe(-1, 'proxy_error')
        empty = self.read()['stability_7d']
        self.assertEqual((empty['observations'], empty['failure_periods']), (0, []))
        for key in ('last_check_at', 'last_definite_at', 'median_interval_s', 'max_gap_s'):
            self.assertIsNone(empty[key])
        self.assertEqual(self.read()['last_ok'], NOW - history.WEEK - 1)
        self.observe(history.WEEK, 'blocked')
        edge = self.read()['stability_7d']
        self.assertEqual((edge['observations'], edge['site_failures']), (1, 1))
        self.assertEqual(edge['last_check_at'], NOW - history.WEEK)
        self.assertIsNone(edge['last_definite_at'])
        self.assertIsNone(edge['median_interval_s'])
        self.assertIsNone(edge['max_gap_s'])

    def test_retention_limits_the_evidence_and_only_recent_periods_are_returned(self):
        for n in range(140):
            self.observe(140 - n, 'passed' if n % 2 else 'proxy_error')
        row = self.read()
        data = row['stability_7d']
        self.assertTrue(row['truncated'])
        self.assertEqual(data['observations'], row['checks_7d'])
        self.assertEqual(data['failure_period_count'], row['checks_7d'] // 2)
        self.assertEqual([p['first_at'] for p in data['failure_periods']], [NOW - n for n in (2, 4, 6, 8, 10)])
        self.assertEqual(data['failure_periods'][0]['next_success_at'], NOW - 1)

    def test_shared_endpoint_and_rotation_never_borrow_evidence(self):
        self.observe(80, 'proxy_error')
        self.observe(90, 'passed', key='two')
        self.assertEqual(self.read('two')['stability_7d']['access_failures'], 0)
        self.conn.execute("UPDATE accesses SET access_revision=2,rotated_at=? WHERE id='one'", (NOW - 60,))
        self.assertNotIn('one', history.summary(self.conn, NOW))
        self.conn.execute("UPDATE personal SET revision=2,checked_at=?,status='proxy_error' WHERE id='one'", (NOW - 80,))
        self.assertEqual(self.read()['stability_7d']['observations'], 0)
        self.observe(20, 'passed', revision=2)
        self.assertEqual(self.read()['stability_7d']['failure_period_count'], 0)
        self.assertEqual(self.read('two')['stability_7d']['last_check_at'], NOW - 90)

    def test_local_list_uses_read_only_summary_without_extra_history_queries(self):
        self.observe(300, 'proxy_timeout')
        self.observe(120, 'passed')
        self.conn.execute('PRAGMA query_only=ON')
        queries = []
        self.conn.set_trace_callback(queries.append)
        expected = self.read()['stability_7d']
        self.assertEqual(len(queries), 2)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(home)
        self.addCleanup(server.close)
        server.app.personal._factory = lambda: None
        server.app.personal._db['session'] = self.conn
        with patch.object(history.time, 'time', return_value=NOW):
            response = server.client.post('/api/personal/list', json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        selected = next(i for i in response.json()['items'] if i['id'] == 'one')
        self.assertEqual(selected['history']['stability_7d'], expected)
        for marker in ('private-marker', 'service.invalid', 'example.invalid', 'private-note', 'one'):
            self.assertNotIn(marker, json.dumps(expected))
