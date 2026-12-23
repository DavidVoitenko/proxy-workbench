"""CLI validation offline, plus an opt-in acceptance run in a NIC-less Linux VM."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch


HOST = 'packages.example.test'
GROUP = '0123456789abcdef'
LOCAL = '127.0.0.1'


def profile(data, upstream):
    from proxy_workbench.gateway import group_ports
    from tests.support.gateway_support import write_export

    policy = dict(schema=1, rules=[dict(match='*.example.test', action='allow')])
    group = dict(id=GROUP, name='ci', port=8171, protocol='all', country='', max_latency=0,
                 tag='', pool_id='', selection=None, limit_bytes=4000, period='total',
                 used_bytes=0, period_start=None, route_policy=policy)
    path = data / group_ports.CONFIG
    path.write_text(json.dumps(dict(schema=1, groups=[group])))
    write_export(data, [f'http://{LOCAL}:{upstream}'])
    return path


def arguments(data, *command):
    return ['allowlist-from-usage', 'run', '--data', str(data), '--group', GROUP,
            '--strict-linux', '--timeout', '10', '--max-bytes', '512', '--allow', HOST, '--', *command]


class StrictRun(unittest.TestCase):
    def test_isolation_unavailable_never_runs_or_binds(self):
        from proxy_workbench import __main__
        from proxy_workbench.gateway import server as gateway

        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = profile(data, 8999)
        self.enterContext(patch.object(sys, 'frozen', True, create=True))
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError))
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError))
        err = StringIO()
        with redirect_stderr(err), redirect_stdout(StringIO()):
            result = __main__.main(arguments(data, sys.executable, 'never.py'))
        self.assertEqual(result, 2)
        self.assertEqual(json.loads(err.getvalue()), {'error': 'isolation_unavailable'})
        self.assertEqual(json.loads(path.read_bytes())['reserved'], [])


def client(upstream, original_ns, nested=False, *, pinned=False):
    from base64 import b64encode
    from http.client import HTTPConnection
    from urllib.parse import urlsplit

    case = unittest.TestCase()
    case.assertNotEqual(os.stat('/proc/self/ns/net').st_ino, original_ns)
    case.assertEqual(socket.if_nameindex(), [(1, 'lo')])
    case.assertTrue({'CI_PRIVATE', 'PROXY_WORKBENCH_GATEWAY_TOKEN', 'NO_PROXY', 'ALL_PROXY'}.isdisjoint(os.environ))
    with case.assertRaises(ConnectionRefusedError):
        socket.create_connection((LOCAL, upstream), timeout=2).close()
    proxy = urlsplit(os.environ['HTTP_PROXY'])
    case.assertEqual((proxy.hostname, proxy.port), (LOCAL, 8171))

    def request(name, auth=True):
        headers = {}
        if auth:
            raw = b64encode(f'{proxy.username}:{proxy.password}'.encode()).decode()
            headers['Proxy-Authorization'] = f'Basic {raw}'
        conn = HTTPConnection(LOCAL, proxy.port, timeout=3)
        try:
            conn.request('GET', f'http://{name}/test', headers=headers)
            with conn.getresponse() as response:
                return response.status, response.read()
        finally:
            conn.close()

    if pinned:
        raw = b64encode(f'{proxy.username}:{proxy.password}'.encode()).decode()
        for name, status in ((HOST, 200), ('internal.example.test', 403)):
            with socket.create_connection((LOCAL, proxy.port), timeout=3) as sock:
                sock.sendall((f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}:443\r\n'
                              f'Proxy-Authorization: Basic {raw}\r\n\r\n').encode())
                with sock.makefile('rb') as answer:
                    case.assertEqual(int(answer.readline().split()[1]), status)
        case.assertEqual(request(HOST)[0], 403)
        return 7

    case.assertEqual(request('other.example.test')[0], 403)
    case.assertEqual(request(HOST), (200, b'fixture'))
    if not nested:
        case.assertEqual(request(HOST, auth=False)[0], 407)
        subprocess.run([sys.executable, '-I', '-B', __file__, *sys.argv[1:], 'nested'], check=True)
        return 7
    return 0


@unittest.skipUnless(sys.platform == 'linux' and os.getenv('PWB_CI_GUEST') == '1',
                     'only in a disposable Linux VM with no external network adapter')
class GuestStrictRun(unittest.TestCase):
    def test_private_cli(self):
        from proxy_workbench.desktop import host as desktop

        self.assertEqual(Path('/run/ci-guest').read_text(), 'disposable')
        self.assertEqual(os.getuid(), 1000)
        self.assertEqual(socket.if_nameindex(), [(1, 'lo')])
        self.assertEqual(Path('/proc/net/route').read_text().splitlines()[1:], [])
        original = os.stat('/proc/self/ns/net').st_ino
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        received = []

        class Fixture(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(3)
                received.append(self.rfile.readline())
                while self.rfile.readline() not in (b'', b'\r\n'):
                    pass
                self.wfile.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 7\r\n\r\nfixture')

        # The runner can bind the same port concurrently. Only the private
        # listener should see the client's requests.
        occupied = self.enterContext(socket.socket())
        occupied.bind((LOCAL, 8171))
        occupied.listen()
        server = self.enterContext(socketserver.TCPServer((LOCAL, 0), Fixture))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        path = profile(data, port)
        env = dict(os.environ, CI_PRIVATE='discard', PROXY_WORKBENCH_GATEWAY_TOKEN='old',
                   NO_PROXY='*', ALL_PROXY='invalid')
        command = arguments(data, sys.executable, '-I', '-B', __file__, str(port), str(original))
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *command], env=env, timeout=25)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(received, [b'GET http://packages.example.test/test HTTP/1.1\r\n'] * 2)
        config = json.loads(path.read_bytes())
        self.assertEqual(config['reserved'], [])
        used = config['groups'][0]['used_bytes']
        self.assertTrue(0 < used <= 512)
        journal = (data / desktop.JOURNAL_NAME).read_text()
        self.assertNotIn(HOST, journal)
        events = [json.loads(line) for line in journal.splitlines()]
        self.assertTrue(events[-2]['strict_linux'])
        self.assertEqual(events[-1]['used_bytes'], used)
        self.assertEqual(os.stat('/proc/self/ns/net').st_ino, original)
        print(f'CI_GUEST direct=refused nested=refused allowed=2 blocked=403 auth=407 bytes={used}', flush=True)
        if os.getenv('PWB_CI_GUEST_DNS') == '1':
            # The disposable guest provides /etc/hosts entries. The fixture
            # records a CONNECT authority without opening any other socket.
            extra = ['--public-dns', '--allow', 'internal.example.test',
                     '--connection-timeout', '5', '--max-connection-bytes', '200']
            command[command.index('--'):command.index('--')] = extra
            command.append('pinned')
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *command], env=env, timeout=25)
            self.assertEqual(result.returncode, 7)
            self.assertEqual(len(received), 3)
            self.assertEqual(received[-1].split()[:2], [b'CONNECT', b'93.184.216.34:443'])
            self.assertEqual(json.loads(path.read_bytes())['reserved'], [])
            print('CI_DNS_PIN_PASS public=200 private=403 cleartext=403', flush=True)


if __name__ == '__main__':
    raise SystemExit(client(int(sys.argv[1]), int(sys.argv[2]), 'nested' in sys.argv[3:],
                            pinned='pinned' in sys.argv[3:]))
