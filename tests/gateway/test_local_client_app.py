"""Tests for proxy_workbench.gateway.local_client_app (H13)."""
from __future__ import annotations

import asyncio
import ipaddress
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import local_client_app as mod
from tests.support.offline_guard import offline_network


def _lsof_proc(pid: int, cmd: bytes, uid: int) -> bytes:
    return f'p{pid}\x00'.encode() + b'c' + cmd + b'\x00' + f'u{uid}\x00\n'.encode()


def _lsof_tcp(fd: int, ftype: str, src: str, dst: str, state: str = 'ESTABLISHED') -> bytes:
    return (
        f'f{fd}\x00t{ftype}\x00PTCP\x00n{src}->{dst}\x00'
        f'TST={state}\x00TQR=0\x00TQS=0\x00\n'
    ).encode()


def _linux_hex_ep(ip_str: str, port: int) -> str:
    ip_obj = ipaddress.ip_address(ip_str)
    if ip_obj.version == 4:
        val = struct.unpack('=I', ip_obj.packed)[0]
        return f'{val:08X}:{port:04X}'
    packed = ip_obj.packed
    words = [struct.unpack('=I', packed[i:i + 4])[0] for i in range(0, 16, 4)]
    return ''.join(f'{w:08X}' for w in words) + f':{port:04X}'


class _FakePipeProc:
    def __init__(self, read_fd: int, returncode: int | None = 0):
        self.stdout = os.fdopen(read_fd, 'rb', buffering=0)
        self.returncode = returncode
        self.killed = False
        self.waited = False

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = -9

    def wait(self, timeout=None):
        self.waited = True
        if self.returncode is None:
            raise subprocess.TimeoutExpired(['/usr/sbin/lsof'], timeout or 0.1)
        return self.returncode


@unittest.skipUnless(os.name == 'posix', 'macOS and Linux socket ownership')
class TestLocalClientApp(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.uid = os.getuid()

    def test_busy_or_unsupported_queries_omit_names(self):
        pair = (('127.0.0.1', 51234), ('127.0.0.1', 8080))
        with patch.object(mod, '_run_lsof_bounded') as run, mod._LOOKUP:
            self.assertEqual(mod.resolve_clients([pair]), {})
            run.assert_not_called()
        with patch.object(mod.sys, 'platform', 'win32'):
            self.assertEqual(mod.resolve_clients([pair]), {})

    def test_empty_and_invalid_inputs_never_spawn_lsof(self):
        with patch.object(mod, '_run_lsof_bounded') as run_mock:
            self.assertEqual(mod.resolve_clients([]), {})
            self.assertEqual(mod.resolve_clients(None), {})
            self.assertEqual(mod.resolve_clients('127.0.0.1:8080'), {})
            self.assertEqual(mod.resolve_clients(b'127.0.0.1:8080'), {})
            self.assertEqual(mod.resolve_clients({(('127.0.0.1', 50000), ('127.0.0.1', 8080)): 'x'}), {})
            self.assertEqual(mod.resolve_clients([], timeout=0), {})
            self.assertEqual(mod.resolve_clients([], timeout=-1), {})
            self.assertEqual(mod.resolve_clients([], timeout=float('nan')), {})
            self.assertEqual(mod.resolve_clients([], timeout=True), {})
            self.assertEqual(mod.resolve_clients([], max_output_bytes=0), {})
            self.assertEqual(mod.resolve_clients([], max_output_bytes=True), {})

            bad_pairs = [
                (('1.1.1.1', 50000), ('127.0.0.1', 8080)),
                (('127.0.0.1', 50000), ('8.8.8.8', 8080)),
                (('192.168.1.10', 50000), ('127.0.0.1', 8080)),
                (('10.0.0.2', 50000), ('127.0.0.1', 8080)),
                (('0.0.0.0', 50000), ('127.0.0.1', 8080)),
                (('2001:db8::1', 50000), ('::1', 8080)),
                (('::', 50000), ('::1', 8080)),
                (('localhost', 50000), ('127.0.0.1', 8080)),
                (('example.com', 50000), ('127.0.0.1', 8080)),
                (('::1%lo0', 50000), ('::1', 8080)),
                (('fe80::1%en0', 50000), ('::1', 8080)),
                (('127.0.0.1', True), ('127.0.0.1', 8080)),
                (('127.0.0.1', 0), ('127.0.0.1', 8080)),
                (('127.0.0.1', 65536), ('127.0.0.1', 8080)),
                (('127.0.0.1', -1), ('127.0.0.1', 8080)),
                (('127.0.0.1', 50000), ('::1', 8080)),
                (('127.0.0.1', 50000), ('127.0.0.1', 50000)),
                (('127.0.0.1', 50000, 0, 0), ('127.0.0.1', 8080)),
                (('::1', 50000, 0, 1), ('::1', 8080, 0, 0)),
                (('::1', 50000, -1, 0), ('::1', 8080, 0, 0)),
                [('127.0.0.1', 50000), ('127.0.0.1', 8080)],
                (('127.0.0.1', 50000),),
            ]
            self.assertEqual(mod.resolve_clients(bad_pairs), {})
            run_mock.assert_not_called()

    def test_max_pairs_256_and_key_preservation(self):
        pairs = [(('127.0.0.1', 40000 + i * 2), ('127.0.0.1', 8080)) for i in range(260)]
        raw_out = _lsof_proc(100, b'curl', self.uid) + b''.join(
            _lsof_tcp(10 + i, 'IPv4', f'127.0.0.1:{40000 + i * 2}', '127.0.0.1:8080')
            for i in range(260)
        )
        with patch.object(mod.sys, 'platform', 'darwin'), \
             patch.object(mod, '_run_lsof_bounded', return_value=raw_out) as run_mock:
            result = mod.resolve_clients(pairs)

        self.assertEqual(run_mock.call_count, 1)
        cmd = run_mock.call_args.args[0]
        self.assertEqual(cmd, [
            '/usr/sbin/lsof', '-nP', '-w', '-l', '-b', '-a',
            '-u', str(self.uid),
            '-i4TCP@127.0.0.1:8080',
            '-sTCP:ESTABLISHED',
            '-F', 'pcuPtTn0',
        ])
        self.assertEqual(len(result), 256)
        self.assertIn((('127.0.0.1', 40000 + 255 * 2), ('127.0.0.1', 8080)), result)
        self.assertNotIn((('127.0.0.1', 40000 + 256 * 2), ('127.0.0.1', 8080)), result)
        self.assertEqual(result[(('127.0.0.1', 40000), ('127.0.0.1', 8080))], 'curl')

    def test_ipv6_4tuple_and_ipv4_mapped_keys_preserved(self):
        k6 = (('::1', 51001, 0, 0), ('::1', 8080, 0, 0))
        km = (('::ffff:127.0.0.1', 51002, 0, 0), ('::ffff:127.0.0.1', 8081, 0, 0))
        raw_out = (
            _lsof_proc(200, b'Google\\x20Chrome', self.uid)
            + _lsof_tcp(4, 'IPv6', '[::1]:51001', '[::1]:8080')
            + _lsof_tcp(5, 'IPv6', '127.0.0.1:51002', '127.0.0.1:8081')
        )
        with patch.object(mod.sys, 'platform', 'darwin'), \
             patch.object(mod, '_run_lsof_bounded', return_value=raw_out) as run_mock:
            result = mod.resolve_clients([k6, km])

        cmd = run_mock.call_args.args[0]
        self.assertIn('-i4TCP@127.0.0.1:51002', cmd)
        self.assertIn('-i6TCP@[::1]:51001', cmd)
        self.assertEqual(result, {k6: 'Google Chrome', km: 'Google Chrome'})

    def test_port_range_compression_and_100_spec_cap(self):
        # Consecutive ports compress without bridging gaps
        targets = mod._normalize_pairs([
            (('127.0.0.1', 50000), ('127.0.0.1', 9001)),
            (('127.0.0.1', 50001), ('127.0.0.1', 9003)),
            (('127.0.0.1', 50002), ('127.0.0.1', 9005)),
            (('127.0.0.1', 50005), ('127.0.0.1', 9007)),
        ])
        filters = mod._build_lsof_inet_filters(targets)
        self.assertEqual(filters, ['-i4TCP@127.0.0.1:50000-50002,50005'])

        # >100 non-contiguous ports on BOTH peer and local sides must stay <= 100 exact specs
        many_pairs = [
            (('127.0.0.1', 40000 + i * 2), ('127.0.0.1', 50000 + i * 2))
            for i in range(150)
        ]
        many_targets = mod._normalize_pairs(many_pairs)
        capped = mod._build_lsof_inet_filters(many_targets)
        self.assertEqual(len(capped), 1)
        port_list = capped[0].split(':', 1)[1].split(',')
        self.assertLessEqual(len(port_list), mod.LSOF_MAX_INET_SPECS)
        self.assertTrue(all('-' not in tok for tok in port_list))

    def test_lsof_parsing_ambiguity_uid_reverse_and_malformed(self):
        p_ok = (('127.0.0.1', 50100), ('127.0.0.1', 8080))
        p_dup_diff = (('127.0.0.1', 50101), ('127.0.0.1', 8080))
        p_dup_same = (('127.0.0.1', 50102), ('127.0.0.1', 8080))
        p_foreign = (('127.0.0.1', 50103), ('127.0.0.1', 8080))
        p_mixed_uid = (('127.0.0.1', 50104), ('127.0.0.1', 8080))
        p_listen = (('127.0.0.1', 50105), ('127.0.0.1', 8080))

        raw = (
            # Same PID, duplicate FD + reverse gateway socket + non-TCP + REG file
            _lsof_proc(101, b'curl', self.uid)
            + _lsof_tcp(4, 'IPv4', '127.0.0.1:50100', '127.0.0.1:8080')
            + _lsof_tcp(5, 'IPv4', '127.0.0.1:50100', '127.0.0.1:8080')
            + _lsof_tcp(6, 'IPv4', '127.0.0.1:8080', '127.0.0.1:50100')
            + b'f7\x00tVREG\x00n/tmp/secret\x00\n'
            + b'f8\x00tIPv4\x00PUDP\x00n127.0.0.1:50100->127.0.0.1:8080\x00TST=ESTABLISHED\x00\n'
            + _lsof_tcp(9, 'IPv4', '127.0.0.1:50105', '127.0.0.1:8080', state='LISTEN')
            + _lsof_tcp(10, 'IPv4', '127.0.0.1:50105', '127.0.0.1:8080', state='CLOSE_WAIT')
            + _lsof_tcp(11, 'IPv4', '1.1.1.1:50100', '127.0.0.1:8080')
            + _lsof_tcp(12, 'IPv4', '127.0.0.1:50101', '127.0.0.1:8080')
            + _lsof_tcp(13, 'IPv4', '127.0.0.1:50102', '127.0.0.1:8080')
            + _lsof_tcp(14, 'IPv4', '127.0.0.1:50104', '127.0.0.1:8080')
            # Second PID: different name on p_dup_diff, same name on p_dup_same
            + _lsof_proc(102, b'python3', self.uid)
            + _lsof_tcp(4, 'IPv4', '127.0.0.1:50101', '127.0.0.1:8080')
            + _lsof_proc(103, b'curl', self.uid)
            + _lsof_tcp(4, 'IPv4', '127.0.0.1:50102', '127.0.0.1:8080')
            # Foreign UID alone and conflicting
            + _lsof_proc(104, b'otherapp', self.uid + 1)
            + _lsof_tcp(4, 'IPv4', '127.0.0.1:50103', '127.0.0.1:8080')
            + _lsof_tcp(5, 'IPv4', '127.0.0.1:50104', '127.0.0.1:8080')
        )

        with patch.object(mod.sys, 'platform', 'darwin'), \
             patch.object(mod, '_run_lsof_bounded', return_value=raw):
            res = mod.resolve_clients([p_ok, p_dup_diff, p_dup_same, p_foreign, p_mixed_uid, p_listen])

        self.assertEqual(res, {p_ok: 'curl'})

        # Truncated or malformed framing fails closed
        targets = mod._normalize_pairs([p_ok])
        self.assertEqual(mod._parse_lsof_output(raw[:-1], expected_uid=self.uid, targets=targets), {})
        self.assertEqual(mod._parse_lsof_output(b'xbad\x00\n', expected_uid=self.uid, targets=targets), {})
        self.assertEqual(mod._parse_lsof_output(b'f4\x00tIPv4\x00\n', expected_uid=self.uid, targets=targets), {})

    def test_sanitization_rejects_secrets_paths_args_pids_and_escapes(self):
        unsafe_commands = [
            b'sk-live-secret123456',
            b'sk-1234567890abcdef',
            b'ghp_abcdefghijklmnopqrstuvwxyz',
            b'eyJhbGciOiJIUzI1NiJ9',
            b'AKIAIOSFODNN7EXAMPLE',
            b'Bearer\\x20abc12345',
            b'my_secret_token',
            b'deadbeef0123456789abcdef',
            b'aB3dE6gH9jK2mN5pQ8rS',
            b'/usr/bin/python3',
            b'curl\\x20-x\\x20127.0.0.1',
            b'python\\x2054321',
            b'app\\x20(12345)',
            b'12345',
            b'app\\x00evil',
            b'app\\x1b[31m',
            b'user:pass@host',
            b'A' * 49,
            b'app\\x20pid\\x2012',
            b'\\x20leading',
            b'trailing\\x20',
            b'two\\x20\\x20spaces',
            b'bad..name',
        ]
        pairs = [(('127.0.0.1', 51000 + i), ('127.0.0.1', 8080)) for i in range(len(unsafe_commands))]
        raw = b''.join(
            _lsof_proc(500 + i, cmd, self.uid)
            + _lsof_tcp(4, 'IPv4', f'127.0.0.1:{51000 + i}', '127.0.0.1:8080')
            for i, cmd in enumerate(unsafe_commands)
        )
        with patch.object(mod.sys, 'platform', 'darwin'), \
             patch.object(mod, '_run_lsof_bounded', return_value=raw):
            self.assertEqual(mod.resolve_clients(pairs), {})

        self.assertEqual(mod.sanitize_app_name('Google Chrome'), 'Google Chrome')
        self.assertEqual(mod.sanitize_app_name('Python'), 'Python')
        self.assertEqual(mod.sanitize_app_name('node-22'), 'node-22')
        self.assertEqual(mod.sanitize_app_name('firefox.bin'), 'firefox.bin')

    def test_run_lsof_bounded_timeout_overflow_and_returncodes(self):
        cmd = ['/usr/sbin/lsof', '-nP', '-w', '-l', '-b', '-a', '-u', str(self.uid), '-i4TCP@127.0.0.1:8080', '-sTCP:ESTABLISHED', '-F', 'pcuPtTn0']

        # 1. Timeout kills and reaps and returns None
        r_fd, w_fd = os.pipe()
        self.addCleanup(lambda: os.close(w_fd))
        fake_proc = _FakePipeProc(r_fd, returncode=None)
        with patch.object(mod.os.path, 'isfile', return_value=True), \
             patch.object(mod.os, 'access', return_value=True), \
             patch.object(mod.subprocess, 'Popen', return_value=fake_proc) as popen_mock:
            out = mod._run_lsof_bounded(cmd, timeout=0.05, max_output_bytes=1024)
        self.assertIsNone(out)
        self.assertTrue(fake_proc.killed)
        self.assertTrue(fake_proc.waited)
        self.assertFalse(popen_mock.call_args.kwargs['shell'])
        self.assertEqual(popen_mock.call_args.kwargs['env'], {'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/bin'})

        # 2. Output overflow kills and reaps and returns None
        r_fd2, w_fd2 = os.pipe()
        os.write(w_fd2, b'X' * 200)
        os.close(w_fd2)
        fake_proc2 = _FakePipeProc(r_fd2, returncode=None)
        with patch.object(mod.os.path, 'isfile', return_value=True), \
             patch.object(mod.os, 'access', return_value=True), \
             patch.object(mod.subprocess, 'Popen', return_value=fake_proc2):
            out2 = mod._run_lsof_bounded(cmd, timeout=1.0, max_output_bytes=64)
        self.assertIsNone(out2)
        self.assertTrue(fake_proc2.killed)
        self.assertTrue(fake_proc2.waited)

        # 3. Return code 1 (empty / partial match) vs 2 (error) and missing binary / PermissionError
        r_fd3, w_fd3 = os.pipe()
        payload = _lsof_proc(1, b'curl', self.uid) + _lsof_tcp(4, 'IPv4', '127.0.0.1:50000', '127.0.0.1:8080')
        os.write(w_fd3, payload)
        os.close(w_fd3)
        fake_proc3 = _FakePipeProc(r_fd3, returncode=1)
        with patch.object(mod.os.path, 'isfile', return_value=True), \
             patch.object(mod.os, 'access', return_value=True), \
             patch.object(mod.subprocess, 'Popen', return_value=fake_proc3):
            out3 = mod._run_lsof_bounded(cmd, timeout=1.0, max_output_bytes=4096)
        self.assertEqual(out3, payload)

        r_fd4, w_fd4 = os.pipe()
        os.close(w_fd4)
        fake_proc4 = _FakePipeProc(r_fd4, returncode=2)
        with patch.object(mod.os.path, 'isfile', return_value=True), \
             patch.object(mod.os, 'access', return_value=True), \
             patch.object(mod.subprocess, 'Popen', return_value=fake_proc4):
            self.assertIsNone(mod._run_lsof_bounded(cmd, timeout=1.0, max_output_bytes=4096))

        with patch.object(mod.os.path, 'isfile', return_value=False):
            self.assertIsNone(mod._run_lsof_bounded(cmd, timeout=1.0, max_output_bytes=4096))

        with patch.object(mod.os.path, 'isfile', return_value=True), \
             patch.object(mod.os, 'access', return_value=True), \
             patch.object(mod.subprocess, 'Popen', side_effect=PermissionError('denied')):
            self.assertIsNone(mod._run_lsof_bounded(cmd, timeout=1.0, max_output_bytes=4096))

    def test_linux_proc_synthetic_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc_root = Path(tmp)
            (proc_root / 'net').mkdir()

            p4_ok = (('127.0.0.1', 52001), ('127.0.0.1', 8080))
            p6_ok = (('::1', 52002), ('::1', 8080))
            p4_ambig = (('127.0.0.1', 52003), ('127.0.0.1', 8080))
            p4_secret = (('127.0.0.1', 52004), ('127.0.0.1', 8080))
            p4_foreign = (('127.0.0.1', 52005), ('127.0.0.1', 8080))
            p4_listen = (('127.0.0.1', 52006), ('127.0.0.1', 8080))

            tcp_rows = [
                '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode',
                f'   0: {_linux_hex_ep("127.0.0.1", 52001)} {_linux_hex_ep("127.0.0.1", 8080)} 01 00000000:00000000 00:00000000 00000000 {self.uid} 0 1001 1',
                f'   1: {_linux_hex_ep("127.0.0.1", 8080)} {_linux_hex_ep("127.0.0.1", 52001)} 01 00000000:00000000 00:00000000 00000000 {self.uid} 0 1002 1',
                f'   2: {_linux_hex_ep("127.0.0.1", 52003)} {_linux_hex_ep("127.0.0.1", 8080)} 01 00000000:00000000 00:00000000 00000000 {self.uid} 0 1003 1',
                f'   3: {_linux_hex_ep("127.0.0.1", 52004)} {_linux_hex_ep("127.0.0.1", 8080)} 01 00000000:00000000 00:00000000 00000000 {self.uid} 0 1004 1',
                f'   4: {_linux_hex_ep("127.0.0.1", 52005)} {_linux_hex_ep("127.0.0.1", 8080)} 01 00000000:00000000 00:00000000 00000000 {self.uid + 1} 0 1005 1',
                f'   5: {_linux_hex_ep("127.0.0.1", 52006)} {_linux_hex_ep("127.0.0.1", 8080)} 0A 00000000:00000000 00:00000000 00000000 {self.uid} 0 1006 1',
            ]
            (proc_root / 'net' / 'tcp').write_text('\n'.join(tcp_rows) + '\n', encoding='ascii')

            tcp6_rows = [
                '  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode',
                f'   0: {_linux_hex_ep("::1", 52002)} {_linux_hex_ep("::1", 8080)} 01 00000000:00000000 00:00000000 00000000 {self.uid} 0 2001 1',
            ]
            (proc_root / 'net' / 'tcp6').write_text('\n'.join(tcp6_rows) + '\n', encoding='ascii')

            def make_pid(pid: int, comm: str, inodes: list[int]):
                pdir = proc_root / str(pid)
                (pdir / 'fd').mkdir(parents=True)
                (pdir / 'comm').write_text(comm + '\n', encoding='ascii')
                for idx, ino in enumerate(inodes):
                    os.symlink(f'socket:[{ino}]', pdir / 'fd' / str(idx + 3))

            make_pid(201, 'curl', [1001, 1003])
            make_pid(202, 'python3', [2001, 1003])
            make_pid(203, 'sk-secret-key', [1004])

            targets = mod._normalize_pairs([p4_ok, p6_ok, p4_ambig, p4_secret, p4_foreign, p4_listen])
            res = mod._resolve_linux_proc(
                targets,
                expected_uid=self.uid,
                timeout=1.5,
                proc_root=str(proc_root),
            )
            self.assertEqual(res, {p4_ok: 'curl', p6_ok: 'python3'})
            # A truncated scan might miss a second owner, so never guess.
            with patch.object(mod, 'LINUX_MAX_PIDS', 1):
                self.assertEqual(mod._resolve_linux_proc(
                    targets, expected_uid=self.uid, timeout=1.5, proc_root=str(proc_root)), {})

    @unittest.skipUnless(sys.platform == 'darwin' and os.path.exists('/usr/sbin/lsof'), 'requires macOS /usr/sbin/lsof')
    def test_live_macos_loopback_tcp_socket_pair(self):
        srv = self.enterContext(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
        srv.bind(('127.0.0.1', 0))
        srv.listen(1)
        cli = self.enterContext(socket.create_connection(srv.getsockname(), timeout=2))
        accepted, peer = srv.accept()
        self.enterContext(accepted)
        local = accepted.getsockname()

        live_pair = (peer, local)
        unused_pair = (('127.0.0.1', 1), ('127.0.0.1', local[1]))
        external_pair = (('1.1.1.1', peer[1]), local)

        res = mod.resolve_clients([live_pair, unused_pair, external_pair], timeout=3.0)
        self.assertEqual(set(res), {live_pair})
        app = res[live_pair]
        self.assertEqual(mod.sanitize_app_name(app), app)
        self.assertNotIn('/', app)
        self.assertNotIn(str(os.getpid()), app)
        self.assertIn('python', app.lower())

    @unittest.skipUnless(sys.platform == 'darwin' and os.path.exists('/usr/sbin/lsof'), 'requires macOS /usr/sbin/lsof')
    def test_live_macos_asyncio_extra_info_and_ipv6(self):
        async def run_async_probe():
            got = {}
            ready = asyncio.Event()

            async def handle(reader, writer):
                got['pair'] = (writer.get_extra_info('peername'), writer.get_extra_info('sockname'))
                ready.set()
                await asyncio.sleep(0.3)
                writer.close()

            server = await asyncio.start_server(handle, '127.0.0.1', 0)
            sockname = server.sockets[0].getsockname()
            _, client_writer = await asyncio.open_connection('127.0.0.1', sockname[1])
            try:
                await asyncio.wait_for(ready.wait(), timeout=2.0)
                pair = got['pair']
                res = await asyncio.to_thread(mod.resolve_clients, [pair], timeout=3.0)
                self.assertEqual(set(res), {pair})
                self.assertEqual(mod.sanitize_app_name(res[pair]), res[pair])
            finally:
                client_writer.close()
                await client_writer.wait_closed()
                server.close()
                await server.wait_closed()

        asyncio.run(run_async_probe())

        srv6 = self.enterContext(socket.socket(socket.AF_INET6, socket.SOCK_STREAM))
        try:
            srv6.bind(('::1', 0))
        except OSError as exc:
            self.skipTest(f'IPv6 loopback unavailable: {exc}')
        srv6.listen(1)
        cli6 = self.enterContext(socket.create_connection(('::1', srv6.getsockname()[1]), timeout=2))
        acc6, peer6 = srv6.accept()
        self.enterContext(acc6)
        local6 = acc6.getsockname()
        pair6 = (peer6, local6)

        res6 = mod.resolve_clients([pair6], timeout=3.0)
        self.assertEqual(set(res6), {pair6})
        self.assertEqual(mod.sanitize_app_name(res6[pair6]), res6[pair6])
        self.assertIn('python', res6[pair6].lower())


if __name__ == '__main__':
    unittest.main()
