"""A short reuse search can leave expired histories on disk until replacement."""
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_combined_run as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, database, resume, saved, tracked_job
from tests.support.workbench_support import store_result


class StoredScanCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_short_goal_decodes_all_fresh_verdicts_and_only_the_replaced_history(self):
        with database(180) as (conn, proxies):
            conn.execute("UPDATE results SET valid_until=100, payload=json_set(payload,'$.valid_until',100)")
            for address in proxies[:3]:
                store_result(conn, (PROFILE, address, saved(address, time.time())))
            removed = proxies[-1]
            job = tracked_job(conn, proxies[:-1])
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(proxies[-2]))
            conn.commit()
            before = dict(conn.execute('SELECT proxy,payload FROM results'))
            with patch.object(p, '_decode_measurement', wraps=p._decode_measurement) as decode:
                calls, report = resume(conn, want=4, max_requests=2, **job)
                self.assertEqual(decode.call_count, 4)
            self.assertEqual((report['found'], report['requests'], report['pending']), (4, 1, 174))
            self.assertEqual(report['stop_reason'], 'want_reached')
            address, = calls
            self.assertNotIn(address, [removed, proxies[-2], *proxies[:3]])
            after = dict(conn.execute('SELECT proxy,payload FROM results'))
            self.assertEqual([key for key, raw in before.items() if raw != after[key]], calls)
            self.assertEqual(json.loads(after[address])['history']['checks'], 8)
            store, key = job['job_store'], job['job_id']
            store.pause(key)
            store.resume(key)
            store.start(key)
            again, report = resume(conn, want=4, max_requests=2, **job)
            self.assertEqual((again, report['found'], report['requests']), ([], 4, 0))

    def test_stored_run_reuses_its_own_collection_and_reaches_the_same_goal_without_a_second_probe(self):
        case = fixture.CombinedRun()
        self.addCleanup(case.doCleanups)
        case.setUp()
        now = time.time()
        config = json.loads(case.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0])
        addresses = [f'http://item{i}.invalid:8080' for i in range(64)]
        case.conn.execute('BEGIN')
        for index, address in enumerate(addresses):
            fixture.add_candidate(case.conn, address, collection_id=case.group)
            row = saved(address, now, valid_until=now + 120 if index < 3 else now - 20)
            # The third fresh row belongs to another collection.
            group = db.PUBLIC_COLLECTION_ID if index == 2 else case.group
            store_result(case.conn, ('fixture', address, row), collection_id=group,
                         network_id=p.snapshot_network(config))
        case.conn.commit()
        for attempt in range(2):
            case.submit(f'run-{attempt}', no_sources=True, reuse_fresh=True, want=3,
                        budget={'max_requests': 2})
            result = case.execute('partial')
            self.assertEqual((result['checked'], result['found'], result['pending']), (3, 3, 61))
            self.assertEqual(result['requests'], 1 - attempt)
            self.assertEqual(result['budget_remaining']['requests'], 1 + attempt)
            self.assertEqual(result['stop_reason'], 'want_reached')
        self.assertEqual(len(case.checks), 1)
        self.assertNotIn(case.checks[0], addresses[:2])
        self.assertFalse(case.reads)

    def test_stale_column_never_hides_a_fresh_payload_or_a_duplicate_key(self):
        with database(4) as (conn, proxies):
            conn.execute('UPDATE results SET valid_until=100')
            for name, address in zip(('"valid_until"', '"valid_\\u0075ntil"'), proxies[1:3]):
                payload = conn.execute('SELECT payload FROM results WHERE proxy=?', (address,)).fetchone()[0]
                payload = '{"valid_until": 100,' + payload[1:].replace('"valid_until"', name)
                conn.execute('UPDATE results SET payload=? WHERE proxy=?', (payload, address))
            conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',100) WHERE proxy=?",
                         (proxies[-1],))
            calls, report = resume(conn, want=3)
            self.assertEqual((calls, report['checked'], report['found']), ([], 3, 3))

    def test_legacy_job_rows_choose_the_newest_before_expiry(self):
        with database(1) as (conn, proxies):
            conn.execute('ALTER TABLE results RENAME TO originals')
            conn.execute('CREATE TABLE results AS SELECT * FROM originals')
            address, = proxies
            now = time.time()
            row = saved(address, now, checked_at=now-20, valid_until=now-5, retained='latest')
            store_result(conn, (PROFILE, address, row), job_id='newer')
            calls, report = resume(conn, want=1)
            self.assertEqual((calls, report['found']), ([address], 1))
            self.assertEqual(p.newest_measurements(conn, PROFILE)[address]['retained'], 'latest')
