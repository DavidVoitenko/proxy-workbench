"""Page-scoped provenance reads on local synthetic SQLite databases."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import workbench_support as fixture


class SourceMapPageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(fixture.LEGACY_DDL)
        self.db.execute('ALTER TABLE candidate_meta ADD COLUMN source TEXT')

    def assert_page(self, conn, profile, addresses):
        full = proxytool.source_map(conn, profile)
        wanted = set(addresses)
        expected = {key: sources for key, sources in full.items() if key in wanted}
        self.assertEqual(proxytool.source_map(conn, profile, proxies=iter(addresses)), expected)

    def test_scoped_and_unscoped_pages_preserve_order_and_profile_revisions(self):
        with tempfile.TemporaryDirectory() as folder:
            conn = proxytool.open_db(Path(folder) / 'fixture.sqlite3')
            try:
                first, other, unseen, outside = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
                for source in ('z-first', 'c', 'a', 'b'):
                    fixture.mark_seen(conn, (first, source))
                for proxy in (other, unseen, outside):
                    fixture.mark_seen(conn, (proxy, 'list'))
                fixture.store_result(conn, ('one', first, {}))
                fixture.store_result(conn, ('two', other, {}))
                fixture.store_result(conn, ('one', outside, {}))
                page = [other, first, unseen, first, 'absent']
                self.assertEqual(proxytool.source_map(conn, proxies=page), {
                    first: ('z-first', 'a', 'b', 'c'), other: ('list',), unseen: ('list',)})
                self.assertEqual(proxytool.source_map(conn, 'one', proxies=page), {
                    first: ('z-first', 'a', 'b', 'c')})
                fixture.store_result(conn, ('one', first, {}), access_revision=2)
                for profile in (None, 'one', 'two', 'unknown'):
                    self.assert_page(conn, profile, page)
            finally:
                conn.close()

    def test_empty_iterable_issues_no_sql(self):
        statements = []
        self.db.set_trace_callback(statements.append)
        for profile in (None, 'one'):
            self.assertEqual(proxytool.source_map(self.db, profile, proxies=iter(())), {})
        self.assertEqual(statements, [])

    def test_page_uses_two_index_searches_without_results_join(self):
        addresses = [f'http://192.0.2.1:{port}' for port in range(1000, 5000)]
        self.db.executemany('INSERT INTO candidate_meta(proxy, source) VALUES (?, ?)',
                            ((proxy, 'primary') for proxy in addresses))
        self.db.executemany('INSERT INTO candidate_seen VALUES (?, ?)',
                            ((proxy, 'other') for proxy in addresses))
        statements = []
        self.db.set_trace_callback(statements.append)
        page = addresses[::20]
        actual = proxytool.source_map(self.db, proxies=page)
        self.db.set_trace_callback(None)
        self.assertEqual(actual, dict.fromkeys(page, ('primary', 'other')))
        self.assertEqual(len(statements), 2)
        for sql in statements:
            self.assertNotIn('results', sql.lower())
            plan = [r[3] for r in self.db.execute('EXPLAIN QUERY PLAN ' + sql)]
            self.assertTrue(any('SEARCH' in step and 'proxy=?' in step for step in plan), plan)
            self.assertFalse(any('SCAN ' in step for step in plan), plan)

    def test_legacy_sources_read_independently_and_parameters_are_literal(self):
        address = "x') OR 1 = 1 --"
        profile = "p' OR 1 = 1 --"
        for proxy in (address, 'outside'):
            self.db.execute('INSERT INTO candidate_meta(proxy, source) VALUES (?, ?)', (proxy, 'initial'))
            self.db.execute('INSERT INTO candidate_seen VALUES (?, ?)', (proxy, 'also'))
            self.db.execute('INSERT INTO results VALUES (?, ?, ?)', (profile, proxy, '{}'))
        for missing, remaining in (('candidate_meta', 'also'), ('candidate_seen', 'initial')):
            with self.subTest(missing=missing):
                self.db.execute('SAVEPOINT incomplete')
                self.db.execute('DROP TABLE ' + missing)
                for scope in (None, profile):
                    self.assertEqual(proxytool.source_map(self.db, scope, proxies=[address]),
                                     {address: (remaining,)})
                self.db.execute('ROLLBACK TO incomplete')
                self.db.execute('RELEASE incomplete')
        self.db.execute('DROP TABLE results')
        self.assertEqual(proxytool.source_map(self.db, profile, proxies=[address]), {})
        self.assert_page(self.db, None, [address])

    def test_large_generator_is_batched_and_deduplicated_across_batches(self):
        addresses = [f'http://192.0.2.1:{port}' for port in range(1000, 2150)]
        self.db.executemany('INSERT INTO candidate_meta(proxy, source) VALUES (?, ?)',
                            ((proxy, 'first') for proxy in addresses))
        self.db.executemany('INSERT INTO candidate_seen VALUES (?, ?)',
                            ((proxy, 'second') for proxy in addresses))
        self.db.executemany('INSERT INTO results VALUES (?, ?, ?)',
                            (('one', proxy, '{}') for proxy in addresses[::2]))
        self.db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        page = addresses[:-1] + [addresses[0], addresses[500], addresses[1000]]
        for profile in (None, 'one'):
            self.assert_page(self.db, profile, page)
