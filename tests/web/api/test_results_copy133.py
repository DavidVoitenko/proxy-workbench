"""HTTP revalidation skips copies only for verified conditional page hits."""
from dataclasses import replace
import gc
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.web.api import server as api, v1 as apiv1
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class ResultCopyTests(unittest.TestCase):
    publish = fast.FastResultApi.publish

    def setUp(self):
        fast.FastResultApi.setUp(self)

        def public(*args, **kwargs):
            row = pages.counted_public_row(*args, **kwargs)
            row['source_keys'] = ['visible']
            row['provider'] = {'nested': [{'password': 'synthetic-only', 'label': 'visible'}]}
            return row

        self.enterContext(patch.object(api, 'public_row', public))
        self.publish([fast.record(i, collection_id='other' if i % 3 == 0 else 'mine') for i in range(90)])
        self.control = self.server.control_api
        self.query = dict(sort='speed', include_age=False, limit=7)

    def request(self, tag=None, **extra):
        headers = {'Authorization': 'Bearer mine'}
        if tag:
            headers['If-None-Match'] = tag
        return self.client.get('/v1/results', params=dict(self.query, **extra), headers=headers)

    def test_only_hits_skip_copying_and_misses_preserve_exact_payload(self):
        keys = self.control.keys.principals
        keys['mine'] = replace(keys['mine'], kind='subscription')
        first = self.request()
        self.assertEqual(first.status_code, 200)
        self.assertNotIn(b'synthetic-only', first.content)
        tag = first.headers['etag']
        cursor = first.json()['next_cursor']
        self.assertTrue(cursor)
        with patch.object(api, '_copy_result', wraps=api._copy_result) as copy_row:
            hit = self.request(tag)
            self.assertEqual((hit.status_code, hit.content, hit.headers['etag']), (304, b'', tag))
            copy_row.assert_not_called()
            miss = self.request('"unrelated"')
            self.assertEqual(miss.status_code, 200)
            self.assertEqual((miss.content, miss.headers['etag']), (first.content, tag))
            self.assertEqual(copy_row.call_count, self.query['limit'])
            second = self.request(tag, cursor=cursor)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(copy_row.call_count, self.query['limit'] * 2)
            copy_row.reset_mock()
            self.assertEqual(self.request(second.headers['etag'], cursor=cursor).status_code, 304)
            keys['mine'] = replace(keys['mine'], revoked_at=self.now)
            self.assertEqual(self.request(tag).status_code, 401)
            copy_row.assert_not_called()

    def test_direct_invoke_detaches_nested_data_and_validators_release_old_rows(self):
        service = self.control.service
        principal = self.control.keys.principals['mine']
        call = apiv1.Call('results.list', principal, path='/v1/results', query=self.query)
        first = self.request()
        tag = first.headers['etag']
        view = weakref.ref(service.exports._view())
        original = weakref.ref(view().fresh[0])
        detached = service.invoke('results.list', call)
        item = detached['items'][0]
        self.assertNotIn('age_seconds', item)
        item['provider']['nested'][0]['label'] = 'edited'
        item['source_keys'].clear()
        detached['items'].pop()
        again = service.invoke('results.list', call)
        self.assertEqual(again['items'], first.json()['items'])
        self.assertEqual(self.request(tag).status_code, 304)
        self.publish([fast.record(400)])
        updated = self.request(tag)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['total'], 1)
        self.assertIn(tag, self.control._page_tags.values())
        gc.collect()
        self.assertIsNone(view())
        self.assertIsNone(original())

    def test_match_uses_this_requests_origin_and_deprecation_headers(self):
        origin = 'https://reader.invalid'
        self.control.config = replace(self.control.config, allowed_origins=(origin,), cors_origins=(origin,))
        tag = self.request().headers['etag']
        with patch.object(api, '_copy_result', side_effect=AssertionError('unexpected copy')):
            hit = self.client.get('/v1/results', params=dict(self.query, token='mine'),
                                  headers={'Origin': origin, 'If-None-Match': tag})
            self.assertEqual((hit.status_code, hit.content, hit.headers['etag']), (304, b'', tag))
            self.assertEqual(hit.headers['access-control-allow-origin'], origin)
            self.assertEqual(hit.headers['deprecation'], 'true')
            plain = self.request(tag)
            self.assertEqual(plain.status_code, 304)
            self.assertNotIn('deprecation', plain.headers)
            self.assertNotIn('access-control-allow-origin', plain.headers)
            denied = self.client.get('/v1/results', params=self.query, headers={
                'Authorization': 'Bearer mine', 'Origin': 'https://denied.invalid', 'If-None-Match': tag})
            self.assertEqual(denied.status_code, 403)
