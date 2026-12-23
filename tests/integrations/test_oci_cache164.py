"""One loopback-only fake gateway with a synthetic TLS registry behind CONNECT."""
from contextlib import redirect_stderr
import getpass
from http.client import HTTPConnection
import io
import json
import os
import ssl
import sys
import threading
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.integrations.test_oci_cache140 import LayoutFixture


ORIGIN = 'https://registry.example.test'
NAME = 'ci/team/base'
TOKEN = 'synthetic.test-only_~+/-=='


class _Gateway(tls._ConnectHandler):
    def do_GET(self):
        self.server.metrics.append((self.path, dict(self.headers)))
        body = b''.join(b'proxy_workbench_gateway_pool_addresses{group="private",state="' + state + b'"} 1\n'
                        for state in (b'matching', b'available')) if self.server.ready else b''
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)


class _Registry(tls._QuietHandler):
    def do_GET(self):
        self.server.requests.append((self.path, dict(self.headers)))
        kind, body = self.server.objects[self.path]
        self.send_response(self.server.status)
        if self.server.status == 401:
            self.send_header('WWW-Authenticate', 'Bearer realm="https://elsewhere.example.test/login"')
        if self.server.status == 302:
            self.send_header('Location', 'https://elsewhere.example.test/layer')
        if self.server.status != 200:
            self.send_header('X-Reflected', TOKEN)
            body = TOKEN.encode()
        self.send_header('Set-Cookie', 'secret=unused')
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)


class RegistryPull(LayoutFixture):
    def setUp(self):
        super().setUp()
        root = issue('Synthetic registry CA')
        leaf = tls._leaf_cert(root, 'registry.example.test')
        ca, cert, key = (self.base / name for name in ('ca.pem', 'leaf.pem', 'leaf.key'))
        ca.write_bytes(pem(root))
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.enterContext(patch('certifi.where', return_value=str(ca)))
        self.enterContext(patch.object(tls, '_EchoHandler', _Registry))
        server = self.server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Gateway))
        server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.tls.load_cert_chain(cert, key)
        server.tunnels, server.metrics, server.requests, server.lock = [], [], [], threading.Lock()
        server.status, server.ready, server.objects = 200, True, {}
        for desc in (self.one, self.config, self.layer):
            route = 'manifests' if desc is self.one else 'blobs'
            path = f"/v2/{NAME}/{route}/{desc['digest']}"
            server.objects[path] = desc['mediaType'], (self.blobs / desc['digest'][7:]).read_bytes()
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.args = ['pull', '--name', NAME, '--digest', self.one['digest'],
                     '--gateway-port', str(server.server_port), '--allow-registry', ORIGIN]

    def pull(self, *extra, data=TOKEN.encode() + b'\r\n', ok=True):
        reader, writer = os.pipe()
        with os.fdopen(reader) as pipe, patch.object(sys, 'stdin', pipe), redirect_stderr(io.StringIO()) as err:
            with os.fdopen(writer, 'wb') as source:
                source.write(data)
            result = self.cli(*self.args, '--bearer-stdin', *extra, ok=ok)
        self.assertEqual(err.getvalue(), '')
        self.assertNotIn(TOKEN, str(result))
        return result

    def test_only_pinned_registry_gets_receive_token_and_hits_stay_offline(self):
        s = self.server
        size = sum(len(body) for _, body in s.objects.values())
        receipt = self.pull('--max-requests', 3, '--max-bytes', size)
        self.assertEqual((receipt['registry_requests'], receipt['downloaded_bytes']), (3, size))
        self.assertEqual([path for path, _ in s.requests], list(s.objects))
        self.assertEqual([path for path, _ in s.metrics], ['/metrics'] * 3)
        self.assertEqual([path for path, _ in s.tunnels], ['registry.example.test:443'] * 3)
        for _, headers in s.metrics + s.tunnels:
            self.assertNotIn(TOKEN, str(headers))
            self.assertNotIn('Authorization', headers)
        for _, headers in s.requests:
            self.assertEqual(headers['Authorization'], 'Bearer ' + TOKEN)
            self.assertEqual(headers['Host'], 'registry.example.test')
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertNotIn('Cookie', headers)
        for path in self.cache.iterdir():
            self.assertNotIn(TOKEN.encode(), path.read_bytes())
        self.assertEqual(self.cli('verify', '--allow', NAME + '@' + self.one['digest'])['objects'], 3)
        self.assertEqual(self.cli(*self.args)['registry_requests'], 0)
        self.assertEqual(len(s.metrics), 3)

    def test_listener_remains_anonymous_and_refuses_client_credentials(self):
        ref = NAME + '@' + self.one['digest']
        path = next(iter(self.server.objects))
        with oci.server(self.cache, [ref], upstream=[ref + '=' + ORIGIN],
                        gateway_port=self.server.server_port) as listener:
            worker = threading.Thread(target=listener.serve_forever, args=(.02,), daemon=True)
            worker.start()
            try:
                for headers, status in (({'Authorization': 'Bearer ' + TOKEN}, 403), ({}, 200)):
                    conn = HTTPConnection('127.0.0.1', listener.server_port, timeout=5)
                    try:
                        conn.request('GET', path, headers=headers)
                        response = conn.getresponse()
                        self.assertEqual(response.status, status)
                        self.assertNotIn(TOKEN.encode(), response.read())
                        if status == 403:
                            self.assertFalse(self.server.metrics)
                    finally:
                        conn.close()
            finally:
                listener.shutdown()
                worker.join(3)
        self.assertEqual(len(self.server.requests), 3)
        for _, fields in self.server.requests:
            self.assertNotIn('Authorization', fields)

    def test_no_retry_credentials_or_redirects_after_registry_refusal(self):
        for status, code in ((401, 'registry_refused'), (403, 'registry_refused'), (302, 'redirect_refused'),
                             (429, 'registry_paused'), (503, 'registry_paused')):
            self.server.status = status
            before = len(self.server.requests)
            with self.assertNoLogs('httpcore', 'DEBUG'):
                self.assertEqual(self.pull(ok=False)['code'], code)
            self.assertEqual(len(self.server.requests), before + 1)
            self.assertFalse(list(self.cache.iterdir()))
        self.server.status = 401
        self.cli(*self.args, ok=False)
        self.assertNotIn('Authorization', self.server.requests[-1][1])

    def test_tls_name_private_gateway_and_budgets_are_enforced(self):
        self.args[-1] = 'https://wrong.example.test'
        self.assertEqual(self.pull(ok=False)['code'], 'pull_unavailable')
        self.assertFalse(self.server.requests)
        self.args[-1] = ORIGIN
        self.server.ready = False
        self.assertEqual(self.pull(ok=False)['code'], 'private_gateway_required')
        self.assertEqual(len(self.server.tunnels), 1)
        self.server.ready = True
        self.assertEqual(self.pull('--max-requests', 1, ok=False)['code'], 'request_limit')
        self.assertEqual(self.pull('--max-bytes', self.one['size'], ok=False)['code'], 'byte_limit')
        path = next(iter(self.server.objects))
        self.server.objects[path] = oci.MANIFEST, b'X' * self.one['size']
        self.assertEqual(self.pull(ok=False)['code'], 'digest_mismatch')
        self.assertEqual(len(self.server.requests), 3)
        self.assertFalse(list(self.cache.iterdir()))

    def test_private_prompt_or_pipe_only(self):
        for data in (b'', b'x\ny', b'x\r\n\r\n', b'Bearer token', b'\xff', b'x\r', b'x:y'):
            self.assertEqual(self.pull(data=data, ok=False)['code'], 'invalid_bearer')
        with (self.layout / 'index.json').open() as regular, patch.object(sys, 'stdin', regular):
            self.assertEqual(self.cli(*self.args, '--bearer-stdin', ok=False)['code'], 'bearer_pipe_required')
        with patch.object(getpass, 'getpass', side_effect=getpass.GetPassWarning):
            self.assertEqual(self.cli(*self.args, '--bearer-prompt', ok=False)['code'], 'bearer_input_unavailable')
        with patch.object(getpass, 'getpass', return_value='a' * 8193):
            self.assertEqual(self.cli(*self.args, '--bearer-prompt', ok=False)['code'], 'invalid_bearer')
        with patch.dict(os.environ, SSLKEYLOGFILE=str(self.base / 'unused')):
            self.assertEqual(self.pull(ok=False)['code'], 'tls_key_logging_enabled')
            self.assertFalse((self.base / 'unused').exists())
        self.assertFalse(self.server.metrics)
        with patch.object(getpass, 'getpass', return_value=TOKEN) as prompt:
            self.cli(*self.args, '--bearer-prompt')
        self.assertIn(ORIGIN + '/' + NAME, prompt.call_args.args[0])
        self.assertEqual(self.server.requests[0][1]['Authorization'], 'Bearer ' + TOKEN)

    def test_no_ambiguous_destinations_or_credentials_in_arguments(self):
        args = [*self.args, '--bearer-stdin']
        for extra in (['--allow-registry', ORIGIN], ['--name', 'other'], ['--digest', self.two['digest']],
                      ['--gateway-port', '9999'], ['--bearer-prompt'], [TOKEN], ['--bearer-stdin=' + TOKEN]):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                __main__.main(['oci-cache', *args, '--cache', str(self.cache), *extra])
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        for origin in ('http://registry.example.test', ORIGIN + '/', ORIGIN + ':443', ORIGIN + '?x'):
            self.args[-1] = origin
            self.assertEqual(self.pull(ok=False)['code'], 'invalid_registry')
        self.assertFalse(self.server.metrics)
