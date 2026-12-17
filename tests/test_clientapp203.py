"""Desktop confirmation and HTTPS delivery with disposable owner/recipient sessions."""
import os
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench import device_bundle_check as checker, vpn_distribution
from tests import test_subscription_client151 as fixture


_ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
_PANEL = '/api/grants-panel'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() == os.geteuid() != 0,
                     'requires unprivileged Desktop with offline validation support')
class InstalledMihomo(unittest.TestCase):
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    setUp = fixture.SubscriptionClient.setUp
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose
    panel = fixture.SubscriptionClient.panel
    unchanged = fixture.SubscriptionClient.unchanged

    def request(self, key, revision=0, expected=200, **extra):
        payload = dict(action='pin-preview', id=key, revision=revision)
        if 'ticket' in extra:
            payload.update(action='pin-apply', confirm=True)
        response = self.owner.post(_PANEL, json={**payload, **extra})
        self.assertEqual(response.status_code, expected, response.json().get('code'))
        for marker in ('fixture-login-', 'fixture-password-', 'shop.invalid', 'pwg_', str(self.home),
                       'confirmation"', 'vpn-core/'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def install(self):
        directory = self.desk.path.parent
        vpn_distribution.install(directory, archive=Path(_ARCHIVE))
        return vpn_distribution.resolve_pinned(directory)

    def test_strict_request_and_live_clash_only(self):
        key, _ = self.activate()
        with patch.object(checker, '_invoke', side_effect=AssertionError('unexpected launch')):
            for field in ('path', 'pin', 'binary', 'sha256', 'version', 'minimum', 'client'):
                self.request(key, expected=400, **{field: 'forged'})
            self.request(key, False, 400)
            self.request(key, expected=409, ticket='0' * 64, confirm=1)
            for other in (self.post('issue', **self.options)['grant']['id'],
                          self.post('invite', **self.options, confirm_share=True)['grant']['id'],
                          self.activate(format='sing-box')[0], self.activate(format='base64')[0]):
                self.assertIn(self.request(other, expected=409)['code'], ('invalid_kind', 'not_active'))
            with patch.object(os, 'geteuid', return_value=0, create=True):
                self.assertEqual(self.request(key, expected=409)['code'], 'check_unavailable')
            self.request(key, expected=409)  # No installation, no fallback to PATH.
            denied = self.owner.post(_PANEL, headers={'X-Workbench-Token': ''},
                                     json=dict(action='pin-preview', id=key, revision=0))
            self.assertEqual(denied.status_code, 403)

    @unittest.skipUnless(_ARCHIVE, 'requires pinned local Mihomo archive')
    def test_change_during_probe_and_interrupted_delivery(self):
        self.install()
        key, url = self.activate()
        ticket = self.request(key)['ticket']
        self.request(key, expected=400, ticket=ticket, sha256='1' * 64)
        with patch.object(self.preview.share, 'ready', 'off'):
            self.request(key, expected=409, ticket=ticket)
        self.preview.delivery.set_network_state(network_state='captive_portal')
        self.request(key, expected=409)
        self.preview.delivery.set_network_state(network_state='satisfied')
        probe = checker._invoke

        def edit(*args, **kwargs):
            answer = probe(*args, **kwargs)
            self.compose(key, 0, [1], 1)
            return answer

        ticket = self.request(key)['ticket']
        with patch.object(checker, '_invoke', side_effect=edit), patch.object(checker, 'check') as validate:
            self.assertEqual(self.request(key, expected=409, ticket=ticket)['code'], 'plan_changed')
            validate.assert_not_called()
        self.assertFalse(self.panel(key)['pinned'])
        self.assertEqual(len(self.remote.get(url).json()['proxies']), 1)
        self.preview.subscriptions.status()  # Wait for the HTTPS delivery journal to release the lock.
        ticket = self.request(key, 1)['ticket']
        original = checker.check

        def interrupt(*args, **kwargs):
            answer = original(*args, **kwargs)
            self.preview.close(permanent=False)
            return answer

        with patch.object(checker, 'check', side_effect=interrupt):
            self.request(key, 1, 409, ticket=ticket)
        self.assertIsNone(self.panel(key))

    @unittest.skipUnless(_ARCHIVE, 'requires pinned local Mihomo archive')
    def test_review_bound_to_core_and_minimum(self):
        binary, _, _ = self.install()
        key, _ = self.activate()
        first = self.request(key)['ticket']
        ticket = self.request(key)['ticket']
        with patch.object(checker, '_invoke', side_effect=AssertionError('unexpected launch')):
            self.request(key, expected=409, ticket=first)
            with patch('proxy_workbench.grants_panel._TTL', 0):
                self.assertEqual(self.request(key, expected=409, ticket=ticket)['code'], 'preview_expired')
            ticket = self.request(key)['ticket']
            binary.touch()
            self.request(key, expected=409, ticket=ticket)
            self.request(key, expected=409, ticket=ticket)
            floor = dict(program='mihomo', minimum='1.20.0', version=None)
            saved = self.owner.post(_PANEL, json=dict(action='client-save', confirm=True, id=key,
                                                     revision=0, client=floor))
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(self.request(key, 1, 409)['code'], 'incompatible_target')
            self.assertEqual(self.panel(key)['client']['minimum'], floor['minimum'])

    @unittest.skipUnless(_ARCHIVE and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                         'requires local Chrome and pinned Mihomo')
    def test_chrome_pins_credentials_and_rechecks_after_edit_on_same_https_link(self):
        from playwright.sync_api import expect, sync_playwright
        _, digest, tag = self.install()
        key, url = self.activate(include_credentials=True, confirm_credentials=True,
                                 destination_policy={'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]})
        initial = self.remote.get(url)
        self.assertIn('fixture-password-', initial.text)
        etag = initial.headers['etag']
        self.preview.subscriptions.status()
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')
        context = chrome.new_context(service_workers='block', locale='en-US')
        self.addCleanup(context.close)
        context.set_default_timeout(10000)
        context.route('**/*', lambda route: route.continue_()
                      if route.request.url.startswith(owner + '/') else route.abort())
        page = context.new_page()
        page.goto(owner + '/#sources')
        panel = page.locator('#device-refresh')
        panel.locator(':scope > summary').click()
        preview = panel.get_by_role('button', name='Review installed Mihomo')
        apply = panel.get_by_role('button', name='Verify and pin this profile')
        with patch.object(checker, '_invoke', side_effect=AssertionError('preview launched a program')):
            preview.click()
            expect(apply).to_be_visible()
            for item in (digest, tag[1:], 'includes credentials', 'automatic exit changes', key):
                expect(panel).to_contain_text(item)
            for item in ('shop.invalid', 'fixture-password-', str(self.home)):
                self.assertNotIn(item, panel.inner_text())
            panel.get_by_role('button', name='Cancel preview').click()
            preview.click()
            expect(apply).to_be_visible()
            self.assertFalse(self.panel(key)['pinned'])
        with patch.object(checker, 'check', wraps=checker.check) as checked:
            apply.click()
            expect(panel.get_by_role('status')).to_contain_text('Pinned Mihomo profile')
            self.assertEqual(checked.call_args.args[3], initial.content)
        self.assertTrue(self.panel(key)['pinned'])
        self.unchanged(url, etag, '1')
        self.preview.subscriptions.status()
        self.compose(key, 1, [1], 1)
        blocked = self.remote.get(url, headers={'If-None-Match': etag})
        self.assertEqual((blocked.status_code, blocked.content), (503, b''))
        self.assertNotIn('etag', blocked.headers)
        self.preview.subscriptions.status()
        with page.expect_response(lambda response: response.url.endswith(_PANEL)
                                  and response.request.post_data_json.get('action') == 'refresh-status'):
            panel.get_by_role('button', name='Refresh devices').click()
        preview.click()
        apply.click()
        expect(panel.get_by_role('status')).to_contain_text('Pinned Mihomo profile')
        updated = self.remote.get(url, headers={'If-None-Match': etag})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(len(updated.json()['proxies']), 1)
        self.assertIn('shop.invalid', updated.text)
        self.unchanged(url, updated.headers['etag'], '4')
