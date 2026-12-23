"""Installed Python and JS Crawlee packages submit the exact observed refusal over loopback."""
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from tests.gateway import test_feedback227 as feedback
from tests.project import test_crawlee197 as packaged


@unittest.skipUnless(os.name == 'posix' and os.environ.get('PROXY_WORKBENCH_TEST_CRAWLEE') == '1',
                     'requires both installed SDKs and local build tooling')
class InstalledFeedback(unittest.TestCase):
    start = feedback.EndpointFeedback.start
    request = feedback.EndpointFeedback.request
    connect = feedback.EndpointFeedback.connect

    def setUp(self):
        self.start()
        self.recording = self.request(200, **self.body, request_receipt=True, route_headers=True)
        self.digest = hashlib.sha256(b'OK').hexdigest()
        self.port = self.desktop.server.server_port
        self.delivery = {'receipt': self.recording['receipt']}

    def confirm(self, reply):
        self.assertEqual(reply, {'scope': 'endpoint_service', 'paused': True, 'retry_after': 900})
        self.assertEqual(self.connect('echo.example.test'), 403)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(len(self.server.tunnels), 1)

    def test_real_python_basic_crawler(self):
        from crawlee.crawlers import BasicCrawler
        from crawlee.storage_clients import MemoryStorageClient
        from crawlee.storages import RequestQueue
        import base64
        target = packaged.install_python(self.home)
        results = []
        with patch.object(sys, 'path', [str(target), *sys.path]), patch.dict(sys.modules):
            import proxy_workbench_crawlee as client

            async def observe(context):
                results.append(await client.report_refusal(
                    api_port=self.port, fetch_token=self.capability, delivery=self.delivery,
                    body=base64.b64decode(self.recording['body_base64']), denial_sha256=self.digest))

            async def run():
                storage = MemoryStorageClient()
                queue = await RequestQueue.open(storage_client=storage)
                try:
                    runner = BasicCrawler(request_handler=observe, storage_client=storage,
                                          request_manager=queue, max_requests_per_crawl=1,
                                          retry_on_blocked=False, use_session_pool=False,
                                          max_request_retries=0, configure_logging=False)
                    await runner.run(['http://127.0.0.1/recorded'])
                finally:
                    await queue.drop()

            asyncio.run(run())
        self.assertEqual(len(results), 1)
        self.confirm(results[0])

    def test_real_javascript_basic_crawler(self):
        app = packaged.install_js(self.home)
        (self.home / 'node_modules').symlink_to(packaged.SOURCE / 'node_modules', target_is_directory=True)
        script = """
import { readFileSync } from 'node:fs';
import { BasicCrawler, MemoryStorageBackend, ApifyLogAdapter, LogLevel, log } from '@crawlee/basic';
import { reportRefusal } from 'proxy-workbench-crawlee';
const { encoded, ...options } = JSON.parse(readFileSync(0, 'utf8'));
const results = [];
const crawler = new BasicCrawler({
  storageBackend: new MemoryStorageBackend(), logger: new ApifyLogAdapter(log.child({level: LogLevel.OFF})),
  maxConcurrency: 1, maxRequestRetries: 0, maxRequestsPerCrawl: 1, retryOnBlocked: false,
  async requestHandler() {
    results.push(await reportRefusal({...options, body: Buffer.from(encoded, 'base64')}));
  }
});
await crawler.run(['http://127.0.0.1/recorded']);
process.stdout.write(JSON.stringify(results));
"""
        options = dict(apiPort=self.port, fetchToken=self.capability, delivery=self.delivery,
                       denialSha256=self.digest, encoded=self.recording['body_base64'])
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-e', script],
                                cwd=app, env={'HOME': str(self.home), 'NO_PROXY': '*'},
                                input=json.dumps(options), text=True, capture_output=True, timeout=25)
        for marker in (self.capability, self.delivery['receipt']):
            self.assertNotIn(marker, result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr[:500])
        items = json.loads(result.stdout)
        self.assertEqual(len(items), 1)
        self.confirm(items[0])
