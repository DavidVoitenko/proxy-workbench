"""Conditional reads of one private search job through the real loopback HTTP handler."""
from dataclasses import replace
import gzip
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_private_api162 as fixture, test_matches_cost188 as chain
from tests.web.api.test_apiv1_service import get


class JobPoll(unittest.TestCase):
    now = fixture.PrivateJobMatches.now
    prepare = fixture.PrivateJobMatches.prepare

    def setUp(self):
        fixture.PrivateJobMatches.setUp(self)
        self.keys = self.client.keys
        with (patch.object(api, 'LegacyKeyStore', return_value=self.keys),
              patch.object(api, 'key_manager', return_value=None)):
            server = api.make_api_server(self.work.data, port=0)
        self.service = server.workbench_service
        self.service.clock = lambda: self.now
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.http = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}',
                                                  trust_env=False, timeout=10))

    def poll(self, tag=None, code=200, *, key='owner', suffix='&progress=true'):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        response = self.http.get('/v1/jobs/' + self.job.id + '?matches=true' + suffix, headers=headers)
        self.assertEqual(response.status_code, code, response.text[:200])
        if code == 304:
            self.assertEqual(response.headers.get_list('etag'), [tag])
            self.assertEqual(response.content, b'')
        return response

    def test_idle_hit_reads_no_members_or_addresses_and_expires_at_first_winner(self):
        self.prepare(500, reused_from=499)
        # Reused wins even though its validity ends first.
        self.conn.execute("UPDATE results SET valid_until=?,payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 3, self.now + 3, self.addresses[-1]))
        self.conn.commit()
        first = self.poll()
        self.assertEqual(first.json()['matches']['items'][0]['proxy'], self.addresses[-1])
        tag = first.headers['etag']
        self.assertTrue(tag.startswith('W/"'))
        self.now += 2
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescanned')):
            self.poll(tag, 304)
        self.assertNotIn(self.group, repr(self.service._match_tags))
        self.assertNotIn(self.addresses[0], repr(self.service._match_tags))
        self.now += 1
        updated = self.poll(tag)
        self.assertEqual([x['proxy'] for x in updated.json()['matches']['items']], self.addresses[:3])
        self.now -= 1
        self.assertEqual(self.poll(updated.headers['etag']).json()['matches']['reused'], 1)

    def test_expires_during_initial_scan_does_not_cache_an_incomplete_page(self):
        self.prepare(5)
        self.conn.execute("UPDATE results SET valid_until=?,payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 2, self.now + 2, self.addresses[0]))
        self.conn.commit()
        decode = proxytool._decode_measurement
        before = self.now

        def delayed(*args):
            self.now = before + 2
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', delayed):
            short = self.poll()
        self.assertNotIn('etag', short.headers)
        self.assertEqual(short.json()['matches']['found'], 2)
        self.assertEqual(self.poll().json()['matches']['found'], 3)

    def test_pending_completion_permissions_and_external_policy(self):
        self.prepare(8)
        self.conn.execute("UPDATE job_item SET state='pending'")
        self.conn.commit()
        empty = self.poll()
        tag = empty.headers['etag']
        self.assertEqual(empty.json()['matches']['found'], 0)
        self.poll(tag, 304)
        self.poll(tag, 403, key='limited')
        self.poll(tag, 404, key='other')
        who = self.keys.principals['owner']
        self.keys.principals['owner'] = replace(who, permissions=who.permissions - {'read.results'})
        self.poll(tag, 403)
        self.keys.principals['owner'] = who
        self.assertNotIn('progress', self.poll(tag, suffix='').json())
        self.conn.execute("UPDATE job_item SET state='done'")
        self.conn.commit()
        new = self.poll(tag)
        tag = new.headers['etag']
        self.assertEqual(new.json()['matches']['found'], 3)
        self.assertNotIn('etag', self.poll(tag, suffix='&progress=true&eta=true').headers)
        rules = self.work.data / 'denylist.txt'
        rules.write_text(self.addresses[0] + '\n')
        updated = self.poll(tag)
        self.assertNotIn('etag', updated.headers)
        self.assertEqual(updated.json()['matches']['items'][0]['proxy'], self.addresses[1])
        rules.unlink()
        path = geoip.default_path(self.work.data)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        self.assertNotIn('etag', self.poll(tag).headers)

    def test_prefix_spill_and_legacy_items_match_the_full_selection(self):
        self.prepare(513, reused_from=510)
        # Reused rows after the prefix outrank every earlier direct result.
        # This also forces a second short page with a boundary of exactly 128.
        for change in ('late', 'cross', 'legacy', 'sparse'):
            if change == 'cross':
                for i in (127, 128, 129):
                    self.conn.execute("UPDATE results SET job_id='old', payload=json_set(payload,'$.job_id','old') "
                                      "WHERE proxy=?", (self.addresses[i],))
            if change == 'legacy':
                self.conn.execute("UPDATE job_item SET item_id='legacy' WHERE endpoint_id=?",
                                  (db.endpoint_id(self.addresses[127]),))
            if change == 'sparse':
                self.conn.execute('UPDATE job_item SET item_id=endpoint_id')
                self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id IN "
                                  "(SELECT id FROM endpoints WHERE canonical<?)", (self.addresses[128],))
            self.conn.commit()
            expected = collection_find._results(self.work, self.conn, self.job, now=self.now)
            with self.subTest(change=change):
                self.assertEqual(self.poll().json()['matches'], expected)
                self.assertEqual(expected['found'], 3)
                if change == 'legacy':
                    self.assertEqual(expected['items'][0]['proxy'], self.addresses[127])

    def test_future_and_racing_access_change_never_return_a_stale_304(self):
        self.prepare(9)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 60, self.addresses[0]))
        self.conn.commit()
        first = self.poll()
        self.assertNotIn('etag', first.headers)
        self.assertEqual(first.json()['matches']['items'][0]['proxy'], self.addresses[1])
        self.now += 60
        current = self.poll()
        self.assertEqual(current.json()['matches']['items'][0]['proxy'], self.addresses[0])
        sample = self.service._progress_version.sample
        pending = True

        def revoke(path):
            nonlocal pending
            stamp = sample(path)
            if pending:
                pending = False
                conn = self.service.writable_connection()
                try:
                    conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                                 (db.endpoint_id(self.addresses[0]),))
                    conn.commit()
                finally:
                    conn.close()
            return stamp

        with patch.object(self.service._progress_version, 'sample', revoke):
            updated = self.poll(current.headers['etag'])
        self.assertEqual(updated.json()['matches']['items'][0]['proxy'], self.addresses[1])


class ContinuedSearch(unittest.TestCase):
    setUp = chain.AdvancedMatches.setUp
    post = chain.AdvancedMatches.post
    approve = chain.AdvancedMatches.approve
    finish = chain.AdvancedMatches.finish
    first = chain.AdvancedMatches.first
    prepare = chain.AdvancedMatches.prepare

    def test_reciprocal_chain_and_replaced_observation(self):
        self.prepare()

        def request(tag=''):
            return get(self.client, '/v1/jobs/' + self.head, key='owner', query='matches=true',
                       headers={'If-None-Match': tag})

        first = request()
        self.assertEqual(first.status_code, 200)
        tag = dict(first.headers)['ETag']
        self.assertEqual(request(tag).status_code, 304)
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE job_id=?", (self.root,))
        self.conn.commit()
        changed = request(tag)
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(first.json()['matches']['items'], changed.json()['matches']['items'])
