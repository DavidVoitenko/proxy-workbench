"""A user can approve a small set of HTTPS services in a single reviewed node session."""
from __future__ import annotations

import json
import os
import signal
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port, node_port_resume, nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_nodes201 as nodes


NAMES = 'owner.invalid,status.invalid'
IPS = '93.184.216.36,93.184.216.38'


class Services(unittest.TestCase):
    def test_strict_order_names_and_one_ip_per_route(self):
        node = vpn_nodes.parse(nodes._LIST)[0]
        for names in ('owner.invalid,', 'owner.invalid,owner.invalid', 'owner.invalid,localhost',
                      'owner.invalid,*.test', 'bad.invalid:442,owner.invalid', 'owner.invalid, status.invalid',
                      ','.join(f'{i}.invalid' for i in range(9))):
            with self.subTest(names=names), self.assertRaises(ValueError):
                vpn_nodes.render(node, names, 10888, 'private')
        for ips in ('93.184.216.36', '93.184.216.36,93.184.216.36', IPS + ',93.184.216.39', '93.184.216.36,127.0.0.1'):
            with self.subTest(ips=ips), self.assertRaises(ValueError):
                vpn_nodes.render(node, NAMES, None, None, address=ips, platform='linux')
        with self.assertRaisesRegex(VpnError, 'route_conflict'):
            vpn_nodes.render(node, NAMES, None, None, address='93.184.216.36,' + node.server, platform='linux')
        for platform in ('linux', 'macos', 'windows'):
            data = json.loads(vpn_nodes.render(node, NAMES, None, None, address=IPS, platform=platform).to_bytes())
            self.assertEqual(data['tun']['route-address'], ['93.184.216.36/32', '93.184.216.38/32'])
            self.assertEqual(data['rules'], ['NETWORK,UDP,REJECT',
                'AND,((IP-CIDR,93.184.216.36/32,no-resolve),(DST-PORT,443)),Personal',
                'AND,((IP-CIDR,93.184.216.38/32,no-resolve),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
        for client in ('mihomo', 'sing-box'):
            config = json.loads(vpn_nodes.client_profile(node, NAMES, 10888, client, 'private').to_bytes())
            if client == 'mihomo':
                self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT',
                    'AND,((DOMAIN,owner.invalid),(DST-PORT,443)),Personal',
                    'AND,((DOMAIN,status.invalid),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
            else:
                self.assertEqual(config['route']['rules'], [
                    dict(domain=NAMES.split(','), network='tcp', port=443, action='route', outbound='Personal'),
                    dict(action='reject')])

    def test_resume_requires_all_successes_or_an_explicit_failure(self):
        for encoded in ('204-12;200-31', '204-12;t', 'u'):
            row = node_port_resume._decode(encoded, 2)
            self.assertEqual(node_port_resume._encode(row), encoded)
        self.assertEqual(node_port_resume._decode('204-12;200-31', 2)['elapsed_ms'], 43)
        for encoded in ('204-12', 't;204-12', '204-12;200-10;200-10'):
            with self.assertRaisesRegex(VpnError, 'resume_changed'):
                node_port_resume._decode(encoded, 2)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Commands(unittest.TestCase):
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach

    def setUp(self):
        nodes.Commands.setUp(self)
        self.args[-1] = NAMES

    def test_all_destinations_and_review_bound_to_approval(self):
        plan = self.cli()
        self.assertEqual(plan['requests'], 6)
        self.args[-1] = 'status.invalid,owner.invalid'
        consent = ['--confirm', plan['confirm'], '--confirm-owner']
        self.assertEqual(self.cli(*consent, expected=2)['code'], 'review_changed')
        self.probe.assert_not_called()
        self.args[-1] = NAMES
        reply = self.cli(*consent)
        self.assertEqual([row['elapsed_ms'] for row in reply['rows']], [16] * 3)
        self.assertEqual([c.args[0] for c in self.probe.call_args_list], NAMES.split(',') * 3)
        self.assertEqual(len(reply['rows'][0]['checks']), 2)

    def test_resume_uses_the_same_services_and_never_loses_the_completed_checks(self):
        def stop_after_row(*args):
            if self.probe.call_count == 2:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value
        with patch.object(node_port_resume.local_network, 'route_addresses', return_value=('192.0.2.44',)):
            preview = self.cli('--resumable')
            self.probe.side_effect = stop_after_row
            outcome = self.cli('--resumable', '--confirm-owner', '--confirm', preview['confirm'], expected=2)
            self.probe.side_effect = None
            self.assertEqual(outcome['state'], 'interrupted')
            self.assertEqual(len(outcome['rows']), 1)
            token = outcome['resume']
            self.args[-1] = 'status.invalid,owner.invalid'
            self.assertEqual(self.cli('--resume', token, expected=2)['code'], 'resume_changed')
            self.args[-1] = NAMES
            next_plan = self.cli('--resume', token)
            self.assertEqual(next_plan['completed'], outcome['rows'])
            self.assertEqual(next_plan['requests'], 4)
            last = self.cli('--resume', token, '--confirm-owner', '--confirm', next_plan['confirm'])
            self.assertEqual(self.probe.call_count, 6)
            self.assertEqual(last['rows'][:1], outcome['rows'])
            self.assertEqual(self.cli('--resume', token, expected=2)['code'], 'confirmation_used')

    def test_refusal_on_second_service_stops_series_and_never_issues_port(self):
        self.probe.side_effect = [dict(result='passed', http_status=204, elapsed_ms=8),
                                  dict(result='target_refused', http_status=429)]
        plan = self.cli()
        result = self.cli('--confirm-owner', '--confirm', plan['confirm'], expected=1)
        self.assertEqual(result['skipped'], 2)
        self.assertEqual([v['http_status'] for v in result['rows'][0]['checks']], [204, 429])
        self.assertEqual(self.start.call_count, 1)
        self.probe.side_effect = [dict(result='passed', http_status=204, elapsed_ms=8),
                                  dict(result='path_unconfirmed')]
        flags = ['--serve', '1', '--port', '18444', '--seconds', '1']
        plan = self.cli(*flags)
        with patch.object(node_port.wireguard_port, '_password', return_value='owner-secret'):
            reply = self.cli(*flags, '--confirm-owner', '--confirm', plan['confirm'], expected=1)
        self.assertEqual(reply['state'], 'checked')
        self.assertEqual(self.start.call_count, 2)
        self.assertNotIn(b'owner-secret', self.start.call_args.args[2].to_bytes())

    def test_denylist_match_for_second_name_prevents_probe(self):
        (self.home / 'denylist.txt').write_text('https://status.invalid:443\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.start.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_desktop_show_both_checks_and_two_routes(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill(NAMES)
        button('Review nodes').click()
        expect(panel).to_contain_text('Up to 6 HTTPS requests')
        panel.get_by_label('I control the selected nodes').check()
        button('Check all nodes').click()
        expect(button('Split TUN')).to_have_count(3)
        expect(panel).to_contain_text('Service 2 · HTTP 204')
        button('Split TUN').first.click()
        panel.get_by_label('Public IPv4 addresses').fill(IPS)
        button('Review split TUN').click()
        for name, addr in zip(NAMES.split(','), IPS.split(','), strict=True):
            expect(panel).to_contain_text(f'{name}:443 → {addr}/32')
        for label in ('I control the selected nodes', 'I control all listed', 'The file includes'):
            panel.get_by_label(label).check()
        with page.expect_download() as save:
            button('Recheck and download profile').click()
        config = json.loads(save.value.path().read_bytes())
        self.assertEqual(config['tun']['route-address'], [ip + '/32' for ip in IPS.split(',')])
        self.assertEqual(self.probe.call_count, 8)
        self.assertNotIn(nodes._USER, page.content())
