"""Owner CLI over loopback TLS. Synthetic public literals never leave the fixtures."""
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPResponse
import io
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.vpn import observe as observer
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.gateway.test_group_ports import free_port


HOST = 'observer.example.org'
PEER = '45.67.89.101'
PEER6 = '2600:abcd::193'
DNS = '45.67.89.102'
OTHER = '45.67.89.103'
CHALLENGE = 'a' * 32


def serve_synthetic():
    # Only replace peer metadata after a real loopback accept. Keep the child
    # network guard, CLI parser, TLS handshake and handler unchanged.
    accept = socket.socket.accept

    def local(sock):
        raw, peer = accept(sock)
        return raw, ({'127.0.0.1': PEER, '::1': PEER6}[peer[0]], *peer[1:])

    with patch.object(socket.socket, 'accept', local):
        raise SystemExit(cli.main())


def write(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'wb') as stream:
        stream.write(data)


class ObserverServer(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Temporary observer CA')
        leaf = _leaf_cert(root, HOST)
        self.ca, self.cert, self.key = [self.home / name for name in ('ca.pem', 'chain.pem', 'key.pem')]
        write(self.ca, pem(root))
        write(self.cert, pem(leaf))
        write(self.key, private_key(leaf))
        self.port = free_port()
        self.origin = f'https://{HOST}:{self.port}'
        self.address = ('127.0.0.1', self.port)
        self.args = ['vpn-observe', 'serve', '--origin', self.origin, '--bind', '127.0.0.1',
                     '--cert', str(self.cert), '--key', str(self.key), '--confirm-owned']
        self.dns = self.home / 'records'
        self.dns.mkdir(mode=0o700)

    def start(self, *, synthetic=True, seconds=8, dns=True):
        command = ['-m', 'proxy_workbench']
        if synthetic:
            command = ['-c', 'from tests.vpn.test_vpn_observe_server import serve_synthetic; serve_synthetic()']
        extra = ['--dns-directory', str(self.dns)] if dns else []
        process = subprocess.Popen([sys.executable, *command, *self.args, '--seconds', str(seconds), *extra],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(process.communicate, timeout=5)
        self.addCleanup(process.kill)
        self.assertEqual(json.loads(process.stdout.readline()), dict(status='listening', version=1))
        return process

    @unittest.skipUnless(socket.has_ipv6, 'IPv6 unavailable')
    def test_dual_stack_ip_only(self):
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as check:
            try:
                check.bind(('::1', self.port))
            except OSError:
                self.skipTest('IPv6 loopback unavailable')
        self.args.insert(self.args.index('127.0.0.1') + 1, '::1')
        self.start(dns=False)
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(self.ca)))
        self.record()
        for family, local, expected in (('ipv4', '127.0.0.1', PEER), ('ipv6', '::1', PEER6)):
            self.assertEqual(observer._request(self.origin, HOST, self.port, family, local, CHALLENGE), (expected, []))

    def post(self, *, challenge=CHALLENGE, method='POST', headers='', path=observer._PATH):
        body = observer._json(dict(challenge=challenge, family='ipv4'))
        request = (f'{method} {path} HTTP/1.1\r\nHost: {HOST}:{self.port}\r\n'
                   f'Content-Type: application/json\r\n{headers}Content-Length: {len(body)}\r\n\r\n')
        context = ssl.create_default_context(cafile=str(self.ca))
        with socket.create_connection(self.address, timeout=3) as raw:
            with context.wrap_socket(raw, server_hostname=HOST) as client:
                client.sendall(request.encode('ascii') + body)
                with HTTPResponse(client) as response:
                    response.begin()
                    return response.status, response.read()

    def record(self, challenge=CHALLENGE, **changes):
        report = dict(name=f'pwb-{challenge}.{HOST}.', complete=True, observed_at=int(time.time()), sources=[DNS])
        report.update(changes)
        write(self.dns / (challenge + '.json'), observer._json(report))

    @unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'Private capture requires Windows Python 3.13')
    def test_cli_pair(self):
        self.start()
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(self.ca)))
        names = []

        def resolve(name, port, *args):
            if name == HOST + '.':
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (OTHER, port))]
            self.assertRegex(name, r'^pwb-[0-9a-f]{32}\.observer\.example\.org\.$')
            names.append(name)
            self.record(name[4:36], complete=len(names) == 1)
            return []

        connect = socket.socket.connect

        def local(sock, address):
            self.assertEqual(address, (OTHER, self.port))
            connect(sock, self.address)

        self.enterContext(patch.object(socket, 'getaddrinfo', resolve))
        self.enterContext(patch.object(socket.socket, 'connect', local))
        now = int(time.time())
        policy = self.home / 'policy.json'
        write(policy, observer._json(dict(version=1, device_id='lab', run_id='trial', revision=1,
                                          valid_from=now - 5, valid_until=now + 120,
                                          expected=dict(ipv4=[PEER], dns=[DNS]))))
        trial = self.home / 'trial'
        args = ['--origin', self.origin, '--confirm-owned', '--directory', str(trial)]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(['vpn-observe', 'before', *args, '--policy', str(policy)]), 0)
            before = json.loads((trial / 'before.json').read_bytes())
            with patch.object(observer.time, 'time', return_value=before['captured_at'] + 1):
                self.assertEqual(cli.main(['vpn-observe', 'after', *args]), 2)
        after = json.loads((trial / 'after.json').read_bytes())
        self.assertEqual(len(set(names)), 2)
        self.assertEqual(before['channels']['dns'], [DNS])
        self.assertEqual(after['channels']['dns'], 'unknown')
        self.assertEqual(after['channels']['ipv4'], [PEER])
        self.assertEqual(json.loads(output.getvalue().splitlines()[-1])['checks']['dns']['verdict'], 'incomplete')
        for marker in (PEER, DNS, HOST, *names):
            self.assertNotIn(marker, output.getvalue())

    def test_exact_records_and_request_boundary(self):
        process = self.start()
        self.record()
        status, content = self.post(headers=f'X-Forwarded-For: {OTHER}\r\nForwarded: for={OTHER}\r\n')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(content), dict(challenge=CHALLENGE, family='ipv4', address=PEER, dns=[DNS]))
        self.assertIsNone(json.loads(self.post(challenge='b' * 32)[1])['dns'])
        for changes in (dict(complete=1), dict(extra=True), dict(name=f'pwb-{CHALLENGE}.example.org.'),
                        dict(observed_at=int(time.time()) - 61), dict(observed_at=int(time.time()) + 120),
                        dict(sources=[]), dict(sources=[DNS, '127.0.0.1']), dict(sources=[DNS] * 65)):
            with self.subTest(changes=changes):
                self.record(**changes)
                self.assertIsNone(json.loads(self.post()[1])['dns'])
        path = self.dns / (CHALLENGE + '.json')
        self.record()
        write(path, b'{"complete":false,' + path.read_bytes()[1:])
        self.assertIsNone(json.loads(self.post()[1])['dns'])
        write(path, b'{' + b'x' * 65536)
        self.assertIsNone(json.loads(self.post()[1])['dns'])
        if os.name == 'posix':
            self.record()
            path.chmod(0o644)
            self.assertIsNone(json.loads(self.post()[1])['dns'])
            path.chmod(0o600)
            path.rename(self.home / 'external')
            path.symlink_to(self.home / 'external')
            self.assertIsNone(json.loads(self.post()[1])['dns'])
        for header in ('Host: duplicate\r\n', 'Transfer-Encoding: chunked\r\n', 'Cookie: x\r\n'):
            self.assertEqual(self.post(headers=header), (400, b''))
        self.assertEqual(self.post(challenge='../../secret'), (400, b''))
        self.assertEqual(self.post(path='/' + observer._PATH), (400, b''))
        self.assertEqual(self.post(method='GET'), (404, b''))
        self.assertEqual(self.post(method='CONNECT'), (501, b''))
        if os.name == 'posix':
            process.terminate()
            self.assertEqual(process.communicate(timeout=3), ('{"status": "stopped", "version": 1}\n', ''))
            self.assertEqual(process.returncode, 0)

    def test_unmodified_command_refuses_private_peer_and_expires_mid_handshake(self):
        process = self.start(synthetic=False, seconds=2)
        self.assertEqual(self.post(headers=f'X-Forwarded-For: {PEER}\r\n'), (400, b''))
        with socket.create_connection(self.address, timeout=3):
            self.assertEqual(process.communicate(timeout=4), ('{"status": "stopped", "version": 1}\n', ''))
        self.assertEqual(process.returncode, 0)
        with self.assertRaises(OSError):
            socket.create_connection(self.address, timeout=1)

    def test_invalid_configuration_before_bind(self):
        with patch.object(socket, 'create_server') as listener:
            for changed in (['--seconds', '901'], ['--seconds', '0'], ['--dns-directory', str(self.key)]):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(cli.main([*self.args, *changed]), 3)
                self.assertNotIn(str(self.home), output.getvalue())
            for value in ('0.0.0.0', '::', HOST, '::ffff:127.0.0.1'):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main([value if x == '127.0.0.1' else x for x in self.args]), 3)
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                cli.main(self.args[:-1])
            if os.name == 'posix':
                self.key.chmod(0o644)
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(self.args), 3)
                self.key.chmod(0o600)
            write(self.key, b'bad key')
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(self.args), 3)
            self.assertNotIn(str(self.key), output.getvalue())
            listener.assert_not_called()
