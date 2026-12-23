"""Provider report over synthetic private stores. Loopback-free and read-only."""
from contextlib import closing
import json
import unittest

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import report
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
EARLY = NOW - 10 * history.DAY
URL = 'https://service.invalid/ready'
OTHER = 'https://service.invalid/other?q=1'
IP_URL = 'https://203.0.113.77:8443/health'
P1, P2, P3 = (history.profile_id(url) for url in (URL, OTHER, IP_URL))
SECRET = 'hunter2-secret'


class ProviderReportTests(unittest.TestCase):
    def database(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        conn.execute("INSERT INTO endpoints VALUES('e1',?)", ('http://198.51.100.23:8123',))
        return conn

    def setUp(self):
        self.conn = self.database()

    def add(self, key, provider, conn=None, ref=None):
        store = conn or self.conn
        store.execute("INSERT INTO accesses VALUES(?,'e1',?,?,1,?,NULL)",
                      (key, 'basic' if ref else 'none', ref, EARLY))
        store.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,?,'',0)",
                      (key, provider, f'note {SECRET}'))

    def observe(self, key, status, at, *, target=URL, latency=10, conn=None, traffic=0, country=None):
        self.assertTrue(history.record(conn or self.conn, key, 1, target, status, latency, at,
                                       traffic_bytes=traffic, country=country))

    def build(self, connections=None, now=NOW, **request):
        request.setdefault('providers', ['Alpha', 'Beta'])
        request.setdefault('profiles', [P1])
        request.setdefault('sample', 5)
        return report.build({'session': self.conn} if connections is None else connections, request, now=now)

    @staticmethod
    def cell(data, provider, profile=P1):
        return next(row for row in data['rows'] if row['provider'] == provider and row['profile_id'] == profile)

    def test_sample_takes_newest_n_and_splits_error_classes(self):
        self.add('a1', 'Alpha')
        self.add('b1', 'Beta')
        statuses = ['passed', 'proxy_error', 'blocked', 'dns_error', 'rate_limit', 'passed', 'passed']
        for i, status in enumerate(statuses):
            self.observe('a1', status, NOW - 100 + i, latency=10 * (i + 1), traffic=1000)
        self.observe('a1', 'passed', NOW - history.WEEK - 1, latency=999)   # outside the week
        self.observe('a1', 'passed', NOW + 50, latency=999)                 # future reading
        data = self.build(sample=6)
        alpha = self.cell(data, 'Alpha')
        # The oldest in-window event (first 'passed', latency 10) falls outside N=6.
        self.assertEqual(alpha['observations'], 6)
        self.assertEqual(alpha['errors'], dict(proxy=1, site=1, network=1, other=1))
        self.assertEqual((alpha['passed'], alpha['checks'], alpha['unknown']), (2, 4, 2))
        self.assertEqual(alpha['success_rate'], .5)
        self.assertEqual(alpha['latency_ms'], dict(samples=2, median=65, p95=70))
        self.assertEqual((alpha['oldest_at'], alpha['newest_at']), (NOW - 99, NOW - 94))
        self.assertEqual(alpha['traffic_bytes'], 6000)
        self.assertFalse(alpha['insufficient'])
        beta = self.cell(data, 'Beta')
        self.assertEqual((beta['observations'], beta['shortfall'], beta['insufficient']), (0, 6, True))
        self.assertIsNone(beta['success_rate'])
        self.assertEqual(beta['latency_ms'], dict(samples=0, median=None, p95=None))
        self.assertIsNone(beta['oldest_at'])
        self.assertEqual((data['comparable'], data['insufficient_cells']), (False, 1))
        self.assertEqual(data['window'], dict(days=7, since=NOW - history.WEEK, until=NOW))
        self.assertEqual(data['schema'], 'provider-report/1')

    def test_large_sample_pools_accesses_with_different_credentials(self):
        # Five logins, each capped at 128 retained observations, exceed N=500.
        for n in range(5):
            self.add(f'a{n}', 'Alpha', ref=f'vault:{SECRET}-{n}')
            for i in range(history.MAX_HISTORY):
                self.observe(f'a{n}', 'passed', NOW - 5000 + i * 5 + n, latency=i + 1, traffic=100)
        self.add('b1', 'Beta', ref='vault:other')
        for i in range(500):
            self.observe('b1', 'proxy_error' if i % 2 else 'passed', NOW - 1000 + i, latency=20)
        data = self.build(sample=500)
        alpha, beta = self.cell(data, 'Alpha'), self.cell(data, 'Beta')
        self.assertEqual((alpha['accesses'], alpha['observations'], alpha['insufficient']), (5, 500, False))
        # The 140 oldest pooled events are dropped: per access, i = 0..27.
        self.assertEqual(alpha['oldest_at'], NOW - 5000 + 28 * 5)
        self.assertEqual(alpha['latency_ms']['median'], 78.5)
        self.assertEqual(alpha['latency_ms']['p95'], 123)   # rank ceil(.95 × 500) = 475 of values 29..128 × 5
        # One login retains only its newest 128 of 500 checks: an explicit shortfall.
        self.assertEqual((beta['accesses'], beta['observations'], beta['shortfall']), (1, 128, 372))
        self.assertTrue(beta['truncated'])
        self.assertFalse(alpha['truncated'])
        self.assertFalse(data['comparable'])
        text = json.dumps(data)
        for leaked in (SECRET, 'vault:', '198.51.100', 'a0', 'b1', '/ready', 'note'):
            self.assertNotIn(leaked, text)

    def test_mixed_profiles_and_stores_do_not_bleed(self):
        other = self.database()
        self.add('a1', 'Alpha')
        self.add('a2', 'Alpha', conn=other)
        self.add('b1', 'Beta')
        self.add('c1', 'Gamma')
        for i in range(3):
            self.observe('a1', 'passed', NOW - 50 + i, latency=10)
            self.observe('a1', 'blocked', NOW - 40 + i, target=OTHER)
            self.observe('a2', 'passed', NOW - 30 + i, latency=30, conn=other)
            self.observe('b1', 'passed', NOW - 20 + i, target=OTHER, latency=5)
            self.observe('b1', 'passed', NOW - 10 + i, target=IP_URL, latency=5)
            self.observe('c1', 'passed', NOW - 10 + i, latency=1)
        connections = {'session': self.conn, 'file': other, 'again': self.conn}
        data = self.build(connections, profiles=[P1, P2, P3], sample=3)
        self.assertEqual([(row['profile_id'], row['provider']) for row in data['rows']],
                         [(p, n) for p in (P1, P2, P3) for n in ('Alpha', 'Beta')])
        alpha = self.cell(data, 'Alpha')
        self.assertEqual((alpha['accesses'], alpha['observations']), (1, 3))
        self.assertEqual(alpha['latency_ms']['median'], 30)          # newest three come from the second store
        self.assertEqual(self.cell(data, 'Alpha', P2)['errors']['site'], 3)
        self.assertEqual(self.cell(data, 'Beta', P1)['observations'], 0)
        self.assertEqual(self.cell(data, 'Beta', P2)['passed'], 3)
        self.assertEqual(data['profiles'], [dict(profile_id=P1, site='https://service.invalid'),
                                            dict(profile_id=P2, site='https://service.invalid'),
                                            dict(profile_id=P3, site='https://203.0.x.x:8443')])
        self.assertNotIn('Gamma', json.dumps(data))
        self.assertNotIn('203.0.113.77', json.dumps(data))
        totals = {row['provider']: row for row in data['totals']}
        self.assertEqual((totals['Alpha']['observations'], totals['Alpha']['shortfall']), (6, 3))
        self.assertTrue(totals['Alpha']['insufficient'])
        self.assertEqual(totals['Beta']['observations'], 6)
        # A repeated connection is read once, whether listed or mapped.
        self.assertEqual(self.build([self.conn, self.conn, other], sample=3), self.build({'x': self.conn, 'y': other}, sample=3))

    def test_rates_round_and_estimate_cost_per_success(self):
        self.add('a1', 'Alpha')
        self.add('b1', 'Beta')
        for i in range(6):
            self.observe('a1', 'passed', NOW - 10 + i, traffic=50000)
        self.observe('b1', 'proxy_error', NOW - 5, traffic=7)
        data = self.build(rates={'Alpha': 3, 'Beta': '0.0000005'}, sample=6)
        alpha, beta = self.cell(data, 'Alpha'), self.cell(data, 'Beta')
        # 300,000 bytes × 3 USD/GB / 1e9 / 6 successes, as in docs/proxies/provider-comparison.md.
        self.assertEqual((alpha['rate_usd_per_gb'], alpha['cost_usd'], alpha['cost_per_success_usd']),
                         (3.0, .0009, .00015))
        self.assertEqual(beta['rate_usd_per_gb'], .000001)              # half-up to 6 decimals
        self.assertIsNone(beta['cost_per_success_usd'])                  # no successes
        self.assertEqual(beta['cost_usd'], 0.0)                          # 7 bytes rounds below 1e-10
        float_rate = self.build(rates={'Alpha': 0.1 + 0.2}, sample=6)
        self.assertEqual(self.cell(float_rate, 'Alpha')['rate_usd_per_gb'], .3)
        self.assertEqual(self.cell(float_rate, 'Alpha')['cost_per_success_usd'], .000015)
        none = self.build(sample=6)
        self.assertIsNone(self.cell(none, 'Alpha')['cost_per_success_usd'])
        self.assertIsNone(self.cell(none, 'Alpha')['rate_usd_per_gb'])
        free = self.build(rates={'Alpha': 0}, sample=6)
        self.assertEqual(self.cell(free, 'Alpha')['cost_per_success_usd'], 0.0)
        for bad in ({'Alpha': -1}, {'Alpha': float('nan')}, {'Alpha': float('inf')}, {'Alpha': True},
                    {'Alpha': '1e3'}, {'Alpha': '100001'}, {'Alpha': 0.0000004}, {'Gamma': 1}, ['Alpha'],
                    {'Alpha': ' '}, {'Alpha': None}):
            with self.subTest(bad=bad), self.assertRaises(report.ReportError) as caught:
                self.build(rates=bad)
            self.assertEqual(caught.exception.code, 'invalid_rates')

    def test_outsize_numeric_rates_are_validation_errors(self):
        for value in (10**1000, 1e99, float('inf'), float('nan'), -1):
            with self.assertRaises(report.ReportError) as failure:
                report.parse_request(dict(providers=['A','B'], profiles=[P1], sample=1, rates={'A':value}))
            self.assertEqual(failure.exception.code, 'invalid_rates')

    def test_request_validation(self):
        cases = [
            ('invalid_request', None),
            ('invalid_request', dict(providers=['Alpha', 'Beta'], profiles=[P1])),
            ('invalid_request', dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=1, raw=True)),
            ('invalid_providers', dict(providers=['Alpha'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['A', 'B', 'C', 'D', 'E', 'F'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', ' Alpha '], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', ''], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', 'http://u:p@x.invalid'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', 'user@host'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', 'exit 203.0.113.9'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', '2001:db8::1'], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=['Alpha', 'x' * 81], profiles=[P1], sample=1)),
            ('invalid_providers', dict(providers=('Alpha', 'Beta'), profiles=[P1], sample=1)),
            ('invalid_profiles', dict(providers=['Alpha', 'Beta'], profiles=[], sample=1)),
            ('invalid_profiles', dict(providers=['Alpha', 'Beta'], profiles=[P1, P1], sample=1)),
            ('invalid_profiles', dict(providers=['Alpha', 'Beta'], profiles=[URL], sample=1)),
            ('invalid_profiles', dict(providers=['Alpha', 'Beta'], profiles=[P1.upper()], sample=1)),
            ('invalid_profiles', dict(providers=['Alpha', 'Beta'], profiles=['0' * 24] * 11, sample=1)),
            ('invalid_sample', dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=0)),
            ('invalid_sample', dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=501)),
            ('invalid_sample', dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=True)),
            ('invalid_sample', dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=5.0)),
        ]
        for code, request in cases:
            with self.subTest(request=request), self.assertRaises(report.ReportError) as caught:
                report.build([self.conn], request, now=NOW)
            self.assertEqual(caught.exception.code, code)
            self.assertIsInstance(caught.exception, ValueError)
        for now in (float('nan'), -1, True and 'x'):
            with self.subTest(now=now), self.assertRaises(report.ReportError):
                self.build(now=now)
        # Labels that only resemble addresses stay usable.
        names = ['Cloud:DE:01', 'v1.2', 'Acme Ltd.']
        self.assertEqual(report.parse_request(dict(providers=names, profiles=[P1], sample=500))[0], names)

    def test_read_only_without_history_table_and_offline(self):
        self.add('a1', 'Alpha')
        self.add('b1', 'Beta')
        self.conn.execute("UPDATE personal SET checked_at=?,latency_ms=22,status='passed' WHERE id='a1'", (NOW,))
        self.conn.execute('PRAGMA query_only=ON')
        with offline_network() as attempts:
            data = self.build()
        self.assertEqual(list(attempts), [])
        # A legacy result has no profile and is never assigned to one.
        self.assertEqual(self.cell(data, 'Alpha')['observations'], 0)
        self.assertEqual(data['profiles'], [dict(profile_id=P1, site=None)])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='personal_history'").fetchone())
        self.conn.execute('PRAGMA query_only=OFF')
        self.observe('a1', 'passed', NOW - 1)
        self.conn.execute('PRAGMA query_only=ON')
        with offline_network() as attempts:
            data = self.build(sample=1)
        self.assertEqual(list(attempts), [])
        self.assertEqual(self.cell(data, 'Alpha')['observations'], 1)
        self.assertEqual(json.loads(json.dumps(data, allow_nan=False)), data)

    def test_empty_store_set_reports_every_cell_as_missing(self):
        data = self.build([], providers=['Alpha', 'Beta', 'Gamma'], profiles=[P1, P2], sample=1)
        self.assertEqual(len(data['rows']), 6)
        self.assertEqual(data['insufficient_cells'], 6)
        self.assertTrue(all(row['observations'] == 0 and row['accesses'] == 0 for row in data['rows']))


if __name__ == '__main__':
    unittest.main()
