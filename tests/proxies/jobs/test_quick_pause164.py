"""Saved private CLI queues, using the real dispatcher and simulated HTTPS only."""
import asyncio
import errno
import itertools
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import pause as target_health_pause
from tests.web.api import test_outage323 as check
from tests.proxies.checks import test_search_advance185 as cli
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, add_candidates


class ProtectedPlan(unittest.TestCase):
    client = check.Recovery.client
    cli = cli.AdvanceSearch.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        check.Recovery.setUp(self)
        self.work = SimpleNamespace(data=self.home)
        self.plan = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'personal.plan'
        self.enterContext(patch('proxy_workbench.proxies.checks.run.random.shuffle'))
        self.sources = self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))
        self.addCleanup(self.sources.assert_not_called)
        self.base = ['--collection', self.group, '--profile', 'fixture', '--rate', '100', '--want', '3',
                     '--workers', '1', '--deadline', '15', '--max-requests', '32', '--max-bytes', '32768']

    def start(self, *args, expected=1):
        return self.cli(expected, *self.base, '--plan', str(self.plan), '--pause-on-interruption', *args)

    def resume(self, *args, expected=1):
        self.calls.clear()
        return self.cli(expected, '--resume', str(self.plan), *args)

    def test_explicit_opt_in_frozen_queue_goal_and_network_pause(self):
        planned = self.start('--max-items', '5', '--plan-only', expected=0)
        self.assertTrue(planned['pause_on_interruption'])
        self.assertFalse(self.calls)
        pointer = self.plan.read_bytes()
        self.assertTrue(json.loads(pointer)['pause_on_interruption'])
        self.assertNotIn(b'\r', pointer)  # canonical plan bytes on every OS
        self.assertNotIn(b'fixture', pointer)
        self.assertNotIn(b'://', pointer)
        self.resume('--pause-on-interruption', expected=2)
        self.resume('--want', '4', expected=2)
        self.assertFalse(self.calls)
        self.answer = lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private')
        first = self.resume()
        self.assertEqual((first['state'], first['stop_reason']), ('paused', 'NETWORK_UNCERTAIN'))
        self.assertEqual((first['found'], first['pending'], first['requests']), (1, 4, 8))
        self.assertTrue(first['can_resume'])
        self.assertFalse(first['can_advance'])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        self.assertEqual(first['recovery']['windows'][0]['services'][0]['silence'], 3)
        for marker in ('192.0.2.', 'owner1.', 'private', '://'):
            self.assertNotIn(marker, json.dumps(first['recovery']))
        add_candidate(self.conn, 'http://192.0.2.10:8080', collection_id=self.group, origin='manual')
        self.conn.commit()
        self.answer = lambda i, s: 200
        time.sleep(.025)
        done = self.resume(expected=0)
        self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(done['job_id'], planned['job_id'])
        self.assertEqual((done['eligible'], done['pending'], done['found'], done['requests']), (5, 2, 3, 12))
        self.assertEqual(done['budget_remaining']['requests'], 20)
        self.assertEqual(done['budget_remaining']['bytes'], 32768 - first['bytes'] - 8)
        self.assertLess(done['budget_remaining']['seconds'], first['budget_remaining']['seconds'])
        self.assertEqual(done['recovery']['status'], 'history')
        self.assertEqual(done['stop_reason'], 'want_reached')
        self.assertEqual(self.plan.read_bytes(), pointer)
        self.resume(expected=0)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_device_offline_preserves_held_refusals(self):
        failure = httpx.ConnectError('no network')
        failure.__cause__ = OSError(errno.ENETDOWN, 'offline')
        self.answer = lambda i, s: failure if i == 2 else 503
        first = self.start()
        self.assertEqual(first['stop_reason'], 'LOCAL_NETWORK_UNAVAILABLE')
        self.assertEqual((first['checked'], first['requests']), (0, 5))
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM results')))

    def test_single_address_needs_complete_comparison_without_a_pause(self):
        self.answer = lambda i, s: httpx.ProxyError('407 fixture') if i == 3 else 200
        result = self.start('--want', '6')
        self.assertEqual(result['recovery']['windows'][0]['failed_item'], 4)
        self.assertEqual((result['state'], result['checked'], result['found']), ('succeeded', 6, 5))
        self.assertFalse(result['can_resume'])

    def test_retry_after_spent_and_same_queue_only(self):
        self.answer = lambda i, s: httpx.Response(503, headers={'Retry-After': '60'})
        first = self.start('--max-requests', '7')
        self.assertEqual(first['recovery']['status'], 'wait')
        self.assertEqual(self.calls, [(0, 1)])
        wait = self.resume()
        self.assertEqual(wait['budget_remaining'], first['budget_remaining'])
        self.assertEqual(wait['next_attempt_at'], first['next_attempt_at'])
        self.assertFalse(self.calls)
        self.answer = lambda i, s: 504
        with patch.object(time, 'time', return_value=first['next_attempt_at'] + 10):
            final = self.resume()
            self.assertEqual(final['recovery']['status'], 'spent')
            self.assertEqual((final['state'], final['requests'], final['checked']), ('partial', 7, 0))
            self.assertFalse(final['can_resume'])
            self.assertEqual(len(self.calls), 6)
            self.resume()
            self.assertFalse(self.calls)
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))

    def test_longer_simultaneous_delay_cannot_hide_a_429(self):
        released = asyncio.Event()

        async def late_503():
            await asyncio.wait_for(released.wait(), 2)
            return httpx.Response(503, headers={'Retry-After': '60'})

        def replies(i, s):
            if not i:
                return late_503
            released.set()
            return 429

        self.answer = replies
        final = self.start('--workers', '2')
        self.assertEqual((final['recovery']['status'], final['stop_reason']), ('rate', 'RATE_LIMITED'))
        self.assertEqual(final['recovery']['windows'][-1]['status'], 503)
        self.assertFalse(final['can_resume'])
        with patch.object(time, 'time', return_value=final['next_attempt_at'] + 10):
            self.assertEqual(self.resume()['recovery']['status'], 'rate')
            self.assertFalse(self.calls)
            with self.assertRaises(jobs.Conflict):
                self.store.retry(final['job_id'])
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))

    def test_no_advance_or_clone_after_shortfall(self):
        self.answer = lambda i, s: 400
        first = self.start('--max-items', '3')
        self.assertFalse(first['can_advance'])
        self.assertEqual(self.resume('--advance', first['job_id'], expected=2)['error'], 'cannot_advance')
        with self.assertRaises(jobs.Conflict):
            self.store.retry_in_collection(first['job_id'])
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_plain_plan_ignores_desktop_preference(self):
        (self.home / target_health_pause.SETTING).write_text('true')
        self.answer = lambda i, s: 200
        self.cli(0, *self.base, '--plan', str(self.plan), '--plan-only')
        self.assertEqual(json.loads(self.plan.read_bytes())['schema'], 'quick-find/1')
        with patch.object(target_health_pause, 'RecoveryRun', side_effect=AssertionError):
            result = self.resume(expected=0)
        self.assertNotIn('recovery', result)
        self.assertEqual(result['requests'], 6)

    def test_requires_an_explicit_file_and_eligible_https_profile(self):
        self.cli(2, *self.base, '--pause-on-interruption')
        self.start('--cached-only', expected=2)
        self.start('--max-items', '501', expected=2)
        original = self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0]
        for field, value in (('url', 'http://owner.invalid/check'), ('url', 'https://owner.invalid/path?q=1'),
                             ('headers', {'X-Example': 'test'}), ('statuses', [200, 429])):
            config = json.loads(original)
            config['targets'][0][field] = value
            self.conn.execute("UPDATE profiles SET config=? WHERE id='fixture'", (json.dumps(config),))
            self.conn.commit()
            self.start('--plan-only', expected=2)
            self.assertFalse(self.plan.exists())
            self.assertFalse(self.store.jobs())
        self.assertFalse(self.calls)

    def test_exclude_non_owned_and_restricted_then_enforce_actual_size(self):
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (self.keys[0],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (self.keys[1],))
        add_candidates(self.conn, (f'http://198.51.100.1:{port}' for port in range(10000, 10497)),
                       collection_id=self.group, origin='import')
        self.conn.commit()
        self.assertEqual(self.start('--plan-only', expected=2)['error'], 'protected_queue_size')
        self.assertFalse(self.plan.exists())
        planned = self.start('--max-items', '500', '--plan-only', expected=0)
        self.assertEqual(planned['eligible'], 500)
        self.assertFalse(self.calls)
        self.answer = lambda i, s: 200
        self.resume(expected=0)
        self.assertCountEqual(self.calls, [(i, s) for i in (2, 3, 4) for s in (1, 2)])

    def test_expired_finished_and_reused_rows_are_never_measured_again(self):
        self.answer = lambda i, s: 200
        self.cli(0, *self.base, '--want', '1', '--plan', str(self.plan.with_suffix('.seed')))
        self.assertEqual(self.calls, [(0, 1), (0, 2)])
        self.answer = lambda i, s: 200 if i == 1 else 503
        first = self.start('--max-items', '5')
        self.assertEqual((first['checked'], first['reused'], first['requests']), (2, 1, 8))
        self.answer = lambda i, s: 200
        with patch.object(time, 'time', return_value=max(x['valid_until'] for x in first['items']) + 10):
            final = self.resume(expected=0)
        self.assertEqual(self.calls, [(i, s) for i in (2, 3, 4) for s in (1, 2)])
        self.assertEqual((final['checked'], final['found'], final['requests']), (5, 3, 14))
        self.assertEqual(final['measured_in_plan'], 3)

    def test_short_resumed_tail_stays_pending_without_peer_evidence(self):
        self.answer = lambda i, s: 200 if i == 0 else httpx.Response(503, headers={'Retry-After': '60'})
        first = self.start('--max-items', '3')
        self.answer = lambda i, s: httpx.ReadTimeout('fixture')
        with patch.object(time, 'time', return_value=first['next_attempt_at'] + 10):
            second = self.resume()
        self.assertEqual(second['stop_reason'], 'INCONCLUSIVE')
        self.assertEqual((second['pending'], second['found'], second['requests']), (2, 1, 7))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)

    def test_wait_for_dispatch_interval_and_later_service_hold(self):
        instant = time.time() + 1
        self.answer = lambda i, s: 503
        with patch.object(time, 'time', return_value=instant):
            first = self.start()
            self.assertEqual(first['recovery']['status'], 'wait')
            self.assertAlmostEqual(first['next_attempt_at'], instant + .01)
            self.assertEqual(self.resume()['requests'], 6)
            self.assertFalse(self.calls)
        with patch.object(time, 'time', return_value=instant + 1):
            self.answer = lambda i, s: httpx.Response(503, headers={'Retry-After': '60'})
            other = self.cli(1, *self.base, '--plan', str(self.plan.with_suffix('.other')))
            self.assertEqual(self.resume()['next_attempt_at'], other['next_attempt_at'])
            self.assertFalse(self.calls)

    def test_plan_only_respects_a_later_service_hold_before_its_first_check(self):
        self.start('--plan-only', expected=0)
        self.answer = lambda i, s: httpx.Response(503, headers={'Retry-After': '60'})
        other = self.cli(1, *self.base, '--plan', str(self.plan.with_suffix('.other')))
        delayed = self.resume()
        self.assertEqual((delayed['recovery']['status'], delayed['requests']), ('wait', 0))
        self.assertEqual(delayed['next_attempt_at'], other['next_attempt_at'])
        self.assertFalse(self.calls)

    def test_protected_plan_cannot_be_downgraded_or_gain_new_access(self):
        self.start('--plan-only', expected=0)
        original = self.plan.read_bytes()
        changed = json.loads(original)
        del changed['pause_on_interruption']
        changed['schema'] = 'quick-find/1'
        self.plan.write_text(json.dumps(changed, sort_keys=True, separators=(',', ':')) + '\n', newline='\n')
        self.assertEqual(self.resume(expected=2)['error'], 'plan_changed')
        self.plan.write_bytes(original)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (self.keys[0],))
        self.conn.commit()
        self.assertEqual(self.resume(expected=2)['error'], 'plan_membership_or_access_changed')
        self.assertFalse(self.calls)

    def test_preparation_can_exhaust_deadline_without_a_request(self):
        # Windows can read the same time for 16 ms, which is longer than the
        # preparation of this small plan. Let every reading be a little later.
        clock, readings = time.monotonic, itertools.count()
        self.enterContext(patch.object(time, 'monotonic', lambda: clock() + next(readings) / 1_000_000))
        final = self.start('--deadline', '.000000001')
        self.assertEqual(final['recovery']['status'], 'spent')
        self.assertEqual(final['budget_remaining']['seconds'], 0)
        self.assertFalse(final['can_resume'])
        self.assertEqual(self.resume()['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertFalse(self.calls)

    def test_crash_after_final_measurement_does_not_repeat_the_queue(self):
        self.answer = lambda i, s: 503
        initial = self.start()
        self.answer = lambda i, s: 200
        time.sleep(.025)
        with patch.object(jobs.JobStore, 'finish', side_effect=sqlite3.OperationalError):
            self.resume(expected=2)
        self.assertEqual(self.store.unfinished(initial['job_id']), 3)
        result = self.resume(expected=0)
        self.assertEqual((result['requests'], result['found']), (12, 3))
        self.assertFalse(self.calls)

    def test_tampered_checkpoint_and_missing_receipt_block_dispatch(self):
        self.answer = lambda i, s: httpx.Response(503, headers={'Retry-After': '60'})
        first = self.start()
        key = first['job_id']
        saved = self.store.checkpoint(key, 'execution')['state']
        for change in ({'requests': 0, 'next_attempt_at': None}, {'interruption': None},
                       {'budget_remaining': dict(saved['budget_remaining'], requests=32)}):
            self.store.save_checkpoint(key, 'execution', dict(saved, **change))
            self.assertEqual(self.resume(expected=2)['error'], 'plan_checkpoint_changed')
            self.assertFalse(self.calls)
        self.store.save_checkpoint(key, 'execution', saved)
        self.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='find_pause'", (key,))
        self.conn.commit()
        self.assertEqual(self.resume(expected=2)['error'], 'plan_checkpoint_changed')
        self.assertFalse(self.calls)

    def test_new_result_for_pending_member_revokes_dispatch(self):
        planned = self.start('--plan-only', expected=0)
        self.answer = lambda i, s: 200
        self.cli(0, *self.base, '--want', '1', '--plan', str(self.plan.with_suffix('.other')))
        self.assertEqual(self.resume(expected=2)['error'], 'plan_changed')
        self.assertFalse(self.calls)
        self.assertEqual(self.store.unfinished(planned['job_id']), 6)

    def test_lost_rate_limit_commit_does_not_restore_allowance(self):
        self.answer = lambda i, s: httpx.Response(429, headers={'Retry-After': '60'})
        save = jobs.JobStore.save_checkpoint
        failed = []

        def lose(store, key, name, state, **kwargs):
            if name == 'execution' and 'interruption' in state and not failed:
                failed.append(key)
                raise sqlite3.OperationalError('uncommitted')
            return save(store, key, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', lose):
            self.start(expected=2)
        key, = failed
        saved = self.store.checkpoint(key, 'execution')['state']
        self.assertEqual(saved['requests'], 1)
        with patch.object(time, 'time', return_value=saved['next_attempt_at'] + 10):
            self.resume(expected=2)
            self.assertFalse(self.calls)
            with self.assertRaises(jobs.Conflict):
                self.store.retry(key)

    def test_process_exit_after_reservation_charges_once_without_new_inputs(self):
        planned = self.start('--plan-only', expected=0)
        command = """
import os
from proxy_workbench import __main__; from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
async def stop(*args):
    os._exit(92)
with offline_network():
    proxytool.check_proxy = stop
    raise SystemExit(__main__.main())
"""
        result = subprocess.run([sys.executable, '-B', '-c', command, 'quick-find', '--data', str(self.home),
                                 '--resume', str(self.plan), '--json'], capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 92, result.stderr)
        self.answer = lambda i, s: 200
        done = self.resume(expected=0)
        self.assertTrue(done['conservative'])
        self.assertEqual(done['job_id'], planned['job_id'])
        self.assertEqual((len(self.calls), done['requests'], done['bytes']), (6, 8, 2048 + 12))
        self.assertEqual(self.resume(expected=0)['requests'], done['requests'])
        self.assertFalse(self.calls)
