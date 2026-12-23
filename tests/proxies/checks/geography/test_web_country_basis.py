"""Country selection across the local Results API and its aggregate readers."""
from collections import Counter
import csv
import gzip
import io
from itertools import product
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geo, geoip
from proxy_workbench.web import app as gui
from tests.support import web_support as ws


NOW = 1_800_000_000
NL4, DE4 = '198.51.100.1', '198.51.100.2'
NL6, DE6 = '2001:db8::1', '2001:db8::2'
BUCKETS = ('fresh', 'stale', 'failed', 'rejected', 'unknown')
OPTIONS = tuple(product(('endpoint', 'exit', 'either'), ('exclude', 'include_unverified', 'require_measurement')))
FIELDS = ('proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability')

# Expected endpoint, observed exit, time/quality classification, raw measurement.
# An unknown side is distinct from a known country outside the include list.
CASES = [
    ('DE', 'NL', 'fresh', dict(exit_ip=NL4, exit_country='FR', anonymity=dict(exit_ip=DE4))),
    ('NL', 'DE', 'fresh', dict(anonymity=dict(exit_ip=DE6))),
    ('NL', 'NL', 'fresh', dict(anonymity=dict(exit_ip=NL4))),
    (None, None, 'fresh', {}),
    (None, 'NL', 'fresh', dict(exit_ip=NL6)),
    ('DE', None, 'fresh', {}),
    (None, 'DE', 'fresh', dict(exit_ip=DE4)),
    ('NL', None, 'fresh', {}),
    ('DE', 'DE', 'fresh', dict(exit_ip=DE6)),
    ('FR', 'NL', 'fresh', dict(exit_ip='203.0.113.1', exit_country='NL')),
    (None, 'NL', 'fresh', dict(exit_country='NL')),
    ('FR', 'NL', 'stale', dict(anonymity=dict(exit_ip=NL6))),
    ('DE', 'NL', 'failed', dict(exit_ip=NL4)),
    ('NL', 'NL', 'unknown', dict(exit_country='NL')),
    ('DE', 'NL', 'rejected', dict(exit_ip=NL6)),
    ('NL', 'DE', 'stale', dict(exit_country='DE')),
    ('NL', None, 'fresh', dict(exit_country='invalid')),
    (None, 'NL', 'fresh', dict(exit_ip='not-an-ip', anonymity=dict(exit_ip=NL6))),
]


def address(i):
    return f'http://192.0.2.{i}:8080'


def selected(basis, unknown):
    criterion = geo.CountryCriterion(include=('NL',), basis=basis, unknown=unknown)
    matches = {}
    for i, (endpoint, exit_code, _, _) in enumerate(CASES, 1):
        decision = geo.evaluate(criterion, geo.CountryFact.of(endpoint, 'source'),
                                geo.CountryFact.of(exit_code, 'observed_exit'), now=NOW)
        if not decision.matched:
            continue
        if decision.unknown:
            reason = 'needs_measurement' if decision.needs_measurement else 'unverified'
        elif basis != 'either':
            reason = basis
        elif endpoint == exit_code == 'NL':
            reason = 'both'
        else:
            reason = 'endpoint' if endpoint == 'NL' else 'exit'
        matches[i] = reason
    return matches


def totals(indices):
    counts = Counter(CASES[i - 1][2] for i in indices)
    return {bucket: counts[bucket] for bucket in BUCKETS}


class CountryBasisTests(unittest.TestCase):
    def setUp(self):
        rows = []
        for i, (country, _, bucket, extra) in enumerate(CASES, 1):
            row = ws.measurement(address(i), country=None if i == 12 else country, now=NOW, latency=i,
                                 age=3600 if bucket == 'stale' else 60,
                                 error='UNREACHABLE' if bucket == 'failed' else None,
                                 reliability=0.1 if bucket == 'rejected' else 1)
            if bucket == 'unknown':
                del row['checked_at'], row['valid_until']
            rows.append(dict(row, **extra))
        self.home = ws.build_data(rows, now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        path = geoip.default_path(self.home)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt', encoding='utf-8') as output:
            for ip, code in ((NL4, 'NL'), (DE4, 'DE'), (NL6, 'NL'), (DE6, 'DE'), ('192.0.2.12', 'FR')):
                output.write(f'{ip},{ip},{code}\n')
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        clock = patch.object(gui.time, 'time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)

    def get(self, **query):
        response = self.client.get('/api/results', params=dict(sort='speed', **query))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def post(self, path, body):
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response

    def test_all_nine_country_rules_match_the_criterion_before_admission_and_paging(self):
        for basis, policy in OPTIONS:
            filters = dict(country='NL', country_basis=basis, country_unknown=policy)
            eligible = selected(basis, policy)
            for view in ('all', 'fresh'):
                with self.subTest(basis=basis, unknown=policy, view=view):
                    query = dict(filters, view=view, explain=1, regions=1)
                    page = self.get(**query)
                    wanted = [i for i in eligible if view == 'all' or CASES[i - 1][2] == view]
                    self.assertEqual([r['proxy'] for r in page['rows']], list(map(address, wanted)))
                    self.assertEqual(page['total'], len(wanted))
                    self.assertEqual(page['counts'], dict(totals(eligible), all=len(eligible)))
                    self.assertEqual(page['filter_stats']['hidden']['country'], len(CASES) - len(eligible))
                    for i, record in zip(wanted, page['rows']):
                        endpoint, exit_code, bucket, _ = CASES[i - 1]
                        self.assertEqual((record['country'], record['exit_country']), (endpoint, exit_code))
                        self.assertEqual((record['country_match'], record['freshness']), (eligible[i], bucket))
                    # Regions describe the endpoints of every match, even when
                    # the current page shows one row or the exit was decisive.
                    single = self.get(**query, limit=1, offset=1)
                    self.assertEqual(single['rows'], page['rows'][1:2])
                    self.assertEqual(single['regions'], page['regions'])
                    self.assertEqual(sum(r['total'] for r in page['regions']), len(wanted))
                    for region in page['regions']:
                        group = [i for i in wanted if CASES[i - 1][0] == region['country']]
                        self.assertEqual(region, dict(totals(group), country=region['country'], total=len(group)))

    def test_default_endpoint_filter_and_unfiltered_country_fields(self):
        plain = self.get(view='all')
        self.assertEqual([(r['country'], r['exit_country']) for r in plain['rows']],
                         [(endpoint, exit_code) for endpoint, exit_code, _, _ in CASES])
        default = self.get(view='all', country='NL')
        explicit = self.get(view='all', country='NL', country_basis='endpoint', country_unknown='exclude')
        self.assertEqual(default, explicit)
        self.assertEqual([r['proxy'] for r in default['rows']], list(map(address, selected('endpoint', 'exclude'))))
        for view in BUCKETS:
            with self.subTest(view=view):
                page = self.get(view=view, country='NL', country_basis='exit')
                expected = [address(i) for i in selected('exit', 'exclude') if CASES[i - 1][2] == view]
                self.assertEqual([r['proxy'] for r in page['rows']], expected)

    def test_stored_exit_country_remains_usable_without_geo_database_or_exit_ip(self):
        with patch.object(self.server.app, 'geo', return_value=None):
            page = self.get(view='all', country='NL', country_basis='exit')
            self.assertEqual([r['proxy'] for r in page['rows']], list(map(address, (10, 11, 14))))
            self.assertEqual([r['country'] for r in page['rows']], ['FR', None, 'NL'])
            self.assertTrue(all(r['exit_country'] == 'NL' and r['country_match'] == 'exit' for r in page['rows']))

    def test_repeated_ipv4_and_ipv6_exits_share_one_local_lookup_per_query(self):
        database = self.server.app.geo()
        self.server.app.export_status()
        with patch.object(database, 'lookup', wraps=database.lookup) as lookup:
            self.get(view='all', country='NL', country_basis='either',
                     country_unknown='include_unverified', regions=1, explain=1)
        requests = Counter(call.args[0] for call in lookup.call_args_list)
        for raw_ip in (NL4, NL6, DE4, DE6, '203.0.113.1'):
            self.assertEqual(requests[raw_ip], 1)

    def test_either_never_treats_a_known_mismatch_as_missing_or_triggers_a_probe(self):
        with patch.object(self.server.app, 'start', side_effect=AssertionError('unexpected job')) as job, \
                patch.object(gui.core, 'request_once', side_effect=AssertionError('unexpected request')) as probe:
            page = self.get(view='all', country='NL', country_basis='either',
                            country_unknown='require_measurement', explain=1)
            job.assert_not_called()
            probe.assert_not_called()
        reasons = {r['proxy']: r['country_match'] for r in page['rows']}
        self.assertEqual(reasons[address(4)], 'needs_measurement')  # Neither country is known.
        self.assertNotIn(address(6), reasons)  # Known German endpoint, exit unknown.
        self.assertNotIn(address(7), reasons)  # Endpoint unknown, known German exit.
        self.assertNotIn(address(9), reasons)  # Both are German.
        self.assertEqual(page['filter_stats']['hidden']['country'], 3)
        multi = self.get(view='all', country='DE,NL', country_basis='either')
        known = {r['proxy']: r['country_match'] for r in multi['rows']}
        self.assertEqual(known[address(1)], 'both')
        self.assertEqual(known[address(2)], 'both')
        self.assertEqual(known[address(10)], 'exit')
        self.assertNotIn(address(4), known)

    def test_fresh_download_matches_every_filtered_page_and_keeps_endpoint_file_schema(self):
        for basis, policy in OPTIONS:
            with self.subTest(basis=basis, unknown=policy):
                query = dict(view='fresh', country='NL', country_basis=basis, country_unknown=policy,
                             sort='speed', limit=1, offset=1)
                page = self.post('/api/results/query', dict(query=dict(query, fresh_file=1))).json()
                wanted = [i for i in selected(basis, policy) if CASES[i - 1][2] == 'fresh']
                self.assertEqual(page['fresh_file']['rows'], len(wanted))
                body = dict(query=query, scope_digest=page['scope_digest'])
                records = self.post('/api/results/fresh-download', dict(body, format='json')).json()
                self.assertEqual([(r['proxy'], r['country']) for r in records],
                                 [(address(i), CASES[i - 1][0]) for i in wanted])
                self.assertTrue(all(set(r) == set(FIELDS) for r in records))
                file = self.post('/api/results/fresh-download', dict(body, format='csv'))
                reader = csv.DictReader(io.StringIO(file.content.decode('utf-8-sig')))
                self.assertEqual(reader.fieldnames, list(FIELDS))
                self.assertEqual([(r['proxy'], r['country']) for r in reader],
                                 [(address(i), CASES[i - 1][0] or '') for i in wanted])

    def test_views_target_health_and_bulk_copy_use_the_same_country_selection(self):
        for policy in ('exclude', 'include_unverified', 'require_measurement'):
            with self.subTest(unknown=policy):
                views, groups = [], []
                for basis in ('endpoint', 'exit', 'either'):
                    query = dict(view='fresh', sort='speed', country='NL', country_basis=basis, country_unknown=policy)
                    saved = self.post('/api/views/manage', dict(op='create', name=basis + policy, query=query,
                                                                columns=['proxy', 'country'])).json()['view']
                    views.append(dict(id=saved['id'], revision=saved['revision']))
                    matches = selected(basis, policy)
                    fresh = {i for i in matches if CASES[i - 1][2] == 'fresh'}
                    groups.append(fresh)
                    page = self.post('/api/results/query', dict(query=query)).json()
                    body = dict(query=query, scope_digest=page['scope_digest'])
                    for mode, ids in [('view', fresh), ('all', matches)]:
                        health = self.post('/api/results/target-health', dict(body, mode=mode)).json()
                        self.assertEqual((health['rows'], health['addresses']), (len(ids), len(ids)))
                    copied = self.post('/api/results/bulk', dict(body, op='copy', scope='all_matching')).json()
                    self.assertEqual(copied['text'].splitlines(), list(map(address, sorted(fresh))))
                for i in (0, 2):
                    a, b = groups[i], groups[1]
                    report = self.post('/api/views/compare', dict(left=views[i], right=views[1])).json()
                    self.assertEqual((report['left']['fresh'], report['right']['fresh']), (len(a), len(b)))
                    self.assertEqual(report['overlap'], dict(left_only=len(a-b), right_only=len(b-a),
                                                              shared=len(a & b), union=len(a | b)))
