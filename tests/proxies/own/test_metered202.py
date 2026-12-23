"""Desktop replacement proposals use the owner planner and one approved dry run."""
from datetime import datetime, timezone
import json
import os
import unittest

from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.own import test_provider_ui171 as ui, test_provider_ui177 as estimates


def seed(case):
    case.policy = ui.seed(case)
    estimates.configure(case)
    events = case.conn.execute('SELECT events FROM personal_history LIMIT 1').fetchone()[0]
    stamp = json.loads(events)[-1][0]
    case.conn.execute("UPDATE personal_history SET events=replace(events,'proxy_timeout','connect_refused')")
    # The second address has the longest span, then the third, then the first.
    entries = case.policy['static'] + case.policy['controls']
    for entry, hours, status in zip(entries, (1, 3, 2, 3), ['connect_refused'] * 3 + ['passed']):
        for age in range(1, hours + 1):
            case.assertTrue(personal_history.record(case.conn, entry['id'], entry['revision'],
                                                    ui.TARGET, status, 15, stamp - age * 3600))
    return stamp


class MeteredActions(unittest.TestCase):
    post = ui.ProviderUI.post

    def test_duration_and_saved_evidence_are_bound_to_approval(self):
        ui.ProviderUI.setUp(self)
        self.policy['proposal_hours'] = 1
        self.assertEqual([r['reason'] for r in self.post(self.preview)['rows']], ['proxy_timeout'] * 3)
        self.conn.execute("UPDATE personal_history SET events=replace(events,'proxy_timeout','connect_refused')")
        plan = self.post(self.preview)
        self.assertEqual(plan['proposals'], [])
        self.assertEqual([row['reason'] for row in plan['rows']], ['duration_required'] * 3)
        self.post(dict(action='record', policy=self.policy, item=1, revision=plan['revision'],
                       decision='submitted', confirm=True), 'not_eligible')
        self.post(dict(action='record', policy=dict(self.policy, proposal_hours=2), item=1,
                       revision=plan['revision'], decision='kept', confirm=True), 'revision_conflict')
        for hours in (0, 1.5, 128, True, '1'):
            self.post(dict(action='preview', policy=dict(self.policy, proposal_hours=hours)), 'invalid_policy')
        self.assertEqual(self.post(dict(action='follow-up', policy=self.policy))['rows'], [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class MeteredBrowser(unittest.TestCase):
    def test_order_threshold_one_estimate_and_reranking_after_decisions(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser
        from tests.proxies.providers import test_provider_preview176 as webshare

        browser.PersonalBrowser.setUp(self)
        stamp = seed(self)
        area = self.page.locator('#personal-proxies')
        requests = []
        self.page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(ui.ROUTE) else None)

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        button('Review replacements').click()
        for i in range(1, 5):
            area.get_by_label(f'http://11.22.33.{i}:8500').select_option('control' if i == 4 else 'fixed')
        area.get_by_role('checkbox').check()
        area.get_by_label('First day (UTC)').fill(self.policy['period_start'])
        area.get_by_label('End date, excluded (UTC)').fill(self.policy['period_end'])
        area.get_by_label('Replacement limit').fill('2')
        hours = area.get_by_label('Minimum TCP refusal span in hours')
        review = button('Review saved checks')
        for bad in ('0', '1.5', '128'):
            hours.fill(bad)
            review.click()
            expect(hours).to_be_focused()
        self.assertEqual(requests, [])

        hours.fill('2')
        review.click()
        tables = area.locator('table')
        expect(tables).to_have_count(2)
        expect(tables.last).to_contain_text('Shorter than the requested duration')
        hours.fill('1')
        expect(tables).to_have_count(0)
        with self.page.expect_response('**' + ui.ROUTE) as response:
            review.click()
        policy = response.value.request.post_data_json['policy']
        self.assertEqual(policy['proposal_hours'], 1)
        selected = policy['static'].index(self.policy['static'][1]) + 1
        proposed = tables.first.locator('tbody tr')
        expect(proposed).to_have_count(2)
        expect(proposed.first).to_contain_text(webshare.IP)
        expect(proposed.first).to_contain_text('3:00:00')
        for at in (stamp - 10800, stamp):
            expect(proposed.first).to_contain_text(datetime.fromtimestamp(at, timezone.utc).strftime('%Y-%m-%d %H:%M:%S'))
        expect(proposed.last).to_contain_text('11.22.33.3')
        expect(tables.last).to_contain_text('No slot left')
        expect(tables.last).to_contain_text('Sustained TCP refusals')
        expect(tables.last.locator('button')).to_have_count(0)
        expect(area).to_contain_text('Remaining 2')

        area.get_by_label('Webshare plan ID', exact=True).fill(str(webshare.PLAN))
        estimate = button('Estimate with Webshare').first
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        estimate.click()
        self.vault.assert_not_called()
        self.assertEqual(self.calls, [])
        self.queue.extend([webshare.plan(), webshare.inventory(), webshare.job('validated')])
        self.page.on('dialog', lambda dialog: dialog.accept())
        estimate.click()
        expect(area).to_contain_text('One IP would be removed and one added')
        self.assertEqual(requests[-1], dict(action='webshare-preview', policy=policy, item=selected,
                         plan_id=str(webshare.PLAN), revision=response.value.json()['revision'], confirm=True, dry_run=True))
        review.click()
        button('Keep for this period').first.click()
        expect(tables.last).to_contain_text('Kept for this period')
        self.assertEqual(requests[-1]['item'], selected)
        expect(proposed.first).to_contain_text('11.22.33.3')
        expect(proposed.last).to_contain_text('11.22.33.1')
        record = button('Record an existing request')
        record.first.click()
        expect(area).to_contain_text('Remaining 1')
        expect(proposed.first).to_contain_text('11.22.33.1')
        record.click()
        expect(area).to_contain_text('Remaining 0')
        expect(area).to_contain_text('No proposals within the remaining allowance')
        expect(record).to_have_count(0)
        expect(estimate).to_have_count(0)
        hours.fill('')
        with self.page.expect_response('**' + ui.ROUTE) as ordinary:
            review.click()
        self.assertNotIn('proposal_hours', ordinary.value.request.post_data_json['policy'])
        self.assertNotIn('proposals', ordinary.value.json())
        self.assertEqual([method for method, _ in self.calls], ['GET', 'GET', 'POST'])
