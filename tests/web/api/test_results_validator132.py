"""Authenticated conditional results over the actual loopback API."""
from dataclasses import replace
import hashlib
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from tests.web.api import test_fast_result_api as fast


class LiveResultValidators(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish

    def request(self, tag=None, **changes):
        args = dict(include_age=False, sort='speed', limit=2)
        args.update(changes)
        headers = {'Authorization': 'Bearer mine'}
        if tag is not None:
            headers['If-None-Match'] = tag
        response = self.client.get('/v1/results', params=args, headers=headers)
        if response.status_code == 200:
            self.assertEqual(response.headers['etag'], '"' + hashlib.sha256(response.content).hexdigest()[:32] + '"')
        if response.status_code == 304:
            self.assertEqual(response.headers['etag'], tag)
            self.assertFalse(response.content)
        return response

    def test_clock_movement_changes_default_but_unchanged_opt_out_skips_page_encoding(self):
        self.publish([fast.record(i) for i in range(10)])
        initial = self.request()
        tag = initial.headers['etag']
        item = initial.json()['items'][0]
        self.assertNotIn('age_seconds', item)
        self.assertIn('checked_at', item)
        first = self.request(include_age=True)
        self.now += .125
        with patch.object(apiv1, '_redact', side_effect=AssertionError('unexpected full rendering')):
            self.assertEqual(self.request(tag).status_code, 304)
        newer = self.request(first.headers['etag'], include_age=True)
        self.assertEqual(newer.status_code, 200)
        self.assertGreater(newer.json()['items'][0]['age_seconds'], first.json()['items'][0]['age_seconds'])
        wrong = self.request(cursor=initial.json()['next_cursor'], include_age=True)
        self.assertEqual(wrong.status_code, 409)

    def test_moving_cutoff_total_alone_and_expiry_revalidate(self):
        self.publish([fast.record(i, latency_ms=i, checked_at=self.now - i - 1) for i in range(6)])
        first = self.request(max_age_seconds=6)
        self.assertEqual(first.json()['total'], 6)
        self.now += .1
        second = self.request(first.headers['etag'], max_age_seconds=6)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()['total'], 5)
        self.assertEqual(first.json()['items'], second.json()['items'])
        self.now += 4000
        self.assertEqual(self.request(second.headers['etag'], max_age_seconds=6).json()['total'], 0)

    def test_visibility_rollback_and_auth_still_apply_to_repeated_reads(self):
        self.publish([fast.record(i, collection_id='other' if i % 2 else 'mine') for i in range(30)])
        control = self.server.control_api
        keys = control.keys.principals
        current = keys['mine']
        first = self.request()
        tag = first.headers['etag']
        self.assertEqual(self.request(tag).status_code, 304)
        keys['mine'] = replace(current, kind='subscription', collections=('other',))
        second = self.request(tag)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(all(r['collection_id'] == 'other' for r in second.json()['items']))
        keys['mine'] = replace(current, revoked_at=self.now)
        self.assertEqual(self.request(tag).status_code, 401)
        keys['mine'] = current
        self.now -= 1
        with patch.object(apiv1, '_redact', wraps=apiv1._redact) as render:
            self.request(tag)
            self.assertTrue(render.called)
        self.assertEqual(self.request(tag, include_age='maybe').status_code, 400)
        for size in range(1, 38):
            self.assertEqual(self.request(limit=size).status_code, 200)
        self.assertEqual(len(control._page_tags), 32)

    def test_same_query_with_different_cursor_and_snapshot_cannot_return_old_page(self):
        self.publish([fast.record(i) for i in range(8)])
        first = self.request()
        tag = first.headers['etag']
        cursor = first.json()['next_cursor']
        page = self.request(tag, cursor=cursor)
        self.assertEqual(page.status_code, 200)
        self.assertNotEqual(first.json()['items'], page.json()['items'])
        self.assertEqual(self.request(page.headers['etag'], cursor=cursor).status_code, 304)
        self.publish([fast.record(99)])
        self.assertEqual(self.request(page.headers['etag'], cursor=cursor).status_code, 409)
        self.assertEqual(self.request(tag).json()['total'], 1)
