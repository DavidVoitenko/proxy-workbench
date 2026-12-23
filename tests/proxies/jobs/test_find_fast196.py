"""Reusing private queue digests must not freeze any result or authorization."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.web.api import test_api_advance187 as fixture


class AdvancePreview(unittest.TestCase):
    setUp = fixture.PrivateAdvance.setUp
    post = fixture.PrivateAdvance.post
    first = fixture.PrivateAdvance.first
    approve = fixture.PrivateAdvance.approve
    finish = fixture.PrivateAdvance.finish

    def test_only_new_queue_is_hashed_on_confirmation_in_same_snapshot(self):
        self.body['budget'].update(max_items=200, max_requests=800)
        root = self.first(1)
        second = self.approve(self.post('plan', 200, advance_from=root), 'second')['job_id']
        self.finish()
        with patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest:
            plan = self.post('plan', 200, advance_from=second)
            self.assertEqual(digest.call_count, 2)
            self.assertEqual((plan['excluded']['previous'], plan['selected'], plan['carried']), (400, 111, 1))
            self.assertEqual(plan['budget_remaining']['requests'], 400)
            digest.reset_mock()
            repeated = self.post('plan', 200, advance_from=second)
            self.assertEqual(dict(repeated, plan_id=plan['plan_id']), plan)
            digest.assert_not_called()
            receipt = self.approve(repeated, 'third')
            digest.assert_called_once()
            self.assertEqual(digest.call_args.args[1].filters['find_parent'], second)
        self.assertEqual(receipt['queue_want'], 1)
        rows = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid',
                                 (receipt['job_id'],))
        self.assertEqual([row[0] for row in rows], [db.endpoint_id(a) for a in self.addresses[402:]])
        self.approve(plan, 'competing', 409)

    def test_racing_change_to_earlier_queue_without_membership_change_refuses_both_paths(self):
        root = self.first()
        second = self.approve(self.post('plan', 200, advance_from=root), 'second')['job_id']
        self.finish()
        plan = self.post('plan', 200, advance_from=second)
        observer = self.client.service._progress_version
        sample = observer.sample

        def race(path):
            stamp = sample(path)
            self.conn.execute('UPDATE job_item SET access_revision=2 WHERE job_id=?', (root,))
            self.conn.commit()
            return stamp

        with patch.object(observer, 'sample', race):
            self.post('plan', 409, advance_from=second)
        self.approve(plan, 'third', 409)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 2)

    def test_unknown_version_rehashes_and_permission_revocation_stops_submission(self):
        root = self.first()
        plan = self.post('plan', 200, advance_from=root)
        with (patch.object(self.client.service._progress_version, 'sample', return_value=None),
              patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest):
            self.post('plan', 200, advance_from=root)
            digest.assert_called_once()
        self.keys.principals['owner'] = replace(self.owner, permissions=self.owner.permissions - {'jobs.read'})
        self.approve(plan, 'next', 403)
        self.post('plan', 403, advance_from=root)

    def test_predecessor_evidence_can_become_current_without_a_commit(self):
        root = self.first(1)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?)", (self.now + 1,))
        self.conn.commit()
        plan = self.post('plan', 200, advance_from=root)
        self.assertEqual(plan['carried'], 0)
        self.now += 2
        with patch.object(jobs, '_digest_rows', wraps=jobs._digest_rows) as digest:
            updated = self.post('plan', 200, advance_from=root)
            self.assertEqual((updated['carried'], updated['queue_want']), (1, 1))
            self.approve(plan, 'stale', 409)
            digest.assert_not_called()
        self.approve(updated, 'fresh')

    def test_restricted_access_on_carried_member_invalidates_approval(self):
        root = self.first(1)
        plan = self.post('plan', 200, advance_from=root)
        self.assertEqual(plan['carried'], 1)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('private',?,'none',2)",
                          (db.endpoint_id(self.addresses[2]),))
        self.conn.commit()
        self.approve(plan, 'next', 409)
        self.post('plan', 409, advance_from=root)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
