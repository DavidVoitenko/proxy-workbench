"""Owner selection and revocation without passing a subscription token to the UI."""
import os
import socket
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_listener_device_usage as fixture


@unittest.skipIf(os.name=='nt' and sys.version_info < (3,13), 'requires private grant storage')
class GrantSelection(unittest.TestCase):
    setUp = fixture.ListenerDeviceUsage.setUp
    check = fixture.ListenerDeviceUsage.check
    issue = fixture.ListenerDeviceUsage.issue
    policy = fixture.ListenerDeviceUsage.policy

    def test_device_options_are_read_only_scoped_and_exclude_active_sessions(self):
        def choose(index=0):
            return self.desk.handle('device-options', dict(id=self.ids[index], revision=1, storage='session'))['grants']

        self.assertEqual(choose(), [])
        self.policy(1024)
        other = self.issue(self.ids[1:])
        self.store.set_policy(other, limit_bytes=None, confirm=True)
        record, = choose()
        self.assertEqual(set(record), {'id','expires_at'})
        self.assertEqual(record['id'], self.device)
        self.assertGreater(record['expires_at'], time.time())
        self.assertEqual(choose(1)[0]['id'], other)
        self.assertEqual(self.store.sessions(device_id=self.device), [])
        with self.assertRaises(personal.PersonalError):
            self.desk.handle('device-options', dict(id=self.ids[0], revision=1, storage='session', token='BAD'))
        stale = self.desk.handle('device-options', dict(id=self.ids[0], revision=2, storage='session'))
        self.assertEqual(stale, {'grants':[]})
        self.assertEqual(self.desk.handle('connect', dict(ids=self.ids[:1], device_id=self.device,
                                                          confirm=True))['listener']['device_metered'], True)
        self.assertEqual(choose(), [])
        self.desk.handle('disconnect', {})
        self.grants.revoke(self.device)
        self.assertEqual(choose(), [])
        self.assertEqual(len(choose(1)), 1)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GrantBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)
    check = fixture.ListenerDeviceUsage.check

    def test_grant_confirmation_and_revoked_port_are_visible_until_settled(self):
        from playwright.sync_api import expect
        self.desk = self.server.app.personal
        upstream = self.enterContext(socket.socket())
        upstream.bind(('127.0.0.1', 0))
        upstream.listen()
        port = upstream.getsockname()[1]
        ticket = self.desk.handle('preview', dict(text=f'http://sample:private-pass@private.invalid:{port}'))['ticket']
        item, = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Synthetic'))['items']
        self.check([item['id']])
        grants = vpn_grants.GrantStore(self.home)
        available = vpn_personal.PersonalPool(self.desk).candidates()
        selection = [{k:item[k] for k in ('id', 'revision', 'storage')}]
        issued = grants.issue(selection, available=available, confirm=True)
        grant_id, token = issued.grant['id'], issued.take()
        store = device_usage.DeviceUsageStore(self.home)
        store.set_policy(grant_id, limit_bytes=1024, confirm=True)
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        area.locator('tbody input[type=checkbox]').first.check()
        choose = area.get_by_role('checkbox', name='Use a device grant for this port', exact=True)
        start = self.button(area, 'Start private gateway')
        with self.page.expect_response('**/api/personal/device-options') as result:
            choose.check()
        self.assertNotIn(token, result.value.text())
        self.assertEqual([r['id'] for r in result.value.json()['grants']], [grant_id])
        expect(start).to_be_disabled()
        grant = area.get_by_role('combobox', name='Choose a device grant', exact=True)
        grant.select_option(value=grant_id)
        expect(start).to_be_enabled()
        self.page.once('dialog', lambda d:d.dismiss())
        start.click()
        self.assertIsNone(self.desk.listener)
        self.page.once('dialog', lambda d:d.accept())
        with self.page.expect_response('**/api/personal/connect') as connected:
            start.click()
        self.assertEqual(connected.value.request.post_data_json,
                         dict(ids=[item['id']], confirm=True, hard_limit=True, device_id=grant_id))
        self.assertNotIn(token, connected.value.text())
        expect(area).to_contain_text('Device metering is on')
        issued_port = self.desk.listener.port
        grants.revoke(grant_id)
        expect(area).to_contain_text('Device access ended.', timeout=9000)
        self.assertNotIn(str(issued_port), area.inner_text())
        self.assertNotIn(token, area.inner_html())
        self.assertNotIn('private-pass', area.inner_html())
        self.button(area, 'Stop private gateway').click()
        expect(start).to_be_visible()
        record, = store.sessions(device_id=grant_id)
        self.assertEqual(record['state'], 'settled')
        self.assertEqual(record['total_bytes'], 0)
