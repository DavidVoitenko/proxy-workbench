"""Encrypted personal imports and Telegram HTML round trip, with networking disabled."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history, profiles as personal_profiles
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.integrations.telegram.test_telegram_profile139 import Page


PHRASE = 'synthetic-only-vault-passphrase'
# Only the saved profile identity is used. No connection is attempted.
SPEC = dict(target='https://telegram.org/', expected_status=200, contains='Telegram')
USER = 'PRIVATE+ю &@'
PASSWORD = 'PRIVATE:/+ %&?#=é"</script>'
CONFIRM = ['--confirm', '--confirm-credentials']


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file support')
class TelegramVault(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root / 'PRIVATE-data'
        self.data.mkdir(mode=0o700)
        self.vault = self.data / file_vault.FILENAME
        self.output = self.root / 'PRIVATE-phone.html'
        self.now = int(time.time())
        self.desk = personal.PersonalDesk(self.data, file_only=True)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        auth = quote(USER, safe='') + ':' + quote(PASSWORD, safe='')
        lines = [f'socks5://{auth}@owned.invalid:1080', 'socks5://second:PRIVATE2@[2001:db8::1]:8090',
                 'socks5://owned.invalid:1081', 'socks5h://third:PRIVATE3@owned.invalid:1082',
                 'http://fourth:PRIVATE4@owned.invalid:1083',
                 'socks5://fifth:' + 'X' * 190 + '@owned.invalid:1084']
        ticket = self.desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        items = self.desk.handle('import', dict(ticket=ticket, storage='file'))['items']
        self.assertEqual(len(items), len(lines))
        self.ids = {int(row['proxy'].rsplit(':', 1)[1]): row['id'] for row in items}
        self.desk.handle('profile-save', dict(SPEC, name='Synthetic only', storage='file'))
        self.task, config, _ = personal_profiles.validate(SPEC)
        self.rule = config['targets'][0]
        self.db = self.desk._db['file']
        self.arguments = ['telegram-profile', '--data', str(self.data), '--passphrase-stdin']

    def record(self, port, delay=50, age=10, *, rule=None, status='passed'):
        key = self.ids[port]
        at = self.now - age
        self.assertTrue(personal_history.record(self.db, key, 1, rule or self.rule, status, delay, at))
        self.db.execute('UPDATE personal SET checked_at=?,status=?,latency_ms=? WHERE id=?', (at, status, delay, key))

    def command(self, *args, error=None, stdin=PHRASE, child=False):
        self.desk._save_file()
        argv = [*self.arguments, *args]
        if child:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *argv], timeout=20,
                                  input=stdin + '\n', capture_output=True, text=True,
                                  cwd=Path(__file__).resolve().parents[3])
            code, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch('sys.stdin', io.StringIO(stdin + '\n')), redirect_stdout(stdout), redirect_stderr(stderr):
                code = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        # A preview token is random hex and can contain the three letters db8.
        for marker in ('PRIVATE', 'owned.invalid', '2001:db8', '2001%3Adb8', 'acc_', 'tg://', 'socks5://', PHRASE):
            self.assertNotIn(marker, out + err)
        self.assertEqual(code, 2 if error else 0, err)
        if error:
            self.assertEqual(out, '')
            self.assertEqual(json.loads(err), dict(error=error))
        else:
            self.assertEqual(err, '')
            return json.loads(out)

    def write(self, *tokens, **options):
        return self.command('--select', *tokens, '--output', str(self.output), *CONFIRM, **options)

    @unittest.skipUnless(shutil.which('node'), 'requires Node to run the bundled browser QR encoder')
    def test_import_cli_and_decode_each_credential_link(self):
        self.record(1080)
        self.record(8090, 7.5)
        for port in (1081, 1082, 1083):
            self.record(port)
        self.desk.handle('vault-lock', {})
        original = self.vault.read_bytes()
        rows = self.command(child=True)['rows']
        self.assertEqual([r['latency_ms'] for r in rows], [7.5, 50])
        self.assertEqual(set(rows[0]), {'token', 'latency_ms', 'file_row', 'checked_at'})
        tokens = [r['token'] for r in reversed(rows)]
        self.assertEqual(self.write(*tokens, child=True),
                         dict(count=2, telegram_tested=False, written=True, format='html'))
        self.assertEqual(original, self.vault.read_bytes())
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
        page = Page(self.output)
        self.assertEqual(len(page.links), 2)
        self.assertEqual(page.links[0], 'tg://socks?server=2001%3Adb8%3A%3A1&port=8090&user=second&pass=PRIVATE2')
        self.assertIn('%20', page.links[1])
        self.assertNotIn('+', page.links[1])
        self.assertEqual(parse_qs(urlsplit(page.links[1]).query, strict_parsing=True),
                         dict(server=['owned.invalid'], port=['1080'], user=[USER], **{'pass': [PASSWORD]}))
        self.assertNotIn('PRIVATE', page.script)
        self.assertNotIn(PASSWORD, self.output.read_text(encoding='utf-8'))
        script = 'const links = ' + json.dumps(page.links) + ';' + """
          const sections = links.map(href => ({
            qr: {}, querySelector(tag) {
              if (tag === 'a') return { getAttribute(name) { if (name === 'href') return href; } };
              if (tag === 'div') return this.qr;
            }
          }));
          const document = {querySelectorAll(tag) { if (tag === 'section') return sections; }};
        """ + page.script + "\nprocess.stdout.write(JSON.stringify(sections.map(s => s.qr.innerHTML)));"
        self.assertEqual([web.decode_qr(svg) for svg in json.loads(web.node_ok(script))], page.links)
        self.write(*tokens, error='output_exists')

    def test_explicit_ownership_and_credentials_before_unlock(self):
        self.record(1080)
        row, = self.command()['rows']
        token = row['token']
        for flag in CONFIRM:
            self.command('--select', token, '--output', str(self.output), flag, stdin='', error='confirmation_required')
        self.command('--file', 'PRIVATE', error='invalid_arguments')
        self.command('--batch', error='invalid_arguments')
        self.command(stdin='wrong synthetic phrase', error='vault_unauthorized')
        self.write(token, token, error='invalid_arguments')
        self.write(*[f'{i:032x}' for i in range(33)], error='invalid_arguments')
        self.assertFalse(self.output.exists())
        self.output = self.data / 'private.html'
        self.write(token, error='invalid_output')
        self.assertFalse(self.output.exists())

    def test_only_exact_profile_latest_current_success(self):
        self.record(1080, age=40)
        self.record(1080, age=20, rule=dict(self.rule, contains='different'))
        self.record(8090, age=900)
        self.record(1084, age=-100)
        self.assertEqual(self.command()['rows'], [])
        self.record(1080, age=5)
        self.record(8090, age=3)
        self.record(8090, age=1, status='timeout')
        self.db.execute('UPDATE personal SET latency_ms=20 WHERE id=?', (self.ids[1080],))
        self.assertEqual(self.command()['rows'], [])
        self.desk.handle('profile-delete', dict(storage='file', id=self.task, confirm=True))
        self.command(error='profile_not_found')
        self.assertFalse(self.output.exists())

    def test_revision_and_oversize_abort_all_selected_rows(self):
        self.record(1080)
        self.record(1084, delay=60)
        first, second = self.command()['rows']
        self.write(first['token'], second['token'], error='qr_too_long')
        self.desk.handle('rotate', dict(ids=[self.ids[1080]], password='new synthetic password', confirm=True))
        self.write(first['token'], error='selection_changed')
        self.write(second['token'], error='selection_changed')
        self.assertFalse(self.output.exists())

    def test_recheck_after_write_before_publish(self):
        self.record(1080)
        token = self.command()['rows'][0]['token']
        write = workspace_transfer._write_exclusive
        denylist = self.data / 'denylist.txt'

        def change(*args):
            write(*args)
            if action == 'revoke':
                denylist.write_text('socks5://owned.invalid:1080\n', encoding='utf-8')
            elif action == 'expire':
                clock.return_value = self.now + 890
            else:
                other = self.data / 'replacement'
                other.write_bytes(self.vault.read_bytes())
                other.replace(self.vault)

        for action in ('revoke', 'expire', 'replace'):
            with self.subTest(action=action), patch('time.time', return_value=self.now) as clock, \
                    patch.object(workspace_transfer, '_write_exclusive', change):
                self.write(token, error='vault_changed' if action == 'replace' else 'selection_changed')
                self.assertEqual(list(self.root.iterdir()), [self.data])
                if action == 'revoke':
                    self.assertEqual(self.command()['rows'], [])
                    denylist.unlink()
