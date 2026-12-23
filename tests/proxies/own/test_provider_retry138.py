"""Recover a completed batch on the real desk with synthetic provider responses."""
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_overdue136 as fixture
from tests.proxies.providers.test_provider_sync_recovery import HOST, KEY, NEW_KEY, page, row


def interrupt():
    raise httpx.ReadError(KEY)


class RetryTests(unittest.TestCase):
    setUp = fixture.OverdueTests.setUp
    add_second = fixture.OverdueTests.add_second
    blocked_reply = fixture.OverdueTests.blocked_reply
    batch = fixture.OverdueTests.batch
    finish = fixture.OverdueTests.finish
    stop = fixture.OverdueTests.stop

    def calendar(self):
        view = self.desk.handle('provider-calendar', {})
        self.account.assert_private(view)
        return view

    def request(self):
        offer = self.calendar()['retry']
        return dict(confirm=True, run=offer['run'], retry_id=offer['retry_id'])

    def retry(self, body):
        return self.desk.handle('provider-retry-failed', body)

    def test_interrupted_second_page_keeps_last_version_and_restarts_at_page_one(self):
        self.add_second()
        self.now += 3601
        before = self.account.snapshot()
        self.account.pages.extend([page(row(5)), page(row(1, password='partial'), count=2, more='next'), interrupt])
        self.batch()
        result = self.finish()
        self.assertEqual((result['updated'], result['failed']), (1, 1))
        self.assertEqual(self.account.snapshot(), before)
        view = self.calendar()
        system = next(r for r in view['items'] if r['storage'] == 'system')
        self.assertEqual(view['retry']['account_ids'], [system['account_id']])
        self.assertFalse(system['overdue'])
        request = self.request()
        self.account.pages.extend([page(row(1), count=2, more='next'), page(row(2), count=2)])
        retry = self.retry(request)
        self.assertEqual(retry['total'], 1)
        self.assertEqual(self.finish(), dict(retry, state='completed', updated=1))
        self.assertEqual(self.account.snapshot()[:2], before[:2])
        self.assertIsNone(self.calendar()['retry'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(request)
        self.assertEqual([p for _, p in self.account.requests], ['1', '1', '2', '1', '2'])

    def test_confirmed_retry_starts_fresh_even_after_a_temporary_refusal(self):
        self.now += 3601
        before = self.account.snapshot()
        self.account.pages.extend([page(row(8), count=2, more='next'), httpx.Response(503)])
        self.batch()
        self.assertEqual(self.finish()['failed'], 1)
        self.assertEqual(self.account.snapshot(), before)
        self.assertEqual(self.call('status')['sync_progress']['page'], 2)
        self.account.pages.append(page(row(1), row(2)))
        self.retry(self.request())
        self.assertEqual(self.finish()['updated'], 1)
        self.assertEqual(self.account.snapshot()[:2], before[:2])
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '1'])

    def test_review_and_rejected_key_are_not_retried(self):
        self.add_second()
        self.now += 3601
        self.account.pages.extend([page(row(6)), interrupt])
        self.batch()
        result = self.finish()
        self.assertEqual((result['review'], result['failed']), (1, 1))
        self.account.pages.append(httpx.Response(403, text=KEY))
        self.assertEqual(self.retry(self.request())['total'], 1)
        self.assertEqual(self.finish()['failed'], 1)
        self.assertIsNone(self.calendar()['retry'])
        self.assertEqual(self.desk.handle('provider-status', {'storage': 'session'})['error'], 'provider_reduced')
        self.assertEqual(self.call('status')['error'], 'provider_key')
        self.assertEqual(len(self.account.requests), 3)

    def test_429_waits_and_changed_subset_requires_new_consent(self):
        self.add_second()
        self.now += 3601
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': '7200'}), interrupt])
        self.batch()
        self.assertEqual(self.finish()['failed'], 2)
        first = self.request()
        self.assertEqual(len(self.calendar()['retry']['account_ids']), 1)
        self.now += 7199
        self.assertEqual(self.request(), first)
        self.now += 1
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(first)
        self.assertEqual(len(self.account.requests), 2)
        self.account.pages.extend([page(row(1), row(2)), page(row(5))])
        self.assertEqual(self.retry(self.request())['total'], 2)
        self.assertEqual(self.finish()['updated'], 2)

    def test_cancellation_and_duplicate_retry_while_response_pending(self):
        self.now += 3601
        self.account.pages.append(interrupt)
        self.batch()
        self.finish()
        request = self.request()
        entered, release = self.blocked_reply(httpx.Response(429, headers={'Retry-After': '9000'}))
        retry = self.retry(request)
        try:
            self.assertTrue(entered.wait(2))
            with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                self.retry(request)
            self.stop(retry['run'])
        finally:
            release.set()
        self.assertEqual(self.finish()['state'], 'cancelled')
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 9000)
        self.now += 9000
        self.assertIsNone(self.calendar()['retry'])
        self.assertEqual(len(self.account.requests), 2)

    def test_partial_body_and_second_timeout_need_fresh_consent_without_losing_saved_rows(self):
        before = self.account.snapshot()
        self.now += 3601
        self.account.pages.extend([httpx.Response(200, content=page(row(1)).content[:-1]), interrupt])
        self.batch()
        self.assertEqual(self.finish()['failed'], 1)
        first = self.request()
        self.retry(first)
        self.assertEqual(self.finish()['failed'], 1)
        self.assertNotEqual(first['retry_id'], self.request()['retry_id'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(first)
        self.call('configure', automatic=False, confirm=True)
        self.assertIsNone(self.calendar()['retry'])
        self.assertEqual(self.account.snapshot(), before)
        self.assertEqual(len(self.account.requests), 2)

    def test_selected_batch_stale_consent_and_manual_recovery(self):
        self.add_second()
        self.now += 3601
        view = self.calendar()
        selected = next(i['account_id'] for i in view['items'] if i['storage'] == 'system')
        self.account.pages.append(interrupt)
        self.desk.handle('provider-refresh-selected', dict(confirm=True, selection_id=view['selection_id'],
                                                           account_ids=[selected]))
        self.finish()
        request = self.request()
        for changes in (dict(confirm=False), dict(confirm=1), dict(run=True), dict(run=99),
                        dict(retry_id='0' * 64), dict(key=KEY), dict(url='https://invalid.invalid'),
                        dict(account_ids=[selected])):
            with self.assertRaises(personal.PersonalError):
                self.retry(dict(request, **changes))
        self.account.pages.append(page(row(1), row(2)))
        self.call('refresh')
        self.assertIsNone(self.calendar()['retry'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(request)
        self.assertEqual(len(self.account.requests), 2)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RetryBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_retry_confirmation_names_only_the_failed_account(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        desk._factory = secrets.MemoryVault
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != HOST and blocked(ip)))
        visits = []

        def respond(request):
            session = request.headers.get('authorization') == 'Token ' + NEW_KEY
            visits.append(session)
            if not session and visits.count(False) == 2:
                interrupt()
            return page(row(2 if session else 1))

        desk.sync.transport = httpx.MockTransport(respond)
        for storage, key in [('system', KEY), ('session', NEW_KEY)]:
            plan = desk.handle('provider-preview', dict(storage=storage, key=key))
            desk.handle('provider-connect', dict(storage=storage, ticket=plan['ticket'], automatic=True, confirm=True))
        with desk.lock:
            for conn in desk._db.values():
                conn.execute('UPDATE provider_account SET next_sync=?', (time.time() - 10,))
        panel = self.page.locator('#personal-providers')
        self.button(panel, 'Provider refresh calendar').click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(panel, 'Refresh all overdue accounts').click()
        retry = self.button(panel, 'Retry failed accounts')
        expect(retry).to_be_visible()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        retry.click()
        self.assertEqual(len(visits), 4)
        messages = []

        def accept(dialog):
            messages.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        with self.page.expect_response('**/api/personal/provider-retry-failed') as response:
            retry.click()
        self.assertEqual(response.value.json()['total'], 1)
        self.assertIn('Webshare · System password store', messages[0])
        self.assertNotIn('This session', messages[0])
        expect(retry).to_be_hidden()
        expect(panel).to_contain_text('Failed 0')
        expect(panel).to_contain_text('Updated 1')
        self.assertEqual(visits.count(True), 2)
        self.assertEqual(visits.count(False), 3)
        for marker in (KEY, NEW_KEY, 'sec_', HOST):
            self.assertNotIn(marker, panel.inner_html() + str(messages))
