"""Private Desktop Telegram export using temporary accounts and synthetic check results."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history, profiles as personal_profiles
from proxy_workbench.integrations.telegram import profile as telegram_profile
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_telegramvault209 as fixture
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class TelegramDesk(unittest.TestCase):
    record = fixture.TelegramVault.record

    def setUp(self):
        fixture.TelegramVault.setUp(self)
        self.record(1080, 41)
        self.record(8090, 8)
        self.request = dict(ids=list(self.ids.values()), expected_accesses=[['file', 1]] * len(self.ids))

    def preview(self):
        return self.desk.handle('telegram-preview', self.request)

    def selection(self):
        return dict(select=[row['token'] for row in self.preview()['rows']], confirm=True, confirm_credentials=True)

    def reject(self, body, reason='telegram_stale'):
        with self.assertRaises(personal.PersonalError) as error:
            self.desk.handle('telegram-export', body)
        self.assertEqual(error.exception.code, reason)

    def test_only_private_latest_results_and_both_confirmations_before_resolving(self):
        for port in (1081, 1082, 1083):
            self.record(port, 1)
        self.record(1084, 2, age=900)
        with patch.object(telegram_profile, '_vault_measurement', side_effect=AssertionError):
            preview = self.preview()
            self.assertEqual([row['latency_ms'] for row in preview['rows']], [8, 41])
            for marker in ('PRIVATE', 'owned.invalid', '2001:db8', 'tg://', 'acc_', 'socks5://'):
                self.assertNotIn(marker, json.dumps(preview))
            body = self.selection()
            for field in ('confirm', 'confirm_credentials'):
                self.reject(dict(body, **{field:1}), 'confirmation_required')
                self.reject({k:v for k, v in body.items() if k != field}, 'confirmation_required')
            for invalid in ([], [None], body['select'] * 2, ['f' * 32] * 33):
                self.reject(dict(body, select=invalid), 'invalid_selection')
            self.reject(dict(body, output='private.html'), 'invalid_selection')
            self.reject(dict(body, select=['f' * 32]))
        body['select'].reverse()
        result = self.desk.handle('telegram-export', body)
        self.assertLess(result['content'].index('port=8090'), result['content'].index('port=1080'))
        self.reject(body)

    def test_single_use_deadline_replacement_lock_and_rotation(self):
        first = self.selection()
        second = self.selection()
        self.reject(first)
        with patch('time.monotonic', return_value=time.monotonic() + personal.PREVIEW_SECONDS):
            self.reject(second)
        body = self.selection()
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=fixture.PHRASE))
        self.reject(body)
        body = self.selection()
        self.desk.handle('rotate', dict(ids=[self.ids[1080]], password='synthetic only', confirm=True))
        self.reject(body)
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.preview()

    def test_atomic_when_measurement_expires_or_policy_changes_during_render(self):
        page = telegram_profile._page
        for reason in ('expired', 'denylist'):
            body = self.selection()

            def render(results):
                content = page(results)
                if reason == 'expired':
                    clock.return_value = self.now + 890
                else:
                    (self.data / 'denylist.txt').write_text('socks5://owned.invalid:1080\n')
                return content

            with patch('time.time', return_value=self.now) as clock, patch.object(telegram_profile, '_page', render):
                self.reject(body)
        self.assertEqual([row['latency_ms'] for row in self.preview()['rows']], [8])

    def test_only_chosen_rows_released_and_no_credentials_on_vault_change(self):
        body = self.selection()
        result = self.desk.handle('telegram-export', dict(body, select=body['select'][:1]))
        self.assertEqual(result['count'], 1)
        self.assertIn('port=8090', result['content'])
        self.assertNotIn('port=1080', result['content'])
        body = self.selection()
        replacement = self.data / 'replacement'
        replacement.write_bytes(self.vault.read_bytes())
        replacement.replace(self.vault)
        with patch.object(telegram_profile, '_vault_measurement', side_effect=AssertionError):
            self.reject(body, 'vault_changed')

    def test_too_long_link_or_wrong_latest_task(self):
        self.record(1084)
        self.reject(self.selection(), 'qr_too_long')
        self.record(1084, age=2, rule=dict(self.rule, contains='unrelated'))
        self.record(1080, age=2, status='timeout')
        self.assertEqual([row['latency_ms'] for row in self.preview()['rows']], [8])


@unittest.skipUnless(file_vault.supported() and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'requires encrypted file support and local Chrome')
class TelegramBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    setUp = browser.PersonalBrowser.setUp

    def test_sources_to_local_html_and_offline_qr(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        desk.handle('vault-create', dict(password=fixture.PHRASE, confirm=True))
        text = ('socks5://slow:PRIVATE1@alpha.invalid:1080\nsocks5://fast:PRIVATE2@beta.invalid:8090\n'
                'socks5://third:PRIVATE3@other.invalid:1080')
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='file'))['items']
        _, config, _ = personal_profiles.validate(fixture.SPEC)
        desk.handle('profile-save', dict(fixture.SPEC, name='Synthetic', storage='session'))
        with desk.lock:
            conn = desk._db['file']
            stamp = time.time() - 10
            for item in rows:
                if 'other.invalid' in item['proxy']:
                    continue
                delay = 5 if 'beta.invalid' in item['proxy'] else 32
                self.assertTrue(personal_history.record(conn, item['id'], 1, config['targets'][0], 'passed', delay, stamp))
                conn.execute("UPDATE personal SET status='passed', checked_at=?, latency_ms=? WHERE id=?",
                             (stamp, delay, item['id']))
            with self.assertRaisesRegex(personal.PersonalError, 'profile_not_found'):
                desk.handle('telegram-preview', dict(ids=[r['id'] for r in rows], expected_accesses=[['file', 1]] * 3))
        desk.handle('profile-save', dict(fixture.SPEC, name='Synthetic', storage='file'))
        root = self.page.locator('#personal-proxies')
        self.button(root, 'My proxies').click()
        open_preview = self.button(root, 'Telegram QR')
        expect(open_preview).to_be_disabled()
        root.locator('thead').get_by_label('All', exact=True).check()
        with self.page.expect_response('**/api/personal/telegram-preview') as pending:
            open_preview.click()
        preview = pending.value
        self.assertEqual(preview.headers['cache-control'], 'no-store')
        self.assertNotIn('PRIVATE', preview.text())
        choices = root.get_by_role('checkbox', name='check valid until')
        expect(choices).to_have_count(2)
        self.assertIn('beta.invalid', choices.first.locator('..').inner_text())
        owned = root.get_by_label('I own the selected SOCKS5 accounts.')
        credentials = root.get_by_label('Include plaintext usernames')
        download = self.button(root, 'Download Telegram HTML')
        choices.first.check()
        owned.check()
        expect(download).to_be_disabled()
        credentials.check()
        expect(download).to_be_enabled()
        choices.last.check()
        expect(owned).not_to_be_checked()
        expect(credentials).not_to_be_checked()
        owned.check()
        credentials.check()
        with self.page.expect_download() as saved, self.page.expect_response('**/api/personal/telegram-export') as pending:
            download.click()
        self.assertEqual(pending.value.headers['cache-control'], 'no-store')
        expect(download).to_have_count(0)
        self.assertNotIn('PRIVATE', root.inner_html())
        self.assertEqual(saved.value.suggested_filename, 'telegram-socks5.html')
        output = self.home / 'test.html'
        saved.value.save_as(output)
        links = Page(output).links
        self.assertEqual(links, ['tg://socks?server=beta.invalid&port=8090&user=fast&pass=PRIVATE2',
                                 'tg://socks?server=alpha.invalid&port=1080&user=slow&pass=PRIVATE1'])
        local = self.page.context.browser.new_page(offline=True, service_workers='block')
        local.route('**/*', lambda route: route.continue_() if route.request.url == output.as_uri() else route.abort())
        local.goto(output.as_uri())
        svgs = local.locator('section svg').evaluate_all('items => items.map(item => item.outerHTML)')
        self.assertEqual([web_support.decode_qr(svg) for svg in svgs], links)
        local.close()
