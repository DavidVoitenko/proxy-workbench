"""Storage estimation and standalone offline compaction on synthetic Workbench copies."""
from __future__ import annotations

import errno
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.history import orphan_compact, orphan_evidence, orphans
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support import web_support, workbench_support
from tests.support.offline_guard import offline_network

NOW = int(time.time())
DAY = orphans.DAY
BASE = db.PUBLIC_COLLECTION_ID
PROXY = 'http://11.0.0.1:8123'
MARKED = 'http://11.0.0.2:8123'
OTHER = 'http://11.0.0.3:8123'
OLD = NOW - 60 * DAY
PROFILE = web_support.profile_id()
FAIL = {'target': 0, 'attempt': 1, 'ok': False, 'error_code': 'TCP_REFUSED'}
SECRET_REF = 'sec_0123456789abcdef0123456789abcdef'


class OrphanCompactTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / 'offline-copy'
        self.home.mkdir()
        self.out_dir = self.root / 'compacted-copy'
        self.out_dir.mkdir()
        self.target = self.out_dir / db.DB_FILENAME
        self.path = self.home / db.DB_FILENAME
        self.settings = self.home / 'gui-settings.json'
        self.catalog = source_catalog.load_bundled()
        self.plan = proxytool.source_plan_of(self.catalog['sources'][0])
        self.selection = source_catalog.migrate_settings(
            {'use_sources': True, 'sources': [self.plan.legacy_specs[0]]}, self.catalog
        )
        self.settings.write_text(json.dumps(self.selection), encoding='utf-8')
        self.key = db.endpoint_id(PROXY)
        self.marked_key = db.endpoint_id(MARKED)
        db.migrate(self.path, now=OLD)
        with closing(db.connect(self.path)) as conn:
            workbench_support.store_profile(conn, PROFILE, web_support.PROFILE_CONFIG)
            self._add_public(conn, PROXY)
            self._add_public(conn, MARKED)
            conn.execute(
                "INSERT INTO accesses(id, endpoint_id, mode, access_revision, secret_ref) VALUES ('vault-a',?,'basic',2,?)",
                (self.marked_key, SECRET_REF),
            )
            self._record_source(conn, NOW - 32 * DAY)
            self._record_source(conn, NOW - DAY)
            self._observe(conn, PROXY, NOW - 17 * DAY)
            self._observe(conn, PROXY, NOW - DAY)
            self._observe(conn, MARKED, NOW - 17 * DAY)
            self._observe(conn, MARKED, NOW - DAY)
        (self.home / orphans.ANNOTATIONS).write_text(
            json.dumps({'entries': {MARKED: {'note': 'Private-Note-Marker'}}}),
            encoding='utf-8',
        )
        self.enterContext(patch.object(orphans.time, 'time', return_value=NOW))

    def _add_public(self, conn, proxy):
        key = db.upsert_endpoint(conn, proxy)
        db.add_member(conn, BASE, key, origin='public', now=OLD)
        conn.execute(
            "INSERT INTO membership_source VALUES(?,?,?,'public',?,?)",
            (BASE, key, self.plan.source_id, OLD, OLD),
        )
        conn.execute(
            'INSERT INTO candidate_seen(proxy,source,endpoint_id) VALUES(?,?,?)',
            (proxy, self.plan.source_id, key),
        )
        conn.execute('INSERT INTO candidates(proxy,endpoint_id) VALUES(?,?)', (proxy, key))
        return key

    def _record_source(self, conn, stamp, values=(OTHER,)):
        for proxy in values:
            db.upsert_endpoint(conn, proxy)
        previous = proxytool._source_state_row(conn, self.plan.source_id) or {}
        proxytool._write_source_provenance(
            conn,
            f'fixture-{stamp}',
            self.plan,
            self.plan.url,
            started_at=stamp - 1,
            clock=lambda: stamp,
            http_state='http_2xx_nonempty',
            parse_state='complete',
            outcome='delivered',
            status=200,
            attempts=1,
            pages=1,
            nbytes=100,
            received=len(values),
            recognized=len(values),
            accepted=len(values),
            rejected=0,
            duplicate=0,
            blocked=0,
            new_endpoints=0,
            partial=False,
            error=None,
            body_sha256=None,
            delivered=True,
            values=values,
            previous=previous,
            final_url=self.plan.url,
            not_modified=False,
        )
        conn.commit()

    def _observe(self, conn, proxy, stamp):
        key = db.endpoint_id(proxy)
        store = jobs.JobStore(conn, clock=lambda: stamp)
        scope = jobs.Scope(BASE, PROFILE, 1)
        job = store.submit('check', scope, [jobs.QueueItem(key, key, db.PUBLIC_ACCESS_ID, 1)])
        store.start(job.id)
        row = web_support.measurement(
            proxy, now=stamp, age=0, samples=[FAIL], history={'last_ok': None}
        )
        row.update(job_id=job.id, endpoint_id=key, check_passed=False)
        with patch.object(proxytool.time, 'time', return_value=stamp):
            observation = proxytool.record_observation(
                conn,
                row,
                job_id=job.id,
                endpoint_id=key,
                access=proxytool.PUBLIC_ACCESS,
                profile=PROFILE,
                profile_revision=1,
            )
        self.assertTrue(proxytool.finish_job_item(store, job.id, key, row, observation))
        self.assertEqual(store.finish(job.id).state, 'succeeded')

    def _create_free_pages(self, count=120):
        blob = json.dumps({'pad': 'x' * 2048})
        with closing(db.connect(self.path)) as conn:
            other_key = db.endpoint_id(OTHER)
            conn.execute(
                "INSERT OR IGNORE INTO accesses(id, endpoint_id, mode, access_revision) VALUES (?,?,'none',1)",
                (db.PUBLIC_ACCESS_ID, other_key),
            )
            for i in range(count):
                conn.execute(
                    """INSERT INTO observations(
                        id, endpoint_id, access_id, access_revision, profile_id, profile_revision,
                        started_at, finished_at, verdict
                    ) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (f'bulk-{i}', other_key, db.PUBLIC_ACCESS_ID, 1, PROFILE, 1, OLD - 10 - i, OLD - i, blob),
                )
            conn.commit()
            conn.execute("DELETE FROM observations WHERE id LIKE 'bulk-%'")
            conn.commit()

    def _snapshot_dir(self, directory=None):
        directory = directory or self.home
        return {
            item.name: (item.stat().st_mtime_ns, item.read_bytes() if item.is_file() else None)
            for item in sorted(directory.iterdir())
        }

    def _assert_no_leaks(self, text, *extra_markers):
        markers = (
            PROXY,
            MARKED,
            OTHER,
            self.key,
            self.marked_key,
            'Private-Note-Marker',
            SECRET_REF,
            str(self.root),
            str(self.home),
            str(self.target),
            self.plan.url,
            *extra_markers,
        )
        for marker in markers:
            self.assertNotIn(marker, text)

    def _cli(self, *args, expected=0, extra_markers=()):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = orphans.main(['--data', str(self.home), *args])
            except SystemExit as exc:
                status = exc.code
        combined = out.getvalue() + err.getvalue()
        self.assertEqual(status, expected, combined)
        self._assert_no_leaks(combined, *extra_markers)
        return json.loads(out.getvalue()) if status == 0 else None

    def _run_module_cli(self, data_dir, *args, expected=0):
        child = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench', 'orphans', '--data', str(data_dir), *args],
            timeout=20,
            capture_output=True,
            text=True,
        )
        combined = child.stdout + child.stderr
        self.assertEqual(child.returncode, expected, combined)
        self._assert_no_leaks(combined, str(data_dir))
        return json.loads(child.stdout) if child.returncode == 0 else None

    def test_storage_estimate_measures_real_history_archive_and_free_pages(self):
        before_dir = self._snapshot_dir()
        preview = self._cli('--dry-run')
        self.assertEqual(self._snapshot_dir(), before_dir)

        storage = preview['storage']
        self.assertEqual(storage['database_bytes'], self.path.stat().st_size)
        self.assertGreater(storage['page_size'], 0)
        self.assertEqual(storage['allocated_bytes'], storage['page_count'] * storage['page_size'])
        self.assertEqual(storage['freelist_pages'], 0)
        self.assertEqual(storage['freelist_bytes'], 0)
        self.assertEqual(storage['live_bytes'], storage['allocated_bytes'])
        self.assertFalse(storage['reclaims_occupied_history'])
        self.assertIn('no_free_pages', preview['compact_blockers'])
        self.assertIsNone(preview['compact_preview'])

        history = storage['history']
        self.assertEqual(history['tables']['observations']['rows'], 4)
        self.assertEqual(history['tables']['source_generation']['rows'], 2)
        self.assertEqual(history['tables']['job']['rows'], 4)
        if storage['dbstat_available']:
            self.assertEqual(
                history['total_bytes'],
                history['measurement_bytes']
                + history['source_bytes']
                + history['job_bytes']
                + history['other_history_bytes'],
            )
        else:
            self.assertIsNone(history['total_bytes'])
            self.assertIsNone(history['tables']['observations']['bytes'])
        self.assertEqual(storage['archive']['archived_endpoints'], 0)
        self.assertEqual(storage['archive']['retained_payload_bytes']['total'], 0)

        # Archiving retains history and does not conjure freed space.
        self._cli('--offline-copy', '--archive', '--confirm', preview['archive_preview'])
        after_archive = self._cli('--dry-run')
        arch = after_archive['storage']['archive']
        self.assertEqual(arch['archived_endpoints'], 1)
        self.assertGreater(arch['membership_payload_bytes'], 0)
        self.assertEqual(arch['retained_rows']['endpoints'], 1)
        self.assertEqual(arch['retained_rows']['observations'], 2)
        self.assertEqual(arch['retained_rows']['membership_source'], 1)
        self.assertEqual(arch['retained_rows']['job_item'], 2)
        self.assertEqual(arch['retained_rows']['legacy'], 2)
        self.assertGreater(arch['retained_payload_bytes']['total'], 0)
        self.assertEqual(after_archive['storage']['freelist_pages'], 0)
        self.assertIsNone(after_archive['compact_preview'])

        # Deleting bulk history rows leaves free SQLite pages to reclaim.
        self._create_free_pages()
        ready = self._cli('--dry-run')
        self.assertGreater(ready['storage']['freelist_pages'], 0)
        self.assertEqual(
            ready['storage']['freelist_bytes'],
            ready['storage']['freelist_pages'] * ready['storage']['page_size'],
        )
        self.assertEqual(ready['compact_blockers'], [])
        self.assertIsNotNone(ready['compact_preview'])

    def test_end_to_end_cli_archive_compact_and_restore_preserves_everything(self):
        self._create_free_pages()
        # A hole between live rows must survive. Removing only trailing bulk
        # records would never detect an accidental rowid renumbering.
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE observations SET rowid=rowid+50 WHERE rowid>2')
            self.assertEqual([r[0] for r in conn.execute('SELECT rowid FROM observations ORDER BY rowid')],
                             [1, 2, 53, 54])
        preview = self._run_module_cli(self.home, '--dry-run')
        moved = self._run_module_cli(
            self.home, '--offline-copy', '--archive', '--confirm', preview['archive_preview']
        )
        self.assertEqual(moved, {'mode': 'archive', 'moved': 1, 'deleted': 0})

        pre_compact = self._run_module_cli(self.home, '--dry-run')
        self.assertGreater(pre_compact['storage']['freelist_pages'], 0)
        before_snapshot = self._snapshot_dir()

        compacted = self._run_module_cli(
            self.home,
            '--offline-copy',
            '--compact-into',
            str(self.target),
            '--confirm',
            pre_compact['compact_preview'],
        )
        self.assertEqual(self._snapshot_dir(), before_snapshot)
        self.assertTrue(self.target.is_file())
        self.assertEqual(compacted['mode'], 'compact')
        self.assertEqual(compacted['deleted'], 0)
        self.assertTrue(compacted['verified'])
        self.assertFalse(compacted['reclaims_occupied_history'])
        self.assertEqual(compacted['database_bytes_before'], self.path.stat().st_size)
        self.assertEqual(compacted['database_bytes_after'], self.target.stat().st_size)
        self.assertEqual(
            compacted['reclaimed_bytes'],
            compacted['database_bytes_before'] - compacted['database_bytes_after'],
        )
        self.assertGreater(compacted['reclaimed_bytes'], 0)
        self.assertLess(compacted['database_bytes_after'], compacted['database_bytes_before'])
        self.assertLess(compacted['page_count_after'], compacted['page_count_before'])
        self.assertGreater(compacted['freelist_pages_before'], 0)
        self.assertEqual(compacted['freelist_pages_after'], 0)
        self.assertEqual(compacted['freelist_bytes_after'], 0)
        self.assertEqual(compacted['output_sha256'], db.sha256_file(self.target))

        with (
            closing(sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True)) as src_conn,
            closing(sqlite3.connect(self.target.as_uri() + '?mode=ro&immutable=1', uri=True)) as dst_conn,
        ):
            self.assertEqual(db.read_header(dst_conn), (db.SCHEMA_VERSION, db.APPLICATION_ID))
            self.assertEqual(db.describe(src_conn), db.describe(dst_conn))
            self.assertTrue(db._matching_snapshot(src_conn, dst_conn))
            self.assertEqual(dst_conn.execute('SELECT rowid FROM observations ORDER BY rowid').fetchall(),
                             [(1,), (2,), (53,), (54,)])
            self.assertIsNone(dst_conn.execute('PRAGMA foreign_key_check').fetchone())
            for row_id, canonical in dst_conn.execute('SELECT id, canonical FROM endpoints'):
                self.assertEqual(db.endpoint_id(canonical), row_id)
            self.assertEqual(
                dst_conn.execute("SELECT secret_ref FROM accesses WHERE id='vault-a'").fetchone()[0],
                SECRET_REF,
            )

        # Reconstitute the complete stopped workspace around the new database.
        shutil.copytree(self.home, self.out_dir, dirs_exist_ok=True, ignore=shutil.ignore_patterns(db.DB_FILENAME))
        new_report = self._run_module_cli(self.out_dir, '--dry-run')
        self.assertEqual(new_report['storage']['freelist_pages'], 0)
        self.assertEqual(new_report['compact_blockers'], ['no_free_pages'])
        self.assertIsNone(new_report['compact_preview'])
        self.assertEqual((new_report['archived'], new_report['restorable'], new_report['eligible']), (1, 1, 0))

        restored = self._run_module_cli(
            self.out_dir, '--offline-copy', '--restore', '--confirm', new_report['restore_preview']
        )
        self.assertEqual(restored, {'mode': 'restore', 'moved': 1, 'deleted': 0})
        with closing(sqlite3.connect(self.target.as_uri() + '?mode=ro&immutable=1', uri=True)) as dst_conn:
            members = sorted(
                dst_conn.execute('SELECT collection_id, endpoint_id, origin, added_at FROM membership').fetchall()
            )
            self.assertEqual(
                members,
                sorted([(BASE, self.key, 'public', OLD), (BASE, self.marked_key, 'public', OLD)]),
            )

    def test_compact_requires_offline_copy_matching_token_and_safe_new_target(self):
        self._create_free_pages()
        preview = self._cli('--dry-run')
        token = preview['compact_preview']
        before = self._snapshot_dir()

        # Flag and confirmation errors
        for bad_args in (
            ('--compact-into', ''),
            ('--compact-into', '   '),
            ('--compact-into', str(self.target)),
            ('--compact-into', str(self.target), '--offline-copy'),
            ('--compact-into', str(self.target), '--confirm', token),
            ('--offline-copy', '--confirm', token),
            ('--apply',),
            ('--dry-run', '--compact-into', str(self.target), '--offline-copy', '--confirm', token),
            ('--archive', '--compact-into', str(self.target), '--offline-copy', '--confirm', token),
            ('--compact-into', str(self.target), '--offline-copy', '--confirm', preview['archive_preview']),
            ('--compact-into', str(self.target), '--offline-copy', '--confirm', '0' * 64),
        ):
            self._cli(*bad_args, expected=2)
            self.assertFalse(os.path.lexists(self.target))

        # Unsafe targets
        existing_file = self.out_dir / 'existing.sqlite3'
        existing_file.write_bytes(b'preserve-me')
        sidecar_target = self.out_dir / 'with-sidecar.sqlite3'
        (self.out_dir / 'with-sidecar.sqlite3-wal').write_bytes(b'wal')
        link_targets = []
        try:
            dangling_link = self.out_dir / 'dangling.sqlite3'
            dangling_link.symlink_to(self.out_dir / 'missing.sqlite3')
            link_targets.append(str(dangling_link))
            sym_dir = self.root / 'sym-dir'
            sym_dir.symlink_to(self.out_dir, target_is_directory=True)
            link_targets.append(str(sym_dir / 'via-symlink.sqlite3'))
        except OSError:
            if os.name != 'nt':
                raise

        bad_targets = (
            ':memory:',
            'file:mem.sqlite3?mode=memory',
            'http://127.0.0.1/out.sqlite3',
            str(self.home / 'inside.sqlite3'),
            str(self.out_dir) + os.sep,
            str(self.out_dir / '.'),
            str(existing_file),
            *link_targets,
            str(sidecar_target),
            str(self.root / 'missing-parent' / 'out.sqlite3'),
            str(self.out_dir / 'http://user:pass@127.0.0.1:8080.sqlite3'),
            *(str(self.out_dir / ('new.sqlite3' + suffix))
              for suffix in ('-wal', '-WaL', '-ShM', '-journal', '-JOURNAL', '-wal.')),
        )
        for dest in bad_targets:
            self._cli('--offline-copy', '--compact-into', dest, '--confirm', token, expected=2, extra_markers=(dest,))
        self.assertEqual(existing_file.read_bytes(), b'preserve-me')
        self.assertEqual(self._snapshot_dir(), before)

    def test_compact_refuses_hardlinked_copy_plaintext_credentials_and_triggers(self):
        self._create_free_pages()

        # Hardlink
        hardlink = self.root / 'hardlink.sqlite3'
        os.link(self.path, hardlink)
        try:
            rep = self._cli('--dry-run')
            self.assertIn('hardlinked_database', rep['compact_blockers'])
            self.assertIsNone(rep['compact_preview'])
            token = orphans._token(
                self.home,
                orphans._snapshot(self.home),
                'compact',
                orphan_compact.plan_fingerprint(rep['storage']),
            )
            self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        finally:
            hardlink.unlink()

        # Plaintext credential in DB
        with closing(db.connect(self.path)) as conn:
            conn.execute(
                "INSERT INTO endpoints(id, canonical) VALUES ('cred-id', 'http://alice:SecretValue99@10.0.0.5:8080')"
            )
            conn.commit()
        rep = self._cli('--dry-run', extra_markers=('SecretValue99', 'alice'))
        self.assertIn('plaintext_credentials_present', rep['compact_blockers'])
        self.assertIsNone(rep['compact_preview'])
        token = orphans._token(
            self.home,
            orphans._snapshot(self.home),
            'compact',
            orphan_compact.plan_fingerprint(rep['storage']),
        )
        self._cli(
            '--offline-copy',
            '--compact-into',
            str(self.target),
            '--confirm',
            token,
            expected=2,
            extra_markers=('SecretValue99', 'alice'),
        )
        with closing(db.connect(self.path)) as conn:
            conn.execute("DELETE FROM endpoints WHERE id='cred-id'")
            conn.commit()

        # Trigger in DB
        with closing(db.connect(self.path)) as conn:
            conn.execute('CREATE TRIGGER t_guard AFTER INSERT ON pools BEGIN SELECT 1; END')
            conn.commit()
        rep = self._cli('--dry-run')
        self.assertIn('unsupported_database_structure', rep['compact_blockers'])
        self.assertIsNone(rep['compact_preview'])
        token = orphans._token(
            self.home,
            orphans._snapshot(self.home),
            'compact',
            orphan_compact.plan_fingerprint(rep['storage']),
        )
        self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        self.assertFalse(self.target.exists())

    def test_compact_refuses_active_wal_held_locks_and_mid_flight_change(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']

        # Held lock
        for lock in ('workbench.lock', 'gui-instance.lock'):
            with maintenance.exclusive_lock(self.home / lock):
                self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
                self.assertFalse(self.target.exists())

        # Live SQLite writer / active WAL sidecars
        with closing(db.connect(self.path)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
            self.assertFalse(self.target.exists())
            conn.rollback()

        # Stray WAL sidecar
        wal = self.home / (db.DB_FILENAME + '-wal')
        wal.write_bytes(b'active-wal')
        self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        wal.unlink()

        # Source modified after preview
        token = self._cli('--dry-run')['compact_preview']
        (self.home / orphans.ANNOTATIONS).write_text(
            json.dumps({'entries': {MARKED: {'note': 'updated'}}}),
            encoding='utf-8',
        )
        self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        self.assertFalse(self.target.exists())

        # Mid-flight WAL appearance during VACUUM INTO
        token = self._cli('--dry-run')['compact_preview']
        real_vacuum = orphan_compact._vacuum_into

        def mutate_during_vacuum(conn, staged):
            real_vacuum(conn, staged)
            wal.write_bytes(b'concurrent-wal')

        with patch.object(orphan_compact, '_vacuum_into', side_effect=mutate_during_vacuum):
            self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        wal.unlink()
        self.assertFalse(self.target.exists())
        self.assertEqual([p.name for p in self.out_dir.iterdir() if p.name.startswith('.pwb-compact-')], [])

    def test_no_overwriting_fallback_without_atomic_link_support(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']
        original = self._snapshot_dir()
        args = ('--offline-copy', '--compact-into', str(self.target), '--confirm', token)
        reasons = {getattr(errno, name) for name in ('EPERM', 'EXDEV', 'ENOTSUP', 'EOPNOTSUPP')
                   if hasattr(errno, name)}
        for reason in reasons:
            with self.subTest(reason=reason), patch.object(os, 'link', side_effect=OSError(reason, 'unsupported')):
                self._cli(*args, expected=2)
                self.assertEqual(list(self.out_dir.iterdir()), [])
        link = os.link

        def claim(staged, destination):
            self.target.write_bytes(b'other writer')
            link(staged, destination)

        with patch.object(os, 'link', side_effect=claim):
            self._cli(*args, expected=2)
        self.assertEqual(self.target.read_bytes(), b'other writer')
        self.assertEqual(self._snapshot_dir(), original)

    def test_sidecar_appearing_during_vacuum_or_final_verification_stops_publication(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']
        original = self._snapshot_dir()
        vacuum, checksum = orphan_compact._vacuum_into, db.sha256_file
        for suffix in ('-wal', '-shm', '-journal'):
            destination = self.out_dir / ('report' + suffix[1:] + '.sqlite3')
            sidecar = Path(str(destination) + suffix)

            def late_sidecar(conn, staged):
                vacuum(conn, staged)
                sidecar.write_bytes(b'other journal')

            def late_checksum(staged):
                digest = checksum(staged)
                sidecar.write_bytes(b'other journal')
                return digest

            change = (patch.object(db, 'sha256_file', late_checksum) if suffix == '-journal'
                      else patch.object(orphan_compact, '_vacuum_into', late_sidecar))
            with self.subTest(suffix=suffix), change:
                self._cli('--offline-copy', '--compact-into', str(destination), '--confirm', token, expected=2)
            self.assertFalse(destination.exists())
            self.assertEqual(sidecar.read_bytes(), b'other journal')
        self.assertEqual(self._snapshot_dir(), original)
        self.assertFalse(list(self.out_dir.glob('.pwb-compact-*')))

    def test_parent_swapped_during_preview_or_after_vacuum_never_receives_output(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']
        args = ('--offline-copy', '--compact-into', str(self.target), '--confirm', token)
        report, vacuum = orphans.report, orphan_compact._vacuum_into

        def swap(name):
            self.out_dir.rename(self.root / name)
            self.out_dir.mkdir()
            (self.out_dir / 'existing').write_bytes(b'preserved')

        def swap_in_preview(data):
            result = report(data)
            swap('first')
            return result

        with patch.object(orphans, 'report', swap_in_preview), patch.object(orphan_compact, '_vacuum_into') as call:
            self._cli(*args, expected=2)
            call.assert_not_called()

        def swap_during_vacuum(conn, staged):
            vacuum(conn, staged)
            swap('second')
            # A matching directory name in the replacement is not our staging area.
            staged.parent.mkdir()
            staged.write_bytes(b'foreign file')

        with patch.object(orphan_compact, '_vacuum_into', swap_during_vacuum):
            self._cli(*args, expected=2)
        self.assertFalse(self.target.exists())
        self.assertEqual((self.out_dir / 'existing').read_bytes(), b'preserved')
        foreign, = self.out_dir.glob('.pwb-compact-*/compacted.sqlite3')
        self.assertEqual(foreign.read_bytes(), b'foreign file')

    def test_missing_required_table_and_integrity_or_foreign_key_errors_issue_no_token(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']
        with closing(db.connect(self.path)) as conn:
            self.assertEqual(set(db.tables(conn)), orphan_compact._WORKBENCH_TABLES)
        for i, script in enumerate((
                'DROP TABLE api_keys',
                "PRAGMA foreign_keys=OFF; INSERT INTO membership VALUES('missing','other',0,'public')",
                "PRAGMA ignore_check_constraints=ON; INSERT INTO candidate_scope_exclusion"
                "(proxy, created_at, exclusive, shared) VALUES('private.invalid',1,1,1)")):
            folder = self.root / str(i)
            shutil.copytree(self.home, folder)
            with closing(sqlite3.connect(folder / db.DB_FILENAME)) as conn:
                conn.executescript(script)
                conn.commit()
            with closing(sqlite3.connect(folder / db.DB_FILENAME)) as conn:
                if i == 0:
                    self.assertNotIn('api_keys', db.tables(conn))
                elif i == 1:
                    self.assertIsNotNone(conn.execute('PRAGMA foreign_key_check').fetchone())
                else:
                    self.assertNotEqual(conn.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            before = self._snapshot_dir(folder)
            with self.subTest(case=i):
                self._run_module_cli(folder, '--dry-run', expected=2)
                self._run_module_cli(folder, '--offline-copy', '--compact-into', str(self.target),
                                     '--confirm', token, expected=2)
            self.assertEqual(self._snapshot_dir(folder), before)
            self.assertFalse(self.target.exists())

    def test_compact_handles_temporary_out_of_space_and_succeeds_after_retry(self):
        self._create_free_pages()
        token = self._cli('--dry-run')['compact_preview']
        before = self._snapshot_dir()

        # Pre-flight low disk space
        with patch.object(orphan_compact.shutil, 'disk_usage', return_value=SimpleNamespace(free=1024)):
            self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
        self.assertFalse(self.target.exists())
        self.assertEqual(self._snapshot_dir(), before)

        # Mid-flight SQLITE_FULL and ENOSPC
        for exc in (
            sqlite3.OperationalError('database or disk is full'),
            OSError(errno.ENOSPC, 'No space left on device'),
        ):
            with patch.object(orphan_compact, '_vacuum_into', side_effect=exc):
                self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=2)
            self.assertFalse(self.target.exists())
            self.assertEqual([p.name for p in self.out_dir.iterdir() if p.name.startswith('.pwb-compact-')], [])
            self.assertEqual(self._snapshot_dir(), before)

        # Retry succeeds with the same preview token once disk space is back
        result = self._cli('--offline-copy', '--compact-into', str(self.target), '--confirm', token, expected=0)
        self.assertTrue(result['verified'])
        self.assertEqual(result['freelist_pages_after'], 0)
        self.assertTrue(self.target.is_file())
        self.assertEqual(self._snapshot_dir(), before)

    def test_storage_estimate_falls_back_cleanly_without_dbstat(self):
        self._create_free_pages()
        with patch.object(orphan_compact, '_dbstat_by_table', return_value=(False, {})):
            report = self._cli('--dry-run')
        storage = report['storage']
        self.assertFalse(storage['dbstat_available'])
        self.assertIsNone(storage['unused_page_bytes'])
        self.assertIsNone(storage['history']['total_bytes'])
        self.assertIsNone(storage['history']['measurement_bytes'])
        self.assertEqual(storage['history']['tables']['observations']['rows'], 4)
        self.assertIsNone(storage['history']['tables']['observations']['bytes'])
        self.assertGreater(storage['freelist_pages'], 0)
        self.assertGreater(storage['freelist_bytes'], 0)
        self.assertIsNotNone(report['compact_preview'])


if __name__ == '__main__':
    unittest.main()
