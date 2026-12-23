"""Result-card lookup over HTTP, expiry transitions and concurrent cold pages."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest

from proxy_workbench.web.api import server as api, v1 as apiv1
from tests.web.api import test_filtered_page_cost as pages


def snapshot(rows):
    return api._ExportView(rows, rows, {'generation': 'example'}, 0, float('inf'))


class Lookup(unittest.TestCase):
    def test_exact_or_alias_uses_the_earliest_row_even_with_duplicate_schemes(self):
        rows = [dict(proxy='socks4://shared.invalid:443'),
                dict(proxy='socks5://shared.invalid:443', endpoint_id='id.one'),
                dict(proxy='http://shared.invalid:443', endpoint_id='id.one'),
                dict(proxy='https://shared.invalid:443', endpoint_id='shared.invalid:443'),
                dict(proxy='http://else.invalid:82', endpoint_id='http://other.invalid:81'),
                dict(proxy='http://other.invalid:81', endpoint_id='id.two')]
        view = snapshot(rows)
        for key, index in [('id.one', 1), ('shared.invalid:443', 1), ('http://shared.invalid:443', 2),
                           ('http://other.invalid:81', 4), ('other.invalid:81', 5), ('id.two', 5)]:
            self.assertIs(view.find(key), rows[index])
        self.assertIsNone(snapshot(rows[:1]).find('shared.invalid:443'))
        self.assertIsNone(snapshot([]).find('missing'))

    def test_old_and_new_views_use_their_own_row_objects(self):
        rows = tuple(dict(proxy=f'http://item{i}.invalid:8000', endpoint_id=str(i)) for i in range(4000))
        first = snapshot(rows)
        self.assertIs(first.find('0'), rows[0])
        updated = (dict(rows[0], freshness='expired'), *rows[1:])
        second = snapshot(updated)
        second.retain_indexes(first, [rows[0]])
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = [(view, index, pool.submit(view.find, str(index))) for view in (first, second)
                    for index in (3999, 0, 100, 1000, 2999, 0)]
            for view, index, future in jobs:
                self.assertIs(future.result(timeout=3), view.rows[index])
        self.assertIsNone(snapshot(rows[:1]).find('3999'))

    def test_filling_the_name_index_never_locks_page_ordering(self):
        busy, release = threading.Event(), threading.Event()

        class Slow(dict):
            def get(self, field, default=None):
                if field == 'endpoint_id':
                    busy.set()
                    if not release.wait(5):
                        raise TimeoutError
                return super().get(field, default)

        view = snapshot((Slow(proxy='http://item.invalid:80', protocol='http'),))
        with ThreadPoolExecutor(max_workers=2) as pool:
            lookup = pool.submit(view.find, 'item.invalid:80')
            try:
                self.assertTrue(busy.wait(2))
                self.assertEqual(pool.submit(view.by_protocol, None, 'http').result(timeout=2), view.rows)
            finally:
                release.set()
            self.assertIs(lookup.result(timeout=2), view.rows[0])


class Cards(unittest.TestCase):
    setUp = pages.FilteredPageCostTests.setUp
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get

    def test_first_card_does_not_index_the_entire_generation_and_rechecks_collection(self):
        rows = [dict(pages.record(i), endpoint_id=f'item{i}') for i in range(1500)]
        generation = self.publish(rows)
        self.get(limit=1)
        keys = self.server.control_api.keys.principals
        for key in ('mine', 'other'):
            keys[key] = apiv1.Principal(key, permissions=frozenset({'read.results.detail', 'read.results'}),
                                       collections=(key,))

        def card(key, ident):
            return self.client.get('/v1/results/' + ident, headers={'Authorization': 'Bearer ' + key})

        pages.TOUCHED.clear()
        hit = card('mine', 'item3')
        self.assertEqual(hit.status_code, 200, hit.text[:150])
        self.assertEqual(hit.json()['generation'], generation)
        self.assertLessEqual(len(pages.TOUCHED), 128)
        self.assertEqual(card('other', 'item3').status_code, 404)
        self.assertEqual(card('mine', 'item1499').json()['item']['endpoint_id'], 'item1499')
        self.assertEqual(card('mine', 'missing').status_code, 404)
        pages.TOUCHED.clear()
        self.assertEqual(card('mine', 'item3').status_code, 200)
        self.assertLessEqual(len(pages.TOUCHED), 1)
        self.publish(rows[4:])
        self.assertEqual(card('mine', 'item3').status_code, 404)
