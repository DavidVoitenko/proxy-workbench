"""Real Desktop HTTP routes and Crawlee SDKs, synthetic selection and loopback TLS only."""
import asyncio
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.base import route_policy
from proxy_workbench.network import system_proxy_gateway
from tests.integrations import test_crawlee164 as sdk


TOKEN = 'synthetic_' + 'a' * 33
ACCESS = 'acc_' + 'a' * 24


def metered_selection(port, policy, probe):
    from proxy_workbench.gateway.listener_usage import GrantGuard, ListenerUsage
    from proxy_workbench.base.traffic_budget import TrafficBudget

    usage = ListenerUsage(None, 'fixture')
    usage.limit = 10000
    usage.guard = GrantGuard('.', (usage.device, None), session=usage.session, meter=usage.meter,
                             destination_document=policy.document())
    service = SimpleNamespace(_phone_paused=False, network_limit=None, traffic_budget=TrafficBudget(usage.limit))
    service._admission_paused = lambda: service._phone_paused
    return SimpleNamespace(personal=True, port=port, _guard=usage.guard, _service=service,
                           _owner=SimpleNamespace(_listener_usage=usage), _runner=SimpleNamespace(phone_binding=object()),
                           probe=probe)


def ready(handler):
    handler.server.checks.append((handler.path, handler.headers))
    handler.send_response(200)
    handler.end_headers()
    handler.wfile.write(b'{"available":1}')


class DesktopRoutes(sdk.CrawleeSDK):
    """Reuse the opt-in non-forwarding gateway, test CA and network guard."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(sdk.Listener, 'do_GET', ready))
        self.desktop = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), gui.Handler))
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desktop.app = SimpleNamespace(token=TOKEN, data=data, personal=SimpleNamespace(handle=self.personal))
        self.enterContext(patch.object(system_proxy_gateway, 'select', self.select))
        # Two observations per call, except the last rejection at discovery.
        self.observations = ['ok', 'ok'] * len(sdk.CODES)
        for refusal in ('port', 'account', 'revoked', 'stopped', 'extra-host'):
            self.observations.extend(('ok', refusal))
        self.observations.append('extra-host')
        worker = threading.Thread(target=self.desktop.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.desktop.shutdown)

    def select(self, app, *, allow_public):
        self.assertIs(app, self.desktop.app)
        self.assertFalse(allow_public)
        self.state = self.observations.pop(0)
        self.port = self.server.server_port
        if self.state == 'port':
            self.port = self.port % 65535 + 1
        names = ['site.test', 'other.test'] if self.state == 'extra-host' else ['site.test']
        policy = route_policy.Policy(dict(schema=1, rules=[dict(match=n, action='allow') for n in names]))
        return metered_selection(self.port, policy, lambda p: self.assertEqual(p, self.port))

    def personal(self, action, body):
        self.assertEqual((action, body), ('listener-status', {}))
        if self.state == 'stopped':
            return dict(listener=None)
        listener = dict(id='acc_' + 'b' * 24 if self.state == 'account' else ACCESS,
                        url=f'http://127.0.0.1:{self.port}', device_metered=True)
        if self.state == 'revoked':
            listener['device_revoked'] = True
        return dict(listener=listener)

    def assert_exchange(self):
        self.assertEqual(self.observations, [])
        for records, path, count in ((self.server.checks, '/status', len(sdk.CODES) + 5),
                                     (self.server.tunnels, 'site.test:443', len(sdk.CODES)),
                                     (self.server.requests, '/health', len(sdk.CODES))):
            self.assertEqual([p for p, _ in records], [path] * count)
            for _, headers in records:
                self.assertNotIn('X-Workbench-Token', headers)
                self.assertNotIn(TOKEN, str(headers))
                self.assertNotIn(ACCESS, str(headers))
                self.assertNotIn('Authorization', headers)
                self.assertNotIn('Proxy-Authorization', headers)

    def test_python(self):
        from integrations.crawlee.monitor import monitor_from_desktop

        async def run():
            inputs = dict(api_port=self.desktop.server_port, api_token=TOKEN, access_id=ACCESS, owner_host='site.test')
            with self.assertRaisesRegex(RuntimeError, 'Desktop API unavailable'):
                await monitor_from_desktop(**(inputs | dict(api_token='b' * 43)))
            for code in sdk.CODES:
                self.assertEqual(await monitor_from_desktop(**inputs), code)
            with self.assertLogs('crawlee', level='ERROR') as logs:
                for _ in range(5):
                    with self.assertRaisesRegex(RuntimeError, 'Health check unavailable'):
                        await monitor_from_desktop(**inputs)
            self.assertNotIn(TOKEN, str(logs.output))
            with self.assertRaisesRegex(RuntimeError, 'Personal route unavailable'):
                await monitor_from_desktop(**inputs)

        with patch('certifi.where', return_value=str(self.ca)):
            asyncio.run(run())
        self.assert_exchange()

    def test_javascript(self):
        inputs = dict(apiPort=self.desktop.server_port, apiToken=TOKEN, accessId=ACCESS, ownerHost='site.test')
        script = 'const input = ' + json.dumps(inputs) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([input.apiPort, Number(process.env.PRIVATE_PORT)].includes(Number(options.port)));
    return connect.apply(this, args);
};
const { monitorFromDesktop } = await import('./integrations/crawlee/monitor.mjs');
await assert.rejects(monitorFromDesktop({...input, apiToken: 'b'.repeat(43)}), /Desktop API unavailable/);
for (const code of [204, 302, 403, 429]) assert.equal(await monitorFromDesktop(input), code);
for (let i = 0; i < 5; i++) await assert.rejects(monitorFromDesktop(input), /Health check unavailable/);
await assert.rejects(monitorFromDesktop(input), /Personal route unavailable/);
"""
        env = {'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'PRIVATE_PORT': str(self.server.server_port)}
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script,
                                cwd=Path(__file__).resolve().parents[2], env=env, text=True,
                                capture_output=True, timeout=30)
        self.assertNotIn(TOKEN, result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_exchange()
