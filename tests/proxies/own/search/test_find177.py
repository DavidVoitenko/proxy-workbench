"""Private confirmations can reuse counts but must reconstruct the approved queue."""
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import plan as private_find_plan
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_local_find167 as fixture
from tests.support.workbench_support import add_candidates, store_result


class ConfirmPrivatePlan(unittest.TestCase):
    setUp = fixture.LocalFindPlanTests.setUp
    post = fixture.LocalFindPlanTests.post

    def confirm(self, plan, status=202, key='approval', **overrides):
        return self.post('run', status, request_id=key, plan_id=plan['plan_id'], confirm_plan=True, **overrides)

    def test_short_queue_rechecks_only_prefix_in_order_and_replays_once(self):
        group = self.body['collection_id']
        extra = [f'socks5://192.0.2.2:{p}' for p in range(10000, 15000)]
        self.conn.execute('BEGIN')
        add_candidates(self.conn, extra, collection_id=group, origin='import')
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", ((a,) for a in extra))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(extra[0]),))
        self.conn.commit()
        plan = self.post('plan', 200)
        self.assertEqual((plan['members'], plan['excluded']['restricted_access']), (5513, 1))
        self.assertNotIn(extra[1], repr(self.client.service._private_find_plans))
        with patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked:
            receipt = self.confirm(plan)
            self.assertEqual(checked.call_count, 3)
        rows = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid',
                                 (receipt['job_id'],))
        self.assertEqual([r[0] for r in rows], [db.endpoint_id(a) for a in extra[1:4]])
        self.assertEqual(self.confirm(plan)['job_id'], receipt['job_id'])
        self.confirm(plan, 409, key='another')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)

    def test_commit_during_preview_invalidates_tail_even_when_report_would_match(self):
        members = private_find_plan._members

        def race(*args, **kwargs):
            result = members(*args, **kwargs)
            self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE proxy=?", (self.addresses[-1],))
            self.conn.commit()
            return result

        with patch.object(private_find_plan, '_members', race):
            plan = self.post('plan', 200)
        self.confirm(plan, 409)

    def test_unknown_database_version_falls_back_to_recount(self):
        plan = self.post('plan', 200)
        with (patch.object(self.client.service._progress_version, 'sample', return_value=None),
              patch.object(private_find_plan, '_members', wraps=private_find_plan._members) as recount):
            self.confirm(plan)
        recount.assert_called_once()

    def test_new_geoip_file_changes_country_outside_the_queue(self):
        self.conn.execute('UPDATE candidate_meta SET country=NULL WHERE proxy=?', (self.addresses[-1],))
        self.conn.commit()
        plan = self.post('plan', 200)
        geo = geoip.default_path(self.work.data)
        geo.parent.mkdir(exist_ok=True)
        with gzip.open(geo, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        self.confirm(plan, 409)

    def test_rule_changes_and_request_changes_without_database_writes(self):
        plan = self.post('plan', 200)
        self.confirm(plan, 409, want=1)
        plan = self.post('plan', 200)
        (self.work.data / 'denylist.txt').write_text(self.addresses[-1], encoding='utf-8')
        self.confirm(plan, 409, key='rules')

    def test_future_measurement_can_become_current_before_expiry(self):
        now = self.client.service.clock()
        row = dict(checked_at=now + 1, valid_until=now + 120, check_passed=True, min_target_reliability=1)
        store_result(self.conn, ('local', self.addresses[2], row), collection_id=self.body['collection_id'])
        self.conn.commit()
        plan = self.post('plan', 200)
        self.assertEqual(plan['evidence']['unusable'], 1)
        self.client.service.clock = lambda: now + 2
        self.confirm(plan, 409)
