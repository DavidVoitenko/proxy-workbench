"""The cold country scan may reuse a miss only for the same measurement."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from tests.support import web_support as ws


class CountryAcceptanceTests(unittest.TestCase):
    def test_repeated_misses_leave_changed_bytes_and_live_admission_to_the_reader(self):
        now = 1_800_000_000
        self.enterContext(patch.object(ws.gui.time, 'time', return_value=now))
        rows = [ws.measurement(f'http://192.0.2.{i}:8080', country='FR') for i in range(1, 21)]
        rows[10].update(country='DE')
        rows[11].update(country='DE')
        rows[12].update(country='DE', valid_until=now - 1)
        home = ws.build_data(rows, case=self)
        writer = self.enterContext(closing(sqlite3.connect(home / 'proxies.sqlite3')))
        with writer:
            # Keep the canonical prefix. A changed identity, invalid UTF-8 or
            # second country key must still go through the ordinary decoder.
            for row, suffix in zip(rows[13:16], (b',"proxy":"different"}', b',"note":"\xff"}',
                                                 br',"co\u0075ntry":"DE"}')):
                raw = json.dumps(row).encode()[:-1] + suffix
                writer.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', (raw, row['proxy']))
            writer.execute("UPDATE results SET payload=json_set(payload,'$.profile_revision',2) WHERE proxy=?",
                           (rows[11]['proxy'],))
        server = self.enterContext(closing(ws.ServerFixture(home)))
        index = server.app._country_pages
        self.enterContext(patch.object(index, 'minimum', 1))

        def page():
            response = server.client.get('/api/results', params=dict(
                country='DE', sort='recommended', view='fresh', explain=1, detail_tokens=1, regions=1))
            self.assertEqual(response.status_code, 200)
            return response.json()

        with index.lock:
            expected = page()
        statements = []
        begin = index.begin

        def traced_begin(path):
            reader = begin(path)
            reader.set_trace_callback(statements.append)
            return reader

        with patch.object(index, 'begin', traced_begin):
            cold = page()
            self.assertEqual(cold, expected)
            self.assertEqual(page(), expected)
        repeated = [sql for sql in statements if 'json_quote(proxy)' in sql]
        self.assertEqual(len(repeated), 1)
        self.assertNotIn('"samples"', repeated[0])
        self.assertEqual(cold['skipped_invalid'], 2)
        self.assertEqual(cold['filter_stats']['hidden']['country'], 14)
        self.assertEqual(cold['counts'], dict(all=4, fresh=2, rejected=1, stale=1, failed=0, unknown=0))
        self.assertEqual({row['proxy'] for row in cold['rows']}, {rows[10]['proxy'], rows[15]['proxy']})

        with writer:
            writer.execute("UPDATE results SET payload=json_set(payload,'$.country','DE') WHERE proxy=?",
                           (rows[6]['proxy'],))
        changed = page()
        with index.lock:
            self.assertEqual(changed, page())
        self.assertEqual(changed['total'], 3)
        self.assertEqual(changed['filter_stats']['hidden']['country'], 13)

    def test_sparse_candidates_recheck_failed_jobs_and_only_explain_page_winners(self):
        now = 1_800_000_000
        self.enterContext(patch.object(ws.gui.time, 'time', return_value=now))
        rows = [ws.measurement(f'http://192.0.2.{i}:8080', country='FR' if i % 4 else 'de', latency=i)
                for i in range(1, 161)]
        home = ws.build_data(rows, case=self)
        server = self.enterContext(closing(ws.ServerFixture(home)))
        index = server.app._country_pages
        self.enterContext(patch.object(index, 'minimum', 1))

        def page():
            response = server.client.get('/api/results', params=dict(
                country='DE', sort='recommended', view='fresh', explain=1, limit=7, detail_tokens=1))
            self.assertEqual(response.status_code, 200)
            return response.json()

        admission = ws.gui.admission
        with patch.object(admission, 'admit', wraps=admission.admit) as admit, \
                patch.object(admission, 'country_verdict', wraps=admission.country_verdict) as country:
            before = page()
        self.assertEqual((admit.call_count, country.call_count), (7, 1))
        self.assertEqual(before['total'], 40)
        with index.lock:
            self.assertEqual(before, page())

        with closing(sqlite3.connect(home / 'proxies.sqlite3')) as writer, writer:
            writer.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) WHERE proxy=?",
                           (rows[3]['proxy'],))
        after = page()
        with index.lock:
            self.assertEqual(after, page())
        self.assertEqual((after['total'], after['counts']['failed']), (39, 1))
