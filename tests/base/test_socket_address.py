import ast
from pathlib import Path
import unittest

from proxy_workbench.base.socket_address import socket_address


PACKAGE = Path(__file__).resolve().parents[2] / 'proxy_workbench'


class SocketAddress(unittest.TestCase):
    def test_ipv6_carries_four_items(self):
        """CPython's Windows event loop reads a two-item address as IPv4."""
        self.assertEqual(socket_address('192.0.2.1', 443), ('192.0.2.1', 443))
        self.assertEqual(socket_address('2001:db8::1', 443), ('2001:db8::1', 443, 0, 0))

    def test_no_event_loop_call_builds_its_own_pair(self):
        found = []
        ipv4_only = {'trusted_modems_port.py'}      # a modem route on Linux, checked against an IPv4 peer
        for path in PACKAGE.rglob('*.py'):
            if path.name in ipv4_only:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ('sock_connect', 'sock_sendto') and node.args
                        and isinstance(node.args[-1], ast.Tuple) and len(node.args[-1].elts) == 2):
                    found.append(f'{path.relative_to(PACKAGE).as_posix()}:{node.lineno}')
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
