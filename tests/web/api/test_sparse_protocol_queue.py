"""Small protocol budgets should not scan a different collection's SOCKS range."""
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidates, store_profile


STEP_INTERVAL = 10


class SparseProtocolQueue(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'CANDIDATE_PAGE', 32))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(home))
        self.conn = wb.conn
        self.store = wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        store_profile(self.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
        # The selected group alone spans more than two candidate pages.
        add_candidates(self.conn, (f'http://member{i:03}.invalid:80' for i in range(72)), collection_id=self.group)
        service = api.WorkbenchService(home)
        workbench = service.workbench

        def measured_workbench():
            opened = workbench()
            opened.conn.set_progress_handler(self.count_steps, STEP_INTERVAL)
            return opened

        self.enterContext(patch.object(service, 'workbench', measured_workbench))
        self.client = apiv1.ApiV1(service, FakeKeys([ADMIN]))

    def count_steps(self):
        self.steps += STEP_INTERVAL
        return 0

    def submit(self, operation, label, expected):
        self.steps = 0
        body = dict(collection_id=self.group, profile_id='fixture', protocol='socks5', budget={'max_items': 2})
        response = self.client.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + ADMIN.key_id,
                     'Content-Type': 'application/json', 'Idempotency-Key': operation + '-' + label}))
        self.assertEqual(response.status_code, 202, response.json())
        job = response.json()
        self.assertEqual((job['collection_id'], job['items']), (self.group, len(expected)))
        queued = self.store.items(job['job_id'])
        self.assertEqual([item.endpoint_id for item in queued], [db.endpoint_id(proxy) for proxy in expected])
        self.assertGreater(self.steps, 0)
        return self.steps

    def compare(self, expected):
        self.conn.commit()
        baseline = {op: self.submit(op, 'before', expected) for op in ('check', 'recheck')}
        # All of these sort before the selected SOCKS5H addresses, but none
        # belong to this group. Keep the two submissions otherwise identical.
        add_candidates(self.conn, (f'socks5://outside{i:04}.invalid:1080' for i in range(8192)))
        add_candidates(self.conn, ['socks5h://earlier.invalid:1080'])
        self.conn.commit()
        for op, before in baseline.items():
            with self.subTest(operation=op):
                after = self.submit(op, 'after', expected)
                # Allow for differences in SQLite plans and queue bookkeeping.
                # A global sweep needs over 70,000 instructions on this fixture.
                self.assertLess(after, 20_000, (before, after))

    def test_no_matching_member_does_not_exhaust_the_global_range(self):
        self.compare([])

    def test_late_socks5h_only_members_keep_canonical_order_and_limit(self):
        matches = [f'socks5h://selected-{suffix}.invalid:1080' for suffix in ('a', 'b', 'c')]
        add_candidates(self.conn, reversed(matches), collection_id=self.group)
        self.compare(matches[:2])

    def test_partial_prefix_neither_duplicates_nor_omits_a_matching_item(self):
        wanted = ['socks5://aa.invalid:1080', 'socks5h://late.invalid:1080']
        add_candidates(self.conn, ['socks5h://zz.invalid:1080', *reversed(wanted)], collection_id=self.group)
        add_candidates(self.conn, (f'socks5://other{i}.invalid:1080' for i in range(600)))
        self.conn.commit()
        for operation in ('check', 'recheck'):
            with self.subTest(operation=operation):
                self.submit(operation, 'partial', wanted)

    def test_full_selection_skips_unrelated_ranges_without_spending_an_item_limit(self):
        matches = [f'socks5h://tail{i:02}.invalid:1080' for i in range(40)]
        add_candidates(self.conn, reversed(matches), collection_id=self.group)
        add_candidates(self.conn, (f'socks5://other{i}.invalid:1080' for i in range(8192)))
        self.conn.commit()
        self.steps = 0
        self.conn.set_progress_handler(self.count_steps, STEP_INTERVAL)
        try:
            items = p.collection_queue(self.conn, self.group, protocol='socks5')
        finally:
            self.conn.set_progress_handler(None, 0)
        self.assertEqual([item.item_id for item in items], [db.endpoint_id(url) for url in matches])
        self.assertLess(self.steps, 20_000)
