"""Chrome controls real loopback group and lab listeners backed by a non-forwarding peer."""
import os
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from tests.gateway import test_group_network_lab as fixtures
from tests.proxies.checks import test_personal_browser as browser
from tests.support.gateway_support import export_row


LAB = '/api/group-network-lab'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class StreamLabBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    _publish = fixtures.GroupNetworkLabTests._publish
    _start_upstream = fixtures.GroupNetworkLabTests._start_upstream
    _http_get = fixtures.GroupNetworkLabTests._http_get

    def setUp(self):
        # The shared offline fixture limits Chrome requests to this temporary desktop.
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.exports = self.home / 'exports'
        self.exports.mkdir(exist_ok=True)
        self.marker = b''.join(bytes([i]) * 1024 for i in range(64))
        self.visits = []
        self._publish([export_row(self._start_upstream(self.marker, visits=self.visits), country='DE')])
        self.normal = fixtures._free_port()
        response = self.server.client.post('/api/group-ports', json=dict(
            action='save', name='Stream lab', port=self.normal, country='DE'))
        self.assertEqual(response.status_code, 200)
        self.group = response.json()['groups'][0]['id']
        self.area = self.page.locator('#group-ports')
        self.page.locator('button.nav[data-tab=gateway]').click()
        self.power = self.area.locator(f'[data-group-action="power:{self.group}"]')
        self.power.click()
        self.area.get_by_role('button', name=f'Stop port · Stream lab · {self.normal}').wait_for()
        self.button(self.area, 'Unstable network test').click()
        self.info = self.area.get_by_role('status').filter(has_text='Unstable network test')
        self.profile = self.area.get_by_label('Network profile')

    def command(self, label, action):
        with self.page.expect_response(lambda r: r.url.endswith(LAB) and
                                       r.request.post_data_json['action'] == action) as received:
            self.button(self.area, label).click()
        self.assertEqual(received.value.status, 200)
        return received.value.json()

    def transfer(self, port):
        received = self._http_get(port, '/synthetic')
        self.assertTrue(received.startswith(b'HTTP/1.1 200'))
        self.assertTrue(received.split(b'\r\n\r\n', 1)[1] == self.marker)

    def test_stream_counters_poll_switch_return_and_stop(self):
        from playwright.sync_api import expect

        target = self.area.get_by_role('combobox', name='Group', exact=True)
        target.select_option(value=self.group)
        self.profile.select_option(value='stream-stalls')
        first = self.command('Start test', 'start')['session']
        self.assertEqual((first['group_id'], first['profile']), (self.group, 'stream-stalls'))
        self.assertNotEqual(first['listen_port'], self.normal)
        expect(self.info).to_contain_text(f"127.0.0.1:{first['listen_port']} · Intermittent stream delays")
        expect(self.info).to_contain_text('Simulated stalls 0 (0 ms)')
        self.transfer(first['listen_port'])
        self.transfer(self.normal)
        # Allow the ordinary five-second poll to refresh the live UI.
        expect(self.info).to_contain_text('Simulated stalls 1 (180 ms)', timeout=15000)
        measured = self.command('Refresh', 'status')['session']['counters']
        self.assertEqual((measured['connections_accepted'], measured['stream_stalls'], measured['stream_stall_ms']),
                         (1, 1, 180))
        self.assertGreater(measured['stream_jitter_ms'], 0)
        expect(self.info).to_contain_text(f"Added jitter {measured['stream_jitter_ms']} ms")
        self.page.locator('button.nav[data-tab=sources]').click()
        self.page.locator('button.nav[data-tab=gateway]').click()
        expect(self.info).to_contain_text('Simulated stalls 1 (180 ms)')
        self.profile.select_option(value='periodic-outage')
        switched = self.command('Switch test', 'switch')
        self.assertEqual(switched['last_summary']['counters']['stream_stalls'], 1)
        expect(self.info).not_to_contain_text('Simulated stalls')
        self.transfer(switched['session']['listen_port'])
        self.profile.select_option(value='stream-stalls')
        resumed = self.command('Switch test', 'switch')['session']
        self.assertNotEqual(first['binding'], resumed['binding'])
        expect(self.info).to_contain_text('Simulated stalls 0 (0 ms)')
        self.transfer(resumed['listen_port'])
        counters = self.command('Refresh', 'status')['session']['counters']
        self.assertEqual(counters['stream_jitter_ms'], measured['stream_jitter_ms'])
        expect(self.info).to_contain_text('Simulated stalls 1 (180 ms)')
        stopped = self.command('Stop test', 'stop')
        self.assertFalse(stopped['running'])
        self.assertEqual(stopped['last_summary']['counters']['stream_stalls'], 1)
        expect(self.info).not_to_contain_text('Simulated stalls')
        expect(self.button(self.area, 'Start test')).to_be_enabled()
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', resumed['listen_port']), timeout=1)
        self.transfer(self.normal)
        self.assertEqual(len(self.visits), 5)
        self.power.click()
        self.area.get_by_role('button', name=f'Start port · Stream lab · {self.normal}').wait_for()
