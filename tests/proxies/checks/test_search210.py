"""Dense private lookups through the HTTP listener, including snapshot changes."""
from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_match_poll170 as fixture
from tests.support.workbench_support import add_candidate, store_result


class DenseSearch(unittest.TestCase):
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def setUp(self):
        fixture.MatchPolling.setUp(self)
        self.conn.execute('BEGIN')
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.addresses = [f'http://192.0.2.2:{10000+n}' for n in range(500)]
        for n, address in enumerate(self.addresses):
            endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='import')
            country = ' nl ' if n % 2 else 'DE'
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
            row = dict(endpoint_id=endpoint, checked_at=self.now - 10, valid_until=self.now + 600 + n,
                       min_target_reliability=1, check_passed=True)
            store_result(self.conn, ('saved', address, row), collection_id=self.group)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()

    def test_short_page_reads_only_winners_and_still_detects_future_checks(self):
        options = dict(max_items=40, want=20)
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            first = self.poll(**options)
        self.assertEqual([x['proxy'] for x in first.json()['items']], self.addresses[39:19:-1])
        if sqlite3.sqlite_version_info >= (3, 38):
            self.assertEqual(decode.call_count, 20)
        tag = first.headers['etag']
        self.poll(tag, 304, **options)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, self.addresses[0]))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[39]),))
        self.conn.commit()
        current = self.poll(tag, **options)
        self.assertNotIn('etag', current.headers)
        self.assertEqual([x['proxy'] for x in current.json()['items']],
                         [self.addresses[40], *self.addresses[38:19:-1]])

    def test_metadata_is_read_for_winners_in_the_original_snapshot(self):
        options = dict(max_items=500, want=2)
        decode = proxytool._decode_measurement
        changed = False

        def change(*args):
            nonlocal changed
            if not changed:
                with closing(self.service.writable_connection()) as writer:
                    writer.execute("UPDATE candidate_meta SET country='ZZ' WHERE proxy=?", (self.addresses[-1],))
                    writer.execute('DELETE FROM candidate_meta WHERE proxy=?', (self.addresses[-2],))
                changed = True
            return decode(*args)

        with (patch.object(proxytool, '_decode_measurement', change),
              patch.object(quick_find, '_member_country', wraps=quick_find._member_country) as country):
            first = self.poll(**options)
        self.assertEqual([x['country'] for x in first.json()['items']], ['NL', 'DE'])
        self.assertEqual(country.call_count, 2)
        current = self.poll(first.headers['etag'], **options)
        self.assertEqual([x['country'] for x in current.json()['items']], [None, None])
        filtered = self.poll(countries='NL', **options).json()
        self.assertEqual(filtered['eligible'], 249)
        self.assertEqual([x['proxy'] for x in filtered['items']], self.addresses[-3:-7:-2])
        full = self.poll(max_items=500, want=401).json()
        self.assertEqual([x['proxy'] for x in full['items']], self.addresses[499:98:-1])
        self.assertEqual(full['items'][-1]['country'], 'NL')
