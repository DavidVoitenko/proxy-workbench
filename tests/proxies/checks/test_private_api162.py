"""A saved private job can return a short, ordered list from one API snapshot."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile, store_result


class PrivateJobMatches(unittest.TestCase):
    now = 1800000000

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.enterContext(proxytool.Workbench(home))
        self.conn = self.work.conn
        self.group = db.create_collection(self.conn, 'Local', kind='private')
        self.config = dict(targets=[dict(url='https://service.invalid/ready')])
        store_profile(self.conn, 'personal', self.config)
        read = frozenset({'jobs.read', 'read.results', 'read.results.detail'})
        keys = FakeKeys([apiv1.Principal('owner', permissions=read, collections=(self.group,)),
                         apiv1.Principal('other', permissions=read, collections=('another',)),
                         apiv1.Principal('limited', permissions=read - {'read.results.detail'})])
        self.client = apiv1.ApiV1(api.WorkbenchService(home, clock=lambda: self.now), keys)
        self.addCleanup(self.client.service._progress_version.close)

    def prepare(self, count, reused_from=0, *, desktop=False):
        self.addresses = [f'http://192.0.2.1:{10000+i}' for i in range(count)]
        self.conn.execute('BEGIN')
        ids = [add_candidate(self.conn, address, collection_id=self.group, origin='manual')
               for address in self.addresses]
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')",
                              ((address,) for address in self.addresses))
        self.conn.commit()
        source = dict(desktop_find=True) if desktop else dict(find_request='fixture')
        scope = jobs.Scope(self.group, 'personal', 1, jobrunner._sample_profile_digest(self.config),
                           filters=dict(**source, no_sources=True, countries=['NL'], protocol='http', want=3),
                           budgets=dict(max_seconds=60, max_requests=1000, max_bytes=8*1024**2, workers=3, rate=8)
                           if desktop else {})
        self.job = self.work.jobs().submit('run', scope, (
            jobs.QueueItem(endpoint, access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1) for endpoint in ids))
        self.conn.execute('BEGIN')
        for i, (address, endpoint) in enumerate(zip(self.addresses, ids)):
            row = dict(endpoint_id=endpoint, checked_at=self.now-10, valid_until=self.now+600,
                       check_passed=True, min_target_reliability=1.0, job_id=self.job.id if i < reused_from else 'old')
            store_result(self.conn, ('personal', address, row), collection_id=self.group, job_id=row['job_id'])
        self.conn.execute("UPDATE job_item SET state='done' WHERE job_id=?", (self.job.id,))
        self.conn.commit()

    def read(self, key='owner'):
        return get(self.client, '/v1/jobs/' + self.job.id, key=key, query='progress=true&matches=true')

    def matches(self):
        response = self.read()
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()['matches']

    def test_short_reused_answer_does_not_decode_the_entire_queue(self):
        self.prepare(500)
        db.ensure_observation_lookup(self.conn)
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            matches = self.matches()
        self.assertLessEqual(decode.call_count, 64)
        self.assertEqual([row['proxy'] for row in matches['items']], self.addresses[:3])
        self.assertEqual(matches['reused'], 3)
        self.assertEqual(matches, collection_find._results(self.work, self.conn, self.job, now=self.now))

    def test_late_reused_matches_win_and_unrelated_or_replaced_rows_are_omitted(self):
        self.prepare(136, reused_from=129)
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (self.addresses[129],))
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[130]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(self.addresses[131]),))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[132]),))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[133]),))
        self.conn.execute("UPDATE job_item SET state='partial' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[134]),))
        self.conn.commit()
        matches = self.matches()
        self.assertEqual(matches, collection_find._results(self.work, self.conn, self.job, now=self.now))
        self.assertEqual([row['proxy'] for row in matches['items']], self.addresses[-2:] + self.addresses[:1])
        self.assertEqual(matches['reused'], 2)
        for key in ('other', 'limited'):
            response = self.read(key)
            self.assertIn(response.status_code, (403, 404))
            self.assertNotIn('192.0.2.', str(response.json()))
        self.conn.execute("UPDATE profiles SET config='{}' WHERE id='personal'")
        self.conn.commit()
        self.assertEqual(self.read().status_code, 409)

    def test_concurrent_replacement_is_visible_on_the_next_request(self):
        self.prepare(140, reused_from=130)
        decode = proxytool._decode_measurement
        changed = False

        def replace(*args):
            nonlocal changed
            if not changed:
                self.conn.execute('DELETE FROM results WHERE proxy=?', (self.addresses[130],))
                self.conn.commit()
                changed = True
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', replace):
            self.assertEqual([row['proxy'] for row in self.matches()['items']], self.addresses[130:133])
        self.assertTrue(changed)
        self.assertEqual([row['proxy'] for row in self.matches()['items']], self.addresses[131:134])
