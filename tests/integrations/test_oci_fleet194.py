"""Authenticated cold fills through a loopback CONNECT gateway and real TLS."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr
from http.client import HTTPSConnection
import io
import itertools
import os
import socket
import ssl
import threading
from unittest.mock import patch

from proxy_workbench.integrations import oci_fleet
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.integrations.test_oci_cache140 import LayoutFixture, sha
from tests.integrations.test_oci_cache164 import NAME, ORIGIN, _Gateway, _Registry
from tests.integrations.test_oci_fleet168 import HOST, runner
from tests.integrations.test_oci_runner184 import fingerprint
from tests.integrations.test_oci_tags147 import listening


class RunnerFillTests(LayoutFixture):
    def save(self, pair, name):
        cert, key = self.base / (name + '.cert'), self.base / (name + '.key')
        cert.write_bytes(pem(pair))
        key.write_bytes(private_key(pair))
        key.chmod(0o600)
        return cert, key

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=''))
        server_ca, clients = issue('Cache CA'), issue('Runner CA')
        cert, key = self.save(issue('cache', server_ca, is_ca=False), 'cache')
        client_ca = self.base / 'clients.pem'
        client_ca.write_bytes(pem(clients))
        self.fleet = ['--private-bind', HOST, '--tls-cert', cert, '--tls-key', key, '--client-ca', client_ca]
        self.runners = []
        for name in ('first', 'second', 'unlisted'):
            pair = runner(clients, name)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.load_verify_locations(cadata=pem(server_ca).decode())
            context.load_cert_chain(*self.save(pair, name))
            self.runners.append(context)
            if name != 'unlisted':
                self.fleet.extend(['--client', HOST + '=sha256:' + fingerprint(pair)])

        # Independent trust root for TLS inside CONNECT. Only the test process trusts it.
        root = issue('Registry CA')
        ca = self.base / 'registry.crt'
        ca.write_bytes(pem(root))
        self.enterContext(patch('certifi.where', return_value=str(ca)))
        self.enterContext(patch.object(tls, '_EchoHandler', _Registry))
        gateway = self.gateway = self.enterContext(LocalHTTPServer((HOST, 0), _Gateway))
        gateway.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        gateway.tls.load_cert_chain(*self.save(tls._leaf_cert(root, 'registry.example.test'), 'registry'))
        gateway.tunnels, gateway.metrics, gateway.requests, gateway.lock = [], [], [], threading.Lock()
        gateway.status, gateway.ready, gateway.objects = 200, True, {}
        for desc in (self.one, self.config, self.layer):
            kind = 'manifests' if desc is self.one else 'blobs'
            path = f"/v2/{NAME}/{kind}/{desc['digest']}"
            gateway.objects[path] = desc['mediaType'], (self.blobs / desc['digest'][7:]).read_bytes()
        self.enterContext(listening(gateway))
        self.path = next(iter(gateway.objects))
        self.ref = NAME + '@' + self.one['digest']
        self.args = ['serve', '--allow', self.ref, *self.fleet]
        self.fill = ['--upstream', self.ref + '=' + ORIGIN, '--gateway-port', gateway.server_port,
                     '--confirm-runner-fill']
        other = NAME + '@' + self.two['digest']
        self.second = ['--allow', other, '--upstream', other + '=' + ORIGIN]
        self.other_path = f"/v2/{NAME}/manifests/{self.two['digest']}"

    def request(self, index, path, method='GET', **headers):
        with closing(HTTPSConnection(HOST, self.port, context=self.runners[index], timeout=8)) as client:
            client.request(method, path, headers=headers)
            response = client.getresponse()
            return response.status, response.getheader('Docker-Content-Digest'), response.read()

    def serve(self, visit, *extra):
        def foreground(server):
            self.port = server.server_port
            with listening(server):
                visit(server.through)

        with patch.object(oci_fleet.FleetServer, 'serve_forever', foreground):
            result = self.cli(*self.args, *self.fill, *extra)
        self.assertEqual(result['url'], f'https://{HOST}:{self.port}/v2/')
        self.assertIs(result['mutual_tls'], True)
        self.assertIs(result['pull_through'], True)
        self.assertEqual(result['clients'], 2)
        self.assertEqual(result['bound_roots'], 1 + extra.count('--upstream'))

    def test_explicit_approval_requires_pinned_tls_clients_gateway_and_exact_https_binding(self):
        with patch.object(socket.socket, 'bind', side_effect=AssertionError):
            for args in (self.args + self.fill[:-1], self.args[:3] + self.fill, self.args[:-4] + self.fill,
                         self.args + self.fill[2:], self.args + self.fill[:2] + self.fill[-1:],
                         self.args + self.fill + ['--tag', NAME + ':stable=' + self.one['digest']],
                         self.args + ['--upstream', self.ref + '=http://registry.example.test', *self.fill[2:]],
                         self.args + ['--upstream', 'other@' + self.one['digest'] + '=' + ORIGIN, *self.fill[2:]]):
                self.cli(*args, ok=False)
            with patch.dict(os.environ, SSLKEYLOGFILE=str(self.base / 'unused')):
                self.assertEqual(self.cli(*self.args, *self.fill, ok=False)['code'], 'tls_key_logging_enabled')
            self.assertEqual(self.cli(*self.args, *self.fill, '--client', self.fleet[-1], ok=False)['code'],
                             'invalid_client_binding')
            for option in (['--gateway-port', 5432], ['--bearer-stdin'], ['--public-bearer']):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    self.cli(*self.args, *self.fill, *option)
                self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.cache.exists())
        self.assertFalse(self.gateway.metrics)

    def test_unlisted_runner_and_invalid_requests_cannot_spend(self):
        def visit(policy):
            with patch.object(policy, 'lookup', wraps=policy.lookup) as lookup:
                with self.assertRaises((ssl.SSLError, ConnectionError)):
                    self.request(2, self.path)
                self.assertEqual(self.request(0, '/v2/')[0], 200)
                for field in ('Host', 'Origin', 'Authorization', 'Proxy-Authorization', 'Cookie', 'Forwarded',
                              'X-Original-URL', 'X-Forwarded-Host', 'X-Upstream', 'X-Gateway-Port',
                              'X-Registry-Auth', 'X-Api-Key'):
                    self.assertEqual(self.request(0, self.path, **{field: 'client-input'})[0], 403)
                self.assertEqual(self.request(0, self.path, 'POST')[0], 405)
                lookup.assert_not_called()
            for path in (self.other_path, self.path + '?upstream=other', self.path.replace(NAME, 'other'),
                         f'/v2/{NAME}/manifests/latest', f"/v2/{NAME}/blobs/{self.layer['digest']}"):
                self.assertEqual(self.request(1, path)[0], 404)
            self.assertEqual((policy.requests, policy.received), (0, 0))
            self.assertFalse(self.gateway.metrics)
            self.assertFalse(self.gateway.tunnels)
            self.assertFalse(list(self.cache.iterdir()))

        self.serve(visit)

    def test_simultaneous_cold_head_and_get_share_one_fill_then_gateway_fails(self):
        gateway = self.gateway

        def visit(policy):
            # Force both handlers to observe a miss before either can start its fill.
            find, calls, cold = policy._find, itertools.count(), threading.Barrier(2, timeout=4)

            def synchronized_find(route):
                result = find(route)
                if next(calls) < 2:
                    self.assertEqual(result, (None, self.ref))
                    cold.wait()
                return result

            with patch.object(policy, '_find', synchronized_find), ThreadPoolExecutor(2) as pool:
                head = pool.submit(self.request, 0, self.path, 'HEAD')
                get = pool.submit(self.request, 1, self.path, 'GET', **{'X-Request-ID': 'runner-only'})
                self.assertEqual(head.result(), (200, self.one['digest'], b''))
                self.assertEqual(get.result(), (200, self.one['digest'], gateway.objects[self.path][1]))
            self.assertEqual([p for p, _ in gateway.requests], list(gateway.objects))
            self.assertEqual([p for p, _ in gateway.metrics], ['/metrics'] * 3)
            self.assertEqual([p for p, _ in gateway.tunnels], ['registry.example.test:443'] * 3)
            for _, headers in gateway.metrics + gateway.tunnels + gateway.requests:
                self.assertNotIn('runner-only', str(headers))
                self.assertFalse({'Authorization', 'Proxy-Authorization', 'Cookie'} & headers.keys())
            gateway.ready = False
            self.assertEqual(self.request(1, self.other_path)[0], 503)
            self.assertEqual(self.request(0, self.other_path)[0], 503)
            for index in (0, 1):
                for path, (_, body) in gateway.objects.items():
                    self.assertEqual(self.request(index, path), (200, sha(body), body))
            self.assertEqual((len(gateway.metrics), len(gateway.tunnels), len(gateway.requests)), (4, 3, 3))

        self.serve(visit, *self.second)
        self.assertEqual(self.cli('verify', '--allow', self.ref)['objects'], 3)
        self.assertFalse(self.cli('verify', '--allow', self.second[1], ok=False)['ok'])

    def test_budget_is_shared_across_clients_and_roots(self):
        def visit(policy):
            self.assertEqual(self.request(0, self.path)[0], 200)
            self.assertEqual(self.request(1, self.other_path)[0], 429)
            self.assertEqual(self.request(1, self.path)[0], 200)
            self.assertEqual(len(self.gateway.metrics), 3)
            self.assertEqual(policy.requests, 3)
            self.assertEqual(policy.received, sum(len(body) for _, body in self.gateway.objects.values()))

        self.serve(visit, *self.second, '--max-requests', 3)

    def test_bad_final_blob_spends_byte_budget_without_publishing_any_object(self):
        objects = self.gateway.objects
        layer = f"/v2/{NAME}/blobs/{self.layer['digest']}"
        objects[layer] = self.layer['mediaType'], b'X' * self.layer['size']
        limit = sum(len(body) for _, body in objects.values())

        def visit(policy):
            self.assertEqual(self.request(0, self.path)[0], 502)
            self.assertEqual(self.request(1, self.path)[0], 502)
            self.assertEqual(self.request(1, layer)[0], 404)
            self.assertEqual(self.request(1, self.other_path)[0], 429)
            self.assertEqual((len(self.gateway.requests), policy.received), (3, limit))
            self.assertFalse(list(self.cache.iterdir()))

        self.serve(visit, *self.second, '--max-bytes', limit)
