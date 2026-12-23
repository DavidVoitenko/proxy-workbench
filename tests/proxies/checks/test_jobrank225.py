"""Compare latency-ranked job snapshots with exhaustive reads through the API."""
from contextlib import closing
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobmatches212 as fixture
from tests.web.api.test_apiv1_service import get
from tests.proxies.jobs.test_progress225 import timings


RANK = '&sort=latency'


class RankedJob(unittest.TestCase):
    now = fixture.JobPoll.now
    setUp = fixture.JobPoll.setUp
    poll = fixture.JobPoll.poll

    def prepare(self, size, reused_from=0, want=20):
        submit = jobs.JobStore.submit

        def queue(store, kind, scope, *args, **kwargs):
            scope = replace(scope, filters=dict(scope.filters, want=want))
            return submit(store, kind, scope, *args, **kwargs)

        with patch.object(jobs.JobStore, 'submit', queue):
            fixture.JobPoll.prepare(self, size, reused_from)

    def compare(self, suffix=RANK):
        # SQLite before 3.38 follows the full reader on the very same database.
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            expected = self.poll(suffix=suffix)
        answer = self.poll(suffix=suffix)
        self.assertEqual('etag' in answer.headers, 'etag' in expected.headers)
        self.assertEqual(answer.json()['matches'], expected.json()['matches'])
        return answer

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_twenty_winners_across_changed_snapshots_and_ties(self):
        self.prepare(5000, reused_from=2700)
        a = self.addresses
        timings(self.conn, ((i / 10, addr) for i, addr in enumerate(reversed(a))))
        tag = None
        cases = [
            ('', a[:-21:-1]),
            ('&max_latency_ms=0.2', a[:-4:-1]),
            ('', a[2700:2720]),
            ('', a[2700:2720]),
        ]
        for index, (maximum, expected) in enumerate(cases):
            if index >= 2:
                self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',?)",
                                  (5 if index == 2 else None,))
                self.conn.commit()
            with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
                answer = self.poll(tag, suffix=RANK + maximum)
                self.assertEqual(decode.call_count, len(expected))
            self.assertEqual([row['proxy'] for row in answer.json()['matches']['items']], expected)
            tag = answer.headers['etag']
            with patch.object(private_matches, '_ranked_queue', side_effect=AssertionError('rescanned')):
                self.poll(tag, 304, suffix=RANK + maximum)

    def test_exhaustive_order_on_ambiguous_keys_scope_and_queue_changes(self):
        self.prepare(420, reused_from=200)
        a = self.addresses
        timings(self.conn, ((7, addr) for addr in a))
        tails = [
            '"latency_ms":999,"latency_ms":0.1',
            r'"latency_ms":999,"latency_\u006ds":0.2',
            '"latency_ms":0.3,"samples":[{"latency_ms":99}]',
            '"latency_ms":1e-300', '"latency_ms":-0.0', '"latency_ms":false',
            '"latency_ms":1e400', '"latency_ms":"1"', '"latency_ms":-1',
            '"latency_ms":0.4,"valid_until":1,"valid_until":' + str(self.now + 40),
            '"latency_ms":0.5,"valid_until":null', '"latency_ms":0.6,"valid_until":1',
            '"latency_ms":0,"network_id":"invalid"', '"latency_ms":0,"check_passed":false',
            '"latency_ms":0,"endpoint_id":"wrong"', '"latency_ms":0.7,"samples":["' + 'a'*1500 + '"]',
        ]
        self.conn.executemany("""UPDATE results SET payload=rtrim(json_remove(payload,'$.latency_ms'),'}') || ',' || ? || '}' WHERE proxy=?""",
                              zip(tails, reversed(a)))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[0],))
        # Job column, payload and old queue identity need not agree.
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.job_id','old') WHERE proxy=?", (a[1],))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                          || ',"job_id":"old"}' WHERE proxy=?""", (a[2],))
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.job_id') WHERE proxy=?", (a[3],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.job_id',?) WHERE proxy=?", (self.job.id, a[200]))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[201]),))
        self.conn.execute("UPDATE job_item SET observation_id='wrong' WHERE endpoint_id=?", (db.endpoint_id(a[202]),))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[203]),))
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (a[204],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[205]),))
        self.conn.execute("""INSERT INTO job_item(job_id,item_id,endpoint_id,state)
                          SELECT job_id,'legacy',endpoint_id,'partial' FROM job_item WHERE endpoint_id=?""",
                          (db.endpoint_id(a[206]),))
        self.conn.commit()
        for extra in ('', '&max_latency_ms=0.3', '&max_latency_ms=7'):
            with self.subTest(extra=extra):
                self.compare(RANK + extra)
        self.conn.execute("UPDATE job_item SET state='done', observation_id=NULL")
        self.conn.execute("DELETE FROM accesses")
        self.conn.commit()
        self.compare()
        self.compare('&max_latency_ms=7')

    def test_future_outside_threshold_expiry_and_replacement_during_read(self):
        self.prepare(300)
        a = self.addresses
        timings(self.conn, enumerate(a))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, a[-1]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 2, a[0]))
        self.conn.commit()
        suffix = RANK + '&max_latency_ms=25'
        self.assertNotIn('etag', self.compare(suffix).headers)
        self.now += 1
        tag = self.compare(suffix).headers['etag']
        self.now += 1
        decode = proxytool._decode_measurement
        changed = False

        def replace_observation(*args):
            nonlocal changed
            if not changed:
                with closing(self.service.writable_connection()) as writer:
                    writer.execute("UPDATE job_item SET observation_id='new' WHERE endpoint_id=?",
                                   (db.endpoint_id(a[1]),))
                    writer.commit()
                changed = True
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', replace_observation):
            current = self.poll(tag, suffix=suffix)
        self.assertEqual(current.json()['matches']['items'][0]['proxy'], a[1])
        updated = self.poll(current.headers['etag'], suffix=suffix)
        self.assertEqual(updated.json()['matches']['items'][0]['proxy'], a[2])
        self.assertEqual(self.compare(suffix).json()['matches'], updated.json()['matches'])

    def test_unusable_hints_switch_back_to_the_full_reader(self):
        self.prepare(200)
        timings(self.conn, enumerate(reversed(self.addresses)))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?""",
                          (r',"note":"\u0020"}',))
        self.conn.commit()
        with patch.object(private_matches, '_member_rows', wraps=private_matches._member_rows) as pages:
            result = self.poll(suffix=RANK).json()['matches']
            self.assertTrue(pages.called)
            self.assertEqual(result['items'][0]['proxy'], self.addresses[-1])
            pages.reset_mock()
            self.conn.execute("""UPDATE results SET payload=json_set(json_remove(payload,'$.note'),
                                  '$.network_id','other')""")
            self.conn.commit()
            self.assertEqual(self.poll(suffix=RANK).json()['matches']['items'], [])
            self.assertTrue(pages.called)

    def test_revoked_during_ranked_read(self):
        self.prepare(150)
        timings(self.conn, enumerate(reversed(self.addresses)))
        tag = self.poll(suffix=RANK).headers['etag']
        for key, status in (('other', 404), ('limited', 403)):
            self.assertNotIn('192.0.2.', self.poll(tag, status, key=key, suffix=RANK).text)
        decode = proxytool._decode_measurement

        def revoke(*args):
            owner = self.keys.principals['owner']
            self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results'})
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', revoke):
            self.assertNotIn('192.0.2.', self.poll(code=403, suffix=RANK).text)

    def test_exact_integer_order_and_legacy_key(self):
        self.prepare(150)
        a = self.addresses
        timings(self.conn, ((2**53 + (addr != a[-1]), addr) for addr in a))
        self.assertEqual(self.compare().json()['matches']['items'][0]['proxy'], a[-1])
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='other', observation_id=NULL,
                          payload=json_set(payload,'$.checked_at',?,'$.latency_ms',0,'$.job_id','other')
                          WHERE proxy=?""", (self.now-1, a[0]))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='other'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        with patch.object(private_matches, '_ranked_queue', side_effect=AssertionError('legacy key')):
            answer = self.poll(suffix=RANK)
        self.assertEqual(answer.json()['matches']['items'][0]['proxy'], a[0])


class ContinuedSearch(unittest.TestCase):
    setUp = fixture.ContinuedSearch.setUp
    post = fixture.ContinuedSearch.post
    approve = fixture.ContinuedSearch.approve
    finish = fixture.ContinuedSearch.finish
    first = fixture.ContinuedSearch.first
    prepare = fixture.ContinuedSearch.prepare

    def test_duplicate_items_cannot_exceed_a_successors_approved_goal(self):
        self.prepare()
        a = self.addresses
        timings(self.conn, [(80, a[2]), (4, a[8]), (1, a[9])])
        self.conn.executemany("""INSERT INTO job_item(job_id,item_id,endpoint_id,state,observation_id)
                              SELECT job_id,? || item_id,endpoint_id,state,observation_id
                              FROM job_item WHERE item_id=endpoint_id""", [(str(i),) for i in range(40)])
        self.conn.commit()
        for version in (sqlite3.sqlite_version_info, (3, 37, 0)):
            with (patch.object(sqlite3, 'sqlite_version_info', version),
                  patch.object(private_matches, '_ranked_queue', wraps=private_matches._ranked_queue) as ranked):
                response = get(self.client, '/v1/jobs/' + self.head, key='owner', query='matches=true&sort=latency')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(ranked.called, version >= (3, 38))
                self.assertEqual([r['proxy'] for r in response.json()['matches']['items']], [a[9], a[2]])
