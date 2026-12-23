"""Saved target diagnostics through the authenticated loopback Results API."""
from contextlib import closing
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


ROUTE = '/api/results/target-health'
ISSUES = '/api/results/target-issues'
NOW = 1_800_000_000
CATEGORIES = ('passed_rows', 'failed_rows', 'mixed_rows', 'missing_rows', 'skipped_rows')
REASONS = {'rate_limit', 'proxy_auth', 'http_5xx', 'http_4xx', 'http_3xx', 'timeout', 'dns',
           'tls', 'connect', 'assertion', 'response_limit', 'other'}


def sample(target, ok, **extra):
    return dict(target=target, ok=ok, **extra)


def row(i, **fields):
    result = ws.measurement(f'http://item{i:03}.invalid:8080', now=NOW)
    return dict(result, **fields)


def target(index, **fields):
    metrics = dict(target=index, passed_rows=0, failed_rows=0, mixed_rows=0, skipped_rows=0, missing_rows=0,
                   attempts=0, successes=0, comparable=0, isolated=0, signal=False, reasons={})
    metrics.update(fields)
    return metrics


class TargetHealthTests(unittest.TestCase):
    def start(self, rows, *, publish=True, config=None):
        self.home = ws.build_data(rows, now=NOW, publish=publish, config=config)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app, self.client = server.app, server.client
        clock = patch.object(gui.time, 'time', return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def table(self, query, offset=0):
        response = self.client.post('/api/results/query', json=dict(query=dict(query, offset=offset, limit=50)))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def ticket(self, mode='all', **query):
        return dict(query=query, mode=mode, scope_digest=self.table(query)['scope_digest'])

    def health(self, body, status=200, code=None, **options):
        response = self.client.post(ROUTE, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', 'example.com', 'example.org', 'Example service', 'Second service',
                        'item00', '.invalid', ws.profile_id(), str(self.home), 'sqlite3.', 'Traceback', 'malformed JSON'):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            if code:
                self.assertEqual(data['code'], code)
            return data
        self.assertEqual(set(data), {'mode', 'rows', 'addresses', 'aborted_rows', 'invalid_samples', 'targets'})
        self.assertEqual(data['mode'], body['mode'])
        for index, item in enumerate(data['targets']):
            self.assertEqual(set(item), set(target(index)))
            self.assertEqual(item['target'], index)
            self.assertEqual(sum(item[k] for k in CATEGORIES), data['rows'])
            self.assertLessEqual(item['isolated'], item['comparable'])
            self.assertLessEqual(item['comparable'], data['addresses'])
            self.assertIs(type(item['signal']), bool)
            self.assertLessEqual(item['reasons'].keys(), REASONS)
            self.assertTrue(all(type(value) is int and value > 0 for value in item['reasons'].values()))
            self.assertEqual(sum(item['reasons'].values()), item['attempts'] - item['successes'])
        return data

    def files(self):
        return {p.relative_to(self.home): ws.file_snapshot(p)
                for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

    def issues(self, body, status=200, code=None, **options):
        response = self.client.post(ISSUES, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', 'example.com', 'example.org', ws.profile_id(), str(self.home),
                        'sqlite3.', 'Traceback'):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertNotIn('.invalid', response.text)
            self.assertIn('error', data)
            if code:
                self.assertEqual(data['code'], code)
            return
        fields = {'mode', 'target', 'kind', 'reason', 'offset', 'limit'}
        self.assertEqual(set(data), fields | {'total', 'rows'})
        for key in fields:
            self.assertEqual(data[key], body[key])
        self.assertIs(type(data['total']), int)
        self.assertEqual(len(data['rows']), min(data['limit'], max(0, data['total'] - data['offset'])))
        for item in data['rows']:
            self.assertEqual(set(item), {'proxy', 'detail_token', 'kind', 'attempts', 'successes',
                                         'reasons', 'access_revision'})
            self.assertIsInstance(item['detail_token'], str)
            self.assertTrue(item['detail_token'])
            self.assertIn(type(item['access_revision']), (int, type(None)))
            self.assertIs(type(item['attempts']), int)
            self.assertIs(type(item['successes']), int)
            self.assertLessEqual(item['reasons'].keys(), REASONS)
            self.assertTrue(all(type(n) is int and n > 0 for n in item['reasons'].values()))
            self.assertEqual(sum(item['reasons'].values()), item['attempts'] - item['successes'])
            if item['kind'] in ('missing', 'skipped'):
                self.assertEqual((item['attempts'], item['successes']), (0, 0))
        return data

    def test_issue_categories_and_reason_filters_match_only_valid_attempts_of_one_target(self):
        rows = [
            row(1, samples=[sample(0, False, status=407), sample(1, True, attempt=1),
                            sample(1, False, attempt=2, status=429, error='PRIVATE-upstream'),
                            sample(1, False, status=429), sample(1, False, status=503),
                            sample(1, True, attempt=3), sample(1, False, attempt=3, status=407),
                            sample(1, False, attempt=0), sample(1, False, kind='handshake')]),
            row(2, samples=[sample(0, False, status=429), sample(1, False, status=407)]),
            row(3, samples=[sample(1, True, evidence='tcp_open'), sample(1, 'PRIVATE-invalid')]),
            row(4, aborted=True, samples=[sample(0, True)]),
            row(5, samples=[sample(1, True)]),
            row(6, mode='tcp', samples=[sample(1, False, status=503)]),
        ]
        self.start(rows)
        ticket = self.ticket(view='all')
        summary = self.health(ticket)['targets'][1]
        body = dict(ticket, target=1, kind='issues', reason='', offset=0, limit=50)
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer, \
                patch.object(self.app, 'start', side_effect=AssertionError('unexpected job')), \
                patch.object(proxytool, 'request_once', side_effect=AssertionError('unexpected request')):
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = self.files()
            result = self.issues(body)
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(self.files(), before)
        self.assertEqual(result['total'], summary['failed_rows'] + summary['mixed_rows'])
        self.assertEqual([(r['kind'], r['attempts'], r['successes'], r['reasons']) for r in result['rows']], [
            ('mixed', 4, 1, dict(rate_limit=2, http_5xx=1)), ('failed', 1, 0, dict(proxy_auth=1))])
        for kind, indices in [('failed', [2]), ('mixed', [1]), ('missing', [3, 6]), ('skipped', [4])]:
            page = self.issues(dict(body, kind=kind))
            self.assertEqual(page['total'], summary[kind + '_rows'])
            self.assertEqual([(r['proxy'], r['kind']) for r in page['rows']],
                             [(rows[i - 1]['proxy'], kind) for i in indices])
        # A reason selects a measurement once and preserves its other failures.
        self.assertEqual(self.issues(dict(body, reason='rate_limit'))['rows'], result['rows'][:1])
        self.assertEqual(self.issues(dict(body, reason='proxy_auth', kind='mixed'))['total'], 0)
        self.assertEqual(self.issues(dict(body, reason='proxy_auth', kind='failed'))['rows'], result['rows'][1:])

    def test_issue_pages_keep_filtered_scope_and_sign_revisions_across_page_boundary(self):
        rows = {i: row(i, latency=100 - i, country='FR' if i == 51 else 'DE', published=i != 54,
                       valid_until=NOW - 1 if i == 5 else NOW + 300, samples=[sample(0, False, status=407)])
                for i in range(60, 0, -1)}
        self.start(list(rows.values()))
        self.app.annotations.write(dict(entries={r['proxy']: dict(favorite=i != 52, note='PRIVATE-note')
                                                 for i, r in rows.items()}))
        original = rows[50]
        extra = [sample(0, False, status=429), sample(0, True)]
        with closing(sqlite3.connect(self.path)) as conn, conn:
            db.add_scope_exclusion(conn, rows[53]['proxy'])
            fixture.store_result(conn, (ws.profile_id(), original['proxy'], dict(original, samples=extra)),
                                 access_revision=2)
        ticket = self.ticket(view='fresh', sort='speed', country='DE', mark='favorite')
        body = dict(ticket, target=0, kind='issues', reason='', offset=0, limit=50)
        for mode, tab in [('all', 'all'), ('view', 'fresh')]:
            query = dict(ticket['query'], view=tab)
            expected = sorted((r['proxy'], r['access_revision']) for offset in (0, 50)
                              for r in self.table(query, offset)['rows'])
            summary = self.health(dict(ticket, mode=mode))['targets'][0]
            first = self.issues(dict(body, mode=mode))
            second = self.issues(dict(body, mode=mode, offset=50))
            self.assertEqual(first['total'], summary['failed_rows'] + summary['mixed_rows'])
            self.assertEqual(second['total'], len(expected))
            self.assertGreater(len(expected), 50)
            self.assertEqual([(r['proxy'], r['access_revision']) for r in first['rows'] + second['rows']], expected)
            if mode == 'all':
                pair = [first['rows'][-1], second['rows'][0]]
                self.assertEqual([r['proxy'] for r in pair], [original['proxy']] * 2)
                self.assertNotEqual(pair[0]['detail_token'], pair[1]['detail_token'])
                for revision, item in enumerate(pair, 1):
                    response = self.client.post('/api/result-detail', json=dict(
                        proxy=item['proxy'], detail_token=item['detail_token'], query=ticket['query']))
                    self.assertEqual(response.status_code, 200)
                    detail = response.json()
                    self.assertEqual(detail['access_revision'], revision)
                    self.assertEqual(detail['samples'], original['samples'] if revision == 1 else extra)
        self.assertEqual(self.issues(dict(body, offset=1000))['rows'], [])

    def test_issue_requests_reject_bad_fields_and_stale_or_unauthorized_scopes(self):
        self.start([row(1, samples=[sample(0, False, error='PRIVATE-upstream')])])
        body = dict(self.ticket(view='all'), target=0, kind='issues', reason='', offset=0, limit=50)
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.issues(body, 403, headers=headers)
        for field in body:
            self.issues({key: value for key, value in body.items() if key != field}, 400)
        for invalid in (dict(extra=1), dict(mode='other'), dict(query=dict(offset=1)), dict(target=True),
                        dict(target=-1), dict(target=2), dict(kind='passed'), dict(reason='PRIVATE-code'),
                        dict(kind='missing', reason='timeout'), dict(kind='skipped', reason='other'),
                        dict(offset=False), dict(offset=-1), dict(limit=True), dict(limit=0), dict(limit=51)):
            self.issues(dict(body, **invalid), 400)
        duplicate = '{"target":1,' + json.dumps(body)[1:]
        self.issues(None, 400, content=duplicate, headers={'Content-Type': 'application/json'})
        self.issues(dict(body, scope_digest='PRIVATE-stale'), 409, 'scope_changed')
        self.issues(dict(body, query=dict(view='fresh')), 409, 'scope_changed')
        (self.home / 'exports' / 'current.json').write_text(
            '{"generation":".generation-PRIVATE-missing"}', encoding='utf-8')
        self.issues(body, 409, 'snapshot_unavailable')

    def test_invalid_and_duplicate_attempts_missing_skipped_and_legacy_samples(self):
        bad = [None, 'PRIVATE-junk', {}, sample(True, True), sample('0', True), sample(0.0, False),
               sample(-1, True), sample(2, True), sample(1, 1), sample(0, None)]
        bad.extend(sample(1, True, attempt=value) for value in (True, 0, -1, 1.5, None, '1'))
        legacy = row(3, aborted=1)
        legacy.pop('samples')
        self.start([
            row(1, samples=[
                sample(0, True, attempt=1), sample(0, False, attempt=1, status=500), sample(0, False, attempt=1),
                sample(0, True, attempt=17), sample(0, False, status=429), sample(0, True),
                sample(1, True, attempt=1)]),
            row(2, samples=[sample(0, False, status=407), *bad], aborted=True),
            legacy, row(4, samples=None, aborted=True), row(5, samples={'PRIVATE-key': 1}), row(6, samples=[]),
            row(7, samples=[sample(0, True, attempt=3), sample(0, 'bad', attempt=3)], aborted=True),
        ])
        result = self.health(self.ticket(view='all'))
        self.assertEqual(result, dict(mode='all', rows=7, addresses=7, aborted_rows=3,
                                      invalid_samples=len(bad) + 3 + 1 + 2, targets=[
            target(0, mixed_rows=1, failed_rows=1, missing_rows=3, skipped_rows=2, attempts=4, successes=2,
                   comparable=1, reasons=dict(rate_limit=1, proxy_auth=1)),
            target(1, passed_rows=1, missing_rows=3, skipped_rows=3, attempts=1, successes=1, comparable=1),
        ]))

    def test_failure_reasons_are_fixed_buckets_not_user_supplied_text(self):
        errors = [dict(status=n, error='PRIVATE-upstream') for n in (429, 407, 500, 599, 401, 403, 300, 399)]
        errors.extend([dict(error='ReadTimeout'), dict(error_code='DNS_TIMEOUT'), dict(error_code='TCP_TIMEOUT'),
                       dict(error_code='DNS_ERROR', error='PRIVATE-dns'), dict(error='SSLError'),
                       dict(error_code='TCP_REFUSED'), dict(error='ConnectError'), dict(error_code='HANDSHAKE_ERROR'),
                       dict(status=200, error='CONTENT_MISMATCH'), dict(error_code='HASH_MISMATCH'),
                       dict(status=404, error='CONTENT_MISMATCH'), dict(status=302, error='BODY_TOO_LARGE'),
                       dict(error='PRIVATE-free text'), dict(error_code='PRIVATE-unknown'), dict(status='429')])
        attempts = [sample(0, False, attempt=i, **error) for i, error in enumerate(errors, 1)]
        attempts.append(sample(1, True, status=503, error='PRIVATE-never-count-this'))
        self.start([row(1, samples=attempts, note='PRIVATE-note')])
        reasons = dict(rate_limit=1, proxy_auth=1, http_5xx=2, http_4xx=2, http_3xx=2, timeout=3,
                       dns=1, tls=1, connect=3, assertion=3, response_limit=1, other=3)
        data = self.health(self.ticket(view='all'))
        self.assertEqual(data['targets'], [
            target(0, failed_rows=1, attempts=len(errors), comparable=1, isolated=1, reasons=reasons),
            target(1, passed_rows=1, attempts=1, successes=1),
        ])

    def test_connections_without_a_transfer_never_count_as_target_responses(self):
        self.start([
            row(1, mode='tcp'),
            row(2, evidence='handshake_ok', aborted=True),
            row(3, samples=[sample(0, True, kind='handshake'), sample(1, False, status=503)]),
            row(4, samples=[sample(0, True, mode='collect_only'), sample(1, True, evidence='tcp_open')]),
        ])
        self.assertEqual(self.health(self.ticket(view='all')), dict(
            mode='all', rows=4, addresses=4, aborted_rows=1, invalid_samples=7,
            targets=[target(0, missing_rows=3, skipped_rows=1),
                     target(1, failed_rows=1, missing_rows=2, skipped_rows=1, attempts=1, reasons=dict(http_5xx=1))]))

    def test_transport_only_profile_is_not_a_service_measurement(self):
        config = dict(ws.PROFILE_CONFIG, mode='tcp')
        self.start([row(1, profile_id=ws.profile_id(config))], config=config)
        ticket = self.ticket(view='all')
        self.health(ticket, 409, 'no_transfer')
        self.issues(dict(ticket, target=0, kind='issues', reason='', offset=0, limit=50), 409, 'no_transfer')

    def test_signal_uses_unique_addresses_same_row_evidence_and_success_in_any_revision(self):
        rows = [row(i, country='DE' if i < 5 else 'FR',
                    samples=[sample(0, i > 4, status=503 if i <= 4 else 200), sample(1, True)])
                for i in range(1, 7)]
        rows[5]['proxy'] = 'http://item006.invalid:8081'
        rows.append(row(7, samples=[sample(0, False)]))
        self.start(rows)

        def revision(original, samples):
            with closing(sqlite3.connect(self.path)) as conn, conn:
                fixture.store_result(conn, (ws.profile_id(), original['proxy'], dict(original, samples=samples)),
                                     access_revision=2)

        revision(rows[0], rows[0]['samples'])
        revision(rows[6], [sample(1, True)])  # Separate rows cannot corroborate each other.
        for filters, comparable, isolated, signal in [({'country': 'DE'}, 4, 4, False),
                                                       ({'q': ':8080'}, 5, 4, True), ({}, 6, 4, False)]:
            with self.subTest(filters=filters):
                data = self.health(self.ticket(view='all', **filters))
                self.assertGreater(data['rows'], data['addresses'])
                item = data['targets'][0]
                self.assertEqual((item['comparable'], item['isolated'], item['signal']),
                                 (comparable, isolated, signal))
        # A success for this target alone in another revision breaks isolation.
        revision(rows[1], [sample(0, True)])
        data = self.health(self.ticket(view='all', q=':8080'))
        item = data['targets'][0]
        self.assertEqual((item['comparable'], item['isolated'], item['signal']), (5, 3, False))

    def test_filtered_table_across_pages_before_and_after_overriding_the_active_tab(self):
        rows, marks = [], {}
        for i in range(1, 321):
            record = row(i, country='DE' if i % 11 else 'FR', speed=dict(mbps=i % 13), published=i != 1,
                         samples=[sample(0, True), sample(1, i % 2 == 0, status=404 if i % 2 else 200)])
            if i % 31 == 2:
                record['valid_until'] = NOW - 1
            if i % 31 == 3:
                record['error'] = 'PRIVATE-error'
            if i % 31 == 4:
                del record['checked_at'], record['valid_until']
            if i % 31 == 5:
                record['min_target_reliability'] = 0.1
            rows.append(record)
            marks[record['proxy']] = dict(favorite=i % 7 != 0, tags=['PRIVATE-tag'] if i % 17 else [],
                                          note='PRIVATE-note' if i % 23 else 'other')
        self.start(rows)
        self.app.annotations.write(dict(entries=marks))
        with closing(proxytool.open_db(self.path)) as conn, conn:
            group = db.create_collection(conn, 'PRIVATE-collection')
            for i, record in enumerate(rows, 1):
                if i % 19:
                    db.add_member(conn, group, db.endpoint_id(record['proxy']))
            db.add_scope_exclusion(conn, rows[7]['proxy'])
        query = dict(view='fresh', sort='speed', collection=group, q=':8080', tag='private-TAG',
                     mark='favorite', note_q='PRIVATE-', country='DE', quick='speed', min_success='0.8',
                     protocol='http', min_anonymity='any', max_latency=0, hosting='any')
        ticket = self.ticket(**query)
        totals = []
        for mode, tab in [('view', 'fresh'), ('all', 'all')]:
            page_query = dict(query, view=tab)
            first = self.table(page_query)
            n = first['total']
            self.assertGreater(n, 100)
            totals.append(n)
            selected = [r for offset in range(0, n, 50) for r in self.table(page_query, offset)['rows']]
            self.assertEqual(len(selected), n)
            successful = {r['proxy'] for r in rows if r['samples'][1]['ok']}
            passes = sum(r['proxy'] in successful for r in selected)
            result = self.health(dict(ticket, mode=mode))
            self.assertEqual(result, dict(mode=mode, rows=n, addresses=n, invalid_samples=0, aborted_rows=0,
                                          targets=[
                target(0, passed_rows=n, attempts=n, successes=n, comparable=passes),
                target(1, passed_rows=passes, failed_rows=n - passes, attempts=n, successes=passes,
                       comparable=n, isolated=n - passes, reasons=dict(http_4xx=n - passes)),
            ]))
        self.assertGreater(totals[1], totals[0])
        self.health(dict(ticket, query=dict(query, view='all')), 409, 'scope_changed')
        self.app.annotations.write(dict(entries={}))
        self.health(ticket, 409, 'scope_changed')

    def test_legacy_single_target_empty_match_and_unavailable_data(self):
        config = dict(ws.PROFILE_CONFIG, targets=ws.PROFILE_CONFIG['targets'][:1])
        profile = ws.profile_id(config)
        self.start([row(i, samples=[sample(0, False)], profile_id=profile) for i in range(1, 7)],
                   publish=False, config=config)
        ticket = self.ticket(view='all')
        self.assertEqual(self.health(ticket)['targets'], [
            target(0, failed_rows=6, attempts=6, reasons=dict(other=6))])
        self.assertEqual(self.health(self.ticket(view='all', q='not-there')),
                         dict(mode='all', rows=0, addresses=0, invalid_samples=0, aborted_rows=0, targets=[target(0)]))
        for raw in ('{PRIVATE-broken', '{}', '{"targets":[]}'):
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute('UPDATE profiles SET config=?', (raw,))
            self.health(ticket, 409, 'snapshot_unavailable')
        self.path.rename(self.home / 'past.sqlite3')
        self.health(ticket, 409, 'snapshot_unavailable')

    def test_bad_queries_session_and_digest_do_not_fall_back_to_another_scope(self):
        self.start([row(1)])
        ticket = self.ticket(view='fresh')
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.health(ticket, 403, headers=headers)
        for bad in ([], {}, dict(ticket, mode='other'), dict(ticket, extra=1), dict(ticket, scope_digest=''),
                    dict(ticket, query=[]), dict(ticket, query={'view': 'unknown-view'}),
                    dict(ticket, query={'offset': 1}), dict(ticket, query={'limit': 5}),
                    dict(ticket, query={'country': ['DE']}), dict(ticket, query={'PRIVATE-field': 'value'})):
            self.health(bad, 400)
        self.health(dict(ticket, scope_digest='PRIVATE-stale'), 409, 'scope_changed')
        ws.publish_generation(self.home, [row(1)], ws.profile_id(), now=NOW, name='.generation-new')
        self.health(ticket, 409, 'scope_changed')
        (self.home / 'exports' / 'current.json').write_text(
            '{"generation":".generation-PRIVATE-missing"}', encoding='utf-8')
        self.health(ticket, 409, 'snapshot_unavailable')

    def test_one_unordered_read_pass_with_one_clock_and_no_writes_or_probes(self):
        self.start([row(i, valid_until=NOW + 1) for i in range(1, 31)])
        ticket = self.ticket(mode='view', view='fresh', sort='quality')
        connect = self.app.read_connection
        admit = gui.admission.admit
        statements, moments = [], []

        def observed_connection():
            conn = connect()
            self.assertTrue(conn.in_transaction)
            conn.set_trace_callback(statements.append)
            return conn

        def inspect(row, scope, access, policy, now, **kwargs):
            moments.append(now)
            self.clock.return_value = NOW + 100
            return admit(row, scope, access, policy, now, **kwargs)

        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer, \
                patch.object(self.app, 'read_connection', side_effect=observed_connection) as opened, \
                patch.object(gui.admission, 'admit', side_effect=inspect), \
                patch.object(self.app, 'start', side_effect=AssertionError('unexpected job')) as job, \
                patch.object(proxytool, 'request_once', side_effect=AssertionError('unexpected request')) as probe:
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = self.files()
            data = self.health(ticket)
            self.assertEqual(data['rows'], 30)
            self.assertEqual(moments, [NOW] * 30)
            self.assertEqual(opened.call_count, 1)
            reads = [sql.upper() for sql in statements if ' FROM RESULTS ' in sql.upper()]
            self.assertEqual(len(reads), 1)
            self.assertNotIn('ORDER BY', reads[0])
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(self.files(), before)
            job.assert_not_called()
            probe.assert_not_called()
