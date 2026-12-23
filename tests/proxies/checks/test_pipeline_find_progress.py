"""Cumulative find-N progress with a pre-existing store and resumed runs."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_pipeline_support as support


class FindProgressTests(unittest.IsolatedAsyncioTestCase):
    async def test_seed_and_new_units_survive_pause_and_repeated_runs(self):
        endpoints = ['http://192.0.2.1:8080', 'http://192.0.2.1:8080',
                     'http://192.0.2.2:8080', 'http://192.0.2.2:3128',
                     'http://192.0.2.3:8080', 'http://192.0.2.4:8080']
        exits = ['198.51.100.1', '198.51.100.2', '198.51.100.3', '198.51.100.3', '198.51.100.4']
        for what, expected in [('endpoint', [8, 9, 10]), ('ip', [7, 8, 8, 9]), ('exit', [7, 8, 9])]:
            with self.subTest(what=what):
                seen = []

                def observe(result):
                    seen.append(pipe.progress().met)
                    if len(seen) == 2:
                        pipe.control.pause()

                pipe = pl.Pipeline(support.config(
                    [support.chunk_source('fixture', endpoints)], pl.Runners(basic=support.exit_runner(exits)),
                    find=pl.FindPolicy(expected[-1], what), initial_met=7,
                    initial_ips=frozenset({'192.0.2.1', '192.0.2.99'}),
                    initial_exit_ips=frozenset({'198.51.100.1'}),
                    budgets=pl.Budgets(max_inflight=1, max_stored_results=1), on_result=observe))
                self.assertEqual(pipe.progress().met, 7)
                paused = await pipe.run()
                self.assertEqual((paused.state, paused.find.met), ('paused', expected[1]))
                pipe.control.resume()
                resumed = await pipe.run()
                self.assertEqual((resumed.state, resumed.find.met), ('want_reached', expected[-1]))
                self.assertEqual(resumed.counters.passed_endpoints, len(expected))
                self.assertEqual(len(resumed.passed), 1)
                repeated = await pipe.run()
                self.assertEqual((repeated.find.met, repeated.metrics.measured), (expected[-1], 0))
                self.assertEqual(seen, expected)

    async def test_last_allowed_request_can_meet_the_goal_but_budget_still_stops_the_run(self):
        source = support.chunk_source('fixture', ['192.0.2.1:8080', '192.0.2.2:8080'])
        for what in pl.FIND_BY:
            with self.subTest(what=what):
                result = await pl.run_pipeline(support.config(
                    [source], pl.Runners(basic=support.recording_runner(exit_ip='198.51.100.1')),
                    find=pl.FindPolicy(4, what), initial_met=3,
                    budgets=pl.Budgets(max_inflight=1, max_requests=1)))
                self.assertEqual((result.state, result.counters.requests), ('budget', 1))
                self.assertEqual(result.find.met, 4)
                self.assertTrue(result.find.satisfied)

    async def test_record_avoids_set_differences_and_duplicate_ip_parsing(self):
        class NoDifference(set):
            def __sub__(self, other):
                raise AssertionError('progress must not copy the growing address set')

            difference = __sub__

        for what in ('ip', 'exit'):
            with self.subTest(what=what):
                pipe = pl.Pipeline(support.config([], pl.Runners(), find=pl.FindPolicy(5, what)))
                pipe._passed_ips = NoDifference()
                pipe._passed_exit_ips = NoDifference()
                observed = []

                async def emit(result):
                    observed.append(pipe.progress().met)

                with patch.object(pl, '_ip_of', wraps=pl._ip_of) as parse:
                    for address in ('192.0.2.1', 'node.invalid', '192.0.2.2'):
                        result = pl.ItemResult(endpoint=f'http://{address}:8080', state='done',
                                               ok=True, address=address, exit_ip='198.51.100.1')
                        await pipe._record(result, emit)
                    self.assertLessEqual(parse.call_count, 3)
                self.assertEqual(observed, [1, 1, 2] if what == 'ip' else [1, 1, 1])
