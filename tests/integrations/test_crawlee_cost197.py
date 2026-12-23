"""Both installed SDKs select named, approved listener tiers before sending a request."""
import asyncio
import json
import shutil
import socket
import subprocess
from unittest.mock import patch

from tests.integrations import test_crawlee193 as tiers
from tests.project import test_crawlee197 as installed


class CostOrder(tiers.TieredSessions):
    def setUp(self):
        super().setUp()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self.second_dead = self.tier(sock.getsockname()[1], 'e')
        self.enterContext(patch.object(tiers.desktop.sdk, 'CODES', (429, 200, 204)))
        self.observations = ['ok', 'missing-limit'] + ['ok'] * 6

    def personal(self, action, body):
        result = super().personal(action, body)
        if self.state != 'missing-limit':
            result['listener']['device_budget'] = dict(limit_bytes=5000, remaining_bytes=4300, exhausted=False)
        return result

    def verify(self):
        live = self.live['port']
        self.assertEqual(self.selections, [live, live, self.dead['port'], live, live,
                                           self.dead['port'], self.second_dead['port'], live, live, live, live])
        self.assertFalse(self.spare.tunnels)
        self.assertEqual(len(self.server.tunnels), 3)
        self.assertEqual(len(self.server.requests), 3)
        self.assertEqual(self.observations, [])

    def test_python(self):
        from integrations.crawlee import tiered_desktop_session

        def session(routes, cap=None):
            return tiered_desktop_session(tiers=routes, owner_host='site.test', max_checks=2, paid_limit_bytes=cap)

        async def run():
            for routes, cap in [({'paid': self.live}, None), ({'paid': self.live}, True),
                                ({'some': self.live}, None), ({'free': self.live}, 5000)]:
                with self.assertRaises(ValueError):
                    async with session(routes, cap):
                        self.fail('unexpected approval')
            for cap in (4999, 5000):
                with self.assertRaisesRegex(RuntimeError, 'Paid device allowance'):
                    async with session({'paid': self.live}, cap):
                        self.fail('unexpected allowance')
            async with session({'paid': self.backup, 'owned': self.live, 'free': self.dead}, 5000) as (check, tier):
                self.assertEqual(tier, 'owned')
                self.assertEqual(await check(), 429)
                with self.assertRaisesRegex(RuntimeError, 'closed'):
                    await check()
            async with session({'paid': self.live, 'owned': self.second_dead, 'free': self.dead}, 5000) as (check, tier):
                self.assertEqual(tier, 'paid')
                self.assertEqual(await check(), 200)
            async with session({'owned': self.backup, 'free': self.live}) as (check, tier):
                self.assertEqual(tier, 'free')
                self.assertEqual(await check(), 204)

        with patch('certifi.where', return_value=str(self.ca)):
            asyncio.run(run())
        self.verify()

    def test_javascript(self):
        app = installed.install_js(self.ca.parent)
        (self.ca.parent / 'node_modules').symlink_to(installed.SOURCE / 'node_modules', target_is_directory=True)
        args = [dict(apiPort=t['api_port'], apiToken=t['api_token'], port=t['port'], accessId=t['access_id'])
                for t in (self.dead, self.second_dead, self.live, self.backup)]
        script = 'const [one, two, live, spare] = ' + json.dumps(args) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([one, two, live, spare].some(t => [t.apiPort, t.port].includes(Number(options.port))));
    return connect.apply(this, args);
};
const { withTieredDesktopSession: select } = await import('proxy-workbench-crawlee');
const use = (tiers, paidLimitBytes, cb = () => assert.fail('unexpected route')) =>
    select({ tiers, ownerHost: 'site.test', maxChecks: 2, paidLimitBytes }, cb);
await assert.rejects(use({ paid: live }), /paid device/);
await assert.rejects(use({ paid: live }, 3.2), /paid device/);
await assert.rejects(use({ misc: live }), /Invalid Desktop tier/);
await assert.rejects(use({ free: live }, 5000), /requires a named/);
for (const cap of [4999, 5000]) await assert.rejects(use({paid: live}, cap), /Paid device allowance/);
await use({paid: spare, owned: live, free: one}, 5000, async (check, tier) => {
    assert.equal(tier, 'owned');
    assert.equal(await check(), 429);
    await assert.rejects(check(), /closed/);
});
await use({paid: live, owned: two, free: one}, 5000, async (check, tier) => {
    assert.equal(tier, 'paid');
    assert.equal(await check(), 200);
});
await use({owned: spare, free: live}, undefined, async (check, tier) => {
    assert.equal(tier, 'free');
    assert.equal(await check(), 204);
});
"""
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script, cwd=app,
                                env={'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'HOME': str(self.ca.parent)},
                                text=True, capture_output=True, timeout=30)
        for tier in args:
            self.assertNotIn(tier['apiToken'], result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.verify()


class Configuration(tiers.desktop.DesktopRoutes):
    def setUp(self):
        super().setUp()
        # Two selections, two good lookups, one changed grant after /status.
        self.observations = ['ok'] * 7 + ['revoked']

    def assert_private(self):
        self.assertEqual(self.observations, [])
        self.assertEqual(len(self.server.checks), 3)
        self.assertFalse(self.server.tunnels or self.server.requests)
        for _, headers in self.server.checks:
            self.assertNotIn(tiers.desktop.TOKEN, str(headers))

    def test_python(self):
        import sys
        target = installed.install_python(self.ca.parent)
        with patch.object(sys, 'path', [str(target), *sys.path]), patch.dict(sys.modules):
            from proxy_workbench_crawlee import desktop_proxy_configuration
            from crawlee import Request
            from crawlee.proxy_configuration import ProxyConfiguration

            route = dict(api_port=self.desktop.server_port, api_token=tiers.desktop.TOKEN, access_id=tiers.desktop.ACCESS,
                         port=self.server.server_port)
            options = dict(tiers={'owned': route}, owner_host='site.test', max_routes=3)
            expected = f'http://127.0.0.1:{self.server.server_port}'

            async def run():
                async with desktop_proxy_configuration(**options) as (config, tier):
                    self.assertIsInstance(config, ProxyConfiguration)
                    self.assertEqual(tier, 'owned')
                    self.assertEqual((await config.new_url('owner')).rstrip('/'), expected)
                    req = Request.from_url('https://site.test/ready')
                    info = await config.new_proxy_info('owner', req, None)
                    self.assertEqual(info.url.rstrip('/'), expected)
                    with self.assertRaises(ValueError):
                        await config.new_url('other')
                with self.assertRaises(ValueError):
                    await config.new_url('owner')
                async with desktop_proxy_configuration(**options) as (config, _):
                    with self.assertRaises(ValueError):
                        await config.new_url('owner')
                    with self.assertRaises(ValueError):
                        await config.new_url('owner')

            asyncio.run(run())
        self.assert_private()

    def test_javascript(self):
        app = installed.install_js(self.ca.parent)
        (self.ca.parent / 'node_modules').symlink_to(installed.SOURCE / 'node_modules', target_is_directory=True)
        args = dict(apiPort=self.desktop.server_port, apiToken=tiers.desktop.TOKEN, accessId=tiers.desktop.ACCESS,
                    port=self.server.server_port)
        script = 'const route = ' + json.dumps(args) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const original = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([route.apiPort, route.port].includes(Number(options.port)));
    return original.apply(this, args);
};
const { withDesktopProxyConfiguration: use } = await import('proxy-workbench-crawlee');
const { ProxyConfiguration } = await import('@crawlee/basic');
const opts = {tiers: {owned: route}, ownerHost: 'site.test', maxRoutes: 2};
let kept;
await use(opts, async (config, tier) => {
    kept = config;
    assert.ok(config instanceof ProxyConfiguration);
    assert.equal(tier, 'owned');
    const info = await config.newProxyInfo();
    assert.equal(info.url, 'http://127.0.0.1:' + route.port);
    assert.equal((await config.newProxyInfo(info)).url, info.url);
    await assert.rejects(config.newUrl(), /closed/);
});
await assert.rejects(kept.newUrl(), /closed/);
await use(opts, async config => {
    await assert.rejects(config.newUrl(), /unavailable/);
    await assert.rejects(config.newUrl(), /closed/);
});
"""
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script, cwd=app,
                                env={'NO_PROXY': '*', 'HOME': str(self.ca.parent)},
                                text=True, capture_output=True, timeout=30)
        self.assertNotIn(tiers.desktop.TOKEN, result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_private()
