"""Repeated loopback reads of the same publication, with a controllable clock."""
from contextlib import closing
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.checks.reputation import Denylist
from tests.support import web_support as ws
from tests.web.api.test_apiv1_service import FakeKeys


NOW = 1_800_000_000
A, B, C, D = ('http://192.0.2.1:8080', 'socks5://192.0.2.2:1080',
              'http://192.0.2.3:8080', 'https://192.0.2.4:443')
ORDER = [A, B, C, D]


class HotReadTests(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        rows = [dict(ws.measurement(proxy, now=NOW, age=10, valid_for=10 + ttl,
                                    latency=latency, country=country), score=score)
                for proxy, ttl, latency, country, score in (
                    (D, 40, 300, 'DE', 60), (B, 20, 150, 'NL', 80),
                    (A, 10, 900, 'DE', 95), (C, 20, 100, 'DE', 75))]
        self.home = ws.build_data(rows, now=NOW, publish=False, case=self)
        self.exports = self.home / 'exports'
        self.publish()
        readers = FakeKeys([apiv1.Principal('reader', permissions=frozenset({'read.results'})),
                            apiv1.Principal('restricted', permissions=frozenset({'read.results'}),
                                            collections=('different-collection',))])
        with patch.object(api, 'LegacyKeyStore', return_value=readers):
            self.server = api.make_api_server(self.home, host='127.0.0.1', port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{self.server.server_port}',
                                                    trust_env=False, timeout=5))

    def publish(self, denied=()):
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn:
            proxytool.export(conn, ws.profile_id(), self.exports, collection_id='public-base',
                             denylist=Denylist(proxies=denied))
        return proxytool.current_generation_name(self.exports)

    def get(self, path, *, key='reader', **params):
        headers = {'Authorization': 'Bearer ' + key} if path.startswith('/v1/') else {}
        response = self.client.get(path, params=params, headers=headers)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response

    def legacy(self, expected, **params):
        body = self.get('/proxies', **params).json()
        self.assertEqual(body['count'], len(expected))
        self.assertEqual([r['proxy'] for r in body['proxies']], expected)
        return body

    def v1(self, expected, **params):
        body = self.get('/v1/results', **params).json()
        self.assertEqual([r['proxy'] for r in body['items']], expected)
        return body

    def test_interleaved_filters_order_limit_and_permissions_are_request_local(self):
        original = self.legacy(ORDER)
        for _ in range(2):
            self.legacy([C], country='de', max_latency=400, limit=1, format='json')
            self.assertEqual(self.get('/proxies', protocol='http', format='txt').text, f'{A}\n{C}\n')
            self.legacy([], country='NL', protocol='http')
            shuffled = self.get('/random', limit=len(ORDER)).json()
            self.assertCountEqual([r['proxy'] for r in shuffled['proxies']], ORDER)
            self.v1([C, B], sort='speed', limit=2)
            self.v1([], key='restricted')
            self.v1(ORDER)
            self.assertEqual(self.legacy(ORDER), original)
            self.assertEqual(self.get('/status').json()['available'], 4)

    def test_each_deadline_updates_both_readers_without_a_new_publication(self):
        generation = self.legacy(ORDER)['generation']
        self.v1(ORDER, max_age_seconds=15)
        self.now = NOW + 6
        self.v1([], max_age_seconds=15)
        self.v1(ORDER)
        for elapsed, expected in ((9.99, ORDER), (10, [B, C, D]), (20, [D]), (40, []), (5, ORDER)):
            with self.subTest(seconds=elapsed):
                self.now = NOW + elapsed
                body = self.legacy(expected)
                self.assertEqual(body['generation'], generation)
                self.assertEqual(body['stale'], not expected)
                self.assertEqual(self.get('/status').json()['available'], len(expected))
                self.v1(expected)
                all_rows = self.v1(ORDER, include_stale=1)['items']
                self.assertEqual([(r['freshness'], r['time_state']) for r in all_rows],
                                 [('fresh', None) if proxy in expected else ('expired', 'E_TIME_TTL_EXPIRED')
                                  for proxy in ORDER])
                self.legacy(expected)

    def test_same_size_republication_and_failed_verification_never_reuse_old_rows(self):
        self.legacy(ORDER)
        for denied in (A, C):
            current = self.publish([denied])
            expected = [p for p in ORDER if p != denied]
            self.assertEqual(self.legacy(expected)['generation'], current)
            self.assertEqual(self.v1(expected)['generation'], current)
        path = proxytool.export_file(self.exports, 'ranked.json')
        path.chmod(0o600)
        path.write_text('[]', encoding='utf-8')
        for _ in range(2):
            self.legacy([])
            self.v1([])
            self.assertEqual(self.get('/status').json()['reader_state'], 'broken')
        self.publish()
        self.v1(ORDER)
        self.legacy(ORDER)

    def test_caller_mutations_cannot_change_cached_rows_or_nested_status(self):
        expected = self.legacy(ORDER)
        status = self.get('/status').json()
        rows, metadata = self.server.exports.load()
        rows[0]['source_keys'].append('PRIVATE-changed')
        rows[0]['proxy'] = 'http://changed.invalid:9000'
        rows.reverse()
        metadata['scope']['countries'].append('FR')
        metadata['generation'] = 'PRIVATE-generation'
        self.assertEqual(self.legacy(ORDER), expected)
        self.assertEqual(self.get('/status').json(), status)
        self.v1(ORDER)

    def test_hot_lookup_does_not_repeat_clock_classification_or_sort_on_stable_data(self):
        self.legacy(ORDER)
        with patch.object(api, 'time_state_of', wraps=api.time_state_of) as timing, \
                patch.object(api, 'sort_rows', wraps=api.sort_rows) as ordering:
            for _ in range(3):
                self.get('/status')
                self.legacy([A], limit=1)
                self.v1([C, B], sort='speed', limit=2)
                self.legacy([C], limit=1, country='de', max_latency=400)
            self.assertEqual(timing.call_count, 0)
            self.assertEqual(ordering.call_count, 1)
            self.now += 10
            self.v1([C, B], sort='speed', limit=2)
            self.v1([C, B, D], sort='speed')
            self.assertEqual(timing.call_count, 1)
            self.assertEqual(ordering.call_count, 1)

    def test_age_is_computed_at_read_time_even_without_a_freshness_change(self):
        first = self.legacy(ORDER)
        reader = self.server.exports
        generation = reader.revision
        self.now += 4.5
        batch = self.v1(ORDER, max_age_seconds=15)
        self.assertEqual([r['age_seconds'] for r in batch['items']], [14.5] * 4)
        self.assertEqual(self.legacy([A], limit=1)['proxies'][0]['age_seconds'], 14.5)
        self.assertEqual(reader.load()[0][0]['age_seconds'], 14.5)
        self.assertEqual(self.server.workbench_service._find_row(A)['age_seconds'], 14.5)
        self.assertEqual(reader.revision, generation)
        self.assertEqual(first['proxies'][0]['age_seconds'], 10)
        self.now += 0.5
        self.v1(ORDER, max_age_seconds=15)
        self.now += 0.001
        self.v1([], max_age_seconds=15)
        self.assertEqual(reader.revision, generation)
        self.now = NOW + 10
        mixed = self.v1(ORDER, include_stale=1)
        self.assertEqual(mixed['items'][0]['age_seconds'], 20)
        self.assertEqual(mixed['items'][0]['time_state'], 'E_TIME_TTL_EXPIRED')
        self.assertEqual(self.server.workbench_service._find_row(A)['freshness'], 'expired')

    def test_generation_switch_does_not_reuse_the_name_or_country_indexes(self):
        service = self.server.workbench_service
        first = service._find_row(A)
        self.assertEqual(first['proxy'], A)
        self.legacy([A, C, D], country='DE')
        self.publish([A])
        self.assertIsNone(service._find_row(A))
        self.legacy([C, D], country='DE')
        self.v1([C, D], country='DE')
        self.assertEqual(first['proxy'], A)

    def test_legacy_time_boundaries_and_clock_rollback_refresh_both_views(self):
        import json
        root = self.home / 'legacy'
        root.mkdir()
        checked = NOW + api.READ_POLICY.future_tolerance_seconds + 20
        records = [ws.measurement(A, now=NOW, age=10, valid_for=20),
                   ws.measurement(B, now=NOW, checked_at=checked, valid_for=600),
                   ws.measurement(C, now=NOW, age=60)]
        records[2].pop('valid_until')
        (root / 'ranked.json').write_text(json.dumps(records), encoding='utf-8')
        reader = api.Exports(root)
        for seconds, expected in [(0, [A, C]), (10, [C]), (20, [B, C]), (0, [A, C])]:
            self.now = NOW + seconds
            rows, status = reader.load()
            self.assertEqual([row['proxy'] for row in rows], expected)
            self.assertEqual(status['reader_state'], 'legacy')
            self.assertTrue(rows[-1]['ttl_backfilled'])
        self.now = NOW - 60 + api.core.LEGACY_TTL_SECONDS
        rows, _ = reader.load()
        self.assertNotIn(C, [row['proxy'] for row in rows])
