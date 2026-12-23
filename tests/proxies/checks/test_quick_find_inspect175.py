"""Read saved CLI queues offline, including lost responses and unclean exits."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.checks import engine as proxytool
from tests.sites.regions import test_quick_find_region169 as regional
from tests.proxies.jobs import test_quick_pause164 as pause
from tests.proxies.checks import test_search_advance185 as plain


class Inspect(unittest.TestCase):
    def inspect(self, *args, error=None):
        data = self.work.data
        plan = Path(self.plan)

        def snapshot():
            return [(p, p.stat().st_mtime_ns, p.read_bytes()) for p in sorted([plan, *data.glob('proxies.sqlite3*')])
                    if not p.name.endswith('-shm')]

        before = snapshot()
        with (patch('socket.socket', side_effect=AssertionError) as sock,
              patch('socket.getaddrinfo', side_effect=AssertionError) as dns,
              patch.object(proxytool, 'check_proxy', side_effect=AssertionError) as probe,
              redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err):
            code = __main__.main(['quick-find', '--data', str(data), '--inspect-plan', str(plan), *args])
        for operation in (sock, dns, probe):
            operation.assert_not_called()
        self.assertEqual(snapshot(), before)
        self.assertEqual(code, 2 if error else 0, (out.getvalue(), err.getvalue()))
        for sensitive in ('://', '192.0.2.', '127.0.0.', 'owner1.', 'fixture', 'personal', str(data),
                          getattr(self, 'key', 'NEVER_PRINT')):
            self.assertNotIn(sensitive, err.getvalue() + out.getvalue())
        if error:
            self.assertFalse(out.getvalue())
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            return
        self.assertFalse(err.getvalue())
        result = json.loads(out.getvalue())
        self.assertNotIn('items', result)
        self.assertTrue(result['inspected_only'])
        return result


class Protected(Inspect):
    setUp = pause.ProtectedPlan.setUp
    cli = pause.ProtectedPlan.cli
    start = pause.ProtectedPlan.start
    client = pause.ProtectedPlan.client
    resume = pause.ProtectedPlan.resume

    def test_wait_then_eligible_then_recovered_and_expired(self):
        self.answer = lambda i, s: 200 if i == 0 else httpx.Response(503, headers={'Retry-After': '60'})
        first = self.start()
        report = self.inspect('--json')
        for field in ('job_id', 'state', 'requests', 'bytes', 'budget_remaining', 'limits', 'pending', 'checked',
                      'next_attempt_at', 'recovery', 'stop_reason', 'found', 'can_resume'):
            self.assertEqual(report[field], first[field], field)
        self.assertEqual(report['pending_positions'], [2, 3, 4, 5, 6])
        self.assertEqual(report['next_action'], 'wait')
        with patch.object(time, 'time', return_value=first['next_attempt_at'] + 1):
            ready = self.inspect()
            self.assertEqual((ready['next_action'], ready['recovery']['status']), ('resume', 'eligible'))
            self.assertIsNone(ready['next_attempt_at'])
            self.answer = lambda i, s: 200
            final = self.resume(expected=0)
            done = self.inspect()
            self.assertEqual(done['next_action'], 'complete')
            self.assertEqual(done['recovery']['path_recovery'], final['recovery']['path_recovery'])
            path, = done['recovery']['path_recovery']['recovered']
            self.assertEqual((path['item'], path['service']), (2, 1))
        with patch.object(time, 'time', return_value=max(x['valid_until'] for x in final['items']) + 1):
            stale = self.inspect()
            self.assertEqual((stale['found'], stale['can_resume'], stale['next_action']), (0, False, 'new_plan'))
        self.assertEqual(len(self.store.jobs()), 1)

    def test_no_new_approval_options_or_mutation_of_changed_plan(self):
        key = self.start('--plan-only', expected=0)['job_id']
        self.assertEqual(self.inspect()['next_action'], 'resume')
        for args in (('--resume', str(self.plan)), ('--inspect-plan', str(self.plan)), ('--advance', key),
                     ('--output', str(self.plan)), ('--want', '4'), ('--region-key', 'NEVER_PRINT')):
            self.inspect(*args, error='invalid_arguments')
        with maintenance.exclusive_lock(self.home / 'workbench.lock'):
            self.inspect(error='workbench_busy')
        pointer = self.plan.read_text()
        self.plan.write_text(pointer.replace('quick-find/2', 'quick-find/3'), newline='\n')
        self.inspect(error='plan_changed')
        self.plan.write_text(pointer, newline='\n')
        profile = self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0]
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3) WHERE id='fixture'")
        self.conn.commit()
        self.inspect(error='plan_profile_changed')
        self.conn.execute("UPDATE profiles SET config=? WHERE id='fixture'", (profile,))
        self.conn.commit()
        state = self.store.checkpoint(key, 'execution')['state']
        self.store.save_checkpoint(key, 'execution', dict(state, requests=1))
        self.inspect(error='plan_checkpoint_changed')
        self.assertFalse(self.calls)

    def test_outstanding_reservation_is_projected_without_recovering_the_job(self):
        key = self.start('--max-requests', '2', '--plan-only', expected=0)['job_id']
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
        stopped = subprocess.run([sys.executable, '-B', '-c', command, 'quick-find', '--data', str(self.home),
                                  '--resume', str(self.plan)], capture_output=True, timeout=30, check=False)
        self.assertEqual(stopped.returncode, 92, stopped.stderr)
        state = self.store.checkpoint(key, 'execution')['state']
        self.assertEqual(state['inflight_hold'], dict(requests=2, bytes=2048))
        for _ in range(2):
            report = self.inspect()
            self.assertEqual((report['state'], report['requests'], report['budget_remaining']['requests']),
                             ('running', 0, 2))
            self.assertEqual(report['after_reservation']['requests'], 0)
            self.assertEqual((report['can_resume'], report['next_action']), (False, 'new_plan'))
        self.assertEqual(self.store.checkpoint(key, 'execution')['state'], state)
        self.assertEqual(self.store.job(key).state, 'running')

    def test_rate_limit_closes_plan_even_during_retry_after(self):
        self.answer = lambda i, s: httpx.Response(429, headers={'Retry-After': '60'})
        self.start()
        report = self.inspect()
        self.assertEqual((report['recovery']['status'], report['next_action'], report['can_resume']),
                         ('rate', 'new_plan', False))


class Regional(Inspect):
    setUp = regional.RegionalSearch.setUp
    write = regional.RegionalSearch.write
    payload = regional.RegionalSearch.payload
    install = regional.RegionalSearch.install
    cli = regional.RegionalSearch.cli
    client = regional.RegionalSearch.client
    start = regional.RegionalSearch.start

    def test_verify_original_signed_release_without_printing_key(self):
        self.start(*self.flags, '--plan-only', expected=0)
        self.inspect(error='publisher_required')
        self.assertEqual(self.inspect('--region-key', self.key)['next_action'], 'resume')
        (self.data / 'region-publisher.pub').write_text(self.key)
        self.assertEqual(self.inspect()['limits']['rate'], 60)
        self.install(8)
        self.inspect(error='revision_changed')


class Ordinary(Inspect):
    setUp = plain.AdvanceSearch.setUp
    cli = plain.AdvanceSearch.cli
    client = plain.AdvanceSearch.client
    first = plain.AdvanceSearch.first
    resume = plain.AdvanceSearch.resume

    def test_latest_queue_and_revocation_in_earlier_queue(self):
        first = self.first()
        report = self.inspect()
        self.assertEqual((report['next_action'], report['can_advance']), ('advance', True))
        self.assertIn('--advance ' + first['job_id'], report['hint'])
        second = self.resume(0, '--advance', first['job_id'])
        result = self.inspect()
        pending = [i for i, address in enumerate(self.addresses[:4], 1) if address not in self.checked]
        self.assertEqual((result['queue_number'], result['job_id'], result['checked'], result['pending_positions']),
                         (2, second['job_id'], 3, pending))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[0]),))
        self.conn.commit()
        self.inspect(error='plan_membership_or_access_changed')

    def test_closed_database_stays_closed_and_no_raw_stop_reason_leaks(self):
        key = self.first('--plan-only', expected=0)['job_id']
        store = self.work.jobs()
        state = store.checkpoint(key, 'execution')['state']
        store.save_checkpoint(key, 'execution', dict(state, stop_reason='NEVER_PRINT'))
        self.work.close()
        self.assertFalse((self.work.data / (db.DB_FILENAME + '-wal')).exists())
        self.assertEqual(self.inspect()['next_action'], 'resume')
