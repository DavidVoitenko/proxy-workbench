"""Read Desktop dual checks from an encrypted synthetic vault with all network I/O blocked."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import history_family as family
from proxy_workbench.workspace import transfer as workspace_transfer
from proxy_workbench.sites.ipv6_pair_export import ReferenceError, export_dual
from tests.proxies.own import test_ipv6gateway208 as vault
from tests.sites.test_ipv6_pair197 import V4


@unittest.skipUnless(file_vault.supported(), 'Encrypted file support required')
class DualVault(unittest.TestCase):
    command = vault.IPv6Selection.command

    def setUp(self):
        vault.IPv6Selection.setUp(self)
        self.args.extend(['--ipv4', V4])
        self.options = dict(data=self.data, password=vault.PASSWORD, target=vault.URL, ipv4=V4, ipv6=vault.PIN)

    def start(self, age, indices=(0, 1, 2), *, outcomes=None, echo=False):
        items = [self.items[index] for index in indices]
        values = [vault.URL, V4, vault.PIN]
        body = dict(ids=[item['id'] for item in items], expected_accesses=[['file', 1]] * len(items),
                    target=vault.URL, ipv4=V4, ipv6=vault.PIN, target_echo=echo)
        self.clock.return_value = self.now - age
        ticket = self.desk.handle('family-check', dict(body, action='preview'))['ticket']
        # Use Desktop's own start markers, service identity and history writer.
        # Replace transport with local results, including wholly skipped rows.
        with patch.object(self.desk, '_worker'):
            self.desk.handle('family-check', dict(body, action='start', ticket=ticket,
                                                  trust_proxies=True, confirm_owned=values))
            self.desk.worker.join()
        queue = self.desk._check_queue
        self.desk._check_queue = None
        for item, index in zip(items, indices):
            for version, status in zip((4, 6), (outcomes or {}).get(index, ('passed', 'passed'))):
                self.clock.return_value += .1
                family.save_attempt(self.conn, item, queue.run, queue.started, queue.code, version,
                                    status, 1, 2, echo=(version, b'x' * 32) if echo else None)
        self.clock.return_value = self.now
        self.desk._save_file()
        return queue.run

    def write(self, *tokens, code=0):
        return self.command('--select', *tokens, '--output', str(self.output), '--confirm-credentials', code=code)

    def test_preview_cli_to_python_and_back(self):
        self.start(200)
        run = self.start(20)
        before = (self.data / file_vault.FILENAME).read_bytes()
        preview = self.command()
        self.assertEqual(preview, export_dual(**dict(self.options, ipv6=vault.PIN.upper())))
        self.assertEqual(preview['require'], 'two_dual')
        rows = preview['rows']
        self.assertEqual([row['file_row'] for row in rows], [1, 2, 3])
        self.assertTrue(all((row['run'], row['previous_started'], row['started']) ==
                            (run, self.now - 200, self.now - 20) for row in rows))
        tokens = [row['token'] for row in reversed(rows) if row['auth']]
        with self.assertRaisesRegex(ReferenceError, 'confirmation_required'):
            export_dual(**self.options, select=tokens, output=self.output)
        self.assertFalse(self.output.exists())
        result = export_dual(**self.options, select=tokens, output=self.output, confirm_credentials=True)
        self.assertEqual(result, dict(exported=2, require='two_dual'))
        expected = [self.items[row['file_row'] - 1]['id'] for row in reversed(rows) if row['auth']]
        content = self.desk.handle('export', dict(ids=expected, include_credentials=True, confirm=True))['content']
        self.assertEqual(self.output.read_text(), content)
        if os.name == 'posix':
            self.assertFalse(self.output.stat().st_mode & 0o077)
        self.assertEqual(self.write(*tokens, code=2)['error'], 'output_exists')
        self.assertEqual((self.data / file_vault.FILENAME).read_bytes(), before)
        self.output = self.home / 'plain.txt'
        plain, = [row for row in export_dual(**self.options)['rows'] if not row['auth']]
        self.assertEqual(self.command('--select', plain['token'], '--output', str(self.output))['exported'], 1)
        self.assertEqual(self.output.read_text(), self.items[plain['file_row'] - 1]['proxy'] + '\n')

    def test_skipped_partial_failed_and_session_bound_echo_break_the_series(self):
        self.start(500)
        self.start(400)
        old = self.command()['rows'][0]['token']
        self.start(300, outcomes={0: (), 1: ('passed', 'interrupted'), 2: ('passed', 'timeout')})
        self.assertEqual(self.command(code=3)['rows'], [])
        self.start(200)
        self.assertEqual(self.command(code=3)['rows'], [])
        self.start(100)
        self.assertEqual(len(self.command()['rows']), 3)
        self.assertEqual(self.write(old, code=2)['error'], 'selection_changed')
        self.start(60, echo=True)
        self.start(20, echo=True)
        self.assertEqual(self.command(code=3)['rows'], [])
        self.assertFalse(self.output.exists())

    def test_require_complete_fingerprint_and_current_revision(self):
        self.start(200)
        self.start(50)
        self.assertEqual(self.command('--target', vault.URL + '/other', code=3)['rows'], [])
        self.assertEqual(self.command('--ipv4', '5.9.1.11', code=3)['rows'], [])
        self.assertEqual(self.command('--ipv6', vault.PIN[:-1] + '5', code=3)['rows'], [])
        self.assertEqual(self.command('--ipv6', vault.PIN + '1', code=2)['error'], 'invalid_target')
        rows = self.command()['rows']
        selected = next(row for row in rows if row['auth'])
        key = self.items[selected['file_row'] - 1]['id']
        self.desk.handle('rotate', dict(ids=[key], password='replacement-test'))
        self.assertEqual(self.write(selected['token'], code=2)['error'], 'selection_changed')
        self.assertEqual([r['file_row'] for r in self.command()['rows']],
                         [r['file_row'] for r in rows if r != selected])
        # Preserve the short code and make both saved identities agree with
        # one another, but disagree with the complete requested fingerprint.
        fingerprint = self.conn.execute('SELECT fingerprint FROM private_dual_starts').fetchone()[0]
        self.conn.execute('UPDATE private_dual_starts SET fingerprint=?', (fingerprint[:6] + b'x' * 26,))
        self.assertEqual(self.command(code=3)['rows'], [])

    def test_changed_vault_cancels_even_an_unaffected_row(self):
        self.start(200)
        self.start(50)
        token = next(row['token'] for row in self.command()['rows'] if not row['auth'])
        key = next(item['id'] for item in self.items if item['auth'])
        self.desk.handle('rotate', dict(ids=[key], password='replacement-test'))
        self.assertEqual(self.write(token, code=2)['error'], 'selection_changed')
        self.assertFalse(self.output.exists())

    def test_one_run_only_and_recheck_after_write(self):
        self.start(3600)
        self.start(100)
        self.start(50, (0,))
        rows = self.command()['rows']
        self.assertEqual(self.write(*(r['token'] for r in rows), code=2)['error'], 'mixed_runs')
        tokens = [row['token'] for row in rows[1:]]
        original = workspace_transfer._write_exclusive

        def expire(*args):
            original(*args)
            self.clock.return_value += 1

        with patch.object(workspace_transfer, '_write_exclusive', side_effect=expire):
            self.assertEqual(self.write(*tokens, code=2)['error'], 'selection_changed')
        self.assertEqual(list(self.home.iterdir()), [self.data])
        self.clock.return_value = self.now
        (self.data / 'denylist.txt').write_text(self.items[1]['proxy'] + '\n')
        self.assertEqual(self.write(*tokens, code=2)['error'], 'selection_changed')
        self.assertFalse(self.output.exists())

    def test_no_downgrade_to_profile_or_checkpoint_and_no_secret_in_errors(self):
        for flag, value in [('--checkpoint', 'saved'), ('--window', 'two_24h'), ('--require', 'both')]:
            self.assertEqual(self.command(flag, value, code=2)['error'], 'invalid_arguments')
        for change in (dict(ipv4=None), dict(password=None), dict(confirm_credentials=1),
                       dict(select='bad'), dict(password='incorrect private password')):
            with self.assertRaises(ReferenceError) as failure:
                export_dual(**dict(self.options, **change))
            for sensitive in [vault.PASSWORD, vault.URL, vault.PIN, 'incorrect private password', 'proxy.invalid']:
                self.assertNotIn(sensitive, str(failure.exception))
