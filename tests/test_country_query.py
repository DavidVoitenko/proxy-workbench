"""The Fresh SQL gate and the country shortcut have different JSON semantics."""
from contextlib import closing
import json
import math
import sqlite3
import unittest

from tests import web_support as ws


class CountryQueryTests(unittest.TestCase):
    def start(self, count):
        self.rows = [ws.measurement(f'http://192.0.2.{i}:8080', country='DE') for i in range(1, count+1)]
        self.home = ws.build_data(self.rows, case=self)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.path = self.home / 'proxies.sqlite3'

    def store(self, conn, index, prefix='', suffix=b'', country='DE'):
        row = dict(self.rows[index-1], country=country)
        proxy = row['proxy']
        payload = b'{' + prefix.encode() + json.dumps(row).encode()[1:-1] + suffix + b'}'
        conn.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', (payload, proxy))
        return proxy

    def page(self, **filters):
        response = self.server.client.get('/api/results', params=dict(
            view='fresh', country='DE', explain=1, **filters))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_sql_first_reliability_is_preserved_including_at_zero_and_tolerance(self):
        # Admission sees the last (healthy) value. The original SQLite gate
        # sees the first value, including SQLite's text-to-number conversions.
        values = (0, -1, 1, None, False, True, 1e-14, .75, .75 - 1e-12,
                  '0.75', '1text', '0', 'NaN', [], {})
        self.start(len(values))
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for index, value in enumerate(values, 1):
                self.store(conn, index, '"min_target_reliability":' + json.dumps(value) + ',')
        with closing(sqlite3.connect(self.path)) as conn:
            for threshold in (0, 1e-12, math.nextafter(1e-12, 1), .75, 1):
                expected = {proxy for proxy, in conn.execute(
                    "SELECT proxy FROM results WHERE json_extract(payload,'$.min_target_reliability')>0 "
                    "AND json_extract(payload,'$.min_target_reliability')+1e-12>=?", (threshold,))}
                for sort in ('recommended', 'quality'):
                    with self.subTest(threshold=threshold, sort=sort):
                        page = self.page(sort=sort, min_success=threshold)
                        self.assertEqual({row['proxy'] for row in page['rows']}, expected)
                        self.assertEqual(page['counts']['all'], len(values))

    def test_country_misses_validate_escaped_keys_and_invalid_utf8_before_counting(self):
        self.start(4)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            match = self.store(conn, 1, suffix=br',"co\u0075ntry":"DE"', country='CH')
            self.store(conn, 2, suffix=br',"pro\u0078y":"other"', country='CH')
            self.store(conn, 3, suffix=b',"note":"\xff"', country='CH')
            self.store(conn, 4, suffix=br',"note":"line\nbreak"', country='CH')
        for sort in ('recommended', 'quality'):
            with self.subTest(sort=sort):
                page = self.page(sort=sort)
                self.assertEqual([row['proxy'] for row in page['rows']], [match])
                self.assertEqual(page['skipped_invalid'], 2)
                self.assertEqual(page['filter_stats']['in_scope'], 2)
                self.assertEqual(page['filter_stats']['hidden']['country'], 1)
