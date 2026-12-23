"""Fresh result pages may skip a scope filter only when all actual rows agree."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages
from tests.support import web_support as ws


class ResultScope(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def compare(self, key, query, *, warm=False):
        headers = {'Authorization': 'Bearer ' + key}
        pages.TOUCHED.clear()
        actual = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.status_code, 200, actual.text[:250])
        body = actual.json()
        if warm:
            # One representative row plus the requested page.
            self.assertLessEqual(len(pages.TOUCHED), len(body['items']) + 1)
        with patch.object(api._ExportView, 'uniform_scope_match', return_value=None):
            reference = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.content, reference.content)
        self.assertEqual(actual.headers['etag'], reference.headers['etag'])
        return body

    def test_scoped_pages_new_filters_and_mixed_republication(self):
        rows = [fast.record(i, anonymity={'level': 'anonymous'}) for i in range(160)]
        self.publish(rows)
        query = dict(sort='quality', limit=4, protocol='http', country='NL,DE',
                     collection_id='mine', profile_id=ws.profile_id(), profile_revision=1,
                     anonymity='transparent')
        first = self.compare('mine', query)
        self.assertTrue(first['next_cursor'])
        self.compare('mine', dict(query, cursor=first['next_cursor']), warm=True)
        for changes in (dict(profile_id='other'), dict(profile_revision=2), dict(anonymity='elite')):
            self.assertEqual(self.compare('mine', dict(query, **changes), warm=True)['total'], 0)
        self.assertEqual(self.compare('reader', dict(query, collection_id='other'), warm=True)['total'], 0)
        self.assertEqual(self.get(key='other', profile_id=ws.profile_id())['total'], 0)

        # The publication metadata still names one profile and collection.
        rows[0].update(collection_id='other', anonymity={'level': 'elite'})
        rows[4].update(profile_id='different', profile_revision=2)
        self.publish(rows)
        self.assertEqual(self.compare('both', dict(anonymity='elite'))['total'], 1)
        self.assertEqual(self.compare('mine', dict(anonymity='elite'))['total'], 0)
        self.assertEqual(self.compare('both', dict(profile_revision=2))['total'], 1)
        self.assertEqual(self.compare('both', query)['total'], first['total'] - 2)
