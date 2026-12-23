"""Race the overdue action against the actual sync entry points on synthetic data."""
import os
import sqlite3
from contextlib import closing
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.proxies.providers.test_provider_sync_recovery import KEY, NEW_KEY, page, row


class OverdueTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000.25
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.desk = self.account.desk
        self.call = self.account.call
        self.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        self.account.requests.clear()

    def add_second(self, automatic=True):
        self.account.pages.append(page(row(5)))
        ticket = self.desk.handle('provider-preview', dict(storage='session', key=NEW_KEY))['ticket']
        self.desk.handle('provider-connect', dict(storage='session', ticket=ticket,
                                                   automatic=automatic, confirm=True))
        self.account.requests.clear()

    def batch(self):
        return self.desk.handle('provider-refresh-overdue', dict(confirm=True))

    def stop(self, run):
        return self.desk.handle('provider-cancel-overdue', dict(run=run))

    def finish(self):
        timeout = time.monotonic() + 4
        while time.monotonic() < timeout:
            data = self.desk.handle('provider-calendar', {})
            if data['batch']['state'] not in ('running', 'cancelling'):
                self.assertFalse(data['busy'])
                self.account.assert_private(data)
                return data['batch']
            time.sleep(.005)
        self.fail('batch did not end')

    def blocked_reply(self, response):
        entered, release = threading.Event(), threading.Event()

        def wait():
            entered.set()
            if not release.wait(5):
                raise AssertionError('missing release')
            return response

        self.account.pages.append(wait)
        self.addCleanup(release.set)
        return entered, release

    def test_batch_owns_timer_and_blocks_manual_and_duplicate_refreshes(self):
        self.add_second()
        self.now += 3601
        entered, release = self.blocked_reply(page(row(5)))
        self.account.pages.append(page(row(1), row(2)))
        batch = self.batch()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(batch['total'], 2)
            self.assertIsNone(self.desk.sync.timer)
            self.assertIsNone(self.desk.sync._fetch('system', None, scheduled=True))
            for action in (self.batch, lambda: self.call('refresh'),
                           lambda: self.call('configure', confirm=True, automatic=False),
                           lambda: self.call('preview', key=NEW_KEY)):
                with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                    action()
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.stop(batch['run'] + 1)
            self.assertEqual(len(self.account.requests), 1)
        finally:
            release.set()
        result = self.finish()
        self.assertEqual(result, dict(batch, state='completed', updated=2))
        self.assertIsNotNone(self.desk.sync.timer)
        self.assertEqual(self.batch()['total'], 0)
        self.assertEqual(len(self.account.requests), 2)

    def test_cancellation_keeps_429_and_skips_remaining_accounts(self):
        self.add_second()
        self.now += 3601
        entered, release = self.blocked_reply(httpx.Response(429, headers={'Retry-After': '10800'}))
        batch = self.batch()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.stop(batch['run'])['state'], 'cancelling')
        finally:
            release.set()
        self.assertEqual(self.finish(), dict(batch, state='cancelled', failed=1, skipped=1))
        status = self.desk.handle('provider-status', dict(storage='session'))
        self.assertEqual(status['rate_limited_until'], self.now + 10800)
        self.assertEqual(len(self.account.requests), 1)

    def test_cancelled_response_cannot_apply_or_fetch_another_page(self):
        before = self.account.snapshot()
        self.now += 3601
        entered, release = self.blocked_reply(page(row(1, password='changed'), count=2, more='next'))
        batch = self.batch()
        try:
            self.assertTrue(entered.wait(2))
            self.stop(batch['run'])
        finally:
            release.set()
        self.assertEqual(self.finish(), dict(batch, state='cancelled', skipped=1))
        self.assertEqual(self.account.snapshot(), before)
        self.assertEqual(self.call('status')['next_sync'], self.now + 3600)
        self.assertIsNone(self.desk.sync._fetch('system', None, scheduled=True))
        self.assertEqual(len(self.account.requests), 1)

    def test_missing_id_requires_its_own_review_even_if_total_is_unchanged(self):
        before = self.account.snapshot()
        self.now += 3601
        self.account.pages.extend([page(row(1), row(3)), page(row(1), row(3))])
        batch = self.batch()
        self.assertEqual(self.finish(), dict(batch, state='completed', review=1))
        self.assertEqual(self.account.snapshot(), before)
        decision = self.call('refresh')
        self.assertTrue(decision['review'])
        self.assertEqual(self.account.snapshot(), before)
        self.call('apply', ticket=decision['ticket'], confirm=True)
        self.assertEqual(len(self.account.requests), 2)

    def test_no_custom_targets_manual_entries_or_early_retries(self):
        self.add_second(automatic=False)
        for body in ({}, {'confirm': 1}, {'confirm': True, 'source': 'webshare'},
                     {'confirm': True, 'key': KEY}, {'confirm': True, 'url': 'https://other.invalid'}):
            with self.assertRaises(personal.PersonalError):
                self.desk.handle('provider-refresh-overdue', body)
        self.now += 3600
        self.assertEqual(self.batch()['total'], 0)
        self.now += .25
        self.account.pages.append(httpx.Response(429, headers={'Retry-After': '7200'}))
        self.assertEqual(self.batch()['total'], 1)
        self.assertEqual(self.finish()['failed'], 1)
        self.now += 7199
        self.assertEqual(self.batch()['total'], 0)
        self.assertEqual(len(self.account.requests), 1)

    def test_locked_vault_and_open_review_do_not_trigger_requests(self):
        self.now += 3601
        self.account.pages.append(page(row(1)))
        ticket = self.call('refresh')['ticket']
        self.assertEqual(self.batch()['total'], 0)
        self.call('apply', ticket=ticket, confirm=True)
        self.now += 3601
        self.account.vault.lock()
        self.addCleanup(self.account.vault.unlock)
        self.assertEqual(self.batch()['total'], 1)
        self.assertEqual(self.finish()['failed'], 1)
        self.assertEqual(len(self.account.requests), 1)

    def test_clock_rollback_before_second_account_skips_it(self):
        self.add_second()
        self.now += 3601
        entered, release = self.blocked_reply(page(row(5)))
        batch = self.batch()
        try:
            self.assertTrue(entered.wait(2))
            self.now -= 120
        finally:
            release.set()
        self.assertEqual(self.finish(), dict(batch, state='completed', updated=1, skipped=1))
        self.assertEqual(len(self.account.requests), 1)

    def test_another_writer_can_extend_the_wait_during_a_request(self):
        self.now += 3601
        entered, release = self.blocked_reply(page(row(1), row(2)))
        self.batch()
        try:
            self.assertTrue(entered.wait(2))
            with closing(sqlite3.connect(self.desk.path)) as writer, writer:
                writer.execute("UPDATE provider_account SET failure='provider_rate', next_sync=?",
                               (self.now + 18000,))
        finally:
            release.set()
        self.assertEqual(self.finish()['failed'], 1)
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 18000)
        self.assertEqual(self.batch()['total'], 0)
        self.assertEqual(len(self.account.requests), 1)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class OverdueBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_confirm_progress_and_stop_over_loopback(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != fixture.HOST and blocked(ip)))
        requests = []
        entered, release = threading.Event(), threading.Event()

        def respond(request):
            requests.append(request.url.host)
            if len(requests) == 3:
                entered.set()
                release.wait(10)
            return page(row(1))

        desk.sync.transport = httpx.MockTransport(respond)
        plan = desk.handle('provider-preview', dict(storage='session', key=KEY))
        desk.handle('provider-connect', dict(storage='session', ticket=plan['ticket'], automatic=True, confirm=True))
        panel = self.page.locator('#personal-providers')
        start = self.button(panel, 'Refresh all overdue accounts')

        def overdue():
            with desk.lock:
                desk._db['session'].execute('UPDATE provider_account SET next_sync=?', (time.time() - 10,))

        overdue()
        self.button(panel, 'Provider refresh calendar').click()
        expect(start).to_be_enabled()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertEqual(len(requests), 1)
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_response('**/api/personal/provider-refresh-overdue') as reply:
            start.click()
        self.assertEqual(reply.value.request.post_data_json, {'confirm': True})
        expect(panel).to_contain_text('Updated 1')
        expect(start).to_be_disabled()
        overdue()
        self.button(panel, 'Refresh').click()
        expect(start).to_be_enabled()
        self.page.once('dialog', lambda dialog: dialog.accept())
        try:
            start.click()
            self.assertTrue(entered.wait(3))
            with self.page.expect_response('**/api/personal/provider-cancel-overdue') as reply:
                self.button(panel, 'Stop batch refresh').click()
            self.assertEqual(reply.value.request.post_data_json, {'run': 2})
        finally:
            release.set()
        expect(panel).to_contain_text('Stopped')
        expect(panel).to_contain_text('Skipped 1')
        self.assertEqual(requests, ['proxy.webshare.io'] * 3)
        self.assertNotIn(KEY, panel.inner_html())
