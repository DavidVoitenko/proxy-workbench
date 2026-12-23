"""Firecrawl entry point over loopback CONNECT and TLS with a stand-in for Podman."""
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import crawl4ai as monitor
from proxy_workbench.proxies.own import gateway as personal_gateway
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_ca_integration import Connect, Target, service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


PAGE = (b'<html><head><meta name="proxy-workbench-owner" content="PUBLIC"></head>'
        b'<body>PRIVATE<img src="https://other.test/image"></body></html>')
ARGS = ['--firecrawl', 'https://site.test/only', '--confirm-owner', 'site.test', '--owner-meta', 'PUBLIC']
DIGEST = '1' * 64


class Listener(Connect):
    def do_GET(self):
        self.server.checks.append(self.path)
        self.server.headers_seen.append(self.headers)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(self.server.status).encode())


def page(handler):
    server = handler.server
    server.requests.append(handler.path)
    server.headers_seen.append(handler.headers)
    handler.send_response(server.code)
    if server.code == 302:
        handler.send_header('Location', 'https://other.test/')
    handler.send_header('Content-Type', 'text/html')
    handler.send_header('Content-Length', str(len(server.body)))
    handler.end_headers()
    handler.wfile.write(server.body)


class LocalPage:
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.dict(os.environ, NO_PROXY='*', HTTPS_PROXY='http://PRIVATE:8080',
                                     FIRECRAWL_API_KEY='PRIVATE', CONTAINER_HOST='ssh://PRIVATE'))
        self.enterContext(patch.object(monitor, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(monitor, 'os', SimpleNamespace(geteuid=lambda: 1000, environ=os.environ)))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ca, cert, key = home / 'root.pem', home / 'site.pem', home / 'site.key'
        root = issue('Temporary monitor CA')
        leaf = service_cert(root)
        ca.write_bytes(pem(root))
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.enterContext(patch('certifi.where', return_value=str(ca)))
        self.enterContext(patch.object(Target, 'do_GET', page))
        server = self.server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Listener))
        server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.tls.load_cert_chain(cert, key)
        proxy = SimpleNamespace(canonical='http://fixture.invalid:8123')
        server.status = personal_gateway._PrivatePool(home, proxy).snapshot(0)
        server.checks, server.tunnels, server.requests = [], [], []
        server.headers_seen = []
        server.code, server.body = 200, PAGE
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        self.run_worker = self.enterContext(patch.object(subprocess, 'run'))
        self.run_worker.return_value.stdout = (DIGEST + '\n').encode()


class FirecrawlTests(LocalPage, unittest.TestCase):
    def cli(self, args, expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                status = entry.main(['change-monitor', '--personal-port', str(self.server.server_port),
                                     '--confirm-personal', *args])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, stream.getvalue())
        for hidden in ('PRIVATE', 'PUBLIC', 'site.test', 'other.test'):
            self.assertNotIn(hidden, stream.getvalue())
        return json.loads(stream.getvalue())

    def test_checks_only_one_page_and_runs_fixed_offline_image(self):
        result = self.cli(ARGS + ['--baseline', DIGEST])
        self.assertEqual(result, dict(ok=True, identity_verified=False, markdown_sha256=DIGEST, changed=False))
        self.assertEqual(self.server.checks, ['/status'])
        self.assertEqual([host for host, _ in self.server.tunnels], ['site.test:443'])
        self.assertEqual(self.server.requests, ['/only'])
        self.run_worker.assert_called_once()
        (command,), options = self.run_worker.call_args
        self.assertEqual(command[:3], ['/usr/bin/podman', '--remote=false', 'run'])
        self.assertEqual(command[-1], 'localhost/workbench-firecrawl:1af9901a5d61')
        for flag in ('--network=none', '--pull=never', '--http-proxy=false', '--log-driver=none', '--read-only'):
            self.assertIn(flag, command)
        self.assertNotIn('PRIVATE', str(options['env']))
        self.assertNotIn('site.test', str(command))
        self.assertEqual(options['input'], PAGE)

    def test_scope_and_listener_before_connect(self):
        for args in (ARGS[:2], ARGS[:-2], ARGS[:-1] + [''], ARGS[:3] + ['other.test'] + ARGS[4:],
                     ARGS + ['--reuse-seconds', '60']):
            self.cli(args, 1)
        for other in (ARGS[:2], ['--crawl4ai', ARGS[1]], ['--output', 'proxies.json']):
            self.cli(ARGS + other, 2)
        self.assertFalse(self.server.checks)
        self.server.status['available'] = 2
        self.assertEqual(self.cli(ARGS, 1)['code'], 'personal_listener_required')
        self.assertFalse(self.server.tunnels)
        self.run_worker.assert_not_called()

    def test_refusal_marker_and_worker_failure_stop_the_check(self):
        self.server.code = 302
        self.assertEqual(self.cli(ARGS, 1)['code'], 'service_refused')
        self.server.code, self.server.body = 200, PAGE.replace(b'PUBLIC', b'PRIVATE')
        self.assertEqual(self.cli(ARGS, 1)['code'], 'ownership_unverified')
        self.run_worker.assert_not_called()
        self.server.body = PAGE
        self.run_worker.side_effect = subprocess.TimeoutExpired('PRIVATE', 60)
        self.assertEqual(self.cli(ARGS, 1)['code'], 'firecrawl_unavailable')
        self.run_worker.assert_called_once()
        self.assertEqual(self.server.requests, ['/only'] * 3)
