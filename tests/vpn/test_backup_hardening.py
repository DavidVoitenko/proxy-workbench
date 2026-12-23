"""Normal Workbench copies and recovery of legacy snapshots, with synthetic markers."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

from proxy_workbench.base.storage import db
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.support.offline_guard import offline_network


MARKER = 'private_fixture_682'
GRANT = 'pwg_' + MARKER.ljust(43, 'A')
SUBSCRIPTION = 'http://127.0.0.1:41230/sub/' + GRANT


def device_list(scheme, include):
    entry = vpn_exits.parse_exit(f'{scheme}://demo:{MARKER}@example.invalid:8443',
                                 source=vpn_exits.Source.OWNER_APPROVED)
    data = vpn_devices.render_base64([entry], include_credentials=include, confirm=include)
    return dict(filename=vpn_devices.FILENAMES['base64'], content=data.to_bytes().decode())


class BackupHardeningTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / db.DB_FILENAME
        self.backups = self.home / db.BACKUP_DIRNAME
        self.target = self.home / 'recovered'
        db.migrate(self.source)

    def store(self, record):
        with closing(db.connect(self.source)) as conn:
            conn.execute("INSERT OR REPLACE INTO profiles(id, config) VALUES ('p', ?)", (json.dumps(record),))

    def test_sparse_rows_still_detect_zero_valued_keys_and_text_in_numeric_columns(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            conn.execute('CREATE TABLE legacy (id INTEGER, password, latency REAL, payload INTEGER)')
            conn.executemany('INSERT INTO legacy VALUES (?, NULL, ?, NULL)',
                             [(0, 0.0), (1, 0.25), (2, None)])
            self.assertFalse(db.database_contains_credentials(conn))
            for password, payload in ((0, None), (0.0, None), (None, GRANT),
                                      (None, json.dumps({'password': MARKER}).encode())):
                with self.subTest(kind=type(password if payload is None else payload).__name__):
                    conn.execute('UPDATE legacy SET password=?, payload=? WHERE id=2', (password, payload))
                    self.assertTrue(db.database_contains_credentials(conn))
            conn.execute('CREATE TABLE provider_account (ref INTEGER)')
            conn.execute('INSERT INTO provider_account VALUES (0)')
            conn.execute('UPDATE legacy SET password=NULL, payload=NULL')
            self.assertTrue(db.database_contains_credentials(conn))

    def test_device_material_stops_backup_before_copy_and_restore_before_destination(self):
        for index, record in enumerate((
                {'url': SUBSCRIPTION}, {GRANT: 'label'}, {'note': quote(SUBSCRIPTION, safe='')},
                device_list('https', True), device_list('socks5h', True),
                {'note': '[Interface]\nPrivateKey = ' + MARKER}, '[Peer]\nPresharedKey=' + MARKER,
                {'private_key': MARKER}, {'presharedKey': MARKER})):
            with self.subTest(index=index):
                self.store(record)
                before = db.sha256_file(self.source)
                with patch.object(db, '_copy_consistently') as copy, self.assertRaises(db.BackupError) as backup:
                    db.create_backup(self.source, self.backups, reason='manual', verify=True)
                copy.assert_not_called()
                self.assertEqual(list(self.backups.iterdir()), [])
                # A standalone database made before the guard was introduced.
                with self.assertRaises(db.BackupError) as recovery:
                    db.restore(self.source, self.target, apply=True)
                for error in (backup.exception, recovery.exception):
                    self.assertEqual(error.code, db.E_BACKUP_FAILED)
                    self.assertNotIn(MARKER, str(error))
                    self.assertNotIn('aHR0', str(error))
                    self.assertNotIn('c29j', str(error))
                self.assertFalse(self.target.exists())
                self.assertEqual(db.sha256_file(self.source), before)

    def test_integrity_checked_legacy_copy_cannot_restore_a_device_secret(self):
        self.store({'url': SUBSCRIPTION})
        legacy = self.home / 'legacy.bak'
        with closing(sqlite3.connect(self.source)) as src, closing(sqlite3.connect(legacy)) as dest:
            src.backup(dest)
        version, app_id = db.probe(legacy)
        previous = db.BackupManifest(path=str(legacy), sha256=db.sha256_file(legacy), bytes=legacy.stat().st_size,
                                     created_at=1, schema_version=version, application_id=app_id,
                                     source_path=str(self.source), reason='manual', tool='backup API')
        previous.write()
        self.assertTrue(db.verify_backup(previous))
        with self.assertRaises(db.BackupError):
            db.rollback(legacy, self.target, apply=True)
        self.assertFalse(self.target.exists())
        self.assertTrue(db.verify_backup(previous))

    def test_grant_in_metadata_never_reaches_a_manifest(self):
        with self.assertRaises(db.BackupError):
            db.create_backup(self.source, self.backups, reason=GRANT)
        self.assertFalse(self.backups.exists())
        self.target.mkdir()
        with self.assertRaises(db.BackupError):
            db.restore(self.source, self.target, apply=True, reason=SUBSCRIPTION)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_public_summary_and_password_free_device_lists_survive_restore(self):
        record = dict(grant='grt_' + 24 * '0', verifier='f' * 64, public_key='public-value',
                      preshared_key=True, private_key='***', token_ref='sec_' + 32 * 'a',
                      exports=[device_list('http', False), device_list('socks5', False)])
        self.store(record)
        backup = db.create_backup(self.source, self.backups, reason='manual', verify=True)
        self.assertTrue(db.verify_backup(backup))
        report = db.restore(backup.path, self.target, apply=True)
        self.assertTrue(report.verified)
        with closing(db.connect(report.manifest.path, read_only=True)) as conn:
            self.assertEqual(json.loads(conn.execute("SELECT config FROM profiles WHERE id='p'").fetchone()[0]),
                             record)

    def test_restore_copies_the_inspected_wal_snapshot(self):
        self.store('safe')
        scan = db.database_contains_credentials

        def commit_after_scan(reader):
            found = scan(reader)
            self.store(SUBSCRIPTION)
            return found

        with patch.object(db, 'database_contains_credentials', side_effect=commit_after_scan):
            report = db.restore(self.source, self.target, apply=True)
        self.assertTrue(report.verified)
        with closing(db.connect(report.manifest.path, read_only=True)) as conn:
            self.assertEqual(conn.execute("SELECT config FROM profiles WHERE id='p'").fetchone()[0], '"safe"')
        # A committed row may still live in the WAL rather than the main file.
        with closing(db.connect(self.source, read_only=True)) as conn:
            self.assertEqual(json.loads(conn.execute("SELECT config FROM profiles WHERE id='p'").fetchone()[0]),
                             SUBSCRIPTION)
