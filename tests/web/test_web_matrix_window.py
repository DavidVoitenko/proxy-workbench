"""The visible target matrix and the results table use one ordered page."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


class MatrixWindowTests(unittest.TestCase):
    def setUp(self):
        rows = [dict(ws.measurement(f'http://192.0.2.{i}:8080', latency=i, country='DE' if i%2 else 'FR'),
                     score=i) for i in range(1, 81)]
        self.home = ws.build_data(rows)
        self.addCleanup(shutil.rmtree, self.home)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def test_paged_matrix_matches_display_sort_and_filters_with_one_database_pass(self):
        for sort in gui.RESULT_ORDERS:
            with self.subTest(sort=sort):
                params = {'view':'all', 'sort':sort, 'offset':7, 'limit':4, 'country':'DE'}
                regular = self.client.get('/api/results', params=params).json()
                standalone = self.client.get('/api/results/matrix', params=params).json()
                app = self.server.app
                with patch.object(app, 'scoped_rows', wraps=app.scoped_rows) as calls:
                    response = self.client.get('/api/results', params=dict(params, matrix=1))
                self.assertEqual(response.status_code, 200, response.text[:300])
                calls.assert_called_once()
                data = response.json()
                self.assertEqual(data['total'], 40)
                self.assertNotIn('matrix', regular)
                table = [row['proxy'] for row in regular['rows']]
                self.assertEqual([row['proxy'] for row in data['matrix']], table)
                self.assertEqual(standalone['rows'], data['matrix'])
                self.assertEqual(data['scope_digest'], regular['scope_digest'])
                self.assertEqual(data['counts'], regular['counts'])
                for row in data['rows']:
                    self.assertNotIn('samples', row)
                self.assertEqual(len(table), 4)

    def test_current_page_action_does_not_enrich_the_entire_collection(self):
        app = self.server.app
        query = {'view':'all', 'sort':'speed', 'limit':3, 'offset':7}
        with patch.object(gui.core, 'exit_country', wraps=gui.core.exit_country) as enrich:
            addresses = app.resolve_scope({'scope':'page', 'query':query})
        self.assertEqual(len(addresses), 3)
        self.assertEqual(enrich.call_count, 3)
        self.assertEqual(addresses, [r['proxy'] for r in app.results(app.query_of(query))['rows']])

    def test_out_of_bounds_and_empty_search_do_not_return_unrelated_results(self):
        for params in ({'q':'does-not-exist'}, {'offset':1000}):
            self.assertEqual(self.client.get('/api/results/matrix', params=params).json()['rows'], [])
            self.assertEqual(self.client.get('/api/results', params=dict(params,matrix=1)).json()['matrix'], [])

    def test_timings_use_native_or_legacy_fields_without_copying_sample_metadata(self):
        row = dict(proxy='http://192.0.2.3:8000', samples=[
            {'ok': True, 'ms': 0, 'elapsed_ms': 100, 'headers':'PRIVATE'},
            {'ok': True, 'elapsed_ms': 10}, {'ok': False, 'ms': None, 'latency_ms': 20},
            {'ok': True}, None])
        matrix = gui.App._matrix_rows([row])
        self.assertEqual([cell['ms'] for cell in matrix[0]['cells']], [0, 10, 20, None])
        self.assertNotIn('samples', row)
        self.assertNotIn('PRIVATE', json.dumps(matrix))


class MatrixAttemptReadTests(unittest.TestCase):
    def setUp(self):
        # Both speed and recommended put the records in this exact order.
        # Each tested page contains two revisions sharing an address.
        self.rows = []
        for i in range(240):
            revision = 2 if i in (7, 207) else 1
            address = f'http://item{i + 1 - revision:03}.invalid:8080'
            samples = [dict(target=j % 2, attempt=j // 2 + 1, ok=j % 3 != 0, ms=i * 100 + j,
                            detail='PRIVATE-attempt-' + 'x' * 128) for j in range(16)]
            self.rows.append(dict(ws.measurement(address, latency=i + 1, samples=samples),
                                  score=100 - i / 4, access_revision=revision))
        self.home = ws.build_data([r for r in self.rows if r['access_revision'] == 1])
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for row in (self.rows[7], self.rows[207]):
                fixture.store_result(conn, (ws.profile_id(), row['proxy'], row), access_revision=2)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)

    def test_only_page_attempts_are_decoded_in_bounded_reads(self):
        app = self.server.app
        decode, connect = gui._decode_measurement, app.read_connection
        decoded, statements = [], []

        def watch(raw):
            row = decode(raw)
            if row.get('samples'):
                decoded.append((row['proxy'], row['access_revision']))
            return row

        def traced():
            conn = connect()
            conn.set_trace_callback(statements.append)
            return conn

        for sort, offset in (('recommended', 0), ('recommended', 200), ('speed', 0)):
            expected = self.rows[offset:offset + 16]
            for path, options in (('/api/results', dict(matrix=1, detail_tokens=1)),
                                  ('/api/results', dict(matrix=1)), ('/api/results/matrix', {})):
                params = dict(options, view='all', sort=sort, offset=offset, limit=len(expected))
                decoded.clear()
                statements.clear()
                with self.subTest(path=path, **params), \
                        patch.object(gui, '_decode_measurement', watch), patch.object(app, 'read_connection', traced):
                    response = self.server.client.get(path, params=params)
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn('PRIVATE-attempt-', response.text)
                    if 'detail_tokens' not in options:
                        self.assertNotIn('detail_token', response.text)
                    matrix = response.json()['matrix' if path == '/api/results' else 'rows']
                    self.assertEqual([r['proxy'] for r in matrix], [r['proxy'] for r in expected])
                    for result, saved in zip(matrix, expected):
                        self.assertEqual([(c['ms'], c['ok']) for c in result['cells']],
                                         [(s['ms'], s['ok']) for s in saved['samples']])
                    self.assertLessEqual(len(decoded), len(expected))
                    self.assertCountEqual(decoded, [(r['proxy'], r['access_revision']) for r in expected])
                    reads = [sql for sql in statements if 'from results' in ' '.join(sql.lower().split())]
                    self.assertLess(len(reads), 8)

    def test_oversized_attempt_integer_is_missing_without_losing_the_measurement(self):
        row = self.rows[0]
        digits = '9' * 5000
        raw = json.dumps(row).replace('"ms": 0,', '"ms": ' + digits + ',', 1)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, row['proxy']))
        params = dict(view='all', sort='speed', limit=10, detail_tokens=1)
        with patch.object(gui.time, 'time', return_value=row['checked_at'] + 60):
            plain = self.server.client.get('/api/results', params=params)
            expanded = self.server.client.get('/api/results', params=dict(params, matrix=1))
        self.assertEqual(plain.status_code, 200)
        self.assertEqual(expanded.status_code, 200)
        data = expanded.json()
        matrix = data.pop('matrix')
        self.assertEqual(data, plain.json())
        self.assertEqual(matrix[0]['proxy'], row['proxy'])
        self.assertIsNone(matrix[0]['cells'][0]['ms'])
        self.assertEqual(matrix[0]['cells'][1]['ms'], 1)

    def test_matrix_read_keeps_one_snapshot_when_an_attempt_changes_after_ranking_scan(self):
        app = self.server.app
        matches = app._result_matches
        proxy = self.rows[7]['proxy']

        def commit_after_scan(*args, **kwargs):
            yield from matches(*args, **kwargs)
            with closing(sqlite3.connect(self.path)) as writer, writer:
                writer.execute("UPDATE results SET payload=json_set(payload,'$.samples[0].ms',99999) "
                               "WHERE proxy=? AND access_revision=2", (proxy,))

        def timings():
            response = self.server.client.get('/api/results/matrix', params=dict(
                view='all', sort='recommended', offset=6, limit=2))
            self.assertEqual(response.status_code, 200)
            return [r['cells'][0]['ms'] for r in response.json()['rows']]

        with patch.object(app, '_result_matches', commit_after_scan):
            self.assertEqual(timings(), [600, 700])
        self.assertEqual(timings(), [600, 99999])


class MatrixBrowserTests(unittest.TestCase):
    def test_attempts_are_grouped_and_problem_filter_keeps_missing_services(self):
        ws.node_ok(r"""
const assert = require('node:assert/strict');
const nodes = {};
const $ = k => nodes[k] ??= {};
const t = (k,v) => v ? k + ' ' + v.passed + '/' + v.total : k;
const esc = s => String(s).replaceAll('<', '&lt;');
const ms = n => n+' ms', fmt = String;
""" + ws.js_slice('function renderMatrix(data)', 'function syncSelectionScope(') + r"""
const ok = {target:0,ok:true,ms:0};
const no = {target:0,ok:false,error:'failed',ms:9999};
const complete = {proxy:'all-good',cells:[ok,{...ok,target:1}]};
const rows = [
  {proxy:'mixed-result',cells:[ok,no,{...ok,ms:40},{...ok,target:1}],reliability:2/3},
  {proxy:'missing-measurement',cells:[ok]}, complete
];
const data = {matrix:rows,targets:[{name:'first <service>'},{name:'second'}]};
renderMatrix(data);
const body = $('matrix-body');
assert.match(body.innerHTML,/matrix-cell mixed.*?2\/3 · 20 ms/);
assert.match(body.innerHTML,/details.passedRatio 4\/5/);
assert.match(body.innerHTML,/details.passedRatio 2\/2/);
assert.match(body.innerHTML,/1\/1 · 0 ms/);
assert.match(body.innerHTML,/&lt;service/);
assert.doesNotMatch(body.innerHTML,/NaN|9999/);
assert.equal($('matrix-note').textContent,'3 / 3');
$('matrix-issues').checked = true;
renderMatrix(data);
assert.match(body.innerHTML,/missing-measurement/);
assert.match(body.innerHTML,/mixed-result/);
assert.doesNotMatch(body.innerHTML,/all-good/);
assert.equal($('matrix-note').textContent,'2 / 3');
renderMatrix({...data,matrix:[complete]});
assert.match(body.innerHTML,/results.matrixClear/);
renderMatrix({...data,matrix:[]});
assert.match(body.innerHTML,/results.noneMatching/);
""")
