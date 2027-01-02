"""An export takes what was asked for, leaves the active list alone and keeps its report."""
import json
import shutil
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.web import app as gui
from proxy_workbench.web.api import keys as apikeys, server as api, v1 as apiv1
from tests.support import web_support as ws


class Exports(unittest.TestCase):
    def setUp(self):
        self.home = ws.build_data([ws.measurement('http://192.0.2.1:8000', latency=50, age=10)], publish=False)
        self.addCleanup(shutil.rmtree, self.home, True)
        proxytool.open_db(self.home / 'proxies.sqlite3').close()
        manager = api.key_manager(self.home)
        manager.iterations = 1000
        self.addCleanup(manager.conn.close)
        self.admin = manager.bootstrap_admin(local_trusted=True, permissions=sorted(apikeys.PERMISSIONS))
        self.v1 = apiv1.ApiV1(api.WorkbenchService(self.home, key_store=manager), api.LegacyKeyStore(None, manager))
        self.calls = 0

    def call(self, method, path, body=None, status=200, secret=None):
        self.calls += 1
        answer = self.v1.handle(apiv1.Request(method, path, headers={
            'Host': '127.0.0.1', 'Authorization': 'Bearer ' + (secret or self.admin.secret),
            'Idempotency-Key': str(self.calls)}, body=json.dumps(body or {}).encode()))
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def active(self):
        path = self.home / 'exports' / 'current.json'
        return path.read_bytes() if path.exists() else None

    def test_a_selection_without_names_leaves_the_active_list_alone(self):
        made = self.call('POST', '/v1/exports', {}, 202)
        self.assertEqual(made['kind'], 'published')
        before = self.active()
        self.assertTrue(before)
        error = self.call('POST', '/v1/exports', {'kind': 'selection'}, 400)['error']
        self.assertEqual(error['details']['field'], 'endpoint_ids')
        self.assertEqual(self.active(), before)

    def test_another_profile_is_not_taken_silently(self):
        self.call('POST', '/v1/exports', {'profile_id': 'none'}, 404)
        self.assertIsNone(self.active())

    def test_a_key_limited_to_some_lists_exports_only_them(self):
        mine = self.call('POST', '/v1/collections', {'name': 'mine'})['id']
        secret = self.call('POST', '/v1/keys', {'name': 'k', 'permissions': ['export.create'], 'collections': [mine]})['secret']
        for body in ({}, {'collection_id': 'public-base'}):
            self.call('POST', '/v1/exports', body, 404, secret=secret)
        self.assertIsNone(self.active())

    def test_the_report_for_other_programs_can_be_read_later(self):
        made = self.call('POST', '/v1/exports', {}, 202)
        self.assertTrue(made['compat'])
        later = self.call('GET', f"/v1/exports/{made['artifact_id']}/compatibility")['item']['compat']
        self.assertEqual(later, made['compat'])


class SourcePages(unittest.TestCase):
    def test_the_page_of_a_filtered_catalog_is_the_one_that_was_asked_for(self):
        home = ws.build_data([])
        self.addCleanup(shutil.rmtree, home, True)
        app = gui.App(home)
        self.addCleanup(app.close)
        every = app.source_view({'support': ['supported'], 'limit': ['500'], 'offset': ['0']})['sources']
        page = app.source_view({'support': ['supported'], 'limit': ['2'], 'offset': ['2']})
        self.assertEqual([page['limit'], page['offset']], [2, 2])
        self.assertEqual([row['id'] for row in page['sources']], [row['id'] for row in every[2:4]])
        self.assertEqual(app.source_view({'support': ['supported']})['limit'], 200)


if __name__ == '__main__':
    unittest.main()
