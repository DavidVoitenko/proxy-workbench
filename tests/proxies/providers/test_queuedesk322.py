"""Saved Webshare queue recovery on loopback, with synthetic records and MockTransport."""
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.project import test_desktopquota212 as submitted
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.project import test_providerwatch211 as recovery
from tests.proxies.providers import test_webshare207 as desktop


class Queue(submitted.Recovery):
    def interrupted(self):
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout(fixture.PASSWORD)])
        self.post(self.action, 'preview_timeout')
        self.calls.clear()
        self.vault.reset_mock()
        report = self.post(self.open)
        self.assertEqual((report['state'], report['next_item'], report['blocked_item']),
                         ('preview_unknown', None, self.action['item']))
        self.assertEqual(report['preview_state'], 'unknown')
        self.find = dict(self.action, action='queue-find-preview', revision=report['revision'], plan_id=report['plan_id'])
        self.check = dict(self.find, action='queue-recover-preview', job_id=str(2**63 - 1))
        self.detail = dict(self.estimate, plan_id=preview.PLAN, id=int(self.check['job_id']),
                           created_at=recovery.stamp(report['started_at'] + 0.000001))
        return report

    def lookup(self):
        self.queue.extend([self.plan, self.inventory, fixture.page(self.detail)])
        result = self.post(self.find)
        self.assertEqual((result['state'], result['job_id'], result['provider_changes']),
                         ('suggested', self.check['job_id'], 0))
        self.assertNotIn('approval', result)
        return dict(self.check, offer=result['offer'])


class Actions(Queue, unittest.TestCase):
    setUp = desktop.Actions.setUp
    start_server = desktop.Actions.start_server

    def test_second_item_survives_restart_and_get_never_creates_a_replacement(self):
        submit = self.prepare()
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        first = self.post(submit)
        self.action['item'] = 3
        self.select(3, 1)
        blocked = self.interrupted()
        self.server.close()
        self.start_server()
        self.assertEqual(self.post(self.open), blocked)
        self.assertEqual(blocked['history'][0]['code'], first['code'])
        self.assertNotEqual(blocked['revision'], self.selection['revision'])
        self.post(dict(self.check, revision=self.selection['revision']), 'queue_conflict')
        self.post(dict(self.check, job_id='102'), 'preview_conflict')
        self.post(dict(self.check, job_id='202'), 'preview_conflict')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        verify = self.lookup()
        self.assertEqual(self.post(self.open), blocked)
        self.queue.extend([self.plan, self.inventory, self.detail])
        result = self.post(verify)
        self.assertEqual((result['item'], result['state'], result['provider_changes']), (3, 'validated', 0))
        self.assertNotIn('approval', result)
        self.post(verify, 'preview_conflict')
        self.post(self.find, 'preview_conflict')
        report = self.post(self.open)
        self.assertEqual((report['next_item'], report['preview_state']), (3, 'validated'))
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 6)
        self.assertEqual(self.live, [preview.IP])
        self.assertEqual(self.post(self.preview)['remaining'], 1)
        self.queue.extend([self.plan, self.inventory])
        approval = self.post(dict(self.action, action='queue-prepare'))
        submit = dict(self.action, action='queue-submit', dry_run=False, approval=approval['approval'])
        self.post(submit, 'invalid_request')
        submit.update(confirm_zero_cost=True)
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        self.assertTrue(self.post(submit)['provider_confirmed'])
        self.post(submit, 'queue_out_of_order')
        self.assertEqual(self.post(self.open)['state'], 'completed')
        self.assertEqual(self.live, [preview.IP, self.ip])
        self.assertFalse(self.queue)

    def test_strict_payload_and_blocked_legacy_marker(self):
        self.interrupted()
        for request in [self.find, self.check]:
            for field in request:
                self.post({k: v for k, v in request.items() if k != field}, 'invalid_request')
            for change in (dict(confirm=1), dict(dry_run=False), dict(item=True), dict(plan_id=preview.PLAN),
                           dict(confirm_zero_cost=True), dict(approval='b' * 64), dict(policy=self.policy)):
                self.post(dict(request, **change), 'invalid_request')
            self.post(dict(request, plan_id='2'), 'queue_conflict')
            self.post(dict(request, item=3), 'queue_out_of_order')
        for job in ['0', '01', '-1', '123 ', str(2**63), 123, True]:
            self.post(dict(self.check, job_id=job), 'invalid_request')
        for offer in [None, {}, dict(created_at=0, proof='0' * 64, expires=1)]:
            self.post(dict(self.check, offer=offer), 'invalid_request')
        self.post(dict(self.find, job_id='123'), 'invalid_request')
        self.conn.execute('DROP TABLE provider_webshare_preview_attempt')
        self.assertNotIn('preview_state', self.post(self.open))
        self.post(self.find, 'preview_conflict')
        self.post(self.action, 'preview_unknown')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_legacy_validated_preview_is_scoped_only_after_live_binding_check(self):
        self.queue.extend([self.plan, self.inventory, self.estimate])
        self.post(self.action)
        self.conn.execute('DROP TABLE provider_webshare_preview_scope')
        self.assertNotIn('preview_state', self.post(self.open))
        self.calls.clear()
        self.queue.extend([self.plan, self.inventory])
        self.assertTrue(self.post(self.action)['cached'])
        self.assertEqual(self.post(self.open)['preview_state'], 'validated')
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 2)

    def test_standalone_estimate_for_same_review_cannot_unlock_queue(self):
        self.queue.extend([self.plan, self.inventory, self.estimate])
        self.post(dict(action='webshare-preview', plan_id=str(preview.PLAN), policy=self.policy, item=2,
                       confirm=True, dry_run=True, revision=self.selection['revision']))
        self.assertNotIn('preview_state', self.post(self.open))
        self.queue.extend([self.plan, self.inventory])
        self.post(dict(self.action, action='queue-prepare'), 'preview_required')
        self.assertFalse(self.live)

    def test_whole_second_timestamp_round_trip_and_changed_terminal_state(self):
        started = self.interrupted()['started_at']
        created = int(started) + 1
        self.detail.update(created_at=recovery.stamp(created))
        with patch.object(online.time, 'time', return_value=created + 1):
            verify = self.lookup()
            verify['offer']['created_at'] = created  # JSON.stringify in the browser
            self.queue.extend([self.plan, self.inventory, dict(self.detail, state='failed')])
            self.post(verify, 'offer_conflict')
            self.assertEqual(self.post(self.open)['state'], 'preview_unknown')
            self.queue.extend([self.plan, self.inventory, self.detail])
            self.assertEqual(self.post(verify)['state'], 'validated')

    def test_no_guess_from_changed_or_ambiguous_jobs_and_no_staging_of_unverified_ids(self):
        blocked = self.interrupted()
        for reply, error in [
            (fixture.page(), 'job_not_found'),
            (fixture.page(dict(self.detail, dry_run=False), dict(self.detail, id=1, plan_id=1)), 'job_not_found'),
            (fixture.page(self.detail, dict(self.detail, id=15)), 'job_ambiguous'),
            (fixture.page(self.detail, count=2), 'job_list_incomplete'),
            (fixture.page(self.detail, self.detail), 'job_list_incomplete'),
            (fixture.page(dict(self.detail, state='validating')), 'preview_pending'),
            (fixture.page(dict(self.detail, price=1)), 'cost_unconfirmed'),
            (httpx.ReadTimeout('lost'), 'preview_timeout'),
        ]:
            self.queue.extend([self.plan, self.inventory, reply])
            self.post(self.find, error)
            self.assertEqual(self.post(self.open), blocked)
        self.queue.extend([self.plan, self.inventory,
                           fixture.page(dict(self.detail, id=42, dry_run=False), count=2, more='https://invalid/'),
                           fixture.page(self.detail, count=2)])
        offer = self.post(self.find)['offer']
        self.assertEqual(self.calls[-2:], [('GET', '/api/v3/proxy/replace/')] * 2)
        verify = dict(self.check, offer=offer)
        self.calls.clear()
        self.post(dict(verify, job_id='123'), 'offer_conflict')
        self.post(dict(verify, offer=dict(offer, proof='0' * 64)), 'offer_conflict')
        self.post(dict(verify, offer=dict(offer, expires=int(time.time()) - 1)), 'offer_conflict')
        self.assertFalse(self.calls)
        self.queue.extend([self.plan, self.inventory, dict(self.detail, created_at=recovery.stamp(time.time()))])
        self.post(verify, 'offer_conflict')
        self.assertEqual(self.post(self.open), blocked)
        self.assertEqual(self.post(self.preview)['used'], 0)
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)

    def test_queue_replaced_during_get_cannot_adopt_result(self):
        self.interrupted()
        verify = self.lookup()

        def change():
            self.post(dict(self.save, selection=dict(self.selection, order=[3])))
            return self.detail

        self.queue.extend([self.plan, self.inventory, change])
        self.post(verify, 'queue_conflict')
        self.post(self.check, 'queue_conflict')
        self.assertEqual(tuple(self.conn.execute(
            'SELECT state,request_id FROM provider_webshare_preview').fetchone()), ('unknown', None))
        self.assertFalse(self.live)

    def test_manual_get_rejected_while_pending_and_failed_estimate_stays_failed(self):
        self.interrupted()
        self.queue.extend([self.plan, self.inventory, dict(self.detail, state='validating')])
        self.post(self.check, 'preview_pending')
        self.queue.extend([self.plan, self.inventory, dict(self.detail, state='failed', error=fixture.PASSWORD)])
        self.assertEqual(self.post(self.check)['state'], 'failed')
        self.assertEqual(self.post(self.open)['preview_state'], 'failed')
        self.queue.extend([self.plan, self.inventory])
        self.post(dict(self.action, action='queue-prepare'), 'preview_required')
        self.assertEqual(self.post(self.preview)['used'], 0)
        self.assertEqual({m for m, _ in self.calls}, {'GET'})

    def test_known_id_can_only_poll_exact_pending_calculation(self):
        self.enterContext(patch.object(online, '_POLLS', 0))
        self.queue.extend([self.plan, self.inventory, dict(self.estimate, state='validating')])
        self.post(self.action, 'preview_timeout')
        report = self.post(self.open)
        self.assertEqual(report['preview_state'], 'validating')
        poll = dict(self.action, action='queue-poll-preview', job_id=report['job_id'],
                    plan_id=report['plan_id'], revision=report['revision'])
        self.calls.clear()
        self.post(dict(poll, job_id='4'), 'preview_conflict')
        self.queue.extend([self.plan, self.inventory, self.estimate])
        self.assertEqual(self.post(poll)['state'], 'validated')
        self.post(poll, 'preview_conflict')
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 3)
        self.assertEqual(self.post(self.open)['preview_state'], 'validated')

    def test_submission_requires_sync_and_a_separate_get_after_search(self):
        self.lose()
        find = dict(self.request, action='queue-find-submission')
        del find['job_id']
        self.assertEqual(self.post(self.open)['blocked_reason'], 'sync_required')
        self.post(find, 'sync_required')
        self.post(dict(find, confirm=False), 'invalid_request')
        self.post(dict(find, job_id='1'), 'invalid_request')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        self.refresh()
        self.queue.extend([self.after, fixture.page(self.detail)])
        result = self.post(find)
        self.assertEqual(result['job_id'], self.request['job_id'])
        verify = dict(self.request, offer=result['offer'])
        self.assertEqual(self.post(self.open)['history'][0]['state'], 'unknown')
        self.assertEqual(self.post(dict(action='follow-up', policy=self.policy))['used'], 1)
        self.post(dict(verify, job_id='2'), 'offer_conflict')
        self.queue.extend([self.after, self.detail, self.replaced])
        self.assertTrue(self.post(verify)['provider_confirmed'])
        self.post(verify, 'queue_conflict')
        self.assertEqual(self.post(self.open)['history'][0]['state'], 'completed')
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 5)
        self.assertEqual(self.live, [preview.IP])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(Queue, unittest.TestCase):
    def setUp(self):
        self.http_client = httpx.Client
        browser.PersonalBrowser.setUp(self)
        self.client = self.server.client
        desktop.configure(self)
        self.policy.update(proposal_hours=1)
        self.preview = dict(action='preview', policy=self.policy)
        review = self.post(self.preview)
        selection = dict(order=review['proposals'], policy=self.policy, plan_id=str(preview.PLAN),
                         revision=review['revision'])
        self.post(dict(action='queue-save', selection=selection))
        self.open = dict(action='queue-open', entries=self.policy['static'])
        result = self.post(self.open)
        self.action = dict(action='queue-estimate', queue_key=result['queue_key'], item=2, confirm=True, dry_run=True)
        self.prompts = []
        self.area = self.page.locator('#personal-proxies')

    def click(self, name, accept=None):
        def answer(dialog):
            self.prompts.append(dialog.message)
            dialog.accept() if accept else dialog.dismiss()
        if accept is not None:
            self.page.once('dialog', answer)
        self.area.get_by_role('button', name=name, exact=True).click()

    def reopen(self):
        self.page.reload()
        self.click('Review replacements')
        self.click('Open saved Webshare queue')

    def test_interrupted_estimate_immediately_opens_the_blocked_step(self):
        from playwright.sync_api import expect

        # This tab expects a specific HTTP 400. The shared tab rejects all errors.
        tab = self.page.context.new_page()
        self.addCleanup(tab.close)
        tab.set_default_timeout(10000)
        errors = []
        tab.on('pageerror', lambda error: errors.append(type(error).__name__))
        tab.on('response', lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
        tab.goto(self.page.url)
        panel = tab.locator('#personal-proxies')
        panel.get_by_role('button', name='Review replacements').click()
        panel.get_by_role('button', name='Open saved Webshare queue').click()
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout(fixture.PASSWORD)])
        tab.once('dialog', lambda d: d.accept())
        estimate = panel.get_by_role('button', name='Estimate next replacement')
        with tab.expect_response(lambda r: r.url.endswith(ui.ROUTE) and r.status == 400) as lost:
            estimate.click()
        self.assertEqual(lost.value.json()['code'], 'preview_timeout')
        expect(panel).to_contain_text('The estimate is unconfirmed')
        expect(panel).to_contain_text('Step 1 of 2')
        expect(panel.get_by_role('button', name='Find job in Webshare')).to_be_visible()
        expect(estimate).to_have_count(0)
        self.assertEqual(errors, [(lost.value.url, 400)])
        self.assertEqual([m for m, _ in self.calls], ['GET', 'GET', 'POST'])
        self.assertFalse(self.live)

    def test_find_and_verify_estimate_then_reopen_at_balance_and_submit_once(self):
        from playwright.sync_api import expect

        self.interrupted()
        self.reopen()
        expect(self.area).to_contain_text('Step 1 of 2')
        expect(self.area).to_contain_text(preview.IP)
        expect(self.area.get_by_role('button', name='Estimate next replacement')).to_have_count(0)
        expect(self.area.get_by_role('button', name='Check included balance online')).to_have_count(0)
        field = self.area.get_by_label('Webshare estimate job ID')
        verify = self.area.get_by_role('button', name='Verify estimate')
        for value in ('0', '01', '-1', '1e3', str(2**63)):
            field.fill(value)
            expect(verify).to_be_disabled()
        self.click('Find job in Webshare', False)
        self.assertIn('GET', self.prompts[-1])
        self.assertIn(preview.IP, self.prompts[-1])
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        self.queue.extend([self.plan, self.inventory, fixture.page(self.detail)])
        self.click('Find job in Webshare', True)
        expect(field).to_have_value(self.check['job_id'])
        expect(self.area).to_contain_text('Possible match')
        self.assertEqual(self.post(self.open)['state'], 'preview_unknown')
        self.click('Verify estimate', False)
        for part in ('GET', self.check['job_id'], preview.IP, str(preview.PLAN)):
            self.assertIn(part, self.prompts[-1])
        self.assertEqual(len(self.calls), 3)
        self.queue.extend([self.plan, self.inventory, self.detail])
        with self.page.expect_response('**' + ui.ROUTE) as reply:
            self.click('Verify estimate', True)
        request = reply.value.request.post_data_json
        self.assertIn('offer', request)
        self.assertEqual({k:v for k,v in request.items() if k != 'offer'}, self.check)
        expect(self.area).to_contain_text('One IP would be removed and one added')
        expect(field).to_have_count(0)
        self.reopen()
        expect(self.area.get_by_role('button', name='Check included balance online')).to_be_visible()
        expect(self.area.get_by_role('button', name='Replace this IP permanently')).to_have_count(0)
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 6)
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory])
        self.click('Check included balance online')
        expect(self.area.get_by_role('button', name='Replace this IP permanently')).to_be_disabled()
        self.area.get_by_role('checkbox').check()
        self.click('Replace this IP permanently', False)
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        self.click('Replace this IP permanently', True)
        expect(self.area).to_contain_text('Confirmed 1 of 2')
        expect(self.area).to_contain_text('Step 2 of 2')
        self.assertEqual(self.live, [preview.IP])
        self.assertFalse(self.queue)
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, 'private-path'):
            self.assertNotIn(marker, str(self.prompts) + self.area.inner_html())

    def test_submission_search_only_after_sync_rechecks_details_and_stops_on_stale_review(self):
        from playwright.sync_api import expect

        self.lose()
        self.reopen()
        expect(self.area).to_contain_text('Refresh the original account')
        expect(self.area.get_by_role('button', name='Find job in Webshare')).to_have_count(0)
        self.refresh()
        self.reopen()
        self.click('Find job in Webshare', False)
        for part in ('GET', self.request['code'], str(preview.PLAN)):
            self.assertIn(part, self.prompts[-1])
        self.assertFalse(self.calls)
        self.queue.extend([self.after, fixture.page(self.detail)])
        self.click('Find job in Webshare', True)
        expect(self.area.get_by_label('Completed Webshare job ID')).to_have_value(self.request['job_id'])
        self.click('Verify completed job', False)
        self.assertEqual(len(self.calls), 2)
        self.queue.extend([self.after, self.detail, self.replaced])
        self.click('Verify completed job', True)
        expect(self.area).to_contain_text('Webshare confirmed request ' + self.request['code'])
        self.reopen()
        expect(self.area).to_contain_text('Confirmed 1 of 2')
        expect(self.area.get_by_role('button', name='Estimate next replacement')).to_have_count(0)
        expect(self.area.get_by_role('button', name='Verify completed job')).to_have_count(0)
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 5)
        self.assertEqual(self.live, [preview.IP])
