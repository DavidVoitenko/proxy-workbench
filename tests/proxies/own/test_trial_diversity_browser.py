"""One real desktop comparison, with synthetic IP echoes and no external network."""
import gzip
import json
import os
import unittest

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.own import test_trial_cost_browser as fixture


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ExitDiversityBrowser(unittest.TestCase):
    setUp = fixture.TrialCostBrowserTest.setUp
    control = fixture.TrialCostBrowserTest.control
    assert_private = fixture.TrialCostBrowserTest.assert_private
    button = staticmethod(fixture.TrialCostBrowserTest.button)

    def test_trial_cost_and_both_exports_agree_without_repeating_requests(self):
        from playwright.sync_api import expect

        countries = geoip.default_path(self.home)
        countries.parent.mkdir(exist_ok=True)
        countries.write_bytes(gzip.compress(b'11.22.33.1,11.22.33.3,DE\n'))
        target = 'https://owner.invalid/echo'
        self.desk.handle('profile-save', dict(storage='session', name='Local echo', target=target, exit_lookup=True))
        self.profile = personal_history.profile_id(target)
        replies = (b'11.22.33.1', b'11.22.33.1', b'11.22.33.2', b'11.22.33.3')
        self.port_replies = {port: (200, body) for port, body in zip(sorted(self.port_replies), replies)}
        self.control('Plan a comparison').click()
        self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True).select_option(self.profile)
        for provider in ('AlphaSecret', 'BetaSecret'):
            self.area.get_by_role('checkbox', name=provider, exact=True).check()
        self.area.get_by_label('Distinct accesses per provider', exact=True).fill('2')
        self.control('Preview checks').click()
        start = self.control('Start comparison')
        expect(start).to_be_visible()
        self.assertFalse(self.called)
        self.page.once('dialog', lambda d: d.accept())
        start.click()
        expect(self.area).to_contain_text('Checks completed · 4 / 4')
        expect(self.area).to_contain_text('Unique exit IPs')
        expected = [dict(observations=2, unique_exits=1, repeated_assignments=1),
                    dict(observations=2, unique_exits=2, repeated_assignments=0)]
        def displayed():
            headings = self.area.locator('thead th').all_text_contents()
            for i, row in enumerate(expected):
                cells = self.area.locator('tbody tr').nth(i).locator('th,td').all_text_contents()
                for key, name in [('observations', 'IP observations'), ('unique_exits', 'Unique exit IPs'),
                                  ('repeated_assignments', 'Repeat exits')]:
                    self.assertEqual(cells[headings.index(name)], str(row[key]))
            self.assertNotIn('11.22.33.', self.area.inner_html())

        displayed()
        self.area.locator('input[type=number]').first.fill('2')
        with self.page.expect_response(fixture.TRIAL):
            self.control('Calculate cost').click()
        displayed()
        for title in ('Export anonymized JSON', 'Export JSON with trial start and end times (UTC)'):
            with self.page.expect_download() as downloaded:
                self.control(title).click()
            raw = downloaded.value.path().read_text()
            self.assert_private(raw, forbid_providers=True)
            self.assertNotIn('11.22.33.', raw)
            self.assertEqual([p['exit_diversity'] for p in json.loads(raw)['providers']], expected)
        self.assertEqual(len(self.called), 4)
        self.assertNotIn('11.22.33.', '\n'.join(self.desk._db['session'].iterdump()))

    def test_missing_database_does_not_claim_the_network_trial_stopped_early(self):
        from playwright.sync_api import expect
        target = 'https://owner.invalid/echo'
        self.desk.handle('profile-save', dict(storage='session', name='Local echo', target=target, exit_lookup=True))
        self.profile = personal_history.profile_id(target)
        self.port_replies = {port: (200, b'11.22.33.1') for port in self.port_replies}
        fixture.TrialCostBrowserTest.start_and_finish_trial(self)
        expect(self.area).to_contain_text('Local country database unavailable')
        expect(self.area).not_to_contain_text('Checks ended early')
        expect(self.area).to_contain_text('Unique exit IPs')
        self.assertEqual(len(self.called), 2)
