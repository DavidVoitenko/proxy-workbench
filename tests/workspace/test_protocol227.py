"""Offline private SOCKS5 link import with synthetic checks and a disposable vault."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.own import test_telegramvault209 as vault
from tests.support.offline_guard import offline_network
from tests.integrations.telegram.test_telegram_profile139 import Page


FIRST = 'tg://socks?server=owned.invalid&port=1080'
SECOND = 'https://t.me/socks?port=8090&server=2001%3Adb8%3A%3A1'
AUTH = FIRST + '&user=' + quote(vault.USER, safe='') + '&pass=' + quote(vault.PASSWORD, safe='')


class PrivateSocks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'PRIVATE-links.txt'
        self.target = self.home / 'PRIVATE-phone.html'
        self.fresh = self.home / 'PRIVATE-fresh.json'
        self.now = int(time.time())
        self.row = dict(proxy='socks5://owned.invalid:1080', country=None, checked_at=self.now - 10,
                        valid_until=self.now + 300, latency_ms=18, min_target_reliability=1)
        self.save(FIRST + '\r\n' + SECOND + '\r\n')
        self.fresh.write_text(json.dumps([self.row, dict(self.row, proxy='socks5://[2001:db8::1]:8090',
                                                        latency_ms=5)]), encoding='utf-8')

    def save(self, text):
        self.source.write_bytes(text.encode('ascii'))
        self.source.chmod(0o600)

    def cli(self, *args, error=None, child=False):
        argv = ['telegram-profile', '--socks-links', str(self.source), '--file', str(self.fresh), *args]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *argv],
                                  capture_output=True, text=True, cwd=Path(__file__).resolve().parents[2],
                                  stdin=subprocess.DEVNULL, timeout=20)
            code, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        for marker in ('PRIVATE', 'owned.invalid', '2001:', '2001%3A', 'tg://', 'https://', 'socks5://'):
            self.assertNotIn(marker, out + err)
        self.assertEqual(code, 2 if error else 0, err)
        if error:
            self.assertEqual(out, '')
            self.assertEqual(json.loads(err), dict(error=error))
        else:
            self.assertEqual(err, '')
            return json.loads(out)

    def test_cli_match_fresh_and_reimport_canonical_links(self):
        original = self.source.read_bytes()
        preview = self.cli(child=True)
        rows = preview.pop('rows')
        self.assertEqual(preview, dict(protocol='socks5', telegram_tested=False, unmatched=0))
        self.assertEqual([row['file_row'] for row in rows], [2, 1])
        for row in rows:
            self.assertEqual(set(row), {'file_row', 'token', 'checked_at', 'latency_ms'})
            self.assertRegex(row['token'], '^s5-[a-f0-9]{32}$')
        args = ('--select', rows[1]['token'], rows[0]['token'], '--output', str(self.target))
        self.cli(*args, error='confirmation_required')
        self.assertFalse(self.target.exists())
        self.assertEqual(self.cli(*args, '--confirm', child=True),
                         dict(protocol='socks5', telegram_tested=False, format='html', written=True, count=2))
        self.assertEqual(self.source.read_bytes(), original)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        links = Page(self.target).links
        self.assertEqual(links, ['tg://socks?server=2001%3Adb8%3A%3A1&port=8090', FIRST])
        self.cli(*args, '--confirm', error='output_exists')
        self.save('\n'.join(links))
        self.assertEqual(len(self.cli()['rows']), 2)

    def test_no_authority_for_credentials_or_different_host_or_port(self):
        self.save('\n'.join((AUTH, FIRST.replace('1080', '1081'), SECOND.replace('db8', 'db9'))))
        self.assertEqual(self.cli(), dict(rows=[], unmatched=3, protocol='socks5', telegram_tested=False))
        self.cli('--select', 's5-' + 'a' * 32, '--output', str(self.target), '--confirm', error='selection_changed')
        self.assertFalse(self.target.exists())

    def test_reject_malformed_file_as_one(self):
        for line in (
            FIRST + '#', ' ' + FIRST, FIRST + '&', FIRST + '&pass=PRIVATE', FIRST + '&user=PRIVATE',
            FIRST + '&user=PRIVATE&user=x', FIRST + '&user=x&server=y', FIRST + '&url=x&pass=y',
            FIRST + '&secret=PRIVATE&pass=a', FIRST + '&user=x&pass=', FIRST.replace('port=', '%70ort='),
            FIRST.replace('socks?', 'socks/?'), FIRST.replace('socks', 'proxy'), FIRST.replace('1080', '01080'),
            FIRST.replace('1080', '0'), FIRST.replace('1080', '65536'), FIRST.replace('owned.invalid', '127.1'),
            FIRST.replace('owned.invalid', 'LOCALHOST'), FIRST.replace('owned.invalid', 'bad%40owned.invalid'),
            SECOND.replace('t.me', 't.me@owned.invalid'), SECOND.replace('https:', 'http:'),
            SECOND.replace('t.me', 't.me:443'), SECOND.replace('t.me', 't.me.invalid'),
            AUTH.replace('user=', 'user=x%3A'), AUTH + '#', AUTH + '+', AUTH + '?', AUTH + ';url=PRIVATE',
            AUTH + '%', AUTH + '%XY', AUTH + '%FF', AUTH + '%0A', AUTH + '%00', AUTH + '\t',
            '\n' + FIRST, '# comment',
        ):
            self.save(SECOND.replace('8090', '9001') + '\n' + line)
            self.cli(error='invalid_socks_link')
        self.save(AUTH + 'x' * 110)
        self.cli(error='qr_too_long')
        self.save(FIRST + '\n' + AUTH)
        self.cli(error='duplicate_endpoint')
        self.save('\n'.join(FIRST.replace('1080', str(i)) for i in range(1, 34)))
        self.cli(error='invalid_batch_size')
        self.save(' ' * 65537)
        self.cli(error='too_large')

    def test_scope_and_private_files(self):
        for args in (['--socks-links', 'PRIVATE'], ['--file', 'PRIVATE'], ['--data', 'PRIVATE'],
                     ['--mtproto-links', 'PRIVATE'], ['--batch'], ['--confirm-network'], ['--check-mtproto'],
                     ['--passphrase-stdin'], ['--confirm-credentials'], ['--output', str(self.target)]):
            self.cli(*args, error='invalid_arguments')
        if os.name == 'posix':
            self.source.chmod(0o644)
            self.cli(error='source_not_private')
            self.source.chmod(0o600)
            self.home.chmod(0o777)
            self.cli(error='unsafe_path')
            self.home.chmod(0o700)
            (self.home / 'other').hardlink_to(self.source)
            self.cli(error='hardlink_refused')
        self.source = AUTH
        self.cli(error='invalid_path')

    def test_edit_replacement_and_expiry_cancel_all(self):
        token = self.cli()['rows'][0]['token']
        args = ('--select', token, '--output', str(self.target), '--confirm')
        self.save(AUTH + '\n' + SECOND)
        self.cli(*args, error='selection_changed')
        token = self.cli()['rows'][0]['token']
        args = ('--select', token, '--output', str(self.target), '--confirm')
        write = workspace_transfer._write_exclusive

        def change(*args):
            write(*args)
            self.save(SECOND)

        with patch.object(workspace_transfer, '_write_exclusive', change):
            self.cli(*args, error='source_changed')
        token = self.cli()['rows'][0]['token']
        args = ('--select', token, '--output', str(self.target), '--confirm')
        self.fresh.write_bytes(self.fresh.read_bytes() + b' ')
        self.cli(*args, error='selection_changed')
        with patch('time.time', return_value=self.now + 300):
            self.cli(error='stale_result')
        self.assertEqual(set(self.home.iterdir()), {self.source, self.fresh})


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class SavedSocks(unittest.TestCase):
    # Share only the synthetic vault fixture and the actual CLI runner.
    setUp = vault.TelegramVault.setUp
    record = vault.TelegramVault.record
    command = vault.TelegramVault.command
    write = vault.TelegramVault.write

    def test_exact_credentials_and_current_vault_approval(self):
        source = self.root / 'PRIVATE-links.txt'
        self.arguments.extend(['--socks-links', str(source)])
        self.record(1080)
        self.record(8090)
        self.desk.handle('vault-lock', {})
        original = self.vault.read_bytes()
        for wrong in (FIRST, AUTH + 'x', AUTH.replace('user=', 'user=x'), AUTH.replace('1080', '1081')):
            source.write_text(wrong, encoding='ascii')
            source.chmod(0o600)
            self.assertEqual(self.command()['rows'], [])
        source.write_text(AUTH.replace('tg://', 'https://t.me/') + '\n' + SECOND, encoding='ascii')
        preview = self.command(child=True)
        row, = preview['rows']
        self.assertEqual((row['file_row'], preview['unmatched']), (1, 1))
        token = row['token']
        self.command('--select', token, '--output', str(self.output), '--confirm',
                     stdin='', error='confirmation_required')
        denylist = self.data / 'denylist.txt'
        denylist.write_text('socks5://owned.invalid:1080\n', encoding='utf-8')
        self.write(token, error='selection_changed')
        self.assertFalse(self.output.exists())
        denylist.write_text('', encoding='utf-8')
        token = self.command()['rows'][0]['token']
        self.assertEqual(self.write(token, child=True)['count'], 1)
        self.assertEqual(self.vault.read_bytes(), original)
        page = Page(self.output)
        self.assertEqual(page.links, [AUTH])
        self.assertNotIn('PRIVATE', page.script)
        self.assertIn('plaintext usernames and passwords', self.output.read_text(encoding='utf-8'))
