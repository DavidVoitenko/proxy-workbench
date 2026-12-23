"""Private selection validators through the loopback HTTP listener."""
from contextlib import closing
from dataclasses import replace
import gzip
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile, store_result


class MatchPolling(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Local', kind='private')
        store_profile(self.conn, 'saved', dict(targets=[dict(url='https://service.invalid/ready')]))
        self.now = 1800000000
        self.first = self.member(10001, 120)
        self.second = self.member(10002, 180)
        self.reader = apiv1.Principal('reader', collections=(self.group,),
                                      permissions=frozenset({'collections.read', 'read.results', 'read.results.detail'}))
        self.keys = FakeKeys([self.reader])
        with (patch.object(api, 'LegacyKeyStore', return_value=self.keys),
              patch.object(api, 'key_manager', return_value=None)):
            server = api.make_api_server(self.home, port=0)
        self.service = server.workbench_service
        self.service.clock = lambda: self.now
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.client = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}',
                                                      headers={'Authorization': 'Bearer reader'}, trust_env=False))

    def member(self, port, ttl, checked=-10):
        address = f'http://192.0.2.1:{port}'
        eid = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
        row = dict(endpoint_id=eid, checked_at=self.now + checked, valid_until=self.now + ttl,
                   check_passed=True, min_target_reliability=1)
        store_result(self.conn, ('saved', address, row), collection_id=self.group)
        self.conn.commit()
        return address

    def poll(self, tag=None, status=200, **query):
        params = dict(profile_id='saved', profile_revision=1, want=2)
        params.update(query)
        headers = {'If-None-Match': tag} if tag else {}
        response = self.client.get(f'/v1/collections/{self.group}/matches', params=params, headers=headers)
        self.assertEqual(response.status_code, status, response.text[:200])
        if status == 304:
            self.assertEqual(response.headers['etag'], tag)
            self.assertEqual(response.content, b'')
        return response

    def test_unchanged_poll_skips_both_tables_and_stops_at_remaining_lifetime(self):
        initial = self.poll(min_valid_seconds=30)
        tag = initial.headers['etag']
        self.assertTrue(tag.startswith('W/"'))
        self.assertEqual([x['proxy'] for x in initial.json()['items']], [self.second, self.first])
        self.now += 89
        with (patch.object(quick_find, '_cached_candidates', side_effect=AssertionError('rescanned members')),
              patch.object(proxytool, '_scoped_measurements', side_effect=AssertionError('rescanned results'))):
            self.poll(tag, 304, min_valid_seconds=30)
        self.now += 1
        updated = self.poll(tag, min_valid_seconds=30)
        self.assertEqual([x['proxy'] for x in updated.json()['items']], [self.second])
        self.assertEqual(updated.json()['missing'], 1)
        self.now -= 1
        self.assertEqual(self.poll(updated.headers['etag'], min_valid_seconds=30).json()['found'], 2)
        self.assertNotIn(self.first, repr(self.service._match_tags))
        self.assertNotIn(self.group, repr(self.service._match_tags))

    def test_time_can_admit_future_observations_without_writes(self):
        later = self.member(10003, 300, checked=1)
        initial = self.poll(want=1)
        self.assertEqual(initial.json()['items'][0]['proxy'], self.second)
        self.assertNotIn('etag', initial.headers)
        self.now += 1
        current = self.poll('"previous"', want=1)
        self.assertEqual(current.json()['items'][0]['proxy'], later)
        self.now += 299
        self.assertEqual(self.poll(current.headers['etag'], want=1).json()['found'], 0)

    def test_scope_rights_filters_profile_and_network_are_current(self):
        tag = self.poll().headers['etag']
        self.assertEqual(self.poll(tag, want=1).json()['found'], 1)
        self.poll(tag, 400, profile_revision=2)
        self.keys.principals['reader'] = replace(self.reader, collections=('other',))
        self.poll(tag, 404)
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset({'read.results.detail'}))
        self.poll(tag, 403)
        self.keys.principals['reader'] = replace(self.reader, collections=())
        self.poll(tag)
        self.keys.principals['reader'] = self.reader
        with patch.object(proxytool, 'snapshot_network', return_value='other'):
            self.assertEqual(self.poll(tag).json()['found'], 0)
        self.conn.execute("UPDATE profiles SET archived_at=? WHERE id='saved'", (self.now,))
        self.conn.commit()
        self.poll(tag, 400)

    def test_denylist_and_country_files_force_new_local_read(self):
        tag = self.poll().headers['etag']
        path = self.home / 'denylist.txt'
        path.write_text(self.first, encoding='utf-8')
        current = self.poll(tag)
        self.assertNotIn('etag', current.headers)
        self.assertEqual([i['proxy'] for i in current.json()['items']], [self.second])
        path.write_text(self.second, encoding='utf-8')
        self.assertEqual([i['proxy'] for i in self.poll(tag).json()['items']], [self.first])
        path.unlink()
        tag = self.poll(countries='NL').headers['etag']
        geo = geoip.default_path(self.home)
        geo.parent.mkdir(exist_ok=True)
        for country, expected in [('NL', 2), ('DE', 0)]:
            with gzip.open(geo, 'wt') as stream:
                stream.write(f'192.0.2.1,192.0.2.1,{country}\n')
            answer = self.poll(tag, countries='NL')
            self.assertNotIn('etag', answer.headers)
            self.assertEqual(answer.json()['found'], expected)

    def test_missing_version_and_concurrent_write_fail_closed(self):
        before = self.poll()
        tag = before.headers['etag']
        observer = self.service._progress_version
        with patch.object(observer, 'sample', return_value=None):
            reread = self.poll(tag)
        self.assertNotIn('etag', reread.headers)
        self.assertEqual(dict(before.json(), elapsed_s=0), dict(reread.json(), elapsed_s=0))
        sample = observer.sample

        def race(path):
            version = sample(path)
            with closing(self.service.writable_connection()) as writer:
                writer.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (self.group,))
            return version

        with patch.object(observer, 'sample', race):
            self.assertEqual(self.poll(tag).json()['found'], 0)

    def test_commit_racing_a_read_invalidates_the_returned_tag(self):
        select = quick_find._cached_candidates

        def race(*args):
            result = select(*args)
            with closing(self.service.writable_connection()) as writer:
                writer.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.first),))
            return result

        with patch.object(quick_find, '_cached_candidates', race):
            first = self.poll()
        self.assertEqual(first.json()['found'], 2)
        second = self.poll(first.headers['etag'])
        self.assertEqual(second.json()['found'], 1)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.second),))
        self.conn.commit()
        self.assertEqual(self.poll(second.headers['etag']).json()['found'], 0)
