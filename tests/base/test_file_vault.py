"""Temporary encrypted private indexes, never the owner's storage or keychain."""
from pathlib import Path
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal
from tests.support.web_support import ServerFixture


PHRASE = 'never print the test phrase'
SECRET = 'synthetic-vault-canary'
LOGIN = 'synthetic-vault-account'
HOST = 'fixture.invalid'
NOTE = 'sensitive-ticket-number'
TOKEN = 'synthetic-api-key'


class FileVaultTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / file_vault.FILENAME
        self.restart()

    def restart(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)

    def call(self, operation, **body):
        return self.desk.handle(operation, body)

    def create(self):
        self.assertTrue(self.call('vault-create', password=PHRASE, confirm=True)['unlocked'])

    def add(self, storage='file'):
        ticket = self.call('preview', text=f'{HOST}:8080:{LOGIN}:{SECRET}')['ticket']
        result = self.call('import', storage=storage, ticket=ticket, note=NOTE)
        return next(x['id'] for x in result['items'] if x['storage'] == storage)

    def assert_encrypted(self):
        raw = self.path.read_bytes()
        self.assertTrue(raw.startswith(file_vault.MAGIC))
        for marker in (PHRASE, SECRET, LOGIN, NOTE, HOST, TOKEN, 'SQLite format'):
            self.assertNotIn(marker.encode(), raw)
        self.assertEqual(list(self.home.iterdir()), [self.path])
        return raw

    def test_create_lock_restart_rotate_and_delete(self):
        status = self.call('vault-status')
        self.assertEqual(status, {'exists':False, 'unlocked':False, 'supported':True})
        self.create()
        item = self.add()
        original = self.assert_encrypted()
        self.call('vault-lock')
        self.assertEqual(self.call('list')['items'], [])
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
            self.call('export', ids=[item], include_credentials=True, confirm=True)
        self.desk.close()
        self.restart()
        self.assertFalse(self.call('vault-status')['unlocked'])
        self.call('vault-unlock', password=PHRASE)
        self.assertEqual(self.call('list')['items'][0]['note'], NOTE)
        self.assertNotIn(SECRET, self.call('export', ids=[item])['content'])
        self.assertIn(SECRET, self.call('export', ids=[item], include_credentials=True, confirm=True)['content'])
        self.call('rotate', ids=[item], password='only-for-tests')
        after = self.assert_encrypted()
        n = len(file_vault.MAGIC) + file_vault.SALT
        self.assertNotEqual(original[n:n+12], after[n:n+12])
        self.call('vault-lock')
        self.call('vault-unlock', password=PHRASE)
        self.assertIn('only-for-tests', self.call('export', ids=[item], include_credentials=True, confirm=True)['content'])
        self.call('delete', ids=[item])
        self.call('vault-lock')
        self.call('vault-unlock', password=PHRASE)
        self.assertFalse(self.call('list')['items'])
        self.assertFalse(self.desk._file.refs())

    def test_password_and_corruption_never_overwrite_an_existing_file(self):
        with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
            self.call('vault-create', password=PHRASE)
        with self.assertRaisesRegex(personal.PersonalError, 'vault_password'):
            self.call('vault-create', password='too short', confirm=True)
        self.assertFalse(self.path.exists())
        self.create()
        self.add()
        self.call('vault-lock')
        saved = self.assert_encrypted()
        with self.assertRaisesRegex(personal.PersonalError, 'vault_exists'):
            self.create()
        with self.assertRaisesRegex(personal.PersonalError, 'vault_unauthorized'):
            self.call('vault-unlock', password=PHRASE + 'wrong')
        self.assertEqual(self.path.read_bytes(), saved)
        for damaged in (saved[:-1], saved[:-1] + bytes([saved[-1] ^ 16]), b'unknown-version'):
            self.path.write_bytes(damaged)
            with self.assertRaisesRegex(personal.PersonalError, 'vault_unauthorized'):
                self.call('vault-unlock', password=PHRASE)
            self.assertFalse(self.call('vault-status')['unlocked'])
            self.assertEqual(self.path.read_bytes(), damaged)

    def test_write_failure_or_concurrent_replacement_locks_and_recovers(self):
        self.create()
        item = self.add()
        saved = self.assert_encrypted()
        with patch.object(file_vault.os, 'replace', side_effect=OSError(SECRET)):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_write'):
                self.call('delete', ids=[item])
        self.assertEqual(self.assert_encrypted(), saved)
        self.assertFalse(self.call('vault-status')['unlocked'])
        self.call('vault-unlock', password=PHRASE)
        self.assertEqual(self.call('list')['items'][0]['id'], item)
        self.path.write_bytes(b'other writer')
        with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
            self.call('update', ids=[item], note='Changed')
        self.assertEqual(self.path.read_bytes(), b'other writer')

    def test_file_backed_provider_and_listener_lifecycle(self):
        self.create()
        def fake(request):
            self.assertEqual(request.headers.get('Authorization'), 'Token ' + TOKEN)
            return httpx.Response(200, json=dict(count=1, next=None, results=[dict(id='d-1',
                proxy_address='11.22.33.44', port=8080, username=LOGIN, password=SECRET, valid=True)]))
        self.desk.sync.transport = httpx.MockTransport(fake)
        plan = self.call('provider-preview', storage='file', key=TOKEN)
        self.call('provider-connect', storage='file', ticket=plan['ticket'], automatic=True, confirm=True)
        self.assert_encrypted()
        self.assertIsNotNone(self.desk.sync.timer)
        self.call('vault-lock')
        self.assertIsNone(self.desk.sync.timer)
        self.call('vault-unlock', password=PHRASE)
        self.assertEqual(self.call('provider-refresh', storage='file')['unchanged'], 1)
        item = self.call('list')['items'][0]
        self.assertTrue(item['managed'])
        self.desk._db['file'].execute("UPDATE personal SET status='passed'")
        self.call('connect', ids=[item['id']], confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'disconnect_first'):
            self.call('vault-lock')
        self.call('disconnect')
        self.call('provider-disconnect', storage='file', confirm=True)
        self.call('vault-lock')
        self.call('vault-unlock', password=PHRASE)
        self.assertFalse(self.call('provider-status', storage='file')['connected'])
        self.assertEqual(len(self.desk._file.refs()), 1)

    def test_external_replacement_after_rename_is_not_adopted_as_our_file(self):
        self.create()
        item = self.add()
        rename = os.replace

        def replaced(source, target):
            rename(source, target)
            self.path.write_bytes(b'other writer')

        with patch.object(file_vault.os, 'replace', side_effect=replaced):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
                self.call('update', ids=[item], note='Changed')
        self.assertFalse(self.call('vault-status')['unlocked'])
        self.assertEqual(self.path.read_bytes(), b'other writer')

    def test_flushes_data_before_rename_and_directory_after_it(self):
        self.create()
        events = []
        rename = os.replace

        def save(source, dest):
            events.append('rename')
            rename(source, dest)

        with patch.object(file_vault, '_durable_file', side_effect=lambda fd: events.append('file')), \
                patch.object(file_vault.os, 'replace', side_effect=save), \
                patch.object(file_vault, '_sync_directory', side_effect=lambda p: events.append('parent')):
            self.add()
        self.assertEqual(events, ['file', 'rename', 'parent'])

    def test_failed_listener_close_cannot_leave_decrypted_data_after_write_failure(self):
        self.create()
        item = self.add()
        old = self.desk._file
        from proxy_workbench.proxies.own.gateway import _ProviderSlots
        self.desk.listener = SimpleNamespace(access_id='different', gateway=SimpleNamespace(vault=old),
                                             storage='file', slots=_ProviderSlots('test', None),
                                             info=lambda: {'id': 'different'})
        try:
            with patch.object(self.desk, '_close_listener', side_effect=personal.PersonalError('busy')), \
                    patch.object(file_vault.os, 'replace', side_effect=OSError(SECRET)):
                with self.assertRaisesRegex(personal.PersonalError, 'vault_write'):
                    self.call('update', ids=[item], note='Changed')
                self.assertFalse(self.call('vault-status')['unlocked'])
                self.assertTrue(old.locked)
                self.assertIsNone(old._cipher)
        finally:
            self.desk.listener = None

    def test_close_saves_results_even_after_join_timeout(self):
        self.create()
        self.add()
        self.desk._db['file'].execute("UPDATE personal SET status='passed'")
        self.desk.worker = SimpleNamespace(is_alive=lambda:True, join=lambda timeout:None)
        with patch.object(self.desk, '_close_listener', side_effect=personal.PersonalError('busy')):
            self.desk.close()
        self.assertIsNone(self.desk._file)
        self.restart()
        self.call('vault-unlock', password=PHRASE)
        self.assertEqual(self.call('list')['items'][0]['status'], 'passed')

    def test_mixed_edits_are_refused_before_any_change(self):
        self.create()
        one, two = self.add(), self.add('session')
        with self.assertRaisesRegex(personal.PersonalError, 'mixed_storage'):
            self.call('delete', ids=[one, two])
        self.assertEqual(len(self.call('list')['items']), 2)

    def test_gui_refuses_untrusted_creation_and_never_echoes_a_passphrase(self):
        server = ServerFixture(self.home / 'gui')
        self.addCleanup(server.close)
        body = dict(password=PHRASE, confirm=True)
        path = '/api/personal/vault-create'
        response = server.client.post(path, headers={'X-Workbench-Token':''}, json=body)
        self.assertEqual(response.status_code, 403)
        self.assertFalse((server.app.data / file_vault.FILENAME).exists())
        for action, payload, expected in [('create',body,200), ('lock',{},200),
                                           ('unlock',dict(password=PHRASE+'bad'),400), ('unlock',body,200)]:
            reply = server.client.post('/api/personal/vault-'+action, json=payload)
            self.assertEqual(reply.status_code, expected)
            self.assertNotIn(PHRASE, reply.text)
            self.assertEqual(reply.headers['cache-control'], 'no-store')
