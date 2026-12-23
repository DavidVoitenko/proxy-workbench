"""Endpoint country counts for the selected Results view, independent of paging."""
from contextlib import closing
import shutil
import tempfile
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class RegionSummaryTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        rows = []
        countries = ['DE', 'DE', 'DE', 'DE', 'DE', 'FR', 'FR', None, 'ß', ' us ', 'US', 'GB', 'ES']
        for i, country in enumerate(countries, 1):
            scheme = 'http' if i % 2 else 'socks5'
            row = ws.measurement(f'{scheme}://192.0.2.{i}:8080', now=self.now, country=country,
                                 age=3600 if i in (2, 7) else 60,
                                 error='UNREACHABLE' if i in (3, 9) else None)
            row.update(score=100 - i, speed={'mbps': i % 3})
            if i == 4:
                del row['checked_at'], row['valid_until']
            if i == 5:
                row['min_target_reliability'] = 0.2
            if i == 8:
                row['anonymity'] = {'exit_ip': '192.0.2.200'}
            if i == 13:
                row['published'] = False
            rows.append(row)
        self.home = ws.build_data(rows, now=self.now, extra_status={'breakdown': {'countries': {'GB': 900}}})
        self.addCleanup(shutil.rmtree, self.home)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            db.add_scope_exclusion(conn, rows[11]['proxy'])
            self.collection = db.create_collection(conn, 'Group')
            for row in rows[:3] + rows[5:7]:
                db.add_member(conn, self.collection, db.endpoint_id(row['proxy']))
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.app = self.server.app

    def get(self, **params):
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def test_exact_breakdown_after_visibility_and_exclusions_including_ties(self):
        page = self.get(view='all', regions=1, limit=1, offset=3)
        self.assertEqual(len(page['rows']), 1)
        self.assertEqual(page['total'], 11)
        self.assertEqual(page['regions'], [
            dict(country='DE', total=5, fresh=1, stale=1, failed=1, unknown=1, rejected=1),
            dict(country='FR', total=2, fresh=1, stale=1, failed=0, unknown=0, rejected=0),
            dict(country='US', total=2, fresh=2, stale=0, failed=0, unknown=0, rejected=0),
            dict(country=None, total=2, fresh=1, stale=0, failed=1, unknown=0, rejected=0),
        ])
        self.assertEqual(page['regions'], self.get(view='all', regions=1, offset=500)['regions'])

    def test_each_filtered_view_matches_its_own_unpaged_table(self):
        for view in gui.RESULT_VIEWS:
            for filters in ({}, {'collection': self.collection}, {'quick': 'http'}, {'quick': 'speed'},
                            {'country': 'FR'}, {'q': '192.0.2.1'}, {'min_success': 0.1}):
                with self.subTest(view=view, filters=filters):
                    params = dict(view=[view], sort=['recommended'], **self.app.query_of(filters))
                    full = self.app.results(params)
                    page = self.app.results(dict(params, regions=['1'], offset=['2'], limit=['1']))
                    self.assertNotIn('regions', full)
                    self.assertEqual(page['scope_digest'], full['scope_digest'])
                    self.assertEqual(page['counts'], full['counts'])
                    self.assertEqual(sum(r['total'] for r in page['regions']), full['total'])
                    for region in page['regions']:
                        rows = [r for r in full['rows'] if self.code(r) == region['country']]
                        self.assertEqual(region['total'], len(rows))
                        for bucket in ('fresh', 'stale', 'failed', 'unknown', 'rejected'):
                            self.assertEqual(region[bucket], sum(r['freshness'] == bucket for r in rows))

    @staticmethod
    def code(row):
        return {'DE': 'DE', 'FR': 'FR', 'US': 'US', ' us ': 'US'}.get(row.get('country'))

    def test_optional_summary_and_matrix_share_one_pass_all_orders(self):
        for sort in gui.RESULT_ORDERS:
            query = dict(view=['all'], sort=[sort], matrix=['1'], limit=['2'], offset=['1'])
            with self.subTest(sort=sort), patch.object(gui.time, 'time', return_value=self.now):
                with patch.object(gui.core, 'row_country', wraps=gui.core.row_country) as country:
                    basic = self.app.results(query)
                    self.assertEqual(country.call_count, 2)
                with patch.object(self.app, '_result_matches', wraps=self.app._result_matches) as scan, \
                        patch.object(gui.core, 'row_country', wraps=gui.core.row_country) as country, \
                        patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit:
                    page = self.app.results(dict(query, regions=['1']))
                    scan.assert_called_once()
                    self.assertEqual(admit.call_count, page['total'])
                    self.assertEqual(country.call_count, page['total'])
                self.assertEqual(len(page['matrix']), 2)
                self.assertEqual(len(page.pop('regions')), 4)
                self.assertEqual(page, basic)

    def test_country_falls_back_to_local_endpoint_lookup_and_never_uses_exit(self):
        with patch.object(self.app, 'geo') as geo:
            geo.return_value.country_of.side_effect = lambda value: 'NL' if value.endswith(':8080') else 'NZ'
            page = self.app.results(dict(view=['fresh'], regions=['1'], q=['192.0.2.8:']))
        self.assertEqual(page['rows'][0]['exit_country'], 'NZ')
        self.assertEqual(page['rows'][0]['country'], 'NL')
        self.assertEqual([item['country'] for item in page['regions']], ['NL'])

    def test_empty_and_disabled(self):
        self.assertEqual(self.get(q='no-match', regions=1)['regions'], [])
        self.assertNotIn('regions', self.get(regions=0))
        with tempfile.TemporaryDirectory() as home, closing(gui.App(Path(home))) as app:
            self.assertEqual(app.results({'regions': ['1']})['regions'], [])
            self.assertNotIn('regions', app.results({}))

    def test_selecting_a_summary_code_matches_all_its_rows(self):
        for view in ('all', 'fresh'):
            for region in self.get(view=view, regions=1)['regions']:
                if region['country']:
                    selected = self.get(view=view, country=region['country'], regions=1)
                    self.assertEqual(selected['regions'], [region])

    def test_only_the_requested_page_loads_labels_without_source_statistics(self):
        from tests.support.workbench_support import mark_seen
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            for proxy, in conn.execute('SELECT proxy FROM results'):
                for source in ('initial', 'second', 'another'):
                    mark_seen(conn, (proxy, source))
        for sort in gui.RESULT_ORDERS:
            query = dict(view=['all'], sort=[sort], regions=['1'], offset=['2'], limit=['3'])
            with self.subTest(sort=sort), patch.object(self.app, 'source_keys', wraps=self.app.source_keys) as read:
                page = self.app.results(query)
                read.assert_called_once()
                self.assertEqual(read.call_args.kwargs['proxies'], [row['proxy'] for row in page['rows']])
                self.assertEqual(len(read.call_args.args), 1)
                self.assertEqual([r['source_keys'] for r in page['rows']], [['initial', 'another', 'second']] * 3)
