"""Recover exact local DNS delivery checkpoints from the unlocked Desktop listener."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.sites.regions import presets as region_presets
from tests.sites.regions import test_dns230 as fixture
from tests.vpn.test_vpn_preview import URL


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class DNSReceipts(unittest.TestCase):
    free_port = staticmethod(fixture.DNSDelivery.free_port)
    answers = staticmethod(fixture.DNSDelivery.answers)
    post = fixture.DNSDelivery.post
    approved = fixture.DNSDelivery.approved
    owner = fixture.DNSDelivery.owner
    apply = fixture.DNSDelivery.apply
    select_dns = fixture.DNSDelivery.select_dns
    request = fixture.DNSDelivery.request
    serve = fixture.DNSDelivery.serve
    batch = fixture.DNSDelivery.batch

    def prepare(self, revision, transport, **previous):
        fixture.DNSDelivery.prepare(self, revision, 'doh' if revision == 7 else transport, **previous)

    def setUp(self):
        fixture.DNSDelivery.setUp(self)
        self.view = dict(action='subscription-dns-receipts', delivery_revision=self.issue['delivery_revision'])

    def forget(self, wait):
        return dict(self.view, action='subscription-dns-forget', dns_batch=wait['dns_batch'], confirm=True)

    def test_exact_owner_only_recovery_without_profile_or_password_access(self):
        batch = self.batch()
        self.assertEqual(self.owner(self.view), dict(receipts=[]))
        self.client.get(self.url)
        batch['devices'].reverse()
        response = self.owner(dict(batch, observe=True))
        wait = response['wait']
        self.assertIn('dns', self.client.get(self.url).json())
        for body in (self.view, self.forget(wait)):
            self.assertEqual(self.web.client.post(URL, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
            self.owner(dict(body, delivery_revision='old'), 409)
            self.owner(dict(body, devices=wait['devices']), 400)
            self.owner({k: v for k, v in body.items() if k != 'delivery_revision'}, 400)
        for change in (dict(confirm=1), dict(dns_batch=None), dict(dns_batch='é' * 64), dict(dns_batch='0' * 64)):
            self.owner(dict(self.forget(wait), **change), 400)
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError), \
                patch.object(self.subs._store, 'authorize', side_effect=AssertionError):
            receipt, = self.owner(self.view)['receipts']
            self.assertEqual(receipt, dict(wait=wait, country='DE', transport='doh'))
            fetched = self.subs.dns_receipts()['receipts'][0]['wait']
            fetched['devices'][0]['after'] = 0
            self.assertEqual(self.owner(self.view)['receipts'][0]['wait'], wait)
            report = self.owner(dict(receipt['wait'], timeout=0))
            self.assertEqual(report['counts']['full'], 1)
            self.assertEqual(report['devices'][0]['full']['number'], 2)
        self.assertNotIn(wait['dns_batch'], json.dumps(self.owner(dict(action='status'))))
        for secret in (self.server.address, self.key, self.url, self.clash, self.unselected,
                       'local-test-secret', 'acc_', 'pwg_', batch['approval']['binding_sha256']):
            self.assertNotIn(secret, json.dumps(receipt))
        self.assertEqual(len(self.server.received), 2)

    def test_forget_invalidates_outstanding_wait_but_keeps_dns_and_original_links(self):
        wait = self.owner(dict(self.batch(), observe=True))['wait']
        ready = Event()
        read = self.subs._profile_batch

        def observed(*args):
            rows = read(*args)
            ready.set()
            return rows

        with patch.object(self.subs, '_profile_batch', observed), ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.owner, wait, 400)
            self.assertTrue(ready.wait(2))
            self.assertEqual(self.owner(self.forget(wait)), dict(forgotten=True))
            self.assertEqual(pending.result(timeout=2)['code'], 'plan_changed')
        self.assertEqual(self.owner(self.view), dict(receipts=[]))
        self.owner(self.forget(wait), 400)
        self.owner(wait, 400)
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())

    def test_no_observation_on_failure_or_without_opt_in(self):
        batch = self.batch()
        self.owner(dict(batch, observe=True, confirm=False), 400)
        self.assertNotIn('wait', self.owner(batch))
        self.assertEqual(self.owner(self.view), dict(receipts=[]))

    def test_loss_of_publication_binding_revocation_and_listener_change(self):
        wait = self.owner(dict(self.batch(), observe=True))['wait']
        for url in (self.clash, self.url):
            self.assertIn('dns', self.client.get(url).json())
        self.assertEqual(self.owner(wait)['counts']['full'], 2)
        with patch.object(region_presets, '_clock', return_value=self.now + 601):
            self.assertEqual(self.owner(self.owner(self.view)['receipts'][0]['wait'])['counts']['full'], 0)
        self.owner(dict(action='revoke', id=self.key_id, confirm=True))
        self.owner(dict(action='revoke', id=self.mihomo, confirm=True))
        self.assertEqual(self.owner(self.owner(self.view)['receipts'][0]['wait'])['counts']['by_result'],
                         dict(revoked=2))
        self.desktop.delivery.interrupt('network', self.desktop.close)
        self.owner(self.view, 409)
        revision = self.owner(dict(action='status'))['delivery']['revision']
        self.assertEqual(self.owner(dict(self.view, delivery_revision=revision)), dict(receipts=[]))
        self.assertFalse(self.subs._dns_receipts)
        self.owner(wait, 400)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_new_publication_and_delayed_forget_are_scoped_to_one_group(self):
        batch = self.batch()
        old = self.owner(dict(batch, observe=True))['wait']
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
        self.prepare(8, 'dot', previous_revision=7, previous_binding_sha256=batch['approval']['binding_sha256'])
        new = self.owner(dict(self.batch(), observe=True))['wait']
        self.assertEqual([row['wait'] for row in self.owner(self.view)['receipts']], [new, old])
        self.assertEqual(self.owner(old)['counts']['by_result'], dict(superseded=2))
        self.assertEqual(self.owner(dict(new, timeout=0))['counts']['pending'], 2)
        self.owner(self.forget(old))
        self.assertEqual([row['wait'] for row in self.owner(self.view)['receipts']], [new])
        self.owner(self.forget(old), 400)
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
        self.assertEqual(self.owner(new)['counts']['full'], 2)
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        self.assertEqual(self.owner(self.owner(self.view)['receipts'][0]['wait'])['counts']['by_result'],
                         dict(superseded=2))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_refresh_reopen_recover_and_forget_without_republishing(self):
        from playwright.sync_api import expect, sync_playwright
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
        errors, actions = [], []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.on('request', lambda req: actions.append(req.post_data_json) if req.url.endswith(URL) else None)
        page.goto(base + '#sources')
        panel = page.locator('#vpn-preview')
        setup = panel.get_by_role('button', name='VPN setup', exact=True)
        view = panel.get_by_role('button', name='View DNS delivery receipts')
        group = panel.get_by_role('group', name='DE · v7 · DoH')
        check = group.get_by_role('button', name='Check DNS profile delivery')
        output = group.get_by_role('status')
        setup.click()
        view.click()
        expect(panel).to_contain_text('No DNS delivery receipts')
        # An approval from another window while this panel is already open.
        batch = self.batch()
        wait = self.owner(dict(batch, observe=True))['wait']
        view.click()
        expect(check).to_be_visible()
        panel.locator('.card-title').get_by_role('button', name='Close', exact=True).click()
        self.assertEqual(self.client.get(self.url, headers={'If-None-Match': '*'}).status_code, 304)
        handler = self.subs._server.RequestHandlerClass
        reply = handler._reply

        def truncate(request, status, body=b'', *args, **kwargs):
            write = request.wfile.write
            with patch.object(request.wfile, 'write', lambda data: write(data[:4] if data == body else data)):
                return reply(request, status, body, *args, **kwargs)

        with patch.object(handler, '_reply', truncate), self.assertRaises(httpx.RemoteProtocolError):
            self.client.get(self.clash)
        setup.click()
        view.click()
        check.click()
        expect(output).to_contain_text('Full files sent to 0 of 2 devices')
        expect(output).to_contain_text('HTTP 304')
        page.reload()
        for url in (self.url, self.clash):
            self.assertIn('dns', self.client.get(url).json())
        setup.click()
        expect(view).to_be_visible()
        expect(check).to_have_count(0)
        view.click()
        check.click()
        expect(output).to_contain_text('Full files sent to 2 of 2 devices')
        self.assertEqual([r for r in actions if r.get('action') == 'wait-profiles'], [wait, wait])
        self.assertFalse(any(r.get('action') == 'subscription-dns-batch' for r in actions))
        storage = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        for secret in (wait['dns_batch'], self.mihomo, self.key_id, self.url, self.clash, 'local-test-secret'):
            self.assertNotIn(secret, group.inner_html() + storage)
        forget = group.get_by_role('button', name='Forget this receipt')
        page.once('dialog', lambda dialog: dialog.dismiss())
        forget.click()
        expect(output).to_contain_text('Full files sent to 2 of 2 devices')
        if sys.platform == 'darwin' or sys.platform.startswith('linux'):
            self.prepare(8, 'dot', previous_revision=7, previous_binding_sha256=batch['approval']['binding_sha256'])
            new = self.owner(dict(self.batch(), observe=True))['wait']
            check.click()
            expect(output).to_contain_text('Full files sent to 0 of 2 devices')
            expect(output).to_contain_text('no longer current')
            view.click()
            current = panel.get_by_role('group', name='DE · v8 · DoT')
            expect(current).to_be_visible()
            page.once('dialog', lambda dialog: dialog.accept())
            forget.click()
            expect(group).to_have_count(0)
            self.assertEqual(self.owner(self.view)['receipts'][0]['wait'], new)
            for url in (self.url, self.clash):
                self.assertIn('dns', self.client.get(url).json())
            current.get_by_role('button', name='Check DNS profile delivery').click()
            expect(current.get_by_role('status')).to_contain_text('Full files sent to 2 of 2 devices')
            forget = current.get_by_role('button', name='Forget this receipt')
        page.once('dialog', lambda dialog: dialog.accept())
        forget.click()
        expect(forget).to_have_count(0)
        expect(panel).to_contain_text('Receipt forgotten')
        view.click()
        expect(panel).to_contain_text('No DNS delivery receipts')
        self.assertEqual(len(self.server.received), 2)
        self.assertFalse(errors)
