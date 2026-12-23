"""Authenticated conditional job reads over the loopback HTTP server."""
from contextlib import closing
from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys


class ProgressValidators(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        scope = jobs.Scope('mine', 'fixture', 1, filters={'pool_id': 'one', 'want': 8})
        self.job = self.store.submit('run', scope).id
        self.store.start(self.job)
        self.store.freeze_run_queue(self.job, dict(added=2000),
                                    lambda: (jobs.QueueItem(str(i)) for i in range(2000)))
        self.batch = '/v1/jobs/progress?ids=' + self.job + ',absent'
        self.detail = '/v1/jobs/' + self.job + '?progress=true'
        self.reader = apiv1.Principal('reader', permissions=frozenset({'jobs.read'}),
                                      collections=('mine',), pools=('one',))
        self.keys = FakeKeys([self.reader])
        with (patch.object(api, 'LegacyKeyStore', return_value=self.keys),
              patch.object(api, 'key_manager', return_value=None)):
            server = api.make_api_server(home, port=0)
        self.service = server.workbench_service
        self.control = server.control_api
        origins = ('http://localhost:9000',)
        self.control.config = replace(self.control.config, allowed_origins=origins, cors_origins=origins)
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.client = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}',
                                                      headers={'Authorization': 'Bearer reader'}, trust_env=False))

    def poll(self, path, tag=None, status=200, **headers):
        if tag:
            headers['If-None-Match'] = tag
        response = self.client.get(path, headers=headers)
        self.assertEqual(response.status_code, status, response.text[:200])
        if status == 200:
            digest = hashlib.sha256(response.content).hexdigest()[:32]
            self.assertEqual(response.headers['etag'], '"' + digest + '"')
        if status == 304:
            self.assertEqual(response.headers['etag'], tag)
            self.assertFalse(response.content)
        return response

    def test_idle_batch_wait_and_detail_skip_the_queue_and_rebuild_cors(self):
        batch = self.poll(self.batch)
        detail = self.poll(self.detail + '&eta=true')
        tag = batch.headers['etag']
        with patch.object(self.service, '_job_reader', side_effect=AssertionError('unexpected recount')):
            for _ in range(5):
                response = self.poll(self.batch, tag, 304, Origin='http://localhost:9000')
                self.assertEqual(response.headers['vary'], 'Origin')
                self.assertEqual(response.headers['access-control-allow-origin'], 'http://localhost:9000')
            self.poll(self.batch + '&wait_s=0.01', tag, 304)
            self.poll(self.detail + '&eta=true', detail.headers['etag'], 304)
        self.assertEqual(self.poll(self.batch, '"other"').content, batch.content)
        self.assertNotIn('eta', self.poll(self.detail, detail.headers['etag']).json())
        self.poll(self.detail + '&matches=true', detail.headers['etag'], 403)
        self.assertNotIn('reader', repr(self.control._page_tags))
        self.assertNotIn(self.job, repr(self.control._page_tags))

    def test_repeated_full_detail_polls_reuse_only_the_authorized_queue_counts(self):
        other = self.store.submit('check', self.store.job(self.job).scope, [jobs.QueueItem('only')])
        count = jobs.JobStore.queue_progress
        with (patch.object(jobs.JobStore, 'queue_progress', autospec=True, side_effect=count) as reads,
              patch.object(self.service, 'connection', wraps=self.service.connection) as opened):
            first = self.poll(self.detail)
            totals = first.json()['progress']
            self.assertEqual(totals['total'], 2000)
            self.assertEqual(self.poll(self.detail).content, first.content)
            forecast = self.poll(self.detail + '&eta=true').json()
            self.assertEqual(forecast['progress'], totals)
            self.assertIn('eta', forecast)
            self.assertEqual(reads.call_count, 1)
            other_path = f'/v1/jobs/{other.id}?progress=true'
            self.assertEqual(self.poll(other_path).json()['progress']['total'], 1)
            self.assertEqual(self.poll(self.detail).content, first.content)
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)
            self.keys.principals['reader'] = replace(self.reader, collections=('other',))
            self.poll(self.detail, status=404)
            self.keys.principals['reader'] = replace(self.reader, permissions=frozenset())
            self.poll(self.detail, status=403)
            self.assertEqual(reads.call_count, 2)

    def test_commit_between_version_sample_and_snapshot_cannot_mix_counts_and_checkpoint(self):
        original = self.poll(self.detail).json()['progress']
        connect = self.service._take_stream_reader

        def commit_before_read():
            with closing(self.service.writable_connection()) as writer, writer:
                writer.execute('BEGIN IMMEDIATE')
                store = jobs.JobStore(writer)
                store.claim(self.job, item_id='2')
                store.save_checkpoint(self.job, 'execution',
                                      dict(queue_seq=original['last_seq'], active_requests=1), emit=False)
            return connect()

        with patch.object(self.service, '_take_stream_reader', commit_before_read):
            current = self.poll(self.detail)
        snapshot = current.json()
        self.assertEqual(snapshot['progress']['last_seq'], original['last_seq'])
        self.assertEqual(snapshot['progress']['by_state']['probing'], 1)
        self.assertEqual(snapshot['active_requests'], 1)
        self.assertEqual(self.poll(self.detail).content, current.content)

    def test_no_event_commits_and_uncommitted_writes(self):
        before = self.poll(self.batch)
        tag = before.headers['etag']
        self.conn.execute('BEGIN IMMEDIATE')
        self.store.claim(self.job, item_id='2')
        self.poll(self.batch, tag, 304)
        self.conn.commit()
        changed = self.poll(self.batch, tag).json()['items'][0]['progress']
        self.assertEqual(changed['last_seq'], before.json()['items'][0]['progress']['last_seq'])
        self.assertEqual(changed['by_state']['probing'], 1)
        detail = self.poll(self.detail)
        with closing(self.service.writable_connection()) as writer:
            sample = dict(found=3, queue_seq=changed['last_seq'])
            jobs.JobStore(writer).save_checkpoint(self.job, 'execution', sample, emit=False)
        self.assertEqual(self.poll(self.detail, detail.headers['etag']).json()['found'], 3)
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_order_and_grants_are_revalidated_without_a_database_change(self):
        tag = self.poll(self.batch).headers['etag']
        detail = self.poll(self.detail)
        self.poll(self.batch + ',' + self.job, tag, 400)
        reversed_ids = self.poll('/v1/jobs/progress?ids=absent,' + self.job, tag)
        self.assertEqual(reversed_ids.json()['items'][0]['id'], 'absent')
        self.keys.principals['reader'] = replace(self.reader, pools=('other',))
        self.assertEqual(self.poll(self.batch, tag).json()['visible'], 0)
        self.keys.principals['reader'] = replace(self.reader, collections=('other',))
        self.assertEqual(self.poll(self.batch, tag).json()['visible'], 0)
        self.poll(self.detail, detail.headers['etag'], 404)
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset())
        self.poll(self.batch, tag, 403)

    def test_commit_racing_the_first_read_cannot_validate_an_old_tag(self):
        read = jobs.JobStore.progress_many

        def race(store, ids, **scopes):
            result = read(store, ids, **scopes)
            with closing(self.service.writable_connection()) as writer:
                jobs.JobStore(writer).claim(self.job, item_id='2')
            return result

        with patch.object(jobs.JobStore, 'progress_many', race):
            first = self.poll(self.batch)
        self.assertEqual(first.json()['items'][0]['progress']['by_state']['probing'], 0)
        next_poll = self.poll(self.batch, first.headers['etag'])
        self.assertEqual(next_poll.json()['items'][0]['progress']['by_state']['probing'], 1)

    def test_missing_and_reopened_database_never_inherit_a_tag(self):
        first = self.poll(self.batch)
        tag = first.headers['etag']
        alternate = self.service.db_path.with_name('alternate.sqlite3')
        with patch.object(self.service, 'db_path', alternate):
            self.assertEqual(self.poll(self.batch, tag).json()['visible'], 0)
            conn, _ = db.open_db(alternate)
            with closing(conn):
                self.assertEqual(self.poll(self.batch, tag).json()['visible'], 0)
        self.store.claim(self.job, item_id='0')
        current = self.poll(self.batch, tag)
        self.assertEqual(current.json()['items'][0]['progress']['by_state']['probing'], 1)
