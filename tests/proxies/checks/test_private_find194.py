"""Cold private previews must retain every member and the same approval digest."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_local_find167 as fixture


class ColdPrivatePlan(unittest.TestCase):
    setUp = fixture.LocalFindPlanTests.setUp
    post = fixture.LocalFindPlanTests.post

    def preview(self):
        report = self.post('plan', 200)
        report.pop('plan_id')
        plans = self.client.service._private_find_plans
        return report, plans[next(reversed(plans))][0]

    def test_fast_check_agrees_with_import_parser_and_always_checks_the_id(self):
        for scheme in sorted(proxytool.SCHEMES):
            for value in ('0.0.0.0:1', '255.255.255.255:65535', '192.0.2.1:65536', '192.0.2.1:0',
                          '192.0.2.1:080', '192.0.2.1:80/', '192.0.2.1:80\n', '192.0.2.1:８０',
                          'user@192.0.2.1:80', '[2001:db8::1]:80', 'gateway.invalid:443'):
                address = scheme + '://' + value
                with self.subTest(address=address):
                    expected = proxytool.normalize_custom(address) == address
                    self.assertEqual(quick_find._valid_member(db.endpoint_id(address), address), expected)
                    self.assertFalse(quick_find._valid_member('wrong-id', address))

    def test_empty_lookups_and_canonical_addresses_keep_the_same_digest(self):
        self.body.pop('countries')
        self.conn.execute('DELETE FROM candidate_meta')
        self.conn.commit()
        queries = []
        service = self.client.service
        connect = service.connection

        def traced():
            conn = connect()
            conn.set_trace_callback(queries.append)
            return conn

        with (patch.object(service, 'connection', traced),
              patch.object(proxytool, 'normalize_custom', wraps=proxytool.normalize_custom) as normalize):
            plan, digest = self.preview()
        normalize.assert_not_called()
        self.assertEqual((plan['selected'], plan['excluded']['protocol']), (3, 1))
        scan, = [query for query in queries if 'm.added_at' in query]
        self.assertNotIn('candidate_meta', scan)
        self.assertNotIn('accesses', scan)
        # Nonempty tables force both lookups without changing any input to the digest.
        self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", ('http://192.0.2.9:80',))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',1)",
                          (db.endpoint_id(self.addresses[-1]),))
        self.conn.commit()
        self.assertEqual(self.preview(), (plan, digest))
        self.conn.execute("UPDATE accesses SET access_revision=2 WHERE id='x'")
        self.conn.commit()
        changed, new_digest = self.preview()
        self.assertEqual(changed['excluded']['restricted_access'], 1)
        self.assertNotEqual(digest, new_digest)
