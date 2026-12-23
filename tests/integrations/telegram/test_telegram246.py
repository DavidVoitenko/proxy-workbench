"""Owner's offline round trip from Workbench Telegram HTML. Synthetic inputs only."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.telegram import profile
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_telegramvault209 as vault
from tests.support.offline_guard import offline_network


LOGIN = 'DEMO+Я'
PASSWORD = 'DEMO&?#%+@'
MT = dict(server='2001:db8::1', port=443, secret='abcd' * 8)


def socks(port=1080, auth=True):
    return profile._Measurement(profile._endpoint(f'socks5://owned.invalid:{port}'), 100, 200, 4.5,
                                (LOGIN, PASSWORD) if auth else None)


def mixed():
    rows = profile._mtproto_rows(json.dumps([MT, dict(MT, port=9443, secret='0102' * 8)]).encode(), ())
    timing = dict(latency_ms=11, checked_at=150, first_check=dict(latency_ms=20, checked_at=130),
                  worst_latency_ms=20)
    return profile._combined_page([socks(), socks(1081)], [
        (dict(valid_until=250), item, dict(timing, file_row=item.number)) for item in rows.values()]).decode()


class Receive(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.page = mixed()

    def selection(self, page=None):
        page = page or self.page
        plan = self.desk.handle('telegram-read', dict(page=page))
        for marker in (LOGIN, PASSWORD, 'DEMO', MT['secret'], 'tg://', 'latency', 'checked_at'):
            self.assertNotIn(marker, json.dumps(plan) + repr(self.desk._telegram_preview))
        return dict(page=page, select=[r['token'] for r in plan['rows']], storage='session',
                    confirm=True, confirm_credentials=True)

    def test_subset_and_replay(self):
        body = self.selection()
        body['select'] = body['select'][::2]
        result = self.desk.handle('telegram-import', body)
        self.assertEqual(json.loads(result.pop('content')), [MT])
        self.assertEqual(result, dict(added=1, skipped=0, mtproto=1))
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
            self.desk.handle('telegram-import', body)
        row, = self.desk.handle('list', {})['items']
        self.assertEqual((row['status'], row['latency_ms'], row['checked_at']), ('unchecked', None, None))
        with self.desk._store('session').resolve(row['id']) as secret:
            self.assertEqual((secret.username, secret.password), (LOGIN, PASSWORD))
        current = self.selection()
        current['select'] = current['select'][:1]
        self.assertEqual(self.desk.handle('telegram-import', current), dict(added=0, skipped=1, mtproto=0))

    def test_all_sections_and_qr_source_checked_before_preview(self):
        for old, new in (('owned.invalid:1081', 'other.invalid:1081'), ('port=1080', 'port=1090'),
                         ('Open in Telegram', 'Other'), ('makeQR(section', 'makeQR(null || section'),
                         ('<script>', '<script>fetch("/unexpected");'), ('sha256-', 'sha384-'),
                         ('id="qr-2"', 'id="qr"'), ('<p>Source row', '<p><img src=x>Source row'),
                         ('&amp;secret=', '&amp;x=3&amp;secret='), ('<h2>MTProto', '<h2>SOCKS5')):
            self.assertIn(old, self.page)
            with self.assertRaisesRegex(personal.PersonalError, '^telegram_page$'):
                self.selection(self.page.replace(old, new, 1))
        for bad in (self.page + ' ', self.page[:100], 'A' * 65537, 'https://example.invalid/',
                    profile._page([socks(), socks()]).decode(),
                    profile._page([socks(i+1000) for i in range(33)]).decode()):
            with self.assertRaisesRegex(personal.PersonalError, '^telegram_page$'):
                self.selection(bad)
        self.assertIsNone(self.desk.ticket)
        self.assertFalse(self.desk._db)

    def test_change_to_unselected_row_replacement_expiry_and_strict_confirmation(self):
        for change in (dict(confirm=1), dict(confirm_credentials=False), dict(storage='system'),
                       dict(storage='file'), dict(select=[]), dict(select=[{}]),
                       dict(page=self.page.replace('0102' * 8, '0304' * 8))):
            body = self.selection()
            body['select'] = body['select'][:1]
            with self.assertRaises(personal.PersonalError):
                self.desk.handle('telegram-import', dict(body, **change))
        old = self.selection()
        self.selection()
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
            self.desk.handle('telegram-import', old)
        body = self.selection()
        with patch('time.monotonic', return_value=time.monotonic() + personal.PREVIEW_SECONDS):
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
                self.desk.handle('telegram-import', body)
        self.assertFalse(self.desk._db)

    def test_single_and_batch_pages_without_credentials_and_mtproto_only(self):
        mt, = profile._mtproto_rows(json.dumps([MT]).encode(), ()).values()
        for caption in ('', profile._mtproto_details(dict(latency_ms=30, checked_at=100))):
            page = profile._render([], [(mt.authority, mt.link, caption)], False).decode()
            result = self.desk.handle('telegram-import', dict(self.selection(page), storage=None))
            self.assertEqual(json.loads(result['content']), [MT])
            self.assertFalse(self.desk._db)
        for size in (1, 32):
            page = profile._page([socks(i + 1000, False) for i in range(size)]).decode()
            result = self.desk.handle('telegram-import', self.selection(page))
            self.assertEqual(result, dict(added=size if size == 1 else 31, skipped=int(size > 1), mtproto=0))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file support required')
    def test_vault_lock_invalidates_selection_and_file_roundtrip(self):
        self.desk.handle('vault-create', dict(password=vault.PHRASE, confirm=True))
        page = profile._page([socks()]).decode()
        old = dict(self.selection(page), storage='file')
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=vault.PHRASE))
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_page_changed'):
            self.desk.handle('telegram-import', old)
        self.desk.handle('telegram-import', dict(self.selection(page), storage='file'))
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=vault.PHRASE))
        row, = self.desk.handle('list', {})['items']
        with self.desk._store('file').resolve(row['id']) as secret:
            self.assertEqual(secret.password, PASSWORD)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'local Chrome required')
class ReceiveBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    setUp = browser.PersonalBrowser.setUp

    def test_file_picker_to_confirmed_mixed_selection(self):
        from playwright.sync_api import expect
        root = self.page.locator('#personal-proxies')
        self.button(root, 'Import Telegram HTML').click()
        with self.page.expect_response('**/api/personal/telegram-read') as pending:
            root.locator('input[type=file]').set_input_files(dict(name='private.html', mimeType='text/html',
                                                                  buffer=mixed().encode()))
        self.assertEqual(pending.value.headers['cache-control'], 'no-store')
        self.assertNotIn('DEMO', pending.value.text())
        expect(root).to_contain_text('QR code generator agree')
        root.get_by_label('SOCKS5 · owned.invalid:1081').check()
        owned = root.get_by_label('I own the selected proxies')
        allow = root.get_by_label('I approve importing')
        submit = self.button(root, 'Import selected entries')
        owned.check()
        allow.check()
        expect(submit).to_be_enabled()
        root.get_by_label('MTProto · [2001:db8::1]:443').check()
        expect(owned).not_to_be_checked()
        expect(allow).not_to_be_checked()
        owned.check()
        allow.check()
        expect(submit).to_be_disabled()
        root.get_by_label('I approve downloading').check()
        with self.page.expect_download() as saved, self.page.expect_response('**/api/personal/telegram-import') as done:
            submit.click()
        self.assertEqual(done.value.headers['cache-control'], 'no-store')
        self.assertEqual(saved.value.suggested_filename, 'telegram-mtproto.json')
        content = saved.value.path().read_bytes()
        self.assertEqual(json.loads(content), [MT])
        mt, = profile._mtproto_rows(content, ()).values()
        self.assertEqual(mt.authority, '[2001:db8::1]:443')
        expect(root).to_contain_text('SOCKS5 added 1')
        for marker in ('DEMO', MT['secret'], 'tg://', '<script>'):
            self.assertNotIn(marker, root.inner_html())
        self.button(root, 'My proxies').click()
        expect(root).to_contain_text('owned.invalid:1081')
        expect(root).not_to_contain_text('owned.invalid:1080')
