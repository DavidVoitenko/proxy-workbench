"""Desktop selection in review order. Only disposable loopback peers receive traffic."""
import os
from pathlib import Path
import re
import socket
import ssl
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_node223 as ordered, test_node_results202 as results, test_nodes201 as nodes
from tests.vpn import test_personalclient215 as native
from tests.vpn.clients import test_quicnodes217 as quic


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Panel(unittest.TestCase):
    request = results.Results.request
    begin = results.Results.begin

    def setUp(self):
        nodes.Commands.setUp(self)
        self.app = SimpleNamespace(data=self.home)
        self.panel = nodes.Commands.attach(self, self.app, None)
        self.connect = self.enterContext(patch.object(socket.socket, 'connect'))

    def preview(self, **changes):
        fields = dict(path=str(self.conf), target='owner.invalid', serve='2,1,3', seconds=60)
        return self.request('preview', **(fields | changes))

    def finished(self):
        if worker := self.panel.job:
            worker.join(5)
            self.assertFalse(worker.is_alive())
        return self.request('status')

    def test_strict_order_only_for_preview_and_one_host(self):
        for rows in ('1', '1,1', '1, 2', '1,2,', '0,2', '2,4', '01,2', '1,2,3,4,5,6,7,8,1', [2, 1], True):
            self.assertFalse(self.preview(serve=rows)['ok'])
        for changes in (dict(seconds=True), dict(seconds=86401), dict(port=34342), dict(batch='invalid')):
            self.assertFalse(self.preview(**changes)['ok'])
        self.assertEqual(self.preview(target='owner.invalid,other.invalid')['code'], 'single_target_required')
        self.conf.write_bytes(nodes._LIST + b'\n' + quic.HY.encode())
        self.assertEqual(self.preview(serve='4,1')['code'], 'quic_last_required')
        review = self.preview(serve='2,1,4')
        self.assertEqual([row['row'] for row in review['rows']], [2, 1, 4])
        self.assertEqual((review['selection'], review['max_tcp_checks'], review['requests'], review['seconds']),
                         ('first_reachable', 2, 1, 60))
        for changes in (dict(confirm=False), dict(confirm=1), dict(confirm=True, serve='1,2')):
            review = self.preview()
            self.assertFalse(self.request('apply', confirmation=review['confirmation'], **changes)['ok'])
            self.assertFalse(self.begin(review)['ok'])
        review = self.preview()
        self.preview(serve='1,2')
        self.assertEqual(self.begin(review)['code'], 'stale_review')
        review = self.preview()
        self.app._host_vpn_generation = 7
        self.assertEqual(self.begin(review)['code'], 'stale_review')
        review = self.preview()
        self.conf.write_bytes(nodes._LIST)
        self.begin(review)
        self.assertEqual(self.finished()['code'], 'review_changed')
        self.connect.assert_not_called()
        self.start.assert_not_called()

    def test_all_eight_rows_in_review_order(self):
        self.conf.write_text('\n'.join(nodes._TROJAN.replace(':443?', f':{8441+i}?') for i in range(8)))
        review = self.preview(serve='8,7,6,5,4,3,2,1')
        self.assertEqual([r['row'] for r in review['rows']], list(range(8, 0, -1)))
        self.assertEqual(review['max_tcp_checks'], 8)
        self.connect.assert_not_called()

    def test_occupied_handoff_port_is_never_published_or_retried(self):
        original = node_port._reserve
        competing = self.enterContext(socket.socket())

        def race(number):
            # The automatic port is reserved first. Claim it in the gap
            # between releasing that reservation and the final bind.
            if number is not None:
                competing.bind((native._HOST, number))
                competing.listen()
            return original(number)

        with patch.object(node_port, '_reserve', side_effect=race):
            started = self.begin(self.preview())
            self.assertEqual(self.finished()['state'], 'error')
        self.assertTrue(competing.getsockname()[1])
        self.assertEqual(self.start.call_count, 1)
        self.assertEqual(self.probe.call_count, 1)
        self.assertEqual(self.connect.call_count, 1)
        status = self.request('status', claim=started['claim'])
        self.assertFalse({'port', 'password', 'active_row'} & status.keys())
        self.assertFalse(self.request('results')['results']['resume'])

    def test_all_down_and_refusal_keep_attempts_without_retry(self):
        self.connect.side_effect = ConnectionRefusedError
        self.begin(self.preview())
        report = self.finished()
        self.assertFalse(report['ok'])
        self.assertEqual(report['skipped'], 0)
        self.assertEqual([r['result'] for r in report['rows']], ['node_unavailable'] * 3)
        self.probe.assert_not_called()
        self.connect.side_effect = [TimeoutError(), None]
        self.probe.return_value = dict(result='target_refused', http_status=429)
        start = self.begin(self.preview())
        report = self.finished()
        self.assertFalse(report['ok'])
        self.assertEqual(report['skipped'], 1)
        self.assertEqual([r['row'] for r in report['untried']], [3])
        self.assertEqual([r['row'] for r in report['rows']], [2, 1])
        self.assertEqual(report['rows'][-1]['http_status'], 429)
        self.assertNotIn('password', self.request('status', claim=start['claim']))
        snapshot = self.request('results')['results']
        self.assertEqual(report['rows'], snapshot['rows'])
        self.assertFalse(snapshot['resume'])
        self.assertEqual(self.probe.call_count, 1)
        self.assertEqual(self.start.call_count, 1)

    def test_network_change_during_head_prevents_application_listener(self):
        def changed(*args):
            self.app._host_vpn_generation = 1
            return dict(result='passed', http_status=204)

        self.probe.side_effect = changed
        self.begin(self.preview())
        self.assertEqual(self.finished()['state'], 'closed')
        self.assertEqual(self.start.call_count, 1)
        self.assertTrue(self.request('results')['results']['stale'])


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING) and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'requires Chrome and pinned Mac cores')
class Desktop(unittest.TestCase):
    setUp = native.NativeClients.setUp
    launch = native.NativeClients.launch
    denied = native.NativeClients.denied

    def test_chrome_review_mixed_clients_reload_and_stop(self):
        import httpx
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        ordered.NativePort.peer_fixture(self)
        PersonalBrowser.setUp(self)
        vpn_distribution.install(self.server.app.data, archive=Path(os.environ[native._ARCHIVE]))
        nodes.Commands.attach(self, self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('site.test')
        panel.locator('select').select_option('ordered')
        order = panel.get_by_label('Row numbers in priority order')
        order.fill('2,1')
        panel.get_by_label('Lifetime in seconds').fill('60')
        button('Review nodes').click()
        expect(panel).to_contain_text('Order 2 → 1')
        start = button('Open one port in node order')
        expect(start).to_be_disabled()
        consent = panel.get_by_label('I manage these')
        consent.check()
        order.fill('1,3,2')
        expect(start).to_be_hidden()
        button('Review nodes').click()
        expect(start).to_be_disabled()
        expect(panel).to_contain_text('Order 1 → 3 → 2 · Up to 3 TCP checks')
        expect(panel).to_contain_text('127.0.0.1 for 60 s')
        self.assertEqual(self.origin.requests, [])
        consent.check()
        start.click()
        status = panel.get_by_role('status')
        expect(status).to_contain_text('Active row 3', timeout=15000)
        rows = panel.locator('tbody tr')
        expect(rows.nth(0)).to_contain_text('TCP unavailable')
        expect(rows.nth(1)).to_contain_text('HTTP 204')
        expect(rows.nth(2)).to_contain_text('Not tried')
        port = int(re.search(r'127\.0\.0\.1:(\d+)', status.inner_text())[1])
        button('Show temporary password').click()
        password = panel.locator('code').inner_text()
        self.assertTrue(password)
        self.assertEqual(self.origin.requests, [('site.test', None)])
        for scheme in ('http', 'socks5'):
            proxy = httpx.Proxy(f'{scheme}://127.0.0.1:{port}', auth=('workbench', password))
            with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                              verify=ssl.create_default_context(cafile=self.roots)) as client:
                self.assertEqual(client.head('https://site.test/').status_code, 204)
        self.denied(port, None)
        self.denied(port, password, host='proxy.test')
        self.assertEqual(self.origin.requests, [('site.test', None)] * 3)
        page.reload()
        expect(status).to_contain_text('Active row 3')
        expect(status).to_contain_text(f'127.0.0.1:{port}')
        expect(order).to_have_value('1,3,2')
        expect(panel.get_by_label('Lifetime in seconds')).to_have_value('60')
        expect(rows.nth(2)).to_contain_text('Not tried')
        expect(button('Show temporary password')).to_be_hidden()
        for marker in (password, nodes._USER, nodes._KEY, 'proxy.test'):
            self.assertNotIn(marker, page.content())
        button('Close port').click()
        expect(status).to_contain_text('The port is closed.')
        with self.assertRaises(OSError):
            socket.create_connection((native._HOST, port), timeout=1).close()
