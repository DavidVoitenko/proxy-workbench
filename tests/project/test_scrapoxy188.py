"""Offline migration of the owner's saved Scrapoxy Proxy List response."""
import json
import unittest

from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.web.test_quick_start_browser import QuickStartFixture


ACCESS = dict(username='example-alpha', password='literal%40-sample')
EDGE = dict(type='https', address=dict(hostname='edge.invalid', port=8443),
            auth=ACCESS, key='edge.invalid:8443')
PLAIN = dict(type='http', address=dict(hostname='plain.invalid', port=8080),
             auth=None, key='plain.invalid#8080')
FULL = dict(PLAIN, id='connector:plain.invalid#8080', projectId='project', connectorId='connector',
            timeoutDisconnected=5000, timeoutUnreachable=None, disconnectedTs=None,
            fingerprint=dict(ip='192.0.2.123'), fingerprintError=None)


def saved(*rows, sources=None):
    return json.dumps(dict(sources=[] if sources is None else sources, freeproxies=rows))


class ProxyList(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def test_native_keys_never_determine_identity_or_overwrite(self):
        plan = self.post('preview', text=saved(FULL, EDGE, PLAIN))
        self.assertEqual((plan['format'], plan['valid'], plan['authenticated'], plan['duplicates']),
                         ('Scrapoxy Proxy List', 2, 1, 1))
        request = dict(ticket=plan['ticket'], storage='session')
        request['comparison'] = self.post('compare', **request)['comparison']
        self.assertEqual(self.post('import', 409, confirm=1, **request)['code'], 'confirmation_required')
        self.assertFalse(self.desk.listing()['items'])
        self.assertEqual(self.post('import', confirm=True, **request), dict(added=2, skipped=0))
        original = self.desk.listing()['items']
        self.assertEqual({row['proxy'] for row in original}, {'https://edge.invalid:8443', 'http://plain.invalid:8080'})
        changed = dict(EDGE, key='edge.invalid#948', auth=dict(ACCESS, password='updated-sample'))
        other = dict(changed, auth=dict(ACCESS, username='example-beta'))
        plan = self.post('preview', text=json.dumps([other, changed, changed]))
        request = dict(ticket=plan['ticket'], storage='session')
        review = self.post('compare', include_lines=True, **request)
        self.assertEqual((review['changed_lines'], review['new'], review['missing']), ([2], 1, 1))
        self.assertEqual(self.post('import', confirm=True, comparison=review['comparison'], **request),
                         dict(added=1, skipped=1))
        self.assertEqual(self.desk.listing()['items'][:2], original)
        ticket = self.post('preview', text='https://example-alpha:literal%2540-sample@edge.invalid:8443')['ticket']
        self.assertEqual(self.post('compare', ticket=ticket, storage='session')['unchanged'], 1)
        self.assertIsNone(self.desk.worker)
        self.assertIsNone(self.desk.listener)

    def test_reject_entire_file_with_safe_record_numbers(self):
        cases = [(dict(EDGE, key='another.invalid:8443'), 'key_mismatch'),
                 (dict(PLAIN, key='plain.invalid#8081'), 'key_mismatch'),
                 (dict(EDGE, auth=dict(username='', password='')), 'invalid_credentials'),
                 (dict(EDGE, address=dict(hostname='edge.invalid', port=True)), 'invalid_address'),
                 (dict(EDGE, token='api-sample'), 'invalid_freeproxy'),
                 (dict(EDGE, type='socks4'), 'unsupported_scheme'),
                 (dict(EDGE, auth=dict(ACCESS, password='different-sample')), 'conflicting_password')]
        plan = self.post('preview', text=saved(EDGE, *(row for row, _ in cases)))
        self.assertEqual(plan['issues'], [dict(line=i, code=code) for i, (_, code) in enumerate(cases, 2)])
        self.assertIsNone(plan['ticket'])
        for contents, code in [
                (saved(FULL, sources=[dict(url='https://feed.invalid/')]), 'external_sources'),
                (saved(), 'invalid_proxy_list'),
                (json.dumps(dict(freeproxies=[FULL], sources=[], project={})), 'invalid_proxy_list'),
                (saved(FULL).replace('"auth": null', '"auth": null, "auth": null'), 'invalid_table')]:
            self.assertEqual(self.post('preview', 409, text=contents)['code'], code)
        self.assertFalse(self.desk.listing()['items'])
        self.assertIsNone(self.desk.ticket)

    def test_manual_proxy_list(self):
        plan = self.post('preview', text='\nedge.invalid:80\nhttp://EDGE.invalid:80\n'
                         'edge.invalid:80:example-alpha:literal%40-sample\nsocks://plain.invalid:1080\n'
                         'socks5://plain.invalid:1080')
        self.assertEqual((plan['protocols'], plan['duplicates'], plan['authenticated']),
                         (dict(http=2, socks5=1), 2, 1))
        self.assertEqual(self.desk.scrapoxy_lines, (2, 4, 5))
        self.assertEqual(self.desk.ticket[2][1].password, ACCESS['password'])
        refused = self.post('preview', text='edge.invalid:80:example-alpha@other.invalid:80')
        self.assertIsNone(refused['ticket'])
        self.assertEqual(refused['issues'], [dict(line=1, code='invalid_credentials')])


class Desktop(QuickStartFixture):
    def test_review_cancel_and_import_saved_response(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()

        def preview(contents):
            card.locator('input[type=file]').set_input_files(
                dict(name='private.json', mimeType='application/json', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()

        preview(saved(EDGE, sources=[dict(url='https://feed.invalid/')]))
        expect(card.locator('p[role=status]')).to_contain_text('external sources')
        preview(saved(EDGE, dict(FULL, key='bad-sample')))
        expect(card.locator('li')).to_contain_text('2 — ')
        expect(card.locator('select')).to_have_count(0)
        preview(saved(EDGE, FULL, EDGE))
        expect(card).to_contain_text('Scrapoxy Proxy List')
        card.locator('select').select_option('session')
        save = card.get_by_role('button', name='Import to My proxies')
        expect(save).to_be_disabled()
        card.get_by_role('checkbox').check()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        save.click()
        self.assertFalse(self.app.personal.listing()['items'])
        self.page.once('dialog', lambda dialog: dialog.accept())
        save.click()
        expect(card.locator('p[role=status]')).to_contain_text('Added 2')
        self.assertIsNone(self.app.personal.worker)
        self.assertIsNone(self.app.personal.listener)
