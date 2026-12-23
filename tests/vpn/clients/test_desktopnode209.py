"""Desktop one-use personal TUN download with synthetic nodes, no public traffic."""
from __future__ import annotations

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port, node_port_panel
from tests.vpn.clients import test_nodes201 as nodes


ADDRESS = '93.184.216.36'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class DesktopDownload(unittest.TestCase):
    setUp = nodes.Commands.setUp
    attach = nodes.Commands.attach

    def request(self, action, **data):
        result = node_port_panel.handler(self.app, dict(data, action=action))
        if 'profile' not in result:
            for marker in (nodes._SERVER, nodes._KEY, nodes._USER, str(self.conf), 'owner.invalid', 'np1.'):
                self.assertNotIn(marker, json.dumps(result))
        return result

    def launch(self):
        self.app = SimpleNamespace(data=self.home)
        self.panel = self.attach(self.app, None)
        selection = dict(path=str(self.conf), target='owner.invalid')
        review = self.request('preview', **selection, serve=0, seconds=60)
        self.request('apply', confirmation=review['confirmation'], confirm=True)
        if (worker := self.panel.job):
            worker.join(5)
            self.assertFalse(worker.is_alive())
        snapshot = self.request('results')['results']
        self.spec = dict(selection, batch=snapshot['batch'], row=2, platform='linux', route_ip=ADDRESS)
        self.probe.reset_mock()
        self.start.reset_mock()

    def preview(self, **changed):
        return self.request('tun_preview', **(self.spec | changed))

    def download(self, review, **changed):
        return self.request('tun_download', **(dict(confirmation=review['confirmation'], confirm=True,
                            confirm_route=True, confirm_credentials=True) | changed))

    def test_only_live_passed_rows_exact_inputs_and_separate_grants(self):
        self.probe.side_effect = [dict(result='timeout'), self.probe.return_value, dict(result='target_refused')]
        self.launch()
        for change in (dict(row=1), dict(row=3), dict(row=True), dict(batch='old'), dict(target='other.invalid'),
                       dict(platform='android'), dict(route_ip=nodes._SERVER), dict(route_ip='127.0.0.1'),
                       dict(route_ip=ADDRESS + '/32'), dict(output='/tmp/unsolicited')):
            self.assertFalse(self.preview(**change)['ok'])
        for change in (dict(confirm=False), dict(confirm_route=1), dict(confirm_credentials=False),
                       dict(row=3), dict(route_ip='8.8.8.8')):
            review = self.preview()
            self.assertFalse(self.download(review, **change)['ok'])
            self.assertFalse(self.download(review)['ok'])
        self.assertFalse(self.request('apply', confirmation=self.preview()['confirmation'], confirm=True)['ok'])
        self.start.assert_not_called()
        self.probe.assert_not_called()

    def test_one_use_and_no_shared_profile(self):
        self.launch()
        with patch.object(node_port.device_bundle, '_publish') as publish:
            for row, platform in enumerate(('macos', 'windows', 'linux'), 1):
                review = self.preview(row=row, platform=platform)
                self.assertEqual((review['route'],review['platform']), (ADDRESS + '/32',platform))
                config = json.loads(self.download(review)['profile'])
                self.assertEqual(config['tun']['route-address'], [ADDRESS + '/32'])
                self.assertEqual(config['log-level'], 'silent')
                self.assertEqual(config['proxies'], [node_port.vpn_nodes.parse(nodes._LIST)[row-1].outbound()])
                self.assertEqual('device' in config['tun'], platform != 'macos')
                self.assertFalse({'mixed-port','external-controller','authentication'} & config.keys())
                self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT',
                    'AND,((IP-CIDR,'+ADDRESS+'/32,no-resolve),(DST-PORT,443)),Personal','MATCH,REJECT'])
                self.assertEqual(self.probe.call_args.args[-1], ADDRESS)
                self.assertFalse(json.loads(self.start.call_args.args[2].to_bytes())['tun']['enable'])
                self.assertFalse(self.download(review)['ok'])
                for action in ('status', 'results'):
                    self.assertNotIn('profile', self.request(action))
            publish.assert_not_called()
        self.assertEqual(self.probe.call_count,3)

    def test_expired_changed_or_declined(self):
        self.launch()
        with patch.object(node_port_panel.time, 'monotonic',return_value=0):
            review = self.preview()
        with patch.object(node_port_panel.time, 'monotonic',return_value=60):
            self.assertFalse(self.download(review)['ok'])
        review = self.preview()
        (self.home/'denylist.txt').write_text(ADDRESS+'\n')
        self.assertEqual(self.download(review)['code'], 'local_policy')
        (self.home/'denylist.txt').write_text('')
        self.probe.assert_not_called()
        self.probe.return_value = dict(result='target_refused', http_status=429)
        self.assertEqual(self.download(self.preview()), dict(ok=False, state='tun_failed'))
        review = self.preview()
        self.conf.write_text(nodes._TROJAN)
        self.assertFalse(self.download(review)['ok'])
        self.assertEqual(self.probe.call_count,1)

    def test_binding_changes_during_numeric_check(self):
        self.launch()
        for change in ('core','network'):
            def change_during_check(*args):
                self.assertEqual(self.request('status')['state'], 'checking')
                self.assertEqual(self.preview()['code'], 'busy')
                if change == 'core':
                    node_port.vpn_distribution.resolve_pinned.return_value = (self.home/'new','3'*64,'v1.19.35')
                else:
                    self.app._host_vpn_generation = 2
                return dict(result='passed', http_status=204)
            self.probe.side_effect = change_during_check
            with patch.object(node_port.vpn_distribution,'resolve_pinned',
                              return_value=(self.home/'core','1'*64,'v1.19.35')):
                result = self.download(self.preview())
            self.assertIn(result.get('code'), ('review_changed', 'unavailable'))
            self.assertNotIn('profile',result)
        self.assertEqual(self.probe.call_count,2)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_from_live_row_to_private_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0]+'#gateway')
        page.reload()
        panel = page.locator('#node-port')
        def button(name):
            return panel.get_by_role('button',name=name,exact=True)
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        button('Review nodes').click()
        panel.get_by_label('I manage these').check()
        button('Check all nodes').click()
        expect(button('Split TUN')).to_have_count(3)
        page.locator('.nav[data-tab="results"]').click()
        page.locator('#show-personal-nodes').check()
        page.locator('#personal-node-rows').get_by_role('button', name='Split TUN').nth(2).click()
        expect(panel).to_contain_text('Split TUN for row 3')
        panel.get_by_label('Public IPv4').fill(ADDRESS)
        button('Review split TUN').click()
        expect(panel).to_contain_text(ADDRESS+'/32')
        download = button('Recheck and download profile')
        panel.get_by_label('I manage these').check()
        panel.get_by_label('I control this').check()
        expect(download).to_be_disabled()
        panel.get_by_label('Client platform').select_option('macos')
        expect(download).to_be_hidden()
        button('Review split TUN').click()
        expect(panel).to_contain_text('TCP 443 · macos')
        for label in ('I manage these', 'I control this', 'The file includes'):
            panel.get_by_label(label).check()
        self.assertEqual(self.probe.call_count,3)
        with page.expect_download() as save, page.expect_response('**/api/node-port') as response:
            download.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(save.value.suggested_filename, 'personal-node.yaml')
        config = json.loads(save.value.path().read_bytes())
        self.assertEqual(config['proxies'][0]['password'], nodes._USER)
        self.assertNotIn('device',config['tun'])
        expect(panel).to_contain_text('Download requested')
        self.assertEqual(self.probe.call_count,4)
        for marker in (nodes._KEY,nodes._USER,nodes._SERVER):
            self.assertNotIn(marker, page.content())
