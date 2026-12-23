"""Private staged TXT should recover between commits even without a simultaneous scanner."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.jobs import run_inputs
from tests.proxies.checks import test_stream322 as streams


class CursorValidation(unittest.TestCase):
    def test_never_trust_a_position_outside_the_committed_totals(self):
        cursor = dict(index=2, offset=400, rows=12, digest='b' * 64)
        saved = dict(input_prefix=cursor, raw_rows=20, bytes=600)
        self.assertEqual(run_inputs.saved_prefix(saved, 2), cursor)
        for changes in (dict(index=True), dict(index=3), dict(offset=0), dict(offset=601),
                        dict(rows=-1), dict(rows=21), dict(rows=True), dict(digest='invalid')):
            self.assertEqual(run_inputs.saved_prefix(dict(saved, input_prefix=dict(cursor, **changes)), 2), {})
        del cursor['rows']
        self.assertEqual(run_inputs.saved_prefix(saved, 2), {})
        self.assertEqual(run_inputs.saved_prefix(saved, 2, staged=True), cursor)


@unittest.skipUnless(os.name == 'posix', 'uses POSIX staged-file fixture')
class Sequential(unittest.TestCase):
    setUp = streams.StagedResume.setUp
    submit = streams.StagedResume.submit
    saved = streams.StagedResume.saved
    resume = streams.StagedResume.resume

    def test_partial_read_or_unfinished_queue_still_has_a_shortfall(self):
        self.submit([streams.A, streams.B], check_as_collected=False,
                    budget=dict(max_requests=1))
        final = self.case.execute('partial')
        self.assertEqual((final['stop_reason'], final['checked'], final['pending']), ('E_LIMIT_BUDGET', 1, 1))
        self.assertEqual(final['collect']['inputs_done'], 1)

    def test_no_completion_when_the_collector_has_rejected_a_line(self):
        self.submit([streams.A, streams.B], check_as_collected=False,
                    collect_budget=dict(max_bytes=len(streams.A) + 1),
                    budget=dict(max_requests=1))
        final = self.case.execute('partial')
        self.assertEqual((final['collect']['inputs_done'], final['collect']['stop_reason']), (0, 'E_LIMIT_BUDGET'))
        self.assertEqual(self.case.checks, [streams.A])

    def test_crash_in_second_file_then_seal_and_check_only_after_eof(self):
        case = self.case
        chunks = [[streams.A, *map(streams.socks, range(10000, 22000))],
                  [*map(streams.socks, range(12000, 28000)), streams.B]]
        rows = [row for chunk in chunks for row in chunk]
        budget = sum(len(row) + 1 for row in rows)
        self.submit(*chunks, check_as_collected=False,
                    collect_budget=dict(max_items=len(set(rows)), max_bytes=budget),
                    budget=dict(max_items=2, max_requests=2))
        child = subprocess.run([sys.executable, '-B', '-c',
                                'import sys; from tests.proxies.checks.test_stream322 import worker; worker(*sys.argv[1:])',
                                str(case.home), case.job_id], cwd=Path(__file__).resolve().parents[3],
                               capture_output=True, text=True, timeout=60)
        self.guard.collect_children()
        self.assertEqual(child.returncode, 79, child.stderr)
        before = self.saved()
        self.assertEqual(before['input_prefix']['index'], 2)
        self.assertEqual(before['input_prefix']['rows'], before['raw_rows'] - len(chunks[0]))
        self.assertEqual(before['bytes'], sum(len(row) + 1 for row in rows[:before['raw_rows']]))
        self.assertEqual(case.store.items(case.job_id), [])
        beat = case.store.checkpoint(case.job_id, 'heartbeat')['at']
        case.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.resume()
        with patch.object(engine, '_local_address', wraps=engine._local_address) as parse:
            final = case.execute('succeeded')
        self.assertEqual([item.args[0].strip() for item in parse.call_args_list], rows[before['raw_rows']:])
        self.assertCountEqual(case.checks, [streams.A, streams.B])
        self.assertEqual(final['collect']['bytes'], budget)
        self.assertEqual(final['collect']['raw_rows'], len(rows))
        self.assertEqual(final['collect']['inputs_done'], 2)
        self.assertEqual(final['collect']['budget_remaining'], dict(items=0, bytes=0))
        self.assertNotIn('input_prefix', self.saved())
        self.assertNotIn('input_prefix', json.dumps(final))
