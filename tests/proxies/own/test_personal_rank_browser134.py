"""Opt-in local Chrome checks for ranking an explicit selection of session exits."""
import os
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_restore_browser as restore


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PersonalRankBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    request = restore.RestoreBrowser.request

    def setUp(self):
        # The shared fixture uses a temporary desk, no system credential store
        # and a browser context restricted to the disposable loopback UI.
        browser.PersonalBrowser.setUp(self)
        self.panel = self.page.locator('#vpn-preview')
        self.rank = self.button(self.panel, 'Keep the best selected exits')
        self.limit = self.panel.get_by_label('Number of exits to keep')
        self.trust = self.panel.get_by_label(restore.TRUST, exact=True)
        # UDP and router export have separate checkboxes in collapsed sections.
        self.include = self.panel.get_by_role('checkbox', name='Include passwords', exact=True)
        self.link = self.panel.locator('input[type=password][readonly]')
        self.keys = {}

    def prepare(self, *, gamma_failure=False):
        desk = self.server.app.personal
        # Alpha has the fastest last check. Beta has the better average of
        # those two. Gamma is fastest overall and may be outside the selection.
        for provider, times in (('Alpha', (90, 1)), ('Beta', (9, 20)), ('Gamma', (2, 3))):
            uri = f'http://PRIVATE-user:PRIVATE-pass@{provider.lower()}-node.invalid:8080'
            ticket = desk.handle('preview', dict(text=uri))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))['items']
            row = next(item for item in rows if item['provider'] == provider)
            self.keys[provider] = {key: row[key] for key in ('id', 'revision', 'storage')}
            with desk.lock:
                conn = desk._db['session']
                stamp = time.time() - 1
                for index, latency in enumerate(times):
                    failed = gamma_failure and provider == 'Gamma' and index == 0
                    self.assertTrue(personal_history.record(
                        conn, row['id'], row['revision'], 'https://echo.invalid/check',
                        'proxy_error' if failed else 'passed', None if failed else latency, stamp - (1 - index) * 5))
                conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=? WHERE id=?",
                             (stamp, times[-1], row['id']))
        self.button(self.panel, 'VPN setup').click()
        self.boxes = {provider: self.panel.get_by_role('checkbox', name=provider) for provider in self.keys}

    def keep(self, selected, expected):
        from playwright.sync_api import expect

        with self.request('rank') as pending:
            self.rank.click()
        reply = pending.value
        self.assertEqual(reply.status, 200)
        body = reply.request.post_data_json
        self.assertEqual(set(body), {'action', 'selection', 'limit'})
        self.assertIs(type(body['limit']), int)
        self.assertEqual(body['limit'], len(expected))
        self.assertCountEqual(body['selection'], [self.keys[name] for name in selected])
        self.assertEqual(reply.json()['selection'], [self.keys[name] for name in expected])
        self.assertFalse(any(value in reply.text() for value in ('PRIVATE-', '.invalid', 'pwg_')))
        expect(self.panel).to_contain_text('Selection updated. Confirm the remaining exits before using them.')
        for name, box in self.boxes.items():
            if name in expected:
                expect(box).to_be_checked()
            else:
                expect(box).not_to_be_checked()
        expect(self.trust).not_to_be_checked()
        expect(self.include).not_to_be_checked()

    def test_only_selected_exits_compete_and_previous_consent_and_link_are_cleared(self):
        from playwright.sync_api import expect

        self.prepare()
        self.boxes['Alpha'].check()
        self.boxes['Beta'].check()
        self.limit.fill('1')
        country = self.panel.get_by_label('Assign sites by exit country')
        country.check()
        expect(self.rank).to_be_disabled()
        country.uncheck()
        expect(self.rank).to_be_enabled()
        self.trust.check()
        issue = self.button(self.panel, 'Create local subscription')
        self.page.once('dialog', lambda dialog: dialog.accept())
        issue.click()
        expect(self.link).to_be_visible()
        self.trust.check()
        self.include.check()
        expect(issue).to_be_enabled()
        expect(self.link).to_be_visible()
        self.keep(['Alpha', 'Beta'], ['Beta'])
        expect(self.link).to_have_count(0)
        expect(issue).to_be_disabled()
        expect(self.button(self.panel, 'Save device profile')).to_be_disabled()
        formats = self.button(self.panel, 'Check export formats')
        expect(formats).to_be_disabled()
        self.trust.check()
        with self.request('formats') as pending:
            formats.click()
        reply = pending.value
        self.assertEqual(reply.status, 200)
        body = reply.request.post_data_json
        self.assertEqual(body['selection'], [self.keys['Beta']])
        self.assertIs(body['include_credentials'], False)
        self.assertIs(body['confirm_credentials'], False)
        expect(self.panel).to_contain_text('Compatible entries 1')
        expect(self.trust).not_to_be_checked()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')

    def test_success_rate_precedes_latency_and_ranking_needs_no_trust(self):
        from playwright.sync_api import expect

        self.prepare(gamma_failure=True)
        for name in ('Gamma', 'Beta', 'Alpha'):
            self.boxes[name].check()
        self.limit.fill('2')
        expect(self.trust).not_to_be_checked()
        self.keep(['Gamma', 'Beta', 'Alpha'], ['Beta', 'Alpha'])
        expect(self.link).to_have_count(0)
