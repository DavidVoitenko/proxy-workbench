"""Encrypted import through Desktop, with synthetic accounts and loopback only."""
from contextlib import closing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


PHRASE = 'synthetic-import-passphrase'
SECRET = 'synthetic-password'
LOGIN = 'synthetic-login'
ROWS = '\n'.join((f'socks5://{LOGIN}-1:{SECRET}@node.invalid:8080', 'node.invalid:8000',
                  f'socks5://{LOGIN}-2:{SECRET}@node.invalid:8080',
                  f'node.invalid:8001:{LOGIN}-3:{SECRET}-3'))


@unittest.skipUnless(file_vault.supported(), 'requires encrypted SQLite')
class EncryptedImport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / file_vault.FILENAME
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.api('vault-create', password=PHRASE, confirm=True)

    def api(self, action, status=200, **body):
        response = self.server.client.post('/api/personal/' + action, json=body)
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in (SECRET, LOGIN, PHRASE):
            self.assertNotIn(marker.encode(), response.content)
        return response.json()

    def test_batch_is_on_disk_before_response_and_retry_never_overwrites(self):
        ticket = self.api('preview', text=ROWS)['ticket']
        with patch.object(self.desk, 'listing', side_effect=RuntimeError(SECRET)):
            self.assertEqual(self.api('import', 409, storage='file', ticket=ticket)['code'], 'unavailable')
        # Locking or closing the first desk would itself trigger a save.
        with closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)) as other:
            other.handle('vault-unlock', dict(password=PHRASE))
            items = other.handle('list', {})['items']
            self.assertEqual([row['auth'] for row in items], [True, False, True, True])
            store = other._store('file')
            payloads = [store.vault.get(store.require(item['id']).secret_ref) for item in items if item['auth']]
            self.assertEqual(len({p.verifier.split('$')[2] for p in payloads}), 3)
            for i, payload in enumerate(payloads, 1):
                self.assertEqual(payload.username, f'{LOGIN}-{i}')
                self.assertTrue(payload.verifier.startswith(f'pbkdf2_sha256${secrets.VERIFIER_ITERATIONS}$'))
                self.assertTrue(payload.matches(SECRET if i < 3 else SECRET + '-3'))
        before = self.file.read_bytes()
        for marker in (SECRET, LOGIN, PHRASE):
            self.assertNotIn(marker.encode(), before)
        self.assertEqual(self.api('import', 409, storage='file', ticket=ticket)['code'], 'preview_expired')
        repeat = self.api('preview', text=ROWS.replace(SECRET, SECRET + '-changed'))['ticket']
        with patch.object(secrets, 'make_verifier', side_effect=AssertionError):
            retry = self.api('import', storage='file', ticket=repeat)
        self.assertEqual((retry['skipped'], retry['added']), (4, 0))
        self.assertEqual(retry['items'], items)
        self.assertEqual(self.file.read_bytes(), before)

    def test_worker_failure_rolls_back_ordered_staging_and_consumes_ticket(self):
        before = self.file.read_bytes()
        ticket = self.api('preview', text=ROWS)['ticket']
        barrier = threading.Barrier(2, timeout=5)
        original = secrets.make_verifier
        staged_by = []
        stage = self.desk._file.stage

        def derive(password):
            if password.endswith('-3'):
                raise RuntimeError(SECRET)
            barrier.wait()
            return original(password)

        def track(*args):
            staged_by.append(threading.current_thread())
            return stage(*args)

        with (patch.object(secrets.os, 'process_cpu_count', create=True, return_value=2),
              patch.object(secrets, 'make_verifier', derive),
              patch.object(self.desk._file, 'stage', track)):
            self.assertEqual(self.api('import', 409, storage='file', ticket=ticket)['code'], 'unavailable')
        self.assertEqual(len(staged_by), 2)
        self.assertIs(staged_by[0], staged_by[1])
        self.assertEqual(self.api('import', 409, storage='file', ticket=ticket)['code'], 'preview_expired')
        self.assertEqual(self.api('list')['items'], [])
        self.assertFalse(self.desk._file.refs())
        self.assertFalse(self.desk._db['file'].in_transaction)
        self.assertFalse(self.desk._db['file'].execute('SELECT 1 FROM endpoints').fetchone())
        self.assertEqual(self.file.read_bytes(), before)

    def test_empty_histories_are_independent_and_preserve_checked_rows(self):
        ticket = self.api('preview', text='seen.invalid:8100')['ticket']
        item, = self.api('import', storage='file', ticket=ticket)['items']
        conn = self.desk._db['file']
        conn.execute("UPDATE personal SET checked_at=1,status='passed'")
        lines = '\n'.join(f'node-{i}.invalid:8000' for i in range(1000))
        ticket = self.api('preview', text=lines)['ticket']
        with patch.object(personal_history, '_stability_window', wraps=personal_history._stability_window) as windows:
            result = self.api('import', storage='file', ticket=ticket)
        self.assertEqual(windows.call_count, 2)
        self.assertEqual(result['summary']['total'], 1001)
        histories = personal_history.summary(conn)
        self.assertEqual(histories.pop(item['id'])['last_ok'], 1)
        self.assertEqual(len({id(row['sites']) for row in histories.values()}), 1000)
        self.assertEqual(len({id(row['stability_7d']['failure_periods']) for row in histories.values()}), 1000)
        for key in list(histories)[::100]:
            self.assertEqual(histories[key], personal_history.summary(conn, access_ids=[key])[key])
