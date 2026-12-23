"""Offline Desktop mixed export using CLI receipts from simulated private responders."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history, profiles as personal_profiles
from proxy_workbench.integrations.telegram import probe as telegram_probe, profile as telegram_profile
from tests.proxies.checks import test_personal_browser as browser
from tests.workspace import test_telegram223 as mt
from tests.integrations.telegram import test_telegram235 as mixed
from tests.proxies.own import test_telegramdesk236 as desktop, test_telegramvault209 as vault
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


class Reports:
    cli = mt.TelegramMTProto.cli
    tokens = mt.TelegramMTProto.tokens

    def prepare(self):
        self.source = self.root / 'PRIVATE-original.json'
        self.report = self.root / 'PRIVATE-checks.json'
        mt.TelegramMTProto.save(self, [mt.ROW, mt.OTHER, dict(mt.ROW, port=9444)])
        mixed.Combined.check(self)
        self.enterContext(patch.object(telegram_probe, 'check', side_effect=AssertionError))


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class MixedDesk(Reports, unittest.TestCase):
    record = vault.TelegramVault.record
    reject = desktop.TelegramDesk.reject

    def setUp(self):
        desktop.TelegramDesk.setUp(self)
        self.prepare()
        self.files = dict(source=str(self.source), checks=str(self.report), links=False, confirm=True)

    def preview(self, **changes):
        return self.desk.handle('telegram-preview', dict(self.request, mtproto=dict(self.files, **changes)))

    def choose(self):
        preview = self.preview()
        return dict(select=[preview[k][-1]['token'] for k in ('rows', 'mtproto')],
                    confirm=True, confirm_credentials=True)

    def test_private_combination_scope_and_single_use(self):
        with patch.object(telegram_profile, '_vault_measurement', side_effect=AssertionError):
            with patch.object(telegram_profile, '_private_source', side_effect=AssertionError):
                with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                    self.preview(confirm=1)
            preview = self.preview()
            self.assertEqual([(r['file_row'], r['latency_ms']) for r in preview['mtproto']], [(2, 35), (1, 60)])
            self.assertEqual(preview['mtproto'][1]['valid_until'], self.now + 800)
            for marker in ('PRIVATE', 'owned.invalid', mt.SECRET.lower(), mt.OTHER['secret'], 'tg://', 'acc_'):
                self.assertNotIn(marker, json.dumps(preview))
            body = self.choose()
            for token in body['select']:
                self.reject(dict(body, select=[token]), 'invalid_selection')
            for key in ('confirm', 'confirm_credentials'):
                self.reject(dict(body, **{key:1}), 'confirmation_required')
        result = self.desk.handle('telegram-export', body)
        self.assertEqual((result['count'], result['filename']), (2, 'telegram-mixed.html'))
        self.assertIn('Worst latency 60 ms', result['content'])
        self.assertNotIn(mt.OTHER['secret'], result['content'])
        self.reject(body)

    def test_wrong_inputs_replacement_and_tamper(self):
        for changes in (dict(source='relative.json'), dict(checks='https://example.invalid/checks.json'),
                        dict(links=True), dict(checks=str(self.source)), dict(links=1)):
            with self.assertRaisesRegex(personal.PersonalError, 'telegram_checks'):
                self.preview(**changes)
        body = self.choose()
        self.report.write_bytes(self.report.read_bytes() + b' ')
        self.reject(body)
        data = json.loads(self.report.read_text())
        data['rows'][0]['latency_ms'] += 1
        self.report.write_text(json.dumps(data))
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_checks'):
            self.preview()

    def test_link_file_future_and_expired_measurements(self):
        link = 'tg://proxy?server=owned.invalid&port=9443&secret=' + mt.SECRET.lower()
        self.source.write_text(link + '\n')
        snapshot = telegram_profile._mtproto_source(str(self.source))
        for age in (-1, 900, 899):
            rows = [dict(file_row=1, result='response_received', checked_at=self.now - age,
                         tcp_connected=True, latency_ms=30)]
            tag = telegram_profile._checks_tag(snapshot, rows)
            self.report.write_text(json.dumps(dict(rows=rows, tag=tag)))
            with patch('time.time', return_value=self.now):
                if age != 899:
                    with self.assertRaisesRegex(personal.PersonalError, 'telegram_checks'):
                        self.preview(links=True)
                    continue
                preview = self.preview(links=True)
                tokens = [preview[k][0]['token'] for k in ('mtproto', 'rows')]
                result = self.desk.handle('telegram-export', dict(select=tokens, confirm=True,
                                                                   confirm_credentials=True))
                self.assertIn(link.replace('&', '&amp;'), result['content'])

    def test_expiry_during_render_and_source_change(self):
        render = telegram_profile._combined_page
        for mutation in ('expiry', 'source'):
            body = self.choose()

            def changed(*args):
                html = render(*args)
                if mutation == 'expiry':
                    clock.return_value = self.now + 800
                else:
                    self.source.write_bytes(self.source.read_bytes() + b' ')
                return html

            with patch('time.time', return_value=self.now) as clock, patch.object(telegram_profile, '_combined_page', changed):
                self.reject(body, 'telegram_checks' if mutation == 'source' else 'telegram_stale')
                if mutation == 'expiry':
                    self.assertEqual([row['file_row'] for row in self.preview()['mtproto']], [2])
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_checks'):
            self.preview()


@unittest.skipUnless(file_vault.supported() and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'requires encrypted file support and local Chrome')
class MixedBrowser(Reports, unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def test_download_and_decode_both_protocols(self):
        from playwright.sync_api import expect
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.now = int(time.time())
        self.prepare()
        browser.PersonalBrowser.setUp(self)
        desk = self.server.app.personal
        desk.handle('vault-create', dict(password=vault.PHRASE, confirm=True))
        ticket = desk.handle('preview', dict(text='socks5://owner:PRIVATE@phone.invalid:1080'))['ticket']
        item, = desk.handle('import', dict(ticket=ticket, storage='file'))['items']
        desk.handle('profile-save', dict(vault.SPEC, name='Synthetic', storage='file'))
        _, config, _ = personal_profiles.validate(vault.SPEC)
        with desk.lock:
            conn = desk._db['file']
            stamp = self.now - 10
            self.assertTrue(personal_history.record(conn, item['id'], 1, config['targets'][0], 'passed', 32, stamp))
            conn.execute("UPDATE personal SET status='passed', checked_at=?, latency_ms=32 WHERE id=?", (stamp, item['id']))
        root = self.page.locator('#personal-proxies')
        self.button(root, 'My proxies').click()
        root.locator('thead').get_by_label('All', exact=True).check()
        self.button(root, 'Telegram QR').click()
        self.button(root, 'Add MTProto').click()
        root.get_by_label('Original MTProto file').fill(str(self.source))
        root.get_by_label('Saved checks JSON').fill(str(self.report))
        preview = self.button(root, 'Preview both protocols')
        expect(preview).to_be_disabled()
        root.get_by_label('These are my MTProto servers').check()
        with self.page.expect_response('**/api/personal/telegram-preview') as response:
            preview.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertNotIn('PRIVATE', response.value.text())
        root.get_by_role('checkbox', name='phone.invalid').check()
        owned = root.get_by_label('I own the selected SOCKS5 accounts and MTProto servers.')
        expect(owned).to_be_disabled()
        root.get_by_role('checkbox', name='MTProto · Row 1').check()
        owned.check()
        download = self.button(root, 'Download Telegram HTML')
        expect(download).to_be_disabled()
        root.get_by_label('Include plaintext usernames, passwords and MTProto secrets').check()
        with self.page.expect_download() as saved, self.page.expect_response('**/api/personal/telegram-export') as response:
            download.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(saved.value.suggested_filename, 'telegram-mixed.html')
        output = self.root / 'phone.html'
        saved.value.save_as(output)
        links = Page(output).links
        self.assertEqual(links, ['tg://socks?server=phone.invalid&port=1080&user=owner&pass=PRIVATE',
                                 'tg://proxy?server=owned.invalid&port=9443&secret=' + mt.SECRET.lower()])
        for marker in ('PRIVATE', mt.SECRET.lower(), mt.OTHER['secret']):
            self.assertNotIn(marker, root.inner_html())
        local = self.page.context.browser.new_page(offline=True, service_workers='block')
        self.addCleanup(local.close)
        local.route('**/*', lambda route: route.continue_() if route.request.url == output.as_uri() else route.abort())
        local.goto(output.as_uri())
        self.assertEqual(local.locator('main > h2').all_text_contents(), ['SOCKS5', 'MTProto'])
        svgs = local.locator('section svg').evaluate_all('items => items.map(item => item.outerHTML)')
        self.assertEqual([web_support.decode_qr(svg) for svg in svgs], links)
