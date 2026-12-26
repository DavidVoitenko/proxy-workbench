"""Desktop discovery with simulated interfaces, datagrams and the usual service test session."""
from dataclasses import asdict, replace
import socket
import struct
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import elevated, elevated_host, elevated_linux, elevated_windows, nearby
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap
from proxy_workbench.unblock.service import strange
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_net_modes import web


LINK = nearby.Link(7, '192.168.0.10', 'fe80::2', 'first')
SSDP = (b'HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:DigitalSecurityCamera:1\r\n'
        b'USN: uuid:device\r\nLOCATION: http://example.org/never-follow\r\n\r\n')


def reply(service):
    labels = tuple((service + '.local').encode().split(b'.'))
    question = nearby._question(labels, 0)[12:]
    data = b'\x04name\xc0\x0c'
    return (struct.pack('!6H', 0, 0x8400, 1, 1, 0, 0) + question + b'\xc0\x0c' +
            struct.pack('!HHIH', 12, 1, 30, len(data)) + data)


class Discovery(unittest.TestCase):
    def test_compressed_ptr_answers_and_no_arbitrary_bytes_or_goodbyes(self):
        for service, category in nearby._SERVICES.items():
            data = reply(service)
            self.assertEqual(nearby._mdns(data), {category})
        for bad in (data[:-1], data[:12] + b'\xc0\x0c' + data[14:], data[:-10] + b'\0' * 10,
                    data[:2] + b'\0\0' + data[4:], b'', b'_airplay._tcp.local', reply('_unknown._tcp')):
            self.assertFalse(nearby._mdns(bad))
        self.assertFalse(nearby._ssdp(SSDP[:-2]))
        self.assertFalse(nearby._ssdp(SSDP.replace(b'USN:', b'OTHER:')))
        self.assertFalse(nearby._ssdp(b'NOTIFY * HTTP/1.1\r\n\r\n'))

    def test_scope_interface_hops_private_sources_and_deduplication(self):
        sockets = [mock.MagicMock() for _ in range(2)]
        four, six = sockets
        for sock in sockets:
            sock.__enter__.return_value = sock
        rows = [(reply('_googlecast._tcp'), ('192.168.0.5', 5353)), (SSDP, ('192.168.0.5', 1900)),
                (reply('_ipp._tcp'), ('203.0.113.3', 5353)), (reply('_ipp._tcp'), ('127.0.0.1', 5353)),
                (reply('_ipp._tcp'), (LINK.four, 5353)), (reply('_ipp._tcp'), ('8.8.8.8', 5353)),
                (SSDP + bytes(8192), ('192.168.0.7', 1900))]
        others = [(reply('_airplay._tcp'), ('fe80::8', 5353, 0, 7)), (SSDP, ('fe80::9', 1900, 0, 8)),
                  (SSDP, ('2001:4860:4860::8888', 1900, 0, 7))]
        four.recvfrom.side_effect = [*rows, OSError()]
        six.recvfrom.side_effect = [*others, OSError()]
        with mock.patch.object(socket, 'socket', side_effect=sockets), \
                mock.patch.object(nearby.select, 'select', side_effect=lambda read, *_: (read, [], [])), \
                mock.patch.object(socket, 'getaddrinfo', side_effect=AssertionError):
            self.assertEqual(nearby.discover(LINK, lambda: False),
                             dict(reason='found', count=2, kinds=['airplay', 'camera', 'cast']))
        four.bind.assert_called_once_with((LINK.four, 0))
        six.bind.assert_called_once_with((LINK.six, 0, 0, 7))
        four.setsockopt.assert_any_call(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(LINK.four))
        four.setsockopt.assert_any_call(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        six.setsockopt.assert_any_call(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, 7)
        six.setsockopt.assert_any_call(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_HOPS, 1)
        sent = {call.args[1] for sock in sockets for call in sock.sendto.call_args_list}
        self.assertEqual(sent, {('224.0.0.251', 5353), ('239.255.255.250', 1900),
                                ('ff02::fb', 5353, 0, 7), ('ff02::c', 1900, 0, 7)})
        for sock in sockets:
            sock.__exit__.assert_called_once()

    def test_limits_and_cleanup_on_flood_error_and_cancellation(self):
        for case in ('flood', 'error', 'cancel'):
            sock = mock.MagicMock()
            sock.__enter__.return_value = sock
            sock.recvfrom.return_value = (b'bad', ('10.0.0.2', 5353))
            if case == 'error':
                sock.sendto.side_effect = OSError()
            with mock.patch.object(socket, 'socket', return_value=sock), \
                    mock.patch.object(nearby.select, 'select', return_value=([sock], [], [])), \
                    mock.patch.object(nearby.time, 'monotonic', return_value=10):
                found = nearby.discover(replace(LINK, six=''), lambda: case == 'cancel' and sock.sendto.called)
            self.assertEqual(found['reason'], 'blocked' if case == 'error' else 'quiet')
            self.assertEqual(sock.recvfrom.call_count, 256 if case == 'flood' else 0)
            if case == 'cancel':
                sock.sendto.assert_called_once()
            sock.__exit__.assert_called_once()

    def test_reject_public_tunnel_and_untrusted_sources(self):
        service = mock.Mock()
        service.options.return_value = dict(strange_on=True)
        service.strange.read.return_value = strange.Place('first', False, object())
        with mock.patch.object(nearby, 'route_addresses', return_value=(LINK.four,)) as routes, \
                mock.patch.object(nearby.sys, 'platform', 'linux'), \
                mock.patch.object(elevated, '_linux_link', return_value='eth0'), \
                mock.patch.object(elevated, '_tunnel', return_value=None) as tunnel, \
                mock.patch.object(socket, 'if_nametoindex', return_value=7), \
                mock.patch.object(portmap, 'local_address', return_value=LINK.six):
            self.assertIsNone(nearby._link(service))
            service.strange.read.return_value = strange.Place('first', True, object())
            self.assertEqual(nearby._link(service), LINK)
            tunnel.return_value = 'tun0'
            self.assertIsNone(nearby._link(service))
            tunnel.return_value = None
            for address in ('8.8.8.8', '127.0.0.1', '198.18.0.1', '224.0.0.251', '100.64.0.1'):
                routes.return_value = (address,)
                self.assertIsNone(nearby._link(service))


class Profiles(unittest.TestCase):
    def test_privileged_profile_preserves_dns_and_excludes_only_discovery_and_link_local(self):
        node = web('Test')
        for platform in ('macos', 'linux', 'windows'):
            for home in (True, False):
                options = profile.Options(platform=platform, tun=True, nearby=True, direct_private=home,
                                          near_dns=['192.168.0.1'], bypass_addresses=['203.0.113.9'])
                request = dict(options=asdict(options), nodes=[dict(name=node.name, options=node.options, source=node.source)],
                               listen=8899, port=8899)
                with mock.patch.object(elevated_host, 'PLATFORM', platform), \
                        mock.patch.object(elevated_host, 'has_ipv6', return_value=True):
                    result, parsed = elevated_host.configuration(request)
                self.assertEqual(parsed.direct_private, home)
                self.assertFalse(result['allow-lan'])
                self.assertTrue(result['tun']['strict-route'])
                self.assertEqual(result['tun']['dns-hijack'], ['any:53', 'tcp://any:53'])
                self.assertEqual(result['rules'][0], 'DST-PORT,53,REJECT')
                self.assertNotIn('192.168.0.1', str(result['dns']))
                self.assertNotIn('system', result['dns']['direct-nameserver'])
                routes = set(result['tun']['route-exclude-address'])
                expected = {'224.0.0.251/32', '239.255.255.250/32', 'ff02::fb/128', 'ff02::c/128', 'fe80::/10'}
                self.assertEqual(routes, {*profile.ROUTE_PROBES, '203.0.113.9/32'} | (expected if home else set()))
                if home:
                    self.assertIn('AND,((NETWORK,UDP),(RULE-SET,private-networks,no-resolve)),REJECT', result['rules'])
                else:
                    self.assertIn('IP-CIDR,192.168.0.0/16,REJECT,no-resolve', result['rules'])
                    self.assertIn('IP-CIDR6,ff00::/8,REJECT,no-resolve', result['rules'])
                    self.assertNotIn('private-networks', result['rule-providers'])

    def test_existing_walls_close_both_families_and_keep_dns_first(self):
        for home in (True, False):
            linux = elevated_linux.filters((), home)
            mac = elevated_host.MacWall().rules((), home, 'utun2')
            win = elevated_windows.Wall('test')
            with mock.patch.object(win, '_call'), mock.patch.object(win, 'clear'), \
                    mock.patch.object(win, '_network', side_effect=str) as allowed, mock.patch.object(win, '_add') as add:
                win.build((), home, None)
            for net in ('192.168.0.0/16', '224.0.0.0/4', 'fe80::/10', 'ff00::/8'):
                self.assertEqual(([('to', net)], elevated_linux.ACCEPT) in linux, home)
                self.assertEqual(net in mac.partition('port 53')[2], home)
                self.assertEqual(mock.call(net) in allowed.call_args_list, home)
            self.assertTrue(any(('port', 53) in rules and verdict == elevated_linux.DROP for rules, verdict in linux[:5]))
            self.assertIn('block return out quick on ! lo0 proto { tcp, udp } to any port 53', mac)
            self.assertEqual(sum(call.args[1] == 9 for call in add.call_args_list), 4)

    def test_incompatible_bypass_and_invalid_types_fail_closed(self):
        with self.assertRaises(UnblockError):
            profile.Options(nearby=1)
        with self.assertRaisesRegex(UnblockError, 'kill_switch_unavailable'):
            options = profile.Options(tun=True, nearby=True, mode='blocked', desync_port=1234)
            profile.build([web('Test')], options, mixed_port=8899)


class Actions(base.Case):
    def setUp(self):
        super().setUp()
        self.link = self.enterContext(mock.patch.object(nearby, '_link', return_value=LINK))
        self.search = self.enterContext(mock.patch.object(nearby, 'discover', return_value=dict(reason='quiet')))

    def check(self):
        return self.ok('nearby.check', agree=True)

    def change(self, choice, **more):
        return self.ok('nearby.change', choice=choice, agree=True, **more)

    def test_check_is_explicit_device_only_and_does_not_change_the_rules(self):
        self.assertEqual(self.ok('nearby.status')['mode'], 'normal')
        self.assertEqual(self.act('nearby.check', agree=False)['code'], 'confirm_required')
        self.assertEqual(self.act('nearby.check', agree=1)['code'], 'invalid_request')
        self.assertEqual(self.check()['reason'], 'device')
        self.connect()
        self.assertEqual(self.check()['reason'], 'device')
        self.link.assert_not_called()
        self.search.assert_not_called()

    def test_apply_and_restore_exact_profile_on_the_same_session(self):
        self.connect(device=True, kill_switch=False)
        session = self.sessions[-1]
        before = session.loaded
        reply = self.check()
        self.assertEqual(session.loaded, before)
        self.assertEqual(self.change('home', confirm=reply['confirm'])['reason'], 'home')
        self.assertTrue(session.loaded.nearby and session.loaded.direct_private and session.held)
        self.assertEqual(self.ok('nearby.status')['mode'], 'home')
        self.assertEqual(self.act('nearby.change', choice='home', agree=True, confirm=reply['confirm'])['code'], 'confirm_expired')
        self.change('normal')
        self.assertEqual(session.loaded, before)
        self.assertFalse(session.held)
        self.assertEqual(self.sessions, [session])

    def test_closed_even_after_restart_no_discovery_no_silent_open(self):
        self.service.private.set(options={'unknown_old_setting': True, 'kill_switch': False})
        self.change('closed')
        self.service.close()
        self.service = self.make()
        self.connect(device=True)
        session = self.sessions[-1]
        self.assertTrue(session.held)
        self.assertFalse(session.loaded.direct_private)
        self.assertEqual(self.check()['reason'], 'closed')
        self.search.assert_not_called()
        self.link.assert_not_called()
        self.assertEqual(self.act('nearby.change', choice='normal', agree=False)['code'], 'confirm_required')
        self.assertTrue(self.service.private.get('options')['unknown_old_setting'])
        self.change('normal')
        self.assertFalse(session.loaded.nearby)
        self.assertFalse(session.held)

    def test_stale_fix_and_move_to_another_router(self):
        self.connect(device=True)
        confirm = self.check()['confirm']
        self.link.return_value = replace(LINK, sign='second')
        self.assertEqual(self.change('home', confirm=confirm)['reason'], 'changed')
        self.assertFalse(self.sessions[-1].loaded.nearby)
        self.change('home', confirm=self.check()['confirm'])
        self.link.return_value = None
        base.until(lambda: self.ok('nearby.status')['mode'] == 'closed')
        self.assertFalse(self.sessions[-1].loaded.direct_private)
        self.assertEqual(self.check()['reason'], 'closed')

    def test_protection_outage_and_disabled_discovery(self):
        self.connect(device=True)
        settings = self.service.connection.settings
        for wishes in (dict(hide_address=True), dict(shield='two'), dict(only='tor'), dict(shield='sealed'),
                       dict(chain=['first', 'second']), dict(strict_network=True)):
            with mock.patch.dict(settings, wishes):
                self.assertEqual(self.check()['reason'], 'protected')
        with mock.patch.object(self.service.connection, 'holding', True):
            self.assertEqual(self.check()['reason'], 'offline')
        self.search.assert_not_called()
        self.link.assert_not_called()

    def test_failed_reload_does_not_claim_isolation(self):
        self.connect(device=True, kill_switch=False)
        session = self.sessions[-1]
        with mock.patch.object(session, 'change', side_effect=UnblockError('kill_switch_unavailable')):
            self.assertFalse(self.act('nearby.change', choice='closed', agree=True)['ok'])
        self.assertEqual(self.ok('nearby.status')['mode'], 'normal')
        self.assertFalse(session.held)
