"""Private queue stability via the loopback HTTP listener and watch-jobs CLI."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import api as private_find_api
from proxy_workbench.proxies.results import quality, result_stability
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.web.api import test_api_advance187 as advance
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.web.api.test_apiv1_service import get
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


STABLE = '&matches=true&stable_only=true'


class StableJobs(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    read = prior.Snapshot.read
    prepare = quota.QuotaWait.prepare

    def detail(self, query=STABLE, *, tag=None, key=OWNER, status=200):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        reply = self.http.get('/v1/jobs/' + self.ids[0] + '?progress=true' + query, headers=headers)
        self.assertEqual(reply.status_code, status, reply.text[:250])
        self.assertNotIn('private-note', reply.text)
        return reply

    def history(self, address, outcomes='++++-', *, boundary=None):
        endpoint = db.endpoint_id(address)
        raw, = self.conn.execute('SELECT payload FROM results WHERE endpoint_id=?', (endpoint,)).fetchone()
        row = json.loads(raw)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.history',json(?)) WHERE endpoint_id=?",
                          (json.dumps(dict(checks=len(outcomes))), endpoint))
        for index, outcome in enumerate(outcomes):
            at = row['checked_at'] - index
            if boundary and index == len(outcomes) - 1:
                at = self.now - 7 * quality.DAY + boundary
            passed = outcome == '+'
            sample = dict(target=0, attempt=1, ok=passed)
            sample.update(dict(status=200) if passed else dict(error='TCP_REFUSED'))
            verdict = dict(row, checked_at=at, samples=[sample], check_passed=passed,
                           history=dict(last_ok=at if passed else None))
            self.conn.execute("""INSERT OR REPLACE INTO observations(
                id,job_id,endpoint_id,access_id,access_revision,profile_id,profile_revision,started_at,verdict)
                VALUES (?,?,?,?,1,?,1,?,?)""",
                (endpoint if not index else f'{endpoint}-{index}', row['job_id'], endpoint, endpoint,
                 row['profile_id'], at, json.dumps(verdict)))
        self.conn.commit()

    def test_select_before_limit_and_union_in_both_cli_paths(self):
        self.prepare((FIRST, SECOND), (SECOND, quota.THIRD))
        self.history(FIRST, '++++')
        self.history(SECOND)
        self.history(quota.THIRD)
        timings(self.conn, [(1, FIRST), (7, SECOND), (10, quota.THIRD)])
        option = STABLE + '&sort=latency&min_valid_seconds=90'
        self.assertEqual(self.detail(option).json()['matches']['found'], 1)
        self.assertEqual(self.detail(option + '&max_latency_ms=6').json()['matches']['found'], 0)
        page = self.read(option + '&match_limit=1').json()
        self.assertEqual([r['matches']['items'][0]['proxy'] for r in page['items']], [SECOND, SECOND])
        union = self.read(option + '&until_unique=2&min_per_job=1').json()['union']
        self.assertEqual([row['proxy'] for row in union['items']], [SECOND, quota.THIRD])
        self.assertIs(union['stable_only'], True)
        args = ('--stable-only', '--sort', 'latency', '--min-valid-seconds', '90')
        for attempts in ('1', '2'):
            record, = self.cli('--snapshot-matches', '--until-unique', '2', '--min-per-job', '1',
                               '--max-requests', attempts, *args)
            self.assertEqual(dict(record, ready=True), union)
        rows = self.cli('--batch-matches', *args)
        self.assertNotIn(FIRST, json.dumps(rows))
        self.assertEqual(sum(r['type'] == 'matches' for r in rows), 2)
        with patch.object(self, 'ids', self.ids[:1]):
            single, = self.cli('--matches', '--until-matches', '1', *args)
            self.assertEqual([item['proxy'] for item in single['items']], [SECOND])
            self.assertTrue(single['stable_only'])

    def test_full_ranked_prefix_without_eligible_history(self):
        members = [f'http://192.0.2.3:{n}' for n in range(9000, 9140)]
        self.prepare(members, (FIRST,))
        timings(self.conn, list(enumerate(members)))
        self.history(members[-1])
        self.history(FIRST)
        # A later member can win after several pages of faster, unproven hits.
        # A stable member of another queue cannot fill this one.
        raw = self.read(STABLE + '&match_limit=1&sort=latency')
        self.assertEqual([r['matches']['items'][0]['proxy'] for r in raw.json()['items']], [members[-1], FIRST])
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(members[-1]),))
        self.conn.commit()
        self.assertEqual(self.detail().json()['matches']['found'], 0)

    def test_expiry_from_empty_and_ttl_margin_are_independent(self):
        self.done(0)
        self.done(1)
        self.history(FIRST, '++++--', boundary=5)
        self.history(SECOND, boundary=7)
        option = STABLE + '&min_valid_seconds=60'
        union = option + '&until_unique=2'
        first = self.detail(option)
        all_jobs = self.read(union)
        self.assertEqual(first.json()['matches']['found'], 0)
        self.assertEqual(all_jobs.json()['union']['history_until'], self.now + 5)
        self.assertFalse(all_jobs.json()['union']['ready'])
        self.now += 4
        with patch.object(result_stability.PrivateRatings, '_records', side_effect=AssertionError('rescan')):
            self.detail(option, tag=first.headers['etag'], status=304)
            self.read(union, tag=all_jobs.headers['etag'], status=304)
        self.now += 1
        fresh = self.detail(option, tag=first.headers['etag'])
        both = self.read(union, tag=all_jobs.headers['etag'])
        self.assertTrue(both.json()['union']['ready'])
        self.assertEqual(fresh.json()['matches']['found'], 1)
        self.now += 2
        self.assertFalse(self.read(union, tag=both.headers['etag']).json()['union']['ready'])
        self.now += 533
        self.assertEqual(self.detail(option, tag=fresh.headers['etag']).json()['matches']['found'], 0)

    def test_refresh_empty_read_after_old_refusal_ages_out(self):
        self.done(0)
        self.history(FIRST, '++++--', boundary=2)
        original = result_stability.PrivateRatings.select
        final = self.now + 2

        def tick(ratings, ids):
            selected = original(ratings, ids)
            self.now = final
            return selected

        with patch.object(result_stability.PrivateRatings, 'select', tick):
            page = self.detail()
        self.assertEqual(page.json()['matches']['as_of'], final)
        self.assertEqual(page.json()['matches']['found'], 1)
        self.assertNotIn('etag', page.headers)

    def test_reselect_on_history_crossing_while_reading_second_job(self):
        self.done(0)
        self.done(1)
        self.history(FIRST, boundary=2)
        self.history(SECOND)
        original = private_find_api.matches

        def tick(service, store, job, **options):
            if job.id == self.ids[1]:
                self.now += 2
            return original(service, store, job, **options)

        with patch.object(private_find_api, 'matches', tick):
            page = self.read(STABLE)
        self.assertEqual([r['matches']['found'] for r in page.json()['items']], [0, 1])
        self.assertNotIn('etag', page.headers)

    def test_scope_revocation_and_no_unfiltered_fallback(self):
        self.done(0)
        self.done(1)
        self.history(FIRST)
        self.history(SECOND)
        initial = self.detail()
        self.assertEqual(initial.json()['matches']['found'], 1)
        self.detail(key='limited', status=403)
        self.detail(key='foreign', status=404)
        self.read(STABLE, key='limited', status=403)
        self.read(STABLE + '&until_unique=1', ids=[self.job, 'missing'], status=404)
        self.conn.execute('UPDATE observations SET job_id=NULL WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
        self.conn.commit()
        self.assertEqual(self.detail(tag=initial.headers['etag']).json()['matches']['found'], 0)
        original = result_stability.PrivateRatings.select

        def restrict(ratings, ids):
            self.keys.principals[OWNER] = replace(self.keys.principals[OWNER], pools=('other',))
            return original(ratings, ids)

        with patch.object(result_stability.PrivateRatings, 'select', restrict):
            self.assertNotIn('192.0.2.', self.read(STABLE, status=403).text)

    def test_validation_opt_in_and_expired_delivery(self):
        self.done(0)
        self.done(1)
        self.history(FIRST, boundary=1)
        for query in ('&stable_only=true', STABLE + '&stable_only=false', '&matches=true&stable_only=maybe'):
            self.read(query, status=400)
            self.detail(query, status=400)
        with patch.object(result_stability.PrivateRatings, '_records', side_effect=AssertionError('history')):
            self.assertEqual(self.detail('&matches=true&stable_only=false').json()['matches'],
                             self.detail('&matches=true').json()['matches'])
        self.assertEqual(self.cli('--stable-only', expected=2), [])
        ordinary = self.read('&matches=true').json()
        with patch.object(api_job_reads, 'progress_matches', return_value=ordinary):
            self.assertEqual(self.cli('--snapshot-matches', '--stable-only', expected=2), [])
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now + 1
            self.assertEqual(self.cli('--snapshot-matches', '--stable-only', expected=2), [])
        self.assertEqual(self.error, 'matches_expired')
        self.assertEqual(json.loads(apiv1.openapi_path().read_text()), apiv1.openapi_document())


class ApprovedChain(unittest.TestCase):
    setUp = advance.PrivateAdvance.setUp
    post = advance.PrivateAdvance.post
    first = advance.PrivateAdvance.first
    approve = advance.PrivateAdvance.approve
    finish = advance.PrivateAdvance.finish
    history = StableJobs.history

    def test_bounded_successor_cannot_fill_from_unapproved_or_replaced_members(self):
        root = self.first(1)
        plan = self.post('plan', 200, advance_from=root)
        child = self.approve(plan, 'next')['job_id']
        self.finish(3)
        for i in (2, 6, 7):
            self.history(self.addresses[i])
        before = self.conn.total_changes

        def read(job, status=200):
            reply = get(self.client, '/v1/jobs/' + job, key='owner', query='matches=true&stable_only=true')
            self.assertEqual(reply.status_code, status, reply.json())
            if status == 200:
                return [item['proxy'] for item in reply.json()['matches']['items']]
            self.assertNotIn('192.0.2.', str(reply.json()))

        self.assertEqual(read(root), [self.addresses[2]])
        self.assertEqual(read(child), [self.addresses[2], self.addresses[6]])
        self.assertEqual(self.conn.total_changes, before)
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE job_id=?", (root,))
        self.conn.commit()
        self.assertEqual(read(child), [self.addresses[6]])
        # Equal queue size, but a different input than the approved digest.
        self.conn.execute('UPDATE job_item SET endpoint_id=? WHERE job_id=? AND endpoint_id=?',
                          (db.endpoint_id(self.addresses[8]), child, db.endpoint_id(self.addresses[5])))
        self.conn.commit()
        read(child, 409)
