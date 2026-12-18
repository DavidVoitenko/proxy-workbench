"""Private history exercises the real desk schema with synthetic access IDs."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import personal, personal_history as history


NOW = 1_800_000_000
URL = 'https://service.invalid/ready'
EARLY = NOW - 10 * history.DAY


class PersonalHistoryTests(unittest.TestCase):
    def database(self, path=':memory:'):
        conn = self.enterContext(closing(personal._connect(path)))
        conn.execute("INSERT INTO endpoints VALUES('shared','http://fixture.invalid:8123')")
        return conn

    def add(self, key, provider='Example', conn=None):
        store = conn or self.conn
        store.execute("INSERT INTO accesses VALUES(?,'shared','none',NULL,1,?,NULL)", (key, EARLY))
        store.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,'','',0)",
                      (key, provider))

    def setUp(self):
        self.conn = self.database()
        self.add('a')

    def observe(self, status, at=NOW, *, key='a', target=URL, latency=10, conn=None, revision=1, **extra):
        return history.record(conn or self.conn, key, revision, target, status, latency, at, **extra)

    def read(self, key='a', now=NOW):
        return history.summary(self.conn, now=now)[key]

    def test_legacy_read_is_read_only_and_never_guesses_a_site(self):
        self.add('b')
        self.conn.execute("UPDATE personal SET checked_at=?,latency_ms=22,status='passed' WHERE id='a'", (NOW,))
        self.conn.execute('PRAGMA query_only=ON')
        data = history.summary(self.conn, NOW)
        self.assertEqual((data['a']['first_seen'], data['a']['last_ok']), (EARLY, NOW))
        self.assertEqual((data['a']['checks_7d'], data['a']['avg_latency_ms']), (1, 22))
        self.assertEqual(data['a']['sites'], [])
        self.assertFalse(data['a']['stable'])
        self.assertIsNone(data['a']['trimmed_at'])
        self.assertIsNone(data['b']['score'])
        self.assertIsNone(data['b']['success_24h'])
        self.assertEqual(history.compare(self.conn, NOW), [])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='personal_history'").fetchone())
        self.conn.execute('PRAGMA query_only=OFF')
        self.assertTrue(self.observe('proxy_error', NOW + 1))
        after = self.read(now=NOW + 1)
        self.assertEqual((after['checks_7d'], after['last_ok']), (2, NOW))
        self.assertEqual(after['sites'][0]['checks'], 1)
        self.assertIsNone(after['sites'][0]['last_ok'])

    def test_day_week_and_last_ten_are_different_windows(self):
        self.observe('proxy_error', NOW - history.WEEK - 1)
        self.observe('proxy_error', NOW - history.WEEK)
        self.observe('passed', NOW - history.DAY - 1, latency=60)
        self.observe('proxy_error', NOW - history.DAY)
        for i in range(9):
            self.observe('passed', NOW - 100 + i, latency=10)
        self.observe('network_down', NOW - 1)
        self.observe('proxy_error', NOW + 100)
        row = self.read()
        self.assertEqual((row['checks_24h'], row['passed_24h'], row['success_24h']), (10, 9, .9))
        self.assertEqual((row['checks_7d'], row['passed_7d'], row['success_7d']), (12, 10, 10 / 12))
        self.assertEqual((row['recent_checks'], row['recent_passed'], row['score']), (10, 9, 90))
        self.assertEqual(row['avg_latency_ms'], 15)
        self.assertEqual(row['last_ok'], NOW - 92)
        self.assertEqual(row['unknown_24h'], 1)
        self.assertTrue(row['stable'])
        self.assertFalse(self.read(now=NOW + 2 * history.DAY)['stable'])
        expired = self.read(now=NOW + 8 * history.DAY)
        self.assertIsNone(expired['score'])
        self.assertEqual(expired['last_ok'], NOW - 92)

    def test_site_problems_are_never_proxy_faults_and_neutral_checks_do_not_clear_quarantine(self):
        for i, status in enumerate(('network_down', 'dns_error', 'target_unavailable', 'rate_limit',
                                    'timeout', 'failed', 'vault_locked', 'local_denied',
                                    'blocked', 'service_error', 'verification_required')):
            self.observe(status, NOW - 50 + i)
        row = self.read()
        self.assertEqual((row['failure_streak'], row['checks_7d'], row['unknown_7d']), (0, 0, 11))
        self.assertIsNone(row['score'])
        site, = row['sites']
        self.assertEqual((site['checks'], site['unknown'], site['success_rate']), (3, 8, 0))
        self.observe('proxy_timeout', NOW - 30)
        self.observe('auth_failed', NOW - 20)
        self.observe('target_unavailable', NOW - 19)
        self.assertFalse(self.read()['quarantined'])
        self.observe('proxy_error', NOW - 10)
        self.observe('blocked', NOW - 3)
        self.assertTrue(self.read()['quarantined'])
        self.assertEqual(self.read()['failure_streak'], 3)
        self.observe('passed')
        self.assertFalse(self.read()['quarantined'])
        self.assertEqual(self.read()['failure_streak'], 0)

    def test_shared_endpoint_and_replaced_credentials_have_separate_evidence(self):
        self.add('b')
        for i in range(3):
            self.observe('auth_required', NOW - 10 + i)
        self.observe('passed', NOW - 7, key='b')
        self.assertTrue(self.read()['quarantined'])
        self.assertEqual(self.read('b')['score'], 100)
        self.conn.execute("UPDATE accesses SET access_revision=2, rotated_at=? WHERE id='a'", (NOW - 3,))
        self.assertNotIn('a', history.summary(self.conn, NOW))
        self.conn.execute("UPDATE personal SET revision=2, status='passed', checked_at=? WHERE id='a'", (NOW - 5,))
        self.assertFalse(self.observe('passed', NOW - 2, revision=1))
        self.assertIsNone(self.read()['score'])
        self.assertTrue(self.observe('passed', NOW - 1, revision=2))
        current = self.read()
        self.assertEqual((current['first_seen'], current['score'], current['checks_7d']), (NOW - 3, 100, 1))
        self.assertFalse(current['quarantined'])
        self.conn.execute("UPDATE personal SET status='delete_pending' WHERE id='a'")
        self.assertFalse(self.observe('passed', revision=2))
        self.assertNotIn('a', history.summary(self.conn, NOW))
        self.conn.execute("DELETE FROM personal WHERE id='a'")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM personal_history WHERE id='a'").fetchone())
        self.assertEqual(self.read('b')['score'], 100)

    def test_profile_labels_are_safe_and_profiles_do_not_merge_on_origin_alone(self):
        url = 'https://SERVICE.invalid:443/private-path?key=private-query'
        rule = dict(url=url, statuses=[204, 200], contains='private-assertion')
        other = dict(rule, contains='private-other')
        self.assertEqual(history.profile_id(URL), history.profile_id(dict(
            url=URL, statuses=list(range(200, 300)), contains=None, sha256=None, method='GET')))
        self.assertEqual(history.profile_id(rule), history.profile_id(dict(rule, statuses=[200, 204, 200])))
        self.assertNotEqual(history.profile_id(rule), history.profile_id(other))
        self.assertNotEqual(history.profile_id(URL), history.profile_id(url))
        self.assertTrue(self.observe('passed', NOW - 5, target=rule))
        self.assertTrue(self.observe('private-error', NOW - 4, target=other, country='private-country'))
        self.assertTrue(self.observe('service_error', NOW - 3, target=rule))
        for bad in ('https://user:private-password@service.invalid/', 'http://example.invalid:99999/'):
            with self.assertRaises(ValueError) as failed:
                self.observe('passed', target=bad)
            self.assertNotIn('private-', str(failed.exception))
        row = self.read()
        self.assertEqual(len(row['sites']), 2)
        last, other_site = row['sites']
        self.assertEqual(last['origin'], 'https://service.invalid')
        self.assertEqual((last['last_ok'], last['status']), (NOW - 5, 'service_error'))
        self.assertEqual(other_site['status'], 'unknown')
        for text in ('\n'.join(self.conn.iterdump()), json.dumps(row), json.dumps(history.compare(self.conn, NOW))):
            self.assertNotIn('private-', text)

    def test_no_duplicates_chronological_streak_and_rollback(self):
        self.assertTrue(self.observe('proxy_error', NOW))
        self.assertFalse(self.observe('passed', NOW))
        self.assertTrue(self.observe('passed', NOW - 1))
        self.assertTrue(self.observe('auth_failed', NOW - 2))
        self.assertEqual(self.read()['failure_streak'], 1)
        before = self.read()
        self.conn.execute('BEGIN')
        self.observe('passed', NOW - 3)
        self.assertTrue(self.conn.in_transaction)
        self.conn.rollback()
        self.assertEqual(self.read(), before)

    def test_memory_bound_and_pruning_preserve_streak_and_last_success(self):
        start = NOW - 1000
        self.observe('passed', start)
        target = 'https://' + ('a' * 50 + '.') * 4 + 'example.invalid/'
        for i in range(history.MAX_HISTORY + 10):
            self.observe('proxy_error', start + i + 1, target=target)
        row = self.read()
        raw, = self.conn.execute("SELECT events FROM personal_history WHERE id='a'").fetchone()
        self.assertLessEqual(len(json.loads(raw)), history.MAX_HISTORY)
        self.assertLessEqual(len(raw.encode()), history.MAX_HISTORY_BYTES)
        self.assertTrue(row['truncated'])
        self.assertEqual(row['trimmed_at'], start + history.MAX_HISTORY + 10 - len(json.loads(raw)))
        self.assertTrue(self.read(now=row['trimmed_at'] + history.WEEK)['truncated'])
        untrimmed = self.read(now=row['trimmed_at'] + history.WEEK + 1)
        self.assertFalse(untrimmed['truncated'])
        self.assertIsNone(untrimmed['trimmed_at'])
        self.assertEqual(row['failure_streak'], history.MAX_HISTORY + 10)
        self.assertEqual(row['last_ok'], start)
        self.assertTrue(row['quarantined'])
        self.assertFalse(self.observe('passed', start + 1))
        self.assertTrue(history.compare(self.conn, NOW)[0]['truncated'])
        self.observe('passed')
        self.assertEqual(self.read()['failure_streak'], 0)

    def test_provider_comparison_pools_counts_and_latency_instead_of_averaging_rates(self):
        second = self.database()
        self.add('a', conn=second)
        self.add('b', provider='Other')
        self.observe('passed', NOW - 5, latency=10, traffic_bytes=4, country='fr')
        self.observe('passed', NOW - 4, latency=20, traffic_bytes=8, country='DE')
        self.observe('service_error', NOW - 3, latency=1100, traffic_bytes=7, conn=second)
        self.observe('passed', NOW - 2, latency=90, traffic_bytes=11, conn=second, country='FR')
        self.observe('target_unavailable', NOW - 1, traffic_bytes=1, conn=second)
        self.observe('dns_error', key='b')
        groups = history.compare_many({'session':self.conn, 'system':second, 'duplicate':second}, NOW)
        acme, other = groups
        self.assertEqual((acme['provider'], acme['accesses'], acme['checks'], acme['passed']), ('Example', 2, 4, 3))
        self.assertEqual((acme['success_rate'], acme['avg_latency_ms'], acme['traffic_bytes']), (.75, 40, 31))
        self.assertEqual((acme['countries'], acme['unknown']), (['DE', 'FR'], 1))
        self.assertEqual((other['checks'], other['unknown'], other['success_rate']), (0, 1, None))
        self.assertEqual(groups, history.compare_many([self.conn, second], NOW))
        self.assertNotIn('fixture.invalid', json.dumps(groups))

    def test_summary_discovers_new_diagnostics_once_per_read_and_drops_stale_details(self):
        target = dict(url=URL, reference=dict(bytes=12, sha256='ab' * 32))
        self.add('b')
        for key in ('a', 'b'):
            self.observe('passed', NOW - 2, key=key, target=target, reference_status='matched')

        def selected(limit):
            queries = []
            self.conn.execute('PRAGMA query_only=ON')
            self.conn.set_trace_callback(queries.append)
            try:
                rows = history.summary(self.conn, NOW, access_ids=iter(['a', 'b']))
            finally:
                self.conn.set_trace_callback(None)
                self.conn.execute('PRAGMA query_only=OFF')
            self.assertEqual(sum('sqlite_master' in sql for sql in queries), 1)
            self.assertLessEqual(len(queries), limit)
            return rows['a']['sites'][0], rows['b']['sites'][0]

        before, _ = selected(2)
        self.assertEqual(before['reference_status'], 'matched')
        self.assertNotIn('has_lesson', before)
        for key in ('a', 'b'):
            self.observe('passed', NOW - 1, key=key, target=target, reference_status='matched',
                         reference_encoding='gzip', lesson=dict(ok=True, method='GET'))
        for site in selected(4):
            self.assertTrue(site['has_lesson'])
            self.assertEqual((site['reference_encoding'], site['reference_expected_bytes']), ('gzip', 12))

        self.observe('proxy_error', NOW, target=target)
        current, unchanged = selected(4)
        self.assertEqual((current['status'], current['checks']), ('proxy_error', 3))
        self.assertNotIn('has_lesson', current)
        self.assertNotIn('reference_encoding', current)
        self.assertTrue(unchanged['has_lesson'])
        self.assertEqual(unchanged['reference_encoding'], 'gzip')

    def test_restart_and_bounded_reads(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'synthetic.sqlite3'
        persistent = self.database(path)
        for i in range(100):
            key = f'account-{i}'
            self.add(key, conn=persistent)
            self.observe('passed', key=key, conn=persistent)
        with closing(personal._connect(path)) as reopened:
            sql = []
            reopened.set_trace_callback(sql.append)
            self.assertEqual(len(history.summary(reopened, NOW)), 100)
            self.assertEqual(len(sql), 2)
            result, = history.compare(reopened, NOW)
            self.assertEqual(result['accesses'], 100)
            self.assertEqual(len(sql), 4)
