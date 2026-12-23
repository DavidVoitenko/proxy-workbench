"""Opt-in anonymous check times from synthetic private history."""
from collections import Counter
import json
import unittest

from proxy_workbench.proxies.own import history
from proxy_workbench.proxies.providers import purchase_history as purchase
from tests.proxies.providers import test_purchase_history as fixture


class PurchaseTimeline(unittest.TestCase):
    database = fixture.PurchaseHistoryTests.database
    add = fixture.PurchaseHistoryTests.add
    observe = fixture.PurchaseHistoryTests.observe
    build = fixture.PurchaseHistoryTests.build

    def setUp(self):
        self.conn = self.database()
        self.add('private-access')

    def test_strict_opt_in_preserves_default_and_only_adds_two_fields(self):
        self.observe('private-access', 'passed', fixture.NOW - 1, country='DE')
        options = dict(acceptance_summary=True, country='DE', renewal_days=2)
        baseline = self.build(**options)
        self.assertNotIn('include_timeline', baseline['conditions'])
        self.assertNotIn('timeline', baseline['items'][0])
        self.assertEqual(self.build(include_timeline=False, **options), baseline)
        expanded = self.build(include_timeline=True, **options)
        self.assertIs(expanded['conditions'].pop('include_timeline'), True)
        self.assertEqual(expanded['items'][0].pop('timeline'), [dict(at=fixture.NOW - 1, status='passed')])
        self.assertEqual(expanded, baseline)
        for bad in (0, 1, 1.0, None, 'true', [], {}):
            with self.subTest(bad=bad), self.assertRaisesRegex(purchase.PurchaseError, '^invalid_request$'):
                self.build(include_timeline=bad)

    def test_inclusive_bounds_stable_ties_and_private_fields(self):
        start, end = fixture.NOW - 20.125, fixture.NOW - 0.125
        self.add('empty', added=fixture.BOUGHT + 61)
        self.add('unrelated', provider='Other')
        self.observe('unrelated', 'auth_failed', start)
        self.observe('private-access', 'blocked', end)
        self.observe('private-access', 'timeout', start - 0.001)
        self.observe('private-access', 'passed', start, country='NL', traffic=987654)
        self.observe('private-access', 'proxy_error', start, target=fixture.OTHER)
        self.observe('private-access', 'verification_required', end - 1)
        self.observe('private-access', 'passed', end + 0.001)
        self.observe('private-access', 'passed', fixture.NOW + 1)
        self.conn.execute('PRAGMA query_only=ON')
        first, empty = self.build(include_timeline=True, checks_from=start, checks_until=end)['items']
        self.assertEqual(empty['timeline'], [])
        timeline = first['timeline']
        self.assertEqual(timeline, [
            dict(at=start, status='passed'), dict(at=start, status='proxy_error'),
            dict(at=end - 1, status='verification_required'), dict(at=end, status='blocked')])
        self.assertEqual(len(timeline), first['observations'])
        self.assertEqual(Counter(row['status'] for row in timeline), first['statuses'])
        for marker in ('private-access', fixture.SECRET, fixture.ENDPOINT, 'invalid', '987654', 'NL',
                       history.profile_id(fixture.URL), history.profile_id(fixture.OTHER)):
            self.assertNotIn(marker, json.dumps(timeline))

    def test_only_retained_status_codes_after_addition_and_rotation(self):
        added = fixture.BOUGHT + 60
        self.observe('private-access', 'passed', added - 1)
        self.observe('private-access', 'untrusted-private-value', added)
        self.add('rotated', added=added + 1)
        self.observe('rotated', 'auth_failed', added + 2)
        self.conn.execute("UPDATE accesses SET access_revision=2,rotated_at=? WHERE id='rotated'", (added + 3,))
        self.conn.execute("UPDATE personal SET revision=2 WHERE id='rotated'")
        self.assertEqual(self.build(include_timeline=True)['items'][1]['timeline'], [])
        for i in range(history.MAX_HISTORY + 2):
            self.observe('rotated', 'passed', added + 4 + i, revision=2)
        first, rotated = self.build(include_timeline=True)['items']
        self.assertEqual(first['timeline'], [dict(at=added, status='unknown')])
        self.assertTrue(rotated['truncated'])
        self.assertEqual(rotated['timeline'], [dict(at=added + 6 + i, status='passed')
                                               for i in range(history.MAX_HISTORY)])
