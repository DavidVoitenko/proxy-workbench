"""One ordered input read per ordinary private queue after a commit."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, job_reads as api_job_reads
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs import test_interpoll190 as fixture


class ReloadIntersections(unittest.TestCase):
    setUp = fixture.IntersectionPoll.setUp
    read = fixture.IntersectionPoll.read
    another = fixture.IntersectionPoll.another
    active = fixture.IntersectionPoll.active

    def test_running_queue_write_and_expiry_with_the_previous_tag(self):
        first = self.active(2, 1025)
        key = self.ids[0]
        self.store.resume(key)
        self.store.start(key)
        claimed = self.store.claim(key)
        statements = []
        connect = api.WorkbenchService.connection

        def traced(service, **options):
            conn = connect(service, **options)
            conn.set_trace_callback(lambda sql: statements.append(' '.join(sql.upper().split())))
            return conn

        with patch.object(api.WorkbenchService, 'connection', traced):
            before = self.read(fixture.STABLE)
            self.assertEqual(before.json()['intersection']['items'][0]['proxy'], first)
            statements.clear()
            self.store.finish_item(key, claimed.item_id, 'unreachable')
            after = self.read(fixture.STABLE, tag=before.headers['etag'])
            self.assertEqual(after.json()['totals']['finished'], 17)
            self.assertEqual(after.json()['intersection'], before.json()['intersection'])
            checked = [q for q in statements if 'FROM JOB_ITEM WHERE JOB_ID=' in q and 'ACCESS_REVISION' in q]
            self.assertEqual(len(checked), 2, checked)
            self.assertTrue(all('ORDER BY ROWID LIMIT 1026' in q for q in checked))
            self.read(fixture.STABLE, tag=after.headers['etag'], status=304)
            self.now += 300
            expired = self.read(fixture.STABLE, tag=after.headers['etag'])
            self.assertEqual(expired.json()['intersection']['items'], [])

    def test_last_pending_identity_and_order_are_part_of_the_digest(self):
        self.active(2, 1025)
        tag = self.read(fixture.ONE).headers['etag']
        key = self.ids[-1]
        last = db.endpoint_id('http://192.0.2.9:11024')
        # Both repeated fields still agree and access remains public.
        self.conn.execute("""UPDATE job_item SET item_id='other',endpoint_id='other'
                             WHERE job_id=? AND item_id=?""", (key, last))
        self.conn.commit()
        self.assertNotIn('192.0.2.', self.read(fixture.ONE, tag=tag, status=409).text)
        self.conn.execute("UPDATE job_item SET item_id=?,endpoint_id=? WHERE job_id=? AND item_id='other'",
                          (last, last, key))
        self.conn.commit()
        repaired = self.read(fixture.ONE, tag=tag)
        self.conn.execute("UPDATE job_item SET rowid=-1 WHERE job_id=? AND item_id=?", (key, last))
        self.conn.commit()
        self.read(fixture.ONE, tag=repaired.headers['etag'], status=409)

    def test_alias_and_escaped_id_require_the_original_ordered_fields(self):
        scope = self.store.job(self.job).scope
        rows = [jobs.QueueItem('quote"\\\0雪', access_id=db.PUBLIC_ACCESS_ID, access_revision=1),
                jobs.QueueItem('endpoint', item_id='alias', access_id=db.PUBLIC_ACCESS_ID, access_revision=1)]
        self.ids = [self.store.submit('run', scope, rows[:n]).id for n in (1, 2)]
        tag = self.read(fixture.ONE).headers['etag']
        self.conn.execute("UPDATE job_item SET item_id=endpoint_id WHERE job_id=? AND item_id='alias'",
                          (self.ids[1],))
        self.conn.commit()
        self.read(fixture.ONE, tag=tag, status=409)

    def test_null_access_with_valid_digest_still_checks_deadline_then_conflicts(self):
        for access, revision in ((None, 1), (db.PUBLIC_ACCESS_ID, None)):
            item = jobs.QueueItem('endpoint', access_id=access, access_revision=revision)
            job = self.store.submit('run', self.store.job(self.job).scope, [item])
            ids = [job.id, self.job]
            with patch.object(api_job_reads, 'time') as clock:
                times = iter((0,))
                clock.monotonic.side_effect = lambda: next(times, 1e6)
                self.read(fixture.ONE, ids=ids, status=503)
            self.read(fixture.ONE, ids=ids, status=409)
