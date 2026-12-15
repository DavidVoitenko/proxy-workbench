"""Opt-in Chrome check with a real group listener and a loopback-only echo upstream."""
import os
import socketserver
import threading
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit

from tests import test_gateway_live_connections as live
from tests import test_personal_browser as browser
from tests.gateway_support import write_export
from tests.test_group_ports import free_port


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class GatewayConnectionsBrowser(unittest.TestCase):
    # Reuse the guarded GUI, temporary data directory and disposable Chrome context.
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)
    request = live.LiveConnections.request
    tunnel = live.LiveConnections.tunnel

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

        panel.get_by_role('checkbox', name='Refresh every 5 seconds').check()
        page.locator('button.nav[data-tab=sources]').click()
        expect(rows).to_have_count(0)
        self.assertNotIn('two.test.invalid', panel.inner_html())
        gateway.click()
        expect(show).to_be_visible()
        self.assertEqual(len(calls), 5)

        expect(groups.locator('tbody')).not_to_contain_text('0 · No matches')
        write_export(self.home, [], generation='.generation-bbbbbbbb')
        warning = groups.get_by_role('status').filter(has_text='Running groups with no available proxies')
        expect(warning).to_contain_text(f'Lab ({port})', timeout=10000)
        expect(groups.locator('tbody')).to_contain_text('0 · No matches')
        self.assertEqual(len(calls), 5)
        self.button(groups, f'Stop port · Lab · {port}').click()
        expect(warning).to_have_count(0)
