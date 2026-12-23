"""Dense country pages must agree with the ordinary per-row reader."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


NOW = 1_800_000_000


class DenseCountryTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.rows = [ws.measurement(f'http://192.0.2.{i}:8080', country='CH' if i % 10 else 'DE')
                     for i in range(1, 101)]
        self.home = ws.build_data(self.rows, case=self)
        self.writer = self.enterContext(closing(sqlite3.connect(self.home / 'proxies.sqlite3')))
        self.assertEqual(self.writer.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.pages = self.server.app._country_pages
        self.enterContext(patch.object(self.pages, 'minimum', 1))
        self.enterContext(patch.object(self.pages, 'capacity', 12))

    def page(self, **filters):
        params = dict(sort='recommended', country='CH', view='fresh', limit=10,
                      regions=1, explain=1, fresh_file=1, detail_tokens=1)
        params.update(filters)
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def compare(self, **filters):
        result = self.page(**filters)
        with self.pages.lock:
            self.assertEqual(result, self.page(**filters))
        self.assertFalse(self.pages.conn.in_transaction)
        return result

    def change(self, number, **fields):
        row = dict(self.rows[number - 1], **fields)
        self.writer.execute('UPDATE results SET payload=? WHERE proxy=?', (json.dumps(row), row['proxy']))
        return row['proxy']

    def test_dense_selection_repeat_and_next_page_keep_the_sparse_directory(self):
        self.assertEqual(self.page(country='')['total'], 100)
        directory = self.pages.directory
        self.assertIsNone(directory.groups['CH'])
        with patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit, \
                patch.object(gui.admission, 'country_verdict', wraps=gui.admission.country_verdict) as country:
            first = self.page()
        self.assertEqual((admit.call_count, country.call_count), (10, 1))
        self.assertEqual(first['total'], 90)
        self.assertEqual(self.compare(), first)
        other = self.compare(offset=10)
        self.assertTrue({r['proxy'] for r in other['rows']}.isdisjoint(r['proxy'] for r in first['rows']))
        self.assertIs(self.pages.directory, directory)
        self.assertEqual(self.compare(country='DE')['total'], 10)

    def test_missing_and_invalid_codes_resolve_each_address_and_keep_unknown_policy(self):
        with self.writer:
            first = self.change(1, country=None)
            second = self.change(2, country=None)
            self.change(3, country='ch')
            self.change(4, country='ch')
            self.change(5, country=' CH ')
            missing = self.change(6, country='??')
            self.change(7, country=['CH'])
        with patch.object(self.server.app, 'geo') as geo:
            geo.return_value.country_of.side_effect = {first: 'CH', second: 'DE'}.get
            known = self.compare(limit=100)
            self.assertEqual(known['total'], 87)
            self.assertTrue(all(r['country'] == 'CH' and r['country_match'] == 'endpoint' for r in known['rows']))
            unknown = self.compare(limit=100, country_unknown='include_unverified')
            self.assertEqual(unknown['total'], 89)
            matches = {r['proxy']: r['country_match'] for r in unknown['rows']}
            self.assertEqual(matches[missing], 'unverified')
            self.assertNotIn(second, matches)
            self.compare(country_unknown='require_measurement')
            self.compare(country_basis='either')

    def test_wal_expiry_and_rejections_are_live_and_count_only_the_first_miss(self):
        before = self.compare()
        with self.writer:
            self.change(1, valid_until=NOW + 1)
            self.change(2, min_target_reliability=0)
            self.change(3, profile_revision=2)
            self.change(4, checked_at=None)
            self.change(5, reputation={'status': 'listed'})
            self.change(6, country='DE', min_target_reliability=0)
            self.change(7, min_target_reliability=0.75)
            self.assertEqual(self.page(), before)
        self.clock.return_value += 1
        after = self.compare(min_success=0.8)
        self.assertEqual(after['filter_stats']['hidden']['country'], 11)
        self.assertEqual(after['filter_stats']['rejected']['min_success'], 1)
        self.assertEqual(after['counts'], dict(all=89, fresh=83, stale=1, failed=1, rejected=3, unknown=1))
        self.assertEqual(after['fresh_file']['rows'], 83)
        self.compare(view='all')
        self.compare(matrix=1)
        self.assertEqual(self.compare(protocol='socks5')['total'], 0)
        self.assertEqual(self.compare(max_latency=100)['total'], 0)
        (self.home / 'denylist.txt').write_text(self.rows[7]['proxy'], encoding='utf-8')
        self.assertEqual(self.compare(min_success=0.8)['total'], 82)

    def test_duplicate_keys_and_invalid_bytes_still_use_the_original_sql_and_decoder(self):
        with self.writer:
            first, second, third = self.rows[50:53]
            payloads = (
                (b'{"min_target_reliability":0,' + json.dumps(first).encode()[1:], first['proxy']),
                (json.dumps(second).encode()[:-1] + br',"co\u0075ntry":"DE"}', second['proxy']),
                (json.dumps(third).encode()[:-1] + b',"note":"\xff"}', third['proxy']),
            )
            self.writer.executemany('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', payloads)
        page = self.compare(limit=100)
        self.assertEqual((page['counts']['fresh'], page['total'], page['skipped_invalid']), (88, 87, 1))
        self.assertEqual(page['filter_stats']['hidden']['country'], 11)
        self.assertTrue({row['proxy'] for row in page['rows']}.isdisjoint(proxy for _, proxy in payloads))
