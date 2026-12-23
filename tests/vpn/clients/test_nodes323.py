"""Desktop personal node selection. Synthetic checks or an isolated loopback fixture only."""
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_checkpoint245 as checkpoint, test_mixpanel236 as mixed, test_node230 as files
from tests.vpn.clients import test_nodes201 as nodes, test_nodes242 as services
from tests.vpn import test_personalclient215 as native


@unittest.skipUnless(services._POSIX, 'ordinary POSIX login')
class Local(unittest.TestCase):
    setUp = files.Exports.setUp
    attach = files.Exports.attach
    request = files.Exports.request
    begin = files.Exports.begin
    finish = files.Exports.finish

    def test_multiple_files_one_service_only_passed_rows_can_check_the_port(self):
        passed = self.probe.return_value
        self.probe.side_effect = [dict(result='timeout'), passed, passed]
        self.finish(self.request('preview', **self.spec))
        self.probe.side_effect = None
        batch = self.request('results')['results']['batch']
        spec = dict(self.spec, batch=batch, serve=3, verify_port=True)
        for option in (False, 1, 'other.invalid', [], None):
            self.assertFalse(self.request('from_row', **dict(spec, verify_port=option))['ok'])
        for changes in (dict(serve=1), dict(serve=0), dict(serve='3,2'), dict(target='other.invalid'),
                        dict(add_conf=self.spec['add_conf'][::-1])):
            self.assertFalse(self.request('from_row', **(spec | changes))['ok'])
        self.assertFalse(self.request('preview', **self.spec, verify_port=True)['ok'])
        self.assertFalse(self.request('resume', **spec)['ok'])
        review = self.request('from_row', **spec)
        self.assertEqual((review['requests'], review['selected_check']['source'], review['seconds']), (2, 2, 60))
        self.assertEqual(self.probe.call_count, 3)
        active = self.begin(review)
        for _ in range(100):
            if self.request('status')['state'] != 'checking':
                break
            time.sleep(.02)
        live = self.request('status', claim=active['claim'])
        self.assertEqual((live['active_row'], live['port_check']['http_status']), (3, 204))
        self.assertEqual(self.probe.call_count, 5)
        preflight, actual = self.probe.call_args_list[-2:]
        self.assertNotEqual(preflight.args[1], actual.args[1])
        self.assertNotEqual(preflight.args[2], actual.args[2])
        self.assertEqual(actual.args[:2], ('owner.invalid', live['port']))
        self.assertTrue(actual.args[2] == live['password'])
        self.assertNotIn('password', self.request('status', claim=active['claim']))
        self.request('stop', session=live['session'])
        if worker := self.panel.job:
            worker.join(4)
        self.assertFalse(self.request('results')['results']['can_select'])
        self.assertFalse(self.request('from_row', **spec)['ok'])

    def test_changed_rules_during_port_check_prevent_handoff(self):
        self.finish(self.request('preview', **self.spec))
        batch = self.request('results')['results']['batch']
        spec = dict(self.spec, batch=batch, serve=2, verify_port=True)

        def change(*args):
            if self.probe.call_count == 5:
                (self.home / 'denylist.txt').write_text('https://owner.invalid:443\n')
            return self.probe.return_value

        self.probe.side_effect = change
        answer = self.finish(self.request('from_row', **spec))
        self.assertEqual(answer['code'], 'local_policy')
        self.assertEqual(self.probe.call_count, 5)
        self.assertNotIn('password', answer)
        self.assertNotIn('port', answer)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_order_views_are_consistent_and_do_not_renumber_or_recheck(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')
        panel.get_by_label('Your HTTPS hostname').fill(services._TARGET)
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Additional .conf files').fill('\n'.join(self.spec['add_conf']))
        panel.get_by_role('button', name='Review nodes').click()
        # Row 2 fails. Row 1 has the shortest first check but the slowest total.
        passed = self.probe.return_value
        self.probe.side_effect = [dict(passed, elapsed_ms=1), dict(passed, elapsed_ms=30),
                                  dict(result='timeout'), passed, passed]
        panel.get_by_label('I control the selected nodes').check()
        panel.get_by_role('button', name='Check all nodes').click()
        positions = panel.locator('tbody tr td:first-child')
        expect(positions).to_have_text(['1', '2', '3'])
        panel.get_by_label('Show passed rows first').check()
        expect(positions).to_have_text(['3', '1', '2'])
        expect(panel.locator('tbody tr').last.get_by_role('button')).to_have_count(0)
        page.locator('.nav[data-tab="results"]').click()
        page.locator('#show-personal-nodes').check()
        rows = page.locator('#personal-node-rows tr')
        expect(rows.locator('[data-col=col-num]')).to_have_text(['3', '1', '2'])
        expect(rows.first).to_contain_text('File 2, row 1')
        expect(rows.nth(1)).to_contain_text('Also in File 2, row 2, File 3, row 1')
        page.get_by_role('checkbox', name='Check the application port').check()
        rows.first.get_by_role('button', name='Review this node in Gateway').click()
        expect(panel).to_contain_text('Recheck passed row 3')
        expect(panel).to_contain_text('Up to 3 HTTPS requests')
        expect(panel).to_contain_text('one more HTTPS HEAD / to site.test')
        expect(panel.get_by_role('button', name='Check and open a port for row 3')).to_be_disabled()
        self.assertEqual(self.probe.call_count, 5)


@unittest.skipUnless(services._POSIX, 'ordinary POSIX login')
class Mixed(unittest.TestCase):
    setUp = mixed.MixedPanel.setUp
    prepare = mixed.MixedPanel.prepare
    attach = mixed.MixedPanel.attach
    download = mixed.MixedPanel.download
    request = mixed.MixedPanel.request
    plan = mixed.MixedPanel.plan
    approve = mixed.MixedPanel.approve
    finish = mixed.MixedPanel.finish
    check = mixed.MixedPanel.check
    review = mixed.MixedPanel.review
    restart = checkpoint.Local.restart

    def test_restored_selection_refused_through_application_port_no_password_or_replay(self):
        self.spec['target'] = services._TARGET
        saved = self.check(self.review(checkpoint='office'))
        self.restart()
        self.approve(self.plan(resume='office'))
        self.finish()
        self.assertEqual(self.request('status')['state'], 'restored')
        restored = self.request('results')['results']
        self.assertNotEqual(saved['batch'], restored['batch'])
        self.assertEqual(restored['rows'], [{k: v for k, v in row.items() if k != 'checked_at'}
                                           for row in saved['rows']])
        self.assertEqual(self.probe.call_count, 6)
        self.assertEqual(self.get.call_count, 6)
        selection = dict(batch=restored['batch'], serve='2', verify_port=True)
        plan = self.review('from_row', **selection)
        self.assertEqual((plan['verify_port'], plan['requests'], plan['selected_check']['row']), (True, 3, 2))
        self.assertEqual(self.probe.call_count, 6)
        self.probe.side_effect = [self.probe.return_value, self.probe.return_value,
                                  dict(result='target_refused', http_status=429)]
        start = self.approve(plan, 'subscription_open')
        self.finish()
        status = self.request('status', claim=start['claim'])
        self.assertFalse(status['ok'])
        self.assertEqual(status['port_check']['http_status'], 429)
        self.assertFalse({'password', 'port'} & status.keys())
        self.assertFalse(self.request('results')['results']['can_select'])
        self.assertFalse(self.approve(plan, 'subscription_open')['ok'])
        self.assertFalse(self.plan('from_row', **selection)['ok'])
        self.restart()
        self.assertEqual(self.plan(resume='office')['code'], 'confirmation_used')
        self.assertEqual(self.get.call_count, 10)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], services._NAMES * 4 + ['site.test'])


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING) and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'opt-in local Chrome, pinned Mihomo and sing-box on Mac')
class Loopback(unittest.TestCase):
    setUp = services.Loopback.setUp

    def test_mixed_restart_then_application_port_through_the_verified_remote_row(self):
        import httpx
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        self.publisher.answers = [(200, self.bodies[0])] * 7
        PersonalBrowser.setUp(self)
        app = self.server.app
        vpn_distribution.install(app.data, archive=Path(os.environ[native._ARCHIVE]))
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        area = page.locator('#node-port')
        status = area.get_by_role('status')
        fetch, check = 'Fetch list for review', 'Fetch again and check nodes'

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        def approve(name):
            step = button(name)
            expect(step).to_be_disabled(timeout=15000)
            area.get_by_role('checkbox', name='I manage').check()
            step.click()

        def start():
            panel = nodes.Commands.attach(self, app, self.server.server)
            page.reload()
            area.locator('select').select_option('mixed_check')
            area.get_by_label('Your HTTPS hostname').fill(services._TARGET)
            area.get_by_label('Full path to your private').fill(str(self.conf))
            button('Add subscription').click()
            area.get_by_label('Full path to your private').nth(1).fill(str(self.url))
            area.get_by_label('File 2 · Subscription · Subscription hostname').fill(services.feed._HOST)
            area.get_by_label('File 2 · Subscription · Expected SHA-256').fill(self.options[-1])
            area.get_by_label('Check name (optional)').fill('morning')
            return panel

        panel = start()
        button('Review and save progress').click()
        approve(fetch)
        expect(area).to_contain_text('Also in File 2, row 1')
        inside, release = threading.Event(), threading.Event()
        probe = node_port._probe

        def pause(*args):
            result = probe(*args)
            inside.set()
            release.wait(15)
            return result

        with patch.object(node_port, '_probe', side_effect=pause):
            try:
                approve(check)
                self.assertTrue(inside.wait(10))
                button('Cancel').click()
                self.assertTrue(panel.stop.wait(5))
            finally:
                release.set()
            expect(status).to_contain_text('Continue with service 2')
        panel.close()
        panel = start()
        button('Review saved check').click()
        approve(fetch)
        expect(area).to_contain_text('Up to 3 HTTPS requests')
        self.assertEqual(self.origin.requests, [('site.test', None)])
        approve(check)
        choices = button('Review this node in Gateway')
        expect(choices).to_have_count(2, timeout=15000)
        panel.close()
        start()
        button('Review saved check').click()
        approve(fetch)
        expect(status).to_contain_text('Saved results restored')
        self.assertEqual(self.origin.requests, [(name, None) for name in services._NAMES] * 2)
        area.get_by_label('Show passed rows first').check()
        area.get_by_label('Check the application port').check()
        selected = area.locator('tbody tr').filter(has_text='trojan')
        expect(selected.get_by_role('button', name='Split TUN', exact=True)).to_be_visible()
        selected.get_by_role('button', name='Review this node in Gateway', exact=True).click()
        approve(fetch)
        expect(area).to_contain_text('Recheck passed row 2')
        expect(area).to_contain_text('Up to 3 HTTPS requests')
        expect(area).to_contain_text('one more HTTPS HEAD / to site.test')
        approve('Fetch again and open checked port')
        expect(status).to_contain_text('Service 1 through this port · HTTP 204', timeout=15000)
        expect(status).to_contain_text('Active row 2')
        self.assertEqual(len(self.publisher.requests), 7)
        expected = [(name, None) for name in services._NAMES] * 3 + [('site.test', None)]
        self.assertEqual(self.origin.requests, expected)
        port = int(re.search(r'127\.0\.0\.1:(\d+)', status.inner_text())[1])
        button('Show temporary password').click()
        password = area.locator('code').inner_text()
        for protocol, name in zip(('http', 'socks5'), services._NAMES, strict=True):
            proxy = httpx.Proxy(f'{protocol}://127.0.0.1:{port}', auth=('workbench', password))
            with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                              verify=ssl.create_default_context(cafile=self.roots)) as client:
                self.assertEqual(client.head(f'https://{name}/').status_code, 204)
        self.assertEqual(self.origin.requests, expected + [(name, None) for name in services._NAMES])
        page.reload()
        expect(status).to_contain_text('Active row 2')
        expect(button('Show temporary password')).to_be_hidden()
        self.assertFalse(password in page.content())
        button('Close port').click()
        expect(status).to_contain_text('The port is closed.')
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=1).close()
