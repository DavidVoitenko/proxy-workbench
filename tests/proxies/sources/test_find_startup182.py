"""The offline personal reader should not initialize optional collection subsystems."""
import subprocess
import sys
import unittest
from pathlib import Path

from tests.proxies.results import test_cached_private159 as cached


class CachedCommand(unittest.TestCase):
    setUp = cached.CachedPrefix.setUp
    member = cached.CachedPrefix.member

    def test_isolated_command_returns_saved_rows_without_collector_or_scheduler(self):
        chosen = [self.member(12000 + n, 'DE', ttl=600) for n in range(5)]
        self.conn.commit()
        self.work.close()
        args = ['quick-find', '--data', str(self.home), '--cached-only',
                '--collection', self.group, '--profile', 'personal', '--profile-revision', '1',
                '--country', 'DE', '--want', '5']
        code = """
import sys
from proxy_workbench import __main__
result = __main__.main(sys.argv[1:])
unexpected = {'proxy_workbench.proxies.sources.assessment', 'proxy_workbench.proxies.history.orphans',
              'proxy_workbench.proxies.sources.desk', 'proxy_workbench.proxies.jobs.schedule'} & sys.modules.keys()
if unexpected:
    raise RuntimeError(sorted(unexpected))
sys.exit(result)
"""
        done = subprocess.run([sys.executable, '-B', '-c', code, *args], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parents[3], timeout=30)
        # The command reports its duration on stderr. Only stdout is the address list.
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn('Traceback', done.stderr)
        self.assertNotIn(self.group, done.stderr)
        self.assertNotIn('192.0.2.', done.stderr)
        self.assertEqual(done.stdout.splitlines(), chosen)

    def test_existing_tools_share_the_same_exceptions_and_parser(self):
        from proxy_workbench.base import local_arguments
        from proxy_workbench.proxies.results import quick_find
        from proxy_workbench.proxies.sources import assessment as source_assessment

        for name in ('_Parser', 'Refusal', '_local'):
            self.assertIs(getattr(quick_find, name), getattr(source_assessment, name))
            self.assertIs(getattr(quick_find, name), getattr(local_arguments, name))
        with self.assertRaisesRegex(source_assessment.Refusal, '^local_path_required$'):
            quick_find._local('https://local.invalid/PRIVATE')
