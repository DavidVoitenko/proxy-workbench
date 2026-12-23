"""Freshness transitions inside one publication, exercised over loopback."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.web.api.test_apiv1_service import FakeKeys


NOW = 1_800_000_000


def record(index, start, stop, latency, country='DE'):
    return ws.measurement(f'http://item{index:03}.invalid:8080', checked_at=NOW + start,
                          valid_for=stop - start, latency=latency, country=country)


class ExpiryWindowTests(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = home / 'exports'
        permissions = frozenset({'read.results'})
        keys = FakeKeys([apiv1.Principal('reader', permissions=permissions),
                         apiv1.Principal('mine', permissions=permissions, collections=('mine',))])
        with patch.object(api, 'LegacyKeyStore', return_value=keys):
            self.server = api.make_api_server(home, host='127.0.0.1', port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{self.server.server_port}',
                                                    trust_env=False, timeout=10))

    def publish(self, rows, collection='mine'):
        scope = exportsvc.ExportScope(identity=core.Scope(collection, ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(self.exports, [dict(r, collection_id=collection) for r in rows],
                                            scope=scope, now=self.now)
        return exportsvc.publish(artifact, self.exports, confirm=True).generation

    def get(self, path='/v1/results', *, key='reader', **params):
        response = self.client.get(path, params=params, headers={'Authorization': 'Bearer ' + key})
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def test_future_and_expiry_at_same_instant_jump_and_rollback_preserve_order_and_filters(self):
        rows = [record(0, -4, 8, 15), record(1, 8, 19, 5), record(2, -1, 14, 1, 'NL'),
                record(3, -2, 30, 30), record(4, 11, 12, 10)]
        self.publish(rows)
        for seconds in (0, 7.99, 8, 8.01, 19, 30, 11, 12, 7, 8):
            with self.subTest(seconds=seconds):
                self.now = NOW + seconds
                fresh = [r for r in rows if r['checked_at'] <= self.now < r['valid_until']]
                legacy = self.get('/proxies')
                self.assertEqual(legacy['count'], len(fresh))
                self.assertEqual([r['proxy'] for r in legacy['proxies']], [r['proxy'] for r in fresh])
                german = [r for r in fresh if r['country'] == 'DE']
                self.assertEqual([r['proxy'] for r in self.get('/proxies', country='DE')['proxies']],
                                 [r['proxy'] for r in german])
                selected = self.get(key='mine', country='DE', sort='speed', max_age_seconds=10)['items']
                self.assertEqual([r['proxy'] for r in selected],
                                 [r['proxy'] for r in sorted(german, key=lambda r: r['latency_ms'])
                                  if self.now - r['checked_at'] <= 10])
                complete = self.get(include_unknown=1, include_stale=1)['items']
                self.assertEqual([r['proxy'] for r in complete], [r['proxy'] for r in rows])
                for saved, item in zip(rows, complete):
                    if saved['checked_at'] > self.now:
                        expected = ('unknown', 'E_TIME_FUTURE')
                    elif saved['valid_until'] <= self.now:
                        expected = ('expired', 'E_TIME_TTL_EXPIRED')
                    else:
                        expected = ('fresh', None)
                    self.assertEqual((item['freshness'], item['time_state']), expected)

    def test_one_expiry_does_not_reclassify_hundreds_of_unaffected_rows(self):
        rows = [record(i, -1, 2 if i == 127 else 500 + i, 400 - i) for i in range(400)]
        rows[127]['latency_ms'] = 0  # An interior row in publication order, first by speed.
        self.publish(rows)
        self.assertEqual(self.get('/status')['available'], 400)
        self.assertEqual(self.get(sort='speed', limit=3)['items'][0]['proxy'], rows[127]['proxy'])
        with patch.object(api, 'time_state_of', wraps=api.time_state_of) as timing:
            self.now += 2
            current = self.get('/proxies')
            fastest = self.get(sort='speed', limit=3)['items']
            self.assertLess(timing.call_count, 20)
        self.assertEqual([r['proxy'] for r in current['proxies']], [r['proxy'] for r in rows[:127] + rows[128:]])
        self.assertEqual([r['proxy'] for r in fastest], [r['proxy'] for r in rows[-3:][::-1]])

    def test_in_flight_reader_keeps_its_window_across_expiry_and_publication_change(self):
        rows = [record(1, -1, 5, 1), record(2, 5, 30, 2), record(3, -1, 50, 3)]
        first = self.publish(rows)
        query = dict(key='mine', country='DE', sort='speed')
        expected = self.get(**query)
        self.assertEqual(expected['generation'], first)
        acquired, resume = threading.Event(), threading.Event()
        view = self.server.exports._view

        def pause_first_reader():
            current = view()
            if not acquired.is_set():
                acquired.set()
                if not resume.wait(10):
                    raise AssertionError('reader was never released')
            return current

        with patch.object(self.server.exports, '_view', pause_first_reader), ThreadPoolExecutor(max_workers=1) as pool:
            prior = pool.submit(self.get, **query)
            try:
                self.assertTrue(acquired.wait(5))
                self.now += 5
                self.assertEqual([r['proxy'] for r in self.get(**query)['items']], [r['proxy'] for r in rows[1:]])
                replacement = record(4, 0, 12, 4)
                latest = self.publish([replacement], collection='other')
                self.assertEqual(self.get(**query)['items'], [])
                current = self.get()
                self.assertEqual(current['generation'], latest)
                self.assertEqual([r['proxy'] for r in current['items']], [replacement['proxy']])
                self.now += 7
                self.assertEqual(self.get('/proxies')['count'], 0)
            finally:
                resume.set()
            self.assertEqual(prior.result(timeout=5), expected)

    def test_large_expiry_burst_and_fresh_window_agree_with_cold_readers(self):
        rows = [record(i, -1, 2 if i % 4 else 20 + i, 150 - i, 'DE' if i % 2 else 'NL')
                for i in range(120)]
        rows.append(record(120, 10, 30, 2))
        self.publish(rows)
        reader = self.server.exports
        before = None
        for elapsed in (0, 1, 2, 10, 30, 500, 0, 10):
            with self.subTest(seconds=elapsed):
                self.now = NOW + elapsed
                view = reader._view()
                cold = api.Exports(self.exports)._view()
                self.assertEqual(view.status, cold.status)
                self.assertEqual(view.status['available'], len(view.fresh))
                self.assertEqual(reader.visible[1],
                                 tuple(r['proxy'] for r in cold.fresh))
                self.assertEqual(view.until, cold.until)
                self.assertEqual([(r['proxy'], r['freshness'], r['time_state']) for r in view.rows],
                                 [(r['proxy'], r['freshness'], r['time_state']) for r in cold.rows])
                for sort in api._SORT_KEYS:
                    self.assertEqual([r['proxy'] for r in view.ordered(sort)],
                                     [r['proxy'] for r in cold.ordered(sort)])
                for country in ('DE', 'NL'):
                    self.assertEqual([r['proxy'] for r in view.by_country(view.fresh, [country])],
                                     [r['proxy'] for r in cold.by_country(cold.fresh, [country])])
                if before is None:
                    before = view
        self.assertEqual(len(before.fresh), 120)
        self.assertEqual(before.status['available'], 120)
        self.assertTrue(all(r['freshness'] == 'fresh' for r in before.fresh))
