"""Desktop readiness through the authenticated API and a pinned local subscription."""
import os
import json
import sys
import unittest

import httpx

from tests.project import test_handoff225 as handoff
from tests.vpn.clients import test_node221 as samples
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_personalclient215 as native
from tests.proxies.own import test_proxyseller as seller


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ProfileWait(unittest.TestCase):
    setUp = handoff.Handoff.setUp
    start = handoff.Handoff.start
    grant = handoff.Handoff.grant
    post = handoff.Handoff.post
    claim = handoff.Handoff.claim
    record = handoff.Handoff.record
    activate = handoff.Handoff.activate
    compose = handoff.Handoff.compose
    counts = handoff.Handoff.counts
    devices = handoff.Handoff.devices

    def test_batch_status_includes_only_new_requests_and_is_scoped_to_selected_grants(self):
        from playwright.sync_api import sync_playwright, expect
        first, url = self.activate()
        second, other = self.activate()
        third, unused = self.activate()
        previous = self.remote.get(url)
        self.assertEqual(previous.status_code, 200)
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        base = str(self.owner.base_url).rstrip('/')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base + '/')
                      else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(base + '/#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        label = 'Check profile updates for selected devices'
        group = panel.get_by_role('group', name=label)
        check = group.get_by_role('button', name=label)
        expect(check).to_be_disabled()
        group.get_by_role('checkbox', name=first[-8:]).check()
        expect(check).to_be_disabled()
        group.get_by_role('checkbox', name=second[-8:]).check()
        expect(check).to_be_enabled()
        self.assertEqual(self.remote.get(url, headers={'If-None-Match':previous.headers['etag']}).status_code, 304)
        self.assertEqual(self.remote.get(other).status_code, 200)
        self.assertEqual(self.remote.get(unused).status_code, 200)
        counts = [self.counts(key) for key in (first, second, third)]
        with page.expect_response(lambda r: r.url.endswith('/api/personal/vpn-preview')
                                  and r.request.post_data_json.get('action') == 'wait-profiles') as pending:
            check.click()
        answer = pending.value.json()
        self.assertEqual({row['id'] for row in answer['devices']}, {first, second})
        output = group.get_by_role('status')
        expect(output).to_contain_text('Full files sent to 1 of 2 devices')
        expect(output).to_contain_text('HTTP 304')
        self.assertNotIn(third[-8:], output.inner_text())
        self.assertEqual([self.counts(key) for key in (first, second, third)], counts)
        self.assertEqual(self.remote.get(url).status_code, 200)
        check.click()
        expect(output).to_contain_text('Full files sent to 2 of 2 devices')
        for private in (first, second, url, other, 'workspace.', 'pwg_'):
            self.assertNotIn(private, group.inner_text())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SellerReview(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_replaced_credentials_do_not_imply_account_removal(self):
        from playwright.sync_api import expect
        rows = [seller.account(seller.record(1)), seller.account(seller.record(1, password='replacement-only'))]
        def reply(request):
            self.assertEqual(request.url.host, 'proxy-seller.com')
            return httpx.Response(200, json=rows.pop(0))
        desk = self.server.app.personal
        desk.sync.transport = httpx.MockTransport(reply)
        panel = self.page.locator('#personal-providers')
        providers = panel.get_by_role('button', name='Providers · Webshare')
        expect(providers).to_contain_text('Proxy-Seller')
        providers.click()
        panel.locator('select:has(option[value=proxyseller])').select_option('proxyseller')
        panel.get_by_label('Proxy-Seller API key', exact=True).fill(seller.KEY)
        self.button(panel, 'Preview list').click()
        self.button(panel, 'Connect and import').click()
        expect(panel).to_contain_text('Managed entries 1')
        old = desk.handle('list', {})['items']
        self.button(panel, 'Refresh Proxy-Seller').click()
        apply = self.button(panel, 'Apply changes')
        expect(apply).to_be_visible()
        expect(panel).to_contain_text('The provider list changed.')
        expect(panel).not_to_contain_text('fewer active entries')
        self.assertEqual(desk.handle('list', {})['items'], old)
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(apply).to_have_count(0)
        self.assertNotEqual(desk.handle('list', {})['items'], old)
        self.assertNotIn('replacement-only', panel.inner_text())
        self.assertFalse(rows)


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class MultipleNodes(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch

    def test_multiple_formats_one_authorized_check_per_unique_node(self):
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        ports = [item['listen_port'] for item in self.peer['inbounds']]
        rows = []
        for item, port in zip(samples._ROWS[:3], ports, strict=True):
            key = 'sni' if item['type'] == 'trojan' else 'servername'
            rows.append(item | {'server': native._HOST, 'port': port, key: 'proxy.test'})
        first, _, last = self.conf.read_text().splitlines()
        self.conf.write_text(first)
        second = self.home / 'more.conf'
        second.write_bytes(samples.document(rows[:2]))
        third = self.home / 'final.conf'
        third.write_text(last)
        for path in (second, third):
            path.chmod(0o600)
            self.args.extend(['--add-conf',str(path)])
        with self.launch(peer, ports):
            plan = self.cli([])
            self.assertEqual(plan['requests'], 3)
            self.assertEqual(plan['rows'][0]['duplicates'], [{'source':2,'source_row':1}])
            self.assertFalse(self.origin.requests)
            result = self.cli(['--confirm-owner','--confirm',plan['confirm']])
        self.assertEqual([r['http_status'] for r in result['rows']], [204]*3)
        self.assertEqual(len(self.origin.requests), 3)
        self.assertEqual([r['source'] for r in result['rows']], [1,2,3])
