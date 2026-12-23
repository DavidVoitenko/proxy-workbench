"""Opt-in desktop LAN acceptance inside a NIC-less Linux guest.

The lab provisions a fixed veth pair and a separate client namespace before
starting Python. No host interfaces are used and the gateway has no upstreams.
"""
from contextlib import closing
import http.client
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
from unittest.mock import patch


LOCAL = '127.0.0.1'
OTHER, PEER, LAN, MOVED = ('10.77.0.' + str(i) for i in range(1, 5))
ROUTE = '/api/gateway/lan'
GUEST = sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_LAN') == '1'


def check_guest(client=False):
    if not GUEST or not Path('/run/pwb/home-pid').is_file():
        raise RuntimeError('requires the disposable LAN guest')
    pid = int(Path('/run/pwb/home-pid').read_text())
    server_ns = os.readlink('/proc/1/ns/net')
    peer_ns = os.readlink(f'/proc/{pid}/ns/net')
    if server_ns == peer_ns or os.readlink('/proc/self/ns/net') != (peer_ns if client else server_ns):
        raise RuntimeError('expected distinct guest namespaces')
    dev = 'pwbpeer' if client else 'pwblan'
    if {name for _, name in socket.if_nameindex()} != {'lo', dev}:
        raise RuntimeError('unexpected interface')
    routes = Path('/proc/net/route').read_text().splitlines()[1:]
    if not routes or any(row.split()[0] != dev or row.split()[1] == '00000000' for row in routes):
        raise RuntimeError('unexpected route')
    return str(pid)


def status(address, port, password=None):
    from proxy_workbench.base.secrets import proxy_authorization
    headers = {'Proxy-Authorization': proxy_authorization('workbench', password)} if password else {}
    with closing(http.client.HTTPConnection(address, port, timeout=3)) as connection:
        connection.request('GET', '/status', headers=headers)
        with connection.getresponse() as response:
            if response.status == 200 and json.load(response)['available'] != 0:
                raise RuntimeError('expected an empty pool')
            return response.status


def peer():
    check_guest(client=True)
    case = unittest.TestCase()
    action, port, password = json.loads(sys.stdin.readline())
    if action == 'local':
        for address in (LAN, OTHER):
            with case.assertRaises(ConnectionRefusedError):
                with socket.create_connection((address, port), timeout=3):
                    pass
        return
    if action == 'paused':
        with case.assertRaises((ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected)):
            status(LAN, port, password)
        return
    case.assertIn(action, ('access', 'hold'))
    with case.assertRaises(ConnectionRefusedError):
        with socket.create_connection((OTHER, port), timeout=3):
            pass
    case.assertEqual(status(LAN, port), 407)
    case.assertEqual(status(LAN, port, password), 200)
    with socket.create_connection((LAN, port), timeout=3) as sock:
        case.assertEqual(sock.getsockname()[0], PEER)
        sock.sendall(b'\x05\x01\x00')
        case.assertEqual(sock.recv(2, socket.MSG_WAITALL), b'\x05\xff')
    with socket.create_connection((LAN, port), timeout=3) as sock:
        sock.sendall(b'\x05\x01\x02')
        case.assertEqual(sock.recv(2, socket.MSG_WAITALL), b'\x05\x02')
        raw = password.encode('ascii')
        sock.sendall(b'\x01\x09workbench' + bytes([len(raw)]) + raw)
        case.assertEqual(sock.recv(2, socket.MSG_WAITALL), b'\x01\x00')
        # Never issue CONNECT or ask for an upstream. Keep an authenticated
        # socket open across revocation on an unchanged, reachable address.
        if action == 'hold':
            print('authenticated', flush=True)
            sock.settimeout(20)
            try:
                case.assertEqual(sock.recv(1), b'')
            except ConnectionResetError:
                pass


@unittest.skipUnless(GUEST, 'requires the isolated LAN guest')
class GuestLan(unittest.TestCase):
    def client(self, action, password=None):
        command = ['nsenter', '-t', self.pid, '-n', '--', sys.executable, '-m', __name__, 'peer']
        data = json.dumps([action, self.port, password]) + '\n'
        if action != 'hold':
            subprocess.run(command, input=data, text=True, timeout=8, check=True)
            return
        proc = self.enterContext(subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                 text=True))
        proc.stdin.write(data)
        proc.stdin.close()
        self.assertEqual(proc.stdout.readline(), 'authenticated\n')
        return proc

    def local(self):
        state = self.app.gateway_state()
        self.assertFalse(state['lan'])
        self.assertEqual(state['listen_host'], LOCAL)
        self.assertEqual(status(LOCAL, self.port, state['password']), 200)
        self.client('local')

    def enable(self):
        result = self.web.post(ROUTE + '/preview', json={}).raise_for_status().json()
        choices = {row['address']: row for row in result['interfaces']}
        self.assertEqual(set(choices), {OTHER, LAN})
        selected = choices[LAN]
        self.assertEqual((selected['adapter'], selected['network']), ('pwblan', '10.77.0.0/29'))
        grant = dict(enabled=True, address=LAN, confirmation=selected['confirmation'])
        self.web.post(ROUTE, json=grant).raise_for_status()
        state = self.app.gateway_state()
        self.assertTrue(state['mobile_ready'])
        self.assertEqual(state['listen_host'], LAN)
        self.assertTrue(state['password'] and state['password'] not in self.used)
        self.used.add(state['password'])
        return grant, state['password']

    def pause_observer(self, password):
        from proxy_workbench.gateway import recovery as gateway_recovery
        read = self.app._gateway_addresses
        entered, resume = threading.Event(), threading.Event()

        def delayed():
            entered.set()
            resume.wait(18)
            return read()

        # Delay the real inventory read beyond the real heartbeat deadline.
        with patch.object(self.app, '_gateway_addresses', delayed):
            try:
                self.assertTrue(entered.wait(5))
                time.sleep(gateway_recovery.LAN_GAP_SECONDS + 0.2)
                self.client('paused', password)
                self.assertFalse(resume.is_set())
            finally:
                resume.set()

    def test_gateway(self):
        self.pid = check_guest()
        from proxy_workbench.desktop.updates import version_notice
        from tests.support.web_support import ServerFixture
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = self.enterContext(closing(ServerFixture(home)))
        self.app, self.web = fixture.app, fixture.client
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.app.gateway_bind = dict(host=LOCAL, port=0)
        self.web.post('/api/gateway/start', json={}).raise_for_status()
        self.port = self.app.gateway.port
        self.used = {self.app.token, self.app.gateway.token}
        no_grant = self.web.post(ROUTE, json=dict(enabled=True, address=LAN))
        self.assertEqual(no_grant.status_code, 400)
        self.local()
        print('LAN153 no grant: local only', flush=True)

        def address(action, address):
            subprocess.run(['ip', '-4', 'addr', action, address + '/29', 'dev', 'pwblan'],
                           check=True, timeout=3)

        for event in ('network', 'wake', 'failure'):
            grant, password = self.enable()
            watcher, lan = self.app._gateway_watch, self.app.gateway
            held = self.client('access' if event == 'network' else 'hold', password)
            if event == 'network':
                address('add', MOVED)
                address('del', LAN)
            elif event == 'wake':
                self.app.gateway_woke()
            else:
                self.pause_observer(password)
            self.assertTrue(watcher.wait(6))
            with self.app.mutex:
                self.assertTrue(lan._closed)
                self.assertTrue(self.app.gateway_state()['lan_reset'])
                self.assertEqual(self.app._gateway_recovery['code'], event)
            if held:
                self.assertEqual(held.wait(timeout=4), 0)
            if event == 'network':
                # Restore reachability so a missing IP cannot fake a refusal.
                address('add', LAN)
                address('del', MOVED)
            self.assertEqual(self.web.post(ROUTE, json=grant).status_code, 400)
            self.local()
            print(f'LAN153 {event}: HTTP 407/200, SOCKS5 denied/accepted, grant revoked, local only',
                  flush=True)


if __name__ == '__main__' and sys.argv[1:] == ['peer']:
    peer()
