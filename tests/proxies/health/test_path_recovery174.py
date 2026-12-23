"""Private HTTPS continuation evidence through the CLI, with no external transport."""
import errno
import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.health import outage_retry, digest as target_health_digest
from tests.integrations import test_health_digest164 as digest
from tests.web.api import test_outage323 as worker
from tests.proxies.sources import test_private_digest167 as private
from tests.proxies.jobs import test_quick_pause164 as quick


def pairs(entries):
    return [(e['service'], e['item']) for e in entries]


class Paths(digest._Digest):
    client = worker.Recovery.client
    check = worker.Recovery.start
    segment = worker.Recovery.segment
    setUp = private.PrivateRuns.setUp
    send = private.PrivateRuns.send
    search = private.PrivateRuns.start
    module = private.PrivateRuns.module

    def resume(self, answer, expected='paused'):
        time.sleep(.025)
        self.store.resume(self.job)
        return self.segment(answer, expected)

    def test_goal_reached_after_partial_recovery_and_reuse(self):
        self.search(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.search()
        self.segment(lambda i, s: 200 if i == 1 else httpx.ConnectTimeout('private'), 'paused')
        before = self.module(key)['path_recovery']
        self.assertEqual(pairs(before['unconfirmed']), [(s, i) for s in (1, 2) for i in (3, 4, 5)])
        self.assertFalse(before['recovered'] or before['still_failing'])
        self.resume(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(2, 1), (2, 2)])
        result = self.module(key)
        paths = result['path_recovery']
        self.assertEqual(pairs(paths['recovered']), [(1, 3), (2, 3)])
        self.assertEqual(pairs(paths['unconfirmed']), [(1, 4), (1, 5), (2, 4), (2, 5)])
        self.assertEqual(paths['recovered'][0]['first_failure'], 'connection')
        self.assertEqual(result['services'][0]['attempts'], {'passed': 2})
        self.assertEqual((result['search']['reused'], result['queue']['pending']), (1, 2))
        self.assertEqual(result['finding'], 'goal_reached')
        desktop = target_health_digest.desktop(self.home, dict(collection_id=self.group, job_id=key, digest=True))
        self.assertEqual(desktop['path_recovery'], {k: v for k, v in paths.items() if k != 'summary'})
        self.assertNotIn('paths', json.dumps(outage_retry.handler(self.app, dict(action='review', job_id=key))))

    def test_same_entry_can_recover_on_one_service_and_relapse_on_another(self):
        key = self.check()
        self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 503)
        paths = self.digest(key)['path_recovery']
        self.assertEqual(pairs(paths['recovered']), [(1, i) for i in (1, 2, 3)])
        self.assertEqual(pairs(paths['still_failing']), [(2, i) for i in (1, 2, 3)])
        self.assertEqual(paths['still_failing'][1], dict(service=2, item=2, first_failure='http_504',
                                                        first_run=1, last_run=2, last_result='http_503'))
        self.assertEqual(self.store.unfinished(key), 6)
        self.resume(lambda i, s: 503 if s == 1 else 200)
        paths = self.digest(key)['path_recovery']
        self.assertEqual(pairs(paths['recovered']), [(2, i) for i in (1, 2, 3)])
        self.assertEqual(paths['still_failing'][0]['last_pass_run'], 2)
        self.assertEqual(paths['still_failing'][0]['last_run'], 3)
        self.resume(lambda i, s: 200, 'succeeded')
        final = self.digest(key)['path_recovery']
        self.assertEqual(len(final['recovered']), 6)
        self.assertFalse(final['unconfirmed'] or final['still_failing'])
        self.assertEqual(final['recovered'][0]['last_pass_run'], 4)

    def test_settled_failure_is_excluded_and_auth_error_cannot_confirm_recovery(self):
        key = self.check()
        self.segment(lambda i, s: (503 if i else 502) if s == 1 else 200, 'paused')
        self.resume(lambda i, s: 200 if i != 3 else httpx.ProxyError('407 fixture'), 'succeeded')
        paths = self.digest(key)['path_recovery']
        self.assertEqual(pairs(paths['recovered']), [(1, 2), (1, 3)])
        self.assertEqual(pairs(paths['unconfirmed']), [(1, 4)])
        self.assertEqual(paths['unconfirmed'][0]['last_result'], 'inconclusive')

    def test_legacy_or_corrupt_positions_cannot_borrow_aggregate_pass(self):
        key = self.check()
        saved = self.segment(lambda i, s: 503, 'paused')
        del saved['interruption']['paths']
        del saved['interruption']['paths_digest']
        self.store.save_checkpoint(key, 'execution', saved, emit=False)
        final = self.resume(lambda i, s: 200, 'succeeded')
        result = self.digest(key)
        self.assertEqual(result['services'][0]['runs']['event'], 'recovery')
        self.assertEqual(result['path_recovery']['unavailable_runs'], [1])
        self.assertFalse(result['path_recovery']['recovered'])
        final['interruption']['paths'][0] = ['CCC', 'CCC']
        self.store.save_checkpoint(key, 'execution', final, emit=False)
        damaged = self.digest(key)['path_recovery']
        self.assertEqual(damaged['unavailable_runs'], [1, 2])
        self.assertFalse(damaged['recovered'])

    def test_local_outage_marks_only_the_request_that_was_dispatched(self):
        key = self.check()
        failure = httpx.ConnectError('no network')
        failure.__cause__ = OSError(errno.ENETDOWN, 'offline')
        self.segment(lambda i, s: failure, 'paused')
        self.assertEqual(self.calls, [(0, 1)])
        self.resume(lambda i, s: 200, 'succeeded')
        paths = self.digest(key)['path_recovery']
        self.assertEqual(pairs(paths['recovered']), [(1, 1)])
        self.assertEqual(paths['recovered'][0]['first_failure'], 'device_network')

    def test_success_in_another_job_is_never_a_follow_up(self):
        key = self.check()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'succeeded')
        first = self.store.checkpoint(key, 'execution')['state']
        current = self.check()
        self.segment(lambda i, s: 503, 'paused')
        # Even with identical inputs and windows, positions are bound to their own job.
        self.resume(lambda i, s: 200, 'succeeded')
        current_state = self.store.checkpoint(current, 'execution')['state']
        current_state['interruption'] = first['interruption']
        self.store.save_checkpoint(current, 'execution', current_state, emit=False)
        paths = self.digest(current, time.time() + 60)['path_recovery']
        self.assertEqual(paths['unavailable_runs'], [1, 2])
        self.assertFalse(paths['recovered'])

    def test_mixed_repeat_cannot_override_a_failure_with_one_pass(self):
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',2) WHERE id='fixture'")
        self.conn.commit()
        key = self.check(cap=60)
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 503 if i == 0 and s == 1 and self.calls.count((i, s)) == 2 else 200,
                    'succeeded')
        paths = self.digest(key)['path_recovery']
        self.assertEqual(pairs(paths['unconfirmed']), [(1, 1)])
        self.assertEqual(paths['unconfirmed'][0]['last_result'], 'inconclusive')
        self.assertEqual(len(paths['recovered']), 5)

    def test_rate_limit_blocks_continuation_without_implying_a_new_outage(self):
        key = self.check()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 429, 'partial')
        self.assertEqual(self.calls, [(0, 1)])
        report = self.digest(key)
        paths = report['path_recovery']
        self.assertEqual(report['finding'], 'rate_limit')
        self.assertFalse(paths['still_failing'] or paths['recovered'])
        self.assertEqual(paths['unconfirmed'][0]['last_result'], 'rate_limit')
        self.assertEqual(sum('last_run' in item for item in paths['unconfirmed']), 1)

    def test_retained_suffix_starts_with_its_own_first_failure(self):
        key = self.check(cap=50)
        start = time.time() + 1
        for index in range(21):
            with patch.object(time, 'time', return_value=start + 70 * index):
                if index:
                    self.store.resume(key)
                status = 503 if index < 2 else 502
                self.segment(lambda i, s: httpx.Response(status, headers={'Retry-After': '60'}), 'paused')
        with patch.object(time, 'time', return_value=start + 70 * 21):
            self.store.resume(key)
            self.segment(lambda i, s: 200, 'succeeded')
            result = self.digest(key)
        self.assertEqual(result['runs'], 20)
        self.assertEqual(result['path_recovery']['recovered'], [
            dict(item=1, service=1, first_failure='http_502', first_run=1,
                 last_run=20, last_result='passed', last_pass_run=20)])

    def test_incomplete_success_and_unreached_service_are_distinct(self):
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.attempts',2) WHERE id='fixture'")
        self.conn.commit()
        key = self.check(cap=13)
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'partial')
        report = self.digest(key)
        paths = report['path_recovery']
        self.assertEqual(self.calls, [(0, 1)])
        self.assertFalse(paths['recovered'] or paths['still_failing'])
        self.assertEqual(len(paths['unconfirmed']), 6)
        self.assertEqual(paths['unconfirmed'][0]['last_result'], 'inconclusive')
        self.assertNotIn('last_run', paths['unconfirmed'][3])


class Plan(unittest.TestCase):
    setUp = quick.ProtectedPlan.setUp
    client = quick.ProtectedPlan.client
    cli = quick.ProtectedPlan.cli
    start = quick.ProtectedPlan.start
    resume = quick.ProtectedPlan.resume

    def test_delay_then_repeated_refusal_only_on_the_original_path(self):
        self.answer = lambda i, s: httpx.Response(503, headers={'Retry-After': '60'})
        first = self.start('--max-requests', '7')
        prior = first['recovery']['path_recovery']
        self.assertEqual(pairs(prior['unconfirmed']), [(1, 1)])
        self.assertEqual(self.resume()['recovery']['path_recovery'], prior)
        self.assertFalse(self.calls)
        self.answer = lambda i, s: 504
        with patch.object(time, 'time', return_value=first['next_attempt_at'] + 10):
            done = self.resume()
            self.assertEqual(done['recovery']['status'], 'spent')
            paths = done['recovery']['path_recovery']
            self.assertEqual(pairs(paths['still_failing']), [(1, 1)])
            self.assertEqual(paths['still_failing'][0]['last_result'], 'http_504')
            self.assertEqual(self.resume()['recovery']['path_recovery'], paths)
            self.assertFalse(self.calls)
