"""Copy live SQLite data, local settings and reviewed staged files as one workspace."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.workspace import move as workspace_move
from tests.proxies.checks import test_api_combined_run as requests
from tests.web.api import test_files247
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture

ROUTE = '/api/maintenance/data-path'


class MoveWorkspace(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.base / 'source'
        self.target = self.base / 'new location'
        db.migrate(self.source / db.DB_FILENAME)
        self.server = self.enterContext(closing(ServerFixture(self.source)))
        self.dest = {'target': str(self.target)}

    def post(self, *, status=200, **body):
        response = self.server.client.post(ROUTE, json=self.dest | body)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_move_returns_existing_verified_backup_and_includes_saved_views(self):
        settings = {'gui-views.json': b'{"active":"work"}', 'denylist.txt': b'# note\n'}
        for name, raw in settings.items():
            (self.source / name).write_bytes(raw)
        (self.source / 'personal.pwv').write_bytes(b'do not migrate')
        preview = self.post(apply=False)
        self.assertTrue(preview['ok'])
        self.assertFalse(preview['applied'])
        self.assertFalse(self.target.exists())
        self.assertTrue(set(settings) <= {x[0] for x in preview['files']})
        result = self.post(apply=True, review_sha256=preview['review_sha256'])
        self.assertEqual(result['target_path'], str(self.target))
        self.assertTrue(result['verified'] and result['applied'])
        backup = Path(result['backup_path'])
        self.assertEqual(backup.parent, self.target / db.BACKUP_DIRNAME)
        saved = db.as_manifest(backup)
        self.assertTrue(db.verify_backup(saved))
        self.assertTrue(db.verify_backup(db.as_manifest(self.target / db.DB_FILENAME)))
        self.assertEqual(saved.reason, 'pre-data-path-move')
        self.assertEqual(saved.sha256, result['backup_sha256'])
        self.assertEqual(db.sha256_file(self.target / db.DB_FILENAME), result['backup_sha256'])
        self.assertEqual(self.server.app.data, self.source)
        self.assertFalse((self.target / 'personal.pwv').exists())
        for name, raw in settings.items():
            self.assertEqual((self.target / name).read_bytes(), raw)
            self.assertEqual((self.source / name).read_bytes(), raw)
            if os.name == 'posix':
                self.assertFalse((self.target / name).stat().st_mode & 0o077)
        self.assertFalse(self.post()['ok'])
        self.post(apply=True, status=400)

    def test_wal_commit_or_target_change_requires_fresh_review(self):
        with closing(sqlite3.connect(self.source / db.DB_FILENAME, isolation_level=None)) as writer:
            writer.execute('PRAGMA journal_mode=WAL')
            writer.execute('CREATE TABLE sample(value TEXT)')
            old = self.post()['review_sha256']
            writer.execute("INSERT INTO sample VALUES ('committed')")
            self.post(apply=True, review_sha256=old, status=400)
            self.assertFalse(self.target.exists())
            new = self.post()['review_sha256']
            self.post(apply=True, target=str(self.base / 'other'), review_sha256=new, status=400)
            self.assertFalse((self.base / 'other').exists())
            writer.execute('BEGIN')
            writer.execute("INSERT INTO sample VALUES ('not committed')")
            result = self.post(apply=True, review_sha256=new)
            writer.rollback()
        for filename in (self.target / db.DB_FILENAME, result['backup_path']):
            with closing(sqlite3.connect(filename)) as restored:
                self.assertEqual(restored.execute('SELECT value FROM sample').fetchall(), [('committed',)])

    def test_old_apis_keep_empty_folder_identity_and_bad_metadata_is_rejected(self):
        self.target.mkdir()
        original = self.target.lstat()
        self.post(apply='false', status=400)
        self.post(apply=True, review_sha256=None, status=400)
        self.assertEqual(list(self.target.iterdir()), [])
        result = self.post(apply=True)
        self.assertTrue(result['verified'])
        self.assertTrue(os.path.samestat(original, self.target.lstat()))

    def test_only_exact_policy_metadata_is_exempt_from_the_secret_check(self):
        with closing(sqlite3.connect(self.source / db.DB_FILENAME)) as conn:
            for value in (True, False):
                conn.execute("INSERT INTO audit_log(at,operation,scope_json) VALUES(1,'import.policy',?)",
                             (json.dumps({'allow_private_endpoints': value, 'credentials': 'refuse'},
                                         separators=(',', ':')),))
            self.assertFalse(db.database_contains_credentials(conn))
            for operation, raw in (
                ('other', '{"allow_private_endpoints":true,"credentials":"refuse"}'),
                ('import.policy', '{"allow_private_endpoints":true,"credentials":"example-password"}'),
                ('import.policy', '{"credentials":"example","credentials":"refuse","allow_private_endpoints":true}'),
                ('import.policy', '{"allow_private_endpoints":true,"credentials":"refuse","token":"example"}'),
            ):
                conn.execute('INSERT INTO audit_log(at,operation,scope_json) VALUES(2,?,?)', (operation, raw))
                self.assertTrue(db.database_contains_credentials(conn))
                conn.execute('DELETE FROM audit_log WHERE at=2')

    def test_settings_change_or_failed_verification_never_publishes_the_database(self):
        setting = self.source / 'denylist.txt'
        setting.write_bytes(b'# one')
        old = self.post()['review_sha256']
        setting.write_bytes(b'# two')
        self.post(apply=True, review_sha256=old, status=400)
        with patch.object(db, 'verify_backup', return_value=False):
            self.post(apply=True, status=400)
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.base.glob('.pwb-move-*')))
        setting.write_bytes(b'http://user:example-only@local.invalid:8080')
        error = self.post(status=400)
        self.assertNotIn('example-only', json.dumps(error))
        self.assertFalse(self.target.exists())

    def test_existing_destination_changes_during_copy(self):
        original = workspace_move._prepare

        def intervene(*args):
            result = original(*args)
            self.target.mkdir()
            (self.target / 'note').write_bytes(b'keep')
            return result

        with patch.object(workspace_move, '_prepare', intervene):
            self.post(apply=True, status=400)
        self.assertEqual((self.target / 'note').read_bytes(), b'keep')
        self.assertFalse((self.target / db.DB_FILENAME).exists())

    def test_intervening_files_are_preserved_on_existing_folder_failure(self):
        self.target.mkdir()
        (self.source / 'denylist.txt').write_bytes(b'# original')
        publish = workspace_move.corporate_bundle._publish

        def intervene(*args):
            publish(*args)
            if not (self.target / 'user-note').exists():
                (self.target / 'user-note').write_bytes(b'preserve this')

        with patch.object(workspace_move.corporate_bundle, '_publish', intervene):
            self.post(apply=True, status=400)
        self.assertEqual(list(self.target.iterdir()), [self.target / 'user-note'])
        self.assertEqual((self.target / 'user-note').read_bytes(), b'preserve this')

    @unittest.skipUnless(os.name == 'posix', 'POSIX symlinks')
    def test_linked_inputs_are_not_followed(self):
        (self.source / 'gui-targets.json').symlink_to(self.source / db.DB_FILENAME)
        self.post(apply=True, status=400)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_preview_invalidation_and_verified_destination_in_desktop(self):
        from playwright.sync_api import expect, sync_playwright
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        page.goto(url + '#help')
        target = page.locator('#move-target')
        preview = page.locator('#move-preview')
        apply = page.locator('#move-apply')
        note = page.locator('#move-preview-note')
        target.fill(str(self.source))
        preview.click()
        expect(apply).to_be_disabled()
        target.fill(str(self.target))
        preview.click()
        expect(apply).to_be_enabled()
        target.fill(str(self.base / 'different'))
        expect(apply).to_be_disabled()
        target.fill(str(self.target))
        preview.click()
        expect(apply).to_be_enabled()
        with page.expect_response('**' + ROUTE) as response:
            apply.click()
        result = response.value.json()
        self.assertTrue(result['verified'], result)
        expect(note).to_contain_text(result['backup_path'])
        expect(note).to_contain_text(str(self.target))
        expect(apply).to_be_disabled()
        self.assertTrue(db.verify_backup(result['backup_path']))


@unittest.skipUnless(os.name == 'posix', 'POSIX descriptor storage')
class StagedWorkspace(unittest.TestCase):
    def setUp(self):
        self.upload = test_files247.LocalFiles()
        self.addCleanup(self.upload.doCleanups)
        self.upload.setUp()
        self.case = self.upload.case
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.root / 'new' / 'workspace'
        self.first = self.upload.stage(requests.A)
        self.second = self.upload.stage(requests.B, requests.C)
        self.case.submit(**self.upload.run_body(self.first, self.second), check_as_collected=True)
        self.upload.post(self.case.path + '/pause', 200)

    def test_pending_run_is_usable_from_the_new_folder_without_unregistered_inputs(self):
        old = self.case.home
        (old / 'run-inputs' / 'extra.txt').write_text('unregistered')
        report = db.migrate_data_path(old, self.target, apply=True)
        self.assertTrue(report.verified)
        self.assertEqual({name for name, _, _ in report.preview.files if name.startswith('run-inputs/')},
                         {f'run-inputs/{ident}.txt' for ident in (self.first, self.second)})
        self.assertFalse((self.target / 'run-inputs' / 'extra.txt').exists())
        self.case.home = self.target
        self.case.restart_api()
        self.upload.post(self.case.path + '/resume', 200)
        result = self.case.execute('succeeded')
        self.assertEqual(result['checked'], 3)
        self.assertEqual(self.case.store.job(self.case.job_id).state, 'paused')
        self.assertEqual((old / 'run-inputs' / 'extra.txt').read_text(), 'unregistered')

    def test_wrong_bytes_leave_the_original_job_and_no_partial_destination(self):
        bad = self.case.home / 'run-inputs' / (self.second + '.txt')
        bad.chmod(0o600)
        bad.write_bytes(b'x' * bad.stat().st_size)
        bad.chmod(0o400)
        with self.assertRaises(db.BackupError):
            db.migrate_data_path(self.case.home, self.target, apply=True)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.case.store.job(self.case.job_id).state, 'paused')
