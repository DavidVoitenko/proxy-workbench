"""A private preview binds the entire filtered collection in bounded blocks."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import plan as private_find_plan
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidates, store_profile


class LocalFindPlanTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.enterContext(proxytool.Workbench(home))
        self.conn = self.work.conn
        group = db.create_collection(self.conn, 'Local', kind='private')
        store_profile(self.conn, 'local', dict(targets=[dict(url='https://service.invalid/ready')]))
        addresses = [f'socks5h://192.0.2.1:{10000+i}' for i in range(513)]
        addresses[0] = 'http://192.0.2.1:10000'
        self.addresses = addresses
        self.conn.execute('BEGIN')
        add_candidates(self.conn, addresses, collection_id=group, origin='manual')
        self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                              ((address, 'DE' if i == 1 else 'NL') for i, address in enumerate(addresses)))
        self.conn.commit()
        self.body = dict(private_find=True, no_sources=True, collection_id=group, profile_id='local',
                         profile_revision=1, protocol='socks5', countries='NL', want=2, budget=dict(max_items=3))
        owner = apiv1.Principal('owner', permissions=frozenset({'jobs.submit', 'read.results'}), collections=(group,))
        self.client = apiv1.ApiV1(api.WorkbenchService(home, clock=lambda: 1800000000), FakeKeys([owner]))
        self.addCleanup(self.client.service._progress_version.close)

    def post(self, path, status, *, request_id=None, **extra):
        headers = {'Host': '127.0.0.1:8766', 'Authorization': 'Bearer owner', 'Content-Type': 'application/json'}
        if request_id:
            headers['Idempotency-Key'] = request_id
        request = apiv1.Request('POST', '/v1/checks/' + path, headers=headers,
                                body=json.dumps(dict(self.body, **extra)).encode())
        response = self.client.handle(request)
        self.assertEqual(response.status_code, status, response.json())
        return response.json()

    def test_preview_batches_all_members_and_preserves_selection(self):
        blocks = []
        original = private_find_plan._encoded

        def encode(value):
            if isinstance(value, list) and value and isinstance(value[0], list):
                blocks.append(len(value))
            return original(value)

        with patch.object(private_find_plan, '_encoded', side_effect=encode):
            plan = self.post('plan', 200)
        self.assertEqual(blocks, [256, 256, 1])
        self.assertEqual((plan['members'], plan['selected'], plan['evidence']['missing']), (513, 3, 3))
        self.assertEqual({k: v for k, v in plan['excluded'].items() if v},
                         dict(protocol=1, country=1, max_items=508))
        receipt = self.post('run', 202, request_id='confirm', plan_id=plan['plan_id'], confirm_plan=True)
        self.assertTrue(receipt['plan_confirmed'])
        endpoints = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=?', (receipt['job_id'],))
        self.assertCountEqual([row[0] for row in endpoints], [db.endpoint_id(a) for a in self.addresses[2:5]])

    def test_metadata_change_in_each_block_invalidates_an_otherwise_identical_plan(self):
        for index in (0, 256, 512):
            with self.subTest(index=index):
                first = self.post('plan', 200)
                # Same normalized country, same report, different stored metadata.
                self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE proxy=?", (self.addresses[index],))
                self.conn.commit()
                second = self.post('plan', 200)
                token = first.pop('plan_id')
                second.pop('plan_id')
                self.assertEqual(first, second)
                refusal = self.post('run', 409, request_id=f'changed-{index}', plan_id=token, confirm_plan=True)
                self.assertEqual(refusal['error']['code'], 'E_CONFLICT_REVISION')
