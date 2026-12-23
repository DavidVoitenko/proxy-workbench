"""Loopback HTTP reads of committed job streams across worker commits."""
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get
from tests.support.workbench_support import add_candidate


class JobStreams(unittest.TestCase):
    count = 70

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.conn.execute('BEGIN')
        self.addresses = [f'http://192.0.2.1:{8080 + i}' for i in range(self.count)]
        self.ends = [add_candidate(self.conn, address) for address in self.addresses]
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        store = jobs.JobStore(self.conn)
        self.job = store.submit('check', scope, map(jobs.QueueItem, self.ends)).id
        store.start(self.job)
        self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                              [(e, e) for e in self.ends])
        verdict = json.dumps(dict(collection_id=scope.collection_id, check_passed=True,
                                  checked_at=100, valid_until=200))
        self.conn.executemany(
            "INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,"
            "profile_revision,started_at,verdict) VALUES (?,?,?,?,1,'fixture',1,100,?)",
            [(e, self.job, e, e, verdict) for e in self.ends])
        for i in range(0, self.count, jobs.SCAN_BATCH_SIZE):
            store.finish_scan_batch(self.job, [(e, 'done', e, None) for e in self.ends[i:i + jobs.SCAN_BATCH_SIZE]])
        self.conn.commit()
        self.reader = apiv1.Principal('reader', collections=(scope.collection_id,),
                                      permissions=frozenset({'jobs.read', 'read.results', 'read.results.detail'}))
        self.keys = FakeKeys([self.reader])
        with (patch.object(api, 'LegacyKeyStore', return_value=self.keys),
              patch.object(api, 'key_manager', return_value=None)):
            self.server = api.make_api_server(home, port=0)
        self.service = self.server.workbench_service
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def page(self, route='results', cursor='', limit=10, status=200):
        path = f'/v1/jobs/{self.job}/{route}?limit={limit}'
        if cursor:
            path += '&cursor=' + cursor
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as client:
            client.request('GET', path, headers={'Authorization': 'Bearer reader'})
            response = client.getresponse()
            body = response.read().decode()
            self.assertEqual(response.status, status, body[:200])
            return body

    def frames(self, *args, **kwargs):
        body = self.page(*args, **kwargs)
        return [(frame.splitlines()[0].removeprefix('id: '), json.loads(frame.split('data: ', 1)[1]))
                for frame in body.split('\n\n') if frame]

    def test_many_resumes_share_a_reader_without_pinning_the_wal(self):
        cursor = ''
        actual = []
        with patch.object(self.service, 'connection', wraps=self.service.connection) as opened:
            while frames := self.frames(cursor=cursor):
                actual.extend(row['data']['proxy'] for _, row in frames)
                cursor = frames[-1][0]
                self.assertLessEqual(len(actual), self.count)
            self.assertEqual(actual, self.addresses)
            events = self.frames('events', limit=5)
            later = self.frames('events', events[-1][0], limit=5)
            self.assertEqual([row['seq'] for _, row in events + later], list(range(1, 11)))
            self.assertEqual(opened.call_count, 1)
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_reconnect_sees_committed_removals_and_checks_permissions_again(self):
        cursor, _ = self.frames(limit=1)[0]
        self.conn.execute('BEGIN IMMEDIATE')
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.ends[1],))
        self.conn.execute("UPDATE endpoints SET canonical='http://private:canary@192.0.2.1:8082' WHERE id=?",
                          (self.ends[2],))
        self.assertEqual(self.frames(cursor=cursor, limit=1)[0][1]['data']['proxy'], self.addresses[1])
        self.conn.commit()
        rows = self.frames(cursor=cursor, limit=40)
        self.assertEqual([row['data']['proxy'] for _, row in rows], self.addresses[3:43])
        self.assertNotIn('canary', str(rows))
        self.keys.principals['reader'] = replace(self.reader, collections=('elsewhere',))
        for route in ('results', 'events'):
            self.page(route, status=404)
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset({'jobs.read'}))
        self.page(cursor=cursor, status=403)

    def test_slow_consumer_releases_the_snapshot_before_the_next_batch(self):
        response = get(self.server.control_api, f'/v1/jobs/{self.job}/results', key='reader')
        self.assertEqual(response.status, 200)
        with closing(iter(response.stream)) as frames:
            next(frames)
            self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.ends[32],))
            self.conn.commit()
            self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)
            addresses = [json.loads(frame.split('data: ', 1)[1])['data']['proxy'] for frame in frames]
        self.assertEqual(addresses, self.addresses[1:32] + self.addresses[33:])

    def test_concurrent_streams_get_distinct_snapshots(self):
        self.page(limit=1)
        with self.service._job_reader(stream=True) as snapshot:
            self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.ends[0],))
            self.conn.commit()
            self.assertEqual(self.frames(limit=1)[0][1]['data']['proxy'], self.addresses[1])
            rows = snapshot.result_events(snapshot.job(self.job), after_seq=0, limit=1)
            self.assertEqual(rows[0][4], self.addresses[0])

    def test_file_changes_and_shutdown_discard_the_idle_reader(self):
        self.page(limit=1)
        alternate = self.service.db_path.with_name('another.sqlite3')
        with patch.object(self.service, 'db_path', alternate):
            self.page(status=404)
            self.assertFalse(alternate.exists())
            with closing(sqlite3.connect(alternate)) as conn:
                conn.execute('CREATE TABLE other(id)')
                self.page(status=404)
        self.page(limit=1)
        idle = self.service._idle_stream_reader[1]
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(sqlite3.ProgrammingError):
            idle.execute('SELECT 1')
