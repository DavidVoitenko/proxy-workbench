"""Initial private previews stream dense collections without losing any row."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import plan as private_find_plan
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_local_find167 as fixture
from tests.support.workbench_support import add_candidates


class FirstPrivatePlan(unittest.TestCase):
    post = fixture.LocalFindPlanTests.post

    def setUp(self):
        fixture.LocalFindPlanTests.setUp(self)
        self.group = self.body['collection_id']
        self.extra = [f'socks5://192.0.2.2:{p}' for p in range(10000, 15000)]
        self.conn.execute('BEGIN')
        add_candidates(self.conn, reversed(self.extra), collection_id=self.group, origin='import')
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,' nl ')",
                              ((a,) for a in self.extra))
        self.conn.commit()

    def preview(self):
        report = self.post('plan', 200)
        report.pop('plan_id')
        plans = self.client.service._private_find_plans
        return report, plans[next(reversed(plans))][0]

    def test_initial_preview_matches_collection_first_digest_and_queue(self):
        ids = [db.endpoint_id(a) for a in self.extra[:4]]
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (ids[0],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (ids[1],))
        self.conn.execute("UPDATE candidate_meta SET country='ZZ' WHERE proxy=?", (self.extra[2],))
        self.conn.execute("UPDATE endpoints SET canonical='socks5://192.0.2.9:1' WHERE id=?", (ids[3],))
        self.conn.commit()
        (self.work.data / 'denylist.txt').write_text(self.extra[4], encoding='utf-8')
        with (patch.object(private_find_plan, '_members', wraps=private_find_plan._members) as scan,
              patch.object(quick_find, '_member_country', wraps=quick_find._member_country) as country):
            report, digest = self.preview()
        scan.assert_called_once()
        self.assertTrue(scan.call_args.kwargs['by_address'])
        self.assertEqual(country.call_count, 4)
        self.assertEqual(report['excluded'], dict(origin=1, restricted_access=1, invalid=1, protocol=1,
                         country=1, unknown_country=1, denied=1, max_items=5503))
        with patch.object(proxytool, 'CANDIDATE_PAGE', 10000):
            self.assertEqual(self.preview(), (report, digest))
        # Change only a tail spelling. Both queues and all counts still agree.
        self.conn.execute("UPDATE candidate_meta SET country='NL' WHERE proxy=?", (self.extra[-1],))
        self.conn.commit()
        changed, new_digest = self.preview()
        self.assertEqual(report, changed)
        self.assertNotEqual(digest, new_digest)

    def test_missing_endpoint_still_counted_and_bound(self):
        self.conn.execute("INSERT INTO membership(collection_id,endpoint_id,origin) VALUES (?,NULL,'manual')",
                          (self.group,))
        self.conn.commit()
        report, digest = self.preview()
        self.assertEqual((report['members'], report['excluded']['invalid']), (5514, 1))
        with patch.object(proxytool, 'CANDIDATE_PAGE', 10000):
            self.assertEqual(self.preview(), (report, digest))
