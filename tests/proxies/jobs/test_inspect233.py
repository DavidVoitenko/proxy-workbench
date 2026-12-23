"""Read-only CLI inspection of interrupted private match waits."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.jobs import test_fresh226 as single
from tests.web.api import test_groups232 as group


class InspectCLI(unittest.TestCase):
    def inspect(self, *extra, error=None, now=None):
        out, err = StringIO(), StringIO()
        with (patch.dict(os.environ), patch.object(watch_jobs, 'time') as clock,
              patch.object(watch_jobs.httpx, 'AsyncClient', side_effect=AssertionError),
              patch.object(watch_jobs.hmac, 'digest', side_effect=AssertionError),
              redirect_stdout(out), redirect_stderr(err)):
            os.environ.pop('PROXY_WORKBENCH_KEY', None)
            clock.time.return_value = 1_900_000_000 if now is None else now
            code = __main__.main(['watch-jobs', '--inspect-matches', str(self.path), *extra])
        self.assertNotIn(str(self.path), out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertEqual(out.getvalue(), '')
            return
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        return json.loads(out.getvalue())


class InspectSingle(InspectCLI):
    setUp = single.RestartWait.setUp
    complete = single.RestartWait.complete
    cli = single.RestartWait.cli

    def test_real_interruption_inspect_and_resume(self):
        saved = single.RestartWait.pause(self)
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        report = self.inspect(now=saved['deadline'] - 12.25)
        self.assertEqual(before, (self.path.read_bytes(), self.path.stat().st_mtime_ns))
        self.assertEqual(report['type'], 'matches.checkpoint')
        self.assertEqual((report['mode'], report['job_count'], report['bound']), ('matches', 1, True))
        self.assertFalse(report['authenticated'])
        self.assertEqual(report['blockers'], [])
        self.assertEqual(report['remaining_seconds'], 13)
        self.assertEqual(report['remaining_requests'], 1)
        self.assertEqual(report['remaining_bytes'], saved['budget'])
        self.assertEqual(report['remaining_retries'], 0)
        self.assertIn('same_key', report['resume_requires'])
        for token in (self.job, single.FIRST, single.OWNER, saved['mac'], saved['scope'], str(saved['updated'])):
            self.assertNotIn(token, json.dumps(report))
        self.complete(single.SECOND)
        single.timings(self.conn, [(3, single.SECOND)])
        self.assertEqual(self.cli()['found'], 2)
        self.assertIn('checkpoint_closed', self.inspect(now=saved['deadline'])['blockers'])


class InspectGroup(InspectCLI):
    setUp = group.GroupRestart.setUp
    another = group.GroupRestart.another
    complete = group.GroupRestart.complete
    done = group.GroupRestart.done
    watch = group.GroupRestart.watch
    cli = group.GroupRestart.cli

    def test_real_group_remains_authenticated_only_on_resume(self):
        saved = group.GroupRestart.pause(self)
        report = self.inspect(now=saved['updated'])
        self.assertEqual((report['mode'], report['job_count'], report['bound']), ('snapshot-matches', 2, True))
        self.assertFalse(report['refilled'])
        self.assertIn('same_ordered_jobs', report['resume_requires'])
        for token in (*self.ids, saved['mac'], saved['scope'], 'as_of', 'seq'):
            self.assertNotIn(token, json.dumps(report))
        self.path.write_text(json.dumps(dict(saved, budget=123)))
        self.assertFalse(self.inspect(now=saved['updated'])['authenticated'])
        self.cli(*self.resume, expected=2)
        self.assertEqual(self.error, 'checkpoint_mismatch')


class InspectLocal(InspectCLI):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'private.wait'
        self.state = dict(schema='workbench-match-group-wait/1', mac='a' * 64, scope=None,
                          seq=[], as_of=0, refilled=False, updated=1_899_999_990, deadline=1_900_000_030,
                          requests=4, budget=30000, retries=0, retry_at=1_900_000_005, delay=2, closed=False)

    def save(self, **changes):
        self.path.write_text(json.dumps(dict(self.state, **changes)))
        self.path.chmod(0o600)

    def test_before_first_reply_and_during_final_retry(self):
        self.save()
        report = self.inspect()
        self.assertEqual(report['blockers'], [])
        self.assertFalse(report['bound'])
        self.assertIsNone(report['job_count'])
        self.assertEqual(report['retry_after_seconds'], 5)
        self.assertEqual(report['remaining_seconds'], 30)
        self.assertEqual(report['remaining_retries'], 0)
        self.assertEqual(list(self.home.iterdir()), [self.path])
        self.save(retry_at=self.state['deadline'])
        self.assertEqual(self.inspect()['blockers'], ['retry_at_deadline'])

    def test_all_local_blockers_and_no_absolute_times_on_rollback(self):
        self.save(closed=True, requests=0, budget=0)
        report = self.inspect(now=self.state['deadline'])
        self.assertEqual(report['remaining_seconds'], 0)
        self.assertEqual(report['blockers'], ['checkpoint_closed', 'time_limit', 'request_limit', 'byte_limit'])
        self.save()
        report = self.inspect(now=self.state['updated'] - 1)
        self.assertEqual(report['blockers'], ['clock_rollback'])
        self.assertIsNone(report['remaining_seconds'])
        self.assertIsNone(report['retry_after_seconds'])

    def test_untrusted_fields_never_reach_output(self):
        for changes in (dict(schema='workbench-result-cursors/1'), dict(mac='foreign'),
                        dict(scope='x' * 64), dict(seq=[True], scope='b' * 64),
                        dict(seq=[0] * 51, scope='b' * 64), dict(refilled=True), dict(as_of=-1),
                        dict(requests=True), dict(retries=11), dict(budget=-1), dict(delay=0),
                        dict(updated=float('nan')), dict(deadline=float('inf')), dict(retry_at=-1),
                        dict(closed='false'), dict(items=['http://192.0.2.1'])):
            with self.subTest(changes=changes):
                self.save(**changes)
                self.inspect(error='invalid_checkpoint')
        for raw in (b'{"key":1,"key":2}', b'\xff', b'x' * 32769):
            self.path.write_bytes(raw)
            self.inspect(error='invalid_resume')

    def test_exclusive_invocation_and_private_files(self):
        for extra in (('--job', 'private'), ('--matches',), ('--format', 'summary'),
                      ('--resume-matches', 'other'), ('--inspect-matches', 'other'), ('--api-port', '8765')):
            self.inspect(*extra, error='invalid_arguments')
        self.inspect(error='checkpoint_missing')
        self.assertEqual(list(self.home.iterdir()), [])
        self.save()
        with maintenance.exclusive_lock(self.home / 'private.wait.lock'):
            self.inspect(error='resume_unavailable')
        if os.name != 'nt':
            self.path.chmod(0o644)
            self.inspect(error='invalid_resume')
            self.path.chmod(0o600)
            self.path.rename(self.home / 'other')
            self.path.symlink_to(self.home / 'other')
            self.inspect(error='invalid_resume')
