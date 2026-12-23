"""Both old JSON readers and interrupted collectors see only committed feed sets."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.feed_cursor import CompletedFeeds
from tests.proxies.checks import test_cli_resume_collection as cli_fixtures
from tests.support.offline_guard import offline_network


def key(index):
    return hashlib.sha256(str(index).encode()).hexdigest()


class FeedText(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.job = self.store.submit('collect',jobs.Scope(db.PUBLIC_COLLECTION_ID, 'unprofiled', 1))
        self.feeds = CompletedFeeds()

    def save(self, **fields):
        record = dict(requests=len(self.feeds), completed_feeds=self.feeds.checkpoint(), **fields)
        return self.store.save_checkpoint(self.job.id,'execution',record,emit=False)

    def verify(self, expected, **fields):
        with closing(sqlite3.connect(self.home / db.DB_FILENAME)) as reader:
            name, kind, valid, payload = reader.execute(
                'SELECT name, typeof(state_json), json_valid(state_json), state_json FROM checkpoint '
                "WHERE job_id=? AND name='execution'",(self.job.id,)).fetchone()
            self.assertEqual((name,kind,valid),('execution','text',1))
            self.assertEqual(reader.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        record = json.loads(payload)
        self.assertEqual(record,self.store.checkpoint(self.job.id,'execution')['state'])
        self.assertEqual(record,self.store.checkpoint(self.job.id)['execution']['state'])
        self.assertCountEqual(record.pop('completed_feeds'),expected)
        self.assertEqual(record,dict(requests=len(expected),**fields))

    def test_roundtrip_boundaries_growth_and_intersection(self):
        for i in range(1,270):
            self.feeds.add(key(i))
            self.feeds.add(key(i))
            value = 'ж'*1500 if i in (67,129) else '✓'
            self.save(message=value)
            if i in (1,63,64,65,66,67,68,127,128,129,130,269):
                self.verify([key(j) for j in range(1,i+1)],message=value)
        keep = [key(i) for i in range(75,200)]
        self.feeds.intersection_update(keep)
        self.save()
        self.verify(keep)
        self.feeds.add(key(72))
        self.save()
        self.verify([*keep,key(72)])
        self.assertNotIn(key(73), self.feeds)
        with self.assertRaises(ValueError):
            self.feeds.add('http://login:canary@fixture.invalid/')
        with self.assertRaises(jobs.Validation):
            self.save(detail={'key':['https://login:canary@fixture.invalid/']})
        self.verify([*keep,key(72)])

    def test_rollback_of_membership_and_append_and_stale_offsets(self):
        self.feeds = CompletedFeeds(key(i) for i in range(65))
        self.save()
        with self.assertRaises(RuntimeError), self.store._write() as conn:
            conn.execute("INSERT INTO endpoints(id,canonical) VALUES('fixture','http://192.0.2.1:8081')")
            self.feeds.add(key(65))
            self.save()
            with closing(sqlite3.connect(self.home / db.DB_FILENAME)) as reader:
                payload, = reader.execute("SELECT state_json FROM checkpoint WHERE name='execution'").fetchone()
                self.assertEqual(len(json.loads(payload)["completed_feeds"]), 65)
            raise RuntimeError('stop')
        self.assertIsNone(self.conn.execute("SELECT id FROM endpoints WHERE id='fixture'").fetchone())
        self.verify([key(i) for i in range(65)])
        # A caller retrying the same cursor must rewrite an uncommitted suffix.
        self.save()
        self.verify([key(i) for i in range(66)])
        self.store.drop_checkpoint(self.job.id,'execution')
        self.feeds.add(key(66))
        self.save()
        self.verify([key(i) for i in range(67)])

    def test_trigger_is_not_bypassed_and_no_token_is_published(self):
        self.feeds = CompletedFeeds(key(i) for i in range(67))
        self.save()
        self.conn.execute("""CREATE TEMP TRIGGER deny_insert BEFORE INSERT ON checkpoint
                             WHEN NEW.name='execution' BEGIN SELECT RAISE(ABORT, 'fixture'); END""")
        self.feeds.add(key(67))
        with self.assertRaises(sqlite3.IntegrityError):
            self.save()
        self.verify([key(i) for i in range(67)])
        self.conn.execute('DROP TRIGGER deny_insert')
        self.save()
        self.verify([key(i) for i in range(68)])
        self.assertNotIn(key(66),json.dumps([r.to_json() for r in self.store.events(self.job.id)]))

    def test_bad_padding_on_same_connection_is_replaced(self):
        self.feeds = CompletedFeeds(key(i) for i in range(65))
        self.save()
        self.conn.execute("UPDATE checkpoint SET state_json=substr(state_json,1,length(state_json)-1)||'x' "
                          "WHERE name='execution'")
        self.feeds.add(key(65))
        self.save()
        self.verify([key(i) for i in range(66)])

    def test_custom_index_and_rowid_free_table_use_standard_writes(self):
        self.feeds = CompletedFeeds(key(i) for i in range(65))
        self.save()
        self.conn.execute('CREATE INDEX custom_state ON checkpoint(state_json)')
        self.feeds.add(key(65))
        self.save()
        self.verify([key(i) for i in range(66)])
        self.conn.execute('ALTER TABLE checkpoint RENAME TO original_checkpoint')
        self.conn.execute('CREATE TABLE checkpoint(job_id TEXT, name TEXT, at REAL, state_json TEXT, '
                          'PRIMARY KEY(job_id,name)) WITHOUT ROWID')
        self.feeds.add(key(66))
        self.save()
        self.verify([key(i) for i in range(67)])

    def test_growth_avoids_rewriting_the_full_array_on_each_commit(self):
        writes = []
        original = self.conn.set_trace_callback
        original(lambda s:writes.append(len(s)) if s.lstrip().startswith('INSERT INTO checkpoint') else None)
        try:
            for i in range(512):
                self.feeds.add(key(i))
                self.save()
        finally:
            original(None)
        self.assertLess(len(writes),80)
        self.assertLess(sum(writes),500000)
        self.verify([key(i) for i in range(512)])


class ManyLists(unittest.TestCase):
    setUp = cli_fixtures.ResumeCollection.setUp
    cli = cli_fixtures.ResumeCollection.cli
    client = cli_fixtures.ResumeCollection.client
    feed = cli_fixtures.ResumeCollection.feed

    def sources(self, *args, **kwargs):
        return [proxytool.SourcePlan(f'list-{i}',url) for i,url in enumerate(self.names)]

    def test_both_cli_modes_resume_large_feed_set_and_never_repeat_committed_inputs(self):
        self.names = [f'https://list{i}.invalid/test' for i in range(90)] + [cli_fixtures.SLOW]
        for i,url in enumerate(self.names[:-1]):
            self.rows[url]=[f'http://192.0.2.1:{10000+i}']
        for options in ((),('--check-as-collected',)):
            with self.subTest(options=options):
                self.cli(*options,interrupt='collect')
                first=set(self.feeds)
                self.assertTrue(set(self.names[:-1]) <= first)
                self.cli(*options)
                self.assertEqual(self.feeds,[cli_fixtures.SLOW])
