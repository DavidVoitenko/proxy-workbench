"""Tests for seamless core handover in proxy_workbench.unblock.connection."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.delivery import handover as delivery_handover
from proxy_workbench.delivery.handover import HandoverError
from proxy_workbench.desktop.updates import handover as update_handover
from proxy_workbench.unblock.connection import controller, handover as connection_handover, runtime
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.wireguard import port_runtime

# Minimal fake core + pipe-watching guard mimicking port_guard.py.
FAKE_GUARD_SCRIPT = r'''
import os, select, shutil, subprocess, sys, time
owner = int(sys.argv[1])
directory = os.getcwd()
core_script = os.path.join(directory, 'fake_core.py')
child = subprocess.Popen(
    [sys.executable, '-u', core_script, directory],
    stdin=0, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    start_new_session=True, close_fds=True,
)
try:
    os.close(0)
    os.write(1, f'{child.pid}\n'.encode('ascii'))
    while child.poll() is None:
        if select.select([owner], [], [], 0.1)[0]:
            break
finally:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(3)
    if select.select([owner], [], [], 0)[0]:
        try:
            data = os.read(owner, 1)
        except OSError:
            data = b''
        if not data:
            shutil.rmtree(directory, ignore_errors=True)
'''

FAKE_CORE_SCRIPT = r'''
import json, os, socket, socketserver, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

folder = sys.argv[1]
idle = json.loads(sys.stdin.buffer.read())
control, secret = int(idle['external-controller'].split(':')[1]), idle['secret']
lock, config, chosen, tested = threading.RLock(), {'proxies': []}, {}, {}
listener, reported, held = None, 0, {}
listener_lock = threading.Lock()

def health(server):
    path = os.path.join(folder, 'health.json')
    if not os.path.exists(path):
        return 10
    try:
        with open(path, encoding='utf-8') as stream:
            return json.load(stream).get(server, 'timeout')
    except Exception:
        return 'timeout'

def group(name):
    return next((g for g in config.get('proxy-groups', ()) if g['name'] == name), None)

def now(name):
    found = group(name)
    if not found:
        return name
    if found['type'] == 'select':
        return chosen.get(name, found['proxies'][0])
    alive = [n for n in found['proxies'] if tested.get(n)]
    return min(alive, key=tested.get) if alive else found['proxies'][0]

def leaf(name):
    chain = [name]
    while group(chain[-1]):
        chain.append(now(chain[-1]))
    return chain[::-1]

def serve(sock):
    while True:
        try:
            client, _ = sock.accept()
        except OSError:
            return
        threading.Thread(target=answer, args=(client,), daemon=True).start()

def answer(client):
    try:
        head = client.recv(4096)
        chain = leaf('Open')
        if chain[0] == 'REJECT':
            client.sendall(b'HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            return client.close()
        client.sendall(b'HTTP/1.1 200 OK\r\nX-Node: ' + chain[0].encode() + b'\r\nX-Core-Pid: ' + str(os.getpid()).encode() + b'\r\nContent-Length: 2\r\n\r\nOK')
        if b'/hold' not in head:
            return client.close()
        uid = '%08x-0000-4000-8000-000000000000' % (len(held) + 1)
        with lock:
            held[uid] = client
        while True:
            chunk = client.recv(4096)
            if not chunk:
                break
            client.sendall(b'ECHO:' + chunk)
    except OSError:
        pass
    finally:
        with lock:
            for k, v in list(held.items()):
                if v is client:
                    held.pop(k, None)
        try:
            client.close()
        except OSError:
            pass

class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True
    protocol_version = 'HTTP/1.1'
    def log_message(self, *args):
        pass
    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def handle_any(self):
        global config
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.headers.get('Authorization') != 'Bearer ' + secret:
            return self.reply(401, {'message': 'Unauthorized'})
        body = json.loads(raw) if raw else None
        parts = urlsplit(self.path)
        path = [unquote(p) for p in parts.path.split('/')[1:]]
        method = self.command
        if path == ['version']:
            return self.reply(200, {'version': 'v1.19.35', 'meta': True})
        if path == ['configs'] and method == 'PUT':
            wanted = json.loads(body['payload'])
            with lock:
                config = wanted
                chosen.clear()
            return self.listen(wanted['mixed-port'])
        if path == ['configs'] and method == 'PATCH':
            return self.listen(body['mixed-port'])
        if path == ['configs']:
            return self.reply(200, {'mixed-port': reported, 'allow-lan': bool(config.get('allow-lan', False)), 'tun': {'enable': False}})
        if path == ['group']:
            return self.reply(200, {'proxies': [
                dict(name=g['name'], type=g['type'], all=g['proxies'], now=now(g['name']))
                for g in config.get('proxy-groups', ())]})
        if path == ['connections'] and method == 'GET':
            return self.reply(200, {'connections': [dict(id=uid, chains=leaf('Open'), metadata={'host': 'x'}) for uid in list(held)]})
        if path[0] == 'connections':
            if len(path) == 1:
                for uid, c in list(held.items()):
                    try: c.close()
                    except OSError: pass
                    held.pop(uid, None)
            return self.reply(204)
        if path == ['traffic']:
            self.send_response(200)
            self.end_headers()
            while True:
                try:
                    self.wfile.write(b'{"up":1,"down":2,"upTotal":10,"downTotal":20}\n')
                    self.wfile.flush()
                    time.sleep(0.1)
                except OSError:
                    return
        if path == ['logs']:
            self.send_response(200)
            self.end_headers()
            while True:
                time.sleep(0.2)
        name, found = path[1], group(path[1])
        proxy = next((p for p in config.get('proxies', ()) if p['name'] == name), None)
        if not found and not proxy and name in ('REJECT', 'DIRECT'):
            return self.reply(200, dict(name=name, type=name.title(), alive=True))
        if not found and not proxy:
            return self.reply(404, {'message': 'Resource not found'})
        if path[2:] == ['delay']:
            target = leaf(name)[0]
            p = next((x for x in config.get('proxies', ()) if x['name'] == target), None)
            val = health(p['server']) if p else 'error'
            tested[name] = val if type(val) is int else 0
            if type(val) is int:
                return self.reply(200, {'delay': val})
            return self.reply(504, {'message': 'Timeout'})
        if method == 'PUT':
            if body['name'] not in found['proxies']:
                return self.reply(400, {'message': 'proxy not exist'})
            chosen[name] = body['name']
            return self.reply(204)
        if method == 'DELETE':
            return self.reply(204 if found['type'] != 'select' else 400)
        alive = bool(tested.get(name))
        self.reply(200, dict(dict(all=found['proxies'], now=now(name)) if found else {}, name=name, alive=alive))
    do_GET = do_PUT = do_PATCH = do_DELETE = do_POST = handle_any
    def listen(self, port):
        global listener, reported
        with listener_lock:
            if listener and listener.getsockname()[1] != port:
                try: listener.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                listener.close()
                listener = None
            if port and listener is None:
                sock = socket.socket()
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('127.0.0.1', port))
                sock.listen(16)
                listener = sock
                threading.Thread(target=serve, args=(sock,), daemon=True).start()
            reported = port
        return self.reply(204)

class Server(ThreadingHTTPServer):
    # Avoid a reverse lookup of loopback before listen(), as in test_unblock_runtime.
    server_bind = socketserver.TCPServer.server_bind

server = Server(('127.0.0.1', control), Handler)
server.daemon_threads = True
server.serve_forever()
'''


class TransferableFakeCores:
    """Drop-in Cores replacement running a real pipe-guarded fake core subprocess."""

    def __init__(self, root: Path, health: dict):
        self.root = Path(root)
        self.health = health
        self.version = 'v1.19.35'
        self.transferable = True
        self.detached = False
        self.pids = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def detach(self):
        self.detached = True

    @contextmanager
    def start(self, port, config, reservation):
        directory = Path(tempfile.mkdtemp(prefix='member-', dir=self.root))
        os.chmod(directory, 0o700)
        (directory / 'fake_core.py').write_text(FAKE_CORE_SCRIPT, encoding='utf-8')
        (directory / 'fake_guard.py').write_text(FAKE_GUARD_SCRIPT, encoding='utf-8')
        (directory / 'health.json').write_text(json.dumps(self.health), encoding='utf-8')
        reader, writer = os.pipe()
        os.set_inheritable(writer, False)
        guard = None
        child = None
        try:
            guard = subprocess.Popen(
                [sys.executable, '-u', str(directory / 'fake_guard.py'), str(reader)],
                cwd=str(directory),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                pass_fds=(reader,),
            )
            assert select.select([guard.stdout], [], [], 10)[0], 'guard did not report pid'
            pid = int(guard.stdout.readline().strip())
            self.pids.append(pid)
            with guard.stdin:
                reservation.close()
                guard.stdin.write(config.to_bytes())
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                if delivery_handover.process_owns_ports(pid, (port,)):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError(f'fake core {pid} never listened on {port}')
            ident = delivery_handover.process_identity(pid)
            child = connection_handover.TransferableChild(
                guard, pid, directory, writer, ident['started'] if ident else ''
            )
            yield child
        finally:
            if child is not None and child.detached:
                try:
                    os.close(reader)
                except OSError:
                    pass
                if guard is not None:
                    guard.stdin.close()
                    guard.stdout.close()
            else:
                if child is None or child.keepalive_fd is not None:
                    try:
                        os.write(writer, b'D')
                    except OSError:
                        pass
                if child is not None:
                    child.close_keepalive()
                else:
                    try:
                        os.close(writer)
                    except OSError:
                        pass
                try:
                    os.close(reader)
                except OSError:
                    pass
                if guard is not None:
                    guard.stdin.close()
                    guard.stdout.close()
                    guard.wait(timeout=8)
                shutil.rmtree(directory, ignore_errors=True)


def _node(name='One', server='198.51.100.10', port=443):
    return Node.build(dict(type='socks5', server=server, port=port), name, 'personal')


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def _wait_gone(pid: int, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not _pid_alive(pid):
            return True
        time.sleep(0.05)
    return not _pid_alive(pid)


def _probe_port(port: int, path: str = '/') -> bytes:
    with socket.create_connection(('127.0.0.1', port), timeout=2.0) as s:
        s.sendall(f'GET {path} HTTP/1.1\r\nHost: x\r\n\r\n'.encode())
        return s.recv(4096)


FAST = runtime.Timing(tick=0.05, probe=0.5, retry=0.05, timeout=1.0, failures=3, rescan=(0.1,), restart=(0.2,))


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


@unittest.skipIf(os.name == 'nt', 'Unix handover requires POSIX')
class ConnectionHandoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.tmp / 'data'
        self.data.mkdir(mode=0o700)

    def _start_session(self, health, *, kill_switch=True, nodes=None, options=None):
        cores = TransferableFakeCores(self.tmp, health)
        session = runtime.Session(
            self.data,
            kill_switch=kill_switch,
            timing=FAST,
            cores=lambda: cores,
            route=lambda: ('198.51.100.1',),
            transferable=True,
        )
        self.addCleanup(session.stop)
        nodes = nodes if nodes is not None else [_node()]
        state = session.start(nodes, options or Options())
        return session, cores, state

    def test_zero_drop_handover_preserves_pid_and_held_connection(self):
        session1, _cores, state1 = self._start_session({'198.51.100.10': 10}, kill_switch=True)
        self.assertEqual(state1['state'], 'on')
        core_pid = session1._core.pid
        port = session1.port

        # Open a long-lived connection through mixed-port BEFORE handover.
        held = socket.create_connection(('127.0.0.1', port), timeout=3.0)
        self.addCleanup(held.close)
        held.sendall(b'GET /hold HTTP/1.1\r\nHost: x\r\n\r\n')
        banner = held.recv(4096)
        self.assertIn(f'X-Core-Pid: {core_pid}'.encode(), banner)

        # Prepare handover and serve via HandoverServer.
        lease = session1.prepare_handover(update_token='tok_live')
        self.addCleanup(lease.abort)
        server = delivery_handover.HandoverServer()
        self.addCleanup(server.close, self.data)
        server.publish(self.data, core_pid=lease.core_pid, core_started=lease.core_started, update_token='tok_live')

        box = []
        t = threading.Thread(target=lambda: box.append(server.serve_once(lease.offer, timeout=10.0)), daemon=True)
        t.start()

        # Traffic continues working while handover is waiting.
        self.assertIn(f'X-Core-Pid: {core_pid}'.encode(), _probe_port(port))

        # Stop session1 cleanly: core MUST stay alive because it was detached!
        session1.stop()
        self.assertTrue(_pid_alive(core_pid))

        # Receiver subprocess adopts the core, verifies it, accepts, and checks held connection + cleanup.
        script = """
import os, socket, sys, time
from proxy_workbench.delivery import handover as dh
from proxy_workbench.unblock.connection import handover as ch, runtime

data, port, expected_pid, flag = sys.argv[1:5]
port, expected_pid = int(port), int(expected_pid)
rec = dh.open_handover(data, version='2.0.0', update_token='tok_live')
adoption = ch.verify_and_adopt_core(rec.offer, rec.keepalive_fd, require_closes=True)
assert adoption.core.pid == expected_pid
rec.take_keepalive()
s2 = runtime.Session(data, port=adoption.port, kill_switch=adoption.kill_switch,
                     timing=runtime.Timing(tick=0.1, probe=1.0, timeout=1.0),
                     route=lambda: ('198.51.100.1',), transferable=True)
st = s2.adopt(adoption)
assert st['state'] == 'on' and st['port'] == port
rec.accept()
with socket.create_connection(('127.0.0.1', port), timeout=2.0) as c:
    c.sendall(b'GET / HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n')
    resp = c.recv(4096)
    assert f'X-Core-Pid: {expected_pid}'.encode() in resp, resp
open(flag, 'w').write('ADOPTED')
while os.path.exists(flag):
    time.sleep(0.02)
s2.stop()
print('ADOPTED_AND_STOPPED')
"""
        flag = self.tmp / 'hold_adopted'
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))
        child = subprocess.Popen(
            [sys.executable, '-c', script, str(self.data), str(port), str(core_pid), str(flag)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.enterContext(child)
        self.addCleanup(child.kill)
        t.join(timeout=10.0)
        self.assertTrue(box and box[0]['accepted'], box)
        lease.commit()

        deadline = time.monotonic() + 5.0
        while not flag.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(flag.exists())

        # The held connection opened BEFORE handover is STILL alive and echoes bytes!
        held.sendall(b'ping')
        self.assertEqual(held.recv(64), b'ECHO:ping')
        self.assertTrue(_pid_alive(core_pid))

        # Release child; stopping session2 MUST terminate the core with no orphan.
        flag.unlink()
        out, err = child.communicate(timeout=10.0)
        self.assertEqual(child.returncode, 0, err)
        self.assertIn('ADOPTED_AND_STOPPED', out)
        self.assertTrue(_wait_gone(core_pid), 'core leaked after adopted session stopped')

    def test_kill_switch_never_drops_in_no_node_state(self):
        session1, _cores, state1 = self._start_session({'198.51.100.10': 'timeout'}, kill_switch=True)
        self.assertEqual(state1['state'], 'no_node')
        core_pid = session1._core.pid
        port = session1.port

        # Probe BEFORE handover: MUST refuse (503).
        self.assertIn(b'503', _probe_port(port))

        lease = session1.prepare_handover(update_token='ks1')
        self.addCleanup(lease.abort)
        # Probe DURING handover (after detach, before adopt): MUST STILL refuse (503)!
        self.assertIn(b'503', _probe_port(port))

        dup_fd = os.dup(lease.keepalive_fd)
        try:
            os.set_inheritable(dup_fd, False)
            adoption = connection_handover.verify_and_adopt_core(
                lease.snapshot, dup_fd, require_closes=True
            )
        except BaseException:
            os.close(dup_fd)
            raise
        self.addCleanup(adoption.core.close)
        self.assertEqual(adoption.state, 'no_node')
        s2 = runtime.Session(
            self.data, port=adoption.port, kill_switch=True, timing=FAST,
            route=lambda: ('198.51.100.1',), transferable=True,
        )
        self.addCleanup(s2.stop)
        s2.adopt(adoption)
        lease.commit()
        session1.stop()

        # Probe AFTER adoption: MUST STILL refuse (503) and same PID!
        self.assertTrue(_pid_alive(core_pid))
        self.assertIn(b'503', _probe_port(port))
        s2.stop()
        self.assertTrue(_wait_gone(core_pid))

    def test_verification_refuses_bad_offer_without_killing_core(self):
        session, _cores, state = self._start_session({'198.51.100.10': 10}, kill_switch=True)
        self.assertEqual(state['state'], 'on')
        core_pid = session._core.pid
        lease = session.prepare_handover(update_token='v1')
        self.addCleanup(lease.abort)

        # 1. Wrong/reused started timestamp.
        bad_started = json.loads(json.dumps(lease.snapshot))
        bad_started['core']['started'] = 'Mon Jan  1 00:00:00 1990'
        with self.assertRaises(HandoverError) as ctx:
            connection_handover.verify_and_adopt_core(bad_started, lease.keepalive_fd)
        self.assertEqual(ctx.exception.code, 'process_unverified')
        self.assertTrue(_pid_alive(core_pid))

        # 2. Wrong UID.
        bad_uid = json.loads(json.dumps(lease.snapshot))
        bad_uid['core']['uid'] = os.getuid() + 1
        with self.assertRaises(HandoverError) as ctx:
            connection_handover.verify_and_adopt_core(bad_uid, lease.keepalive_fd)
        self.assertEqual(ctx.exception.code, 'core_unverified')
        self.assertTrue(_pid_alive(core_pid))

        # 3. Port ownership check fails BEFORE sending secret to controller.
        secret_sent = []
        with mock.patch.object(controller.Controller, 'version', side_effect=lambda: secret_sent.append(1) or 'v1.19.35'):
            with self.assertRaises(HandoverError) as ctx:
                connection_handover.verify_and_adopt_core(
                    lease.snapshot, lease.keepalive_fd, verify_ports=lambda *a, **kw: False
                )
        self.assertEqual(ctx.exception.code, 'core_unverified')
        self.assertEqual(secret_sent, [])
        self.assertTrue(_pid_alive(core_pid))

        # 4. Wrong secret -> controller denied.
        bad_secret = json.loads(json.dumps(lease.snapshot))
        bad_secret['core']['secret'] = 'wrong-secret'
        with self.assertRaises(HandoverError) as ctx:
            connection_handover.verify_and_adopt_core(bad_secret, lease.keepalive_fd)
        self.assertEqual(ctx.exception.code, 'core_unverified')
        self.assertTrue(_pid_alive(core_pid))

        # 5. Kill-switch broken (Open points to DIRECT while closes=True).
        with mock.patch.object(controller.Controller, 'current', return_value='DIRECT'):
            with self.assertRaises(HandoverError) as ctx:
                connection_handover.verify_and_adopt_core(
                    lease.snapshot, lease.keepalive_fd, require_closes=True
                )
        self.assertEqual(ctx.exception.code, 'kill_switch_broken')
        self.assertTrue(_pid_alive(core_pid))

        # Clean abort terminates core.
        lease.abort()
        self.assertTrue(_wait_gone(core_pid))

    def test_crash_after_receiving_fd_keeps_core_alive_for_next_attempt(self):
        session, _cores, state = self._start_session({'198.51.100.10': 10}, kill_switch=True)
        self.assertEqual(state['state'], 'on')
        core_pid = session._core.pid
        lease = session.prepare_handover(update_token='c1')
        self.addCleanup(lease.abort)

        server = delivery_handover.HandoverServer()
        self.addCleanup(server.close, self.data)
        server.publish(self.data, core_pid=lease.core_pid, core_started=lease.core_started, update_token='c1')

        # First client crashes immediately after receiving SCM_RIGHTS fd and BEFORE accept!
        box1 = []
        t1 = threading.Thread(target=lambda: box1.append(server.serve_once(lease.offer, timeout=10.0)), daemon=True)
        t1.start()
        crash_script = """
import os, sys
from proxy_workbench.delivery import handover as dh
rec = dh.open_handover(sys.argv[1], version='2.0.0', update_token='c1')
assert rec.keepalive_fd is not None
os._exit(2)
"""
        env = dict(os.environ, PYTHONPATH=str(_repo_root()))
        crashed = subprocess.run([sys.executable, '-c', crash_script, str(self.data)], env=env, timeout=10.0)
        self.assertEqual(crashed.returncode, 2)
        t1.join(timeout=5.0)
        self.assertFalse(box1[0]['accepted'])
        self.assertEqual(box1[0]['code'], 'handover_aborted')
        # Core is STILL alive because sender never closed its own keepalive fd!
        self.assertTrue(_pid_alive(core_pid))

        # Rotate ticket and reclaim in-place back into session1!
        self.assertTrue(lease.reclaim(session))
        self.assertTrue(_pid_alive(core_pid))
        self.assertIn(f'X-Core-Pid: {core_pid}'.encode(), _probe_port(session.port))
        session.stop()
        self.assertTrue(_wait_gone(core_pid))

    def test_a_program_that_is_killed_during_an_update_leaves_no_core_behind(self):
        """Whoever holds the connection dies: the old program before the new one has come, or the new one right after it has
        taken over. The core without anybody ends, its port is free, and the next start does not wait for a dead program."""
        script = """
import sys, time
from pathlib import Path
from proxy_workbench.delivery import handover as delivery_handover
from proxy_workbench.desktop.updates import handover as update_handover
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.nodes.profile import Options
from tests.unblock.connection.test_connection_handover_noupd import FAST, TransferableFakeCores, _node
what, folder, data = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
if what == 'old':
    cores = TransferableFakeCores(folder, {'198.51.100.10': 10})
    session = runtime.Session(data, kill_switch=True, timing=FAST, cores=lambda: cores,
                              route=lambda: ('198.51.100.1',), transferable=True)
    session.start([_node()], Options())
    lease = session.prepare_handover(update_token='cut')
    server = delivery_handover.HandoverServer()
    server.publish(data, core_pid=lease.core_pid, core_started=lease.core_started, update_token='cut')
    print(lease.core_pid, session.port, flush=True)
    if server.serve_once(lease.offer, timeout=60.0)['accepted']:
        lease.commit()
else:
    pending = update_handover.prepare_receive(data, version='2.0.0', update_token='cut', timing=FAST)
    pending.confirm()
    print(pending.session._core.pid, pending.session.port, flush=True)
time.sleep(60)
"""
        def begin(what):
            child = subprocess.Popen([sys.executable, '-c', script, what, str(self.tmp), str(self.data)], cwd=_repo_root(),
                                     env=dict(os.environ, PYTHONPATH=str(_repo_root())), stdout=subprocess.PIPE, text=True)
            self.addCleanup(child.stdout.close)
            self.addCleanup(child.wait, 10)
            self.addCleanup(child.kill)
            return child, *map(int, child.stdout.readline().split())

        for who in ('old', 'new'):
            with self.subTest(killed=who):
                last, core, port = begin('old')
                if who == 'new':
                    first, (last, same, _) = last, begin('new')
                    self.assertEqual(same, core)
                    first.kill()                    # The old program is not needed any more, and the connection goes on.
                    first.wait(10)
                    self.assertIn(f'X-Core-Pid: {core}'.encode(), _probe_port(port))
                last.kill()
                last.wait(10)
                self.assertTrue(_wait_gone(core, 10.0), 'a core without anybody goes on')
                with socket.socket() as probe:
                    self.assertNotEqual(probe.connect_ex(('127.0.0.1', port)), 0)
                begun = time.monotonic()
                self.assertIsNone(update_handover.prepare_receive(self.data, version='2.0.0', timing=FAST))
                self.assertLess(time.monotonic() - begun, 5)

    def test_eligibility_checks(self):
        session, _cores, _state = self._start_session({'198.51.100.10': 10}, kill_switch=True)
        self.assertTrue(session.handover_eligibility(platform='darwin')['supported'])
        self.assertEqual(session.handover_eligibility(platform='win32')['code'], 'platform_unsupported')

        # A document that sends everything directly never goes to a process that would take it for the usual one.
        for paused, loaded in ((True, False), (False, True)):
            with mock.patch.object(type(session), 'paused', paused), mock.patch.object(session, '_loaded', Options(paused=loaded)):
                self.assertEqual(session.handover_eligibility(platform='darwin')['code'], 'paused')

        # Elevated TUN device not eligible.
        with mock.patch.object(session, '_device', object()):
            self.assertEqual(session.handover_eligibility(platform='darwin')['code'], 'elevated_device_unsupported')

        # Local helper (desync_port) not eligible.
        with mock.patch.object(session, '_options', Options(desync_port=9999)):
            self.assertEqual(session.handover_eligibility(platform='darwin')['code'], 'local_helper_unsupported')

        # Non-transferable core not eligible.
        with mock.patch.object(type(session._core), 'transferable', new_callable=mock.PropertyMock, return_value=False):
            self.assertEqual(session.handover_eligibility(platform='darwin')['code'], 'core_not_transferable')


if __name__ == '__main__':
    unittest.main()
