"""Offline IPv6 selection through the packaged CLI with a synthetic encrypted desk."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history, profiles as personal_profiles


URL = 'https://echo.example.test:8443/ip'
PIN = '2606:4700:ffff::1234'
PASSWORD = 'local test passphrase only'
SPEC = dict(target=URL, exit_lookup=True, ipv6_pin=dict(address=PIN, confirm_owned=dict(target=URL, address=PIN)))


@unittest.skipUnless(file_vault.supported(), 'Encrypted file support required')
class IPv6Selection(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'workbench'
        self.data.mkdir(mode=0o700)
        self.output = self.home / 'client.txt'
        self.now = int(time.time())
        self.clock = self.enterContext(patch('time.time', return_value=self.now))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch('socket.socket.connect', side_effect=AssertionError('unexpected request')))
        self.desk = personal.PersonalDesk(self.data, file_only=True)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-create', dict(confirm=True, password=PASSWORD))
        lines = ['http://first:secret1@proxy.invalid:9000', 'http://second:secret2@proxy.invalid:9000',
                 'socks5h://proxy.invalid:9999']
        ticket = self.desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        self.items = self.desk.handle('import', dict(ticket=ticket, storage='file'))['items']
        self.desk.handle('profile-save', dict(SPEC, name='test', storage='file'))
        self.rule = personal_profiles.validate(SPEC)[1]['targets'][0]
        self.conn = self.desk._db['file']
        self.args = ['ipv6-pair', 'export', '--data', str(self.data), '--target', URL, '--ipv6', PIN,
                     '--passphrase-stdin']

    def observe(self, index, seconds, family=6, status='passed', rule=None):
        key = self.items[index]['id']
        at = self.now - seconds
        self.assertTrue(history.record(self.conn, key, 1, rule or self.rule, status, 1, at, family=family))
        self.conn.execute('UPDATE personal SET checked_at=?,status=? WHERE id=?', (at, status, key))

    def command(self, *args, code=0):
        self.desk._save_file()
        out, err = io.StringIO(), io.StringIO()
        with patch('sys.stdin', io.StringIO(PASSWORD + '\n')), redirect_stdout(out), redirect_stderr(err):
            result = __main__.main(self.args + list(args))
        self.assertEqual(result, code, err.getvalue())
        for secret in (URL, PIN, PASSWORD, 'proxy.invalid', 'secret1', 'secret2', 'acc_'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        self.assertFalse(out.getvalue() if code == 2 else err.getvalue())
        return json.loads(err.getvalue() if code == 2 else out.getvalue())

    def write(self, *tokens, code=0, window='last_24h', credentials=True):
        return self.command('--window', window, '--select', *tokens, '--output', str(self.output),
                            *(['--confirm-credentials'] if credentials else []), code=code)

    def test_select_in_caller_order_and_confirm_plaintext(self):
        for i in range(3):
            self.observe(i, 300)
            self.observe(i, 100)
        self.desk._save_file()
        before = (self.data / file_vault.FILENAME).read_bytes()
        rows = self.command('--window', 'two_24h')['rows']
        self.assertEqual(len(rows), 3)
        self.assertTrue(all((r['exit_family'], r['target_family'], r['previous_at']) ==
                            (6, 6, self.now - 300) for r in rows))
        tokens = [r['token'] for r in rows if r['auth']][::-1]
        self.assertEqual(self.write(*tokens, window='two_24h', credentials=False, code=2)['error'],
                         'confirmation_required')
        self.assertFalse(self.output.exists())
        self.assertEqual(self.write(*tokens, window='two_24h')['exported'], 2)
        payload = self.output.read_text().splitlines()
        self.assertEqual({personal.parse_entry(line).username for line in payload}, {'first', 'second'})
        for row, line in zip([r for r in rows if r['auth']][::-1], payload):
            key = self.items[row['file_row'] - 1]['id']
            self.assertEqual(self.desk.handle('export', dict(ids=[key], include_credentials=True,
                                                             confirm=True))['content'], line + '\n')
        if os.name == 'posix':
            self.assertFalse(self.output.stat().st_mode & 0o077)
        self.assertEqual(self.write(*tokens, window='two_24h', code=2)['error'], 'output_exists')
        self.assertEqual(self.output.read_text().splitlines(), payload)
        self.assertEqual((self.data / file_vault.FILENAME).read_bytes(), before)

    def test_same_profile_same_attempt_and_consecutive_evidence(self):
        self.observe(0, 100, family=4)
        self.observe(0, 30, rule=URL)
        self.observe(1, 150)
        self.observe(1, 100, family=None)
        self.observe(1, 40)
        self.observe(2, 100)
        self.observe(2, 50, status='timeout')
        self.assertEqual(self.command('--window', 'two_24h', code=3)['rows'], [])
        row, = self.command()['rows']
        self.assertEqual(row['file_row'], 2)
        self.assertEqual(self.write(row['token'], window='last_7d', code=2)['error'], 'selection_changed')
        self.assertEqual(self.command('--ipv6', PIN + '0', code=2)['error'], 'invalid_target')
        self.assertEqual(self.command('--target', URL + '/other', code=2)['error'], 'profile_not_found')
        self.assertFalse(self.output.exists())

    def test_expiry_and_policy_rechecked_before_publication(self):
        self.observe(0, history.DAY)
        self.observe(1, 10)
        tokens = [r['token'] for r in self.command()['rows']]
        self.assertEqual(len(tokens), 2)
        from proxy_workbench.workspace import transfer
        original = transfer._write_exclusive

        def expire(*args):
            original(*args)
            self.clock.return_value += 1

        with patch.object(transfer, '_write_exclusive', side_effect=expire):
            self.assertEqual(self.write(*tokens, code=2)['error'], 'selection_changed')
        self.assertEqual(list(self.home.iterdir()), [self.data])
        self.assertEqual(self.write(*tokens, code=2)['error'], 'selection_changed')
        self.clock.return_value = self.now
        (self.data / 'denylist.txt').write_text(self.items[0]['proxy'] + '\n')
        self.assertEqual(self.write(*tokens, code=2)['error'], 'selection_changed')
        self.assertFalse(self.output.exists())

    def test_other_rules_and_changed_revision_rejected_as_a_batch(self):
        second = dict(SPEC, expected_status=201)
        self.desk.handle('profile-save', dict(second, storage='file', name='different'))
        self.observe(0, 30)
        self.observe(1, 20, rule=personal_profiles.validate(second)[1]['targets'][0])
        rows = self.command()['rows']
        self.assertEqual(len(rows), 2)
        tokens = [r['token'] for r in rows]
        self.assertEqual(self.write(*tokens, code=2)['error'], 'mixed_profiles')
        self.assertEqual(self.write(tokens[0], tokens[0], code=2)['error'], 'invalid_selection')
        row = next(r for r in rows if r['auth'])
        key = self.items[row['file_row'] - 1]['id']
        self.desk.handle('rotate', dict(ids=[key], password='newSecret'))
        self.assertEqual(self.write(row['token'], code=2)['error'], 'selection_changed')
        self.assertFalse(self.output.exists())
