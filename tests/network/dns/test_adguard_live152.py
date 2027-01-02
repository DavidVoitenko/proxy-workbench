"""Offline regression checks for the optional macOS AdGuard Home verification."""
import errno
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab as dns_lab
from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[3] / 'packaging'), *sys.path]):
    import verify_adguard as lab


class ReservedPorts(socket.socket):
    """Emulate Windows: the system offers neighbouring ports that are closed to the other protocol.

    blocks maps the protocol that asks for any free port to the ports it is
    offered. The result never depends on real reservations of the machine.
    """
    blocks, offered = {}, []

    def bind(self, address):
        host, port = address
        if not port and self.type in self.blocks:
            port = self.blocks[self.type][len(self.offered)]
            self.offered.append(port)
        if any(kind != self.type and port in block for kind, block in self.blocks.items()):
            raise PermissionError(errno.EACCES, 'reserved for the other protocol')
        super().bind((host, port))


class LoopbackPairs(unittest.TestCase):
    udp_only = {socket.SOCK_DGRAM: range(50_000, 51_000)}
    tcp_only = {socket.SOCK_STREAM: range(52_000, 53_000)}

    def setUp(self):
        self.enterContext(offline_network())

    def reserve(self, blocks):
        kind = type('Blocks', (ReservedPorts,), dict(blocks=blocks, offered=[]))
        names = SimpleNamespace(**{**vars(socket), 'socket': kind})
        self.enterContext(patch.object(dns_lab, 'socket', names))
        return kind.offered

    def assert_usable(self):
        udp, tcp = pair = dns_lab.loopback_pair()
        for sock in pair:
            self.addCleanup(sock.close)
        self.assertEqual((udp.type, tcp.type), (socket.SOCK_DGRAM, socket.SOCK_STREAM))
        self.assertEqual(udp.getsockname(), tcp.getsockname())
        host, port = udp.getsockname()
        self.assertEqual(host, '127.0.0.1')
        tcp.listen(1)
        with socket.create_connection((host, port), timeout=2):
            return port

    def test_the_other_protocol_chooses_after_a_refusal(self):
        for blocks in (self.udp_only, self.tcp_only):
            with self.subTest(blocks=blocks):
                offered = self.reserve(blocks)
                self.assert_usable()
                self.assertLessEqual(len(offered), dns_lab.SYSTEM_PORT_CHOICES)

    def test_blocks_of_both_protocols_are_left_for_other_ports(self):
        offered = self.reserve(self.udp_only | self.tcp_only)
        self.assertIn(self.assert_usable(), dns_lab.PORT_SPREAD)
        self.assertEqual(len(offered), dns_lab.SYSTEM_PORT_CHOICES)

    def test_a_zone_answers_when_only_reserved_ports_are_offered(self):
        self.reserve(self.udp_only | self.tcp_only)
        zone = self.enterContext(dns_lab.LoopbackZone({'a.lab.test': {'A': ['192.0.2.10']}}))
        case = dict(version=1, cases=[dict(name='a.lab.test', type='A', addresses=['192.0.2.10'])])
        for transport in ('udp', 'tcp'):
            report = dns_lab.run_lab(f'127.0.0.1:{zone.port}', case, transport=transport, qps=50)
            self.assertEqual(report['verdict'], 'pass', report)

    def test_a_busy_port_is_never_shared_and_refused_sockets_are_released(self):
        udp_check, busy = dns_lab.loopback_pair()
        with udp_check:
            pass
        with busy:
            busy.listen(1)
            port = busy.getsockname()[1]
            with patch.object(dns_lab, '_pair_ports', return_value=[port] * 3):
                with self.assertRaisesRegex(OSError, 'no free loopback port') as caught:
                    dns_lab.loopback_pair()
            self.assertIsInstance(caught.exception.__cause__, OSError)
            with socket.socket(type=socket.SOCK_DGRAM) as udp:
                udp.bind(('127.0.0.1', port))

    def test_a_failed_start_leaves_no_socket_or_thread(self):
        opened, threads, allowed = [], [], 1

        class Tracked(socket.socket):
            def __init__(self, family, kind):
                if len(opened) == allowed:
                    raise OSError(errno.EMFILE, 'too many open files')
                super().__init__(family, kind)
                opened.append(self)

        class SecondFails(threading.Thread):
            def start(self):
                if threads:
                    raise RuntimeError("can't start new thread")
                super().start()
                threads.append(self)

        names = SimpleNamespace(**{**vars(socket), 'socket': Tracked})
        self.enterContext(patch.object(dns_lab, 'socket', names))
        with self.assertRaisesRegex(OSError, 'too many open files'):
            dns_lab.loopback_pair()
        self.assertEqual([sock.fileno() for sock in opened], [-1])
        allowed = None  # the system may refuse a few pairs before this start
        with patch.object(dns_lab.threading, 'Thread', SecondFails), self.assertRaises(RuntimeError):
            with dns_lab.LoopbackZone({}):
                self.fail('started without its TCP side')
        self.assertGreaterEqual(len(opened), 3)
        self.assertEqual({sock.fileno() for sock in opened}, {-1})
        self.assertEqual([thread.is_alive() for thread in threads], [False])


class AdGuardLiveChecks(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.spawn = self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))

    def test_require_sandbox_and_pinned_bytes_before_unpacking(self):
        archive = self.root / 'archive.zip'
        archive.write_bytes(b'wrong release')
        with patch.object(sys, 'platform', 'linux'), self.assertRaisesRegex(RuntimeError, 'sandbox_unavailable'):
            lab.run(archive)
        with patch.object(lab, 'ZipFile', side_effect=AssertionError('must check digest first')):
            with self.assertRaisesRegex(ValueError, 'archive_mismatch'):
                lab.unpack(archive, self.root)
        self.assertEqual(list(self.root.iterdir()), [archive])

    def test_cli_changes_exception_and_checks_server_copy(self):
        cache = self.root / 'data/filters'
        cache.mkdir(parents=True)
        copy = cache / '1.txt'
        for exception, expected in (('next', b'ads.lab.test\nexact.lab.test\n|*.ads.lab.test|\n'),
                                    ('ads', b'exact.lab.test\nnext.lab.test\n|*.ads.lab.test|\n')):
            export, digest = lab.export(self.root, exception)
            self.assertEqual(export.read_bytes(), expected)
            self.assertEqual(digest, hashlib.sha256(expected).hexdigest())
            with self.assertRaisesRegex(RuntimeError, 'import_mismatch'):
                lab.verify_import(self.root, digest)
            copy.write_bytes(export.read_bytes())
            lab.verify_import(self.root, digest)

    def test_server_uses_only_fixture_and_private_file(self):
        self.spawn.side_effect = OSError('sandbox refused')
        # Nothing listens in this test. Number the ports here, because another
        # system may refuse the UDP side of a TCP port that it has just offered.
        bound = []

        class Port(socket.socket):
            def bind(self, address):
                self.address = address[0], address[1] or 40_001 + len(bound)
                bound.append((self.type, self.address))

            def getsockname(self):
                return self.address

        self.enterContext(patch.object(lab, 'socket', SimpleNamespace(**{**vars(socket), 'socket': Port})))
        with self.assertRaisesRegex(OSError, 'sandbox refused'):
            with lab.serve(self.root, self.root / 'AdGuardHome', 65321):
                self.fail('unexpected server')
        self.assertEqual(bound, [(socket.SOCK_STREAM, ('127.0.0.1', 40_001)),
                                 (socket.SOCK_STREAM, ('127.0.0.1', 40_002)),
                                 (socket.SOCK_DGRAM, ('127.0.0.1', 40_002))])
        self.spawn.assert_called_once()
        command = self.spawn.call_args.args[0]
        self.assertEqual(command[:4], ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(self.root), '-p'])
        self.assertIn('(deny network*)', command[4])
        self.assertEqual([line for line in command[4].splitlines() if 'network-outbound' in line],
                         ['(allow network-outbound (remote ip "localhost:65321"))'])
        self.assertIn('--no-check-update', command)
        config = json.loads((self.root / 'AdGuardHome.yaml').read_text())
        self.assertEqual((config['http']['address'], config['dns']['port']), ('127.0.0.1:40001', 40_002))
        self.assertEqual(config['dns']['bind_hosts'], ['127.0.0.1'])
        for key in ('upstream_dns', 'bootstrap_dns', 'local_ptr_upstreams'):
            self.assertEqual(config['dns'][key], ['127.0.0.1:65321'])
        self.assertEqual(config['dns']['fallback_dns'], [])
        self.assertEqual(config['filters'], [])
        self.assertEqual(config['filtering']['safe_fs_patterns'], [str(self.root / lab.RULES_PATH)])
