"""Country pages must agree with an uncached read of the same publication."""
from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from tests.support import web_support as ws


NOW = 1_800_000_000


def addresses(page):
    return {row['proxy'] for row in page['rows']}


class CountryCacheParityTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(gui.time, 'time', return_value=NOW))
        self.rows = []
        countries = ('DE', 'FR', 'CH', 'ch', 'CH', None)
        for i in range(144):
            scheme = 'socks5' if i % 5 == 4 else 'http'
            self.rows.append(ws.measurement(
                f'{scheme}://192.0.2.{i+1}:8080', now=NOW, country=countries[i % len(countries)],
                latency=50 + i % 13 * 10, reliability=.75 if i == 6 else 1,
                age=1800 if i == 12 else 60, error='UNREACHABLE' if i == 18 else None))
        home = ws.build_data(self.rows, now=NOW, case=self)
        self.writer = self.enterContext(closing(sqlite3.connect(home / 'proxies.sqlite3')))
        self.assertEqual(self.writer.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
        self.server = ws.ServerFixture(home)
        self.addCleanup(self.server.close)
        self.enterContext(patch.object(self.server.app._country_pages, 'minimum', 1))

    def page(self, **filters):
        params = dict(sort='recommended', view='fresh', limit=30, explain=1, regions=1, detail_tokens=1)
        params.update(filters)

        def read():
            response = self.server.client.get('/api/results', params=params)
            self.assertEqual(response.status_code, 200, response.text[:200])
            return response.json()

        # Keep the publication, clock and detail signing key identical.
        actual = read()
        with patch.object(self.server.app, '_country_pages', None):
            expected = read()
        self.assertEqual(actual, expected)
        return actual

    def test_switch_countries_pages_and_filters_then_clear_country(self):
        first = self.page(country='DE', limit=7)
        second = self.page(country='DE', limit=7, offset=7, matrix=1)
        self.assertEqual(first['total'], 22)
        self.assertEqual(len(second['rows']), 7)
        self.assertTrue(addresses(first).isdisjoint(addresses(second)))
        french = self.page(country='FR')
        self.assertEqual(addresses(french), {r['proxy'] for r in self.rows if r.get('country') == 'FR'})
        self.assertEqual(self.page(country='DE', limit=7), first)

        for filters in (dict(q='.1'), dict(quick='http'), dict(mark='unmarked'),
                        dict(country_basis='exit'), dict(country_unknown='include_unverified'),
                        dict(view='all', protocol='http', max_latency=100), dict(sort='quality')):
            with self.subTest(filters=filters):
                self.page(country='DE', **filters)

        unfiltered = self.page(view='all', limit=150)
        self.assertEqual(addresses(unfiltered), {row['proxy'] for row in self.rows})
        self.assertEqual(self.page(view='all', limit=150), unfiltered)

    def test_same_wal_writer_changes_country_then_excludes_match_and_miss(self):
        before = self.page(country='DE')
        moved = self.rows[1]['proxy']
        with self.writer:
            self.writer.execute("UPDATE results SET payload=json_set(payload,'$.country','DE') WHERE proxy=?",
                                (moved,))
            self.assertEqual(self.page(country='DE'), before)
        after = self.page(country='DE')
        self.assertEqual(addresses(after), addresses(before) | {moved})
        self.assertNotIn(moved, addresses(self.page(country='FR')))
        self.assertEqual(self.page(country='DE'), after)

        with self.writer:
            db.add_scope_exclusion(self.writer, moved)
            db.add_scope_exclusion(self.writer, self.rows[2]['proxy'])
        excluded = self.page(country='DE')
        self.assertEqual(addresses(excluded), addresses(before))
        self.assertEqual(excluded['filter_stats']['in_scope'], len(self.rows) - 2)
        self.assertEqual(excluded['filter_stats']['hidden']['country'],
                         after['filter_stats']['hidden']['country'] - 1)
        with self.writer:
            db.clear_scope_exclusions(self.writer)
        self.assertEqual(self.page(country='DE'), after)

    def test_admission_follows_policy_and_expiry_without_republishing(self):
        # Only the stored measurement expires here. The publication's own
        # next deadline is later, so its membership stays unchanged.
        expiring = self.rows[0]['proxy']
        deadline = NOW + 10
        with self.writer:
            self.writer.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?), "
                                "valid_until=? WHERE proxy=?", (deadline, deadline, expiring))
        before = self.page(country='DE')
        self.assertIn(expiring, addresses(before))
        strict = self.page(country='DE', min_success=.9)
        self.assertEqual(addresses(strict), addresses(before) - {self.rows[6]['proxy']})
        self.assertEqual(strict['filter_stats']['rejected']['min_success'], 1)
        self.assertEqual(self.page(country='DE'), before)

        denylist = self.server.home / 'denylist.txt'
        denylist.write_text(expiring, encoding='utf-8')
        denied = self.page(country='DE')
        self.assertEqual(addresses(denied), addresses(before) - {expiring})
        self.assertEqual(denied['counts']['rejected'], before['counts']['rejected'] + 1)
        denylist.write_text('', encoding='utf-8')
        self.assertEqual(self.page(country='DE'), before)

        self.clock.return_value = deadline
        after = self.page(country='DE')
        self.assertEqual(addresses(after), addresses(before) - {expiring})
        self.assertEqual(after['counts']['stale'], before['counts']['stale'] + 1)
        self.assertEqual(addresses(self.page(country='DE', view='stale')),
                         {expiring, self.rows[12]['proxy']})
