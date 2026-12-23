"""One private job read covers the approved prefix in a single snapshot."""
from dataclasses import replace
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_api_advance187 as fixture
from tests.web.api.test_apiv1_service import get


class AdvancedMatches(unittest.TestCase):
    setUp = fixture.PrivateAdvance.setUp
    post = fixture.PrivateAdvance.post
    approve = fixture.PrivateAdvance.approve
    finish = fixture.PrivateAdvance.finish
    first = fixture.PrivateAdvance.first

    def prepare(self):
        self.root = self.first(1)
        plan = self.post('plan', 200, advance_from=self.root)
        self.middle = self.approve(plan, 'middle')['job_id']
        self.finish()
        plan = self.post('plan', 200, advance_from=self.middle)
        self.head = self.approve(plan, 'last')['job_id']
        # Simulate concurrent completions beyond this queue's single remaining goal.
        self.finish(2, lifetime=120)
        self.conn.execute("""UPDATE results SET job_id='old', payload=json_set(payload,'$.job_id','old')
                             WHERE proxy>=?""", (self.addresses[8],))
        self.conn.commit()

    def read(self, status=200):
        response = get(self.client, '/v1/jobs/' + self.head, key='owner', query='matches=true')
        self.assertEqual(response.status_code, status, response.json())
        if status != 200:
            self.assertNotIn('192.0.2.', str(response.json()))
            return
        return response.json()['matches']

    def test_one_setup_per_read_keeps_queue_goals_and_reloads_country_file(self):
        self.prepare()
        self.conn.execute('DELETE FROM candidate_meta')
        self.conn.commit()
        path = geoip.default_path(self.work.data)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        with (patch.object(geoip.CountryDB, 'from_file', wraps=geoip.CountryDB.from_file) as load,
              patch.object(jobrunner, 'resolve_profile', wraps=jobrunner.resolve_profile) as resolve,
              patch.object(quick_find, '_policy', wraps=quick_find._policy) as policy,
              patch.object(db, 'primary_key', wraps=db.primary_key) as schema):
            result = self.read()
            self.assertEqual([x['proxy'] for x in result['items']], [self.addresses[8], self.addresses[2]])
            self.assertEqual((result['found'], result['missing'], result['reused']), (2, 0, 1))
            self.assertEqual([f.call_count for f in (load, resolve, policy, schema)], [1, 1, 1, 1])
            with gzip.open(path, 'wt') as stream:
                stream.write('192.0.2.1,192.0.2.1,DE\n')
            self.assertEqual(self.read()['items'], [])
            self.assertEqual(load.call_count, 2)
            self.keys.principals['owner'] = replace(self.owner, collections=('another',))
            self.read(404)
            limited = self.owner.permissions - {'read.results.detail'}
            self.keys.principals['owner'] = replace(self.owner, permissions=limited)
            self.read(403)
            self.assertEqual(load.call_count, 2)

    def test_expiry_during_read_recomputes_all_counts(self):
        self.prepare()
        decode = proxytool._decode_measurement
        started = self.now

        def delayed(*args):
            self.now = started + 30
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', delayed):
            result = self.read()
        self.assertEqual([x['proxy'] for x in result['items']], [self.addresses[8]])
        self.assertEqual((result['as_of'], result['found'], result['missing'], result['reused']),
                         (started + 30, 1, 1, 1))

    def test_access_change_while_reading_newest_queue_is_visible_next_time(self):
        self.prepare()
        decode = proxytool._decode_measurement

        def restrict(*args):
            self.conn.execute("""INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,access_revision)
                                 VALUES ('restricted',?,'none',2)""", (db.endpoint_id(self.addresses[2]),))
            self.conn.commit()
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', restrict):
            self.assertEqual(self.read()['found'], 2)
        self.assertEqual([x['proxy'] for x in self.read()['items']], [self.addresses[8]])

    def test_inconsistent_predecessor_and_lost_link_refuse_the_whole_response(self):
        self.prepare()
        original = self.store.job(self.middle).scope.to_json()
        for field in ('collection_id', 'profile_digest', 'filters.protocol', 'filters.find_parent'):
            with self.subTest(field=field):
                self.conn.execute("UPDATE job SET scope_json=json_set(?,?,'other') WHERE id=?",
                                  (original, '$.' + field, self.middle))
                self.conn.commit()
                self.read(409)
        self.conn.execute('UPDATE job SET scope_json=? WHERE id=?', (original, self.middle))
        self.conn.commit()
        self.store.drop_checkpoint(self.head, 'find_plan')
        self.read(409)

    def test_even_a_reciprocal_cycle_is_rejected(self):
        self.prepare()
        root = self.store.checkpoint(self.root, 'find_plan')['state']
        head = self.store.checkpoint(self.head, 'find_plan')['state']
        self.store.save_checkpoint(self.head, 'find_plan', dict(head, next=self.root), emit=False)
        self.store.save_checkpoint(self.root, 'find_plan', dict(root, previous=self.head), emit=False)
        self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.filters.find_parent',?) WHERE id=?",
                          (self.head, self.root))
        self.conn.commit()
        self.read(409)
