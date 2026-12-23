"""Offline CLI coverage for whole-job history partitions and their consumers."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import (
    job_rows as history_job_rows, partition as history_partition, orphan_evidence,
)
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support import web_support, workbench_support
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get

DAY = history_partition.DAY
BASE = db.PUBLIC_COLLECTION_ID
ARCHIVE = orphan_evidence.ARCHIVE
PROFILE = web_support.profile_id()
A, B, LIVE = (f'http://11.0.0.{i}:8123' for i in range(1, 4))
KEY = 'retained-request-key'
INCLUDE = '--include-completed-jobs'


def _items(proxies):
    return [jobs.QueueItem(db.endpoint_id(p), db.endpoint_id(p), db.PUBLIC_ACCESS_ID, 1) for p in proxies]


def _snapshot(directory):
    return {f.name: (f.stat().st_mtime_ns, hashlib.sha256(f.read_bytes()).digest()) for f in directory.iterdir()}


def _reader(path):
    return closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True))


class HistoryJobPartitionTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / 'offline'
        self.home.mkdir()
        self.path = self.home / db.DB_FILENAME
        self.part = self.root / 'partition'
        self.now = int(time.time())
        start = self.now - 200 * DAY
        self.scope = jobs.Scope(BASE, PROFILE, 1)
        source = proxytool.source_plan_of(source_catalog.load_bundled()['sources'][0])
        db.migrate(self.path, now=start)
        with closing(db.connect(self.path)) as conn:
            workbench_support.store_profile(conn, PROFILE, web_support.PROFILE_CONFIG, created_at=start)
            for proxy in (A, B, LIVE):
                endpoint = db.upsert_endpoint(conn, proxy)
                db.add_member(conn, BASE, endpoint, origin='public', now=start)
                conn.execute("INSERT INTO membership_source VALUES(?,?,?,'public',?,?)",
                             (BASE, endpoint, source.source_id, start, start))
            self.keyed = self._check(conn, 160, (A,), key=KEY)
            self.movable = self._check(conn, 150, (A, B))
            self.mixed = self._check(conn, 140, (A, LIVE))
            self.tail = self._check(conn, 130, (B,))
            self._check(conn, 20, (A, B))
            self.latest = self._check(conn, 5, (A, B, LIVE))

            # Make the system stream's last event belong to an otherwise movable job.
            conn.execute('UPDATE job_event SET rowid=rowid+1000 WHERE job_id=?', (self.tail,))
            self.cursor = conn.execute('SELECT max(rowid) FROM job_event').fetchone()[0]
            db.create_collection(conn, orphan_evidence.NAME, collection_id=ARCHIVE, now=self.now - DAY)
            db.archive_collection(conn, ARCHIVE, now=self.now - DAY)
            conn.execute('UPDATE membership SET collection_id=? WHERE endpoint_id IN (?,?)',
                         (ARCHIVE, db.endpoint_id(A), db.endpoint_id(B)))
            self.markers = [str(self.root), KEY, A, B, LIVE, db.endpoint_id(A), source.url]
            self.markers.extend(row[0] for row in conn.execute('SELECT id FROM job UNION SELECT id FROM observations'))

    def _measure(self, conn, stamp, proxy, job_id):
        endpoint = db.endpoint_id(proxy)
        row = web_support.measurement(proxy, checked_at=stamp)
        row.update(endpoint_id=endpoint, check_passed=True)
        if job_id:
            row['job_id'] = job_id
        with patch.object(proxytool.time, 'time', return_value=stamp):
            obs_id = proxytool.record_observation(
                conn, row, job_id=job_id, endpoint_id=endpoint, access=proxytool.PUBLIC_ACCESS,
                profile=PROFILE, profile_revision=1,
            )
        return row, obs_id

    def _check(self, conn, days_ago, proxies, *, key=None):
        stamp = self.now - days_ago * DAY
        store = jobs.JobStore(conn, clock=lambda: stamp)
        job = store.submit('check', self.scope, _items(proxies), idempotency_key=key)
        store.start(job.id)
        for proxy in proxies:
            stamp += 1
            row, obs_id = self._measure(conn, stamp, proxy, job.id)
            endpoint = row['endpoint_id']
            conn.execute(proxytool.UPSERT_RESULT, (
                PROFILE, proxy, json.dumps(row), endpoint, db.PUBLIC_ACCESS_ID, 1,
                PROFILE, 1, stamp, row['valid_until'], None, None, job.id, obs_id,
            ))
            self.assertTrue(proxytool.finish_job_item(store, job.id, endpoint, row, obs_id))
        stamp += 1
        self.assertEqual(store.finish(job.id).state, 'succeeded')
        return job.id

    def _cli(self, home, *args, expected=0):
        proc = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench', 'orphans', '--data', str(home), *map(str, args)],
            capture_output=True, text=True, timeout=25,
        )
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, expected, output)
        for marker in self.markers:
            self.assertNotIn(marker, output)
        if expected == 0:
            return json.loads(proc.stdout)
        self.assertNotIn('Traceback', output)

    def _preview(self, home, observations, *, eligible_jobs=1):
        report = self._cli(home, INCLUDE, '--dry-run')
        self.assertEqual(report['partition_blockers'], [])
        self.assertIs(type(report['partition']['eligible_jobs']), int)
        self.assertEqual(report['partition']['eligible_jobs'], eligible_jobs)
        self.assertEqual(report['partition']['eligible_observations'], observations)
        self.assertTrue(report['partition_preview'])
        return report['partition_preview']

    def _partition(self, token, *flags, expected=0):
        return self._cli(self.home, *flags, '--offline-copy', '--partition-into', self.part,
                         '--confirm', token, expected=expected)

    def _restore(self, part, expected=0):
        before = _snapshot(part)
        target = self.root / f'restored-{part.name}.sqlite3'
        result = self._cli(part, '--offline-copy', '--restore-partition-into', target, expected=expected)
        self.assertEqual(_snapshot(part), before)
        if expected:
            self.assertFalse(target.exists())
            return
        self.assertTrue(result['verified'])
        with _reader(self.path) as source, _reader(target) as restored:
            self.assertTrue(db._matching_snapshot(source, restored))
            digest = history_partition._full_snapshot_digest(source)
            self.assertEqual(history_partition._full_snapshot_digest(restored), digest)
            self.assertEqual(result['source_snapshot_sha256'], digest)
            self.assertIsNone(restored.execute('PRAGMA foreign_key_check').fetchone())
        return result

    def _stream(self, directory, path, *, query=''):
        client = apiv1.ApiV1(api.WorkbenchService(directory), FakeKeys([ADMIN]))
        response = get(client, path, key=ADMIN.key_id, query=query)
        self.assertEqual(response.status_code, 200, response.body)
        return [json.loads(frame.split('data: ', 1)[1]) for frame in response.stream]

    def test_partition_moves_whole_jobs_preserving_live_results_replay_and_event_cursor(self):
        before = _snapshot(self.home)
        self.assertIsNone(self._cli(self.home, '--dry-run')['partition_preview'])
        result = self._partition(self._preview(self.home, 2), INCLUDE)
        self.assertTrue(result['verified'])
        self.assertEqual((result['moved_jobs'], result['moved'], result['deleted']), (1, 2, 0))
        manifest = (self.part / history_partition.MANIFEST_FILENAME).read_text(encoding='utf-8')
        for marker in self.markers:
            self.assertNotIn(marker, manifest)
        self.assertEqual(json.loads(manifest)['format'], 'pwb-history-partition-v2')
        compact = self.part / db.DB_FILENAME
        with (_reader(self.path) as source, _reader(compact) as main,
              _reader(self.part / history_partition.COLD_DB_FILENAME) as cold):
            self.assertEqual(db.read_header(cold), (2, history_partition.COLD_APPLICATION_ID))
            for table in ('job', 'job_item', 'job_event', 'checkpoint', 'observations'):
                field = 'id' if table == 'job' else 'job_id'
                select = f'SELECT rowid,* FROM {table}'
                moved = source.execute(f'{select} WHERE {field}=? ORDER BY rowid', (self.movable,)).fetchall()
                kept = source.execute(f'{select} WHERE {field}<>? ORDER BY rowid', (self.movable,)).fetchall()
                self.assertTrue(moved, table)
                self.assertEqual(cold.execute(f'SELECT * FROM cold_{table} ORDER BY source_rowid').fetchall(), moved)
                self.assertEqual(main.execute(f'{select} ORDER BY rowid').fetchall(), kept)
            sql = 'SELECT rowid,* FROM results ORDER BY rowid'
            self.assertEqual(main.execute(sql).fetchall(), source.execute(sql).fetchall())
            self.assertIsNone(main.execute('PRAGMA foreign_key_check').fetchone())

        work = self.root / 'continued'
        work.mkdir()
        shutil.copy2(compact, work / db.DB_FILENAME)
        blocked = self._cli(work, INCLUDE, '--dry-run')
        self.assertEqual(blocked['partition']['eligible_jobs'], 0)
        self.assertIsNone(blocked['partition_preview'])
        # A normal API connection can create WAL sidecars. Keep the offline source untouched.
        original = shutil.copytree(self.home, self.root / 'api-original')
        for job in (self.mixed, self.latest):
            path = f'/v1/jobs/{job}/results'
            visible = self._stream(original, path)
            self.assertEqual([event['data']['proxy'] for event in visible], [LIVE])
            self.assertEqual(self._stream(work, path), visible)
        with closing(db.connect(work / db.DB_FILENAME)) as conn:
            store = jobs.JobStore(conn)
            replay = store.submit('check', self.scope, _items((A,)), idempotency_key=KEY)
            self.assertEqual((replay.id, replay.state), (self.keyed, 'succeeded'))
            with self.assertRaises(jobs.IdempotencyConflict):
                store.submit('check', self.scope, _items((B,)), idempotency_key=KEY)
            new = store.submit('check', self.scope, _items((LIVE,)))
        cursor = apiv1.encode_cursor('system', self.cursor)
        resumed = self._stream(work, '/v1/events', query='cursor=' + cursor)
        self.assertEqual([event['job_id'] for event in resumed], [new.id, new.id])
        self.assertGreater(resumed[0]['seq'], self.cursor)
        restored = self._restore(self.part)
        self.assertEqual((restored['restored_jobs'], restored['restored_observations']), (1, 2))
        self.assertEqual(_snapshot(self.home), before)

    def test_distinct_previews_reject_other_mode_and_copy_and_preserve_v1_restore(self):
        with closing(db.connect(self.path)) as conn:
            self._measure(conn, self.now - 170 * DAY, A, None)
        before = _snapshot(self.home)
        legacy = self._cli(self.home, '--dry-run')
        self.assertEqual(legacy['partition']['eligible_observations'], 1)
        old = legacy['partition_preview']
        new = self._preview(self.home, 3)
        self.assertNotEqual(old, new)
        other = shutil.copytree(self.home, self.root / 'other')
        foreign = self._preview(other, 3)
        self.assertNotEqual(foreign, new)
        for token, flags in ((old, (INCLUDE,)), (new, ()), (foreign, (INCLUDE,))):
            self._partition(token, *flags, expected=2)
            self.assertFalse(self.part.exists())
        mixed = self.root / 'mixed'
        combined = self._cli(self.home, INCLUDE, '--offline-copy', '--partition-into', mixed, '--confirm', new)
        self.assertEqual((combined['moved_jobs'], combined['moved']), (1, 3))
        self._restore(mixed)
        result = self._partition(old)
        self.assertEqual(result['moved'], 1)
        manifest = json.loads((self.part / history_partition.MANIFEST_FILENAME).read_text(encoding='utf-8'))
        self.assertEqual(manifest['format'], 'pwb-history-partition-v1')
        with _reader(self.part / history_partition.COLD_DB_FILENAME) as cold:
            self.assertEqual(db.read_header(cold), (1, history_partition.COLD_APPLICATION_ID))
        self._restore(self.part)
        self.assertEqual(_snapshot(self.home), before)

    def test_same_observations_still_require_the_right_mode_and_an_unchanged_source(self):
        with closing(db.connect(self.path)) as conn:
            self._measure(conn, self.now - 170 * DAY, A, None)
            conn.execute("INSERT INTO audit_log(at,operation,object_kind,object_id) VALUES (?,'read','job',?)",
                         (self.now, self.movable))
        legacy = self._cli(self.home, '--dry-run')
        self.assertEqual(legacy['partition']['eligible_observations'], 1)
        token = self._preview(self.home, 1, eligible_jobs=0)
        self.assertNotEqual(token, legacy['partition_preview'])
        self._partition(legacy['partition_preview'], INCLUDE, expected=2)
        self.assertFalse(self.part.exists())
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE audit_log SET at=at-1')
        self._partition(token, INCLUDE, expected=2)
        self.assertFalse(self.part.exists())
        result = self._partition(self._preview(self.home, 1, eligible_jobs=0), INCLUDE)
        self.assertEqual((result['moved_jobs'], result['moved']), (0, 1))
        self.assertEqual(self._restore(self.part)['restored_jobs'], 0)

    def test_modified_and_duplicate_cold_rows_rejected_even_with_updated_file_hash(self):
        self._partition(self._preview(self.home, 2), INCLUDE)
        for name, sql in (
            ('event', "UPDATE cold_job_event SET code='XX' WHERE seq=1"),
            ('payload', "UPDATE cold_observations SET verdict=json_set(verdict, '$.latency_ms', 121.0) "
                        "WHERE source_rowid=(SELECT min(source_rowid) FROM cold_observations)"),
            ('duplicate', 'UPDATE cold_job_item SET item_id=(SELECT min(item_id) FROM cold_job_item) '
                          'WHERE item_id=(SELECT max(item_id) FROM cold_job_item)'),
            ('overlap', 'UPDATE cold_job SET source_rowid=1'),
            ('extra_table', 'CREATE TABLE unexpected AS SELECT * FROM cold_job'),
            ('extra_column', 'ALTER TABLE cold_observations ADD COLUMN unexpected TEXT'),
        ):
            with self.subTest(name=name):
                copy = shutil.copytree(self.part, self.root / name)
                path = copy / history_partition.COLD_DB_FILENAME
                manifest_path = copy / history_partition.MANIFEST_FILENAME
                doc = json.loads(manifest_path.read_text(encoding='utf-8'))
                with closing(sqlite3.connect(path)) as cold:
                    changed = cold.execute(sql).rowcount
                    if name == 'payload':
                        digest = history_partition._observations_digest(cold, cold=True)['sha256']
                        self.assertNotEqual(digest, doc['observations']['moved_digest_sha256'])
                        doc['observations']['moved_digest_sha256'] = digest
                        cold.execute("UPDATE cold_meta SET value=? WHERE key='moved_digest_sha256'",
                                     (json.dumps(digest),))
                    elif name in ('event', 'duplicate', 'overlap'):
                        self.assertEqual(changed, 1)
                        # Even consistent cold hashes cannot replace the original full snapshot.
                        digest = history_job_rows.digest(cold, cold=True)
                        self.assertNotEqual(digest, doc['jobs']['sha256'])
                        doc['jobs']['sha256'] = digest
                        cold.execute("UPDATE cold_meta SET value=? WHERE key='jobs'", (json.dumps(doc['jobs']),))
                    cold.commit()
                doc['cold'].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
                manifest_path.write_text(json.dumps(doc), encoding='utf-8')
                self._restore(copy, expected=2)
        self._restore(self.part)
