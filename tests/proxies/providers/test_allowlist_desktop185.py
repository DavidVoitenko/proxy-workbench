"""Reconcile from the Desktop owner panel with a disposable plan and a synthetic Webshare."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist as allow, allowlist_desktop as panel
from tests.proxies.providers import test_provider_bind178 as bind, test_provider_ip175 as home


class Interrupted:
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    approve = bind.BindingTests.approve
    complete = bind.BindingTests.complete
    post = bind.BindingTests.post

    def interrupt(self, completed=True):
        def lose(request):
            if request.method == 'DELETE':
                if completed:
                    self.rows.pop(1)
                raise httpx.ReadTimeout('vendor-secret')

        self.before = lose
        result = self.complete(self.approve())
        self.before = lambda request: None
        self.assertEqual(result['state'], 'removal_unconfirmed')
        self.assertEqual((result['previous'], result['replacement']), ('42', '77'))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.requests.clear()
        self.writes.clear()
        self.addCleanup(self.assertEqual, self.writes, [])
        self.state, = self.path.parent.glob('*.home.json')
        self.pending = self.state.read_bytes()
        self.body = dict(action='reconcile', scope=self.scope, removal=result['removal'], confirm=True)

    def restart(self):
        self.service.close()
        self.service = self.server.app.home_maintenance = panel.HomeMaintenance(self.server.app.personal)
        self.addCleanup(self.service.close)


class DesktopTests(Interrupted, unittest.TestCase):
    setUp = bind.BindingTests.setUp

    def test_only_exact_move_once_after_restart(self):
        self.interrupt()
        self.restart()
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            self.assertEqual(self.post()['removal'], self.body['removal'])
        self.assertFalse(self.requests)
        result = self.post(self.body)
        self.assertEqual((result['state'], result['record'], result['remaining']), ('verified', '77', 1))
        self.assertNotIn('removal', result)
        self.assertFalse(result['running'])
        self.assertIsNone(self.service.worker)
        self.assertIsNone(self.service.preview)
        self.assertEqual(json.loads(self.state.read_bytes())['ids'], [42, 77])
        self.assertEqual(self.post(self.body)['error'], 'no_pending_removal')
        paths = [home.fixture.PLAN, home.AUTH, home.AUTH + 'whatsmyip/']
        self.assertEqual(self.requests, [('GET', p) for p in paths + [home.AUTH + '77/'] + paths])
        self.assertEqual(len(list(self.path.parent.glob('*.sync.json'))), 1)
        self.assertEqual(self.post(self.preview)['phrases'], home.RESUME.splitlines())

    def test_reject_unconfirmed_stale_busy_or_invalid_claim_before_network(self):
        self.interrupt()
        for change in (dict(confirm=False), dict(confirm=1), dict(source='webshare'), dict(apply=True),
                       dict(path='file'), dict(key='fake'), dict(interval=60)):
            self.post(dict(self.body, **change), 400)
        for key in ('removal', 'scope'):
            self.assertIn('error', self.post(dict(self.body, **{key: '0' * 64})))
        with allow._watch_lock(self.path):
            self.assertEqual(self.post(self.body)['error'], 'watch_busy')
        marker, = self.path.parent.glob('*.sync.json')
        marker.write_bytes(b'{}')
        self.assertNotIn('removal', self.post())
        self.assertEqual(self.post(self.body)['error'], 'invalid_home_state')
        self.assertFalse(self.requests)
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_lost_creation_never_offers_recovery(self):
        def lose(request):
            if request.method == 'POST':
                raise httpx.ReadError('vendor-secret')

        self.before = lose
        result = self.complete(self.approve())
        self.assertNotIn('removal', result)
        self.requests.clear()
        body = dict(action='reconcile', confirm=True, scope=self.scope, removal='0' * 64)
        self.assertEqual(self.post(body)['error'], 'no_pending_removal')
        self.assertFalse(self.requests)
        self.assertEqual(self.writes, [home.ADD])

    def test_unsettled_or_drifted_records_stay_blocked(self):
        self.interrupt(completed=False)
        self.assertEqual(self.post(self.body)['error'], 'state_changed')
        self.rows.pop(1)
        with patch.dict(self.rows[0], last_used_at=home.NOW):
            self.assertEqual(self.post(self.body)['error'], 'state_changed')
        self.current = home.OLD
        self.assertEqual(self.post(self.body)['error'], 'authorization_changed')
        self.assertEqual(self.post(self.preview)['error'], 'sync_already_claimed')
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_backoff_survives_restart(self):
        self.interrupt()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.post(self.body)['wait_seconds'], 900)
        self.restart()
        self.now += 60
        self.assertNotIn('removal', self.post())
        self.assertEqual(self.post(self.body)['wait_seconds'], 840)
        self.assertEqual(len(self.requests), 1)
        self.now += 841
        self.before = lambda request: None
        self.assertEqual(self.post(self.body)['state'], 'verified')

    def test_concurrent_revoke_interrupts_before_second_get(self):
        self.interrupt()

        def revoke(request):
            self.assertEqual(self.post(self.body)['error'], 'busy')
            self.post(dict(action='revoke', scope=self.scope, confirm=True))

        self.before = revoke
        self.assertEqual(self.post(self.body)['error'], 'revoked')
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_lost_read_and_locked_vault_on_final_get(self):
        self.interrupt()

        def timeout(request):
            raise httpx.ReadTimeout('vendor-secret')

        self.before = timeout
        self.assertEqual(self.post(self.body)['error'], 'unavailable')
        self.requests.clear()

        def lock(request):
            if len(self.requests) == 7:
                self.vault.lock()

        self.before = lock
        self.assertEqual(self.post(self.body)['error'], 'vault_unavailable')
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_disconnect_before_next_request(self):
        self.interrupt()

        def disconnect(request):
            self.server.app.personal.handle('provider-disconnect', dict(storage='system', confirm=True))

        self.before = disconnect
        self.assertEqual(self.post(self.body)['error'], 'account_unavailable')
        self.assertNotIn('removal', self.post())
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.state.read_bytes(), self.pending)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class DesktopBrowser(Interrupted, unittest.TestCase):
    def test_cancel_then_verify_without_starting_moves(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        bind.configure(self)
        self.service = self.server.app.home_maintenance
        self.scope = self.post()['scope']
        self.preview = dict(action='preview', interval=60, scope=self.scope, confirm=True)
        self.interrupt()
        self.restart()
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        verify = area.get_by_role('button', name='Verify interrupted move')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        verify.click()
        self.assertFalse(self.requests)
        self.page.once('dialog', lambda dialog: dialog.accept())
        verify.click()
        expect(area).to_contain_text('Move verified.')
        expect(area).to_contain_text('Authorization 77 · moves left 1')
        expect(verify).to_have_count(0)
        expect(area.get_by_role('button', name='Check with Webshare')).to_be_visible()
        self.assertEqual(len(self.requests), 7)
        self.assertIsNone(self.service.worker)
