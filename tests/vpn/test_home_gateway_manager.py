"""Unit tests for desktop home gateway discovery, preflight refusals, manager, and UI helpers."""
from __future__ import annotations

import asyncio
import errno
import socket
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proxy_workbench.gateway import lan
from proxy_workbench.vpn import home_devices
from proxy_workbench.vpn.home import desktop, discovery, manager


HOST = '192.168.10.5'
NET = '192.168.10.0/24'
DEV = '192.168.10.40'
IDENT = 'b' * 16
CARD = lan.Interface('en0', NET, (1,))


def _state(*, hide=False, shield='one', level='one', now=None, source='personal', enabled=True, way=None):
    return dict(
        ok=True,
        options=dict(hide_address=hide, shield=shield, kill_switch=False, strict_network=False),
        session=dict(way=way, device=False, phase='stopped', stopping=False, kill_switch=False),
        shield=dict(level=level, now=now),
        many=dict(ports=dict(rows=[dict(port=19101, id=IDENT, state='on', address='127.0.0.1:19101')])),
        nodes=[dict(id=IDENT, name='My Server', source=source, enabled=enabled, kind='vless', security='tls')],
    )


class DiscoveryTests(unittest.TestCase):
    def test_arp_parsing_filters_subnet_host_incomplete_and_drops_macs(self):
        sample = (
            'IP address       HW type     Flags       HW address            Mask     Device\n'
            '192.168.10.40    0x1         0x2         aa:bb:cc:dd:ee:ff     *        en0\n'
            '192.168.10.5     0x1         0x2         11:22:33:44:55:66     *        en0\n'
            '192.168.10.99    0x1         0x0         00:00:00:00:00:00     *        en0\n'
            '? (192.168.10.55) at (incomplete) on en0\n'
            '192.168.10.60    0x1         0x2         de:ad:be:ef:00:01     *        en0\n'
            '10.0.0.2         0x1         0x2         aa:aa:aa:aa:aa:aa     *        en0\n'
            '192.168.10.255   0x1         0x2         ff:ff:ff:ff:ff:ff     *        en0\n'
            '192.168.10.71    0x0         0x0         00-00-00-00-00-00     dynamic  en0\n'
            '192.168.10.72 dev en0 FAILED\n'
        )
        found = discovery.arp_neighbors(HOST, NET, reader=lambda: sample)
        self.assertEqual(found, ['192.168.10.40', '192.168.10.60'])
        rows = discovery.discover_devices(HOST, NET, probe_lan=False, arp_reader=lambda: sample)
        self.assertEqual(rows, [
            dict(address='192.168.10.40', kind='device', label=''),
            dict(address='192.168.10.60', kind='device', label=''),
        ])
        for row in rows:
            self.assertNotIn('mac', row)

    def test_mdns_and_ssdp_hints_and_qu_bit(self):
        q = discovery._mdns_query(b'_airplay._tcp.local', 3)
        _, _, _, _, _, _ = struct.unpack_from('!6H', q)
        self.assertEqual(struct.unpack_from('!HH', q, len(q) - 4), (12, 0x8001))
        name = b'\x08_airplay\x04_tcp\x05local\x00'
        target = b'\x02tv' + name
        resp = struct.pack('!6H', 3, 0x8400, 1, 1, 0, 0) + name + struct.pack('!HH', 12, 1) + name + struct.pack('!HHIH', 12, 1, 60, len(target)) + target
        self.assertEqual(discovery._mdns_hint(resp), ('tv', 'AirPlay'))
        ssdp = (
            b'HTTP/1.1 200 OK\r\n'
            b'ST: urn:dial-multiscreen-org:service:dial:1\r\n'
            b'USN: uuid:1234\r\n\r\n'
        )
        self.assertEqual(discovery._ssdp_hint(ssdp), ('tv', 'Smart TV'))

    def test_ipv6_detection_ignores_link_local_and_fake_ip(self):
        self.assertFalse(discovery._has_routable_ipv6('inet6 fe80::1%en0 prefixlen 64'))
        self.assertFalse(discovery._has_routable_ipv6('inet6 ::1 prefixlen 128'))
        self.assertFalse(discovery._has_routable_ipv6('inet6 fdfe:dcba:9876::1 prefixlen 126'))
        self.assertTrue(discovery._has_routable_ipv6('inet6 2001:db8::10 prefixlen 64'))
        netsh_local = (
            'Interface 11: Wi-Fi\n'
            'Addr Type  DAD State   Valid Life Pref. Life Address\n'
            '---------  ----------- ---------- ---------- -------------------------\n'
            'Other      Preferred   infinite   infinite   fe80::1234%11\n'
        )
        netsh_global = netsh_local + 'Public     Preferred   1h         1h         2001:db8::99\n'
        self.assertFalse(discovery._has_routable_ipv6_windows(netsh_local, 'Wi-Fi'))
        self.assertTrue(discovery._has_routable_ipv6_windows(netsh_global, 'Wi-Fi'))
        self.assertFalse(discovery._has_routable_ipv6_windows(netsh_global, 'Ethernet'))
        # macOS netstat ignoring utun* default routes when interface_name is omitted.
        fake_netstat = 'default fe80::%utun0 UGcIg utun0\n'
        with mock.patch.object(discovery.sys, 'platform', 'darwin'), \
                mock.patch.object(discovery, '_run_readonly', return_value=fake_netstat):
            self.assertFalse(discovery.check_ipv6_on(''))
        with mock.patch.object(discovery.sys, 'platform', 'darwin'), \
                mock.patch.object(discovery, '_run_readonly', return_value=fake_netstat + 'default fe80::1%en0 UGcg en0\n'):
            self.assertTrue(discovery.check_ipv6_on(''))

    def test_check_ports_free_distinguishes_taken_and_needs_rights(self):
        def fake_bind(addr):
            port = addr[1]
            if port == 53:
                raise OSError(errno.EACCES, 'denied')
            if port == 80:
                raise OSError(errno.EADDRINUSE, 'in use')

        sock = mock.MagicMock()
        sock.bind.side_effect = fake_bind
        with mock.patch.object(socket, 'socket', return_value=sock):
            result = discovery.check_ports_free(HOST, (53, 80, 443))
        self.assertEqual(result['taken'], [80])
        self.assertEqual(result['needs_rights'], [53])


class PreflightAndNumbersTests(unittest.TestCase):
    def test_network_numbers_returns_four_values(self):
        nums = desktop.network_numbers(HOST, NET, DEV)
        self.assertEqual(nums, dict(
            device_ip=DEV, subnet_mask='255.255.255.0', prefix_length=24, gateway=HOST, dns=HOST,
        ))
        for bad in (HOST, '192.168.10.0', '192.168.10.255', '10.0.0.5'):
            with self.assertRaises(ValueError):
                desktop.network_numbers(HOST, NET, bad)

    def test_preflight_refuses_ports_wifi_ipv6_protection_and_strangers(self):
        issues = desktop.preflight(
            HOST, CARD, [DEV], _state(hide=True, source='public'),
            mode='web', server_id=IDENT, accept_strangers=False,
            ipv6_check=lambda _: True,
            port_check=lambda _h, _p: dict(taken=[53, 443], needs_rights=[80]),
            wifi_check=lambda _h, _n, _i: dict(kind='public', reasons=['open_wifi']),
            forwarding_check=lambda _: True,
        )
        codes = {item['code'] for item in issues}
        self.assertEqual(codes, {'protected', 'foreign_wifi', 'ipv6_enabled', 'forwarding_on', 'port_taken', 'needs_rights', 'stranger_server'})
        port_item = next(item for item in issues if item['code'] == 'port_taken')
        self.assertEqual(port_item['ports'], [53, 443])
        # Reject personal server without TLS/Reality/WireGuard.
        plain_state = _state()
        plain_state['nodes'][0]['security'] = 'none'
        issues_plain = desktop.preflight(
            HOST, CARD, [DEV], plain_state,
            mode='web', server_id=IDENT, accept_strangers=False,
            ipv6_check=lambda _: False,
            port_check=lambda _h, _p: dict(taken=[], needs_rights=[]),
            wifi_check=lambda _h, _n, _i: dict(kind='unknown', reasons=[]),
            forwarding_check=lambda _: False,
        )
        self.assertEqual([i['code'] for i in issues_plain], ['no_server'])
        # Reject when whole-computer VPN (`session.device=True`) is active.
        dev_state = _state()
        dev_state['session']['device'] = True
        issues_dev = desktop.preflight(
            HOST, CARD, [DEV], dev_state,
            mode='web', server_id=IDENT, accept_strangers=False,
            ipv6_check=lambda _: False,
            port_check=lambda _h, _p: dict(taken=[], needs_rights=[]),
            wifi_check=lambda _h, _n, _i: dict(kind='unknown', reasons=[]),
            forwarding_check=lambda _: False,
        )
        self.assertEqual([i['code'] for i in issues_dev], ['protected'])

    def test_preflight_passes_when_all_safe(self):
        issues = desktop.preflight(
            HOST, CARD, [DEV], _state(),
            mode='web', server_id=IDENT, accept_strangers=False,
            ipv6_check=lambda _: False,
            port_check=lambda _h, _p: dict(taken=[], needs_rights=[]),
            wifi_check=lambda _h, _n, _i: dict(kind='unknown', reasons=[]),
            forwarding_check=lambda _: False,
        )
        self.assertEqual(issues, [])

    def test_last_seen_text_and_summary(self):
        self.assertIn('not seen', home_devices.last_seen_text(None).lower() + home_devices.last_seen_text(None))
        self.assertIn('12', home_devices.last_seen_text(12))
        self.assertIn('2', home_devices.last_seen_text(125))
        summary = home_devices.desktop_summary(dict(running=True, mode='web', last_seen={DEV: 9}))
        self.assertIn('9', summary)


class ManagerTests(unittest.IsolatedAsyncioTestCase):
    def _fake_service(self, folder):
        svc = mock.Mock()
        svc.folder = Path(folder)
        svc.tools = {}

        async def hold(name, tool):
            svc.tools[name] = tool

        svc.hold = mock.AsyncMock(side_effect=hold)
        svc.state.return_value = _state()
        svc.entries.return_value = []
        svc.many.ports.view.return_value = dict(rows=[])
        svc.many.ports.add.return_value = dict(id=IDENT, port=19101, state='on')
        return svc

    async def test_start_refuses_without_ipv4_confirm_and_everything_gated_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = manager.HomeGatewayManager(self._fake_service(tmp))
            res = await mgr.start([DEV], server_id=IDENT, mode='web', ipv4_confirmed=False)
            self.assertFalse(res['started'])
            self.assertTrue(res['refused'])
            self.assertEqual(res['issues'][0]['code'], 'ipv4_confirm_required')

            with mock.patch.object(manager.elevated_home, 'everything_released', return_value=False):
                res_all = await mgr.start([DEV], server_id=IDENT, mode='everything', ipv4_confirmed=True)
            self.assertFalse(res_all['started'])
            self.assertEqual(res_all['issues'][0]['code'], 'everything_not_released')

    async def test_start_and_stop_put_everything_back(self):
        class FakeGateway:
            def __init__(self, home):
                self.home = home
                self.questions = mock.Mock()
                self.closed = False

            async def open(self):
                return None

            async def close(self):
                self.closed = True

            def last_seen(self):
                return {DEV: 4}

        with tempfile.TemporaryDirectory() as tmp:
            svc = self._fake_service(tmp)
            mgr = manager.HomeGatewayManager(svc)
            with mock.patch.object(manager, '_home_adapter', return_value=(HOST, CARD)), \
                    mock.patch.object(desktop, 'preflight', return_value=[]), \
                    mock.patch.object(desktop, 'Gateway', FakeGateway), \
                    mock.patch.object(desktop, '_server', return_value=IDENT), \
                    mock.patch.object(lan, 'interfaces', return_value={HOST: CARD}):
                started = await mgr.start([DEV], server_id=IDENT, mode='web', ipv4_confirmed=True)
                self.assertTrue(started['started'])
                self.assertIn('home_gateway', svc.tools)
                self.assertEqual(started['numbers'][0]['gateway'], HOST)
                st = mgr.status(include_preflight=False)
                self.assertTrue(st['running'])
                self.assertEqual(st['last_seen'], {DEV: 4})
                stopped = await mgr.stop()
                self.assertTrue(stopped['stopped'])
                self.assertTrue(stopped['tv_note'])
                self.assertNotIn('home_gateway', svc.tools)
                self.assertFalse(mgr.status(include_preflight=False)['running'])

    async def test_stop_preserves_journal_when_unprivileged_restore_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = self._fake_service(tmp)
            mgr = manager.HomeGatewayManager(svc)
            mgr._journal.record_before({
                'platform': 'macos', 'scope': 'home-gateway', 'pid': 1, 'interface': 'en0',
                'tun_interface': 'utun0', 'lan_host': HOST, 'lan_network': NET,
                'devices': [DEV], 'previous': {'ip_forwarding': 0, 'pf_anchor': 'com.apple/proxy-workbench-home-gateway'},
            })
            fake_ext = mock.Mock()
            fake_ext.forwarder.recover.side_effect = manager.UnblockError('device_failed')
            with mock.patch.object(manager.elevated_home, 'HomeExtension', return_value=fake_ext):
                stopped = await mgr.stop()
            self.assertTrue(stopped['stopped'])
            self.assertFalse(stopped['restored'])
            self.assertTrue(mgr._journal.needs_recovery())


if __name__ == '__main__':
    unittest.main()
