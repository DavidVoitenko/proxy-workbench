"""Installed Crawlee adapters through three independent, metered Desktop gateways."""
import asyncio
import base64
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.vpn.sharing.usage import DeviceUsageStore
from proxy_workbench.vpn.sharing.grants import GrantStore
from tests.integrations import test_crawlee164 as sdk
from tests.project import test_crawlee197 as installed
from tests.support.web_support import ServerFixture


LIMIT = 65536
LABELS = ('paid', 'owned', 'free')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class LiveDesktop(sdk.CrawleeSDK):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1',
                                     PROXY_WORKBENCH_NETWORK_WATCH='',
                                     PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring'))

        async def local_peer(endpoint, *, dual=False):
            self.assertIn(endpoint.host, {f'{name}.invalid' for name in LABELS})
            self.assertEqual(endpoint.port, self.server.server_port)
            return '127.0.0.1'

        self.enterContext(patch.object(personal_check, 'resolve_address', local_peer))
        self.enterContext(patch.object(personal_check.engine, 'TLS', ssl.create_default_context(cafile=str(self.ca))))
        self.enterContext(patch('certifi.where', return_value=str(self.ca)))
        self.desktops, self.grants = {}, {}
        self.routes = {name: self.start(name) for name in LABELS}
        self.exchange(LABELS, '/admission')
        self.server.tunnels.clear()
        self.server.requests.clear()
        self.enterContext(patch.object(sdk, 'CODES', (204, 200, 204, 200)))

    def api(self, name, path, **body):
        response = self.desktops[name].client.post('/api/personal/' + path, json=body)
        self.assertEqual(response.status_code, 200, response.text[:120])
        return response.json()

    def start(self, name):
        home = self.ca.parent / name
        desktop = self.desktops[name] = ServerFixture(home)
        self.addCleanup(desktop.close)
        account = f'http://{name}:private-pass@{name}.invalid:{self.server.server_port}'
        ticket = self.api(name, 'preview', text=account)['ticket']
        row, = self.api(name, 'import', ticket=ticket, storage='session', provider='Synthetic', limit_mb=1)['items']
        self.api(name, 'check', ids=[row['id']], target='https://site.test/admission')
        desktop.app.personal.worker.join(5)
        self.assertFalse(desktop.app.personal.running)
        checked, = self.api(name, 'list')['items']
        self.assertEqual(checked['status'], 'passed')
        selection = {key: checked[key] for key in ('id', 'storage', 'revision')}
        policy = dict(schema=1, rules=[dict(match='site.test', action='allow')])
        issued = self.api(name, 'vpn-preview', action='issue', selection=[selection], format='clash',
                          confirm=True, minutes=10, include_credentials=False, confirm_credentials=False,
                          destination_policy=policy)
        grant = self.grants[name] = issued['grant']['id']
        DeviceUsageStore(home).set_policy(grant, period='total', limit_bytes=LIMIT, confirm=True)
        listener = self.api(name, 'connect', ids=[row['id']], device_id=grant, confirm=True)['listener']
        self.assertTrue(listener['device_metered'])
        self.assertEqual(listener['device_budget']['remaining_bytes'], LIMIT)
        return dict(api_port=desktop.server.server_port, api_token=desktop.app.token, access_id=row['id'],
                    port=desktop.app.personal.listener.port)

    def exchange(self, names, path):
        self.assertEqual([url for url, _ in self.server.tunnels], ['site.test:443'] * len(names))
        self.assertEqual([url for url, _ in self.server.requests], [path] * len(names))
        for name, (_, tunnel), (_, headers) in zip(names, self.server.tunnels, self.server.requests):
            expected = base64.b64encode(f'{name}:private-pass'.encode()).decode()
            self.assertEqual(tunnel['Proxy-Authorization'], 'Basic ' + expected)
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertEqual(headers['Host'], 'site.test')
            for fields in (tunnel, headers):
                self.assertNotIn('X-Workbench-Token', fields)
                for route in self.routes.values():
                    self.assertNotIn(route['api_token'], str(fields))
                    self.assertNotIn(route['access_id'], str(fields))

    def verify(self, samples):
        self.exchange(('free', 'free', 'owned', 'paid'), '/health')
        self.assertGreater(samples[0], 0)
        self.assertGreater(samples[1], samples[0])
        for name, desktop in self.desktops.items():
            grant = self.grants[name]
            expected = desktop.app.personal.listener.total_bytes()
            self.assertGreater(expected, 0)
            if name == 'free':
                self.assertEqual(expected, samples[1])
                row, = GrantStore(desktop.home).status()['grants']
                self.assertEqual(row['state'], 'revoked')
            self.api(name, 'disconnect')
            store = DeviceUsageStore(desktop.home, read_only=True)
            usage, = store.sessions(device_id=grant)
            self.assertEqual((usage['state'], usage['total_bytes']), ('settled', expected))
            self.assertEqual(store.check_access(grant)['accounted_bytes'], expected)
            item, = self.api(name, 'list')['items']
            self.assertEqual(item['traffic_bytes'], expected)

    def test_python(self):
        target = installed.install_python(self.ca.parent)
        with patch.object(sys, 'path', [str(target), *sys.path]), patch.dict(sys.modules):
            import proxy_workbench_crawlee as adapter
            from crawlee.proxy_configuration import ProxyConfiguration
            from crawlee.sessions import SessionPool

            self.assertTrue(Path(adapter.__file__).is_relative_to(target))
            options = dict(owner_host='site.test', paid_limit_bytes=LIMIT)
            samples, sessions = [], []
            lookup = SessionPool.get_session_by_id

            async def observe(pool, session_id):
                session = await lookup(pool, session_id)
                sessions.append(session)
                return session

            async def run():
                named = dict(tiers=self.routes, **options)
                async with adapter.desktop_proxy_configuration(**named, max_routes=3) as (cfg, tier):
                    self.assertIsInstance(cfg, ProxyConfiguration)
                    self.assertEqual(tier, 'free')
                    url = f"http://127.0.0.1:{self.routes['free']['port']}"
                    async with adapter.tiered_desktop_session(**named, max_checks=3) as (check, tier):
                        self.assertEqual(tier, 'free')
                        for status in (204, 200):
                            self.assertEqual((await cfg.new_url('owner')).rstrip('/'), url)
                            self.assertEqual(await check(), status)
                            budget = self.api('free', 'listener-status')['listener']['device_budget']
                            self.assertEqual(budget['remaining_bytes'], LIMIT - budget['used_bytes'])
                            samples.append(budget['used_bytes'])
                        self.api('free', 'vpn-preview', action='revoke', id=self.grants['free'], confirm=True)
                        with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                            await check()
                        with self.assertRaisesRegex(RuntimeError, 'closed'):
                            await check()
                        with self.assertRaises(ValueError):
                            await cfg.new_url('owner')
                paid = dict(paid=self.routes['paid'])
                with self.assertRaisesRegex(RuntimeError, 'Paid device allowance'):
                    async with adapter.tiered_desktop_session(tiers=paid, owner_host='site.test', max_checks=1,
                                                              paid_limit_bytes=LIMIT - 1):
                        self.fail('accepted oversized allowance')
                for name, status in (('owned', 204), ('paid', 200)):
                    tiers = {**paid, name: self.routes[name]}
                    async with adapter.tiered_desktop_session(tiers=tiers, **options, max_checks=1) as (check, tier):
                        self.assertEqual(tier, name)
                        self.assertEqual(await check(), status)

            with patch.object(SessionPool, 'get_session_by_id', observe):
                asyncio.run(run())
            self.assertEqual(len(sessions), 4)
            self.assertIs(sessions[0], sessions[1])
            self.assertEqual(len({s.id for s in sessions}), 3)
        self.verify(samples)

    def test_javascript(self):
        app = installed.install_js(self.ca.parent)
        (self.ca.parent / 'node_modules').symlink_to(installed.SOURCE / 'node_modules', target_is_directory=True)
        tiers = {name: dict(apiPort=t['api_port'], apiToken=t['api_token'], accessId=t['access_id'], port=t['port'])
                 for name, t in self.routes.items()}
        data = dict(tiers=tiers, grant=self.grants['free'], limit=LIMIT)
        script = 'const {tiers, grant, limit} = ' + json.dumps(data) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok(Object.values(tiers).some(t => [t.apiPort, t.port].includes(Number(options.port))));
    return connect.apply(this, args);
};
const { ProxyConfiguration, SessionPool } = await import('@crawlee/basic');
const lookup = SessionPool.prototype.getSession;
const sessions = [];
SessionPool.prototype.getSession = async function (...args) {
    const session = await lookup.apply(this, args);
    sessions.push(session);
    return session;
};
const { withTieredDesktopSession: use, withDesktopProxyConfiguration: config } =
    await import('proxy-workbench-crawlee');
const { free, owned, paid } = tiers;
async function api(path, body = {}) {
    const response = await fetch('http://127.0.0.1:' + free.apiPort + '/api/personal/' + path, {
        method: 'POST', redirect: 'error', body: JSON.stringify(body),
        headers: {'Content-Type': 'application/json', 'X-Workbench-Token': free.apiToken},
    });
    assert.equal(response.status, 200);
    return response.json();
}
const options = { ownerHost: 'site.test', paidLimitBytes: limit };
const samples = [];
await config({tiers, ...options, maxRoutes: 3}, async (cfg, selected) => {
    assert.ok(cfg instanceof ProxyConfiguration);
    assert.equal(selected, 'free');
    let info;
    await use({tiers, ...options, maxChecks: 3}, async (check, tier) => {
        assert.equal(tier, 'free');
        for (const status of [204, 200]) {
            info = await cfg.newProxyInfo(info);
            assert.equal(info.url, 'http://127.0.0.1:' + free.port);
            assert.equal(await check(), status);
            const budget = (await api('listener-status')).listener.device_budget;
            assert.equal(budget.remaining_bytes, limit - budget.used_bytes);
            samples.push(budget.used_bytes);
        }
        await api('vpn-preview', {action: 'revoke', id: grant, confirm: true});
        await assert.rejects(check(), /unavailable/);
        await assert.rejects(check(), /closed/);
        await assert.rejects(cfg.newProxyInfo(info), /unavailable/);
    });
});
await assert.rejects(use({tiers: {paid}, ...options, maxChecks: 1, paidLimitBytes: limit - 1},
    () => assert.fail('accepted oversized allowance')), /Paid device allowance/);
for (const [name, status] of [['owned', 204], ['paid', 200]]) {
    await use({tiers: {paid, [name]: tiers[name]}, ...options, maxChecks: 1}, async (check, tier) => {
        assert.equal(tier, name);
        assert.equal(await check(), status);
    });
}
assert.equal(sessions.length, 4);
assert.equal(sessions[0], sessions[1]);
assert.equal(new Set(sessions.map(s => s.id)).size, 3);
console.log(JSON.stringify(samples));
"""
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script, cwd=app,
                                env={'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'HOME': str(self.ca.parent)},
                                text=True, capture_output=True, timeout=30)
        for route in tiers.values():
            self.assertNotIn(route['apiToken'], result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.verify(json.loads(result.stdout))
