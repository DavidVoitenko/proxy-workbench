"""Loopback Desktop with a disposable plan, memory vault and fake Webshare."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist as allow, allowlist_desktop as panel
from proxy_workbench.base import secrets
from tests.proxies.providers import test_provider_allowlist139 as base, test_provider_ip175 as home
from tests.proxies.own import test_provider_sync as account
from tests.support import web_support
from tests.support.offline_guard import offline_network


ROUTE = '/api/personal/provider-allowlist'


def configure(case):
    desk = case.server.app.personal
    provider = account.ProviderTests()
    provider.desk = desk
    provider.requests, provider.pages = [], []
    case.vault = secrets.MemoryVault()
    desk._factory = lambda: case.vault
    desk.sync.transport = httpx.MockTransport(provider.response)
    provider.connect(account.row(1))
    # Start the server and its loopback client before patching provider HTTP.
    case.enterContext(patch.object(base, 'KEY', account.TOKEN))
    case.enterContext(patch.object(home, 'KEY', account.TOKEN))
    home.HomeTests.setUp(case)
    case.enterContext(patch.object(panel, '_path', return_value=case.path))
    case.addCleanup(case.server.app.home_maintenance.close)


class BindingTests(unittest.TestCase):
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        configure(self)
        self.service = self.server.app.home_maintenance
        self.scope = self.post()['scope']
        self.preview = dict(action='preview', interval=60, scope=self.scope, confirm=True)

    def post(self, payload=None, status=200):
        result = self.server.client.post(ROUTE, json=payload or dict(action='status'))
        self.assertEqual(result.status_code, status, result.text)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        for marker in (account.TOKEN, account.PASSWORD, base.OTHER, str(self.path), 'sec_', 'vendor-secret'):
            self.assertNotIn(marker, result.text)
        return result.json()

    def approve(self):
        data = self.post(self.preview)
        self.assertEqual(data['phrases'], home.APPROVE.splitlines())
        return dict(action='apply', ticket=data['ticket'], ips=data['phrases'][0],
                    maintain=data['phrases'][1], confirm=True)

    def complete(self, body):
        self.service.preview[1].stop.wait = self.wait
        self.assertTrue(self.post(body)['started'])
        # A stable transition can include nine loopback observations. Allow
        # more time only while the simulated polling clock keeps advancing.
        worker = self.service.worker
        for _ in range(3):
            previous = len(self.sleeps)
            worker.join(timeout=5)
            if not worker.is_alive() or len(self.sleeps) == previous:
                break
        self.assertFalse(worker.is_alive())
        return self.post()

    def test_strict_scope_and_two_single_use_phrases(self):
        client = self.server.client
        self.assertEqual(client.post(ROUTE, json={}, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        self.assertEqual(client.post(ROUTE + '?path=x', json=self.preview).status_code, 400)
        for changes in (dict(path=str(self.path)), dict(key='fake'), dict(interval=True), dict(confirm=1),
                        dict(interval=59), dict(interval=86401), dict(source='webshare')):
            self.post(dict(self.preview, **changes), 400)
        self.assertFalse(self.requests)
        for change in (dict(ips='IPS ' + base.OLD), dict(maintain='yes')):
            body = self.approve()
            self.assertEqual(self.post(dict(body, **change))['error'], 'cancelled')
            self.assertEqual(self.post(body)['error'], 'review_expired')
        body = self.approve()
        self.now += 121
        self.assertEqual(self.post(body)['error'], 'review_expired')
        self.assertFalse(self.writes)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_two_confirmed_moves_and_limit(self):
        def switch():
            if len(self.sleeps) == 2:
                self.current = base.OLD

        self.after = switch
        result = self.complete(self.approve())
        self.assertEqual(result['state'], 'verified')
        self.assertEqual(result['blocked'], 'move_limit')
        self.assertEqual(result['remaining'], 0)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])
        self.assertEqual(self.sleeps, [60, 60, 60])
        self.assertEqual(self.post(self.preview)['error'], 'move_limit')

    def test_no_unknown_ip_or_price_or_changed_preview(self):
        with patch.dict(self.plan, monthly_price=10):
            self.assertEqual(self.post(self.preview)['error'], 'cost_unconfirmed')
        self.current = base.OTHER
        self.assertEqual(self.post(self.preview)['error'], 'ip_changed')
        self.current = base.NEW
        body = self.approve()
        self.current = base.OLD
        self.assertEqual(self.complete(body)['error'], 'state_changed')
        self.assertFalse(self.writes)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_revocation_during_move_survives_restart_without_key(self):
        def revoke(request):
            if request.method == 'POST':
                self.post(dict(action='revoke', scope=self.scope, confirm=True))

        self.before = revoke
        result = self.complete(self.approve())
        self.assertEqual(result['state'], 'added_no_delete')
        self.assertEqual(result['blocked'], 'revoked')
        self.assertEqual(self.writes, [home.ADD])
        self.vault.lock()
        self.assertEqual(panel.HomeMaintenance(self.server.app.personal).action(self.preview)['error'], 'revoked')

    def test_lost_reply_keeps_claim_and_redacts_error(self):
        def lost(request):
            if request.method == 'POST':
                raise httpx.ReadTimeout('vendor-secret')

        self.before = lost
        result = self.complete(self.approve())
        self.assertEqual(result['state'], 'add_unconfirmed')
        self.assertEqual(self.post(self.preview)['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD])

    def test_rate_limit_and_changed_account_stop_before_writes(self):
        self.before = lambda request: httpx.Response(429, headers={'Retry-After':'600'}) if self.sleeps else None
        self.assertEqual(self.complete(self.approve())['wait_seconds'], 600)
        self.assertEqual(panel.HomeMaintenance(self.server.app.personal).action(self.preview)['wait_seconds'], 600)
        self.now += 601
        self.before = lambda request: None
        body = self.approve()
        self.server.app.personal.handle('provider-disconnect', dict(storage='system', confirm=True))
        self.assertEqual(self.complete(body)['error'], 'account_unavailable')
        self.assertFalse(self.writes)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class BindingBrowser(unittest.TestCase):
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait

    def test_explicit_preview_start_and_revoke(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        configure(self)
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        area.get_by_label('Seconds between checks').fill('60')
        self.assertFalse(self.requests)
        area.get_by_role('button', name='Check with Webshare').click()
        start = area.get_by_role('button', name='Start approved moves')
        expect(start).to_be_disabled()
        for phrase in home.APPROVE.splitlines():
            area.get_by_label(phrase, exact=True).fill(phrase)
        start.click()
        expect(area).to_contain_text('Running every 60 s')
        self.page.once('dialog', lambda dialog: dialog.accept())
        area.get_by_role('button', name='Revoke this plan').click()
        expect(area).to_contain_text('Local approval revoked.')
        self.assertFalse(self.writes)
