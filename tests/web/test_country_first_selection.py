"""One ordinary result page should prime small country selections without storing verdicts."""
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


class FirstSelection(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gui.time, 'time', return_value=1_800_000_000))
        countries = ('DE', 'FR', 'de', None, 'FR', 'ES') + ('CH',) * 90
        self.rows = [ws.measurement(f'http://192.0.2.{i+1}:8080', country=country)
                     for i, country in enumerate(countries)]
        self.home = ws.build_data(self.rows, case=self)
        self.writer = self.enterContext(closing(sqlite3.connect(self.home / 'proxies.sqlite3')))
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.pages = self.server.app._country_pages
        self.enterContext(patch.object(self.pages, 'minimum', 1))
        self.enterContext(patch.object(self.pages, 'capacity', 8))

    def page(self, **filters):
        params = dict(sort='recommended', limit=10, explain=1, detail_tokens=1)
        params.update(filters)
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def compare(self, country, *, indexed=True, **filters):
        statements = []
        if self.pages.conn is not None:
            self.pages.conn.set_trace_callback(statements.append)
        result = self.page(country=country, **filters)
        if self.pages.conn is not None:
            self.pages.conn.set_trace_callback(None)
            self.assertFalse(self.pages.conn.in_transaction)
        with patch.object(self.server.app, '_country_pages', None):
            self.assertEqual(result, self.page(country=country, **filters))
        if indexed:
            queries = [s for s in statements if ' FROM results ' in s and 'payload' in s]
            self.assertTrue(queries)
            # The separate detail-token read is another rowid point lookup.
            self.assertTrue(any('json_each(' in s for s in queries))
            self.assertTrue(all('rowid IN (' in s for s in queries), 'unexpected rescan of the entire profile')
        return result

    def test_first_selection_and_switch_to_another_sparse_country(self):
        self.assertEqual(self.page()['total'], 96)
        self.assertEqual(self.compare('DE')['total'], 2)
        self.assertEqual(self.compare('FR', matrix=1)['total'], 2)
        self.assertEqual(self.compare('DE,FR')['total'], 4)
        self.assertEqual(self.compare('CH', indexed=False)['total'], 90)
        self.assertEqual(self.compare('ES')['total'], 1)

    def test_unknown_and_malformed_rows_remain_in_the_live_query(self):
        with self.writer:
            self.writer.execute("UPDATE results SET payload=? WHERE proxy=?",
                                (b'{"bad":"\xff"}', self.rows[7]['proxy']))
            row = self.rows[8]
            raw = json.dumps(row)[:-1] + r',"co\u0075ntry":"DE"}'
            self.writer.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, row['proxy']))
        self.page()
        result = self.compare('DE', country_unknown='include_unverified')
        self.assertEqual(result['skipped_invalid'], 1)
        self.assertEqual(result['total'], 4)

    def test_commit_and_replacement_of_the_visible_snapshot_invalidate_candidates(self):
        self.page()
        self.assertEqual(self.compare('DE')['total'], 2)
        with self.writer:
            self.writer.execute("UPDATE results SET payload=json_set(payload,'$.country','FR') WHERE proxy=?",
                                (self.rows[0]['proxy'],))
        self.assertEqual(self.compare('FR', indexed=False)['total'], 3)
        self.page()
        self.assertEqual(self.compare('DE')['total'], 1)
        # Replacing the publication without writing to SQLite must also invalidate the directory.
        ws.publish_generation(self.home, self.rows[3:], ws.profile_id(), name='.generation-webtest2')
        self.assertEqual(self.compare('DE', indexed=False)['total'], 0)
