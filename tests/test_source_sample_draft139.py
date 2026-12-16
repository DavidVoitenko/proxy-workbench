"""Use a real CLI summary in the source draft. Never visit a source or submit an issue."""

import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import source_sample
from tests import test_personal_browser as browser, test_source_sample139 as samples
from tests.test_source_assessment import NOW


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SampleDraft(unittest.TestCase):
    def setUp(self):
        fixture = samples.Sample()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with patch.object(source_sample.time, 'time', return_value=NOW):
            fixture.invoke('--output', str(fixture.output))
        self.report = fixture.output
        browser.PersonalBrowser.setUp(self)

    def test_only_final_counts_are_added_after_local_selection(self):
        from playwright.sync_api import expect

        page = self.page
        page.locator('#catalog-add-toggle').click()
        page.locator('#catalog-add-url').fill('https://lists.invalid/synthetic')
        page.locator('#catalog-add-kind').select_option('line')
        panel = page.locator('#source-proposal')
        with patch.object(
            self.server.app, 'preview_source', return_value={'outcome': 'available', 'unique': 7}
        ):
            panel.get_by_role('button', name='Preview and draft a suggestion').click()
            expect(panel.locator('dialog')).to_be_visible()
        draft = panel.locator('#issue-report-text')
        file = panel.locator('#source-sample-report')
        original = draft.input_value()
        before = json.loads(self.report.read_text())
        self.assertEqual(before['source_format'], 'line')
        attempts = []
        page.on(
            'request', lambda r: attempts.append(r.url) if r.url.endswith('/api/source-proposal') else None
        )
        for bad in (
            dict(queued_members=4),
            dict(sampled=99),
            dict(source_format='json-records'),
            dict(passed='PRIVATE'),
        ):
            self.report.write_text(json.dumps(before | bad))
            file.set_input_files(self.report)
            expect(panel.locator('dialog')).to_contain_text('Use a completed source-sample report')
            self.assertEqual(draft.input_value(), original)
        self.report.write_text(json.dumps(before | dict(extra='PRIVATE-CANARY')))
        file.set_input_files(self.report)
        expect(file).to_be_disabled()
        text = draft.input_value()
        self.assertTrue(text.startswith(original))
        self.assertIn('Local sample · 7 of 7 · Passed 1 · Failed 2 · Expired 1', text)
        self.assertNotIn('PRIVATE', text)
        self.assertNotIn(self.report.name, text)
        self.assertNotIn('lists.invalid', text)
        self.assertFalse(attempts)
