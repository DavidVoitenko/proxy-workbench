"""Private country evidence across old buffers, timestamp collisions and retention."""
import json
import unittest

from proxy_workbench.proxies.own import history
from proxy_workbench.proxies.providers import purchase_acceptance
from tests.proxies.providers import test_purchase_history as fixture


NOW = fixture.NOW
FIRST = fixture.URL
SECOND = fixture.OTHER
CONFIRMED = ('confirmed', 'DE', 'DE')
CONFLICT = ('conflict', 'DE', 'FR')


class CountryHistoryRollover(unittest.TestCase):
    database = fixture.PurchaseHistoryTests.database
    build = fixture.PurchaseHistoryTests.build

    def setUp(self):
        self.conn = self.database()
        fixture.PurchaseHistoryTests.add(self, 'key')

    def save(self, offset, evidence, target=FIRST, status='passed'):
        return history.record(self.conn, 'key', 1, target, status, 1, NOW + offset,
                              country_evidence=evidence, family=4, https_connect=True)

    def report(self, expected):
        report = self.build(country='DE', acceptance_summary=True)
        for summary in (report['acceptance_summary'], purchase_acceptance.evaluate(report)):
            check = summary['items'][0]['checks']['country']
            self.assertEqual(check['status'], expected)
            if expected != 'sufficient':
                self.assertFalse(check['proves_exit'])
                self.assertTrue(check['needs_recheck'])
        return report['items'][0]['country_evidence']

    def test_tied_profiles_keep_conflict_in_both_orders(self):
        self.assertTrue(self.save(-3, CONFLICT))
        self.assertTrue(self.save(-3, CONFIRMED, SECOND))
        self.assertIsNone(history.summary(self.conn, NOW)['key']['country_evidence'])
        self.assertEqual(self.report('disputed')['status'], 'conflict')
        self.assertTrue(self.save(-2, CONFIRMED))
        self.assertTrue(self.save(-2, CONFLICT, SECOND))
        self.assertTrue(self.save(-1, None, status='proxy_error'))
        self.assertIsNone(history.summary(self.conn, NOW)['key']['country_evidence'])
        evidence = self.report('disputed')
        self.assertEqual(evidence['status'], 'conflict')
        self.assertEqual(evidence['counts']['conflict'], 2)

    def test_failure_retry_does_not_remove_dispute_and_restore_older_match(self):
        self.assertTrue(self.save(-3, CONFIRMED))
        self.assertTrue(self.save(-2, CONFLICT))
        self.assertFalse(self.save(-2, None, status='proxy_error'))
        self.assertTrue(self.save(-1, None, status='proxy_error'))
        self.assertEqual(self.report('disputed')['last_conflict_at'], NOW - 2)

    def test_reused_key_does_not_inherit_removed_lookup(self):
        self.assertTrue(self.save(-1, CONFLICT))
        self.conn.execute("UPDATE personal_history SET events='[]'")
        self.assertTrue(history.record(self.conn, 'key', 1, FIRST, 'passed', 1, NOW - 1, family=4))
        self.assertIsNone(history.summary(self.conn, NOW)['key']['country_evidence'])
        self.assertIsNone(self.report('missing'))

    def test_split_timestamp_at_retention_limit_does_not_promote_match(self):
        self.assertTrue(self.save(-150, CONFLICT))
        self.assertTrue(self.save(-150, CONFIRMED, SECOND))
        for i in range(126):
            self.assertTrue(self.save(-149 + i, None, status='proxy_error'))
        self.assertEqual(self.report('disputed')['counts']['conflict'], 1)
        self.assertTrue(self.save(-1, None, status='proxy_error'))
        self.assertIsNone(self.report('missing'))

    def test_legacy_events_and_facts_survive_append_then_roll_off_together(self):
        self.conn.execute(history._HISTORY)
        self.conn.execute(history._EVIDENCE)
        task = history.profile_id(FIRST)
        old = [NOW - 140, 'https://service.invalid', task, 'passed', 3, 'DE', 50]
        raw = json.dumps([old, [NOW - 139, *old[1:], 6]])
        self.conn.execute("INSERT INTO personal_history VALUES('key',1,?,NULL,0,NULL,?)", (old[0], raw))
        self.conn.execute("INSERT INTO personal_evidence VALUES('key',1,?)",
                          (json.dumps([[NOW - 139, task, None, True]]),))
        self.assertIsNone(self.report('sufficient'))
        for offset in range(-130, 0):
            self.assertTrue(self.save(offset, CONFLICT if offset == -1 else CONFIRMED))
        raw, facts = self.conn.execute('SELECT events,facts FROM personal_history JOIN personal_evidence USING(id)').fetchone()
        events, records = json.loads(raw), json.loads(facts)
        self.assertEqual((len(events), len(records)), (128, 128))
        self.assertEqual([(e[0], e[2]) for e in events], [(f[0], f[1]) for f in records])
        self.assertTrue(all(len(e) == 8 for e in events))
        self.assertEqual(self.report('disputed')['counts']['confirmed'], 127)

    def test_conflict_retry_revokes_the_first_country_without_a_second_check(self):
        self.assertTrue(self.save(-2, CONFIRMED))
        self.assertFalse(self.save(-2, CONFLICT))
        self.assertFalse(self.save(-2, CONFIRMED))
        self.assertEqual(self.report('disputed')['counts']['conflict'], 1)
        self.assertEqual(history.summary(self.conn, NOW)['key']['checks_7d'], 1)

    def test_incomplete_tied_lookup_is_not_upgraded_by_another_profile(self):
        self.assertTrue(self.save(-2, ('error', 'DE', None)))
        self.assertTrue(self.save(-2, CONFIRMED, SECOND))
        self.assertEqual(self.report('missing')['status'], 'error')
