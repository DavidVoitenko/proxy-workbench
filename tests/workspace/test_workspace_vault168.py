"""Verify a restored personal vault on synthetic files, without Desktop or OS secrets."""
from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from proxy_workbench.workspace import transfer
from tests.support.offline_guard import offline_network


TRANSFER = 'synthetic-transfer-phrase'
VAULT = 'synthetic-vault-phrase'
PRIVATE = 'synthetic-private-marker'
HOST = 'fixture.invalid'
CLI = [sys.executable, '-B', '-m', 'proxy_workbench.workspace_transfer']


class RestoredVault(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(self.root)))
        self.source = self.root / 'source'
        self.target = self.root / PRIVATE
        self.bundle = self.root / 'archive.pwbws'
        self.source.mkdir()
        (self.source / 'gui-settings.json').write_text(json.dumps(gui.defaults()))
        self.paths = ['--bundle', str(self.bundle), '--target', str(self.target)]

    def create_vault(self, *, shared_ref=False):
        with closing(personal.PersonalDesk(self.source, system_vault_factory=lambda: None, file_only=True)) as desk:
            desk.handle('vault-create', dict(password=VAULT, confirm=True))
            ticket = desk.handle('preview', dict(text=f'{HOST}:8080:fixture-login:fixture-password\n{HOST}:8081'))
            desk.handle('import', dict(ticket=ticket['ticket'], storage='file', note=PRIVATE))
            store = desk._store('file')
            provider_sync._setup(store.conn)
            if shared_ref:
                ref, = store.vault.refs()
            else:
                ref = secrets.new_reference()
                store.vault.stage(ref, secrets.SecretPayload('webshare', 'fixture-token', 'fixture-only'))
                store.vault.mark_ready(ref)
            store.conn.execute("INSERT INTO provider_account VALUES('webshare', ?, 0, 0, 0, '')", (ref,))

    def restore(self):
        digest = transfer.pack(self.source, self.bundle, TRANSFER, confirm=True)['artifact_sha256']
        transfer.restore(self.bundle, self.target, TRANSFER, confirm_sha256=digest)
        self.args = ['verify', *self.paths, '--expected-sha256', digest, '--check-vault']

    def snapshot(self):
        return {path: (transfer._stat_stamp(path.stat()), path.read_bytes() if path.is_file() else None)
                for path in self.root.rglob('*')}

    def assert_private(self, output):
        for marker in (TRANSFER, VAULT, PRIVATE, HOST, 'fixture-login', 'fixture-password', 'fixture-token', 'sec_'):
            self.assertNotIn(marker.encode(), output)

    def refusal(self, code, phrases, *, tty=True):
        with patch.object(transfer.sys, 'stdin', io.StringIO()) as stream, \
                patch.object(transfer.getpass, 'getpass', side_effect=phrases) as ask, \
                redirect_stdout(io.StringIO()) as out:
            stream.isatty = lambda: tty
            self.assertEqual(transfer.main(self.args), 1)
            self.assert_private(out.getvalue().encode())
            result = json.loads(out.getvalue())
            self.assertEqual(result['code'], code)
            self.assertFalse(result['ok'])
            self.assertNotIn('vault_verified', result)
            if code == 'cancelled':
                self.assertNotIn('stdin', result['error'])
            return ask.call_count

    @unittest.skipUnless(hasattr(os, 'openpty'), 'requires an isolated pseudo-terminal')
    def test_module_round_trip_hidden_prompts_and_unchanged_files(self):
        import termios

        self.create_vault()

        def cli(*args):
            result = subprocess.run([*CLI, *args, '--passphrase-stdin'], input=TRANSFER + '\n',
                                    text=True, capture_output=True, timeout=30, check=True)
            self.assertEqual(result.stderr, '')
            return json.loads(result.stdout)

        digest = cli('pack', '--source', self.source, '--output', self.bundle, '--confirm')['artifact_sha256']
        cli('restore', *self.paths, '--confirm-sha256', digest)
        args = ['verify', *self.paths, '--expected-sha256', digest]
        before = self.snapshot()
        ordinary = cli(*args)
        self.assertNotIn('vault_verified', ordinary)
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        transcript = bytearray()
        with subprocess.Popen([*CLI, *args, '--check-vault'], stdin=slave, stderr=slave,
                              stdout=subprocess.PIPE, start_new_session=True) as process:
            try:
                for prompt, phrase in [(b'Transfer passphrase: ', TRANSFER), (b'Personal vault passphrase: ', VAULT)]:
                    while prompt not in transcript:
                        self.assertTrue(select.select([master], [], [], 10)[0], 'terminal prompt timed out')
                        transcript.extend(os.read(master, 2048))
                    self.assertFalse(termios.tcgetattr(slave)[3] & termios.ECHO)
                    os.write(master, phrase.encode() + b'\n')
                out, _ = process.communicate(timeout=20)
                while select.select([master], [], [], 0)[0]:
                    transcript.extend(os.read(master, 2048))
                self.assert_private(transcript + out)
                self.assertEqual(transcript.count(b'passphrase: '), 2)
                self.assertEqual(process.returncode, 0, out)
                self.assertEqual(json.loads(out), dict(ordinary, vault_verified=True))
            finally:
                if process.poll() is None:
                    process.kill()
        self.assertEqual(self.snapshot(), before)

    def test_no_vault_no_terminal_unsupported_platform_and_forbidden_arguments(self):
        self.restore()
        self.assertEqual(self.refusal('vault_missing', [TRANSFER]), 1)
        self.assertEqual(self.refusal('terminal_required', [], tty=False), 0)
        with patch.object(transfer.sys, 'platform', 'unknown'):
            self.assertEqual(self.refusal('unsupported_platform', []), 0)
        for extra in (['--passphrase-stdin'], ['--vault-passphrase', PRIVATE]):
            result = subprocess.run([*CLI, *self.args, *extra], input=b'', capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr)['code'], 'invalid_arguments')
            self.assert_private(result.stdout + result.stderr)

    def test_matching_damaged_envelope_fails_only_the_opt_in_check(self):
        (self.source / file_vault.FILENAME).write_bytes(file_vault.MAGIC + b'x' * 64)
        self.restore()
        before = self.snapshot()
        self.assertTrue(transfer.verify(self.bundle, self.target, TRANSFER, expected_sha256=self.args[-2])['match'])
        self.assertEqual(self.refusal('vault_check_failed', [TRANSFER, VAULT]), 2)
        self.assertEqual(self.snapshot(), before)

    def test_openable_but_inconsistent_provider_and_access_ownership(self):
        self.create_vault(shared_ref=True)
        self.restore()
        before = self.snapshot()
        with patch.object(file_vault.FileVault, 'get') as read, patch.object(file_vault.FileVault, 'save') as save:
            self.assertEqual(self.refusal('vault_check_failed', [TRANSFER, VAULT]), 2)
            read.assert_not_called()
            save.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_in_memory_only_and_recheck_after_open(self):
        self.create_vault()
        self.restore()
        check = transfer._check_vault_index
        storage = {}

        def verify_then_change(conn, vault):
            storage.update(databases=[row[2] for row in conn.execute('PRAGMA database_list')],
                           temporary=conn.execute('PRAGMA temp_store').fetchone()[0],
                           read_only=conn.execute('PRAGMA query_only').fetchone()[0])
            check(conn, vault)
            self.bundle.touch()
            (self.target / 'workbench.lock').touch()

        with patch.object(transfer, '_check_vault_index', side_effect=verify_then_change) as checked, \
                patch.object(file_vault.FileVault, 'get') as read, patch.object(file_vault.FileVault, 'save') as save:
            self.assertEqual(self.refusal('source_changed', [TRANSFER, VAULT]), 2)
            checked.assert_called_once()
            self.assertTrue(storage['databases'])
            self.assertFalse(any(storage['databases']))
            self.assertEqual((storage['temporary'], storage['read_only']), (2, 1))
            conn, vault = checked.call_args.args
            self.assertEqual(vault.path, self.target / file_vault.FILENAME)
            self.assertTrue(vault.locked)
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute('SELECT 1')
            read.assert_not_called()
            save.assert_not_called()

    def test_wrong_phrase_and_unavailable_hidden_input_do_not_retry(self):
        self.create_vault()
        self.restore()
        before = self.snapshot()
        self.assertEqual(self.refusal('vault_check_failed', [TRANSFER, TRANSFER]), 2)

        def no_echo_unavailable(prompt):
            if prompt.startswith('Transfer'):
                return TRANSFER
            warnings.warn(PRIVATE, transfer.getpass.GetPassWarning)
            return VAULT

        self.assertEqual(self.refusal('cancelled', no_echo_unavailable), 2)
        self.assertEqual(self.snapshot(), before)

    def test_only_open_after_full_match_and_stable_prompt(self):
        self.create_vault()
        self.restore()
        settings = self.target / 'gui-settings.json'
        original = settings.read_bytes()
        settings.write_bytes(b'{}')
        with patch.object(file_vault, 'FileVault') as opened:
            self.assertEqual(self.refusal('workspace_mismatch', [TRANSFER]), 1)
            settings.write_bytes(original)

            def changed(prompt):
                if prompt.startswith('Transfer'):
                    return TRANSFER
                (self.target / 'desktop-instance.lock').touch()
                return VAULT

            self.assertEqual(self.refusal('source_changed', changed), 2)
            opened.assert_not_called()
