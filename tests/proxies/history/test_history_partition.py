"""Lossless offline history partitioning and verifiable full restore tests."""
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
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history_partition, orphan_evidence, orphans
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support import web_support, workbench_support
from tests.support.offline_guard import offline_network

NOW = int(time.time())
DAY = history_partition.DAY
BASE = db.PUBLIC_COLLECTION_ID
ARCHIVE = orphan_evidence.ARCHIVE
PROFILE = web_support.profile_id()
PROXY = 'http://11.0.0.1:8123'
PROXY2 = 'http://11.0.0.2:8123'
MARKED = 'http://11.0.0.3:8123'
ACTIVE_PUB = 'http://11.0.0.4:8123'
PRIVATE_ONLY = 'http://11.0.0.5:8123'
CORESIDENT = 'http://11.0.0.6:8123'
OTHER = 'http://11.0.0.9:8123'
OLD_ARCHIVE = NOW - 150 * DAY
OLD_120 = NOW - 120 * DAY
OLD_100 = NOW - 100 * DAY
OLD_91 = NOW - 91 * DAY
SECRET_REF = 'sec_0123456789abcdef0123456789abcdef'


class HistoryPartitionTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / 'offline-copy'
        self.home.mkdir()
        self.part_dir = self.root / 'partitioned-copy'
        self.restored_db = self.root / 'restored.sqlite3'
        self.path = self.home / db.DB_FILENAME
        self.settings = self.home / 'gui-settings.json'
        self.catalog = source_catalog.load_bundled()
        self.plan = proxytool.source_plan_of(self.catalog['sources'][0])
        self.selection = source_catalog.migrate_settings(
            {'use_sources': True, 'sources': [self.plan.legacy_specs[0]]}, self.catalog
        )
        self.settings.write_text(json.dumps(self.selection), encoding='utf-8')
        db.migrate(self.path, now=OLD_ARCHIVE)
        with closing(db.connect(self.path)) as conn:
            workbench_support.store_profile(conn, PROFILE, web_support.PROFILE_CONFIG)
            conn.execute(
                'INSERT OR IGNORE INTO collections(id, name, kind, archived_at, created_at) VALUES (?,?,?,?,?)',
                (ARCHIVE, orphan_evidence.NAME, 'private', OLD_120, OLD_120),
            )
            conn.commit()
        self.enterContext(patch.object(orphans.time, 'time', return_value=NOW))
        self.obs_seq = 0

    def _add_archived_public(self, conn, proxy, *, added_at=OLD_ARCHIVE):
        key = db.upsert_endpoint(conn, proxy)
        db.add_member(conn, ARCHIVE, key, origin='public', now=added_at)
        conn.execute(
            "INSERT OR IGNORE INTO membership_source VALUES(?,?,?,'public',?,?)",
            (BASE, key, self.plan.source_id, added_at, added_at),
        )
        return key

    def _add_public(self, conn, proxy, *, added_at=OLD_ARCHIVE):
        key = db.upsert_endpoint(conn, proxy)
        db.add_member(conn, BASE, key, origin='public', now=added_at)
        conn.execute(
            "INSERT OR IGNORE INTO membership_source VALUES(?,?,?,'public',?,?)",
            (BASE, key, self.plan.source_id, added_at, added_at),
        )
        return key

    def _insert_obs(
        self,
        conn,
        proxy,
        started_at,
        finished_at=None,
        *,
        job_id=None,
        profile_id=PROFILE,
        profile_revision=1,
        verdict_extra=None,
        verdict_raw=None,
        pad_bytes=2048,
        access_id=None,
        access_revision=1,
        create_anon_access=True,
    ):
        self.obs_seq += 1
        obs_id = f'obs-{self.obs_seq:06d}'
        key = db.upsert_endpoint(conn, proxy)
        if access_id is None:
            access_id = f'acc-{key}'
        if create_anon_access:
            conn.execute(
                "INSERT OR IGNORE INTO accesses(id, endpoint_id, mode, access_revision, created_at) VALUES (?,?,'none',?,?)",
                (access_id, key, access_revision, OLD_ARCHIVE),
            )
        if finished_at is None:
            finished_at = started_at
        if verdict_raw is None:
            payload = web_support.measurement(
                proxy,
                now=started_at,
                age=0,
                history={'checks': 1, 'passes': 0, 'last_ok': None},
            )
            payload.update(
                endpoint_id=key,
                profile_id=profile_id,
                profile_revision=profile_revision,
                check_passed=False,
            )
            if job_id is not None:
                payload['job_id'] = job_id
            if pad_bytes:
                payload['pad'] = 'p' * pad_bytes
            if verdict_extra:
                payload.update(verdict_extra)
            verdict_raw = json.dumps(payload, ensure_ascii=False)
        conn.execute(
            """INSERT INTO observations(
                id, job_id, endpoint_id, access_id, access_revision,
                profile_id, profile_revision, started_at, finished_at, verdict
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (obs_id, job_id, key, access_id, access_revision, profile_id, profile_revision, started_at, finished_at, verdict_raw),
        )
        conn.commit()
        return obs_id

    def _seed_standard_history(self):
        with closing(db.connect(self.path)) as conn:
            self._add_archived_public(conn, PROXY)
            self._add_archived_public(conn, PROXY2)
            # 12 old observations on PROXY and PROXY2 (>90d), plus 1 latest (<90d) on PROXY and 1 latest (100d) on PROXY2
            old_ids = []
            for i in range(6):
                old_ids.append(self._insert_obs(conn, PROXY, OLD_120 + i * 60))
                old_ids.append(self._insert_obs(conn, PROXY2, OLD_120 + i * 60))
            keep_recent = self._insert_obs(conn, PROXY, NOW - 10 * DAY)
            keep_latest_old = self._insert_obs(conn, PROXY2, OLD_100)
            # Introduce non-contiguous rowid holes on kept rows to verify rowid preservation.
            conn.execute('UPDATE observations SET rowid = rowid + 100 WHERE id = ?', (keep_latest_old,))
            conn.execute('UPDATE observations SET rowid = rowid + 200 WHERE id = ?', (keep_recent,))
            conn.commit()
        return old_ids, keep_recent, keep_latest_old

    def _snapshot_dir(self, directory=None):
        directory = directory or self.home
        return {
            item.name: (item.stat().st_mtime_ns, item.read_bytes() if item.is_file() else None)
            for item in sorted(directory.iterdir())
        }

    def _assert_no_leaks(self, text, *extra_markers):
        markers = (
            PROXY,
            PROXY2,
            MARKED,
            ACTIVE_PUB,
            PRIVATE_ONLY,
            CORESIDENT,
            OTHER,
            db.endpoint_id(PROXY),
            db.endpoint_id(MARKED),
            'Private-Note-Marker',
            SECRET_REF,
            str(self.root),
            str(self.home),
            str(self.part_dir),
            self.plan.url,
            *extra_markers,
        )
        for marker in markers:
            self.assertNotIn(marker, text)

    def _cli(self, *args, data_dir=None, expected=0, extra_markers=()):
        out, err = io.StringIO(), io.StringIO()
        target_data = data_dir or self.home
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = orphans.main(['--data', str(target_data), *args])
            except SystemExit as exc:
                status = exc.code
        combined = out.getvalue() + err.getvalue()
        self.assertEqual(status, expected, combined)
        self._assert_no_leaks(combined, *extra_markers)
        return json.loads(out.getvalue()) if status == 0 else None

    def _run_module_cli(self, data_dir, *args, expected=0):
        child = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench', 'orphans', '--data', str(data_dir), *args],
            timeout=25,
            capture_output=True,
            text=True,
        )
        combined = child.stdout + child.stderr
        self.assertEqual(child.returncode, expected, combined)
        self._assert_no_leaks(combined, str(data_dir))
        return json.loads(child.stdout) if child.returncode == 0 else None

    def test_end_to_end_cli_partition_working_copy_and_verifiable_full_restore(self):
        old_ids, keep_recent, keep_latest_old = self._seed_standard_history()
        before_home = self._snapshot_dir(self.home)

        preview = self._run_module_cli(self.home, '--dry-run')
        self.assertEqual(self._snapshot_dir(self.home), before_home)
        self.assertEqual(preview['partition_blockers'], [])
        self.assertIsNotNone(preview['partition_preview'])
        part_plan = preview['partition']
        self.assertEqual(part_plan['retention_days'], 90)
        self.assertEqual(part_plan['total_observations'], 14)
        self.assertEqual(part_plan['eligible_observations'], len(old_ids))
        self.assertEqual(part_plan['retained_observations'], 2)
        self.assertEqual(part_plan['eligible_endpoints'], 2)
        self.assertTrue(part_plan['reclaims_occupied_history'])
        self.assertEqual(part_plan['retained_reasons'], {'latest_for_key': 2})

        result = self._run_module_cli(
            self.home,
            '--offline-copy',
            '--partition-into',
            str(self.part_dir),
            '--confirm',
            preview['partition_preview'],
        )
        self.assertEqual(self._snapshot_dir(self.home), before_home)
        self.assertTrue(result['verified'])
        self.assertEqual(result['mode'], 'partition')
        self.assertEqual(result['deleted'], 0)
        self.assertEqual(result['moved'], 12)
        self.assertEqual(result['kept_observations'], 2)
        self.assertEqual(result['retention_days'], 90)
        self.assertTrue(result['reclaims_occupied_history'])
        self.assertGreater(result['reclaimed_main_bytes'], 0)
        self.assertLess(result['compact_database_bytes'], result['database_bytes_before'])

        compact_path = self.part_dir / db.DB_FILENAME
        cold_path = self.part_dir / history_partition.COLD_DB_FILENAME
        manifest_path = self.part_dir / history_partition.MANIFEST_FILENAME
        self.assertEqual(
            sorted(p.name for p in self.part_dir.iterdir()),
            sorted([db.DB_FILENAME, history_partition.COLD_DB_FILENAME, history_partition.MANIFEST_FILENAME]),
        )
        manifest_text = manifest_path.read_text(encoding='utf-8')
        self._assert_no_leaks(manifest_text)
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest['format'], history_partition.FORMAT)
        self.assertEqual(manifest['retention_days'], 90)
        self.assertEqual(manifest['observations']['moved_rows'], 12)
        self.assertEqual(manifest['observations']['kept_rows'], 2)

        # Compact DB is smaller, free of freelist pages, and preserves kept rowids.
        with closing(sqlite3.connect(compact_path.as_uri() + '?mode=ro&immutable=1', uri=True)) as cmp_conn:
            self.assertEqual(db.read_header(cmp_conn), (db.SCHEMA_VERSION, db.APPLICATION_ID))
            self.assertEqual(cmp_conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertIsNone(cmp_conn.execute('PRAGMA foreign_key_check').fetchone())
            self.assertEqual(cmp_conn.execute('PRAGMA freelist_count').fetchone()[0], 0)
            kept = cmp_conn.execute('SELECT _rowid_, id FROM observations ORDER BY _rowid_').fetchall()
            self.assertEqual([r[1] for r in kept], [keep_latest_old, keep_recent])

        # Cold archive is autonomous and never mistaken for a main Workbench database.
        with self.assertRaises(db.DbForeignError):
            db.open_db(cold_path, create=False)
        with closing(sqlite3.connect(cold_path.as_uri() + '?mode=ro&immutable=1', uri=True)) as cld_conn:
            self.assertEqual(
                db.read_header(cld_conn),
                (history_partition.COLD_SCHEMA_VERSION, history_partition.COLD_APPLICATION_ID),
            )
            self.assertEqual(cld_conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(cld_conn.execute('PRAGMA freelist_count').fetchone()[0], 0)
            cold_rows = cld_conn.execute('SELECT source_rowid, id FROM cold_observations ORDER BY source_rowid').fetchall()
            self.assertEqual([r[1] for r in cold_rows], old_ids)

        # Reconstitute a working copy from the compact DB and verify orphans --dry-run & --restore work.
        work_copy = self.root / 'work-copy'
        shutil.copytree(self.home, work_copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns(db.DB_FILENAME))
        shutil.copy2(compact_path, work_copy / db.DB_FILENAME)
        work_rep = self._run_module_cli(work_copy, '--dry-run')
        self.assertEqual(work_rep['storage']['freelist_pages'], 0)
        self.assertEqual((work_rep['archived'], work_rep['restorable']), (2, 2))
        restored_members = self._run_module_cli(
            work_copy, '--offline-copy', '--restore', '--confirm', work_rep['restore_preview']
        )
        self.assertEqual(restored_members, {'mode': 'restore', 'moved': 2, 'deleted': 0})

        # Full lossless restore from the untouched partition directory into a new standalone file.
        part_snapshot = self._snapshot_dir(self.part_dir)
        restored = self._run_module_cli(
            self.part_dir,
            '--offline-copy',
            '--restore-partition-into',
            str(self.restored_db),
        )
        self.assertEqual(self._snapshot_dir(self.part_dir), part_snapshot)
        self.assertEqual(self._snapshot_dir(self.home), before_home)
        self.assertEqual(restored['mode'], 'restore-partition')
        self.assertTrue(restored['verified'])
        self.assertEqual(restored['deleted'], 0)
        self.assertEqual(restored['restored_observations'], 12)
        self.assertEqual(restored['total_observations'], 14)

        with (
            closing(sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True)) as orig_conn,
            closing(sqlite3.connect(self.restored_db.as_uri() + '?mode=ro&immutable=1', uri=True)) as res_conn,
        ):
            self.assertEqual(res_conn.execute('PRAGMA freelist_count').fetchone()[0], 0)
            self.assertIsNone(res_conn.execute('PRAGMA foreign_key_check').fetchone())
            self.assertTrue(db._matching_snapshot(orig_conn, res_conn))

    def test_retention_window_90_days_and_latest_per_key_rules(self):
        prof_b = 'prof-b-00000000000000'
        with closing(db.connect(self.path)) as conn:
            self._add_archived_public(conn, PROXY)
            cutoff = NOW - 90 * DAY
            # Key 1: (PROFILE, 1) -> exact boundary timestamps + < cutoff
            id_old_1 = self._insert_obs(conn, PROXY, NOW - 120 * DAY)
            id_old_2 = self._insert_obs(conn, PROXY, cutoff - 1)
            id_exact_cutoff = self._insert_obs(conn, PROXY, cutoff)  # >= cutoff -> retained
            id_89d = self._insert_obs(conn, PROXY, NOW - 89 * DAY)     # < 90d -> retained (and latest)
            # Key 2: (PROFILE, 2) -> all old, latest must stay
            id_p2_old = self._insert_obs(conn, PROXY, NOW - 110 * DAY, profile_revision=2)
            id_p2_latest = self._insert_obs(conn, PROXY, NOW - 95 * DAY, profile_revision=2)
            # Key 3: (prof_b, 1) -> tied latest timestamps: both tied rows stay
            id_pb_old = self._insert_obs(conn, PROXY, NOW - 130 * DAY, profile_id=prof_b)
            id_pb_tie1 = self._insert_obs(conn, PROXY, NOW - 95 * DAY, profile_id=prof_b)
            id_pb_tie2 = self._insert_obs(conn, PROXY, NOW - 95 * DAY, profile_id=prof_b)
            # Key 4: (prof_c, 1) -> one invalid timestamp fails closed for the whole key
            self._insert_obs(conn, PROXY, NOW - 120 * DAY, profile_id='prof-c')
            self._insert_obs(conn, PROXY, NOW + 10, profile_id='prof-c')  # future timestamp!

            for bad_days in (89, 0, -1, True, 90.0):
                with self.assertRaises(ValueError):
                    history_partition.evaluate(self.home, conn, self.path, NOW, marked=set(), retention_days=bad_days)

            plan, blockers, pairs = history_partition.evaluate(self.home, conn, self.path, NOW, marked=set())

        self.assertEqual(blockers, [])
        self.assertEqual(
            [obs_id for _, obs_id in pairs],
            [id_old_1, id_old_2, id_p2_old, id_pb_old],
        )
        self.assertEqual(plan['retained_observations'], 7)
        self.assertEqual(plan['retained_reasons']['within_retention_window'], 1)
        self.assertEqual(plan['retained_reasons']['latest_for_key'], 4)
        self.assertEqual(plan['retained_reasons']['unknown_or_invalid_timestamp'], 2)
        self.assertNotIn(id_exact_cutoff, [p[1] for p in pairs])
        self.assertNotIn(id_89d, [p[1] for p in pairs])
        self.assertNotIn(id_p2_latest, [p[1] for p in pairs])
        self.assertNotIn(id_pb_tie1, [p[1] for p in pairs])
        self.assertNotIn(id_pb_tie2, [p[1] for p in pairs])

    def test_protects_all_user_data_references_and_unverified_records(self):
        with closing(db.connect(self.path)) as conn:
            # 1. Safe archived endpoint (only its old unreferenced obs should move)
            self._add_archived_public(conn, PROXY)
            safe_move = self._insert_obs(conn, PROXY, OLD_120)
            self._insert_obs(conn, PROXY, OLD_100)  # latest for key -> kept

            # 2. Protected by result.observation_id / job_item.observation_id / job_event / checkpoint / audit_log / export_artifact
            res_ref_obs = self._insert_obs(conn, PROXY, OLD_120 + 1)
            conn.execute(
                "INSERT INTO results(profile, proxy, payload, observation_id, endpoint_id, access_id, access_revision, profile_id, profile_revision, checked_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (PROFILE, PROXY, json.dumps({'collection_id': BASE}), res_ref_obs, db.endpoint_id(PROXY), db.PUBLIC_ACCESS_ID, 1, PROFILE, 1, OLD_120 + 1),
            )
            job_item_obs = self._insert_obs(conn, PROXY, OLD_120 + 2)
            conn.execute(
                "INSERT INTO job(id, kind, state, profile_id, profile_revision, collection_id, created_at, started_at, finished_at) "
                "VALUES ('job-old-pub', 'check', 'succeeded', ?, 1, ?, ?, ?, ?)",
                (PROFILE, BASE, OLD_120, OLD_120, OLD_120 + 5),
            )
            conn.execute(
                "INSERT INTO job_item(job_id, item_id, endpoint_id, access_id, access_revision, state, observation_id) "
                "VALUES ('job-old-pub', ?, ?, ?, 1, 'done', ?)",
                (db.endpoint_id(PROXY), db.endpoint_id(PROXY), db.PUBLIC_ACCESS_ID, job_item_obs),
            )
            job_event_obs = self._insert_obs(conn, PROXY, OLD_120 + 3)
            conn.execute(
                "INSERT INTO job_event(job_id, seq, at, type, code, data_json) VALUES ('job-old-pub', 1, ?, 'item.verdict', 'OK', ?)",
                (OLD_120 + 3, json.dumps({'observation_id': job_event_obs})),
            )
            checkpoint_obs = self._insert_obs(conn, PROXY, OLD_120 + 4)
            conn.execute(
                "INSERT INTO checkpoint(job_id, name, at, state_json) VALUES ('job-old-pub', 'exec', ?, ?)",
                (OLD_120 + 4, json.dumps({'observation_id': checkpoint_obs})),
            )
            audit_obs = self._insert_obs(conn, PROXY, OLD_120 + 5)
            conn.execute(
                "INSERT INTO audit_log(at, operation, object_kind, object_id) VALUES (?, 'read', 'observation', ?)",
                (OLD_120 + 5, audit_obs),
            )
            export_obs = self._insert_obs(conn, PROXY, OLD_120 + 6)
            conn.execute(
                "INSERT INTO export_artifact(id, kind, collection_id, manifest_json) VALUES ('exp-1', 'csv', ?, ?)",
                (BASE, json.dumps({'observation_id': export_obs})),
            )

            # Observation linked to completed old public job WITHOUT job_item/job_event reference IS eligible.
            safe_job_obs = self._insert_obs(conn, PROXY, OLD_120 + 7, job_id='job-old-pub')
            # Observation linked to unverified/missing job is retained.
            self._insert_obs(conn, PROXY, OLD_120 + 8, job_id='missing-job')
            # Observation with malformed verdict JSON is retained.
            self._insert_obs(conn, PROXY, OLD_120 + 9, verdict_raw='{bad')

            # 3. Protected endpoints
            self._add_public(conn, ACTIVE_PUB)
            self._insert_obs(conn, ACTIVE_PUB, OLD_120)
            self._insert_obs(conn, ACTIVE_PUB, OLD_100)

            priv_col = db.create_collection(conn, 'User Private', kind='private', now=OLD_ARCHIVE)
            priv_ep = db.upsert_endpoint(conn, PRIVATE_ONLY)
            db.add_member(conn, priv_col, priv_ep, origin='manual', now=OLD_ARCHIVE)
            self._insert_obs(conn, PRIVATE_ONLY, OLD_120)
            self._insert_obs(conn, PRIVATE_ONLY, OLD_100)

            # Co-resident in ARCHIVE and private collection
            cores_ep = self._add_archived_public(conn, CORESIDENT)
            db.add_member(conn, priv_col, cores_ep, origin='manual', now=OLD_ARCHIVE)
            self._insert_obs(conn, CORESIDENT, OLD_120)
            self._insert_obs(conn, CORESIDENT, OLD_100)

            # Marked in gui-annotations.json
            self._add_archived_public(conn, MARKED)
            self._insert_obs(conn, MARKED, OLD_120)
            self._insert_obs(conn, MARKED, OLD_100)

            # Private access on archived endpoint
            priv_acc_proxy = 'http://11.0.0.10:8123'
            priv_acc_ep = self._add_archived_public(conn, priv_acc_proxy)
            conn.execute(
                "INSERT INTO accesses(id, endpoint_id, mode, access_revision, secret_ref) VALUES ('vault-priv',?,'basic',2,?)",
                (priv_acc_ep, SECRET_REF),
            )
            self._insert_obs(conn, priv_acc_proxy, OLD_120)
            self._insert_obs(conn, priv_acc_proxy, OLD_100)

            # Pool member, exclusion, import_batch, source_feed, active source_generation
            for idx, setup_fn in enumerate((
                lambda ep, pr: conn.execute("INSERT INTO pool_member(pool_id, endpoint_id) VALUES ('p1', ?)", (ep,)),
                lambda ep, pr: conn.execute("INSERT INTO candidate_scope_exclusion(proxy, created_at) VALUES (?, ?)", (pr, OLD_ARCHIVE)),
                lambda ep, pr: conn.execute("INSERT INTO import_batch(id, report_json) VALUES ('imp-1', ?)", (json.dumps({'added': [pr]}),)),
                lambda ep, pr: conn.execute(
                    "INSERT INTO source_feed(source_id, collection_id, mode, url_ref, public_url, source_format, header_refs_json, active_json, last_good_json) "
                    "VALUES ('sf-1', ?, 'http', 'r', 'u', 'txt', '{}', ?, '[]')",
                    (BASE, json.dumps([pr])),
                ),
                lambda ep, pr: (
                    conn.execute("INSERT INTO source_generation(id, source_id, state, active, created_at) VALUES (99, ?, 'delivered', 1, ?)", (self.plan.source_id, OLD_ARCHIVE)),
                    conn.execute("INSERT INTO source_generation_entry(generation_id, endpoint_id) VALUES (99, ?)", (ep,)),
                ),
            ), start=11):
                pr = f'http://11.0.0.{idx}:8123'
                ep = self._add_archived_public(conn, pr)
                setup_fn(ep, pr)
                self._insert_obs(conn, pr, OLD_120)
                self._insert_obs(conn, pr, OLD_100)
            conn.commit()

        (self.home / orphans.ANNOTATIONS).write_text(
            json.dumps({'entries': {MARKED: {'note': 'Private-Note-Marker'}}}),
            encoding='utf-8',
        )
        preview = self._cli('--dry-run')
        self.assertEqual(preview['partition_blockers'], [])
        self.assertEqual(preview['partition']['eligible_observations'], 2)

        res = self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', preview['partition_preview'])
        self.assertEqual(res['moved'], 2)
        with closing(sqlite3.connect((self.part_dir / history_partition.COLD_DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as cld:
            moved_ids = [r[0] for r in cld.execute('SELECT id FROM cold_observations ORDER BY source_rowid')]
            self.assertEqual(moved_ids, [safe_move, safe_job_obs])

    def test_indirect_references_protect_rows_across_endpoints(self):
        old_ids, _, _ = self._seed_standard_history()
        with closing(db.connect(self.path)) as conn:
            conn.execute("INSERT INTO audit_log(at,operation,scope_json) VALUES (?, 'read', ?)",
                         (OLD_120, json.dumps({'observations': [{'id': old_ids[0]}]})))
            other = self._add_public(conn, OTHER)
            conn.execute(
                "INSERT INTO results(profile,proxy,payload,endpoint_id,access_id) VALUES (?,?,?,?,?)",
                (PROFILE, OTHER, json.dumps({'observation_id': old_ids[1]}), other, 'private'),
            )
        plan = self._cli('--dry-run')['partition']
        self.assertEqual(plan['eligible_observations'], 10)
        self.assertEqual(plan['retained_reasons']['referenced_by_audit_log'], 1)
        self.assertEqual(plan['retained_reasons']['referenced_by_result'], 1)

    def test_concurrent_publication_preserves_competing_files_and_never_exposes_partial_set(self):
        self._seed_standard_history()
        token = self._cli('--dry-run')['partition_preview']
        publish = history_partition.corporate_bundle._publish

        def compete(parent_fd, source, target):
            self.assertFalse(self.part_dir.exists())
            self.assertEqual(set(os.listdir(self.root / source)), {
                db.DB_FILENAME, history_partition.COLD_DB_FILENAME, history_partition.MANIFEST_FILENAME,
            })
            self.part_dir.mkdir()
            (self.part_dir / 'competing').write_bytes(b'keep')
            publish(parent_fd, source, target)

        with patch.object(history_partition.corporate_bundle, '_publish', side_effect=compete):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        self.assertEqual((self.part_dir / 'competing').read_bytes(), b'keep')
        self.assertEqual(list(self.root.glob('.pwb-partition-*')), [])

    def test_rejects_wrong_partition_with_exactly_the_confirmed_row_count(self):
        self._seed_standard_history()
        token = self._cli('--dry-run')['partition_preview']
        build = history_partition._build_compact_db

        def incorrect_selection(src, scratch, staged, rowids):
            rowids[-1] = src.execute('SELECT max(rowid) FROM observations').fetchone()[0]
            build(src, scratch, staged, rowids)

        with patch.object(history_partition, '_build_compact_db', side_effect=incorrect_selection):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        self.assertFalse(self.part_dir.exists())

    def test_partition_refuses_bad_flags_unsafe_targets_locks_sidecars_credentials_and_races(self):
        self._seed_standard_history()
        preview = self._cli('--dry-run')
        token = preview['partition_preview']
        before = self._snapshot_dir()

        # Bad CLI flags
        for bad in (
            ('--partition-into', ''),
            ('--partition-into', '   '),
            ('--partition-into', str(self.part_dir)),
            ('--partition-into', str(self.part_dir), '--offline-copy'),
            ('--partition-into', str(self.part_dir), '--confirm', token),
            ('--restore-partition-into', ''),
            ('--restore-partition-into', str(self.restored_db)),
            ('--restore-partition-into', str(self.restored_db), '--offline-copy', '--confirm', token),
            ('--dry-run', '--partition-into', str(self.part_dir), '--offline-copy', '--confirm', token),
            ('--partition-into', str(self.part_dir), '--offline-copy', '--confirm', '0' * 64),
        ):
            self._cli(*bad, expected=2)
            self.assertFalse(os.path.lexists(self.part_dir))

        # Existing file / empty dir / non-empty dir / symlink / inside data / sidecar names
        existing_file = self.root / 'existing-file'
        existing_file.write_bytes(b'keep')
        empty_dir = self.root / 'existing-empty-dir'
        empty_dir.mkdir()
        nonempty_dir = self.root / 'existing-nonempty-dir'
        nonempty_dir.mkdir()
        (nonempty_dir / 'note.txt').write_bytes(b'keep')
        sym_dir = self.root / 'sym-parent'
        sym_dir.symlink_to(empty_dir, target_is_directory=True)
        for dest in (
            ':memory:',
            'file:mem?mode=memory',
            'http://127.0.0.1/part',
            str(self.root / 'http://user:pass@127.0.0.1:8080'),
            str(self.home / 'nested'),
            str(self.home),
            str(existing_file),
            str(empty_dir),
            str(nonempty_dir),
            str(sym_dir / 'sub'),
            str(self.root / 'bad-wal'),
            str(self.root / 'bad-WAL'),
        ):
            self._cli('--offline-copy', '--partition-into', dest, '--confirm', token, expected=2, extra_markers=(dest,))
        self.assertEqual(existing_file.read_bytes(), b'keep')
        self.assertEqual((nonempty_dir / 'note.txt').read_bytes(), b'keep')

        # Held locks, active writer and WAL sidecar
        with maintenance.exclusive_lock(self.home / 'workbench.lock'):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        # Re-issue preview after lock file creation changed directory snapshot.
        token = self._cli('--dry-run')['partition_preview']
        before = self._snapshot_dir()

        with closing(db.connect(self.path)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
            conn.rollback()

        wal = self.home / (db.DB_FILENAME + '-wal')
        wal.write_bytes(b'wal')
        self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        wal.unlink()

        # Hardlink, trigger, plaintext credential, personal sidecar, unfinished job
        hl = self.root / 'hardlink.sqlite3'
        os.link(self.path, hl)
        try:
            rep = self._cli('--dry-run')
            self.assertIn('hardlinked_database', rep['partition_blockers'])
            self.assertIsNone(rep['partition_preview'])
        finally:
            hl.unlink()

        personal = self.home / 'personal.sqlite3'
        personal.write_bytes(b'personal')
        rep = self._cli('--dry-run')
        self.assertIn('private_or_unverified_sidecar', rep['partition_blockers'])
        self.assertIsNone(rep['partition_preview'])
        personal.unlink()

        with closing(db.connect(self.path)) as conn:
            conn.execute("INSERT INTO job(id, state) VALUES ('unfinished-job', 'running')")
            conn.commit()
        rep = self._cli('--dry-run')
        self.assertIn('unfinished_jobs', rep['partition_blockers'])
        self.assertIsNone(rep['partition_preview'])
        with closing(db.connect(self.path)) as conn:
            conn.execute("DELETE FROM job WHERE id = 'unfinished-job'")
            conn.commit()

        with closing(db.connect(self.path)) as conn:
            conn.execute("INSERT INTO endpoints(id, canonical) VALUES ('cred-ep', 'http://alice:SecretPass9@10.0.0.5:8080')")
            conn.commit()
        rep = self._cli('--dry-run', extra_markers=('SecretPass9', 'alice'))
        self.assertIn('plaintext_credentials_present', rep['partition_blockers'])
        self.assertIsNone(rep['partition_preview'])
        with closing(db.connect(self.path)) as conn:
            conn.execute("DELETE FROM endpoints WHERE id = 'cred-ep'")
            conn.commit()

        with closing(db.connect(self.path)) as conn:
            conn.execute('CREATE TRIGGER t_part_guard AFTER INSERT ON pools BEGIN SELECT 1; END')
            conn.commit()
        rep = self._cli('--dry-run')
        self.assertIn('unsupported_database_structure', rep['partition_blockers'])
        self.assertIsNone(rep['partition_preview'])
        with closing(db.connect(self.path)) as conn:
            conn.execute('DROP TRIGGER t_part_guard')
            conn.commit()

        token = self._cli('--dry-run')['partition_preview']
        before = self._snapshot_dir()

        # Parent directory swap during staging
        swap_parent = self.root / 'swap-parent'
        swap_parent.mkdir()
        swap_target = swap_parent / 'out-part'
        swap_token = self._cli('--dry-run')['partition_preview']
        real_cold = history_partition._build_cold_db

        def swap_during_build(src_ro, scratch_cold, staged_cold, eligible_rowids, **kw):
            real_cold(src_ro, scratch_cold, staged_cold, eligible_rowids, **kw)
            swap_parent.rename(self.root / 'swap-parent-moved')
            swap_parent.mkdir()
            (swap_parent / 'existing').write_bytes(b'preserve')

        with patch.object(history_partition, '_build_cold_db', side_effect=swap_during_build):
            self._cli('--offline-copy', '--partition-into', str(swap_target), '--confirm', swap_token, expected=2)
        self.assertFalse(swap_target.exists())
        self.assertEqual((swap_parent / 'existing').read_bytes(), b'preserve')

        # Mid-flight WAL
        real_build = history_partition._build_compact_db

        def mutate_source(src_ro, work_path, staged_compact, eligible_rowids):
            real_build(src_ro, work_path, staged_compact, eligible_rowids)
            wal.write_bytes(b'mid-flight-wal')

        with patch.object(history_partition, '_build_compact_db', side_effect=mutate_source):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        self.assertTrue(wal.exists())
        wal.unlink()
        self.assertFalse(os.path.lexists(self.part_dir))
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith('.pwb-partition-')], [])

        # ENOSPC / SQLITE_FULL + clean retry
        with patch.object(history_partition, '_build_cold_db', side_effect=OSError(errno.ENOSPC, 'full')):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        self.assertFalse(os.path.lexists(self.part_dir))
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith('.pwb-partition-')], [])

        with patch.object(history_partition.corporate_bundle, '_publish', side_effect=OSError(errno.EXDEV, 'cross-device')):
            self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=2)
        self.assertFalse(os.path.lexists(self.part_dir))

        self.assertEqual(self._snapshot_dir(), before)
        res = self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', token, expected=0)
        self.assertTrue(res['verified'])

    def test_restore_partition_rejects_tampered_damaged_or_conflicting_inputs(self):
        self._seed_standard_history()
        preview = self._cli('--dry-run')
        self._cli('--offline-copy', '--partition-into', str(self.part_dir), '--confirm', preview['partition_preview'])

        # Existing destination must not be overwritten
        self.restored_db.write_bytes(b'existing-db')
        self._cli(
            '--offline-copy', '--restore-partition-into', str(self.restored_db),
            data_dir=self.part_dir, expected=2, extra_markers=(str(self.restored_db),),
        )
        self.assertEqual(self.restored_db.read_bytes(), b'existing-db')
        self.restored_db.unlink()

        manifest_file = self.part_dir / history_partition.MANIFEST_FILENAME
        orig_manifest = manifest_file.read_text(encoding='utf-8')
        cold_file = self.part_dir / history_partition.COLD_DB_FILENAME
        compact_file = self.part_dir / db.DB_FILENAME

        # 1. Tampered manifest cases
        for mutator in (
            lambda m: dict(m, retention_days=89),
            lambda m: dict(m, retention_days=91),
            lambda m: dict(m, observations=dict(m['observations'], moved_rowid_max=99999)),
            lambda m: dict(m, compact=dict(m['compact'], filename='../evil.sqlite3')),
            lambda m: dict(m, cold=dict(m['cold'], sha256='0' * 64)),
            lambda m: dict(m, observations=dict(m['observations'], moved_rows=m['observations']['moved_rows'] - 1)),
        ):
            copy_dir = self.root / 'tampered-manifest'
            if copy_dir.exists():
                shutil.rmtree(copy_dir)
            shutil.copytree(self.part_dir, copy_dir)
            doc = mutator(json.loads(orig_manifest))
            (copy_dir / history_partition.MANIFEST_FILENAME).write_text(json.dumps(doc), encoding='utf-8')
            self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=copy_dir, expected=2)
            self.assertFalse(self.restored_db.exists())

        # 2. Tampered cold DB (deleted row, even if manifest wasn't touched -> checksum mismatch)
        copy_dir = self.root / 'tampered-cold'
        shutil.copytree(self.part_dir, copy_dir)
        with closing(sqlite3.connect(copy_dir / history_partition.COLD_DB_FILENAME)) as c:
            c.execute('DELETE FROM cold_observations WHERE source_rowid = (SELECT min(source_rowid) FROM cold_observations)')
            c.commit()
        self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=copy_dir, expected=2)
        self.assertFalse(self.restored_db.exists())

        # 3. Stray WAL sidecar on cold DB
        wal = Path(str(cold_file) + '-wal')
        wal.write_bytes(b'wal')
        self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=self.part_dir, expected=2)
        wal.unlink()

        # 4. Missing manifest
        copy_dir2 = self.root / 'missing-manifest'
        shutil.copytree(self.part_dir, copy_dir2)
        (copy_dir2 / history_partition.MANIFEST_FILENAME).unlink()
        self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=copy_dir2, expected=2)

        # 5. Tampered compact DB (modified non-observation table / triggers)
        copy_dir3 = self.root / 'tampered-compact'
        shutil.copytree(self.part_dir, copy_dir3)
        with closing(sqlite3.connect(copy_dir3 / db.DB_FILENAME)) as c:
            c.execute("UPDATE collections SET name='tampered' WHERE id=?", (ARCHIVE,))
            c.commit()
        self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=copy_dir3, expected=2)
        self.assertFalse(self.restored_db.exists())

        # 6. Symlinked cold file in partition directory
        copy_dir4 = self.root / 'symlink-cold'
        shutil.copytree(self.part_dir, copy_dir4)
        (copy_dir4 / history_partition.COLD_DB_FILENAME).unlink()
        (copy_dir4 / history_partition.COLD_DB_FILENAME).symlink_to(cold_file)
        self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=copy_dir4, expected=2)
        self.assertFalse(self.restored_db.exists())

        # Verify untouched original partition still restores cleanly after all rejected attempts.
        self.assertTrue(compact_file.is_file() and cold_file.is_file())
        ok = self._cli('--offline-copy', '--restore-partition-into', str(self.restored_db), data_dir=self.part_dir, expected=0)
        self.assertTrue(ok['verified'])


if __name__ == '__main__':
    unittest.main()
