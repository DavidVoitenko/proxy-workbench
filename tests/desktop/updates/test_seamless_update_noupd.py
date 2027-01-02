"""End-to-end tests for seamless VPN-preserving self-update (key: noupd)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.delivery import handover as delivery_handover
from proxy_workbench.desktop.updates import handover as update_handover, self_install as install, self_update
from proxy_workbench.unblock.connection import handover as connection_handover, runtime
from proxy_workbench.unblock.nodes.profile import Options
from tests.desktop.updates.test_self_update import GitHub, NEW, OLD, script
from tests.unblock.connection.test_connection_handover_noupd import (
    FAST,
    TransferableFakeCores,
    _node,
    _pid_alive,
    _probe_port,
    _repo_root,
    _wait_gone,
)


def _comes_and_adopts_script(mode: str) -> str:
    """Subprocess script simulating NEW or rolled-back OLD startup.

    modes:
      - 'adopt': opens handover, verifies/adopts core, accepts, publishes GUI word, waits for stop file
      - 'crash_before_handover': exits 3 immediately without touching handover
      - 'crash_after_fd': connects, receives SCM_RIGHTS fd, crashes os._exit(2) before accept
      - 'reject': connects, sends reject, exits 0
      - 'no_word_after_adopt': adopts and exits 3 without publishing word
    """
    return f'''
import http.server, json, os, socketserver, sys, time
data, version, token, mode, flag, ready = sys.argv[1:7]

from proxy_workbench.desktop.updates import handover as update_handover
from proxy_workbench.delivery import handover as dh
from proxy_workbench.unblock.connection import runtime

if mode == 'crash_before_handover':
    sys.exit(3)

if mode == 'crash_after_fd':
    rec = dh.open_handover(data, version=version, update_token=token or None)
    assert rec.keepalive_fd is not None
    os._exit(2)

if mode == 'reject':
    rec = dh.open_handover(data, version=version, update_token=token or None)
    rec.reject('core_unverified')
    sys.exit(0)

pending = update_handover.prepare_receive(
    data,
    version=version,
    update_token=token or None,
    timing=runtime.Timing(tick=0.1, probe=1.0, timeout=1.0),
)
assert pending is not None, 'failed to prepare_receive'
# The sender can return as soon as it receives the acknowledgement.
with open(ready, 'w') as stream:
    stream.write(str(pending.core_pid))
pending.confirm()

if mode == 'no_word_after_adopt':
    pending.session.stop()
    sys.exit(3)

class Answer(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        self.send_header('X-Workbench-Version', version)
        tok = token or json.load(open(os.path.join(data, 'self-update.json')))['installed']['token']
        self.send_header('X-Workbench-Update', tok)
        self.end_headers()
    def log_message(self, *args):
        pass

if token != 'rollback':
    server = socketserver.TCPServer(('127.0.0.1', 0), Answer)
    json.dump(dict(port=server.server_address[1]), open(os.path.join(data, 'gui-address.json'), 'w'))
    server.timeout = 0.2
    deadline = time.monotonic() + 20.0
    while not os.path.exists(flag) and time.monotonic() < deadline:
        server.handle_request()
        if os.path.exists(flag):
            break
    server.server_close()

while not os.path.exists(flag):
    time.sleep(0.02)
pending.session.stop()
'''


@unittest.skipIf(os.name == 'nt', 'Seamless handover requires POSIX AF_UNIX and SCM_RIGHTS')
class SeamlessUpdateTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.cache = self.home / 'data', self.home / 'cache'
        self.data.mkdir(mode=0o700)
        db.migrate(self.data / db.DB_FILENAME)
        folder = self.home / 'My programs'
        folder.mkdir()
        self.program = folder / 'Workbench.AppImage'
        self.program.write_bytes(script(OLD))
        self.program.chmod(0o755)
        self.place = install.Installation('appimage', self.program, 'linux-x86_64.AppImage')
        self.name = self.place.file(NEW)
        self.github = GitHub({self.name: script(NEW) + b'#' * 50_000})
        self.addCleanup(self.github.close)
        self.now = 1_800_000_000
        self.addCleanup(connection_handover.enable_for_data, self.data, False)

    def _updater(self, **options):
        opts = dict(
            place=self.place,
            source=self.github.release(),
            clock=lambda: self.now,
            current=OLD,
            **options,
        )
        updater = self_update.SelfUpdate(self.data, self.cache, **opts)
        self.addCleanup(updater.close)
        return updater

    def _version(self):
        return self.program.read_bytes().split(b'Workbench ')[1][:5].decode()

    def _start_live_session(self):
        cores = TransferableFakeCores(self.home, {'198.51.100.10': 10})
        session = runtime.Session(
            self.data,
            kill_switch=True,
            timing=FAST,
            cores=lambda: cores,
            route=lambda: ('198.51.100.1',),
            transferable=True,
        )
        self.addCleanup(session.stop)
        state = session.start([_node()], Options())
        self.assertEqual(state['state'], 'on')
        return session

    def _write_helper(self, name: str, mode: str) -> Path:
        path = self.home / f'{name}.py'
        path.write_text(_comes_and_adopts_script(mode), encoding='utf-8')
        return path

    def test_default_off_and_legacy_state_backward_compatibility(self):
        # Legacy 8-key self-update.json without keep_connection MUST load without loss and default False.
        legacy = dict(
            auto=True, checked_at=self.now, version='', notes='', code='',
            ready=None, failed=None, installed=None,
        )
        (self.data / self_update.STATE).write_text(json.dumps(legacy), encoding='utf-8')
        updater = self._updater()
        self.assertFalse(updater.keep_connection)
        self.assertFalse(updater.status()['keep_connection'])
        self.assertFalse(connection_handover.is_enabled_for_data(self.data))

        # Enabling persists and enables connection registry.
        updater.action({'action': 'self-keep-connection', 'enabled': True})
        self.assertTrue(updater.keep_connection)
        self.assertTrue(updater.status()['keep_connection'])
        self.assertTrue(connection_handover.is_enabled_for_data(self.data))
        reloaded = self._updater()
        self.assertTrue(reloaded.keep_connection)

        # Invalid payloads rejected strictly.
        for bad in (
            {'action': 'self-keep-connection', 'enabled': 1},
            {'action': 'self-keep-connection', 'enabled': True, 'extra': 1},
        ):
            with self.assertRaises(ValueError):
                updater.action(bad)

        # Disabling returns everything to exact prior behavior.
        updater.action({'action': 'self-keep-connection', 'enabled': False})
        self.assertFalse(updater.keep_connection)
        self.assertFalse(connection_handover.is_enabled_for_data(self.data))

    def test_unsupported_platform_reports_honest_status(self):
        updater = self._updater()
        with patch.object(delivery_handover.sys, 'platform', 'win32'):
            st = updater.status()
        self.assertFalse(st['handover_supported'])
        self.assertEqual(st['handover_code'], 'platform_unsupported')
        self.assertTrue(st['handover_reason'])

    def test_successful_update_keeps_core_and_held_connection_alive(self):
        session = self._start_live_session()
        core_pid = session._core.pid
        port = session.port
        held = socket.create_connection(('127.0.0.1', port), timeout=3.0)
        self.addCleanup(held.close)
        held.sendall(b'GET /hold HTTP/1.1\r\nHost: x\r\n\r\n')
        self.assertIn(f'X-Core-Pid: {core_pid}'.encode(), held.recv(4096))

        stop_flag = self.home / 'stop_new'
        ready_flag = self.home / 'ready_new'
        helper = self._write_helper('new_ok', 'adopt')
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))

        procs = []

        def spawn_new(place, arguments, environment):
            ver = self._version()
            proc = subprocess.Popen(
                [sys.executable, str(helper), str(self.data), ver, '', 'adopt', str(stop_flag), str(ready_flag)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.enterContext(proc)
            self.addCleanup(proc.kill)
            procs.append(proc)
            return proc

        updater = self._updater(leave=lambda: True, start=spawn_new)
        updater.action({'action': 'self-keep-connection', 'enabled': True})
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        lease = session.prepare_handover()
        session.stop()
        updater.attach_handover(lease)

        with patch.object(self_update, 'COMES_UP', 15):
            self.assertEqual(updater.finish(), 0)

        self.assertEqual(self._version(), NEW)
        self.assertEqual(ready_flag.read_text(), str(core_pid))
        self.assertTrue(_pid_alive(core_pid))
        held.sendall(b'after')
        self.assertEqual(held.recv(64), b'ECHO:after')
        self.assertFalse((self.data / delivery_handover.TICKET_NAME).exists())

        stop_flag.write_text('1')
        for proc in procs:
            proc.wait(timeout=10)
        self.assertTrue(_wait_gone(core_pid))

    def test_a_slow_start_has_as_long_to_take_the_connection_as_to_come_up(self):
        # The first start of a downloaded program can take longer than the usual 15 seconds of the handover.
        # The old version then ended the new one that was still starting, and took the update back.
        updater = self._updater(leave=lambda: True, start=lambda *args: None)
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        updater.attach_handover(Mock())
        with patch.object(update_handover, 'HandoverCoordinator') as coordinator, \
                patch.object(updater, '_came_up', return_value=True):
            self.assertEqual(updater.finish(), 0)
        self.assertEqual(coordinator.call_args.kwargs['timeout'], self_update.COMES_UP)

    def test_rollback_cases_keep_exact_same_core_alive(self):
        for case_name, new_mode in (
            ('crash_before_handover', 'crash_before_handover'),
            ('crash_after_fd', 'crash_after_fd'),
            ('explicit_reject', 'reject'),
        ):
            with self.subTest(case=case_name):
                # Clean state from previous subTest.
                (self.data / self_update.STATE).unlink(missing_ok=True)
                shutil.rmtree(self.cache / self_update.FOLDER, ignore_errors=True)
                self.program.write_bytes(script(OLD))
                (self.data / 'gui-address.json').unlink(missing_ok=True)

                session = self._start_live_session()
                core_pid = session._core.pid
                port = session.port
                held = socket.create_connection(('127.0.0.1', port), timeout=3.0)
                self.addCleanup(held.close)
                held.sendall(b'GET /hold HTTP/1.1\r\nHost: x\r\n\r\n')
                self.assertIn(f'X-Core-Pid: {core_pid}'.encode(), held.recv(4096))

                stop_flag = self.home / f'stop_{case_name}'
                ready_flag = self.home / f'ready_{case_name}'
                helper_new = self._write_helper(f'new_{case_name}', new_mode)
                helper_old = self._write_helper(f'old_{case_name}', 'adopt')
                env = dict(os.environ, PYTHONPATH=str(_repo_root()))
                launches = []
                procs = []

                def spawn(place, arguments, environment):
                    ver = self._version()
                    launches.append(ver)
                    if ver == NEW:
                        proc = subprocess.Popen(
                            [sys.executable, str(helper_new), str(self.data), ver, '', new_mode, str(stop_flag), str(ready_flag)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                    else:
                        proc = subprocess.Popen(
                            [sys.executable, str(helper_old), str(self.data), ver, 'rollback', 'adopt', str(stop_flag), str(ready_flag)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                    self.enterContext(proc)
                    self.addCleanup(proc.kill)
                    procs.append(proc)
                    return proc

                updater = self._updater(leave=lambda: True, start=spawn)
                updater.action({'action': 'self-keep-connection', 'enabled': True})
                updater.look()
                updater.install()
                self.assertTrue(updater.hold())
                lease = session.prepare_handover()
                session.stop()
                updater.attach_handover(lease)

                with patch.object(self_update, 'COMES_UP', 10):
                    self.assertEqual(updater.finish(), 0)

                self.assertEqual(launches, [NEW, OLD])
                self.assertEqual(self._version(), OLD)
                self.assertEqual(ready_flag.read_text(), str(core_pid))
                self.assertTrue(_pid_alive(core_pid))
                held.sendall(b'rollback')
                self.assertEqual(held.recv(64), b'ECHO:rollback')
                self.assertFalse((self.data / delivery_handover.TICKET_NAME).exists())

                stop_flag.write_text('1')
                for proc in procs:
                    proc.wait(timeout=10)
                self.assertTrue(_wait_gone(core_pid))
                held.close()

    def test_install_failure_hands_core_back_to_old_version(self):
        session = self._start_live_session()
        core_pid = session._core.pid
        stop_flag = self.home / 'stop_bad_dl'
        ready_flag = self.home / 'ready_bad_dl'
        helper = self._write_helper('old_bad_dl', 'adopt')
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))

        procs = []

        def spawn_old(place, arguments, environment):
            proc = subprocess.Popen(
                [sys.executable, str(helper), str(self.data), OLD, 'rollback', 'adopt', str(stop_flag), str(ready_flag)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.enterContext(proc)
            self.addCleanup(proc.kill)
            procs.append(proc)
            return proc

        updater = self._updater(leave=lambda: True, start=spawn_old)
        updater.action({'action': 'self-keep-connection', 'enabled': True})
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        # Corrupt downloaded file to force _install() failure.
        (self.cache / self_update.FOLDER / self.name).write_bytes(b'corrupted')
        lease = session.prepare_handover()
        session.stop()
        updater.attach_handover(lease)

        with patch.object(self_update, 'COMES_UP', 10):
            self.assertEqual(updater.finish(), 0)

        self.assertEqual(self._version(), OLD)
        self.assertEqual(ready_flag.read_text(), str(core_pid))
        self.assertTrue(_pid_alive(core_pid))
        stop_flag.write_text('1')
        for proc in procs:
            proc.wait(timeout=10)
        self.assertTrue(_wait_gone(core_pid))

    def test_double_failure_cleans_up_core_and_ticket(self):
        session = self._start_live_session()
        core_pid = session._core.pid
        stop_flag = self.home / 'stop_double'
        ready_flag = self.home / 'ready_double'
        helper = self._write_helper('crash_both', 'crash_before_handover')
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))

        procs = []

        def spawn_crash(place, arguments, environment):
            proc = subprocess.Popen(
                [sys.executable, str(helper), str(self.data), self._version(), '', 'crash_before_handover', str(stop_flag), str(ready_flag)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.enterContext(proc)
            self.addCleanup(proc.kill)
            procs.append(proc)
            return proc

        updater = self._updater(leave=lambda: True, start=spawn_crash)
        updater.action({'action': 'self-keep-connection', 'enabled': True})
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        lease = session.prepare_handover()
        session.stop()
        updater.attach_handover(lease)

        with patch.object(self_update, 'COMES_UP', 1):
            self.assertEqual(updater.finish(), 0)

        for proc in procs:
            proc.wait(timeout=10)
        self.assertEqual(self._version(), OLD)
        self.assertFalse((self.data / delivery_handover.TICKET_NAME).exists())
        self.assertTrue(_wait_gone(core_pid))


if __name__ == '__main__':
    unittest.main()
