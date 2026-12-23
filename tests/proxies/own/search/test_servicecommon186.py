"""Intersections of approved private results through the offline loopback API."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.results import match_union
from proxy_workbench.proxies.own.search import api as private_find_api, matches as private_matches
from tests.web.api import test_api_advance187 as advance
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.results import test_stable_jobs162 as stable
from tests.web.api.test_apiv1_service import get
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND
from tests.support.workbench_support import add_candidate, store_profile, store_result


ONE = '&matches=true&intersection_want=1'
TWO = '&matches=true&intersection_want=2'


class Intersection(unittest.TestCase):
    # This fixture starts the HTTP listener, denies external sockets and uses
    # a temporary workspace with a synthetic clock and scoped keys.
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    read = prior.Snapshot.read
    prepare = quota.QuotaWait.prepare
    history = stable.StableJobs.history

    def service(self, profile, *samples):
        """One approved queue under its own saved profile and independent observations."""
        config = dict(targets=[dict(url=f'https://{profile}.invalid/ready')])
        store_profile(self.conn, profile, config)
        scope = jobs.Scope(self.group, profile, 1, jobrunner._sample_profile_digest(config),
                           filters=dict(find_request='fixture', no_sources=True, countries=[], protocol='all',
                                        want=len(samples)))
        queue = []
        for address, _, _ in samples:
            endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
            queue.append(jobs.QueueItem(endpoint, access_id=db.PUBLIC_ACCESS_ID, access_revision=1))
        key = self.store.submit('run', scope, queue).id
        self.store.start(key)
        for address, ms, lifetime in samples:
            endpoint = db.endpoint_id(address)
            observation = profile + '-' + endpoint
            self.store.claim(key, item_id=endpoint)
            row = dict(endpoint_id=endpoint, checked_at=self.now-20, valid_until=self.now+lifetime, latency_ms=ms,
                       check_passed=True, min_target_reliability=1.0, job_id=key, note='private-note')
            body = store_result(self.conn, (profile, address, row), collection_id=self.group, job_id=key)
            self.conn.execute("INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                              (endpoint, endpoint))
            self.conn.execute("""INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,
                                 profile_revision,started_at,verdict) VALUES (?,?,?,?,1,?,1,?,?)""",
                              (observation, key, endpoint, endpoint, profile, row['checked_at'], json.dumps(body)))
            self.conn.execute("UPDATE results SET observation_id=? WHERE endpoint_id=? AND profile_id=?",
                              (observation, endpoint, profile))
            self.store.finish_item(key, endpoint, 'done', observation_id=observation)
        self.store.finish(key)
        return key

    def pair(self):
        self.complete(FIRST, lifetime=180)
        self.complete(SECOND, lifetime=400)
        self.store.finish(self.job)
        timings(self.conn, [(1, FIRST), (7, SECOND)])
        self.ids = [self.job, self.service('calendar', (FIRST, 15, 350), (SECOND, 3, 80))]

    def test_slowest_latency_earliest_expiry_and_only_requested_address(self):
        self.pair()
        initial = self.conn.total_changes
        response = self.read(ONE + '&sort=latency')
        self.assertNotIn(FIRST, response.text)
        self.assertNotIn('calendar', response.text)
        page = response.json()
        self.assertEqual([r['id'] for r in page['items']], self.ids)
        self.assertTrue(all('matches' not in row for row in page['items']))
        self.assertNotIn('union', page)
        item = dict(proxy=SECOND, country=None, checked_at=self.now-20, valid_until=self.now+80,
                    latency_ms=7, reused=False)
        self.assertEqual(page['intersection'], dict(type='matches.intersection', ready=True, at_limit=True,
                         as_of=self.now, found=1, missing=0, reused=0, items=[item]))
        ranked = self.read(TWO + '&sort=latency').json()['intersection']['items']
        self.assertEqual(ranked, [item, dict(item, proxy=FIRST, valid_until=self.now+180, latency_ms=15)])
        reverse = self.read(TWO + '&sort=latency', ids=self.ids[::-1]).json()
        self.assertEqual(reverse['intersection']['items'], ranked)
        self.assertNotEqual(reverse['match_scope'], page['match_scope'])
        default = self.read(ONE).json()['intersection']['items']
        self.assertEqual([r['proxy'] for r in default], [FIRST])
        self.assertNotIn('latency_ms', default[0])
        self.assertEqual(self.conn.total_changes, initial)

    def test_per_job_filters_and_caps_without_expanding_or_shortening_approved_lists(self):
        self.pair()
        # The fastest addresses differ. A goal of one must still consider the
        # complete approved lists, unless the caller explicitly caps them.
        truncated = self.read(ONE + '&match_limit=1&sort=latency')
        self.assertNotIn('192.0.2.', truncated.text)
        self.assertEqual(truncated.json()['intersection'], dict(type='matches.intersection', as_of=self.now,
                         ready=False, at_limit=True, found=0, missing=1, reused=0, items=[]))
        filtered = self.read(TWO + '&max_latency_ms=7')
        self.assertNotIn('192.0.2.', filtered.text)
        self.assertEqual(filtered.json()['intersection']['found'], 1)
        self.assertEqual(filtered.json()['intersection']['missing'], 1)
        self.assertEqual(self.read(ONE + '&max_latency_ms=7').json()['intersection']['items'][0]['proxy'], SECOND)
        self.assertEqual(self.read(ONE + '&min_valid_seconds=80').json()['intersection']['items'][0]['proxy'], FIRST)
        short = self.read(ONE + '&min_valid_seconds=180&max_latency_ms=7').json()['intersection']
        self.assertFalse(short['at_limit'])
        self.assertFalse(short['ready'])
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.latency_ms') WHERE profile_id='calendar'"
                          " AND proxy=?", (SECOND,))
        self.conn.commit()
        ranked = self.read(TWO + '&sort=latency').json()['intersection']['items']
        self.assertEqual([r['proxy'] for r in ranked], [FIRST, SECOND])
        self.assertNotIn('latency_ms', ranked[1])
        self.assertFalse(self.read(ONE + '&max_latency_ms=7').json()['intersection']['ready'])

    def test_protocol_and_every_job_must_agree(self):
        self.pair()
        other = FIRST.replace('http:', 'socks5:')
        third = self.service('files', (other, 2, 60), (SECOND, 10, 70))
        self.ids.append(third)
        reply = self.read(ONE + '&sort=latency')
        self.assertNotIn(FIRST, reply.text)
        self.assertNotIn(other, reply.text)
        self.assertEqual(reply.json()['intersection']['items'][0]['proxy'], SECOND)
        self.assertEqual(reply.json()['intersection']['items'][0]['latency_ms'], 10)
        self.assertEqual(reply.json()['intersection']['items'][0]['valid_until'], self.now+70)
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE job_id=? AND endpoint_id=?",
                          (third, db.endpoint_id(SECOND)))
        self.conn.commit()
        empty = self.read(ONE + '&sort=latency', tag=reply.headers['etag'])
        self.assertEqual(empty.json()['intersection']['found'], 0)
        self.assertNotIn('192.0.2.', empty.text)

    def test_validation_and_opt_in(self):
        self.prepare((FIRST, SECOND), (FIRST,))
        for ids in (self.ids[:1], self.ids * 2, [f'job-{n}' for n in range(9)]):
            self.read(ONE, ids=ids, status=400)
        for option in ('&intersection_want=1', '&matches=false&intersection_want=1', ONE + '&intersection_want=1',
                       ONE + '&min_per_job=1', ONE + '&until_unique=1', ONE + '&eta=true', ONE + '&digest=true',
                       ONE + '&recovery=true', TWO + '&match_limit=1', TWO):
            with self.subTest(option=option):
                self.assertNotIn('192.0.2.', self.read(option, status=400).text)
        for value in ('0', '-1', 'true', '1.5', '', '501'):
            self.read('&matches=true&intersection_want=' + value, status=400)
        self.read('&matches=true&intersection_want=334', ids=[*self.ids, 'missing'], status=400)
        with patch.object(match_union, 'common_matches', side_effect=AssertionError('unexpected intersection')):
            self.assertNotIn('192.0.2.', self.read().text)
            ordinary = self.read('&matches=true').json()
            self.assertNotIn('intersection', ordinary)
            self.assertTrue(all('matches' in r for r in ordinary['items']))
            union = self.read('&matches=true&until_unique=1').json()
            self.assertNotIn('intersection', union)
            self.assertTrue(union['union']['ready'])

    def test_total_input_limit_counts_overlaps_and_ties_use_canonical_order(self):
        addresses = [f'http://192.0.2.55:{n}' for n in range(10000, 10501)]
        self.prepare(addresses, addresses[::-1])
        timings(self.conn, [(3, address) for address in addresses])
        self.assertNotIn('192.0.2.', self.read(ONE, status=400).text)
        allowed = self.read('&matches=true&intersection_want=500&match_limit=500&sort=latency')
        self.assertEqual([r['proxy'] for r in allowed.json()['intersection']['items']], addresses[:500])

    def test_duplicate_occurrences_in_one_list_cannot_replace_another_job(self):
        self.prepare((FIRST, SECOND), (SECOND, quota.THIRD))
        original = private_find_api.matches

        def duplicate(service, store, job, **options):
            selection = original(service, store, job, **options)
            if job.id == self.ids[0]:
                selection['items'][1] = selection['items'][0].copy()
            return selection

        with patch.object(private_find_api, 'matches', duplicate):
            reply = self.read(ONE)
        self.assertNotIn('192.0.2.', reply.text)
        self.assertEqual(reply.json()['intersection']['found'], 0)

    def test_all_jobs_visible_one_collection_and_current_grants(self):
        self.pair()
        tag = self.read(ONE).headers['etag']
        scope = self.store.job(self.job).scope
        other = db.create_collection(self.conn, 'Other')
        outside = self.store.submit('run', replace(scope, collection_id=other), [jobs.QueueItem('hidden')])
        wrong = self.store.submit('check', scope, [jobs.QueueItem('wrong')])
        owner = self.keys.principals[OWNER]
        with patch.object(private_find_api, 'matches', side_effect=AssertionError('read before visibility')):
            for member in ('missing', outside.id):
                reply = self.read(ONE, ids=[self.job, member], tag=tag, status=404)
                self.assertNotIn('etag', reply.headers)
                self.assertNotIn('192.0.2.', reply.text)
            self.read(ONE, key='limited', tag=tag, status=403)
            self.read(ONE, key='foreign', tag=tag, status=404)
            self.read(ONE, ids=[self.job, wrong.id], status=400)
            self.keys.principals[OWNER] = replace(owner, collections=(self.group, other))
            self.read(ONE, ids=[self.job, outside.id], tag=tag, status=400)
        original = private_find_api.matches

        def restrict(*args, **kwargs):
            result = original(*args, **kwargs)
            self.keys.principals[OWNER] = replace(owner, permissions=frozenset({'jobs.read'}))
            return result

        with patch.object(private_find_api, 'matches', restrict):
            self.assertNotIn('192.0.2.', self.read(ONE, status=403).text)

    def test_membership_access_revision_and_frozen_queue(self):
        self.pair()
        page = self.read(ONE)
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(FIRST),))
        self.conn.execute("UPDATE accesses SET access_revision=2 WHERE endpoint_id=?", (db.endpoint_id(SECOND),))
        self.conn.commit()
        gone = self.read(ONE, tag=page.headers['etag'])
        self.assertNotIn('192.0.2.', gone.text)
        self.assertFalse(gone.json()['intersection']['ready'])
        self.conn.execute("UPDATE job_item SET endpoint_id=? WHERE job_id=? AND endpoint_id=?",
                          (db.endpoint_id(SECOND), self.job, db.endpoint_id(FIRST)))
        self.conn.commit()
        self.assertNotIn('192.0.2.', self.read(ONE, tag=gone.headers['etag'], status=409).text)

    def test_conditional_wait_validates_every_filter_and_first_cutoff(self):
        self.pair()
        option = TWO + '&sort=latency&min_valid_seconds=60'
        tag = self.read(option).headers['etag']
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescan')):
            self.assertEqual(self.read(option + '&wait_s=.01', tag=tag, status=304).content, b'')
        for change in (ONE, '&matches=true', '&matches=true&until_unique=2', option + '&match_limit=2'):
            self.read(change, tag=tag)
        self.read(option, ids=self.ids[::-1], tag=tag)
        self.now += 20
        expired = self.read(option, tag=tag)
        self.assertNotIn('192.0.2.', expired.text)
        self.assertEqual(expired.json()['intersection']['found'], 1)
        self.read(option, tag=expired.headers['etag'], status=304)
        self.conn.execute("UPDATE profiles SET config='{}' WHERE id='calendar'")
        self.conn.commit()
        self.assertNotIn('192.0.2.', self.read(option, tag=expired.headers['etag'], status=409).text)

    def test_expiry_of_an_undelivered_row_can_uncover_a_shared_address(self):
        self.pair()
        option = ONE + '&sort=latency&match_limit=1'
        first = self.read(option)
        self.assertNotIn('192.0.2.', first.text)
        self.now += 79
        self.read(option, tag=first.headers['etag'], status=304)
        self.now += 1
        after = self.read(option, tag=first.headers['etag'])
        self.assertEqual(after.json()['intersection']['items'][0]['proxy'], FIRST)

    def test_one_snapshot_then_refresh_and_clock_crossing(self):
        self.pair()
        original = private_find_api.matches

        def change(service, store, job, **options):
            result = original(service, store, job, **options)
            if job.id == self.ids[-1]:
                self.now += 20
            else:
                with closing(sqlite3.connect(service.db_path)) as writer:
                    writer.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
                    writer.commit()
            return result

        with patch.object(private_find_api, 'matches', change):
            page = self.read(ONE + '&sort=latency&min_valid_seconds=60')
        self.assertNotIn('etag', page.headers)
        self.assertEqual(page.json()['intersection']['as_of'], self.now)
        self.assertEqual(page.json()['intersection']['items'][0]['proxy'], FIRST)
        self.assertNotIn('192.0.2.', self.read(ONE).text)

    def test_stability_history_and_reused_address_across_eight_jobs(self):
        self.prepare(*[(FIRST, SECOND)] * 8)
        self.history(FIRST, boundary=3)
        self.history(SECOND, '++++')
        option = ONE + '&stable_only=true&min_valid_seconds=30'
        first = self.read(option)
        common = first.json()['intersection']
        self.assertTrue(common['stable_only'])
        self.assertEqual(common['history_until'], self.now + 3)
        self.assertEqual(common['reused'], 1)
        self.assertEqual(common['items'][0]['proxy'], FIRST)
        self.assertTrue(common['items'][0]['reused'])
        self.read(option, tag=first.headers['etag'], status=304)
        self.now += 3
        self.assertNotIn('192.0.2.', self.read(option, tag=first.headers['etag']).text)

    def test_openapi(self):
        schema = apiv1.openapi_document()
        self.assertEqual(json.loads(apiv1.openapi_path().read_text()), schema)
        route = schema['paths']['/v1/jobs/progress']['get']
        parameter = next(p for p in route['parameters'] if p['name'] == 'intersection_want')
        self.assertEqual(parameter['schema'], dict(type='integer', minimum=1, maximum=500))
        props = route['responses']['200']['content']['application/json']['schema']['properties']
        self.assertIn('ready', props['intersection']['required'])
        self.assertIn('at_limit', props['intersection']['required'])
        self.assertNotIn('job_id', props['intersection']['properties']['items']['items']['required'])


class ApprovedSuccessor(unittest.TestCase):
    setUp = advance.PrivateAdvance.setUp
    post = advance.PrivateAdvance.post
    first = advance.PrivateAdvance.first
    approve = advance.PrivateAdvance.approve
    finish = advance.PrivateAdvance.finish

    def test_successor_carries_only_approved_queues_with_the_original_goal(self):
        root = self.first(1)
        child = self.approve(self.post('plan', 200, advance_from=root), 'next')
        self.assertEqual(child['queue_want'], 1)
        self.finish(2)
        query = f"ids={root},{child['job_id']}"
        short = get(self.client, '/v1/jobs/progress', key='owner', query=query + TWO)
        self.assertEqual(short.status_code, 200, short.json())
        self.assertEqual(short.json()['intersection']['found'], 1)
        self.assertNotIn('192.0.2.', str(short.json()))
        shared = get(self.client, '/v1/jobs/progress', key='owner', query=query + ONE)
        self.assertEqual(shared.json()['intersection']['items'][0]['proxy'], self.addresses[2])
