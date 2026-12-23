"""Large redacted pages use one identity decision and retain request-specific ETags."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class RedactionCost(unittest.TestCase):
    def test_policy_checked_once_for_nested_page_without_mutating_source(self):
        class Subscription:
            reads = 0

            @property
            def redacted(self):
                self.reads += 1
                return True

        principal = Subscription()
        private = {field: 'hidden' for field in apiv1.REDACTED_FIELDS}
        nested = [False, 1.5, None, [{'name': 'safe', **private}]]
        page = {'items': [dict(id=i, details=nested, **private) for i in range(1000)]}
        result = apiv1._redact(page, principal)
        self.assertEqual(principal.reads, 1)
        self.assertEqual(result['items'], [
            {'id': i, 'details': [False, 1.5, None, [{'name': 'safe'}]]} for i in range(1000)])
        self.assertEqual(page['items'][-1]['details'][-1][0]['secret'], 'hidden')


class RedactedResultPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish

    def test_conditional_page_rechecks_scope_role_and_publication(self):
        def public(row, now=None, **kwargs):
            result = pages.PUBLIC_ROW(row, now, **kwargs)
            result['provider'] = {'label': 'visible', 'details': [{'password': 'synthetic-only'}]}
            return result

        self.enterContext(patch.object(api, 'public_row', public))
        self.publish([fast.record(i, collection_id='other' if i % 2 else 'mine') for i in range(160)])
        keys = self.server.control_api.keys.principals
        owner = keys['mine']

        def fetch(tag=None, **params):
            headers = {'Authorization': 'Bearer mine'}
            if tag:
                headers['If-None-Match'] = tag
            return self.client.get('/v1/results', params=dict(limit=12, sort='speed', max_age_seconds=30,
                                                              **params), headers=headers)

        keys['mine'] = replace(owner, kind='subscription')
        first = fetch()
        self.assertEqual(first.status_code, 200)
        self.assertNotIn(b'synthetic-only', first.content)
        self.assertIn(b'visible', first.content)
        tag = first.headers['etag']
        self.assertEqual(fetch(tag).status_code, 304)
        cursor = first.json()['next_cursor']
        self.assertTrue(cursor)
        keys['mine'] = replace(owner, kind='legacy', collections=('other',))
        following = fetch(tag, cursor=cursor)
        self.assertEqual(following.status_code, 200)
        self.assertNotIn(b'synthetic-only', following.content)
        self.assertEqual({row['collection_id'] for row in following.json()['items']}, {'other'})
        keys['mine'] = owner
        full = fetch(tag)
        self.assertEqual(full.status_code, 200)
        self.assertIn(b'synthetic-only', full.content)
        self.assertNotEqual(full.headers['etag'], tag)

        keys['mine'] = replace(owner, kind='subscription')
        self.publish([fast.record(400)])
        self.assertEqual(fetch(tag, cursor=cursor).status_code, 409)
        updated = fetch(tag)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['total'], 1)
        self.assertNotIn(b'synthetic-only', updated.content)
