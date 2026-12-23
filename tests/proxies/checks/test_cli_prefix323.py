"""A stopped streaming CLI import preserves exactly the complete committed lines."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.checks import engine
from tests.proxies.checks import test_cli_resume_collection as base
from tests.support.offline_guard import offline_network


def stop(home, options):
    args = ['run', '--data', home, '--url', 'https://service.invalid/health',
            '--attempts', '1', '--workers', '1', '--prefilter', '0', '--rate', '0', '--recheck',
            '--stop-file', str(Path(home) / 'stop'), '--progress-file', str(Path(home) / 'progress.json'),
            *options]
    original = engine._local_address

    def parse(line):
        if line.startswith('# stop here'):
            os._exit(79)
        return original(line)

    with offline_network(), patch.object(engine, '_local_address', parse), patch.object(
            engine, 'proxy_client', side_effect=AssertionError('unexpected network')):
        __main__.main(args)


class InputPrefix(unittest.TestCase):
    def setUp(self):
        self.case = base.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.enterContext(patch.object(engine, 'resolve_collect_sources', return_value=[]))
        self.path = self.case.home / 'private-list.txt'
        self.options = ['--input', str(self.path), '--no-sources', '--allow-private-endpoints',
                        '--check-as-collected']

    def checkpoint(self):
        return json.loads(self.case.conn.execute(
            "SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()[0])

    def interrupt(self, ending, *, exact=True, rows=127):
        self.prefix = ('\ufeff# проверка' + ending + (base.A + ' # comment' + ending) * rows).encode()
        self.tail = ('# stop here\n' + base.B + '\n').encode()
        data = self.prefix + self.tail
        self.path.write_bytes(data)
        if exact:
            self.options.extend(['--collect-max-bytes', str(len(data))])
        child = subprocess.run([sys.executable, '-B', '-c',
            'import sys; from tests.proxies.checks.test_cli_prefix323 import stop; stop(sys.argv[1], sys.argv[2:])',
            str(self.case.home), *self.options], cwd=Path(__file__).resolve().parents[3],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 79, child.stderr)
        state = self.checkpoint()
        self.assertEqual(state['input_prefix']['rows'], rows)
        self.assertEqual(state['input_prefix']['offset'], len(self.prefix))
        self.assertEqual(state['bytes'], len(self.prefix))
        self.assertNotIn('private-list', json.dumps(state))

    def test_exact_budget_across_process_exit_with_crlf_and_bom(self):
        self.interrupt('\r\n')
        with patch.object(engine, '_local_address', wraps=engine._local_address) as parse:
            self.case.cli(*self.options)
        self.assertEqual(parse.call_count, 2)
        self.assertCountEqual(self.case.hits, [base.A, base.B])
        state = self.checkpoint()
        self.assertNotIn('input_prefix', state)
        self.assertEqual((state['bytes'], state['raw_rows'], state['added']),
                         (len(self.prefix + self.tail), 128, 2))
        report = json.loads((self.case.home / 'sources-report.json').read_bytes())
        self.assertEqual(report['sources'][0]['resumed_bytes'], len(self.prefix))
        self.assertEqual(report['budget']['bytes'], len(self.tail))

    def test_sequential_run_restarts_without_recharging_the_prefix(self):
        self.options.remove('--check-as-collected')
        self.interrupt('\n', rows=1023)
        with patch.object(engine, '_local_address', wraps=engine._local_address) as parse:
            self.case.cli(*self.options)
        self.assertEqual(parse.call_count, 2)
        self.assertCountEqual(self.case.hits, [base.A, base.B])
        self.assertEqual(self.checkpoint()['raw_rows'], 1024)
        self.assertNotIn('input_prefix', self.checkpoint())
        report = json.loads((self.case.home / 'sources-report.json').read_bytes())
        self.assertEqual(report['sources'][0]['resumed_rows'], 1023)
        self.assertFalse(report['budget_exhausted'])

    def test_cr_to_crlf_change_does_not_skip_a_partial_line(self):
        self.interrupt('\r', exact=False)
        self.path.write_bytes(self.prefix + b'\n' + self.tail)
        with patch.object(engine, '_local_address', wraps=engine._local_address) as parse:
            self.case.cli(*self.options)
        self.assertEqual(parse.call_count, 130)
        self.assertCountEqual(self.case.hits, [base.A, base.B])
        self.assertEqual(self.checkpoint()['bytes'], 2 * len(self.prefix) + 1 + len(self.tail))

    def test_changed_prefix_reparsed_even_if_size_and_timestamp_match(self):
        self.interrupt('\n', exact=False)
        old = self.path.stat()
        self.path.write_bytes(self.prefix.replace(base.A.encode(), base.C.encode()) + self.tail)
        os.utime(self.path, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.case.cli(*self.options)
        self.assertCountEqual(self.case.hits, [base.A, base.B, base.C])
        self.assertEqual(self.checkpoint()['bytes'], 2 * len(self.prefix) + len(self.tail))

    def test_suffix_can_change_and_starts_after_a_bare_cr(self):
        self.interrupt('\r', exact=False)
        self.path.write_bytes(self.prefix + self.tail.replace(base.B.encode(), base.C.encode()))
        self.case.cli(*self.options)
        self.assertCountEqual(self.case.hits, [base.A, base.C])
        self.assertEqual(self.checkpoint()['bytes'], len(self.prefix + self.tail))

    def test_resume_cannot_reset_per_file_candidate_limit(self):
        self.options.extend(['--source-max-candidates', '127'])
        self.interrupt('\n', exact=False)
        cursor = self.checkpoint()['input_prefix']
        with self.assertRaises(engine.SourceFetchError) as caught:
            asyncio.run(engine.collect(self.case.conn, [], [self.path], allow_private_endpoints=True,
                                       max_source_candidates=127, _completed_inputs={}, _input_prefix=cursor))
        self.assertEqual(caught.exception.code, 'SOURCE_CANDIDATE_LIMIT')
