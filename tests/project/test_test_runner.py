"""CI runner, network isolation and unittest fixture lifecycle."""
import asyncio
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import re
import socket
import sys
import types
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    'workbench_test_runner', Path(__file__).resolve().parents[2] / 'packaging' / 'run_tests.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test


class RunnerSocketTests(unittest.TestCase):
    def test_only_asyncio_wakeup_pair_can_connect_under_network_guards(self):
        pair = socket.socketpair
        method = asyncio.SelectorEventLoop._make_self_pipe
        with runner.windows_self_pipe(), \
                patch.object(socket.socket, 'connect', side_effect=AssertionError('connect')) as connect, \
                patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('connect_ex')) as connect_ex, \
                patch.object(socket, 'getaddrinfo', side_effect=AssertionError('DNS')) as dns:
            async def check():
                loop = asyncio.get_running_loop()
                if hasattr(socket, '_fallback_socketpair') or sys.platform == 'win32':
                    self.assertEqual(loop._csock.getpeername()[0], '127.0.0.1')
                self.assertIs(socket.socketpair, pair)
                for guard in (connect, connect_ex, dns):
                    guard.assert_not_called()
                with socket.socket() as client:
                    with self.assertRaisesRegex(AssertionError, 'connect'):
                        client.connect(('127.0.0.1', 12345))
                    with self.assertRaisesRegex(AssertionError, 'connect_ex'):
                        client.connect_ex(('127.0.0.1', 12345))
                with self.assertRaisesRegex(AssertionError, 'DNS'):
                    socket.getaddrinfo('service.invalid', 80)

            asyncio.run(check())
            for guard in (connect, connect_ex, dns):
                guard.assert_called_once()
        self.assertIs(asyncio.SelectorEventLoop._make_self_pipe, method)


class RunnerShardingTests(unittest.TestCase):
    def fixture_suite(self):
        # FunctionTestCase IDs are the unique function names; no fixture test is
        # discovered as an actual repository test.
        tests = []
        for index in range(30):
            def scenario():
                pass
            scenario.__name__ = f'scenario_{index:02d}'
            tests.append(unittest.FunctionTestCase(scenario))
        return unittest.TestSuite([unittest.TestSuite(tests[:15]), unittest.TestSuite(tests[15:])])

    def test_default_runs_the_entire_original_suite(self):
        suite = self.fixture_suite()
        self.assertIs(runner.shard_suite(suite), suite)
        self.assertEqual(suite.countTestCases(), 30)

    def test_browser_workflows_require_all_selected_actions(self):
        names = runner.DESKTOP_WORKFLOWS
        self.assertTrue(names)
        self.assertEqual(len(names), len(set(names)))
        self.assertIn('packaging/run_tests.py --desktop-workflows',
                      (Path(__file__).resolve().parents[2] / '.github/workflows/ci.yml').read_text(encoding='utf-8'))
        self.assertEqual([case.id() for case in cases(unittest.defaultTestLoader.loadTestsFromNames(names))],
                         list(names))
        with patch.dict(os.environ, PROXY_WORKBENCH_TEST_CHROME='0'), \
                patch.object(runner, 'DESKTOP_WORKFLOWS', ('local.case',)), \
                patch.object(unittest.defaultTestLoader, 'loadTestsFromNames') as load, \
                patch.object(runner.sys, 'stderr', io.StringIO()):
            def scenario():
                self.assertEqual(os.environ['PROXY_WORKBENCH_TEST_CHROME'], '1')

            def skipped():
                self.skipTest('browser unavailable')

            for case, expected in ((scenario, 0), (skipped, 1)):
                load.return_value = unittest.TestSuite([unittest.FunctionTestCase(case)])
                self.assertEqual(runner.main(['--desktop-workflows']), expected)
                self.assertEqual(os.environ['PROXY_WORKBENCH_TEST_CHROME'], '0')
            with self.assertRaises(SystemExit):
                runner.main(['--desktop-workflows', '--shard-count', '2'])

    def test_shards_are_disjoint_and_cover_every_test_once(self):
        suite = self.fixture_suite()
        expected = {test.id() for test in cases(suite)}
        shards = [{test.id() for test in cases(runner.shard_suite(suite, index, 3))}
                  for index in range(3)]
        self.assertEqual(set.union(*shards), expected)
        self.assertEqual(sum(map(len, shards)), len(expected))
        for index, shard in enumerate(shards):
            self.assertTrue(shard)
            self.assertEqual(shard, {test.id() for test in cases(
                runner.shard_suite(self.fixture_suite(), index, 3))})

    def test_workers_cover_exactly_the_parent_shard_and_propagate_failures(self):
        for count, workers in [(1, 8), (3, 3), (3, 4)]:
            parts = [runner.worker_shards(i, count, workers) for i in range(count)]
            self.assertEqual(sorted(sum(parts, [])), [(i, count * workers) for i in range(count * workers)])
            for index, group in enumerate(parts):
                self.assertTrue(all(i % count == index for i, _ in group))
        with patch.object(runner.subprocess, 'run', side_effect=[
                types.SimpleNamespace(returncode=1), types.SimpleNamespace(returncode=0)]) as run:
            self.assertEqual(runner.main(['--workers', '2']), 1)
            self.assertEqual(run.call_count, 2)
            roots = {call.kwargs['env']['TMPDIR'] for call in run.call_args_list}
            self.assertEqual(len(roots), 2)
            self.assertEqual([call.args[0][-2:] for call in run.call_args_list], [['--minutes', '48']] * 2)

    def test_a_test_that_lost_its_time_beside_others_has_to_pass_alone(self):
        def ends(first, alone, names='tests.a.One'):
            calls = []

            def run(command, **options):
                calls.append(command)
                if '--only' in command:
                    return types.SimpleNamespace(returncode=alone)
                worse = first and command[command.index('--shard-index') + 1] == '0'
                if worse and names:
                    Path(command[command.index('--tell') + 1]).write_text(names, encoding='utf-8')
                return types.SimpleNamespace(returncode=int(worse))
            with patch.object(runner.subprocess, 'run', run), redirect_stdout(io.StringIO()) as output:
                return runner.main(['--workers', '2']), [c for c in calls if '--only' in c], output.getvalue()
        code, alone, text = ends(1, 0)
        self.assertEqual((code, len(alone)), (0, 1))
        self.assertIn('tests.a.One', alone[0])
        self.assertIn('::warning title=Passed only alone::tests.a.One', text)       # It stays in sight.
        self.assertEqual(ends(1, 1)[0], 1)                                          # A real fault fails there too.
        self.assertEqual(ends(1, 0, '')[:2], (1, []))                               # Nobody knows what has failed.
        self.assertEqual(ends(1, 0, ' '.join(f'tests.a.C{n}' for n in range(5)))[:2], (1, []))
        self.assertEqual(ends(0, 1)[:2], (0, []))

    def test_a_worker_that_hangs_ends_before_the_job_and_shows_where(self):
        suite = unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])
        with patch.object(runner.unittest.defaultTestLoader, 'discover', return_value=suite), \
                patch.object(runner, 'faulthandler') as later, patch.object(runner, 'offline_network', nullcontext), \
                patch.object(runner, 'shard_suite', return_value=suite), redirect_stderr(io.StringIO()), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(['--shard-count', '2', '--minutes', '7']), 0)
        later.dump_traceback_later.assert_called_once_with(420, exit=True)
        minutes = re.search(r'local-mock-unit-tests:.*?timeout-minutes: (\d+)', (
            Path(runner.__file__).resolve().parents[1] / '.github/workflows/ci.yml').read_text(encoding='utf-8'), re.S)[1]
        self.assertGreater(int(minutes), 48 + 5)

    def test_invalid_shard_arguments_are_refused(self):
        for index, count in [(-1, 3), (3, 3), (0, 0), (0, -1)]:
            with self.subTest(index=index, count=count), self.assertRaises(ValueError):
                runner.shard_suite(self.fixture_suite(), index, count)

    def test_selected_tests_keep_module_and_class_fixture_hooks(self):
        events = []
        module = types.ModuleType('_runner_fixture_hooks')
        module.setUpModule = lambda: events.append('module setup')
        module.tearDownModule = lambda: events.append('module teardown')
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__)

        class Scenario(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                events.append('class setup')

            @classmethod
            def tearDownClass(cls):
                events.append('class teardown')

            def test_one(self):
                events.append('test one')

            def test_two(self):
                events.append('test two')

        Scenario.__module__ = module.__name__
        whole = unittest.defaultTestLoader.loadTestsFromTestCase(Scenario)
        selected = next(suite for index in range(3)
                        if (suite := runner.shard_suite(whole, index, 3)).countTestCases())
        selected_count = selected.countTestCases()
        self.assertEqual(selected_count, whole.countTestCases(),
                         'a shared end-to-end class must run together')
        result = unittest.TextTestRunner(stream=io.StringIO()).run(selected)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(events[:2], ['module setup', 'class setup'])
        self.assertEqual(events[-2:], ['class teardown', 'module teardown'])
        self.assertEqual(len(events), selected_count + 4)


if __name__ == '__main__':
    unittest.main()
