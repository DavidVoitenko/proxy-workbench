"""``profile_gallery install``: preview by default, confirmed write, no replacement, rollback.

Synthetic and offline: a fresh database from ``db.migrate`` in a temporary folder
on the internal disk, the shipped example entries (catalog presets and
``.invalid`` hosts only) and the socket guard from ``tests.support.offline_guard``.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from proxy_workbench.base.storage import db  # noqa: E402
from proxy_workbench.integrations.gallery import profiles as gallery  # noqa: E402
from proxy_workbench.proxies.checks import profiles  # noqa: E402
from tests.support.offline_guard import offline_network  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / 'examples' / 'gallery'


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gallery.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class InstallCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-gallery-install-')))
        self.folder = self.tmp / 'data'
        self.folder.mkdir()
        profiles.open_store(self.folder).close()
        self.database = self.folder / db.DB_FILENAME

    def entry_file(self, name='service-basic'):
        """A private copy of a shipped entry, so a test may change it."""
        path = self.tmp / f'{name}.json'
        path.write_bytes((EXAMPLES / f'{name}.json').read_bytes())
        return path

    @contextlib.contextmanager
    def reader(self):
        """Independent read through the standard ProfileStore on a read-only connection."""
        conn = db.connect(self.database, read_only=True)
        try:
            yield profiles.ProfileStore(conn)
        finally:
            conn.close()

    def row_count(self):
        conn = db.connect(self.database, read_only=True)
        try:
            return conn.execute('SELECT count(*) FROM profiles').fetchone()[0]
        finally:
            conn.close()

    def writer(self):
        store = profiles.ProfileStore(db.connect(self.database))
        self.addCleanup(store.conn.close)
        return store

    def snapshot(self):
        """Main file bytes and WAL content: what "the database was not changed" means."""
        wal = self.database.with_name(self.database.name + '-wal')
        return self.database.read_bytes(), wal.read_bytes() if wal.exists() else b''

    def plan(self, path, **kwargs):
        return gallery.plan_install(self.folder, gallery.read_install_source(path), **kwargs)


class Preview(InstallCase):
    def test_default_is_a_plan_that_changes_nothing(self):
        path = self.entry_file()
        before = self.snapshot()
        code, out, err = run_cli('install', str(path), '--db', str(self.folder))
        self.assertEqual(code, 0, err)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertIn('база не изменялась', out)
        self.assertIn('создать новый профиль', out)
        self.assertIn(f'--confirm-sha256 {digest}', out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.row_count(), 0)

    def test_json_plan_names_content_and_target(self):
        path = self.entry_file('service-search')
        code, out, err = run_cli('install', str(path), '--db', str(self.database), '--json')
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        entry = gallery.validate_entry(json.loads(path.read_text(encoding='utf-8')))
        self.assertFalse(plan['applied'])
        self.assertEqual(plan['action'], 'create')
        self.assertEqual(plan['entry']['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(plan['profile'], {'name': entry.name, 'digest': entry.digest,
                                           'targets': [t.id for t in entry.spec.targets]})
        self.assertEqual(Path(plan['db']), self.database)
        self.assertIsNone(plan['error'])

    def test_entry_id_resolves_to_the_shipped_gallery(self):
        source = gallery.read_install_source('demo-status-page')
        self.assertEqual(source.path, gallery.DEFAULT_GALLERY / 'demo-status-page.json')
        self.assertEqual(source.entry.entry_id, 'demo-status-page')

    def test_missing_database_is_not_created(self):
        empty = self.tmp / 'empty'
        empty.mkdir()
        for target in (empty, self.tmp / 'nothing.sqlite3'):
            code, _, err = run_cli('install', str(self.entry_file()), '--db', str(target))
            self.assertEqual(code, 2)
            self.assertIn(gallery.E_GALLERY_IO, err)
        self.assertEqual(list(empty.iterdir()), [])
        self.assertFalse((self.tmp / 'nothing.sqlite3').exists())

    def test_foreign_database_is_refused_untouched(self):
        foreign = self.tmp / 'foreign.sqlite3'
        conn = sqlite3.connect(foreign)
        conn.execute('CREATE TABLE notes(x)')
        conn.commit()
        conn.close()
        before = foreign.read_bytes()
        path = self.entry_file()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for extra in ([], ['--confirm-sha256', digest]):
            code, _, err = run_cli('install', str(path), '--db', str(foreign), *extra)
            self.assertEqual(code, 2)
            self.assertIn(profiles.E_DATA_DB_FOREIGN, err)
        self.assertEqual(foreign.read_bytes(), before)

    def test_invalid_entry_is_refused_before_the_database(self):
        path = self.entry_file()
        data = json.loads(path.read_text(encoding='utf-8'))
        data['summary'] = 'вход в аккаунт'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        before = self.snapshot()
        code, _, err = run_cli('install', str(path), '--db', str(self.folder))
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_FORBIDDEN, err)
        self.assertEqual(self.snapshot(), before)


class ConfirmedWrite(InstallCase):
    def test_cli_shows_an_installed_entry_by_name_and_id(self):
        from proxy_workbench import __main__ as entry
        source = gallery.read_install_source(self.entry_file())
        result = gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        name, identifier = source.entry.name, result['result']['profile_id']
        for selector in ([name], ['--name', name], [identifier], ['--name', identifier]):
            with self.subTest(selector=selector):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = entry.main(['profile', 'show', *selector, '--data', str(self.folder), '--json'])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())['name'], name)

    def test_confirmed_install_is_read_back_from_profile_store(self):
        path = self.entry_file()
        source = gallery.read_install_source(path)
        code, out, err = run_cli('install', str(path), '--db', str(self.folder),
                                 '--confirm-sha256', source.sha256.upper())
        self.assertEqual(code, 0, err)
        self.assertIn('установлен профиль', out)
        with self.reader() as store:
            record = store.find(source.entry.name)
            self.assertIsNotNone(record)
            self.assertEqual(record.revision, 1)
            self.assertEqual(record.digest, source.entry.digest)
            self.assertEqual(record.spec.as_dict(), source.entry.spec.as_dict())
            self.assertFalse(record.archived)
            self.assertEqual(len(store.list(include_archived=True)), 1)
            # Same document as the standard export of the gallery entry.
            exported = profiles.export_profile(store, record.profile_id, at=0.0)
        self.assertEqual(exported['revisions'][-1]['config'],
                         gallery.to_import_document(source.entry)['revisions'][-1]['config'])

    def test_api_result_reports_the_new_revision(self):
        source = gallery.read_install_source(self.entry_file('demo-public-api'))
        result = gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        self.assertTrue(result['applied'])
        self.assertEqual(result['action'], 'create')
        self.assertEqual(result['result']['profile_revision'], 1)
        with self.reader() as store:
            self.assertEqual(store.head(result['result']['profile_id']).name, source.entry.name)

    def test_without_matching_sum_nothing_is_written(self):
        path = self.entry_file()
        source = gallery.read_install_source(path)
        before = self.snapshot()
        for wrong in ('', 'yes', source.sha256[:12], '0' * 64):
            code, _, err = run_cli('install', str(path), '--db', str(self.folder),
                                   '--confirm-sha256', wrong)
            self.assertEqual(code, 2, wrong)
            self.assertIn(gallery.E_GALLERY_CONFIRM, err)
        self.assertEqual(self.snapshot(), before)

    def test_file_replaced_after_preview_is_refused(self):
        path = self.entry_file()
        seen = self.plan(path)['entry']['sha256']
        # Still a valid entry, but not the one that was reviewed.
        data = json.loads(path.read_text(encoding='utf-8'))
        data['title'] = data['title'] + ' (изменено)'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        code, _, err = run_cli('install', str(path), '--db', str(self.folder),
                               '--confirm-sha256', seen)
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_CONFIRM, err)
        # A symlink swapped in for the reviewed file is not followed either.
        os.replace(path, self.tmp / 'moved.json')
        os.symlink(EXAMPLES / 'service-basic.json', path)
        code, _, err = run_cli('install', str(path), '--db', str(self.folder),
                               '--confirm-sha256', seen)
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_IO, err)
        self.assertEqual(self.row_count(), 0)

    def test_existing_profile_is_never_replaced(self):
        path = self.entry_file()
        source = gallery.read_install_source(path)
        theirs = self.writer().create(source.entry.name,
                                      profiles.ProfileSpec.create(targets=[{'id': 'own-check'}]))
        before = self.snapshot()
        plan = self.plan(path)
        self.assertEqual(plan['action'], 'refused')
        self.assertEqual(plan['error']['code'], gallery.E_GALLERY_SHADOW)
        code, out, _ = run_cli('install', str(path), '--db', str(self.folder))
        self.assertEqual(code, 2)
        self.assertIn('отказ', out)
        self.assertNotIn('--confirm-sha256', out)
        for extra in ([], ['--reuse']):
            code, _, err = run_cli('install', str(path), '--db', str(self.folder),
                                   '--confirm-sha256', source.sha256, *extra)
            self.assertEqual(code, 2)
            self.assertIn(gallery.E_GALLERY_SHADOW, err)
        self.assertEqual(self.snapshot(), before)
        with self.reader() as store:
            self.assertEqual(store.head(theirs.profile_id).spec.targets[0].id, 'own-check')
            self.assertEqual(len(store.list(include_archived=True)), 1)

    def test_reuse_identical_profile_writes_nothing(self):
        path = self.entry_file('service-search')
        source = gallery.read_install_source(path)
        first = gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        rows = self.row_count()
        plan = self.plan(path, on_conflict='reuse')
        self.assertEqual(plan['action'], 'reuse')
        self.assertEqual(plan['existing']['profile_id'], first['result']['profile_id'])
        code, out, err = run_cli('install', str(path), '--db', str(self.folder), '--reuse',
                                 '--confirm-sha256', source.sha256)
        self.assertEqual(code, 0, err)
        self.assertIn('уже есть', out)
        self.assertEqual(self.row_count(), rows)

    def test_lookalike_and_archived_names_are_refused(self):
        path = self.entry_file('service-search')
        source = gallery.read_install_source(path)
        store = self.writer()
        lookalike = store.create(source.entry.name.upper(), source.entry.spec)
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.apply_install(self.folder, source, confirm_sha256=source.sha256,
                                  on_conflict='reuse')
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_SHADOW)
        store.update(lookalike.profile_id, source.entry.spec, name='другое имя')
        archived = store.create(source.entry.name, source.entry.spec)
        store.archive(archived.profile_id)
        rows = self.row_count()
        self.assertEqual(self.plan(path, on_conflict='reuse')['action'], 'refused')
        with self.assertRaises(gallery.GalleryError):
            gallery.apply_install(self.folder, source, confirm_sha256=source.sha256,
                                  on_conflict='reuse')
        self.assertEqual(self.row_count(), rows)


class Recovery(InstallCase):
    def test_error_after_insert_rolls_back(self):
        source = gallery.read_install_source(self.entry_file())
        real = gallery.install

        def broken(store, entry, **kwargs):
            real(store, entry, **kwargs)
            raise RuntimeError('сбой после вставки')

        with mock.patch.object(gallery, 'install', broken):
            with self.assertRaises(RuntimeError):
                gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        self.assertEqual(self.row_count(), 0)
        # The database stays usable and the same install then succeeds.
        gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        self.assertEqual(self.row_count(), 1)

    def test_read_back_mismatch_rolls_back(self):
        source = gallery.read_install_source(self.entry_file())
        real_get = profiles.ProfileStore.get

        def wrong_get(store, profile_id, revision=None):
            record = real_get(store, profile_id, revision)
            return profiles.ProfileRecord(record.ref, record.name, record.parent_id, '0' * 64,
                                          record.created_at, record.archived_at,
                                          record.is_default, record.spec)

        with mock.patch.object(gallery._HeldStore, 'get', wrong_get):
            with self.assertRaises(gallery.GalleryError) as caught:
                gallery.apply_install(self.folder, source, confirm_sha256=source.sha256)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_ROUNDTRIP)
        self.assertEqual(self.row_count(), 0)

    def test_busy_database_fails_cleanly(self):
        path = self.entry_file()
        source = gallery.read_install_source(path)
        holder = db.connect(self.database)
        self.addCleanup(holder.close)
        holder.execute('BEGIN IMMEDIATE')
        try:
            with mock.patch.object(gallery, 'INSTALL_BUSY_TIMEOUT_MS', 50):
                code, _, err = run_cli('install', str(path), '--db', str(self.folder),
                                       '--confirm-sha256', source.sha256)
        finally:
            holder.execute('ROLLBACK')
        self.assertEqual(code, 2)
        self.assertIn(gallery.E_GALLERY_IO, err)
        self.assertEqual(self.row_count(), 0)

    def test_held_store_refuses_a_write_outside_the_transaction(self):
        conn = db.connect(self.database)
        self.addCleanup(conn.close)
        store = gallery._HeldStore(conn)
        with self.assertRaises(gallery.GalleryError):
            store.create('вне транзакции', profiles.ProfileSpec.create(targets=[{'id': 'x'}]))
        self.assertEqual(self.row_count(), 0)


class Concurrency(InstallCase):
    def race(self, on_conflict, workers=4):
        source = gallery.read_install_source(self.entry_file())
        barrier = threading.Barrier(workers)
        outcomes = []
        lock = threading.Lock()

        def work():
            barrier.wait()
            try:
                result = gallery.apply_install(self.folder, source, confirm_sha256=source.sha256,
                                               on_conflict=on_conflict)
                outcome = (result['action'], result['result']['profile_id'])
            except gallery.GalleryError as exc:
                outcome = ('error', exc.code)
            with lock:
                outcomes.append(outcome)

        threads = [threading.Thread(target=work) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(len(outcomes), workers)
        return source, outcomes

    def test_parallel_installs_create_exactly_one_profile(self):
        source, outcomes = self.race('fail')
        created = [item for item in outcomes if item[0] == 'create']
        self.assertEqual(len(created), 1, outcomes)
        self.assertEqual(sorted(set(outcomes) - set(created)), [('error', gallery.E_GALLERY_SHADOW)])
        with self.reader() as store:
            self.assertEqual([r.name for r in store.list(include_archived=True)], [source.entry.name])
        self.assertEqual(self.row_count(), 1)

    def test_parallel_reuse_converges_on_one_profile(self):
        _, outcomes = self.race('reuse')
        self.assertEqual(sorted(action for action, _ in outcomes), ['create', 'reuse', 'reuse', 'reuse'])
        self.assertEqual(len({profile_id for _, profile_id in outcomes}), 1)
        self.assertEqual(self.row_count(), 1)


class Compatibility(InstallCase):
    def test_install_function_keeps_its_contract(self):
        source = gallery.read_install_source(self.entry_file())
        store = profiles.open_store(self.folder)
        self.addCleanup(store.close)
        ref = gallery.install(store, source.entry)
        self.assertEqual(ref.revision, 1)
        self.assertEqual(gallery.install(store, source.entry, on_conflict='reuse'), ref)
        with self.assertRaises(gallery.GalleryError) as caught:
            gallery.install(store, source.entry)
        self.assertEqual(caught.exception.code, gallery.E_GALLERY_SHADOW)
        with self.assertRaises(gallery.GalleryError):
            gallery.install(store, source.entry, on_conflict='rename')

    def test_load_entry_reads_the_same_bytes_that_are_hashed(self):
        path = self.entry_file('demo-status-page')
        source = gallery.read_install_source(path)
        self.assertEqual(gallery.validate_entry(gallery.load_entry(path)).as_dict(),
                         source.entry.as_dict())
        self.assertEqual(source.sha256, hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == '__main__':
    unittest.main()
