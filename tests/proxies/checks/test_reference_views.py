"""One interpretation of a saved comparison across the table, bulk actions and exports."""
from contextlib import closing
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.proxies.health import test_reference_outcomes as fixtures
from tests.support.offline_guard import offline_network


def endpoint(number):
    return f'http://192.0.2.{number}:8100'


def fixture(case):
    guard = case.enterContext(offline_network())
    case.addCleanup(case.assertEqual, guard, [])
    def row(number, sample, **extra):
        attempt = dict(target=0, attempt=1, elapsed_ms=42, note='x' * 1800, **sample)
        # Admission remains independent. A row can have a failed attempt
        # and two later passes which meet the saved profile's threshold.
        attempts = [attempt, dict(target=0, attempt=2, ok=True, status=200),
                    dict(target=0, attempt=3, ok=True, status=200)]
        passes = sum(r['ok'] for r in attempts)
        return dict(ws.measurement(endpoint(number), samples=attempts, reliability=passes/3),
                    successes=passes, outcomes={'passed': passes}, **extra)
    case.home = ws.build_data([
        row(1, fixtures.MATCH),
        row(2, fixtures.LONGER, reference_checks={'unverified': 1}, reference_length_checks={'longer': 1}),
        row(3, fixtures.CHANGE, reference_checks={'matched': 1}),
        row(4, dict(ok=True, status=200), reference_state='matched'),
        row(5, fixtures.SHORTER),
        row(6, dict(ok=False, status=200, error='HASH_MISMATCH')),
        row(7, dict(ok=True, status=200, exact_length='matched')),
        row(8, fixtures.MATCH, published=False)
    ], case=case)


class ReferenceViews(unittest.TestCase):
    def setUp(self):
        fixture(self)
        self.server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.client = self.server.client

    def table(self, **query):
        response = self.client.get('/api/results', params=query)
        self.assertEqual(response.status_code, 200, response.text[:150])
        return response.json()

    def test_badges_filters_and_matrix_do_not_trust_a_saved_display_label(self):
        expected = {endpoint(i): state for i, state in enumerate(
            ('matched', 'changed', 'unverified', '', 'changed', 'changed', 'unverified'), 1)}
        for params in ({}, dict(matrix=1), dict(sort='quality', detail_tokens=1), dict(sort='recommended')):
            page = self.table(view='all', **params)
            self.assertEqual({r['proxy']:r.get('reference_state', '') for r in page['rows']}, expected)
            self.assertTrue(all('samples' not in row for row in page['rows']))
        for key in ('matched', 'changed', 'unverified'):
            quick = 'reference_' + key
            wanted = [address for address, verdict in expected.items() if verdict == key]
            query = dict(view='all', quick=quick, sort='recommended')
            page = self.table(**query, explain=1, limit=1)
            self.assertEqual((page['total'], page['filter_stats']['hidden']['quick']), (len(wanted), 7-len(wanted)))
            matrix = self.table(**query, matrix=1, detail_tokens=1)
            self.assertCountEqual([row['proxy'] for row in matrix['rows']], wanted)
            self.assertEqual(matrix['scope_digest'],page['scope_digest'])
            body = dict(query=query, scope_digest=page['scope_digest'], scope='all_matching', op='copy')
            self.assertCountEqual(self.client.post('/api/results/bulk',json=body).json()['text'].splitlines(), wanted)
            app = self.server.app
            with patch.object(app, 'start', return_value={'id':'fixture'}) as start:
                app.bulk(dict(body, op='export', settings={'top': 0}))
                self.assertEqual(start.call_args.args[0]['quick'], quick)
            view = app.store_view(dict(name=quick,query=dict(query,filter_chip=quick)))
            self.assertEqual(app.export_views()['views'][-1]['query'], view['query'])

    def test_download_and_cli_compact_export_keep_attempt_evidence(self):
        query = dict(view='fresh',quick='reference_matched',min_success=2/3)
        page = self.table(**query)
        download = self.client.post('/api/results/fresh-download',
                                    json=dict(format='txt',query=query,scope_digest=page['scope_digest']))
        self.assertEqual(download.text.splitlines(), [endpoint(1)])
        for state, expected in [('matched',[1,8]), ('changed',[2,5,6]), ('unverified',[3,7])]:
            key = 'reference_' + state
            parsed = proxytool.parser().parse_args(['export','--export-quick',key])
            with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn:
                report = proxytool.export(conn, ws.profile_id(), self.home / key, quick=parsed.export_quick, top=5)
            rows = json.loads((Path(report['directory'])/'ranked.json').read_text(encoding='utf-8'))
            self.assertCountEqual([r['proxy'] for r in rows],[endpoint(n) for n in expected])
            self.assertTrue(all(len(r['samples'])==3 for r in rows))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class ReferenceBrowser(unittest.TestCase):
    def test_switch_evidence_filters_and_read_the_inconclusive_badge(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome
        fixture(self)
        page = chrome(self,'results')
        badges = page.locator('#result-rows .reference-state')
        page.get_by_role('button', name='Only honest proxies', exact=True).click()
        expect(page.locator('#results-view-tabs [data-view=fresh]')).to_have_attribute('aria-pressed', 'true')
        expect(badges).to_have_count(1)
        expect(badges).to_have_text('Matches reference')
        page.locator('#results-view-tabs [data-view=all]').click()
        expect(page.locator('[data-filter=reference_matched]')).to_have_text('Matches reference')
        page.locator('[data-filter=reference_changed]').click()
        expect(badges).to_have_count(3)
        expect(badges.first).to_have_text('Content modified')
        page.locator('[data-filter=reference_unverified]').click()
        expect(badges).to_have_count(2)
        expect(badges.first).to_have_text('Reference check incomplete')
        page.locator('.filter-chip[data-filter=all]').click()
        expect(badges.filter(has_text='Reference check incomplete')).to_have_count(2)
        expect(badges).to_have_count(6)
