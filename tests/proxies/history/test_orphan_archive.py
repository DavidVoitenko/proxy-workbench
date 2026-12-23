"""Reversible membership changes only in disposable synthetic Workbench copies."""

import io
import json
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
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.history import orphan_evidence, orphans
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support import web_support, workbench_support
from tests.support.offline_guard import offline_network

NOW = int(time.time())
DAY = orphans.DAY
BASE = db.PUBLIC_COLLECTION_ID
PROXY = 'http://11.0.0.1:8123'
OTHER = 'http://11.0.0.2:8123'
OLD = NOW - 60 * DAY
PROFILE = web_support.profile_id()
FAIL = {'target': 0, 'attempt': 1, 'ok': False, 'error_code': 'TCP_REFUSED'}
PASS = {'target': 0, 'attempt': 1, 'ok': True, 'status': 200}


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / db.DB_FILENAME
        self.settings = self.home / 'gui-settings.json'
        self.catalog = source_catalog.load_bundled()
        self.plan = proxytool.source_plan_of(self.catalog['sources'][0])
        self.selection = source_catalog.migrate_settings(
            {'use_sources': True, 'sources': [self.plan.legacy_specs[0]]}, self.catalog
        )
        self.settings.write_text(json.dumps(self.selection))
        self.key = db.endpoint_id(PROXY)
        db.migrate(self.path, now=OLD)
        with closing(db.connect(self.path)) as conn:
            workbench_support.store_profile(conn, PROFILE, web_support.PROFILE_CONFIG)
            self.add(conn, PROXY)
            self.source(conn, NOW - 32 * DAY)
            self.source(conn, NOW - DAY)
            self.observe(conn, PROXY, NOW - 17 * DAY)
            self.observe(conn, PROXY, NOW - DAY)
        self.enterContext(patch.object(orphans.time, 'time', return_value=NOW))

    def add(self, conn, proxy):
        key = db.upsert_endpoint(conn, proxy)
        db.add_member(conn, BASE, key, origin='public', now=OLD)
        conn.execute(
            "INSERT INTO membership_source VALUES(?,?,?,'public',?,?)", (BASE, key, self.plan.source_id, OLD, OLD)
        )
        conn.execute(
            'INSERT INTO candidate_seen(proxy,source,endpoint_id) VALUES(?,?,?)', (proxy, self.plan.source_id, key)
        )
        conn.execute('INSERT INTO candidates(proxy,endpoint_id) VALUES(?,?)', (proxy, key))
        return key

    def source(self, conn, stamp, values=(OTHER,), *, plan=None):
        plan = plan or self.plan
        for proxy in values:
            db.upsert_endpoint(conn, proxy)
        previous = proxytool._source_state_row(conn, plan.source_id) or {}
        proxytool._write_source_provenance(
            conn,
            f'fixture-{stamp}',
            plan,
            plan.url,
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
            final_url=plan.url,
            not_modified=False,
        )
        conn.commit()

    def observe(self, conn, proxy, stamp, sample=FAIL):
        key = db.endpoint_id(proxy)
        store = jobs.JobStore(conn, clock=lambda: stamp)
        scope = jobs.Scope(BASE, PROFILE, 1)
        job = store.submit('check', scope, [jobs.QueueItem(key, key, db.PUBLIC_ACCESS_ID, 1)])
        store.start(job.id)
        row = web_support.measurement(
            proxy, now=stamp, age=0, samples=[sample], history={'last_ok': stamp if sample['ok'] else None}
        )
        row.update(job_id=job.id, endpoint_id=key, check_passed=sample['ok'])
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

    def cli(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = orphans.main(['--data', str(self.home), *args])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, out.getvalue() + err.getvalue())
        for marker in (PROXY, self.key, 'Private-Marker', str(self.home), self.plan.url):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        return json.loads(out.getvalue()) if status == 0 else None

    def state(self):
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
            return {
                name: list(map(tuple, conn.execute(f'SELECT * FROM {name}')))
                for name in (
                    'membership',
                    'membership_source',
                    'observations',
                    'endpoints',
                    'candidates',
                    'candidate_seen',
                    'source_generation',
                    'source_generation_entry',
                    'job',
                    'job_item',
                    'accesses',
                )
            }

    def move(self, action, token, expected=0):
        return self.cli('--offline-copy', '--' + action, '--confirm', token, expected=expected)

    def test_preview_archive_and_undo_preserve_history_and_order(self):
        before = self.state()
        report = self.cli('--dry-run')
        self.assertEqual(report['eligible'], 1, report)
        self.assertEqual(report['latest_verified_scan_at'], NOW - DAY)
        self.assertEqual(self.state(), before)
        moved = self.move('archive', report['archive_preview'])
        self.assertEqual(moved, {'mode': 'archive', 'moved': 1, 'deleted': 0})
        after = self.state()
        self.assertEqual(after['membership'][0][0], orphan_evidence.ARCHIVE)
        self.assertEqual(after['membership'][0][1:], before['membership'][0][1:])
        self.assertEqual(dict(after, membership=before['membership']), before)
        report = self.cli()
        self.assertEqual((report['eligible'], report['restorable']), (0, 1))
        self.assertEqual(self.move('restore', report['restore_preview'])['moved'], 1)
        self.assertEqual(self.state(), before)
        self.move('restore', report['restore_preview'], 2)

    def test_module_entry_point_across_processes(self):
        def run(*args):
            child = subprocess.run(
                [sys.executable, '-m', 'proxy_workbench', 'orphans', '--data', str(self.home), *args],
                timeout=20,
                capture_output=True,
                text=True,
            )
            self.assertEqual(child.returncode, 0, child.stderr)
            self.assertNotIn(PROXY, child.stdout)
            return json.loads(child.stdout)

        before = self.state()
        token = run('--dry-run')['archive_preview']
        self.assertEqual(run('--archive', '--offline-copy', '--confirm', token)['moved'], 1)
        token = run('--dry-run')['restore_preview']
        self.assertEqual(run('--restore', '--offline-copy', '--confirm', token)['moved'], 1)
        self.assertEqual(self.state(), before)

    def test_disabled_active_feed_and_recent_304_are_distinguished(self):
        with closing(db.connect(self.path)) as conn:
            stamp = NOW - 5
            previous = proxytool._source_state_row(conn, self.plan.source_id)
            proxytool.record_source_observation(
                conn,
                'revalidate',
                self.plan,
                self.plan.url,
                started_at=stamp - 1,
                ended_at=stamp,
                http_state='not_modified',
                parse_state='not_modified',
                cache_state='not_modified',
                outcome='not_modified',
                status=304,
            )
            proxytool.record_source_state(
                conn, self.plan, self.plan.url, now=stamp, previous=previous, not_modified=True
            )
        self.assertEqual(self.cli()['eligible'], 1)
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE source_state SET backoff_until=?', (NOW + 1,))
        self.assertEqual(self.cli()['eligible'], 0)

    def test_clock_or_content_ambiguity_never_promotes_a_row(self):
        with closing(db.connect(self.path)) as conn:
            self.observe(conn, PROXY, NOW - 17 * DAY, PASS)
        self.assertEqual(self.cli()['eligible'], 0)

    def test_duplicate_annotation_keys_are_not_an_empty_index(self):
        (self.home / orphans.ANNOTATIONS).write_text('{"entries":{"Private-Marker":{}},"entries":{}}')
        self.cli('--dry-run', expected=2)

    def test_gaps_end_only_the_older_failure_chain_and_30_days_is_allowed(self):
        # Seconds before NOW, newest check one day ago. Only the gap between
        # adjacent checks matters, not the age of the oldest recorded failure.
        cases = (
            ((365 * DAY, DAY), False),
            ((31 * DAY + 1, DAY), False),
            ((31 * DAY, DAY), True),
            ((365 * DAY, 15 * DAY, DAY), False),
            ((365 * DAY, 15 * DAY + 1, DAY), True),
            ((365 * DAY, 40 * DAY, 10 * DAY, DAY), True),
            ((365 * DAY, 40 * DAY + 1, 10 * DAY, DAY), False),
        )
        expected = {self.key}
        with closing(db.connect(self.path)) as conn:
            for index, (ages, qualifies) in enumerate(cases, 10):
                address = f'http://11.0.0.{index}:8123'
                endpoint = self.add(conn, address)
                if qualifies:
                    expected.add(endpoint)
                for age in ages:
                    self.observe(conn, address, NOW - age)
        before = self.state()
        report = self.cli()
        self.assertEqual(report['eligible'], len(expected))
        self.assertEqual(self.move('archive', report['archive_preview'])['moved'], len(expected))
        moved = {row[1] for row in self.state()['membership'] if row[0] == orphan_evidence.ARCHIVE}
        self.assertEqual(moved, expected)
        self.assertEqual(self.move('restore', self.cli()['restore_preview'])['moved'], len(expected))
        self.assertEqual(self.state(), before)

    def test_duplicate_verdict_fields_cannot_hide_conflicting_results(self):
        with closing(db.connect(self.path)) as conn:
            oid, raw = conn.execute('SELECT id,verdict FROM observations ORDER BY started_at DESC LIMIT 1').fetchone()
        for bad in (
            '{"check_passed":true,' + raw[1:],
            raw.replace('"last_ok":', '"last_ok":1,"last_ok":'),
        ):
            self.assertNotEqual(bad, raw)
            with closing(db.connect(self.path)) as conn:
                conn.execute('UPDATE observations SET verdict=? WHERE id=?', (bad, oid))
            report = self.cli()
            self.assertEqual(report['public_groups'], {'failure_span_unverified': 1})
            self.assertIsNone(report['archive_preview'])
            self.assertIsNone(report['latest_verified_scan_at'])

    def test_ambiguous_import_history_blocks_new_archive_but_not_undo(self):
        for key in ('added', 'removed'):
            raw = '{"%s":[],"%s":["%s"]}' % (key, key, PROXY)
            with closing(db.connect(self.path)) as conn:
                conn.execute("INSERT OR REPLACE INTO import_batch(id, report_json) VALUES ('old',?)", (raw,))
            report = self.cli()
            self.assertIn('import_history_unverified', report['blockers'])
            self.assertIsNone(report['archive_preview'])
        with closing(db.connect(self.path)) as conn:
            conn.execute("UPDATE import_batch SET report_json=?", (json.dumps({'added': [OTHER], 'removed': []}),))
        self.assertEqual(self.move('archive', self.cli()['archive_preview'])['moved'], 1)
        with closing(db.connect(self.path)) as conn:
            conn.execute("UPDATE import_batch SET report_json=?", (raw,))
        report = self.cli()
        self.assertIn('import_history_unverified', report['blockers'])
        self.assertEqual(self.move('restore', report['restore_preview'])['moved'], 1)
        self.assertIn((BASE, self.key, OLD, 'public'), self.state()['membership'])

    def test_thresholds_are_strict_and_success_clears_the_span(self):
        with closing(db.connect(self.path)) as conn:
            for n in range(3, 8):
                proxy = f'http://11.0.0.{n}:8123'
                self.add(conn, proxy)
                self.observe(conn, proxy, NOW - (15 if n == 3 else 30) * DAY)
                if n == 4:
                    self.observe(conn, proxy, NOW - 5 * DAY, PASS)
                self.observe(conn, proxy, NOW - DAY, dict(FAIL, error_code='TIMEOUT') if n == 5 else FAIL)
                if n in (6, 7):
                    conn.execute(
                        'UPDATE membership_source SET last_seen_at=? WHERE endpoint_id=?',
                        (NOW - 30 * DAY if n == 6 else None, db.endpoint_id(proxy)),
                    )
        report = self.cli()
        self.assertEqual(report['eligible'], 1, report)
        self.assertEqual(report['public_groups']['failure_span_unverified'], 3)
        self.assertEqual(report['public_groups']['absence_unverified'], 2)

    def test_no_user_data_or_other_collection_can_move(self):
        with closing(db.connect(self.path)) as conn:
            for n in range(3, 8):
                proxy = f'http://11.0.0.{n}:8123'
                key = self.add(conn, proxy)
                self.observe(conn, proxy, NOW - 20 * DAY)
                self.observe(conn, proxy, NOW - DAY)
                if n == 3:
                    cid = db.create_collection(conn, 'Private-Marker')
                    db.add_member(conn, cid, key)
                    db.archive_collection(conn, cid)
                elif n == 4:
                    conn.execute(
                        "UPDATE accesses SET mode='basic',secret_ref='Private-Marker' WHERE endpoint_id=?", (key,)
                    )
                elif n == 5:
                    conn.execute("INSERT INTO pool_member(pool_id,endpoint_id) VALUES('p',?)", (key,))
                elif n == 6:
                    db.add_scope_exclusion(conn, proxy)
                else:
                    conn.execute("UPDATE membership SET origin='manual' WHERE endpoint_id=?", (key,))
        (self.home / orphans.ANNOTATIONS).write_text(json.dumps({'entries': {PROXY: {'note': 'Private-Marker'}}}))
        report = self.cli()
        self.assertEqual((report['eligible'], report['public_groups']['protected']), (0, 6))
        self.assertIsNone(report['archive_preview'])

    def test_preview_token_cannot_cross_operation_and_modified_copy(self):
        token = self.cli()['archive_preview']
        before = self.state()
        self.move('restore', token, 2)
        self.cli('--archive', '--confirm', token, expected=2)
        self.cli('--archive', '--offline-copy', expected=2)
        (self.home / orphans.ANNOTATIONS).write_text(json.dumps({'entries': {PROXY: {}}}))
        self.move('archive', token, 2)
        self.assertEqual(self.state(), before)

    def test_resumed_collection_does_not_get_overwritten_by_restore(self):
        self.move('archive', self.cli()['archive_preview'])
        with closing(db.connect(self.path)) as conn:
            db.add_member(conn, BASE, self.key, origin='manual', now=NOW)
        before = self.state()
        report = self.cli()
        self.assertEqual((report['restorable'], report['already_restored']), (0, 1))
        self.assertIsNone(report['restore_preview'])
        self.assertEqual(self.state(), before)

    def test_global_disabled_paused_and_missing_source_selection_stop_the_operation(self):
        for change in (
            {'use_sources': False},
            {
                'source_selection': dict(
                    self.selection['source_selection'], download_disabled_ids=[self.plan.source_id]
                )
            },
            {'source_selection': None},
            {'sources': []},
        ):
            self.settings.write_text(json.dumps(dict(self.selection, **change)))
            report = self.cli()
            self.assertEqual(report['eligible'], 0)
            self.assertIsNone(report['archive_preview'])
        self.settings.write_text(json.dumps(self.selection))
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE source_state SET quarantine_until=?', (NOW + 1,))
        self.assertIn('source_paused_or_stale', self.cli()['blockers'])

    def test_an_active_source_or_a_recent_reappearance_prevents_archive(self):
        with closing(db.connect(self.path)) as conn:
            self.source(conn, NOW - 100, [PROXY])
        self.assertEqual(self.cli()['eligible'], 0)
        with closing(db.connect(self.path)) as conn:
            self.source(conn, NOW - 30, [OTHER])
        self.assertEqual(self.cli()['eligible'], 0)

    def test_a_second_source_without_a_complete_baseline_blocks_the_preview(self):
        extra = proxytool.source_plan_of(self.catalog['sources'][1])
        selection = source_catalog.migrate_settings(
            {'use_sources': True, 'sources': [self.plan.legacy_specs[0], extra.legacy_specs[0]]}, self.catalog
        )
        self.settings.write_text(json.dumps(selection))
        self.assertEqual(self.cli()['eligible'], 0)
        with closing(db.connect(self.path)) as conn:
            self.source(conn, NOW - 30 * DAY, plan=extra)
            self.source(conn, NOW - 60, plan=extra)
        self.assertIn('source_history_incomplete', self.cli()['blockers'])

    def test_malformed_current_snapshot_or_failed_fetch_is_not_absence(self):
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE source_generation SET record_count=2 WHERE active=1')
        self.assertIn('source_history_incomplete', self.cli()['blockers'])
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE source_generation SET record_count=1 WHERE active=1')
            conn.execute(
                'UPDATE source_observation SET partial=1 WHERE id=(SELECT max(id) FROM source_observation)'
            )
        self.assertEqual(self.cli()['eligible'], 0)

    def test_untracked_or_old_measurements_do_not_prove_a_recent_scan(self):
        with closing(db.connect(self.path)) as conn:
            conn.execute('UPDATE job_item SET observation_id=NULL')
            conn.execute(
                'INSERT INTO results(profile,proxy,payload,endpoint_id,checked_at) VALUES (?,?,?,?,?)',
                (PROFILE, PROXY, '{}', self.key, NOW),
            )
        report = self.cli()
        self.assertEqual(report['latest_measurement_at'], NOW)
        self.assertIsNone(report['latest_verified_scan_at'])
        self.assertIn('no_verified_scan_in_last_30_days', report['blockers'])
        self.assertEqual(report['eligible'], 0)

    def test_paused_job_or_personal_storage_blocks_mutation(self):
        with closing(db.connect(self.path)) as conn:
            conn.execute("INSERT INTO job(id,state) VALUES ('pending','paused')")
        self.assertIn('unfinished_jobs', self.cli()['blockers'])
        with closing(db.connect(self.path)) as conn:
            conn.execute("UPDATE job SET state='cancelled' WHERE id='pending'")
        (self.home / 'personal.pwv').write_bytes(b'Private-Marker')
        self.assertIn('private_or_unverified_sidecar', self.cli()['blockers'])
        self.assertIsNone(self.cli()['archive_preview'])

    def test_partial_restore_does_not_replace_the_recollected_row(self):
        second = 'http://11.0.0.7:8123'
        with closing(db.connect(self.path)) as conn:
            self.add(conn, second)
            self.observe(conn, second, NOW - 28 * DAY)
            self.observe(conn, second, NOW - 2 * DAY)
        self.assertEqual(self.move('archive', self.cli()['archive_preview'])['moved'], 2)
        with closing(db.connect(self.path)) as conn:
            db.add_member(conn, BASE, self.key, origin='manual', now=NOW)
        preview = self.cli()
        self.assertEqual((preview['restorable'], preview['already_restored']), (1, 1))
        self.assertEqual(self.move('restore', preview['restore_preview'])['moved'], 1)
        self.assertIn((BASE, self.key, NOW, 'manual'), self.state()['membership'])
        self.assertIn((BASE, db.endpoint_id(second), OLD, 'public'), self.state()['membership'])

    def test_change_during_final_recheck_rolls_back_the_whole_transaction(self):
        before = self.state()
        token = self.cli()['archive_preview']
        original = orphan_evidence.evaluate

        def recheck(*args):
            result = original(*args)
            if args[1].in_transaction:
                (self.home / orphans.ANNOTATIONS).write_text(json.dumps({'entries': {PROXY: {}}}))
            return result

        with patch.object(orphan_evidence, 'evaluate', side_effect=recheck):
            self.move('archive', token, 2)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.cli()['archived'], 0)
