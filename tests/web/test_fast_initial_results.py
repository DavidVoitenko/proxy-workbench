"""Fresh page admission must agree with a live, row-by-row read."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


NOW = 1_800_000_000


class InitialResultsTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.rows = [ws.measurement(f'http://192.0.2.{i}:8080', latency=50 + i % 7,
                                    country='DE' if i % 10 == 0 else 'CH')
                     for i in range(1, 100)]
        self.home = ws.build_data(self.rows, case=self)
        self.writer = self.enterContext(closing(sqlite3.connect(self.home / 'proxies.sqlite3')))
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.pages = self.server.app._country_pages
        self.enterContext(patch.object(self.pages, 'minimum', 1))

    def page(self, **filters):
        params = dict(view='fresh', sort='recommended', limit=50, regions=1,
                      explain=1, fresh_file=1, detail_tokens=1)
        params.update(filters)
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def compare(self, **filters):
        page = self.page(**filters)
        with self.pages.lock:
            self.assertEqual(page, self.page(**filters))
        self.assertFalse(self.pages.conn.in_transaction)
        return page

    def change(self, index, **fields):
        row = dict(self.rows[index], **fields)
        self.writer.execute('UPDATE results SET payload=? WHERE proxy=?', (json.dumps(row), row['proxy']))

    def test_only_winners_need_explanations_and_country_directory_is_complete(self):
        with patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit:
            first = self.page()
        self.assertEqual(admit.call_count, 50)
        self.assertEqual(first['fresh_file']['rows'], 99)
        self.assertEqual(self.pages.directory.total, 99)
        self.assertEqual(len(self.pages.directory.groups['DE']), 9)
        with self.pages.lock:
            self.assertEqual(first, self.page())
        self.compare(offset=50)
        self.assertEqual(self.compare(country='DE')['total'], 9)

    def test_first_sql_key_controls_eligibility_even_in_a_proven_fresh_block(self):
        with self.writer:
            row = self.rows[0]
            raw = b'{"min_target_reliability":0,' + json.dumps(row).encode()[1:]
            self.writer.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', (raw, row['proxy']))
            self.writer.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?',
                                (b'{"bad":"\xff"}', self.rows[1]['proxy']))
            self.change(2, samples=[dict(target=0, attempt=1, ok=False, error='HASH_MISMATCH', note='x' * 2000)],
                        score=100, reference_state='matched')
        page = self.compare()
        self.assertEqual((page['counts']['fresh'], page['total'], page['skipped_invalid']), (98, 97, 1))
        self.assertEqual(page['fresh_file']['rows'], 97)
        self.assertEqual(page['rows'][0]['reference_state'], 'changed')

    def test_expiry_and_live_policy_and_identity_changes_trigger_full_classification(self):
        self.compare()
        with self.writer:
            self.change(0, valid_until=NOW + 1)
            self.change(1, access_revision=2)
            self.change(2, min_target_reliability=0)
            self.change(3, reputation={'status': 'listed'})
            self.change(4, checked_at=None)
            self.change(5, min_target_reliability=0.75)
            for key in ('one', 'two'):
                ws.support.mark_seen(self.writer, (self.rows[8]['proxy'], key))
        self.clock.return_value += 1
        page = self.compare(min_success=0.8)
        self.assertEqual(page['counts'], dict(all=99, fresh=93, stale=1, rejected=3, failed=1, unknown=1))
        self.assertEqual(page['filter_stats']['rejected']['min_success'], 1)
        self.compare(max_latency=52)
        self.compare(protocol='socks5')
        self.compare(matrix=1)
        (self.home / 'denylist.txt').write_text(self.rows[7]['proxy'], encoding='utf-8')
        self.assertEqual(self.compare(min_success=0.8)['total'], 92)

    def test_winner_explanations_keep_the_scan_clock_and_next_page_reads_new_deadlines(self):
        with self.writer:
            self.change(0, score=100, valid_until=NOW + 1)
        rank = self.server.app._recommended_window

        def advance(*args, **kwargs):
            result = rank(*args, **kwargs)
            self.clock.return_value += 1
            return result

        with self.pages.lock:
            expected = self.page()
        with patch.object(self.server.app, '_recommended_window', side_effect=advance):
            self.assertEqual(self.page(), expected)
        self.assertEqual(expected['rows'][0]['proxy'], self.rows[0]['proxy'])
        self.assertEqual(self.compare()['counts']['stale'], 1)
