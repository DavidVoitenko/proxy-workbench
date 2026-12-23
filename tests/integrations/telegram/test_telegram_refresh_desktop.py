"""Refresh a private page from saved checks, using synthetic data and a loopback Desktop."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.telegram import probe as telegram_probe, profile, receive as telegram_receive
from tests.proxies.checks import test_personal_browser as browser
from tests.workspace import test_telegram223 as mt
from tests.integrations.telegram import test_telegram235 as mixed
from tests.proxies.own import test_telegramvault209 as vault
from tests.integrations.telegram.test_telegram_profile139 import Page


def inputs(page, **paths):
    return dict(page=str(page), **dict(dict(vault=False, fresh='', source='', checks='', links=False), **paths))


def export(files, plan):
    return dict(refresh=files, select=[plan['token']], confirm=True, confirm_credentials=True)


class DesktopRefresh(unittest.TestCase):
    save = mixed.Combined.save
    tokens = mixed.Combined.tokens
    cli = mixed.Combined.cli
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        mixed.Combined.setUp(self)
        self.old = self.home / 'PRIVATE-old.html'
        mixed.Combined.check(self)
        tokens = [r['token'] for r in self.cli(*self.inputs)['rows']]
        self.cli(*self.inputs, '--select', *tokens, '--output', str(self.old), *mixed.APPROVE)
        self.original = self.old.read_bytes()
        first, second, third = json.loads(self.fresh.read_bytes())
        self.fresh.write_text(json.dumps([dict(first, latency_ms=13), dict(second, valid_until=self.now),
                                          dict(third, valid_until=self.now + 400)]))
        self.save([mt.ROW, dict(mt.OTHER, secret='789a' * 8), dict(mt.ROW, port=4444)])
        self.report = self.home / 'PRIVATE-new.json'
        mixed.Combined.check(self)
        self.enterContext(patch.object(telegram_probe, 'check', side_effect=AssertionError))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.files = inputs(self.old, fresh=str(self.fresh), source=str(self.source), checks=str(self.report))

    def preview(self):
        return self.desk.handle('telegram-preview', dict(refresh=self.files, confirm=True))

    def test_exact_page_scope_privacy_single_use_and_replacement(self):
        plan = self.preview()
        for marker in ('PRIVATE', 'owned.invalid', '192.0.2.', 'tg://', mt.SECRET.lower(), mt.OTHER['secret'], '789a' * 8):
            self.assertNotIn(marker, json.dumps(plan) + repr(self.desk._telegram_preview))
        self.assertEqual([(r['page_row'], r['file_row'], r['status']) for r in plan['rows']],
                         [(1, 2, 'stale'), (2, 1, 'current'), (3, 2, 'changed'), (4, 1, 'current')])
        self.assertEqual(plan['rows'][3]['valid_until'], self.now + 800)
        new = self.preview()
        self.assertNotEqual(new['token'], plan['token'])
        self.desk.handle('telegram-preview', dict(discard_refresh=plan['token']))
        body = export(self.files, new)
        result = self.desk.handle('telegram-export', body)
        self.assertEqual(result['count'], 2)
        self.assertIn('Recorded latency 13 ms', result['content'])
        self.assertIn('Worst latency 60 ms', result['content'])
        self.assertEqual(len(telegram_receive._parse(result['content'])), 2)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertFalse(self.desk._db)
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
            self.desk.handle('telegram-export', body)
        plan = self.preview()
        self.desk.handle('telegram-preview', dict(discard_refresh=plan['token']))
        self.assertIsNone(self.desk._telegram_preview)

    def test_reject_modified_html_unsafe_paths_and_unapproved_inputs(self):
        with patch.object(profile, '_private_source', side_effect=AssertionError):
            for bad in (dict(refresh=self.files, confirm=1), dict(refresh=self.files, confirm=True, network=True),
                        *(dict(refresh=dict(self.files, **change), confirm=True) for change in (
                            dict(page='https://invalid.invalid'), dict(page='old.html'), dict(vault=True),
                            dict(source=''), dict(links=1), dict(fresh=3), dict(extra=True)))):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('telegram-preview', bad)
        for data in (self.original + b'<img src="x">', self.original.replace(b'<script>', b'<script>throw 1;'),
                     self.original.replace(b'port=9443', b'port=9090'), b'0' * 65537):
            self.old.write_bytes(data)
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_page|telegram_files'):
                self.preview()
        self.old.write_bytes(self.original)
        if os.name == 'posix':
            self.old.chmod(0o644)
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_files'):
                self.preview()
            self.old.chmod(0o600)
        for change in (dict(confirm=1), dict(confirm_credentials=False), dict(select=[]),
                       dict(refresh=dict(self.files, fresh=str(self.source))), dict(output='bad.html')):
            body = export(self.files, self.preview())
            with patch.object(profile, '_private_source', side_effect=AssertionError):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('telegram-export', dict(body, **change))
            self.assertIsNone(self.desk._telegram_preview)

    def test_review_includes_dropped_rows_and_expires_as_one_set(self):
        render = profile._combined_page
        for change in ('review', 'old', 'fresh', 'checks', 'expires', 'source'):
            body = export(self.files, self.preview())

            def changed(*args):
                content = render(*args)
                if change == 'review':
                    monotonic.return_value += personal.PREVIEW_SECONDS
                elif change == 'expires':
                    now.return_value += 600
                else:
                    path = dict(old=self.old, fresh=self.fresh, checks=self.report, source=self.source)[change]
                    replacement = self.home / 'replacement'
                    replacement.write_bytes(path.read_bytes())
                    replacement.chmod(0o600)
                    replacement.replace(path)
                return content

            with patch.object(profile, '_combined_page', changed), patch('time.time', return_value=self.now) as now, \
                    patch('time.monotonic', return_value=time.monotonic()) as monotonic:
                with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
                    self.desk.handle('telegram-export', body)
            self.assertIsNone(self.desk._telegram_preview)

    def test_empty_and_reduced_reviews(self):
        self.fresh.write_text('[]')
        plan = self.preview()
        self.assertEqual([r['status'] for r in plan['rows']], ['removed', 'removed', 'changed', 'current'])
        result = self.desk.handle('telegram-export', export(self.files, plan))
        self.assertEqual(result['count'], 1)
        self.assertNotIn('tg://socks', result['content'])
        with patch('time.time', return_value=self.now + 800):
            plan = self.preview()
            self.assertEqual(plan['count'], 0)
            self.assertNotIn('token', plan)
            self.assertIsNone(self.desk._telegram_preview)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'requires local Chrome')
    def test_sources_review_cancel_clear_and_save_new_page(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        root = self.page.locator('#personal-proxies')
        preview = '**/api/personal/telegram-preview'
        for cancel in (True, False):
            self.button(root, 'Refresh Telegram HTML').click()
            root.get_by_label('My original Telegram HTML page').fill(str(self.old))
            root.get_by_label('Fresh JSON for SOCKS5').fill(str(self.fresh))
            root.get_by_label('Original MTProto file').fill(str(self.source))
            checks = root.get_by_label('Saved checks JSON')
            checks.fill(str(self.report))
            show = self.button(root, 'Review changes')
            expect(show).to_be_disabled()
            allow = root.get_by_label('I authorize Workbench to read')
            allow.check()
            with self.page.expect_response(preview) as response:
                show.click()
            self.assertEqual(response.value.headers['cache-control'], 'no-store')
            expect(root).to_contain_text('Included 2 of 4')
            expect(root).to_contain_text('Page row 3 · source row 2 · Excluded · credentials changed')
            for marker in ('PRIVATE', 'tg://', '192.0.2.', 'owned.invalid', mt.SECRET.lower(), mt.OTHER['secret']):
                self.assertNotIn(marker, response.value.text() + root.inner_text())
            download = self.button(root, 'Download Telegram HTML')
            expect(download).to_be_disabled()
            if cancel:
                with self.page.expect_response(preview):
                    self.button(root, 'Close').click()
                self.assertIsNone(self.server.app.personal._telegram_preview)
        own = root.get_by_label('I own the selected proxies')
        plain = root.get_by_label('Include the selected addresses')
        own.check()
        expect(download).to_be_disabled()
        plain.check()
        expect(download).to_be_enabled()
        with self.page.expect_response(preview):
            checks.fill('')
        self.assertIsNone(self.server.app.personal._telegram_preview)
        expect(download).to_have_count(0)
        checks.fill(str(self.report))
        expect(allow).not_to_be_checked()
        allow.check()
        show.click()
        expect(own).not_to_be_checked()
        expect(plain).not_to_be_checked()
        own.check()
        plain.check()
        with self.page.expect_download() as saved, self.page.expect_response('**/api/personal/telegram-export') as response:
            download.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(saved.value.suggested_filename, 'telegram-updated.html')
        saved.value.save_as(self.target)
        self.assertEqual(Page(self.target).links, Page(self.old).links[1::2])
        self.assertEqual(self.old.read_bytes(), self.original)
        expect(download).to_have_count(0)
        expect(checks).to_have_value('')


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class RefreshAccounts(unittest.TestCase):
    setUp = vault.TelegramVault.setUp
    record = vault.TelegramVault.record
    button = staticmethod(browser.PersonalBrowser.button)

    def saved_page(self):
        account = profile._Measurement(profile._endpoint('socks5://owned.invalid:1080'), 100, 200, 1,
                                       (vault.USER, vault.PASSWORD))
        old = self.root / 'PRIVATE-auth.html'
        old.write_bytes(profile._page([account]))
        old.chmod(0o600)
        return old

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'requires local Chrome')
    def test_unlock_then_refresh_from_the_encrypted_file(self):
        from playwright.sync_api import expect
        self.record(1080, delay=39.5)
        self.desk.handle('vault-lock', {})
        old = self.saved_page()
        browser.PersonalBrowser.setUp(self)
        copied = self.server.app.personal.path.with_name(file_vault.FILENAME)
        copied.write_bytes(self.vault.read_bytes())
        copied.chmod(0o600)
        root = self.page.locator('#personal-proxies')
        self.button(root, 'Encrypted file').click()
        root.get_by_label('Passphrase', exact=True).fill(vault.PHRASE)
        self.button(root, 'Unlock file').click()
        expect(self.button(root, 'Lock file')).to_be_visible()
        self.button(root, 'Refresh Telegram HTML').click()
        root.get_by_label('My original Telegram HTML page').fill(str(old))
        root.get_by_label('Use my unlocked encrypted file').check()
        expect(root.get_by_label('Fresh JSON for SOCKS5')).to_be_disabled()
        root.get_by_label('I authorize Workbench to read').check()
        with self.page.expect_response('**/api/personal/telegram-preview') as response:
            self.button(root, 'Review changes').click()
        expect(root).to_contain_text('Included · 39.5 ms')
        for marker in ('PRIVATE', 'owned.invalid', 'tg://', 'acc_'):
            self.assertNotIn(marker, root.inner_text() + response.value.text())
        root.get_by_label('I own the selected proxies').check()
        root.get_by_label('Include plaintext usernames and passwords').check()
        with self.page.expect_download() as saved:
            self.button(root, 'Download Telegram HTML').click()
        saved.value.save_as(self.output)
        self.assertEqual(Page(self.output).links, Page(old).links)
        self.assertIn('Recorded latency 39.5 ms', self.output.read_text(encoding='utf-8'))

    def test_matching_session_is_ignored_and_rotation_cancels_the_download(self):
        self.record(1080)
        self.desk._file_only = False
        self.desk._factory = lambda: None
        ticket = self.desk.handle('preview', dict(text='socks5://other:PRIVATE@owned.invalid:1080'))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='session'))
        old = self.saved_page()
        files = inputs(old, vault=True)
        request = dict(refresh=files, confirm=True)
        with patch.object(secrets.AccessStore, 'resolve', side_effect=AssertionError):
            plan = self.desk.handle('telegram-preview', request)
            self.assertNotIn('PRIVATE', json.dumps(plan))
            self.assertEqual(plan['rows'][0]['file_row'], 1)
            result = self.desk.handle('telegram-export', export(files, plan))
            self.assertIn('pass=PRIVATE', result['content'])
            plan = self.desk.handle('telegram-preview', request)
            self.desk.handle('rotate', dict(ids=[self.ids[1080]], password='PRIVATE-replaced', confirm=True))
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
                self.desk.handle('telegram-export', export(files, plan))
            changed = self.desk.handle('telegram-preview', request)
            self.assertEqual(changed['rows'][0]['status'], 'changed')
            self.assertNotIn('token', changed)
            self.desk.handle('vault-lock', {})
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_locked'):
                self.desk.handle('telegram-preview', request)
