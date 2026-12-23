"""Private, bounded observation history for an exact local result."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.results import quality
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


HISTORY = '/api/result-history'
DETAIL = '/api/result-detail'
NOW = 1_800_000_000
ADDRESS = 'socks5://[2001:db8::1]:8080'
OTHER = 'http://192.0.2.2:8080'
PROFILE = ws.profile_id()
INSERT = '''INSERT INTO observations(id, endpoint_id, access_id, access_revision, profile_id,
             profile_revision, started_at, finished_at, verdict) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)'''


def check(at, latency=None, reason=None):
    return dict(checked_at=at, passed=reason is None, latency_ms=latency, reason=reason)


class ResultHistoryTests(unittest.TestCase):
    def setUp(self):
        self.row = ws.measurement(ADDRESS, now=NOW, age=0)
        self.rows = [self.row, ws.measurement(OTHER, now=NOW)]
        self.home = ws.build_data(self.rows, now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        self.conn = sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)
        self.conn.execute('PRAGMA foreign_keys=ON')
        # The vault revision deliberately differs from the consumer in verdict.
        self.conn.execute('INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision) '
                          'VALUES (?, ?, ?, ?, ?)', ('PRIVATE-vault', db.endpoint_id(ADDRESS),
                                                     'manual', 'PRIVATE-reference', 71))
        self.conn.commit()
        self.sequence = 0
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app, self.client = server.app, server.client
        clock = patch.object(gui.time, 'time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.ticket = self.selected()

    def selected(self, revision=1):
        response = self.client.get('/api/results', params=dict(view='all', q=ADDRESS, detail_tokens=1))
        self.assertEqual(response.status_code, 200, response.text[:200])
        row, = [r for r in response.json()['rows'] if r['access_revision'] == revision]
        self.assertNotIn('recent_checks', row)
        return dict(proxy=row['proxy'], detail_token=row['detail_token'])

    def observation(self, at, *, endpoint=ADDRESS, profile=PROFILE, revision=1, raw=None, **fields):
        self.sequence += 1
        if raw is None:
            data = dict(self.row, checked_at=at, history={'last_ok': at}, latency_ms=17,
                        note='PRIVATE-note', tags=['PRIVATE-tag'], samples=[])
            data.update(fields)
            raw = json.dumps(data, ensure_ascii=False)
        return (f'PRIVATE-{self.sequence}', db.endpoint_id(endpoint), 'PRIVATE-vault', 71, profile, revision,
                at, at, raw)

    def save(self, *rows):
        with self.conn:
            self.conn.executemany(INSERT, rows)

    def history(self, body=None, status=200, **options):
        request = self.ticket if body is None else body
        response = self.client.post(HISTORY, json=request, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in (ADDRESS, OTHER, 'PRIVATE-', PROFILE, self.ticket['detail_token'], db.endpoint_id(ADDRESS),
                        'public-base', 'Traceback', 'sqlite3.', str(self.home)):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            if status == 409:
                self.assertEqual(data['code'], 'measurement_changed')
            return data
        self.assertEqual(set(data), {'checks', 'has_more', 'limited'})
        self.assertIs(type(data['has_more']), bool)
        self.assertIs(type(data['limited']), bool)
        self.assertLessEqual(len(data['checks']), 200)
        for item in data['checks']:
            self.assertEqual(set(item), {'checked_at', 'passed', 'latency_ms', 'reason'})
            self.assertIs(type(item['passed']), bool)
        return data

    def assert_history(self, checks, *, more=False, limited=False):
        self.assertEqual(self.history(), dict(checks=checks, has_more=more, limited=limited))
        compact = [{k: v for k, v in item.items() if k != 'reason'} for item in checks[:20]]
        old = self.client.get(DETAIL, params={'proxy': ADDRESS})
        exact = self.client.post(DETAIL, json=dict(self.ticket, query={'view': 'all'}))
        for response in (old, exact):
            self.assertEqual(response.status_code, 200, response.text[:200])
            self.assertEqual(response.json()['recent_checks'], compact)

    def test_scope_and_history_validation_precede_limits_and_keep_equal_timestamps(self):
        at = NOW - 10
        invalid = [
            dict(endpoint=OTHER), dict(proxy=OTHER), dict(profile='PRIVATE-other'), dict(revision=2),
            dict(profile_id='PRIVATE-other'), dict(profile_revision=2), dict(profile_revision=True),
            dict(collection_id='PRIVATE-other'), dict(network_id='PRIVATE-other'),
            dict(access_id='PRIVATE-other'), dict(access_revision=2), dict(access_revision=True),
            dict(checked_at=at + 1), dict(checked_at=str(at)), dict(history=None), dict(history={}),
            dict(raw='{PRIVATE-broken'), dict(raw='[]'), dict(raw='null'),
        ]
        invalid.extend(dict(history={'last_ok': value}) for value in (0, -1, True, False, '1', at + 1, [], {}))
        self.save(self.observation(at, latency_ms=11), self.observation(NOW, latency_ms=0),
                  self.observation(at, history={'last_ok': None}, error='ReadTimeout'),
                  self.observation(at, latency_ms=33), self.observation(NOW + 1),
                  self.observation(0), self.observation(1, checked_at=True), self.observation(1, history={'last_ok': True}),
                  *(self.observation(at, **change) for change in invalid))
        self.assert_history([check(NOW, 0), check(at, 33), check(at, reason='timeout'), check(at, 11)])

    def test_selected_consumer_revision_and_measurement_cutoff_are_independent(self):
        with self.conn:
            fixture.store_result(self.conn, (PROFILE, ADDRESS, dict(self.row, checked_at=NOW - 30)),
                                 access_revision=2)
        self.save(self.observation(NOW - 1, latency_ms=20),
                  self.observation(NOW - 30, access_revision=2, latency_ms=21),
                  self.observation(NOW - 10, access_revision=2, latency_ms=22))
        second = self.selected(revision=2)
        self.assertEqual(self.history()['checks'], [check(NOW - 1, 20)])
        self.assertEqual(self.history(second)['checks'], [check(NOW - 30, 21)])
        detail = self.client.post(DETAIL, json=dict(second, query={})).json()
        self.assertEqual(detail['recent_checks'], [dict(checked_at=NOW - 30, passed=True, latency_ms=21)])

    def test_only_successful_finite_timings_and_allowlisted_failure_categories(self):
        timings = [0, 0.125, -1, None, False, True, '42', {}, []]
        observations = [self.observation(NOW - i, latency_ms=latency, error='PRIVATE-ignored')
                        for i, latency in enumerate(timings)]
        expected = [check(NOW - i, latency if i < 2 else None) for i, latency in enumerate(timings)]
        overflow = self.observation(NOW - 9, latency_ms=None)
        observations.append((*overflow[:-1], overflow[-1].replace('"latency_ms": null', '"latency_ms": 1e309')))
        expected.append(check(NOW - 9))
        causes = [
            ('TIMEOUT', 'timeout'), ('TCP_TIMEOUT', 'tcp'), ('DNS_TIMEOUT', 'dns'),
            ('ProxyError', 'handshake'), ('SSLError', 'tls'), ('AUTH_FAILED', 'auth'),
            ('HTTP_429', 'rate_limit'), ('HTTP_302', 'http3'), ('HTTP_403', 'http4'), ('HTTP_503', 'http5'),
            ('CONTENT_MISMATCH', 'assertion'), ('SCOPE_FILTERED', 'scope'),
            ('DEVICE_NETWORK_DOWN', 'device_network'), ('BUDGET_EXHAUSTED', 'budget'),
            ('BODY_TOO_LARGE', 'content'), ('SOURCE_PRIVATE_MARKER', 'other'),
        ]
        for i, (code, reason) in enumerate(causes, 10):
            at = NOW - i
            observations.append(self.observation(at, history=dict(last_ok=at - 1), latency_ms=123,
                                                 error_code=code, error='PRIVATE-details'))
            expected.append(check(at, reason=reason))
        observations.append(self.observation(NOW - 30, history={'last_ok': None}, samples=[
            {'ok': True, 'status': 407}, {'ok': False, 'status': 503, 'error': 'PRIVATE-upstream'},
            {'ok': False, 'error': 'TIMEOUT'}]))
        expected.append(check(NOW - 30, reason='http5'))
        self.save(*observations)
        self.assert_history(expected)

    def test_more_requires_a_201st_valid_observation_not_just_an_extra_record(self):
        expected = [check(NOW - i, i) for i in range(200)]
        self.save(*(self.observation(NOW - i, latency_ms=i) for i in reversed(range(200))),
                  *(self.observation(NOW - 1, history={}) for _ in range(27)),
                  self.observation(NOW - 201, proxy=OTHER))
        self.assert_history(expected)
        self.save(self.observation(NOW - 202))
        self.assert_history(expected, more=True)

    def test_endpoint_scan_limit_cannot_be_bypassed_by_nonmatching_verdicts(self):
        with self.conn:
            self.conn.executemany(INSERT, (self.observation(NOW - i, raw='{}', profile='PRIVATE-other')
                                           for i in range(4093)))
        # Another address and future measurements must not spend this budget.
        self.save(*(self.observation(NOW, endpoint=OTHER) for _ in range(10)),
                  *(self.observation(NOW + 1) for _ in range(10)),
                  self.observation(NOW - 4096, latency_ms=88))
        self.assert_history([check(NOW - 4096, 88)])
        self.save(*(self.observation(NOW - i, raw='{}') for i in range(4093, 4096)))
        self.assert_history([], limited=True)
        self.save(self.observation(NOW, latency_ms=55))
        self.assert_history([check(NOW, 55)], limited=True)

    def test_oversized_verdict_is_skipped_and_total_byte_budget_is_reported(self):
        oversized = self.observation(NOW - 1, note='Ї' * (quality.VERDICT_LIMIT // 2))
        self.assertGreater(len(oversized[-1].encode()), quality.VERDICT_LIMIT)
        self.assertLess(len(oversized[-1]), quality.VERDICT_LIMIT)
        newest = self.observation(NOW, latency_ms=10)
        self.save(newest, oversized, self.observation(NOW - 2, latency_ms=12))
        self.assert_history([check(NOW, 10), check(NOW - 2, 12)], limited=True)
        with self.conn:
            self.conn.execute('DELETE FROM observations WHERE id=?', (oversized[0],))
        with patch.object(quality, 'BYTE_LIMIT', len(newest[-1].encode()) + 8):
            self.assertEqual(self.history(), dict(checks=[check(NOW, 10)], has_more=False, limited=True))
        self.assert_history([check(NOW, 10), check(NOW - 2, 12)])

    def test_no_history_or_missing_legacy_table_does_not_invent_observations(self):
        self.assert_history([])
        with self.conn:
            self.conn.execute('DROP TABLE observations')
        self.assert_history([])

    def test_authorization_and_invalid_or_stale_tokens_do_not_disclose_values(self):
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.history(status=403, headers=headers)
        for body in ([], {}, dict(proxy=ADDRESS), dict(detail_token=self.ticket['detail_token']),
                     dict(self.ticket, query={}), dict(self.ticket, proxy=''), dict(self.ticket, proxy=False),
                     dict(self.ticket, detail_token=True), dict(self.ticket, detail_token='  ')):
            self.history(body, 400)
        self.history(dict(self.ticket, proxy=OTHER), 409)
        self.history(dict(self.ticket, detail_token='PRIVATE-forged'), 409)
        with self.conn:
            self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(dict(ws.PROFILE_CONFIG, attempts=8)), PROFILE))
        self.history(status=409)
        current = self.selected()
        ws.publish_generation(self.home, self.rows, PROFILE, name='.generation-new', now=NOW)
        self.history(current, 409)
        current = self.selected()
        with self.conn:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.samples[0].status',404) WHERE proxy=?",
                              (ADDRESS,))
        self.history(current, 409)

    def test_read_only_request_pins_the_same_transaction_as_measurement_verification(self):
        saved = self.observation(NOW - 2, latency_ms=10)
        self.save(saved)
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]

        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        before = files()
        self.assertEqual(self.history()['checks'], [check(NOW - 2, 10)])
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone()[0], version)
        self.assertEqual(files(), before)

        verify = self.app._verified_detail_record
        transactions = []

        def change_after_verification(conn, *args, **kwargs):
            result = verify(conn, *args, **kwargs)
            transactions.append(conn.in_transaction)
            with closing(sqlite3.connect(self.path)) as writer, writer:
                writer.execute("UPDATE observations SET verdict=json_set(verdict,'$.latency_ms',999) WHERE id=?",
                               (saved[0],))
            return result

        with patch.object(self.app, '_verified_detail_record', side_effect=change_after_verification):
            self.assertEqual(self.history()['checks'], [check(NOW - 2, 10)])
        self.assertEqual(transactions, [True])
        self.assertEqual(self.history()['checks'], [check(NOW - 2, 999)])
