"""Bounded observation and result-history reads through the local API."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate


class HistoryReads(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(self.home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        self.service = api.WorkbenchService(self.home)
        self.client = apiv1.ApiV1(self.service, FakeKeys([ADMIN]))
        self.sql = []
        original = self.service.connection

        def reader():
            conn = original()
            conn.set_trace_callback(self.sql.append)
            return conn

        self.enterContext(patch.object(self.service, 'connection', reader))
        self.addresses = [f'http://192.0.2.1:{8080 + i}' for i in range(35)]
        self.endpoints = [add_candidate(self.conn, address) for address in self.addresses]
        self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                              [(e, e) for e in self.endpoints])
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        self.job = self.store.submit('check', scope, [jobs.QueueItem(e) for e in self.endpoints])
        self.store.start(self.job.id)
        self.current = dict(check_passed=True, checked_at=1000, valid_until=1010,
                            collection_id=scope.collection_id, access_revision=1, network_id='default')
        for i in range(len(self.endpoints)):
            self.observe(i, 1000, dict(self.current, check_passed=i != 1), name=f'current-{i}')
        self.store.finish_scan_batch(self.job.id, [(e, 'done', f'current-{i}', None)
                                                   for i, e in enumerate(self.endpoints)])
        self.conn.commit()

    def observe(self, index, at, verdict, *, name=None, finished=None, revision=1):
        endpoint = self.endpoints[index]
        self.conn.execute(
            "INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,"
            "profile_revision,started_at,finished_at,verdict) VALUES (?,?,?,?,1,'fixture',?,?,?,?)",
            (name or f'{index}-{at}', self.job.id, endpoint, endpoint, revision, at, finished,
             json.dumps(verdict) if isinstance(verdict, dict) else verdict))

    def stream(self, query='history=true&limit=35'):
        self.sql.clear()
        response = get(self.client, f'/v1/jobs/{self.job.id}/results', key=ADMIN.key_id, query=query)
        self.assertEqual(response.status_code, 200, response.body)
        return [json.loads(frame.split('data: ', 1)[1])['data'] for frame in response.stream]

    def history_queries(self):
        return [s for s in self.sql if 'from observations' in s.lower()]

    def test_one_history_read_per_batch_with_independent_time_and_scope_filters(self):
        # Insert out of order. The three closed spans last 10, 30 and 50 seconds.
        for at, passed in ((150, False), (50, True), (10, True), (80, False), (20, False), (100, True)):
            self.observe(0, at, dict(self.current, check_passed=passed, samples=[{'ok': True}] * 100))
        self.observe(0, 40, dict(self.current, network_id='elsewhere'))
        self.observe(0, 60, dict(self.current, check_passed=False), revision=2)
        self.observe(0, 115, '{broken')
        self.observe(0, 125, json.dumps(dict(self.current, check_passed=False, samples=['x' * 1200])) + '\0bad')
        self.observe(0, 1001, dict(self.current, check_passed=False))
        for at in range(80):
            self.observe(34, at, dict(self.current, check_passed=at % 2 == 0))
        self.conn.commit()
        data = self.stream()
        self.assertEqual([row['proxy'] for row in data], self.addresses)
        self.assertEqual(len(self.history_queries()), 2)
        self.assertEqual(data[0]['history'], dict(completed_intervals=3, median_observed_uptime_s=30,
                                                  suggested_recheck_at=1010))
        self.assertNotIn('history', data[1])
        self.assertEqual(data[2]['history'], {'completed_intervals': 0})
        self.assertEqual(data[-1]['history']['completed_intervals'], 32)
        self.assertEqual(self.store.recheck_hint(self.job, self.endpoints[0], self.current), data[0]['history'])
        self.assertEqual(self.stream('limit=35'), [{k: v for k, v in d.items() if k != 'history'} for d in data])
        self.assertFalse(self.history_queries())

    def test_repeated_endpoint_keeps_its_own_cutoff_and_the_64_row_window(self):
        # The two observations at 20 have opposite verdicts. The start
        # index returns the earlier insertion first on a tie.
        self.observe(0, 10, self.current)
        self.observe(0, 20, dict(self.current, check_passed=False))
        self.observe(0, 20, self.current, name='also-20')
        for at in range(30, 93):
            self.observe(0, at, dict(self.current, network_id='elsewhere'))
        self.conn.commit()
        endpoint = self.endpoints[0]
        results = [(endpoint, dict(self.current, checked_at=at)) for at in (20, 21, 100)]
        results.append((endpoint, dict(self.current, check_passed=1)))
        self.assertEqual(self.store.recheck_hints(self.job, results), {
            0: {'completed_intervals': 0}, 1: {'completed_intervals': 1}, 2: {'completed_intervals': 0}})

    def test_standalone_hints_can_decode_without_sqlite_json(self):
        self.observe(0, 100, dict(self.current, samples=['x' * 2000]))
        self.observe(0, 200, dict(self.current, check_passed=False))

        def execute(sql, params):
            if 'json_remove' in sql:
                raise sqlite3.OperationalError('no such function: json_remove')
            return self.conn.execute(sql, params)

        store = jobs.JobStore(Mock(execute=execute))
        self.assertEqual(store.recheck_hint(self.job, self.endpoints[0], self.current), {'completed_intervals': 1})

    def test_concurrent_commit_is_visible_only_on_the_next_read(self):
        self.conn.execute('BEGIN IMMEDIATE')
        self.observe(0, 100, self.current)
        self.observe(0, 200, dict(self.current, check_passed=False))
        original = jobs.JobStore.recheck_hints

        def commit_before_read(store, job, results):
            self.conn.commit()
            return original(store, job, results)

        with patch.object(jobs.JobStore, 'recheck_hints', commit_before_read):
            self.assertEqual(self.stream()[0]['history']['completed_intervals'], 0)
        self.assertEqual(self.stream()[0]['history']['completed_intervals'], 1)

    def test_observations_keep_the_exact_200_latest_finishes_and_full_verdicts(self):
        endpoint = self.endpoints[0]
        record = dict(web_support.measurement(self.addresses[0]), endpoint_id=endpoint)
        web_support.publish_generation(self.home, [record], 'fixture', extra={'schema_version': 1})
        for i in range(350):
            self.observe(0, i, dict(self.current, samples=[i] * 500), finished=(i * 13) % 31)
        self.conn.commit()
        expected = [dict(row) for row in self.conn.execute(
            'SELECT * FROM observations WHERE endpoint_id=? ORDER BY finished_at DESC LIMIT 200', (endpoint,))]
        reader = self.service.connection
        for reverse in (0, 1):
            conn = reader()
            conn.execute(f'PRAGMA reverse_unordered_selects={reverse}')
            self.sql.clear()
            with patch.object(self.service, 'connection', return_value=conn):
                response = get(self.client, f'/v1/results/{endpoint}/observations', key=ADMIN.key_id)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['items'], expected)
            self.assertEqual(len(self.history_queries()), 1)
