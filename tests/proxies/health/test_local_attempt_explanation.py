"""One-position reads of synthetic public jobs under the offline socket guard."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.reports import check_explanation as ce
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.health import local_failures as failures
from proxy_workbench.proxies.results import quality
from tests.proxies.health import test_service_result_acceptance as services


class SavedAttemptTests(unittest.TestCase):
    # The fixture runs the production job runner with a local mock HTTP
    # transport, under offline_network, inside a fresh temporary workspace.
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def report(self, key, **fields):
        return failures.build(self.conn, dict(job_id=key, include_attempts=True, **fields))

    def explain(self, key, item=1, attempt=1):
        return failures.explain(self.conn, dict(job_id=key, item=item, attempt=attempt))

    def reject(self, request, code='attempt_unavailable'):
        with self.assertRaises(failures.LocalFailureError) as caught:
            failures.explain(self.conn, request)
        self.assertEqual((caught.exception.code, str(caught.exception)), (code, code))

    def read(self, key):
        return json.loads(self.conn.execute('SELECT verdict FROM observations WHERE job_id=?', (key,)).fetchone()[0])

    def write(self, key, data):
        raw = data if type(data) is str else json.dumps(data)
        self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=?', (raw, key))

    def test_read_only_snapshot_uses_original_queue_position_and_one_verdict(self):
        key = self.run_job(200, 403, 407, 503)['job_id']
        old = failures.build(self.conn, dict(job_id=key))
        listed = self.report(key)
        for before, after in zip(old['rows'], listed['rows'], strict=True):
            self.assertEqual(after, dict(before, attempt_numbers=[1]))
        filtered = self.report(key, quick='blocked', limit=1)
        item = filtered['rows'][0]['item']
        request = dict(job_id=key, item=item, attempt=1)
        prior_calls = self.calls.copy()
        path = self.home / 'proxies.sqlite3'
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as reader:
            reader.execute('BEGIN')
            with patch.object(quality, '_observation', wraps=quality._observation) as validate:
                result = failures.explain(reader, request)
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(reader.total_changes, 0)
            self.assertTrue(reader.in_transaction)
        self.assertEqual(self.calls, prior_calls)
        self.assertEqual((result['status'], result['owner'], result['kind'], result['verdict']),
                         (403, 'site', 'blocked', 'negative'))
        self.assertEqual(result['stages'][4]['status'], 'failed')
        self.assertEqual(result['stages'][4]['elapsed_ms'], result['total_ms'])
        passed, = set(range(1, 5)) - {row['item'] for row in listed['rows']}
        self.reject(dict(request, item=passed))

    def test_new_job_never_replaces_selected_observation_and_foreign_pointer_is_refused(self):
        first = self.run_job(403)['job_id']
        second = self.run_job(407)['job_id']
        self.assertEqual(self.explain(first)['status'], 403)
        self.assertEqual(self.explain(second)['status'], 407)
        self.conn.execute('UPDATE job_item SET observation_id=(SELECT id FROM observations WHERE job_id=?) '
                          'WHERE job_id=?', (second, first))
        self.reject(dict(job_id=first, item=1, attempt=1))
        self.assertEqual(self.report(first)['rows'][0]['attempt_numbers'], [])
        self.assertEqual(len(self.calls), 2)

    def test_damaged_siblings_do_not_renumber_attempts_or_lend_target_timings(self):
        key = self.run_job(403)['job_id']
        row = self.read(key)
        row['samples'] = [None, dict(ok=True, target=0, status=200, ms=50.123),
                          dict(ok=False, target=0, status=407, ms=80),
                          dict(ok=False, target=0, status=403, error='HTTP_429'),
                          dict(ok=False, outcome='passed')]
        row['requests'] = len(row['samples'])
        row['probe_targets'][0].update(connect_ms=4, handshake_ms=12, ttfb_ms=25, transfer_ms=22)
        self.write(key, row)
        self.assertEqual(self.report(key)['rows'][0]['attempt_numbers'], [2, 3])
        for number in (1, 4, 5, 6):
            self.reject(dict(job_id=key, item=1, attempt=number))
        passed = self.explain(key, attempt=2)
        self.assertEqual((passed['kind'], passed['owner'], passed['total_ms']), ('passed', None, 50.12))
        self.assertTrue(all(stage['duration_ms'] is None for stage in passed['stages']))
        refused = self.explain(key, attempt=3)
        self.assertEqual((refused['kind'], refused['owner']), ('proxy_auth', 'proxy'))
        self.assertEqual(refused['stages'][2]['status'], 'failed')

    def test_only_fixed_vocabulary_and_bounded_numbers_leave_the_reader(self):
        key = self.run_job(403)['job_id']
        row = self.read(key)
        secret = 'fixture-marker https://user:password@secret.invalid/route?token=x'
        row['samples'][0].update(error_code=secret, detail=secret, headers={'Authorization': secret},
                                 ms=10**400, bytes=2**53, cookie=secret)
        row['probe_targets'][0].update(target_id=secret, detail=secret, url=secret,
                                       connect_ms=1, handshake_ms=3, ttfb_ms=7, transfer_ms=-5)
        self.write(key, row)
        result = self.explain(key)
        self.assertEqual(set(result), {'verdict', 'owner', 'kind', 'status', 'proxy_status', 'total_ms', 'stages'})
        self.assertEqual(result['owner'], 'proxy_or_site')
        self.assertIsNone(result['total_ms'])
        self.assertEqual(tuple(step['stage'] for step in result['stages']), ce.STAGES)
        self.assertEqual(result['stages'][2]['duration_ms'], 2)
        for stage in result['stages']:
            self.assertEqual(set(stage), {'stage', 'status', 'elapsed_ms', 'duration_ms'})
            self.assertIn(stage['status'], ce.STAGE_STATES)
        encoded = json.dumps([result, self.report(key)], allow_nan=False)
        for value in ('fixture-marker', 'secret.invalid', 'service.invalid', '192.0.2.', 'http://',
                      'Authorization', 'token=', 'password', services.PROFILE):
            self.assertNotIn(value, encoded)

    def test_missing_and_invalid_records_never_use_current_result_or_job_backoff(self):
        key = self.run_job(403)['job_id']
        request = dict(job_id=key, item=1, attempt=1)
        saved = self.read(key)
        for changed in ('broken', 'x' * (quality.VERDICT_LIMIT + 1), dict(saved, job_id='other'),
                        dict(saved, access_id='other'), dict(saved, profile_revision=True),
                        dict(saved, checked_at=1), dict(saved, last_observation_state='preserved'),
                        dict(saved, samples=[dict(ok='false', status=403)]),
                        dict(saved, samples=[dict(ok=False, status=True)])):
            self.write(key, changed)
            self.reject(request)
            self.assertEqual(self.report(key)['rows'][0]['attempt_numbers'], [])
        self.write(key, saved)
        self.conn.execute("UPDATE accesses SET secret_ref='private-marker'")
        self.reject(request)
        self.assertEqual(self.report(key)['rows'][0]['attempt_numbers'], [])

    def test_deferred_attempt_has_no_walkthrough(self):
        key = self.run_job(429)['job_id']
        report = self.report(key)
        self.assertTrue(report['rate_limited'])
        self.assertEqual(report['rows'][0]['attempt_numbers'], [])
        self.reject(dict(job_id=key, item=1, attempt=1))

    def test_job_must_still_be_recent_public_and_terminal(self):
        key = self.run_job(403)['job_id']
        request = dict(job_id=key, item=1, attempt=1)
        for statement in ("UPDATE job SET state='running'", "UPDATE job SET collection_id='private'",
                          "UPDATE job_item SET access_id='private'", 'UPDATE job_item SET access_revision=2'):
            self.conn.execute('SAVEPOINT eligibility')
            self.conn.execute(statement)
            self.reject(request, 'job_unavailable')
            self.conn.execute('ROLLBACK TO eligibility')
            self.conn.execute('RELEASE eligibility')
        for n in range(20):
            newer = f'job-{n:016x}'
            self.conn.execute("""INSERT INTO job(id,kind,state,collection_id,created_at)
                                 VALUES(?,'check','succeeded',?,?)""",
                              (newer, db.PUBLIC_COLLECTION_ID, 2_000_000_000 + n))
            self.conn.execute("""INSERT INTO job_item(job_id,item_id,access_id,access_revision,state)
                                 VALUES(?,?,?,1,'pending')""", (newer, 'private-marker', db.PUBLIC_ACCESS_ID))
        self.reject(request, 'job_unavailable')

    def test_strict_input_and_bounded_picker_keep_original_positions_beyond_page_cap(self):
        key = self.run_job(403)['job_id']
        request = dict(job_id=key, item=1, attempt=1)
        for invalid in (None, {}, dict(request, url='secret'), dict(request, job_id='secret-marker'),
                        dict(request, item=0), dict(request, attempt=True), dict(request, item=2**53),
                        dict(request, attempt='1'), dict(request, attempt=1.0)):
            self.reject(invalid, 'invalid_request')
        with self.assertRaisesRegex(failures.LocalFailureError, 'invalid_request'):
            failures.build(self.conn, dict(job_id=key, include_attempts=1))
        row = self.read(key)
        row['samples'] = [None] + row['samples'] * 40
        row['requests'] = len(row['samples'])
        self.write(key, row)
        self.assertEqual(self.report(key)['rows'][0]['attempt_numbers'], list(range(2, 34)))
        self.assertEqual(self.explain(key, attempt=41)['status'], 403)
        self.reject(dict(request, item=2))
