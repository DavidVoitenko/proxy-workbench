"""Filter explanations use the same local selection and admission as Results."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


class ResultFilterDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        config = dict(ws.PROFILE_CONFIG, anonymity={'enabled': True})
        rows = []
        for i in range(1, 17):
            scheme = 'socks5' if i in (2, 11, 12) else 'http'
            port = 8081 if i == 11 else 8080
            row = ws.measurement(f'{scheme}://192.0.2.{i}:{port}', now=self.now,
                                 age=3600 if i == 8 else 20,
                                 country='FR' if i in (11, 12, 13) else 'DE',
                                 error='UNREACHABLE' if i == 9 else None,
                                 latency=450 if i in (4, 5) else 70,
                                 reliability=0.1 if i in (5, 6) else 1)
            row.update(profile_id=ws.profile_id(config),
                       hosting=i in (2, 3, 8, 9, 10),
                       reputation={'status': 'listed' if i == 7 else 'clean'},
                       anonymity={'level': 'transparent' if i in (3, 4) else 'elite'},
                       speed={'mbps': 0 if i in (11, 12) else 10})
            if i == 10:
                del row['checked_at'], row['valid_until']
            if i == 15:
                row['published'] = False
            rows.append(row)
        self.rows = rows
        self.home = ws.build_data(rows, config=config, now=self.now)
        self.addCleanup(shutil.rmtree, self.home)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            self.group = db.create_collection(conn, 'Group')
            self.empty = db.create_collection(conn, 'Empty')
            for row in rows[:-1]:
                db.add_member(conn, self.group, db.endpoint_id(row['proxy']))
            db.add_scope_exclusion(conn, rows[13]['proxy'])
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.app = self.server.app
        self.filters = dict(collection=self.group, q=':8080', quick='speed', country='DE',
                            protocol='http', hosting='hide', min_anonymity='anonymous',
                            max_latency=100, min_success=0.8)

    def get(self, **params):
        response = self.server.client.get('/api/results', params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def check_totals(self, page):
        stats = page['filter_stats']
        self.assertEqual(sum(stats['hidden'].values()) + page['counts'].get('all', 0), stats['in_scope'])
        self.assertEqual(sum(stats['rejected'].values()), page['counts'].get('rejected', 0))

    def test_only_first_filter_and_actual_admission_reason_are_counted(self):
        data = self.get(view='all', explain=1, **self.filters)
        self.assertEqual(data['filter_stats'], dict(
            in_scope=13, hidden=dict(q=1, quick=1, country=1),
            rejected=dict(protocol=1, hosting=1, min_anonymity=1, max_latency=1, min_success=1, other=1)))
        self.assertEqual(data['counts'], dict(all=10, fresh=1, failed=1, stale=1, unknown=1, rejected=6))
        self.check_totals(data)
        # Disabling the anonymity rule exposes the next actual verdict for one row.
        relaxed = self.get(explain=1, **dict(self.filters, min_anonymity='any'))
        self.assertEqual(relaxed['filter_stats']['rejected']['min_anonymity'], 0)
        self.assertEqual(relaxed['filter_stats']['rejected']['max_latency'], 2)
        self.check_totals(relaxed)

    def test_every_view_and_page_reports_the_same_counts_without_changing_results(self):
        reference = self.get(view='all', explain=1, **self.filters)['filter_stats']
        with patch.object(gui.time, 'time', return_value=self.now):
            for view in gui.RESULT_VIEWS:
                for offset in (0, 3, 100):
                    params = dict(self.filters, view=view, offset=offset, limit=2, regions=1, matrix=1,
                                  sort='recommended' if offset else 'quality')
                    with self.subTest(view=view, offset=offset):
                        plain = self.app.results(self.app.query_of(params))
                        self.assertNotIn('filter_stats', plain)
                        data = self.app.results(self.app.query_of(dict(params, explain=1)))
                        self.check_totals(data)
                        self.assertEqual(data.pop('filter_stats'), reference)
                        self.assertEqual(data, plain)

    def test_quick_modes_hidden_totals_and_filtering_everything_out(self):
        for quick, count in (('speed', 2), ('http', 3), ('clean', 1), ('', 0)):
            with self.subTest(quick=quick):
                page = self.get(view='all', collection=self.group, quick=quick, explain=1)
                self.check_totals(page)
                self.assertEqual(page['filter_stats']['hidden'], dict(q=0, quick=count, country=0))
        page = self.get(q='no such address', explain=1)
        self.assertEqual(page['total'], 0)
        self.assertEqual(page['filter_stats']['hidden']['q'], 14)
        self.check_totals(page)

    def test_no_extra_query_or_admission_for_explanations(self):
        original = self.app.read_connection
        queries = []

        def traced():
            conn = original()
            conn.set_trace_callback(queries.append)
            return conn

        for sort in gui.RESULT_ORDERS:
            query = self.app.query_of(dict(self.filters, view='all', sort=sort, limit=2, regions=1, matrix=1))
            self.app.result_plan(query)
            with self.subTest(sort=sort), patch.object(self.app, 'read_connection', side_effect=traced), \
                    patch.object(gui.admission, 'admit', wraps=gui.admission.admit) as admit, \
                    patch.object(self.app, 'matches_filters', wraps=self.app.matches_filters) as match:
                queries.clear()
                self.app.results(query)
                baseline = list(queries)
                queries.clear()
                admit.reset_mock()
                match.reset_mock()
                self.app.results(dict(query, explain=['1']))
                self.assertEqual(queries, baseline)
                self.assertEqual(admit.call_count, 10)
                self.assertEqual(match.call_count, 13)

    def test_missing_profile_and_empty_scope_have_only_zero_counters(self):
        expected = dict(in_scope=0, hidden=dict(q=0, quick=0, country=0),
                        rejected=dict(protocol=0, hosting=0, min_anonymity=0,
                                      max_latency=0, min_success=0, other=0))
        self.assertNotIn('filter_stats', self.get(explain=0))
        self.assertEqual(self.get(explain=1, collection=self.empty)['filter_stats'], expected)
        with tempfile.TemporaryDirectory() as home, closing(gui.App(Path(home))) as app:
            self.assertEqual(app.results({'explain': ['1']})['filter_stats'], expected)
            self.assertNotIn('filter_stats', app.results({}))

    def test_rejected_tab_contains_only_policy_rejections_across_pages(self):
        params = dict(self.filters, view='rejected', explain=1, regions=1, matrix=1)
        # Age is calculated at read time. Compare all fields at one instant.
        with patch.object(gui.time, 'time', return_value=self.now):
            first = self.get(**params, offset=0, limit=3)
            second = self.get(**params, offset=3, limit=3)
            reference = self.get(**self.filters, view='all')
        expected = [r for r in reference['rows'] if r['freshness'] == 'rejected']
        self.assertEqual(len(expected), 6)
        self.assertEqual(first['rows'] + second['rows'], expected)
        self.assertEqual(first['total'], first['counts']['rejected'])
        self.assertEqual(len(first['matrix']), 3)
        self.assertEqual(sum(r['rejected'] for r in first['regions']), 6)
        self.assertNotEqual(first['scope_digest'], reference['scope_digest'])
        body = dict(query=params, scope_digest=first['scope_digest'], scope='all_matching')
        self.assertEqual(self.app.resolve_scope(body), [r['proxy'] for r in expected])

    def test_address_search_skips_attempt_decoding_for_misses_without_losing_filter_counts(self):
        decoded = []
        loads = gui._decode_measurement

        def watch(value, *args, **kwargs):
            result = loads(value, *args, **kwargs)
            if isinstance(result, dict) and 'samples' in result and 'proxy' in result:
                decoded.append(result['proxy'])
            return result

        target = self.rows[10]['proxy']
        query = self.app.query_of(dict(view='all', q=':8081', sort='recommended', explain=1, matrix=1))
        with patch.object(gui, '_decode_measurement', side_effect=watch):
            page = self.app.results(query)
        self.assertEqual([row['proxy'] for row in page['rows']], [target])
        self.assertEqual(set(decoded), {target})
        self.assertEqual(page['filter_stats']['hidden']['q'], 13)
        self.check_totals(page)

    def test_known_country_misses_skip_attempt_decoding_with_exact_first_miss_counts(self):
        decoded = []
        loads = gui._decode_measurement

        def watch(value):
            row = loads(value)
            if isinstance(row, dict):
                decoded.append(row.get('proxy'))
            return row

        with patch.object(gui, '_decode_measurement', side_effect=watch):
            page = self.get(view='all', sort='recommended', country='FR', explain=1, matrix=1)
        expected = {r['proxy'] for r in self.rows[10:13]}
        self.assertEqual({r['proxy'] for r in page['rows']}, expected)
        self.assertEqual(set(decoded), expected)
        self.assertEqual(page['filter_stats']['hidden']['country'], 11)
        self.check_totals(page)

    def test_country_projection_preserves_ambiguous_keys_missing_facts_and_corrupt_rows(self):
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            for row, replacement in zip(self.rows, (
                    '"country": "FR", "country": "DE"', r'"country": "FR", "co\u0075ntry": "DE"',
                    '"country": null', '"country": " fr "', '"country": "de"', '"country": "FR" BROKEN')):
                raw = json.dumps(row).replace('"country": "DE"', replacement)
                conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, row['proxy']))
        for sort in ('quality', 'recommended'):
            page = self.get(view='all', sort=sort, country='DE', explain=1)
            addresses = {row['proxy'] for row in page['rows']}
            self.assertEqual([row['proxy'] in addresses for row in self.rows[:6]],
                             [True, True, False, False, True, False])
            self.assertEqual(page['skipped_invalid'], 1)
            self.check_totals(page)

    def test_non_json_constants_are_skipped_and_overflow_is_missing_in_table_and_detail(self):
        def unexpected(value):
            self.fail(f'Browser cannot decode {value}')

        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            for row, value in zip(self.rows, ('1e309', 'NaN', '-Infinity', 'Infinity')):
                raw = json.dumps(row).replace('"jitter_ms": 8.0', '"jitter_ms": ' + value)
                self.assertIn(value, raw)
                conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, row['proxy']))
        for sort, view in (('recommended', 'all'), ('recommended', 'fresh'), ('speed', 'all')):
            query = dict(sort=sort, view=view)
            response = self.server.client.get('/api/results', params=dict(query, detail_tokens=1))
            self.assertEqual(response.status_code, 200)
            page = json.loads(response.content, parse_constant=unexpected)
            self.assertEqual(page['skipped_invalid'], 3)
            row = next(item for item in page['rows'] if item['proxy'] == self.rows[0]['proxy'])
            self.assertIsNone(row['jitter_ms'])
            detail = self.server.client.post('/api/result-detail', json=dict(
                query=query, proxy=row['proxy'], detail_token=row['detail_token']))
            self.assertEqual(detail.status_code, 200)
            self.assertIsNone(json.loads(detail.content, parse_constant=unexpected)['jitter_ms'])

    def test_selected_collection_limits_decoding_and_rejects_mismatched_payload(self):
        query = self.app.query_of(dict(collection=self.group, explain=1, view='all', sort='quality'))
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            # Even a malformed stored row cannot substitute an address from outside the list.
            conn.execute("UPDATE results SET payload=json_set(payload,'$.proxy',?) WHERE proxy=?",
                         ('http://192.0.2.16:8080', 'http://192.0.2.1:8080'))
        with patch.object(self.app, 'collection_member_rows', side_effect=AssertionError('full membership')), \
                patch.object(self.app, 'collection_items', side_effect=AssertionError('all lists')):
            page = self.app.results(query)
        self.assertEqual(page['filter_stats']['in_scope'], 12)
        self.assertNotIn('http://192.0.2.16:8080', [r['proxy'] for r in page['rows']])
        self.assertEqual(page['skipped_invalid'], 1)

    def test_bad_rows_are_counted_by_stored_key_before_filters_without_changing_healthy_results(self):
        healthy = self.rows[0]
        self.app.annotations.write(dict(entries={healthy['proxy']: dict(favorite=True, tags=['Desk'])}))
        # Row 14 is excluded, 15 unpublished, 16 outside Group. A copied
        # payload must not borrow the visibility of the healthy first row.
        spoof = json.dumps(dict(healthy, error='PRIVATE-copied'))
        # SQLite extracts the first duplicate key, Python the last. A search
        # miss must not turn a mismatched measurement into a healthy row.
        duplicate = '{"proxy":' + json.dumps(self.rows[1]['proxy']) + ',"proxy":"PRIVATE-other"}'
        bad = {2: duplicate, 3: '{PRIVATE-broken', 4: '[]', 5: '{}', 6: '{"proxy":[]}', 7: spoof,
               14: spoof, 15: spoof, 16: 'null'}
        updates = [(payload, self.rows[i - 1]['proxy']) for i, payload in bad.items()]
        path = self.home / 'proxies.sqlite3'
        with closing(proxytool.open_db(path)) as conn, conn:
            conn.executemany('UPDATE results SET payload=? WHERE proxy=?', updates)
            fixture.store_result(conn, ('other-profile', healthy['proxy'], healthy))
            conn.execute("UPDATE results SET payload='{PRIVATE-other' WHERE profile='other-profile'")

        def read(params):
            if 'mark' not in params:
                return self.get(**params)
            response = self.server.client.post('/api/results/query', json=dict(query=params))
            self.assertEqual(response.status_code, 200, response.text[:200])
            return response.json()

        options = dict(regions=1, explain=1, matrix=1, detail_tokens=1)
        cases = [
            (7, dict(options, sort='recommended', view='fresh', fresh_file=1)),
            (6, dict(options, sort='speed', view='all', collection=self.group, offset=1, limit=3)),
            (6, dict(options, sort='quality', view='all', collection=self.group, q=':8080', mark='favorite')),
            (7, dict(sort='uptime', view='failed', q='no-match')),
        ]
        with patch.object(gui.time, 'time', return_value=self.now):
            damaged = [read(params) for _, params in cases]
            self.assertNotIn('skipped_invalid', self.get(collection=self.empty, view='all'))
            # Compare the entire response, including tokens, matrix and filter
            # counts, to the same snapshot with just the bad records removed.
            with closing(proxytool.open_db(path)) as conn, conn:
                conn.executemany('DELETE FROM results WHERE proxy=?', [(proxy,) for _, proxy in updates])
                conn.execute("DELETE FROM results WHERE profile='other-profile'")
            for (count, params), page in zip(cases, damaged):
                with self.subTest(sort=params['sort']):
                    control = read(params)
                    self.assertNotIn('skipped_invalid', control)
                    self.assertIs(type(page['skipped_invalid']), int)
                    self.assertEqual(page, dict(control, skipped_invalid=count))
                    self.assertNotIn('PRIVATE-', json.dumps(page))

    def test_only_damaged_members_return_empty_results_with_visible_skip_count(self):
        row = self.rows[0]
        proxy = row['proxy']
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            db.add_member(conn, self.empty, db.endpoint_id(proxy))
            fixture.store_result(conn, (row['profile_id'], proxy, row), access_revision=2)
            conn.execute('UPDATE results SET payload=? WHERE proxy=?', ('{PRIVATE-broken', proxy))
        page = self.get(collection=self.empty, sort='recommended', view='fresh', explain=1, regions=1, matrix=1)
        self.assertEqual(page['skipped_invalid'], 2)
        self.assertEqual((page['total'], page['rows'], page['matrix'], page['regions']), (0, [], [], []))
        self.assertEqual(page['counts'], dict.fromkeys(gui.RESULT_VIEWS, 0))
        self.assertEqual(page['filter_stats']['in_scope'], 0)
        self.check_totals(page)

    def test_collection_read_works_before_results_have_an_endpoint_key(self):
        params = dict(self.filters, view='all', explain=1, regions=1)
        with patch.object(gui.time, 'time', return_value=self.now):
            baseline = self.get(**params)
            with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
                conn.execute('ALTER TABLE results RENAME TO current_measurements')
                conn.execute('CREATE VIEW results AS SELECT profile, proxy, payload FROM current_measurements')
            self.assertEqual(self.get(**params), baseline)
