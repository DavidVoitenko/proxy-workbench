"""Tests for the verified local handover channel (proxy_workbench.delivery.handover)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from proxy_workbench.delivery import handover
from proxy_workbench.delivery.handover import HandoverError


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _spawn_client(script: str, *args: str, timeout: float = 15.0) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(_repo_root()))
    return subprocess.run(
        [sys.executable, '-c', script, *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


@unittest.skipIf(os.name == 'nt', 'Unix handover channel requires POSIX AF_UNIX and SCM_RIGHTS')
class SupportStatusTests(unittest.TestCase):
    def test_supported_platforms_and_modes(self):
        for plat in ('darwin', 'linux'):
            st = handover.support_status(plat)
            self.assertTrue(st['supported'])
            self.assertEqual(st['code'], 'ready')
        # Proxy with kill switch (no system proxy) is supported.
        self.assertTrue(handover.support_status('darwin', kill_switch=True)['supported'])
        # System proxy without kill switch is supported.
        self.assertTrue(handover.support_status('linux', system_proxy=True)['supported'])

    def test_unsupported_platforms_and_modes(self):
        self.assertEqual(handover.support_status('win32')['code'], 'platform_unsupported')
        self.assertFalse(handover.support_status('win32')['supported'])
        self.assertEqual(handover.support_status('darwin', elevated=True)['code'], 'elevated_device_unsupported')
        self.assertEqual(handover.support_status('linux', local_helper=True)['code'], 'local_helper_unsupported')
        conflict = handover.support_status('darwin', system_proxy=True, kill_switch=True)
        self.assertFalse(conflict['supported'])
        self.assertEqual(conflict['code'], 'system_proxy_kill_switch_conflict')


@unittest.skipIf(os.name == 'nt', 'Unix ticket permissions require POSIX')
class TicketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def _valid_payload(self, **overrides):
        now = time.time()
        payload = dict(
            protocol=handover.PROTOCOL,
            token='a' * 64,
            socket=str(self.tmp / 'handover.sock'),
            sender_pid=os.getpid(),
            sender_uid=os.getuid(),
            core_pid=os.getpid(),
            core_started='Sat Dec 26 12:00:00 2026',
            update_token='tok_1',
            created_at=now,
            expires_at=now + 60.0,
        )
        payload.update(overrides)
        return payload

    def test_write_sets_0600_and_roundtrips(self):
        payload = self._valid_payload()
        path = handover.write_ticket(self.tmp, payload)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        loaded = handover.read_ticket(self.tmp)
        self.assertEqual(loaded, payload)
        handover.remove_ticket(self.tmp)
        with self.assertRaises(HandoverError) as ctx:
            handover.read_ticket(self.tmp)
        self.assertEqual(ctx.exception.code, 'ticket_missing')

    def test_rejects_symlink_ticket(self):
        real = self.tmp / 'real.json'
        real.write_text(json.dumps(self._valid_payload()), encoding='utf-8')
        os.chmod(real, 0o600)
        (self.tmp / handover.TICKET_NAME).symlink_to(real)
        with self.assertRaises(HandoverError) as ctx:
            handover.read_ticket(self.tmp)
        self.assertEqual(ctx.exception.code, 'unsafe_ticket')

    def test_rejects_world_or_group_readable_ticket(self):
        path = handover.write_ticket(self.tmp, self._valid_payload())
        for mode in (0o640, 0o604, 0o644):
            with self.subTest(mode=oct(mode)):
                os.chmod(path, mode)
                with self.assertRaises(HandoverError) as ctx:
                    handover.read_ticket(self.tmp)
                self.assertEqual(ctx.exception.code, 'unsafe_ticket')

    def test_rejects_expired_and_invalid_tickets(self):
        now = time.time()
        cases = [
            ('ticket_expired', self._valid_payload(created_at=now - 100, expires_at=now - 10)),
            ('invalid_ticket', self._valid_payload(protocol=99)),
            ('invalid_ticket', self._valid_payload(token='bad')),
            ('invalid_ticket', self._valid_payload(socket='relative.sock')),
            ('invalid_ticket', self._valid_payload(sender_pid=1)),
            ('unsafe_ticket', self._valid_payload(sender_uid=os.getuid() + 1)),
            ('invalid_ticket', self._valid_payload(created_at=now, expires_at=now + 1000)),
        ]
        for expected_code, payload in cases:
            with self.subTest(code=expected_code, payload=payload):
                handover.write_ticket(self.tmp, payload)
                with self.assertRaises(HandoverError) as ctx:
                    handover.read_ticket(self.tmp)
                self.assertEqual(ctx.exception.code, expected_code)

    def test_rejects_oversized_and_malformed_ticket(self):
        target = self.tmp / handover.TICKET_NAME
        target.write_bytes(b'{' + b' ' * (handover.MAX_TICKET_BYTES + 10) + b'}')
        os.chmod(target, 0o600)
        with self.assertRaises(HandoverError) as ctx:
            handover.read_ticket(self.tmp)
        self.assertEqual(ctx.exception.code, 'unsafe_ticket')

        target.write_bytes(b'not-json')
        os.chmod(target, 0o600)
        with self.assertRaises(HandoverError) as ctx:
            handover.read_ticket(self.tmp)
        self.assertEqual(ctx.exception.code, 'invalid_ticket')

    def test_rejects_hardlinked_ticket(self):
        path = handover.write_ticket(self.tmp, self._valid_payload())
        os.link(path, self.tmp / 'hardlink.json')
        with self.assertRaises(HandoverError) as ctx:
            handover.read_ticket(self.tmp)
        self.assertEqual(ctx.exception.code, 'unsafe_ticket')


@unittest.skipIf(os.name == 'nt', 'Unix channel and SCM_RIGHTS require POSIX')
class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_peer_credentials_and_process_identity(self):
        ident = handover.process_identity(os.getpid())
        self.assertIsNotNone(ident)
        self.assertEqual(ident['uid'], os.getuid())
        self.assertTrue(ident['started'])

        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with a, b:
            uid, pid = handover.peer_credentials(a)
            self.assertEqual(uid, os.getuid())
            self.assertEqual(pid, os.getpid())

    def test_process_owns_ports_positive_and_negative(self):
        with socket.socket() as s1, socket.socket() as s2:
            s1.bind(('127.0.0.1', 0))
            s1.listen(1)
            s2.bind(('127.0.0.1', 0))
            s2.listen(1)
            p1, p2 = s1.getsockname()[1], s2.getsockname()[1]
            self.assertTrue(handover.process_owns_ports(os.getpid(), (p1, p2)))
            with socket.socket() as free:
                free.bind(('127.0.0.1', 0))
                unused = free.getsockname()[1]
            self.assertFalse(handover.process_owns_ports(os.getpid(), (p1, unused)))

    def test_server_passes_fd_and_ignores_spoofed_clients(self):
        server = handover.HandoverServer()
        self.addCleanup(server.close, self.tmp)
        server.publish(self.tmp, core_pid=os.getpid(), core_started='s', update_token='u1')
        ticket = handover.read_ticket(self.tmp)
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        writer_closed = False

        result_box = []
        t = threading.Thread(
            target=lambda: result_box.append(
                server.serve_once(lambda: (dict(ok=True), [writer]), timeout=10.0)
            ),
            daemon=True,
        )
        t.start()

        # First: an attacker sends a spoofed pid and wrong token. Server MUST reject and keep listening!
        attacker_script = """
import sys
from proxy_workbench.delivery import handover
data, sock_path, bad_token = sys.argv[1:4]
import socket
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(sock_path)
handover.send_packet(s, dict(type='hello', protocol=1, token=bad_token, pid=os.getpid() if 'os' in globals() else 999999, version='x', update_token='u1'))
reply, _ = handover.recv_packet(s, max_fds=0)
s.close()
assert reply['type'] == 'error' and reply['code'] in ('wrong_token', 'pid_mismatch'), reply
print('ATTACK_REJECTED:' + reply['code'])
"""
        atk = _spawn_client(attacker_script, str(self.tmp), str(server.socket_path), '0' * 64)
        self.assertEqual(atk.returncode, 0, atk.stderr)
        self.assertIn('ATTACK_REJECTED:', atk.stdout)

        # Second: wrong update_token must also be rejected without consuming the server.
        with self.assertRaises(HandoverError) as ctx:
            handover.open_handover(self.tmp, version='9.9.9', update_token='wrong')
        self.assertEqual(ctx.exception.code, 'wrong_token')

        # Third: legitimate child connects, receives SCM_RIGHTS fd, accepts, and writes after sender closes writer!
        ready_file = self.tmp / 'child_ready'
        go_file = self.tmp / 'go'
        client_script = """
import os, sys, time
from proxy_workbench.delivery import handover
data, ready, go = sys.argv[1:4]
rec = handover.open_handover(data, version='9.9.9', update_token='u1')
assert rec.offer == {'ok': True}, rec.offer
assert rec.keepalive_fd is not None
fd = rec.take_keepalive()
rec.accept()
open(ready, 'w').write('ok')
while not os.path.exists(go):
    time.sleep(0.01)
os.write(fd, b'ALIVE')
os.close(fd)
print('CLIENT_OK')
"""
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))
        child = subprocess.Popen(
            [sys.executable, '-c', client_script, str(self.tmp), str(ready_file), str(go_file)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        t.join(timeout=10.0)
        self.assertEqual(len(result_box), 1)
        self.assertTrue(result_box[0]['accepted'], result_box[0])
        self.assertEqual(result_box[0]['peer_pid'], child.pid)

        deadline = time.monotonic() + 5.0
        while not ready_file.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(ready_file.exists())

        # Sender closes its copy of writer; child MUST still keep the pipe open and write 'ALIVE'.
        os.close(writer)
        writer_closed = True
        go_file.write_text('1')
        out, err = child.communicate(timeout=10.0)
        self.assertEqual(child.returncode, 0, err)
        self.assertIn('CLIENT_OK', out)
        self.assertEqual(os.read(reader, 16), b'ALIVE')
        self.assertEqual(os.read(reader, 16), b'')
        self.assertTrue(writer_closed)
        self.assertEqual(ticket['sender_pid'], os.getpid())

    def test_client_rejects_unsafe_socket_permissions(self):
        server = handover.HandoverServer()
        self.addCleanup(server.close, self.tmp)
        server.publish(self.tmp, core_pid=os.getpid(), core_started='s', update_token='u1')
        os.chmod(server.socket_path, 0o666)
        with self.assertRaises(HandoverError) as ctx:
            handover.open_handover(self.tmp, update_token='u1')
        self.assertEqual(ctx.exception.code, 'unsafe_socket')

    def test_client_rejects_wrong_sender_pid(self):
        server = handover.HandoverServer()
        self.addCleanup(server.close, self.tmp)
        server.publish(self.tmp, core_pid=os.getpid(), core_started='s', update_token='u1')
        ticket = handover.read_ticket(self.tmp)
        ticket['sender_pid'] = os.getppid() if os.getppid() > 1 else os.getpid() + 1
        handover.write_ticket(self.tmp, ticket)
        with self.assertRaises(HandoverError) as ctx:
            handover.open_handover(self.tmp, update_token='u1')
        self.assertEqual(ctx.exception.code, 'peer_mismatch')

    def test_timeout_returns_handover_timeout(self):
        server = handover.HandoverServer()
        self.addCleanup(server.close, self.tmp)
        server.publish(self.tmp, core_pid=os.getpid(), core_started='s', update_token='u1')
        result = server.serve_once(lambda: ({}, []), timeout=0.25)
        self.assertFalse(result['accepted'])
        self.assertEqual(result['code'], 'handover_timeout')

    def test_client_reject_closes_only_client_fd(self):
        server = handover.HandoverServer()
        self.addCleanup(server.close, self.tmp)
        server.publish(self.tmp, core_pid=os.getpid(), core_started='s', update_token='u1')
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)

        box = []
        t = threading.Thread(
            target=lambda: box.append(server.serve_once(lambda: (dict(k=1), [writer]), timeout=10.0)),
            daemon=True,
        )
        t.start()
        script = """
import sys
from proxy_workbench.delivery import handover
rec = handover.open_handover(sys.argv[1], version='2.0.0', update_token='u1')
rec.reject('core_unverified')
print('REJECTED')
"""
        done = _spawn_client(script, str(self.tmp))
        self.assertEqual(done.returncode, 0, done.stderr)
        t.join(timeout=5.0)
        self.assertFalse(box[0]['accepted'])
        self.assertEqual(box[0]['code'], 'core_unverified')
        # Sender's write end is still usable (pipe not broken!).
        os.write(writer, b'X')
        self.assertEqual(os.read(reader, 1), b'X')


if __name__ == '__main__':
    unittest.main()
