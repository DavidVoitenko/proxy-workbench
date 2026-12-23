"""Desktop backup comparison and reviewed recovery with synthetic local data."""
from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery as recovery, db
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import legacy_database


class DesktopRecovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.base / 'new workspace'
        self.data = self.base / 'work'
        self.source = self.data / db.DB_FILENAME
        self.backups = self.data / db.BACKUP_DIRNAME
        db.migrate(self.source)
        self.server = self.enterContext(closing(ServerFixture(self.data)))

    def post(self, action, status=200, **body):
        response = self.server.client.post('/api/maintenance/' + action, json=body)
        self.assertEqual(response.status_code, status, response.text)
        self.assertNotIn('private182', response.text)
        return response.json()

    def examples(self):
        legacy = self.base / 'old.sqlite'
        with closing(legacy_database(legacy)) as conn:
            conn.commit()
        db.create_backup(legacy, self.backups, name='legacy.bak', now=1)
        with closing(db.connect(self.source)) as conn:
            conn.executescript("""
                INSERT INTO collections(id,name,kind,archived_at) VALUES ('a','private182','private',10);
                INSERT INTO endpoints(id,canonical) VALUES ('1','http://127.0.0.1:8001');
                INSERT INTO membership(collection_id,endpoint_id,origin) VALUES ('a','1','manual');
                INSERT INTO profiles(id,config) VALUES ('private182','{}');
                INSERT INTO schedules(id,enabled) VALUES ('private182',0);
            """)
        before = db.create_backup(self.source, self.backups, name='before.bak', now=2)
        replace(before, source_path='private182', reason='private182').write()
        with closing(db.connect(self.source)) as conn:
            conn.executescript("""
                DELETE FROM membership;
                DELETE FROM collections WHERE kind='private';
                DELETE FROM profiles;
                DELETE FROM schedules;
            """)
        db.create_backup(self.source, self.backups, name='after.bak', now=3)
        broken = db.create_backup(self.source, self.backups, name='broken.bak', now=4)
        with Path(broken.path).open('r+b') as handle:
            handle.write(b'broken')
        return before

    def test_explicit_comparison_only_and_private_counts(self):
        self.assertEqual(self.post('backups', compare=True), dict(backups=[], skipped=[]))
        self.assertFalse(self.backups.exists())
        self.examples()
        before = {p: p.read_bytes() for p in self.backups.iterdir()}
        with patch.object(recovery, '_check', wraps=recovery._check) as check:
            self.post('backups', compare='yes', status=400)
            self.post('backups', compare=True, directory=str(self.base), status=400)
            self.assertEqual(len(self.server.client.post('/api/maintenance/backups', json={}).json()['backups']), 4)
            check.assert_not_called()
            report = self.post('backups', compare=True)
            self.assertEqual(check.call_count, 4)
        self.assertEqual(report['skipped'], [dict(name='broken.bak', reason='checksum_mismatch')])
        new, old, legacy = report['backups']
        self.assertEqual(new['counts'], dict(private_lists=0, private_entries=0, profiles=0, schedules=0))
        self.assertEqual(old['counts'], dict(private_lists=1, private_entries=1, profiles=1, schedules=1))
        self.assertIsNone(legacy['counts']['private_lists'])
        self.assertNotIn('127.0.0.1', json.dumps(report))
        self.assertEqual(before, {p: p.read_bytes() for p in self.backups.iterdir()})

    def test_exact_duplicate_target_and_confirmation(self):
        original = db.create_backup(self.source, self.backups, name='a.bak', now=3)
        duplicate = self.backups / 'b.bak'
        duplicate.write_bytes(Path(original.path).read_bytes())
        db.manifest_path(duplicate).write_bytes(db.manifest_path(original.path).read_bytes())
        first, second = self.post('backups', compare=True)['backups']
        self.assertNotEqual(first['pair_id'], second['pair_id'])
        request = dict(source=second['path'], backup_sha256=second['sha256'],
                       pair_id=second['pair_id'], target=str(self.target))
        for change in (dict(target=str(self.data)), dict(target=str(self.data / 'nested')),
                       dict(source=str(self.source)), dict(source=original.path), dict(backup_sha256='0' * 64)):
            self.post('restore-preview', 400, **(request | change))
        with patch.object(recovery, 'recovery_space', return_value=(2, 1)):
            self.post('restore-preview', 400, **request)
        preview = self.post('restore-preview', **request)
        self.assertEqual(preview['secrets'], [])
        self.post('restore', 400, **request)
        self.post('restore', 400, **request, restore_sha256=original.sha256)
        approved = dict(request, restore_sha256=preview['restore_sha256'])
        other = self.base / 'other'
        self.post('restore', 400, **(approved | dict(target=str(other))))
        self.assertFalse(other.exists())
        self.assertFalse(self.target.exists())
        applied = self.post('restore', **approved)
        self.assertTrue(applied['verified'])
        proof = self.post('backups', compare='restore', **request)
        self.assertEqual(proof, {'ok': True, 'applied': False, 'status': 'match',
                                 'backup_sha256': original.sha256, 'restored_sha256': applied['restored_sha256']})
        self.post('backups', 400, compare='restore', **approved)
        self.post('backups', 400, compare='restore', apply=True, **request)
        for change in ({'source': original.path}, {'pair_id': first['pair_id']}, {'target': str(self.data)}):
            denied = self.post('backups', compare='restore', **(request | change))
            self.assertEqual(denied['status'], 'unconfirmed')
        self.assertEqual(db.as_manifest(self.target / db.DB_FILENAME).source_path, str(duplicate))
        self.post('restore', 400, **approved)

    def test_changes_after_comparison_or_during_publication(self):
        original = db.create_backup(self.source, self.backups, name='a.bak')
        row, = self.post('backups', compare=True)['backups']
        request = dict(source=row['path'], backup_sha256=row['sha256'],
                       pair_id=row['pair_id'], target=str(self.target))
        replace(original, reason='changed').write()
        self.post('restore-preview', 400, **request)
        original.write()
        preview = self.post('restore-preview', **request)
        request.update(restore_sha256=preview['restore_sha256'])
        copy = recovery.shutil.copyfile

        def intervene(source, target):
            copy(source, target)
            Path(source).write_bytes(b'x' * original.bytes)

        with patch.object(recovery.shutil, 'copyfile', intervene):
            self.post('restore', 400, **request)
        self.post('restore', 400, **request)
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.base.glob('.pwb-recovery-*')))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_compare_select_preview_and_restore_in_chrome(self):
        from playwright.sync_api import expect, sync_playwright

        before = self.examples()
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
        with patch.object(recovery, '_check', wraps=recovery._check) as check:
            page.goto(url + '#help')
            expect(page.locator('#restore-backup')).to_be_enabled()
            check.assert_not_called()
            page.locator('#backup-compare').click()
            rows = page.locator('#backup-rows tr')
            expect(rows).to_have_count(3)
            self.assertEqual(check.call_count, 4)
        expect(page.locator('#backup-skipped')).to_contain_text('checksum_mismatch')
        self.assertEqual(rows.nth(0).locator('td').all_text_contents()[3:7], ['0'] * 4)
        self.assertEqual(rows.nth(1).locator('td').all_text_contents()[3:7], ['1'] * 4)
        self.assertEqual(rows.nth(2).locator('td').all_text_contents()[2:5], ['0', '—', '—'])
        rows.nth(1).get_by_role('radio').check()
        expect(page.locator('#restore-source')).to_have_value(before.path)
        apply = page.locator('#restore-apply')
        preview = page.locator('#restore-preview')
        target = page.locator('#restore-target')
        target.fill(str(self.target))
        expect(apply).to_be_disabled()
        preview.click()
        expect(apply).to_be_enabled()
        expect(page.locator('#restore-preview-note')).to_contain_text(before.sha256)
        rows.nth(0).get_by_role('radio').check()
        expect(apply).to_be_disabled()
        rows.nth(1).get_by_role('radio').check()
        preview.click()
        expect(apply).to_be_enabled()
        target.fill(str(self.data))
        expect(apply).to_be_disabled()
        target.fill(str(self.target))
        preview.click()
        expect(apply).to_be_enabled()
        self.assertFalse(self.target.exists())
        with page.expect_response('**/api/maintenance/restore') as applied:
            apply.click()
        reply = applied.value.json()
        self.assertTrue(reply['verified'])
        if db.as_manifest(self.target / db.DB_FILENAME).tool == 'VACUUM INTO':
            self.assertNotEqual(reply['restored_sha256'], before.sha256)
        report = page.locator('#restore-check-result')
        expect(report).to_contain_text(before.sha256)
        expect(report).to_contain_text(reply['restored_sha256'])
        expect(apply).to_be_disabled()

        for source, expected in ((self.source, []), (self.target / db.DB_FILENAME, [('private182',)])):
            with closing(db.connect(source, read_only=True)) as conn:
                self.assertEqual([tuple(row) for row in conn.execute("SELECT name FROM collections WHERE id='a'")],
                                 expected)

        # Reopen the panel without the original response or approval.
        page.reload()
        expect(page.locator('#restore-backup')).to_be_enabled()
        page.locator('#backup-compare').click()
        verify = page.locator('#restore-verify')
        expect(verify).to_be_visible()
        expect(verify).to_be_disabled()
        rows.nth(1).get_by_role('radio').check()
        target.fill(str(self.target))
        with page.expect_response('**/api/maintenance/backups') as checked:
            verify.click()
        self.assertEqual(checked.value.json()['status'], 'match')
        expect(report).to_contain_text('Schema and data match')
        expect(report).to_contain_text(before.sha256)
        expect(report).to_contain_text(reply['restored_sha256'])
        expect(apply).to_be_disabled()
        target.fill(str(self.data))
        expect(report).to_be_empty()
        target.fill(str(self.target))
        restored = self.target / db.DB_FILENAME
        manifest = db.as_manifest(restored)
        with closing(sqlite3.connect(restored, isolation_level=None)) as connection:
            connection.execute("UPDATE collections SET name='different' WHERE id='a'")
        verify.click()
        expect(report).to_contain_text('Could not confirm')
        expect(report).not_to_contain_text(reply['restored_sha256'])
        replace(manifest, bytes=restored.stat().st_size, sha256=db.sha256_file(restored)).write()
        verify.click()
        expect(report).to_contain_text('Schema or data differ')
        expect(report).to_contain_text(db.sha256_file(restored))
        expect(apply).to_be_disabled()
        rows.nth(0).get_by_role('radio').check()
        expect(report).to_be_empty()
