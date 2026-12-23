"""Android pool creation through the normal owner CLI and Desktop session."""
import os
import sys
import unittest

from proxy_workbench.vpn.clients import android_pool, nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_desktopnode209 as desktop, test_nodes201 as nodes


FIRST = nodes._TROJAN
SECOND = FIRST.replace(':443?', ':18443?')
RAW = (FIRST + '#label\n' + SECOND + '&type=tcp&security=tls\n' + nodes._VMESS).encode()
EXPORT = (SECOND + '\n' + FIRST + '\n').encode()


class Pool(unittest.TestCase):
    def test_strict_selection_and_interoperable_output(self):
        items = vpn_nodes.parse(RAW)
        for group in ('', '1,', '1, 2', '1,1', True, '01', '-1', '4', '0', '2,1,3'):
            with self.subTest(rows=group), self.assertRaises(VpnError):
                android_pool.render(group, items)
        rendered = android_pool.render('2,1', items)
        self.assertNotIn(nodes._USER, repr(rendered))
        self.assertEqual(rendered.to_bytes(), EXPORT)
        self.assertEqual(vpn_nodes.parse(EXPORT), (items[1], items[0]))

    def test_duplicate_address_or_incompatible_password_never_exported(self):
        for link in (FIRST.replace(nodes._USER, 'another-test-key'),
                     SECOND.replace(nodes._USER, 'test%23password-123'),
                     SECOND.replace('exit.invalid', 'x.invalid2')):
            with self.assertRaisesRegex(VpnError, 'incompatible_android_pool'):
                android_pool.render('1,2', vpn_nodes.parse((FIRST + '\n' + link).encode()))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Commands(unittest.TestCase):
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach
    request = desktop.DesktopDownload.request
    launch = desktop.DesktopDownload.launch

    def setUp(self):
        nodes.Commands.setUp(self)
        self.conf.write_bytes(RAW)
        self.out = self.home / 'android'
        self.flags = ['--android-pool', '2,1', '--output', str(self.out)]

    def test_pins_order_and_requires_both_secret_and_vpn_consent(self):
        review = self.cli(*self.flags)
        self.assertEqual([x['row'] for x in review['rows']], [2, 1])
        self.assertEqual(review['requests'], 2)
        self.assertFalse(review['destination_rules_included'])
        approvals = ['--confirm-owner', '--confirm-device-pool', '--confirm-credentials']
        token = ['--confirm', review['confirm']]
        for omitted in approvals:
            self.assertEqual(self.cli(*self.flags, *token, *(x for x in approvals if x != omitted),
                                      expected=2)['code'], 'confirmation_required')
        self.assertEqual(self.cli('--android-pool', '1,2', *self.flags[2:], *token, *approvals,
                                  expected=2)['code'], 'review_changed')
        self.probe.assert_not_called()
        result = self.cli(*self.flags, *token, *approvals)
        self.assertEqual(result['state'], 'exported')
        self.assertEqual(self.probe.call_count, 2)
        file = self.out / result['filename']
        self.assertEqual(file.read_bytes(), EXPORT)
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.cli(*self.flags, *token, *approvals, expected=2)['code'], 'output_exists')

    def test_second_refusal_no_partial_file_and_no_cross_mode(self):
        for opts in (['--tun', '1'], ['--port', '8181'], ['--serve', '2'], ['--confirm-route'], ['--resumable']):
            self.assertEqual(self.cli(*self.flags, *opts, expected=2)['code'], 'invalid_android_selection')
        self.assertEqual(self.cli('--confirm-device-pool', expected=2)['code'], 'invalid_android_selection')
        plan = self.cli(*self.flags)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        reply = self.cli(*self.flags, '--confirm', plan['confirm'], '--confirm-owner',
                         '--confirm-device-pool', '--confirm-credentials', expected=1)
        self.assertEqual([r['http_status'] for r in reply['rows']], [204, 429])
        self.assertFalse(self.out.exists())

    def test_desktop_binds_to_passed_rows_and_disallows_replay(self):
        self.launch()
        opts = {key: self.spec[key] for key in ('batch', 'path', 'target')}

        def review():
            return self.request('android_preview', **opts, rows='2,1')['confirmation']

        def download(token):
            return self.request('android_download', confirmation=token, confirm=True,
                                confirm_credentials=True, confirm_device_pool=True)
        for group in ('1,3', '2,2', '4', ['1']):
            self.assertFalse(self.request('android_preview', **opts, rows=group)['ok'])
        token = review()
        self.assertFalse(self.request('tun_download', confirmation=token, confirm=True, confirm_route=True,
                                      confirm_credentials=True)['ok'])
        self.assertFalse(download(token)['ok'])
        self.probe.assert_not_called()
        token = review()
        reply = download(token)
        self.assertEqual(reply['profile'].encode(), EXPORT)
        self.assertEqual(reply['state'], 'android_exported')
        self.assertFalse(download(token)['ok'])
        for action in ('status', 'results'):
            self.assertNotIn('profile', self.request(action))
        token = review()
        self.conf.write_bytes(RAW + b'\n')
        self.assertFalse(download(token)['ok'])
        self.assertEqual(self.probe.call_count, 2)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_download_only_the_approved_pool_in_chrome(self):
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
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        button('Review nodes').click()
        panel.get_by_label('I manage these').check()
        button('Check all nodes').click()
        button('Android pool').click()
        encrypt = panel.get_by_label('Encrypt the Android pool')
        expect(encrypt).to_be_checked()
        encrypt.uncheck()
        selection = panel.get_by_label('Trojan row numbers in import order')
        expect(selection).to_have_value('1,2')
        selection.fill('2,1')
        button('Review Android pool').click()
        save = button('Recheck and download pool.txt')
        expect(save).to_be_disabled()
        panel.get_by_label('I manage these').check()
        panel.get_by_label('The file includes').check()
        expect(save).to_be_disabled()
        panel.get_by_label('I understand that the Android').check()
        with page.expect_download() as downloaded, page.expect_response('**/api/node-port') as response:
            save.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(downloaded.value.suggested_filename, 'pool.txt')
        self.assertEqual(downloaded.value.path().read_bytes(), EXPORT)
        self.assertNotIn(nodes._USER, page.content())
        self.assertNotIn(nodes._SERVER, page.content())
        self.assertEqual(self.probe.call_count, 5)
