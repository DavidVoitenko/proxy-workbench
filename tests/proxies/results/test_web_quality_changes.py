"""Authenticated, read-only endpoint changes across adjacent quality windows."""
from collections import Counter
from contextlib import closing
import json
import math
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality
from tests.support import web_support as ws


ROUTE = '/api/quality/changes'
NOW = 1_800_000_000.375
DAY = 86400
PROFILE = ws.profile_id()
GROUPS = ('regressed', 'recovered', 'steady_pass', 'steady_fail', 'only_current', 'only_previous')
A, B, C, D, E = (f'http://192.0.2.{i}:8080' for i in range(1, 6))
F = 'socks5://[2001:db8::1]:8080'


def check(at, ms=None, reason=None):
    return dict(at=at, passed=reason is None, latency_ms=ms, reason=reason)


def change(proxy, group, previous, current):
    return dict(proxy=proxy, group=group, previous=previous, current=current)


class QualityChangesTests(unittest.TestCase):
    def setUp(self):
        # The publication supplies scope. Historical endpoints need not be ranked today.
        self.home = ws.build_data([ws.measurement(A, now=NOW)], now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        self.conn = sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.sequence = 0
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app, self.client = server.app, server.client
        self.clock = self.enterContext(patch.object(quality, 'time')).time
        self.clock.return_value = NOW

    def save(self, proxy, at, *, passed=True, raw=None, **fields):
        endpoint = db.upsert_endpoint(self.conn, proxy)
        vault = 'PRIVATE-vault-' + endpoint
        self.conn.execute('INSERT OR IGNORE INTO accesses(id, endpoint_id, mode, secret_ref, access_revision) '
                          'VALUES (?, ?, ?, ?, ?)', (vault, endpoint, 'manual', 'PRIVATE-reference', 71))
        row = ws.measurement(proxy, checked_at=at, latency=17, samples=[], now=NOW)
        row.update(history={'last_ok': at if passed else None}, note='PRIVATE-note', tags=['PRIVATE-tag'])
        row.update(fields)
        self.sequence += 1
        self.conn.execute('''INSERT INTO observations(id, endpoint_id, access_id, access_revision,
                            profile_id, profile_revision, started_at, finished_at, verdict)
                            VALUES (?,?,?,?,?,?,?,?,?)''',
                          (f'PRIVATE-{self.sequence}', endpoint, vault, 71, PROFILE, 1, at, at,
                           json.dumps(row) if raw is None else raw))

    def post(self, body, status=200, **options):
        self.conn.commit()
        response = self.client.post(ROUTE, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE-', 'SOURCE_', PROFILE, 'public-base', db.endpoint_id(A), str(self.home),
                       'Traceback', 'sqlite3.', 'example.com', 'example.org'):
            self.assertNotIn(marker, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            self.assertNotIn(A, response.text)
            if status == 409:
                self.assertEqual(data['code'], 'snapshot_unavailable')
        return data

    def assert_changes(self, *expected, days=1, collection='', limited=False):
        body = dict(days=days, collection=collection)
        data = self.post(body)
        rows = data.pop('rows')
        self.assertCountEqual(rows, expected)
        for row in rows:
            for item in (row['previous'], row['current']):
                if item is not None:
                    self.assertIs(type(item['passed']), bool)
                    self.assertIsNot(type(item['latency_ms']), bool)
        counts = Counter(row['group'] for row in expected)
        self.assertIs(data['limited'], limited)
        self.assertTrue(all(type(v) is int for v in data['totals'].values()))
        self.assertEqual(data, dict(days=days, start=NOW - days * DAY, end=NOW,
                                    previous_start=NOW - 2 * days * DAY, limited=limited,
                                    totals={key: counts[key] for key in GROUPS}))

        summary = self.client.get('/api/quality', params=dict(body, compare='previous'))
        self.assertEqual(summary.status_code, 200, summary.text[:200])
        for marker in (A, F, '192.0.2.', 'PRIVATE-', PROFILE):
            self.assertNotIn(marker, summary.text)
        dashboard = summary.json()
        comparison = dashboard['comparison']
        for field in ('days', 'start', 'end'):
            self.assertEqual(data[field], dashboard[field])
        self.assertEqual(data['previous_start'], comparison['start'])
        self.assertEqual(data['limited'], comparison['limited'])
        for key in ('regressed', 'recovered'):
            self.assertEqual(counts[key], comparison[key])
        matched = len(rows) - counts['only_previous'] - counts['only_current']
        self.assertEqual(matched, comparison['matched'])
        for window in ('current', 'previous'):
            self.assertEqual(matched + counts['only_' + window], comparison[window + '_unique'])

    def test_six_groups_latest_time_then_write_order_and_no_inferred_failure(self):
        start = NOW - DAY
        prior = math.nextafter(start, -math.inf)
        self.save(A, prior, passed=False)
        self.save(A, prior, latency_ms=0)
        self.save(A, prior - 10, passed=False)
        self.save(A, start, passed=False, error_code='DNS_TIMEOUT')
        self.save(B, prior, passed=False, error='SOURCE_PRIVATE_MARKER')
        self.save(B, NOW, passed=False)
        self.save(B, NOW, latency_ms=0.125, error='PRIVATE-ignored')
        self.save(B, start, passed=False)
        self.save(C, NOW - 2 * DAY)
        self.save(C, start)
        self.save(D, prior, passed=False, error='HTTP_429')
        self.save(D, NOW, passed=False, samples=[dict(ok=True, status=407),
                                                dict(ok=False, status=503, error='PRIVATE-upstream')])
        self.save(E, NOW, passed=False, error='HTTP_403')
        self.save(E, math.nextafter(NOW - 2 * DAY, -math.inf))
        self.save(F, prior)
        self.save(F, math.nextafter(NOW, math.inf), passed=False)
        self.assert_changes(
            change(A, 'regressed', check(prior, 0), check(start, reason='dns')),
            change(B, 'recovered', check(prior, reason='other'), check(NOW, 0.125)),
            change(C, 'steady_pass', check(NOW - 2 * DAY, 17), check(start, 17)),
            change(D, 'steady_fail', check(prior, reason='rate_limit'), check(NOW, reason='http5')),
            change(E, 'only_current', None, check(NOW, reason='http4')),
            change(F, 'only_previous', check(prior, 17), None))

    def test_periods_collection_membership_exclusions_and_saved_scope(self):
        collection = db.create_collection(self.conn, 'PRIVATE-list')
        self.save(A, NOW - 8 * DAY, passed=False, error_code='TCP_TIMEOUT')
        self.save(A, NOW - 7 * DAY)
        self.save(B, NOW - 1)
        self.save(C, NOW - 8 * DAY)
        self.save(C, NOW - 1)
        for proxy in (A, C):
            db.add_member(self.conn, collection, db.endpoint_id(proxy))
        db.add_scope_exclusion(self.conn, C)
        for at in (NOW, NOW - 8 * DAY):
            for bad in (dict(access_id='PRIVATE-other'), dict(access_revision=2), dict(access_revision=True),
                        dict(profile_id='PRIVATE-other'), dict(profile_revision=True), dict(profile_revision=2),
                        dict(network_id='PRIVATE-other'), dict(collection_id=collection), dict(checked_at=at + 1),
                        dict(endpoint_id=db.endpoint_id(B)), dict(history={}), dict(history={'last_ok': at + 1}),
                        dict(raw='{PRIVATE-broken')):
                self.save(A, at, latency_ms=999, **bad)
        latest = check(NOW - 7 * DAY, 17)
        previous = check(NOW - 8 * DAY, reason='tcp')
        self.assert_changes(change(B, 'only_current', None, check(NOW - 1, 17)))
        self.assert_changes(change(A, 'recovered', previous, latest), days=7, collection=collection)
        self.assert_changes(change(A, 'only_current', None, latest), days=30, collection=collection)

    def test_no_unsafe_addresses_even_with_matching_hash_and_no_invalid_latency(self):
        for proxy in ('http://PRIVATE-user:PRIVATE-data@192.0.2.9:8080', A + '/PRIVATE-path', A + '#PRIVATE',
                      A + '?PRIVATE', A + '\n', ' ' + A, 'file://192.0.2.9:8080', 'http://192.0.2.9:65536'):
            self.save(proxy, NOW)
            self.save(proxy, NOW - 2 * DAY)
        expected = []
        for i, ms in enumerate((True, False, -1, None, '42', {}, [], math.inf, math.nan, 10 ** 400), 10):
            proxy = f'http://192.0.2.{i}:8080'
            self.save(proxy, NOW, latency_ms=ms)
            expected.append(change(proxy, 'only_current', None, check(NOW)))
        data = self.post(dict(days=1, collection=''))
        self.assertCountEqual(data['rows'], expected)
        self.assertTrue(data['limited'])
        self.assertEqual(data['totals'], dict.fromkeys(GROUPS, 0) | {'only_current': len(expected)})

    def test_limits_apply_to_either_period_and_do_not_spend_the_other_byte_budget(self):
        prior = NOW - 2 * DAY
        self.save(A, NOW)
        self.save(A, prior, note='x' * 5000)
        current = change(A, 'only_current', None, check(NOW, 17))
        with patch.object(quality, 'BYTE_LIMIT', 4096):
            self.assert_changes(current, limited=True)
        self.conn.execute('DELETE FROM observations WHERE started_at=?', (prior,))
        self.save(B, NOW, note='x' * 5000)
        with patch.object(quality, 'VERDICT_LIMIT', 4096):
            self.assert_changes(current, limited=True)
        self.save(A, prior)
        with patch.object(quality, 'ROW_LIMIT', 1):
            self.assert_changes(change(A, 'only_previous', check(prior, 17), None), limited=True)

    def test_authentication_and_exact_input_contract(self):
        body = dict(days=1, collection='')
        self.save(A, NOW)
        self.assertEqual(self.client.get(ROUTE, params=body).status_code, 404)
        malformed = self.client.post(ROUTE, content=b'{"PRIVATE-field":')
        self.assertEqual(malformed.status_code, 400)
        self.assertNotIn('PRIVATE-', malformed.text)
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.post(body, 403, headers=headers)
        for bad in ([], {}, {'days': 7}, {'collection': ''}, dict(body, compare='previous'),
                    *(dict(body, days=v) for v in (True, False, 1.0, '7', 2, -1, None, [], {})),
                    *(dict(body, collection=v) for v in (False, None, 1, [], {}, ' ', ' public-base',
                                                         'public-base ', 'PRIVATE-missing', 'x' * 129))):
            with self.subTest(body=bad):
                self.post(bad, 400)

    def test_no_observations_is_distinct_from_unavailable_snapshot(self):
        self.assert_changes()
        self.conn.execute('DROP TABLE observations')
        self.assert_changes()
        body = dict(days=7, collection='')
        self.conn.execute("UPDATE profiles SET config='{PRIVATE-broken'")
        self.post(body, 409)
        self.conn.execute('UPDATE profiles SET config=?', (json.dumps(ws.PROFILE_CONFIG),))
        self.assert_changes()
        (self.home / 'exports' / 'current.json').write_text('{"generation":".generation-PRIVATE-missing"}')
        self.post(body, 409)
        (self.home / 'exports').rename(self.home / 'past')
        self.post(body, 409)

    def test_read_only_one_clock_and_one_snapshot_even_if_a_writer_commits_between_windows(self):
        self.save(A, NOW - 2 * DAY)
        self.save(A, NOW)
        self.conn.commit()
        body = dict(days=1, collection='')

        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        before = files()
        with patch.object(self.app, 'start', side_effect=AssertionError('unexpected job')), \
                patch.object(proxytool, 'request_once', side_effect=AssertionError('unexpected probe')), \
                patch.object(self.app, 'read_connection', wraps=self.app.read_connection) as opened:
            original = self.post(body)
        self.assertEqual(original['totals']['steady_pass'], 1)
        self.clock.assert_called_once_with()
        opened.assert_called_once_with()
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone()[0], version)
        self.assertEqual(files(), before)

        read = quality._read
        transactions = []

        def write_after_first_read(conn, *args, **kwargs):
            result = read(conn, *args, **kwargs)
            transactions.append((conn, conn.in_transaction))
            if len(transactions) == 1:
                with closing(sqlite3.connect(self.path)) as writer, writer:
                    writer.execute("UPDATE observations SET verdict=json_set(verdict, '$.latency_ms', 999)")
            return result

        with patch.object(quality, '_read', side_effect=write_after_first_read):
            self.assertEqual(self.post(body), original)
        self.assertEqual(len(transactions), 2)
        self.assertIs(transactions[0][0], transactions[1][0])
        self.assertTrue(all(active for _, active in transactions))
        self.assert_changes(change(A, 'steady_pass', check(NOW - 2 * DAY, 999), check(NOW, 999)))
