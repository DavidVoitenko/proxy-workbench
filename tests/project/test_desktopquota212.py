"""Recover a lost queue reply through the owner route and Desktop on loopback."""
import os
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.project import test_providerwatch211 as recovery
from tests.proxies.providers import test_webshare207 as desktop


class Recovery:
    post = desktop.Actions.post
    prepare = desktop.Actions.prepare
    select = desktop.Actions.select

    def lose(self):
        submit = self.prepare()
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('lost')])
        job = self.post(submit)
        self.assertEqual(job['state'], 'unknown')
        self.job['id'] = 2**63 - 1
        self.request = dict(action='webshare-recover', code=job['code'], confirm=True,
                            queue_key=self.action['queue_key'], plan_id=str(preview.PLAN), job_id=str(self.job['id']))
        self.calls.clear()
        self.vault.reset_mock()

    def refresh(self):
        desk = self.server.app.personal
        page = fixture.page(*(fixture.row(i, host=f'11.22.33.{92 if i == 2 else i}') for i in range(1, 5)))
        desk.sync.transport = httpx.MockTransport(lambda req: httpx.Response(200, json=page))
        with patch.object(httpx, 'Client', self.http_client):
            desk.handle('provider-refresh', dict(storage='system'))
        at = self.conn.execute('SELECT recorded_at FROM provider_replacement').fetchone()[0]
        self.after = dict(self.plan, proxy_replacements_available=1, proxy_replacements_used=9)
        self.detail = dict(self.job, plan_id=preview.PLAN, created_at=recovery.stamp(at + .000001),
                           completed_at=recovery.stamp(at + .000002))
        self.replaced = fixture.page(dict(self.pair, proxy_list_replacement=self.job['id']))
        self.vault.reset_mock()


class Actions(Recovery, unittest.TestCase):
    setUp = desktop.Actions.setUp
    start_server = desktop.Actions.start_server

    def test_require_exact_job_plan_queue_confirmation_and_fresh_connection_before_get(self):
        self.lose()
        for key in self.request:
            self.post({k: v for k, v in self.request.items() if k != key}, 'invalid_request')
        for change in (dict(confirm=1), dict(confirm=False), dict(plan_id=preview.PLAN), dict(code='wrong'),
                       dict(queue_key=1), dict(dry_run=False), dict(approval='f' * 64), dict(confirm_zero_cost=True)):
            self.post(dict(self.request, **change), 'invalid_request')
        for value in (True, 123, '0', '01', '-1', '1e3', ' 42', '1/2', str(2**63)):
            self.post(dict(self.request, job_id=value), 'invalid_request')
        self.post(self.request, 'sync_required')
        self.refresh()
        self.post(dict(self.request, plan_id=str(preview.PLAN + 1)), 'queue_conflict')
        self.post(dict(self.request, queue_key='0' * 64), 'queue_conflict')
        self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
        self.post(self.request, 'account_changed')
        self.vault.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_changed_selection_during_get_discards_result(self):
        self.lose()
        self.refresh()

        def change():
            self.conn.execute('UPDATE provider_webshare_selection SET queue_key=?', ('0' * 64,))
            return self.replaced

        self.queue.extend([self.after, self.detail, change])
        self.post(self.request, 'queue_conflict')
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)
        row = self.conn.execute('SELECT request_id, state, new_endpoint FROM provider_webshare_job').fetchone()
        self.assertEqual(tuple(row), (None, 'unknown', None))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(Recovery, unittest.TestCase):
    def test_reopen_cancel_recover_exact_id_and_read_back_without_replay(self):
        from playwright.sync_api import expect

        self.http_client = httpx.Client
        browser.PersonalBrowser.setUp(self)
        self.client = self.server.client
        desktop.configure(self)
        self.policy.update(proposal_hours=1)
        report = self.post(dict(action='preview', policy=self.policy))
        selection = dict(order=report['proposals'], policy=self.policy, plan_id=str(preview.PLAN),
                         revision=report['revision'])
        self.post(dict(action='queue-save', selection=selection))
        opened = self.post(dict(action='queue-open', entries=[]))
        self.action = dict(action='queue-estimate', queue_key=opened['queue_key'], item=2, confirm=True, dry_run=True)
        self.lose()
        self.refresh()
        self.page.reload()
        area = self.page.locator('#personal-proxies')
        area.get_by_role('button', name='Review replacements').click()
        area.get_by_role('button', name='Open saved Webshare queue').click()
        field = area.get_by_label('Completed Webshare job ID')
        verify = area.get_by_role('button', name='Verify completed job')
        expect(area).to_contain_text('Never resend this request')
        for value in ('', '0', '01', '1.2', str(2**63)):
            field.fill(value)
            expect(verify).to_be_disabled()
        field.fill(self.request['job_id'])
        prompts = []
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        verify.click()
        for key in ('code', 'plan_id', 'job_id'):
            self.assertIn(self.request[key], prompts[0])
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        self.queue.extend([self.after, self.detail, self.replaced])
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response('**' + ui.ROUTE) as reply:
            verify.click()
        self.assertEqual(reply.value.request.post_data_json, self.request)
        expect(area).to_contain_text('Webshare confirmed request ' + self.request['code'])
        expect(area).to_contain_text('Confirmed 1 of 2')
        expect(field).to_have_count(0)
        expect(area.get_by_role('button', name='Estimate next replacement')).to_have_count(0)
        self.post(self.request, 'queue_conflict')
        self.assertEqual(self.post(dict(action='follow-up', policy=self.policy))['used'], 1)
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)
        self.assertEqual(self.live, [preview.IP])
        self.assertFalse(self.queue)
