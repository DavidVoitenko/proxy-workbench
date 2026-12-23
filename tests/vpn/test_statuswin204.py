"""Profile-aware Windows status via the production CLI and synthetic IP Helper memory."""
from contextlib import redirect_stderr, redirect_stdout
import ctypes as c
from io import StringIO
import ipaddress
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.windows import status as ip
from proxy_workbench.vpn.wireguard import port_windows as guard
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn.windows.test_vpn_windows_status import adapters

PROXY, DOH = '93.184.216.34', '93.184.216.35'
DNS, DNS6 = '198.19.0.2', 'fe80::53%12'
V4, V6 = '192.0.2.1', '2001:db8::1'
LOCAL4, LOCAL6 = '127.0.0.1', '::1'
WAN = 'private-uplink'
EVIDENCE = {V4: 11, V6: 12, LOCAL4: 31, LOCAL6: 32, DNS: 11, DNS6: 12, PROXY: 21, DOH: 11}


def inventory(*, servers=(DNS, DNS6), other=(), uplink=2007, status=1, invalid=None, tun=1001):
    """Populate native offsets independently of the production parser."""
    def read(family, flags, reserved, buf, size):
        first = dict(v4=11, v6=12, luid=tun)
        second = dict(name=WAN, v4=21, v6=22, luid=uplink, status=status)
        loop = dict(name='local', v4=31, v6=32, luid=3003)
        rows = [first, second, loop]
        for row, listed in zip(rows, (servers, other, ())):
            if not listed:
                row['dns'] = 0
        adapters(*rows)(family, flags, reserved, buf, size)
        wide = c.sizeof(c.c_void_p) == 8
        for i, kind in enumerate((53, 6, 24)):
            struct.pack_into('I', buf, i * 1024 + (100 if wide else 64), kind)
        base = c.addressof(buf)
        for i, listed in enumerate((servers, other)):
            for j, server in enumerate(listed):
                addr = ipaddress.ip_address(server)
                position = i * 1024 + 768 + j * 80
                following = base + position + 80 if j + 1 < len(listed) else 0
                raw = base + position + 40
                if invalid == 'cycle':
                    following = base + position
                if invalid == 'outside':
                    raw = base + len(buf) - 2
                length = 1 if invalid == 'short' else (32 if wide else 24)
                struct.pack_into('IIPPi', buf, position, length, 0, following, raw,
                                 16 if addr.version == 4 else 28)
                if addr.version == 4:
                    struct.pack_into('HH4s', buf, position + 40, 2, 0, addr.packed)
                else:
                    struct.pack_into('HHI16sI', buf, position + 40, 23, 0, 0, addr.packed,
                                     int(addr.scope_id or 0))
        return 0
    return read


class ProfileRoutes(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory).resolve() / 'private-example.yaml'
        access = parse_exit(f'https://hiddenuser:hiddenpassword@{PROXY}:443', source=Source.OWNER_APPROVED)
        self.raw = vpn_core.default_route_document([access], DOH, target='windows').to_bytes()
        self.path.write_bytes(self.raw)
        self.path.chmod(0o600)
        self.args = ['--profile', str(self.path), '--confirm-owner']
        self.enterContext(patch.object(ip.sys, 'platform', 'win32'))
        self.identity = self.enterContext(patch.object(guard, '_identity'))
        self.local = self.enterContext(patch.object(guard, '_local_paths'))
        self.load = self.enterContext(patch.object(c, 'WinDLL', create=True))
        self.api = self.load.return_value
        self.api.GetBestInterfaceEx.side_effect = self.route
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network I/O')))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected name lookup')))

    def route(self, address, index):
        raw = bytes(address)
        if raw[0] == 2:
            dest = str(ipaddress.IPv4Address(raw[4:8]))
        else:
            self.assertEqual(raw[0], 23)
            dest = str(ipaddress.IPv6Address(raw[8:24]))
            if address[6]:
                dest += f'%{address[6]}'
        value = self.paths[dest].pop(0)
        if value < 0:
            return -value
        index._obj.value = value
        return 0

    def run_cli(self, code, *, args=None, error=None, before=None, after=None, routes=None):
        writes = iter([before or inventory(), after or before or inventory()])
        self.api.GetAdaptersAddresses.side_effect = lambda *a: next(writes)(*a)
        self.paths = {dest: [value] * 2 for dest, value in EVIDENCE.items()}
        self.paths.update(routes or {})
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = cli.main(['vpn-policy', 'windows-status', *(self.args if args is None else args)])
        output = out.getvalue() + err.getvalue()
        for value in (*EVIDENCE, WAN, self.path.name, 'hiddenuser', 'hiddenpassword', 'pwbtun0', '2007'):
            self.assertNotIn(value, output)
        self.assertEqual(result, code, output)
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
            return
        self.assertEqual(err.getvalue(), '')
        report = json.loads(output)
        self.assertIs(report['local_checks_match'], code == 0)
        self.assertIs(report['ownership_verified'], False)
        self.assertIs(report['protection_verified'], False)
        return report

    def test_exact_export_and_all_paths_checked_twice(self):
        report = self.run_cli(0, args=self.args[-1:] + self.args[:2])
        self.assertEqual(report, dict(interface='up', dns='listed', dns_routes='adapter', doh='adapter',
                                     ipv4='adapter', ipv6='adapter', loopback4='loopback', loopback6='loopback',
                                     proxy='other', ownership_verified=False, protection_verified=False,
                                     local_checks_match=True, hint='verify_ownership_and_traffic_separately'))
        self.assertFalse(any(self.paths.values()))
        self.load.assert_called_once_with('iphlpapi.dll', winmode=0x800)
        self.assertEqual([call[0] for call in self.api.method_calls],
                         ['GetAdaptersAddresses'] + ['GetBestInterfaceEx'] * 16 + ['GetAdaptersAddresses'])
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_ipv6_choice_must_match_before_any_observation(self):
        args = [*self.args, '--confirm-ipv6']
        for invalid in (['--confirm-ipv6'], ['--confirm-ipv6', '--split-stdin'], args[:-2] + args[-1:],
                        args + ['--confirm-ipv6'], ['--profile', '--confirm-ipv6', str(self.path), '--confirm-owner']):
            self.run_cli(2, args=invalid, error='invalid_arguments')
        self.identity.assert_not_called()
        self.run_cli(2, args=args, error='invalid_profile')
        raw = (Path(__file__).resolve().parents[2] / 'native/windows-tun/testdata/ipv6.json').read_bytes()
        self.path.write_bytes(raw)
        self.run_cli(2, error='invalid_profile')
        for change in (raw.replace(b'2000::/3', b'::/0'), raw.replace(b'fdfe:dcba', b'fdfe:abcd'),
                       raw.replace(b'NETWORK,UDP,REJECT', b'NETWORK,UDP,DIRECT')):
            self.path.write_bytes(change)
            self.run_cli(2, args=args, error='invalid_profile')
        self.load.assert_not_called()
        self.path.write_bytes(raw)
        self.run_cli(0, args=args)
        self.assertFalse(any(self.paths.values()))
        self.assertEqual(self.run_cli(1, args=['--confirm-ipv6', *self.args],
                                      routes={V6: [22, 22]})['hint'], 'review_both_routes')
        self.assertEqual(self.run_cli(1, args=args, routes={PROXY: [11, 11]})['hint'], 'review_proxy_route')
        self.assertEqual(self.run_cli(1, args=args, routes={DOH: [21, 21]})['hint'], 'review_dns_routes')

    def test_leak_and_loop_indicators(self):
        for addr, index, field, state, hint in (
                (PROXY, 11, 'proxy', 'adapter', 'review_proxy_route'),
                (PROXY, 31, 'proxy', 'loopback', 'review_proxy_route'),
                (PROXY, -1231, 'proxy', 'no_route', 'review_proxy_route'),
                (DOH, 21, 'doh', 'other', 'review_dns_routes'),
                (DNS6, 22, 'dns_routes', 'other', 'review_dns_routes'),
                (DNS, -1232, 'dns_routes', 'no_route', 'review_dns_routes'),
                (LOCAL4, 11, 'loopback4', 'adapter', 'review_loopback'),
                (LOCAL6, 22, 'loopback6', 'other', 'review_loopback'),
                (V4, 21, 'ipv4', 'other', 'review_both_routes'),
                (V6, -1168, 'ipv6', 'no_route', 'review_both_routes')):
            with self.subTest(field=field, state=state):
                report = self.run_cli(1, routes={addr: [index, index]})
                self.assertEqual((report[field], report['hint']), (state, hint))
        self.assertEqual(self.run_cli(1, before=inventory(status=2))['proxy'], 'inactive')

    def test_dns_on_another_adapter_and_missing_tun_dns(self):
        report = self.run_cli(1, before=inventory(other=('10.0.0.1',)), routes={'10.0.0.1': [21, 21]})
        self.assertEqual(report['dns_routes'], 'other')
        self.assertEqual(self.run_cli(1, before=inventory(servers=()))['dns'], 'no_server')

    def test_change_during_check_including_reused_uplink_index(self):
        for change, field in ((dict(after=inventory(tun=1010)), 'interface'),
                              (dict(after=inventory(uplink=2010)), 'proxy'),
                              (dict(after=inventory(servers=(DNS,))), 'dns_routes'),
                              (dict(routes={DOH: [11, 21]}), 'doh'),
                              (dict(routes={PROXY: [21, -1231]}), 'proxy')):
            report = self.run_cli(1, **change)
            self.assertEqual((report[field], report['hint']), ('changed', 'retry_after_transition'))

    def test_incomplete_observation_is_never_a_match(self):
        for invalid in ('short', 'outside', 'cycle'):
            self.assertEqual(self.run_cli(2, before=inventory(invalid=invalid))['hint'], 'check_ip_helper')
        self.assertEqual(self.run_cli(2, before=inventory(uplink=3003, status=2))['interface'], 'unknown')
        self.assertEqual(self.run_cli(2, before=inventory(other=(DNS,), status=4))['interface'], 'unknown')
        self.assertEqual(self.run_cli(2, routes={PROXY: [99, 99]})['proxy'], 'unknown')
        self.assertEqual(self.run_cli(2, routes={DNS: [-5, 11]})['dns_routes'], 'unknown')
        self.load.side_effect = OSError(WAN)
        self.assertEqual(self.run_cli(2)['interface'], 'unknown')

    def test_require_exact_profile_and_confirmation_before_observing(self):
        for args in (self.args[:2], self.args + ['--split-stdin'], self.args + ['--confirm-owner']):
            self.run_cli(2, args=args, error='invalid_arguments')
        self.identity.assert_not_called()
        for data in (self.raw + b' ', self.raw.replace(b'"strict-route":true', b'"strict-route":false'),
                     self.raw.replace(b'#Personal', b'#DIRECT'), b'x' * 65537, b'{'):
            self.path.write_bytes(data)
            self.run_cli(2, error='invalid_profile')
        self.path.write_bytes(self.raw)
        self.local.side_effect = ValueError(WAN)
        self.run_cli(2, error='invalid_profile')
        self.load.assert_not_called()
