"""Opt-in loopback UI test for a saved profile, with a fully mocked private transport."""
import asyncio
import os
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from tests.proxies.checks import test_personal_browser as browser


TARGET = 'https://private-site.invalid/hidden-path'
TRIAL = '**/api/personal/provider-trial'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ProviderTrialBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.area = self.page.locator('#provider-trial')
        self.called = []
        self.pending = threading.Event()

        async def respond(request):
            self.called.append(str(request.url))
            while self.pending.is_set():
                await asyncio.sleep(.01)
            return httpx.Response(200, content=b'synthetic-body')

        def client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))
        self.addCleanup(self.pending.clear)
        desk = self.desk
        for provider in ('Alpha', 'Beta'):
            lines = '\n'.join(f'http://{provider}-{i}.invalid:8123' for i in range(2))
            ticket = desk.handle('preview', dict(text=lines))['ticket']
            result = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider,
                                                note='private-note'))
            self.assertEqual(result['added'], 2)
        desk.handle('profile-save', dict(storage='session', name='Plain HTTP', target='http://other.invalid/site'))
        saved = desk.handle('profile-save', dict(storage='session', name='Health', target=TARGET))
        self.profile = personal_history.profile_id(TARGET)
        self.ids = [entry['id'] for entry in saved['items']]
        # Both providers have an earlier check at the exact same instant. This
        # makes overlap deterministic irrespective of worker completion order.
        stamp = int(time.time()) - 3600
        for entry in saved['items']:
            self.assertTrue(personal_history.record(desk._db['session'], entry['id'], entry['revision'],
                                                    TARGET, 'passed', 10, stamp, traffic_bytes=5))

    def assert_private(self, text):
        for marker in ('private-site', 'hidden-path', '.invalid', 'private-note', 'synthetic-body', *self.ids):
            self.assertNotIn(marker, text)

    def control(self, text):
        return self.button(self.area, text)

    def choose(self):
        from playwright.sync_api import expect
        self.control('Plan a comparison').click()
        profile = self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True)
        expect(profile.locator('option')).to_have_count(2)
        profile.select_option(self.profile)
        preview = self.control('Preview checks')
        self.area.get_by_role('checkbox', name='Alpha', exact=True).check()
        expect(preview).to_be_disabled()
        self.area.get_by_role('checkbox', name='Beta', exact=True).check()
        expect(preview).to_be_enabled()
        self.assert_private(self.area.inner_html())

    def preview(self):
        with self.page.expect_response(TRIAL) as reply:
            self.control('Preview checks').click()
        self.assertEqual(reply.value.request.post_data_json['action'], 'preview')
        self.assertEqual(reply.value.headers['cache-control'], 'no-store')
        self.assert_private(reply.value.text())
        self.assertFalse(self.called)
        return reply.value.json()

    def test_preview_invalidation_confirmation_results_and_matched_history(self):
        from playwright.sync_api import expect
        self.choose()
        sample = self.area.get_by_label('Distinct accesses per provider', exact=True)
        sample.fill('3')
        self.assertFalse(self.preview()['ready'])
        expect(self.area).to_contain_text('Too few eligible accesses')
        start = self.control('Start comparison')
        expect(start).to_have_count(0)
        sample.fill('2')
        self.assertTrue(self.preview()['ready'])
        expect(start).to_be_visible()
        sample.fill('1')
        expect(start).to_have_count(0)
        self.preview()
        self.control('Cancel preview').click()
        expect(start).to_have_count(0)
        self.area.get_by_label('Response body limit in bytes, optional').fill('524288')
        plan = self.preview()
        expect(self.area).to_contain_text('Planned requests · 2')
        expect(self.area).to_contain_text('Maximum response body bytes · 524,288')
        self.assertNotIn(plan['ticket'], self.area.inner_html())
        self.page.once('dialog', lambda d: d.dismiss())
        start.click()
        self.assertFalse(self.called)
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response(TRIAL) as started:
            start.click()
        self.assertEqual(started.value.request.post_data_json, dict(
            action='start', ticket=plan['ticket'], selection_digest=plan['selection_digest'], confirm=True))
        self.assert_private(started.value.text())
        expect(self.area).to_contain_text('Checks completed · 2 / 2')
        expect(self.area.locator('tbody tr')).to_have_count(2)
        self.assertEqual(self.called, [TARGET] * 2)
        with self.page.expect_response('**/api/personal/provider-report') as report:
            self.control('Compare saved checks for the shared period').click()
        self.assertEqual(report.value.request.post_data_json, dict(
            providers=['Alpha', 'Beta'], profiles=[self.profile], sample=1, matched=True))
        expect(self.area.locator('table')).to_have_count(2)
        self.assert_private(self.area.inner_html())
        self.assertEqual(self.called, [TARGET] * 2)
        self.control('Close').click()
        expect(self.area.locator('table')).to_have_count(0)
        self.control('Last comparison').click()
        expect(self.area).to_contain_text('Checks completed · 2 / 2')
        self.assertEqual(self.called, [TARGET] * 2)

    def test_stop_targets_only_the_confirmed_run(self):
        from playwright.sync_api import expect
        self.pending.set()
        self.choose()
        self.preview()
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response(TRIAL) as started:
            self.control('Start comparison').click()
        run = started.value.json()
        self.assertTrue(run['running'])
        with self.page.expect_response(lambda r: r.url.endswith('/provider-trial') and
                                       r.request.post_data_json['action'] == 'stop') as stopped:
            self.control('Stop check').click()
        self.assertEqual(stopped.value.request.post_data_json, dict(action='stop', trial_id=run['trial_id']))
        expect(self.area).to_contain_text('Checks stopped')
        self.assert_private(self.area.inner_html())
        self.assertFalse(self.desk.running)

    def test_vault_change_discards_the_preview_and_a_delayed_reply(self):
        from playwright.sync_api import expect
        self.choose()
        self.preview()
        expect(self.control('Start comparison')).to_be_visible()
        self.area.get_by_label('Response body limit in bytes, optional').fill('524288')
        expect(self.control('Start comparison')).to_have_count(0)
        pending = []
        self.page.route(TRIAL, lambda route: pending.append(route), times=1)
        with self.page.expect_request(TRIAL):
            self.control('Preview checks').click()
        self.page.evaluate("document.dispatchEvent(new Event('pwb:vault-change'))")
        with self.page.expect_response(TRIAL):
            pending[0].continue_()
        expect(self.control('Plan a comparison')).to_be_visible()
        expect(self.control('Start comparison')).to_have_count(0)
        self.assertNotIn(self.profile, self.area.inner_html())
        self.assertFalse(self.called)
