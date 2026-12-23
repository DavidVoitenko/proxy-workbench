"""Opt-in Chrome exercise of local subscriptions across synthetic lifecycle events."""
import os
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx

from proxy_workbench.vpn.wake import interrupt
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_wake_restore as fixture


TRUST = 'I trust these personal proxies for this operation.'
REVIEW = 'Review interrupted subscriptions'
REPLACE = 'Create replacement link'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RestoreBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        # The shared fixture enables Preview, limits Chrome to the local UI,
        # guards Python sockets and disables the system credential store.
        browser.PersonalBrowser.setUp(self)
        self.app = self.server.app
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False, follow_redirects=False))
        self.primary = fixture._add_session_access(self.app.personal, provider='Alpha')
        fixture._add_session_access(self.app.personal, provider='Beta', host=fixture.HOST_B)
        self.panel = self.page.locator('#vpn-preview')
        self.restore = self.panel.locator('#vpn-restore')
        self.link = self.panel.locator('input[type=password][readonly]')
        self.actions = []
        self.page.on('request', lambda request: self.actions.append(request.post_data_json['action'])
                     if request.url.endswith(fixture.URL) and request.method == 'POST' else None)

    def status(self):
        reply = self.server.client.post(fixture.URL, json={'action': 'status'})
        self.assertEqual(reply.status_code, 200)
        self.assertFalse('pwg_' in reply.text)
        state = reply.json()
        self.assertFalse(state['running'] or state['tunnel'] or state['restore']['auto_activated'])
        return state

    def request(self, action):
        return self.page.expect_response(lambda response: response.url.endswith(fixture.URL)
                                         and response.request.post_data_json['action'] == action)

    def read(self, url, *, revoked=False):
        # Keep links, selections and private response bodies out of failure messages.
        parts = urlsplit(url)
        self.assertTrue(parts.scheme == 'http' and parts.hostname == '127.0.0.1' and parts.port
                        and parts.path.startswith('/sub/pwg_') and not parts.query and not parts.fragment)
        try:
            response = self.reader.get(url)
        except httpx.ConnectError:
            self.assertTrue(revoked, 'The replacement listener was not reachable')
            return
        self.assertEqual(response.status_code, 404 if revoked else 200)
        if not revoked:
            self.assertIn('no-store', response.headers['cache-control'])
            self.assertFalse(any(value in response.text for value in (fixture.USER, fixture.SECRET)))
            return response.text

    def interrupted(self):
        from playwright.sync_api import expect

        self.button(self.panel, 'VPN setup').click()
        for name in ('Alpha', 'Beta'):
            self.panel.get_by_role('checkbox', name=name).check()
        self.panel.get_by_label('Device profile format').select_option('links')
        self.panel.get_by_label(TRUST).check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Create local subscription').click()
        expect(self.link).to_be_visible()
        expect(self.button(self.panel, 'Revoke all subscriptions')).to_be_visible()
        old = self.link.input_value()
        profile = self.read(old)
        self.assertTrue(fixture.HOST in profile and fixture.HOST_B in profile)
        served, = self.status()['devices']['served']
        interrupt(self.app, 'sleep')
        self.read(old, revoked=True)
        self.button(self.panel, 'Refresh').click()
        expect(self.panel).to_contain_text('Delivery is paused while this device is asleep.')
        expect(self.link).to_have_count(0)
        expect(self.button(self.panel, REPLACE)).to_have_count(0)
        asleep = self.status()
        self.assertFalse(asleep['devices']['listening'])
        self.assertEqual(asleep['restore']['pending_count'], 1)
        interrupt(self.app, 'wake')
        awake = self.status()
        self.assertFalse(awake['devices']['listening'] or awake['devices']['served'])
        self.assertTrue(awake['delivery']['revision'] != asleep['delivery']['revision'])
        self.read(old, revoked=True)
        return old, served['grant']['id']

    def review(self):
        from playwright.sync_api import expect

        self.button(self.panel, 'Refresh').click()
        with self.request('restore-status') as review:
            self.button(self.restore, REVIEW).click()
        reply = review.value
        self.assertEqual(reply.status, 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        private = (fixture.USER, fixture.SECRET, fixture.HOST, fixture.HOST_B, 'pwg_', 'service.invalid')
        self.assertFalse(any(marker in reply.text() for marker in private))
        result = reply.json()
        self.assertFalse(result['old_links_revivable'] or result['auto_activated'] or result['tunnel']
                         or result['routes_changed'] or result['can_enable_tunnel'])
        entry, = result['entries']
        self.assertFalse(entry['old_subscription_revivable'])
        expect(self.link).to_have_count(0)
        return result

    def choose(self):
        from playwright.sync_api import expect

        result = self.review()
        self.assertTrue(result['entries'][0]['can_resume'])
        create = self.button(self.restore, REPLACE)
        alpha = self.restore.get_by_role('checkbox', name='Alpha')
        beta = self.restore.get_by_role('checkbox', name='Beta')
        trust = self.restore.get_by_label(TRUST, exact=True)
        for option in (alpha, beta, trust):
            expect(option).not_to_be_checked()
        expect(create).to_be_disabled()
        alpha.check()
        expect(create).to_be_disabled()
        trust.check()
        expect(create).to_be_enabled()
        beta.check()
        expect(trust).not_to_be_checked()
        beta.uncheck()
        expect(create).to_be_disabled()
        trust.check()
        return create, result

    def test_sleep_reselect_decline_replace_and_revoke(self):
        from playwright.sync_api import expect

        old, grant_id = self.interrupted()
        create, review = self.choose()
        declined = []

        def decline(dialog):
            declined.append(dialog.type)
            dialog.dismiss()

        self.page.once('dialog', decline)
        create.click()
        self.assertEqual(declined, ['confirm'])
        self.assertNotIn('restore-issue', self.actions)
        self.assertFalse(self.status()['devices']['listening'])
        expect(self.link).to_have_count(0)

        # A fresh review cancels the last approval and starts without a selection.
        create, current = self.choose()
        entry, = current['entries']
        self.assertTrue(review['entries'][0]['restore_revision'] != entry['restore_revision'])
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('restore-issue') as restored:
            create.press('Enter')
        reply = restored.value
        self.assertEqual(reply.status, 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        body = reply.request.post_data_json
        self.assertTrue(body['confirm'] and not body['include_credentials'] and not body['confirm_credentials'])
        self.assertTrue(body['selection'] == fixture._selection([self.primary]))
        self.assertTrue(body['restore_revision'] == entry['restore_revision']
                        and body['delivery_revision'] == current['delivery']['revision'])
        issued = reply.json()
        self.assertFalse(issued['reused_token'] or issued['auto_activated'] or issued['tunnel']
                         or issued['routes_changed'] or issued['can_enable_tunnel'])
        self.assertTrue(issued['grant']['id'] != grant_id)
        expect(self.link).to_be_visible()
        new = self.link.input_value()
        self.assertTrue(new == issued['url'] and urlsplit(old).path != urlsplit(new).path)
        profile = self.read(new)
        self.assertTrue(fixture.HOST in profile and fixture.HOST_B not in profile)
        self.read(old, revoked=True)
        self.assertEqual(self.status()['restore']['pending_count'], 0)
        self.assertEqual(self.actions.count('restore-issue'), 1)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')
        expect(self.link).to_have_count(0)
        self.read(new, revoked=True)
        self.read(old, revoked=True)
        self.assertFalse(self.status()['devices']['listening'])
        self.assertFalse('pwg_' in self.page.evaluate('JSON.stringify([localStorage,sessionStorage])'))

    def test_offline_block_and_late_issue_after_close_is_revoked(self):
        from playwright.sync_api import expect

        old, _ = self.interrupted()
        interrupt(self.app, 'network', network_state='unsatisfied')
        blocked = self.review()['entries'][0]
        self.assertFalse(blocked['can_resume'])
        self.assertIsNone(blocked['restore_revision'])
        expect(self.restore).to_contain_text('Wait for the connection to return')
        expect(self.button(self.restore, REPLACE)).to_have_count(0)
        interrupt(self.app, 'network', network_state='satisfied')
        create, _ = self.choose()

        # Delay only the return of a genuine successful issue. The UI loses
        # ownership before delivery, so it must revoke this exact grant.
        preview = self.app.vpn_preview
        action = preview.action
        entered, release = threading.Event(), threading.Event()

        def delayed(body):
            result = action(body)
            if body.get('action') == 'restore-issue':
                entered.set()
                if not release.wait(12):
                    raise AssertionError('Response barrier expired')
            return result

        with patch.object(preview, 'action', delayed):
            self.page.once('dialog', lambda dialog: dialog.accept())
            with self.request('restore-issue') as issued, self.request('revoke') as revoked:
                try:
                    create.click()
                    self.assertTrue(entered.wait(5))
                    self.button(self.panel, 'Close').click()
                    expect(self.button(self.panel, 'VPN setup')).to_be_visible()
                finally:
                    release.set()
        result = issued.value.json()
        self.assertEqual(revoked.value.status, 200)
        self.assertTrue(revoked.value.request.post_data_json['id'] == result['grant']['id'])
        expect(self.link).to_have_count(0)
        self.assertFalse(self.status()['devices']['served'])
        self.read(result['url'], revoked=True)
        self.read(old, revoked=True)
