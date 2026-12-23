"""Read-only comparison of a stopped workspace with its encrypted transfer."""
from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.base import file_vault, maintenance
from proxy_workbench.web import app as gui
from proxy_workbench.workspace import transfer
from tests.support.offline_guard import offline_network


PASSWORD = 'synthetic-archive-passphrase'
PRIVATE = 'synthetic-personal-marker'
ADDRESS = '192.0.2.24'


class WorkspaceVerification(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / 'source'
        self.target = self.root / PRIVATE
        self.bundle = self.root / (PRIVATE + '.pwbws')
        self.source.mkdir()
        (self.source / 'gui-settings.json').write_text(json.dumps(dict(
            gui.defaults(), watch=15, denylist=ADDRESS, attempts=4)), encoding='utf-8')
        (self.source / 'denylist.txt').write_text('192.0.2.12', encoding='utf-8')
        views = [dict(id=f'{PRIVATE}-{n}', name=f'{PRIVATE} {n}', query={'view': 'all'},
                      columns=['proxy'], created_at=42) for n in range(2)]
        (self.source / gui.VIEWS_FILE).write_text(json.dumps({'views': views}), encoding='utf-8')
        # An opaque envelope without decryptable contents must still compare.
        (self.source / file_vault.FILENAME).write_bytes(file_vault.MAGIC + b'x' * 64)
        db.migrate(self.source / db.DB_FILENAME)
        with closing(sqlite3.connect(self.source / db.DB_FILENAME, isolation_level=None)) as conn:
            db.create_collection(conn, PRIVATE, collection_id=PRIVATE)
            endpoint = db.upsert_endpoint(conn, f'http://{ADDRESS}:8080')
            db.add_member(conn, PRIVATE, endpoint, now=1)

    def cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench.workspace_transfer', *args, '--passphrase-stdin'],
            input=PASSWORD + '\n', text=True, capture_output=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, status, result)
        self.assertEqual(result.stderr, '')
        for private in (PRIVATE, ADDRESS, PASSWORD):
            self.assertNotIn(private, result.stdout)
        return json.loads(result.stdout)

    def pack(self):
        self.digest = transfer.pack(self.source, self.bundle, PASSWORD, confirm=True)['artifact_sha256']

    def restore(self):
        transfer.restore(self.bundle, self.target, PASSWORD, confirm_sha256=self.digest)

    def verify(self):
        return transfer.verify(self.bundle, self.target, PASSWORD, expected_sha256=self.digest)

    def refused(self, code):
        with self.assertRaises(transfer.WorkspaceTransferError) as error:
            self.verify()
        self.assertEqual(error.exception.code, code)

    def test_cli_round_trip_and_same_counts_with_different_contents(self):
        report = self.cli('pack', '--source', self.source, '--output', self.bundle, '--confirm')
        digest = report['artifact_sha256']
        paths = ['--bundle', self.bundle, '--target', self.target]
        self.cli('restore', *paths, '--confirm-sha256', digest)
        command = ['verify', *paths, '--expected-sha256', digest]

        def snapshot():
            return {p.name: (transfer._stat_stamp(p.stat()), p.read_bytes())
                    for p in (self.bundle, *self.target.iterdir())}

        before = snapshot()
        self.assertEqual(self.cli(*command), dict(action='verify', ok=True, match=True,
                                                 artifact_sha256=digest, differences=[]))
        self.assertEqual(snapshot(), before)
        settings_path = self.target / 'gui-settings.json'
        settings = json.loads(settings_path.read_bytes())
        self.assertEqual(settings['watch'], 0)
        settings['watch'] = 15
        settings_path.write_text(json.dumps(settings), encoding='utf-8')
        # Re-export would merge this shorter sidecar back into the same set.
        (self.target / 'denylist.txt').write_bytes(ADDRESS.encode())
        views_path = self.target / gui.VIEWS_FILE
        doc = json.loads(views_path.read_bytes())
        doc['views'].reverse()
        doc['views'][0]['columns'].append('latency')
        views_path.write_text(json.dumps(doc), encoding='utf-8')
        vault = self.target / file_vault.FILENAME
        vault.write_bytes(vault.read_bytes()[:-1] + b'y')
        with closing(sqlite3.connect(self.target / db.DB_FILENAME, isolation_level=None)) as conn:
            conn.execute('UPDATE collections SET revision=revision+1 WHERE id=?', (PRIVATE,))
            conn.execute('UPDATE membership SET collection_id=?', (db.PUBLIC_COLLECTION_ID,))
        report = self.cli(*command, status=1)
        self.assertEqual((report['ok'], report['match'], report['code']), (False, False, 'workspace_mismatch'))
        self.assertEqual(report['differences'], [
            dict(component='settings', reason='changed'),
            dict(component='denylist', reason='changed'),
            dict(component='views', reason='changed', missing=0, extra=0, changed=1, reordered=True),
            dict(component='collections', reason='changed', missing=0, extra=0, changed=1),
            dict(component='memberships', reason='changed', missing=1, extra=1, changed=0),
            dict(component='personal_vault', reason='changed'),
        ])

    def test_lost_reply_after_publication_and_legacy_archive(self):
        with patch.object(db, 'SCHEMA_VERSION', 20), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:21]):
            (self.source / db.DB_FILENAME).unlink()
            db.migrate(self.source / db.DB_FILENAME)
            self.pack()
        with patch.object(file_vault, '_sync_directory', side_effect=OSError):
            with self.assertRaises(transfer.WorkspaceTransferError) as error:
                self.restore()
            self.assertEqual(error.exception.code, 'io_error')
        with patch.object(transfer, '_publish_directory', side_effect=AssertionError):
            self.assertTrue(self.verify()['match'])
        with self.assertRaises(transfer.WorkspaceTransferError) as error:
            self.restore()
        self.assertEqual(error.exception.code, 'target_exists')

    def test_ignored_local_history_and_distinct_absent_empty_and_invalid_files(self):
        (self.source / file_vault.FILENAME).unlink()
        self.pack()
        self.restore()
        (self.target / 'gui-run.log').write_bytes(PRIVATE.encode())
        with closing(sqlite3.connect(self.target / db.DB_FILENAME, isolation_level=None)) as conn:
            conn.execute("UPDATE endpoints SET country='ZZ'")
            db.upsert_endpoint(conn, 'http://192.0.2.10:8080')
        self.assertTrue(self.verify()['match'])
        (self.target / 'gui-settings.json').write_bytes(b'{"watch":0,"watch":1}')
        (self.target / 'denylist.txt').unlink()
        (self.target / gui.VIEWS_FILE).write_bytes(b'{"views":[]}')
        (self.target / db.DB_FILENAME).unlink()
        (self.target / file_vault.FILENAME).write_bytes(b'')
        self.assertEqual(self.verify()['differences'], [
            dict(component='settings', reason='invalid'),
            dict(component='denylist', reason='missing'),
            dict(component='views', reason='changed', missing=2, extra=0, changed=0, reordered=False),
            dict(component='database', reason='missing'),
            dict(component='personal_vault', reason='extra'),
        ])

    def test_no_normalization_of_changed_json_types_or_changes_during_prompt(self):
        self.pack()
        self.restore()
        settings = self.target / 'gui-settings.json'
        data = json.loads(settings.read_bytes())
        settings.write_text(json.dumps(data, sort_keys=True), encoding='utf-8')
        self.assertTrue(self.verify()['match'])
        data['watch'] = False
        settings.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.verify()['differences'], [dict(component='settings', reason='changed')])

        def prompt(**kwargs):
            (self.target / 'workbench.lock').touch()
            return PASSWORD

        with patch.object(transfer, '_read_passphrase', prompt), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(transfer.main(['verify', '--bundle', str(self.bundle), '--target', str(self.target),
                                            '--expected-sha256', self.digest]), 1)
        self.assertEqual(json.loads(out.getvalue())['code'], 'source_changed')

    def test_refuse_version_structure_and_inconsistent_endpoint(self):
        self.pack()
        self.restore()
        with closing(sqlite3.connect(self.target / db.DB_FILENAME, isolation_level=None)) as conn:
            conn.execute('PRAGMA user_version=20')
            self.refused('target_schema_mismatch')
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
            conn.execute("UPDATE endpoints SET host='192.0.2.99'")
            self.refused('invalid_database')
            conn.execute('DROP TABLE profiles')
            self.refused('target_schema_mismatch')

    def test_refuse_pin_before_prompt_locks_sidecars_and_replacements(self):
        self.pack()
        with patch.object(transfer, '_read_passphrase', side_effect=AssertionError), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(transfer.main(['verify', '--bundle', str(self.bundle), '--target', str(self.target),
                                            '--expected-sha256', '0' * 64]), 1)
        self.assertEqual(json.loads(out.getvalue())['code'], 'pin_mismatch')
        self.refused('target_missing')
        self.assertFalse(self.target.exists())
        self.restore()
        with maintenance.exclusive_lock(self.target / 'workbench.lock'):
            self.refused('instance_running')
        for name, code in [('proxies.sqlite3-wal', 'pending_wal_changes'), ('gui-views.json.tmp', 'pending_changes'),
                           ('desktop-control.sock', 'instance_running')]:
            path = self.target / name
            path.touch()
            self.refused(code)
            path.unlink()
        original = transfer._compare_workspace
        for path in (self.target / gui.VIEWS_FILE, self.target / db.DB_FILENAME, self.bundle):
            def replace(*args):
                result = original(*args)
                copy = self.root / 'replacement'
                copy.write_bytes(path.read_bytes())
                os.replace(copy, path)
                return result

            with self.subTest(path=path.name), patch.object(transfer, '_compare_workspace', replace):
                self.refused('source_changed')
        os.link(self.target / db.DB_FILENAME, self.root / 'alias')
        self.refused('hardlink_refused')
