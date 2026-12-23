"""The Fresh SQL gate and the country shortcut have different JSON semantics."""
from contextlib import closing
import json
import math
import sqlite3
import unittest
from unittest.mock import patch

from tests.support import web_support as ws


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
        params = dict(view='fresh', country='DE', explain=1)
        params.update(filters)
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def indexed(self):
        self.start(8)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for index in range(3, 9):
                self.store(conn, index, country='CH')
        cache = self.server.app._country_pages
        self.enterContext(patch.object(cache, 'minimum', 1))
        return cache

    def test_second_page_projects_candidates_and_reloads_after_a_commit(self):
        index = self.indexed()
        first = self.page(sort='recommended', limit=1, detail_tokens=1)
        self.assertEqual(first['total'], 2)
        self.assertEqual(index.saved[-1], 6)
        self.assertFalse(index.conn.in_transaction)
        trace = []
        index.conn.set_trace_callback(trace.append)
        second = self.page(sort='recommended', limit=1, offset=1, detail_tokens=1, matrix=1)
        self.assertTrue(any('json_each(' in statement for statement in trace))
        self.assertEqual(first['filter_stats'], second['filter_stats'])
        self.assertNotEqual(first['rows'][0]['proxy'], second['rows'][0]['proxy'])
        self.assertTrue(second['rows'][0]['detail_token'])
        self.assertFalse(index.conn.in_transaction)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.store(conn, 4)
        self.assertEqual(self.page(sort='recommended')['total'], 3)
        self.assertEqual(index.saved[-1], 5)

    def test_empty_country_page_does_not_hide_a_wal_commit_or_other_scope(self):
        index = self.indexed()
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
            query = dict(sort='recommended', country='FR')
            self.assertEqual(self.page(**query)['total'], 0)
            self.assertEqual(index.saved[-1], 8)
            self.assertEqual(self.page(**query)['filter_stats']['hidden']['country'], 8)
            conn.execute('BEGIN')
            self.store(conn, 8, country='FR')
            self.assertEqual(self.page(**query)['total'], 0)
            conn.commit()
            self.assertEqual(self.page(**query)['total'], 1)
            self.assertEqual(self.page(sort='recommended', country='CH')['total'], 5)
        index.close()
        self.assertIsNone(index.conn)
        self.assertIsNone(index.saved)

    def test_ambiguous_measurements_and_bad_bytes_follow_the_full_decoder_again(self):
        index = self.indexed()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.store(conn, 3, suffix=br',"co\u0075ntry":"DE"', country='CH')
            self.store(conn, 4, suffix=b',"note":"\xff"', country='CH')
        left = self.page(sort='recommended')
        self.assertEqual((left['total'], left['skipped_invalid']), (3, 1))
        self.assertEqual(index.saved[-1], 4)
        right = self.page(sort='recommended')
        for field in ('counts', 'filter_stats', 'total', 'skipped_invalid'):
            self.assertEqual(left[field], right[field])

    def test_broad_filter_or_concurrent_reader_does_not_publish_a_partial_index(self):
        index = self.indexed()
        with patch.object(index, 'capacity', 1):
            self.assertEqual(self.page(sort='recommended')['total'], 2)
        self.assertIsNone(index.saved)
        with index.lock:
            self.assertEqual(self.page(sort='recommended')['total'], 2)
        self.assertIsNone(index.saved)
        self.assertEqual(self.page(sort='recommended')['total'], 2)
        self.assertEqual(index.saved[-1], 6)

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

    def test_long_payloads_with_different_country_spelling_keep_counts_and_detail(self):
        cache = self.indexed()
        suffix = b',"padding":"' + b'x' * 1800 + b'"'
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.store(conn, 1, country='de', suffix=suffix)
            self.store(conn, 3, country='ch', suffix=suffix + ',"note":"é"'.encode())
            self.store(conn, 4, country='ch', suffix=suffix + b',"note":"\xff"')
            self.store(conn, 5, country='CH', suffix=suffix + br',"co\u0075ntry":"DE"')
        for _ in range(2):
            page = self.page(sort='recommended', detail_tokens=1)
            self.assertEqual((page['total'], page['skipped_invalid']), (3, 1))
            self.assertEqual(page['filter_stats']['hidden']['country'], 4)
            self.assertTrue(all(row['detail_token'] for row in page['rows']))
        self.assertEqual(cache.saved[-1], 4)

    def test_cold_fresh_gate_reads_only_candidates_and_preserves_duplicate_keys(self):
        index = self.indexed()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.store(conn, 1, '"min_target_reliability":0,')
            second = self.store(conn, 2, '"min_target_reliability":"1text",')
            third = self.store(conn, 3, country='CH', suffix=b',"country":"DE"')
            self.store(conn, 4, country='CH', suffix=b',"proxy":"different"')
            self.store(conn, 5, country='CH', suffix=b',"broken":')
        self.enterContext(patch.object(ws.gui.time, 'time', return_value=ws.gui.time.time()))
        options = dict(sort='recommended', detail_tokens=1, matrix=1)
        with index.lock:
            expected = self.page(**options)
        self.page(sort='recommended', country='FR')
        trace = []
        index.conn.set_trace_callback(trace.append)
        page = self.page(**options)
        self.assertEqual({row['proxy'] for row in page['rows']}, {second, third})
        self.assertEqual((page['counts']['all'], page['skipped_invalid']), (3, 2))
        for key in ('filter_stats', 'counts', 'rows', 'matrix'):
            self.assertEqual(page[key], expected[key])
        self.assertEqual(index.saved[-1], 3)
        gates = [sql for sql in trace if '$.min_target_reliability' in sql]
        self.assertEqual(len(gates), 1)
        self.assertIn('json_each(', gates[0])
        self.assertIn(index.saved[2], gates[0])

    def test_overflow_keeps_exact_counts_for_misses_before_and_after_the_cutoff(self):
        index = self.indexed()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.store(conn, 1, country='CH')
            self.store(conn, 5, country=' DE ')
            self.store(conn, 6, country='CH', suffix=b',"note":"\xff"')
            self.store(conn, 7, country='DE')
        self.enterContext(patch.object(ws.gui.time, 'time', return_value=ws.gui.time.time()))
        options = dict(sort='recommended', detail_tokens=1, matrix=1)
        with index.lock:
            expected = self.page(**options)
        with patch.object(index, 'capacity', 1):
            page = self.page(**options)
        self.assertIsNone(index.saved)
        self.assertEqual((page['total'], page['skipped_invalid']), (3, 1))
        self.assertEqual(page['filter_stats']['hidden']['country'], 4)
        for key in ('filter_stats', 'counts', 'rows', 'matrix'):
            self.assertEqual(page[key], expected[key])
        self.assertFalse(index.conn.in_transaction)

    def test_failed_candidate_read_keeps_the_previous_index_and_releases_the_reader(self):
        index = self.indexed()
        self.page(sort='recommended', country='FR')
        previous = index.saved
        app = self.server.app
        with patch.object(app, 'matches_filters', side_effect=ValueError('interrupted')):
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                app.results(dict(country=['DE'], sort=['recommended'], view=['fresh']))
        self.assertIs(index.saved, previous)
        self.assertFalse(index.conn.in_transaction)
        self.assertFalse(index.lock.locked())
        self.assertEqual(self.page(sort='recommended')['total'], 2)
