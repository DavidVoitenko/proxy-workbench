"""Owner review and exact DNS consent in Desktop, using local DoH and local profile GETs."""
import errno
import json
import os
import re
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.vpn.sharing import dns as vpn_subscription_dns
from tests.sites.regions import test_dns230 as fixture
from tests.vpn.test_vpn_preview import URL


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class SubscriptionReview(unittest.TestCase):
    free_port = staticmethod(fixture.DNSDelivery.free_port)
    answers = staticmethod(fixture.DNSDelivery.answers)
    setUp = fixture.DNSDelivery.setUp
    post = fixture.DNSDelivery.post
    approved = fixture.DNSDelivery.approved
    owner = fixture.DNSDelivery.owner
    apply = fixture.DNSDelivery.apply
    select_dns = fixture.DNSDelivery.select_dns
    request = fixture.DNSDelivery.request
    serve = fixture.DNSDelivery.serve
    batch = fixture.DNSDelivery.batch

    def prepare(self, revision, transport):
        # Exercise real loopback HTTPS with the signed fixture.
        fixture.DNSDelivery.prepare(self, revision, 'doh')

    def review(self):
        return dict(action='subscription-dns-review', delivery_revision=self.issue['delivery_revision'])

    def test_private_review_requires_a_current_measurement_and_never_reads_credentials(self):
        req = self.review()
        self.assertEqual(self.web.client.post(URL, json=req, headers={'X-Workbench-Token': ''}).status_code, 403)
        self.owner(dict(req, delivery_revision='old'), 409)
        self.owner(dict(req, extra=True), 400)
        self.owner(req, 400)
        batch = self.batch()
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            reply = self.owner(req)
        self.assertEqual(set(reply), {'ids', 'transport', 'approval', 'ca_sha256', 'sing_box'})
        self.assertEqual(reply['approval'], batch['approval'])
        self.assertEqual(reply['ca_sha256'], batch['devices'][1]['ca_sha256'])
        self.assertEqual(reply['transport'], 'doh')
        self.assertEqual(len(reply['ids']), 3)
        for secret in (self.server.address, self.key, 'acc_', self.url, self.clash, self.unselected):
            self.assertNotIn(secret, json.dumps(reply))
        self.owner(dict(batch, observe=True))
        left, = self.owner(req)['ids']
        self.assertNotIn(left, [self.mihomo, self.key_id])
        self.owner(dict(action='revoke', id=left, confirm=True))
        self.assertEqual(self.owner(req)['ids'], [])
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        self.owner(req, 400)
        self.assertEqual(len(self.server.received), 2)

    def test_pair_changed_after_last_render_never_publishes(self):
        batch = self.batch()
        render = vpn_subscription_dns.render_locked
        original = self.approval.read_bytes()
        denied = []

        def change(*args, **kwargs):
            result = render(*args, **kwargs)
            if args[1].sing_box_version:
                try:
                    self.approval.write_bytes(original + b' ')
                except PermissionError as error:
                    denied.append(error.errno)
                    raise
            return result

        with patch.object(vpn_subscription_dns, 'render_locked', change):
            if os.name == 'nt':
                # Windows pins the file against all writers until publication.
                self.assertEqual(self.owner(dict(batch, observe=True), 409)['code'], 'unavailable')
                self.assertEqual(denied, [errno.EACCES])
                self.assertEqual(self.approval.read_bytes(), original)
            else:
                self.assertEqual(self.owner(dict(batch, observe=True), 400)['code'], 'invalid_lab_profile')
        for url in (self.url, self.clash):
            self.assertNotIn('dns', self.client.get(url).json())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_local_chrome_approves_selected_versions_and_rechecks_the_same_wait(self):
        from playwright.sync_api import expect, sync_playwright
        self.owner(dict(action='revoke', id=self.key_id, confirm=True))
        private = self.owner(dict(self.issue, include_credentials=True, confirm_credentials=True))
        self.key_id, self.url = private['grant']['id'], private['url']
        expected = self.batch()
        expected['devices'][1]['credentials'] = True
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        base = f'http://127.0.0.1:{self.web.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(base + '#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        panel.get_by_role('button', name='Review regional DNS for local subscriptions').click()
        group = panel.get_by_role('group', name='DE · v7 · DoH')
        expect(group).to_contain_text(expected['approval']['binding_sha256'])
        expect(group).to_contain_text(expected['devices'][1]['ca_sha256'])
        expect(group.get_by_role('checkbox')).to_have_count(3)
        apply = group.get_by_role('button', name='Apply DNS to selected subscriptions')
        group.get_by_role('checkbox', name=self.mihomo[-8:]).check()
        other = group.get_by_role('checkbox', name=self.key_id[-8:])
        expect(other).to_have_accessible_name(re.compile('Includes proxy credentials'))
        version = group.get_by_role('textbox', name=self.key_id[-8:])
        expect(apply).to_be_disabled()
        version.fill('1.11.9')
        expect(other).to_be_disabled()
        version.fill('1.12.0')
        other.check()
        version.fill(self.version)
        expect(other).not_to_be_checked()
        expect(apply).to_be_disabled()
        other.check()
        page.once('dialog', lambda dialog: dialog.dismiss())
        apply.click()
        self.assertNotIn('dns', self.client.get(self.url).json())

        def action(name):
            return page.expect_response(lambda r: r.url.endswith(URL) and r.request.post_data_json.get('action') == name)

        page.once('dialog', lambda dialog: dialog.accept())
        with action('subscription-dns-batch') as result:
            apply.click()
        posted = result.value.request.post_data_json
        self.assertCountEqual(posted.pop('devices'), expected.pop('devices'))
        self.assertEqual(posted, dict(expected, observe=True))
        wait = result.value.json()['wait']
        self.assertEqual(self.client.get(self.url, headers={'If-None-Match': '*'}).status_code, 304)
        self.assertIn('dns', self.client.get(self.clash).json())
        self.assertNotIn('dns', self.client.get(self.unselected).json())
        check = group.get_by_role('button', name='Check DNS profile delivery')
        output = group.get_by_role('status')
        with action('wait-profiles') as first:
            check.click()
        self.assertEqual(first.value.request.post_data_json, wait)
        expect(output).to_contain_text('Full files sent to 1 of 2 devices')
        expect(output).to_contain_text('HTTP 304')
        panel.get_by_role('button', name='Review regional DNS for local subscriptions').click()
        expect(panel).to_contain_text('Fewer than two links need this revision')
        profile = self.client.get(self.url).json()
        self.assertIn('dns', profile)
        self.assertEqual(profile['outbounds'][1]['password'], 'local-test-secret')
        with action('wait-profiles') as second:
            check.click()
        self.assertEqual(second.value.request.post_data_json, wait)
        expect(output).to_contain_text('Full files sent to 2 of 2 devices')
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        check.click()
        expect(output).to_contain_text('Full files sent to 0 of 2 devices')
        expect(output).to_contain_text('no longer current')
        for secret in (self.url, self.clash, self.key_id, self.mihomo, wait['dns_batch'], 'local-test-secret', 'workspace.'):
            self.assertNotIn(secret, group.inner_text())
        self.assertFalse(errors)
        self.assertEqual(len(self.server.received), 2)
