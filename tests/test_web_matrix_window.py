"""The visible target matrix and the results table use one ordered page."""
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench import gui
from tests import web_support as ws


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
