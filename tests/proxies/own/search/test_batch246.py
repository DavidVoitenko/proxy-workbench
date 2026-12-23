"""Overlapping private queues through the loopback progress endpoint."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.own.search import api as private_find_api
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.own.search import test_snapshot230 as snapshot
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, SECOND
from tests.support.workbench_support import store_profile, store_result


class SharedAdmission(unittest.TestCase):
    setUp = snapshot.Snapshot.setUp
    another = snapshot.Snapshot.another
    read = snapshot.Snapshot.read
    complete = snapshot.Snapshot.complete
    prepare = quota.QuotaWait.prepare
    options = '&matches=true&until_unique=2&min_per_job=1'

    def test_one_decode_per_measurement_with_reversed_jobs_and_ties(self):
        addresses = [f'http://192.0.2.50:{10000+n}' for n in range(132)]
        self.prepare(addresses, addresses[:66])
        timings(self.conn, [(n % 3, addr) for n, addr in enumerate(addresses)])
        options = '&matches=true&until_unique=132&min_per_job=66'
        for extra in ('', '&sort=latency&max_latency_ms=2&min_valid_seconds=60'):
            self.ids.reverse()
            with (patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode,
                  patch.object(core, 'admit', wraps=core.admit) as judge):
                reply = self.read(options + extra)
                self.assertEqual(decode.call_count, 132)
                self.assertEqual(judge.call_count, 0)
                self.read(options + extra, tag=reply.headers['etag'], status=304)
                self.assertEqual(decode.call_count, 132)
            union = reply.json()['union']
            self.assertTrue(union['ready'])
            self.assertEqual({row['proxy'] for row in union['items'] if row['reused']}, set(addresses[:66]))
            # Force ordinary admission on the very same snapshot.
            with patch.object(core, 'current_publication', return_value=None):
                self.assertEqual(self.read(options + extra).content, reply.content)

    def test_observation_access_and_membership_remain_per_queue(self):
        self.prepare((FIRST, SECOND), (FIRST,))
        tag = self.read(self.options).headers['etag']
        endpoint = db.endpoint_id(FIRST)
        self.conn.execute("UPDATE job_item SET observation_id=NULL WHERE job_id=?", (self.ids[1],))
        self.conn.commit()
        short = self.read(self.options, tag=tag)
        self.assertFalse(short.json()['union']['ready'])
        self.assertNotIn(FIRST, short.text)
        self.conn.execute("UPDATE job_item SET observation_id=endpoint_id WHERE job_id=?", (self.ids[1],))
        self.conn.execute("UPDATE accesses SET mode='basic' WHERE endpoint_id=?", (endpoint,))
        self.conn.commit()
        self.assertNotIn(FIRST, self.read('&matches=true').text)
        self.conn.execute("UPDATE accesses SET mode='none' WHERE endpoint_id=?", (endpoint,))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (endpoint,))
        self.conn.commit()
        self.assertNotIn(FIRST, self.read('&matches=true').text)

    def test_corrupt_result_address_and_mismatched_payload_are_excluded(self):
        self.prepare((FIRST, SECOND, quota.THIRD), (FIRST, SECOND))
        self.conn.execute("UPDATE results SET proxy=CAST(x'81' AS TEXT) WHERE proxy=?", (FIRST,))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.endpoint_id','wrong') WHERE proxy=?",
                          (SECOND,))
        self.conn.commit()
        rows = self.read('&matches=true').json()['items']
        self.assertEqual([item['matches']['found'] for item in rows], [1, 0])
        self.assertEqual(rows[0]['matches']['items'][0]['proxy'], quota.THIRD)

    def test_same_address_with_another_profile_or_revision(self):
        self.prepare((FIRST,))
        endpoint = db.endpoint_id(FIRST)
        scope = self.store.job(self.ids[0]).scope
        config, = self.conn.execute("SELECT config FROM profiles WHERE id='personal'").fetchone()
        for profile, revision, latency in [('other', 1, 21), ('personal', 2, 32)]:
            store_profile(self.conn, f'{profile}@{revision}', config, revision=revision)
            item = jobs.QueueItem(endpoint, access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)
            job = self.store.submit('run', replace(scope, profile_id=profile, profile_revision=revision), [item])
            self.ids.append(job.id)
            self.store.start(job.id)
            self.store.claim(job.id, item_id=endpoint)
            body = dict(endpoint_id=endpoint, checked_at=self.now-1, valid_until=self.now+600,
                        check_passed=True, min_target_reliability=1.0, job_id=job.id, latency_ms=latency)
            store_result(self.conn, (profile, FIRST, body), profile_revision=revision, collection_id=self.group)
            self.conn.execute("UPDATE results SET observation_id=? WHERE profile_id=? AND profile_revision=?",
                              (endpoint, profile, revision))
            self.store.finish_item(job.id, endpoint, 'done', observation_id=endpoint)
            self.store.finish(job.id)
        self.conn.commit()
        rows = self.read('&matches=true&sort=latency').json()['items']
        self.assertEqual([entry['matches']['items'][0].get('latency_ms') for entry in rows], [None, 21, 32])
        self.assertFalse(any(entry['matches']['reused'] for entry in rows))

    def test_local_rule_can_change_inside_the_read(self):
        self.prepare((FIRST, SECOND), (FIRST,))
        original = private_find_api.matches

        def restrict(service, store, job, **options):
            if job.id == self.ids[1]:
                (self.home / 'denylist.txt').write_text(FIRST + '\n')
            return original(service, store, job, **options)

        with patch.object(private_find_api, 'matches', restrict):
            answer = self.read(self.options)
        self.assertNotIn('etag', answer.headers)
        self.assertNotIn(FIRST, answer.text)
        self.assertFalse(answer.json()['union']['ready'])

    def test_clock_crosses_margin_and_future_verdict_keeps_tag_unstable(self):
        self.prepare((FIRST, SECOND), (FIRST, quota.THIRD))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now+61, FIRST))
        self.conn.commit()
        original = private_find_api.matches

        def advance(service, store, job, **options):
            if job.id == self.ids[1]:
                self.now += 1
            return original(service, store, job, **options)

        with patch.object(private_find_api, 'matches', advance):
            reply = self.read(self.options + '&min_valid_seconds=60&match_limit=1')
        self.assertNotIn(FIRST, reply.text)
        self.assertEqual([r['proxy'] for r in reply.json()['union']['items']], [SECOND, quota.THIRD])
        self.assertNotIn('etag', reply.headers)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now+1, FIRST))
        self.conn.commit()
        future = self.read(self.options)
        self.assertNotIn('etag', future.headers)
        self.assertNotIn(FIRST, future.text)
        self.now += 1
        self.assertIn('etag', self.read(self.options).headers)
