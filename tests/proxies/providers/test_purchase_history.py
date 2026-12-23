"""Purchased batch acceptance over synthetic private stores. Offline and read-only."""
from contextlib import closing
from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import purchase_history as purchase
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
BOUGHT = NOW - 2 * history.DAY
URL = 'https://service.invalid/ready'
OTHER = 'https://shop.invalid/cart?q=1'
SECRET = 'hunter2-secret'
ENDPOINT = 'http://198.51.100.23:8123'


class PurchaseHistoryTests(unittest.TestCase):
    def database(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        conn.execute("INSERT INTO endpoints VALUES('e1',?)", (ENDPOINT,))
        return conn

    def setUp(self):
        self.conn = self.database()

    def add(self, key, provider='Alpha', added=BOUGHT + 60, conn=None, expires='', revision=1, rotated=None):
        store = conn or self.conn
        store.execute("INSERT INTO accesses VALUES(?,'e1','basic',?,?,?,?)",
                      (key, f'vault:{SECRET}-{key}', revision, added, rotated))
        store.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,?,?,?,0)",
                      (key, revision, provider, f'login user-{SECRET}', expires))

    def observe(self, key, status, at, *, conn=None, target=URL, traffic=0, country=None, revision=1):
        self.assertTrue(history.record(conn or self.conn, key, revision, target, status, 10, at,
                                       traffic_bytes=traffic, country=country))

    def build(self, connections=None, now=NOW, **request):
        request.setdefault('provider', 'Alpha')
        request.setdefault('purchased_from', BOUGHT)
        request.setdefault('purchased_until', BOUGHT + 3600)
        request.setdefault('checks_from', BOUGHT)
        request.setdefault('checks_until', NOW)
        request.setdefault('refund_until', BOUGHT + 3 * history.DAY)
        return purchase.build({'session': self.conn} if connections is None else connections, request, now=now)

    def test_verdicts_separate_access_faults_from_site_and_unknown_outcomes(self):
        cases = {
            'ok': ['passed', 'passed', 'blocked'],
            'dead': ['passed', 'auth_failed', 'timeout', 'connect_refused'],
            'flaky': ['proxy_error', 'passed', 'passed'],
            'once': ['proxy_timeout', 'dns_error'],
            'site': ['blocked', 'verification_required', 'network_down', 'rate_limit'],
            'idle': [],
        }
        for n, (key, statuses) in enumerate(cases.items()):
            self.add(key, added=BOUGHT + 60 + n)
            for i, status in enumerate(statuses):
                self.observe(key, status, BOUGHT + 1000 + 100 * i, target=OTHER if i % 2 else URL)
        self.add('late', added=BOUGHT + 7200)                     # bought after the interval
        self.add('beta', provider='Beta')                          # another provider
        self.observe('late', 'auth_failed', NOW - 10)
        self.observe('beta', 'auth_failed', NOW - 10)
        self.observe('ok', 'auth_failed', BOUGHT - 10 + 60)        # before the check window
        self.observe('ok', 'auth_failed', NOW + 10)                 # future reading
        data = self.build(checks_from=BOUGHT + 500)

        self.assertEqual(data['schema'], 'purchase-history/1')
        self.assertEqual(data['summary'], dict(items=6, fault_confirmed=1, unconfirmed=1, intermittent=1, working=1,
                                               not_attributable=1, unchecked=1, country_mismatch=0))
        items = {item['item']: item for item in data['items']}
        self.assertEqual([items[n]['verdict'] for n in range(1, 7)],
                         ['working', 'fault_confirmed', 'intermittent', 'unconfirmed', 'not_attributable', 'unchecked'])
        dead = items[2]
        self.assertEqual((dead['observations'], dead['passed'], dead['access_failures'], dead['site_failures'],
                          dead['unknown']), (4, 1, 2, 0, 1))
        self.assertEqual(dead['statuses'], dict(auth_failed=1, connect_refused=1, passed=1, timeout=1))
        self.assertEqual(dead['access_failure_at'], [BOUGHT + 1100, BOUGHT + 1300])
        self.assertEqual(dead['failing_since'], BOUGHT + 1100)
        self.assertEqual((dead['first_check_at'], dead['last_check_at'], dead['last_passed_at']),
                         (BOUGHT + 1000, BOUGHT + 1300, BOUGHT + 1000))
        ok = items[1]
        self.assertEqual((ok['observations'], ok['access_failures'], ok['site_failures']), (3, 0, 1))
        site = items[5]
        self.assertEqual((site['site_failures'], site['unknown'], site['access_failures']), (2, 2, 0))
        self.assertIsNone(items[6]['first_check_at'])
        self.assertEqual(data['coverage'], dict(complete=False, checked_items=5, unchecked_items=1,
                                                truncated_items=0, rotated_items=0))
        self.assertEqual(data['notes'], ['unchecked_items'])
        for item in data['items']:
            self.assertEqual(item['observations'],
                             item['passed'] + item['access_failures'] + item['site_failures'] + item['unknown'])
            self.assertEqual(sum(item['statuses'].values()), item['observations'])

    def test_result_is_anonymous_read_only_and_offline(self):
        self.add('a1', expires='2030-01-31')
        self.observe('a1', 'auth_failed', NOW - 30, target=OTHER, country='NL')
        self.observe('a1', 'auth_failed', NOW - 20, target=OTHER)
        self.conn.execute('PRAGMA query_only=ON')
        with offline_network() as attempts:
            data = self.build()
        self.assertEqual(list(attempts), [])
        self.assertEqual(json.loads(json.dumps(data, allow_nan=False)), data)
        self.assertEqual(data['items'][0]['expires'], '2030-01-31')
        text = json.dumps(data)
        for leaked in (SECRET, 'vault:', 'user-', '198.51.100', 'Alpha', 'a1', 'invalid', 'cart', 'http', 'e1'):
            self.assertNotIn(leaked, text)

    def test_empty_store_is_not_modified(self):
        self.add('a1')
        self.conn.execute('PRAGMA query_only=ON')
        data = self.build()
        self.assertEqual(data['items'][0]['verdict'], 'unchecked')
        self.assertIsNone(self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN ('personal_history','private_traffic')").fetchone())
        empty = self.build(provider='Nobody')
        self.assertEqual((empty['summary']['items'], empty['coverage']['complete'], empty['notes']),
                         (0, False, ['no_items']))

    def test_country_is_compared_only_on_successful_observations(self):
        self.add('nl', added=BOUGHT + 1)
        self.add('us', added=BOUGHT + 2)
        self.add('none', added=BOUGHT + 3)
        self.observe('nl', 'passed', NOW - 50, country='nl')
        self.observe('us', 'passed', NOW - 50, country='US')
        self.observe('us', 'passed', NOW - 40, country='NL')
        self.observe('us', 'auth_failed', NOW - 30, country='DE')    # failure carries no country
        self.observe('none', 'passed', NOW - 50, target='http://service.invalid/')
        data = self.build(country='nl')
        self.assertEqual(data['conditions']['country'], 'NL')
        countries = [item['country'] for item in data['items']]
        self.assertEqual(countries, [dict(matched=1, mismatched=0, unrecorded=0),
                                     dict(matched=1, mismatched=1, unrecorded=0),
                                     dict(matched=0, mismatched=0, unrecorded=1)])
        self.assertEqual(data['summary']['country_mismatch'], 1)
        self.assertIn('country_unrecorded', data['notes'])
        self.assertIsNone(self.build()['items'][0]['country'])

    def test_traffic_limit_and_incomplete_coverage(self):
        self.add('big')
        self.add('cut')
        self.add('new', revision=2, rotated=NOW - 3600)
        self.conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY, bytes INTEGER NOT NULL)')
        self.conn.execute("INSERT INTO private_traffic VALUES('big', 700000000), ('new', -5)")
        self.observe('big', 'passed', NOW - 100, traffic=1000)
        self.observe('big', 'passed', BOUGHT + 90, traffic=7)           # since purchase, before the window
        self.observe('big', 'passed', BOUGHT + 30, traffic=50)          # before the access was added
        for i in range(history.MAX_HISTORY + 2):
            self.observe('cut', 'passed', NOW - 5000 + i, traffic=1)
        self.observe('new', 'connect_refused', NOW - 60, revision=2)
        data = self.build(checks_from=BOUGHT + 100, traffic_limit_mb=700)
        big, cut, new = data['items']
        self.assertEqual(big['traffic'], dict(gateway_bytes=700_000_000, check_bytes=1007))
        self.assertEqual(new['traffic'], dict(gateway_bytes=0, check_bytes=0))
        self.assertEqual(cut['observations'], history.MAX_HISTORY)
        self.assertTrue(cut['truncated'])
        self.assertTrue(new['rotated'])
        self.assertTrue(all('_short' not in row for row in data['items']))
        self.assertEqual(data['traffic'], dict(gateway_bytes=700_000_000, check_bytes=1007 + history.MAX_HISTORY,
                                               total_bytes=700_001_135, limit_bytes=700_000_000,
                                               exceeded=True, lower_bound=True))
        self.assertEqual(data['coverage'], dict(complete=False, checked_items=3, unchecked_items=0,
                                                truncated_items=1, rotated_items=1))
        self.assertEqual(data['notes'], ['history_truncated', 'credentials_rotated', 'traffic_lower_bound'])
        self.assertIsNone(self.build()['traffic']['exceeded'])

    def test_stores_are_pooled_once_and_ordered_by_purchase_time(self):
        other = self.database()
        self.add('x', added=BOUGHT + 50, conn=other)
        self.add('y', added=BOUGHT + 10)
        self.observe('x', 'passed', NOW - 10, conn=other)
        data = self.build({'session': self.conn, 'file': other, 'again': self.conn})
        self.assertEqual([(i['item'], i['added_at'], i['verdict']) for i in data['items']],
                         [(1, BOUGHT + 10, 'unchecked'), (2, BOUGHT + 50, 'working')])
        self.assertTrue(self.build([self.conn, other])['items'])

    def test_iso_times_deadline_and_complete_coverage(self):
        self.add('a1')
        self.observe('a1', 'passed', NOW - 10)
        def stamp(seconds):
            return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace('+00:00', 'Z')
        data = self.build(purchased_from=stamp(BOUGHT), checks_until='2027-01-15T10:00:00+02:00',
                          refund_until=stamp(NOW + 3600))
        self.assertEqual(data['conditions']['purchased_from'], BOUGHT)
        self.assertEqual(data['conditions']['checks_until'], NOW)
        self.assertEqual(data['refund'], dict(deadline='2027-01-15T09:00:00Z', deadline_at=NOW + 3600,
                                              remaining_seconds=3600, passed=False))
        self.assertEqual(data['coverage']['complete'], True)
        self.assertEqual(data['notes'], [])
        late = self.build(now=NOW + 7200, refund_until=NOW + 3600)
        self.assertEqual((late['refund']['remaining_seconds'], late['refund']['passed']), (0, True))
        self.assertIn('refund_deadline_passed', late['notes'])

    def test_an_observation_older_than_the_access_cannot_make_it_look_broken(self):
        self.add('later')
        self.observe('later', 'auth_failed', BOUGHT + 15)
        self.observe('later', 'auth_failed', BOUGHT + 30)
        self.assertEqual(self.build()['summary']['unchecked'], 1)

    def test_small_batch_does_not_decode_an_unrelated_providers_history(self):
        self.add('ours')
        self.add('theirs', provider='Other')
        self.observe('ours', 'passed', NOW - 60)
        self.observe('theirs', 'passed', NOW - 60)
        with patch.object(history, '_events', wraps=history._events) as read:
            data = self.build()
        self.assertEqual(read.call_count, 1)
        self.assertEqual(data['summary']['working'], 1)

    def test_too_many_items_is_rejected(self):
        self.conn.executemany("INSERT INTO accesses VALUES(?,'e1','none',NULL,1,?,NULL)",
                              [(f'k{n}', BOUGHT + 1) for n in range(purchase.MAX_ITEMS + 1)])
        self.conn.executemany("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                              "VALUES(?,1,'Alpha','','',0)", [(f'k{n}',) for n in range(purchase.MAX_ITEMS + 1)])
        with self.assertRaises(purchase.PurchaseError) as caught:
            self.build()
        self.assertEqual(caught.exception.code, 'too_many_items')

    def test_invalid_requests_have_fixed_codes(self):
        base = dict(provider='Alpha', purchased_from=BOUGHT, purchased_until=BOUGHT + 1, checks_from=BOUGHT,
                    checks_until=NOW, refund_until=NOW)
        cases = [
            ('invalid_request', [1]),
            ('invalid_request', dict(base, extra=1)),
            ('invalid_request', {k: v for k, v in base.items() if k != 'refund_until'}),
            ('invalid_provider', dict(base, provider='user:pw@203.0.113.1')),
            ('invalid_provider', dict(base, provider='https://alpha.invalid')),
            ('invalid_provider', dict(base, provider=['Alpha'])),
            ('invalid_time', dict(base, checks_from='2026-12-01')),
            ('invalid_time', dict(base, checks_from='2026-12-01T10:00:00')),
            ('invalid_time', dict(base, checks_from=float('nan'))),
            ('invalid_time', dict(base, checks_from=True)),
            ('invalid_time', dict(base, checks_from='2026-13-01T10:00:00Z')),
            ('invalid_interval', dict(base, checks_until=NOW + 1, refund_until=NOW + 9)),   # future
            ('invalid_interval', dict(base, checks_from=BOUGHT - 1)),
            ('invalid_interval', dict(base, checks_from=NOW)),
            ('invalid_interval', dict(base, refund_until=NOW - 1)),
            ('invalid_interval', dict(base, purchased_until=BOUGHT - 1)),
            ('invalid_interval', dict(base, purchased_from=NOW - 400 * history.DAY,
                                      checks_from=NOW - 400 * history.DAY)),
            ('invalid_country', dict(base, country='NLD')),
            ('invalid_country', dict(base, country=7)),
            ('invalid_limit', dict(base, traffic_limit_mb=0)),
            ('invalid_limit', dict(base, traffic_limit_mb=1.5)),
            ('invalid_limit', dict(base, traffic_limit_mb=True)),
        ]
        for code, request in cases:
            with self.subTest(code=code, request=request), self.assertRaises(purchase.PurchaseError) as caught:
                purchase.build({'session': self.conn}, request, now=NOW)
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn(SECRET, str(caught.exception))
        with self.assertRaises(purchase.PurchaseError) as caught:
            purchase.build([self.conn], base, now=float('inf'))
        self.assertEqual(caught.exception.code, 'invalid_time')
        self.assertTrue(issubclass(purchase.PurchaseError, ValueError))


if __name__ == '__main__':
    unittest.main()
