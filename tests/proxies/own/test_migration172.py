"""Resolve a changed Scrapoxy export row without copying credentials or changing the desk."""
from contextlib import closing
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.base import secrets as vaults
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_scrapoxy_reimport import FIRST, NEXT, PRIVATE
from tests.support.web_support import ServerFixture


class MigrationSelection(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(home)))
        self.desk = self.server.app.personal
        self.desk._factory = vaults.MemoryVault
        self.desk.schedule.background = False

    def post(self, action, **payload):
        response = self.server.client.post('/api/scrapoxy-import', json=dict(payload, action=action))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(any(value in response.text for value in PRIVATE))
        return response.json()

    def select(self, request, status=200):
        response = self.server.client.post('/api/personal/scrapoxy-selection', json=request)
        self.assertEqual(response.status_code, status)
        self.assertFalse(any(value in response.text for value in ('.invalid', 'example-', '-sample', 'sec_')))
        return response.json()

    def test_select_by_first_occurrence_then_add_only(self):
        # Keep a known ID even when two logins share an endpoint and row order varies.
        first, *rest = FIRST.splitlines()
        for text in (first, '\n'.join(rest)):
            token = self.post('preview', text=text)['ticket']
            self.post('import', ticket=token, storage='session', confirm=True)
            if text == first:
                item, = self.desk.listing()['items']
        key = item['id']
        self.desk.handle('update', dict(ids=[key], provider='Scrapoxy', note='Keep my note', limit_mb=42))
        self.assertTrue(personal_history.record(self.desk._db['session'], key, item['revision'],
                                                'https://owner.invalid/', 'passed', 5, time.time()))
        before = {row['id']: row for row in self.desk.listing()['items']}
        self.assertTrue(before[key]['history'])
        header, alpha, beta, gamma, _ = NEXT.splitlines()
        contents = '\n'.join((header, beta, '', alpha, alpha, gamma))
        plan = dict(ticket=self.post('preview', text=contents)['ticket'], storage='session')
        review = self.post('compare', include_lines=True, **plan)
        self.assertEqual(review['changed_lines'], [4])
        self.assertEqual(self.post('compare', **plan), {k: v for k, v in review.items() if k != 'changed_lines'})
        request = dict(plan, comparison=review['comparison'])
        self.assertEqual(self.select(dict(request, line=4)),
                         dict(id=key, revision=item['revision'], storage='session'))
        for line in (2, 5, 6):
            self.assertEqual(self.select(dict(request, line=line), 409)['code'], 'preview_expired')
        self.select(dict(request, line=True), 400)
        self.select(dict(request, line=4, storage='system'), 409)
        self.select(dict(request, line=4, comparison='0' * 64), 409)
        self.assertEqual(self.post('import', confirm=True, **request), dict(added=1, skipped=2))
        self.select(dict(request, line=4), 409)
        after = {row['id']: row for row in self.desk.listing()['items']}
        self.assertEqual({key: after[key] for key in before}, before)
        self.assertFalse(self.desk.scrapoxy_lines)
        self.assertIsNone(self.desk.listener)
        self.assertFalse(self.desk.running)
        # Another window relabels the account before the user follows the link.
        plan['ticket'] = self.post('preview', text=contents)['ticket']
        review = self.post('compare', include_lines=True, **plan)
        self.desk.handle('update', dict(ids=[key], provider='Manual', note='My latest edit'))
        self.select(dict(plan, comparison=review['comparison'], line=4), 409)
        fresh = self.post('compare', include_lines=True, **plan)
        self.assertEqual((fresh['other'], fresh['changed_lines']), (1, []))
        self.select(dict(plan, comparison=fresh['comparison'], line=4), 409)
