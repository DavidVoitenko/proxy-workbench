"""Ephemeral CAs and runner identities. All real sockets stay on IPv4 loopback."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection, HTTPSConnection
import io
import os
import socket
import ssl
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.integrations import oci_cache as oci, oci_fleet
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.integrations.test_oci_cache140 import LayoutFixture, sha
from tests.integrations.test_oci_tags147 import listening


HOST = '127.0.0.1'
BASE = '/v2/ci/team/base/'


def runner(issuer, name):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)]))
            .issuer_name(issuer[0].subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(hours=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
            .sign(issuer[1], hashes.SHA256()))
    return cert, key


class FleetTests(LayoutFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=''))
        self.add(self.one)
        self.ref = 'ci/team/base@' + self.one['digest']
        self.root = issue('runner test root')
        self.server_root = issue('server test root')
        self.ca = self.base / 'clients.pem'
        self.ca.write_bytes(pem(self.root))
        self.cert, self.key = self.save(issue('cache', self.server_root, is_ca=False), 'cache')
        self.first, self.pin1 = self.identity(self.root, 'first')
        self.second, self.pin2 = self.identity(self.root, 'second')
        self.args = ['serve', '--allow', self.ref, '--private-bind', HOST, '--tls-cert', self.cert,
                     '--tls-key', self.key, '--client-ca', self.ca, '--client', self.pin1,
                     '--client', self.pin2]

    def save(self, pair, name):
        cert, key = self.base / (name + '.pem'), self.base / (name + '.key')
        cert.write_bytes(pem(pair))
        key.write_bytes(private_key(pair))
        key.chmod(0o600)
        return cert, key

    def context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=pem(self.server_root).decode('ascii'))
        return context

    def identity(self, root, name):
        pair = runner(root, name)
        context = self.context()
        context.load_cert_chain(*self.save(pair, name))
        return context, HOST + '=sha256:' + pair[0].fingerprint(hashes.SHA256()).hex()

    def request(self, context, path='/v2/', method='GET', **headers):
        with closing(HTTPSConnection(HOST, self.port, context=context, timeout=4)) as client:
            client.request(method, path, headers=headers)
            response = client.getresponse()
            return response.status, response.headers, response.read()

    def serve(self, visit, *extra):
        def foreground(server):
            self.port = server.server_port
            self.assertIsNone(server.through)
            self.assertFalse(server.verify_request(None, ('10.1.1.1', 12345)))
            with listening(server):
                visit()

        with (patch.object(oci_fleet.FleetServer, 'serve_forever', foreground),
              patch.object(oci, '_PullThrough') as fill, redirect_stderr(io.StringIO()) as err):
            receipt = self.cli(*self.args, *extra)
            fill.assert_not_called()
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(receipt, dict(ok=True, url=f'https://{HOST}:{self.port}/v2/',
                                       mutual_tls=True, clients=2 + len(extra) // 2))

    def test_two_runners_read_exact_graph_with_cli(self):
        self.add(self.two)
        before = {p: p.read_bytes() for p in self.cache.iterdir()}

        def read_graph(context):
            self.assertEqual(self.request(context)[0], 200)
            for desc, kind in ((self.one, 'manifests'), (self.config, 'blobs'), (self.layer, 'blobs')):
                path = BASE + kind + '/' + desc['digest']
                for method in ('GET', 'HEAD'):
                    status, headers, body = self.request(context, path, method)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers['Docker-Content-Digest'], desc['digest'])
                    self.assertEqual(int(headers['Content-Length']), desc['size'])
                    if method == 'GET':
                        self.assertEqual(sha(body), desc['digest'])
                    else:
                        self.assertEqual(body, b'')

        def visit():
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(read_graph, [self.first, self.second]))
            for path in ('manifests/latest', 'manifests/' + self.two['digest'], 'blobs/' + self.other['digest']):
                self.assertEqual(self.request(self.first, BASE + path)[0], 404)
            for method in ('PUT', 'POST', 'DELETE', 'CONNECT'):
                self.assertEqual(self.request(self.second, method=method)[0], 405)
            for header in ('Cookie', 'Authorization', 'Proxy-Authorization', 'Origin', 'Host'):
                status, _, body = self.request(self.first, **{header: 'synthetic-only'})
                self.assertEqual(status, 403)
                self.assertNotIn(b'synthetic-only', body)
            self.assertEqual(self.request(self.first, Host=f'localhost:{self.port}')[0], 403)

        self.serve(visit)
        self.assertEqual({p: p.read_bytes() for p in self.cache.iterdir()}, before)

    def test_missing_untrusted_unlisted_and_plain_clients_get_no_response(self):
        unlisted, _ = self.identity(self.root, 'unlisted')
        wrong_ca, wrong_pin = self.identity(issue('unknown root'), 'wrong')

        def visit():
            for context in (self.context(), wrong_ca, unlisted):
                with self.assertRaises((ssl.SSLError, ConnectionError)):
                    self.request(context)
            with closing(HTTPConnection(HOST, self.port, timeout=4)) as client:
                with self.assertRaises(ConnectionError):
                    client.request('GET', '/v2/')
                    client.getresponse()
            self.assertEqual(self.request(self.second)[0], 200)

        self.serve(visit, '--client', wrong_pin)

    def test_corruption_and_removal_do_not_fetch(self):
        layer = self.cache / self.layer['digest'][7:]

        def visit():
            layer.write_bytes(b'X' * self.layer['size'])
            path = BASE + 'blobs/' + self.layer['digest']
            status, _, body = self.request(self.first, path)
            self.assertEqual(status, 500)
            self.assertNotIn(b'XXXX', body)
            layer.unlink()
            self.assertEqual(self.request(self.second, path)[0], 500)
            self.assertFalse(layer.exists())

        self.serve(visit)
        with patch.object(socket.socket, 'bind', side_effect=AssertionError):
            self.cli(*self.args, ok=False)

    def test_invalid_fleet_options_fail_before_bind(self):
        with patch.object(socket.socket, 'bind', side_effect=AssertionError):
            for option in ('--private-bind', '--tls-cert', '--tls-key', '--client-ca', '--client'):
                args = list(self.args)
                while option in args:
                    i = args.index(option)
                    del args[i:i + 2]
                self.assertEqual(self.cli(*args, ok=False)['code'], 'fleet_tls_required')
            for option, value in (('--upstream', self.ref + '=https://registry.example.test'),
                                  ('--tag', 'ci/team/base:stable=' + self.one['digest']),
                                  ('--gateway-port', 4321), ('--max-bytes', 100),
                                  ('--max-requests', 1), ('--timeout', 11)):
                self.assertEqual(self.cli(*self.args, option, value, ok=False)['code'],
                                 'fleet_offline_digests_only')
            for host in ('*', '0.0.0.0', '::', '127.0.0.2', 'localhost', '8.8.8.8', '169.254.1.2',
                         '192.0.2.1', '100.64.1.1', '10.0.0.0/8', 'http://10.1.2.3'):
                self.assertEqual(self.cli(*self.args[:4], host, *self.args[5:], ok=False)['code'],
                                 'private_ipv4_required')
                self.cli(*self.args, '--client', self.pin1.replace(HOST, host), ok=False)
            for rule in (self.pin1, HOST + '=*', self.pin2[:-1], self.pin1.replace(HOST, '10.1.2.3')):
                self.assertEqual(self.cli(*self.args, '--client', rule, ok=False)['code'],
                                 'invalid_client_binding')

    def test_bad_tls_material_does_not_bind_or_expose_paths(self):
        with patch.object(socket.socket, 'bind', side_effect=AssertionError):
            # The server certificate has only a loopback IP SAN.
            private = [arg.replace(HOST, '10.0.0.3') if isinstance(arg, str) else arg
                       for arg in self.args]
            self.assertEqual(self.cli(*private, ok=False)['code'], 'invalid_fleet_tls')
            self.ca.write_bytes(pem(self.root) + pem(self.server_root))
            self.assertEqual(self.cli(*self.args, ok=False)['code'], 'invalid_fleet_tls')
            self.ca.write_bytes(pem(self.root))
            with patch.dict(os.environ, SSLKEYLOGFILE=str(self.base / 'never.log')):
                self.assertEqual(self.cli(*self.args, ok=False)['code'], 'tls_key_logging_enabled')
                self.assertFalse((self.base / 'never.log').exists())
            if os.name == 'posix':
                self.key.chmod(0o644)
                self.assertEqual(self.cli(*self.args, ok=False)['code'], 'invalid_fleet_tls')
                self.key.chmod(0o600)
            self.key.write_bytes(b'not a key')
            self.assertEqual(self.cli(*self.args, ok=False)['code'], 'invalid_fleet_tls')

    def test_distinct_source_rules_without_lan_socket(self):
        pins = [self.pin1.replace(HOST, '172.16.0.5'), self.pin2.replace(HOST, '192.168.10.3')]
        self.assertEqual(str(oci_fleet._address('10.4.5.6')), '10.4.5.6')
        self.assertEqual(oci_fleet._clients('10.4.5.6', pins),
                         {'172.16.0.5': {self.pin1[-64:]}, '192.168.10.3': {self.pin2[-64:]}})
