"""Recover a single CLI reservation from Desktop on loopback with a synthetic provider."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_archive182 as archive
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.project import test_providerwatch211 as recovery
from tests.proxies.providers import test_webshare207 as desktop
from tests.support.offline_guard import offline_network


class Reservation:
    post = desktop.Actions.post
    select = desktop.Actions.select

    def cli(self, *args, error=None):
        output = StringIO()
        with redirect_stdout(output):
            rc = __main__.main(['provider-replacement', '--data', str(self.home), *args])
        value = json.loads(output.getvalue())
        self.assertEqual(value.get('error'), error)
        self.assertEqual(rc, 2 if error else 0)
        return value

    def lose(self, *, queued=False):
        self.http_client = httpx.Client
        self.client = self.server.client
        desktop.configure(self)
        self.select(2, 1)
        self.policy.update(proposal_hours=1)
        path = self.home / 'policy.json'
        path.write_text(json.dumps(self.policy), encoding='utf-8')
        args = ['--policy', str(path)]
        review = self.cli(*args)
        args.extend(['--plan-id', str(preview.PLAN), '--item', '2', '--revision', review['revision']])
        if queued:
            args.extend(['--webshare-queue', '2'])
        self.queue.extend([self.plan, self.inventory, self.estimate, self.plan, self.inventory])
        self.cli(*args, '--webshare-preview')
        approval = self.cli(*args, '--webshare-prepare')['approval']
        self.queue.extend([self.plan, self.inventory, httpx.ReadError('interrupted')])
        job = self.cli(*args, '--webshare-submit', approval, *(['--confirm-zero-cost'] if queued else []),
                       error='submission_unknown')
        self.request = dict(action='webshare-recover-single', code=job['code'], confirm=True,
                            plan_id=str(preview.PLAN), job_id=str(2**63 - 1))
        self.archive = dict(action='archive', **archive.period(self.policy))
        self.calls.clear()
        self.vault.reset_mock()
        self.assertEqual(self.live, [preview.IP])
        self.job['id'] = int(self.request['job_id'])
        at = self.conn.execute('SELECT recorded_at FROM provider_replacement').fetchone()[0]
        self.after = dict(self.plan, proxy_replacements_available=0, proxy_replacements_used=10)
        self.detail = dict(self.job, plan_id=preview.PLAN, created_at=recovery.stamp(at + .000001),
                           completed_at=recovery.stamp(at + .000002))
        self.pair.update(proxy_list_replacement=self.job['id'])

    def sync(self, tab=None):
        desk = self.server.app.personal
        page = fixture.page(*(fixture.row(i, host=f'11.22.33.{92 if i == 2 else i}') for i in range(1, 5)))
        desk.sync.transport = httpx.MockTransport(lambda req: httpx.Response(200, json=page))
        with patch.object(httpx, 'Client', self.http_client):
            if tab is None:
                desk.handle('provider-refresh', dict(storage='system'))
            else:
                panel = tab.locator('#personal-providers')
                panel.get_by_role('button', name='Providers · Webshare').click()
                panel.locator('select:has(option[value=system])').select_option('system')
                with tab.expect_response('**/api/personal/provider-refresh') as reply:
                    panel.get_by_role('button', name='Refresh Webshare', exact=True).click()
                self.assertEqual(reply.value.status, 200)
        self.vault.reset_mock()

    def unresolved(self):
        row, = self.conn.execute('SELECT request_id,state,new_endpoint FROM provider_webshare_job')
        self.assertEqual(tuple(row), (None, 'unknown', None))
        self.assertEqual(self.post(self.archive)['used'], 1)
        self.assertEqual(self.live, [preview.IP])


class Actions(Reservation, unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.http_client = httpx.Client
        desktop.Actions.start_server(self)
        self.addCleanup(self.server.close)

    def test_strict_payload_original_plan_fresh_sync_and_owner_before_any_get(self):
        self.lose()
        self.assertNotIn('single_plan_id', self.post(self.archive)['rows'][0])
        for key in self.request:
            self.post({k: v for k, v in self.request.items() if k != key}, 'invalid_request')
        for change in (dict(confirm=1), dict(confirm=False), dict(code='wrong'), dict(queue_key='0' * 64),
                       dict(approval='f' * 64), dict(confirm_zero_cost=True), dict(plan_id=preview.PLAN),
                       dict(job_id='01'), dict(job_id=2), dict(job_id=str(2**63))):
            self.post(dict(self.request, **change), 'invalid_request')
        self.post(self.request, 'sync_required')
        self.sync()
        self.assertNotIn('single_plan_id', self.cli('--archive', *archive.period(self.policy).values())['rows'][0])
        self.post(dict(self.request, plan_id='2'), 'queue_conflict')
        self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
        self.assertNotIn('single_plan_id', self.post(self.archive)['rows'][0])
        self.post(self.request, 'account_changed')
        self.unresolved()
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_single_item_cli_queue_cannot_be_recovered_as_standalone(self):
        self.lose(queued=True)
        self.sync()
        self.assertNotIn('single_plan_id', self.post(self.archive)['rows'][0])
        self.post(self.request, 'queue_conflict')
        self.unresolved()
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_owner_changed_during_verification(self):
        self.lose()
        self.sync()

        def reconnect():
            self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
            return fixture.page(self.pair)

        self.queue.extend([self.after, self.detail, reconnect])
        self.post(self.request, 'account_changed')
        self.unresolved()
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(Reservation, unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_sync_archive_cancel_port_conflict_confirm_and_reopen(self):
        from playwright.sync_api import expect

        self.lose()
        # The shared page rejects all HTTP errors. This tab expects a specific
        # 400 on the same loopback-only browser context.
        tab = self.page.context.new_page()
        self.addCleanup(tab.close)
        tab.set_default_timeout(10000)
        failures = []
        tab.on('pageerror', lambda error: failures.append(type(error).__name__))
        tab.on('response', lambda r: failures.append((r.url, r.status)) if r.status >= 400 else None)
        tab.goto(self.page.url)
        self.sync(tab)
        area = tab.locator('#personal-proxies')
        code = self.request['code']

        def open_history():
            area.get_by_role('button', name='Review replacements').click()
            area.get_by_role('button', name='Request history').click()
            area.get_by_role('button', name='Check saved list').click()
            expect(area).to_contain_text(code)
            expect(area).to_contain_text('Used 1 · Remaining 1')

        open_history()
        expect(area).to_contain_text('Never resend this request')
        expect(area).not_to_contain_text('11.22.')
        field = area.get_by_label('Completed Webshare job ID')
        verify = area.get_by_role('button', name='Verify completed job')
        field.fill(str(2**63))
        expect(verify).to_be_disabled()
        field.fill(self.request['job_id'])
        prompts = []
        tab.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        verify.click()
        for key in ('code', 'plan_id', 'job_id'):
            self.assertIn(self.request[key], prompts[0])
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        tab.on('dialog', lambda d: d.accept())
        self.queue.extend([self.after, self.detail, fixture.page(dict(self.pair, replaced_with_port=8501))])
        with tab.expect_response('**' + ui.ROUTE) as failed:
            verify.click()
        self.assertEqual(failed.value.json()['code'], 'replacement_unverified')
        expect(area).to_contain_text('could not be verified')
        expect(area.get_by_role('button', name='Find synced entry')).to_have_count(0)
        self.unresolved()
        self.queue.extend([self.after, self.detail, fixture.page(self.pair)])
        with tab.expect_response('**' + ui.ROUTE) as result:
            verify.click()
        self.assertEqual(result.value.request.post_data_json, self.request)
        expect(area).to_contain_text('Webshare confirmed request ' + code)
        expect(field).to_have_count(0)
        tab.reload()
        open_history()
        expect(area).to_contain_text('Webshare · completed')
        expect(verify).to_have_count(0)
        area.get_by_role('button', name='Find synced entry').click()
        expect(area).to_contain_text('Webshare confirmed this IP and port')
        self.assertEqual(failures, [(failed.value.url, 400)])
        self.post(self.request, 'queue_conflict')
        self.assertTrue(self.cli('--webshare-status', code)['provider_confirmed'])
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 6)
        self.assertEqual(self.live, [preview.IP])
        self.assertFalse(self.queue)
