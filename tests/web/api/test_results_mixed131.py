"""Access checks precede profile reads on mixed, unbounded result pages."""
from collections import Counter
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class MixedProfileReads(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_scoped_cursor_skips_denied_profiles_and_reads_collection_once(self):
        reads = Counter()

        class Tracked(dict):
            def get(self, field, default=None):
                reads[self['collection_id'], field] += 1
                return super().get(field, default)

        def public(row, now=None, **kwargs):
            return Tracked(pages.PUBLIC_ROW(row, now, **kwargs))

        rows = [fast.record(i, collection_id='mine' if i % 2 else 'other',
                            profile_id='primary' if i % 3 else 'second',
                            profile_revision=1 if i % 5 else 2,
                            anonymity={'level': 'anonymous' if i % 7 else 'transparent'})
                for i in range(120)]
        self.publish(rows)
        query = dict(sort='quality', limit=5, profile_id='primary', profile_revision=1,
                     anonymity='anonymous')
        with patch.object(api, 'public_row', public):
            all_rows = self.get(key='both', sort='quality', limit=200)['items']
        matching = [r for r in all_rows if r['profile_id'] == 'primary' and r['profile_revision'] == 1
                    and r['anonymity'] == 'anonymous']
        own = [r for r in matching if r['collection_id'] == 'mine']
        first = self.get(key='both', **query)
        self.assertEqual(first['items'], matching[:5])
        self.assertEqual(first['total'], len(matching))
        self.assertTrue(first['next_cursor'])

        keys = self.server.control_api.keys.principals
        original = keys['both']
        keys['both'] = replace(original, collections=('mine',))
        for extra, start in ((dict(cursor=first['next_cursor']), 5), (dict(collection_id='mine'), 0)):
            reads.clear()
            result = self.get(key='both', **query, **extra)
            self.assertEqual(result['items'], own[start:start + 5])
            self.assertEqual(result['total'], len(own))
            self.assertEqual(reads['mine', 'collection_id'], 60)
            self.assertEqual(reads['mine', 'profile_id'], 60)
            self.assertEqual(reads['other', 'profile_id'], 0)
        keys['both'] = original
        self.assertEqual(self.get(key='both', **query), first)
