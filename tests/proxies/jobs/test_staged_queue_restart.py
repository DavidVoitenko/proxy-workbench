"""Restart a staged API run after committing a full first check batch."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, run_inputs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api import test_files247
from tests.support.offline_guard import offline_network


def interrupt_worker(home):
    """Exit before the first reply of the second batch, without graceful cleanup."""
    count = 0

    def probe(proxy, config):
        nonlocal count
        count += 1
        if count == 129:
            os._exit(79)
        return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'healthy')),
                                 trust_env=False)

    with patch.object(proxytool, 'proxy_client', probe), patch.object(
            proxytool, 'resolve_collect_sources', side_effect=AssertionError('unexpected feed')):
        jobrunner.JobRunner(home).run_pending()


@unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative staging')
class StagedQueueRestart(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.upload = test_files247.LocalFiles()
        self.addCleanup(self.upload.doCleanups)
        self.upload.setUp()
        self.case = self.upload.case

    def test_first_new_commit_after_crash_keeps_order_and_both_limits(self):
        case = self.case
        rows = [f'http://192.0.2.{i % 200 + 1}:{i // 200 + 10000}' for i in range(4800)]
        ids = [self.upload.stage(*rows[i:i + 1600]) for i in range(0, len(rows), 1600)]
        size = sum(len(row) + 1 for row in rows)
        job = case.submit(**dict(self.upload.run_body(*ids), max_seconds=120), check_as_collected=True,
                          collect_budget=dict(max_bytes=size), budget=dict(max_items=len(rows), max_requests=131))
        child = subprocess.run([sys.executable, '-B', '-c',
                                'import sys; from tests.proxies.jobs.test_staged_queue_restart import interrupt_worker; '
                                'interrupt_worker(sys.argv[1])', str(case.home)],
                               cwd=Path(__file__).resolve().parents[3], capture_output=True, text=True, timeout=60)
        self.guard.collect_children()
        self.assertEqual(child.returncode, 79, child.stderr)

        def observations():
            return dict(case.conn.execute('SELECT endpoint_id, id FROM observations WHERE job_id=?', (job,)))

        before = observations()
        self.assertEqual(set(before), {db.endpoint_id(row) for row in rows[:128]})
        self.assertEqual(case.store.checkpoint(job, 'collection')['state']['inputs_done'], len(ids))
        beat = case.store.checkpoint(job, 'heartbeat')['at']
        case.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        case.restart_api()
        self.upload.post(case.path + '/resume', 404, principal='peer')
        self.upload.post(case.path + '/resume', 200)
        visible = []

        def probe(proxy, config):
            async def answer(request):
                case.checks.append(proxy)
                if len(case.checks) == 2:
                    # Let the result consumer run while the second reply is outstanding.
                    for _ in range(10):
                        await asyncio.sleep(0)
                    visible.append((len(observations()), case.details()['progress']['finished']))
                return httpx.Response(200, content=b'healthy')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(proxytool, 'proxy_client', probe), patch.object(proxytool, 'SCAN_IDLE_COMMIT_S', 20), \
                patch.object(proxytool, '_local_address', side_effect=AssertionError('already parsed')), \
                patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
            result = case.execute('partial')
        self.assertEqual([call.args[1] for call in reads.call_args_list], ids)
        self.assertEqual(visible, [(129, 129)])
        self.assertEqual(case.checks, [f'http://192.0.2.{host}:10001' for host in (100, 101, 102)])
        self.assertEqual((result['requests'], result['checked'], result['pending']), (131, 131, len(rows) - 131))
        self.assertEqual(result['budget_remaining']['requests'], 0)
        self.assertEqual((result['collect']['raw_rows'], result['collect']['bytes']), (len(rows), size))
        self.assertEqual(result['collect']['budget_remaining']['bytes'], 0)
        after = observations()
        self.assertTrue(before.items() <= after.items())
        self.assertEqual(len(after), 131)
        self.assertEqual(case.conn.execute('SELECT count(*) FROM observations WHERE job_id=?', (job,)).fetchone()[0],
                         len(after))

    def pause_after_collection(self):
        case = self.case
        address = 'http://192.0.2.1:8080'
        identifier = self.upload.stage(address)
        case.submit(**self.upload.run_body(identifier), check_as_collected=True,
                    collect_budget=dict(max_bytes=len(address) + 1))
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        self.assertEqual(paused['collect']['inputs_done'], 1)
        case.conn.execute('DROP TRIGGER lose_seal')
        case.restart_api()
        self.upload.post(case.path + '/resume', 200)
        case.checks.clear()
        return case.home / 'run-inputs' / (identifier + '.txt')

    def test_spent_allowance_and_changed_rules_verify_once(self):
        self.pause_after_collection()
        (self.case.home / 'denylist.txt').write_text('http://192.0.2.1:8080\n')
        with patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
            result = self.case.execute('succeeded')
        self.assertEqual(reads.call_count, 1)
        self.assertEqual(result['collect']['state'], 'partial')
        self.assertEqual(result['collect']['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertFalse(self.case.checks)

    def test_completed_file_still_requires_private_permissions(self):
        path = self.pause_after_collection()
        path.chmod(0o600)
        self.case.execute('failed')
        self.assertFalse(self.case.checks)

    def test_completed_file_still_requires_reviewed_bytes(self):
        path = self.pause_after_collection()
        path.chmod(0o600)
        path.write_text('http://192.0.2.2:8080\n')
        path.chmod(0o400)
        self.case.execute('failed')
        self.assertFalse(self.case.checks)
