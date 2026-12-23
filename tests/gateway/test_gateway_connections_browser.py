"""Opt-in Chrome check with a real group listener and a loopback-only echo upstream."""
import os
import socketserver
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from tests.gateway import test_gateway_live_connections as live
from tests.proxies.checks import test_personal_browser as browser
from tests.support.gateway_support import write_export
from tests.gateway.test_group_ports import free_port


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GatewayConnectionsBrowser(unittest.TestCase):
    # Reuse the guarded GUI, temporary data directory and disposable Chrome context.
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)
    request = live.LiveConnections.request
    tunnel = live.LiveConnections.tunnel

    def test_paused_addresses_are_visible_for_the_public_and_group_listeners(self):
        import time
        from playwright.sync_api import expect
        from proxy_workbench.base.storage import db
        from tests.gateway import test_gateway_quarantine as evidence

        self.path = self.home / db.DB_FILENAME
        self.sequence = 0
        self.now = time.time()
        evidence.GatewayQuarantine.database(self)
        evidence.GatewayQuarantine.publish(self, evidence.A)
        evidence.GatewayQuarantine.save(self, evidence.A)
        client = self.server.client
        self.server.app.gateway_bind = {'host':'127.0.0.1', 'port':0}
        self.server.app.gateway_token = 'synthetic-only'
        client.post('/api/gateway/start', json={}).raise_for_status()
        port = free_port()
        client.post('/api/group-ports', json=dict(action='save',name='Test',port=port)).raise_for_status()
        self.page.locator('button.nav[data-tab=gateway]').click()
        groups = self.page.locator('#group-ports')
        expect(self.button(groups, f'Start port · Test · {port}')).to_be_visible()
        stats = self.page.locator('#gateway-stats')
        for area in (groups, stats):
            expect(area).to_contain_text('Proxies paused after repeated failures 1')
            expect(area).not_to_contain_text('private-quarantine-canary')
        # A confirmed success takes effect on the next history refresh.
        self.now = time.time()
        evidence.GatewayQuarantine.save(self, evidence.A, (1,), evidence.PASS)
        expect(stats).to_contain_text('1 in rotation', timeout=20000)
        expect(stats).not_to_contain_text('Proxies paused')
        self.button(groups, 'Refresh').click()
        expect(groups).not_to_contain_text('Proxies paused')
        self.button(groups, f'Start port · Test · {port}').click()
        expect(self.button(groups, f'Stop port · Test · {port}')).to_be_visible()

    def test_group_connections_are_opt_in_selectively_closed_and_cleared_on_leave(self):
        from playwright.sync_api import expect

        sink = self.enterContext(socketserver.ThreadingTCPServer((live.HOST, 0), live.Sink))
        worker = threading.Thread(target=sink.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(sink.shutdown)
        upstream = f'http://{live.HOST}:{sink.server_address[1]}'
        write_export(self.home, [upstream])
        port = free_port()
        client = self.server.client
        created = client.post('/api/group-ports', json=dict(action='save', name='Lab', port=port))
        created.raise_for_status()
        group = created.json()['groups'][0]['id']
        rules = [dict(match=pattern, action='allow') for pattern in ('one.test.invalid', '*.test.invalid')]
        client.post('/api/group-ports', json=dict(action='policy-set', id=group,
                                                 policy=dict(schema=1, rules=rules))).raise_for_status()

        calls = []

        def observe(request):
            if urlsplit(request.url).path == '/api/gateway/connections':
                body = request.post_data_json or {}
                calls.append((request.method, body.get('action'), body.get('gateway')))

        page = self.page
        page.on('request', observe)
        self.assertFalse(any(urlsplit(r.url).path == '/api/gateway/connections' for r in page.requests()))
        gateway = page.locator('button.nav[data-tab=gateway]')
        gateway.click()
        groups = page.locator('#group-ports')
        self.button(groups, f'Start port · Lab · {port}').click()
        expect(self.button(groups, f'Stop port · Lab · {port}')).to_be_visible()
        panel = page.locator('#gateway-connections')
        show = self.button(panel, 'Show connections')
        expect(show).to_be_visible()
        self.assertEqual(calls, [])

        listener = SimpleNamespace(port=port)
        first, first_reader = self.tunnel(listener, 'one.test.invalid:443')
        other, second_reader = self.tunnel(listener, 'two.test.invalid:8443')
        show.click()
        panel.locator('select').select_option(label=f'Lab · {port}')
        rows = panel.locator('tbody tr')
        expect(rows).to_have_count(2)
        one = rows.filter(has_text='one.test.invalid:443')
        two = rows.filter(has_text='two.test.invalid:8443')
        expect(one).to_contain_text('Exact match')
        expect(two).to_contain_text('Domain suffix')
        for row in (one, two):
            expect(row).to_contain_text(upstream)
        self.assertEqual(calls, [('POST', 'groups', None), ('POST', 'list', 'pool'), ('POST', 'list', 'group')])

        close = self.button(panel, 'Close connection · one.test.invalid:443')
        page.once('dialog', lambda dialog: dialog.dismiss())
        close.click()
        first.sendall(b'stay')
        self.assertEqual(first_reader.read(4), b'stay')
        self.assertEqual(len(calls), 3)
        page.once('dialog', lambda dialog: dialog.accept())
        close.click()
        expect(panel.get_by_role('status')).to_contain_text('Connection closed.')
        expect(rows).to_have_count(1)
        expect(two).to_be_visible()
        self.assertEqual(first_reader.read(), b'')
        other.sendall(b'survived')
        self.assertEqual(second_reader.read(8), b'survived')
        self.assertEqual(calls[3:], [('POST', 'close', 'group'), ('POST', 'list', 'group')])

        apps = panel.get_by_role('checkbox', name='Show local client apps')
        expect(apps).not_to_be_checked()
        expected = other.getsockname(), other.getpeername()
        with patch('proxy_workbench.gateway.local_client_app.resolve_clients', return_value={expected: 'LocalTest'}) as read:
            apps.check()
            expect(two).to_contain_text('LocalTest')
            read.assert_called_once_with([expected])
            self.assertEqual(calls[-1], ('POST', 'applications', 'group'))
            apps.uncheck()
            expect(rows).to_have_count(1)
            expect(two).not_to_contain_text('LocalTest')
            read.assert_called_once()
            self.assertEqual(calls[-1], ('POST', 'list', 'group'))
        panel.get_by_role('checkbox', name='Refresh every 5 seconds').check()
        page.locator('button.nav[data-tab=sources]').click()
        expect(rows).to_have_count(0)
        self.assertNotIn('two.test.invalid', panel.inner_html())
        gateway.click()
        expect(show).to_be_visible()
        self.assertEqual(len(calls), 7)

        expect(groups.locator('tbody')).not_to_contain_text('0 · No matches')
        write_export(self.home, [], generation='.generation-bbbbbbbb')
        warning = groups.get_by_role('status').filter(has_text='Running groups with no available proxies')
        expect(warning).to_contain_text(f'Lab ({port})', timeout=10000)
        expect(groups.locator('tbody')).to_contain_text('0 · No matches')
        self.assertEqual(len(calls), 7)
        self.button(groups, f'Stop port · Lab · {port}').click()
        expect(warning).to_have_count(0)
