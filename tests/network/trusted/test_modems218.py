"""USB inventory privacy, profile selection and owner-only metered port diagnostics."""
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks as tn, networks_linux as linux
from tests.network.trusted import test_mobilewan216 as mobile
from tests.vpn.sharing.test_network_trust_port164 import PortFixture


def cli(*args, session=''):
    output = io.StringIO()
    status = tn.main(['modems', *map(str, args)], stdin=io.StringIO(session), stdout=output)
    return status, json.loads(output.getvalue())


class UsbProfiles(unittest.TestCase):
    def setUp(self):
        fixture = mobile.Association()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fields = fixture.fields
        self.reader = fixture.reader
        self.fields.update(ActiveConnections=[self.fields['PrimaryConnection']],
                           Device='/sys/devices/platform/dummy_hcd.0/usb1/1-1')
        self.original = self.reader._get
        self.reader._get = self.property_value
        self.enterContext(patch.object(linux, '_Reader', return_value=self.reader))

    def property_value(self, path, interface, name, signature, **kw):
        if interface == linux._MM + '.Modem' and name == 'State':
            self.assertEqual(signature, 'i')
            return 11
        return self.original(path, interface, name, signature, **kw)

    def test_only_connected_usb_profiles_and_safe_fields(self):
        self.assertEqual(cli(), (0, dict(applied=False, command='modems',
                                       profiles=[dict(slot=1, primary=True, kind='gsm')])))
        self.assertEqual(cli('--select', 1), (0, dict(applied=False, command='modems', selected=1, primary=True)))
        self.fields['Device'] = '/sys/devices/pci0000:00/platform/wwan0'
        self.assertEqual(cli()[1]['profiles'], [])
        self.assertEqual(cli('--select', 1)[1]['reason'], 'mobile_profile_missing')

    def test_select_does_not_read_an_unrelated_association(self):
        self.fields['Type'] = '802-11-wireless'
        with patch.object(self.reader, '_wifi', side_effect=AssertionError):
            self.assertEqual(cli('--select', 1)[1]['reason'], 'mobile_profile_missing')
        self.fields['Type'] = 'gsm'
        inventory = self.reader._usb()
        self.fields['PrimaryConnection'] = linux.nm._ROOT + '/ActiveConnection/2'
        self.fields['Type'] = '802-11-wireless'
        with patch.object(self.reader, '_usb', return_value=inventory), \
                patch.object(self.reader, '_wifi', side_effect=AssertionError):
            self.assertEqual(cli('--select', 1)[1]['reason'], 'network_ambiguous')

    def test_changed_device_or_daemon_and_ambiguous_routes_refuse(self):
        first = self.reader._usb()
        for changed in ((':1.30', *first[1:]), (*first[:2], {})):
            with patch.object(self.reader, '_usb', side_effect=[first, changed]):
                self.assertEqual(cli(), (3, dict(applied=False, command='modems', outcome='rejected',
                                                reason='network_ambiguous')))
        self.fields['ActiveConnections'] *= 2
        self.assertEqual(cli()[1]['reason'], 'network_ambiguous')
        self.fields['ActiveConnections'].pop()
        self.fields['DeviceIdentifier'] = '0' * 40
        self.assertEqual(cli('--select', 1)[1]['reason'], 'network_ambiguous')

    def test_session_never_echoed_and_no_implicit_gateway_selection(self):
        private = 'T' * 43
        raw = '{"api_port":80,"api_port":1,"api_token":"' + private + '"}'
        for args in (('--select', 0), ('--gateway', 4500), ('--select', 1, '--gateway', 0)):
            self.assertEqual(cli(*args, session=raw)[1]['reason'], 'invalid_arguments')
        result = cli('--select', 1, '--gateway', 4500, session=raw)
        self.assertEqual(result[1]['reason'], 'invalid_desktop_session')
        self.assertNotIn(private, str(result))


class MeteredDesktop(PortFixture):
    def setUp(self):
        super().setUp()
        self.link = dict(medium='cellular', name=None, anchors=[])
        self.route = b'1' * 32
        self.port = self.desk.listener.port
        self.session = json.dumps(dict(api_port=self.server.server.server_port, api_token=self.server.app.token))
        self.view = self.action('observe-live', confirm=True)
        self.enterContext(patch.object(linux, 'snapshot', side_effect=self.read))

    def read(self, seq, *, with_path, usb):
        usb.extend([dict(slot=1, kind='gsm', primary=False), dict(slot=2, kind='gsm', primary=True)])
        return tn.current_network(seq=seq, with_path=with_path)

    def check_port(self, slot):
        return cli('--select', slot, '--gateway', self.port, session=self.session)

    def test_meter_requires_consent_and_the_original_path(self):
        self.assertEqual(self.check_port(2)[1]['reason'], 'mobile_limit_required')
        self.action('limit-mobile', revision=self.view['revision'], port=self.port, confirm=True)
        self.assertEqual(self.check_port(1)[1]['reason'], 'mobile_not_primary')
        self.assertEqual(self.check_port(2), (0, dict(command='modems', applied=False, selected=2, matched=True)))
        self.route = b'2' * 32
        self.assertEqual(self.check_port(2)[1]['reason'], 'mobile_path_mismatch')
        self.assertTrue(self.action('status')['port']['paused'])
        self.route = b'1' * 32
        self.assertEqual(self.check_port(2)[1]['reason'], 'mobile_port_paused')

    def test_wrong_payload_or_lost_connection(self):
        for slot in (False, 0, '1', 65):
            self.action('inspect-mobile', confirm=True, slot=slot, port=self.port, status=400)
        self.action('inspect-mobile', confirm=False, slot=1, port=self.port, status=400)
        self.action('limit-mobile', revision=self.view['revision'], port=self.port, confirm=True)
        with patch.object(linux, 'snapshot', side_effect=ValueError('private')):
            self.assertEqual(self.check_port(2)[1]['reason'], 'mobile_path_unavailable')
        self.assertTrue(self.action('status')['port']['paused'])
