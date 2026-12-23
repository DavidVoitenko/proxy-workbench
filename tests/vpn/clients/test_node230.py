"""Local, ordered multi-file exports. Core and HTTPS checks use synthetic fixtures."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_androidpool219 as pool, test_desktopnode209 as desktop, test_node221 as clash
from tests.vpn.clients import test_nodes201 as nodes
from tests.desktop.updates import test_profile229 as panel


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Exports(unittest.TestCase):
    attach = nodes.Commands.attach
    request = desktop.DesktopDownload.request
    begin = panel.DesktopFiles.begin
    finish = panel.DesktopFiles.finish

    def setUp(self):
        panel.DesktopFiles.setUp(self)
        self.conf.write_text(pool.FIRST + '\n' + nodes._VLESS)
        self.second.write_bytes(clash.document([dict(clash._TROJAN, port=18443), clash._TROJAN]))
        self.copy.write_text(pool.FIRST)
        self.paths = ['--add-conf', str(self.second), '--add-conf', str(self.copy)]
        self.out = self.home / 'private-output'
        self.modes = {
            'android': (['--android-pool', '3,1'], ['--confirm-device-pool']),
            'tun': (['--tun', '3', '--route-ip', desktop.ADDRESS, '--platform', 'linux'], ['--confirm-route']),
            'mihomo': (['--export-port', '3', '--client', 'mihomo', '--port', '8899'], []),
            'sing-box': (['--export-port', '3', '--client', 'sing-box', '--port', '8899'], []),
        }

    def cli(self, *args, expected=0):
        report = nodes.Commands.cli(self, *args, '--output', str(self.out), expected=expected)
        self.assertNotIn(str(self.home), str(report))
        return report

    def test_cli_exports_only_selected_rows_in_reviewed_order(self):
        self.args[-1] = 'owner.invalid,other.invalid'
        routes = [desktop.ADDRESS, '93.184.216.37']
        for name, (flags, extra) in self.modes.items():
            with self.subTest(name=name):
                self.out = self.home / name
                if name == 'tun':
                    flags[3] = ','.join(routes)
                plan = self.cli(*self.paths, *flags)
                first = dict(row=3, protocol='trojan', source=2, source_row=1)
                expected = [first]
                if name == 'android':
                    expected.append(dict(row=1, protocol='trojan', source=1, source_row=1,
                                         duplicates=[dict(source=i, source_row=r) for i, r in [(2, 2), (3, 1)]]))
                self.assertEqual(plan['rows'], expected)
                self.assertEqual(plan['requests'], len(expected) * 2)
                token = ['--confirm', plan['confirm']]
                grants = ['--confirm-owner', '--confirm-credentials', *extra]
                for missing in grants:
                    report = self.cli(*self.paths, *flags, *token, *(x for x in grants if x != missing), expected=2)
                    self.assertEqual(report['code'], 'confirmation_required')
                self.probe.assert_not_called()
                report = self.cli(*self.paths, *flags, *token, *grants)
                self.assertEqual(report['state'], 'exported')
                self.assertEqual([r['row'] for r in report['rows']], [item['row'] for item in expected])
                self.assertEqual([c.args[0] for c in self.probe.call_args_list],
                                 self.args[-1].split(',') * len(expected))
                self.probe.reset_mock()
                saved = self.out / report.get('filename', 'personal-node.yaml')
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                if name == 'android':
                    self.assertEqual(saved.read_bytes(), pool.EXPORT)
                    continue
                config = json.loads(saved.read_bytes())
                if name == 'sing-box':
                    self.assertEqual([o['server_port'] for o in config['outbounds']], [18443])
                    self.assertEqual(config['inbounds'][0]['listen'], '127.0.0.1')
                    self.assertEqual(config['route']['rules'], [
                        dict(domain=self.args[-1].split(','), network='tcp', port=443, action='route', outbound='Personal'),
                        dict(action='reject')])
                else:
                    self.assertEqual([o['port'] for o in config['proxies']], [18443])
                    self.assertEqual(config['rules'][-1], 'MATCH,REJECT')
                    if name == 'tun':
                        self.assertEqual(config['tun']['route-address'], [ip + '/32' for ip in routes])
                    else:
                        self.assertEqual(config['mixed-port'], 8899)
                        self.assertFalse(config['allow-lan'] or config['tun']['enable'])

    def test_cli_binds_every_input_before_check_and_before_publication(self):
        publish = node_port.device_bundle._publish

        def changed(*args):
            self.copy.write_text(self.copy.read_text() + '\n')
            return publish(*args)

        for flags, extra in self.modes.values():
            token = self.cli(*self.paths, *flags)['confirm']
            grants = ['--confirm', token, '--confirm-owner', '--confirm-credentials', *extra]
            for paths in (self.paths[:2], self.paths[2:] + self.paths[:2]):
                self.assertFalse(self.cli(*paths, *flags, *grants, expected=2)['ok'])
            self.probe.assert_not_called()
            with patch.object(node_port.device_bundle, '_publish', side_effect=changed):
                report = self.cli(*self.paths, *flags, *grants, expected=2)
            self.assertEqual(report['code'], 'profile_changed')
            self.assertFalse(self.out.exists())
            self.assertEqual(set(self.home.iterdir()), {self.conf, self.second, self.copy})
            self.probe.reset_mock()
        self.copy.chmod(0o644)
        self.assertEqual(self.cli(*self.paths, '--android-pool', '3', expected=2)['code'], 'private_conf_required')

    def test_tun_revalidates_sources_after_the_final_core_check(self):
        flags, extra = self.modes['tun']
        plan = self.cli(*self.paths, *flags)
        resolve = node_port.vpn_distribution.resolve_pinned

        def changed(*args):
            if self.probe.called:
                self.conf.write_text(self.conf.read_text() + '\n')
            return resolve.return_value

        resolve.side_effect = changed
        reply = self.cli(*self.paths, *flags, '--confirm', plan['confirm'], '--confirm-owner',
                         '--confirm-credentials', *extra, expected=2)
        self.assertEqual(reply['code'], 'profile_changed')
        self.assertFalse(self.out.exists())

    def test_cli_refusal_discards_partial_pool(self):
        flags, extra = self.modes['android']
        plan = self.cli(*self.paths, *flags)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        report = self.cli(*self.paths, *flags, '--confirm', plan['confirm'], '--confirm-owner',
                          '--confirm-credentials', *extra, expected=1)
        self.assertEqual(report['rows'][1]['duplicates'], plan['rows'][1]['duplicates'])
        self.assertFalse(self.out.exists())

    def test_desktop_requires_matching_passed_rows_and_revalidates_duplicate_file(self):
        self.probe.side_effect = [dict(result='timeout'), self.probe.return_value, self.probe.return_value]
        self.finish(self.request('preview', **self.spec))
        self.probe.side_effect = None
        self.probe.reset_mock()
        batch = self.request('results')['results']['batch']
        source = dict(path=str(self.conf), target='owner.invalid', batch=batch, add_conf=self.spec['add_conf'])
        tun = dict(route_ip=desktop.ADDRESS, platform='linux')
        for mode, selection, grant in [('android', dict(rows='3'), 'confirm_device_pool'),
                                       ('tun', dict(tun, row=3), 'confirm_route')]:
            preview = mode + '_preview'
            wrong = dict(rows='3,1') if mode == 'android' else dict(tun, row=1)
            self.assertFalse(self.request(preview, **source, **wrong)['ok'])
            for change in (dict(add_conf=source['add_conf'][::-1]), dict(add_conf=source['add_conf'][:1]),
                           dict(target='changed.invalid'), dict(output='out'), dict(batch='other')):
                self.assertFalse(self.request(preview, **(source | change), **selection)['ok'])
            plan = self.request(preview, **source, **selection)
            self.assertEqual(plan['rows'][0]['source'], 2)
            download = mode + '_download'
            grants = dict(confirm=True, confirm_credentials=True, confirmation=plan['confirmation'])
            self.assertFalse(self.request(download, **grants)['ok'])
            grants[grant] = True
            self.assertFalse(self.request(download, **grants)['ok'])
        self.probe.assert_not_called()

        def changed(*args):
            self.copy.chmod(0o644)
            return self.probe.return_value

        plan = self.request('android_preview', **source, rows='3')
        self.probe.side_effect = changed
        reply = self.request('android_download', confirmation=plan['confirmation'], confirm=True,
                             confirm_device_pool=True, confirm_credentials=True)
        self.assertEqual(reply['code'], 'profile_changed')
        self.assertNotIn('profile', reply)
        self.assertTrue(self.request('results')['results']['stale'])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_recheck_pool_and_split_tun_from_results(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        area = page.locator('#node-port')
        extra = area.get_by_label('Additional .conf files')
        names = [str(self.conf), *self.spec['add_conf']]

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        def fill():
            area.get_by_label('Full path to your private').fill(names[0])
            area.get_by_label('Your HTTPS hostname').fill('owner.invalid')
            extra.fill('\n'.join(names[1:]))

        def save(name, consent):
            expect(area.locator('ol li')).to_have_text(names)
            area.get_by_label('I manage these').check()
            area.get_by_label('The file includes').check()
            expect(button(name)).to_be_disabled()
            area.get_by_label(consent).check()
            with page.expect_download() as download, page.expect_response('**/api/node-port') as response:
                button(name).click()
            self.assertEqual(response.value.headers['cache-control'], 'no-store')
            return download.value.path().read_bytes()

        fill()
        button('Review nodes').click()
        area.get_by_label('I manage these').check()
        button('Check all nodes').click()
        button('Android pool').click()
        area.get_by_label('Encrypt the Android pool').uncheck()
        area.get_by_label('Trojan row numbers in import order').fill('3,1')
        button('Review Android pool').click()
        area.get_by_label('I manage these').check()
        extra.fill(names[1])
        expect(button('Recheck and download pool.txt')).to_be_hidden()
        expect(button('Review Android pool')).to_be_disabled()
        extra.fill('\n'.join(names[1:]))
        button('Review Android pool').click()
        expect(area.get_by_label('I manage these')).not_to_be_checked()
        expect(area).to_contain_text('Also in File 2, row 2, File 3, row 1')
        self.assertEqual(save('Recheck and download pool.txt', 'I understand that the Android'), pool.EXPORT)
        page.reload()
        fill()
        page.locator('.nav[data-tab="results"]').click()
        page.locator('#show-personal-nodes').check()
        page.locator('#personal-node-rows').get_by_role('button', name='Split TUN').nth(2).click()
        area.get_by_label('Public IPv4').fill(desktop.ADDRESS)
        button('Review split TUN').click()
        config = json.loads(save('Recheck and download profile', 'I control this'))
        self.assertEqual(config['tun']['route-address'], [desktop.ADDRESS + '/32'])
        self.assertEqual([p['port'] for p in config['proxies']], [18443])
        self.assertEqual(self.probe.call_count, 6)
        for secret in (nodes._KEY, nodes._SERVER, nodes._USER):
            self.assertNotIn(secret, page.content())
