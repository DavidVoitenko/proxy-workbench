"""Selective follow-up from a DNS receipt, with real local HTTP writes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from tests.sites.regions import test_dns232 as fixture
from tests.vpn.test_vpn_preview import URL


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class RemainingDNS(unittest.TestCase):
    free_port = staticmethod(fixture.DNSReceipts.free_port)
    answers = staticmethod(fixture.DNSReceipts.answers)
    post = fixture.DNSReceipts.post
    approved = fixture.DNSReceipts.approved
    owner = fixture.DNSReceipts.owner
    apply = fixture.DNSReceipts.apply
    select_dns = fixture.DNSReceipts.select_dns
    request = fixture.DNSReceipts.request
    serve = fixture.DNSReceipts.serve
    batch = fixture.DNSReceipts.batch
    prepare = fixture.DNSReceipts.prepare
    forget = fixture.DNSReceipts.forget

    def setUp(self):
        fixture.DNSReceipts.setUp(self)
        self.batch7 = self.batch()
        self.wait = self.owner(dict(self.batch7, observe=True))['wait']
        self.read = dict(self.view, action='subscription-dns-remaining', dns_batch=self.wait['dns_batch'])

    def test_current_group_only_and_no_writes_or_password_reads(self):
        self.assertEqual(self.web.client.post(URL, json=self.read, headers={'X-Workbench-Token': ''}).status_code, 403)
        for extra in (dict(dns_batch=None), dict(dns_batch='é' * 64), dict(devices=self.wait['devices'][:1]),
                      dict(timeout=0), dict(dns_revision=7), dict(confirm=True)):
            self.assertEqual(self.owner(dict(self.read, **extra), 400)['code'], 'invalid_request')
        for key in ('dns_batch', 'delivery_revision'):
            self.owner({k: v for k, v in self.read.items() if k != key}, 400)
        self.owner(dict(self.read, delivery_revision='stale'), 409)
        with self.subs._lock:
            self.assertEqual(self.owner(self.read, 409)['code'], 'busy')
        self.assertEqual(self.owner(dict(self.read, dns_batch='0' * 64), 400)['code'], 'plan_changed')
        self.assertIn('dns', self.client.get(self.clash).json())
        for url in (self.url, self.clash):
            self.assertEqual(self.client.get(url, headers={'If-None-Match': '*'}).status_code, 304)
        self.assertNotIn('dns', self.client.get(self.unselected).json())
        before = self.owner(self.wait)
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError), \
                patch.object(self.subs._store, 'authorize', side_effect=AssertionError):
            for _ in range(2):
                report = self.owner(self.read)
                self.assertEqual(report, dict(dns_revision=7, counts=dict(total=2, full=1, excluded={}),
                                              devices=[dict(id=self.key_id, format='sing-box',
                                                            result='not_modified', next='refresh')]))
            self.assertEqual(self.owner(self.wait), before)
        for secret in (self.wait['dns_batch'], self.mihomo, self.url, self.clash, self.unselected,
                       self.server.address, self.key, 'local-test-secret', 'acc_', 'pwg_'):
            self.assertNotIn(secret, json.dumps(report))
        self.assertIn('dns', self.client.get(self.url).json())
        self.assertEqual(self.owner(self.read), dict(dns_revision=7, counts=dict(total=2, full=2, excluded={}),
                                                      devices=[]))
        self.owner(self.forget(self.wait))
        self.assertEqual(self.owner(self.read, 400)['code'], 'plan_changed')
        self.assertEqual(len(self.server.received), 2)

    def test_inflight_refused_interrupted_and_revoked(self):
        started, resume = Event(), Event()
        original = self.subs._device_traffic

        def pause(key):
            started.set()
            resume.wait(5)
            return original(key)

        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.client.get, self.clash)
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.owner(self.read)['devices'], [
                    dict(id=self.mihomo, format='clash', result='started', next='wait'),
                    dict(id=self.key_id, format='sing-box', result='waiting', next='refresh')])
            finally:
                resume.set()
            self.assertIn('dns', pending.result(timeout=3).json())
        self.owner(dict(action='revoke', id=self.mihomo, confirm=True))
        with patch.object(self.subs, '_limited', return_value=True):
            self.assertEqual(self.client.get(self.url).status_code, 429)
        self.assertEqual(self.owner(self.read)['devices'], [
            dict(id=self.key_id, format='sing-box', result='refused', next='review')])
        handler = self.subs._server.RequestHandlerClass
        reply = handler._reply

        def truncate(request, status, body=b'', *args, **kwargs):
            write = request.wfile.write
            with patch.object(request.wfile, 'write', lambda data: write(data[:4] if data == body else data)):
                return reply(request, status, body, *args, **kwargs)

        with patch.object(handler, '_reply', truncate), self.assertRaises(httpx.RemoteProtocolError):
            self.client.get(self.url)
        report = self.owner(self.read)
        self.assertEqual(report['counts'], dict(total=2, full=0, excluded=dict(revoked=1)))
        self.assertEqual(report['devices'], [
            dict(id=self.key_id, format='sing-box', result='write_failed', next='refresh')])
        with patch.object(self.subs._store, '_now', return_value=self.subs._store._now() + 901):
            report = self.owner(self.read)
            self.assertEqual(report['devices'], [])
            self.assertEqual(report['counts'], dict(total=2, full=0, excluded=dict(expired=1, revoked=1)))

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_replacement_and_interruption_cannot_retarget_the_query(self):
        self.assertIn('dns', self.client.get(self.url).json())
        self.prepare(8, 'dot', previous_revision=7,
                     previous_binding_sha256=self.batch7['approval']['binding_sha256'])
        wait = self.owner(dict(self.batch(), observe=True))['wait']
        self.assertEqual(self.owner(self.read), dict(dns_revision=7, devices=[],
                                                      counts=dict(total=2, full=0, excluded=dict(superseded=2))))
        current = dict(self.read, dns_batch=wait['dns_batch'])
        self.assertEqual([d['id'] for d in self.owner(current)['devices']], [self.mihomo, self.key_id])
        self.desktop.delivery.interrupt('network', self.desktop.close)
        self.owner(current, 409)
        revision = self.owner(dict(action='status'))['delivery']['revision']
        self.assertEqual(self.owner(dict(current, delivery_revision=revision), 400)['code'], 'plan_changed')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_only_remaining_after_reload_and_later_completion(self):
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
        group = panel.get_by_role('group', name='DE · v7 · DoH')
        remaining = group.get_by_role('button', name='Review unfinished rows')
        output = group.get_by_role('status')

        def reopen():
            panel.get_by_role('button', name='VPN setup', exact=True).click()
            panel.get_by_role('button', name='View DNS delivery receipts').click()
            remaining.click()

        reopen()
        expect(output).to_contain_text('Full files sent to 0 of 2 devices')
        expect(output).to_contain_text(self.mihomo[-8:])
        self.assertIn('dns', self.client.get(self.clash).json())
        self.assertEqual(self.client.get(self.url, headers={'If-None-Match': '*'}).status_code, 304)
        page.reload()
        reopen()
        expect(output).to_contain_text('Full files sent to 1 of 2 devices')
        expect(output).to_contain_text('HTTP 304')
        expect(output).to_contain_text('Refresh the subscription in the app')
        expect(output).to_contain_text(self.key_id[-8:])
        expect(group).not_to_contain_text(self.mihomo[-8:])
        storage = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        for secret in (self.wait['dns_batch'], self.mihomo, self.key_id, self.url, self.clash, 'local-test-secret'):
            self.assertNotIn(secret, group.inner_html() + storage)
        self.assertIn('dns', self.client.get(self.url).json())
        remaining.click()
        expect(output).to_contain_text('Full files sent to 2 of 2 devices')
        expect(group).not_to_contain_text(self.key_id[-8:])
        self.owner(dict(action='revoke', id=self.mihomo, confirm=True))
        (self.folder / 'lab-ca.pem').write_bytes(b'changed')
        remaining.click()
        expect(output).to_contain_text('Revoked')
        expect(output).to_contain_text('no longer current')
        expect(output).not_to_contain_text('Refresh the subscription in the app')
        self.owner(self.forget(self.wait))
        remaining.click()
        expect(output).to_contain_text('Could not verify delivery')
        self.assertEqual([r for r in actions if r.get('action') == self.read['action']], [self.read] * 5)
        self.assertFalse(any(r.get('action') in ('wait-profiles', 'subscription-dns-batch') for r in actions))
        self.assertFalse(errors)
