"""Wilson intervals and comparison cautions in the provider report. Synthetic, offline."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import audit
from proxy_workbench.proxies.providers import report
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
URL = 'https://service.invalid/ready'
OTHER = 'https://service.invalid/other'
P1, P2 = history.profile_id(URL), history.profile_id(OTHER)
SECRET = 'hunter2-secret'
HOUR = 3600


class Wilson(unittest.TestCase):
    def test_closed_forms_and_outward_rounding(self):
        z2 = report.WILSON_Z ** 2
        self.assertIsNone(report.wilson(0, 0))
        none = report.wilson(0, 10)
        self.assertEqual(none['low'], 0.0)
        self.assertEqual(none['high'], 0.2776)             # z²/(n+z²) = 0.27753, rounded up
        self.assertGreaterEqual(none['high'], z2 / (10 + z2))
        every = report.wilson(10, 10)
        self.assertEqual(every, dict(low=0.7224, high=1.0))  # n/(n+z²) = 0.72247, rounded down
        half = report.wilson(5, 10)
        self.assertEqual(half, dict(low=0.2365, high=0.7635))   # 0.23659..0.76341, outward

    def test_smaller_sample_gives_wider_interval_at_same_rate(self):
        small, large = report.wilson(24, 30), report.wilson(80, 100)
        self.assertGreater(small['high'] - small['low'], large['high'] - large['low'])
        self.assertTrue(small['low'] < .8 < small['high'] and large['low'] < .8 < large['high'])


class ReliabilityReport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.conn.execute("INSERT INTO endpoints VALUES('e1',?)", ('http://198.51.100.23:8123',))

    def add(self, key, provider):
        self.conn.execute("INSERT INTO accesses VALUES(?,'e1','none',NULL,1,?,NULL)", (key, NOW - 30 * history.DAY))
        self.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,?,'',0)",
                          (key, provider, f'note {SECRET}'))

    def series(self, key, statuses, *, start, step=300, target=URL):
        for i, status in enumerate(statuses):
            self.assertTrue(history.record(self.conn, key, 1, target, status, 20, start + i * step,
                                           traffic_bytes=100))

    def build(self, **request):
        request.setdefault('providers', ['Alpha', 'Beta'])
        request.setdefault('profiles', [P1])
        request.setdefault('sample', 100)
        return report.build({'session': self.conn}, request, now=NOW)

    def two_logins(self, provider, passed, failed, *, start=NOW - 3 * HOUR, target=URL, status='proxy_error'):
        """Interleave two logins so neither dominates and the sample spans more than an hour."""
        statuses = ['passed'] * passed + [status] * failed
        for n, key in enumerate((f'{provider}-1', f'{provider}-2')):
            if not self.conn.execute('SELECT 1 FROM personal WHERE id=?', (key,)).fetchone():
                self.add(key, provider)
            self.series(key, statuses[n::2], start=start + n * 60, target=target)

    def test_clear_difference_is_separated_without_naming_a_winner(self):
        self.two_logins('Alpha', 38, 2)
        self.two_logins('Beta', 10, 30)
        data = self.build()
        block = data['reliability']
        self.assertEqual(block['schema'], 'provider-reliability/1')
        self.assertEqual((block['method'], block['confidence'], block['denominator']), ('wilson', 0.95, 'checks'))
        self.assertEqual(block['independence'], 'assumed_not_verified')
        alpha, beta = block['rows']
        self.assertEqual((alpha['passed'], alpha['checks']), (data['rows'][0]['passed'], data['rows'][0]['checks']))
        self.assertEqual(alpha['interval'], report.wilson(38, 40))
        self.assertEqual(alpha['warnings'], [])
        self.assertEqual(beta['warnings'], [])
        [pair] = block['comparisons']
        self.assertEqual(pair, dict(profile=0, a=0, b=1, status='separated', higher=0, reasons=[], cautions=[]))
        self.assertNotIn('winner', json.dumps(block))

    def test_small_samples_overlap_and_unequal_sizes_stay_honest(self):
        self.two_logins('Alpha', 4, 1)
        self.two_logins('Beta', 2, 3)
        data = self.build(sample=5)
        alpha, beta = data['reliability']['rows']
        self.assertIn('few_checks', alpha['warnings'])
        [pair] = data['reliability']['comparisons']
        self.assertEqual(pair['status'], 'overlap')       # 80% vs 40% at n=5 is not shown to differ
        self.assertIsNone(pair['higher'])
        self.assertIn('few_checks', pair['cautions'])

    def test_one_login_in_a_burst_is_only_tentative(self):
        self.add('a', 'Alpha')
        self.series('a', ['passed'] * 60, start=NOW - 2 * HOUR, step=10)
        self.two_logins('Beta', 5, 55)
        data = self.build()
        alpha = data['reliability']['rows'][0]
        self.assertEqual(alpha['warnings'], ['single_access', 'short_span'])
        [pair] = data['reliability']['comparisons']
        self.assertEqual((pair['status'], pair['higher']), ('tentative', 0))
        self.assertEqual(pair['cautions'], ['short_span', 'single_access'])

    def test_one_dominant_login_is_flagged(self):
        self.add('a1', 'Alpha')
        self.add('a2', 'Alpha')
        self.series('a1', ['passed'] * 40, start=NOW - 5 * HOUR)
        self.series('a2', ['passed'] * 5, start=NOW - 4 * HOUR)
        self.two_logins('Beta', 30, 10)
        self.assertIn('dominant_access', self.build()['reliability']['rows'][0]['warnings'])

    def test_disjoint_periods_and_unknown_gaps_are_not_comparable(self):
        self.two_logins('Alpha', 40, 0, start=NOW - 6 * 24 * HOUR)
        self.two_logins('Beta', 10, 30, start=NOW - 5 * HOUR)
        [pair] = self.build()['reliability']['comparisons']
        self.assertEqual((pair['status'], pair['higher'], pair['reasons']), ('not_comparable', None, ['periods_disjoint']))

    def test_many_unknown_outcomes_make_cells_not_comparable(self):
        self.two_logins('Alpha', 30, 30, status='timeout')
        self.two_logins('Beta', 10, 30)
        data = self.build()
        alpha = data['reliability']['rows'][0]
        self.assertEqual((alpha['checks'], alpha['passed']), (30, 30))   # unknown outcomes stay out of the denominator
        self.assertIn('many_unknown', alpha['warnings'])
        [pair] = data['reliability']['comparisons']
        self.assertEqual((pair['status'], pair['reasons']), ('not_comparable', ['unknown_share_differs']))

    def test_missing_provider_and_profiles_are_never_pooled_into_a_comparison(self):
        self.two_logins('Alpha', 30, 10)
        self.two_logins("Alpha", 20, 20, target=OTHER, start=NOW - 2 * HOUR + 7)
        self.two_logins('Beta', 20, 20)
        data = self.build(providers=['Alpha', 'Beta', 'Gamma'], profiles=[P1, P2])
        block = data['reliability']
        self.assertEqual(len(block['rows']), len(data['rows']))
        self.assertEqual(len(block['totals']), 3)
        self.assertEqual(len(block['comparisons']), 2 * 3)  # per profile, unordered pairs only
        self.assertEqual({(c['profile'], c['a'], c['b']) for c in block['comparisons']},
                         {(p, a, b) for p in (0, 1) for a, b in ((0, 1), (0, 2), (1, 2))})
        gamma = [c for c in block['comparisons'] if c['b'] == 2]
        self.assertTrue(all(c['status'] == 'no_data' and c['reasons'] == ['no_checks'] for c in gamma))
        other_beta = next(c for c in block['comparisons'] if (c['profile'], c['a'], c['b']) == (1, 0, 1))
        self.assertEqual(other_beta['status'], 'no_data')
        alpha_total, beta_total, gamma_total = block['totals']
        self.assertIn('pooled_profiles', alpha_total['warnings'])
        self.assertNotIn('pooled_profiles', beta_total['warnings'])
        self.assertEqual((gamma_total['interval'], gamma_total['warnings']), (None, ['no_checks']))
        self.assertEqual(alpha_total['interval'], report.wilson(50, 80))

    def test_block_adds_no_labels_ids_or_raw_data_and_old_readers_accept_it(self):
        self.two_logins('Alpha', 38, 2)
        self.two_logins('Beta', 10, 30)
        data = json.loads(json.dumps(self.build(sample=40)))
        text = json.dumps(data['reliability'])
        for secret in ('Alpha', 'Beta', P1, 'service.invalid', '198.51.100', SECRET, 'Alpha-1', 'e1'):
            self.assertNotIn(secret, text)
        before = {key: value for key, value in data.items() if key != 'reliability'}
        self.assertEqual(set(before), {'schema', 'generated_at', 'window', 'sample', 'providers', 'comparable',
                                       'insufficient_cells', 'profiles', 'rows', 'totals'})
        terms = dict(schema='provider-terms/1',
                     providers=[dict(provider='Alpha', ordered=2, purchased_at=NOW - 4 * HOUR, exclusive_batch=True)])
        with_block, without = audit.build(data, terms, now=NOW), audit.build(before, terms, now=NOW)
        self.assertEqual(with_block, without)


class ReliabilityOverHttp(unittest.TestCase):
    def test_shipped_route_returns_the_block(self):
        from tests.support.web_support import ServerFixture
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        now = int(time.time())
        conn = self.enterContext(closing(personal._connect(':memory:')))
        conn.execute("INSERT INTO endpoints VALUES('e1','http://example.invalid:8000')")
        for key, label, statuses in (('a', 'Alpha', ['passed'] * 3), ('b', 'Beta', ['passed', 'auth_failed', 'timeout'])):
            conn.execute("INSERT INTO accesses VALUES(?,'e1','none',NULL,1,?,NULL)", (key, now - 9000))
            conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,'','',0)",
                         (key, label))
            for i, status in enumerate(statuses):
                self.assertTrue(history.record(conn, key, 1, URL, status, 20, now - 5000 + i * 2000))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(home)
        self.addCleanup(server.close)
        server.app.personal._factory = lambda: self.fail('unexpected system vault access')
        server.app.personal._db['session'] = conn
        response = server.client.post('/api/personal/provider-report',
                                      json=dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=3))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['schema'], 'provider-report/1')
        block = data['reliability']
        self.assertEqual([row['checks'] for row in block['rows']], [3, 2])
        self.assertEqual(block['rows'][0]['interval'], report.wilson(3, 3))
        [pair] = block['comparisons']
        self.assertEqual(pair['status'], 'not_comparable')     # unknown share 0 vs 1/3
        self.assertIsNone(pair['higher'])


if __name__ == '__main__':
    unittest.main()
