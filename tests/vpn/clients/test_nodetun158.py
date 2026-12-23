"""One checked private row, synthetic publishers and probes. No system tunnel."""
import json
import os
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port, node_port_panel, nodes as vpn_nodes
from tests.vpn.clients import test_mix235 as mixed, test_mixpanel236 as panel, test_nodes201 as nodes
from tests.vpn.clients import test_remote231 as remote
from tests.project import test_subscriptions232 as subscriptions


_POSIX = sys.platform in ('darwin', 'linux') and os.geteuid() != 0
_NAMES = 'owner.invalid,assets.invalid'
_IPS = '93.184.216.35,93.184.216.36'


def verify(case, profile, names=_NAMES, ips=_IPS, platform='linux', row=2):
    selected = vpn_nodes.parse(nodes._LIST)[row - 1]
    expected = vpn_nodes.render(selected, names, None, None, address=ips, platform=platform)
    case.assertEqual(profile, expected.to_bytes())
    config = json.loads(profile)
    routes = [ip + '/32' for ip in ips.split(',')]
    case.assertEqual(config['tun']['route-address'], routes)
    case.assertEqual(config['rules'], ['NETWORK,UDP,REJECT',
        *(f'AND,((IP-CIDR,{ip},no-resolve),(DST-PORT,443)),Personal' for ip in routes), 'MATCH,REJECT'])
    case.assertFalse({'mixed-port', 'authentication', 'external-controller'} & config.keys())
    case.assertEqual(len(config['proxies']), 1)
    for call in case.start.call_args_list:
        case.assertFalse(json.loads(call.args[2].to_bytes())['tun']['enable'])


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class CLI(unittest.TestCase):
    prepare = remote.PrivateLists.prepare
    cli = remote.PrivateLists.cli
    apply = remote.PrivateLists.apply
    download = mixed.MixedLists.download

    def checked(self, *, lists=False, expected=0, services=2):
        if lists:
            remote.PrivateLists.setUp(self)
            self.get = remote.PrivateLists.mock_get(self)
            self.mode = ['--checkpoint', 'work']
        else:
            mixed.MixedLists.setUp(self)
        self.names = ','.join(f'site-{i}.invalid' for i in range(services))
        self.ips = ','.join(f'93.184.216.{35+i}' for i in range(services))
        self.args[-1] = self.names
        if expected:
            ok = self.probe.return_value
            self.probe.side_effect = [ok, ok, ok, dict(result='timeout'), ok, ok]
        result = self.apply(self.apply(self.cli()), expected=expected)
        self.probe.side_effect = None
        self.out = self.home / 'split'
        self.mode = ['--from-check', result['checked_receipt'], '--tun', '2', '--route-ip', self.ips,
                     '--platform', 'macos', '--output', str(self.out)]
        for mock in (self.get, self.start, self.probe):
            mock.reset_mock()
        return result

    def export(self, plan, expected=0):
        return self.cli('--confirm-owner', '--confirm-credentials', '--confirm-route',
                        '--confirm', plan['confirm'], expected=expected)

    def test_four_pinned_subscriptions_eight_services_named_check(self):
        result = self.checked(lists=True, services=8)
        first = self.cli()
        self.assertEqual((first['connections_to_nodes'], first['requests']), (0, 4))
        self.assertEqual(first['selected_check']['row'], 2)
        self.assertEqual(first['route'], ','.join(ip + '/32' for ip in self.ips.split(',')))
        self.get.assert_not_called()
        plan = self.apply(first)
        self.assertEqual((plan['direct_gets'], plan['requests']), (4, 8))
        self.assertEqual(plan['expires_at'], result['expires_at'])
        self.assertEqual(plan['rows'], [dict(row=2, protocol='vmess', source=2, source_row=2)])
        self.assertTrue(plan['contains_credentials'])
        self.start.assert_not_called()
        self.assertFalse(self.out.exists())
        done = self.export(plan)
        self.assertEqual(done['state'], 'exported')
        self.assertFalse(done['system_routes_changed'])
        self.assertEqual(self.get.call_count, 8)
        self.assertEqual([(c.args[0], c.args[-1]) for c in self.probe.call_args_list],
                         list(zip(self.names.split(','), self.ips.split(','), strict=True)))
        self.assertEqual([p.name for p in self.out.iterdir()], ['personal-node.yaml'])
        saved = self.out / 'personal-node.yaml'
        self.assertFalse(saved.stat().st_mode & 0o077)
        verify(self, saved.read_bytes(), self.names, self.ips, 'macos')
        self.mode = ['--from-check', 'work', '--serve', '2']
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')

    def test_mixed_approval_binds_row_routes_platform_and_output_before_either_get(self):
        self.checked()
        first = self.cli()
        self.assertEqual(self.export(first, expected=2)['code'], 'invalid_subscription')
        for review in (True, False):
            plan = first if review else self.apply(first)
            self.get.reset_mock()
            submit = self.apply if review else self.export
            for index, value in [(3, '1'), (5, ','.join(reversed(self.ips.split(',')))),
                                 (7, 'windows'), (9, str(self.home / 'changed'))]:
                mode = self.mode.copy()
                mode[index] = value
                with patch.object(self, 'mode', mode):
                    submit(plan, expected=2)
            for args in (['--serve', '1'], ['--seconds', '60'], ['--resumable'], ['--password-stdin'],
                         ['--android-pool', '3'], ['--confirm-device-pool']):
                self.cli(*args, expected=2)
            self.cli('--confirm-owner', '--confirm', plan['confirm'], expected=2)
            if not review:
                self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_required')
            self.get.assert_not_called()
        self.assertEqual(self.export(plan)['state'], 'exported')
        verify(self, (self.out / 'personal-node.yaml').read_bytes(), self.names, self.ips, 'macos')
        self.assertEqual(self.get.call_count, 2)

    def test_missing_receipt_failed_row_conflict_and_changed_body(self):
        self.checked(expected=1)
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        with patch.object(self, 'mode', self.mode[2:]):
            self.cli(expected=2)
        self.mode[3] = '1'
        for bad in ('127.0.0.1,93.184.216.35', '93.184.216.35', '93.184.216.35,93.184.216.35'):
            self.mode[5] = bad
            self.cli(expected=2)
        self.get.assert_not_called()
        self.mode[5] = nodes._SERVER + ',93.184.216.35'
        # The offline preview echoes the requested route, which here deliberately
        # equals the address that the usual CLI helper excludes from all output.
        first = {}
        args = node_port._parser().parse_args(self.args[1:] + self.options + self.mode)
        node_port._execute(args, emit=first.update)
        self.assertEqual(self.apply(first, expected=2)['code'], 'route_conflict')
        self.mode[5] = self.ips
        plan = self.apply(self.cli())
        self.bodies[3] += b'\n'
        self.assertEqual(self.export(plan, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.export(plan, expected=2)['code'], 'confirmation_used')
        self.start.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_refusal_retires_selection_and_writes_nothing(self):
        self.checked()
        plan = self.apply(self.cli())
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        result = self.export(plan, expected=1)
        self.assertEqual(result['rows'][0]['http_status'], 429)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.get.call_count, 4)

    def test_deadline_includes_final_probe(self):
        result = self.checked()
        plan = self.apply(self.cli())
        with patch.object(time, 'time', return_value=result['expires_at'] - 1) as now:
            def expire(*args):
                if self.probe.call_count == 2:
                    now.return_value += 1
                return self.probe.return_value
            self.probe.side_effect = expire
            self.assertEqual(self.export(plan, expected=2)['code'], 'review_expired')
        self.assertFalse(self.out.exists())

    def test_denied_route_before_download_and_at_final_probe(self):
        self.checked()
        deny = self.home / 'denylist.txt'
        def block(*args):
            deny.write_text(self.ips.split(',')[0] + '\n')
            return self.probe.return_value
        block()
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.get.assert_not_called()
        deny.write_text('')
        plan = self.apply(self.cli())
        self.probe.side_effect = lambda *a: block() if self.probe.call_count == 2 else self.probe.return_value
        self.assertEqual(self.export(plan, expected=2)['code'], 'local_policy')
        self.assertFalse(self.out.exists())


@unittest.skipUnless(_POSIX, 'non-root POSIX')
class Desktop(unittest.TestCase):
    prepare = subscriptions.Subscriptions.prepare
    attach = subscriptions.Subscriptions.attach
    request = subscriptions.Subscriptions.request
    approve = subscriptions.Subscriptions.approve
    finish = subscriptions.Subscriptions.finish
    check = subscriptions.Subscriptions.check
    download = panel.MixedPanel.download

    def plan(self, action='subscription_preview', **fields):
        source = self.choice if action == 'tun_preview' else self.spec
        return self.request(action, **(source | fields))

    def export(self, plan, **changes):
        request = dict(action='tun_download', confirmation=plan['confirmation'],
                       confirm=True, confirm_credentials=True, confirm_route=True)
        return node_port_panel.handler(self.app, request | changes)

    def test_subscription_first_restored_check_requires_all_sources_until_download(self):
        panel.MixedPanel.setUp(self)
        a, b, c, d = self.sources
        self.spec.update(sources=[b, a, c, d], target=_NAMES)
        self.check(panel.MixedPanel.review(self, checkpoint='office'))
        self.panel.close()
        self.panel = self.attach(self.app, None)
        self.approve(self.plan(resume='office'))
        self.finish()
        self.assertEqual(self.request('status')['state'], 'restored')
        saved = self.request('results')['results']
        self.choice = dict(batch=saved['batch'], sources=self.spec['sources'], target=_NAMES,
                           row=3, route_ip=_IPS, platform='windows')
        review = panel.MixedPanel.review(self, 'tun_preview')
        self.assertEqual(review['rows'][0]['source'], 3)
        self.probe.reset_mock()
        def cancel(*args):
            self.panel.stop.set()
            return self.download(*args)
        self.get.side_effect = cancel
        self.assertFalse(self.export(review)['ok'])
        self.assertEqual(self.request('results')['results'], saved)
        self.probe.assert_not_called()
        self.get.side_effect = self.download
        review = panel.MixedPanel.review(self, 'tun_preview')
        def change(*args):
            if self.probe.call_count == 2:
                self.conf.chmod(0o644)
            return self.probe.return_value
        self.probe.side_effect = change
        self.assertEqual(self.export(review)['code'], 'profile_changed')
        self.assertTrue(self.request('results')['results']['stale'])

    def test_single_subscription_three_grants_and_no_shared_profile(self):
        subscriptions.Subscriptions.setUp(self)
        self.spec.pop('add_subscription')
        self.spec['target'] = _NAMES
        first = self.plan()
        start = self.approve(first)
        self.finish()
        review = self.request('status', claim=start['claim'])
        saved = self.check(review)
        self.choice = {k:v for k,v in self.spec.items() if k not in ('serve','seconds')}
        self.choice.update(batch=saved['batch'], row=1, route_ip=_IPS, platform='linux')
        self.fetch.reset_mock()
        self.probe.reset_mock()
        self.start.reset_mock()
        for bad in (dict(row=True), dict(row='1'), dict(row=2), dict(serve=0), dict(output='x'),
                    dict(fetch_sha256='0'*64), dict(target='other.invalid')):
            self.assertFalse(self.plan('tun_preview', **bad)['ok'])
        self.assertFalse(self.export(self.plan('tun_preview'))['ok'])
        self.fetch.assert_not_called()
        for change in (dict(confirm_route=False), dict(confirm_credentials=1), dict(confirm=False), {}):
            first = self.plan('tun_preview')
            self.assertTrue(first['fetch_only'])
            self.assertEqual(first['selected_check']['row'], 1)
            start = self.approve(first)
            self.finish()
            second = self.request('status', claim=start['claim'])
            self.assertEqual((second['requests'], second['direct_gets']), (2, 1))
            self.assertEqual(second['route'], first['route'])
            self.start.assert_not_called()
            self.fetch.reset_mock()
            result = self.export(second, **change)
            self.assertFalse(self.export(second)['ok'])
            if change:
                self.assertFalse(result['ok'])
                self.fetch.assert_not_called()
        verify(self, result['profile'].encode(), row=1)
        self.assertEqual(self.fetch.call_count, 1)
        self.assertNotIn('profile', self.request('status'))
        self.assertTrue(self.request('results')['results']['stale'])
        self.assertFalse(self.plan('tun_preview')['ok'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_mixed_review_reset_and_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        panel.MixedPanel.setUp(self)
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        area = page.locator('#node-port')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        consent = area.get_by_role('checkbox', name='I manage')
        area.locator('select').select_option('mixed_check')
        area.get_by_label('Your HTTPS hostname').fill(_NAMES)
        for i, entry in enumerate(self.sources):
            if i:
                button('Add subscription' if len(entry) == 3 else 'Add local node file').click()
            area.get_by_label('Full path to your private').nth(i).fill(entry[0])
            if len(entry) == 3:
                area.get_by_label(f'File {i+1} · Subscription · Subscription hostname').fill(entry[1])
                area.get_by_label(f'File {i+1} · Subscription · Expected SHA-256').fill(entry[2])
        button('Review sources').click()
        fetch = button('Fetch lists for review')
        consent.check()
        fetch.click()
        check = button('Fetch again and check nodes')
        expect(check).to_be_disabled()
        consent.check()
        check.click()
        button('Split TUN').nth(1).click()
        address = area.get_by_label('Public IPv4 addresses')
        address.fill(_IPS)
        button('Review split TUN').click()
        expect(fetch).to_be_disabled()
        consent.check()
        address.fill(','.join(reversed(_IPS.split(','))))
        expect(fetch).to_be_hidden()
        address.fill(_IPS)
        button('Review split TUN').click()
        expect(fetch).to_be_disabled()
        expect(area).to_contain_text('Recheck passed row 2')
        consent.check()
        fetch.click()
        save = button('Recheck and download profile')
        expect(save).to_be_disabled()
        expect(area.locator('ol li')).to_have_count(4)
        for name, ip in zip(_NAMES.split(','), _IPS.split(','), strict=True):
            expect(area).to_contain_text(f'{name}:443 → {ip}/32')
        self.assertEqual((self.get.call_count, self.probe.call_count), (6, 6))
        consent.check()
        area.get_by_label('I control all listed').check()
        expect(save).to_be_disabled()
        area.get_by_label('The file includes').check()
        with page.expect_download() as save_file:
            save.click()
        self.assertEqual(save_file.value.suggested_filename, 'personal-node.yaml')
        verify(self, save_file.value.path().read_bytes())
        expect(button('Split TUN')).to_have_count(0)
        self.assertEqual((self.get.call_count, self.probe.call_count), (8, 8))
        for secret in (nodes._USER, nodes._KEY, nodes._SERVER, *self.resources, 'nr1.', 'nc1.', 'ng1.'):
            self.assertNotIn(secret, page.content())
