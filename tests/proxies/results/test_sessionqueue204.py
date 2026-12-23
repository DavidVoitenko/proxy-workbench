"""Private saved reads use short key ranges without changing the eligible prefix."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_match_poll170 as fixture
from tests.support.workbench_support import add_candidate, store_result


class PrivateRanges(unittest.TestCase):
    setUp = fixture.MatchPolling.setUp
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def populate(self, count=500):
        self.conn.execute('BEGIN')
        addresses = []
        for i in range(count):
            scheme = 'socks5' if i < 10 else 'socks5h'
            address = f'{scheme}://192.0.2.3:{10000+i}'
            eid = add_candidate(self.conn, address, collection_id=self.group, origin='import')
            country = 'DE' if i % 2 else 'NL'
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
            self.conn.execute('UPDATE membership SET added_at=? WHERE endpoint_id=?', (self.now, eid))
            if i < 80 or i >= count - 2:
                row = dict(endpoint_id=eid, checked_at=self.now - 80, valid_until=self.now + 100 + i,
                           check_passed=True, min_target_reliability=1)
                store_result(self.conn, ('saved', address, row), collection_id=self.group)
            addresses.append(address)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        return addresses

    def test_short_pages_and_bounded_rereads_do_not_probe_the_whole_catalogue(self):
        rows = self.populate()
        options = dict(protocol='socks5', countries='NL', want=2, max_items=8)
        args = SimpleNamespace(collection=self.group, protocol='socks5')
        with patch.object(proxytool, '_prefer_protocol_index', side_effect=AssertionError('catalogue probe')):
            first = self.poll(**options)
            self.assertEqual([x['proxy'] for x in first.json()['items']], [rows[14], rows[12]])
            self.poll(first.headers['etag'], 304, **options)
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                              (db.endpoint_id(rows[12]),))
            self.conn.execute('UPDATE membership SET added_at=? WHERE endpoint_id=?',
                              (self.now + 1, db.endpoint_id(rows[18])))
            self.conn.commit()
            current = self.poll(first.headers['etag'], **options)
            self.assertEqual([x['proxy'] for x in current.json()['items']], [rows[16], rows[14]])
            members, selected = quick_find._cached_candidates(self.conn, args, ('NL',), None, 8,
                                                              after=rows[16], added_by=self.now)
            self.assertEqual(list(selected), rows[20:36:2])
            bounds = next(iter(members)), next(reversed(members))
            self.assertEqual(quick_find._cached_candidates(self.conn, args, ('NL',), None, 8, bounds=bounds),
                             (members, selected))

    def test_late_sparse_match_after_index_range_preserves_aliases_and_revocations(self):
        rows = self.populate()
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        # Put a match on the last index key of the first range and revoke
        # the very next one. The final winner lies well beyond both.
        for i in (0, 12, 13, 498):
            self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE proxy=?", (rows[i],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(rows[13]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now - 1, rows[0]))
        self.conn.commit()
        options = dict(protocol='socks5', countries='NL', max_items=3)
        response = self.poll(**options)
        self.assertEqual(response.json()['eligible'], 3)
        self.assertEqual([x['proxy'] for x in response.json()['items']], [rows[498], rows[12]])
        (self.home / 'denylist.txt').write_text(rows[498], encoding='utf-8')
        current = self.poll(response.headers['etag'], **options)
        self.assertNotIn('etag', current.headers)
        self.assertEqual([x['proxy'] for x in current.json()['items']], [rows[12]])
