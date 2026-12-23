"""Crash a disposable CLI child after a durable feed, then resume via the CLI."""
from pathlib import Path
import subprocess
import sys
import unittest

from tests.proxies.checks import test_cli_resume_collection as fixture
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner


_CHILD = r"""
import asyncio, os, sys
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch
from tests.proxies.checks import test_cli_resume_collection as f

folder = Path(sys.argv[1])
case = f.ResumeCollection()
case.setUp()
case.home = folder
case.stop = folder/'stop'
case.progress = folder/'progress.json'

if sys.argv[2:3] == ['report']:
    atomic = f.p.atomic

    def stop(path, content):
        if Path(path).name == 'sources-report.json':
            if sys.argv[3] == 'after':
                atomic(path, content)
            os._exit(74)
        return atomic(path, content)

    with patch.object(f.p, 'atomic', stop):
        case.cli(*sys.argv[4:], wait_for=f.A)
    raise RuntimeError('No report written')

@asynccontextmanager
async def feed(client, url, *args, **kwargs):
    if url == f.SLOW:
        # Use a second connection: observing this checkpoint must require
        # a committed batch. Never call normal cleanup in the crash branch.
        import sqlite3
        with sqlite3.connect(folder/f.db.DB_FILENAME, timeout=1) as conn:
            for _ in range(600):
                if (conn.execute("SELECT COUNT(*) FROM membership").fetchone()[0] == 1
                        and conn.execute("SELECT 1 FROM checkpoint WHERE name='collection'").fetchone()):
                    os._exit(73)
                await asyncio.sleep(.01)
        raise RuntimeError('No durable checkpoint before second source')
    async with case.feed(client, url, *args, **kwargs) as response:
        yield response

with patch.object(f.p, '_source_stream', feed):
    case.cli(*sys.argv[2:])
"""


class UncleanExit(unittest.TestCase):
    def test_api_cannot_resume_a_cli_batch_with_an_empty_execution_budget(self):
        case = fixture.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        options = ('--max-requests','2')
        case.cli(*options, interrupt=fixture.B)
        job_id, = case.conn.execute("SELECT id FROM job WHERE state='paused'").fetchone()
        app = gui.App(case.home)
        self.addCleanup(app.close)
        self.assertTrue(app.jobs_view()['jobs'][0]['cli_owned'])
        service = apiv1.ApiV1(api.WorkbenchService(case.home), FakeKeys([ADMIN]))
        for action in ('resume', 'retry'):
            reply = service.handle(apiv1.Request(
                'POST', f'/v1/jobs/{job_id}/{action}', body=b'{}',
                headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                         'Idempotency-Key': 'protected-' + action, 'Authorization': 'Bearer ' + ADMIN.key_id}))
            self.assertEqual(reply.status_code,409,reply.json())
            self.assertIn('E_CONFLICT_REVISION',str(reply.json()))
            with self.assertRaisesRegex(ValueError, 'run'):
                app.job_action(dict(id=job_id, action=action))
        with fixture.p.Workbench(case.home, conn=case.conn) as wb:
            self.assertEqual(wb.jobs().job(job_id).state,'paused')
            # Simulate the queued state left behind by an older client.
            wb.jobs().resume(job_id)
        case.hits.clear()
        case.feeds.clear()
        result, = jobrunner.JobRunner(case.home).run_pending()
        self.assertEqual((result['state'],result['reason']),('paused','cli_run'))
        self.assertFalse(case.hits or case.feeds)
        restored = case.cli(*options)
        self.assertEqual((restored['requests'],restored['pending']), (2,1))
        self.assertEqual(restored['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertFalse(case.hits or case.feeds)

    def exercise(self, *options):
        case = fixture.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        child = subprocess.run([sys.executable, '-c', _CHILD, str(case.home), *options],
                               cwd=Path(__file__).resolve().parents[3], timeout=18,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(child.returncode, 73, child.stderr[-750:])
        self.assertEqual(case.conn.execute("SELECT count(*) FROM membership").fetchone()[0], 1)
        marked = case.conn.execute("SELECT count(*) FROM checkpoint WHERE name='cli_resume'").fetchone()[0]
        self.assertEqual(marked, 1)
        case.cli(*options)
        self.assertEqual(case.feeds, [fixture.SLOW])
        self.assertIn(fixture.B, case.hits)
        self.assertEqual(case.conn.execute("SELECT count(*) FROM results").fetchone()[0], 2)
        self.assertEqual(case.conn.execute("SELECT count(*) FROM checkpoint WHERE name='cli_resume'").fetchone()[0], 0)
        self.assertEqual(case.conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_killed_on_either_side_of_report_publication(self):
        for phase in ('before', 'after'):
            with self.subTest(phase=phase):
                case = fixture.ResumeCollection()
                case.setUp()
                try:
                    options = ('--check-as-collected', '--collect-max-requests', '5', '--max-requests', '5')
                    child = subprocess.run([sys.executable, '-c', _CHILD, str(case.home), 'report', phase, *options],
                                           cwd=Path(__file__).resolve().parents[3], timeout=20, capture_output=True)
                    self.assertEqual(child.returncode, 74, child.stderr[-750:])
                    report = case.home / 'sources-report.json'
                    self.assertEqual(report.exists(), phase == 'after')
                    self.assertEqual(case.conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 2)
                    self.assertEqual(case.conn.execute(
                        "SELECT COUNT(*) FROM checkpoint WHERE name='cli_resume'").fetchone()[0], 1)
                    result = case.cli(*options)
                    self.assertEqual((case.feeds, case.hits), ([], []))
                    self.assertEqual((result['checked'], result['requests'], result['pending']), (2, 2, 0))
                    self.assertTrue(report.is_file())
                    self.assertEqual(case.conn.execute(
                        "SELECT COUNT(*) FROM checkpoint WHERE name='cli_resume'").fetchone()[0], 0)
                finally:
                    case.doCleanups()

    def test_collection_recovers_only_unfinished_list(self):
        self.exercise()

    def test_overlapping_run_recovers_only_unfinished_list(self):
        self.exercise('--check-as-collected')
