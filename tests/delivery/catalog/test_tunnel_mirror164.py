"""The last, opt-in TUN delivery path cannot reconnect over another interface."""
import os
import socket
import struct
import sys
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import releases as asset_catalog, mirrors, tunnel
from proxy_workbench.vpn.linux import status as vpn_linux_status
from proxy_workbench.vpn.macos import status as vpn_macos_status
from proxy_workbench.vpn.windows import status as vpn_windows_status
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.checks.geography import test_mirrors155 as local


FIRST = 'https://first.team.example/files'
FINAL = 'tun+https://second.team.example/files'
TREES = ['github:team/files@' + 'a'*40, 'jsdelivr:team/files@' + 'a'*40,
         FIRST, 's3:private-backup', 'gcs:final-backup']


class TunnelPolicy(unittest.TestCase):
    def test_refuse_an_ambiguous_route_before_dns(self):
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError):
            for bad in ([FINAL, FIRST], [FINAL, FINAL], [*TREES, FIRST], [*TREES, FIRST, FINAL],
                        ['tun+http://second.team.example/files'], ['tun+https://cdn.jsdelivr.net/tree'],
                        [FINAL + '?key=no'], ['tun+https://127.0.0.1/files'], ['tun+https://user@a.example/files']):
                with self.subTest(bad=bad), self.assertRaises(VpnError) as error:
                    mirrors.sources(bad)
                self.assertEqual(error.exception.code, 'invalid_mirrors')
            self.assertEqual(mirrors.sources([*TREES, FINAL])[-1], FINAL)
            self.assertEqual(mirrors.sources([FINAL]), (FINAL,))

    def test_tunnel_never_moves_to_the_front_after_one_object(self):
        order = asset_catalog._Mirrors(mirrors.sources([FIRST, FINAL]), 3)
        seen = []

        def get(origin, until):
            seen.append(origin)
            if len(seen) == 1:
                raise VpnError('download_failed')
            return 'complete'

        self.assertEqual(order.request(get), 'complete')
        self.assertEqual(order.request(get), 'complete')
        self.assertEqual(seen, [FIRST, FINAL, FIRST])
        with self.assertRaises(VpnError):
            order.request(Mock(side_effect=VpnError('invalid_catalog_signature')))
        self.assertEqual(order.request(get), 'complete')
        self.assertEqual(seen[-1], FIRST)

    def test_refused_before_lookup_when_tunnel_missing(self):
        for platform, detector in [('linux', '_linux'), ('win32', '_windows'), ('darwin', '_mac')]:
            with self.subTest(platform=platform), patch.object(tunnel.sys, 'platform', platform), \
                    patch.object(tunnel, detector, side_effect=OSError), \
                    patch.object(mirrors, '_address', side_effect=AssertionError), self.assertRaises(VpnError) as error:
                with mirrors.response(FINAL, '/test', time.monotonic() + 30):
                    self.fail('unexpected response')
            self.assertEqual(error.exception.code, 'download_refused')

    def test_linux_guard_identity_and_destination_route(self):
        def snapshot(*, deadline, evidence):
            evidence.update(pid='301', details={'InvocationID': 'A'}, guard='B')
            return dict(ready=True)

        with patch.object(vpn_linux_status, '_snapshot', side_effect=snapshot), \
                patch.object(vpn_linux_status, '_route', return_value='tun') as route, \
                patch.object(socket, 'if_nametoindex', return_value=3, create=True):
            address = tunnel.ipaddress.ip_address('192.0.2.7')
            with patch.object(vpn_linux_status, '_now', return_value=10):
                self.assertEqual(tunnel._linux(address, 10), tunnel._Link('pwbtun0', 3, 3, ('301', 'A', 'B')))
                route.return_value = 'other'
                with self.assertRaises(VpnError):
                    tunnel._linux(address, 10)

    def test_apple_and_windows_require_unchanged_tunnel_for_the_specific_peer(self):
        addr = tunnel.ipaddress.ip_address('2001:db8::40')
        with patch.object(vpn_macos_status, '_snapshot', return_value=(0, {'shared_utun': True})), \
                patch.object(vpn_macos_status, '_job', return_value=('running', (470, 'trusted'))), \
                patch.object(vpn_macos_status, '_route', return_value=('utun', 'utun3')) as route, \
                patch.object(socket, 'if_nametoindex', return_value=4, create=True):
            self.assertEqual(tunnel._mac(addr).ipv6, 4)
            route.assert_called_with('-inet6', str(addr))
            route.side_effect = [('utun', 'utun3'), ('utun', 'utun3'), ('utun', 'utun1')]
            with self.assertRaises(VpnError):
                tunnel._mac(addr)
        link = vpn_windows_status._Link('up', 'listed', 1234, 17, 81)
        with patch.object(vpn_windows_status, '_observe', return_value=(link, ('adapter',)*3)) as observe:
            self.assertEqual(tunnel._windows(addr), tunnel._Link('pwbtun0', 17, 81, 1234))
            self.assertEqual(observe.call_args.args[0][-1], addr)
            observe.return_value = (link, ('adapter', 'adapter', 'changed'))
            with self.assertRaises(VpnError):
                tunnel._windows(addr)

    def test_platform_socket_binding_and_readback(self):
        link = tunnel._Link('pwbtun0', 17, 1234, 'expected')
        until = time.monotonic() + 60
        for platform, v4, level, option, answer in (
                ('linux', True, socket.SOL_SOCKET, 25, b'pwbtun0\0'),
                ('win32', True, socket.IPPROTO_IP, 31, struct.pack('!I', 17)),
                ('win32', False, socket.IPPROTO_IPV6, 31, struct.pack('=I', 1234)),
                ('darwin', True, socket.IPPROTO_IP, 25, struct.pack('=I', 17)),
                ('darwin', False, socket.IPPROTO_IPV6, 125, struct.pack('=I', 1234))):
            with self.subTest(platform=platform, v4=v4), patch.object(tunnel.sys, 'platform', platform), \
                    patch.object(tunnel, 'capture', return_value=link), \
                    patch.object(socket, 'SO_BINDTODEVICE', 25, create=True):
                sock = Mock(family=socket.AF_INET if v4 else socket.AF_INET6)
                sock.getsockopt.return_value = answer
                ip = '192.0.2.7' if v4 else '2001:db8::40'
                tunnel.require_socket(sock, link, ip, until, bind=True)
                sock.setsockopt.assert_called_once_with(level, option, answer)
                sock.getsockopt.return_value = bytes(len(answer))
                with self.assertRaises(VpnError):
                    tunnel.require_socket(sock, link, ip, until)

    def test_interface_change_between_resolution_and_connect(self):
        a = tunnel._Link('pwbtun0', 17, 17, 'first')
        b = tunnel._Link('pwbtun0', 17, 17, 'later')
        with patch.object(tunnel, 'capture', side_effect=[a, b]), \
                patch.object(mirrors, '_address', return_value='192.0.2.1'), \
                patch.object(socket.socket, 'connect', side_effect=AssertionError), self.assertRaises(VpnError):
            with mirrors.response(FINAL, '/test', time.monotonic()+30):
                self.fail('unexpected response')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class TunnelDesktop(unittest.TestCase):
    def test_one_approval_covers_installer_data_and_core_without_activating_them(self):
        import json
        fx = local.MirrorGroup()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        for path, plan in ((fx.fx.assets_path, fx.fx.assets), (fx.fx.software_path, fx.fx.software)):
            path.write_text(json.dumps(dict(plan, mirrors=[FIRST, FINAL])))
        fx.unavailable = {(local.FIRST, name) for name in ('catalog.sig', 'updates.json', fx.archive)}
        with patch.object(tunnel, 'capture') as state, patch.object(tunnel, 'require_socket') as verify:
            approved = fx.approval(local.SERIAL)
            state.assert_not_called()
            result = fx.post(approved, 'updates_cached')
            self.assertEqual(set(result['verified']), {'core', 'desktop', 'data_set'})
            requests = [n for h, n, *_ in fx.calls if h == local.SECOND]
            self.assertEqual(set(requests), {'catalog.sig', 'updates.json', fx.archive})
            self.assertEqual(state.call_count, len(requests))
            self.assertEqual(verify.call_count, 3 * len(requests))
            self.assertEqual(sum(bool(c.kwargs.get('bind')) for c in verify.call_args_list), len(requests))
        fx.unchanged()
