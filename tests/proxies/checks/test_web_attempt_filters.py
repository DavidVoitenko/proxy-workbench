"""A diagnostic filter selects recorded attempts without changing admission."""
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.base import http_outcomes
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


def proxy(i):
    return f'http://192.0.2.{i}:8080'


class SavedEvidenceTests(unittest.TestCase):
    def test_explicit_success_and_body_rule_win_over_status(self):
        for status in (403, 407, 429, 503):
            success = dict(ok=True, status=status)
            for quick in http_outcomes.ATTEMPT_FILTERS:
                self.assertFalse(http_outcomes.matches(dict(samples=[success]), quick))
            mismatch = dict(ok=False, error_code='HASH_MISMATCH', status=status)
            self.assertTrue(http_outcomes.matches(dict(samples=[mismatch]), 'hash_mismatch'))
            self.assertFalse(http_outcomes.matches(dict(samples=[mismatch]), 'blocked'))
        for row in (dict(samples=[dict(ok=False, status=401, error_code='AUTH_FAILED')]),
                    dict(error='HTTP_401'), dict(outcomes={'proxy_auth': True}),
                    dict(samples=[None, {'status': 407}])):
            self.assertFalse(http_outcomes.matches(row, 'proxy_auth'))

    def test_saved_codes_and_prefilter_failures_need_no_extra_http_attempt(self):
        for item, expected in ((dict(error='UNREACHABLE', samples=[]), 'transport_error'),
                               (dict(error_code='ReadTimeout'), 'transport_error'),
                               (dict(code='TLS_CERT_INVALID'), 'transport_error'),
                               (dict(error='HTTP_403'), 'blocked'),
                               (dict(probe_targets=[dict(ok=False, status=407)]), 'proxy_auth'),
                               (dict(samples=[dict(ok=False, outcome='verification_required')]), 'blocked'),
                               (dict(outcomes={'hash_mismatch': 2, 'passed': 4}), 'hash_mismatch')):
            with self.subTest(item=item):
                self.assertEqual([k for k in http_outcomes.ATTEMPT_FILTERS if http_outcomes.matches(item, k)],
                                 [expected])
        self.assertFalse(http_outcomes.matches(dict(samples=[dict(ok=False, proxy_status=403)]), 'blocked'))


class AttemptFilters(unittest.TestCase):
    def setUp(self):
        def mixed(index, status, age):
            attempts = [
                dict(target=0, attempt=1, ok=False, status=status, error=f'HTTP_{status}', detail='z' * 1600),
                dict(target=0, attempt=2, ok=True, status=200),
                dict(target=0, attempt=3, ok=True, status=200),
            ]
            return dict(ws.measurement(proxy(index), samples=attempts, reliability=2/3, age=age), successes=2)

        rows = [
            mixed(1, 403, 10),
            dict(ws.measurement(proxy(2), error='CONTENT_MISMATCH'), outcomes={'verification_required': 1}),
            mixed(3, 429, 7200),
            ws.measurement(proxy(4), samples=[dict(target=0, attempt=1, ok=True, status=403)]),
            ws.measurement(proxy(5), error='ConnectError'),
            ws.measurement(proxy(6), error='AUTH_FAILED'),
            ws.measurement(proxy(7), error='HASH_MISMATCH'),
            ws.measurement(proxy(8), error='HTTP_503'),
            dict(ws.measurement(proxy(9), error='HTTP_403'), published=False),
        ]
        self.home = ws.build_data(rows, case=self)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        self.app = self.server.app

    def table(self, **params):
        response = self.client.get('/api/results', params=dict({'view': 'all'}, **params))
        self.assertEqual(response.status_code, 200, response.text[:150])
        return response.json()

    def test_scope_and_exact_matrix_match_for_large_legacy_rows(self):
        query = dict(quick='blocked', view='all', sort='recommended')
        page = self.table(**query, explain=1)
        self.assertEqual(page['counts'], dict(all=4, fresh=1, stale=1, failed=2, unknown=0, rejected=0))
        self.assertEqual(page['filter_stats']['hidden']['quick'], 5)
        addresses = [r['proxy'] for r in page['rows']]
        # The ninth address failed, so no export holds it. It is still listed among the failures.
        self.assertCountEqual(addresses, [proxy(i) for i in (1, 2, 3, 9)])
        self.assertTrue(all('samples' not in row for row in page['rows']))
        matrix = self.table(**query, matrix=1, detail_tokens=1)
        self.assertEqual([r['proxy'] for r in matrix['rows']], addresses)
        self.assertEqual(matrix['scope_digest'], page['scope_digest'])
        body = dict(query=query, scope_digest=page['scope_digest'], scope='all_matching', op='copy')
        copied = self.client.post('/api/results/bulk', json=body)
        self.assertEqual(copied.json()['text'].splitlines(), addresses)
        self.assertEqual(self.app.resolve_scope(dict(body, scope='page', query=dict(query, offset=1, limit=1))),
                         addresses[1:2])
        health = self.app.results_target_health(dict(query=query, scope_digest=page['scope_digest'], mode='view'))
        self.assertEqual(health['rows'], 4)
        changed = dict(body, query=dict(query, quick='transport_error'))
        self.assertEqual(self.client.post('/api/results/bulk', json=changed).status_code, 400)
        with patch.object(self.app, 'start', return_value={'id': 'fixture'}) as start:
            self.app.bulk(dict(body, op='export', settings={'top': 0}))
            self.assertEqual(start.call_args.args[0]['selection'], addresses)
            self.assertEqual(start.call_args.args[0]['quick'], 'blocked')

    def test_filters_are_saved_and_add_only_failures_to_the_publication(self):
        for quick, i in [('transport_error', 5), ('proxy_auth', 6), ('hash_mismatch', 7),
                         ('rate_limit', 3), ('http_5xx', 8)]:
            with self.subTest(quick=quick):
                page = self.table(quick=quick)
                self.assertEqual([r['proxy'] for r in page['rows']], [proxy(i)])
                query = dict(view='all', quick=quick, filter_chip=quick)
                saved = self.app.store_view(dict(name=quick, query=query))
                self.assertEqual(self.app.export_views()['views'][-1]['query'], saved['query'])
        self.assertEqual(self.client.get('/api/results?quick=blocked&quick=http').status_code, 400)
        self.assertEqual(self.client.get('/api/results?quick=bogus').status_code, 400)
        self.assertEqual(self.table(quick='blocked', view='failed')['total'], 2)
        # Full profile diagnostics count the unpublished failure too.
        self.assertEqual(self.app.diagnostics_view()['sampled'], 9)

    def test_fresh_download_and_export_preserve_admission_and_legacy_evidence(self):
        query = dict(view='fresh', quick='blocked', min_success=2/3)
        page = self.table(**query)
        self.assertEqual([r['proxy'] for r in page['rows']], [proxy(1)])
        file = self.client.post('/api/results/fresh-download',
                                json=dict(format='txt', query=query, scope_digest=page['scope_digest']))
        self.assertEqual(file.text.splitlines(), [proxy(1)])
        opts = proxytool.parser().parse_args(['export', '--export-quick', 'blocked'])
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn:
            report = proxytool.export(conn, ws.profile_id(), self.home / 'fixture-export',
                                      quick=opts.export_quick, top=1)
        rows = json.loads((Path(report['directory']) / 'ranked.json').read_text(encoding='utf-8'))
        self.assertEqual([r['proxy'] for r in rows], [proxy(1)])
        self.assertEqual(rows[0]['samples'][0]['error'], 'HTTP_403')
        self.assertNotIn('outcomes', rows[0], 'temporary ranking counters must not alter stored evidence')


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class FilterControls(unittest.TestCase):
    def test_selected_filter_explains_attempts_and_links_to_profile_diagnostics(self):
        script = """
const assert = require('node:assert/strict');
const fields = {'result-filter-summary':{}, 'result-filter-help':{}};
const $ = id => fields[id];
const t = key => key, esc = String, fmt = String;
const resultQuery = () => ({quick:'blocked', q:'', protocol:'all', min_success:'0'});
const activeResultChip = () => 'blocked';
"""
        script += ws.js_slice('function isAttemptFilter(', 'async function start(action,')
        script += ws.js_slice('const resultFilterDefaults =', 'const regionBuckets =')
        ws.node_ok(script + """
for (const published of [true, false]) {
    renderResultFilters({published,profile:'fixture',total:3,view:'all'});
    const help = $('result-filter-help');
    assert.equal(help.hidden, false);
    assert.ok(help.innerHTML.includes(published ? 'filter.publishedAttempts' : 'filter.localAttempts'));
    assert.ok(help.innerHTML.includes('data-result-filter="diagnostics"'));
}
""")

    def test_every_attempt_chip_selects_the_same_server_filter_across_views(self):
        page = ws.INDEX_HTML.read_text(encoding='utf-8')
        chips = re.findall(r'class="filter-chip(?: active)?" data-filter="([^"]+)"', page)
        self.assertTrue(set(http_outcomes.ATTEMPT_FILTERS).issubset(chips))
        script = """
const assert = require('node:assert/strict');
const chips = FILTERS.map(filter => ({dataset:{filter}, classList:{
    active:false, remove(){this.active=false;}, add(){this.active=true;}
}}));
const document = {querySelectorAll:()=>chips, querySelector:()=>chips.find(c=>c.classList.active)};
const resultState={view:'fresh'};
let offset=10, loads=0;
function loadResults(){loads++;}
""".replace('FILTERS', json.dumps(list(http_outcomes.ATTEMPT_FILTERS)))
        script += ws.js_slice('function activeResultChip()', 'async function start(action,')
        script += ws.js_slice('// Filter Chips in Results', 'function setScenarioTargets(')
        ws.node_ok(script + """
for (const chip of chips) {
    resultState.view='fresh';
    offset=10;
    chip.onclick();
    assert.equal(activeQuickFilter(), chip.dataset.filter);
    assert.equal(resultState.view, 'all');
    assert.equal(offset, 0);
}
assert.equal(loads, chips.length);
""")
