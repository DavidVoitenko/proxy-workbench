"""One loopback-only input for a measured personal UDP service."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import udp as vpn_udp
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_udp_device170 as source


SERVER = '93.184.216.34'  # Test data only. The transport is synthetic.
SETTINGS = ((SERVER, 9107), source.SETTINGS[1])
SERVICE = SERVER + ':5090'


class LocalPort(unittest.TestCase):
    add = source.MeasuredDevice.add
    record = source.MeasuredDevice.record
    refused = source.MeasuredDevice.refused

    def setUp(self):
        source.MeasuredDevice.setUp(self)
        self.settings.return_value = SETTINGS
        self.args = dict(self.export, udp_target=SERVICE, confirm_service=True)
        del self.args['destination_policy']
        self.local = dict(self.args, udp_local_port=54901, confirm_local=True)
        source.MeasuredDevice.transcript(self)

    def test_exact_authorization_and_no_other_targets(self):
        self.refused(self.local, 'udp_unavailable')
        self.assertEqual(self.action(self.probe)['result'], 'passed')
        for bad in (1, 49151, -1, 65536, False, '54901', 54901.0, {}, []):
            self.refused(dict(self.local, udp_local_port=bad), 'invalid_target')
        for bad in (False, None, 1, 'true'):
            self.refused(dict(self.local, confirm_local=bad), 'confirmation_required')
        self.refused(dict(self.local, udp_local_port=None), 'confirmation_required')
        self.refused(dict(self.args, udp_local_port=54901), 'confirmation_required')
        self.refused(dict(self.local, udp_target=SERVER + ':9107'), 'invalid_target')
        self.refused(dict(self.local, udp_target='93.184.216.35:5090'), 'invalid_target')
        self.refused(dict(self.local, listen='0.0.0.0'), 'invalid_request')
        self.refused(dict(self.export, udp_local_port=54901, confirm_local=True), 'invalid_request')
        self.refused(dict(self.local, format='links'), 'invalid_request')
        self.refused(dict(self.local, include_credentials=True), 'confirmation_required')

    def test_listener_only_in_one_explicit_file(self):
        self.action(self.probe)
        plain = json.loads(self.action(self.args)['content'])
        self.assertNotIn('listeners', plain)
        for port in (49152, 65535):
            doc = json.loads(self.action(dict(self.local, udp_local_port=port))['content'])
            self.assertFalse(doc['allow-lan'])
            self.assertEqual(doc.pop('listeners'), [dict(name='wb-service', type='tunnel', listen='127.0.0.1',
                                                          port=port, network=['udp'], target=SERVICE)])
            self.assertEqual(doc, plain)
        self.assertEqual(json.loads(self.action(self.args)['content']), plain)
        self.settings.return_value = None
        self.refused(self.local, 'udp_unavailable')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    record = source.MeasuredDevice.record

    def test_cancel_then_download_from_vpn_setup(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(vpn_udp, '_settings', return_value=SETTINGS))
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.now = time.time()
        item = self.desk.handle('preview', dict(text='socks5h://owner:dummy-password@peer.invalid:1080'))
        row, = self.desk.handle('import', dict(ticket=item['ticket'], storage='session', provider='Sample'))['items']
        self.record([{k: row[k] for k in ('id', 'revision', 'storage')}])
        source.MeasuredDevice.transcript(self)
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='Sample').first.check()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        trust.check()
        area = panel.locator('#vpn-udp-measurements')
        area.locator('summary').click()
        dialogs, exports = [], []

        def accept(dialog):
            dialogs.append(dialog.message)
            if len(dialogs) == 3:
                dialog.dismiss()
            else:
                dialog.accept()

        def exported(request):
            if request.url.endswith('/api/personal/vpn-preview') and request.post_data_json.get('action') == 'udp-export':
                exports.append(request.post_data_json)

        self.page.on('dialog', accept)
        self.page.on('request', exported)
        button(area, 'Check UDP once').click()
        expect(panel.locator('.vpn-udp')).to_contain_text('Exits that passed the UDP test · 1')
        trust.check()
        area.locator('input[type=text]').fill(SERVICE)
        area.get_by_role('spinbutton').fill('54901')
        save = button(area, 'Save Clash for one UDP service')
        save.click()
        self.assertIn('127.0.0.1:54901', dialogs[-1])
        self.assertIn(SERVICE, dialogs[-1])
        self.assertFalse(exports)
        with self.page.expect_download() as downloaded:
            save.click()
        self.assertEqual(len(exports), 1)
        self.assertTrue(exports[0]['confirm_local'])
        self.assertEqual(downloaded.value.suggested_filename, 'udp-service.yaml')
        doc = json.loads(downloaded.value.path().read_bytes())
        self.assertEqual(doc['listeners'][0]['port'], 54901)
        self.assertEqual(doc['listeners'][0]['target'], SERVICE)
        self.assertNotIn('password', doc['proxies'][0])
