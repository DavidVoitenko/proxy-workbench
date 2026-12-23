"""One-time selections for overdue accounts. Only synthetic keys and stores."""
import json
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


class SelectionTests(unittest.TestCase):
    setUp = fixture.OverdueTests.setUp
    add_second = fixture.OverdueTests.add_second
    blocked_reply = fixture.OverdueTests.blocked_reply
    finish = fixture.OverdueTests.finish

    def calendar(self):
        with patch.object(self.desk, '_vault', side_effect=AssertionError('unexpected key lookup')):
            view = self.desk.handle('provider-calendar', {})
        self.account.assert_private(view)
        self.assertNotIn('sec_', json.dumps(view))
        return view

    def body(self, storage):
        view = self.calendar()
        item, = (r for r in view['items'] if r['connected'] and r['storage'] == storage)
        return dict(confirm=True, account_ids=[item['account_id']], selection_id=view['selection_id'])

    def submit(self, body):
        return self.desk.handle('provider-refresh-selected', body)

    def rejected(self, body):
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.submit(body)

    def test_select_one_of_two_stores_preserves_other_and_prevents_replay(self):
        self.add_second()
        self.now += 3601
        chosen, other = self.body('session'), self.body('system')
        self.assertNotEqual(chosen['account_ids'], other['account_ids'])
        self.assertEqual(chosen['selection_id'], other['selection_id'])
        before = self.call('status')
        entered, release = self.blocked_reply(page(row(5)))
        with patch.object(self.account.vault, 'get', side_effect=AssertionError('unselected vault')):
            try:
                batch = self.submit(chosen)
                self.assertEqual(batch['total'], 1)
                self.assertTrue(entered.wait(2))
                with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                    self.submit(chosen)
            finally:
                release.set()
            self.assertEqual(self.finish(), dict(batch, state='completed', updated=1))
        self.assertEqual(self.call('status'), before)
        self.assertEqual(self.body('session')['account_ids'], chosen['account_ids'])
        self.rejected(chosen)
        self.rejected(other)
        self.assertEqual(len(self.account.requests), 1)
        self.assertEqual(self.calendar()['batch'], dict(batch, state='completed', updated=1))

    def test_replaying_snapshot_after_exact_schedule_is_restored_is_refused(self):
        self.now += 3601
        body = self.body('system')
        self.account.pages.append(page(row(1), row(2)))
        self.submit(body)
        self.assertEqual(self.finish()['updated'], 1)
        self.desk._db['system'].execute('UPDATE provider_account SET next_sync=?', (self.now - 1,))
        self.rejected(body)
        self.assertNotEqual(body['selection_id'], self.body('system')['selection_id'])
        self.assertEqual(len(self.account.requests), 1)

    def test_invalid_manual_partial_and_missing_confirmation_never_start(self):
        self.add_second(automatic=False)
        self.now += 3601
        body = self.body('system')
        key, = body['account_ids']
        manual, = self.body('session')['account_ids']
        for ids in (None, '', key, [], [True], [{}], [key, key], [manual], [key, manual],
                    [key, '0' * 32], [KEY], [key] * 10):
            with self.subTest(ids=ids):
                self.rejected(dict(body, account_ids=ids))
        for changes in (dict(selection_id=True), dict(selection_id='0' * 64), dict(storage='system'),
                        dict(url='https://other.invalid'), dict(key=KEY)):
            self.rejected(dict(body, **changes))
        self.rejected(dict(confirm=True))
        for value in (False, None, 1, 'true'):
            with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
                self.submit(dict(body, confirm=value))
        self.assertFalse(self.account.requests)
        self.assertIsNone(self.calendar()['batch'])

    def test_changed_deadline_and_provider_pause_invalidate_the_whole_selection(self):
        self.add_second()
        self.now += 3601
        body = self.body('system')
        body['account_ids'] += self.body('session')['account_ids']
        conn = self.desk._db['system']
        conn.execute('UPDATE provider_account SET next_sync=?', (self.now - 10,))
        self.rejected(body)
        body['selection_id'] = self.calendar()['selection_id']
        conn.execute("UPDATE provider_account SET next_sync=?,failure='provider_rate'", (self.now + 7200,))
        self.rejected(body)
        self.assertFalse(self.account.requests)
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 7200)

    def test_id_survives_restart_but_confirmation_does_not_and_reconnect_gets_new_id(self):
        self.now += 3601
        first = self.body('system')
        self.desk.close()
        self.account.open_desk()
        self.desk = self.account.desk
        self.assertEqual(self.body('system')['account_ids'], first['account_ids'])
        self.rejected(first)
        self.assertFalse(self.account.requests)
        self.call('disconnect', confirm=True)
        self.account.pages.append(page(row(9)))
        preview = self.call('preview', key=KEY)
        self.call('connect', confirm=True, ticket=preview['ticket'], automatic=True)
        self.assertNotEqual(self.body('system')['account_ids'], first['account_ids'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SelectionBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_select_only_one_confirm_names_and_no_key_in_markup(self):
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
        selected = self.button(panel, 'Refresh selected accounts')
        all_due = self.button(panel, 'Refresh all overdue accounts')
        expect(selected).to_be_disabled()
        panel.get_by_role('checkbox', name='Webshare · This session').check()
        expect(selected).to_be_enabled()
        expect(all_due).to_be_disabled()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        selected.click()
        self.assertEqual(visits, [False, True])
        messages = []

        def accept(dialog):
            messages.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        with self.page.expect_response('**/api/personal/provider-refresh-selected') as reply:
            selected.click()
        self.assertEqual(reply.value.json()['total'], 1)
        self.assertIn('Webshare · This session', messages[0])
        self.assertNotIn('System password store', messages[0])
        expect(panel).to_contain_text('Updated 1')
        self.assertEqual(visits, [False, True, True])
        for marker in (KEY, NEW_KEY, 'sec_', HOST):
            self.assertNotIn(marker, panel.inner_html() + str(messages))
