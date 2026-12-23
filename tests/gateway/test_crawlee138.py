"""Contract tests with in-memory Crawlee stand-ins. Never open a network socket."""
import asyncio
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import client_adapters as clients
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
TARGET = 'https://owner.invalid/health'
ROUTE = 'http://127.0.0.1:19876'


class CrawleeMonitor(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='',
                                     PROXY_WORKBENCH_GATEWAY_PORT='7654', NO_PROXY='*'))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('DNS')))

    def python_adapter(self):
        case = self
        self.selected = ROUTE

        class Route:
            def __init__(self, *, proxy_urls):
                case.assertEqual(proxy_urls, [ROUTE])

        class Queue:
            @classmethod
            async def open(cls, *, name, storage_client):
                case.assertTrue(name.startswith('health-'))
                queue = cls()
                queue.storage = storage_client
                queue.closed = False
                case.addCleanup(lambda: case.assertTrue(queue.closed))
                return queue

            async def drop(self):
                self.closed = True

        class Crawler:
            def __init__(self, *, request_handler, proxy_configuration, storage_client,
                         request_manager, concurrency_settings, configure_logging, max_requests_per_crawl,
                         max_request_retries, use_session_pool, retry_on_blocked):
                case.assertIs(request_manager.storage, storage_client)
                case.assertEqual(concurrency_settings.max_concurrency, 1)
                case.assertFalse(configure_logging)
                case.assertIsInstance(proxy_configuration, Route)
                case.assertEqual((max_requests_per_crawl, max_request_retries, use_session_pool, retry_on_blocked),
                                 (1, 0, False, False))
                self.handle = request_handler

            async def run(self, urls):
                case.assertEqual(urls, [TARGET])
                info = SimpleNamespace(url=case.selected) if case.selected else None
                await self.handle(SimpleNamespace(request=SimpleNamespace(url=urls[0]), proxy_info=info))

        spec = importlib.util.spec_from_file_location('fixture_monitor', ROOT / 'integrations/crawlee/monitor.py')
        adapter = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            'crawlee': SimpleNamespace(ConcurrencySettings=SimpleNamespace),
            'crawlee.storages': SimpleNamespace(RequestQueue=Queue),
            'crawlee.crawlers': SimpleNamespace(BasicCrawler=Crawler),
            'crawlee.proxy_configuration': SimpleNamespace(ProxyConfiguration=Route),
            'crawlee.storage_clients': SimpleNamespace(MemoryStorageClient=object),
        }):
            spec.loader.exec_module(adapter)
        return adapter

    def test_python_one_status_one_head_no_retry_or_redirect(self):
        adapter = self.python_adapter()
        for code in (204, 301, 403, 429):
            with patch.object(clients, 'HTTPConnection') as local, patch.object(adapter.httpx, 'AsyncClient') as client:
                response = local.return_value.getresponse.return_value.__enter__.return_value
                response.status = 200
                response.read.return_value = b'{"available":1}'
                head = client.return_value.__aenter__.return_value.head
                head.return_value = SimpleNamespace(status_code=code)
                self.assertEqual(asyncio.run(adapter.monitor(port=19876, owner_host='owner.invalid')), code)
                local.assert_called_once_with('127.0.0.1', 19876, timeout=2)
                local.return_value.request.assert_called_once_with('GET', '/status', headers={})
                client.assert_called_once_with(proxy=ROUTE, trust_env=False, follow_redirects=False, timeout=5)
                head.assert_awaited_once_with(TARGET)

    def test_real_httpx_chooses_only_the_loopback_socket(self):
        adapter = self.python_adapter()

        async def run():
            loop = asyncio.get_running_loop()
            with patch.object(loop, 'create_connection', side_effect=OSError('synthetic stop')) as connect, \
                    patch.object(adapter, 'check_gateway', return_value=1):
                with self.assertRaises(adapter.httpx.ConnectError):
                    await adapter.monitor(port=19876, owner_host='owner.invalid')
                connect.assert_awaited_once()
                self.assertEqual(connect.call_args.args[1:3], ('127.0.0.1', 19876))

        asyncio.run(run())

    def test_python_unavailable_or_changed_route_never_connects(self):
        adapter = self.python_adapter()
        with patch.object(clients, 'HTTPConnection') as local, patch.object(adapter.httpx, 'AsyncClient') as client:
            response = local.return_value.getresponse.return_value.__enter__.return_value
            for status, data in ((407, b''), (200, b'{"available":0}'), (200, b'{"available":true}'),
                                 (200, b'{"available":2}'), (200, b'bad')):
                response.status, response.read.return_value = status, data
                with self.assertRaises(RuntimeError):
                    asyncio.run(adapter.monitor(port=19876, owner_host='owner.invalid'))
            for selected in (None, 'http://127.0.0.1:7654'):
                self.selected = selected
                with self.assertRaises(RuntimeError):
                    asyncio.run(adapter.monitor(port=19876, owner_host='owner.invalid'))
            for port, host in ((None, 'owner.invalid'), (True, 'owner.invalid'), (19876, 'name@owner.invalid')):
                with self.assertRaises(ValueError):
                    asyncio.run(adapter.monitor(port=port, owner_host=host))
            client.assert_not_called()
            self.assertEqual(local.call_count, 5)

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_js_one_route_no_network_even_in_proxy_agent_check(self):
        node = shutil.which('node')
        env = {'SystemRoot': os.environ['SystemRoot']} if os.name == 'nt' else {}
        version = subprocess.check_output([node, '-p', 'process.versions.node'], text=True, env=env)
        if tuple(map(int, version.strip().split('.')[:2])) < (24, 5):
            self.skipTest('Node 24.5+ required')
        script = r"""
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import http from 'node:http';
import https from 'node:https';
import net from 'node:net';
import { registerHooks } from 'node:module';

const attempted = [];
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    attempted.push([options.host, +options.port]);
    throw new Error('test stopped before connecting');
};
const target = 'https://owner.invalid/health', route = 'http://127.0.0.1:19876';
const input = { ownerHost: 'owner.invalid', port: 19876 };
let gateway = route, available = 1, code = 204, heads = 0, checks = 0;
globalThis.fixture = {
    ApifyLogAdapter: class {}, LogLevel: { OFF: 0 }, log: { child: () => ({}) },
    MemoryStorageBackend: class {},
    ProxyConfiguration: class {
        constructor(options) { assert.deepEqual(options, { proxyUrls: [route] }); }
    },
    BasicCrawler: class {
        constructor(options) {
            assert.equal(options.maxRequestRetries, 0);
            assert.equal(options.maxConcurrency, 1);
            assert.equal(options.retryOnBlocked, false);
            assert.equal(options.maxRequestsPerCrawl, 1);
            assert.ok(options.proxyConfiguration instanceof globalThis.fixture.ProxyConfiguration);
            this.handler = options.requestHandler;
        }
        async run(urls) {
            assert.deepEqual(urls, [target]);
            await this.handler({ request: { url: urls[0] }, proxyInfo: gateway && { url: gateway } });
        }
    },
};
const exports = Object.keys(globalThis.fixture).join(', ');
registerHooks({resolve(name, context, next) {
    return name === '@crawlee/basic'
        ? { shortCircuit: true, url: `data:text/javascript,export const { ${exports} } = globalThis.fixture` }
        : next(name, context);
}});
const { monitor } = await import('./integrations/crawlee/monitor.mjs');
http.get = (opts, callback) => {
    assert.equal(opts.hostname, '127.0.0.1');
    assert.equal(opts.port, input.port);
    assert.equal(opts.path, '/status');
    assert.equal(opts.agent, false);
    checks++;
    const response = Object.assign(new EventEmitter(), {statusCode: 200});
    callback(response);
    queueMicrotask(() => { response.emit('data', Buffer.from(JSON.stringify({available}))); response.emit('end'); });
    return new EventEmitter();
};
const real = https.request;
https.request = (url, opts, callback) => {
    assert.equal(url, target);
    assert.equal(opts.method, 'HEAD');
    assert.equal(opts.rejectUnauthorized, true);
    assert.deepEqual(opts.agent.options.proxyEnv, { HTTPS_PROXY: route, NO_PROXY: '' });
    heads++;
    return Object.assign(new EventEmitter(), { end() { callback({statusCode: code, resume() {}}); } });
};
for (code of [204, 301, 403, 429]) assert.equal(await monitor(input), code);
for (available of [0, true, 2]) await assert.rejects(monitor(input));
for (gateway of [undefined, 'http://127.0.0.1:7654']) await assert.rejects(monitor(input));
await assert.rejects(monitor({...input, port: 0}));
await assert.rejects(monitor({...input, ownerHost: 'owner.invalid/path'}));
assert.equal(heads, 4);
assert.equal(checks, 7);
assert.equal(attempted.length, 0);
// Real Node proxy routing with the socket stub still installed.
gateway = route;
available = 1;
https.request = real;
await assert.rejects(monitor(input), /test stopped before connecting|Health check unavailable/);
assert.deepEqual(attempted, [['127.0.0.1', 19876]]);
"""
        result = subprocess.run([node, '--input-type=module', '-'], input=script, cwd=ROOT,
                                env=dict(env, NO_PROXY='*'), text=True, capture_output=True, timeout=12)
        self.assertEqual(result.returncode, 0, result.stderr)
