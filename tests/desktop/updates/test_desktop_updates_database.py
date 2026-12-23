"""Compatibility with Desktop's original schema 19 inventory bytes."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop_database as database, desktop_receipt as receipt
from tests.desktop.updates import test_backup230 as fixture


class InventoryCompatibility(unittest.TestCase):
    setUp = fixture.ContentSnapshot.setUp
    migrate = fixture.ContentSnapshot.migrate
    digest = fixture.ContentSnapshot.digest

    def test_existing_receipts_after_migration(self):
        self.conn.execute('UPDATE profiles SET config=?, revision=3, created_at=1.25, is_default=1',
                          (' {"line": "Сеть\\n🌍"}\t',))
        for endpoint in ('z', 'a'):
            self.conn.execute('INSERT INTO endpoints(id,canonical) VALUES (?,?)', (endpoint, 'address-' + endpoint))
            db.add_member(self.conn, 'mine', endpoint, now=2.5)

        home = Path(self.enterContext(TemporaryDirectory()))
        folder = home / receipt.DIRECTORY
        folder.mkdir(mode=0o700)
        raw = self.conn.serialize()
        inline = database.snapshot(raw, self.digest)
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 1024):
            stream = database.snapshot(raw, self.digest, folder=folder, directory=folder.stat())

        # Frozen before the encoder and binary fingerprint changes. A round
        # trip alone would miss a simultaneous change in both writer and reader.
        self.assertEqual(inline['sha256'], '23eb58154e4a2a264013aadcd39a36da25870a51f96e5efd3dbc3ea49fd0a0e9')
        self.assertEqual(stream['checksum'], '2ef348f73107470d9f359f72ffcac8ba94c8a5266d95082c611912c131a9e5e9')
        evidence = (folder / ('contents-' + self.digest)).read_bytes()
        self.assertEqual(hashlib.sha256(evidence).hexdigest(),
                         '50249d4766e4fa40605364e46a23638d9c4fd93b5ad7b9cf0ad08513b0508d0f')

        self.migrate(20, db.SCHEMA_VERSION)
        self.conn.execute(f'PRAGMA application_id={db.APPLICATION_ID}')
        self.conn.execute("INSERT INTO profiles(id,config) VALUES ('a','{}')")
        self.conn.execute("INSERT INTO endpoints(id,canonical) VALUES ('b','address-b')")
        db.add_member(self.conn, 'mine', 'b')

        def check_both(expected):
            (home / db.DB_FILENAME).write_bytes(self.conn.serialize())
            for baseline in (inline, stream):
                with self.subTest(format=baseline['format'], expected=expected):
                    note = dict(database_v1=baseline, recovery_sha256=self.digest)
                    self.assertEqual(database.inspect(home, note), expected)

        check_both('ready')
        self.conn.execute('BEGIN')
        self.conn.execute("UPDATE profiles SET config=config || ' ' WHERE id='p'")
        check_both('changed')
        self.conn.rollback()
        self.conn.execute("DELETE FROM membership WHERE endpoint_id='z'")
        check_both('changed')

    def test_invalid_sqlite_scalars_still_refused(self):
        for column, value in (('created_at', float('inf')), ('config', b'blob')):
            with self.subTest(column=column):
                self.conn.execute('BEGIN')
                self.conn.execute(f'UPDATE profiles SET {column}=?', (value,))
                with self.assertRaisesRegex(database.check.Refusal, 'database_not_verified'):
                    database.snapshot(self.conn.serialize(), self.digest)
                self.conn.rollback()
