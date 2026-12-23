"""Desktop saved manual checks with real encrypted files and no network."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check, recovery as personal_recovery
from tests.support.offline_guard import offline_network


TARGET = 'https://qa.invalid/ready'
PHRASE = 'synthetic-vault-passphrase'
PASSWORD = 'synthetic-secret-marker'


@unittest.skipUnless(file_vault.supported(), 'requires an encrypted SQLite vault')
class SavedChecks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open_desk(create=True)
        self.attempts = []

        async def passed(store, access, *args, **kwargs):
            self.attempts.append(access.id)
            return 'passed', 10, None, 'passed', 0, None

        self.enterContext(patch.object(personal_check, 'check_one', passed))

    def open_desk(self, *, create=False):
        if not create:
            self.desk.close()
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-create' if create else 'vault-unlock', dict(password=PHRASE, confirm=True))

    def add(self, count):
        lines = '\n'.join(f'owned.invalid:{10000 + i}:fixture{i}:{PASSWORD}' for i in range(count))
        ticket = self.desk.handle('preview', dict(text=lines))['ticket']
        # The synthetic credentials all have the same password. Compute its
        # verifier once during fixture setup. Vault encryption is unmodified.
        with patch.object(secrets, 'make_verifier', return_value=secrets.make_verifier(PASSWORD)):
            rows = self.desk.handle('import', dict(storage='file', ticket=ticket))['items']
        self.assertEqual(len(rows), count)
        return [row['id'] for row in rows]

    def check(self, **body):
        encodings = bindings = 0
        unpack = file_vault.asdict
        digest = personal_recovery._digest

        def count(payload):
            nonlocal encodings
            encodings += 1
            return unpack(payload)

        def identify(salt, kind, *values):
            nonlocal bindings
            if kind == 'access':
                bindings += 1
            return digest(salt, kind, *values)

        with patch.object(file_vault, 'asdict', count), patch.object(personal_recovery, '_digest', identify):
            self.desk.handle('check-resume' if 'token' in body else 'check', dict(body, target=TARGET),
                             launch_limits=dict(workers=1, rate=10))
            self.desk.worker.join(20)
            self.assertFalse(self.desk.running)
        return encodings, bindings

    def test_failed_group_resumes_only_unconfirmed_rows_after_reopening(self):
        ids = self.add(640)
        chosen = ids[543::-1]
        old = self.desk._file
        publish = file_vault.os.replace
        nonces = []

        def interrupt(source, dest):
            if Path(dest) == old.path:
                with Path(source).open('rb') as handle:
                    handle.seek(len(old.header))
                    nonces.append(handle.read(file_vault.NONCE))
                if len(nonces) == 4:  # Initial plan, two durable groups, failed third.
                    raise OSError('synthetic failure')
            return publish(source, dest)

        with patch.object(file_vault.os, 'replace', interrupt):
            work = self.check(ids=chosen, keep_remaining=True)
        self.assertEqual(work, (2 * len(ids), len(chosen)))
        self.assertEqual(len(set(nonces)), 4)
        self.assertTrue(old.locked)
        self.assertIsNone(old._packed_credentials)
        self.assertEqual(self.attempts, chosen[:48])
        self.assertEqual(self.desk.handle('check-progress', {})['progress']['checked'], 32)
        self.assertEqual(list(self.home.iterdir()), [old.path])
        self.assertNotIn(PASSWORD.encode(), old.path.read_bytes())

        self.open_desk()
        paused = self.desk.handle('list', {})
        plan, = paused['saved_checks']
        self.assertEqual(plan['pending'], 512)
        self.assertEqual({r['id'] for r in paused['items'] if r['status'] == 'passed'}, set(chosen[:32]))
        self.attempts.clear()
        self.assertEqual(self.check(token=plan['token'], confirm=True), (len(ids), len(ids)))
        self.assertEqual(self.attempts, chosen[32:])
        self.assertIsNone(self.desk._file._packed_credentials)
        self.open_desk()
        done = self.desk.handle('list', {})
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(len(self.desk._file.refs()), len(ids))
        selected = set(chosen)
        for row in done['items']:
            self.assertEqual((row.get('history') or {}).get('checks_7d', 0), int(row['id'] in selected))

    def test_reuse_rechecks_readiness_rotation_and_committed_membership(self):
        first, second = self.add(2)
        store = self.desk._store('file')
        vault, conn = store.vault, store.conn
        ref = store.require(first).secret_ref
        vault.reuse_check_credentials(True)

        def checkpoint():
            conn.execute('UPDATE personal SET status=? WHERE id=?', ('passed', first))
            vault.save(conn)

        checkpoint()
        with patch.object(vault, 'state', return_value='missing'):
            with self.assertRaisesRegex(file_vault.VaultError, 'invalid_record'):
                checkpoint()
        vault.stage(ref, replace(vault.get(ref), password='another-fixture'))
        vault.mark_ready(ref)
        checkpoint()
        # Leave a ready orphan in RAM while removing only its committed reference.
        conn.execute('DELETE FROM personal WHERE id=?', (second,))
        conn.execute('DELETE FROM accesses WHERE id=?', (second,))
        checkpoint()
        self.open_desk()
        self.assertEqual(self.desk._file.refs(), [ref])
        self.assertEqual(self.desk._file.get(ref).password, 'another-fixture')
        self.assertIsNone(vault._packed_credentials)
