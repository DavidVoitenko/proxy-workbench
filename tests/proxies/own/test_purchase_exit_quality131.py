"""Current, private, time-bounded exit labels from saved purchase observations."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history, trial_exit_quality
from proxy_workbench.proxies.providers import purchase_acceptance as acceptance
from tests.proxies.providers import test_purchase_history as fixture


NOW = fixture.NOW
LABELS = ('mobile', 'listed')
ECHO = ('missing', None, None)


class PurchaseExitQuality(unittest.TestCase):
    database = fixture.PurchaseHistoryTests.database
    add = fixture.PurchaseHistoryTests.add
    build = fixture.PurchaseHistoryTests.build

    def setUp(self):
        self.conn = self.database()
        self.add('private-item')

    def save(self, at, *, key='private-item', target=fixture.URL, labels=LABELS, status='passed', rev=1):
        self.assertTrue(history.record(self.conn, key, rev, target, status, 10, at,
                                       family=4, country_evidence=ECHO, exit_quality=labels))

    def test_exact_time_and_no_effect_on_acceptance_or_entry_fields(self):
        stamp = NOW - 123.0625
        self.save(stamp)
        self.conn.execute('PRAGMA query_only=ON')
        with patch.object(trial_exit_quality.Snapshot, 'configured', side_effect=AssertionError):
            result = self.build(acceptance_summary=True, include_timeline=True, country='DE')
        item = result['items'][0]
        self.assertEqual(item['exit_quality'], dict(network='mobile', denylist='listed', at=stamp))
        self.assertNotIn('network_type', item)
        self.assertNotIn('blacklist_overlap', item)
        baseline = deepcopy(result)
        baseline['items'][0].pop('exit_quality')
        self.assertEqual(acceptance.evaluate(result), acceptance.evaluate(baseline))
        self.assertEqual(result['acceptance_summary'], acceptance.evaluate(baseline))
        for marker in ('private-item', fixture.SECRET, fixture.ENDPOINT, 'service.invalid',
                       history.profile_id(fixture.URL), 'Alpha'):
            self.assertNotIn(marker, json.dumps(result))

    def test_last_in_window_only_no_fallback_to_another_task(self):
        self.save(NOW - 11)
        self.save(NOW - 10, target=fixture.OTHER, labels=None)
        self.assertNotIn('exit_quality', self.build()['items'][0])
        earlier = self.build(checks_from=NOW - 12, checks_until=NOW - 11)
        self.assertEqual(earlier['items'][0]['exit_quality']['at'], NOW - 11)
        self.save(NOW - 9, labels=('isp', 'not_listed'))
        self.save(NOW - 8, status='proxy_error')
        self.assertNotIn('exit_quality', self.build()['items'][0])
        self.save(NOW - 7, target='http://service.invalid/ready')
        self.assertNotIn('exit_quality', self.build()['items'][0])
        self.save(NOW - 6, labels=('unknown', 'unknown'))
        self.assertEqual(self.build()['items'][0]['exit_quality']['network'], 'unknown')
        self.save(NOW - 6, target=fixture.OTHER)
        self.assertNotIn('exit_quality', self.build()['items'][0])

    def test_freshness_uses_generation_time_and_inclusive_cutoff(self):
        self.save(NOW - history.DAY - 1)
        self.assertNotIn('exit_quality', self.build(checks_until=NOW - history.DAY)['items'][0])
        self.save(NOW - history.DAY)
        self.assertIn('exit_quality', self.build()['items'][0])
        options = dict(acceptance_summary=True, acceptance_stale_hours=1)
        self.assertNotIn('exit_quality', self.build(**options)['items'][0])
        self.save(NOW - 3600)
        self.assertIn('exit_quality', self.build(**options)['items'][0])

    def test_no_carry_over_from_old_revision_or_undated_rotation(self):
        self.save(NOW - 30)
        self.conn.execute('UPDATE accesses SET access_revision=2')
        self.conn.execute('UPDATE personal SET revision=2')
        self.assertNotIn('exit_quality', self.build()['items'][0])
        self.save(NOW - 20, rev=2)
        self.assertNotIn('exit_quality', self.build()['items'][0])
        self.conn.execute('UPDATE accesses SET rotated_at=?', (NOW - 10,))
        self.assertNotIn('exit_quality', self.build()['items'][0])
        self.save(NOW - 9, rev=2, labels=('hosting', 'unknown'))
        self.assertEqual(self.build()['items'][0]['exit_quality']['network'], 'hosting')

    def test_split_group_and_fact_for_another_task(self):
        self.save(NOW - 5)
        self.save(NOW - 4, target=fixture.OTHER)
        self.conn.execute('UPDATE personal_history SET trimmed_at=?', (NOW - 5,))
        self.assertNotIn('exit_quality', self.build(checks_until=NOW - 5)['items'][0])
        self.assertIn('exit_quality', self.build()['items'][0])
        facts = json.loads(self.conn.execute('SELECT facts FROM personal_evidence').fetchone()[0])
        facts[-1][1] = history.profile_id(fixture.URL)
        self.conn.execute('UPDATE personal_evidence SET facts=?', (json.dumps(facts),))
        self.assertNotIn('exit_quality', self.build()['items'][0])

    def test_standalone_validation_fails_closed(self):
        self.save(NOW - 1)
        result = self.build(include_timeline=True)
        for changes in (dict(network='invented'), dict(denylist='clean'), dict(at=NOW-2),
                        dict(at=True), dict(secret='private')):
            broken = deepcopy(result)
            broken['items'][0]['exit_quality'].update(changes)
            with self.assertRaisesRegex(acceptance.AcceptanceError, '^invalid_report$'):
                acceptance.evaluate(broken)
