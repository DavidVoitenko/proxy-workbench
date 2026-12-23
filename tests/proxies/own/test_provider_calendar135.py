"""One private, read-only view of scheduled accounts and unsaved provider waits."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.providers.test_provider_sync_recovery import KEY, NEW_KEY, HOST, page, row
from tests.support.web_support import ServerFixture


def add_rows(desk, now):
    with desk.lock:
        conn = desk._store('session').conn
        provider_sync._setup(conn)
        conn.executemany('INSERT INTO provider_account VALUES(?,?,?,?,?,?)', [
            ('webshare', KEY, 1, now - 4000, now - 400, ''),
            ('proxycheap', NEW_KEY, 0, now - 7200, now + 8000, 'provider_rate'),
            ('proxyseller', 'private-ref', 1, 0, 0, 'private-failure'),
            ('private-label', 'other-ref', 1, now, now + 5, 'private-failure'),
        ])
        return conn


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000.25
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.desk = self.account.desk

    def calendar(self):
        with patch.object(self.desk, '_vault', side_effect=AssertionError('unexpected keyring request')):
            data = self.desk.handle('provider-calendar', {})
        text = json.dumps(data, allow_nan=False)
        self.account.assert_private(text)
        for marker in ('private-', 'sec_', 'acc_', HOST, 'invalid/', 'reference'):
            self.assertNotIn(marker, text)
        return data

    def test_multiple_stores_busy_and_missing_times_without_writes_or_network(self):
        self.account.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        conn = add_rows(self.desk, self.now)
        before = conn.total_changes
        timer = self.desk.sync.timer
        data = self.calendar()
        self.assertEqual((data['available_now'], data['overdue'], data['paused']), (3, 1, 1))
        self.assertEqual((data['next_manual_at'], data['next_sync']), (self.now, self.now - 400))
        rows = {(i['storage'], i['source']): i for i in data['items']}
        self.assertEqual(len(rows), 4)
        self.assertTrue(rows['session', 'webshare']['overdue'])
        self.assertEqual(rows['system', 'webshare']['next_sync'], self.now + 3600)
        manual = rows['session', 'proxycheap']
        self.assertIsNone(manual['next_sync'])
        self.assertEqual(manual['manual_at'], self.now + 8000)
        unknown = rows['session', 'proxyseller']
        self.assertEqual((unknown['last_sync'], unknown['next_sync'], unknown['error']), (None, None, ''))
        with patch.object(self.desk, 'worker', threading.current_thread()):
            busy = self.calendar()
            self.assertTrue(busy['busy'])
            self.assertEqual(busy['available_now'], 0)
        self.assertEqual(conn.total_changes, before)
        self.assertIs(self.desk.sync.timer, timer)
        self.assertEqual(len(self.account.requests), 1)

    def test_unsaved_preview_is_separate_from_connected_wait_and_disappears_on_expiry(self):
        self.account.connect()
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': '10800'}),
                                   httpx.Response(429, headers={'Retry-After': '7200'})])
        with self.assertRaises(personal.PersonalError):
            self.account.call('refresh')
        for _ in range(2):
            with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
                self.desk.handle('provider-preview', dict(storage='session', key=NEW_KEY))
        data = self.calendar()
        self.assertEqual((data['available_now'], data['paused'], data['overdue']), (0, 2, 0))
        self.assertIsNone(data['next_sync'])
        self.assertEqual(data['next_manual_at'], self.now + 7200)
        self.assertEqual([item['connected'] for item in data['items']], [False, True])
        self.assertEqual(set(data['items'][0]), {'source', 'storage', 'connected', 'automatic', 'last_sync',
                         'next_sync', 'manual_at', 'available_now', 'overdue', 'rate_limited_until', 'error'})
        self.now += 7200
        self.assertEqual(len(self.calendar()['items']), 1)
        self.now += 3600
        self.assertEqual(self.calendar()['available_now'], 1)
        self.assertEqual(len(self.account.requests), 2)

    def test_disconnected_account_is_not_saved_again_when_a_preview_is_paused(self):
        self.account.connect()
        self.account.pages.append(httpx.Response(429))
        with self.assertRaises(personal.PersonalError):
            self.account.call('refresh')
        self.account.call('disconnect', confirm=True)
        self.assertEqual(self.calendar()['items'], [])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.account.call('preview', key=KEY)
        item, = self.calendar()['items']
        self.assertFalse(item['connected'])
        self.assertEqual(item['manual_at'], self.now + 3600)
        self.assertEqual(len(self.account.requests), 1)
        self.desk.close()
        self.account.open_desk()
        self.desk = self.account.desk
        self.assertEqual(self.calendar()['items'], [])

    def test_pending_review_defers_only_its_store_and_keeps_ticket_usable(self):
        self.account.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        self.now += 3601
        self.account.pages.append(page(row(1)))
        ticket = self.account.call('refresh')['ticket']
        data = self.calendar()
        self.assertGreater(data['next_sync'], self.now + personal.PREVIEW_SECONDS - 2)
        self.assertEqual(data['overdue'], 0)
        self.assertEqual(self.account.call('apply', ticket=ticket, confirm=True)['count'], 1)
        self.assertEqual(len(self.account.requests), 2)

    def test_reopening_system_index_never_loads_its_vault_or_starts_a_timer(self):
        self.account.connect()
        self.desk.close()
        self.desk = personal.PersonalDesk(self.account.home, system_vault_factory=lambda: self.fail('keyring'))
        self.addCleanup(self.desk.close)
        before = self.desk.path.read_bytes()
        self.assertEqual(self.calendar()['items'][0]['storage'], 'system')
        self.assertTrue(self.desk.path.read_bytes() == before)
        self.assertFalse(self.desk._db)
        self.assertIsNone(self.desk.sync.timer)


class CalendarHTTP(unittest.TestCase):
    def test_authenticated_empty_body_and_no_local_initialization(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = ServerFixture(home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: self.fail('unexpected vault access')
        route = '/api/personal/provider-calendar'
        self.assertEqual(server.client.post(route, json={}, headers={'X-Workbench-Token': ''}).status_code, 403)
        for bad in (dict(key=KEY), dict(source='webshare'), dict(storage='session')):
            response = server.client.post(route, json=bad)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn(KEY, response.text)
        result = server.client.post(route, json={})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        self.assertEqual(result.json()['items'], [])
        self.assertFalse(desk.path.exists())
        self.assertFalse(desk._db)
        # The encrypted file must remain unopened, even if unreadable.
        desk.path.with_name(personal.file_vault.FILENAME).write_bytes(b'private-locked')
        locked = server.client.post(route, json={}).json()
        self.assertTrue(locked['file_locked'])
        self.assertEqual(locked['items'], [])
        self.assertFalse(desk._db)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class CalendarBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_open_refresh_and_close_calendar(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        now = time.time()
        conn = add_rows(desk, now)
        panel = self.page.locator('#personal-providers')
        with self.page.expect_response('**/api/personal/provider-calendar') as reply:
            self.button(panel, 'Provider refresh calendar').click()
        self.assertEqual(reply.value.request.post_data_json, {})
        table = panel.get_by_role('table')
        expect(table.locator('tbody tr')).to_have_count(3)
        expect(table).to_contain_text('Overdue')
        expect(table).to_contain_text('Unknown time')
        date = self.page.evaluate("ts => new Date(ts * 1000).toLocaleString('en')", now + 8000)
        expect(table.get_by_role('row').filter(has_text='Proxy-Cheap')).to_contain_text(date)
        self.assertNotIn(KEY, panel.inner_html())
        with desk.lock:
            conn.execute("DELETE FROM provider_account WHERE source='proxycheap'")
        self.button(panel, 'Refresh').click()
        expect(table.locator('tbody tr')).to_have_count(2)
        self.button(panel, 'Close').click()
        expect(table).to_have_count(0)
