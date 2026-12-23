"""Stop on a complete, current private selection through the local CLI and Python API."""
import asyncio
from io import StringIO
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.jobs import test_readwatch213 as fixture
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


ONE = ('--matches', '--until-matches', '1')
TWO = ('--matches', '--until-matches', '2')


class UntilMatches(unittest.TestCase):
    setUp = fixture.PrivateWatch.setUp
    complete = fixture.PrivateWatch.complete
    cli = fixture.PrivateWatch.cli

    def follow(self, output, **options):
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY=OWNER):
            return asyncio.run(watch_jobs.watch_jobs([self.job], matches=True, output=output,
                               api_port=self.server.server_port, retries=0, **options))

    def test_one_request_while_running_and_no_ack(self):
        self.complete(FIRST)
        cursor = self.home / 'read.cursor'
        rows = self.cli(*ONE, '--max-requests', '1', '--resume', str(cursor))
        self.assertEqual([r['type'] for r in rows], ['matches'])
        self.assertEqual([r['proxy'] for r in rows[0]['items']], [FIRST])
        self.assertEqual((rows[0]['found'], rows[0]['missing'], rows[0]['reused']), (1, 0, 0))
        self.assertEqual(self.store.job(self.job).state, 'running')
        self.assertFalse(cursor.exists())
        self.store.finish(self.job)
        args = ('--format', 'jsonl', '--resume', str(cursor))
        events = self.cli(*args)
        self.assertEqual([r['type'] for r in events], ['check.result'])
        self.assertNotIn(FIRST, json.dumps(events))
        stamp = cursor.stat()
        self.assertEqual(self.cli(*args, *ONE), rows)
        self.assertEqual(cursor.stat().st_ino, stamp.st_ino)
        self.assertEqual(self.cli(*args), [])
        saved = json.loads(cursor.read_text())
        saved['cursors'][self.job] = apiv1.encode_cursor('results:' + self.job, 10**9)
        cursor.write_text(json.dumps(saved))
        self.assertEqual(self.cli(*args, *ONE, expected=2), [])
        self.assertEqual(json.loads(cursor.read_text()), saved)

    def test_waits_through_304_and_never_prints_partial_lists(self):
        self.complete(FIRST)

        def advance(n):
            if n == 2:
                self.complete(SECOND)

        rows = self.cli(*TWO, '--format', 'jsonl', '--max-requests', '3', after=advance)
        self.assertEqual([status for status, _, _ in self.polls], [200, 304, 200])
        self.assertEqual(len(rows), 1)
        self.assertEqual([r['proxy'] for r in rows[0]['items']], [FIRST, SECOND])

    def test_does_not_combine_snapshots_or_replay_on_denial(self):
        self.complete(FIRST)
        for key in ('limited', 'foreign'):
            self.assertEqual(self.cli(*ONE, key=key, expected=2), [])

        def advance(n):
            if n == 1:
                self.now += 600
                self.complete(SECOND)
                self.store.finish(self.job)

        with patch.object(watch_jobs, 'time') as clock:
            clock.time.side_effect = lambda: self.now
            self.assertEqual(self.cli(*TWO, expected=4, after=advance), [])
        self.assertEqual([status for status, _, _ in self.polls], [200, 200])

    def test_revocation_after_partial_result(self):
        self.complete(FIRST)
        self.assertEqual(self.cli(*TWO, expected=2, after=lambda n: self.keys.principals.pop(OWNER, None)), [])
        self.assertEqual([status for status, _, _ in self.polls], [200, 401])

    def test_terminal_shortfall_and_strict_remaining_lifetime(self):
        self.complete(FIRST, lifetime=150)
        self.complete(SECOND, lifetime=151)
        self.store.finish(self.job)
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now + 30
            rows = self.cli(*ONE, '--min-valid-seconds', '120')
            self.assertEqual([r['proxy'] for r in rows[0]['items']], [SECOND])
            self.assertEqual(self.cli(*TWO, '--min-valid-seconds', '120', expected=4), [])
            with self.assertRaisesRegex(watch_jobs.WatchError, '^match_shortfall$'):
                self.follow(StringIO(), until_matches=1, min_valid_seconds=121)

    def test_python_reselects_after_expiry_during_serialization(self):
        self.complete(FIRST, lifetime=10)
        self.complete(SECOND)
        out = StringIO()
        encode = watch_jobs._line

        def delay(row):
            line = encode(row)
            clock.time.return_value = self.now + 10
            return line

        with patch.object(watch_jobs, 'time') as clock, patch.object(watch_jobs, '_line', delay):
            clock.time.return_value = self.now
            answer = self.follow(out, until_matches=1, max_requests=1)
        self.assertEqual(answer, json.loads(out.getvalue()))
        self.assertEqual([r['proxy'] for r in answer['items']], [SECOND])

    def test_slow_or_failed_flush_cannot_return_success(self):
        self.complete(FIRST)
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now
            out = StringIO()
            out.flush = lambda: setattr(clock.time, 'return_value', self.now + 600)
            with self.assertRaisesRegex(watch_jobs.WatchError, '^matches_expired$'):
                self.follow(out, until_matches=1)
        out = StringIO()
        out.close()
        with self.assertRaisesRegex(watch_jobs.WatchError, '^output_failed$'):
            self.follow(out, until_matches=1)

    def test_request_byte_and_time_limits_have_no_partial_output(self):
        self.complete(FIRST)
        for limit in ('--max-requests', '--max-bytes', '--max-seconds'):
            self.assertEqual(self.cli(*TWO, limit, '1', expected=3), [])

    def test_deadline_during_synchronous_encoding_prevents_output(self):
        self.complete(FIRST)
        encode = watch_jobs._line

        def delay(row):
            time.sleep(1.05)
            return encode(row)

        with patch.object(watch_jobs, '_line', delay):
            self.assertEqual(self.cli(*ONE, '--max-seconds', '1', expected=3), [])

    def test_opt_in_and_ranges_before_reading(self):
        for args in (('--until-matches', '1'), ('--min-valid-seconds', '0'),
                     (*ONE, '--job', 'job-other'), (*ONE, '--min-valid-seconds', '86401'),
                     (*ONE, '--min-valid-seconds', '-1'), ('--matches', '--until-matches', '0'),
                     ('--matches', '--until-matches', '1001')):
            self.assertEqual(self.cli(*args, expected=2), [])
            self.assertEqual(self.polls, [])
        for options in (dict(until_matches=True), dict(until_matches=1, min_valid_seconds=False)):
            with self.assertRaisesRegex(watch_jobs.WatchError, '^invalid_limit$'):
                self.follow(StringIO(), **options)
        self.assertEqual(self.cli('--matches', '--until-matches', '3', expected=2), [])
        self.assertEqual(len(self.polls), 1)
