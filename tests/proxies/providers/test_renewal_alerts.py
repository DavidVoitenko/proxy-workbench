"""Pre-renewal private proxy alert summary tests. Offline, synthetic, read-only."""
from contextlib import closing
from datetime import datetime, timezone
import json
import unittest

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import purchase_history, renewal_alerts
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000  # 2027-01-15T08:00:00Z
ADDED = NOW - 3 * history.DAY
URL = 'https://service.invalid/ready'
ALT = 'https://shop.invalid/check'
ENDPOINT = 'http://198.51.100.23:8123'
SECRET = 'hunter2-secret'
KEYS = frozenset({
    'days', 'due', 'working', 'fault_confirmed', 'stale',
    'unchecked', 'inconclusive', 'incomplete', 'unknown_expiry', 'expired',
})


class RenewalAlertsTests(unittest.TestCase):
    def database(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        conn.execute("INSERT INTO endpoints VALUES('e1', ?)", (ENDPOINT,))
        return conn

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.conn = self.database()

    def add(self, key, expires='2027-01-17', *, conn=None, provider='Alpha',
            status='unchecked', revision=1, access_revision=None, added=ADDED, rotated=None):
        store = conn or self.conn
        acc_rev = revision if access_revision is None else access_revision
        store.execute("INSERT INTO accesses VALUES(?,'e1','basic',?,?,?,?)",
                      (key, f'vault:{SECRET}-{key}', acc_rev, added, rotated))
        store.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb,status) "
                      "VALUES(?,?,?,?,?,0,?)", (key, revision, provider, f'note-{SECRET}', expires, status))

    def observe(self, key, status, at, *, conn=None, target=URL, revision=1):
        self.assertTrue(history.record(conn or self.conn, key, revision, target, status, 5, at))

    def _assert_shape(self, result, expected_days):
        self.assertEqual(set(result), KEYS)
        for value in result.values():
            self.assertIs(type(value), int)
            self.assertGreaterEqual(value, 0)
        self.assertEqual(result['days'], expected_days)
        self.assertEqual(result['due'], sum(
            result[k] for k in ('working', 'fault_confirmed', 'stale', 'unchecked', 'inconclusive', 'incomplete')
        ))

    def test_matches_purchase_report_anonymity_and_status_transitions(self):
        self.add('ok', '2027-01-15')
        self.observe('ok', 'passed', NOW - 10)
        self.add('dead', '2027-01-17')
        self.observe('dead', 'connect_refused', NOW - 20)
        self.observe('dead', 'proxy_timeout', NOW - 10)
        self.add('old', '2027-01-21')
        self.observe('old', 'passed', NOW - history.DAY - 1)
        self.add('idle', '2027-01-16')
        for key in ('site', 'one', 'conflict', 'same_ts', 'late_site'):
            self.add(key, '2027-01-18')
        self.observe('site', 'blocked', NOW - 10)
        self.observe('site', 'rate_limit', NOW - 5)
        self.observe('one', 'proxy_error', NOW - 10)
        self.observe('conflict', 'proxy_error', NOW - 10)
        self.observe('conflict', 'passed', NOW - 10, target=ALT)
        self.observe('same_ts', 'proxy_error', NOW - 10)
        self.observe('same_ts', 'proxy_timeout', NOW - 10, target=ALT)
        self.observe('late_site', 'proxy_error', NOW - 30)
        self.observe('late_site', 'proxy_timeout', NOW - 20)
        self.observe('late_site', 'network_down', NOW - 10)
        self.add('trim', '2027-01-19')
        for i in range(history.MAX_HISTORY + 1, 0, -1):
            self.observe('trim', 'proxy_error', NOW - i)
        self.add('undated_rot', '2027-01-19', revision=2, rotated=None)
        for key, expiry in (('expired', '2027-01-14'), ('missing', ''), ('bad_date', '2027-02-29'), ('later', '2027-01-22')):
            self.add(key, expiry)

        conns = {'session': self.conn}
        summary = renewal_alerts.summarize(conns, days=7, now=NOW)
        self._assert_shape(summary, 7)
        report = purchase_history.build(conns, dict(
            provider='Alpha', purchased_from=ADDED - 60, purchased_until=ADDED + 60,
            checks_from=ADDED, checks_until=NOW, renewal_days=7), now=NOW)['renewal']
        for key in KEYS - {'days'}:
            self.assertEqual(summary[key], report[key], key)
        self.assertEqual(summary, dict(days=7, due=11, working=1, fault_confirmed=1, stale=1,
                                       unchecked=1, inconclusive=5, incomplete=2, unknown_expiry=2, expired=1))
        dumped = json.dumps(summary, allow_nan=False)
        for leaked in (SECRET, 'vault:', 'note-', '198.51.100', 'Alpha', 'service.invalid', 'http', 'e1'):
            self.assertNotIn(leaked, dumped)

        # Status transitions: recovery turns fault_confirmed -> working; aging splits 24h window.
        self.observe('dead', 'passed', NOW)
        recovered = renewal_alerts.summarize(conns, days=7, now=NOW)
        self.assertEqual((recovered['working'], recovered['fault_confirmed']), (2, 0))
        aged = renewal_alerts.summarize(conns, days=7, now=NOW + history.DAY + 1)
        self._assert_shape(aged, 7)
        self.assertEqual((aged['expired'], aged['working'], aged['stale'], aged['unchecked']), (2, 0, 7, 2))

    def test_pools_open_stores_keeps_same_endpoint_logins_and_ignores_deleted_or_old_revisions(self):
        other = self.database()
        self.add('u1', '2027-01-15', provider='Alpha')
        self.add('u2', '2027-01-16', provider='Beta')          # same endpoint_id 'e1', second login
        self.observe('u1', 'passed', NOW - 10)
        self.observe('u2', 'auth_failed', NOW - 20)
        self.observe('u2', 'connect_refused', NOW - 10)
        for key, exp, st in (('del_due', '2027-01-15', 'delete_pending'),
                             ('del_exp', '2027-01-10', 'delete_pending'), ('del_unk', '', 'delete_pending')):
            self.add(key, exp, status=st)
        self.add('stale_rev', '2027-01-15', revision=1, access_revision=2)

        self.add('rot', '2027-01-17', conn=other, provider='Gamma', revision=2, rotated=NOW - 100)
        self.observe('rot', 'auth_failed', NOW - 120, conn=other, revision=2)  # before rotated
        self.observe('rot', 'passed', NOW - 5, conn=other, revision=2)
        self.add('old_hist', '2027-01-18', conn=other, revision=2, rotated=NOW - 50)
        other.execute("INSERT INTO personal_history VALUES('old_hist',1,?,NULL,0,NULL,?)", (
            ADDED, json.dumps([[NOW - 20, '', '', 'proxy_error', 5, None, 0],
                               [NOW - 10, '', '', 'proxy_timeout', 5, None, 0]])))
        self.add('rot_only_old', '2027-01-18', conn=other, revision=2, rotated=NOW - 50)
        self.observe('rot_only_old', 'proxy_error', NOW - 60, conn=other, revision=2)

        summary = renewal_alerts.summarize({'session': self.conn, 'file': other, 'dup': self.conn}, now=NOW)
        self._assert_shape(summary, 7)
        self.assertEqual(summary, dict(days=7, due=5, working=2, fault_confirmed=1, stale=0,
                                       unchecked=2, inconclusive=0, incomplete=0, unknown_expiry=0, expired=0))
        empty = renewal_alerts.summarize({}, now=NOW)
        self._assert_shape(empty, 7)
        self.assertEqual(empty['due'] + empty['unknown_expiry'] + empty['expired'], 0)

    def test_boundaries_read_only_without_history_table_and_validation(self):
        late_utc = int(datetime(2027, 1, 15, 23, 59, 59, tzinfo=timezone.utc).timestamp())
        since = late_utc - history.DAY
        for key, exp in (('today', '2027-01-15'), ('day7', '2027-01-21'), ('day8', '2027-01-22'),
                         ('day366', '2028-01-15'), ('day367', '2028-01-16'), ('yday', '2027-01-14')):
            self.add(key, exp)

        plain = self.database()
        self.add('plain_due', '2027-01-15', conn=plain)
        plain.execute('PRAGMA query_only=ON')
        plain_summary = renewal_alerts.summarize({'plain': plain}, now=late_utc)
        self._assert_shape(plain_summary, 7)
        self.assertEqual((plain_summary['due'], plain_summary['unchecked']), (1, 1))
        self.assertIsNone(plain.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN ('personal_history','private_traffic')").fetchone())

        self.observe('today', 'passed', since)                  # exact 24h boundary -> working
        self.observe('today', 'auth_failed', late_utc + 1)        # future check -> ignored
        self.observe('day7', 'proxy_error', since - 1)            # 1s past 24h -> stale
        self.observe('day8', 'proxy_error', since - 1)
        self.observe('day8', 'proxy_timeout', since + 1)          # only 1 failure in 24h -> inconclusive
        self.observe('day366', 'proxy_error', since)
        self.observe('day366', 'proxy_timeout', since + 1)        # both in 24h -> fault_confirmed
        self.conn.execute('PRAGMA query_only=ON')

        d1 = renewal_alerts.summarize({'s': self.conn}, days=1, now=late_utc)
        self.assertEqual((d1['days'], d1['due'], d1['working'], d1['expired']), (1, 1, 1, 1))
        d7 = renewal_alerts.summarize({'s': self.conn}, days=7, now=late_utc)
        self.assertEqual((d7['due'], d7['working'], d7['stale'], d7['expired']), (2, 1, 1, 1))
        d366 = renewal_alerts.summarize({'s': self.conn}, days=366, now=late_utc)
        self.assertEqual((d366['due'], d366['working'], d366['stale'],
                          d366['inconclusive'], d366['fault_confirmed'], d366['expired']),
                         (4, 1, 1, 1, 1, 1))

        for bad_days in (0, -1, 367, False, True, 1.5, '7', None):
            with self.subTest(days=bad_days), self.assertRaises(ValueError):
                renewal_alerts.summarize({'s': self.conn}, days=bad_days, now=late_utc)
        for bad_now in (-1, float('nan'), True, '2027-01-15'):
            with self.subTest(now=bad_now), self.assertRaises(ValueError):
                renewal_alerts.summarize({'s': self.conn}, now=bad_now)
