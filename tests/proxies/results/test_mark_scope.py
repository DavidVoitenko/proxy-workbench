"""Mark previews over temporary, synthetic Results snapshots."""
from contextlib import closing, ExitStack
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.results import mark_scope
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support.workbench_support import store_result


class MarkScopeTests(unittest.TestCase):
    def setUp(self):
        now = 1_800_000_000
        self.enterContext(patch.object(gui.time, 'time', return_value=now))
        self.rows = []
        for i in range(75):
            row = ws.measurement(f'http://item{i:03}.invalid:8080', now=now, latency=i % 7,
                                 country='DE' if i % 4 else 'FR', error='TIMEOUT' if i % 13 == 0 else None)
            row.update(score=80 - i % 5, speed={'mbps':i % 3}, jitter_ms=i % 4)
            self.rows.append(row)
        self.home = ws.build_data(self.rows, now=now)
        self.addCleanup(shutil.rmtree, self.home)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        self.path = self.home / 'proxies.sqlite3'

    def request(self, scope, **query):
        digest = self.app.result_plan(self.app.query_of(query))['digest']
        return dict(scope=scope, scope_digest=digest, query=query)

    def test_exact_page_for_every_sort_default_window_and_empty_matches(self):
        for sort in gui.RESULT_ORDERS:
            for window in ({}, dict(offset=14, limit=8), dict(offset=500, limit=1)):
                with self.subTest(sort=sort, window=window):
                    body = self.request('page', view='all', sort=sort, **window)
                    result = self.app.results(self.app.query_of(body['query']))
                    self.assertEqual(mark_scope.resolve(self.app, body), [r['proxy'] for r in result['rows']])
        for scope in ('page', 'all_matching'):
            self.assertEqual(mark_scope.resolve(self.app, self.request(scope, q='missing')), [])

    def test_filtered_scope_across_pages_keeps_repeated_rows(self):
        marks = {r['proxy']:dict(favorite=i % 5 != 0, tags=['Local'], note='PRIVATE-note')
                 for i, r in enumerate(self.rows)}
        self.app.annotations.write(dict(entries=marks))
        with closing(proxytool.open_db(self.path)) as conn, conn:
            group = db.create_collection(conn, 'Group')
            for row in self.rows[:60]:
                db.add_member(conn, group, db.endpoint_id(row['proxy']))
            db.add_scope_exclusion(conn, self.rows[2]['proxy'])
            duplicate = self.rows[1]
            store_result(conn, (ws.profile_id(), duplicate['proxy'], duplicate), access_revision=2)
        body = self.request('all_matching', offset=5, limit=3, view='all', sort='recommended',
                            mark='favorite', tag='local', note_q='private-', q=':8080', collection=group,
                            quick='speed', protocol='http', country='DE', max_latency=8, min_success='0.5')
        expected = [r['proxy'] for r in self.app.results(self.app.query_of(
            dict(body['query'], offset=0, limit=gui.PAGE_SIZE_MAX)))['rows']]
        self.assertGreater(len(expected), 8)
        self.assertEqual(expected.count(duplicate['proxy']), 2)
        self.assertNotIn(self.rows[2]['proxy'], expected)
        self.assertCountEqual(mark_scope.resolve(self.app, body), expected)
        self.assertEqual(mark_scope.resolve(self.app, dict(body, scope='page')), expected[5:8])
        self.app.annotations.write(dict(entries={}))
        with self.assertRaises(mark_scope.ScopeChanged):
            mark_scope.resolve(self.app, body)

    def test_old_exclusions_are_read_without_migration_or_writes(self):
        excluded = self.rows[3]['proxy']
        self.app.scope_exclusions_doc.write(dict(exclusions=[dict(proxy=excluded)]))
        with closing(proxytool.open_db(self.path)) as conn, conn:
            db.add_scope_exclusion(conn, self.rows[5]['proxy'])
        expected = [r['proxy'] for i, r in enumerate(self.rows) if i not in (3, 5)]
        original = self.app.scope_exclusions_doc.path.read_bytes()
        with patch.object(self.app, 'import_scope_sidecar', side_effect=AssertionError):
            for scope in ('page', 'all_matching'):
                body = self.request(scope, view='all', limit=100, sort='recommended')
                self.assertCountEqual(mark_scope.resolve(self.app, body), expected)
        self.assertFalse(self.app._scope_sidecar_imported)
        self.assertEqual(self.app.scope_exclusions_doc.path.read_bytes(), original)
        with closing(self.app.read_connection()) as conn:
            self.assertEqual(conn.execute('SELECT proxy FROM candidate_scope_exclusion').fetchall(),
                             [(self.rows[5]['proxy'],)])
        self.assertFalse(self.app.annotations.path.exists())
        self.assertFalse(self.app.history.path.exists())

    def test_all_matching_one_unsorted_read_no_labels_or_cards_and_early_limit(self):
        body = self.request('all_matching', view='all', sort='recommended', offset=900, limit=1)
        calls = []
        connect = self.app.read_connection

        def trace():
            conn = connect()
            conn.set_trace_callback(calls.append)
            return conn

        with ExitStack() as stack:
            for name in ('scoped_rows', 'source_keys', 'provider_resolver', '_recommended_window'):
                stack.enter_context(patch.object(self.app, name, side_effect=AssertionError))
            stack.enter_context(patch.object(self.app, 'read_connection', side_effect=trace))
            self.assertCountEqual(mark_scope.resolve(self.app, body), [r['proxy'] for r in self.rows])
            scans = [s.upper() for s in calls if ' FROM RESULTS ' in s.upper()]
            self.assertEqual(len(scans), 1)
            self.assertNotIn('ORDER BY', scans[0])
            self.assertLess(len(calls), 15)
            with patch.object(gui, 'MAX_BULK_SELECTION', 3), \
                    patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit:
                with self.assertRaises(ValueError):
                    mark_scope.resolve(self.app, body)
                self.assertEqual(admit.call_count, 4)

    def test_selection_preserves_normalized_duplicates_without_reading_pages(self):
        body = self.request('selected', view='all', offset=50, limit=1)
        body['proxies'] = ['10.0.0.1:8080', 'http://10.0.0.1:8080/', 'socks5://Host.Invalid:1080']
        with patch.object(self.app, 'read_connection', side_effect=AssertionError):
            self.assertEqual(mark_scope.resolve(self.app, body),
                             ['http://10.0.0.1:8080'] * 2 + ['socks5://host.invalid:1080'])
        for bad in ([], None, 'bad', ['10.0.0.1:8080'] * (gui.MAX_SELECTION + 1),
                    ['10.0.0.1:8080', 'http://PRIVATE-pw@host.invalid:8080'], [False], ['host.invalid:0']):
            with self.assertRaises(ValueError) as error:
                mark_scope.resolve(self.app, dict(body, proxies=bad))
            self.assertNotIn('PRIVATE', str(error.exception))

    def test_digest_and_controls_are_checked_for_all_scopes(self):
        for scope in ('selected', 'page', 'all_matching'):
            body = self.request(scope, view='all')
            if scope == 'selected':
                body['proxies'] = [self.rows[0]['proxy']]
            with self.assertRaises(mark_scope.ScopeChanged):
                mark_scope.resolve(self.app, dict(body, query=dict(view='fresh')))
            for bad in (dict(limit=0), dict(offset=-1), dict(limit=gui.PAGE_SIZE_MAX+1), dict(offset=False),
                        dict(offset='1'), dict(limit=1.0), dict(limit=True), dict(q=['PRIVATE']),
                        dict(matrix='1'), dict(detail_tokens='1'), dict(mark='PRIVATE'), dict(filter_chip='x')):
                with self.assertRaises(ValueError) as error:
                    mark_scope.resolve(self.app, dict(body, query=dict(view='all', **bad)))
                self.assertNotIsInstance(error.exception, mark_scope.ScopeChanged)
                self.assertNotIn('PRIVATE', str(error.exception))
            with self.assertRaises(mark_scope.ScopeChanged) as error:
                mark_scope.resolve(self.app, dict(body, query=dict(collection='PRIVATE-lost')))
            self.assertNotIn('PRIVATE', str(error.exception))
