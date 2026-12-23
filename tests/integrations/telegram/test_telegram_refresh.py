"""Reissue only verified entries of an owner's page, with all networking disabled."""
import io
import json
import os
import stat
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault, secrets
from proxy_workbench.integrations.telegram import probe as telegram_probe, receive as telegram_receive
from proxy_workbench.workspace import transfer as workspace_transfer
from proxy_workbench.integrations.telegram import profile
from tests.workspace import test_telegram223 as mt
from tests.integrations.telegram import test_telegram235 as mixed
from tests.proxies.own import test_telegramvault209 as vault
from tests.integrations.telegram.test_telegram_profile139 import Page


class Refresh(unittest.TestCase):
    save = mt.TelegramMTProto.save
    cli = mt.TelegramMTProto.cli
    tokens = mt.TelegramMTProto.tokens
    check = mixed.Combined.check

    def setUp(self):
        mixed.Combined.setUp(self)
        self.old = self.home / 'PRIVATE-old.html'
        self.enterContext(patch('time.time', return_value=self.now))
        self.enterContext(patch.object(telegram_probe, 'check', side_effect=AssertionError))

    def command(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['telegram-profile', '--refresh-page', str(self.old),
                                  '--file', str(self.fresh), *args])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        for marker in ('PRIVATE', 'owned.invalid', 'tg://', 'socks5://'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
        else:
            self.assertEqual(err.getvalue(), '')
            return json.loads(out.getvalue())

    def test_existing_mixed_page_reissued_as_one_reviewed_set(self):
        self.check()
        original = json.loads(self.fresh.read_bytes())
        original[2].update(valid_until=self.now + 50, latency_ms=51)
        self.fresh.write_text(json.dumps(original))
        tokens = [r['token'] for r in self.cli(*self.inputs)['rows']]
        self.cli(*self.inputs, '--select', *tokens, '--output', str(self.old), *mixed.APPROVE)
        before = self.old.read_bytes()
        # The old HTML still says all five measurements are fresh. Change
        # row order, add an unselected address and rotate one MTProto secret.
        self.fresh.write_text(json.dumps([
            dict(original[0], valid_until=self.now),
            dict(original[1], latency_ms=15, checked_at=self.now - 4),
            dict(original[2], proxy='socks5://new.invalid:8080')]))
        self.save([dict(mt.OTHER, secret='789a' * 8), mt.ROW, dict(mt.ROW, port=4444)])
        self.report = self.home / 'PRIVATE-next.json'
        self.check()
        args = ('--refresh-page', str(self.old), '--file', str(self.fresh), '--mtproto-checks', str(self.report))
        plan = self.cli(*args, child=True)
        self.assertEqual([(r['page_row'], r['status'], r.get('file_row')) for r in plan['rows']],
                         [(1, 'current', 2), (2, 'stale', 1), (3, 'removed', None),
                          (4, 'changed', 1), (5, 'current', 2)])
        self.assertEqual(plan['count'], 2)
        self.assertTrue(plan['credentials_required'])
        self.assertEqual(plan['rows'][0]['latency_ms'], 15)
        self.assertEqual(plan['rows'][4]['latency_ms'], 35)
        self.assertNotIn('789a' * 8, json.dumps(plan))
        select = (*args, '--select', plan['token'], *self.output)
        for flag in mixed.APPROVE:
            self.cli(*select, flag, error='confirmation_required')
        self.assertFalse(self.target.exists())
        response = self.cli(*select, *mixed.APPROVE, child=True)
        self.assertEqual((response['socks5'], response['mtproto'], response['count']), (1, 1, 2))
        self.assertEqual(self.old.read_bytes(), before)
        self.assertEqual(Page(self.target).links, [Page(self.old).links[i] for i in (0, 4)])
        html = self.target.read_text()
        self.assertEqual(len(telegram_receive._parse(html)), 2)
        self.assertIn('Recorded latency 15 ms', html)
        self.assertIn('Source row 2 · Worst latency 35 ms', html)
        self.assertNotIn('Worst latency 60 ms', html)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.cli(*select, *mixed.APPROVE, error='output_exists')

    def test_fresh_only_never_trust_captions_or_silently_change_the_review(self):
        row = json.loads(self.fresh.read_bytes())[0]
        self.fresh.write_text(json.dumps([row]))
        profile.export(str(self.fresh), str(self.old), confirmed=True)
        self.fresh.write_text(json.dumps([dict(row, valid_until=self.now)]))
        plan = self.command()
        self.assertEqual(plan['rows'], [{'page_row': 1, 'protocol': 'socks5', 'status': 'stale', 'file_row': 1}])
        self.assertNotIn('token', plan)
        self.fresh.write_text(json.dumps([dict(row, latency_ms=33)]))
        plan = self.command()
        self.assertFalse(plan['credentials_required'])
        args = ('--select', plan['token'], *self.output, '--confirm')
        self.command(*args, '--confirm-credentials', error='invalid_arguments')
        self.command(*args, '--select', plan['token'], error='invalid_arguments')
        self.fresh.write_bytes(self.fresh.read_bytes() + b' ')
        self.command(*args, error='selection_changed')
        args = ('--select', self.command()['token'], *self.output, '--confirm')
        original = self.old.read_bytes()
        self.old.write_bytes(original.replace(b'<script>', b'<script>throw 1;'))
        self.command(error='telegram_page')
        self.old.write_bytes(original)
        self.command(*args, error='selection_changed')
        self.assertFalse(self.target.exists())
        self.command('--select', self.command()['token'], *self.output, '--confirm')
        self.assertIn('Recorded latency 33 ms', self.target.read_text())
        self.assertNotIn('plaintext', self.target.read_text())

    def test_mixed_page_reduced_to_either_protocol_and_consent_follows_output(self):
        self.check()
        tokens = [r['token'] for r in self.cli(*self.inputs)['rows']]
        self.cli(*self.inputs, '--select', *tokens, '--output', str(self.old), *mixed.APPROVE)
        args = ('--refresh-page', str(self.old), *self.inputs)
        original = json.loads(self.fresh.read_bytes())
        self.fresh.write_text('[]')
        plan = self.cli(*args)
        self.assertEqual((plan['socks5'], plan['mtproto'], plan['credentials_required']), (0, 2, True))
        self.cli(*args, '--select', plan['token'], *self.output, '--confirm', error='confirmation_required')
        self.fresh.write_text(json.dumps([dict(original[0], checked_at=self.now + 860, valid_until=self.now + 1000)]))
        with patch('time.time', return_value=self.now + 900):
            plan = self.cli(*args)
            self.assertEqual((plan['socks5'], plan['mtproto'], plan['credentials_required']), (1, 0, False))
            self.cli(*args, '--select', plan['token'], *self.output, '--confirm')
        self.assertEqual(Page(self.target).links, Page(self.old).links[1:2])
        self.assertNotIn('secret', self.target.read_text())

    def test_mtproto_only_unchecked_page_and_expired_first_reply(self):
        self.check()
        self.cli('--select', *self.tokens(), '--output', str(self.old), *mixed.APPROVE)
        args = ('--refresh-page', str(self.old), '--mtproto-checks', str(self.report))
        for extra in (['--check-mtproto', '--confirm-network'], ['--confirm-network'], ['--batch'],
                      ['--recheck-passed'], ['--save-checks', str(self.report)], ['--passphrase-stdin']):
            self.cli(*args, *extra, error='invalid_arguments')
        self.cli('--refresh-page', str(self.old), error='invalid_arguments')
        self.cli(*args, '--file', str(self.fresh), error='page_sources_required')
        plan = self.cli(*args)
        self.assertEqual([r['status'] for r in plan['rows']], ['current', 'current', 'removed'])
        self.assertEqual(plan['rows'][0]['valid_until'], self.now + 800)
        write = workspace_transfer._write_exclusive

        def expire(*params):
            write(*params)
            clock.return_value = self.now + 800

        with patch('time.time', return_value=self.now) as clock:
            with patch.object(workspace_transfer, '_write_exclusive', expire):
                self.cli(*args, '--select', plan['token'], *self.output, *mixed.APPROVE, error='selection_changed')
            self.assertEqual(set(self.home.iterdir()), {self.source, self.report, self.fresh, self.old})
            plan = self.cli(*args)
            self.assertEqual([r['status'] for r in plan['rows']], ['stale', 'current', 'removed'])
            self.cli(*args, '--select', plan['token'], *self.output, *mixed.APPROVE)
        self.assertEqual(Page(self.target).links, Page(self.old).links[1:2])
        self.assertEqual(len(telegram_receive._parse(self.target.read_text())), 1)
        self.source.write_bytes(self.source.read_bytes() + b' ')
        self.cli(*args, error='invalid_mtproto_checks')


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class RefreshVault(unittest.TestCase):
    setUp = vault.TelegramVault.setUp
    command = vault.TelegramVault.command
    record = vault.TelegramVault.record
    write = vault.TelegramVault.write

    def test_vault_authorizes_only_matching_account_and_rechecks_rules(self):
        self.record(1080)
        self.record(8090, 7.5)
        self.record(1084, 8)
        self.desk.handle('vault-lock', {})
        page = self.root / 'PRIVATE-old.html'
        entries = [
            profile._Measurement(profile._endpoint('socks5://owned.invalid:1080'), 100, 200, 1,
                                 (vault.USER, vault.PASSWORD)),
            profile._Measurement(profile._endpoint('socks5://[2001:db8::1]:8090'), 100, 200, 2,
                                 ('second', 'PRIVATE-old'))]
        page.write_bytes(profile._page(entries))
        page.chmod(0o600)
        self.arguments.extend(['--refresh-page', str(page)])
        with patch.object(secrets.AccessStore, 'resolve', side_effect=AssertionError):
            plan = self.command()
            self.assertEqual([r['status'] for r in plan['rows']], ['current', 'changed'])
            token = plan['token']
            for flag in mixed.APPROVE:
                self.command('--select', token, '--output', str(self.output), flag, stdin='',
                             error='confirmation_required')
            self.write(token)
            self.assertEqual(Page(self.output).links, Page(page).links[:1])
            self.output = self.root / 'PRIVATE-cancelled.html'
            write = workspace_transfer._write_exclusive

            def revoke(*args):
                write(*args)
                (self.data / 'denylist.txt').write_text('socks5://owned.invalid:1080\n')

            with patch.object(workspace_transfer, '_write_exclusive', revoke):
                self.write(token, error='selection_changed')
            self.assertFalse(self.output.exists())
            plan = self.command()
            self.assertEqual([r['status'] for r in plan['rows']], ['removed', 'changed'])
            self.assertNotIn('token', plan)

    def test_rotation_without_new_check_and_mixed_link_file(self):
        self.record(1080)
        self.desk.handle('rotate', {'ids': [self.ids[1080]], 'password': 'PRIVATE-replaced', 'confirm': True})
        self.desk.handle('vault-lock', {})
        page = self.root / 'PRIVATE-old.html'
        source = self.root / 'PRIVATE-mt.txt'
        report = self.root / 'PRIVATE-report.json'
        entry, = profile._mtproto_rows(json.dumps([mt.ROW]).encode(), ()).values()
        source.write_text(entry.link)
        source.chmod(0o600)
        sample = {'file_row': 1, 'latency_ms': 21, 'checked_at': self.now - 10, 'result': 'response_received',
                  'tcp_connected': True}
        tag = profile._checks_tag(profile._private_source(source), [sample])
        report.write_text(json.dumps({'rows': [sample], 'tag': tag}))
        report.chmod(0o600)
        account = profile._Measurement(profile._endpoint('socks5://owned.invalid:1080'), 100, 200, 1,
                                       (vault.USER, vault.PASSWORD))
        previous = ({'valid_until': 200}, entry, {'latency_ms': 1, 'checked_at': 100})
        page.write_bytes(profile._combined_page([account], [previous]))
        page.chmod(0o600)
        self.arguments.extend(['--refresh-page', str(page), '--mtproto-links', str(source),
                               '--mtproto-checks', str(report)])
        with patch.object(secrets.AccessStore, 'resolve', side_effect=AssertionError):
            plan = self.command()
            self.assertEqual([r['status'] for r in plan['rows']], ['changed', 'current'])
            self.assertNotIn(mt.SECRET.lower(), json.dumps(plan))
            self.assertEqual(self.write(plan['token'])['protocol'], 'mtproto')
        self.assertEqual(Page(self.output).links, [entry.link])
        self.assertNotIn('PRIVATE', self.output.read_text())
