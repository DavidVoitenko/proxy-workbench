"""Small rechecks and resumed jobs on a synthetic, shared catalogue."""
import json
from pathlib import Path
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, saved, tracked_job
from tests.support.workbench_support import store_profile, store_result


class SparseScanTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))

    def test_one_page_overflow_does_not_visit_the_unrelated_catalogue(self):
        with database(1800) as (conn, proxies), patch.object(proxytool, 'CANDIDATE_PAGE', 8), \
                patch.object(proxytool.random, 'shuffle', lambda page: None):
            tail = sorted(proxies)[-13:]
            group = db.create_collection(conn, 'Last thirteen')
            for name in tail:
                db.add_member(conn, group, db.endpoint_id(name))
            for options in (dict(collection_id=group), tracked_job(conn, tail)):
                steps = []
                conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
                try:
                    calls, state = resume(conn, recheck=True, want=1, **options)
                finally:
                    conn.set_progress_handler(None, 0)
                self.assertEqual((calls, state['scope_candidates'], state['pending']), (tail[:1], 13, 12))
                self.assertLess(len(steps), 12)

    def test_second_job_page_checks_live_membership_and_keeps_its_own_cursor(self):
        with database(50) as (conn, proxies), patch.object(proxytool, 'CANDIDATE_PAGE', 8):
            tail = sorted(proxies)[-13:]
            job = tracked_job(conn, list(reversed(tail)))
            window = proxytool._job_window(conn, db.PUBLIC_COLLECTION_ID, job['job_id'], set(tail), set(), recheck=True)
            pages = proxytool._candidate_batches(conn, db.PUBLIC_COLLECTION_ID, 8, job_window=window)
            first = next(pages)
            self.assertEqual(first, tail[:8])
            first.reverse()
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(tail[9]))
            conn.commit()
            self.assertEqual(list(pages), [tail[8:9] + tail[10:]])

    def test_one_address_job_and_small_collection_skip_unrelated_profiles(self):
        with database(1200) as (conn, proxies):
            with conn:
                conn.execute('BEGIN')
                store_profile(conn, 'other', CONFIG)
                conn.execute("""INSERT INTO results(profile,proxy,payload,endpoint_id,access_id,access_revision,
                                    profile_id,profile_revision,checked_at,valid_until)
                                SELECT 'other',proxy,json_set(payload,'$.profile_id','other'),endpoint_id,
                                    access_id,access_revision,'other',profile_revision,checked_at,valid_until
                                FROM results WHERE profile=?""", (PROFILE,))
            target = sorted(proxies)[-1]
            job = tracked_job(conn, [target])
            group = db.create_collection(conn, 'Tiny')
            db.add_member(conn, group, db.endpoint_id(target))
            for options in (job, {'collection_id': group}):
                with self.subTest(kind='job' if options is job else 'collection'):
                    # Check actual database work, not the number of SQL calls:
                    # filtering after reading every payload is one query too.
                    steps = []
                    conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
                    try:
                        calls, state = resume(conn, recheck=True, **options)
                    finally:
                        conn.set_progress_handler(None, 0)
                    self.assertEqual((calls, state['checked'], state['pending']), ([target], 1, 0))
                    self.assertLess(len(steps), 8)
                    if options is job:
                        job['job_store'].finish(job['job_id'])

    def test_only_the_last_pending_measurement_is_decoded_when_resuming_a_recheck(self):
        with database(80) as (conn, proxies), patch.object(proxytool, 'CANDIDATE_PAGE', 8):
            job = tracked_job(conn, proxies)
            calls, state = resume(conn, recheck=True, max_requests=79, **job)
            self.assertEqual((len(calls), state['pending']), (79, 1))
            store, job_id = job['job_store'], job['job_id']
            store.pause(job_id)
            store.resume(job_id)
            store.start(job_id)
            with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
                last, state = resume(conn, recheck=True, **job)
            self.assertEqual(decode.call_count, 1)
            self.assertEqual((state['checked'], state['scope_candidates'], state['pending']), (80, 80, 0))
            self.assertCountEqual(calls + last, proxies)
            self.assertEqual(store.progress(job_id).finished, 80)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM results WHERE "
                                          "json_extract(payload,'$.history.checks')=8").fetchone()[0], 80)

    def test_removed_item_is_closed_and_does_not_reappear_in_next_api_publication(self):
        with database(4) as (conn, proxies):
            home = Path(conn.execute('PRAGMA database_list').fetchone()[2]).parent
            removed, keep = proxies[:2]
            before = conn.execute('SELECT payload FROM results WHERE proxy=?', (removed,)).fetchone()[0]
            store = jobs.JobStore(conn)
            job = store.submit('recheck', jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1),
                               [jobs.QueueItem(db.endpoint_id(a)) for a in (removed, keep)])
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(removed))
            calls = []

            async def probe(proxy, config, limiter):
                calls.append(proxy)
                return saved(proxy, time.time())

            with patch.object(proxytool, 'check_proxy', probe):
                report, = jobrunner.JobRunner(home).run_pending()
            self.assertEqual(report['state'], 'succeeded')
            self.assertEqual(calls, [keep])
            item = store.item(job.id, db.endpoint_id(removed))
            self.assertEqual((item.state, item.error_code), ('blocked', jobs.CODE_OBSOLETE_MEMBERSHIP))
            self.assertEqual(store.progress(job.id).unfinished, 0)
            self.assertEqual(conn.execute('SELECT payload FROM results WHERE proxy=?', (removed,)).fetchone()[0],
                             before)
            api_rows, status = api.Exports(home / 'exports').load()
            self.assertEqual(status['available'], 3)
            self.assertCountEqual([row['proxy'] for row in api_rows], proxies[1:])
            db.add_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(removed))
            again = proxytool.export(conn, PROFILE, home / 'exports', query=removed, top=1)
            self.assertEqual(again['exported'], 1)

    def test_empty_named_collection_cannot_export_a_previous_success(self):
        with database(1) as (conn, proxies):
            home = Path(conn.execute('PRAGMA database_list').fetchone()[2]).parent
            group = db.create_collection(conn, 'Archived source')
            proxy = proxies[0]
            db.add_member(conn, group, db.endpoint_id(proxy))
            store_result(conn, (PROFILE, proxy, saved(proxy, time.time())), collection_id=group)
            db.remove_member(conn, group, db.endpoint_id(proxy))
            report = proxytool.export(conn, PROFILE, home / 'exports', collection_id=group)
            self.assertEqual((report['exported'], report['scope_candidates']), (0, 0))
            self.assertEqual(json.loads((Path(report['directory']) / 'ranked.json').read_bytes()), [])
