"""One owner-controlled response per endpoint, from the normal queue to Results."""
import hashlib
import json
import os
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.sites import reference_store
from tests.proxies.health import test_service_result_acceptance as services


TEXT = b'owner test file\n'
INSERT = b'extra line\n'


class IntegrityResults(unittest.TestCase):
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job
    desktop = services.ServiceResults.desktop

    def setUp(self):
        services.ServiceResults.setUp(self)
        url = services.URL
        current = reference_store.action(self.home, dict(action='status', target=url))
        reference_store.action(self.home, dict(
            action='save', target=url, confirm=True, revision=current['revision'], binding=current['binding'],
            reference=dict(bytes=len(TEXT), sha256=hashlib.sha256(TEXT).hexdigest())))
        args = proxytool.parser().parse_args([
            'run', '--data', str(self.home), '--url', url, '--attempts', '1', '--no-sources'])
        config = proxytool.target_config(args)
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(config), services.PROFILE))

    def test_published_match_and_job_local_issues_are_disjoint_without_rechecking(self):
        changed = self.run_job(TEXT, TEXT + INSERT)['job_id']
        missing = self.run_job(TEXT, 404)['job_id']
        client = self.desktop(self.home)
        for state, job, reason in [('changed', changed, 'hash_mismatch'), ('unverified', missing, 'other')]:
            quick = 'reference_' + state
            # The address is not in the export. It failed, so the table shows it only among the failures.
            self.assertEqual(client.get('/api/results', params=dict(view='fresh', quick=quick)).json()['total'], 0)
            shown = client.get('/api/results', params=dict(view='all', quick=quick)).json()
            self.assertLessEqual({row['freshness'] for row in shown['rows']}, {'failed'}, state)
            report = client.post('/api/results/local-failures', json=dict(
                job_id=job, quick=quick, include_attempts=True)).json()
            self.assertEqual(report['counts'][quick], 1)
            row, = report['rows']
            self.assertEqual((row['reference_state'], row['reasons']), (state, [reason]))
            for marker in ('192.0.2.', services.URL, TEXT.decode().strip(), INSERT.decode().strip()):
                self.assertNotIn(marker, json.dumps(report))
            other = 'reference_changed' if job == missing else 'reference_unverified'
            self.assertEqual(client.post('/api/results/local-failures', json=dict(
                job_id=job, quick=other)).json()['total'], 0)
        page = client.get('/api/results?view=fresh&quick=reference_matched').json()
        row, = page['rows']
        self.assertEqual((row['proxy'], row['reference_state']), (services.address(1), 'matched'))
        self.assertCountEqual(self.calls, [(services.address(i), services.URL) for i in (1, 2)] * 2)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_show_omitted_comparisons_from_the_corresponding_results_filter(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        changed = self.run_job(TEXT, TEXT + INSERT)['job_id']
        missing = self.run_job(TEXT, 404)['job_id']
        page = chrome(self, 'results')
        badges = page.locator('#result-rows .reference-state')
        dialog = page.locator('#local-failures-dialog')
        for state, job, label in [
                ('unverified', missing, 'Reference check incomplete'), ('changed', changed, 'Content modified')]:
            page.locator('[data-filter=reference_' + state + ']').click()
            # The table shows the last check of an address, also a failed one. What an older job found is not in it.
            expect(badges).to_have_text([label] if job == missing else [])
            page.locator('#result-filter-help [data-result-filter=reference-issues]').click()
            dialog.locator('select').first.select_option(job)
            expect(dialog.locator('[data-reason=reference_' + state + ']')).to_have_attribute('aria-pressed', 'true')
            expect(dialog.locator('.reference-state')).to_have_text(label)
            expect(dialog).not_to_contain_text('192.0.2.')
            page.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            page.get_by_role('button', name='Only honest proxies', exact=True).click()
            expect(badges).to_have_text('Matches reference')
            expect(page.locator('#results-view-tabs [data-view=fresh]')).to_have_attribute('aria-pressed', 'true')
        self.assertCountEqual(self.calls, [(services.address(i), services.URL) for i in (1, 2)] * 2)
