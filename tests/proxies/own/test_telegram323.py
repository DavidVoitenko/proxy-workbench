"""Private source files to Telegram links, with no external DNS or Telegram account."""
import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.telegram import (
    files as telegram_files, probe as telegram_probe, profile as telegram_profile,
)
from tests.proxies.checks import test_personal_browser as browser
from tests.integrations.telegram import test_socks231 as loopback, test_telegram235 as fixture
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


def inputs(**paths):
    return dict(files=dict(dict(fresh='', socks_links='', source='', checks='', links=False), **paths), confirm=True)


class FileSelection(unittest.TestCase):
    cli = fixture.Combined.cli
    tokens = fixture.Combined.tokens
    save = fixture.Combined.save

    def setUp(self):
        fixture.Combined.setUp(self)
        fixture.Combined.check(self)
        self.enterContext(patch.object(telegram_probe, 'check', side_effect=AssertionError))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.paths = dict(fresh=str(self.fresh), source=str(self.source), checks=str(self.report))

    def preview(self, **paths):
        return self.desk.handle('telegram-preview', inputs(**paths))

    def request(self, **paths):
        result = self.preview(**paths)
        return dict(select=[r['token'] for r in result['rows'] + result['mtproto']],
                    confirm=True, confirm_credentials=True)

    def test_locked_separate_or_mixed_export_and_roundtrip_without_storage(self):
        for kind, fields, ports in (('socks5', ['fresh'], [1080, 1080]), ('mtproto', ['source', 'checks'], [443, 9443]),
                                    ('mixed', list(self.paths), [1080, 1080, 443, 9443])):
            request = self.request(**{k:self.paths[k] for k in fields})
            request['select'].reverse()
            result = self.desk.handle('telegram-export', request)
            self.assertEqual(result['filename'], f'telegram-{kind}.html')
            self.assertEqual(result['count'], len(ports))
            with self.assertRaises(personal.PersonalError):
                self.desk.handle('telegram-export', request)
            received = self.desk.handle('telegram-read', dict(page=result['content']))
            self.assertEqual([int(r['address'].rsplit(':', 1)[1]) for r in received['rows']], ports)
            if 'fresh' in fields:
                self.assertEqual(received['rows'][0]['address'], '192.0.2.2:1080')
            self.assertFalse(self.desk._db)

    def test_approval_scope_strict_paths_and_tokens(self):
        request = inputs(**self.paths)
        with patch.object(telegram_files, '_read', side_effect=AssertionError):
            for bad in (dict(request, confirm=1), dict(request, ids=[]), inputs(source=str(self.source)),
                        inputs(socks_links=str(self.fresh)), inputs(fresh='relative.json'),
                        inputs(fresh='https://invalid.invalid'), inputs(fresh=str(self.fresh), links=1)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('telegram-preview', bad)
        request = self.request(**self.paths)
        with patch.object(telegram_files, '_read', side_effect=AssertionError):
            for bad in (dict(confirm_credentials=1), dict(confirm=False), dict(select=[]),
                        dict(select=request['select'] * 2), dict(select=['f' * 32] * 33)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('telegram-export', dict(request, **bad))
        request['select'] = request['select'][-1:]
        result = self.desk.handle('telegram-export', request)
        self.assertEqual((result['filename'], result['count']), ('telegram-mtproto.html', 1))
        self.assertNotIn('tg://socks', result['content'])

    def test_exact_link_filter_and_whole_file_binding(self):
        links = self.home / 'links.txt'
        links.write_text('tg://socks?server=192.0.2.2&port=1080&user=me&pass=demo\n'
                         'tg://socks?server=owned.invalid&port=1080\n'
                         'tg://socks?server=192.0.2.3&port=1080\n')
        links.chmod(0o600)
        paths = dict(fresh=str(self.fresh), socks_links=str(links))
        self.assertEqual([r['file_row'] for r in self.preview(**paths)['rows']], [1])
        request = self.request(**paths)
        links.write_text(links.read_text().splitlines()[1] + '\n')
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_stale'):
            self.desk.handle('telegram-export', request)
        links.write_text('tg://socks?server=192.0.2.2&port=1080&user=me&pass=demo')
        with self.assertRaisesRegex(personal.PersonalError, 'telegram_files'):
            self.preview(**paths)

    def test_atomic_on_expiry_replacement_or_modified_unselected_input(self):
        render = telegram_profile._combined_page
        for change in ('preview', 'fresh', 'checks', 'expiry', 'mtproto'):
            request = self.request(**self.paths)
            request['select'] = request['select'][:1]
            def changed(*args):
                content = render(*args)
                if change == 'preview':
                    monotonic.return_value += personal.PREVIEW_SECONDS + 1
                elif change == 'expiry':
                    clock.return_value += 600
                else:
                    path = {'fresh':self.fresh, 'checks':self.report, 'mtproto':self.source}[change]
                    replacement = self.home / 'replaced'
                    replacement.write_bytes(path.read_bytes())
                    replacement.chmod(0o600)
                    replacement.replace(path)
                return content
            with patch.object(telegram_profile, '_combined_page', changed), \
                    patch('time.monotonic', return_value=time.monotonic()) as monotonic, \
                    patch('time.time', return_value=self.now) as clock:
                with self.assertRaisesRegex(personal.PersonalError, 'telegram_stale|telegram_files'):
                    self.desk.handle('telegram-export', request)
            self.assertIsNone(self.desk._telegram_preview)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'requires local Chrome')
class TelegramFilesBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    setUp = loopback.Recheck.setUp
    save = loopback.Recheck.save
    tokens = loopback.Recheck.tokens
    cli = loopback.Recheck.cli
    prepare = loopback.Recheck.prepare
    command = loopback.Recheck.command

    def fresh_download(self, path):
        import asyncio
        from http.server import ThreadingHTTPServer
        import ssl
        from types import SimpleNamespace
        from proxy_workbench.proxies.export import service as exportsvc
        from proxy_workbench.proxies.checks import engine as proxytool
        from tests.integrations.proxybroker import test_tls219 as tls

        ca = tls.issue('Private loopback fixture')
        leaf = tls._leaf_cert(ca, 'localhost')
        cert = self.home / 'local.pem'
        cert.write_bytes(tls.private_key(leaf) + tls.pem(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        results = []
        with patch.object(proxytool, 'TLS', ssl.create_default_context(cadata=tls.pem(ca).decode())):
            for _ in range(2):
                server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), tls._LocalSocks))
                server.requests, server.port, server.tls = [], 443, context
                tls.Certificates.serve(self, server)
                proxy = f'socks5://127.0.0.1:{server.server_port}'
                config = proxytool.validate_targets([dict(url='https://localhost/check')],
                                                   SimpleNamespace(attempts=1, timeout=4, max_bytes=32768))
                row = asyncio.run(proxytool.check_proxy(proxy, config, proxytool.Rate(0)))
                self.assertEqual(row['min_target_reliability'], 1, row)
                self.assertEqual(server.requests, [('/check', 24)])
                results.append(proxytool.stamp_freshness(row))
        results.sort(key=lambda result: result['latency_ms'], reverse=True)
        now = int(time.time())
        expired = dict(results[0], proxy='socks5://192.0.2.2:8080', checked_at=now - 15, valid_until=now - 3)
        path.write_text(exportsvc.render_current_results([*results, expired], 'json'))
        return sorted(range(2), key=lambda i: results[i]['latency_ms']), [
            f"tg://socks?server=127.0.0.1&port={urlsplit(row['proxy']).port}" for row in results]

    def test_private_links_loopback_check_desktop_download_and_decode(self):
        from playwright.sync_api import expect
        self.prepare('slow', 'ok', 'stale')
        links = [f'tg://proxy?server=owned.invalid&port={s.server_address[1]}&secret={s.secret.hex()}'
                 for s in self.servers]
        self.source.write_text('\n'.join(links).replace('tg://', 'https://t.me/'), encoding='ascii')
        tokens = [r['token'] for r in self.command(links=True)['rows']]
        report = self.home / 'checks.json'
        checked = self.command(*loopback.RECHECK, '--select', *tokens, '--save-checks', str(report), code=1, links=True)
        self.assertEqual((checked['count'], checked['rechecked']), (2, 2))
        self.enterContext(patch.object(telegram_probe, 'check', side_effect=AssertionError))
        fresh = self.home / 'fresh.json'
        order, socks = self.fresh_download(fresh)
        browser.PersonalBrowser.setUp(self)
        root = self.page.locator('#personal-proxies')
        self.button(root, 'Telegram from files').click()
        root.get_by_label('Fresh JSON for SOCKS5').fill(str(fresh))
        root.get_by_label('Original MTProto file').fill(str(self.source))
        root.get_by_label('Saved checks JSON').fill(str(report))
        root.get_by_label('My source contains links').check()
        show = self.button(root, 'Preview checked addresses')
        expect(show).to_be_disabled()
        root.get_by_label('I authorize Workbench to read').check()
        with self.page.expect_response('**/api/personal/telegram-preview') as response:
            show.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        for marker in ('owned.invalid', '192.0.2.', 'tg://', 'PRIVATE', *(s.secret.hex() for s in self.servers)):
            self.assertNotIn(marker, response.value.text())
        rows = root.get_by_role('checkbox', name='check valid until')
        expect(rows).to_have_count(4)
        self.assertIn(f'SOCKS5 · Row {order[0] + 1}', rows.first.locator('..').inner_text())
        self.assertIn('MTProto · Row 2', rows.nth(2).locator('..').inner_text())
        root.get_by_label('All', exact=True).check()
        own = root.get_by_label('I own these servers')
        plain = root.get_by_label('Include the selected addresses')
        own.check()
        plain.check()
        download = self.button(root, 'Download Telegram HTML')
        expect(download).to_be_enabled()
        rows.first.uncheck()
        expect(own).not_to_be_checked()
        expect(plain).not_to_be_checked()
        expect(download).to_be_disabled()
        rows.first.check()
        own.check()
        plain.check()
        with self.page.expect_download() as saved, self.page.expect_response('**/api/personal/telegram-export') as response:
            download.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(saved.value.suggested_filename, 'telegram-mixed.html')
        saved.value.save_as(self.target)
        expected = [socks[i] for i in order] + [links[1], links[0]]
        self.assertEqual(Page(self.target).links, expected)
        local = self.page.context.browser.new_page(offline=True, service_workers='block')
        self.addCleanup(local.close)
        local.route('**/*', lambda route: route.continue_() if route.request.url == self.target.as_uri() else route.abort())
        local.goto(self.target.as_uri())
        svgs = local.locator('section svg').evaluate_all('items => items.map(item => item.outerHTML)')
        decoded = [web_support.decode_qr(svg) for svg in svgs]
        self.assertEqual(decoded, expected)
        for link, server in zip(decoded[2:], self.servers[:2][::-1], strict=True):
            fields = parse_qs(urlsplit(link).query, strict_parsing=True)
            self.assertEqual(fields, dict(server=['owned.invalid'], port=[str(server.server_address[1])],
                                          secret=[server.secret.hex()]))
        self.assertEqual([len(s.calls) for s in self.servers], [2, 2, 1])
