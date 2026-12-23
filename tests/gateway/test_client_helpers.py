"""Loopback-only checks of the local SDK and the gateway's actual HTTP handshake."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.gateway import client_adapters as clients, server as gateway
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network


class _Upstream(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Proxy-Authorization')))
        self.send_response(self.server.code)
        self.send_header('Content-Length', str(len(self.server.body)))
        self.send_header('Location', 'http://127.0.0.1:1/other')
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args):
        pass


class ClientHelpers(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='local-fixture',
                                     PROXY_WORKBENCH_KEY='api-fixture', HTTP_PROXY='http://127.0.0.1:1',
                                     NO_PROXY='*', PROXY_WORKBENCH_GATEWAY_PORT='0'))

    def upstream(self, code=429, body=b''):
        server = ThreadingHTTPServer(('127.0.0.1', 0), _Upstream)
        server.calls, server.code, server.body = [], code, body
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def listener(self, upstream=None, token='local-fixture'):
        if upstream:
            write_export(self.home, [f'http://127.0.0.1:{upstream.server_port}'])
        listener = gateway.Background(self.home, '127.0.0.1', 0, token=token)
        self.addCleanup(listener.close)
        os.environ['PROXY_WORKBENCH_GATEWAY_PORT'] = str(listener.port)
        return f'http://127.0.0.1:{listener.port}'

    def test_gateway_errors_do_not_include_body_or_secret(self):
        for port in (0, 65536, True, 'invalid'):
            with self.assertRaises(clients.GatewayError) as error:
                clients.check_gateway(port=port)
            self.assertEqual(error.exception.code, 'invalid_port')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            with self.assertRaises(clients.GatewayError) as error:
                clients.check_gateway(port=sock.getsockname()[1])
            self.assertEqual(error.exception.code, 'offline')
        for code, content in ((302, b''), (200, b'{"available":true}'), (200, b'private-body')):
            server = self.upstream(code, content)
            with self.assertRaises(clients.GatewayError) as error:
                clients.check_gateway(port=server.server_port)
            self.assertEqual(error.exception.code, 'invalid_status')
            self.assertNotIn('private-body', str(error.exception))
            self.assertEqual(len(server.calls), 1)
        self.listener()
        with self.assertRaises(clients.GatewayError) as error:
            clients.httpx_client()
        self.assertEqual(error.exception.code, 'empty')
        os.environ['PROXY_WORKBENCH_GATEWAY_TOKEN'] = 'wrong-fixture'
        with self.assertRaises(clients.GatewayError) as error:
            clients.check_gateway()
        self.assertEqual(error.exception.code, 'authentication')
        self.assertNotIn('wrong-fixture', str(error.exception))

    def test_httpx_uses_authenticated_gateway_once_and_does_not_forward_password(self):
        upstream = self.upstream()
        self.listener(upstream)
        self.assertEqual(clients.check_gateway(), 1)
        self.assertEqual(upstream.calls, [])
        with clients.httpx_client() as client:
            response = client.get('http://127.0.0.1:1/demo', timeout=3)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(upstream.calls, [('http://127.0.0.1:1/demo', None)])

    def test_requests_session_keeps_credentials_out_of_urls(self):
        upstream = self.upstream()
        url = self.listener(upstream)
        try:
            import requests
        except ImportError:
            # Exercise the adapter contract even in the minimal environment.
            requests = SimpleNamespace(Session=Mock(return_value=Mock(proxies={})),
                                       adapters=SimpleNamespace(HTTPAdapter=object))
            with patch.dict(sys.modules, requests=requests):
                session = clients.requests_session()
            adapter = session.mount.call_args.args[1]
            self.assertIn('Proxy-Authorization', adapter.proxy_headers(url))
            self.assertEqual(adapter.proxy_headers('http://127.0.0.1:1'), {})
        else:
            with clients.requests_session() as session:
                response = session.get('http://127.0.0.1:1/demo', timeout=3)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(upstream.calls, [('http://127.0.0.1:1/demo', None)])
        self.assertEqual(session.proxies, {'http': url, 'https': url})
        self.assertFalse(session.trust_env)
        with patch.dict(sys.modules, requests=None), self.assertRaises(clients.GatewayError) as error:
            clients.requests_session()
        self.assertEqual(error.exception.code, 'missing_requests')

    def test_playwright_launch_and_scrapy_request_share_only_the_local_route(self):
        upstream = self.upstream()
        url = self.listener(upstream)
        playwright = Mock()
        self.assertIs(clients.launch_chromium(playwright), playwright.chromium.launch.return_value)
        playwright.chromium.launch.assert_called_once_with(
            proxy={'server': url, 'username': 'workbench', 'password': 'local-fixture'}, headless=True)
        middleware = clients.ScrapyGatewayMiddleware()
        request = SimpleNamespace(meta={}, headers={b'Authorization': b'original', b'Proxy-Authorization': b'old'})
        self.assertIsNone(middleware.process_request(request))
        self.assertEqual(request.meta, {'proxy': url, 'dont_retry': True})
        self.assertEqual(request.headers[b'Authorization'], b'original')
        self.assertTrue(request.headers[b'Proxy-Authorization'].startswith(b'Basic '))
        self.assertEqual(upstream.calls, [])

    def test_passwordless_listener_ignores_control_key_and_clears_previous_proxy_auth(self):
        os.environ.pop('PROXY_WORKBENCH_GATEWAY_TOKEN')
        url = self.listener(self.upstream(), token=None)
        request = SimpleNamespace(meta={}, headers={b'Proxy-Authorization': b'old'})
        clients.ScrapyGatewayMiddleware().process_request(request, None)
        self.assertEqual(request.meta['proxy'], url)
        self.assertEqual(request.headers, {})
        playwright = Mock()
        clients.launch_chromium(playwright)
        playwright.chromium.launch.assert_called_once_with(proxy={'server': url}, headless=True)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_help_copies_only_the_five_documented_python_snippets(self):
        from tests.support.web_support import node_ok, panel_script

        root = Path(__file__).resolve().parents[2]
        script = panel_script(root / 'proxy_workbench/ui/client-examples.js')
        manual = (root / 'docs/automation/clients.md').read_text(encoding='utf-8')
        examples = re.findall(r'```python\n(.*?)\n```', manual, re.DOTALL)
        self.assertEqual(len(examples), 5)
        for sample in examples:
            compile(sample, 'docs/automation/clients.md', 'exec')
        copied = node_ok("""
let lang = 'en';
const buttons = [], copies = [];
const navigator = {clipboard:{writeText: async code => copies.push(code)}};
const document = {
  getElementById: id => id === 'client-examples' && {replaceChildren(){}},
  createElement: tag => ({append(){}, setAttribute(){}, addEventListener(name, fn) {
    if (tag === 'button' && name === 'click') buttons.push(fn);
  }}),
  addEventListener(name, fn) { this.language = fn; }
};
""" + script + """
(async () => {
  for (const click of buttons.splice(0)) await click();
  lang = 'ru';
  document.language();
  for (const click of buttons) await click();
  console.log(JSON.stringify(copies));
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
        self.assertEqual(json.loads(copied), examples * 2)
