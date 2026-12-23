"""One fixed loopback route and an offline Crawl4AI SDK contract."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from integrations.crawl4ai import worker
from proxy_workbench import __main__ as entry
from proxy_workbench.integrations.monitor import pages as change_monitor, crawl4ai as crawl
from proxy_workbench.proxies.own import gateway as personal_gateway
from tests.support.offline_guard import offline_network


HOST = 'site.test'
TARGET = 'https://site.test/only'
META = b'<meta name="proxy-workbench-owner" content="PUBLIC">'
PAGE = b'<html><head>' + META + b'</head><body>PRIVATE<a href="https://other.test/">link</a></body></html>'
DIGEST = hashlib.sha256(b'PRIVATE').hexdigest()
ARGS = ['--crawl4ai', TARGET, '--confirm-owner', HOST, '--owner-meta', 'PUBLIC']


class PageTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, HTTPS_PROXY='http://PRIVATE:8080', NO_PROXY='*',
                                     CONTAINER_HOST='ssh://PRIVATE', PROXY_WORKBENCH_GATEWAY_TOKEN='PRIVATE'))
        self.enterContext(patch.object(crawl, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(crawl, 'os', SimpleNamespace(geteuid=lambda: 1000, environ=os.environ)))
        self.run_worker = self.enterContext(patch.object(subprocess, 'run'))
        self.run_worker.return_value.stdout = (DIGEST + '\n').encode()
        self.port = 48001

    def cli(self, *args, expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                code = entry.main(['change-monitor', '--personal-port', str(self.port),
                                   '--confirm-personal', *args])
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, stream.getvalue())
        for hidden in ('PRIVATE', 'PUBLIC', 'site.test', 'other.test'):
            self.assertNotIn(hidden, stream.getvalue())
        return json.loads(stream.getvalue())

    def mocked_page(self):
        self.check = self.enterContext(patch.object(change_monitor, '_check'))
        native = httpx.AsyncClient
        self.requests = []
        self.reply = (200, PAGE, {})

        def answer(request):
            self.requests.append(request)
            status, body, extra = self.reply
            headers = {'Content-Type': 'text/html; charset=UTF-8', 'Content-Length': str(len(body)), **extra}
            return httpx.Response(status, headers=headers, stream=httpx.ByteStream(body))

        def client(**kwargs):
            self.assertEqual(kwargs.pop('proxy'), f'http://127.0.0.1:{self.port}')
            self.assertIs(kwargs['trust_env'], False)
            self.assertIs(kwargs['follow_redirects'], False)
            return native(transport=httpx.MockTransport(answer), **kwargs)

        self.enterContext(patch.object(httpx, 'AsyncClient', side_effect=client))

    def test_one_page_and_digest_only(self):
        self.mocked_page()
        for options, changed in (([], None), (['--baseline', DIGEST], False), (['--baseline', '0' * 64], True)):
            report = self.cli(*ARGS, *options)
            self.assertEqual(report, dict(ok=True, identity_verified=False, markdown_sha256=DIGEST, changed=changed))
        self.assertEqual(self.check.call_count, 3)
        self.assertEqual(len(self.requests), 3)
        for request in self.requests:
            self.assertEqual((request.method, str(request.url)), ('GET', TARGET))
            self.assertEqual(request.headers['accept-encoding'], 'identity')
            self.assertFalse({'authorization', 'proxy-authorization', 'cookie'} & request.headers.keys())
        self.assertEqual(self.run_worker.call_count, 3)
        (cmd,), kwargs = self.run_worker.call_args
        self.assertEqual(cmd[:3], ['/usr/bin/podman', '--remote=false', 'run'])
        for flag in ('--network=none', '--pull=never', '--http-proxy=false', '--log-driver=none', '--read-only'):
            self.assertIn(flag, cmd)
        self.assertEqual(kwargs['input'], PAGE)
        self.assertNotIn('PRIVATE', str(kwargs['env']))
        self.assertNotIn(HOST, str(cmd))
        self.assertIs(kwargs['stderr'], subprocess.DEVNULL)

    def test_no_scope_no_request(self):
        self.mocked_page()
        for url in ('http://site.test/', 'https://other.test/', 'https://127.0.0.1/', TARGET + '?q=PRIVATE',
                    TARGET + '#PRIVATE', TARGET + '/../new', 'https://site.test:1234/', 'https://PRIVATE@site.test/'):
            self.cli('--crawl4ai', url, *ARGS[2:], expected=1)
        for args in (ARGS[:2], ARGS[:-2], ARGS[:2] + ARGS[4:], ARGS + ['--reuse-seconds', '300'],
                     ARGS + ['--baseline', 'PRIVATE'], ARGS[2:], ARGS[:-1] + ['']):
            self.cli(*args, expected=1)
        for extra in (ARGS[:2], ['--output', 'PRIVATE'], ['--personal-port', '49000'], ARGS[2:4]):
            self.cli(*ARGS, *extra, expected=2)
        self.check.assert_not_called()
        self.assertFalse(self.requests)
        self.run_worker.assert_not_called()

    def test_no_processing_on_refusal_or_invalid_response(self):
        self.mocked_page()
        responses = [(s, PAGE, {'Location': 'https://other.test/'}) for s in (206, 302, 403, 429, 503)]
        responses += [(200, PAGE, h) for h in ({'Content-Type': 'text/plain'}, {'Content-Encoding': 'gzip'},
                                              {'Content-Length': '1'}, {'Content-Range': 'bytes 1-3/7'})]
        responses += [(200, b, {}) for b in (PAGE + b'x' * crawl._LIMIT, PAGE + b'\xff',
                      PAGE.replace(META, META + META), PAGE.replace(META, b'<!--' + META + b'-->'),
                      PAGE.replace(META, b'<template>' + META + b'</template>'),
                      PAGE.replace(b'PUBLIC', b'PRIVATE'), PAGE.replace(META, b'') + META,
                      PAGE.replace(b'PRIVATE', b'<form id="captcha-form"></form>'))]
        for self.reply in responses:
            self.cli(*ARGS, expected=1)
        self.assertEqual(len(self.requests), len(responses))
        self.run_worker.assert_not_called()

    def test_do_not_retry_bad_worker_or_transport(self):
        self.mocked_page()
        self.run_worker.return_value.stdout = b'PRIVATE'
        self.assertEqual(self.cli(*ARGS, expected=1)['code'], 'invalid_worker_result')
        self.run_worker.side_effect = subprocess.TimeoutExpired('PRIVATE', 60)
        self.assertEqual(self.cli(*ARGS, expected=1)['code'], 'crawl4ai_unavailable')
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.run_worker.call_count, 2)

    def test_real_httpx_connect_targets_only_confirmed_loopback_even_with_no_proxy(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        status = personal_gateway._PrivatePool(root, SimpleNamespace(canonical='http://fixture.invalid:8123')).snapshot(0)
        events = []

        class Listener(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                events.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(status).encode())

            def do_CONNECT(self):
                events.append(self.path)
                self.send_response(403)
                self.end_headers()

        httpd = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Listener))
        self.port = httpd.server_port
        thread = threading.Thread(target=httpd.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(httpd.shutdown)
        self.assertEqual(self.cli(*ARGS, expected=1)['code'], 'fetch_failed')
        status['generation'] = 'PRIVATE'
        self.assertEqual(self.cli(*ARGS, expected=1)['code'], 'personal_listener_required')
        self.assertEqual(events, ['/status', 'site.test:443', '/status'])
        self.run_worker.assert_not_called()


class WorkerTests(unittest.TestCase):
    def test_sdk_uses_only_supplied_html_and_rejects_error_text(self):
        calls = []
        result = SimpleNamespace(raw_markdown='PRIVATE')

        class Generator:
            def generate_markdown(self, html, *, citations):
                calls.append((html, citations))
                return result

        sdk = SimpleNamespace(DefaultMarkdownGenerator=Generator)
        with patch.dict(sys.modules, {'crawl4ai.markdown_generation_strategy': sdk}):
            self.assertEqual(worker.fingerprint(PAGE), DIGEST)
            self.assertEqual(calls, [(PAGE.decode(), False)])
            for result.raw_markdown in ('', 'Error converting HTML to markdown: PRIVATE',
                                        'Error in markdown generation: PRIVATE'):
                with self.assertRaises(ValueError):
                    worker.fingerprint(PAGE)
