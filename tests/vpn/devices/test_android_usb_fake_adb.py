"""Fake-ADB smart-socket wire protocol, guard TLS-failure cleanup, and hostile outputs."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import android_usb, android_usb_forward, mobile_install
from proxy_workbench.vpn.exits import VpnError
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.support.offline_guard import offline_network
from tests.vpn.devices import test_usb231


_FAKE_ADB = r"""
import os, sys
from pathlib import Path
home = Path(sys.argv[1]).parent
args = sys.argv[2:]
assert not sys.stdin.buffer.read()
assert not {'ADB_SERVER_SOCKET', 'ANDROID_SERIAL', 'ADB_VENDOR_KEYS', 'SECRET'}.intersection(os.environ)
with (home / 'calls').open('a') as log:
    print(*args, file=log)
mode = (home / 'mode').read_text()
port = (home / 'port').read_text()
active = home / 'active'
if args == ['version']:
    if mode == 'bad_version':
        print('Not an adb binary')
    else:
        print('Android Debug Bridge version 1.0.41')
    sys.exit()
assert args[:4] == ['-H', '127.0.0.1', '-P', '5037']
cmd = ' '.join(args[4:])
if cmd == 'devices -l':
    if mode == 'bad_devices_header':
        print('Corrupted output')
    elif mode == 'dup_transport':
        print('List of devices attached')
        print('OTHER device usb:1-1 transport_id:8')
        print('PRIVATE device usb:1-2 transport_id:8')
    else:
        print('List of devices attached')
        print('PRIVATE device usb:1-2 transport_id:8')
    if mode == 'tamper':
        adb_path = home / 'adb'
        adb_path.write_text(adb_path.read_text() + '# tampered\n')
elif cmd == '-t 8 get-devpath':
    print('usb:1-2')
elif cmd == '-t 8 get-serialno':
    print('PRIVATE')
elif cmd == 'forward --list':
    if mode == 'bad_forward_list':
        print('broken')
    elif mode == 'dup_forward_port':
        print('OTHER tcp:9001 tcp:9002')
        print('PRIVATE tcp:9001 tcp:9003')
    elif active.exists():
        print(f'PRIVATE tcp:{port} tcp:42000')
elif cmd == '-t 8 forward --no-rebind tcp:0 tcp:42000':
    if mode == 'port_5037':
        print('5037')
    else:
        active.touch()
        print(port)
elif cmd == '-t 8 forward --remove tcp:' + port:
    active.unlink()
else:
    sys.exit(2)
"""


_WORKER_REDIRECT = r"""
import socket, sys
from proxy_workbench.vpn.devices import android_usb_forward as usb
port = int(sys.argv[1])
_real = socket.create_connection
def _redir(address, *args, **kwargs):
    if address == ('127.0.0.1', 5037):
        return _real(('127.0.0.1', port), *args, **kwargs)
    return _real(address, *args, **kwargs)
usb.mobile_install.socket.create_connection = _redir
raise SystemExit(usb.worker(sys.argv[2:]))
"""


class _FakeSmartSocket:
    """Loopback fake ADB server answering only host:version."""

    def __init__(self, reply):
        self.reply = reply
        self.requests = []
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2)
                try:
                    data = conn.recv(64)
                    self.requests.append(data)
                    if self.reply is not None:
                        conn.sendall(self.reply)
                except OSError:
                    pass

    def close(self):
        self._stop.set()
        self.sock.close()
        self._thread.join(2)


@unittest.skipUnless(os.name == 'posix', 'fake ADB uses a POSIX executable')
class FakeADBGapsTests(unittest.TestCase):
    def setUp(self):
        self.session = test_usb231.USBSession()
        self.addCleanup(self.session.doCleanups)
        self.session.setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='fake-adb-'))).resolve()
        self.adb = self.home / 'adb'
        self.adb.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                            ' -I -S -c ' + shlex.quote(_FAKE_ADB) + ' "$0" "$@"\n')
        self.adb.chmod(0o700)
        self.port = self.session.args[3]
        (self.home / 'port').write_text(self.port)
        self.mode_file = self.home / 'mode'
        self.mode_file.write_text('')
        self.calls = self.home / 'calls'
        self.active = self.home / 'active'
        self.session.args[2:4] = ['--adb', str(self.adb), '--serial', 'PRIVATE', '--phone-port', '42000',
                                  '--confirm-forward']
        self.args = self.session.args + ['--confirm-owned-service']

    def _redirect(self, daemon_port):
        real = socket.create_connection

        def redir(address, *args, **kwargs):
            if address == ('127.0.0.1', 5037):
                return real(('127.0.0.1', daemon_port), *args, **kwargs)
            return real(address, *args, **kwargs)

        return patch.object(mobile_install.socket, 'create_connection', redir)

    def _guard_popen(self, daemon_port):
        original = subprocess.Popen

        def spawn(command, **options):
            self.assertEqual(command[2:4], ['-m', 'proxy_workbench.android_usb_forward'])
            return original(command[:2] + ['-c', _WORKER_REDIRECT, str(daemon_port)] + command[4:], **options)

        return patch.object(android_usb_forward.subprocess, 'Popen', spawn)

    def test_smart_socket_version_check_success_through_real_guard(self):
        daemon = _FakeSmartSocket(b'OKAY00040029')
        self.addCleanup(daemon.close)
        with self._guard_popen(daemon.port):
            reply = self.session.exchange(204)
        self.assertEqual(reply['status'], 204)
        self.assertEqual(reply['temporary_forward'], 'removed')
        self.assertFalse(self.active.exists())
        calls = self.calls.read_text()
        self.assertEqual(calls.count('--no-rebind'), 1)
        self.assertEqual(calls.count('--remove'), 1)
        self.assertTrue(daemon.requests)
        self.assertTrue(all(req == b'000chost:version' for req in daemon.requests))

    def test_smart_socket_mismatch_fail_eof_and_closed_port(self):
        for payload, expected in (
            (b'OKAY00040028', 'adb_server_version_mismatch'),
            (b'FAIL0003bad', 'adb_server_required'),
            (None, 'adb_server_required'),
        ):
            self.calls.unlink(missing_ok=True)
            daemon = _FakeSmartSocket(payload)
            try:
                with patch.object(android_usb_forward, 'temporary', android_usb_forward._owned), \
                        self._redirect(daemon.port):
                    res = self.session.run_cli(self.args, 3)
                self.assertEqual(res['reason'], expected)
                self.assertEqual(self.calls.read_text().splitlines(), ['version'])
            finally:
                daemon.close()

        closed = socket.socket()
        closed.bind(('127.0.0.1', 0))
        dead_port = closed.getsockname()[1]
        closed.close()
        self.calls.unlink(missing_ok=True)
        with patch.object(android_usb_forward, 'temporary', android_usb_forward._owned), \
                self._redirect(dead_port):
            res = self.session.run_cli(self.args, 3)
        self.assertEqual(res['reason'], 'adb_server_required')
        self.assertEqual(self.calls.read_text().splitlines(), ['version'])

    def test_tls_certificate_failure_still_cleans_up_via_real_guard(self):
        daemon = _FakeSmartSocket(b'OKAY00040029')
        self.addCleanup(daemon.close)
        root = issue('USB cert test')
        wrong_leaf = _leaf_cert(root, 'other.example.com')
        (self.home / 'cert.pem').write_bytes(pem(wrong_leaf))
        (self.home / 'key.pem').write_bytes(private_key(wrong_leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.home / 'cert.pem', self.home / 'key.pem')
        local = ssl.create_default_context(cadata=pem(root).decode())
        thread = threading.Thread(target=self.session.peer, args=(204, tls), daemon=True)
        thread.start()
        with self._guard_popen(daemon.port), \
                patch.object(android_usb.ssl, 'create_default_context', return_value=local):
            res = self.session.run_cli(self.args, 3)
        thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertEqual(res['reason'], 'usb_certificate_failed')
        self.assertFalse(self.active.exists())
        calls = self.calls.read_text()
        self.assertEqual(calls.count('--no-rebind'), 1)
        self.assertEqual(calls.count('--remove'), 1)
        self.assertNotIn(self.session.key, calls)

    def test_hostile_adb_outputs_and_binary_tamper(self):
        daemon = _FakeSmartSocket(b'OKAY00040029')
        self.addCleanup(daemon.close)
        original_adb = self.adb.read_bytes()
        with patch.object(android_usb_forward, 'temporary', android_usb_forward._owned), \
                self._redirect(daemon.port), \
                patch.object(android_usb.asyncio, 'open_connection', side_effect=AssertionError):
            for mode, expected, forbid_remove in (
                ('bad_devices_header', 'unexpected_device_list', True),
                ('dup_transport', 'ambiguous_transport', True),
                ('bad_forward_list', 'unexpected_forward_list', True),
                ('dup_forward_port', 'unexpected_forward_list', True),
                ('port_5037', 'usb_forward_unconfirmed', True),
                ('bad_version', 'unsupported_adb', True),
                ('tamper', 'android_tools_changed', True),
            ):
                self.adb.write_bytes(original_adb)
                self.adb.chmod(0o700)
                self.calls.unlink(missing_ok=True)
                self.active.unlink(missing_ok=True)
                self.mode_file.write_text(mode)
                res = self.session.run_cli(self.args, 3)
                self.assertEqual(res['reason'], expected, mode)
                if forbid_remove and self.calls.exists():
                    self.assertNotIn('--remove', self.calls.read_text(), mode)
                self.assertFalse(self.active.exists(), mode)
