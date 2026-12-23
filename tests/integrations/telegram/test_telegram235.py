"""Offline mixed Telegram pages, using synthetic timings and a disposable encrypted file."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
import stat
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.integrations.telegram import probe as telegram_probe
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.integrations.telegram import test_socks231 as fixture
from tests.workspace import test_telegram223 as mt
from tests.proxies.own import test_telegramvault209 as vault
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


CHECK = ('--check-mtproto', '--confirm-network', '--confirm')
APPROVE = ('--confirm', '--confirm-credentials')


class Combined(unittest.TestCase):
    save = mt.TelegramMTProto.save
    cli = mt.TelegramMTProto.cli
    tokens = mt.TelegramMTProto.tokens

    def setUp(self):
        mt.TelegramMTProto.setUp(self)
        self.save([mt.ROW, mt.OTHER, dict(mt.ROW, port=9444, secret='abcd' * 8)])
        self.now = int(time.time())
        self.fresh = self.home / 'PRIVATE-fresh.json'
        self.report = self.home / 'PRIVATE-checks.json'
        row = dict(proxy='socks5://owned.invalid:1080', checked_at=self.now - 20,
                   valid_until=self.now + 600, country=None, latency_ms=40, min_target_reliability=1)
        self.fresh.write_text(json.dumps([row, dict(row, proxy='socks5://192.0.2.2:1080', latency_ms=5),
                                         dict(row, proxy='socks5://192.0.2.3:1080', valid_until=self.now - 3)]))
        self.inputs = ('--file', str(self.fresh), '--mtproto-checks', str(self.report))
        self.output = ('--output', str(self.target))

    def check(self, repeat=True):
        rounds = iter(([60, 30, None], [1, 35, None]))

        async def probe(entries, current):
            current()
            delays = next(rounds)
            return [(item, 'response_received' if delay is not None else 'invalid_reply', delay,
                     dict(tcp_connected=True, checked_at=self.now - (100 if delay == 60 else 5)))
                    for item in entries for delay in [delays[item.number - 1]]]

        with patch.object(telegram_probe, 'check', probe):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = __main__.main(['telegram-profile', '--mtproto', str(self.source), '--select', *self.tokens(),
                                      *CHECK, *(['--recheck-passed'] if repeat else []),
                                      '--save-checks', str(self.report)])
            self.assertEqual((code, err.getvalue()), (1, ''))
            self.assertEqual(json.loads(out.getvalue())['count'], 2)
        for marker in ('owned.invalid', 'tg://', mt.SECRET, mt.OTHER['secret'], 'invalid_reply'):
            self.assertNotIn(marker, self.report.read_text())
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.report.stat().st_mode), 0o600)

    def test_cli_mixed_sorted_links_only_eligible_and_selected(self):
        self.check()
        with patch.object(telegram_probe, 'check', side_effect=AssertionError):
            rows = self.cli(*self.inputs, child=True)['rows']
            self.assertEqual([(r['protocol'], r['file_row'], r['latency_ms']) for r in rows],
                             [('socks5', 2, 5), ('socks5', 1, 40), ('mtproto', 2, 35), ('mtproto', 1, 60)])
            self.assertEqual(rows[3]['valid_until'], self.now + 800)
            selection = ('--select', *(row['token'] for row in reversed(rows)))
            status = self.cli(*self.inputs, *selection, *self.output, *APPROVE, child=True)
            self.assertEqual(status, dict(protocol='mixed', telegram_tested=False, written=True, format='html',
                                          count=4, socks5=2, mtproto=2))
            self.cli(*self.inputs, *selection, *self.output, *APPROVE, error='output_exists')
        page = Page(self.target)
        self.assertEqual(page.links, ['tg://socks?server=192.0.2.2&port=1080',
                                       'tg://socks?server=owned.invalid&port=1080',
                                       'tg://proxy?server=2001%3Adb8%3A%3A1&port=443&secret=' + mt.OTHER['secret'],
                                       'tg://proxy?server=owned.invalid&port=9443&secret=' + mt.SECRET.lower()])
        text = self.target.read_text()
        self.assertNotIn('port=9444', text)
        self.assertNotIn('192.0.2.3', text)
        self.assertIn('Worst latency 60 ms', text)
        self.assertIn('plaintext MTProto secrets', text)
        self.assertEqual(text.count('Measurement expires'), 4)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_decode_each_qr_on_private_page_in_offline_chrome(self):
        from playwright.sync_api import sync_playwright
        self.check(repeat=False)
        rows = self.cli(*self.inputs)['rows']
        self.cli(*self.inputs, '--select', rows[0]['token'], rows[3]['token'], *self.output, *APPROVE)
        pw = self.enterContext(sync_playwright())
        browser = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND', '--no-proxy-server'])))
        page = browser.new_page(offline=True, service_workers='block')
        page.route('**/*', lambda route: route.continue_() if route.request.url == self.target.as_uri() else route.abort())
        page.goto(self.target.as_uri())
        self.assertEqual(page.locator('main > h2').all_text_contents(), ['SOCKS5', 'MTProto'])
        svgs = page.locator('section svg').evaluate_all('items => items.map(item => item.outerHTML)')
        self.assertEqual([web_support.decode_qr(svg) for svg in svgs], Page(self.target).links)
        self.assertEqual(len(svgs), 2)
        self.assertNotIn(mt.OTHER['secret'], self.target.read_text())

    def test_confirmation_scope_and_network_flags(self):
        with patch.object(telegram_probe, 'check', side_effect=AssertionError):
            for extra in (CHECK, ['--save-checks', str(self.report)], ['--batch'], ['--confirm-network'],
                          ['--socks-links', str(self.fresh)], ['--mtproto-checks', str(self.report)]):
                self.cli(*self.inputs, *extra, error='invalid_arguments')
            self.cli('--save-checks', str(self.report), '--check-mtproto', '--confirm',
                     '--select', self.tokens()[0], error='confirmation_required')
        self.check()
        rows = self.cli(*self.inputs)['rows']
        args = (*self.inputs, *self.output, '--select', rows[0]['token'])
        for flag in APPROVE:
            self.cli(*args, rows[3]['token'], flag, error='confirmation_required')
        self.cli(*args, *APPROVE, error='both_protocols_required')
        self.cli(*args, self.tokens()[0], *APPROVE, error='invalid_arguments')
        if os.name == 'posix':
            self.report.chmod(0o644)
            self.cli(*self.inputs, error='source_not_private')
        self.assertFalse(self.target.exists())

    def test_expiry_mutation_and_publish_race(self):
        self.check()
        rows = self.cli(*self.inputs)['rows']
        args = (*self.inputs, *self.output, '--select', rows[0]['token'], rows[3]['token'], *APPROVE)
        with patch('time.time', return_value=self.now + 800):
            self.assertEqual([r['file_row'] for r in self.cli(*self.inputs)['rows']], [2])
            self.cli(*args, error='selection_changed')
        write = workspace_transfer._write_exclusive

        def change(*params):
            write(*params)
            self.fresh.write_bytes(self.fresh.read_bytes() + b' ')

        with patch.object(workspace_transfer, '_write_exclusive', change):
            self.cli(*args, error='selection_changed')
        original = self.report.read_bytes()
        data = json.loads(original)
        data['rows'][0]['file_row'] = 3
        self.report.write_text(json.dumps(data))
        self.cli(*self.inputs, error='invalid_mtproto_checks')
        self.report.write_bytes(original)
        self.source.write_bytes(self.source.read_bytes() + b' ')
        self.cli(*self.inputs, error='invalid_mtproto_checks')
        self.assertEqual(set(self.home.iterdir()), {self.report, self.fresh, self.source})


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class CombinedVault(unittest.TestCase):
    setUp = vault.TelegramVault.setUp
    command = vault.TelegramVault.command
    record = vault.TelegramVault.record
    write = vault.TelegramVault.write
    cli = mt.TelegramMTProto.cli
    tokens = mt.TelegramMTProto.tokens
    check = Combined.check

    def test_vault_rules_and_exact_auth(self):
        self.record(1080)
        self.desk.handle('vault-lock', {})
        self.source = self.root / 'PRIVATE-mt.json'
        self.report = self.root / 'PRIVATE-checks.json'
        mt.TelegramMTProto.save(self, [mt.ROW, mt.OTHER, dict(mt.ROW, port=9444)])
        self.check(repeat=False)
        self.arguments.extend(['--mtproto', str(self.source), '--mtproto-checks', str(self.report)])
        rows = self.command(child=True)['rows']
        selected = (rows[0]['token'], rows[1]['token'])
        self.assertEqual(self.write(*selected, child=True)['count'], 2)
        links = Page(self.output).links
        self.assertIn('&user=PRIVATE%2B', links[0])
        self.assertIn('&pass=PRIVATE%3A', links[0])
        self.assertIn(mt.OTHER['secret'], links[1])
        self.output = self.root / 'PRIVATE-again.html'
        (self.data / 'denylist.txt').write_text('socks5://owned.invalid:1080\n')
        self.write(*selected, error='selection_changed')
        self.assertFalse(self.output.exists())


class LocalResponder(unittest.TestCase):
    setUp = fixture.Recheck.setUp
    prepare = fixture.Recheck.prepare
    save = fixture.Recheck.save
    tokens = fixture.Recheck.tokens
    cli = fixture.Recheck.cli
    command = fixture.Recheck.command

    def test_one_loopback_check_then_offline_link_file_export(self):
        self.prepare('ok')
        server, = self.servers
        link = f'tg://proxy?server=owned.invalid&port={server.server_address[1]}&secret={server.secret.hex()}'
        self.source.write_text(link)
        report = self.home / 'checks.json'
        fresh = self.home / 'fresh.json'
        now = int(time.time())
        fresh.write_text(json.dumps([dict(proxy='socks5://192.0.2.1:1080', country=None, latency_ms=20,
                                          checked_at=now, valid_until=now + 30, min_target_reliability=1)]))
        token = self.command(links=True)['rows'][0]['token']
        args = (*CHECK, '--select', token, '--save-checks', str(report))
        self.assertTrue(self.command(*args, links=True)['written'])
        self.assertEqual(self.command(*args, links=True, code=2), {'error': 'output_exists'})
        inputs = ('--file', str(fresh), '--mtproto-checks', str(report))
        rows = self.command(*inputs, links=True)['rows']
        self.command(*inputs, '--select', *(row['token'] for row in rows),
                     '--output', str(self.target), *APPROVE, links=True)
        self.assertEqual(Page(self.target).links, ['tg://socks?server=192.0.2.1&port=1080', link])
        self.assertEqual((len(server.calls), self.resolve.await_count), (1, 1))
