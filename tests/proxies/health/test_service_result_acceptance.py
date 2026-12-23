"""Exercise the actual local job, saved observations and Results filters on synthetic replies."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import ssl
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics, http_outcomes
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import local_failures, summary as target_health
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_target_health_regression import control
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidate, store_profile


URL = 'https://service.invalid/fixture'
PROFILE = 'service-result-fixture'
ARTICLE = b'<article>About captcha and verification. Fixture text only.</article>'
FORM = b'<form id="captcha-form"><input name="fixture-marker"></form>'
TEMPLATE = b'<template><template></template>' + FORM + b'</template>'


def address(index):
    return f'http://192.0.2.{index}:8000'


class ServiceResults(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = proxytool.validate_targets([dict(url=URL)], SimpleNamespace(attempts=1, timeout=2, max_bytes=2048))
        store_profile(self.conn, PROFILE, self.config)
        self.calls = []

    def client(self, proxy, config):
        def answer(request):
            self.calls.append((proxy, str(request.url)))
            value = self.replies[proxy]
            if isinstance(value, Exception):
                raise value
            if isinstance(value, httpx.Response):
                return value
            if isinstance(value, int):
                return httpx.Response(value)
            return httpx.Response(200, content=value, headers={'Content-Type':'text/html'})
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_job(self, *replies):
        self.replies = {address(i): reply for i, reply in enumerate(replies, 1)}
        for proxy in self.replies:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, budgets={'workers':1})
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        job = self.workbench.jobs().submit('check', scope, items)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['job_id'], job.id)
        return report

    def saved(self):
        rows = {}
        for proxy, raw, original in self.conn.execute(
                'SELECT r.proxy,r.payload,o.verdict FROM results r JOIN observations o ON r.observation_id=o.id'):
            self.assertNotIn('fixture-marker', raw + original)
            rows[proxy] = json.loads(raw)
            self.assertEqual(rows[proxy]['samples'], json.loads(original)['samples'])
        return rows

    def test_completed_attempts_reach_results_and_summary_without_new_requests(self):
        report = self.run_job(403, FORM, 407, ssl.SSLCertVerificationError('fixture-marker'),
                              503, httpx.ConnectTimeout('fixture-marker'), ARTICLE, TEMPLATE)
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertCountEqual(self.calls, [(proxy, URL) for proxy in self.replies])
        rows = self.saved()
        self.assertEqual(len(rows), 8)
        outcomes = ['forbidden', 'verification_required', 'proxy_auth', 'transport_error',
                    'http_5xx', 'transport_error', 'passed', 'passed']
        for index, outcome in enumerate(outcomes, 1):
            with self.subTest(index=index):
                row = rows[address(index)]
                self.assertEqual(row['outcomes'], {outcome:1})
                self.assertEqual(row['samples'][0]['outcome'], outcome)
                self.assertEqual(row['is_working'], outcome == 'passed')
        # An export is limited to accepted addresses. The table adds the ones that
        # failed. Exercise the same measurements in a second, local-only workspace.
        published = self.desktop(self.home)
        public = published.get('/api/results', params=dict(view='all')).json()
        self.assertTrue(public['published'])
        self.assertCountEqual([row['proxy'] for row in public['rows'] if row['freshness'] == 'fresh'],
                              [address(7), address(8)])
        self.assertCountEqual([row['proxy'] for row in public['rows'] if row['freshness'] == 'failed'],
                              [address(i) for i in range(1, 7)])
        self.assertEqual(published.get('/api/results?view=fresh&quick=blocked').json()['total'], 0)
        self.assertEqual(published.get('/api/results?view=failed&quick=blocked').json()['total'], 2)
        with closing(sqlite3.connect((self.home / 'proxies.sqlite3').as_uri() + '?mode=ro', uri=True)) as reader:
            reader.execute('BEGIN')
            job, = local_failures.recent(reader)['jobs']
            self.assertEqual(job['job_id'], report['job_id'])
            body = dict(job_id=job['job_id'])
            failures = local_failures.build(reader, body)
            self.assertEqual(failures['total'], 6, failures)
            self.assertFalse(failures['rate_limited'])
            self.assertEqual(failures['counts'], dict(blocked=2, transport_error=2, proxy_auth=1, http_5xx=1,
                                                      hash_mismatch=0, rate_limit=0, other=0, unavailable=0))
            for field in ('fixture-marker', 'service.invalid', '192.0.2.', PROFILE, 'http://'):
                self.assertNotIn(field, json.dumps(failures))
            items = self.workbench.jobs().items(job['job_id'])
            positions = [n for n, item in enumerate(items, 1)
                         if item.endpoint_id in {db.endpoint_id(address(i)) for i in (1, 2)}]
            for offset in (0, 1, 2):
                result = local_failures.build(reader, dict(body, quick='blocked', limit=1, offset=offset))
                self.assertEqual((result['total'], result['counts']), (2, failures['counts']))
                self.assertEqual([x['item'] for x in result['rows']], positions[offset:offset+1])
            self.assertEqual(reader.total_changes, 0)
        local = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with closing(sqlite3.connect(local / 'proxies.sqlite3')) as copy:
            self.conn.backup(copy)
        (local / 'last-profile.txt').write_text(PROFILE, encoding='utf-8')
        client = self.desktop(local)
        for quick, indices in [('blocked',[1, 2]), ('proxy_auth',[3]), ('transport_error',[4, 6]),
                               ('http_5xx',[5]), ('rate_limit',[])]:
            with self.subTest(quick=quick):
                page = client.get('/api/results', params=dict(view='all', quick=quick))
                self.assertEqual(page.status_code, 200)
                self.assertCountEqual([row['proxy'] for row in page.json()['rows']], [address(i) for i in indices])
        query = dict(view='all')
        page = client.get('/api/results', params=query).json()
        health = client.post('/api/results/target-health', json=dict(
            mode='all', query=query, scope_digest=page['scope_digest']))
        self.assertEqual(health.status_code, 200, health.text[:180])
        target, = health.json()['targets']
        self.assertEqual((target['attempts'], target['successes']), (8, 2))
        self.assertEqual(target['reasons'], dict(http_4xx=1, assertion=1, proxy_auth=1, tls=1, http_5xx=1, timeout=1))
        self.assertEqual(len(self.calls), 8)

    def desktop(self, home):
        server = self.enterContext(closing(ServerFixture(home)))
        server.app.personal._factory = lambda: None
        return server.client

    def test_rate_limit_defers_measurement_without_a_failure_record(self):
        job = self.run_job(429)
        report = job['result']
        self.assertEqual((report['state'], report['stop_reason']), ('partial', 'RATE_LIMITED'))
        self.assertEqual((report['target_status'], report['checked'], report['pending']), (429, 0, 1))
        self.assertEqual(self.saved(), {})
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)
        self.assertEqual(self.calls, [(address(1), URL)])
        report = local_failures.build(self.conn, dict(job_id=job['job_id']))
        self.assertTrue(report['rate_limited'])
        self.assertEqual(report['counts']['blocked'], 0)
        self.assertEqual(report['counts']['rate_limit'], 0)
        self.assertEqual(report['rows'], [dict(item=1, attempts=0, checked_at=None, reasons=['unavailable'])])

    def test_service_response_is_not_an_outage_without_independent_evidence(self):
        self.config['attempts'] = 2
        cursor = self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), PROFILE))
        self.assertEqual(cursor.rowcount, 1)
        self.run_job(503)
        row = self.saved()[address(1)]
        now = time.time()
        with patch.object(diagnostics, 'check_control', side_effect=AssertionError('unexpected direct control')):
            for direct, expected in [(None, 'unknown'), (control(200, url=URL), 'unknown'),
                                     (control(503, url=URL), 'target')]:
                evidence = target_health.assess_series(row, self.config, 0, now=now, control=direct, control_at=now)
                self.assertEqual((evidence['finding'], evidence['attribution']), ('http_503', expected))
        self.assertEqual(self.calls, [(address(1), URL)] * 2)

    def test_inert_markup_does_not_change_the_observation(self):
        for body in (ARTICLE, TEMPLATE, b'<textarea>' + FORM + b'</textarea>', b'<title>' + FORM + b'</title>'):
            with self.subTest(body=body):
                self.assertFalse(http_outcomes.verification_form(body, 'text/html'))
        self.assertTrue(http_outcomes.verification_form(TEMPLATE + FORM, 'text/html'))

    def test_conflicting_legacy_statuses_cannot_establish_refusal(self):
        for sample in (dict(status=503, error='HTTP_403'), dict(status=403, error_code='HTTP_429'),
                       dict(status=503, proxy_status=407), dict(status=403, error_code='RATE_LIMITED')):
            row = dict(samples=[dict(sample, ok=False)])
            with self.subTest(sample=sample):
                self.assertEqual(http_outcomes.legacy_counts(row), {'other': 1})

    def test_only_selected_job_even_when_newer_measurements_replace_results(self):
        first = self.run_job(403, 401)['job_id']
        second = self.run_job(200, 200)['job_id']
        self.assertNotEqual(first, second)
        self.assertEqual(local_failures.recent(self.conn)['jobs'][0]['job_id'], second)
        self.assertEqual(local_failures.build(self.conn, dict(job_id=second))['rows'], [])
        previous = local_failures.build(self.conn, dict(job_id=first))
        self.assertEqual((previous['total'], previous['counts']['blocked'], previous['counts']['other']), (2,1,1))
        # A foreign observation with the same endpoint must not supply a verdict.
        self.conn.execute("""UPDATE job_item SET observation_id=(
              SELECT id FROM observations WHERE job_id=? AND endpoint_id=job_item.endpoint_id
            ) WHERE job_id=? AND endpoint_id=?""", (second, first, db.endpoint_id(address(1))))
        previous = local_failures.build(self.conn, dict(job_id=first, quick='unavailable'))
        self.assertEqual((previous['total'], previous['counts']['blocked']), (1, 0))
        self.assertEqual(previous['rows'][0]['attempts'], 0)
        self.assertIsNone(previous['rows'][0]['checked_at'])
        self.assertEqual(len(self.calls), 4)

    def test_bad_evidence_is_unavailable_without_echo_or_fallback(self):
        key = self.run_job(403)['job_id']
        original = self.saved()[address(1)]
        for raw in ('not JSON', 'x' * 600000, '[]', json.dumps(dict(original, access_id='other')),
                    json.dumps(dict(original, profile_revision=True)), json.dumps(dict(original, samples=[None])),
                    json.dumps(dict(original, last_observation_state='preserved'))):
            self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=?', (raw,key))
            result = local_failures.build(self.conn, dict(job_id=key))
            self.assertEqual(result['counts']['blocked'], 0)
            self.assertEqual(result['counts']['unavailable'], 1)
            self.assertEqual(result['rows'][0]['reasons'], ['unavailable'])
        self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=?', (json.dumps(original), key))
        self.conn.execute("UPDATE accesses SET secret_ref='private-marker'")
        result = local_failures.build(self.conn, dict(job_id=key))
        self.assertEqual(result['counts']['unavailable'], 1)
        self.assertNotIn('private-marker', json.dumps(result))

    def test_recent_excludes_private_unfinished_and_older_jobs(self):
        self.assertEqual(local_failures.recent(None), {'jobs': []})
        key = self.run_job(403)['job_id']
        for n in range(25):
            name = f'job-{n:016x}'
            state = 'running' if n == 24 else 'succeeded'
            collection = 'private' if n == 23 else db.PUBLIC_COLLECTION_ID
            access = 'private' if n == 22 else db.PUBLIC_ACCESS_ID
            self.conn.execute("""INSERT INTO job(id,kind,state,profile_id,profile_revision,collection_id,created_at)
                VALUES(?, 'check', ?, ?, 1, ?, ?)""", (name,state,PROFILE,collection,2000000000 + n))
            self.conn.execute("""INSERT INTO job_item(job_id,item_id,access_id,access_revision,state)
                VALUES(?, 'PRIVATE-item', ?, 1, 'pending')""", (name, access))
        recent = local_failures.recent(self.conn)
        self.assertEqual([x['job_id'] for x in recent['jobs']], [f'job-{n:016x}' for n in range(21,1,-1)])
        self.assertNotIn('PRIVATE', json.dumps(recent))
        for job in (key, 'job-ffffffffffffffff', *(f'job-{n:016x}' for n in (22,23,24))):
            with self.assertRaisesRegex(local_failures.LocalFailureError, 'job_unavailable'):
                local_failures.build(self.conn, dict(job_id=job))
        for request in ({}, None, {'job_id': 'secret-marker'}, dict(job_id=key, quick='unknown'),
                        dict(job_id=key, offset=True), dict(job_id=key, limit=51), dict(job_id=key, raw=True)):
            with self.assertRaisesRegex(local_failures.LocalFailureError, 'invalid_request'):
                local_failures.build(self.conn, request)

    def test_completed_rate_limit_evidence_and_unavailable_slot_have_separate_counts(self):
        key = self.run_job(403)['job_id']
        row = self.saved()[address(1)]
        # Older saved measurements can include a completed 429. A corrupt
        # neighbouring attempt and stale summary must not erase that evidence.
        row['samples'] = [dict(target=0, attempt=1, ok=False, status=429), None]
        row['requests'] = 2
        self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=?', (json.dumps(row), key))
        result = local_failures.build(self.conn, dict(job_id=key, quick='rate_limit'))
        self.assertFalse(result['rate_limited'])
        self.assertEqual(result['total'], 1)
        item, = result['rows']
        self.assertEqual(item['attempts'], 1)
        self.assertEqual(item['reasons'], ['blocked', 'rate_limit', 'unavailable'])
        for reason in item['reasons']:
            self.assertEqual(result['counts'][reason], 1)
        self.assertEqual(len(self.calls), 1)
