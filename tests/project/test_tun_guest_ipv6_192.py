"""IPv4 receipts cannot certify an IPv6 interception, even with an edited label."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.vpn.test_tun_dns188 import DOT, NONCE, capture, console, prepare


def dot6_trace():
    result, offset = [], 0
    for line in DOT:
        if line == b'experiment tun_dot_check':
            line = b'experiment tun_dot6_check'
        name, value = line.split(b' ', 1)
        if name.startswith((b'rx_', b'tx_')):
            if name.startswith(b'rx_dns_') and name.endswith(b'_end'):
                offset += 20
            line = name + b' ' + str(int(value) + offset).encode()
        result.append(line)
        if line == b'auth 401':
            result.append(b'dot6_route explicit')
    return capture(result)


class GuestV6(unittest.TestCase):
    def test_receipt_requires_ipv6_and_one_route(self):
        raw = dot6_trace()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'serial'
            path.write_bytes(raw)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--dot6-check', '--nonce', NONCE, str(path)]), 0)
            report = json.loads(output.getvalue())
        self.assertEqual((report['dns_transport'], report['dns_route']), ('ipv6', 'explicit'))
        self.assertTrue(report['dot_check_verified'])
        self.assertFalse(report['protection_confirmed'])
        for bad in (capture(DOT), raw.replace(b'explicit', b'direct'),
                    raw.replace(b'tx_dns_before_end 136', b'tx_dns_before_end 135'),
                    raw.replace(b'plaintext_restore 0', b'plaintext_restore 1')):
            self.assertFalse(console.verify_console(bad, NONCE, dot6_check=True)['dot_check_verified'])
        self.assertFalse(console.verify_console(raw, NONCE, dot_check=True)['dot_check_verified'])
        self.assertFalse(console.verify_console(raw, NONCE, dot_check=True, dot6_check=True)['experiment_complete'])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, dot_check=('a', 'b'), dot6_check=('a', 'b'))
