"""Country-index results must be identical to a legacy read on the same database."""
from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.cli import completion
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.results import quick_find
from tests.proxies.results import test_sessionqueue204 as indexed


class FilteredReads(unittest.TestCase):
    setUp = indexed.PrivateRanges.setUp
    member = indexed.PrivateRanges.member
    poll = indexed.PrivateRanges.poll
    populate = indexed.PrivateRanges.populate

    def test_compare_scoped_rare_prefix_with_legacy_and_late_deny(self):
        rows = self.populate(6200)
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        for offset, country in ((1, 'JP'), (2, '\tjp '), (7, ' JP'), (9, 'NL'), (13, 'nl'), (2921, 'JP'),
                                (6200 - 1, 'JP'), (100, None), (120, 'ZZ')):
            self.conn.execute('UPDATE candidate_meta SET country=? WHERE proxy=?', (country, rows[offset]))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(rows[1]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(rows[7]),))
        self.conn.commit()
        self.assertIn('candidate_country_lookup', db.indexes(self.conn))
        opts = dict(protocol='socks5', countries='NL,JP', want=4, max_items=8)
        seen = []
        original = quick_find._rare_country_range

        def observe(*args):
            result = original(*args)
            seen.append(result is not None)
            return result
        with patch.object(quick_find, '_rare_country_range', observe):
            indexed_page = self.poll(**opts)
        self.assertIn(True, seen)
        data = indexed_page.json()
        self.assertEqual(data['eligible'], 5)
        self.assertEqual([(i['proxy'],i['country']) for i in data['items']],
                         [(rows[i], country) for i, country in ((6199,'JP'),(13,'NL'),(9,'NL'),(2,'JP'))])
        self.poll(indexed_page.headers['etag'],304,**opts)
        self.conn.execute('DROP INDEX candidate_country_lookup')
        self.conn.commit()
        baseline = self.poll(**opts).json()
        self.assertEqual(dict(baseline, elapsed_s=0),dict(data, elapsed_s=0))
        db.ensure_observation_lookup(self.conn)
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (rows[6199],))
        self.conn.commit()
        self.assertNotIn(rows[6199], [i['proxy'] for i in self.poll(indexed_page.headers['etag'], **opts).json()['items']])

    def test_read_only_slices_and_absent_country_have_bounded_work(self):
        rows = self.populate(12000)
        self.conn.execute("UPDATE candidate_meta SET country='JP' WHERE proxy IN (?,?)", (rows[73],rows[-2]))
        self.conn.commit()
        self.conn.execute('PRAGMA query_only=ON')
        self.conn.execute('BEGIN')
        plan = SimpleNamespace(collection=self.group, protocol='socks5')
        costs = []
        self.conn.set_progress_handler(lambda: costs.append(1) or 0, 1000)
        try:
            self.assertEqual(quick_find._cached_candidates(self.conn, plan, ('CA',), None, 5000), ({}, {}))
            members, selected = quick_find._cached_candidates(self.conn, plan, ('JP',), None, 5000)
            self.assertEqual(list(selected), [rows[73],rows[-2]])
            after = quick_find._cached_candidates(self.conn, plan, ('JP',), None, 5000, after=rows[73],
                                                 added_by=self.now, bounds=tuple(members))
            self.assertEqual(list(after[1]), [rows[-2]])
        finally:
            self.conn.set_progress_handler(None,0)
            self.conn.rollback()
        self.assertLess(len(costs), 30)

    def test_wide_and_geoip_searches_preserve_the_general_path(self):
        rows = self.populate(1500)
        self.conn.execute('UPDATE candidate_meta SET country=NULL WHERE proxy=?',(rows[0],))
        if not self.conn.in_transaction:
            self.conn.execute('BEGIN')
        plan = SimpleNamespace(collection=self.group, protocol='socks5')
        geo = SimpleNamespace(country_of=lambda address: 'JP')
        with patch.object(quick_find, '_rare_country_range', side_effect=AssertionError('geoip filtered')):
            _, selected = quick_find._cached_candidates(self.conn, plan, ('JP',), geo, 4)
            self.assertEqual(selected, {rows[0]:'JP'})
        with patch.object(quick_find, '_rare_country_range', wraps=quick_find._rare_country_range) as probe:
            _, selected = quick_find._cached_candidates(self.conn, plan, ('NL',), None, 4)
            self.assertEqual(list(selected), rows[2:10:2])
            self.assertEqual(probe.call_count, 1)


class Commands(unittest.TestCase):
    def test_nested_options(self):
        _, table = completion._grammar({})
        for verb, option in [('export-events/gitea-workflow', '--ca'), ('export-events/publish-gitea', '--approval'),
                             ('ipv6-pair/site', '--echo-ipv6'), ('trusted-networks/modems', '--select')]:
            self.assertIn(option, table['flags/' + verb])
            self.assertIn(verb.split('/')[1], table['after/' + verb.split('/')[0]])
