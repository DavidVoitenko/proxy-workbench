"""Public cooldowns on local synthetic observations. No real network or credentials."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import public_quarantine as quarantine, quality, result_stability
from tests.support import web_support as ws, workbench_support as fixture
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
WEEK = 7 * quality.DAY
PROFILE = ws.profile_id()
SCOPE = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=PROFILE, profile_revision=1,
             network_id='default', config=ws.PROFILE_CONFIG, now=NOW)
PASS = dict(target=0, attempt=1, ok=True, status=200)
AUTH = dict(target=0, attempt=1, ok=False, status=407, error='HTTP_407')
FAIL = dict(target=0, attempt=1, ok=False, error_code='TCP_REFUSED')


def address(n):
    return f'http://192.0.2.{n}:8000'


class PublicQuarantine(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(proxytool.open_db(self.home / 'proxies.sqlite3')))

    def save(self, n, age, sample=FAIL, *, profile=PROFILE, revision=1, **changes):
        proxy = address(n)
        at = NOW - age
        row = ws.measurement(proxy, now=NOW, age=age, samples=[sample], history=dict(last_ok=at if sample['ok'] else None))
        row.update(changes)
        endpoint = db.upsert_endpoint(self.conn, proxy)
        return proxytool.record_observation(self.conn, row, job_id=None, endpoint_id=endpoint,
                                            access=proxytool.PUBLIC_ACCESS, profile=profile, profile_revision=revision)

    def deadlines(self, **changes):
        return quarantine.deferred_until(self.conn, **dict(SCOPE, **changes))

    def test_exact_backoff_boundaries_distinct_measurements_and_success(self):
        expected = {}
        for n in range(1, 11):
            for age in range(2, n+2):
                self.save(n, age, AUTH if age % 2 else FAIL)
            if n >= 3:
                expected[address(n)] = NOW - 2 + min(900 * 2**(n - 3), 21600)
        self.assertEqual(self.deadlines(), expected)
        self.assertNotIn(address(3), self.deadlines(now=NOW-2+900))
        self.assertIn(address(4), self.deadlines(now=NOW-2+900))
        self.assertEqual(self.deadlines(now=NOW-2+21600), {})
        self.save(8, 1, PASS)
        del expected[address(8)]
        self.assertEqual(self.deadlines(), expected)

    def test_week_window_cutoff_and_future_checks(self):
        for n, age in enumerate((WEEK+1, WEEK, WEEK-1), 1):
            self.save(n, age)
            self.save(n, 60)
            self.save(n, 30)
            self.save(n, -1, PASS)
        self.assertEqual(self.deadlines(), {address(2):NOW+870, address(3):NOW+870})
        self.assertEqual(self.deadlines(now=NOW+1), {})

    def test_target_device_and_uncertain_errors_leave_the_proxy_streak_unchanged(self):
        for age in (100, 85, 60):
            self.save(1, age)
        for age, sample in enumerate((
            dict(ok=False, status=401, error='HTTP_401', error_code='AUTH_FAILED'),
            dict(ok=False, status=403, error='HTTP_403'), dict(ok=False, status=429, error='HTTP_429'),
            dict(ok=False, status=503, error='HTTP_503'), dict(ok=False, outcome='verification_required'),
            dict(ok=False, error_code='TCP_TIMEOUT'), dict(ok=False, error_code='DNS_TIMEOUT'),
            dict(ok=False, error_code='TLS_ERROR'), dict(ok=False, error_code='DEVICE_NETWORK_DOWN'),
            dict(ok=False, error='UNREACHABLE'), dict(ok=False, status=407, error='HTTP_401'),
        ), 1):
            for n in (1, 2):
                self.save(n, age, dict(sample, target=0, attempt=1))
        self.save(1, 90, dict(FAIL, error_code='DNS_ERROR'))
        self.save(1, 95, dict(FAIL, error_code='TCP_TIMEOUT'))
        self.assertEqual(self.deadlines(), {address(1):NOW+840})

    def test_one_observation_with_many_attempts_and_tied_timestamps_counts_once(self):
        many = [FAIL, dict(FAIL, attempt=2), dict(AUTH, target=1)]
        for _ in range(3):
            self.save(1, 31, samples=many)
        self.save(1, 30, samples=many)
        self.assertEqual(self.deadlines(), {})
        self.save(1, 29, samples=many)
        self.assertEqual(self.deadlines(), {address(1):NOW+871})
        self.save(1, 29, PASS)
        self.assertEqual(self.deadlines(), {})
        for age in (30, 31, 32):
            self.save(2, age, samples=[FAIL, dict(FAIL, target=1, error_code='TIMEOUT')])
            self.save(3, age, samples=[FAIL, FAIL])
            self.save(4, age, samples=[FAIL, dict(PASS, target=1)])
        self.assertEqual(self.deadlines(), {})

    def test_identity_validation_and_private_references_are_never_used(self):
        for age in range(1, 4):
            self.save(1, age)
            for n, changes in enumerate((
                    dict(profile='private-marker'), dict(profile_id='mismatch'), dict(profile_revision=True),
                    dict(revision=2), dict(network_id='other'), dict(collection_id='other'),
                    dict(access_revision=True), dict(access_id='private-marker'), dict(access_ref='private-marker'),
                    dict(credentials_state='reference'), dict(confirmed=False), dict(aborted=True),
                    dict(last_observation_state='preserved'), dict(proxy='http://user:private-marker@fixture.invalid:8000'),
                    dict(check_passed=True), dict(endpoint_id='other')), 2):
                self.save(n, age, **changes)
            self.save(30, age)
            self.save(31, age)
            self.save(32, age)
        self.conn.execute("UPDATE accesses SET secret_ref='private-marker' WHERE endpoint_id=?", (db.endpoint_id(address(30)),))
        self.conn.execute("UPDATE accesses SET mode='basic' WHERE endpoint_id=?", (db.endpoint_id(address(31)),))
        self.conn.execute("UPDATE observations SET access_revision=2 WHERE endpoint_id=?", (db.endpoint_id(address(32)),))
        self.assertEqual(self.deadlines(), {address(1):NOW+899})
        for change in (dict(profile_revision=True), dict(profile_id=''), dict(network_id=None), dict(collection_id=''),
                       dict(config=dict(ws.PROFILE_CONFIG, mode='tcp')), dict(config={}), dict(now=float('inf'))):
            self.assertEqual(self.deadlines(**change), {})

    def test_corruption_and_limits_are_local_to_the_affected_endpoint(self):
        for n in range(1, 4):
            for age in range(10, 13):
                self.save(n, age)
        self.save(2, 1, note='private-marker' * quality.VERDICT_LIMIT)
        self.save(3, 5, dict(FAIL, error_code='DNS_TIMEOUT'))
        self.save(3, 6, dict(FAIL, error_code='DNS_TIMEOUT'))
        broken = self.save(4, 4)
        self.conn.execute("UPDATE observations SET verdict='{' WHERE id=?", (broken,))
        with patch.object(quality, 'HISTORY_CANDIDATES', 4), self.assertLogs(quarantine.log, level='WARNING') as log:
            self.assertEqual(self.deadlines(), {address(1):NOW+890})
        self.assertNotIn('private-marker', str(log.output))
        self.assertNotIn('192.0.2.', str(log.output))
        with patch.object(quality, 'BYTE_LIMIT', 8), self.assertLogs(quarantine.log):
            self.assertEqual(self.deadlines(), {})
        with closing(sqlite3.connect(':memory:')) as legacy, self.assertLogs(quarantine.log):
            self.assertEqual(quarantine.deferred_until(legacy, **SCOPE), {})

    def test_one_read_only_statement_for_one_hundred_addresses(self):
        with self.conn:
            for n in range(1, 101):
                for age in (40, 30, 20):
                    self.save(n, age)
        self.conn.execute('PRAGMA query_only=ON')
        statements = []
        self.conn.set_trace_callback(statements.append)
        try:
            self.assertEqual(self.deadlines(), {address(n):NOW+880 for n in range(1, 101)})
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual(len(statements), 1)
        plan = ' '.join(row[-1] for row in self.conn.execute('EXPLAIN QUERY PLAN ' + statements[0]))
        self.assertIn('observations_endpoint_started', plan)
        self.assertNotIn('TEMP B-TREE FOR ORDER BY', plan)

    def test_real_jobrunner_stores_three_distinct_rejections(self):
        self.worker_rejections(fast=False)

    def test_real_jobrunner_stops_at_the_profile_failure_limit(self):
        self.worker_rejections(fast=True)

    def test_multiple_targets_reach_the_same_limit_without_inflating_the_streak(self):
        self.worker_rejections(fast=True, target_count=2)

    def test_explicit_tcp_refusals_saved_by_jobrunner(self):
        self.worker_rejections(fast=True, tcp=True)

    def worker_rejections(self, *, fast, target_count=1, tcp=False):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        bench = self.enterContext(proxytool.Workbench(home))
        targets = [dict(url=f'https://service.invalid/fixture-{i}') for i in range(target_count)]
        config = proxytool.validate_targets(targets,
                                            SimpleNamespace(attempts=3 if fast else 1, timeout=2, max_bytes=2048,
                                                            fail_fast=fast, min_success=2/3))
        profile = 'public-quarantine'
        fixture.store_profile(bench.conn, profile, config)
        fixture.add_candidate(bench.conn, address(1))
        bench.conn.commit()
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers':1})
        items = jobrunner.queue_items(bench, db.PUBLIC_COLLECTION_ID)
        def answer(request):
            if tcp:
                raise ConnectionRefusedError('fixture')
            return httpx.Response(407)

        transport = httpx.MockTransport(answer)
        with patch.object(proxytool, 'proxy_client', side_effect=lambda *a: httpx.AsyncClient(
                transport=transport, trust_env=False)) as client:
            for _ in range(3):
                bench.jobs().submit('check', scope, items)
                result, = jobrunner.JobRunner(home).run_pending()
                self.assertEqual(result['state'], 'succeeded')
            self.assertEqual(client.call_count, 3 * (target_count + 1) if fast else 3)
        latest, count = bench.conn.execute('SELECT max(started_at), count(*) FROM observations').fetchone()
        self.assertEqual(count, 3)
        if fast:
            row = json.loads(bench.conn.execute('SELECT verdict FROM observations LIMIT 1').fetchone()[0])
            self.assertTrue(row['aborted'])
            self.assertTrue(result_stability._confirmed(row, False, config))
            samples = row['samples']
            timeout = dict(samples[0], error='TCP_TIMEOUT', error_code='TCP_TIMEOUT', error_stage='tcp',
                           outcome='transport_error', status=None)
            for change in (dict(cancelled=True), dict(interrupted=True), dict(partial=True),
                           dict(stop_reason='cancelled'), dict(check_passed=None), dict(is_working=True),
                           dict(successes=1), dict(code='HTTP_403'), dict(stage='tls'),
                           dict(requests=len(samples)-1, samples=samples[:-1]),
                           dict(samples=samples[::-1]), dict(samples=[timeout, *samples[1:]]),
                           dict(samples=[dict(samples[0], error='HTTP_503', status=503), *samples[1:]])):
                with self.subTest(change=change):
                    self.assertFalse(result_stability._confirmed(dict(row, **change), False, config))
            self.assertFalse(result_stability._confirmed(row, False, dict(config, fail_fast=False)))
        deadlines = quarantine.deferred_until(bench.conn, collection_id=db.PUBLIC_COLLECTION_ID, profile_id=profile,
                                               profile_revision=1, network_id=proxytool.snapshot_network(config),
                                               config=config, now=time.time())
        self.assertEqual(deadlines, {address(1):latest + 900})
