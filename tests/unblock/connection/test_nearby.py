"""Desktop discovery with simulated interfaces, datagrams and the usual service test session."""
import ctypes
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
        self.assertIn('_pdl-datastream._tcp', nearby._SERVICES)
        self.assertEqual(nearby._SERVICES['_pdl-datastream._tcp'], 'printer')
        for st, expected in ((b'urn:dial-multiscreen-org:service:dial:1', {'cast'}),
                             (b'urn:schemas-upnp-org:device:Chromecast:1', {'cast'}),
                             (b'urn:schemas-onvif-org:device:NetworkVideoTransmitter:1', {'camera'}),
                             (b'urn:custom:onvif:1', {'camera'})):
            data = b'HTTP/1.1 200 OK\r\nST: ' + st + b'\r\nUSN: uuid:x\r\n\r\n'
            self.assertEqual(nearby._ssdp(data), expected)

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
                expected = set(nearby.HOME_ROUTES)
                self.assertEqual(routes, {*profile.ROUTE_PROBES, '203.0.113.9/32'} | (expected if home else set()))
                for forbidden in ('100.64.0.0/10', '198.18.0.0/15', 'fc00::/7'):
                    self.assertNotIn(forbidden, routes)
                if home:
                    self.assertIn('AND,((NETWORK,UDP),(RULE-SET,private-networks,no-resolve)),REJECT', result['rules'])
                else:
                    self.assertIn('IP-CIDR,192.168.0.0/16,REJECT,no-resolve', result['rules'])
                    self.assertIn('IP-CIDR6,ff00::/8,REJECT,no-resolve', result['rules'])
                    self.assertNotIn('private-networks', result['rule-providers'])

    def test_route_deduplication_and_default_nearby_off_unchanged(self):
        node = web('Test')
        base_opts = profile.Options(platform='linux', tun=True, bypass_addresses=('192.168.0.0/16',))
        normal = profile.build([node], base_opts, mixed_port=8899)
        home = profile.build([node], replace(base_opts, nearby=True, direct_private=True), mixed_port=8899)
        self.assertEqual(normal['tun']['route-exclude-address'], ['192.168.0.0/16'])
        excluded = home['tun']['route-exclude-address']
        self.assertEqual(len(excluded), len(set(excluded)))
        self.assertEqual(set(excluded), set(nearby.HOME_ROUTES))
        self.assertEqual(profile.build([node], replace(base_opts, nearby=False), mixed_port=8899), normal)

    def test_existing_walls_close_both_families_and_keep_dns_first(self):
        for home in (True, False):
            linux = elevated_linux.filters((), home)
            mac = elevated_host.MacWall().rules((), home, 'utun2')
            win = elevated_windows.Wall('test')

            def win_call(name, *args):
                if name == 'FwpmGetAppIdFromFileName0':
                    ctypes.cast(args[1], ctypes.POINTER(ctypes.c_void_p)).contents.value = 1

            with mock.patch.object(elevated_windows, '_dll', return_value=mock.Mock()), \
                    mock.patch.object(win, '_call', side_effect=win_call), mock.patch.object(win, 'clear'), \
                    mock.patch.object(win, '_network', side_effect=str) as allowed, mock.patch.object(win, '_add') as add:
                win.build((), home, None)
            for net in ('192.168.0.0/16', '224.0.0.0/4', 'fe80::/10', 'ff00::/8'):
                self.assertEqual(([('to', net)], elevated_linux.ACCEPT) in linux, home)
                self.assertEqual(net in mac.partition('port 53')[2], home)
                self.assertEqual(mock.call(net) in allowed.call_args_list, home)
            self.assertTrue(any(('port', 53) in rules and verdict == elevated_linux.DROP for rules, verdict in linux[:5]))
            self.assertIn('block return out quick on ! lo0 proto { tcp, udp } to any port 53', mac)
            self.assertEqual(sum(call.args[1] == 9 for call in add.call_args_list), 4)

    def test_linux_multicast_policy_routing_and_server_load(self):
        from tests.unblock.connection.test_unblock_elevated import leaves, lookup, rules
        core = {4: rules([
            '9000: to 198.18.0.0/30 lookup 2022', '9001: not dport 53 lookup main suppress_prefixlength 0',
            '9001: iif pwbopen0 goto 9010', '9002: not iif lo lookup 2022', '9002: iif lo from 0.0.0.0 lookup 2022',
            '9010: nop']), 6: rules([
            '9000: not dport 53 lookup main suppress_prefixlength 0', '9000: iif lo from fdfe:dcba:9876::/126 lookup 2022',
            '9001: iif pwbopen0 goto 9010', '9001: iif lo from ::/1 goto 9010', '9001: iif lo from 8000::/1 goto 9010',
            '9002: lookup 2022', '9010: nop'])}
        own = [('0.0.0.0/0', 'eth0'), ('192.168.1.0/24', 'eth0'), ('::/0', 'eth0'), ('fe80::/64', 'eth0')]
        tables = {'main': own, '2022': [('0.0.0.0/0', 'tun'), ('::/0', 'tun')]}

        def simulate(lan, multicast):
            wall = elevated_linux.Wall()
            wall.multicast = multicast
            row_rules = {f: rules([f'{r[2]}: ' + ' '.join(r[3:]) for r in wall.rules(f, profile.ROUTE_PROBES, lan)])
                         for f in (4, 6)}
            filt = elevated_linux.filters(profile.ROUTE_PROBES, lan)

            def way(target, **more):
                f = 6 if ':' in target else 4
                combined = sorted([*row_rules[f], *core[f], *rules(['32766: lookup main'])], key=lambda item: item[0])
                link = lookup(combined, tables, target, **more)
                if link == 'eth0' and not leaves(filt, link, target, **more):
                    return 'dropped'
                return link

            return way

        home = simulate(lan=True, multicast=True)
        for target in ('224.0.0.251', '239.255.255.250', '255.255.255.255', 'ff02::fb', 'ff02::c', 'fe80::1', '192.168.1.20'):
            self.assertEqual(home(target, kind='udp', port=5353), 'eth0', target)
        for target, port in (('192.168.1.1', 53), ('224.0.0.251', 53), ('8.8.8.8', 53)):
            self.assertEqual(home(target, kind='udp', port=port), 'tun', (target, port))
        for target in ('1.1.1.1', '10.9.9.9'):
            self.assertEqual(home(target), 'tun', target)

        closed = simulate(lan=False, multicast=False)
        for target in ('224.0.0.251', '239.255.255.250', '255.255.255.255', 'ff02::fb', 'ff02::c', 'fe80::1', '192.168.1.20'):
            self.assertEqual(closed(target, kind='udp', port=5353), 'tun', target)

        # Verify Wall.build rebuilds when multicast toggles.
        calls = []
        wall = elevated_linux.Wall()
        wall._tool = 'ip'
        with mock.patch.object(wall, '_list', return_value=[]), \
                mock.patch.object(wall, '_ip', side_effect=lambda *a: (calls.append(a), (0, ''))[1]), \
                mock.patch.object(wall._filter, 'load'):
            wall.build(profile.ROUTE_PROBES, True, None)
            first_count = len(calls)
            wall.build(profile.ROUTE_PROBES, True, None)
            self.assertEqual(len(calls), first_count)
            wall.multicast = True
            wall.build(profile.ROUTE_PROBES, True, None)
            self.assertGreater(len(calls), first_count)
            self.assertTrue(any('224.0.0.0/4' in str(c) for c in calls[first_count:]))

        # Verify Server._load toggles wall.multicast on Linux only when nearby and direct_private.
        node = web('Test')
        host_obj = mock.Mock()
        host_obj.wall = mock.Mock(answers=(), multicast=False)
        server = elevated_host.Server(host_obj, mock.Mock())
        core_mock = mock.Mock(number=1)
        core_mock.child.poll.return_value = None
        core_mock.call.return_value = (204, b'')
        server._core = core_mock
        for nearby_on, direct_on, expected in ((True, True, True), (True, False, False), (False, True, False)):
            options = profile.Options(platform='linux', tun=True, nearby=nearby_on, direct_private=direct_on)
            msg = dict(run=1, port=8899, listen=8899, kill_switch=True, options=asdict(options),
                       nodes=[dict(name=node.name, options=node.options, source=node.source)])
            with mock.patch.object(elevated_host, 'PLATFORM', 'linux'), \
                    mock.patch.object(elevated_host, 'has_ipv6', return_value=True):
                server._load(msg)
            self.assertEqual(host_obj.wall.multicast, expected)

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

    def connect(self, *names, **options):
        view = super().connect(*names, **options)
        # Discovery and profile changes require the start operation to have released the connection.
        base.until(self.service.connection.steady, 10)
        return view

    def check(self):
        return self.ok('nearby.check', agree=True)

    def change(self, choice, **more):
        return self.ok('nearby.change', choice=choice, agree=True, **more)

    def during(self, ask, **state):
        """The answer in a state that nobody has asked the service for. A tick would act on it and could end the session.

        A refusal waits for nothing, so inside the loop of the service no tick comes between the state and the answer.
        """
        async def run():
            with mock.patch.multiple(self.service.connection, **state):
                return (await ask(mock.Mock()))['reason']
        return self.service.loop.run(run())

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
            with self.subTest(wishes):
                self.assertEqual(self.during(lambda job: nearby.check(self.service, job, True),
                                             settings={**settings, **wishes}), 'protected')
        self.assertEqual(self.during(lambda job: nearby.check(self.service, job, True), holding=True), 'offline')
        self.search.assert_not_called()
        self.link.assert_not_called()

    def test_failed_reload_does_not_claim_isolation(self):
        self.connect(device=True, kill_switch=False)
        session = self.sessions[-1]
        with mock.patch.object(session, 'change', side_effect=UnblockError('kill_switch_unavailable')):
            self.assertFalse(self.act('nearby.change', choice='closed', agree=True)['ok'])
        self.assertEqual(self.ok('nearby.status')['mode'], 'normal')
        self.assertFalse(session.held)

    def test_check_reports_blockers_and_can_fix(self):
        self.connect(device=True)
        # Normal mode with known router -> vpn_routes, can_fix=True
        reply = self.check()
        self.assertEqual(reply['blockers'], ['vpn_routes'])
        self.assertTrue(reply['can_fix'])
        # Normal mode with unknown router -> vpn_routes + router_unknown, can_fix=False
        self.link.return_value = replace(LINK, sign='')
        reply = self.check()
        self.assertEqual(reply['blockers'], ['vpn_routes', 'router_unknown'])
        self.assertFalse(reply['can_fix'])
        self.assertNotIn('confirm', reply)
        # Normal mode with blocked discovery -> vpn_routes + firewall
        self.link.return_value = LINK
        self.search.return_value = dict(reason='blocked', count=0, kinds=[])
        reply = self.check()
        self.assertEqual(reply['blockers'], ['vpn_routes', 'firewall'])
        self.assertTrue(reply['can_fix'])
        # Home mode with quiet discovery -> lan_isolation, can_fix=False
        self.change('home', confirm=reply['confirm'])
        self.search.return_value = dict(reason='quiet', count=0, kinds=[])
        reply = self.check()
        self.assertEqual(reply['blockers'], ['lan_isolation'])
        self.assertFalse(reply['can_fix'])

    def test_option_updates_respect_protection_and_gateway(self):
        self.connect(device=True)
        confirm = self.check()['confirm']
        self.change('home', confirm=confirm)
        base_settings = dict(device=True)
        self.assertEqual(nearby.option_updates(self.service, base_settings), dict(nearby=True, direct_private=True))
        for wishes in (dict(chain=['a', 'b']), dict(pairs=['a:b']), dict(only='tor'),
                       dict(strict_network=True), dict(hide_address=True), dict(shield='two')):
            updates = nearby.option_updates(self.service, {**base_settings, **wishes})
            self.assertEqual(updates, dict(nearby=True, direct_private=False), wishes)
        with mock.patch.dict(self.service.extra, dict(gateway=True)):
            self.assertEqual(nearby.option_updates(self.service, base_settings), {})

    def test_change_normal_returns_offline_when_holding(self):
        self.connect(device=True)
        self.change('closed')
        self.assertEqual(self.during(lambda job: nearby.change(self.service, 'normal', True, None), holding=True), 'offline')
        self.assertEqual(self.ok('nearby.status')['mode'], 'closed')

    def test_printer_hint_and_status_payload(self):
        self.assertTrue(nearby.has_network_printer(uri_reader=lambda: ['ipp://192.168.1.44:631/ipp/print']))
        self.assertFalse(nearby.has_network_printer(uri_reader=lambda: ['ipp://127.0.0.1:631/printers/pdf']))
        self.assertFalse(nearby.has_network_printer(uri_reader=lambda: ['usb://HP/LaserJet']))
        self.connect(device=True)
        with mock.patch.object(nearby, '_printer_uris', return_value=['ipp://192.168.1.44:631/ipp/print']):
            st = self.ok('nearby.status')
            self.assertTrue(st['printer_hint']['show'])
            self.assertEqual(st['mode'], 'normal')
            confirm = self.check()['confirm']
            self.change('home', confirm=confirm)
            st_home = self.ok('nearby.status')
            self.assertFalse(st_home['printer_hint']['show'])
        with mock.patch.object(nearby, '_printer_uris', return_value=[]):
            self.change('closed')
            self.assertFalse(self.ok('nearby.status')['printer_hint']['show'])

        # Explicit user refusal (`closed`) must keep the printer hint hidden.
        with mock.patch.object(nearby, '_printer_uris', return_value=['ipp://192.168.1.44:631/ipp/print']):
            self.change('closed')
            self.assertFalse(self.ok('nearby.status')['printer_hint']['show'])
            # Missing active card must keep the hint hidden.
            old_card = self.service.connection._card
            self.change('normal')
            self.service.connection._card = None
            try:
                self.assertFalse(self.ok('nearby.status')['printer_hint']['show'])
            finally:
                self.service.connection._card = old_card

    def test_qu_bit_multilabel_ptr_and_ssdp_tokens(self):
        q = nearby._question((b'_ipp', b'_tcp', b'local'), 1)
        self.assertEqual(struct.unpack_from('!HH', q, len(q) - 4), (12, 0x8001))
        name = b'\x04_ipp\x04_tcp\x05local\x00'
        target = b'\x04room\x07printer' + name
        pkt = struct.pack('!6H', 0, 0x8400, 1, 1, 0, 0) + name + struct.pack('!HH', 12, 1) + name + struct.pack('!HHIH', 12, 1, 60, len(target)) + target
        self.assertEqual(nearby._mdns(pkt), {'printer'})
        for st, want in ((b'urn:schemas-upnp-org:service:PrintBasic:1', {'printer'}),
                         (b'urn:airplay:1', {'airplay'}),
                         (b'urn:homekit:bridge:1', {'home'})):
            data = b'HTTP/1.1 200 OK \r\nST: ' + st + b'\r\nUSN: uuid:abc\r\n\r\n'
            self.assertEqual(nearby._ssdp(data), want)
