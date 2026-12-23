"""Job polling reads committed SQLite snapshots even while the worker is writing."""
from contextlib import closing
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get


class JobPolling(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / db.DB_FILENAME
        conn, _ = db.open_db(path)
        self.enterContext(closing(conn))
        self.assertEqual(conn.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
        store = jobs.JobStore(conn)
        self.job = store.submit('check', jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1))
        self.queued = [event.to_json() for event in store.events(self.job.id)]
        self.detail = '/v1/jobs/' + self.job.id
        self.streams = [(self.detail + '/events', ''), ('/v1/events', 'stream=job:' + self.job.id)]

        self.writer = self.enterContext(closing(db.connect(path)))
        self.writer.execute('BEGIN IMMEDIATE')
        worker = jobs.JobStore(self.writer)
        worker.start(self.job.id)
        self.running = [event.to_json() for event in worker.events(self.job.id)]
        self.assertTrue(self.writer.in_transaction)
        self.assertEqual(store.job(self.job.id).state, 'queued')

        service = api.WorkbenchService(home)
        self.addCleanup(service._progress_version.close)
        other = apiv1.Principal('other', collections=('other-collection',), permissions=ADMIN.permissions)
        self.api = apiv1.ApiV1(service, FakeKeys([ADMIN, other]))
        self.writable = self.enterContext(patch.object(service, 'writable_connection',
                                                       wraps=service.writable_connection))
        self.statements = []
        connect = sqlite3.connect

        def traced_connection(*args, **kwargs):
            connection = connect(*args, **kwargs)
            # A regression attempting BEGIN IMMEDIATE must fail promptly.
            connection.execute('PRAGMA busy_timeout=1')
            connection.set_trace_callback(self.statements.append)
            return connection

        self.enterContext(patch.object(sqlite3, 'connect', traced_connection))

    def test_queue_depth_includes_paused_work_but_running_counts_only_committed_workers(self):
        def check(queued, running, paused):
            expected = dict(queued=queued, running=running, paused=paused,
                            depth=queued + running + paused, capacity=apiv1.ApiConfig().max_queue_depth)
            direct = get(self.api, '/v1/queue', key=ADMIN.key_id)
            self.assertEqual(direct.status_code, 200)
            self.assertEqual(direct.json(), expected)
            self.assertEqual(get(self.api, '/v1/service', key=ADMIN.key_id).json()['queue'], expected)

        check(1, 0, 0)
        self.writer.commit()
        check(0, 1, 0)
        store = jobs.JobStore(self.writer)
        store.pause(self.job.id)
        check(0, 0, 1)
        other = store.submit('check', self.job.scope)
        third = store.submit('check', self.job.scope)
        store.start(other.id)
        check(1, 1, 1)
        limited = apiv1.ApiV1(self.api.service, FakeKeys([ADMIN]), apiv1.ApiConfig(max_queue_depth=3))
        with self.assertRaises(apiv1.ApiError) as full:
            limited._check_queue()
        self.assertEqual(full.exception.code, 'E_LIMIT_QUEUE')
        store.cancel(self.job.id)
        limited._check_queue()
        check(1, 1, 0)
        store.finish(other.id)
        store.cancel(third.id)
        check(0, 0, 0)
        self.writable.assert_not_called()

    def test_queue_does_not_report_spare_capacity_when_the_database_is_unreadable(self):
        for fault in (patch.object(self.api.service, 'connection', return_value=None),
                      patch.object(jobs.JobStore, 'active_counts', side_effect=sqlite3.DatabaseError('private'))):
            with fault:
                response = get(self.api, '/v1/queue', key=ADMIN.key_id)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()['error']['code'], 'E_STATE_SNAPSHOT_STATIC')
                self.assertNotIn('private', json.dumps(response.json()))
                with self.assertRaises(apiv1.ApiError) as failure:
                    self.api._check_queue()
                self.assertEqual(failure.exception.status, 503)

    def test_list_and_detail_follow_commits_while_the_writer_is_active(self):
        for state in ('queued', 'running'):
            with self.subTest(state=state, route='list'):
                response = get(self.api, '/v1/jobs', key=ADMIN.key_id)
                self.assertEqual(response.status_code, 200)
                page = response.json()
                self.assertEqual(page['total'], 1)
                self.assertEqual([(item['id'], item['state']) for item in page['items']], [(self.job.id, state)])
            with self.subTest(state=state, route='detail'):
                response = get(self.api, self.detail, key=ADMIN.key_id)
                self.assertEqual(response.status_code, 200, response.json())
                self.assertEqual(response.json()['state'], state)
            if state == 'queued':
                self.writer.commit()

    def frames(self, path, query):
        response = get(self.api, path, query=query, key=ADMIN.key_id)
        self.assertEqual(response.status_code, 200, response.body)
        self.assertTrue(response.content_type.startswith('text/event-stream'))
        frames = list(response.stream)
        events = [json.loads(frame.split('data: ', 1)[1]) for frame in frames]
        return events, frames[-1].splitlines()[0].removeprefix('id: ') if frames else None

    def test_both_job_streams_exclude_uncommitted_events_then_resume_at_the_cursor(self):
        cursors = {}
        for path, query in self.streams:
            with self.subTest(route=path, phase='writing'):
                events, cursor = self.frames(path, query)
                self.assertEqual(events, self.queued)
                self.assertTrue(cursor)
                cursors[path] = cursor
        self.writer.commit()
        for path, query in self.streams:
            with self.subTest(route=path, phase='committed'):
                events, _ = self.frames(path, query)
                self.assertEqual(events, self.running)
                if path in cursors:
                    resume = '&'.join(filter(None, (query, 'cursor=' + cursors[path])))
                    events, _ = self.frames(path, resume)
                    self.assertEqual(events, self.running[len(self.queued):])

    def test_foreign_collection_is_hidden_before_and_after_commit(self):
        for phase in ('writing', 'committed'):
            with self.subTest(phase=phase):
                page = get(self.api, '/v1/jobs', key='other')
                self.assertEqual(page.status_code, 200)
                self.assertEqual((page.json()['total'], page.json()['items']), (0, []))
                for path, query in [(self.detail, ''), *self.streams]:
                    response = get(self.api, path, query=query, key='other')
                    self.assertEqual(response.status_code, 404, path)
                    self.assertEqual(response.json()['error']['code'], 'E_STATE_NOT_FOUND')
                    self.assertIsNone(response.stream)
            if phase == 'writing':
                self.writer.commit()

    def test_uncontended_polling_does_not_open_a_writer_or_install_schema(self):
        self.writer.commit()
        for path, query in [('/v1/jobs', ''), (self.detail, ''), *self.streams]:
            response = get(self.api, path, query=query, key=ADMIN.key_id)
            self.assertEqual(response.status_code, 200, path)
            if response.stream is not None:
                self.assertTrue(list(response.stream))
        sql = [' '.join(statement.upper().split()) for statement in self.statements]
        self.assertTrue(any(statement.startswith('SELECT ') for statement in sql))
        forbidden = ('BEGIN IMMEDIATE', 'BEGIN EXCLUSIVE', 'CREATE ', 'ALTER ', 'DROP ',
                     'INSERT ', 'REPLACE ', 'UPDATE ', 'DELETE ')
        self.assertEqual([statement for statement in sql if statement.startswith(forbidden)], [])
        self.writable.assert_not_called()

    def test_progress_is_opt_in_scoped_and_reads_only_the_committed_queue(self):
        parameters = apiv1.openapi_document()['paths']['/v1/jobs/{id}']['get']['parameters']
        query, = [entry for entry in parameters if entry['in'] == 'query']
        self.assertEqual((query['style'], query['explode']), ('form', True))
        self.assertEqual(query['schema']['properties']['progress'], {'type': 'boolean'})
        self.writer.commit()
        store = jobs.JobStore(self.writer)
        store.cancel(self.job.id)
        job = store.submit('check', self.job.scope, [jobs.QueueItem(f'item-{i}') for i in range(3)])
        store.start(job.id)
        store.save_checkpoint(job.id, 'context', {'example': 'private-checkpoint-marker'})
        path = '/v1/jobs/' + job.id
        self.writer.execute('BEGIN IMMEDIATE')
        item = store.claim(job.id)
        store.finish_item(job.id, item.item_id, 'done', observation_id='obs-fixture')
        self.statements.clear()
        self.assertNotIn('progress', get(self.api, path, key=ADMIN.key_id).json())
        self.assertEqual(get(self.api, path, key='other', query='progress=true').status_code, 404)
        self.assertEqual(get(self.api, path, key=ADMIN.key_id, query='progress=maybe').status_code, 400)
        self.assertFalse(any('JOB_ITEM' in s.upper() for s in self.statements))
        for done in (0, 1):
            reply = get(self.api, path, key=ADMIN.key_id, query='progress=true')
            self.assertEqual(reply.status_code, 200, reply.json())
            self.assertNotIn('private-checkpoint-marker', json.dumps(reply.json()))
            progress = reply.json()['progress']
            self.assertEqual((progress['total'], progress['finished'], progress['unfinished']), (3, done, 3-done))
            self.assertEqual((progress['by_state']['pending'], progress['by_state']['done']), (3-done, done))
            if not done:
                seq = progress['last_seq']
                self.writer.commit()
            else:
                self.assertGreater(progress['last_seq'], seq)

    def test_list_items_and_total_cannot_straddle_a_concurrent_commit(self):
        self.writer.commit()
        original = jobs.JobStore.jobs

        def append_after_read(store, **kwargs):
            page = original(store, **kwargs)
            jobs.JobStore(self.writer).submit('check', self.job.scope)
            return page

        with patch.object(jobs.JobStore, 'jobs', append_after_read):
            page = get(self.api, '/v1/jobs', key=ADMIN.key_id).json()
        self.assertEqual((len(page['items']), page['total']), (1, 1))
        newer = get(self.api, '/v1/jobs', key=ADMIN.key_id).json()
        self.assertEqual((len(newer['items']), newer['total']), (2, 2))

    def test_running_sample_is_scoped_to_the_current_queue_even_if_clock_is_unchanged(self):
        self.writer.commit()
        store = jobs.JobStore(self.writer, clock=lambda: 12345.0)
        store.cancel(self.job.id)
        job = store.submit('check', self.job.scope, [jobs.QueueItem('first'), jobs.QueueItem('second')])
        store.start(job.id)
        path = '/v1/jobs/' + job.id

        def poll():
            return get(self.api, path, key=ADMIN.key_id, query='progress=true').json()

        def sample(requests):
            store.save_checkpoint(job.id, 'execution', dict(
                queue_seq=store.last_seq(job.id), requests=requests, active_requests=1, checked=0,
                pending=2, notes='private-marker', target_index='private-marker'), emit=False)

        sample(1)
        first = poll()
        self.assertEqual((first['sampled_at'], first['requests'], first['active_requests']), (12345, 1, 1))
        self.assertNotIn('private-marker', json.dumps(first))
        self.assertNotIn('queue_seq', first)
        store.pause(job.id)
        store.resume(job.id)
        store.start(job.id)
        stale = poll()
        self.assertGreater(stale['progress']['last_seq'], first['progress']['last_seq'])
        self.assertTrue({'sampled_at', 'requests', 'active_requests', 'checked'}.isdisjoint(stale))
        self.writer.execute('BEGIN IMMEDIATE')
        sample(2)
        self.assertNotIn('active_requests', poll())
        self.writer.commit()
        current = poll()
        self.assertEqual((current['sampled_at'], current['requests']), (12345, 2))
        self.writable.assert_not_called()

    def test_polling_never_creates_a_database_or_missing_job_tables(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / db.DB_FILENAME
        client = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([ADMIN]))
        for empty in (True, False):
            if not empty:
                with closing(sqlite3.connect(path)) as conn:
                    conn.execute('CREATE TABLE fixture (value TEXT)')
            self.assertEqual(get(client, '/v1/queue', key=ADMIN.key_id).json()['depth'], 0)
            self.assertEqual(get(client, '/v1/jobs', key=ADMIN.key_id).json()['items'], [])
            self.assertEqual(get(client, self.detail, key=ADMIN.key_id).status_code, 404)
            self.assertEqual(get(client, self.detail + '/events', key=ADMIN.key_id).status_code, 404)
            if empty:
                self.assertFalse(path.exists())
            else:
                with closing(sqlite3.connect(path)) as conn:
                    self.assertEqual(conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),
                                     [('fixture',)])
