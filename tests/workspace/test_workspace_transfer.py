"""Offline encrypted workspace transfer tests: two-home round-trip, collisions, and refusals."""
from __future__ import annotations

from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import warnings

from tests.support.offline_guard import offline_network

from proxy_workbench.base import local_files as corporate_bundle, file_vault, maintenance
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.workspace import settings_transfer, records, transfer


TRANSFER_PASS = 'synthetic-transfer-passphrase-1'
VAULT_PASS = 'synthetic-vault-passphrase-2'
MARKER = 'synthetic-workspace-marker'
VAULT_PROXY = 'http://vault-user:vault-secret-99@198.51.100.77:8080'


class WorkspaceTransferTest(unittest.TestCase):
    def setUp(self):
        network = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, network, [])
        self.addCleanup(network.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch('socket.socket.connect', side_effect=AssertionError('unexpected network')))

    def _run_cli(self, argv, *, passwords=(), stdin_text=None):
        out = io.StringIO()
        err = io.StringIO()
        if stdin_text is not None:
            fake_stdin = io.StringIO(stdin_text)
            fake_stdin.isatty = lambda: False
            with patch.object(transfer.sys, 'stdin', fake_stdin), \
                    redirect_stdout(out), redirect_stderr(err):
                code = transfer.main(argv)
        else:
            with patch.object(transfer.getpass, 'getpass', side_effect=passwords) as prompt, \
                    redirect_stdout(out), redirect_stderr(err):
                code = transfer.main(argv)
            self.assertLessEqual(prompt.call_count, len(passwords))
        combined = out.getvalue() + err.getvalue()
        for secret in (TRANSFER_PASS, VAULT_PASS, 'vault-secret-99', 'vault-user'):
            self.assertNotIn(secret, combined)
        return code, out.getvalue(), err.getvalue()

    def _build_home_a(self, home_a: Path) -> dict:
        with closing(gui.App(home_a)) as app:
            work_cid = app.create_collection({'name': 'Work EU'})['collection']
            archived_cid = app.create_collection({'name': 'Archived Pool'})['collection']
            app.add_collection_members({
                'collection': work_cid,
                'proxies': [
                    '198.51.100.10:8080',
                    'socks5://[2001:db8::10]:1080',
                    'https://proxy.example.invalid:443',
                ],
            })
            app.add_collection_members({
                'collection': archived_cid,
                'proxies': ['198.51.100.20:3128'],
            })
            with app.collection_write() as conn:
                conn.execute('BEGIN IMMEDIATE')
                db.archive_collection(conn, archived_cid, now=1700000000.0)
                unreferenced_eid = db.upsert_endpoint(
                    conn,
                    'http://198.51.100.99:9090',
                    country='ZZ',
                    asn=64500,
                    provider='UnrefISP',
                )
                work_eid = db.endpoint_id('http://198.51.100.10:8080')
                conn.execute(
                    'UPDATE endpoints SET country=?, asn=?, provider=?, first_seen_at=? WHERE id=?',
                    ('NL', 64501, 'MeasuredISP', 1700000100.0, work_eid),
                )
                conn.execute(
                    'INSERT INTO profiles(id, config) VALUES (?,?)',
                    ('prof-1', '{}'),
                )
                conn.execute(
                    'INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision, created_at) '
                    'VALUES (?,?,?,?,?,?)',
                    ('acc-1', work_eid, 'none', 'sec_00000000000000000000000000000001', 1, 1700000000.0),
                )
                conn.execute(
                    'INSERT INTO observations(id, endpoint_id, access_id, access_revision, profile_id, '
                    'profile_revision, verdict) VALUES (?,?,?,?,?,?,?)',
                    ('obs-1', work_eid, 'acc-1', 1, 'prof-1', 1, 'pass'),
                )
                conn.execute(
                    'INSERT INTO results(profile, proxy, payload, observation_id, endpoint_id, access_id, '
                    'access_revision, profile_id, profile_revision, checked_at, valid_until) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                    ('prof-1', 'http://198.51.100.10:8080', '{"ok":true}', 'obs-1', work_eid, 'acc-1',
                     1, 'prof-1', 1, 1700000100.0, 1700003700.0),
                )
                conn.execute(
                    'INSERT INTO api_keys(id, prefix, name, permissions_json, resource_scope_json, '
                    'verifier, verifier_salt, verifier_algo) VALUES (?,?,?,?,?,?,?,?)',
                    ('key-1', 'pwk_demo', 'local-key', '[]', '{}', 'v', 's', 'scrypt'),
                )
                conn.execute(
                    'INSERT INTO pools(id, collection_id, state) VALUES (?,?,?)',
                    ('pool-1', work_cid, 'running'),
                )
                conn.execute(
                    'INSERT INTO schedules(id, pool_id, kind, enabled) VALUES (?,?,?,?)',
                    ('sched-1', 'pool-1', 'interval', 1),
                )
                conn.execute(
                    'INSERT INTO job(id, kind, state) VALUES (?,?,?)',
                    ('job-1', 'scan', 'done'),
                )
                conn.execute(
                    'INSERT INTO audit_log(at, key_id, operation, result) VALUES (?,?,?,?)',
                    (1700000200.0, 'key-1', 'export', 'ok'),
                )
                conn.commit()
                self.assertTrue(unreferenced_eid)

            saved_settings = app.save(dict(
                gui.defaults(),
                attempts=5,
                watch=15,
                proxies='198.51.100.55:8080',
                denylist='198.51.100.200/32',
                collection=work_cid,
                sources_edited=True,
                sources=['https https://lists.invalid/example'],
            ))
            view_a = app.store_view({
                'name': 'Work Fresh NL',
                'query': {'view': 'fresh', 'country': 'NL', 'collection': work_cid},
                'columns': ['proxy', 'latency', 'country'],
            })
            view_b = app.store_view({
                'name': 'Tagged Local View',
                'query': {'view': 'all', 'tag': 'corp'},
                'columns': ['proxy'],
            })

            app.personal.handle('vault-create', {'password': VAULT_PASS, 'confirm': True})
            prev = app.personal.handle('preview', {'text': VAULT_PROXY})
            app.personal.handle('import', {
                'ticket': prev['ticket'],
                'storage': 'file',
                'provider': 'Synthetic',
                'note': 'office-gateway',
            })
            app.personal.handle('vault-lock', {})

        # Non-portable sidecar files, logs, services, annotations, and personal SQLite.
        (home_a / personal.PRIVATE_DB).write_bytes(b'SQLite format 3\x00' + b'\x00' * 16)
        (home_a / gui.SCHEDULES_FILE).write_text('{"activated": {"sched-1": 1}}', encoding='utf-8')
        (home_a / gui.GATEWAY_CONFIG_FILE).write_text('{"pool": "pool-1"}', encoding='utf-8')
        (home_a / gui.ANNOTATIONS_FILE).write_text('{"entries": {}}', encoding='utf-8')
        (home_a / 'gui-run.log').write_text('secret log line', encoding='utf-8')
        (home_a / 'exports').mkdir()
        (home_a / 'exports' / 'status.json').write_text('{"state": "ok"}', encoding='utf-8')

        return {
            'work_cid': work_cid,
            'archived_cid': archived_cid,
            'settings': saved_settings,
            'views': [view_a, view_b],
        }

    def test_two_home_roundtrip_and_app_read_with_opaque_vault(self):
        home_a = self.root / 'home_a'
        bundle_1 = self.root / 'workspace-1.pwbws'
        home_b = self.root / 'home_b'
        bundle_2 = self.root / 'workspace-2.pwbws'
        home_c = self.root / 'home_c'

        seeded = self._build_home_a(home_a)
        original_vault_bytes = (home_a / file_vault.FILENAME).read_bytes()

        code, out, err = self._run_cli(
            ['pack', '--source', str(home_a), '--output', str(bundle_1), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual((code, err), (0, ''))
        pack_report = json.loads(out)
        self.assertTrue(pack_report['ok'])
        self.assertEqual(pack_report['action'], 'pack')
        self.assertTrue(pack_report['settings_present'])
        self.assertTrue(pack_report['has_denylist_file'])
        self.assertEqual(pack_report['views_count'], 2)
        self.assertEqual(pack_report['collections_count'], 4)
        self.assertEqual(pack_report['endpoints_count'], 4)
        self.assertEqual(pack_report['memberships_count'], 4)
        self.assertTrue(pack_report['personal_vault']['present'])
        self.assertEqual(pack_report['personal_vault']['bytes'], len(original_vault_bytes))

        omitted_reasons = {item['reason'] for item in pack_report['omitted_fields']}
        self.assertIn('automatic_watch_disabled', omitted_reasons)
        self.assertIn('unreferenced_endpoints_excluded', omitted_reasons)
        self.assertIn('network_and_geo_enrichment_excluded', omitted_reasons)

        excluded_entries = {item['entry']: item['reason'] for item in pack_report['excluded_files']}
        self.assertEqual(excluded_entries[personal.PRIVATE_DB], 'personal_sqlite_not_portable')
        self.assertEqual(excluded_entries[gui.SCHEDULES_FILE], 'service_or_schedule_excluded')
        self.assertEqual(excluded_entries[gui.GATEWAY_CONFIG_FILE], 'service_or_schedule_excluded')
        self.assertEqual(excluded_entries[gui.ANNOTATIONS_FILE], 'annotations_excluded')
        self.assertEqual(excluded_entries['gui-run.log'], 'logs_and_runtime_excluded')
        self.assertEqual(excluded_entries['exports/'], 'backups_and_exports_excluded')

        excluded_tables = {item['table']: item['rows'] for item in pack_report['excluded_database_tables']}
        for table_name in ('results', 'observations', 'accesses', 'api_keys', 'pools', 'schedules', 'job', 'audit_log'):
            self.assertEqual(excluded_tables[table_name], 1)

        warning_codes = {item['code'] for item in pack_report['warnings']}
        self.assertIn('view_uses_local_annotation_filter', warning_codes)

        ciphertext = bundle_1.read_bytes()
        self.assertTrue(ciphertext.startswith(transfer.MAGIC))
        for plain in (
            b'Work EU',
            b'198.51.100.10',
            b'lists.invalid',
            TRANSFER_PASS.encode(),
            VAULT_PASS.encode(),
            b'vault-secret-99',
        ):
            self.assertNotIn(plain, ciphertext)

        # Preview is read-only and matches pack summary.
        code, out, err = self._run_cli(
            [
                'preview',
                '--bundle', str(bundle_1),
                '--expected-sha256', pack_report['artifact_sha256'],
            ],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual((code, err), (0, ''))
        preview_report = json.loads(out)
        self.assertEqual(preview_report['action'], 'preview')
        self.assertEqual(preview_report['artifact_sha256'], pack_report['artifact_sha256'])
        self.assertEqual(preview_report['collections'], pack_report['collections'])
        self.assertEqual(preview_report['views'], pack_report['views'])
        self.assertFalse(home_b.exists())

        # Restore into Home B.
        code, out, err = self._run_cli(
            [
                'restore',
                '--bundle', str(bundle_1),
                '--target', str(home_b),
                '--confirm-sha256', pack_report['artifact_sha256'],
            ],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual((code, err), (0, ''))
        restore_report = json.loads(out)
        self.assertTrue(restore_report['ok'])
        self.assertEqual(
            sorted(restore_report['restored_files']),
            sorted(['gui-settings.json', 'denylist.txt', gui.VIEWS_FILE, db.DB_FILENAME, file_vault.FILENAME]),
        )
        self.assertEqual(
            sorted(item.name for item in home_b.iterdir()),
            sorted(['gui-settings.json', 'denylist.txt', gui.VIEWS_FILE, db.DB_FILENAME, file_vault.FILENAME]),
        )
        if os.name == 'posix':
            self.assertEqual(home_b.stat().st_mode & 0o077, 0)
            for item in home_b.iterdir():
                self.assertEqual(item.stat().st_mode & 0o077, 0)
        self.assertEqual((home_b / file_vault.FILENAME).read_bytes(), original_vault_bytes)

        # Read restored Home B through the real application.
        with closing(gui.App(home_b)) as app_b:
            restored_settings = app_b.settings()
            expected_settings = dict(seeded['settings'], watch=0)
            self.assertEqual(restored_settings, expected_settings)
            self.assertEqual((home_b / 'denylist.txt').read_text(encoding='utf-8'), '198.51.100.200/32')

            views_b = app_b.saved_views()
            self.assertEqual([v['id'] for v in views_b], [v['id'] for v in seeded['views']])
            self.assertEqual([v['name'] for v in views_b], [v['name'] for v in seeded['views']])
            self.assertEqual(views_b[0]['query']['collection'], seeded['work_cid'])

            cols_b = app_b.collections()['collections']
            by_id = {c['id']: c for c in cols_b}
            self.assertIn(seeded['work_cid'], by_id)
            self.assertEqual(by_id[seeded['work_cid']]['name'], 'Work EU')
            self.assertFalse(by_id[seeded['work_cid']]['archived'])
            self.assertEqual(by_id[seeded['work_cid']]['members'], 3)
            self.assertIn(seeded['archived_cid'], by_id)
            self.assertTrue(by_id[seeded['archived_cid']]['archived'])
            self.assertEqual(by_id[seeded['archived_cid']]['members'], 1)

            members_b = app_b.collection_members({'collection': seeded['work_cid']})['members']
            self.assertEqual(
                [m['proxy'] for m in members_b],
                [
                    'http://198.51.100.10:8080',
                    'https://proxy.example.invalid:443',
                    'socks5://[2001:db8::10]:1080',
                ],
            )

            # Personal vault opens with its original password (never disclosed during transfer).
            status = app_b.personal.handle('vault-unlock', {'password': VAULT_PASS})
            self.assertTrue(status['unlocked'])
            listing = app_b.personal.handle('list', {})['items']
            self.assertEqual(len(listing), 1)
            self.assertEqual(listing[0]['proxy'], 'http://198.51.100.77:8080')
            self.assertEqual(listing[0]['storage'], 'file')
            self.assertTrue(listing[0]['auth'])
            app_b.personal.handle('vault-lock', {})

        # Verify restored DB has zero excluded rows or network/GeoIP enrichment.
        conn_b = sqlite3.connect((home_b / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)
        try:
            for table_name in ('results', 'observations', 'accesses', 'api_keys', 'pools', 'schedules', 'job', 'audit_log'):
                self.assertEqual(conn_b.execute(f'SELECT COUNT(*) FROM {table_name}').fetchone()[0], 0)
            self.assertEqual(conn_b.execute('SELECT COUNT(*) FROM endpoints').fetchone()[0], 4)
            row = conn_b.execute(
                'SELECT country, asn, provider, first_seen_at FROM endpoints WHERE canonical=?',
                ('http://198.51.100.10:8080',),
            ).fetchone()
            self.assertEqual(tuple(row), (None, None, None, None))
        finally:
            conn_b.close()

        # An application round-trip must preserve portability.
        code, out, err = self._run_cli(
            ['pack', '--source', str(home_b), '--output', str(bundle_2), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual((code, err), (0, ''))
        pack_2 = json.loads(out)
        self.assertEqual(pack_2['collections'], pack_report['collections'])
        self.assertEqual(pack_2['views'], pack_report['views'])
        self.assertEqual(pack_2['personal_vault'], pack_report['personal_vault'])

        code, out, err = self._run_cli(
            [
                'restore',
                '--bundle', str(bundle_2),
                '--target', str(home_c),
                '--confirm-sha256', pack_2['artifact_sha256'],
            ],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual((code, err), (0, ''))
        self.assertEqual((home_c / file_vault.FILENAME).read_bytes(), original_vault_bytes)
        with closing(gui.App(home_c)) as app_c:
            self.assertEqual(app_c.settings(), dict(seeded['settings'], watch=0))
            self.assertEqual(
                [c['id'] for c in app_c.collections()['collections']],
                [c['id'] for c in cols_b],
            )

    def test_restore_schema20_encrypted_collections_into_schema21(self):
        old = self.root / 'old'
        bundle = self.root / 'before.pwbws'
        target = self.root / 'restored'
        with patch.object(db, 'SCHEMA_VERSION', 20), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:21]):
            with closing(gui.App(old)) as app:
                key = app.create_collection({'name': 'Local migration'})['collection']
                app.add_collection_members({'collection': key, 'proxies': ['192.0.2.1:8000']})
            with closing(db.connect(old / db.DB_FILENAME)) as writer:
                writer.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            report = transfer.pack(old, bundle, TRANSFER_PASS, confirm=True)
        self.assertEqual(db.probe(old / db.DB_FILENAME)[0], 20)
        transfer.restore(bundle, target, TRANSFER_PASS, confirm_sha256=report['artifact_sha256'])
        with closing(db.connect(target / db.DB_FILENAME)) as conn:
            self.assertEqual(db.assert_current(conn), 21)
            self.assertEqual(conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                          (key,)).fetchone()[0], 1)
            self.assertIn('exit_country', db.columns(conn, 'observations'))
        for version in (19, 22, True):
            with self.assertRaises(records.WorkspaceTransferError):
                records.validate_database_payload(dict(schema_version=version, collections=[], memberships=[]))

    def test_unicode_passphrase_and_private_names_not_printed(self):
        home = self.root / 'private'
        bundle = self.root / 'transfer'
        password = 'Синтетический пароль 🦉'
        with closing(gui.App(home)) as app:
            app.create_collection({'name': MARKER})
            app.store_view({'name': 'View ' + MARKER, 'query': {'view': 'all'}})
        # End the fixture with a clean writer close. A read-only connection
        # can intentionally leave an empty WAL and SHM after the last read.
        with closing(db.connect(home / db.DB_FILENAME)) as conn:
            conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        (home / (MARKER + '.bak')).write_bytes(b'local')
        code, out, err = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(password, password))
        self.assertEqual((code, err), (0, ''), json.loads(out).get('code'))
        self.assertNotIn(MARKER, out)
        self.assertNotIn(password, out)
        code, out, err = self._run_cli(['preview', '--bundle', str(bundle)], passwords=(password,))
        self.assertEqual((code, err), (0, ''), json.loads(out).get('code'))
        self.assertNotIn(MARKER, out)
        self.assertNotIn(password, out)

    def test_distinct_local_deny_rules_are_not_discarded_on_export(self):
        doc = dict(gui.defaults(), denylist='192.0.2.1\n192.0.2.2')
        result, have_file, _, warnings = records.extract_settings(
            json.dumps(doc).encode(), b'192.0.2.2\r\n198.51.100.3\r\n')
        self.assertTrue(have_file)
        self.assertEqual(result['denylist'].splitlines(), ['192.0.2.1', '192.0.2.2', '198.51.100.3'])
        self.assertIn('denylist_sidecar_differs', {item['code'] for item in warnings})
        self.assertEqual(doc['denylist'], '192.0.2.1\n192.0.2.2')

    def test_even_empty_journals_scheduler_and_nested_unknown_settings_block_export(self):
        home = self.root / 'input'
        home.mkdir()
        bundle = self.root / 'out'
        settings = gui.defaults()
        path = home / 'gui-settings.json'
        path.write_text(json.dumps(settings))
        for filename in (db.DB_FILENAME, personal.PRIVATE_DB):
            for suffix in ('-wal', '-shm', '-journal'):
                journal = home / (filename + suffix)
                journal.touch()
                with self.assertRaisesRegex(records.WorkspaceTransferError, 'WAL'):
                    transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)
                self.assertEqual(journal.read_bytes(), b'')
                journal.unlink()
        with maintenance.exclusive_lock(home / 'schedule-runtime.lock'):
            with self.assertRaisesRegex(records.WorkspaceTransferError, 'Stop all'):
                transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)
        settings['anonymity']['unsupported'] = MARKER
        path.write_text(json.dumps(settings))
        with self.assertRaisesRegex(records.WorkspaceTransferError, 'Settings'):
            transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)
        self.assertFalse(bundle.exists())

    def test_restore_never_opens_or_deletes_competing_database_and_journal(self):
        home = self.root / 'home'
        bundle = self.root / 'bundle'
        dest = self.root / 'dest'
        home.mkdir()
        db.migrate(home / db.DB_FILENAME)
        (home / 'gui-settings.json').write_text(json.dumps(gui.defaults()))
        digest = transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)['artifact_sha256']
        write = transfer._write_exclusive
        competing = []

        def collide(fd, folder, name, data, created):
            if name == db.DB_FILENAME:
                for suffix in ('', '-journal', '-shm', '-wal'):
                    path = folder / (name + suffix)
                    path.write_bytes(b'competing')
                    competing.append(path)
            write(fd, folder, name, data, created)

        with patch.object(transfer, '_write_exclusive', side_effect=collide):
            code, out, err = self._run_cli(
                ['restore', '--bundle', str(bundle), '--target', str(dest), '--confirm-sha256', digest],
                passwords=(TRANSFER_PASS,))
        self.assertEqual((code, err), (1, ''))
        self.assertNotIn(str(home), out)
        self.assertFalse(dest.exists())
        self.assertEqual(len(competing), 4)
        for path in competing:
            self.assertEqual(path.read_bytes(), b'competing')

    def test_source_change_after_encryption_and_bundle_change_during_restore(self):
        home = self.root / 'home'
        home.mkdir()
        side = home / 'denylist.txt'
        side.write_text('198.51.100.1')
        bundle = self.root / 'bundle'
        dest = self.root / 'dest'
        write = transfer._write_exclusive

        def changed_source(*args):
            write(*args)
            side.write_text('198.51.100.2')

        with patch.object(transfer, '_write_exclusive', side_effect=changed_source):
            with self.assertRaisesRegex(records.WorkspaceTransferError, 'changed'):
                transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)
        self.assertFalse(bundle.exists())
        self.assertFalse(list(self.root.glob('.pwb-wstransfer-*')))
        digest = transfer.pack(home, bundle, TRANSFER_PASS, confirm=True)['artifact_sha256']

        def changed_bundle(*args):
            write(*args)
            bundle.write_bytes(b'replacement')

        with patch.object(transfer, '_write_exclusive', side_effect=changed_bundle):
            with self.assertRaisesRegex(records.WorkspaceTransferError, 'changed'):
                transfer.restore(bundle, dest, TRANSFER_PASS, confirm_sha256=digest)
        self.assertEqual(bundle.read_bytes(), b'replacement')
        self.assertFalse(dest.exists())
        self.assertFalse(list(self.root.glob('.pwb-workspace-*')))

    def test_refuse_running_instance_wal_pending_writes_and_mid_pack_changes(self):
        home = self.root / 'live_home'
        out_file = self.root / 'out.pwbws'
        with closing(gui.App(home)) as app:
            app.save(gui.defaults())
            # Active gui.App holds gui-instance.lock -> refuse.
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'instance_running')
            self.assertFalse(out_file.exists())

        # Non-empty WAL -> refuse.
        wal = home / (db.DB_FILENAME + '-wal')
        wal.write_bytes(b'dirty-wal-frame')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'pending_wal_changes')
        wal.unlink()

        # Rollback journal -> refuse.
        journal = home / (db.DB_FILENAME + '-journal')
        journal.write_bytes(b'journal')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'pending_wal_changes')
        journal.unlink()

        # Pending temp file -> refuse.
        pending = home / 'gui-settings.json.tmp'
        pending.write_text('{}', encoding='utf-8')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'pending_changes')
        pending.unlink()

        # Desktop control socket or non-empty desktop lock -> refuse.
        sock_marker = home / desktop.CONTROL_SOCKET_NAME
        sock_marker.write_text('', encoding='utf-8')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'instance_running')
        sock_marker.unlink()

        dlock = home / desktop.INSTANCE_LOCK_NAME
        dlock.write_text('{"pid": 1234}', encoding='utf-8')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'instance_running')
        dlock.unlink()

        # Source changed mid-pack -> refuse without publishing output.
        orig_extract = records.extract_settings

        def mutate_during_pack(*args, **kwargs):
            (home / 'denylist.txt').write_text('198.51.100.1/32', encoding='utf-8')
            return orig_extract(*args, **kwargs)

        with patch.object(records, 'extract_settings', side_effect=mutate_during_pack):
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(out_file), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'source_changed')
        self.assertFalse(out_file.exists())

    def test_confirmation_pin_passphrase_and_tamper_refusals(self):
        home = self.root / 'src_home'
        bundle = self.root / 'bundle.pwbws'
        target = self.root / 'dest_home'
        with closing(gui.App(home)) as app:
            app.save(gui.defaults())

        # Missing --confirm on pack.
        code, out, _ = self._run_cli(['pack', '--source', str(home), '--output', str(bundle)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'confirmation_required')
        self.assertFalse(bundle.exists())

        # Password CLI args are rejected with exit code 2.
        with self.assertRaises(SystemExit) as cm:
            self._run_cli([
                'pack', '--source', str(home), '--output', str(bundle), '--confirm', '--password', TRANSFER_PASS
            ])
        self.assertEqual(cm.exception.code, 2)

        # Echo fallback warning refuses without creating file.
        def echo_warn(_prompt):
            warnings.warn('no tty', transfer.getpass.GetPassWarning)
            self.fail('echo fallback allowed')

        with patch.object(transfer.getpass, 'getpass', side_effect=echo_warn), redirect_stdout(io.StringIO()):
            self.assertEqual(
                transfer.main(['pack', '--source', str(home), '--output', str(bundle), '--confirm']),
                1,
            )
        self.assertFalse(bundle.exists())

        # Short / blank / mismatched passphrases refused.
        for bad_answers in (('short',), (' ' * 16,), (TRANSFER_PASS, TRANSFER_PASS + '!')):
            code, _, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=bad_answers,
            )
            self.assertEqual(code, 1)
            self.assertFalse(bundle.exists())

        # --passphrase-stdin refuses TTY and accepts non-TTY pipe.
        fake_tty = io.StringIO(TRANSFER_PASS + '\n')
        fake_tty.isatty = lambda: True
        with patch.object(transfer.sys, 'stdin', fake_tty), redirect_stdout(io.StringIO()):
            self.assertEqual(
                transfer.main([
                    'pack', '--source', str(home), '--output', str(bundle), '--confirm', '--passphrase-stdin'
                ]),
                1,
            )
        self.assertFalse(bundle.exists())

        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm', '--passphrase-stdin'],
            stdin_text=TRANSFER_PASS + '\n',
        )
        self.assertEqual(code, 0)
        sha = json.loads(out)['artifact_sha256']

        # Missing or mismatched --confirm-sha256 on restore.
        code, out, _ = self._run_cli(
            ['restore', '--bundle', str(bundle), '--target', str(target)],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'confirmation_required')

        code, out, _ = self._run_cli(
            ['restore', '--bundle', str(bundle), '--target', str(target), '--confirm-sha256', '0' * 64],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'pin_mismatch')

        # Wrong passphrase on preview and restore.
        code, out, _ = self._run_cli(
            ['preview', '--bundle', str(bundle)],
            passwords=(TRANSFER_PASS + '-wrong',),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'wrong_passphrase_or_damaged')

        # Tampered ciphertext bytes at salt, nonce, ciphertext, and tag.
        original = bundle.read_bytes()
        for offset in (len(transfer.MAGIC), transfer.HEADER_LEN, transfer.OVERHEAD, len(original) - 1):
            damaged = bytearray(original)
            damaged[offset] ^= 1
            bundle.write_bytes(bytes(damaged))
            code, out, _ = self._run_cli(
                ['preview', '--bundle', str(bundle)],
                passwords=(TRANSFER_PASS,),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'wrong_passphrase_or_damaged')

        # Foreign headers rejected before prompt.
        for foreign in (
            file_vault.MAGIC + bytes(80),
            settings_transfer.MAGIC + bytes(80),
            b'SQLite format 3\x00' + bytes(80),
            b'',
        ):
            bundle.write_bytes(foreign)
            code, out, _ = self._run_cli(['preview', '--bundle', str(bundle)])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'invalid_format')
        self.assertFalse(target.exists())
        self.assertTrue(sha)

    def test_collisions_links_and_atomic_publish_races(self):
        home = self.root / 'src_home'
        bundle = self.root / 'bundle.pwbws'
        with closing(gui.App(home)) as app:
            app.save(gui.defaults())

        # Reserved output or output inside source -> refused.
        for bad_out in (home / 'inside.pwbws', self.root / 'gui-settings.json', self.root / file_vault.FILENAME):
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bad_out), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'reserved_output')

        # Existing output never overwritten.
        bundle.write_bytes(b'keep-me')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'output_exists')
        self.assertEqual(bundle.read_bytes(), b'keep-me')
        bundle.unlink()

        # Concurrent writer racing os.link during pack -> fails cleanly with no temp leftovers.
        real_link = os.link

        def racing_link(src_p, dst_p, **kwargs):
            bundle.write_bytes(b'racer')
            real_link(src_p, dst_p, **kwargs)

        with patch.object(transfer.os, 'link', side_effect=racing_link):
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'output_exists')
        self.assertEqual(bundle.read_bytes(), b'racer')
        self.assertEqual(list(self.root.glob('.pwb-wstransfer-*')), [])
        bundle.unlink()

        # Normal pack.
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 0)
        sha = json.loads(out)['artifact_sha256']

        # Restore into existing empty dir, existing file, or symlink -> refused.
        existing_dir = self.root / 'existing_dir'
        existing_dir.mkdir()
        code, out, _ = self._run_cli(
            ['restore', '--bundle', str(bundle), '--target', str(existing_dir), '--confirm-sha256', sha],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'target_exists')

        if os.name != 'nt':
            # Hardlinked bundle refused.
            hardlink_bundle = self.root / 'bundle-hardlink.pwbws'
            os.link(bundle, hardlink_bundle)
            code, out, _ = self._run_cli(
                ['preview', '--bundle', str(hardlink_bundle)],
                passwords=(TRANSFER_PASS,),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'hardlink_refused')
            hardlink_bundle.unlink()

            # Symlinked bundle refused.
            sym_bundle = self.root / 'bundle-symlink.pwbws'
            sym_bundle.symlink_to(bundle)
            code, out, _ = self._run_cli(
                ['preview', '--bundle', str(sym_bundle)],
                passwords=(TRANSFER_PASS,),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'unsafe_path')
            sym_bundle.unlink()

        # Concurrent directory creator racing _publish during restore -> clean rollback.
        raced_target = self.root / 'raced_target'
        real_publish = corporate_bundle._publish

        def racing_publish(parent_fd, stage_ref, dest_ref):
            raced_target.mkdir()
            (raced_target / 'sentinel.txt').write_text('winner', encoding='utf-8')
            real_publish(parent_fd, stage_ref, dest_ref)

        with patch.object(corporate_bundle, '_publish', side_effect=racing_publish):
            code, out, _ = self._run_cli(
                ['restore', '--bundle', str(bundle), '--target', str(raced_target), '--confirm-sha256', sha],
                passwords=(TRANSFER_PASS,),
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'target_exists')
        self.assertEqual((raced_target / 'sentinel.txt').read_text(encoding='utf-8'), 'winner')
        self.assertEqual(list(self.root.glob('.pwb-workspace-*')), [])

    def test_reject_credentials_unportable_fields_bad_schema_and_limits(self):
        # Empty workspace refused.
        empty_dir = self.root / 'empty_ws'
        empty_dir.mkdir()
        bundle = self.root / 'bad.pwbws'
        code, out, _ = self._run_cli(
            ['pack', '--source', str(empty_dir), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'empty_workspace')

        # Credential in settings, denylist, view, collection name, or endpoint -> refused.
        home = self.root / 'cred_home'
        home.mkdir()
        (home / 'gui-settings.json').write_text(
            json.dumps(dict(gui.defaults(), proxies='http://user:pass123@198.51.100.1:8080')),
            encoding='utf-8',
        )
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'credentials_detected')

        # Unknown settings key or wrong settings_version -> refused (no silent drop).
        (home / 'gui-settings.json').write_text(
            json.dumps(dict(gui.defaults(), unknown_extra_field=123)),
            encoding='utf-8',
        )
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'invalid_settings')

        (home / 'gui-settings.json').write_text(
            json.dumps(dict(gui.defaults(), settings_version=2)),
            encoding='utf-8',
        )
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'unsupported_settings_version')

        # Unportable view (note_q) -> refused.
        (home / 'gui-settings.json').unlink()
        (home / gui.VIEWS_FILE).write_text(
            json.dumps({
                'views': [{
                    'id': 'v1',
                    'name': 'Note search',
                    'query': {'view': 'fresh', 'note_q': 'private'},
                    'columns': ['proxy'],
                }],
            }),
            encoding='utf-8',
        )
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'unportable_view')
        (home / gui.VIEWS_FILE).unlink()

        # Database with version ahead -> refused.
        conn, _ = db.open_db(home / db.DB_FILENAME)
        conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
        conn.close()
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'db_version_ahead')

        # Database with credential in collection name -> refused.
        (home / db.DB_FILENAME).unlink()
        conn, _ = db.open_db(home / db.DB_FILENAME)
        db.create_collection(conn, 'token=secretvalue123', collection_id='col-bad')
        conn.commit()
        conn.close()
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'credentials_detected')

        # Tampered manifest inside valid AEAD container still rejected by validate_manifest.
        (home / db.DB_FILENAME).unlink()
        bad_manifest = json.dumps({
            'kind': records.MANIFEST_KIND,
            'format_version': 1,
            'settings': dict(gui.validate(gui.defaults()), watch=10),
            'has_denylist_file': False,
            'views': None,
            'database': None,
            'personal_vault': None,
            'omitted_fields': [],
            'excluded_files': [],
            'excluded_database_tables': [],
            'warnings': [],
        }).encode('utf-8')
        bundle.write_bytes(transfer._encrypt_container(bad_manifest, b'', TRANSFER_PASS))
        code, out, _ = self._run_cli(
            ['preview', '--bundle', str(bundle)],
            passwords=(TRANSFER_PASS,),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'invalid_settings')
        bundle.unlink()

        # Size limit enforcement.
        (home / 'gui-settings.json').write_text(json.dumps(gui.validate(gui.defaults())), encoding='utf-8')
        with patch.object(records, 'MAX_SETTINGS_BYTES', 32):
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'too_large')

    def test_additional_edge_cases_and_partial_workspaces(self):
        # Held workbench.lock -> instance_running.
        home = self.root / 'edge_home'
        home.mkdir()
        (home / 'gui-settings.json').write_text(json.dumps(gui.validate(gui.defaults())), encoding='utf-8')
        bundle = self.root / 'edge.pwbws'
        with maintenance.exclusive_lock(home / 'workbench.lock'):
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'instance_running')
        (home / 'workbench.lock').unlink()

        # Duplicate JSON key or NaN -> invalid_settings.
        for bad_json in ('{"settings_version": 3, "settings_version": 3}', '{"attempts": NaN}'):
            (home / 'gui-settings.json').write_text(bad_json, encoding='utf-8')
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'invalid_settings')
        (home / 'gui-settings.json').unlink()

        # Credential in denylist.txt -> credentials_detected.
        (home / 'denylist.txt').write_text('http://user:secret@198.51.100.1:8080\n', encoding='utf-8')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'credentials_detected')
        (home / 'denylist.txt').unlink()

        # Hardlink on source file -> hardlink_refused.
        if os.name != 'nt':
            (home / 'denylist.txt').write_text('198.51.100.2/32\n', encoding='utf-8')
            extra = self.root / 'extra-deny-link'
            os.link(home / 'denylist.txt', extra)
            code, out, _ = self._run_cli(
                ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
                passwords=(TRANSFER_PASS, TRANSFER_PASS),
            )
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)['code'], 'hardlink_refused')
            extra.unlink()
            (home / 'denylist.txt').unlink()

        # Foreign DB application_id and user_version < 2.
        conn = sqlite3.connect(home / db.DB_FILENAME)
        conn.execute('PRAGMA application_id=12345')
        conn.close()
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'foreign_database')

        conn = sqlite3.connect(home / db.DB_FILENAME)
        conn.execute(f'PRAGMA application_id={db.APPLICATION_ID}')
        conn.execute('PRAGMA user_version=1')
        conn.close()
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'invalid_database')
        (home / db.DB_FILENAME).unlink()

        # Credential inside endpoints.canonical -> credentials_detected.
        conn, _ = db.open_db(home / db.DB_FILENAME)
        conn.execute('INSERT INTO endpoints(id, canonical) VALUES (?,?)', ('bad-eid', 'http://u:p@198.51.100.1:80'))
        conn.execute(
            'INSERT INTO membership(collection_id, endpoint_id, added_at, origin) VALUES (?,?,?,?)',
            (db.PUBLIC_COLLECTION_ID, 'bad-eid', 1700000000.0, 'manual'),
        )
        conn.commit()
        conn.close()
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'credentials_detected')
        (home / db.DB_FILENAME).unlink()

        # Invalid personal.pwv -> invalid_vault.
        (home / file_vault.FILENAME).write_bytes(b'not-a-vault')
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)['code'], 'invalid_vault')
        (home / file_vault.FILENAME).unlink()

        # Partial workspace: denylist-only + dangling collection ref in settings -> works and warns.
        conn, _ = db.open_db(home / db.DB_FILENAME)
        conn.close()
        (home / 'gui-settings.json').write_text(
            json.dumps(dict(gui.validate(gui.defaults()), collection='missing-col')),
            encoding='utf-8',
        )
        code, out, _ = self._run_cli(
            ['pack', '--source', str(home), '--output', str(bundle), '--confirm'],
            passwords=(TRANSFER_PASS, TRANSFER_PASS),
        )
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertIn('dangling_collection_reference', {w['code'] for w in report['warnings']})
