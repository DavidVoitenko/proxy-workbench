"""Exact result scope over a mixed publication, through the real loopback API."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class MixedScopePages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.query = dict(collection_id='mine', profile_id='active', profile_revision=1,
                          protocol='http', limit=5)
        rows = [fast.record(i, collection_id='mine' if i % 3 else 'other',
                            profile_id='active' if i % 5 else 'archive',
                            profile_revision=1 if i % 7 else 2) for i in range(600)]
        rows[4]['valid_until'] = self.now + 1
        self.publish(rows)

    def test_hot_scope_and_cursor_touch_only_the_page_and_its_representative(self):
        for order in ('quality', 'speed'):
            query = dict(self.query, sort=order)
            all_rows = self.get(key='reader', limit=1000, sort=order, protocol='http')['items']
            expected = [r for r in all_rows if r['collection_id'] == 'mine'
                        and r['profile_id'] == 'active' and r['profile_revision'] == 1]
            first = self.get(key='mine', **query)
            # A key covering the full publication also checks uniformity
            # once on its first request, before using the mixed partition.
            self.assertEqual(self.get(key='both', **query), first)
            for key, cursor, start in (('mine', None, 0), ('both', first['next_cursor'], 5)):
                pages.TOUCHED.clear()
                response = self.get(key=key, **query, **({'cursor': cursor} if cursor else {}))
                self.assertEqual(response['items'], expected[start:start+5])
                self.assertEqual(response['total'], len(expected))
                self.assertLessEqual(len(pages.TOUCHED), len(response['items']) + 1)
        for field, value in (('profile_id', 'archive'), ('profile_revision', 2), ('protocol', 'https')):
            result = self.get(key='mine', **dict(self.query, **{field: value}))
            self.assertTrue(result['items'])
            self.assertTrue(all(item[field] == value for item in result['items']))

    def test_renewed_permissions_publication_and_clock_override_warm_order(self):
        keys = self.server.control_api.keys.principals
        owner = keys['mine']
        headers = {'Authorization': 'Bearer mine'}
        first = self.client.get('/v1/results', params=self.query, headers=headers)
        self.assertEqual(first.status_code, 200)
        cached = dict(headers, **{'If-None-Match': first.headers['etag']})
        self.assertEqual(self.client.get('/v1/results', params=self.query, headers=cached).status_code, 304)
        keys['mine'] = replace(owner, revoked_at=self.now)
        self.assertEqual(self.client.get('/v1/results', params=self.query, headers=cached).status_code, 401)
        keys['mine'] = replace(owner, collections=('other',))
        denied = self.client.get('/v1/results', params=self.query, headers=cached)
        self.assertNotEqual(denied.status_code, 304)
        self.assertNotIn('item0004.invalid', denied.text)
        if denied.status_code == 200:
            self.assertEqual(denied.json()['total'], 0)
        else:
            self.assertIn(denied.status_code, (403, 404))
        keys['mine'] = owner
        self.assertEqual(self.get(key='mine', max_age_seconds=0, **self.query)['total'], 0)
        self.now += 1
        changed = self.client.get('/v1/results', params=self.query, headers=cached)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()['total'], first.json()['total'] - 1)
        self.now -= 1
        self.assertEqual(self.get(key='mine', **self.query), first.json())
        self.publish([fast.record(4000, profile_id='active')])
        self.assertEqual(self.get(key='mine', **self.query)['total'], 1)
        self.get(key='mine', status=409, cursor=first.json()['next_cursor'], **self.query)

    def test_oversized_and_empty_partitions_are_not_retained(self):
        with patch.object(api, '_MAX_SCOPE_ROWS', 2):
            first = self.get(key='mine', **self.query)
            self.assertGreater(first['total'], 2)
            self.assertIsNone(self.server.exports._view()._scope_order)
        self.assertEqual(self.get(key='mine', **dict(self.query, profile_id='absent'))['total'], 0)
        self.assertIsNone(self.server.exports._view()._scope_order)
