"""Job list pages read only their own rows instead of sorting the whole table.

The optional ``job_created`` and ``job_collection_created`` indexes are created
only by paths that already write. Every read returns the same rows with and
without them; only the cost changes. All data is synthetic and local.
"""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_resilience import Keys, request

LIST_INDEXES = {'job_created', 'job_collection_created', 'job_state_created'}
HISTORY = 2400
COLLECTIONS = 12
NOTE = 'synthetic-filter-' * 40
SUMMARY = jobs._SUMMARY_COLUMNS


def synthetic_rows(start, count):
    """Repeating timestamps force ties on created_at; some legacy rows have none."""
    rows = []
    for i in range(start, start + count):
        collection = f'c{i % COLLECTIONS}'
        created = None if i % 251 == 7 else 1000.0 + (i * 7919) % 613
        scope = jobs.Scope(collection, 'profile', 1, filters={'note': NOTE})
        rows.append((f'job-{(i * 2654435761) % 1000003:07d}-{i}', 'scan' if i % 3 else 'check',
                     jobs.JOB_STATES[i % len(jobs.JOB_STATES)], scope.to_json(), 'digest',
                     'profile', 1, collection, created))
    return rows


def insert(conn, rows):
    conn.execute('BEGIN')
    conn.executemany('INSERT INTO job (id, kind, state, scope_json, input_digest, profile_id,'
                     ' profile_revision, collection_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)', rows)
    conn.execute('COMMIT')


def ordered(rows, *, newest_first=False):
    # SQLite sorts NULL before every number in ascending order.
    key = lambda row: (row[8] is not None, row[8] or 0.0, row[0])
    return sorted(rows, key=key, reverse=newest_first)


def window(rows, limit, offset):
    rows = rows[offset:]
    return rows if limit is None else rows[:limit]


def index_names(conn):
    return {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='job'")}


class Recorder:
    """Pass-through connection that remembers the store's statements."""

    def __init__(self, conn):
        self.conn, self.statements = conn, []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return self.conn.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self.conn, name)


class JobListCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db.migrate(self.home)
        self.conn = db.connect(self.home)
        self.addCleanup(self.conn.close)
        self.rows = synthetic_rows(0, HISTORY)
        insert(self.conn, self.rows)

    def add_indexes(self):
        self.conn.execute('BEGIN IMMEDIATE')
        jobs.install_list_indexes(self.conn)
        self.conn.execute('COMMIT')
        self.assertLessEqual(LIST_INDEXES, index_names(self.conn))

    def steps(self, call):
        counter = [0]

        def tick():
            counter[0] += 1
            return 0

        self.conn.set_progress_handler(tick, 1)
        try:
            result = call()
        finally:
            self.conn.set_progress_handler(None, 1)
        return counter[0], result

    def plan(self, call):
        """EXPLAIN QUERY PLAN of the exact statement a store call issues."""
        recorder = Recorder(self.conn)
        call(jobs.JobStore(recorder))
        (sql, params), = [entry for entry in recorder.statements if 'FROM job' in entry[0]]
        return [row[3] for row in self.conn.execute('EXPLAIN QUERY PLAN ' + sql, params)]

    def reads(self):
        """Every list, page and count the API, GUI, runner and CLI ask for."""
        store = jobs.JobStore(self.conn)
        answers = {}
        scopes = (None, [], ['c3'], ['c3', 'c7', 'c11'], ['missing'], ['c5', 'missing'])
        pages = ((None, 0), (50, 0), (1, 0), (7, 13), (50, 600), (None, 2000), (50, HISTORY - 3),
                 (10, HISTORY + 10))
        for scope in scopes:
            key = tuple(scope) if scope is not None else None
            answers['count', key] = store.count_jobs(collection_ids=scope)
            for limit, offset in pages:
                answers['summaries', key, limit, offset] = store.job_summaries(
                    collection_ids=scope, limit=limit, offset=offset)
                for newest in (False, True):
                    answers['jobs', key, limit, offset, newest] = [job.to_json() for job in store.jobs(
                        collection_ids=scope, limit=limit, offset=offset, newest_first=newest)]
        for kind, state in ((None, 'queued'), (None, 'running'), ('scan', 'paused'), ('check', None)):
            for limit, newest in ((None, False), (1, False), (8, True)):
                answers['filtered', kind, state, limit, newest] = [job.id for job in store.jobs(
                    kind=kind, state=state, limit=limit, newest_first=newest)]
        return answers

    def test_pages_keep_order_scope_and_pagination_with_and_without_indexes(self):
        self.assertFalse(LIST_INDEXES & index_names(self.conn))
        before = self.reads()
        self.add_indexes()
        self.assertEqual(self.reads(), before)
        for scope in (None, ['c3'], ['c3', 'c7', 'c11'], ['missing']):
            chosen = ordered([row for row in self.rows if scope is None or row[7] in scope])
            self.assertEqual(before['count', tuple(scope) if scope else None], len(chosen))
            for limit, offset in ((50, 0), (7, 13), (None, 2000), (10, HISTORY + 10)):
                key = tuple(scope) if scope else None
                expected = window(chosen, limit, offset)
                self.assertEqual([row['id'] for row in before['summaries', key, limit, offset]],
                                 [row[0] for row in expected])
                self.assertEqual([job['id'] for job in before['jobs', key, limit, offset, False]],
                                 [row[0] for row in expected])
                newest = window(ordered(chosen, newest_first=True), limit, offset)
                self.assertEqual([job['id'] for job in before['jobs', key, limit, offset, True]],
                                 [row[0] for row in newest])
        summary = before['summaries', ('c3',), 1, 0][0]
        self.assertEqual(set(summary), set(SUMMARY) | {'stream'})
        self.assertEqual(summary['stream'], 'job:' + summary['id'])
        self.assertEqual(before['summaries', (), 50, 0], [])
        self.assertEqual(before['count', ()], 0)
        queued = ordered([row for row in self.rows if row[2] == 'queued'], newest_first=True)
        self.assertEqual(before['filtered', None, 'queued', 8, True], [row[0] for row in queued[:8]])

    def test_page_reads_only_its_rows_once_the_indexes_exist(self):
        store = jobs.JobStore(self.conn)
        calls = {
            'page': lambda s: s.job_summaries(limit=50),
            'scoped': lambda s: s.job_summaries(collection_ids=['c3'], limit=50),
            'full': lambda s: s.jobs(limit=50),
            'full_scoped': lambda s: s.jobs(collection_ids=['c3'], limit=50, newest_first=True),
        }
        old_plans = {name: self.plan(call) for name, call in calls.items()}
        for name, plan in old_plans.items():
            self.assertIn('USE TEMP B-TREE FOR ORDER BY', plan, name)
        old = {name: self.steps(lambda c=call: c(store))[0] for name, call in calls.items()}
        old['count'] = self.steps(lambda: store.count_jobs(collection_ids=['c3', 'c7']))[0]

        self.add_indexes()
        new_plans = {name: self.plan(call) for name, call in calls.items()}
        for name, plan in new_plans.items():
            self.assertNotIn('USE TEMP B-TREE FOR ORDER BY', plan, name)
        self.assertTrue(any('job_created' in step for step in new_plans['page']), new_plans['page'])
        self.assertTrue(any('job_collection_created' in step for step in new_plans['scoped']),
                        new_plans['scoped'])
        new = {name: self.steps(lambda c=call: c(store))[0] for name, call in calls.items()}
        new['count'] = self.steps(lambda: store.count_jobs(collection_ids=['c3', 'c7']))[0]
        for name in old:
            self.assertLess(new[name] * 5, old[name], (name, old[name], new[name]))

        # A first page no longer grows with the history behind it.
        insert(self.conn, synthetic_rows(HISTORY, HISTORY))
        grown = {name: self.steps(lambda c=call: c(store))[0] for name, call in calls.items()}
        for name in calls:
            self.assertLess(grown[name], new[name] * 1.25, (name, new[name], grown[name]))

    def test_runner_seeks_active_jobs_even_when_every_older_job_has_finished(self):
        store = jobs.JobStore(self.conn)
        with self.conn:
            self.conn.execute("UPDATE job SET state='succeeded'")
            self.conn.execute("UPDATE job SET state='queued' WHERE rowid % 100 = 0")
        calls = (lambda s: s.jobs(state='queued', limit=8, newest_first=True),
                 lambda s: s.jobs(state='running', limit=1),
                 lambda s: s.jobs(kind='scan', state='paused', newest_first=True))
        before = [self.steps(lambda c=c: [j.id for j in c(store)]) for c in calls]
        self.add_indexes()
        for call, (cost, ids) in zip(calls, before):
            plan = self.plan(call)
            self.assertTrue(any('job_state_created' in step for step in plan), plan)
            self.assertNotIn('USE TEMP B-TREE FOR ORDER BY', plan)
            steps, actual = self.steps(lambda: [j.id for j in call(store)])
            self.assertEqual(actual, ids)
            self.assertLess(steps * 5, cost)
        with self.conn:
            self.conn.execute("UPDATE job SET state='running' WHERE id=?", (before[0][1][0],))
        self.assertEqual([j.id for j in calls[1](store)], before[0][1][:1])
        self.assertEqual([j.id for j in calls[0](store)][:7], before[0][1][1:])

    def test_reads_never_create_the_indexes(self):
        version = self.conn.execute('PRAGMA user_version').fetchone()[0]
        reader = sqlite3.connect(self.home.joinpath(db.DB_FILENAME).as_uri() + '?mode=ro', uri=True)
        self.addCleanup(reader.close)
        store = jobs.JobStore(reader)
        rows = store.job_summaries(collection_ids=['c3'], limit=5, offset=2)
        self.assertEqual(len(rows), 5)
        self.assertEqual(len(store.jobs(limit=3, newest_first=True)), 3)
        self.assertEqual(store.count_jobs(), HISTORY)
        self.assertEqual(reader.total_changes, 0)
        self.assertFalse(LIST_INDEXES & index_names(self.conn))

        # The first job written brings them along, without a schema version bump.
        writer = jobs.JobStore(self.conn, clock=lambda: 5000.0)
        job = writer.create_job('scan', jobs.Scope('c3', 'profile', 1))
        self.assertLessEqual(LIST_INDEXES, index_names(self.conn))
        self.assertEqual(self.conn.execute('PRAGMA user_version').fetchone()[0], version)
        self.assertEqual(store.job_summaries(collection_ids=['c3'], limit=1, offset=0)[0]['id'],
                         ordered([row for row in self.rows if row[7] == 'c3'])[0][0])
        self.assertEqual(store.jobs(limit=1, newest_first=True)[0].id, job.id)
        self.assertEqual(store.count_jobs(), HISTORY + 1)
        with self.assertRaises(jobs.Conflict):
            writer.create_job('scan', jobs.Scope('c3', 'profile', 1), job_id=job.id)
        self.assertLessEqual(LIST_INDEXES, index_names(self.conn))

    def test_scoped_api_listing_is_identical_on_indexed_and_legacy_files(self):
        client = apiv1.ApiV1(api.WorkbenchService(self.home), Keys(collections=('c3', 'c7')))

        def listing():
            pages, cursor = [], None
            while True:
                query = 'compact=true&limit=37' + (f'&cursor={cursor}' if cursor else '')
                reply = client.handle(request('GET', '/v1/jobs', query=query))
                self.assertEqual(reply.status_code, 200, reply.body)
                pages.append(reply.json())
                cursor = pages[-1].get('next_cursor')
                if not cursor:
                    return pages

        def full_page():
            first = client.handle(request('GET', '/v1/jobs', query='limit=20'))
            self.assertEqual(first.status_code, 200, first.body)
            cursor = first.json()['next_cursor']
            reply = client.handle(request('GET', '/v1/jobs', query=f'limit=20&cursor={cursor}'))
            self.assertEqual(reply.status_code, 200, reply.body)
            return reply.json()

        legacy, legacy_full = listing(), full_page()
        self.assertFalse(LIST_INDEXES & index_names(self.conn))
        self.add_indexes()
        self.assertEqual(listing(), legacy)
        self.assertEqual(full_page(), legacy_full)
        visible = ordered([row for row in self.rows if row[7] in ('c3', 'c7')])
        items = [item for page in legacy for item in page['items']]
        self.assertEqual([item['id'] for item in items], [row[0] for row in visible])
        self.assertEqual({page['total'] for page in legacy}, {len(visible)})
        self.assertEqual({item['collection_id'] for item in items}, {'c3', 'c7'})
        self.assertNotIn(NOTE, json.dumps(items))
        self.assertEqual([job['id'] for job in legacy_full['items']], [row[0] for row in visible[20:40]])


class HistoricalJobTables(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_install_schema_adds_the_indexes_idempotently(self):
        conn = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(conn.close)
        jobs.install_schema(conn)
        jobs.install_schema(conn)
        self.assertEqual(index_names(conn) & LIST_INDEXES, LIST_INDEXES)
        self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 0)

    def test_a_table_that_cannot_take_an_index_keeps_working(self):
        for columns, expected in (('id TEXT PRIMARY KEY, kind TEXT, state TEXT, created_at REAL',
                                   {'job_created', 'job_state_created'}),
                                  ('id TEXT PRIMARY KEY, kind TEXT, state TEXT', set())):
            with self.subTest(columns=columns):
                conn = sqlite3.connect(':memory:', isolation_level=None)
                self.addCleanup(conn.close)
                conn.execute(f'CREATE TABLE job({columns})')
                jobs.install_schema(conn)
                self.assertEqual(index_names(conn) & LIST_INDEXES, expected)
                conn.execute('BEGIN IMMEDIATE')
                jobs.install_list_indexes(conn)
                self.assertTrue(conn.in_transaction)
                conn.execute("INSERT INTO job (id, kind, state) VALUES ('legacy', 'scan', 'queued')")
                conn.execute('COMMIT')
                self.assertEqual(conn.execute('SELECT id FROM job').fetchall(), [('legacy',)])


if __name__ == '__main__':
    unittest.main()
