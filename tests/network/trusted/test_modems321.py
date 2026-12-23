"""USB group startup races with synthetic NM/MM observations and loopback only."""
from http.client import HTTPException
import socket
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.network.trusted import modems_port as port
from tests.network.trusted import test_modems236 as group


class GroupStartup(unittest.TestCase):
    def setUp(self):
        self.case = group.Group()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def after_reservation(self, change):
        reserved = []
        original = port._Port.reserve

        async def reserve(listener):
            await original(listener)
            server = listener.server
            server.start_serving = AsyncMock(wraps=server.start_serving)
            reserved.append(server)
            if len(reserved) == 2:
                change()

        self.enterContext(patch.object(port._Port, 'reserve', reserve))
        return reserved

    def rejected(self, change):
        c = self.case
        for spec in c.specs.values():
            spec.update(seconds=1, resume_seconds=1)
        reserved = self.after_reservation(change)
        with patch.object(port, '_bound', side_effect=lambda route: socket.socket()):
            self.assertEqual(c.rejected(c.data), 'mobile_path_mismatch')
        self.assertEqual(len(reserved), 2)
        for server in reserved:
            server.start_serving.assert_not_awaited()
            self.assertFalse(server.sockets)

    def test_replacement_behind_same_interface_and_source_aborts_whole_group(self):
        self.rejected(lambda: self.case.devices[1].update(DeviceId='3' * 40, DeviceIdentifier='3' * 40))

    def test_new_activation_of_second_profile_needs_another_review(self):
        c = self.case

        def reconnect():
            c.active[1] = c.active[1].removesuffix('/2') + '/12'
            c.devices[2]['ActiveConnection'] = c.active[1]

        self.rejected(reconnect)

    def test_route_change_without_device_change_aborts_whole_group(self):
        self.rejected(lambda: self.case.rows['wwan2'][0].update(gateway='10.0.2.5'))

    def test_swapped_usb_positions_cannot_exchange_reviewed_ports(self):
        one, two = self.case.devices.values()

        def swap():
            one['Device'], two['Device'] = two['Device'], one['Device']

        self.rejected(swap)

    def test_primary_change_preserves_both_reviewed_routes(self):
        c = self.case
        self.after_reservation(lambda: setattr(c, 'primary', c.active[1]))
        first, second = c.run_group()
        for pair in (first, second):
            c.fetch(c.session(*pair))
        self.assertEqual([iface for iface, _ in c.dials], ['wwan1', 'wwan2'])
        for slot, pair in enumerate((first, second), 1):
            c.devices[slot]['Apn'] = 'changed.invalid'
            with self.assertRaises((OSError, HTTPException)):
                c.fetch(c.session(*pair))
            c.stopped(slot, 'mobile_path_mismatch', pair[0])
        self.assertEqual(c.events.get(timeout=3), 3)
