"""Loopback results pages with both numeric bounds and hosting excluded."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, team_access
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages, test_team_access as team
from tests.support.offline_guard import offline_network


QUERY = dict(protocol='http', sort='speed', min_mbps=4, max_latency_ms=25, exclude_hosting=True)


class CombinedPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get

    def test_numeric_columns_reuse_the_order_across_bounds_but_not_filtered_answers(self):
        rows = [fast.record(i, speed={'mbps': None if i % 19 == 0 else i % 13}) for i in range(960)]
        self.publish(rows)
        headers = {'Authorization': 'Bearer mine'}
        for sort, country in (('speed', ''), ('speed', 'DE'), ('speed', 'NL,DE'),
                              ('quality', 'NL,FR'), ('bandwidth', 'DE,NL')):
            query = dict(QUERY, limit=7, sort=sort)
            if country:
                query['country'] = country
            with self.subTest(**query):
                first = self.get(key='mine', **query)
                self.assertIsNotNone(first['next_cursor'])
                view = self.server.exports._view()
                cached = view._measurements
                self.assertIsNotNone(cached)
                for params in (dict(query, cursor=first['next_cursor']),
                               dict(query, min_mbps=8.5, max_latency_ms=31),
                               dict(query, min_mbps=12, max_latency_ms=0)):
                    pages.TOUCHED.clear()
                    actual = self.client.get('/v1/results', params=params, headers=headers)
                    self.assertEqual(actual.status_code, 200)
                    self.assertLessEqual(len(pages.TOUCHED), len(actual.json()['items']))
                    self.assertIs(view._measurements, cached)
                    with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                        expected = self.client.get('/v1/results', params=params, headers=headers)
                    self.assertEqual(actual.content, expected.content)
                    self.assertEqual(actual.headers['etag'], expected.headers['etag'])
        self.assertFalse(view._latencies)

    def test_oversized_order_keeps_the_existing_index_and_falls_back(self):
        self.publish([fast.record(i) for i in range(400)])
        with patch.object(api, '_MAX_MEASUREMENT_ROWS', 30):
            self.get(country='NL', **QUERY)
            view = self.server.exports._view()
            cached = view._measurements
            self.assertEqual([len(column) for column in cached[1]], [25, 25])
            result = self.get(country='DE,NL', **QUERY)
            self.assertIs(view._measurements, cached)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                self.assertEqual(self.get(country='DE,NL', **QUERY), result)

    def test_new_grants_clock_expiry_and_publication_are_checked_on_every_page(self):
        rows = [fast.record(i) for i in range(320)]
        rows[4].update(valid_until=self.now + 3)
        rows[8].update(checked_at=self.now + api.READ_POLICY.future_tolerance_seconds + 4)
        self.publish(rows)
        query = dict(QUERY, country='DE,NL', limit=3)
        first = self.get(key='mine', **query)
        cursor = first['next_cursor']
        self.assertIsNotNone(cursor)
        self.assertEqual(self.get(key='other', cursor=cursor, **query)['total'], 0)
        keys = self.server.control_api.keys.principals
        keys['mine'] = replace(keys['mine'], revoked_at=self.now)
        self.get(key='mine', cursor=cursor, status=401, **query)
        self.assertEqual(self.get(profile_revision=2, **query)['total'], 0)
        self.assertEqual(self.get(max_age_seconds=10, **query)['total'], first['total'])
        self.now += .5
        self.assertEqual(self.get(max_age_seconds=10, **query)['total'], 0)
        self.assertTrue(all(r['age_seconds'] == 10.5 for r in self.get(**query)['items']))
        self.now += 2.5
        self.assertEqual(self.get(**query)['total'], first['total'] - 1)
        self.assertEqual(self.get(include_stale=True, **query)['total'], first['total'])
        self.now += 1
        self.assertEqual(self.get(**query)['total'], first['total'])
        self.now -= 4
        self.assertEqual(self.get(**query), first)
        generation = self.publish([fast.record(336, collection_id='other')], collection='other')
        self.get(cursor=cursor, status=409, **query)
        self.assertEqual(self.get(key='both', **query)['total'], 1)
        self.assertEqual(self.get(key='other', **query)['total'], 1)
        ranked = self.exports / 'generations' / generation / 'ranked.json'
        ranked.chmod(0o600)
        ranked.write_text('[]', encoding='utf-8')
        self.assertEqual(self.get(key='other', **query)['total'], 0)


class GuestPages(unittest.TestCase):
    setUp = team.TeamAccessTestCase.setUp

    def test_guest_output_and_membership_are_rechecked_after_owner_warms_the_index(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        scope = core.Scope('col-pub-a', 'prof-1', 1)
        row = fast.record(4, proxy='http://192.0.2.10:8080', endpoint_id=self.ep_a,
                          profile_id='prof-1', collection_id='col-pub-a', checked_at=self.now - 10,
                          valid_until=self.now + 3600, provider='owner-only')
        directory = self.data / 'exports'
        snapshot = exportsvc.write_snapshot(directory, [row], scope=exportsvc.ExportScope(identity=scope),
                                             now=self.now)
        exportsvc.publish(snapshot, directory, confirm=True)
        args = dict(guest='One', collections=['col-pub-a'])
        confirm = team_access.preview(self.data, **args)['confirm']
        target = self.secrets_dir / 'one.json'
        team_access.issue(self.data, **args, confirm=confirm, secret_out=target)
        guest = json.loads(target.read_text(encoding='utf-8'))['secret']
        server = api.make_api_server(self.data, host='127.0.0.1', port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def fetch(token):
            path = '/v1/results?protocol=http&sort=speed&max_latency_ms=25&min_mbps=4&exclude_hosting=true'
            return team._http_json(server.server_port, 'GET', path, token=token)[:2]

        status, owner = fetch(self.owner_issued.secret)
        self.assertEqual(status, 200)
        self.assertEqual(owner['items'][0]['provider'], 'owner-only')
        self.assertIsNotNone(server.exports._view()._measurements)
        status, result = fetch(guest)
        self.assertEqual(status, 200)
        self.assertEqual(result['items'][0]['endpoint_id'], self.ep_a)
        self.assertNotIn('provider', result['items'][0])
        with closing(sqlite3.connect(self.db_path, isolation_level=None)) as conn:
            conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                         ('col-pub-a', self.ep_a))
        self.assertEqual(fetch(guest)[0], 403)
