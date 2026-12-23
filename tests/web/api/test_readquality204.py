"""Narrow /v1/results pages when the complete sort keys need validation."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_results177 as previous


class NarrowPages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    request = previous.RankedResults.request

    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.enterContext(patch.object(api, '_MAX_CHECKED_AT_ROWS', 64))
        self.enterContext(patch.object(api, '_MAX_MEASUREMENT_ROWS', 64))
        self.rows = [fast.record(i, latency_ms=150, score=i % 3, reliability=(i % 5) / 5,
                                 checked_at=self.now - 1, hosting=False,
                                 speed={'mbps': 35 if i % 16 == 0 else 34})
                     for i in range(320)]
        self.rows[0]['checked_at'] = self.now - 600
        self.rows[16]['valid_until'] = self.now + 1
        self.rows[160]['collection_id'] = 'other'
        self.publish(self.rows)
        self.query = dict(min_mbps=35, max_latency_ms=150, max_age_seconds=600,
                          exclude_hosting=True, include_age=False, limit=4)

    def test_both_orders_match_general_filter_and_full_sort_on_every_page(self):
        for sort in ('quality', 'speed'):
            with self.subTest(sort=sort):
                params = dict(self.query, sort=sort)
                view = self.server.exports._view()
                reference = api._ExportView(view.rows, view.fresh, view.status, view.since, view.until)
                while True:
                    actual = self.request(params)
                    self.assertEqual(actual.json()['total'], 19)
                    self.assertTrue(view._subset_sorts[sort])
                    self.assertNotIn(sort, view._orders)
                    with patch.object(self.server.exports, '_view', return_value=reference), \
                            patch.object(reference, 'large_candidates', return_value=None):
                        full = self.request(params)
                    self.assertEqual(actual.content, full.content)
                    self.assertEqual(actual.headers['etag'], full.headers['etag'])
                    cursor = actual.json()['next_cursor']
                    if cursor is None:
                        break
                    params = dict(params, cursor=cursor)

    def test_newly_eligible_row_requires_validation_even_outside_the_filter(self):
        self.rows[1]['checked_at'] = self.now + api.READ_POLICY.future_tolerance_seconds + 1
        self.rows[1]['score'] = '8'
        self.publish(self.rows)
        query = dict(self.query, sort='quality')
        self.request(query)
        before = self.server.exports._view()
        self.assertTrue(before._subset_sorts['quality'])
        self.now += 1
        after = self.server.exports._view()
        # Row 16 expires as row 1 arrives, leaving the same count.
        self.assertEqual(len(before.fresh), len(after.fresh))
        self.assertEqual(after._subset_sorts, {})
        self.request(query)
        self.assertFalse(after._subset_sorts['quality'])

    def test_only_key_validation_survives_expiry_and_never_a_replacement(self):
        query = dict(self.query, sort='quality')
        first = self.request(query)
        cursor = dict(query, cursor=first.json()['next_cursor'])
        self.request(query, tag=first.headers['etag'], status=304)
        self.now += .125
        changed = self.request(query, tag=first.headers['etag'])
        self.assertEqual(changed.json()['total'], 18)
        old = self.server.exports._view()
        self.now += .875
        current = self.server.exports._view()
        self.assertIsNot(old, current)
        self.assertTrue(current._subset_sorts['quality'])
        self.assertEqual(self.request(cursor).json()['total'], 17)
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        scoped = self.request(query, tag=first.headers['etag']).json()
        self.assertEqual([r['proxy'] for r in scoped['items']], [self.rows[160]['proxy']])
        self.assertEqual(self.request(cursor).json()['items'], [])
        keys['mine'] = replace(original, revoked_at=self.now)
        self.request(cursor, status=401)
        keys['mine'] = original
        # Same addresses, changed collection and identity.
        self.rows[160].update(collection_id='mine', endpoint_id='replacement', score=99)
        self.publish(self.rows)
        self.assertEqual(self.server.exports._view()._subset_sorts, {})
        self.request(cursor, status=409)
        replaced = self.request(query, tag=first.headers['etag']).json()
        self.assertEqual(replaced['total'], 18)
        self.assertEqual(replaced['items'][0]['endpoint_id'], 'replacement')


class KeyValidation(unittest.TestCase):
    def test_one_traversal_per_order_and_retry_after_invalid_row_expires(self):
        class Rows(list):
            scans = 0

            def __iter__(self):
                self.scans += 1
                return super().__iter__()

        good = dict(score=None, latency_ms=15, reliability=.5)
        for sort in ('speed', 'quality'):
            for field in api._SORT_FIELDS[sort]:
                for invalid in (float('nan'), float('inf'), '1', 10**400):
                    with self.subTest(sort=sort, field=field, invalid=invalid):
                        bad = dict(good, **{field: invalid})
                        rows = Rows([good, bad])
                        view = api._ExportView(rows, rows, {}, 0, 1)
                        self.assertFalse(view.finite_sort(sort))
                        self.assertFalse(view.finite_sort(sort))
                        self.assertEqual(rows.scans, 1)
                        fresh = api._ExportView(rows, [good], {}, 1, 2)
                        fresh.retain_indexes(view, [bad])
                        self.assertTrue(fresh.finite_sort(sort))
