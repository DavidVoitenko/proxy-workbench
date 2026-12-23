"""One real CI client and a synthetic upstream. Both endpoints stay on loopback."""
from base64 import b64encode
from contextlib import contextmanager, redirect_stderr, redirect_stdout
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
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit


LOCAL = '127.0.0.1'
HOST = 'packages.example.test'
REPLY = b'HTTP/1.1 200 OK\r\nContent-Length: 1024\r\n\r\n' + b'x' * 1024


def client(mode):
    case = unittest.TestCase()
    proxy = urlsplit(os.environ['HTTP_PROXY'])
    case.assertEqual(proxy.hostname, LOCAL)
    auth = b64encode(f'{proxy.username}:{proxy.password}'.encode()).decode()

    def connect(line='', extra=''):
        sock = socket.create_connection((LOCAL, proxy.port), timeout=4)
        if line:
            sock.sendall((f'{line} HTTP/1.1\r\nHost: {HOST}\r\n'
                          f'Proxy-Authorization: Basic {auth}\r\n{extra}\r\n').encode())
        return sock

    def tunnel():
        sock = connect(f'CONNECT {HOST}:443')
        with sock.makefile('rb') as stream:
            case.assertTrue(stream.readline().startswith(b'HTTP/1.1 200'))
            case.assertEqual(stream.readline(), b'\r\n')
        return sock

    def read(sock):
        with sock.makefile('rb') as stream:
            return stream.read()

    if mode == 'dns':
        with connect(f'GET http://{HOST}/') as cleartext:
            case.assertTrue(read(cleartext).startswith(b'HTTP/1.1 403'))
        with connect('CONNECT other.example.test:443') as denied:
            case.assertTrue(read(denied).startswith(b'HTTP/1.1 403'))
        with tunnel() as allowed:
            allowed.sendall(b'abc')
            case.assertEqual(read(allowed), b'x' * 7)
        for _ in range(3):
            with connect(f'CONNECT {HOST}:443') as denied:
                case.assertTrue(read(denied).startswith(b'HTTP/1.1 403'))
    elif mode == 'tunnels':
        with tunnel() as first, tunnel() as second:
            for sock in (first, second):
                sock.sendall(b'abc')
                case.assertEqual(read(sock), b'x' * 7)
        with tunnel() as last:
            last.sendall(b'abc')
            case.assertEqual(read(last), b'x' * 3)
        with connect(f'CONNECT {HOST}:443') as refused:
            case.assertTrue(read(refused).startswith(b'HTTP/1.1 429'))
    elif mode == 'time':
        start = time.monotonic()
        with connect() as idle, tunnel() as quiet, connect(f'GET http://{HOST}/slow') as waiting:
            case.assertEqual(read(idle), b'')
            case.assertEqual(read(quiet), b'')
            answer = read(waiting)
            case.assertTrue(answer.startswith(b'HTTP/1.1 100 Continue'))
            case.assertNotIn(b'200 OK', answer)
        elapsed = time.monotonic() - start
        case.assertGreater(elapsed, 0.7)
        case.assertLess(elapsed, 2.8)
        with connect(f'GET http://{HOST}/ok') as fresh:
            case.assertEqual(read(fresh), REPLY)
    elif mode == 'http':
        with connect(f'POST http://{HOST}/upload', 'Content-Length: 1024\r\n') as upload:
            upload.sendall(b'y' * 1024)
            case.assertEqual(read(upload), b'')
        with connect(f'GET http://{HOST}/ok') as download:
            Path(sys.argv[2]).write_bytes(read(download))
    return 7


if __name__ == '__main__':
    raise SystemExit(client(sys.argv[1]))


class Fixture(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        head = bytearray()
        while line := self.rfile.readline():
            head.extend(line)
            if line == b'\r\n':
                break
        self.server.headers.append(bytes(head))
        try:
            if head.startswith(b'CONNECT '):
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
                if self.rfile.read(3) == b'abc':
                    self.wfile.write(b'x' * 128)
            elif head.startswith(b'POST '):
                self.server.upload = self.rfile.read(1024)
                self.server.upload_done.set()
            elif b'/slow ' in head:
                for _ in range(16):
                    self.wfile.write(b'HTTP/1.1 100 Continue\r\n\r\n')
                    time.sleep(0.2)
                self.wfile.write(REPLY)
            else:
                self.wfile.write(REPLY)
        except (BrokenPipeError, ConnectionResetError):
            pass


class ConnectionLimits(unittest.TestCase):
    def setUp(self):
        from tests.support.offline_guard import offline_network
        from tests.project.test_ci_strict_linux import GROUP, profile

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(socketserver.ThreadingTCPServer((LOCAL, 0), Fixture))
        self.server.headers = []
        self.server.upload_done = threading.Event()
        self.path = profile(self.data, self.server.server_address[1])
        self.config = json.loads(self.path.read_bytes())
        with socket.socket() as sock:
            sock.bind((LOCAL, 0))
            self.port = sock.getsockname()[1]
        self.config['groups'][0]['port'] = self.port
        self.args = ['allowlist-from-usage', 'run', '--data', str(self.data), '--group', GROUP,
                     '--allow', HOST, '--timeout', '10']

    def run_client(self, mode, *limits):
        from proxy_workbench import __main__
        from proxy_workbench.desktop import host as desktop

        self.path.write_text(json.dumps(self.config))
        thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        result = self.data / 'received'
        cmd = [*self.args, *limits, '--', sys.executable, '-I', '-B', '-S', __file__, mode, str(result)]
        if '--strict-linux' in cmd or '--public-dns' in cmd:
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                status = __main__.main(cmd)
            self.assertEqual((status, out.getvalue(), err.getvalue()), (7, '', ''))
        else:
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *cmd],
                                  cwd=Path(__file__).resolve().parents[2], capture_output=True, timeout=20)
            self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (7, b'', b''))
        saved = json.loads(self.path.read_bytes())
        self.assertEqual(saved['reserved'], [])
        self.assertEqual(saved['groups'][0]['route_policy'], self.config['groups'][0]['route_policy'])
        journal = (self.data / desktop.JOURNAL_NAME).read_text()
        for value in (HOST, __file__, str(result), 'http://ci:'):
            self.assertNotIn(value, journal)
        for head in self.server.headers:
            self.assertNotIn(b'proxy-authorization', head.lower())
        start, end = [json.loads(line) for line in journal.splitlines()][-2:]
        self.assertEqual(end['exit_code'], 7)
        self.assertEqual(saved['groups'][0]['used_bytes'], self.config['groups'][0]['used_bytes'] + end['used_bytes'])
        return start, end['used_bytes']

    def test_connect_pins_one_public_answer_and_rechecks_after_a_change(self):
        import asyncio
        # The fixture consumes the CONNECT line locally. It never dials the pin.
        public = (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))
        local = (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))
        answers = [[public], [public, local], [], socket.gaierror()]
        with patch.object(asyncio.BaseEventLoop, 'getaddrinfo', side_effect=answers) as dns:
            start, used = self.run_client('dns', '--max-bytes', '50', '--max-connection-bytes', '10',
                                          '--public-dns')
        self.assertTrue(start['public_dns'])
        self.assertEqual(used, 10)
        self.assertEqual(len(self.server.headers), 1)
        self.assertTrue(self.server.headers[0].startswith(b'CONNECT 93.184.216.34:443 '))
        self.assertNotIn(HOST.encode(), self.server.headers[0])
        self.assertEqual([c.args for c in dns.await_args_list], [(HOST + '.', 443)] * 4)

    def test_connections_independent_until_job_cap(self):
        start, used = self.run_client('tunnels', '--max-bytes', '26', '--max-connection-bytes', '10')
        self.assertEqual((start['max_connection_bytes'], used), (10, 26))

    def test_strict_supplied_socket_and_group_cap(self):
        from proxy_workbench.gateway import allowlist_from_usage_linux as linux

        # Substitute only namespace creation. Keep the actual listener,
        # socket handoff, child, relay and accounting in this local test.
        @contextmanager
        def supplied_socket(program, port, env):
            with socket.socket() as sock:
                sock.bind((LOCAL, port))
                yield sock, lambda timeout: subprocess.run(program, env=env, timeout=timeout).returncode

        self.config['groups'][0]['used_bytes'] = 3974
        with patch.object(linux, 'isolated', supplied_socket):
            start, used = self.run_client('tunnels', '--strict-linux', '--max-bytes', '99',
                                          '--max-connection-bytes', '10', '--connection-timeout', '5')
        self.assertTrue(start['strict_linux'])
        self.assertEqual((start['connection_timeout'], used), (5, 26))

    def test_time_covers_handshake_idle_tunnel_and_repeated_http_heads(self):
        start, used = self.run_client('time', '--max-bytes', '4000', '--connection-timeout', '1')
        self.assertEqual((start['connection_timeout'], start['timeout']), (1, 10))
        self.assertGreater(used, len(REPLY))

    def test_plain_http_includes_request_and_response_heads_and_upload(self):
        _, used = self.run_client('http', '--max-bytes', '4000', '--max-connection-bytes', '180')
        # POST and GET run on different server threads. Either may record
        # its headers first, even though the client made the POST first.
        self.assertTrue(self.server.upload_done.wait(2))
        self.assertEqual(len(self.server.headers), 2)
        headers = {head.split(b' ', 1)[0]: head for head in self.server.headers}
        upload, download = headers[b'POST'], headers[b'GET']
        self.assertEqual(self.server.upload, b'y' * (180 - len(upload)))
        self.assertEqual((self.data / 'received').read_bytes(), REPLY[:180 - len(download)])
        self.assertEqual(used, 360)

    def test_invalid_or_repeated_limits_rejected_before_launch(self):
        from proxy_workbench import __main__

        for flag, limit in [('--max-connection-bytes', 20), ('--connection-timeout', 10)]:
            for values in [('0',), ('-1',), ('bad-value',), (str(limit + 1),), ('1', flag, '2')]:
                with self.subTest(flag=flag, values=values), redirect_stderr(StringIO()) as err:
                    status = __main__.main([*self.args, '--max-bytes', '20', flag, *values, '--', 'unused'])
                    self.assertEqual(status, 2)
                    self.assertEqual(json.loads(err.getvalue()), {'error': 'invalid_arguments'})


class ConnectionDeadline(unittest.IsolatedAsyncioTestCase):
    async def test_reservation_crossing_deadline_cannot_forward_or_charge_bytes(self):
        import asyncio
        from io import BytesIO
        from proxy_workbench.gateway.allowlist_from_usage_limits import _ConnectionBudget
        from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit

        loop = asyncio.get_running_loop()
        with patch.object(loop, 'time', return_value=0) as monotonic:
            def reserve(start, floor):
                monotonic.return_value = 2

            budget = TrafficBudget(50, period='day', period_start=0, clock=lambda: 86400, reserve_window=reserve)
            budget.pin_session_limit(30)
            meter = _ConnectionBudget(budget, 10)
            meter.deadline.set(1)
            transfer = meter.attach()
            output = BytesIO()
            with self.assertRaises(TrafficLimit):
                transfer.write(output, b'example')
            transfer.close()
            self.assertEqual(output.getvalue(), b'')
            self.assertEqual(budget.session_snapshot()['used_bytes'], 0)


class DnsPolicy(unittest.TestCase):
    def test_deny_local_metadata_and_transition_addresses_in_mixed_results(self):
        from proxy_workbench.gateway.allowlist_from_usage_limits import _public_address

        def row(value):
            if ':' in value:
                return socket.AF_INET6, socket.SOCK_STREAM, 6, '', (value, 443, 0, 0)
            return socket.AF_INET, socket.SOCK_STREAM, 6, '', (value, 443)

        valid = row('2001:4860:4860::8888')
        self.assertEqual(_public_address([valid]), valid[4][0])
        for bad in ('127.0.0.1', '10.0.0.1', '169.254.169.254', '168.63.129.16',
                    '100.64.0.1', '192.168.3.4', '0.0.0.0', '239.0.0.1', '::', '::1',
                    '::ffff:7f00:1', 'fe80::1', 'fc00::1', 'ff02::1', '64:ff9b::a00:1',
                    '2001::1', '2002:7f00:1::', '2001:db8::1', '3fff::1'):
            with self.subTest(ip=bad), self.assertRaises(ValueError):
                _public_address([valid, row(bad)])
