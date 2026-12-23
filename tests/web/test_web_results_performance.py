"""One-pass page selection over synthetic SQLite data, with no network calls.

For local elapsed time and peak Python allocation measurements run
    python -c "from tests.web.test_web_results_performance import benchmark; benchmark()"
Compare the same fixture and interpreter across revisions. CI checks the amount
of work and the returned data instead of asserting wall-clock thresholds.
"""
from collections import Counter
from contextlib import closing
import gc
import shutil
from statistics import median
import time
import tracemalloc
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


def benchmark():
    now = time.time()
    rows = []
    for i in range(6000):
        row = ws.measurement(f'http://[2001:db8::{i + 1:x}]:8080', now=now,
                             age=3600 if i % 10 == 0 else 10, latency=(i * 41) % 997,
                             error='UNREACHABLE' if i % 13 == 0 else None)
        row['score'] = i * 23 % 100
        rows.append(row)
    home = ws.build_data(rows, now=now)
    try:
        with closing(gui.App(home)) as app:
            for sort, view in [('quality', 'fresh'), ('recommended', 'all')]:
                query = {'view': [view], 'sort': [sort], 'limit': ['50'], 'offset': ['100']}
                app.results(query)
                samples = []
                for _ in range(5):
                    gc.collect()
                    start = time.perf_counter()
                    result = app.results(query)
                    samples.append(1000 * (time.perf_counter() - start))
                gc.collect()
                tracemalloc.start()
                try:
                    app.results(query)
                    peak = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                print(sort, view, len(result['rows']), result['total'], result['counts'],
                      f'{median(samples):.1f} ms, {peak / 1048576:.2f} MiB')
    finally:
        shutil.rmtree(home)


class ResultWindowTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.rows = []
        for i in range(36):
            scheme = 'http' if i % 3 else 'socks5'
            row = ws.measurement(f'{scheme}://192.0.2.{i + 1}:8080', now=self.now,
                                 age=3000 if i % 6 == 1 else 30, latency=50 + i % 3,
                                 error='UNREACHABLE' if i % 6 == 2 else None,
                                 country='DE' if i % 4 else 'FR')
            row.update(score=80 - i % 5, speed={'mbps': i % 4}, jitter_ms=i % 2,
                       history={'passes': i % 3, 'checks': 4},
                       reputation={'status': 'clean' if i % 3 else 'unknown'})
            if i % 6 == 3:
                del row['checked_at'], row['valid_until']
            if i % 6 == 4:
                row['min_target_reliability'] = 0.1
            self.rows.append(row)
        self.rows[-1]['published'] = False
        self.home = ws.build_data(self.rows, now=self.now)
        self.addCleanup(shutil.rmtree, self.home)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            db.add_scope_exclusion(conn, self.rows[0]['proxy'])
            self.collection = db.create_collection(conn, 'Group')
            for row in self.rows[::2]:
                db.add_member(conn, self.collection, db.endpoint_id(row['proxy']))

    def test_one_admission_per_visible_row_and_only_page_enriched(self):
        # Warm the status cache independently. Export status itself also uses
        # admission, and its work is separate from the page and tab counts.
        self.app.result_plan({})
        for sort in gui.RESULT_ORDERS:
            with self.subTest(sort=sort), patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit, \
                    patch.object(gui.core, 'exit_country', wraps=gui.core.exit_country) as enrich, \
                    patch.object(self.app, 'source_keys', wraps=self.app.source_keys) as sources:
                page = self.app.results({'sort': [sort], 'offset': ['3'], 'limit': ['2']})
                self.assertEqual(len(page['rows']), 2)
                self.assertEqual(page['counts'], dict(all=34, fresh=10, stale=6, failed=6, unknown=6, rejected=6))
                self.assertEqual(admit.call_count, 34)
                self.assertEqual(enrich.call_count, 2)
                sources.assert_called_once()
                self.assertTrue(all('samples' not in row for row in page['rows']))

    def test_window_agrees_with_full_scope_for_all_orders_and_views(self):
        with patch.object(gui.time, 'time', return_value=self.now):
            for sort in gui.RESULT_ORDERS:
                for view in gui.RESULT_VIEWS:
                    with self.subTest(view=view, sort=sort):
                        query = dict(view=[view], sort=[sort], limit=['3'], offset=['2'])
                        plan = self.app.result_plan(query)
                        rows, total, _, _ = self.app.scoped_rows(plan)
                        result = self.app.results(query)
                        self.assertEqual(result['rows'], rows[2:5])
                        self.assertEqual(result['total'], total)
                        self.assertEqual(result['counts'][view], total)
                        self.assertEqual(result['scope_digest'], plan['digest'])
                        self.assertEqual(self.app.view_counts(plan), result['counts'])

    def test_filters_apply_to_all_tabs_even_beyond_the_last_page(self):
        for filters in (dict(quick=['speed']), dict(quick=['clean']), dict(quick=['http']),
                        dict(country=['DE']), dict(q=['192.0.2.2']), dict(collection=[self.collection]),
                        dict(protocol=['http'], max_latency=['50']), dict(q=['no-match'])):
            with self.subTest(filters=filters):
                query = dict(filters, sort=['recommended'], view=['all'])
                full = self.app.results(query)
                counts = Counter(dict.fromkeys(gui.RESULT_VIEWS, 0))
                counts.update(row['freshness'] for row in full['rows'])
                counts['all'] = len(full['rows'])
                page = self.app.results(dict(query, view=['stale'], offset=['99999']))
                self.assertEqual(page['rows'], [])
                self.assertEqual(page['total'], counts['stale'])
                self.assertEqual(page['counts'], dict(counts))

    def test_zero_limit_counts_without_enrichment_and_samples_are_opt_in(self):
        for sort in gui.RESULT_ORDERS:
            with self.subTest(sort=sort):
                query = dict(view=['fresh'], sort=[sort], limit=['3'], offset=['2'])
                page = self.app.results(query)
                plan = self.app.result_plan(query)
                counts = {}
                with patch.object(self.app, 'source_keys') as sources, patch.object(gui.core, 'exit_country') as exit_geo:
                    empty, total, returned, _ = self.app.scoped_rows(plan, limit=0, counts=counts)
                    sources.assert_not_called()
                    exit_geo.assert_not_called()
                self.assertEqual((empty, total, returned), ([], page['total'], 0))
                self.assertEqual(counts, page['counts'])
                rows, _, _, _ = self.app.scoped_rows(plan, offset=2, limit=3, include_samples=True)
                self.assertEqual([r['proxy'] for r in rows], [r['proxy'] for r in page['rows']])
                self.assertTrue(all(r['samples'] for r in rows))
                self.assertTrue(all('samples' not in r for r in page['rows']))

    def test_bulk_page_and_all_matching_preserve_the_table_order(self):
        for sort in gui.RESULT_ORDERS:
            with self.subTest(sort=sort):
                query = dict(view='all', sort=sort, limit=4, offset=3, quick='http')
                page = self.app.results(self.app.query_of(query))
                full = self.app.results(self.app.query_of(dict(query, limit=50, offset=0)))
                body = dict(query=query, scope_digest=page['scope_digest'])
                self.assertEqual(self.app.resolve_scope(dict(body, scope='page')),
                                 [row['proxy'] for row in page['rows']])
                self.assertEqual(self.app.resolve_scope(dict(body, scope='all_matching')),
                                 [row['proxy'] for row in full['rows']])

    def test_denylist_and_annotations_are_reloaded_on_each_read(self):
        initial = self.app.results({})
        proxy = initial['rows'][0]['proxy']
        self.app.annotations.write({'entries': {proxy: {'favorite': True, 'note': 'changed'}}})
        (self.home / 'denylist.txt').write_text('192.0.2.0/24', encoding='utf-8')
        page = self.app.results({})
        self.assertEqual(page['total'], 0)
        self.assertEqual(page['counts']['all'], initial['counts']['all'])
        (self.home / 'denylist.txt').write_text('', encoding='utf-8')
        first = self.app.results({})['rows'][0]
        self.assertEqual(first['note'], 'changed')
        self.assertTrue(first['favorite'])
