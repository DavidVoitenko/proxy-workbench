"""Small persistent queues inside a larger collection, using an offline scan probe."""
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, saved, tracked_job
from tests.support.workbench_support import add_candidate, store_profile, store_result


class FrozenScanScopeTests(unittest.TestCase):
    def setUp(self):
        # resume() runs proxytool.scan with an injected probe and a single worker.
        for name in ('request_once', 'reachable'):
            self.enterContext(patch.object(proxytool, name, side_effect=AssertionError('unexpected network')))

    def test_find_continues_from_its_own_observations_after_pause(self):
        for unit in ('endpoint', 'ip'):
            with self.subTest(unit=unit), database(12) as (conn, proxies):
                job = tracked_job(conn, proxies)
                options = dict(job, recheck=True, want=3, count_what=unit)
                first, state = resume(conn, max_requests=2, **options)
                self.assertEqual((len(first), state['found']), (2, 2))
                store, job_id = job['job_store'], job['job_id']
                store.pause(job_id)
                # The mutable results view can change independently of the
                # completed job items while the worker is paused.
                conn.executemany('DELETE FROM results WHERE proxy=?', [(proxy,) for proxy in first])
                conn.commit()
                store.resume(job_id)
                store.start(job_id)
                last, report = resume(conn, **options)
                self.assertEqual((len(last), report['requests'], report['found']), (1, 1, 3))
                self.assertEqual((report['checked'], report['passed'], report['pending']), (3, 3, 9))
                self.assertEqual(report['stop_reason'], 'want_reached')
                self.assertFalse(set(last).intersection(first))
                self.assertEqual(store.progress(job_id).finished, 3)
                self.assertEqual(resume(conn, **options)[0], [])

    def test_removed_expired_or_foreign_observations_cannot_seed_a_resumed_goal(self):
        with database(9) as (conn, proxies):
            job = tracked_job(conn, proxies)
            options = dict(job, recheck=True, want=5)
            first, _ = resume(conn, max_requests=4, **options)
            removed, expired, foreign, kept = first
            store, job_id = job['job_store'], job['job_id']
            store.pause(job_id)
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(removed))
            for proxy, field, value in ((expired, 'valid_until', time.time()-120), (foreign, 'profile_revision', 2)):
                conn.execute('UPDATE observations SET verdict=json_set(verdict, ?, ?) WHERE endpoint_id=?',
                             ('$.' + field, value, db.endpoint_id(proxy)))
            conn.commit()
            store.resume(job_id)
            store.start(job_id)
            last, report = resume(conn, **options)
            self.assertEqual((len(last), report['found'], report['passed']), (4, 5, 5))
            self.assertEqual((report['checked'], report['pending']), (7, 1))
            self.assertFalse(set(first).intersection(last))

    def test_resumed_goal_does_not_count_another_port_of_an_already_confirmed_ip(self):
        with database(0) as (conn, _):
            ports = [f'http://192.0.2.1:{port}' for port in range(8000, 8004)]
            for proxy in ports:
                add_candidate(conn, proxy)
            conn.commit()
            job = tracked_job(conn, ports)
            options = dict(job, recheck=True, want=2, count_what='ip')
            first, _ = resume(conn, max_requests=2, **options)
            last, state = resume(conn, **options)
            self.assertCountEqual(first + last, ports)
            self.assertEqual((state['passed'], state['found'], state['stop_reason']), (4, 1, 'want_short_ip'))

    def test_priority_and_reuse_apply_only_to_the_live_members_of_the_queue(self):
        with database(384) as (conn, proxies):
            first, second, reused, removed, known_a, known_b, outside = sorted(proxies)[::60]

            # Obtain a real observation link from a previous tracked scan.
            prior = tracked_job(conn, [reused])
            calls, _ = resume(conn, recheck=True, **prior)
            self.assertEqual(calls, [reused])
            prior['job_store'].finish(prior['job_id'])
            old = prior['job_store'].item(prior['job_id'], db.endpoint_id(reused))
            self.assertTrue(old.observation_id)

            now = time.time()
            store_profile(conn, 'other', CONFIG)
            for address in (known_b, outside, known_a, first):
                value = saved(address, now, min_target_reliability=0 if address == first else 1)
                store_result(conn, ('other', address, value))
            # The order in the job and the result table must not decide probe order.
            for address in (known_b, second, outside, first, known_a):
                conn.execute('DELETE FROM results WHERE profile=? AND proxy=?', (PROFILE, address))
            job = tracked_job(conn, [second, known_b, removed, first, reused, known_a])
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(removed))
            db.add_member(conn, db.create_collection(conn, 'Elsewhere'), db.endpoint_id(removed))
            add_candidate(conn, 'http://added-later.invalid:8080')

            calls, state = resume(conn, **job)
            self.assertEqual(calls, [known_a, known_b, first, second])
            self.assertEqual((state['scope_candidates'], state['checked'], state['passed'], state['pending']),
                             (5, 5, 5, 0))
            store, job_id = job['job_store'], job['job_id']
            reused_item = store.item(job_id, db.endpoint_id(reused))
            self.assertEqual((reused_item.state, reused_item.observation_id), ('done', old.observation_id))
            self.assertEqual(tuple(conn.execute('SELECT job_id, observation_id FROM results WHERE proxy=?',
                                                (reused,)).fetchone()), (prior['job_id'], old.observation_id))
            self.assertCountEqual([r[0] for r in conn.execute('SELECT endpoint_id FROM observations WHERE job_id=?',
                                                              (job_id,))], [db.endpoint_id(p) for p in calls])
            verdicts = store.events(job_id, types=('item.verdict',))
            self.assertCountEqual([event.item_id for event in verdicts], [db.endpoint_id(p) for p in calls + [reused]])

    def test_recheck_resumes_only_pending_items_and_preserves_matching_history(self):
        with database(320) as (conn, proxies):
            a, b, removed = sorted(proxies)[::120]
            # Same address, more recent but unrelated access revision.
            foreign = saved(b, time.time(), checked_at=time.time() - 1, history=dict(checks=99, passes=91))
            store_result(conn, (PROFILE, b, foreign), access_revision=2)
            job = tracked_job(conn, [removed, b, a])
            db.remove_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(removed))

            def stored():
                return {(proxy, revision): payload for proxy, revision, payload in conn.execute(
                    'SELECT proxy, access_revision, payload FROM results WHERE profile=?', (PROFILE,))}

            before = stored()
            calls, state = resume(conn, recheck=True, max_requests=1, **job)
            self.assertEqual((calls, state['checked'], state['pending']), ([a], 1, 1))
            store, job_id = job['job_store'], job['job_id']
            completed = store.item(job_id, db.endpoint_id(a))
            self.assertEqual(completed.state, 'done')
            store.pause(job_id)
            store.resume(job_id)
            store.start(job_id)
            calls, state = resume(conn, recheck=True, **job)
            self.assertEqual((calls, state['scope_candidates'], state['checked'], state['pending']), ([b], 2, 2, 0))
            self.assertEqual(store.item(job_id, completed.item_id), completed)
            after = stored()
            self.assertEqual(after.keys(), before.keys())
            self.assertEqual({key for key, raw in before.items() if raw != after[key]}, {(a, 1), (b, 1)})
            for proxy in (a, b):
                original = json.loads(before[proxy, 1])['history']
                updated = json.loads(after[proxy, 1])
                self.assertEqual(updated['history'], dict(checks=original['checks'] + 1,
                                                          passes=original['passes'] + 1,
                                                          first_checked=original['first_checked'],
                                                          last_ok=updated['checked_at']))
            self.assertEqual([e.item_id for e in store.events(job_id, types=('item.verdict',))],
                             [db.endpoint_id(a), db.endpoint_id(b)])

    def test_empty_frozen_job_does_not_expand_to_the_whole_collection(self):
        with database(32) as (conn, _):
            job = tracked_job(conn, [])
            calls, state = resume(conn, recheck=True, **job)
            self.assertEqual((calls, state['scope_candidates'], state['checked'], state['pending']), ([], 0, 0, 0))
            self.assertEqual(job['job_store'].items(job['job_id']), [])
