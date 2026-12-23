"""Crawlee handler callbacks with real loopback Desktop, CONNECT and signed service."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.gateway import test_feedback227 as feedback
from tests.sites import test_receipt221 as delivery


ROOT = Path(__file__).resolve().parents[2]
PAUSE = dict(paused=True, scope='endpoint_service', retry_after=900)


def python_callback():
    # Only the peer SDK imports are stand-ins. A feedback callback must never
    # construct a crawler or a route, even when the report fails.
    with patch.dict(sys.modules, {
        'crawlee': SimpleNamespace(ConcurrencySettings=None),
        'crawlee.crawlers': SimpleNamespace(BasicCrawler=None),
        'crawlee.proxy_configuration': SimpleNamespace(ProxyConfiguration=None),
        'crawlee.storage_clients': SimpleNamespace(MemoryStorageClient=None),
        'crawlee.storages': SimpleNamespace(RequestQueue=None),
    }):
        from integrations.crawlee import report_refusal
        return report_refusal


NODE = """
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import net from 'node:net';
const { options, denialSha256, encoded, failure } = JSON.parse(readFileSync(0, 'utf8'));
const connect = net.Socket.prototype.connect;
let calls = 0;
net.Socket.prototype.connect = function (...args) {
    const opts = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(opts.host, '127.0.0.1');
    assert.equal(Number(opts.port), options.apiPort);
    calls++;
    return connect.apply(this, args);
};
registerHooks({ resolve(name, context, next) {
    const names = 'ApifyLogAdapter,BasicCrawler,LogLevel,MemoryStorageBackend,ProxyConfiguration,log';
    return name === '@crawlee/basic'
        ? { shortCircuit: true, url: 'data:text/javascript,export let ' + names }
        : next(name, context);
} });
const { reportRefusal } = await import('./integrations/crawlee/index.mjs');
const body = Buffer.from(encoded, 'base64');
assert.equal(await reportRefusal({ ...options, refused: false }), null);
assert.equal(await reportRefusal({ ...options, body, denialSha256: 'a'.repeat(64) }), null);
for (const change of [{ refused: 1 }, { refused: true, body, denialSha256 }, { url: 'other' },
                      { delivery: { ...options.delivery, host: 'other' } }, { fetchToken: 'bad' }]) {
    await assert.rejects(reportRefusal({ ...options, refused: true, ...change }));
}
assert.equal(calls, 0);
if (failure) {
    await assert.rejects(reportRefusal({ ...options, refused: true }),
                         err => err.message === 'Desktop API unavailable');
} else {
    const reply = await reportRefusal({ ...options, body, denialSha256 });
    assert.deepEqual(reply, { paused: true, scope: 'endpoint_service', retry_after: 900 });
}
assert.equal(calls, 1);
"""


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX signing keys')
class CrawleeFeedback(unittest.TestCase):
    request = feedback.EndpointFeedback.request
    start = feedback.EndpointFeedback.start

    def observe(self):
        owner = self.desktop.app.owner_fetch
        return self.enterContext(patch.object(owner, 'submit_http', wraps=owner.submit_http))

    def assert_pause(self, submit, identifiers):
        submit.assert_called_once_with(dict(identifiers, feedback='refused', pause_upstream=True),
                                       self.desktop.app.groups)
        self.assertEqual(feedback.EndpointFeedback.connect(self, 'echo.example.test'), 403)
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (1, 1))
        for marker in (self.capability, *identifiers.values()):
            self.assertNotIn(marker, repr(self.server.requests + self.server.tunnels))

    def test_python_saved_delivery(self):
        self.start()
        pair = delivery._pair(self.request(200, **self.record))
        submit = self.observe()
        report = python_callback()
        options = dict(api_port=self.desktop.server.server_port, fetch_token=self.capability, delivery=pair)
        digest = hashlib.sha256(b'denied').hexdigest()

        async def handler():
            self.assertIsNone(await report(**options, refused=False))
            self.assertIsNone(await report(**options, body=b'denied\n', denial_sha256=digest))
            for change in (dict(refused=1), dict(refused=True, body=b'denied', denial_sha256=digest),
                           dict(delivery=dict(pair, receipt='f'*64)), dict(delivery=dict(pair, delivery_id='bad')),
                           dict(fetch_token=self.desktop.app.token), dict(api_port=True)):
                with self.assertRaises(ValueError):
                    await report(**{**options, 'refused': True, **change})
            submit.assert_not_called()
            return await report(**options, refused=True)

        self.assertEqual(asyncio.run(handler()), PAUSE)
        self.assert_pause(submit, pair)

    def test_python_expired_receipt_stops(self):
        self.start()
        result = self.request(200, **self.body, request_receipt=True, route_headers=True)
        self.clock.now += 120
        submit = self.observe()
        with self.assertRaisesRegex(RuntimeError, '^Desktop API unavailable$'):
            asyncio.run(python_callback()(api_port=self.desktop.server.server_port, fetch_token=self.capability,
                                          delivery={'receipt': result['receipt']}, body=b'OK',
                                          denial_sha256=hashlib.sha256(b'OK').hexdigest()))
        submit.assert_called_once()
        self.assertEqual(len(self.server.requests), 1)

    def node_report(self, failure=False):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node unavailable')
        version = subprocess.check_output([node, '-p', 'process.versions.node'], text=True, env={}, timeout=5)
        if tuple(map(int, version.split('.')[:2])) < (24, 5):
            self.skipTest('Node 24.5+ required')
        self.start()
        result = self.request(200, **self.body, request_receipt=True, route_headers=True)
        identifiers = {'receipt': result['receipt']}
        submit = self.observe()
        if failure:
            self.clock.now += 120
        inputs = dict(options=dict(apiPort=self.desktop.server.server_port, fetchToken=self.capability,
                                   delivery=identifiers), failure=failure, encoded=result['body_base64'],
                      denialSha256=hashlib.sha256(b'OK').hexdigest())
        debug = {'NODE_DEBUG': 'net'} if failure else {}
        run = subprocess.run([node, '--input-type=module', '-e', NODE], cwd=ROOT, env=debug,
                             input=json.dumps(inputs), text=True, capture_output=True, timeout=10)
        for marker in (self.capability, result['receipt']):
            self.assertNotIn(marker, run.stdout + run.stderr)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, '')
        if failure:
            submit.assert_called_once()
            self.assertEqual(len(self.server.requests), 1)
        else:
            self.assertEqual(run.stderr, '')
            self.assert_pause(submit, identifiers)

    def test_node_receipt(self):
        self.node_report()

    def test_node_expired_receipt_stops(self):
        self.node_report(failure=True)
