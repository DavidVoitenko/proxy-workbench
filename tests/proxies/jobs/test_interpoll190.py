"""Private service intersections over the loopback HTTP API."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
from statistics import median
from threading import Event
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import job_reads as api_job_reads
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.own.search import api as private_find_api
from tests.proxies.own.search import test_servicecommon186 as common
from tests.web.api.test_apiv1_service import get
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND
from tests.support.workbench_support import add_candidates, store_profile, store_result


ONE = common.ONE
STABLE = ONE + '&stable_only=true'


class IntersectionPoll(unittest.TestCase):
    setUp = common.Intersection.setUp
    read = common.Intersection.read
    another = common.Intersection.another
    complete = common.Intersection.complete
    service = common.Intersection.service
    pair = common.Intersection.pair

    def active(self, count, size, *, finished=8):
        """One private collection. Each finished item has five checks per profile."""
        addresses = [f'http://192.0.2.9:{10000+n}' for n in range(size)]
        queue = [jobs.QueueItem(db.endpoint_id(a), access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
                 for a in addresses]
        self.ids = []
        self.store.pause(self.job)
        with self.store._write() as conn:
            add_candidates(conn, addresses, collection_id=self.group, origin='manual')
            for n in range(count):
                profile = f'local-{n}'
                config = dict(targets=[dict(url=f'https://{profile}.invalid/ready')])
                store_profile(conn, profile, config)
                scope = jobs.Scope(self.group, profile, 1, jobrunner._sample_profile_digest(config),
                                   filters=dict(find_request='fixture', no_sources=True, countries=[],
                                                protocol='http', want=10), budgets=dict(max_items=size))
                key = self.store.submit('run', scope, queue).id
                self.ids.append(key)
                self.store.start(key)
                for address in addresses[:finished]:
                    endpoint = db.endpoint_id(address)
                    self.store.claim(key, item_id=endpoint)
                    row = dict(endpoint_id=endpoint, checked_at=self.now-10, valid_until=self.now+300,
                               latency_ms=10+n, check_passed=True, min_target_reliability=1.0,
                               job_id=key, history=dict(checks=5))
                    body = store_result(conn, (profile, address, row), collection_id=self.group, job_id=key)
                    conn.execute("INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,access_revision) "
                                 "VALUES (?,?,'none',1)", (endpoint, endpoint))
                    observation = profile + '-' + endpoint
                    for i in range(5):
                        at = row['checked_at'] - i
                        verdict = dict(body, checked_at=at, samples=[dict(target=0, attempt=1, ok=True, status=200)],
                                       history=dict(last_ok=at))
                        conn.execute("""INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,
                                     profile_id,profile_revision,started_at,verdict) VALUES (?,?,?,?,1,?,1,?,?)""",
                                     (observation + str(i), key, endpoint, endpoint, profile, at, json.dumps(verdict)))
                    conn.execute('UPDATE results SET observation_id=? WHERE endpoint_id=? AND profile_id=?',
                                 (observation + '0', endpoint, profile))
                    self.store.finish_item(key, endpoint, 'done', observation_id=observation + '0')
                self.store.pause(key)
        return addresses[0]

    def test_hash_once_per_snapshot_and_read_new_progress(self):
        first = self.active(2, 1000)
        with patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest:
            initial = self.read(STABLE)
            tag = initial.headers['etag']
            self.assertEqual(digest.call_count, 2)
            self.assertEqual(initial.json()['intersection']['items'][0]['proxy'], first)
            self.read(STABLE, tag=tag, status=304)
            self.assertEqual(self.read(STABLE).json(), initial.json())
            self.read(ONE, tag=tag)
            self.read(STABLE, tag=tag, ids=self.ids[::-1])
            self.assertEqual(digest.call_count, 2)
            self.store.resume(self.ids[0])
            updated = self.read(STABLE, tag=tag)
            self.assertEqual(digest.call_count, 4)
            self.assertEqual(updated.json()['items'][0]['state'], 'queued')
            self.assertEqual(initial.json()['items'][0]['state'], 'paused')
            self.assertEqual(updated.json()['intersection'], initial.json()['intersection'])
            self.read(STABLE, tag=updated.headers['etag'], status=304)
            self.assertEqual(digest.call_count, 4)
        # A change in the unfinished tail has no effect on the progress
        # counts or the results. It must still invalidate the entire read.
        self.conn.execute("""UPDATE job_item SET endpoint_id='changed' WHERE job_id=?
                             AND item_id=?""", (self.ids[1], db.endpoint_id('http://192.0.2.9:10999')))
        self.conn.commit()
        self.assertNotIn('192.0.2.', self.read(STABLE, tag=updated.headers['etag'], status=409).text)

    def test_bounded_reuse_is_per_job_even_for_identical_queues(self):
        item = jobs.QueueItem(db.endpoint_id(FIRST), access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
        scope = self.store.job(self.job).scope
        ids = [self.store.submit('run', scope, [item]).id for _ in range(72)]
        with patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest:
            for start in range(0, 72, 8):
                self.read(ONE, ids=ids[start:start + 8])
            self.assertEqual(digest.call_count, 72)
            self.read(ONE, ids=ids[-8:])
            self.assertEqual(digest.call_count, 72)
            self.read(ONE, ids=ids[:8])
            self.assertEqual(digest.call_count, 80)

    def test_unknown_version_rescans_even_with_a_matching_validator(self):
        self.pair()
        initial = self.read(ONE)
        with (patch.object(api_job_reads.ProgressVersion, 'sample', return_value=None),
              patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest):
            current = self.read(ONE, tag=initial.headers['etag'])
            self.assertEqual(current.json(), initial.json())
            self.assertNotIn('etag', current.headers)
            self.assertEqual(digest.call_count, 2)

    def test_commit_between_sample_and_begin_cannot_reuse_clean_inputs(self):
        self.pair()
        tag = self.read(ONE).headers['etag']
        sample = api_job_reads.ProgressVersion.sample
        changed = False

        def commit(observer, path):
            nonlocal changed
            version = sample(observer, path)
            if not changed:
                with closing(sqlite3.connect(path)) as writer:
                    writer.execute("UPDATE job_item SET access_revision=2 WHERE job_id=?", (self.ids[-1],))
                    writer.commit()
                changed = True
            return version

        with patch.object(api_job_reads.ProgressVersion, 'sample', commit):
            self.assertNotIn('192.0.2.', self.read(ONE, tag=tag, status=409).text)

    def test_commit_during_validation_cannot_promote_old_inputs_to_a_new_snapshot(self):
        self.pair()
        tag = self.read(ONE).headers['etag']
        original = private_find_api.matches

        def commit(service, store, job, **options):
            result = original(service, store, job, **options)
            if job.id == self.ids[0]:
                with closing(sqlite3.connect(service.db_path)) as writer:
                    writer.execute("UPDATE job_item SET item_id='changed' WHERE job_id=? AND endpoint_id=?",
                                   (self.ids[1], db.endpoint_id(SECOND)))
                    writer.commit()
            return result

        with patch.object(private_find_api, 'matches', commit):
            pinned = self.read(ONE, tag=tag)
        self.assertEqual(pinned.json()['intersection']['items'][0]['proxy'], FIRST)
        self.assertNotIn('192.0.2.', self.read(ONE, tag=tag, status=409).text)

    def test_late_reader_cannot_repopulate_the_cache_after_another_reader_observes_a_write(self):
        self.pair()
        pinned, release = Event(), Event()
        remember = api_job_reads.ProgressVersion.remember_intersection

        def delay(observer, version, inputs):
            pinned.set()
            if not release.wait(5):
                raise TimeoutError
            remember(observer, version, inputs)

        with (patch.object(api_job_reads.ProgressVersion, 'remember_intersection', delay),
              ThreadPoolExecutor(max_workers=1) as pool):
            old = pool.submit(self.read, ONE)
            try:
                self.assertTrue(pinned.wait(5))
                self.conn.execute("UPDATE job_item SET access_revision=2 WHERE job_id=?", (self.ids[1],))
                self.conn.commit()
                self.read(STABLE, status=409)
            finally:
                release.set()
            page = old.result(timeout=5)
        self.assertEqual(page.json()['intersection']['items'][0]['proxy'], FIRST)
        self.assertNotIn('192.0.2.', self.read(ONE, status=409).text)

    def test_revoke_before_delivery_of_conditional_response(self):
        self.pair()
        tag = self.read(ONE).headers['etag']
        original = private_find_api.matches

        def revoke(service, store, job, **options):
            result = original(service, store, job, **options)
            if job.id == self.ids[-1] and result is None:
                owner = self.keys.principals[OWNER]
                self.keys.principals[OWNER] = replace(owner, permissions=owner.permissions - {'read.results.detail'})
            return result

        with patch.object(private_find_api, 'matches', revoke):
            denied = self.read(ONE, tag=tag, status=403)
        self.assertNotIn('etag', denied.headers)
        self.assertNotIn('192.0.2.', denied.text)

    def test_current_policy_expiry_and_archives(self):
        self.pair()
        tag = self.read(ONE).headers['etag']
        with patch.object(jobs, '_digest_rows', side_effect=AssertionError('rehashed same snapshot')):
            self.now += 80
            expired = self.read(ONE, tag=tag)
            self.assertEqual(expired.json()['intersection']['items'][0]['proxy'], FIRST)
            (self.home / 'denylist.txt').write_text(FIRST, encoding='utf-8')
            denied = self.read(ONE, tag=expired.headers['etag'])
            self.assertNotIn('etag', denied.headers)
            self.assertNotIn('192.0.2.', denied.text)
        self.conn.execute("UPDATE profiles SET archived_at=? WHERE id='calendar'", (self.now,))
        self.conn.commit()
        self.read(ONE, tag=tag, status=409)
        self.conn.execute("UPDATE profiles SET archived_at=NULL WHERE id='calendar'")
        self.conn.execute('UPDATE collections SET archived_at=? WHERE id=?', (self.now, self.group))
        self.conn.commit()
        self.read(ONE, tag=tag, status=409)

    def test_correct_digest_alone_cannot_authorize_private_access_or_extra_items(self):
        self.pair()
        scope = self.store.job(self.job).scope
        other = jobs.QueueItem(db.endpoint_id(SECOND), access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
        for access, revision, cap in (('restricted', 1, 2), (db.PUBLIC_ACCESS_ID, 2, 2),
                                      (db.PUBLIC_ACCESS_ID, 1, 1)):
            item = jobs.QueueItem(db.endpoint_id(FIRST), access_id=access, access_revision=revision)
            bad = self.store.submit('run', replace(scope, budgets=dict(max_items=cap)), [item, other])
            tag = self.read(ONE).headers['etag']
            for _ in range(2):
                response = self.read(ONE, ids=[self.job, bad.id], tag=tag, status=409)
                self.assertNotIn('192.0.2.', response.text)


class SharedHistory(unittest.TestCase):
    setUp = common.ApprovedSuccessor.setUp
    post = common.ApprovedSuccessor.post
    first = common.ApprovedSuccessor.first
    approve = common.ApprovedSuccessor.approve
    finish = common.ApprovedSuccessor.finish

    def test_ancestor_verified_once_but_always_subject_to_current_pool_grant(self):
        root = self.first(1)
        middle = self.approve(self.post('plan', 200, advance_from=root), 'second')['job_id']
        self.finish()
        latest = self.approve(self.post('plan', 200, advance_from=middle), 'third')['job_id']
        self.finish()
        # The two visible heads share an earlier queue in a narrower pool.
        job = self.store.job(root)
        scope = replace(job.scope, filters=dict(job.scope.filters, pool_id='first'))
        rows = self.conn.execute("""SELECT item_id,endpoint_id,access_id,access_revision FROM job_item
                                  WHERE job_id=? ORDER BY rowid""", (root,))
        rows.row_factory = None
        digest, _ = jobs._digest_rows(job.kind, scope, rows)
        self.conn.execute('UPDATE job SET scope_json=?,input_digest=? WHERE id=?', (scope.to_json(), digest, root))
        marker = self.store.checkpoint(root, 'find_plan')['state']
        self.store.save_checkpoint(root, 'find_plan', dict(marker, queue=digest), emit=False)
        self.conn.commit()
        query = f'ids={middle},{latest}' + STABLE
        with patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as hashed:
            page = get(self.client, '/v1/jobs/progress', key='owner', query=query)
            self.assertEqual(page.status_code, 200, page.json())
            self.assertEqual(hashed.call_count, 3)
            self.keys.principals['owner'] = replace(self.owner, pools=('second',))
            denied = get(self.client, '/v1/jobs/progress', key='owner', query=query)
            self.assertEqual(denied.status_code, 409, denied.json())
            self.assertEqual(hashed.call_count, 3)


def benchmark(repeats=15, *, dense=False):
    """Report loopback HTTP medians in ms. No timing threshold in the unit suite."""
    sizes = ((2, 1000),) if dense else ((2, 1000), (4, 2500), (8, 5000))
    for count, size in sizes:
        case = IntersectionPoll()
        try:
            case.setUp()
            finished = size if dense else 8
            first = case.active(count, size, finished=finished)
            for option in (ONE, STABLE):
                expected = case.read(option).json()
                case.assertEqual(expected['totals']['total'], count * size)
                case.assertEqual(expected['totals']['finished'], count * finished)
                case.assertEqual(expected['intersection']['items'][0]['proxy'], first)
                cold, full, unchanged = [], [], []
                for index in range(repeats):
                    case.store.save_checkpoint(case.ids[0], 'benchmark', dict(step=index), emit=False)
                    start = time.perf_counter()
                    fresh = case.read(option)
                    cold.append((time.perf_counter() - start) * 1000)
                    case.assertEqual(fresh.json(), expected)
                    start = time.perf_counter()
                    response = case.read(option)
                    full.append((time.perf_counter() - start) * 1000)
                    case.assertEqual(response.json(), expected)
                    start = time.perf_counter()
                    same = case.read(option, tag=response.headers['etag'], status=304)
                    unchanged.append((time.perf_counter() - start) * 1000)
                    case.assertEqual(same.content, b'')
                    case.assertEqual(same.headers['etag'], response.headers['etag'])
                print(f'{count} x {size}, stable={option == STABLE}: '
                      f'after commit {median(cold):.2f}, 200 {median(full):.2f}, '
                      f'304 {median(unchanged):.2f}', flush=True)
        finally:
            case.doCleanups()
