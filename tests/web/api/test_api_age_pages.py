"""Loopback HTTP parity and work per page for ``max_age_seconds`` filters."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, team_access
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages, test_team_access as team
from tests.support.offline_guard import offline_network


class AgePages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get
    walk = pages.FilteredPageCostTests.walk
    assert_pages = pages.FilteredPageCostTests.assert_pages

    def _fixture(self):
        rows = [fast.record(i, checked_at=self.now - (i % 60),
                            speed={'mbps': None if i % 23 == 0 else (i % 31) / 2})
                for i in range(960)]
        self.publish(rows)
        return rows

    def test_age_index_reuses_order_across_pages_clocks_and_numeric_bounds(self):
        self._fixture()
        headers = {'Authorization': 'Bearer mine'}
        baseline = self.get(key='mine', protocol='http', sort='speed', limit=7)
        self.assertTrue(baseline['items'])
        view = self.server.exports._view()
        self.assertIsNone(view._checked_at)

        for sort in ('recommended', 'quality', 'speed', 'bandwidth'):
            for country in ('', 'DE', 'NL,DE'):
                base = dict(protocol='http', sort=sort, limit=7)
                if country:
                    base['country'] = country
                # Warm the age column once per (sort, protocol, country) order.
                warm = dict(base, max_age_seconds=35)
                first = self.get(key='mine', **warm)
                self.assertIsNotNone(first['next_cursor'])
                age_cache = view._checked_at
                self.assertIsNotNone(age_cache)

                warm_cases = [
                    warm,
                    dict(warm, cursor=first['next_cursor']),
                    dict(base, max_age_seconds=0),
                    dict(base, max_age_seconds=15),
                    dict(base, max_age_seconds=120),
                ]
                for idx, params in enumerate(warm_cases):
                    with self.subTest(sort=sort, country=country or 'all', warm_case=idx):
                        pages.TOUCHED.clear()
                        response = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(response.status_code, 200)
                        body = response.json()
                        self.assertLessEqual(len(pages.TOUCHED), len(body['items']))
                        self.assertIs(view._checked_at, age_cache)
                        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                            expected = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(response.content, expected.content)
                        self.assertEqual(response.headers['etag'], expected.headers['etag'])

                # Numeric bounds build their column on first use, then reuse both columns across bounds.
                for omit in (False, True):
                    if not omit:
                        lat_query = dict(base, max_age_seconds=35, max_latency_ms=25)
                        self.get(key='mine', **lat_query)
                        for bound in (15, 30):
                            params = dict(base, max_age_seconds=20, max_latency_ms=bound)
                            with self.subTest(sort=sort, country=country or 'all', max_latency_ms=bound):
                                pages.TOUCHED.clear()
                                response = self.client.get('/v1/results', params=params, headers=headers)
                                self.assertEqual(response.status_code, 200)
                                self.assertLessEqual(len(pages.TOUCHED), len(response.json()['items']))
                                self.assertIs(view._checked_at, age_cache)
                                with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                                    expected = self.client.get('/v1/results', params=params, headers=headers)
                                self.assertEqual(response.content, expected.content)
                                self.assertEqual(response.headers['etag'], expected.headers['etag'])
                    mbps_warm = dict(base, max_age_seconds=35, min_mbps=4, exclude_hosting=omit)
                    self.get(key='mine', **mbps_warm)
                    meas_cache = view._measurements
                    self.assertIsNotNone(meas_cache)
                    for params in (dict(base, max_age_seconds=20, min_mbps=4, exclude_hosting=omit),
                                   dict(base, max_age_seconds=35, min_mbps=6, max_latency_ms=25, exclude_hosting=omit)):
                        with self.subTest(sort=sort, country=country or 'all', exclude_hosting=omit, params=params):
                            pages.TOUCHED.clear()
                            response = self.client.get('/v1/results', params=params, headers=headers)
                            self.assertEqual(response.status_code, 200)
                            self.assertLessEqual(len(pages.TOUCHED), len(response.json()['items']))
                            self.assertIs(view._checked_at, age_cache)
                            self.assertIs(view._measurements, meas_cache)
                            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                                expected = self.client.get('/v1/results', params=params, headers=headers)
                            self.assertEqual(response.content, expected.content)
                            self.assertEqual(response.headers['etag'], expected.headers['etag'])

                # exclude_hosting without min_mbps falls back cleanly with full parity.
                fallback_params = dict(base, max_age_seconds=35, exclude_hosting=True)
                response = self.client.get('/v1/results', params=fallback_params, headers=headers)
                self.assertEqual(response.status_code, 200)
                with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                    expected = self.client.get('/v1/results', params=fallback_params, headers=headers)
                self.assertEqual(response.content, expected.content)

        # Advancing the clock within the same freshness window reuses _checked_at and _measurements.
        combo = dict(protocol='http', sort='speed', country='NL,DE', max_age_seconds=25,
                     min_mbps=4, max_latency_ms=25, exclude_hosting=True, limit=7)
        self.get(key='mine', **combo)
        age_cache = view._checked_at
        meas_cache = view._measurements
        self.assertIsNotNone(age_cache)
        self.assertIsNotNone(meas_cache)
        for delta in (0, 5, -5):
            self.now += delta
            pages.TOUCHED.clear()
            actual = self.client.get('/v1/results', params=combo, headers=headers)
            self.assertEqual(actual.status_code, 200)
            self.assertLessEqual(len(pages.TOUCHED), len(actual.json()['items']))
            self.assertIs(view._checked_at, age_cache)
            self.assertIs(view._measurements, meas_cache)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                expected = self.client.get('/v1/results', params=combo, headers=headers)
            self.assertEqual(actual.content, expected.content)

        # Full multi-page cursor walks match the fallback path page for page.
        for walk_query in (dict(protocol='http', sort='speed', country='DE', max_age_seconds=29),
                           dict(protocol='http', sort='speed', country='NL,DE', max_age_seconds=29,
                                min_mbps=3, max_latency_ms=25, exclude_hosting=True)):
            result, touched = self.walk(key='mine', limit=11, **walk_query)
            self.assertGreater(len(result), 2)
            self.assertTrue(all(count <= 11 for count in touched[1:]), touched)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                expected_pages, _ = self.walk(key='mine', limit=11, **walk_query)
            self.assertEqual(result, expected_pages)

    def test_oversized_order_keeps_existing_time_index_and_falls_back(self):
        self._fixture()
        with patch.object(api, '_MAX_CHECKED_AT_ROWS', 70):
            small = self.get(key='mine', country='FR', protocol='socks5', sort='speed', max_age_seconds=30)
            self.assertLessEqual(small['total'], 70)
            view = self.server.exports._view()
            cached = view._checked_at
            self.assertIsNotNone(cached)
            large_query = dict(country='DE,NL', protocol='http', sort='speed', max_age_seconds=30, limit=9)
            actual = self.get(key='mine', **large_query)
            self.assertGreater(actual['total'], 70)
            self.assertIs(view._checked_at, cached)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                expected = self.get(key='mine', **large_query)
            self.assertEqual(actual, expected)

    def test_clock_expiry_republication_and_access_checks(self):
        rows = [fast.record(i, checked_at=self.now - (i % 15)) for i in range(240)]
        rows[0].update(country='DE', checked_at=self.now - 9.5, valid_until=self.now + 3600)
        rows[4].update(country='DE', checked_at=self.now - 9, valid_until=self.now + 3)
        rows[8].update(country='DE', checked_at=self.now + api.READ_POLICY.future_tolerance_seconds + 4,
                       valid_until=self.now + 3600)
        self.publish(rows)
        query = dict(country='DE,NL', protocol='http', sort='speed', max_age_seconds=10, limit=4)
        first = self.get(key='mine', **query)
        cursor = first['next_cursor']
        self.assertIsNotNone(cursor)
        self.assertIsNotNone(self.server.exports._view()._checked_at)

        # Scoped isolation, revocation, cursor binding, and unindexed extra filters.
        self.assertEqual(self.get(key='other', cursor=cursor, **query)['total'], 0)
        keys = self.server.control_api.keys.principals
        keys['mine'] = replace(keys['mine'], revoked_at=self.now)
        denied = self.get(key='mine', cursor=cursor, status=401, **query)
        self.assertEqual(denied['error']['code'], 'E_AUTH_REVOKED')
        mismatch = self.get(key='both', cursor=cursor, status=409, **dict(query, max_age_seconds=11))
        self.assertEqual(mismatch['error']['code'], 'E_CONFLICT_REVISION')
        self.assertEqual(self.get(key='both', profile_id='other', **query)['total'], 0)
        self.assertEqual(self.get(key='both', profile_revision=2, **query)['total'], 0)
        self.assertEqual(self.get(key='both', anonymity='elite', **query)['total'], 0)

        # Sub-second clock advances inside the same freshness window stay exact.
        self.now += 0.5
        half = self.get(key='both', **query)
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            self.assertEqual(half, self.get(key='both', **query))
        self.assertTrue(all(item['age_seconds'] >= 0.5 for item in half['items']))
        self.now += 0.001
        tick = self.get(key='both', **query)
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            self.assertEqual(tick, self.get(key='both', **query))
        self.assertLess(tick['total'], half['total'])

        # Expiry removes rows[4]; advancing past future tolerance admits rows[8]; rollback restores.
        self.now += 2.5
        expired = self.get(key='both', **dict(query, max_age_seconds=20))
        self.assertNotIn(rows[4]['proxy'], [item['proxy'] for item in expired['items']])
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            self.assertEqual(expired, self.get(key='both', **dict(query, max_age_seconds=20)))

        self.now += 1.0
        admitted = self.get(key='both', **dict(query, max_age_seconds=20))
        self.assertEqual(admitted['total'], expired['total'] + 1)
        self.now -= 4.001
        self.assertEqual(self.get(key='both', **query), first)

        # Republication invalidates old cursors and tampered snapshots fail closed.
        generation = self.publish([fast.record(400, collection_id='other', checked_at=self.now - 5)],
                                  collection='other')
        conflict = self.get(key='both', cursor=cursor, status=409, **query)
        self.assertEqual(conflict['error']['code'], 'E_CONFLICT_REVISION')
        self.assertEqual(self.get(key='other', **query)['total'], 1)
        ranked = self.exports / 'generations' / generation / 'ranked.json'
        ranked.chmod(0o600)
        ranked.write_text('[]', encoding='utf-8')
        self.assertEqual(self.get(key='other', **query)['total'], 0)


class GuestAgePages(unittest.TestCase):
    setUp = team.TeamAccessTestCase.setUp

    def test_guest_redaction_and_membership_rechecked_after_owner_warms_age_index(self):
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
            path = ('/v1/results?protocol=http&sort=speed&max_age_seconds=30'
                    '&max_latency_ms=25&min_mbps=4&exclude_hosting=true')
            return team._http_json(server.server_port, 'GET', path, token=token)[:2]

        status, owner = fetch(self.owner_issued.secret)
        self.assertEqual(status, 200)
        self.assertEqual(owner['items'][0]['provider'], 'owner-only')
        self.assertIsNotNone(server.exports._view()._checked_at)
        status, result = fetch(guest)
        self.assertEqual(status, 200)
        self.assertEqual(result['items'][0]['endpoint_id'], self.ep_a)
        self.assertNotIn('provider', result['items'][0])
        with closing(sqlite3.connect(self.db_path, isolation_level=None)) as conn:
            conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                         ('col-pub-a', self.ep_a))
        self.assertEqual(fetch(guest)[0], 403)
