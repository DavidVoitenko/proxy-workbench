"""Private search may reuse bound page counts but never old admission decisions."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import plan as private_find_plan
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find, quick_find_plan
from tests.web.api import test_api_advance187 as advance
from tests.proxies.results import test_cached_private159 as cached
from tests.proxies.checks import test_private_api162 as saved, test_search_advance185 as cli
from tests.support.workbench_support import add_candidates, store_result


class RepeatPlan(unittest.TestCase):
    setUp = advance.PrivateAdvance.setUp
    post = advance.PrivateAdvance.post
    first = advance.PrivateAdvance.first
    approve = advance.PrivateAdvance.approve
    finish = advance.PrivateAdvance.finish
    matches = advance.PrivateAdvance.matches

    def test_strict_successors_revalidate_one_page_and_preserve_every_gap(self):
        extra = [f'socks5://192.0.2.2:{p}' for p in range(10000, 15000)]
        self.conn.execute('BEGIN')
        add_candidates(self.conn, extra, collection_id=self.body['collection_id'], origin='import')
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,'DE')", ((a,) for a in extra))
        self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE proxy=?", (extra[-1],))
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy>=?", (self.addresses[10],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.addresses[5]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[7]),))
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        job = self.first(1)
        for offset, size in [(3, 3), (6, 1)]:
            plan = self.post('plan', 200, advance_from=job)
            self.assertEqual((plan['excluded']['previous'], plan['selected'], plan['carried']), (offset, size, 1))
            self.assertNotIn('192.0.2.', repr(self.client.service._private_find_plans))
            with (patch.object(private_find_plan, '_members', side_effect=AssertionError('recounted all members')),
                  patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked):
                again = self.post('plan', 200, advance_from=job)
                self.assertEqual(dict(again, plan_id=plan['plan_id']), plan)
                job = self.approve(again, str(offset))['job_id']
                # Recheck the carried result and each selected address on both calls.
                self.assertEqual(checked.call_count, 2 * (size + 1))
            self.finish()
        expected = [extra[-1], *(self.addresses[i] for i in (2, 3, 4, 6, 8, 9))]
        self.assertEqual([a for rows, _ in self.seen for a in rows], expected)
        self.assertEqual(self.matches(job)['items'][0]['proxy'], extra[-1])
        self.post('plan', 409, advance_from=job)

    def test_repeated_preview_rechecks_future_evidence_before_confirmation(self):
        root = self.first()
        row = dict(checked_at=self.now + 1, valid_until=self.now + 120, check_passed=True, min_target_reliability=1)
        store_result(self.conn, ('local', self.addresses[5], row), collection_id=self.body['collection_id'])
        self.conn.commit()
        original = self.post('plan', 200, advance_from=root)
        self.assertEqual(original['evidence']['unusable'], 1)
        self.now += 2
        with patch.object(private_find_plan, '_members', side_effect=AssertionError('recounted all members')):
            current = self.post('plan', 200, advance_from=root)
            self.assertEqual(current['evidence']['fresh_pass'], 1)
            self.approve(original, 'old', 409)
            self.approve(current, 'new')

    def test_reuse_requires_same_key_options_and_snapshot_before_and_after_begin(self):
        original = self.post('plan', 200)
        with patch.object(private_find_plan, '_members', wraps=private_find_plan._members) as scan:
            self.keys.principals['owner'] = replace(self.owner, key_id='different')
            self.post('plan', 200)
            self.keys.principals['owner'] = self.owner
            self.post('plan', 200, countries='DE')
            self.assertEqual(scan.call_count, 2)
            observer = self.client.service._progress_version
            sample = observer.sample

            def race(path):
                stamp = sample(path)
                self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (self.addresses[-1],))
                self.conn.commit()
                return stamp

            with patch.object(observer, 'sample', race):
                changed = self.post('plan', 200)
            self.assertEqual(scan.call_count, 3)
        self.assertEqual(changed['excluded']['country'], original['excluded']['country'] + 1)
        self.approve(original, 'invalid', 409)


class SavedLifetime(unittest.TestCase):
    setUp = cached.CachedPrefix.setUp
    member = cached.CachedPrefix.member

    def test_old_schema_does_not_reveal_an_older_win_when_the_newest_lifetime_is_short(self):
        first = self.member(10001, 'NL', ttl=600)
        second = self.member(10002, 'NL', ttl=300)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='new',valid_until=?,
                             payload=json_set(payload,'$.checked_at',?,'$.valid_until',?) WHERE proxy=?""",
                          (self.now + 60, self.now - 1, self.now + 60, first))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='new'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        with patch.object(self.work, 'clock', return_value=self.now):
            result = quick_find.cached(self.work, self.args, ('NL',), cap=2, min_valid_seconds=120)
        self.assertEqual([row['proxy'] for row in result['items']], [second])

    def test_short_lifetimes_skip_decoding_but_ambiguous_values_and_late_winners_survive(self):
        self.conn.execute('BEGIN')
        for port in range(10000, 10400):
            self.member(port, 'NL', ttl=60)
        first = self.member(10400, 'NL', ttl=180)
        late = self.member(10401, 'NL', ttl=240)
        self.conn.execute('UPDATE results SET valid_until=? WHERE proxy>=?', (self.now + 60, first))
        self.conn.execute("UPDATE results SET payload='{'||?||substr(payload,2) WHERE proxy=?",
                          (f'"valid_until":{self.now + 60},', late))
        self.conn.commit()
        with (patch.object(self.work, 'clock', return_value=self.now),
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode):
            result = quick_find.cached(self.work, self.args, ('NL',), cap=402, min_valid_seconds=120)
        self.assertEqual(result['eligible'], 402)
        self.assertEqual([row['proxy'] for row in result['items']], [late, first])
        self.assertEqual(decode.call_count, 2)


class SavedPlan(unittest.TestCase):
    now = saved.PrivateJobMatches.now
    setUp = saved.PrivateJobMatches.setUp
    prepare = saved.PrivateJobMatches.prepare

    def test_plan_and_api_share_the_bounded_observation_reader(self):
        self.prepare(500)
        plan = (None, None, self.config, None, None, 0, None)
        with (patch.object(quick_find_plan.time, 'time', return_value=self.now),
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode):
            _, rows = quick_find_plan._results(self.work, [self.job], plan, 3)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual([row['proxy'] for row in rows], self.addresses[:3])
        self.assertLessEqual(decode.call_count, 64)


class PlanAccess(unittest.TestCase):
    setUp = cli.AdvanceSearch.setUp
    client = cli.AdvanceSearch.client
    cli = cli.AdvanceSearch.cli

    def test_legacy_plan_scans_unindexed_access_history_once_and_still_refuses_a_restriction(self):
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        self.conn.execute('BEGIN')
        add_candidates(self.conn, [f'http://127.0.0.1:{port}' for port in range(12000, 12100)],
                       collection_id=self.group, origin='import')
        self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                              ((f'old-{i}', db.endpoint_id(self.addresses[0])) for i in range(2000)))
        self.conn.commit()
        plan = self.cli(0, '--plan', self.plan, '--collection', self.group, '--profile', 'personal',
                        '--want', '2', '--plan-only')
        job = self.work.jobs().job(plan['job_id'])
        steps = []
        self.conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
        try:
            self.assertEqual(len(quick_find_plan._policy(self.work, job)[1]), 106)
        finally:
            self.conn.set_progress_handler(None, 0)
        self.assertLess(len(steps), 100)
        self.conn.execute("UPDATE accesses SET access_revision=2 WHERE id='old-1999'")
        self.conn.commit()
        self.assertEqual(self.cli(2, '--resume', self.plan)['error'], 'plan_membership_or_access_changed')
        self.assertFalse(self.checked)
