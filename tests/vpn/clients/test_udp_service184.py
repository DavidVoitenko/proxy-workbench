"""The application export grants one measured UDP route, never an address range."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import devices as vpn_devices
from tests.vpn import test_udp_device170 as source


class UdpService(unittest.TestCase):
    add = source.MeasuredDevice.add
    record = source.MeasuredDevice.record
    refused = source.MeasuredDevice.refused
    transcript = source.MeasuredDevice.transcript

    def setUp(self):
        source.MeasuredDevice.setUp(self)
        self.args = dict(self.export, udp_target=source.TARGET[0] + ':5090', confirm_service=True)
        del self.args['destination_policy']
        self.transcript()

    def test_exact_application_only_after_measurement(self):
        self.refused(self.args, 'udp_unavailable')
        self.assertEqual(self.action(self.probe)['result'], 'passed')
        saved = self.action(self.args)
        self.assertEqual(saved['filename'], 'udp-service.yaml')
        doc = json.loads(saved['content'])
        self.assertEqual(doc['rules'], ['NETWORK,TCP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
                         'AND,((NETWORK,UDP),(IP-CIDR,198.51.100.27/32,no-resolve),(DST-PORT,5090)),Personal',
                         'MATCH,REJECT'])
        self.assertTrue(doc['proxies'][0]['udp'])
        for key in ('username', 'password', 'listeners', 'DIRECT'):
            self.assertNotIn(key, saved['content'])
        with_login = dict(self.args, include_credentials=True, confirm_credentials=True)
        self.assertIn('dummy-password', self.action(with_login)['content'])
        self.refused(dict(with_login, confirm_credentials=False), 'confirmation_required')
        self.refused(dict(self.args, confirm_service=1), 'confirmation_required')
        self.refused(dict(self.args, destination_policy=source.POLICY), 'invalid_request')
        self.refused(dict(self.args, format='links'), 'invalid_request')

    def test_address_cannot_redirect_traffic(self):
        self.action(self.probe)
        for target in ('198.51.100.28:5090', '198.51.100.27:9107', '198.51.100.27:80',
                       '198.51.100.27:65536', '198.51.100.27:01234', 'service.invalid:5090',
                       '198.51.100.27:5090,extra', '127.0.0.1:5090', True, None, 1, []):
            self.refused(dict(self.args, udp_target=target), 'invalid_target')
        self.now += 3600
        self.refused(self.args, 'udp_unavailable', 'approval_expired', 'invalid_selection', 'unavailable')

    def test_denylist_rechecked_after_render(self):
        self.action(self.probe)
        render = vpn_devices.render_udp_selection

        def changed(*args, **kwargs):
            result = render(*args, **kwargs)
            (self.home / 'denylist.txt').write_text('socks5h://' + self.args['udp_target'])
            return result

        with patch.object(vpn_devices, 'render_udp_selection', side_effect=changed):
            self.refused(self.args, 'invalid_target')
