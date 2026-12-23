"""Small published selections use the same visible history as the list, over loopback."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import stability as api_stability, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.results import result_stability
from tests.web.api import test_stable245 as stable


PICKS = ('top', 'random')


class StablePicks(unittest.TestCase):
    setUp = stable.StableResults.setUp
    add = stable.StableResults.add
    observe = stable.StableResults.observe
    publish = stable.StableResults.publish

    def pick(self, route, *, key='full', status=200, tag=None, **options):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        response = self.client.get('/v1/results/' + route, headers=headers,
                                   params=dict({'stable_only': True, 'sort': 'speed'}, **options))
        self.assertEqual(response.status_code, status, response.text[:300])
        if status == 304:
            self.assertFalse(response.content)
            self.assertEqual(response.headers['etag'], tag)
        return response

    def test_filter_before_ranking_and_sampling_with_one_history_read(self):
        self.add(1, '++++', stable=True)
        self.add(2, '-++++')
        slow = self.add(6, age=9)
        fast = self.add(3)
        self.rows.append(dict(fast, profile_revision=2))
        self.rows.append(dict(fast, access_id='private'))
        self.rows.append(dict(fast, network_id='other'))
        self.publish()
        expected = [fast['proxy'], slow['proxy']]
        with patch.object(result_stability, 'stable_addresses', wraps=result_stability.stable_addresses) as read:
            top = self.pick('top', count=1).json()
            self.assertEqual([r['proxy'] for r in top['items']], expected[:1])
            self.assertEqual(top['total'], 1)
            self.assertIsNone(top['next_seq'])
            self.assertEqual([r['proxy'] for r in self.pick('top').json()['items']], expected)
            self.assertEqual(len(self.pick('random').json()['items']), 1)
            for route in PICKS:
                items = self.pick(route, count=5).json()['items']
                self.assertCountEqual([r['proxy'] for r in items], expected)
                self.assertTrue(all('samples' not in r for r in items))
                limited = self.pick(route, count=5, max_age_seconds=3).json()
                self.assertEqual([r['proxy'] for r in limited['items']], expected[:1])
                self.assertEqual(self.pick(route, collection_id='other').json()['items'], [])
            listed = stable.StableResults.request(self).json()
            self.assertEqual(listed['stream_id'], top['stream_id'])
            self.assertEqual(read.call_count, 1)

    def test_scoped_evidence_and_permission_recheck_before_304(self):
        scope = jobs.Scope(stable.COLLECTION, stable.PROFILE, 1, filters={'pool_id': 'only'})
        job = jobs.JobStore(self.conn).submit('check', scope)
        self.add(1)
        visible = self.add(2, job=job.id)
        self.publish()
        self.keys['other'] = replace(self.keys['scoped'], key_id='other', collections=('other',))
        scoped = self.keys['scoped']
        select = api_stability.select

        def restrict(*args):
            result = select(*args)
            self.keys['scoped'] = replace(scoped, pools=('different',))
            return result

        for route in PICKS:
            self.keys['scoped'] = scoped
            self.assertEqual(len(self.pick(route, count=5).json()['items']), 2)
            self.assertEqual(self.pick(route, key='other').json()['items'], [])
            response = self.pick(route, key='scoped', count=5)
            self.assertEqual([r['proxy'] for r in response.json()['items']], [visible['proxy']])
            tag = response.headers['etag']
            self.pick(route, key='scoped', count=5, tag=tag, status=304)
            with patch.object(api_stability, 'select', side_effect=restrict):
                self.pick(route, key='scoped', count=5, tag=tag, status=403)
            self.assertEqual(self.pick(route, key='scoped', count=5, tag=tag).json()['items'], [])
            self.keys[route] = apiv1.Principal(route, permissions=stable.GRANTS, rate_limit=(1, 60))
            first = self.pick(route, key=route)
            self.pick(route, key=route, tag=first.headers['etag'], status=429)

    def test_history_change_and_window_expiry_without_republishing(self):
        self.add(1, oldest=self.now - stable.WEEK + 5)
        second = self.add(2)
        generation = self.publish()
        tags = {route: self.pick(route, count=1).headers['etag'] for route in PICKS}
        with self.conn:
            self.conn.execute('DELETE FROM observations WHERE endpoint_id=?', (db.endpoint_id(second['proxy']),))
        for route in PICKS:
            response = self.pick(route, count=1, tag=tags[route])
            self.assertNotEqual(tags[route], response.headers['etag'])
            self.assertEqual(response.json()['items'][0]['proxy'], self.rows[0]['proxy'])
            self.assertEqual(response.json()['generation'], generation)
            tags[route] = response.headers['etag']
            self.pick(route, count=1, tag=tags[route], status=304)
        self.now += 5
        for route in PICKS:
            self.assertEqual(self.pick(route, count=1, tag=tags[route]).json()['items'], [])
            self.assertEqual(len(self.pick(route, count=2, stable_only=False).json()['items']), 2)

    def test_query_bounds_and_plain_reader_skip_history(self):
        self.add(1)
        self.add(2)
        self.publish()
        control = self.server.control_api
        with patch.object(self.service, 'connection', side_effect=AssertionError('unexpected history read')):
            for route, maximum in (('top', apiv1.MAX_PAGE_LIMIT), ('random', 100)):
                self.pick(route, key='reader', status=403)
                for options in (dict(stable_only=''), dict(stable_only='maybe'),
                                dict(stable_only=['true', 'false']), dict(count=[1, 2]),
                                dict(count=0), dict(count=maximum + 1), dict(limit=2), dict(cursor='bad')):
                    self.pick(route, status=400, **options)
                response = self.pick(route, key='reader', stable_only=False, count=maximum)
                self.assertEqual(len(response.json()['items']), 2)
                with patch.object(control, 'config', replace(control.config, max_limit=1)):
                    self.pick(route, count=2, status=400)
                    self.assertEqual(len(self.pick(route, key='reader', stable_only=False).json()['items']), 1)
            self.pick('selection', status=400)

    def test_openapi(self):
        paths = apiv1.openapi_document()['paths']
        packaged = json.loads(apiv1.openapi_path().read_text())['paths']
        for route in PICKS:
            path = '/v1/results/' + route
            self.assertEqual(packaged[path], paths[path])
            operation = paths[path]['get']
            fields = operation['parameters'][0]['schema']['properties']
            self.assertEqual(fields['stable_only']['type'], 'boolean')
            self.assertIn('stable_only requires read.results.detail', operation['description'])
