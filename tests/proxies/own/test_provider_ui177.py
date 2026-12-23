"""Loopback Desktop with a synthetic vault, checks and Webshare transport."""
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.own import test_provider_ui171 as ui, test_provider_sync as fixture
from tests.proxies.providers import test_provider_preview176 as webshare


def configure(case):
    # Only the second row has refusals throughout the series. Timeouts on
    # row one still qualify for local review. Row three exceeds the limit.
    case.conn.execute("UPDATE personal_history SET events=replace(events,'proxy_timeout','connect_refused') "
                      "WHERE id=?", (case.policy['static'][1]['id'],))
    vault = case.server.app.personal._factory()
    case.enterContext(patch.object(vault, 'get', type(vault).get.__get__(vault)))
    case.vault = case.enterContext(patch.object(personal, '_system_vault', return_value=vault))
    case.calls, case.queue = [], []
    client = httpx.Client

    def mock(**kwargs):
        case.assertFalse(kwargs['trust_env'])
        case.assertFalse(kwargs['follow_redirects'])
        transport = httpx.MockTransport(lambda req: webshare.PreviewTests.response(case, req))
        return client(transport=transport, **kwargs)

    case.enterContext(patch.object(httpx, 'Client', side_effect=mock))


class ProviderActions(unittest.TestCase):
    post = ui.ProviderUI.post

    def setUp(self):
        ui.ProviderUI.setUp(self)
        configure(self)
        self.review = self.post(self.preview)
        self.online = dict(action='webshare-preview', policy=self.policy, plan_id=str(webshare.PLAN),
                           item=2, revision=self.review['revision'], dry_run=True, confirm=True)
        self.follow = dict(action='follow-up', policy=self.policy)

    def test_explicit_approval_closed_payload_and_refusals_only(self):
        self.assertEqual([row.get('webshare_eligible') for row in self.review['rows']], [False, True, None])
        for key in self.online:
            self.post({k: v for k, v in self.online.items() if k != key}, 'invalid_request')
        for change in (dict(confirm=1), dict(confirm=False), dict(dry_run=False), dict(dry_run=1),
                       dict(decision='submitted'), dict(key=fixture.TOKEN), dict(path=str(self.home)),
                       dict(item=True), dict(action='webshare-submit')):
            self.post(dict(self.online, **change), 'invalid_request')
        for plan in (1, True, '01', '-1', '+1', '1e2', '1/2', '9223372036854775808'):
            self.post(dict(self.online, plan_id=plan), 'invalid_request')
        self.post(dict(self.online, policy=str(self.home)), 'invalid_policy')
        self.post(dict(self.online, policy=dict(self.policy, source='proxycheap')), 'unsupported_provider')
        self.post(dict(self.online, revision='0' * 64), 'revision_conflict')
        self.post(dict(self.online, item=1), 'refusal_required')
        self.post(dict(self.online, item=3), 'not_eligible')
        self.post(dict(self.follow, confirm=True), 'invalid_request')
        self.vault.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_estimate_reuses_terminal_result_without_recording_or_spending(self):
        self.queue.extend([webshare.plan(), webshare.inventory(), webshare.job('validated')])
        result = self.post(self.online)
        self.assertEqual(result['state'], 'validated')
        self.assertTrue(result['dry_run'])
        self.assertFalse(result['cached'])
        self.assertEqual(self.post(self.online), dict(result, cached=True))
        self.assertEqual([m for m, _ in self.calls], ['GET', 'GET', 'POST'])
        self.assertEqual(self.post(self.follow)['rows'], [])
        self.assertEqual(self.post(self.preview)['revision'], self.review['revision'])

    def test_lost_reply_blocks_even_after_another_review(self):
        self.queue.extend([webshare.plan(), webshare.inventory(), httpx.ReadTimeout(fixture.TOKEN)])
        self.post(self.online, 'preview_timeout')
        self.post(self.online, 'preview_unknown')
        self.policy['limit'] += 1
        self.post(dict(self.online, revision=self.post(self.preview)['revision']), 'preview_unknown')
        self.assertEqual([m for m, _ in self.calls], ['GET', 'GET', 'POST'])

    def test_known_job_only_resumes_via_get_and_failed_result_is_cached(self):
        self.queue.extend([webshare.plan(), webshare.inventory(), webshare.job(), httpx.ReadError(fixture.TOKEN)])
        self.post(self.online, 'provider_unavailable')
        self.queue.extend([webshare.plan(), webshare.inventory(), webshare.job('failed', error=fixture.PASSWORD)])
        result = self.post(self.online)
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(self.post(self.online), dict(result, cached=True))
        self.assertEqual(sum(m == 'POST' for m, _ in self.calls), 1)
        self.assertEqual(self.post(self.follow)['rows'], [])

    def test_follow_up_independent_of_fresh_review_and_never_uses_vault(self):
        self.post(dict(action='record', policy=self.policy, decision='submitted', confirm=True,
                       item=2, revision=self.review['revision']))
        result = self.post(self.follow)
        self.assertEqual(result['rows'][0]['reason'], 'sync_required')
        self.assertEqual(result['remaining'], 1)
        self.conn.execute('UPDATE provider_account SET last_sync=?', (time.time(),))
        self.assertEqual(self.post(self.follow)['rows'][0]['state'], 'present')
        self.policy['static'].pop(1)
        row, = self.post(self.follow)['rows']
        self.assertIsNone(row['item'])
        self.assertEqual((row['state'], row['reason']), ('unknown', 'policy_entry_changed'))
        self.assertEqual(self.post(self.follow)['remaining'], 1)
        self.vault.assert_not_called()
        self.assertEqual(self.calls, [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class ProviderBrowser(unittest.TestCase):
    def test_cancel_then_approve_one_estimate_and_follow_up_separately(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.policy = ui.seed(self)
        configure(self)
        area = self.page.locator('#personal-proxies')
        requests = []
        self.page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(ui.ROUTE) else None)

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        button('Review replacements').click()
        for i in (1, 2, 4):
            area.get_by_label(f'http://11.22.33.{i}:8500').select_option('control' if i == 4 else 'fixed')
        area.get_by_role('checkbox').check()
        area.get_by_label('First day (UTC)').fill(self.policy['period_start'])
        area.get_by_label('End date, excluded (UTC)').fill(self.policy['period_end'])
        area.get_by_label('Replacement limit').fill('2')
        review = button('Review saved checks')
        with self.page.expect_response('**' + ui.ROUTE) as response:
            review.click()
        revision = response.value.json()['revision']
        estimate = button('Estimate with Webshare')
        expect(estimate).to_have_count(1)
        plan = area.get_by_label('Webshare plan ID', exact=True)
        plan.fill('9223372036854775808')
        estimate.click()
        expect(area).to_contain_text('Enter a numeric plan ID')
        plan.fill(str(webshare.PLAN))
        prompts = []

        def cancel(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        self.page.once('dialog', cancel)
        estimate.click()
        for part in (str(webshare.PLAN), webshare.IP, revision):
            self.assertIn(part, prompts[0])
        self.assertEqual(len(requests), 1)
        self.vault.assert_not_called()
        self.queue.extend([webshare.plan(), webshare.inventory(), webshare.job('validated')])
        self.page.once('dialog', lambda dialog: dialog.accept())
        estimate.click()
        expect(area).to_contain_text('One IP would be removed and one added')
        expect(estimate).to_have_count(0)
        policy = requests[0]['policy']
        selected = policy['static'].index(self.policy['static'][1]) + 1
        self.assertEqual(requests[1], dict(action='webshare-preview', policy=policy, item=selected,
                         plan_id=str(webshare.PLAN), revision=revision, confirm=True, dry_run=True))
        follow = button('Follow up on recorded requests')
        follow.click()
        expect(area).to_contain_text('No recorded submissions')
        review.click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        button('Record an existing request').first.click()
        expect(area).to_contain_text('Decision recorded locally')
        follow.click()
        expect(area).to_contain_text('Unknown 1')
        expect(area).to_contain_text('Check the clock and refresh')
        expect(area).to_contain_text('Remaining 1')
        self.assertEqual(requests[-1], dict(action='follow-up', policy=policy))
        self.assertEqual([m for m, _ in self.calls], ['GET', 'GET', 'POST'])
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, 'private-path'):
            self.assertNotIn(marker, str(requests) + area.inner_html() + str(prompts))
        self.assertNotIn(webshare.IP, str(requests))
