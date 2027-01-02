"""Who is at home, what stands in the way, and the low ports of the gateway for pages. Nobody is really asked here."""
from __future__ import annotations

import errno
from pathlib import Path
import socket
import struct
import unittest
from unittest import mock

from proxy_workbench.gateway.lan import Interface
from proxy_workbench.unblock.connection import controller, home_printer
from proxy_workbench.vpn.home import desktop, discovery

OWN, CARD = '192.168.1.10', Interface('en0', '192.168.1.0/24', (4,))
MAC = '''? (192.168.1.1) at aa:bb:cc:dd:ee:1 on en0 ifscope [ethernet]
? (192.168.1.10) at aa:bb:cc:dd:ee:2 on en0 ifscope permanent [ethernet]
? (192.168.1.60) at aa:bb:cc:dd:ee:3 on en0 ifscope [ethernet]
? (192.168.1.61) at (incomplete) on en0 ifscope [ethernet]
? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]
? (10.9.0.4) at aa:bb:cc:dd:ee:4 on en5 ifscope [ethernet]
? (224.0.0.251) at 1:0:5e:0:0:fb on en0 ifscope permanent [ethernet]
'''
WINDOWS = '''
Schnittstelle: 192.168.1.10 --- 0x4
  Internetadresse       Physische Adresse     Typ
  192.168.1.1           aa-bb-cc-dd-ee-01     dynamisch
  192.168.1.60          aa-bb-cc-dd-ee-03     dynamisch
  192.168.1.255         ff-ff-ff-ff-ff-ff     statisch
  224.0.0.22            01-00-5e-00-00-16     statisch
'''
LINUX = '''IP address       HW type     Flags       HW address            Mask     Device
192.168.1.60     0x1         0x2         aa:bb:cc:dd:ee:03     *        eth0
192.168.1.77     0x1         0x0         00:00:00:00:00:00     *        eth0
'''


def announcement(service):
    name = b''.join(bytes([len(part)]) + part for part in service.encode().split(b'.')) + b'\0'
    data = b'\x07Kitchen' + name
    return struct.pack('!6H', 0, 0x8400, 0, 1, 0, 0) + name + struct.pack('!HHIH', 12, 1, 120, len(data)) + data


class Neighbours(unittest.TestCase):
    def test_the_table_of_each_system_gives_addresses_of_this_home_only(self):
        for text, wanted in ((MAC, ['192.168.1.1', '192.168.1.60']), (WINDOWS, ['192.168.1.1', '192.168.1.60']),
                             (LINUX, ['192.168.1.60']), ('', []), ('garbage 999.1.1.1', [])):
            self.assertEqual(discovery.arp_neighbors(OWN, CARD.network, reader=lambda text=text: text), wanted)

    def test_televisions_come_first_and_no_hardware_address_is_kept(self):
        hints = {'192.168.1.60': ('tv', 'Chromecast'), '192.168.1.90': ('screen', '')}
        with mock.patch.object(discovery, '_probe_mdns_ssdp', return_value=hints):
            rows = discovery.discover_devices(OWN, CARD.network, probe_lan=True, arp_reader=lambda: MAC)
        self.assertEqual([row['address'] for row in rows], ['192.168.1.60', '192.168.1.90', '192.168.1.1'])
        self.assertNotIn('aa:bb', repr(rows))

    def test_answers_are_read_by_their_service_and_never_by_a_name(self):
        self.assertEqual(discovery._mdns_hint(announcement('_googlecast._tcp.local')), ('tv', 'Chromecast'))
        self.assertEqual(discovery._mdns_hint(announcement('_androidtvremote2._tcp.local')), ('tv', 'Android TV'))
        for data in (announcement('_unknown._tcp.local'), announcement('_airplay._tcp.local')[:-9], b'', b'\0' * 40, b'\xc0' * 90):
            self.assertIsNone(discovery._mdns_hint(data))
        answer = b'HTTP/1.1 200 OK\r\nST: %s\r\nUSN: uuid:1\r\nLOCATION: http://192.168.1.60/x\r\n\r\n'
        self.assertEqual(discovery._ssdp_hint(answer % b'urn:dial-multiscreen-org:service:dial:1'), ('screen', ''))
        self.assertIsNone(discovery._ssdp_hint(answer % b'urn:schemas-upnp-org:device:InternetGatewayDevice:1'))


class Internet6(unittest.TestCase):
    def ask(self, platform, text, card=CARD):
        calls = []
        with mock.patch.object(discovery.sys, 'platform', platform), mock.patch.object(
                discovery, '_run_readonly', lambda argv: calls.append(argv) or text):
            return discovery.check_ipv6_on(card), calls

    def test_only_an_address_of_the_internet_on_this_card_counts(self):
        mac = 'en0: flags=8863<UP>\n\tinet6 fe80::1%en0 prefixlen 64 secured scopeid 0xb\n\tinet6 {} prefixlen 64 autoconf\n'
        for address, wanted in (('2a02:6b8::5', True), ('2001:db8::1', True), ('fd00::5', False), ('fdfe:dcba:9876::1', False)):
            found, calls = self.ask('darwin', mac.format(address))
            self.assertEqual((found, calls), (wanted, [['/sbin/ifconfig', 'en0']]))
        windows = 'Adresse {} Parameters\n  Öffentlich   Bevorzugt   6d23h   {}\n  Andere  Bevorzugt  infinite fe80::1234:5678%4\n'
        for address, wanted in (('2a02:6b8:c000::5', True), ('fd12:3456::1', False)):
            found, calls = self.ask('win32', windows.format(address, address))
            self.assertEqual((found, calls[0][-1]), (wanted, 'interface=4'))
        # The adapter of the VPN has a way for IPv6 too. It belongs to another card, so nobody is asked about it.
        self.assertEqual(self.ask('darwin', '')[0], False)


class LowPorts(unittest.TestCase):
    """The system decides who gets 53, 80 and 443. Only what we ask of it is looked at."""

    def sockets(self, platform, error=None):
        made = []

        def make(family, kind):
            sock = mock.Mock(kind=kind)
            sock.bind.side_effect = error
            made.append(sock)
            return sock

        self.enterContext(mock.patch.object(desktop.sys, 'platform', platform))
        self.enterContext(mock.patch.object(desktop.socket, 'socket', make))
        self.enterContext(mock.patch.object(desktop.socket, 'SO_EXCLUSIVEADDRUSE', -5, create=True))
        self.enterContext(mock.patch.object(desktop.lan, 'interfaces', lambda: {OWN: CARD}))
        return made

    def test_macos_names_the_card_because_it_refuses_an_address(self):
        made = self.sockets('darwin')
        desktop.bound(OWN, socket.SOCK_STREAM, 443)
        made[0].setsockopt.assert_called_once_with(socket.IPPROTO_IP, 25, 4)
        made[0].bind.assert_called_once_with(('', 443))
        self.assertLess(made[0].mock_calls.index(mock.call.setsockopt(socket.IPPROTO_IP, 25, 4)),
                        made[0].mock_calls.index(mock.call.bind(('', 443))))
        desktop.bound(OWN, socket.SOCK_STREAM, 8443)
        made[1].bind.assert_called_once_with((OWN, 8443))
        with self.assertRaises(OSError):                    # Without the card it would be open for every network.
            desktop.bound('192.168.1.99', socket.SOCK_STREAM, 443)
        self.assertFalse(made[2].bind.called)
        made[2].close.assert_called_once_with()

    def test_other_systems_bind_the_address(self):
        for platform in ('linux', 'win32'):
            made = self.sockets(platform)
            desktop.bound(OWN, socket.SOCK_DGRAM, 53)
            made[0].bind.assert_called_once_with((OWN, 53))

    def test_a_port_of_another_program_and_a_missing_right_are_told_apart(self):
        for platform, number, wanted in (
                ('linux', errno.EACCES, dict(taken=[], needs_rights=[53, 80, 443])),
                ('linux', errno.EADDRINUSE, dict(taken=[53, 80, 443], needs_rights=[])),
                ('win32', errno.EACCES, dict(taken=[53, 80, 443], needs_rights=[]))):
            with self.subTest(platform=platform, number=number):
                self.sockets(platform, OSError(number, ''))
                self.enterContext(mock.patch.object(discovery.sys, 'platform', platform))
                self.assertEqual(discovery.check_ports_free(OWN), wanted)

    def test_linux_that_passes_packets_on_is_not_a_closed_gateway(self):
        files = {}
        with mock.patch.object(desktop.sys, 'platform', 'linux'), mock.patch.object(
                Path, 'read_text', lambda place, *_: files[str(place).replace('\\', '/')]):
            for everywhere, here, wanted in (('0', '0', False), ('1', '0', True), ('0', '1', True)):
                files.update({'/proc/sys/net/ipv4/ip_forward': everywhere + '\n', '/proc/sys/net/ipv4/conf/en0/forwarding': here + '\n'})
                self.assertIs(desktop._forwarding(CARD), wanted)


class Seen(unittest.TestCase):
    def test_connections_of_the_devices_only_and_only_with_an_answer(self):
        rows = [dict(id='c1', download=70, metadata=dict(sourceIP='192.168.1.60'), chains=['own', 'Open']),
                dict(id='c6', download=9, metadata=dict(sourceIP='192.168.1.60'), chains=['DIRECT']),     # A rule for a site.
                dict(id='c7', download=5, metadata=dict(sourceIP='192.168.1.61'), chains=['DIRECT', 'Open']),
                dict(id='c2', download=0, metadata=dict(sourceIP='192.168.1.60')),
                dict(id='c3', download=70, metadata=dict(sourceIP='192.168.1.99')),
                dict(id='c4', download='70', metadata=dict(sourceIP='192.168.1.61')), dict(id='c5'), 'x', None]
        core = controller.Controller.__new__(controller.Controller)
        with mock.patch.object(controller.Controller, '_object', lambda *_: dict(connections=rows)):
            self.assertEqual(core.received(('192.168.1.60', '192.168.1.61')), (
                {'192.168.1.60': {'c1': 70}}, {'192.168.1.60': {'c6': 9}, '192.168.1.61': {'c7': 5}}))


class Printers(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(home_printer, '_known', (float('-inf'), False)))

    def test_only_a_printer_behind_the_network_counts(self):
        for uri, wanted in (('dnssd://HP%20Laser._ipp._tcp.local/?uuid=1', True), ('ipp://printer.local:631/ipp/print', True),
                            ('socket://192.168.1.70', True), ('ipps://[fe80::1]/ipp', True), ('lpd://192.168.1.70/queue', True),
                            ('ipp://localhost:631/x', False), ('ipp://127.0.0.1:60000/', False), ('usb://HP/Laser', False),
                            ('file:///dev/null', False), ('ipp://', False), ('', False), ('http://[bad', False)):
            with self.subTest(uri=uri):
                self.assertIs(home_printer.at_home(uri), wanted)

    def test_cups_is_asked_once_in_a_while(self):
        for told, wanted in ((b'device for Desk: usb://HP/Laser\ndevice for My printer: x: dnssd://HP%20Laser._ipp._tcp.local/\n', True),
                             (b'device for Desk: usb://HP/Laser\n', False), (b'', False)):
            home_printer._known = (float('-inf'), False)
            with mock.patch.object(home_printer.sys, 'platform', 'darwin'), mock.patch.object(
                    home_printer.shutil, 'which', return_value='/usr/bin/lpstat'), mock.patch.object(
                    home_printer.subprocess, 'run', return_value=mock.Mock(stdout=told)) as run:
                self.assertEqual([home_printer.found(), home_printer.found()], [wanted, wanted])
                self.assertEqual(run.call_count, 1)

    def test_no_cups_no_printer(self):
        with mock.patch.object(home_printer.sys, 'platform', 'linux'), mock.patch.object(home_printer.shutil, 'which', return_value=None):
            self.assertIs(home_printer.found(), False)


if __name__ == '__main__':
    unittest.main()
