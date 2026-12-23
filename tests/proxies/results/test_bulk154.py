"""Saved selections through the normal HTTP listener with only local test data."""
from contextlib import closing
from dataclasses import replace
import gzip
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import match_batch as private_match_batch
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_match_poll170 as fixture
from tests.support.workbench_support import add_candidate, store_result


class SavedBatch(unittest.TestCase):
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def setUp(self):
        fixture.MatchPolling.setUp(self)
        self.path = f'/v1/collections/{self.group}/matches/batch'
        self.profile = dict(profile_id='saved', profile_revision=1)

    def add(self, port, country, latency, *, protocol='http', ttl=600, origin='manual', **fields):
        address = f'{protocol}://192.0.2.1:{port}'
        eid = add_candidate(self.conn, address, collection_id=self.group, origin=origin)
        self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
        row = dict(endpoint_id=eid, checked_at=self.now - 10, valid_until=self.now + ttl,
                   check_passed=True, min_target_reliability=1, latency_ms=latency, notes='private-marker')
        row.update(fields)
        store_result(self.conn, ('saved', address, row), collection_id=self.group)
        return address

    def batch(self, groups, status=200, **options):
        reply = self.client.post(self.path, json=dict(self.profile, groups=groups), **options)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        self.assertNotIn('private-marker', reply.text)
        self.assertNotIn('etag', reply.headers)
        self.assertIn('no-store', reply.headers['cache-control'])
        data = reply.json()
        if status != 200:
            self.assertNotIn('192.0.2.', reply.text)
            self.assertNotIn('groups', data)
            return data['error']
        self.assertEqual(data['collection_id'], self.group)
        self.assertEqual((data['profile_id'], data['profile_revision']), ('saved', 1))
        self.assertEqual((data['cached_only'], data['requests'], data['bytes']), (True, 0, 0))
        self.assertEqual(data['as_of'], self.now)
        self.assertEqual(len(data['groups']), len(groups))
        return data['groups']

    def compare(self, groups, rows):
        for group, row in zip(groups, rows, strict=True):
            with self.subTest(group=group):
                single = self.poll(**group).json()
                for key in ('eligible', 'requested', 'found', 'missing', 'goal_met', 'reused',
                            'max_items', 'min_valid_seconds', 'items'):
                    self.assertEqual(row[key], single[key])
                self.assertEqual(row['countries'], list(geoip.parse_countries(group.get('countries'))))
                self.assertEqual(row['protocol'], group.get('protocol', 'all'))
                for name in ('sort', 'max_latency_ms'):
                    self.assertEqual(row.get(name), group.get(name))

    def test_eight_overlapping_selections_scan_and_admit_once(self):
        self.conn.execute('BEGIN')
        for n in range(4998):
            self.add(10003 + n, ('NL', 'DE', 'US')[n % 3], (n * 31) % 500, ttl=250 + n % 1200,
                     check_passed=n % 17 != 0)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        groups = [dict(want=20), dict(want=20, sort='latency'), dict(want=20, max_latency_ms=15.5),
                  dict(want=5, min_valid_seconds=1200), dict(want=30, max_items=950, sort='latency'),
                  dict(want=20, countries='DE', sort='latency'), dict(want=20, countries='nl,DE,NL'),
                  dict(want=20, sort='latency')]
        with (patch.object(quick_find, '_cached_member_rows', wraps=quick_find._cached_member_rows) as members,
              patch.object(quick_find, '_hint_rows', wraps=quick_find._hint_rows) as hints,
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode,
              patch.object(self.service, 'connection', wraps=self.service.connection) as connect,
              patch.object(self.service, 'writable_connection', side_effect=AssertionError('write'))):
            rows = self.batch(groups)
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(members.call_count, 2)
        self.assertEqual(rows[1], rows[-1])
        self.assertEqual(len({call.args[0] for call in decode.call_args_list}), decode.call_count)
        if sqlite3.sqlite_version_info >= (3, 38):
            self.assertEqual(hints.call_count, 1)
            self.assertLess(decode.call_count, 400)
        self.compare(groups, rows)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_per_group_prefix_country_fallback_origin_access_and_projection(self):
        self.add(10003, 'NL', 0, origin='public')
        restricted = self.add(10004, 'NL', 0)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(restricted),))
        self.add(10005, 'NL', 0, network_id='elsewhere')
        self.add(10006, 'NL', 0, checked_at=self.now + 1)
        slow = self.add(10007, ' nl ', 90, origin='import')
        fast = self.add(10008, 'NL', 2, protocol='socks5h')
        self.add(10009, 'DE', True, protocol='socks5')
        self.conn.commit()
        path = geoip.default_path(self.home)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        groups = [dict(want=6, countries='NL', sort='latency', max_items=6),
                  dict(want=1, countries='NL', sort='latency', max_items=5),
                  dict(want=3, countries='NL', max_items=3),
                  dict(want=2, countries='DE,NL', protocol='socks5', sort='latency'),
                  dict(want=2, protocol='socks5', max_latency_ms=2),
                  dict(want=8), dict(want=3, countries='DE'), dict(want=1, countries='FR')]
        rows = self.batch(groups)
        self.compare(groups, rows)
        self.assertEqual([row['items'][0]['proxy'] for row in rows[:2]], [fast, slow])
        self.assertEqual(rows[2]['missing'], 1)
        self.assertEqual(rows[4]['found'], 1)
        self.assertTrue(all(item['country'] == 'NL' for item in rows[2]['items']))
        self.assertIsNone(next(i for i in rows[5]['items'] if i['proxy'] == self.first)['country'])
        self.assertEqual(rows[-1]['items'], [])

    def test_one_snapshot_while_writer_commits_then_reread_even_with_headers(self):
        groups = [dict(want=1), dict(want=2, sort='latency')]
        select = private_match_batch._prefixes

        def commit_after_selection(*args):
            selected = select(*args)
            with closing(self.service.writable_connection()) as writer:
                writer.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'))")
            return selected

        headers = {'If-None-Match': self.poll().headers.get('etag', '"old"'), 'Idempotency-Key': 'same'}
        with patch.object(private_match_batch, '_prefixes', commit_after_selection):
            rows = self.batch(groups, headers=headers)
        self.assertEqual([row['found'] for row in rows], [1, 2])
        self.assertEqual([row['found'] for row in self.batch(groups, headers=headers)], [0, 0])

    def test_delivery_refills_only_groups_losing_a_winner_at_the_boundary(self):
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',"
                          "CASE WHEN proxy=? THEN 1 ELSE 2 END)", (self.first,))
        self.conn.commit()
        groups = [dict(want=1, sort='latency', min_valid_seconds=30),
                  dict(want=1, sort='latency'), dict(want=2, min_valid_seconds=30)]
        matches = quick_find._matches
        initial = self.now

        def advance(*args, **kwargs):
            yield from matches(*args, **kwargs)
            self.now = initial + 90

        with patch.object(quick_find, '_matches', advance):
            rows = self.batch(groups)
        self.assertEqual([row['items'][0]['proxy'] for row in rows], [self.second, self.first, self.second])
        self.compare(groups, rows)

    def test_grants_are_enforced_before_and_after_reading(self):
        groups = [dict(want=1), dict(want=2)]
        for kind in ('subscription', 'legacy', 'team_guest'):
            self.keys.principals['reader'] = replace(self.reader, kind=kind)
            self.batch(groups, 403)
        for permission in self.reader.permissions:
            self.keys.principals['reader'] = replace(self.reader, permissions=self.reader.permissions - {permission})
            self.batch(groups, 403)
        self.keys.principals['reader'] = replace(self.reader, collections=('other',))
        self.batch(groups, 404)
        self.keys.principals.clear()
        self.batch(groups, 401)
        read = private_match_batch.read

        def change_grants(*args, **kwargs):
            answer = read(*args, **kwargs)
            self.keys.principals['reader'] = current
            return answer

        with patch.object(private_match_batch, 'read', change_grants):
            for current, status in ((None, 401), (replace(self.reader, collections=('other',)), 404),
                                    (replace(self.reader, permissions=frozenset({'read.results.detail'})), 403)):
                self.keys.principals['reader'] = self.reader
                self.batch(groups, status)
        self.assertNotIn('192.0.2.', repr(self.keys.audit_log))

    def test_deadline_and_clock_rollback_never_deliver_partial_results(self):
        groups = [dict(want=1), dict(want=2, sort='latency')]
        with patch.object(private_match_batch, 'time') as timer:
            timer.monotonic.side_effect = [0, 120]
            self.assertEqual(self.batch(groups, 503)['code'], 'E_SERVICE_UNAVAILABLE')
        matches = quick_find._matches

        def rollback(*args, **kwargs):
            yield from matches(*args, **kwargs)
            self.now -= 1

        with patch.object(quick_find, '_matches', rollback):
            self.assertEqual(self.batch(groups, 503)['code'], 'E_SERVICE_UNAVAILABLE')
        self.assertEqual(self.batch(groups)[1]['found'], 2)

    def test_bad_group_or_payload_never_starts_a_partial_read(self):
        with patch.object(self.service, 'connection', side_effect=AssertionError('unexpected database read')):
            for groups in ([], [dict(want=1)] * 9, [dict(want=501), dict(want=500)], None, {}):
                self.batch(groups, 400)
            for bad in (None, {}, dict(want=True), dict(want=0), dict(want=1.5), dict(want=2, max_items=1),
                        dict(want=1, max_items=5001), dict(want=1, min_valid_seconds=86401),
                        dict(want=1, max_latency_ms=0), dict(want=1, max_latency_ms=600001),
                        dict(want=1, countries='ZZ'), dict(want=1, countries=['DE']), dict(want=1, sort='wrong'),
                        dict(want=1, protocol='wrong'), dict(want=1, profile_revision=2), dict(want=1, workers=5)):
                with self.subTest(bad=bad):
                    error = self.batch([dict(want=1), bad], 400)
                    self.assertEqual(error['details']['where'], 'groups[1]')
            for malformed in (b'{"profile_id":"saved","profile_revision":1,"groups":[{"want":1,"want":2}]}',
                              b'{"profile_id":"saved","profile_revision":1,"groups":[{"want":NaN}]}',
                              b'[' * 5000 + b']' * 5000, b'\xff'):
                reply = self.client.post(self.path, content=malformed, headers={'Content-Type': 'application/json'})
                self.assertEqual(reply.status_code, 400)
            for body in (dict(groups=[dict(want=1)]), dict(self.profile, groups=[dict(want=1)], collection_id='x')):
                self.assertEqual(self.client.post(self.path, json=body).status_code, 400)
            self.batch([dict(want=1)], 400, params={'want': 1})
        self.assertEqual(self.client.get(self.path).status_code, 405)
        self.assertEqual(self.batch([dict(want=1000)])[0]['missing'], 998)
        self.profile['profile_revision'] = 2
        self.batch([dict(want=1)], 400)
        self.conn.execute("UPDATE collections SET archived_at=? WHERE id=?", (self.now, self.group))
        self.conn.commit()
        self.batch([dict(want=1)], 404)
        with patch.object(self.service, 'connection', return_value=None):
            self.batch([dict(want=1)], 503)

    def test_low_sqlite_bind_limit_and_version_fallback_agree_with_unlimited_get(self):
        self.conn.execute('BEGIN')
        for n in range(500):
            self.add(10003 + n, ('NL', 'DE')[n % 2], n % 15, ttl=350 + n)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        groups = [dict(want=80, countries='AT,BE,CA,CH,CN,DE,DK,ES,FI,FR,GB,IE,IS,IT,JP,PT,US', sort='latency'),
                  dict(want=60, countries='NL'), dict(want=50, max_items=400)]
        original = self.service.connection

        def limited():
            connection = original()
            connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
            return connection

        with patch.object(self.service, 'connection', limited):
            rows = self.batch(groups)
            with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
                self.assertEqual(self.batch(groups), rows)
                self.compare(groups, rows)
        self.compare(groups, rows)

    def test_legacy_multiple_results_use_only_the_latest_observation(self):
        old = self.add(10003, 'DE', 1)
        latest = self.add(10004, 'DE', 10)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("UPDATE results SET job_id='new', payload=json_remove(json_set(payload,'$.checked_at',?),"
                          "'$.latency_ms') WHERE proxy=?", (self.now - 1, old))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='new'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        groups = [dict(want=2, countries='DE'), dict(want=2, countries='DE', sort='latency'),
                  dict(want=2, max_latency_ms=10)]
        rows = self.batch(groups)
        self.compare(groups, rows)
        self.assertEqual([i['proxy'] for i in rows[1]['items']], [latest, old])
        self.assertEqual([i['proxy'] for i in rows[2]['items']], [latest])

    def test_packaged_schema(self):
        paths = json.loads(apiv1.openapi_path().read_text(encoding='utf-8'))['paths']
        post = paths['/v1/collections/{id}/matches/batch']['post']
        self.assertNotIn('304', post['responses'])
        self.assertNotIn('202', post['responses'])
        self.assertEqual([p['name'] for p in post['parameters']], ['id'])
        request = post['requestBody']['content']['application/json']['schema']
        self.assertEqual(request['required'], ['profile_id', 'profile_revision', 'groups'])
        groups = request['properties']['groups']
        self.assertEqual((groups['minItems'], groups['maxItems']), (1, 8))
        self.assertFalse(groups['items']['additionalProperties'])
        filters = paths['/v1/collections/{id}/matches']['get']['parameters']
        single = next(p for p in filters if p['name'] == 'filter')['schema']['properties']
        self.assertEqual(groups['items']['properties'], {k: v for k, v in single.items() if k not in self.profile})
