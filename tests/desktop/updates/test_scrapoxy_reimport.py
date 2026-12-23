"""Owner-only, local Scrapoxy import with fictional accounts and no external requests."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import secrets as vaults
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.support.web_support import ServerFixture


FIRST = """https://example-alpha:original-sample@edge.invalid:8443
https://example-beta:other-sample@edge.invalid:8443
http://old.invalid:8080"""
NEXT = """protocol,host,port,username,password
https,edge.invalid,8443,example-alpha,replacement-sample
https,EDGE.invalid,8443,example-beta,other-sample
https,edge.invalid,8443,example-gamma,third-sample
https,edge.invalid,8443,example-gamma,third-sample"""
PRIVATE = ('.invalid', 'example-', '-sample', 'acc_', 'sec_')


class LocalImport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = self.server.app.personal
        self.desk._factory = vaults.MemoryVault
        self.desk.schedule.background = False

    def post(self, action, status=200, **payload):
        response = self.server.client.post('/api/scrapoxy-import', json=dict(payload, action=action))
        self.assertFalse(any(value in response.text for value in PRIVATE))
        self.assertEqual(response.status_code, status)
        return response.json()

    def test_scoped_additions_and_stale_review(self):
        first = self.post('preview', text=FIRST)
        self.assertEqual(self.post('import', ticket=first['ticket'], storage='session', confirm=True),
                         dict(added=3, skipped=0))
        manual = self.desk.handle('preview', dict(text='http://manual.invalid:8080\nhttp://outside.invalid:80'))
        self.desk.handle('import', dict(ticket=manual['ticket'], storage='session'))
        previous = self.desk.listing()['items']
        issue = self.post('preview', text=NEXT + '\nhttps,edge.invalid,8443,example-gamma,wrong-sample')
        self.assertIsNone(issue['ticket'])
        self.assertEqual(issue['issues'], [dict(line=6, code='conflicting_password')])
        preview = self.post('preview', text=NEXT + '\nhttp,manual.invalid,8080,,')
        self.assertEqual(preview['duplicates'], 1)
        ticket = preview['ticket']
        review = self.post('compare', ticket=ticket, storage='session')
        receipt = review.pop('comparison')
        self.assertEqual(review, dict(new=1, unchanged=1, changed=1, missing=1, other=1))
        self.assertEqual(self.post('compare', ticket=ticket, storage='system')['new'], 4)
        self.assertFalse(self.desk.path.exists())
        request = dict(ticket=ticket, comparison=receipt, confirm=True)
        self.assertEqual(self.post('import', 409, storage='system', **request)['code'], 'preview_expired')
        self.assertEqual(self.post('import', 409, storage='session', **dict(request, confirm=False))['code'],
                         'confirmation_required')
        self.assertEqual(self.desk.listing()['items'], previous)
        self.assertEqual(self.post('import', storage='session', **request), dict(added=1, skipped=3))
        self.assertEqual(self.post('import', 409, storage='session', **request)['code'], 'preview_expired')
        self.assertEqual(self.desk.listing()['items'][:5], previous)
        # Re-read the original list. Its credentials and missing row must still match.
        ticket = self.post('preview', text=FIRST)['ticket']
        old = self.post('compare', ticket=ticket, storage='session')
        self.assertEqual((old['unchanged'], old['missing'], old['new']), (3, 1, 0))
        ticket = self.post('preview', text=NEXT + '\nhttp,extra.invalid,80,,')['ticket']
        review = self.post('compare', ticket=ticket, storage='session')
        self.desk.handle('delete', dict(ids=[previous[0]['id']]))
        self.assertEqual(self.post('import', 409, ticket=ticket, storage='session', confirm=True,
                                   comparison=review['comparison'])['code'], 'preview_expired')
        self.assertEqual(self.desk.listing()['summary']['total'], 5)
        self.assertIsNone(self.desk.listener)
        self.assertFalse(self.desk.running)


class DesktopImport(QuickStartFixture):
    def test_review_after_selecting_destination(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        save = card.get_by_role('button', name='Import to My proxies')
        approve = card.get_by_role('checkbox')
        self.page.on('dialog', lambda dialog: dialog.accept())
        for contents, counts in [(FIRST, [3, 0, 0, 0, 0]), (NEXT, [1, 1, 1, 1, 0]), (NEXT, [0, 2, 1, 1, 0])]:
            card.locator('input[type=file]').set_input_files(
                dict(name='list.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            expect(approve).to_be_disabled()
            card.locator('select').select_option('session')
            expect(card.locator('.imp-counters[role=status] b')).to_have_text(list(map(str, counts)))
            self.assertFalse(any(value in card.inner_text() for value in PRIVATE))
            expect(save).to_be_disabled()
            if counts[0]:
                approve.check()
                save.click()
                expect(card.locator('p[role=status]')).to_contain_text(f'Added {counts[0]}')
            else:
                expect(approve).to_be_disabled()
        self.assertEqual(self.app.personal.listing()['summary']['total'], 4)
