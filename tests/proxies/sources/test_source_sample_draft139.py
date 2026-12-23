"""Use a real CLI summary in the source draft. Never visit a source or submit an issue."""

import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.proxies.sources import proposal_sample, sample as source_sample
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.sources import test_source_sample139 as samples
from tests.proxies.sources.test_source_assessment import NOW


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

    def test_review_is_local_and_declining_does_not_start_sample(self):
        from playwright.sync_api import expect

        page = self.page
        page.locator('#catalog-add-toggle').click()
        page.locator('#catalog-add-url').fill('https://lists.invalid/synthetic')
        page.locator('#catalog-add-kind').select_option('line')
        panel = page.locator('#source-proposal')
        review = proposal_sample.Review(ticket='PRIVATE-ticket', collections=[dict(name='Demo', id='PRIVATE-collection')],
                                        profiles=[dict(id='PRIVATE-profile', revision=1)], sampled=7)
        preview = dict(outcome='available', unique=7, review=review)
        result = dict(state='succeeded', sample=json.loads(self.report.read_text()))
        with patch.object(self.server.app, 'preview_source', return_value=preview), patch.object(
            self.server.app.proposal_samples, 'action',
            side_effect=[dict(approval='PRIVATE-approval', count=7, eligible=6), result]
        ) as action:
            panel.get_by_role('button', name='Preview and draft a suggestion').click()
            check = panel.get_by_role('button', name='Check up to 50 saved members')
            panel.get_by_role('button', name='Review sample').click()
            expect(check).to_be_visible()
            page.once('dialog', lambda dialog: dialog.dismiss())
            check.click()
            action.assert_called_once_with(self.server.app, dict(action='review', ticket='PRIVATE-ticket',
                                           collection='PRIVATE-collection', profile='PRIVATE-profile', revision=1))
            page.once('dialog', lambda dialog: dialog.accept())
            check.click()
            expect(panel.locator('dialog')).to_contain_text('Counts added')
            expect(panel.locator('#source-sample-report')).to_be_disabled()
            expect(check).to_have_count(0)
            self.assertEqual(action.call_count, 2)
            action.assert_called_with(self.server.app, dict(action='start', ticket='PRIVATE-ticket',
                                      approval='PRIVATE-approval', confirm=True))
            text = panel.locator('#issue-report-text').input_value()
            self.assertIn('Local sample · 7 of 7', text)
            self.assertNotIn('PRIVATE', text)
            self.assertNotIn('lists.invalid', text)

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
        before_sample = 'These counts describe list entries. The proxies were not tested.'
        after_sample = 'Preview counts describe the list format. The sample below describes only the checked subset.'
        self.assertTrue(original.endswith(before_sample))
        self.assertTrue(text.startswith(original.removesuffix(before_sample) + after_sample))
        self.assertNotIn(before_sample, text)
        self.assertIn('Local sample · 7 of 7 · Passed 1 · Failed 2 · Expired 1', text)
        self.assertNotIn('PRIVATE', text)
        self.assertNotIn(self.report.name, text)
        self.assertNotIn('lists.invalid', text)
        self.assertFalse(attempts)

        # Intercept navigation before testing consent. No external page is opened.
        page.evaluate('() => { window.opened = []; window.open = (...args) => window.opened.push(args); }')
        include = panel.get_by_role('button', name='Insert the reviewed public URL')
        filled = panel.get_by_role('button', name='Open a filled GitHub issue')
        expect(filled).to_be_disabled()
        include.click()
        expect(include).to_be_disabled()
        generated = draft.input_value()
        self.assertIn('https://lists.invalid/synthetic', generated)
        prompts = []

        def decline(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        page.once('dialog', decline)
        filled.click()
        self.assertIn(generated, prompts[0])
        self.assertFalse(page.evaluate('window.opened'))
        page.once('dialog', lambda dialog: dialog.accept())
        filled.click()
        (destination, target, flags), = page.evaluate('window.opened')
        location = urlsplit(destination)
        self.assertEqual((location.scheme, location.netloc, location.path, target, flags),
                         ('https', 'github.com', '/DavidVoitenko/proxy-workbench/issues/new',
                          '_blank', 'noopener,noreferrer'))
        query = parse_qs(location.query)
        self.assertEqual(set(query), {'title', 'body'})
        self.assertEqual(query['body'], [generated])
        self.assertNotIn('PRIVATE', destination)
        draft.fill(generated + ' PRIVATE-EDIT')
        expect(filled).to_be_disabled()
        self.assertEqual(len(page.evaluate('window.opened')), 1)
