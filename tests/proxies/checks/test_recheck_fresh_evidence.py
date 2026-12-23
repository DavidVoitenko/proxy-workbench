"""One endpoint, successive tracked scans, only the latest evidence in the live result."""
import asyncio
from contextlib import closing
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, tracked_job
from tests.support.workbench_support import add_candidate, store_profile


PROXY = 'http://192.0.2.7:8080'
OLD_EXIT = '198.51.100.11'
NEW_EXIT = '203.0.113.12'
CONFIG = {'targets': [{'url': 'https://service.invalid/'}], 'attempts': 1,
          'anonymity': {'judge_url': 'https://judge.invalid/'},
          'speedtest': {'url': 'https://speed.invalid/', 'max_bytes': 100000}}


def success(**extra):
    sample = dict(target=0, attempt=1, ok=True, status=200, ms=17, bytes=42)
    return dict(p.summarize(PROXY, [sample], CONFIG), **extra)


def with_evidence():
    return success(exit_ip=OLD_EXIT, exit_country='NL', anonymity=dict(level='elite', exit_ip=OLD_EXIT),
                   speed=dict(state='ok', mbps=27, bytes=90000), reputation=dict(status='clean'),
                   evidence='transfer_ok', is_working=True, capabilities=['speed', 'exit_ip'],
                   probe_targets=[dict(ok=True, status=200, attempts=1)])


class RecheckFreshEvidence(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.endpoint = add_candidate(self.conn, PROXY)
        store_profile(self.conn, PROFILE, CONFIG)
        self.conn.commit()
        self.start = time.time() - 60
        self.observations = {}
        for obj, name in ((socket.socket, 'connect'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)

    def scan(self, verdict, **options):
        job = tracked_job(self.conn, [PROXY])
        store, job_id = job['job_store'], job['job_id']
        now = self.start + len(self.observations)
        probe = AsyncMock(return_value=dict(verdict, proxy=PROXY, checked_at=now))
        state = {}
        asyncio.run(p.scan(self.conn, CONFIG, profile_id=PROFILE, workers=1, rate=0, progress=False,
                           probe=probe, recheck=True, count_what='exit', want=2, run_state=state,
                           **options, **job))
        self.assertEqual((state['checked'], state['pending']), (1, 0), state)
        self.assertEqual(store.finish(job_id).state, 'succeeded')
        item = store.item(job_id, self.endpoint)
        # Each completed job must pin the result and the exact observation from that run.
        record = self.conn.execute(
            'SELECT r.payload, o.verdict, r.error_code, r.error_stage, o.error_code, o.error_stage '
            'FROM results r JOIN observations o '
            'ON o.id=r.observation_id AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id '
            'WHERE r.job_id=? AND r.endpoint_id=? AND r.observation_id=?',
            (job_id, self.endpoint, item.observation_id)).fetchone()
        self.assertIsNotNone(record)
        row = json.loads(record[0])
        self.assertEqual(row, json.loads(record[1]))
        self.assertEqual(tuple(record[2:]), (row.get('error_code'), row.get('error_stage')) * 2)
        self.assertEqual(row['job_id'], job_id)
        self.assertNotIn(item.observation_id, self.observations)
        self.observations[item.observation_id] = record[1]
        self.assertEqual(dict(self.conn.execute('SELECT id, verdict FROM observations')), self.observations)
        self.assertEqual(row['history']['checks'], len(self.observations))
        self.assertEqual(row['history']['first_checked'], self.start)
        return row, state

    def published(self, **options):
        p.export(self.conn, PROFILE, self.home / 'exports', **options)
        rows, status = api.WorkbenchService(self.home).exports.load()
        self.assertEqual(status['profile'], PROFILE)
        self.assertEqual(status['exported'], len(rows))
        return rows

    def test_success_without_optional_checks_does_not_seed_exit_or_elite_filters(self):
        first, state = self.scan(with_evidence())
        self.assertEqual((state['passed'], state['found'], state['exit_ips']), (1, 1, 1))
        self.assertEqual(self.published(min_anonymity='elite')[0]['exit_ip'], OLD_EXIT)
        current, state = self.scan(success())
        self.assertEqual((state['passed'], state['found'], state['exit_ips']), (1, 0, 0))
        self.assertEqual(current['history']['passes'], 2)
        self.assertNotEqual(first['checked_at'], current['checked_at'])
        for key in ('exit_ip', 'exit_country', 'anonymity', 'speed', 'reputation', 'capabilities',
                    'is_working', 'evidence', 'probe_targets'):
            self.assertNotIn(key, current)
        self.assertEqual(self.published(min_anonymity='elite'), [])
        row, = self.published()
        self.assertFalse(row.get('exit_ip') or row.get('exit_country') or row.get('mbps'))
        self.assertEqual(row['reputation_status'], 'unknown')
        resumed = {}
        probe = AsyncMock()
        asyncio.run(p.scan(self.conn, CONFIG, profile_id=PROFILE, workers=1, rate=0, progress=False,
                           probe=probe, want=1, count_what='exit', run_state=resumed))
        probe.assert_not_awaited()
        self.assertEqual((resumed['found'], resumed['exit_ips'], resumed['passed']), (0, 0, 1))

    def test_new_judge_address_replaces_older_top_level_exit_in_api(self):
        self.scan(with_evidence())
        current, state = self.scan(success(anonymity=dict(level='anonymous', exit_ip=NEW_EXIT)))
        self.assertEqual((state['found'], state['exit_ips']), (1, 1))
        self.assertEqual(p.exit_address_of(current), NEW_EXIT)
        self.assertEqual(core.exit_address_of_row(current), NEW_EXIT)
        self.assertNotIn(OLD_EXIT, json.dumps(current))
        self.assertFalse(current.get('exit_country'))
        row, = self.published()
        self.assertEqual(row['exit_ip'], NEW_EXIT)
        self.assertFalse(row.get('exit_country'))

    def test_sparse_failure_never_reuses_previous_success_and_recovery_clears_errors(self):
        first, _ = self.scan(with_evidence())
        failed, state = self.scan(dict(error='UNREACHABLE', error_stage='tcp', aborted=True))
        self.assertEqual((state['passed'], state['exit_ips']), (0, 0))
        self.assertFalse(p.result_allowed(failed, 2/3))
        self.assertFalse(failed.get('is_working') or failed.get('successes') or failed.get('samples'))
        self.assertEqual(failed['history']['last_ok'], first['checked_at'])
        self.assertEqual(failed['history']['passes'], 1)
        self.assertEqual(self.published(), [])
        skipped = AsyncMock()
        asyncio.run(p.scan(self.conn, CONFIG, profile_id=PROFILE, workers=1, rate=0, progress=False,
                           probe=skipped, recheck_passing=True))
        skipped.assert_not_awaited()
        recovered, state = self.scan(success())
        self.assertEqual((state['passed'], state['exit_ips']), (1, 0))
        for key in ('aborted', 'error', 'error_code', 'error_stage', 'exit_ip', 'speed', 'anonymity'):
            self.assertNotIn(key, recovered)
        self.assertEqual(recovered['history'], dict(checks=3, passes=2, first_checked=self.start,
                                                    last_ok=recovered['checked_at']))
        self.assertEqual(len(self.published()), 1)

    def test_reputation_rejection_skips_judge_and_does_not_stick_to_next_success(self):
        self.scan(with_evidence())
        expensive = AsyncMock()
        blocked, state = self.scan(success(), screen=AsyncMock(return_value=dict(status='listed')),
                                   expensive_probe=expensive)
        expensive.assert_not_awaited()
        self.assertEqual((state['passed'], state['requests']), (0, 0))
        self.assertEqual(blocked['reputation']['status'], 'listed')
        self.assertFalse(blocked.get('is_working') or blocked.get('anonymity') or blocked.get('speed'))
        recovered, state = self.scan(success())
        self.assertEqual((state['passed'], state['exit_ips']), (1, 0))
        self.assertNotIn('reputation', recovered)
        self.assertEqual(recovered['history']['passes'], 2)
        self.assertEqual(len(self.published()), 1)

    def test_judge_failure_and_following_recovery_keep_only_their_own_details(self):
        self.scan(with_evidence())
        judge = AsyncMock(side_effect=TimeoutError())
        unverified, state = self.scan(success(), expensive_probe=judge)
        judge.assert_awaited_once()
        self.assertEqual(unverified['expensive_error'], 'TimeoutError')
        self.assertEqual((state['passed'], state['found'], state['exit_ips']), (1, 0, 0))
        self.assertEqual(self.published(min_anonymity='elite'), [])
        restored, state = self.scan(success(anonymity=dict(level='elite', exit_ip=NEW_EXIT)))
        self.assertNotIn('expensive_error', restored)
        self.assertEqual((state['passed'], state['found'], state['exit_ips']), (1, 1, 1))
        self.assertEqual(self.published(min_anonymity='elite')[0]['exit_ip'], NEW_EXIT)

    def test_recovery_after_abort_clears_error_stage_in_result_and_observation(self):
        failed, _ = self.scan(dict(p.unreachable_result(PROXY), aborted=True, error_stage='tcp'))
        self.assertEqual(failed['error_stage'], 'tcp')
        recovered, _ = self.scan(success())
        self.assertEqual(recovered['history']['passes'], 1)
        self.assertFalse(recovered.get('aborted'))
        self.assertFalse(recovered.get('error_stage') or recovered.get('error_code'))
        self.assertEqual(len(self.published()), 1)
