"""Equal-size comparisons of saved private observations through the desk."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from proxy_workbench.proxies.providers import audit as provider_audit, report as provider_report
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.providers import test_provider_report as fixture
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


NOW = fixture.NOW
P1, P2, P3 = fixture.P1, fixture.P2, fixture.P3
URL, OTHER, IP_URL = fixture.URL, fixture.OTHER, fixture.IP_URL
BASE = NOW - 1000


class MatchedReportTests(unittest.TestCase):
    database = fixture.ProviderReportTests.database
    add = fixture.ProviderReportTests.add
    observe = fixture.ProviderReportTests.observe

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(provider_report, 'time', SimpleNamespace(time=lambda: NOW)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(
            self.home, system_vault_factory=lambda: self.fail('unexpected credential read'))))
        self.conn = self.desk._db['session'] = self.database()
        self.add('private-a', 'Alpha', ref='vault:' + fixture.SECRET)
        self.add('private-b', 'Beta', ref='vault:other')

    def request(self, **fields):
        body = dict(providers=['Alpha', 'Beta'], profiles=[P1], sample=5, matched=True)
        body.update(fields)
        return body

    def report(self, **fields):
        result = self.desk.handle('provider-report', self.request(**fields))
        text = json.dumps(result, allow_nan=False)
        for marker in ('private-', 'vault:', fixture.SECRET, '198.51.100.', '203.0.113.77', '/ready',
                       '/health', '/other', '?q=', 'winner'):
            self.assertNotIn(marker, text)
        return result

    def series(self, key, times, *, target=URL, status='passed', conn=None):
        for offset in times:
            self.observe('private-' + key, status, BASE + offset, target=target, conn=conn)

    def test_intersect_before_capping_and_recompute_every_metric(self):
        self.series('a', [5, 40, 50, 60, 70])
        self.observe('private-a', 'passed', BASE + 20, latency=18, traffic=40000)
        self.observe('private-a', 'blocked', BASE + 30, latency=90, traffic=10000)
        self.observe('private-a', 'network_down', BASE + 25, latency=90, traffic=90000)
        self.observe('private-b', 'passed', BASE + 10, latency=1000, traffic=1000000)
        self.observe('private-b', 'passed', BASE + 20, latency=25, traffic=10000)
        self.observe('private-b', 'passed', BASE + 30, latency=75, traffic=20000)
        self.observe('private-b', 'rate_limit', BASE + 80, traffic=9000000)
        self.conn.execute('PRAGMA query_only=ON')
        data = self.report(sample=2, rates={'Alpha': 3, 'Beta': '1.50'})
        self.assertTrue(data['comparable'])
        self.assertEqual(data['profiles'][0]['matching'], dict(
            state='full', reason=None, since=BASE + 10, until=BASE + 30,
            actual=2, available=[2, 3], conclusive=[7, 3], excluded_unknown=[1, 1]))
        alpha, beta = data['rows']
        self.assertEqual((alpha['observations'], alpha['passed'], alpha['success_rate']), (2, 1, .5))
        self.assertEqual(alpha['errors'], dict(proxy=0, site=1, network=0, other=0))
        self.assertEqual(alpha['latency_ms'], dict(samples=1, median=18, p95=18))
        self.assertEqual((alpha['traffic_bytes'], alpha['cost_usd'], alpha['cost_per_success_usd']),
                         (50000, .00015, .00015))
        self.assertEqual((beta['oldest_at'], beta['newest_at']), (BASE + 20, BASE + 30))
        self.assertEqual(beta['latency_ms'], dict(samples=2, median=50, p95=75))
        self.assertEqual((beta['traffic_bytes'], beta['cost_usd'], beta['cost_per_success_usd']),
                         (30000, .000045, .0000225))
        self.assertEqual([r['traffic_bytes'] for r in data['totals']], [50000, 30000])
        self.assertEqual(data['reliability']['rows'][0]['interval'], provider_report.wilson(1, 2))
        terms = dict(schema='provider-terms/1', providers=[dict(provider='Alpha', ordered=1, purchased_at=BASE)])
        accepted = provider_audit.build(data, terms, now=NOW)
        self.assertEqual(accepted['providers'][0]['sample']['response_body_bytes'], 50000)

    def test_three_providers_equal_short_sample_and_independent_profiles(self):
        self.add('private-c', 'Gamma')
        self.series('a', [1, 2, 3, 4, 5])
        self.series('b', [2, 4], status='proxy_error')
        self.series('c', [1, 2, 4, 6])
        self.series('a', [102, 104], target=OTHER)
        self.series('b', [102, 104], target=OTHER)
        self.series('c', [103], target=OTHER, status='target_unavailable')
        data = self.report(providers=['Gamma', 'Alpha', 'Beta'], profiles=[P2, P1], sample=4, rates={'Beta': 0})
        missing, short = [p['matching'] for p in data['profiles']]
        self.assertEqual((missing['state'], missing['reason'], missing['actual']), ('unavailable', 'no_checks', 0))
        self.assertEqual((missing['conclusive'], missing['excluded_unknown']), ([0, 2, 2], [1, 0, 0]))
        self.assertEqual((short['state'], short['reason'], short['actual']), ('short', 'insufficient_sample', 2))
        self.assertEqual(short['available'], [2, 3, 2])
        self.assertEqual([r['checks'] for r in data['rows']], [0, 0, 0, 2, 2, 2])
        self.assertEqual([r['shortfall'] for r in data['totals']], [6, 6, 6])
        self.assertEqual(data['rows'][-1]['errors']['proxy'], 2)
        self.assertIsNone(data['rows'][-1]['cost_per_success_usd'])
        self.assertEqual(data['insufficient_cells'], 6)
        self.assertFalse(data['comparable'])
        for pair in data['reliability']['comparisons'][:3]:
            self.assertEqual((pair['status'], pair['higher']), ('no_data', None))

    def test_disjoint_or_empty_overlap_never_falls_back_to_unmatched_history(self):
        self.series('a', [1, 2, 3])
        self.series('b', [5, 6], status='auth_failed')
        self.series('a', [1, 8], target=OTHER)
        self.series('b', [3, 4, 6], target=OTHER)
        data = self.report(profiles=[P1, P2], sample=1)
        disjoint, empty = [p['matching'] for p in data['profiles']]
        self.assertEqual((disjoint['reason'], disjoint['since'], disjoint['until']),
                         ('periods_disjoint', None, None))
        self.assertEqual((empty['reason'], empty['since'], empty['until'], empty['available']),
                         ('empty_overlap', BASE + 3, BASE + 6, [0, 3]))
        for row in data['rows'] + data['totals']:
            self.assertEqual((row['checks'], row['traffic_bytes'], row['success_rate']), (0, 0, None))
            self.assertIsNone(row['cost_usd'])
        self.assertTrue(all(pair['higher'] is None for pair in data['reliability']['comparisons']))

    def test_one_shared_boundary_and_current_revision_only(self):
        self.observe('private-a', 'passed', NOW - history.WEEK, target=IP_URL, latency=None)
        self.observe('private-a', 'passed', NOW - history.WEEK - 1, target=IP_URL)
        self.observe('private-b', 'auth_failed', NOW - history.WEEK, target=IP_URL)
        self.observe('private-b', 'passed', NOW + 1, target=IP_URL)
        data = self.report(profiles=[P3])
        shared = data['profiles'][0]['matching']
        self.assertEqual(data['profiles'][0]['site'], 'https://203.0.x.x:8443')
        self.assertEqual((shared['since'], shared['until']), (NOW - history.WEEK,) * 2)
        self.assertEqual((shared['actual'], shared['conclusive']), (1, [1, 1]))
        self.assertIn('few_checks', data['reliability']['rows'][0]['warnings'])
        self.assertIsNone(data['rows'][0]['latency_ms']['median'])
        self.assertIsNone(data['reliability']['comparisons'][0]['higher'])
        self.conn.execute("UPDATE accesses SET access_revision=2 WHERE id='private-b'")
        self.assertEqual(self.report(profiles=[P3])['profiles'][0]['matching']['reason'], 'no_checks')

    def test_stores_and_duplicate_connections_are_counted_once(self):
        extra = self.desk._db['system'] = self.database()
        self.desk._db['again'] = extra
        self.add('private-a', 'Alpha', conn=extra)
        self.series('a', [10])
        self.series('a', [20], conn=extra)
        self.series('b', [10, 20])
        matched = self.report(sample=2)
        self.assertEqual(matched['rows'][0]['accesses'], 2)
        self.assertEqual(matched['profiles'][0]['matching']['conclusive'], [2, 2])
        self.assertEqual(matched, provider_report.build(iter([self.conn, extra, extra]), self.request(sample=2), now=NOW))

    def test_conflicting_origins_do_not_mix_tasks_or_show_untrusted_site(self):
        self.series('a', [1, 2])
        self.series('b', [1, 2])
        self.conn.execute("""UPDATE personal_history SET events=replace(events,'service.invalid','wrong.invalid')
                             WHERE id='private-b'""")
        data = self.report()
        self.assertEqual(data['profiles'][0]['matching']['reason'], 'profile_conflict')
        self.assertIsNone(data['profiles'][0]['site'])
        self.assertTrue(all(not cell['checks'] for cell in data['rows']))
        self.assertNotIn('wrong.invalid', json.dumps(data))

    def test_strict_opt_in_and_old_report_unchanged(self):
        self.series('a', [1, 2])
        self.series('b', [2, 3], status='dns_error')
        request = self.request()
        del request['matched']
        before = self.desk.handle('provider-report', request)
        self.assertEqual(self.report(matched=False), before)
        self.assertNotIn('matching', before['profiles'][0])
        self.assertEqual(before['rows'][1]['unknown'], 2)
        for bad in (None, 0, 1, 'true', [], {}):
            with self.subTest(value=bad), self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.report(matched=bad)

    def test_two_passes_share_one_read_snapshot_and_leave_owned_transactions_open(self):
        self.series('a', [1, 3])
        self.series('b', [1, 3])
        path = self.home / 'fixture.sqlite3'
        reader = self.enterContext(closing(sqlite3.connect(path)))
        self.conn.backup(reader)
        reader.execute('PRAGMA journal_mode=WAL')
        reader.execute('PRAGMA query_only=ON')
        writer = self.enterContext(closing(sqlite3.connect(path)))
        windows = provider_report._windows

        def append(*args):
            result = windows(*args)
            with writer:
                self.observe('private-a', 'passed', BASE + 2, conn=writer)
            return result

        with patch.object(provider_report, '_windows', side_effect=append):
            data = provider_report.build([reader], self.request(), now=NOW)
        self.assertEqual(data['profiles'][0]['matching']['available'], [2, 2])
        self.assertFalse(reader.in_transaction)
        reader.execute('BEGIN')
        updated = provider_report.build([reader], self.request(), now=NOW)
        self.assertEqual(updated['profiles'][0]['matching']['available'], [3, 2])
        self.assertTrue(reader.in_transaction)
        self.assertEqual(reader.total_changes, 0)

    def test_authenticated_desktop_request_matches_desk_and_does_not_read_credentials(self):
        self.series('a', [1, 2])
        self.series('b', [1, 2])
        request = self.request(sample=2)
        expected = self.report(sample=2)
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        server.app.personal._factory = lambda: self.fail('unexpected credential read')
        server.app.personal._db['session'] = self.conn
        route = '/api/personal/provider-report'
        self.assertEqual(server.client.post(route, json=request, headers={'X-Workbench-Token': ''}).status_code, 403)
        response = server.client.post(route, json=request)
        self.assertEqual((response.status_code, response.headers['cache-control']), (200, 'no-store'))
        self.assertEqual(response.json(), expected)
