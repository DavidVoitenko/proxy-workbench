"""Simulate IP Helper buffers. The optional native read runs only on Windows CI."""
from contextlib import redirect_stderr, redirect_stdout
import ctypes as c
from io import StringIO
import json
import os
import struct
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__ as cli
from proxy_workbench.vpn.windows import status
from proxy_workbench.vpn.policy import policy as vpn_policy  # noqa: F401  The command loads it, and that has to happen on the real system.


_PRIVATE = 'private-link.example'
_LUID = 0x83000000390000
_INDEX4, _INDEX6 = 35711, 54873
_ALIAS = 'pwbtun0'
# SOCKADDR_IN and SOCKADDR_IN6 in the 28-byte SOCKADDR_INET storage.
_V4 = bytes.fromhex('02000000 c0000201') + bytes(20)
_V6 = bytes.fromhex('17000000 00000000 20010db8') + bytes(11) + b'\x01' + bytes(4)


def adapters(*links):
    def write(family, flags, reserved, buf, size):
        assert (family, flags, reserved) == (0, 0x107, None)
        assert size._obj.value == len(buf)
        # Native IP_ADAPTER_ADDRESSES offsets, independent of the ctypes declaration.
        dns, alias, state, luid = (48, 72, 104, 224) if c.sizeof(c.c_void_p) == 8 else (28, 40, 68, 176)
        for i, link in enumerate(links):
            offset = i * 1024
            base = c.addressof(buf) + offset
            following = base + 1024 if i + 1 < len(links) else 0
            name = (link.get('name', _ALIAS) + '\0').encode('utf-16-le')
            buf[offset + 512:offset + 512 + len(name)] = name
            struct.pack_into('IIP', buf, offset, link.get('length', 448), link.get('v4', _INDEX4),
                             base if link.get('loop') else link.get('next', following))
            struct.pack_into('P', buf, offset + alias, link.get('friendly', base + 512))
            struct.pack_into('P', buf, offset + dns, link.get('dns', base + 768))
            struct.pack_into('II', buf, offset + state, link.get('status', 1), link.get('v6', _INDEX6))
            struct.pack_into('Q', buf, offset + luid, link.get('luid', _LUID))
        return 0
    return write


def resize(length):
    def write(family, flags, reserved, buf, size):
        size._obj.value = length
        return 111
    return write


class WindowsStatus(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(status.sys, 'platform', 'win32'))
        self.load = self.enterContext(patch.object(c, 'WinDLL', create=True))
        self.api = self.load.return_value
        self.links = [adapters({'name': _PRIVATE}, {})] * 2
        self.paths = {_V4: [_INDEX4] * 2, _V6: [_INDEX6] * 2}
        self.api.GetAdaptersAddresses.side_effect = lambda *args: self.links.pop(0)(*args)
        self.api.GetBestInterfaceEx.side_effect = self.route

    def route(self, address, index):
        result = self.paths[bytes(address)].pop(0)
        if isinstance(result, tuple):
            return result[0]
        index._obj.value = result
        return 0

    def check(self, code, *args, error=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(status.main(args), code)
        for value in (_PRIVATE, _ALIAS, str(_INDEX4), str(_INDEX6), str(_LUID), '192.0.2', '2001:db8'):
            self.assertNotIn(value, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            return
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertIs(report['local_checks_match'], code == 0)
        self.assertIs(report['ownership_verified'], False)
        self.assertIs(report['protection_verified'], False)
        return report

    def test_only_fixed_observations(self):
        self.assertEqual(self.check(0), {
            'local_checks_match': True, 'interface': 'up', 'ipv4': 'adapter', 'ipv6': 'adapter',
            'dns': 'listed', 'ownership_verified': False, 'protection_verified': False,
            'hint': 'verify_ownership_and_traffic_separately',
        })
        self.load.assert_called_once_with('iphlpapi.dll', winmode=0x800)
        self.assertEqual([call[0] for call in self.api.method_calls],
                         ['GetAdaptersAddresses'] + ['GetBestInterfaceEx'] * 4 + ['GetAdaptersAddresses'])
        self.assertFalse(self.paths[_V4] or self.paths[_V6])

    def _selected(self, text, code):
        out, err = StringIO(), StringIO()
        with patch.object(status.sys, 'stdin', StringIO(text)), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main(['vpn-policy', 'windows-status', '--split-stdin']), code)
        output = out.getvalue() + err.getvalue()
        self.assertNotIn('93.184.', output)
        self.assertNotIn(_PRIVATE, output)
        self.assertNotIn(str(_INDEX4), output)
        return json.loads(output)

    def test_split_route_cli_reports_counts_without_private_pins(self):
        for other, code, hint in [([_INDEX4, _INDEX4], 0, 'verify_ownership_and_traffic_separately'),
                                  ([9, 9], 1, 'review_split_routes'),
                                  ([9, _INDEX4], 1, 'retry_after_transition'),
                                  ([(5,), (5,)], 2, 'check_ip_helper')]:
            with self.subTest(hint=hint):
                self.links = [adapters({})] * 2
                self.paths = {bytes.fromhex('02000000 5db8d8' + last) + bytes(20): values
                              for last, values in [('22', [_INDEX4, _INDEX4]), ('23', other)]}
                result = self._selected('93.184.216.34\r\n93.184.216.35\r\n', code)
                self.assertEqual(result, dict(checked=2, matched=2 if not code else 1,
                                              interface='up', dns='listed', hint=hint,
                                              local_checks_match=code == 0, ownership_verified=False,
                                              protection_verified=False))
                self.assertFalse(any(self.paths.values()))

    def test_split_rejects_bad_input_before_ip_helper(self):
        for text in ('', '93.184.216.34\n93.184.216.34', '192.168.3.1', '::1', _PRIVATE,
                     '93.184.216.34:443', '93.184.216.34\n\n', '1' * 8193,
                     '\n'.join('93.184.' + str(i // 254) + '.' + str(i % 254 + 1) for i in range(257))):
            self.assertEqual(self._selected(text, 2), {'error': 'invalid_targets'})
        self.load.assert_not_called()

    def test_adapter_absent_inactive_and_ambiguous(self):
        for result, state, code in [
            (adapters({'name': 'pwbtun01'}), 'missing', 1), (Mock(return_value=232), 'missing', 1),
            (adapters({'status': 2}), 'inactive', 1), (adapters({'status': 4}), 'unknown', 2),
            (adapters({}, {'name': 'PWBTUN0'}), 'unknown', 2), (adapters({'luid': 0}), 'unknown', 2),
        ]:
            with self.subTest(state=state):
                self.links = [result] * 2
                self.paths = {_V4: [_INDEX4] * 2, _V6: [_INDEX6] * 2}
                report = self.check(code)
                self.assertEqual(report['interface'], state)
                self.assertEqual(report['hint'], 'review_adapter' if code == 1 else 'check_ip_helper')
                if state != 'inactive':
                    self.assertEqual(report['ipv4'], 'uncompared')

    def test_route_mismatch_no_route_and_errors(self):
        for index, result, code in [
            (_INDEX4, 'other', 1), ((1231,), 'no_route', 1), ((1168,), 'no_route', 1),
            ((5,), 'unknown', 2), (0, 'unknown', 2),
        ]:
            with self.subTest(index=index):
                self.links = [adapters({})] * 2
                self.paths = {_V4: [_INDEX4] * 2, _V6: [index] * 2}
                report = self.check(code)
                self.assertEqual((report['ipv4'], report['ipv6']), ('adapter', result))
                self.assertEqual(report['hint'], 'review_both_routes' if code == 1 else 'check_ip_helper')

    def test_detect_replacement_reused_index_and_lost_evidence(self):
        for link, last4, field, result in [
            ({'luid': _LUID + 1}, _INDEX4, 'interface', 'changed'),
            ({'v6': 47}, _INDEX4, 'interface', 'changed'),
            ({'name': _PRIVATE}, _INDEX4, 'interface', 'changed'),
            ({}, 28, 'ipv4', 'changed'), ({}, (5,), 'ipv4', 'unknown'),
            ({'status': 4}, _INDEX4, 'interface', 'unknown'),
        ]:
            with self.subTest(link=link, last4=last4):
                self.links = [adapters({}), adapters(link)]
                self.paths = {_V4: [_INDEX4, last4], _V6: [_INDEX6] * 2}
                report = self.check(1 if result == 'changed' else 2)
                self.assertEqual(report[field], result)
                self.assertEqual(report['hint'], 'retry_after_transition' if result == 'changed' else 'check_ip_helper')

    def test_dns_presence_is_independent_of_routes(self):
        for before, after, dns in [(0, 0, 'no_server'), (0, 1, 'unknown'), (0, None, 'changed')]:
            self.links = [adapters({'dns': before}), adapters({'dns': after} if after is not None else {})]
            self.paths = {_V4: [_INDEX4] * 2, _V6: [_INDEX6] * 2}
            self.assertEqual(self.check(0)['dns'], dns)

    def test_bounded_growth_and_malformed_lists(self):
        self.links = [resize(65536), adapters({}), adapters({})]
        self.check(0)
        for replies in [
            [resize(2**30)], [resize(65536), resize(131072), resize(262144)],
            [adapters({'length': 88})], [adapters({'loop': True})], [adapters({'next': 1})],
            [adapters({'friendly': 1})], [Mock(return_value=5)],
        ]:
            self.links = replies + [adapters({})]
            self.paths = {_V4: [_INDEX4] * 2, _V6: [_INDEX6] * 2}
            self.assertEqual(self.check(2)['interface'], 'unknown')

    def test_unavailable_ip_helper_never_echoes_errors(self):
        self.load.side_effect = OSError(_PRIVATE)
        self.assertEqual(self.check(2)['hint'], 'check_ip_helper')

    def test_guards_and_help_never_read(self):
        for args in [('--',), ('--hel',), ('--help', _PRIVATE), ('--adapter', _ALIAS), (_PRIVATE,)]:
            self.check(2, *args, error='invalid_arguments')
        status.sys.platform = 'darwin'
        self.check(2, error='unsupported_platform')
        for arg in ('--help', '-h'):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(status.main([arg]), 0)
            self.assertIn('windows-status', out.getvalue())
        self.load.assert_not_called()


@unittest.skipUnless(os.name == 'nt' and (os.environ.get('GITHUB_ACTIONS') == 'true'
                                      or os.environ.get('PWB_WINDOWS_NATIVE_TEST') == '1'),
                     'Windows CI or explicit native run only')
class NativeWindowsStatus(unittest.TestCase):
    def test_local_ip_helper(self):
        # The runner has no test tunnel. Exercise native structures without
        # requiring IPv6 connectivity, a specific route or a matching adapter.
        interface, ipv4, ipv6, dns = status._read()
        self.assertIn(interface, ('missing', 'inactive', 'up', 'changed'))
        self.assertNotEqual(ipv4, 'unknown')
