"""Offline recovery through the ordinary CLI, including no-clobber failures."""
import base64
import errno
import io
import json
import os
import sqlite3
import sys
from contextlib import closing, redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery import update_preflight_recovery as recovery
from proxy_workbench.delivery import update_preflight_rehearsal as rehearsal
from tests.delivery.test_update_preflight import SignedFixture


class Recovery(SignedFixture):
    password = 'private synthetic passphrase'

    def setUp(self):
        super().setUp()
        self.point = self.home / 'before.pwr'
        self.target = self.home / 'new'
        self.settings = self.data / 'gui-settings.json'
        self.settings.write_bytes(b'{"language":"en","custom":"local marker"}')
        self.enterContext(patch.object(check, '_target', return_value=self.artifact.name))
        self.enterContext(patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')))

    def cli(self, *args, key=None, password=None):
        words = ['update-preflight', *map(str, args), '--publisher-key', key or self.key, '--passphrase-stdin']
        with patch.object(sys, 'stdin', io.StringIO((password or self.password) + '\n')), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = __main__.main(words)
        for text in (str(self.home), self.key, self.password, 'local marker', 'fake credential'):
            self.assertNotIn(text, out.getvalue() + err.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(status, int(not result['ok']), result)
        self.assertFalse(result['applied'])
        return result

    def create(self):
        return self.cli('--manifest', self.manifest, '--artifact', self.artifact,
                        '--data', self.data, '--create-recovery', self.point)

    def restore(self, digest, **kwargs):
        return self.cli('--restore-recovery', self.point, '--restore-to', self.target,
                        '--confirm-sha256', digest, **kwargs)

    def test_round_trip_full_database_settings_and_independent_signature(self):
        with closing(db.connect(self.database)) as conn:
            conn.execute('CREATE TABLE local_history (id INTEGER PRIMARY KEY, label TEXT)')
            conn.execute("INSERT INTO local_history VALUES (55, 'local marker')")
        (self.data / 'denylist.txt').write_bytes(b'example.invalid\n')
        (self.data / 'gui-views.json').write_bytes(b'{"views":[]}')
        (self.data / 'personal.pwv').write_bytes(b'excluded')
        source = {p.name: p.read_bytes() for p in self.data.iterdir()}
        result = self.create()
        self.assertEqual(result['code'], 'recovery_created', result)
        self.assertTrue(result['backup_created'] and result['package_verified'] and result['publisher_verified'])
        self.assertEqual(source, {p.name: p.read_bytes() for p in self.data.iterdir()})
        digest = result['recovery_sha256']
        self.assertEqual(digest, desktop.sha256_file(self.point))
        for value in (b'local marker', b'SQLite format', self.password.encode()):
            self.assertNotIn(value, self.point.read_bytes())
        self.assertEqual(self.create()['code'], 'output_exists')
        self.manifest.unlink()
        self.artifact.unlink()
        self.settings.write_bytes(b'{}')
        info = self.cli('--verify-recovery', self.point)
        self.assertEqual(info['code'], 'recovery_verified', info)
        self.assertFalse(info['package_verified'] or self.target.exists())
        self.assertEqual(info['recovery_sha256'], digest)
        self.assertEqual(self.restore(digest)['code'], 'recovery_restored')
        self.assertEqual(self.settings.read_bytes(), b'{}')
        self.assertEqual({p.name for p in self.target.iterdir()}, set(source) - {'personal.pwv'})
        for name in ('gui-settings.json', 'gui-views.json', 'denylist.txt'):
            self.assertEqual((self.target / name).read_bytes(), source[name])
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(tuple(conn.execute('SELECT * FROM local_history').fetchone()), (55, 'local marker'))
        self.assertEqual(self.restore(digest)['code'], 'target_exists')

    def test_catalog_point_rechecks_signed_entry(self):
        doc = {'format': check.CATALOG, 'version': self.fields['version'], 'key_id': self.fields['key_id'],
                   'entries': {self.artifact.name: self.sign()}}
        doc['signature'] = base64.b64encode(self.fixture.sign(check._signed_fields(doc, catalog=True))).decode()
        self.manifest.write_text(json.dumps(doc))
        result = self.cli('--catalog', self.manifest, '--release-dir', self.home,
                          '--data', self.data, '--create-recovery', self.point)
        self.assertEqual(result['code'], 'recovery_created')
        self.assertEqual(self.cli('--verify-recovery', self.point, key='00' * 32)['code'], 'publisher_key_mismatch')

    def test_no_backup_for_wrong_signature_package_or_pending_receipt(self):
        doc = self.sign()
        doc['signature'] = 'bad'
        self.manifest.write_text(json.dumps(doc))
        self.assertEqual(self.create()['code'], 'invalid_publisher_signature')
        self.sign()
        (self.data / 'update-state.json.pending').touch()
        self.assertEqual(self.create()['code'], 'pending_update')
        self.artifact.write_bytes(b'wrong')
        self.assertEqual(self.create()['code'], 'artifact_mismatch')
        self.assertFalse(self.point.exists())

    def test_active_desktop_wal_and_rollback_writer(self):
        lock = self.data / desktop.INSTANCE_LOCK_NAME
        lock.write_bytes(b'in use')
        self.assertEqual(self.create()['code'], 'instance_running')
        lock.unlink()
        with closing(db.connect(self.database)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.assertEqual(self.create()['code'], 'close_database_first')
        with closing(sqlite3.connect(self.database)) as conn:
            conn.execute('PRAGMA journal_mode=DELETE')
            conn.execute('BEGIN IMMEDIATE')
            self.assertEqual(self.create()['code'], 'close_database_first')
        self.assertFalse(self.point.exists())
        self.assertEqual(self.create()['code'], 'recovery_created')

    def test_no_plaintext_credentials_or_missing_database(self):
        self.settings.write_bytes(b'{"password":"fake credential"}')
        self.assertEqual(self.create()['code'], 'credentials_detected')
        self.settings.unlink()
        with closing(db.connect(self.database)) as conn:
            conn.execute('CREATE TABLE example (password TEXT)')
            conn.execute("INSERT INTO example VALUES ('fake credential')")
        self.assertEqual(self.create()['code'], 'credentials_detected')
        self.database.unlink()
        self.assertEqual(self.create()['code'], 'database_required')
        self.assertFalse(self.point.exists())

    def test_pin_password_version_and_corruption(self):
        digest = self.create()['recovery_sha256']
        self.assertEqual(self.restore('00' * 32)['code'], 'pin_mismatch')
        self.assertEqual(self.restore(digest, password='wrong passphrase')['code'], 'wrong_passphrase_or_damaged')
        with patch.object(check, 'PRODUCT_VERSION', '1.0.0'):
            self.assertEqual(self.restore(digest)['code'], 'previous_version_required')
        raw = self.point.read_bytes()
        self.point.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        self.assertEqual(self.cli('--verify-recovery', self.point)['code'], 'wrong_passphrase_or_damaged')
        self.assertFalse(self.target.exists())

    def test_mutation_during_publication_cannot_create_point(self):
        publish = recovery.transfer._publish_file

        def replace(*args):
            self.settings.write_bytes(b'{}')
            publish(*args)

        with patch.object(recovery.transfer, '_publish_file', side_effect=replace):
            self.assertEqual(self.create()['code'], 'source_changed')
        self.assertFalse(self.point.exists())
        self.assertEqual(list(self.home.glob('.pwb-*')), [])

    def test_restore_cannot_write_into_an_existing_workspace(self):
        digest = self.create()['recovery_sha256']
        self.target = self.data / 'nested'
        self.assertEqual(self.restore(digest)['code'], 'reserved_output')
        self.assertFalse(self.target.exists())

    def test_package_replaced_during_prompt_is_no_longer_verified(self):
        def replace(**kwargs):
            self.artifact.write_bytes(b'changed')
            return self.password

        with patch.object(recovery.transfer, '_read_passphrase', side_effect=replace):
            result = self.create()
        self.assertEqual(result['code'], 'changed_during_check')
        self.assertFalse(result['package_verified'] or self.point.exists())

    def test_failed_or_racing_restore_preserves_existing_directory(self):
        digest = self.create()['recovery_sha256']
        with patch.object(recovery.transfer, '_write_exclusive', side_effect=OSError):
            self.assertFalse(self.restore(digest)['ok'])
        self.assertFalse(self.target.exists())
        publish = recovery.corporate_bundle._publish

        def race(*args):
            self.target.mkdir()
            return publish(*args)

        with patch.object(recovery.corporate_bundle, '_publish', side_effect=race):
            self.assertFalse(self.restore(digest)['ok'])
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertEqual(list(self.home.glob('.pwb-*')), [])

    def test_reject_incomplete_or_ambiguous_commands_without_echo(self):
        for args in (['--verify-recovery', 'file', '--data', 'data'], ['--restore-recovery', 'file'],
                     ['--rehearse-recovery', 'file'],
                     ['--rehearse-recovery', 'file', '--confirm-sha256', 'x', '--restore-to', 'dir'],
                     ['--rehearse-recovery', 'file', '--confirm-sha256', 'x', '--data', 'dir'],
                     ['--manifest', 'path', '--artifact', 'file', '--data', 'data', '--passphrase', self.password]):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                __main__.main(['update-preflight', *args])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn(self.password, err.getvalue())

    def test_linked_inputs_and_existing_destinations(self):
        self.point = self.data / 'inside'
        self.assertEqual(self.create()['code'], 'reserved_output')
        self.point = self.home / 'point'
        os.link(self.settings, self.home / 'linked')
        self.assertEqual(self.create()['code'], 'hardlink_refused')
        self.assertFalse(self.point.exists())

    def rehearse(self, digest, **kwargs):
        with patch.object(rehearsal.tempfile, 'gettempdir', return_value=str(self.home)):
            result = self.cli('--rehearse-recovery', self.point, '--confirm-sha256', digest, **kwargs)
        self.assertEqual(result['ok'], result['ready'])
        self.assertFalse(result['backup_created'])
        self.assertFalse(list(self.home.glob('.pwb-rehearsal-*')))
        return result

    def test_rehearsal_opens_only_a_disposable_restore_and_identifies_build(self):
        (self.data / 'denylist.txt').write_bytes(b'example.invalid\n')
        (self.data / 'gui-views.json').write_bytes(b'{"views":[]}')
        (self.data / 'personal.pwv').write_bytes(b'excluded')
        digest = self.create()['recovery_sha256']
        before = {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        with patch.object(db, 'open_db', wraps=db.open_db) as opener:
            result = self.rehearse(digest)
        opener.assert_called_once()
        isolated = opener.call_args.args[0]
        self.assertEqual(isolated.parent.parent.resolve(), self.home.resolve())
        self.assertNotEqual(isolated, self.database)
        self.assertFalse(isolated.parent.exists())
        self.assertFalse(opener.call_args.kwargs['create'])
        self.assertEqual(result['code'], 'recovery_rehearsed', result)
        self.assertEqual(result['database_status'], 'current')
        self.assertEqual(result['tested_build'], 'previous')
        self.assertEqual(result['settings_checked'], 3)
        self.assertEqual(result['recovery_sha256'], digest)
        self.assertTrue(result['publisher_verified'])
        self.assertFalse(result['package_verified'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()})

    def test_target_build_rehearses_actual_migration_and_restores_only_with_previous(self):
        self.database.unlink()
        with patch.object(db, 'SCHEMA_VERSION', 18), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:19]):
            db.migrate(self.database)
        with closing(db.connect(self.database)) as conn:
            eid = db.upsert_endpoint(conn, 'http://192.0.2.1:8000')
            db.add_member(conn, db.create_collection(conn, 'local marker'), eid)
            conn.execute("INSERT INTO schedules(id, enabled) VALUES ('local marker', 1)")
            self.assertNotIn('revision', db.columns(conn, 'collections'))
        digest = self.create()['recovery_sha256']
        before = self.database.read_bytes()
        with patch.object(check, 'PRODUCT_VERSION', self.fields['version']):
            result = self.rehearse(digest)
            self.assertEqual(self.restore(digest)['code'], 'previous_version_required')
        self.assertEqual(result['code'], 'recovery_rehearsed', result)
        self.assertEqual(result['tested_build'], 'target')
        self.assertEqual(result['database_status'], 'migrated')
        self.assertEqual(result['data_schema'], 18)
        self.assertEqual(result['target_data_schema'], db.SCHEMA_VERSION)
        self.assertGreater(result['tables_checked'], 20)
        self.assertGreaterEqual(result['rows_checked'], 6)
        self.assertEqual(self.database.read_bytes(), before)
        self.assertEqual(desktop.sha256_file(self.point), digest)
        self.assertEqual(self.restore(digest)['code'], 'recovery_restored')
        self.assertEqual(db.current_version(self.target), 18)

    def test_rehearsal_rejects_unauthorized_open_and_insufficient_disk(self):
        digest = self.create()['recovery_sha256']
        with patch.object(db, 'open_db', side_effect=AssertionError('unexpected open')):
            self.assertEqual(self.rehearse('00' * 32)['code'], 'pin_mismatch')
            self.assertEqual(self.rehearse(digest, key='00' * 32)['code'], 'publisher_key_mismatch')
            with patch.object(check, 'PRODUCT_VERSION', '0.1.0'):
                self.assertEqual(self.rehearse(digest)['code'], 'incompatible_rehearsal_version')
            with patch.object(db, 'SCHEMA_VERSION', db.SCHEMA_VERSION + 1):
                self.assertEqual(self.rehearse(digest)['code'], 'incompatible_rehearsal_schema')
            with patch.object(rehearsal.shutil, 'disk_usage', return_value=Mock(free=0)):
                self.assertEqual(self.rehearse(digest)['code'], 'insufficient_rehearsal_space')

    def test_rehearsal_refuses_trigger_before_open(self):
        with closing(db.connect(self.database)) as conn:
            conn.execute('CREATE TRIGGER local_action AFTER INSERT ON schema_migrations '
                         'BEGIN DELETE FROM collections; END')
        digest = self.create()['recovery_sha256']
        with patch.object(db, 'open_db', side_effect=AssertionError('unexpected open')):
            self.assertEqual(self.rehearse(digest)['code'], 'unsupported_rehearsal_schema')

    def test_rehearsal_refuses_incomplete_current_schema(self):
        with closing(db.connect(self.database)) as conn:
            conn.execute('DROP TABLE profiles')
        digest = self.create()['recovery_sha256']
        self.assertEqual(self.rehearse(digest)['code'], 'incomplete_rehearsal_schema')

    def test_rehearsal_rechecks_values_and_cleans_up_on_failure(self):
        digest = self.create()['recovery_sha256']
        opener = db.open_db

        def corrupt(path, **kwargs):
            conn, report = opener(path, **kwargs)
            conn.execute("UPDATE collections SET name='local marker'")
            return conn, report

        def change_settings(path, **kwargs):
            (path.parent / self.settings.name).write_bytes(b'{}')
            return opener(path, **kwargs)

        for effect, code in ((corrupt, 'rehearsal_data_changed'), (change_settings, 'rehearsal_data_changed'),
                             (db.DbError('error', str(self.home)), 'rehearsal_open_failed'),
                             (OSError(errno.ENOSPC, str(self.home)), 'insufficient_rehearsal_space')):
            with self.subTest(code=code), patch.object(db, 'open_db', side_effect=effect):
                self.assertEqual(self.rehearse(digest)['code'], code)
        self.assertEqual(desktop.sha256_file(self.point), digest)
