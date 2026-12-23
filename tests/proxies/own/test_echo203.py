"""Owner's separate echo process, reached over two real loopback TLS connections."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import select
import socket
import subprocess
import sys
import threading
import unittest

from proxy_workbench import __main__
from proxy_workbench.proxies.own import check as personal_check, check_ipv6 as personal_check_ipv6
from tests.sites import test_ipv6_pair197 as pair


class _Tunnel(BaseHTTPRequestHandler):
    """Relay opaque TLS only to the fixture's two loopback sockets."""
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        host = self.server.routes[self.path]
        with socket.create_connection((host, self.server.port), timeout=4) as upstream:
            self.send_response_only(200)
            self.end_headers()
            client = self.connection
            client.settimeout(4)
            try:
                while True:
                    readable, _, _ = select.select([client, upstream], [], [], 4)
                    if not readable:
                        return
                    for source in readable:
                        chunk = source.recv(65536)
                        if not chunk:
                            return
                        (upstream if source is client else client).sendall(chunk)
            except OSError:
                return


class PeerEcho(unittest.TestCase):
    setUp = pair.FamilyPair.setUp
    cli = pair.FamilyPair.cli
    access = pair.FamilyPair.access

    def echo(self, *, tls=False):
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
                probe.bind(('::1', 0))
        except OSError:
            self.skipTest('IPv6 loopback unavailable')
        args = [sys.executable, '-B', '-m', 'proxy_workbench', 'ipv6-pair', 'serve-echo', '--port', '0']
        if tls:
            key = self.home / 'echo.key'
            key.chmod(0o600)
            args.extend(['--cert', str(self.home / 'echo.pem'), '--key', str(key)])
        server = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        def stop():
            if server.poll() is None:
                server.terminate()
            out, err = server.communicate(timeout=10)
            self.assertEqual((out, err), ('', ''))

        self.addCleanup(stop)
        with ThreadPoolExecutor(1) as pool:
            try:
                line = pool.submit(server.stdout.readline).result(timeout=15)
            except TimeoutError:
                server.kill()
                raise
        self.assertTrue(line, 'echo did not start')
        result = json.loads(line)
        self.assertEqual(result, dict(status='listening', port=result['port'], path='/peer-family',
                                      scheme='https' if tls else 'http', seconds=300))
        return result['port']

    def test_paired_cli_through_opaque_tunnels_and_crossed_real_peers(self):
        port = self.echo(tls=True)
        proxy = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
        proxy.port = port
        v4, v6 = f'{pair.V4}:{port}', f'[{pair.IP}]:{port}'
        proxy.routes = {v4: '127.0.0.1', v6: '::1'}
        worker = threading.Thread(target=proxy.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(proxy.shutdown)
        self.access(proxy)
        url = f'https://echo.example.test:{port}/peer-family'
        result = self.cli(0, url=url, extra=['--target-echo'])
        self.assertEqual(result['matching_lines'], dict(target_ipv4=dict(exit_ipv4=[1], exit_ipv6=[]),
                                                       target_ipv6=dict(exit_ipv4=[], exit_ipv6=[1])))
        self.assertEqual(result['rows'][0]['comparison']['exits'], 'both')
        proxy.routes = {v4: '::1', v6: '127.0.0.1'}
        row, = self.cli(1, url=url, extra=['--target-echo'])['rows']
        self.assertEqual(row['comparison']['mismatches'], [4, 6])
        self.assertEqual((row['ipv4']['exit_family'], row['ipv6']['exit_family']), (6, 4))
        row, = self.cli(0, url=url)['rows']
        self.assertNotIn('comparison', row)
        self.assertIsNone(row['ipv6']['exit_family'])

    def test_ignores_forwarding_headers_and_does_not_log_requests(self):
        port = self.echo()
        for host, bogus, family in [('127.0.0.1', '2001:db8::5', 4), ('::1', '192.0.2.5', 6)]:
            with closing(HTTPConnection(host, port, timeout=4)) as client:
                client.request('GET', '/peer-family', headers={
                    'Forwarded': 'for=' + bogus, 'X-Forwarded-For': bogus, 'X-Real-IP': bogus})
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                body = response.read()
                self.assertEqual(body, f'proxy-workbench/peer-family/1 ipv{family}\n'.encode())
                self.assertEqual(personal_check.echo_facts(body, None), (None, None))
                for other in (body + b' ', body + body, body.strip(), b'ipv6', b'127.0.0.1'):
                    self.assertIsNone(personal_check_ipv6.peer_family(other))
        for method, path in [('GET', '/peer-family?secret'), ('GET', '//peer-family'),
                             ('GET', '/api/personal'), ('POST', '/peer-family')]:
            with closing(HTTPConnection('127.0.0.1', port, timeout=4)) as client:
                client.request(method, path)
                response = client.getresponse()
                self.assertGreaterEqual(response.status, 400)
                self.assertEqual(response.read(), b'')

    def rejected(self, expected, *args):
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(__main__.main(['ipv6-pair', 'serve-echo', *args]), 2)
        self.assertEqual(json.loads(errors.getvalue()), dict(error=expected))

    def test_refuses_unconfirmed_or_unprotected_binds_and_bad_tls(self):
        addresses = ['192.0.2.5', '2001:db8::5']
        args = ['--ipv4', addresses[0], '--ipv6', addresses[1]]
        self.rejected('confirmation_mismatch', *args)
        self.rejected('tls_required', *args, '--confirm-owned', *addresses)
        self.rejected('tls_required', '--cert', 'missing-secret')
        self.rejected('invalid_tls_files', '--cert', str(self.ca), '--key', str(self.ca))
        self.rejected('invalid_arguments', '--seconds', '901')
        self.rejected('invalid_bind', '--ipv4', '0.0.0.0', '--ipv6', '::')
        self.rejected('invalid_bind', '--ipv6', '::ffff:127.0.0.1')

    def test_failed_second_bind_leaves_no_first_listener(self):
        try:
            listener = socket.create_server(('::1', 0), family=socket.AF_INET6)
        except OSError:
            self.skipTest('IPv6 loopback unavailable')
        with listener:
            port = listener.getsockname()[1]
            self.rejected('listener_unavailable', '--port', str(port))
            with socket.create_server(('127.0.0.1', port)):
                pass
